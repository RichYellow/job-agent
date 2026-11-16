import hashlib
import logging
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from collections.abc import Awaitable, Callable
from typing import Annotated
from urllib.parse import parse_qsl, urlsplit

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_browser_session_manager
from app.core.logging_context import bind_log_context
from app.schemas.browser_extension import (
    AuthorizedTabState,
    BrowserConnectionStatus,
    BrowserResumeOption,
    PairingChallenge,
    PairingRequest,
    PairingResponse,
    PageIdentityChange,
    ProtocolEnvelope,
)
from app.services.browser_session import (
    BrowserSessionManager,
    InvalidSessionToken,
    PairingCodeError,
)
from app.database.session import AsyncSessionLocal, get_db
from app.repositories.automation_task import (
    get_automation_task_by_id,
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


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/browser-extension",
    tags=["browser-extension"],
)

MAX_EXTENSION_MESSAGE_BYTES = 64 * 1024
MAX_EVIDENCE_JSON_BYTES = 500_000
MAX_SCREENSHOT_BYTES = 1_572_864
MAX_EXTRACTION_REQUEST_BYTES = (
    MAX_EVIDENCE_JSON_BYTES + MAX_SCREENSHOT_BYTES + 128 * 1024
)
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

async def dispatch_browser_event(
    envelope: ProtocolEnvelope,
    manager: BrowserSessionManager,
) -> None:
    with bind_log_context(
        task_id=envelope.task_id,
        protocol_message_id=envelope.message_id,
    ):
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
    site_tracking = (
        {"s", "t", "req"}
        if (parsed.hostname or "").casefold() == "jobs.51job.com"
        else set()
    )
    tracking = {
        "fbclid",
        "gclid",
        "msclkid",
        "yclid",
        "mc_cid",
        "mc_eid",
        "securityid",
        "_security_check",
    } | site_tracking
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


@dataclass(frozen=True)
class ExtractionRequestParts:
    task_id: int
    tab_session_id: str
    page_identity: str
    evidence_json: str
    screenshot: bytes | None
    screenshot_content_type: str | None


async def _read_bounded_request_body(request: Request) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_EXTRACTION_REQUEST_BYTES:
            raise HTTPException(status_code=413, detail="岗位提取请求过长")
        chunks.append(chunk)
    return b"".join(chunks)


def _decode_form_text(name: str, payload: bytes) -> str:
    limit = MAX_EVIDENCE_JSON_BYTES if name == "evidence_json" else 1_000
    if len(payload) > limit:
        raise HTTPException(status_code=413, detail="页面证据过长")
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="岗位提取表单编码无效") from exc


