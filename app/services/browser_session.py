import asyncio
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from app.schemas.browser_extension import (
    BrowserConnectionStatus,
    PairingChallenge,
)


class PairingCodeError(ValueError):
    """Raised when a browser extension pairing code is invalid."""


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
        return BrowserConnectionStatus()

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
