from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    ACTIVE_TASK_STATUSES,
    ApplicationTask,
    ApplicationTaskEvent,
)


class ActiveAutomationTaskError(Exception):
    """Raised when an application already has an active task."""


class AutomationTaskTransitionError(Exception):
    """Raised when a requested state transition is invalid."""


ALLOWED_TRANSITIONS = {
    "draft": {"ready", "cancelled"},
    "ready": {"running", "cancelled"},
    "running": {
        "waiting_user",
        "succeeded",
        "failed",
        "cancelled",
    },
    "waiting_user": {
        "running",
        "succeeded",
        "skipped",
        "cancelled",
    },
    "succeeded": set(),
    "failed": set(),
    "skipped": set(),
    "cancelled": set(),
}

SECRET_METADATA_KEYS = {"api_key", "token", "cookie", "secret"}
TERMINAL_TASK_STATUSES = ("succeeded", "failed", "skipped", "cancelled")
USELESS_EVENT_MESSAGES = (
    "岗位页面读取失败，等待用户重试",
    "岗位页面已变化，需要重新分析",
)
RETRY_FAILED_TASK_STEPS = (
    "analysis_error",
    "collection_error",
    "not_a_job_page",
    "page_changed",
    "session_auth_required",
    "vision_unavailable",
)


async def get_active_task_for_target(
    session: AsyncSession,
    resume_id: int,
    job_id: int | None,
    mode: str,
) -> ApplicationTask | None:
    if job_id is None:
        return None
    result = await session.execute(
        select(ApplicationTask).where(
            ApplicationTask.resume_id == resume_id,
            ApplicationTask.job_id == job_id,
            ApplicationTask.mode == mode,
            ApplicationTask.status.in_(ACTIVE_TASK_STATUSES),
        )
    )
    return result.scalar_one_or_none()


async def supersede_active_tasks_for_target(
    session: AsyncSession,
    *,
    resume_id: int,
    job_id: int,
    mode: str,
    replacement_task_id: int,
) -> list[int]:
    """Cancel older active tasks when a new task resolves the same job."""

    result = await session.execute(
        select(ApplicationTask).where(
            ApplicationTask.resume_id == resume_id,
            ApplicationTask.job_id == job_id,
            ApplicationTask.mode == mode,
            ApplicationTask.status.in_(ACTIVE_TASK_STATUSES),
            ApplicationTask.id != replacement_task_id,
        )
    )
    superseded_ids: list[int] = []
    for existing in result.scalars().all():
        await transition_automation_task(
            session=session,
            task=existing,
            new_status="cancelled",
            current_step="superseded",
            waiting_reason=None,
            error_code=None,
            message="该岗位已由新的分析任务接续",
        )
        superseded_ids.append(existing.id)
    return superseded_ids