async def _parse_extraction_request(request: Request) -> ExtractionRequestParts:
    body = await _read_bounded_request_body(request)
    content_type = request.headers.get("content-type", "")
    fields: dict[str, str] = {}
    screenshot: bytes | None = None
    screenshot_type: str | None = None
    allowed_names = {
        "task_id",
        "tab_session_id",
        "page_identity",
        "evidence_json",
        "screenshot",
    }

    if content_type.startswith("application/x-www-form-urlencoded"):
        try:
            pairs = parse_qsl(
                body.decode("utf-8"),
                keep_blank_values=True,
                strict_parsing=True,
            )
        except (UnicodeDecodeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="岗位提取表单无效") from exc
        for name, value in pairs:
            if name not in allowed_names or name in fields:
                raise HTTPException(status_code=422, detail="岗位提取表单字段无效")
            fields[name] = value
    elif content_type.startswith("multipart/form-data"):
        try:
            header = (
                f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n"
            ).encode("ascii")
        except UnicodeEncodeError as exc:
            raise HTTPException(status_code=422, detail="岗位提取表单边界无效") from exc
        message = BytesParser(policy=policy.default).parsebytes(header + body)
        if not message.is_multipart():
            raise HTTPException(status_code=422, detail="岗位提取表单无效")
        for part in message.iter_parts():
            if part.get_content_disposition() != "form-data":
                raise HTTPException(status_code=422, detail="岗位提取表单无效")
            name = part.get_param("name", header="content-disposition")
            if not isinstance(name, str) or name not in allowed_names:
                raise HTTPException(status_code=422, detail="岗位提取表单字段无效")
            decoded_payload = part.get_payload(decode=True)
            payload = (
                decoded_payload
                if isinstance(decoded_payload, bytes)
                else b""
            )
            if name == "screenshot":
                if screenshot is not None:
                    raise HTTPException(status_code=422, detail="页面截图字段重复")
                screenshot_type = part.get_content_type()
                if screenshot_type not in ALLOWED_SCREENSHOT_TYPES:
                    raise HTTPException(status_code=415, detail="不支持的截图格式")
                if len(payload) > MAX_SCREENSHOT_BYTES:
                    raise HTTPException(status_code=413, detail="截图超过 1.5 MB")
                screenshot = payload
            else:
                if name in fields:
                    raise HTTPException(status_code=422, detail="岗位提取表单字段重复")
                fields[name] = _decode_form_text(name, payload)
    else:
        raise HTTPException(status_code=415, detail="岗位提取请求格式无效")

    required = {"task_id", "tab_session_id", "page_identity", "evidence_json"}
    if fields.keys() < required:
        raise HTTPException(status_code=422, detail="岗位提取表单缺少字段")
    try:
        task_id = int(fields["task_id"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="自动化任务编号无效") from exc
    if task_id <= 0:
        raise HTTPException(status_code=422, detail="自动化任务编号无效")
    tab_session_id = fields["tab_session_id"]
    page_identity = fields["page_identity"]
    if not 1 <= len(tab_session_id) <= 100 or not 1 <= len(page_identity) <= 100:
        raise HTTPException(status_code=422, detail="岗位提取会话字段无效")
    evidence_json = fields["evidence_json"]
    if not evidence_json or len(evidence_json.encode("utf-8")) > MAX_EVIDENCE_JSON_BYTES:
        raise HTTPException(status_code=413, detail="页面证据过长")
    return ExtractionRequestParts(
        task_id=task_id,
        tab_session_id=tab_session_id,
        page_identity=page_identity,
        evidence_json=evidence_json,
        screenshot=screenshot,
        screenshot_content_type=screenshot_type,
    )


@router.post(
    "/job-extraction",
    response_model=UniversalExtractionResponse,
    dependencies=[Depends(require_loopback_request)],
)
async def extract_authorized_job_page(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    session: AsyncSession = Depends(get_db),
    manager: BrowserSessionManager = Depends(get_browser_session_manager),
    client_factory: UniversalJobClientFactory = Depends(
        get_universal_job_client_factory
    ),
) -> UniversalExtractionResponse:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="浏览器会话令牌无效")
    token = authorization.removeprefix("Bearer ").strip()
    if not token or not await manager.validate_active_token(token):
        raise HTTPException(status_code=401, detail="浏览器会话令牌无效")
    parts = await _parse_extraction_request(request)
    authorized_tab = await manager.get_authorized_tab()
    if (
        authorized_tab is None
        or authorized_tab.collector_key != "universal"
        or authorized_tab.tab_session_id != parts.tab_session_id
    ):
        raise HTTPException(status_code=409, detail="当前授权标签页已变化")
    try:
        evidence = UniversalPageEvidence.model_validate_json(parts.evidence_json)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="页面证据格式无效") from exc
    if _normalized_page_url(evidence.source_url) != _normalized_page_url(
        authorized_tab.url
    ):
        raise HTTPException(status_code=409, detail="页面地址与授权标签页不一致")
    if parts.page_identity != universal_page_identity(evidence):
        raise HTTPException(status_code=409, detail="页面身份已变化")

    task = await get_automation_task_by_id(session, parts.task_id)
    task_draft = dict(task.draft_payload_json or {}) if task is not None else {}
    if (
        task is None
        or task.mode != "semi_auto"
        or task.status != "running"
        or task.current_step != "collect_job_page"
        or (task.collector_key or task.adapter_key) != "universal"
        or task_draft.get("tab_session_id") != parts.tab_session_id
        or _normalized_page_url(task.target_url or "")
        != _normalized_page_url(evidence.source_url)
    ):
        raise HTTPException(status_code=409, detail="自动化任务未等待当前岗位提取")

    request_key = hashlib.sha256(
        f"{parts.tab_session_id}\0{parts.page_identity}".encode("utf-8")
    ).hexdigest()
    cached = task_draft.get("extraction_request")
    if isinstance(cached, dict) and cached.get("key") == request_key:
        if cached.get("status") == "complete":
            try:
                return UniversalExtractionResponse.model_validate(
                    cached["response"]
                )
            except (KeyError, ValidationError):
                raise HTTPException(status_code=409, detail="岗位提取缓存无效")
        raise HTTPException(status_code=409, detail="岗位提取正在进行")
    if cached:
        raise HTTPException(status_code=409, detail="岗位页面身份已变化")

    if parts.screenshot is not None:
        model_config = await get_default_model_config(session)
        if model_config is None or not is_screenshot_upload_allowed(model_config):
            raise HTTPException(status_code=403, detail="当前模型接口未获截图上传授权")

    await manager.bind_task_page_identity(
        task.id,
        parts.tab_session_id,
        parts.page_identity,
    )
    task_draft["extraction_request"] = {
        "key": request_key,
        "status": "processing",
    }
    task.draft_payload_json = task_draft
    await session.commit()

    async def clear_reservation() -> None:
        current = dict(task.draft_payload_json or {})
        reservation = current.get("extraction_request")
        if isinstance(reservation, dict) and reservation.get("key") == request_key:
            current.pop("extraction_request", None)
            task.draft_payload_json = current
            await session.commit()

    deterministic = extract_deterministic_job(evidence)
    trace: dict[str, bool] = {}
    try:
        if deterministic is not None:
            extraction = deterministic
        else:
            model_client = await client_factory(session)
            extraction = await extract_universal_job(
                evidence,
                parts.screenshot,
                model_client,
                screenshot_mime_type=(
                    parts.screenshot_content_type or "image/jpeg"
                ),
                trace=trace,
            )
    except BrowserAutomationError as exc:
        await clear_reservation()
        raise HTTPException(status_code=409, detail="模型配置不可用") from exc
    except UniversalJobExtractionError as exc:
        await clear_reservation()
        logger.warning(
            "Universal job extraction rejected for task %s: %s; trace=%s",
            task.id,
            exc,
            trace,
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LLMClientError as exc:
        await clear_reservation()
        raise HTTPException(status_code=502, detail="模型岗位抽取失败") from exc

    requires_confirmation = [
        name
        for name, field in extraction.field_evidence.items()
        if field.confidence in {"inferred", "missing"}
    ]
    response = UniversalExtractionResponse(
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
    task_draft = dict(task.draft_payload_json or {})
    task_draft["extraction_request"] = {
        "key": request_key,
        "status": "complete",
        "response": response.model_dump(mode="json"),
    }
    task.draft_payload_json = task_draft
    await session.commit()
    return response


@router.post(
    "/job-page-identity-changed",
    dependencies=[Depends(require_loopback_request)],
)
async def invalidate_authorized_job_page(
    change: PageIdentityChange,
    authorization: Annotated[str | None, Header()] = None,
    session: AsyncSession = Depends(get_db),
    manager: BrowserSessionManager = Depends(get_browser_session_manager),
) -> dict[str, str]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="浏览器会话令牌无效")
    token = authorization.removeprefix("Bearer ").strip()
    if not token or not await manager.validate_active_token(token):
        raise HTTPException(status_code=401, detail="浏览器会话令牌无效")
    tab = await manager.get_authorized_tab()
    task = await get_automation_task_by_id(session, change.task_id)
    if (
        tab is None
        or task is None
        or tab.tab_session_id != change.tab_session_id
        or tab.collector_key != "universal"
    ):
        raise HTTPException(status_code=409, detail="当前授权标签页已变化")
    await manager.invalidate_task_page_identity(
        change.task_id,
        change.tab_session_id,
        change.page_identity,
    )
    return {"status": "invalidated"}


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
