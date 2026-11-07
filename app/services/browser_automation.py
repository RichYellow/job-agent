from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import re
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    ApplicationAnswerProfile,
    ApplicationTask,
    Job,
    Resume,
)
from app.repositories.answer_profile import list_answer_profiles
from app.repositories.automation_task import (
    append_automation_task_event,
    get_automation_task_by_id,
    supersede_active_tasks_for_target,
    transition_automation_task,
)
from app.core.config import get_settings
from app.repositories.job import (
    get_job_by_id,
    normalize_source_url,
    upsert_job_from_snapshot,
)
from app.repositories.job_match import save_job_match
from app.repositories.model_config import get_default_model_config
from app.repositories.resume import get_resume_by_id
from app.schemas.automation_task import (
    AutomationConstraints,
    UniversalJobConfirmation,
)
from app.schemas.browser_extension import ProtocolEnvelope
from app.schemas.current_job_analysis import (
    BrowserJobSnapshot,
    CurrentJobAnalysisResult,
)
from app.schemas.job_match import JobMatchAnalysis
from app.schemas.universal_job import (
    JobFieldEvidence,
    UniversalExtractionResponse,
    UniversalJobExtraction,
    clean_evidence_text,
)
from app.services.browser_session import (
    BrowserSessionManager,
    InvalidSessionToken,
)
from app.services.application_submission import (
    create_confirmed_application,
)
from app.services.current_job_analysis import (
    CurrentJobAnalysisError,
    analyze_current_job,
    generate_application_message,
)
from app.services.llm_client import LLMClientError, OpenAICompatibleClient
from app.services.model_client import create_openai_client
from app.services.universal_job_extraction import to_browser_snapshot


logger = logging.getLogger(__name__)


class BrowserAutomationError(ValueError):
    """Raised when a browser task cannot proceed safely."""


class _UnavailableModelClient:
    model = "unavailable"

    async def generate(self, _prompt: str) -> str:
        raise LLMClientError(400, "默认模型配置不存在")


@dataclass(frozen=True)
class FillPlan:
    actions: list[dict]
    manual_fields: list[str]
    resume_file_url: str

    def to_payload(self) -> dict:
        return {
            "actions": self.actions,
            "manual_fields": self.manual_fields,
            "resume_file_url": self.resume_file_url,
        }


SENSITIVE_OR_MANUAL_FIELDS = {
    "work_authorization",
    "sponsorship",
    "background_check",
    "non_compete",
    "declarations",
    "human_confirmation",
}


def build_fill_plan(
    resume: Resume,
    answers: list[ApplicationAnswerProfile],
    fields: list[dict],
) -> FillPlan:
    resume_file_url = f"/api/resumes/{resume.id}/pdf"
    values: dict[str, object] = {
        "full_name": resume.full_name,
        "email": resume.email,
        "phone": resume.phone,
        "location": resume.location,
    }
    values.update(
        {
            answer.field_key: answer.value_json
            for answer in answers
            if answer.auto_fill_allowed
        }
    )

    actions: list[dict] = []
    manual_fields: list[str] = []
    for field in fields:
        name = str(field.get("name") or "").strip()
        if not name:
            continue
        field_type = str(field.get("type") or "text").lower()
        required = bool(field.get("required"))

        if field_type == "file" or name == "resume":
            actions.append(
                {
                    "field_name": name,
                    "action_type": "file",
                    "file_url": resume_file_url,
                    "file_name": f"{resume.resume_name}.pdf",
                }
            )
            continue

        if name in SENSITIVE_OR_MANUAL_FIELDS:
            if required:
                manual_fields.append(name)
            continue

        value = values.get(name)
        if value is None or isinstance(value, (dict, list)):
            if required:
                manual_fields.append(name)
            continue

        actions.append(
            {
                "field_name": name,
                "action_type": (
                    "select" if field_type == "select" else "text"
                ),
                "value": value,
            }
        )

    return FillPlan(
        actions=actions,
        manual_fields=manual_fields,
        resume_file_url=resume_file_url,
    )


def _normalized_local_target(url: str | None) -> tuple | None:
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {
        "127.0.0.1",
        "localhost",
    }:
        return None
    return (
        "loopback",
        parsed.port or 80,
        parsed.path.rstrip("/") or "/",
        parsed.query,
    )


