import asyncio
import secrets
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from starlette.websockets import WebSocket, WebSocketDisconnect

from app.schemas.browser_extension import (
    AuthorizedTabState,
    BrowserConnectionStatus,
    PairingChallenge,
    ProtocolEnvelope,
)


class PairingCodeError(ValueError):
    """Raised when a browser extension pairing code is invalid."""


class InvalidSessionToken(ValueError):
    """Raised when a browser extension session token is invalid."""


NowProvider = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BrowserSessionManager:
    def __init__(
        self,
        *,
        now: NowProvider = utc_now,
        pairing_ttl_seconds: int = 300,
        token_ttl_seconds: int = 3600,
    ) -> None:
        self._now = now
        self._pairing_ttl = timedelta(seconds=pairing_ttl_seconds)
        self._token_ttl = timedelta(seconds=token_ttl_seconds)
        self._pairing_codes: dict[str, datetime] = {}
        self._session_tokens: dict[str, datetime] = {}
        self._lock = asyncio.Lock()
        self._send_lock = asyncio.Lock()
        self._active_websocket: WebSocket | None = None
        self._active_connection_id: str | None = None
        self._active_token: str | None = None
        self._authorized_tab: AuthorizedTabState | None = None
        self._last_heartbeat_at: datetime | None = None
        self._recent_message_ids: deque[str] = deque(maxlen=1000)
        self._recent_message_id_set: set[str] = set()
        self._task_page_identities: dict[int, tuple[str, str, bool]] = {}

    async def issue_pairing_code(self) -> PairingChallenge:
        async with self._lock:
            now = self._now()
            self._discard_expired(now)
            code = self._new_pairing_code()
            expires_at = now + self._pairing_ttl
            self._pairing_codes[code] = expires_at
            return PairingChallenge(code=code, expires_at=expires_at)

    async def redeem_pairing_code(self, code: str) -> str:
        async with self._lock:
            now = self._now()
            expires_at = self._pairing_codes.pop(code, None)
            if expires_at is None:
                raise PairingCodeError("配对码无效或已使用")
            if expires_at <= now:
                raise PairingCodeError("配对码已过期")

            token = secrets.token_urlsafe(32)
            self._session_tokens[token] = now + self._token_ttl
            self._discard_expired(now)
            return token

    async def get_status(self) -> BrowserConnectionStatus:
        async with self._lock:
            return BrowserConnectionStatus(
                connected=self._active_websocket is not None,
                authorized_tab=self._authorized_tab,
                last_heartbeat_at=self._last_heartbeat_at,
            )

    async def get_token_expiry(self, token: str) -> datetime:
        async with self._lock:
            now = self._now()
            self._discard_expired(now)
            expires_at = self._session_tokens.get(token)
            if expires_at is None:
                raise InvalidSessionToken("浏览器会话令牌无效或已过期")
            return expires_at

    async def validate_session_token(self, token: str) -> bool:
        try:
            await self.get_token_expiry(token)
        except InvalidSessionToken:
            return False
        return True

    async def validate_active_token(self, token: str) -> bool:
        async with self._lock:
            now = self._now()
            self._discard_expired(now)
            return (
                token in self._session_tokens
                and token == self._active_token
                and self._active_websocket is not None
            )

    async def get_authorized_tab(self) -> AuthorizedTabState | None:
        async with self._lock:
            if self._authorized_tab is None:
                return None
            return self._authorized_tab.model_copy(deep=True)

    async def attach_connection(
        self,
        token: str,
        websocket: WebSocket,
    ) -> str:
        old_websocket: WebSocket | None
        async with self._lock:
            now = self._now()
            self._discard_expired(now)
            if token not in self._session_tokens:
                raise InvalidSessionToken(
                    "浏览器会话令牌无效或已过期"
                )

            old_websocket = self._active_websocket
            old_token = self._active_token
            connection_id = uuid4().hex
            self._active_websocket = websocket
            self._active_connection_id = connection_id
            self._active_token = token
            if old_token != token:
                self._authorized_tab = None
                self._last_heartbeat_at = None
                self._task_page_identities.clear()
            if old_token and old_token != token:
                self._session_tokens.pop(old_token, None)

        if old_websocket is not None and old_websocket is not websocket:
            try:
                await old_websocket.close(
                    code=4001,
                    reason="新的 JobPilot 扩展连接已建立",
                )
            except (RuntimeError, WebSocketDisconnect):
                # The replaced connection may already be gone.
                pass
        return connection_id

    async def detach_connection(self, connection_id: str) -> bool:
        async with self._lock:
            if self._active_connection_id != connection_id:
                return False
            self._active_websocket = None
            self._active_connection_id = None
            return True

    async def register_message_id(self, message_id: str) -> bool:
        async with self._lock:
            if message_id in self._recent_message_id_set:
                return False
            if len(self._recent_message_ids) == self._recent_message_ids.maxlen:
                oldest = self._recent_message_ids.popleft()
                self._recent_message_id_set.discard(oldest)
            self._recent_message_ids.append(message_id)
            self._recent_message_id_set.add(message_id)
            return True

    async def record_heartbeat(self, timestamp: datetime) -> None:
        async with self._lock:
            self._last_heartbeat_at = timestamp

    async def authorize_tab(self, tab: AuthorizedTabState) -> None:
        async with self._lock:
            previous = self._authorized_tab
            self._authorized_tab = tab
            if (
                previous is None
                or previous.tab_session_id != tab.tab_session_id
            ):
                self._task_page_identities.clear()

    async def bind_task_page_identity(
        self,
        task_id: int,
        tab_session_id: str,
        page_identity: str,
    ) -> None:
        async with self._lock:
            self._task_page_identities[task_id] = (
                tab_session_id,
                page_identity,
                True,
            )

    async def ensure_task_page_identity(
        self,
        task_id: int,
        tab_session_id: str,
        page_identity: str,
    ) -> None:
        async with self._lock:
            self._task_page_identities.setdefault(
                task_id,
                (tab_session_id, page_identity, True),
            )

    async def invalidate_task_page_identity(
        self,
        task_id: int,
        tab_session_id: str,
        page_identity: str,
    ) -> None:
        async with self._lock:
            self._task_page_identities[task_id] = (
                tab_session_id,
                page_identity,
                False,
            )

    async def task_page_identity_matches(
        self,
        task_id: int,
        tab_session_id: str,
        page_identity: str,
    ) -> bool:
        async with self._lock:
            return self._task_page_identities.get(task_id) == (
                tab_session_id,
                page_identity,
                True,
            )

    async def send_command(
        self,
        message_type: str,
        task_id: int | None,
        payload: dict,
    ) -> str:
        async with self._lock:
            websocket = self._active_websocket
            tab_session_id = (
                self._authorized_tab.tab_session_id
                if self._authorized_tab
                else None
            )
        if websocket is None:
            raise InvalidSessionToken("浏览器扩展未连接")

        message_id = uuid4().hex
        envelope = ProtocolEnvelope(
            message_id=message_id,
            message_type=message_type,
            task_id=task_id,
            tab_session_id=tab_session_id,
            timestamp=self._now(),
            payload=payload,
        )
        async with self._send_lock:
            await websocket.send_json(envelope.model_dump(mode="json"))
        return message_id

    def _new_pairing_code(self) -> str:
        while True:
            code = f"{secrets.randbelow(1_000_000):06d}"
            if code not in self._pairing_codes:
                return code

    def _discard_expired(self, now: datetime) -> None:
        self._pairing_codes = {
            code: expires_at
            for code, expires_at in self._pairing_codes.items()
            if expires_at > now
        }
        self._session_tokens = {
            token: expires_at
            for token, expires_at in self._session_tokens.items()
            if expires_at > now
        }


browser_session_manager = BrowserSessionManager()
