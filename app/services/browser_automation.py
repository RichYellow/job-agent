from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    ApplicationAnswerProfile,
    ApplicationTask,
    Resume,
)
from app.repositories.answer_profile import list_answer_profiles
from app.repositories.automation_task import (
    append_automation_task_event,
    get_automation_task_by_id,
    transition_automation_task,
)
from app.repositories.job import get_job_by_id
from app.repositories.resume import get_resume_by_id
from app.schemas.browser_extension import ProtocolEnvelope
from app.services.browser_session import (
    BrowserSessionManager,
    InvalidSessionToken,
)
from app.services.application_submission import (
    create_confirmed_application,
)


class BrowserAutomationError(ValueError):
    """Raised when a browser task cannot proceed safely."""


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
    if (
        _normalized_local_target(task.target_url)
        != _normalized_local_target(tab.url)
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
    task = await transition_automation_task(
        session=session,
        task=task,
        new_status="running",
        current_step="inspect_form",
        waiting_reason=None,
        error_code=None,
        message="浏览器开始识别申请表单",
    )
    try:
        await manager.send_command(
            "inspect_form",
            task.id,
            {
                "target_url": task.target_url,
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
    if (
        _normalized_local_target(task.target_url)
        != _normalized_local_target(tab.url)
    ):
        raise BrowserAutomationError("任务地址与授权页面不一致")

    if envelope.message_type == "form_inspected":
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
    elif envelope.message_type == "submission_confirmed":
        if task.mode != "semi_auto":
            raise BrowserAutomationError("仅半自动任务可接收提交成功事件")
        if task.status not in {"waiting_user", "succeeded"}:
            raise BrowserAutomationError("任务未处于等待提交状态")
        event_url = envelope.payload.get("url")
        if (
            not isinstance(event_url, str)
            or _normalized_local_target(event_url)
            != _normalized_local_target(task.target_url)
        ):
            raise BrowserAutomationError("提交成功页面地址不一致")
        if task.job_id is None:
            raise BrowserAutomationError("任务未关联岗位")
        job = await get_job_by_id(session, task.job_id)
        if (
            job is None
            or _normalized_local_target(job.source_url)
            != _normalized_local_target(task.target_url)
        ):
            raise BrowserAutomationError("岗位来源地址与任务不一致")

        await create_confirmed_application(
            session,
            resume_id=task.resume_id,
            job_id=task.job_id,
            source="semi_auto",
            channel="mock-extension",
            applied_at=datetime.now(timezone.utc),
            idempotency_key=(
                f"automation-task:{task.id}:submission"
            ),
            application_url=task.target_url,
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
            await transition_automation_task(
                session=session,
                task=task,
                new_status="waiting_user",
                current_step="browser_connection",
                waiting_reason="tab_unavailable",
                error_code=None,
                message="授权标签页不可用，任务已暂停",
            )
