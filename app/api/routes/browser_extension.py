from collections.abc import Awaitable, Callable
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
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
from app.repositories.model_config import (
    get_default_model_config,
    is_screenshot_upload_allowed,
)
from app.schemas.universal_job import (
    UniversalExtractionResponse,
    UniversalPageEvidence,
)
from app.services.browser_automation import (
    BrowserAutomationError,
    create_current_job_model_client,
    handle_browser_event,
)
from app.services.llm_client import LLMClientError, OpenAICompatibleClient
from app.services.universal_job_extraction import (
    UniversalJobExtractionError,
    extract_deterministic_job,
    extract_universal_job,
    universal_page_identity,
)


router = APIRouter(
    prefix="/api/browser-extension",
    tags=["browser-extension"],
)

MAX_EXTENSION_MESSAGE_BYTES = 64 * 1024
MAX_EVIDENCE_JSON_BYTES = 500_000
MAX_SCREENSHOT_BYTES = 1_572_864
ALLOWED_SCREENSHOT_TYPES = {"image/png", "image/jpeg", "image/webp"}
LOOPBACK_CLIENTS = {"127.0.0.1", "::1", "testclient"}
BrowserEventDispatcher = Callable[
    [ProtocolEnvelope, BrowserSessionManager],
    Awaitable[None],
]
BrowserDisconnectHandler = Callable[[], Awaitable[None]]
UniversalJobClientFactory = Callable[
    [AsyncSession],
    Awaitable[OpenAICompatibleClient],
]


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


def get_universal_job_client_factory() -> UniversalJobClientFactory:
    return create_current_job_model_client


def require_loopback_request(request: Request) -> None:
    client_host = request.client.host if request.client else None
    if client_host not in LOOPBACK_CLIENTS:
        raise HTTPException(status_code=403, detail="仅允许本机访问")


def _normalized_page_url(url: str) -> tuple[str, str, str, str]:
    parsed = urlsplit(url)
    tracking = {"fbclid", "gclid", "msclkid", "yclid", "mc_cid", "mc_eid"}
    query_parts = [
        item
        for item in parsed.query.split("&")
        if item
        and not item.split("=", 1)[0].casefold().startswith("utm_")
        and item.split("=", 1)[0].casefold() not in tracking
    ]
    query_parts.sort()
    return (
        parsed.scheme.casefold(),
        (parsed.hostname or "").casefold(),
        parsed.path or "/",
        "&".join(query_parts),
    )


async def _read_bounded_screenshot(upload: UploadFile) -> bytes:
    if upload.content_type not in ALLOWED_SCREENSHOT_TYPES:
        raise HTTPException(status_code=415, detail="不支持的截图格式")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_SCREENSHOT_BYTES:
            raise HTTPException(status_code=413, detail="截图超过 1.5 MB")
        chunks.append(chunk)
    await upload.close()
    return b"".join(chunks)


@router.post(
    "/job-extraction",
    response_model=UniversalExtractionResponse,
    dependencies=[Depends(require_loopback_request)],
)
async def extract_authorized_job_page(
    task_id: Annotated[int, Form(gt=0)],
    tab_session_id: Annotated[str, Form(min_length=1, max_length=100)],
    page_identity: Annotated[str, Form(min_length=1, max_length=100)],
    evidence_json: Annotated[str, Form(min_length=1)],
    screenshot: Annotated[UploadFile | None, File()] = None,
    authorization: Annotated[str | None, Header()] = None,
    session: AsyncSession = Depends(get_db),
    manager: BrowserSessionManager = Depends(get_browser_session_manager),
    client_factory: UniversalJobClientFactory = Depends(
        get_universal_job_client_factory
    ),
) -> UniversalExtractionResponse:
    del task_id
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="浏览器会话令牌无效")
    token = authorization.removeprefix("Bearer ").strip()
    if not token or not await manager.validate_active_token(token):
        raise HTTPException(status_code=401, detail="浏览器会话令牌无效")
    authorized_tab = await manager.get_authorized_tab()
    if (
        authorized_tab is None
        or authorized_tab.collector_key != "universal"
        or authorized_tab.tab_session_id != tab_session_id
    ):
        raise HTTPException(status_code=409, detail="当前授权标签页已变化")
    if len(evidence_json.encode("utf-8")) > MAX_EVIDENCE_JSON_BYTES:
        raise HTTPException(status_code=413, detail="页面证据过长")
    try:
        evidence = UniversalPageEvidence.model_validate_json(evidence_json)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="页面证据格式无效") from exc
    if _normalized_page_url(evidence.source_url) != _normalized_page_url(
        authorized_tab.url
    ):
        raise HTTPException(status_code=409, detail="页面地址与授权标签页不一致")
    if page_identity != universal_page_identity(evidence):
        raise HTTPException(status_code=409, detail="页面身份已变化")

    screenshot_bytes = None
    if screenshot is not None:
        model_config = await get_default_model_config(session)
        if model_config is None or not is_screenshot_upload_allowed(model_config):
            raise HTTPException(status_code=403, detail="当前模型接口未获截图上传授权")
        screenshot_bytes = await _read_bounded_screenshot(screenshot)

    deterministic = extract_deterministic_job(evidence)
    trace: dict[str, bool] = {}
    try:
        if deterministic is not None:
            extraction = deterministic
        else:
            model_client = await client_factory(session)
            extraction = await extract_universal_job(
                evidence,
                screenshot_bytes,
                model_client,
                screenshot_mime_type=(
                    screenshot.content_type if screenshot is not None else "image/jpeg"
                ),
                trace=trace,
            )
    except BrowserAutomationError as exc:
        raise HTTPException(status_code=409, detail="模型配置不可用") from exc
    except UniversalJobExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LLMClientError as exc:
        raise HTTPException(status_code=502, detail="模型岗位抽取失败") from exc

    requires_confirmation = [
        name
        for name, field in extraction.field_evidence.items()
        if field.confidence in {"inferred", "missing"}
    ]
    return UniversalExtractionResponse(
        extraction=extraction,
        source_url=evidence.source_url,
        captured_at=evidence.captured_at,
        collector_version=evidence.collector_version,
        extraction_mode=(
            "deterministic"
            if deterministic is not None
            else (
                "vision"
                if trace.get("used_vision", False)
                else (
                    "text_fallback"
                    if trace.get("used_text_fallback", False)
                    else "text_model"
                )
            )
        ),
        used_vision=trace.get("used_vision", False),
        used_text_fallback=trace.get("used_text_fallback", False),
        requires_confirmation=requires_confirmation,
    )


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
