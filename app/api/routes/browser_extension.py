from collections.abc import Awaitable, Callable

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.browser_extension import (
    AuthorizedTabState,
    BrowserConnectionStatus,
    BrowserResumeOption,
    PairingChallenge,
    PairingRequest,
    PairingResponse,
    ProtocolEnvelope,
)
from app.services.browser_session import (
    BrowserSessionManager,
    InvalidSessionToken,
    PairingCodeError,
    browser_session_manager,
)
from app.database.session import AsyncSessionLocal, get_db
from app.repositories.automation_task import (
    pause_running_tasks_for_browser_loss,
)
from app.repositories.resume import list_resumes
from app.services.browser_automation import handle_browser_event


router = APIRouter(
    prefix="/api/browser-extension",
    tags=["browser-extension"],
)

MAX_EXTENSION_MESSAGE_BYTES = 64 * 1024
LOOPBACK_CLIENTS = {"127.0.0.1", "::1", "testclient"}
BrowserEventDispatcher = Callable[
    [ProtocolEnvelope, BrowserSessionManager],
    Awaitable[None],
]
BrowserDisconnectHandler = Callable[[], Awaitable[None]]


def get_browser_session_manager() -> BrowserSessionManager:
    return browser_session_manager


async def dispatch_browser_event(
    envelope: ProtocolEnvelope,
    manager: BrowserSessionManager,
) -> None:
    async with AsyncSessionLocal() as session:
        await handle_browser_event(session, envelope, manager)


async def pause_tasks_after_browser_disconnect() -> None:
    async with AsyncSessionLocal() as session:
        await pause_running_tasks_for_browser_loss(
            session,
            "browser_disconnected",
        )


def get_browser_event_dispatcher() -> BrowserEventDispatcher:
    return dispatch_browser_event


def get_browser_disconnect_handler() -> BrowserDisconnectHandler:
    return pause_tasks_after_browser_disconnect


def require_loopback_request(request: Request) -> None:
    client_host = request.client.host if request.client else None
    if client_host not in LOOPBACK_CLIENTS:
        raise HTTPException(status_code=403, detail="仅允许本机访问")


@router.post(
    "/pairing-code",
    response_model=PairingChallenge,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_loopback_request)],
)
async def create_pairing_code(
    manager: BrowserSessionManager = Depends(get_browser_session_manager),
) -> PairingChallenge:
    return await manager.issue_pairing_code()


@router.post(
    "/pair",
    response_model=PairingResponse,
    dependencies=[Depends(require_loopback_request)],
)
async def pair_extension(
    request: PairingRequest,
    manager: BrowserSessionManager = Depends(get_browser_session_manager),
) -> PairingResponse:
    try:
        token = await manager.redeem_pairing_code(request.code)
        expires_at = await manager.get_token_expiry(token)
    except PairingCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PairingResponse(token=token, expires_at=expires_at)


@router.get(
    "/status",
    response_model=BrowserConnectionStatus,
    dependencies=[Depends(require_loopback_request)],
)
async def browser_extension_status(
    manager: BrowserSessionManager = Depends(get_browser_session_manager),
) -> BrowserConnectionStatus:
    return await manager.get_status()


@router.get(
    "/resume-options",
    response_model=list[BrowserResumeOption],
    dependencies=[Depends(require_loopback_request)],
)
async def browser_resume_options(
    session: AsyncSession = Depends(get_db),
) -> list[BrowserResumeOption]:
    resumes = await list_resumes(session)
    return [
        BrowserResumeOption(
            id=resume.id,
            resume_name=resume.resume_name,
            target_position=resume.target_position,
            is_default=resume.is_default,
        )
        for resume in resumes
    ]


@router.websocket("/ws")
async def browser_extension_websocket(
    websocket: WebSocket,
    token: str,
    manager: BrowserSessionManager = Depends(get_browser_session_manager),
    event_dispatcher: BrowserEventDispatcher = Depends(
        get_browser_event_dispatcher
    ),
    disconnect_handler: BrowserDisconnectHandler = Depends(
        get_browser_disconnect_handler
    ),
) -> None:
    origin = websocket.headers.get("origin")
    if origin and not origin.startswith("chrome-extension://"):
        await websocket.close(code=1008, reason="不允许的扩展来源")
        return
    if not await manager.validate_session_token(token):
        await websocket.close(code=1008, reason="无效的会话令牌")
        return

    await websocket.accept()
    try:
        connection_id = await manager.attach_connection(token, websocket)
    except InvalidSessionToken:
        await websocket.close(code=1008, reason="无效的会话令牌")
        return

    try:
        while True:
            raw_message = await websocket.receive_text()
            if len(raw_message.encode("utf-8")) > MAX_EXTENSION_MESSAGE_BYTES:
                await websocket.close(code=1009, reason="扩展消息过大")
                return
            try:
                envelope = ProtocolEnvelope.model_validate_json(raw_message)
            except ValidationError:
                await websocket.close(code=1003, reason="扩展消息格式无效")
                return

            is_new = await manager.register_message_id(
                envelope.message_id
            )
            if is_new:
                if envelope.message_type == "heartbeat":
                    await manager.record_heartbeat(envelope.timestamp)
                elif envelope.message_type == "tab_authorized":
                    if not envelope.tab_session_id:
                        await websocket.close(
                            code=1003,
                            reason="授权消息缺少标签页会话",
                        )
                        return
                    try:
                        tab = AuthorizedTabState(
                            tab_session_id=envelope.tab_session_id,
                            tab_id=envelope.payload["tab_id"],
                            url=envelope.payload["url"],
                            title=envelope.payload["title"],
                            collector_key=envelope.payload.get(
                                "collector_key"
                            ),
                            adapter_key=envelope.payload.get("adapter_key"),
                            authorized_at=envelope.timestamp,
                        )
                    except (KeyError, ValidationError):
                        await websocket.close(
                            code=1003,
                            reason="授权消息格式无效",
                        )
                        return
                    await manager.authorize_tab(tab)
                else:
                    await event_dispatcher(envelope, manager)

            await manager.send_command(
                message_type="ack",
                task_id=envelope.task_id,
                payload={"message_id": envelope.message_id},
            )
    except WebSocketDisconnect:
        pass
    finally:
        detached_active_connection = await manager.detach_connection(
            connection_id
        )
        if detached_active_connection:
            await disconnect_handler()