def boss_page_identity(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    try:
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or parsed.hostname != "www.zhipin.com"
        or parsed.username
        or parsed.password
        or port not in {None, 443}
    ):
        return None
    match = re.fullmatch(r"/job_detail/([A-Za-z0-9_-]+)\.html", parsed.path)
    if match is None:
        return None
    return f"boss:{match.group(1)}"


def _task_target_identity(adapter_key: str | None, url: str | None):
    if adapter_key == "boss":
        return boss_page_identity(url)
    if adapter_key == "mock":
        return _normalized_local_target(url)
    return None


def _task_target_matches(
    adapter_key: str | None,
    expected_url: str | None,
    actual_url: str | None,
) -> bool:
    expected = _task_target_identity(adapter_key, expected_url)
    return expected is not None and expected == _task_target_identity(
        adapter_key,
        actual_url,
    )


def _universal_target(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        return None
    try:
        return normalize_source_url(url)
    except ValueError:
        return None


def _collector_key(task: ApplicationTask) -> str | None:
    return task.collector_key or task.adapter_key


def _collector_target_matches(
    collector_key: str | None,
    adapter_key: str | None,
    expected_url: str | None,
    actual_url: str | None,
) -> bool:
    if collector_key == "universal":
        expected = _universal_target(expected_url)
        return expected is not None and expected == _universal_target(actual_url)
    return _task_target_matches(adapter_key, expected_url, actual_url)


def _hard_constraint_confirmation_fields(
    constraints: AutomationConstraints,
    response: UniversalExtractionResponse,
) -> set[str]:
    extraction = response.extraction
    checks = {
        "location": bool(constraints.locations),
        "salary_min": constraints.salary_min is not None,
        "salary_max": constraints.salary_max is not None,
        "experience_level": bool(constraints.experience_levels),
        "education_level": bool(constraints.education_levels),
        "employment_type": bool(constraints.employment_types),
    }
    return {
        field_name
        for field_name, enabled in checks.items()
        if enabled
        and (
            getattr(extraction, field_name) is None
            or extraction.field_evidence.get(field_name) is None
            or extraction.field_evidence[field_name].confidence in {
                "missing",
                "inferred",
            }
        )
    }


def _page_identity_matches_url(
    adapter_key: str | None,
    page_identity: object,
    url: str | None,
) -> bool:
    base_identity = _task_target_identity(adapter_key, url)
    if base_identity is None or not isinstance(page_identity, str):
        return False
    if page_identity == base_identity:
        return True
    return (
        adapter_key == "boss"
        and page_identity.startswith(f"{base_identity}|")
    )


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
                recommendation=analysis.recommendation,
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


async def handle_browser_event(
    session: AsyncSession,
    envelope: ProtocolEnvelope,
    manager: BrowserSessionManager,
    *,
    model_client: OpenAICompatibleClient | None = None,
) -> None:
    if envelope.task_id is None:
        raise BrowserAutomationError("浏览器事件缺少任务 ID")
    task = await get_automation_task_by_id(session, envelope.task_id)
    if task is None:
        raise BrowserAutomationError("自动化任务不存在")
    browser_status = await manager.get_status()
    tab = browser_status.authorized_tab
    if (
        not browser_status.connected
        or tab is None
        or envelope.tab_session_id != tab.tab_session_id
    ):
        raise BrowserAutomationError("浏览器标签页会话不匹配")
    collector_key = _collector_key(task)
    if collector_key != tab.collector_key:
        raise BrowserAutomationError("任务采集器与授权页面不一致")
    if task.adapter_key != tab.adapter_key:
        raise BrowserAutomationError("任务适配器与授权页面不一致")
    if not _collector_target_matches(
        collector_key,
        task.adapter_key,
        task.target_url,
        tab.url,
    ):
        raise BrowserAutomationError("任务地址与授权页面不一致")

    if envelope.message_type == "job_page_collected":
        draft = dict(task.draft_payload_json or {})
        if draft.get("collection_message_id") == envelope.message_id:
            return
        existing_identity = draft.get("page_identity")
        page_identity = envelope.payload.get("page_identity")
        if existing_identity and existing_identity != page_identity:
            raise BrowserAutomationError("岗位页面身份已变化")
        if task.status != "running" or task.current_step != "collect_job_page":
            raise BrowserAutomationError("任务未处于通用岗位读取状态")
        if collector_key != "universal":
            raise BrowserAutomationError("当前采集器不支持通用岗位结果")
        if (
            draft.get("tab_session_id") != envelope.tab_session_id
            or draft.get("target_url") != _universal_target(task.target_url)
            or not isinstance(page_identity, str)
            or not page_identity.startswith("universal:")
        ):
            raise BrowserAutomationError("岗位页面在分析前已变化")
        await manager.ensure_task_page_identity(
            task.id,
            envelope.tab_session_id,
            page_identity,
        )
        if not await manager.task_page_identity_matches(
            task.id,
            envelope.tab_session_id,
            page_identity,
        ):
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step="page_changed",
                waiting_reason="page_changed",
                error_code="page_changed",
                message="岗位页面在分析前已变化，需要重新分析",
            )
            return
        try:
            response = UniversalExtractionResponse.model_validate(
                envelope.payload.get("extraction_response")
            )
        except (TypeError, ValueError) as exc:
            raise BrowserAutomationError("通用岗位抽取结果格式无效") from exc
        if not _collector_target_matches(
            "universal",
            task.adapter_key,
            task.target_url,
            response.source_url,
        ):
            raise BrowserAutomationError("通用岗位抽取结果与当前页面不一致")

        constraints = AutomationConstraints.model_validate(
            task.constraints_json or {}
        )
        critical_confirmations = {
            field_name
            for field_name in ("title", "company")
            if response.extraction.field_evidence[field_name].confidence
            not in {"explicit", "user_confirmed"}
        }
        required_confirmations = _hard_constraint_confirmation_fields(
            constraints,
            response,
        )
        confirmation_fields = sorted(
            critical_confirmations | required_confirmations
        )
        if confirmation_fields:
            task.draft_payload_json = {
                "tab_session_id": envelope.tab_session_id,
                "collector_key": "universal",
                "target_url": _universal_target(task.target_url),
                "page_identity": page_identity,
                "collection_message_id": envelope.message_id,
                "source_url": response.source_url,
                "captured_at": response.captured_at.isoformat(),
                "collector_version": response.collector_version,
                "extraction_mode": response.extraction_mode,
                "requires_confirmation": confirmation_fields,
                "proposed_job": _bounded_job_summary(response.extraction),
            }
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step="needs_job_confirmation",
                waiting_reason="needs_job_confirmation",
                error_code=None,
                message="岗位关键信息需要用户确认",
            )
            return

        snapshot = to_browser_snapshot(
            response.extraction,
            response.source_url,
            response.captured_at,
            collector_version=response.collector_version,
        )
        resume = await get_resume_by_id(session, task.resume_id)
        if resume is None:
            raise BrowserAutomationError("任务关联的简历不存在")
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
        analysis_error = None
        if model_client is not None:
            client = model_client
        else:
            try:
                client = await create_current_job_model_client(session)
            except BrowserAutomationError:
                client = _UnavailableModelClient()
        try:
            analysis, raw_response = await analyze_current_job(
                resume,
                analysis_job,
                constraints,
                client,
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
                summary="硬性约束已通过，但匹配模型暂不可用。",
                message_draft=None,
                override_allowed=False,
            )
        latest_status = await manager.get_status()
        latest_tab = latest_status.authorized_tab
        page_stale = (
            not latest_status.connected
            or latest_tab is None
            or latest_tab.tab_session_id != envelope.tab_session_id
            or latest_tab.collector_key != "universal"
            or latest_tab.adapter_key != task.adapter_key
            or not _collector_target_matches(
                "universal",
                task.adapter_key,
                task.target_url,
                latest_tab.url,
            )
            or not await manager.task_page_identity_matches(
                task.id,
                envelope.tab_session_id,
                page_identity,
            )
        )
        if page_stale:
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step="page_changed",
                waiting_reason="page_changed",
                error_code="page_changed",
                message="岗位页面在分析期间已变化，需要重新分析",
            )
            return
        job = await upsert_job_from_snapshot(
            session,
            snapshot,
            extraction_mode=response.extraction_mode,
        )
        analysis = analysis.model_copy(update={"job_id": job.id})
        if analysis.score is not None and raw_response is not None:
            await save_job_match(
                session=session,
                resume_id=resume.id,
                job_id=job.id,
                analysis=JobMatchAnalysis(
                    score=analysis.score,
                    recommendation=analysis.recommendation,
                    summary=analysis.summary,
                    strengths=analysis.strengths,
                    gaps=analysis.gaps,
                    suggestions=analysis.suggestions,
                ),
                model_name=getattr(client, "model", "configured-model"),
                raw_response=raw_response,
                resume_name_snapshot=resume.resume_name,
                job_title_snapshot=job.title,
                job_company_snapshot=job.company,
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
            "tab_session_id": envelope.tab_session_id,
            "collector_key": "universal",
            "target_url": _universal_target(task.target_url),
            "page_identity": page_identity,
            "operation_page_identity": (
                boss_page_identity(task.target_url)
                if task.adapter_key == "boss"
                else None
            ),
            "collection_message_id": envelope.message_id,
            "collector_version": response.collector_version,
            "extraction_mode": response.extraction_mode,
            "job_summary": _bounded_job_summary(response.extraction),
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
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step=current_step,
            waiting_reason=current_step,
            error_code=None,
            message="当前岗位分析完成，等待用户确认",
        )
    elif envelope.message_type == "job_inspected":
        if task.status != "running" or task.current_step != "inspect_job":
            raise BrowserAutomationError("任务未处于岗位读取状态")
        if task.adapter_key != "boss":
            raise BrowserAutomationError("当前适配器不支持岗位读取")
        event_url = envelope.payload.get("url")
        page_identity = envelope.payload.get("page_identity")
        expected_identity = boss_page_identity(task.target_url)
        identity_matches = (
            page_identity == expected_identity
            or (
                isinstance(page_identity, str)
                and page_identity.startswith(f"{expected_identity}|")
            )
        )
        if (
            not isinstance(event_url, str)
            or not _task_target_matches("boss", task.target_url, event_url)
            or not identity_matches
        ):
            raise BrowserAutomationError("岗位页面在分析前已变化")
        try:
            snapshot = BrowserJobSnapshot.model_validate(
                envelope.payload.get("snapshot")
            )
        except (TypeError, ValueError) as exc:
            raise BrowserAutomationError("岗位快照格式无效") from exc
        if (
            snapshot.adapter_key != "boss"
            or not _task_target_matches("boss", task.target_url, snapshot.source_url)
            or not (
                page_identity == boss_page_identity(snapshot.source_url)
                or (
                    isinstance(page_identity, str)
                    and page_identity.startswith(
                        f"{boss_page_identity(snapshot.source_url)}|"
                    )
                )
            )
        ):
            raise BrowserAutomationError("岗位快照与当前页面不一致")
        resume = await get_resume_by_id(session, task.resume_id)
        if resume is None:
            raise BrowserAutomationError("任务关联的简历不存在")
        analysis_job = Job(
            id=1,
            title=snapshot.title,
            company=snapshot.company,
            location=snapshot.location,
            salary_min=snapshot.salary_min,
            salary_max=snapshot.salary_max,
            description=snapshot.description,
            requirements=snapshot.requirements,
            source_platform=snapshot.adapter_key,
            source_url=snapshot.source_url,
            external_id=snapshot.external_id,
            employment_type=snapshot.employment_type,
            experience_level=snapshot.experience_level,
            education_level=snapshot.education_level,
            status="collected",
        )
        constraints = AutomationConstraints.model_validate(
            task.constraints_json or {}
        )
        analysis_error = None
        if model_client is not None:
            client = model_client
        else:
            try:
                client = await create_current_job_model_client(session)
            except BrowserAutomationError:
                client = _UnavailableModelClient()
        try:
            analysis, raw_response = await analyze_current_job(
                resume,
                analysis_job,
                constraints,
                client,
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
                summary="硬性约束已通过，但匹配模型暂不可用。",
                message_draft=None,
                override_allowed=False,
            )
        latest_status = await manager.get_status()
        latest_tab = latest_status.authorized_tab
        if (
            not latest_status.connected
            or latest_tab is None
            or latest_tab.tab_session_id != envelope.tab_session_id
            or latest_tab.adapter_key != "boss"
            or not _task_target_matches("boss", task.target_url, latest_tab.url)
        ):
            raise BrowserAutomationError("岗位页面在分析期间已变化")
        job = await upsert_job_from_snapshot(session, snapshot)
        analysis = analysis.model_copy(update={"job_id": job.id})
        if analysis.score is not None and raw_response is not None:
            await save_job_match(
                session=session,
                resume_id=resume.id,
                job_id=job.id,
                analysis=JobMatchAnalysis(
                    score=analysis.score,
                    recommendation=analysis.recommendation,
                    summary=analysis.summary,
                    strengths=analysis.strengths,
                    gaps=analysis.gaps,
                    suggestions=analysis.suggestions,
                ),
                model_name=getattr(client, "model", "configured-model"),
                raw_response=raw_response,
                resume_name_snapshot=resume.resume_name,
                job_title_snapshot=job.title,
                job_company_snapshot=job.company,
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
            "tab_session_id": envelope.tab_session_id,
            "page_identity": page_identity,
            "adapter_version": snapshot.adapter_version,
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
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step=current_step,
            waiting_reason=current_step,
            error_code=None,
            message="当前岗位分析完成，等待用户确认",
        )
    elif envelope.message_type == "form_inspected":
        if task.status != "running":
            raise BrowserAutomationError("任务未处于运行状态")
        resume = await get_resume_by_id(session, task.resume_id)
        job = (
            await get_job_by_id(session, task.job_id)
            if task.job_id is not None
            else None
        )
        if resume is None or job is None:
            raise BrowserAutomationError("任务关联的简历或岗位不存在")
        answers = await list_answer_profiles(session)
        fields = envelope.payload.get("fields")
        if not isinstance(fields, list):
            raise BrowserAutomationError("表单字段格式无效")
        plan = build_fill_plan(resume, answers, fields)
        task.current_step = "fill_form"
        await append_automation_task_event(
            session=session,
            task_id=task.id,
            event_type="form_fill_requested",
            message="已生成安全字段填写计划",
            metadata_json={
                "action_fields": [
                    action["field_name"] for action in plan.actions
                ],
                "manual_fields": plan.manual_fields,
            },
            commit=False,
        )
        await session.commit()
        await session.refresh(task)
        await manager.send_command(
            "fill_form",
            task.id,
            plan.to_payload(),
        )
    elif envelope.message_type == "form_filled":
        if task.status != "running":
            raise BrowserAutomationError("任务未处于运行状态")
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step="review_before_submit",
            waiting_reason="review_before_submit",
            error_code=None,
            message="安全字段填写完成，等待用户检查并提交",
        )
    elif envelope.message_type == "message_filled":
        if task.status != "running" or task.current_step != "fill_message":
            raise BrowserAutomationError("任务未处于消息填入状态")
        draft = task.draft_payload_json or {}
        if envelope.payload.get("page_identity") != (
            draft.get("operation_page_identity") or draft.get("page_identity")
        ):
            raise BrowserAutomationError("岗位页面在消息填入期间已变化")
        filled = envelope.payload.get("filled") is True
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step=(
                "review_before_submit" if filled else "composer_unavailable"
            ),
            waiting_reason=(
                "review_before_submit" if filled else "composer_unavailable"
            ),
            error_code=None,
            message=(
                "消息已填入，等待用户确认并发送"
                if filled
                else "未找到可用消息输入框，等待用户处理"
            ),
        )
    elif envelope.message_type == "task_error":
        code = envelope.payload.get("code")
        raw_error_message = envelope.payload.get("message")
        if isinstance(raw_error_message, str) and raw_error_message:
            logger.warning(
                "Browser extension task %s reported %s: %s",
                task.id,
                code,
                clean_evidence_text(raw_error_message)[:500],
            )
        allowed_codes = {
            "content_script_error",
            "collection_error",
            "extraction_failed",
            "model_unavailable",
            "not_a_job_page",
            "page_changed",
            "session_auth_required",
            "screenshot_consent_required",
            "vision_unavailable",
        }
        if code not in allowed_codes:
            code = "collection_error"
        if code == "session_auth_required":
            current_step = "session_auth_required"
        elif code == "page_changed":
            current_step = "page_changed"
        elif code in {
            "model_unavailable",
            "screenshot_consent_required",
            "vision_unavailable",
        }:
            current_step = "vision_unavailable"
        elif code == "extraction_failed":
            current_step = "analysis_error"
        elif code == "not_a_job_page":
            current_step = "not_a_job_page"
        else:
            current_step = "collection_error"
        if task.status == "running":
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step=current_step,
                waiting_reason=current_step,
                error_code=code,
                message="岗位页面读取失败，等待用户重试",
            )
    elif envelope.message_type == "page_changed":
        next_identity = envelope.payload.get("page_identity")
        if isinstance(next_identity, str):
            await manager.invalidate_task_page_identity(
                task.id,
                envelope.tab_session_id,
                next_identity,
            )
        if task.status == "running":
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step="page_changed",
                waiting_reason="page_changed",
                error_code=None,
                message="岗位页面已变化，需要重新分析",
            )
        elif task.status == "waiting_user":
            task.current_step = "page_changed"
            task.waiting_reason = "page_changed"
            task.draft_payload_json = {}
            await append_automation_task_event(
                session=session,
                task_id=task.id,
                event_type="page_changed",
                message="岗位页面已变化，需要重新分析",
                metadata_json={},
                commit=False,
            )
            await session.commit()
    elif envelope.message_type == "submission_confirmed":
        if task.mode != "semi_auto":
            raise BrowserAutomationError("仅半自动任务可接收提交成功事件")
        if task.adapter_key not in {"boss", "mock"}:
            raise BrowserAutomationError("当前页面没有可验证的操作适配器")
        if task.status not in {"waiting_user", "succeeded"}:
            raise BrowserAutomationError("任务未处于等待提交状态")
        event_url = envelope.payload.get("url")
        if not isinstance(event_url, str):
            raise BrowserAutomationError("提交成功页面地址不一致")
        if task.job_id is None:
            raise BrowserAutomationError("任务未关联岗位")
        job = await get_job_by_id(session, task.job_id)
        if job is None:
            raise BrowserAutomationError("岗位来源地址与任务不一致")

        if task.adapter_key == "boss":
            if (
                task.status == "waiting_user"
                and task.current_step != "review_before_submit"
            ):
                raise BrowserAutomationError("任务尚未等待用户发送")
            expected_page_identity = (
                task.draft_payload_json or {}
            ).get("operation_page_identity") or (
                task.draft_payload_json or {}
            ).get("page_identity")
            if (
                envelope.payload.get("page_identity")
                != expected_page_identity
            ):
                raise BrowserAutomationError("提交成功岗位身份不一致")
            if (
                job.source_platform != "boss"
                or not _task_target_matches("boss", task.target_url, event_url)
                or not _task_target_matches(
                    "boss",
                    task.target_url,
                    job.source_url,
                )
            ):
                raise BrowserAutomationError("岗位来源地址与任务不一致")
            application_url = normalize_source_url(job.source_url)
            stable_identity = boss_page_identity(application_url)
            channel = "boss-extension"
            idempotency_key = (
                f"automation-task:{task.id}:{stable_identity}"
            )
        else:
            if (
                _normalized_local_target(event_url)
                != _normalized_local_target(task.target_url)
            ):
                raise BrowserAutomationError("提交成功页面地址不一致")
            if (
                _normalized_local_target(job.source_url)
                != _normalized_local_target(task.target_url)
            ):
                raise BrowserAutomationError("岗位来源地址与任务不一致")
            application_url = task.target_url
            channel = "mock-extension"
            idempotency_key = f"automation-task:{task.id}:submission"

        await create_confirmed_application(
            session,
            resume_id=task.resume_id,
            job_id=task.job_id,
            source="semi_auto",
            channel=channel,
            applied_at=datetime.now(timezone.utc),
            idempotency_key=idempotency_key,
            application_url=application_url,
        )
        if task.status == "waiting_user":
            task.success_count = 1
            await transition_automation_task(
                session=session,
                task=task,
                new_status="succeeded",
                current_step="submission_confirmed",
                waiting_reason=None,
                error_code=None,
                message="已确认申请提交成功",
            )
    elif envelope.message_type in {"tab_unavailable", "tab_revoked"}:
        if task.status == "running":
            reported_reason = envelope.payload.get("reason")
            safe_reason = (
                reported_reason
                if reported_reason in {
                    "login_required",
                    "captcha_required",
                    "job_fields_unavailable",
                    "unsupported_page",
                    "unsupported_navigation",
                    "adapter_mismatch",
                }
                else "tab_unavailable"
            )
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step=safe_reason,
                waiting_reason=safe_reason,
                error_code=None,
                message="授权标签页不可用，任务已暂停",
            )
