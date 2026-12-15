from datetime import datetime, timezone
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    ApplicationTask,
    Job,
)
from app.repositories.automation_task import (
    append_automation_task_event,
    supersede_active_tasks_for_target,
    transition_automation_task,
)
from app.core.config import get_settings
from app.repositories.job import (
    get_job_by_id,
    upsert_job_from_snapshot,
)
from app.repositories.job_match import save_job_match
from app.repositories.model_config import get_default_model_config
from app.repositories.resume import get_resume_by_id
from app.schemas.automation_task import (
    AutomationConstraints,
    UniversalJobConfirmation,
)
from app.schemas.current_job_analysis import (
    AnalysisRecommendation,
    CurrentJobAnalysisResult,
)
from app.schemas.job_match import JobMatchAnalysis, MatchRecommendation
from app.schemas.universal_job import (
    JobFieldEvidence,
    UniversalJobExtraction,
)
from app.services.browser_session import (
    BrowserSessionManager,
    InvalidSessionToken,
)
from app.services.current_job_analysis import (
    CurrentJobAnalysisError,
    analyze_current_job,
    generate_application_message,
)
from app.services.llm_client import LLMClientError, OpenAICompatibleClient
from app.services.model_client import create_openai_client
from app.services.universal_job_extraction import to_browser_snapshot

from app.services.browser_errors import BrowserAutomationError
from app.services.browser_targeting import (
    _collector_key,
    _collector_target_matches,
    _page_identity_matches_url,
    _task_target_identity,
    _task_target_matches,
    _universal_target,
    boss_page_identity,
)


class _UnavailableModelClient(OpenAICompatibleClient):
    model = "unavailable"

    def __init__(self) -> None:
        pass

    async def generate(
        self,
        _prompt: str,
        *,
        response_format: dict | None = None,
    ) -> str:
        raise LLMClientError(400, "默认模型配置不存在")


def _persisted_recommendation(
    recommendation: AnalysisRecommendation,
) -> MatchRecommendation:
    if recommendation == "needs_confirmation":
        raise BrowserAutomationError("未确认的岗位不能保存匹配记录")
    return cast(MatchRecommendation, recommendation)


async def create_current_job_model_client(
    session: AsyncSession,
) -> OpenAICompatibleClient:
    model_config = await get_default_model_config(session)
    if model_config is None:
        raise BrowserAutomationError("默认模型配置不存在")
    return create_openai_client(get_settings(), model_config)