async def create_automation_task(
    session: AsyncSession,
    mode: str,
    resume_id: int,
    job_id: int | None,
    target_url: str | None,
    adapter_key: str | None,
    constraints_json: dict,
    max_submissions: int | None,
    collector_key: str | None = None,
) -> ApplicationTask:
    existing = await get_active_task_for_target(
        session,
        resume_id,
        job_id,
        mode,
    )
    if existing is not None:
        raise ActiveAutomationTaskError

    effective_collector_key = collector_key or adapter_key
    task = ApplicationTask(
        mode=mode,
        resume_id=resume_id,
        job_id=job_id,
        status=("ready" if target_url or effective_collector_key else "draft"),
        target_url=target_url,
        collector_key=effective_collector_key,
        adapter_key=adapter_key,
        constraints_json=constraints_json,
        max_submissions=max_submissions,
    )
    session.add(task)

    try:
        await session.flush()

    except IntegrityError as exc:
        await session.rollback()

        existing = await get_active_task_for_target(
            session,
            resume_id,
            job_id,
            mode,
        )
        if existing is not None:
            raise ActiveAutomationTaskError from exc

        raise

    try:
        session.add(
            ApplicationTaskEvent(
                task_id=task.id,
                sequence=1,
                event_type="task_created",
                message="投递自动化任务已创建",
                metadata_json={"status": task.status, "mode": mode},
            )
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    await session.refresh(task)
    return task


async def get_automation_task_by_id(
    session: AsyncSession,
    task_id: int,
) -> ApplicationTask | None:
    result = await session.execute(
        select(ApplicationTask).where(
            ApplicationTask.id == task_id
        )
    )
    return result.scalar_one_or_none()


async def list_automation_tasks(
    session: AsyncSession,
    include_terminal: bool = False,
) -> list[ApplicationTask]:
    statement = select(ApplicationTask)
    if not include_terminal:
        statement = statement.where(
            ApplicationTask.status.in_(ACTIVE_TASK_STATUSES)
        )
    result = await session.execute(
        statement.order_by(ApplicationTask.updated_at.desc())
    )
    return list(result.scalars().all())


async def list_automation_tasks_page(
    session: AsyncSession,
    *,
    include_terminal: bool,
    page: int,
    page_size: int,
) -> tuple[list[ApplicationTask], int]:
    filters = []
    if not include_terminal:
        filters.append(ApplicationTask.status.in_(ACTIVE_TASK_STATUSES))

    count_statement = select(func.count()).select_from(ApplicationTask)
    statement = select(ApplicationTask)
    if filters:
        count_statement = count_statement.where(*filters)
        statement = statement.where(*filters)

    total = int((await session.scalar(count_statement)) or 0)
    result = await session.execute(
        statement
        .order_by(
            ApplicationTask.updated_at.desc(),
            ApplicationTask.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(result.scalars().all()), total


def redact_event_metadata(value):
    if isinstance(value, dict):
        return {
            key: (
                "[REDACTED]"
                if key.lower() in SECRET_METADATA_KEYS
                else redact_event_metadata(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_event_metadata(item) for item in value]
    return value


async def list_automation_task_events(
    session: AsyncSession,
    task_id: int,
) -> list[ApplicationTaskEvent]:
    result = await session.execute(
        select(ApplicationTaskEvent)
        .where(ApplicationTaskEvent.task_id == task_id)
        .order_by(ApplicationTaskEvent.sequence.asc())
    )
    return list(result.scalars().all())


async def clear_useless_automation_records(
    session: AsyncSession,
) -> tuple[int, int, int]:
    """Remove retry noise and failed tasks that never resolved a real job."""

    terminal_task_ids = select(ApplicationTask.id).where(
        ApplicationTask.status.in_(TERMINAL_TASK_STATUSES)
    )
    useless_event_filter = ApplicationTaskEvent.message.in_(
        USELESS_EVENT_MESSAGES
    )
    latest_meaningful_event_ids = (
        select(func.max(ApplicationTaskEvent.id))
        .where(
            ApplicationTaskEvent.task_id.in_(terminal_task_ids),
            func.coalesce(ApplicationTaskEvent.message, "").not_in(
                USELESS_EVENT_MESSAGES
            ),
        )
        .group_by(ApplicationTaskEvent.task_id)
    )
    cleanup_filter = (
        useless_event_filter
        | (
            ApplicationTaskEvent.task_id.in_(terminal_task_ids)
            & ApplicationTaskEvent.id.not_in(
                latest_meaningful_event_ids
            )
        )
    )
    unresolved_tasks = list(
        (
            await session.execute(
                select(ApplicationTask).where(
                    ApplicationTask.mode == "semi_auto",
                    ApplicationTask.job_id.is_(None),
                    (
                        ApplicationTask.status.in_(TERMINAL_TASK_STATUSES)
                        | (
                            (ApplicationTask.status == "waiting_user")
                            & ApplicationTask.current_step.in_(
                                RETRY_FAILED_TASK_STEPS
                            )
                        )
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    unresolved_task_ids = [task.id for task in unresolved_tasks]
    if unresolved_task_ids:
        cleanup_filter = cleanup_filter | (
            ApplicationTaskEvent.task_id.in_(unresolved_task_ids)
        )
    deleted_events = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(ApplicationTaskEvent)
                .where(cleanup_filter)
            )
        )
        or 0
    )
    affected_tasks = int(
        (
            await session.scalar(
                select(func.count(func.distinct(ApplicationTaskEvent.task_id)))
                .where(cleanup_filter)
            )
        )
        or 0
    )
    if deleted_events:
        await session.execute(
            delete(ApplicationTaskEvent).where(cleanup_filter)
        )
    if unresolved_task_ids:
        await session.execute(
            delete(ApplicationTask).where(
                ApplicationTask.id.in_(unresolved_task_ids)
            )
        )
    if deleted_events or unresolved_task_ids:
        await session.commit()
    return (
        deleted_events,
        affected_tasks,
        len(unresolved_task_ids),
    )


async def append_automation_task_event(
    session: AsyncSession,
    task_id: int,
    event_type: str,
    message: str | None,
    metadata_json: dict,
    *,
    commit: bool = True,
) -> ApplicationTaskEvent:
    sequence_result = await session.execute(
        select(func.max(ApplicationTaskEvent.sequence)).where(
            ApplicationTaskEvent.task_id == task_id
        )
    )
    event = ApplicationTaskEvent(
        task_id=task_id,
        sequence=(sequence_result.scalar_one() or 0) + 1,
        event_type=event_type,
        message=message,
        metadata_json=redact_event_metadata(metadata_json),
    )
    session.add(event)
    if commit:
        await session.commit()
        await session.refresh(event)
    return event


async def transition_automation_task(
    session: AsyncSession,
    task: ApplicationTask,
    new_status: str,
    current_step: str | None,
    waiting_reason: str | None,
    error_code: str | None,
    message: str | None,
) -> ApplicationTask:
    if new_status not in ALLOWED_TRANSITIONS[task.status]:
        raise AutomationTaskTransitionError(
            f"不能从 {task.status} 转换到 {new_status}"
        )
    if (
        new_status == "ready"
        and not task.target_url
        and not task.adapter_key
    ):
        raise AutomationTaskTransitionError(
            "任务缺少目标投递地址，不能进入就绪状态"
        )
    if new_status == "waiting_user" and not waiting_reason:
        raise AutomationTaskTransitionError(
            "等待或受阻状态必须提供原因"
        )

    previous_status = task.status
    task.status = new_status
    task.current_step = current_step
    task.waiting_reason = (
        waiting_reason
        if new_status == "waiting_user"
        else None
    )
    task.error_code = (
        error_code
        if new_status in {"failed", "waiting_user"}
        else None
    )

    await append_automation_task_event(
        session=session,
        task_id=task.id,
        event_type="status_changed",
        message=message,
        metadata_json={
            "from_status": previous_status,
            "to_status": new_status,
            "waiting_reason": task.waiting_reason,
            "error_code": task.error_code,
        },
        commit=False,
    )
    await session.commit()
    await session.refresh(task)
    return task


async def pause_running_tasks_for_browser_loss(
    session: AsyncSession,
    reason: str,
) -> list[int]:
    result = await session.execute(
        select(ApplicationTask).where(
            ApplicationTask.mode == "semi_auto",
            ApplicationTask.status == "running",
        )
    )
    tasks = list(result.scalars().all())
    paused_ids: list[int] = []
    for task in tasks:
        await transition_automation_task(
            session=session,
            task=task,
            new_status="waiting_user",
            current_step="browser_connection",
            waiting_reason=reason,
            error_code=None,
            message="浏览器连接中断，任务已暂停",
        )
        paused_ids.append(task.id)
    return paused_ids
