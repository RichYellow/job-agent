from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.automation_task import (
    ActiveAutomationTaskError,
    AutomationTaskTransitionError,
    clear_useless_automation_records,
    create_automation_task,
    get_automation_task_by_id,
    list_automation_tasks,
    list_automation_tasks_page,
    list_automation_task_events,
    transition_automation_task,
)
from app.repositories.job import get_job_by_id
from app.repositories.resume import get_resume_by_id
from app.schemas.automation_task import (
    AutomationTaskAction,
    AutomationTaskCreate,
    AutomationEventCleanupResponse,
    AutomationTaskEventResponse,
    AutomationTaskPage,
    AutomationTaskResponse,
)
from app.api.dependencies import get_browser_session_manager
from app.services.browser_automation import (
    BrowserAutomationError,
    create_current_job_model_client,
    confirm_universal_job_for_task,
    fill_message_for_task,
    generate_message_for_task,
    boss_page_identity,
    retry_universal_collection_for_task,
    start_semi_auto_task,
)
from app.services.browser_session import BrowserSessionManager


router = APIRouter(tags=["automation-tasks"])


@router.post(
    "/api/automation-tasks",
    response_model=AutomationTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_automation_task_endpoint(
    request: AutomationTaskCreate,
    session: AsyncSession = Depends(get_db),
) -> AutomationTaskResponse:
    if request.adapter_key == "boss" and boss_page_identity(request.target_url) is None:
        raise HTTPException(
            status_code=422,
            detail="BOSS 半自动任务必须使用受支持的 HTTPS 具体岗位页",
        )
    resume = await get_resume_by_id(
        session,
        request.resume_id,
    )
    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    job = None
    if request.job_id is not None:
        job = await get_job_by_id(session, request.job_id)
        if job is None:
            raise HTTPException(
                status_code=404,
                detail="岗位不存在",
            )

    target_url = request.target_url
    if target_url is None and job is not None:
        target_url = job.source_url

    try:
        task = await create_automation_task(
            session=session,
            mode=request.mode,
            resume_id=request.resume_id,
            job_id=request.job_id,
            target_url=target_url,
            collector_key=request.collector_key,
            adapter_key=request.adapter_key,
            constraints_json=request.constraints.model_dump(
                exclude_defaults=True
            ),
            max_submissions=request.max_submissions,
        )
    except ActiveAutomationTaskError as exc:
        raise HTTPException(
            status_code=409,
            detail="该简历和岗位已有进行中的自动化任务",
        ) from exc

    return AutomationTaskResponse.model_validate(task)


@router.get(
    "/api/automation-tasks",
    response_model=list[AutomationTaskResponse],
)
async def list_automation_tasks_endpoint(
    include_terminal: bool = Query(default=False),
    session: AsyncSession = Depends(get_db),
) -> list[AutomationTaskResponse]:
    tasks = await list_automation_tasks(
        session,
        include_terminal=include_terminal,
    )
    return [
        AutomationTaskResponse.model_validate(task)
        for task in tasks
    ]


@router.get(
    "/api/automation-tasks/page",
    response_model=AutomationTaskPage,
)
async def list_automation_tasks_page_endpoint(
    include_terminal: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    session: AsyncSession = Depends(get_db),
) -> AutomationTaskPage:
    tasks, total = await list_automation_tasks_page(
        session,
        include_terminal=include_terminal,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    return AutomationTaskPage(
        items=[
            AutomationTaskResponse.model_validate(task)
            for task in tasks
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "/api/automation-tasks/events/cleanup",
    response_model=AutomationEventCleanupResponse,
)
async def clear_automation_task_events_endpoint(
    session: AsyncSession = Depends(get_db),
) -> AutomationEventCleanupResponse:
    (
        deleted_events,
        affected_tasks,
        deleted_tasks,
    ) = await clear_useless_automation_records(session)
    return AutomationEventCleanupResponse(
        deleted_events=deleted_events,
        affected_tasks=affected_tasks,
        deleted_tasks=deleted_tasks,
    )


@router.get(
    "/api/automation-tasks/{task_id}",
    response_model=AutomationTaskResponse,
)
async def get_automation_task_endpoint(
    task_id: int,
    session: AsyncSession = Depends(get_db),
) -> AutomationTaskResponse:
    task = await get_automation_task_by_id(session, task_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail="自动化任务不存在",
        )
    return AutomationTaskResponse.model_validate(task)


@router.get(
    "/api/automation-tasks/{task_id}/events",
    response_model=list[AutomationTaskEventResponse],
)
async def list_automation_task_events_endpoint(
    task_id: int,
    session: AsyncSession = Depends(get_db),
) -> list[AutomationTaskEventResponse]:
    task = await get_automation_task_by_id(session, task_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail="自动化任务不存在",
        )
    events = await list_automation_task_events(session, task_id)
    return [
        AutomationTaskEventResponse.model_validate(event)
        for event in events
    ]


@router.post(
    "/api/automation-tasks/{task_id}/actions",
    response_model=AutomationTaskResponse,
)
async def automation_task_action_endpoint(
    task_id: int,
    request: AutomationTaskAction,
    session: AsyncSession = Depends(get_db),
    browser_manager: BrowserSessionManager = Depends(
        get_browser_session_manager
    ),
) -> AutomationTaskResponse:
    task = await get_automation_task_by_id(session, task_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail="自动化任务不存在",
        )
    try:
        if request.action == "start":
            if task.status not in {"draft", "ready"}:
                raise AutomationTaskTransitionError(
                    "只有草稿或就绪任务可以启动"
                )
            if task.mode == "semi_auto":
                task = await start_semi_auto_task(
                    session,
                    task,
                    browser_manager,
                )
            else:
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
                    current_step="starting",
                    waiting_reason=None,
                    error_code=None,
                    message="任务已启动",
                )
        elif request.action == "continue":
            if task.status != "waiting_user":
                raise AutomationTaskTransitionError(
                    "只有等待用户处理的任务可以继续"
                )
            if (
                task.mode == "semi_auto"
                and (task.collector_key or task.adapter_key) == "universal"
                and task.current_step in {
                    "analysis_error",
                    "collection_error",
                    "not_a_job_page",
                    "page_changed",
                    "vision_unavailable",
                }
            ):
                task = await retry_universal_collection_for_task(
                    session,
                    task,
                    browser_manager,
                )
            else:
                task = await transition_automation_task(
                    session=session,
                    task=task,
                    new_status="running",
                    current_step="resuming",
                    waiting_reason=None,
                    error_code=None,
                    message="用户已处理，任务继续",
                )
        elif request.action == "skip":
            if task.status != "waiting_user":
                raise AutomationTaskTransitionError(
                    "只有等待用户处理的任务可以跳过"
                )
            task = await transition_automation_task(
                session=session,
                task=task,
                new_status="skipped",
                current_step="skipped",
                waiting_reason=None,
                error_code=None,
                message="用户已跳过当前任务",
            )
        elif request.action == "generate_message":
            if task.mode == "full_auto":
                raise BrowserAutomationError("全自动任务不允许人工覆盖")
            model_client = await create_current_job_model_client(session)
            task = await generate_message_for_task(
                session,
                task,
                model_client,
            )
        elif request.action == "fill_message":
            task = await fill_message_for_task(
                session,
                task,
                browser_manager,
                request.message or "",
            )
        elif request.action == "confirm_job":
            model_client = await create_current_job_model_client(session)
            if request.job_fields is None:
                raise HTTPException(
                    status_code=422,
                    detail="确认岗位分析需要岗位字段",
                )
            task = await confirm_universal_job_for_task(
                session,
                task,
                request.job_fields,
                model_client,
                manager=browser_manager,
            )
        else:
            task = await transition_automation_task(
                session=session,
                task=task,
                new_status="cancelled",
                current_step="cancelled",
                waiting_reason=None,
                error_code=None,
                message="用户已终止任务",
            )
    except AutomationTaskTransitionError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc
    except BrowserAutomationError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc
    return AutomationTaskResponse.model_validate(task)