async def generate_message_for_task(
    session: AsyncSession,
    task: ApplicationTask,
    model_client: OpenAICompatibleClient,
) -> ApplicationTask:
    if task.mode == "full_auto":
        raise BrowserAutomationError("全自动任务不允许人工覆盖")
    if task.status != "waiting_user" or task.current_step not in {
        "not_recommended",
        "needs_confirmation",
    }:
        raise BrowserAutomationError("当前任务状态不能人工生成消息")
    if task.job_id is None:
        raise BrowserAutomationError("任务未关联岗位")
    resume = await get_resume_by_id(session, task.resume_id)
    job = await get_job_by_id(session, task.job_id)
    if resume is None or job is None:
        raise BrowserAutomationError("任务关联的简历或岗位不存在")
    draft = dict(task.draft_payload_json or {})
    try:
        analysis = CurrentJobAnalysisResult.model_validate(draft["analysis"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BrowserAutomationError("任务缺少有效的岗位分析") from exc
    try:
        message, _raw_response = await generate_application_message(
            resume,
            job,
            analysis,
            model_client,
        )
    except (CurrentJobAnalysisError, LLMClientError) as exc:
        raise BrowserAutomationError("模型消息生成失败，请检查模型配置后重试") from exc
    updated_analysis = analysis.model_copy(
        update={
            "message_draft": message,
            "overridden_by_user": True,
        }
    )
    draft["analysis"] = updated_analysis.model_dump(mode="json")
    task.draft_payload_json = draft
    task.current_step = "analysis_ready"
    task.waiting_reason = "analysis_ready"
    await append_automation_task_event(
        session=session,
        task_id=task.id,
        event_type="message_generated",
        message="用户已人工覆盖并生成消息草稿",
        metadata_json={"message_length": len(message), "overridden": True},
        commit=False,
    )
    await session.commit()
    await session.refresh(task)
    return task


def _user_field_evidence(value: object) -> JobFieldEvidence:
    if value in (None, "", []):
        return JobFieldEvidence(
            confidence="missing",
            evidence_type="user",
            excerpt=None,
        )
    if isinstance(value, list):
        excerpt = "; ".join(str(item) for item in value)
    else:
        excerpt = str(value)
    return JobFieldEvidence(
        confidence="user_confirmed",
        evidence_type="user",
        excerpt=excerpt[:500],
    )


def _bounded_job_summary(extraction: UniversalJobExtraction) -> dict:
    summary = extraction.model_dump(mode="json")
    for evidence in summary.get("field_evidence", {}).values():
        excerpt = evidence.get("excerpt")
        if isinstance(excerpt, str):
            evidence["excerpt"] = excerpt[:160]
    return summary


async def confirm_universal_job_for_task(
    session: AsyncSession,
    task: ApplicationTask,
    confirmation: UniversalJobConfirmation,
    model_client: OpenAICompatibleClient,
    *,
    manager: BrowserSessionManager,
) -> ApplicationTask:
    if (
        task.mode != "semi_auto"
        or _collector_key(task) != "universal"
        or task.status != "waiting_user"
        or task.current_step != "needs_job_confirmation"
    ):
        raise BrowserAutomationError("当前任务不能确认岗位信息")
    draft = dict(task.draft_payload_json or {})
    status = await manager.get_status()
    tab = status.authorized_tab
    if (
        not status.connected
        or tab is None
        or tab.tab_session_id != draft.get("tab_session_id")
        or tab.collector_key != "universal"
        or tab.adapter_key != task.adapter_key
        or not _collector_target_matches(
            "universal",
            task.adapter_key,
            task.target_url,
            tab.url,
        )
    ):
        raise BrowserAutomationError("浏览器标签页会话已过期")
    page_identity = draft.get("page_identity")
    if (
        not isinstance(page_identity, str)
        or not await manager.task_page_identity_matches(
            task.id,
            str(draft.get("tab_session_id") or ""),
            page_identity,
        )
    ):
        raise BrowserAutomationError("浏览器岗位页面已变化")

    required_fields = set(draft.get("requires_confirmation") or [])
    if not required_fields.issubset(confirmation.model_fields_set):
        raise BrowserAutomationError("请确认所有低置信或约束所需字段")
    try:
        proposed = UniversalJobExtraction.model_validate(draft["proposed_job"])
        merged = proposed.model_dump(mode="python")
        updates = confirmation.model_dump(exclude_unset=True)
        merged.update(updates)
        field_evidence = dict(proposed.field_evidence)
        for field_name, value in updates.items():
            field_evidence[field_name] = _user_field_evidence(value)
        merged["field_evidence"] = field_evidence
        confirmed = UniversalJobExtraction.model_validate(merged)
    except (KeyError, TypeError, ValueError) as exc:
        raise BrowserAutomationError("确认后的岗位信息无效") from exc

    try:
        captured_at = datetime.fromisoformat(
            str(draft.get("captured_at") or "").replace("Z", "+00:00")
        )
    except ValueError:
        captured_at = datetime.now(timezone.utc)
    snapshot = to_browser_snapshot(
        confirmed,
        str(draft.get("source_url") or task.target_url),
        captured_at,
        collector_version=str(draft.get("collector_version") or "1.0.0"),
    )
    resume = await get_resume_by_id(session, task.resume_id)
    if resume is None:
        raise BrowserAutomationError("任务关联的简历不存在")
    constraints = AutomationConstraints.model_validate(task.constraints_json or {})
    analysis_job = Job(
        id=1,
        title=snapshot.title,
        company=snapshot.company,
        location=snapshot.location,
        salary_min=snapshot.salary_min,
        salary_max=snapshot.salary_max,
        description=snapshot.description,
        requirements=snapshot.requirements,
        source_platform="universal",
        source_url=snapshot.source_url,
        external_id=snapshot.external_id,
        employment_type=snapshot.employment_type,
        experience_level=snapshot.experience_level,
        education_level=snapshot.education_level,
        status="collected",
    )
    task = await transition_automation_task(
        session=session,
        task=task,
        new_status="running",
        current_step="analyzing",
        waiting_reason=None,
        error_code=None,
        message="已确认岗位信息，正在重新分析",
    )
    analysis_error = None
    try:
        analysis, raw_response = await analyze_current_job(
            resume,
            analysis_job,
            constraints,
            model_client,
        )
    except (CurrentJobAnalysisError, LLMClientError):
        analysis_error = "model_unavailable"
        raw_response = None
        analysis = CurrentJobAnalysisResult(
            job_id=analysis_job.id,
            resume_id=resume.id,
            hard_filter_passed=True,
            score=None,
            threshold=constraints.match_threshold,
            recommendation="not_recommended",
            recommended=False,
            summary="岗位信息已确认，但匹配模型暂不可用。",
            message_draft=None,
            override_allowed=False,
        )
    latest = await manager.get_status()
    latest_tab = latest.authorized_tab
    if (
        not latest.connected
        or latest_tab is None
        or latest_tab.tab_session_id != draft.get("tab_session_id")
        or not _collector_target_matches(
            "universal",
            task.adapter_key,
            task.target_url,
            latest_tab.url,
        )
        or not await manager.task_page_identity_matches(
            task.id,
            str(draft.get("tab_session_id") or ""),
            page_identity,
        )
    ):
        raise BrowserAutomationError("浏览器标签页会话已过期")
    job = await upsert_job_from_snapshot(
        session,
        snapshot,
        extraction_mode=str(draft.get("extraction_mode") or "user_confirmed"),
    )
    analysis = analysis.model_copy(update={"job_id": job.id})
    if analysis.score is not None and raw_response is not None:
        await save_job_match(
            session=session,
            resume_id=resume.id,
            job_id=job.id,
            analysis=JobMatchAnalysis(
                score=analysis.score,
                recommendation=_persisted_recommendation(
                    analysis.recommendation
                ),
                summary=analysis.summary,
                strengths=analysis.strengths,
                gaps=analysis.gaps,
                suggestions=analysis.suggestions,
            ),
            model_name=getattr(model_client, "model", "configured-model"),
            raw_response=raw_response,
            resume_name_snapshot=resume.resume_name,
            job_title_snapshot=job.title,
            job_company_snapshot=job.company,
            job_source_platform_snapshot=job.source_platform,
            job_source_url_snapshot=job.source_url,
        )
    await supersede_active_tasks_for_target(
        session,
        resume_id=task.resume_id,
        job_id=job.id,
        mode=task.mode,
        replacement_task_id=task.id,
    )
    task.job_id = job.id
    task.draft_payload_json = {
        "tab_session_id": draft.get("tab_session_id"),
        "collector_key": "universal",
        "target_url": _universal_target(task.target_url),
        "page_identity": draft.get("page_identity"),
        "operation_page_identity": (
            boss_page_identity(task.target_url) if task.adapter_key == "boss" else None
        ),
        "collector_version": draft.get("collector_version") or "1.0.0",
        "extraction_mode": draft.get("extraction_mode") or "user_confirmed",
        "confirmed_fields": sorted(confirmation.model_fields_set),
        "job_summary": _bounded_job_summary(confirmed),
        "analysis": analysis.model_dump(mode="json"),
    }
    if analysis_error:
        task.draft_payload_json["analysis_error"] = analysis_error
        current_step = "analysis_error"
    elif analysis.missing_required_information:
        current_step = "needs_confirmation"
    elif analysis.recommended:
        current_step = "analysis_ready"
    else:
        current_step = "not_recommended"
    return await transition_automation_task(
        session=session,
        task=task,
        new_status="waiting_user",
        current_step=current_step,
        waiting_reason=current_step,
        error_code=None,
        message="确认后的岗位分析完成，等待用户决定",
    )


async def fill_message_for_task(
    session: AsyncSession,
    task: ApplicationTask,
    manager: BrowserSessionManager,
    message: str,
) -> ApplicationTask:
    if task.mode != "semi_auto":
        raise BrowserAutomationError("只有半自动任务可以填入消息")
    if task.adapter_key != "boss":
        raise BrowserAutomationError("当前页面没有可验证的操作适配器")
    if task.status != "waiting_user":
        raise BrowserAutomationError("当前任务状态不能填入消息")
    if not message.strip() or len(message) > 500:
        raise BrowserAutomationError("消息长度必须为 1 到 500 字符")
    draft = dict(task.draft_payload_json or {})
    try:
        analysis = CurrentJobAnalysisResult.model_validate(draft["analysis"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BrowserAutomationError("任务缺少有效的岗位分析") from exc
    if not analysis.message_draft:
        raise BrowserAutomationError("任务尚未生成消息草稿")
    browser_status = await manager.get_status()
    tab = browser_status.authorized_tab
    if (
        not browser_status.connected
        or tab is None
        or tab.adapter_key != task.adapter_key
        or not _task_target_matches(task.adapter_key, task.target_url, tab.url)
        or not _page_identity_matches_url(
            task.adapter_key,
            draft.get("operation_page_identity") or draft.get("page_identity"),
            tab.url,
        )
    ):
        raise BrowserAutomationError("浏览器标签页会话已过期")

    draft["analysis"] = analysis.model_copy(
        update={"message_draft": message.strip()}
    ).model_dump(mode="json")
    task.draft_payload_json = draft
    await append_automation_task_event(
        session=session,
        task_id=task.id,
        event_type="message_fill_requested",
        message="已请求在当前页面填入消息",
        metadata_json={"message_length": len(message.strip())},
        commit=False,
    )
    task = await transition_automation_task(
        session=session,
        task=task,
        new_status="running",
        current_step="fill_message",
        waiting_reason=None,
        error_code=None,
        message="正在向当前页面填入消息",
    )
    await manager.send_command(
        "fill_message",
        task.id,
        {
            "message": message.strip(),
            "page_identity": (
                draft.get("operation_page_identity")
                or draft.get("page_identity")
            ),
        },
    )
    return task


async def start_semi_auto_task(
    session: AsyncSession,
    task: ApplicationTask,
    manager: BrowserSessionManager,
) -> ApplicationTask:
    browser_status = await manager.get_status()
    if not browser_status.connected:
        raise BrowserAutomationError("浏览器扩展未连接")
    tab = browser_status.authorized_tab
    if tab is None:
        raise BrowserAutomationError("当前浏览器页面尚未授权")
    collector_key = _collector_key(task)
    if collector_key != tab.collector_key:
        raise BrowserAutomationError("任务采集器与授权页面不一致")
    if not _collector_target_matches(
        collector_key,
        task.adapter_key,
        task.target_url,
        tab.url,
    ):
        raise BrowserAutomationError("任务地址与授权页面不一致")
    if task.adapter_key and task.adapter_key != tab.adapter_key:
        raise BrowserAutomationError("任务适配器与授权页面不一致")
    if task.status not in {"draft", "ready"}:
        raise BrowserAutomationError("当前任务状态不能启动")

    if task.status == "draft":
        task = await transition_automation_task(
            session=session,
            task=task,
            new_status="ready",
            current_step="prepared",
            waiting_reason=None,
            error_code=None,
            message="任务准备完成",
        )
    inspect_job = collector_key == "boss" and task.adapter_key == "boss"
    collect_job = collector_key == "universal"
    current_step = (
        "collect_job_page"
        if collect_job
        else ("inspect_job" if inspect_job else "inspect_form")
    )
    draft = dict(task.draft_payload_json or {})
    draft.update(
        {
            "tab_session_id": tab.tab_session_id,
            "collector_key": collector_key,
            "target_url": (
                _universal_target(task.target_url)
                if collect_job
                else task.target_url
            ),
        }
    )
    task.draft_payload_json = draft
    task = await transition_automation_task(
        session=session,
        task=task,
        new_status="running",
        current_step=current_step,
        waiting_reason=None,
        error_code=None,
        message=(
            "浏览器开始读取当前岗位"
            if inspect_job or collect_job
            else "浏览器开始识别申请表单"
        ),
    )
    try:
        await manager.send_command(
            current_step,
            task.id,
            {
                "target_url": task.target_url,
                "collector_key": collector_key,
                "adapter_key": task.adapter_key,
                "job_id": task.job_id,
                "page_identity": _task_target_identity(
                    task.adapter_key,
                    task.target_url,
                ),
            },
        )
    except InvalidSessionToken as exc:
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step="browser_connection",
            waiting_reason="browser_disconnected",
            error_code=None,
            message="浏览器连接中断，任务已暂停",
        )
        raise BrowserAutomationError("浏览器扩展未连接") from exc
    return task


async def retry_universal_collection_for_task(
    session: AsyncSession,
    task: ApplicationTask,
    manager: BrowserSessionManager,
) -> ApplicationTask:
    recoverable_steps = {
        "analysis_error",
        "collection_error",
        "not_a_job_page",
        "page_changed",
        "vision_unavailable",
    }
    if (
        task.mode != "semi_auto"
        or _collector_key(task) != "universal"
        or task.status != "waiting_user"
        or task.current_step not in recoverable_steps
    ):
        raise BrowserAutomationError("当前任务不能重新读取岗位页面")
    status = await manager.get_status()
    tab = status.authorized_tab
    if (
        not status.connected
        or tab is None
        or tab.collector_key != "universal"
        or tab.adapter_key != task.adapter_key
        or not _collector_target_matches(
            "universal",
            task.adapter_key,
            task.target_url,
            tab.url,
        )
    ):
        raise BrowserAutomationError("请重新授权当前岗位页面")
    task.draft_payload_json = {
        "tab_session_id": tab.tab_session_id,
        "collector_key": "universal",
        "target_url": _universal_target(task.target_url),
    }
    task = await transition_automation_task(
        session=session,
        task=task,
        new_status="running",
        current_step="collect_job_page",
        waiting_reason=None,
        error_code=None,
        message="正在重新读取当前岗位页面",
    )
    try:
        await manager.send_command(
            "collect_job_page",
            task.id,
            {
                "target_url": task.target_url,
                "collector_key": "universal",
                "adapter_key": task.adapter_key,
                "job_id": task.job_id,
            },
        )
    except InvalidSessionToken as exc:
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step="browser_connection",
            waiting_reason="browser_disconnected",
            error_code=None,
            message="浏览器连接中断，任务已暂停",
        )
        raise BrowserAutomationError("浏览器扩展未连接") from exc
    return task
