from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from app.schemas.browser_extension import (
    AuthorizedTabState,
    PROTOCOL_VERSION,
    PairingRequest,
    ProtocolEnvelope,
)
from app.services.browser_session import (
    BrowserSessionManager,
    PairingCodeError,
)


@pytest.fixture
def clock():
    current = [datetime(2026, 10, 29, 8, 0, tzinfo=timezone.utc)]

    def now() -> datetime:
        return current[0]

    return current, now


async def test_pairing_code_is_six_digits_and_expires_in_five_minutes(clock):
    current, now = clock
    manager = BrowserSessionManager(now=now)

    challenge = await manager.issue_pairing_code()

    assert challenge.code.isdigit()
    assert len(challenge.code) == 6
    assert challenge.expires_at == current[0] + timedelta(seconds=300)


async def test_pairing_code_can_only_be_redeemed_once(clock):
    _, now = clock
    manager = BrowserSessionManager(now=now)
    challenge = await manager.issue_pairing_code()

    token = await manager.redeem_pairing_code(challenge.code)

    assert len(token) >= 32
    with pytest.raises(PairingCodeError, match="无效或已使用"):
        await manager.redeem_pairing_code(challenge.code)


async def test_invalid_pairing_code_is_rejected(clock):
    _, now = clock
    manager = BrowserSessionManager(now=now)

    with pytest.raises(PairingCodeError, match="无效或已使用"):
        await manager.redeem_pairing_code("000000")


async def test_expired_pairing_code_is_rejected(clock):
    current, now = clock
    manager = BrowserSessionManager(now=now)
    challenge = await manager.issue_pairing_code()
    current[0] += timedelta(seconds=301)

    with pytest.raises(PairingCodeError, match="已过期"):
        await manager.redeem_pairing_code(challenge.code)


async def test_browser_status_is_disconnected_by_default(clock):
    _, now = clock
    manager = BrowserSessionManager(now=now)

    status = await manager.get_status()

    assert status.protocol_version == 1
    assert status.connected is False
    assert status.authorized_tab is None
    assert status.last_heartbeat_at is None


async def test_only_connected_token_is_active_and_tab_is_copied(clock):
    _, now = clock
    manager = BrowserSessionManager(now=now)
    challenge = await manager.issue_pairing_code()
    token = await manager.redeem_pairing_code(challenge.code)

    assert await manager.validate_active_token(token) is False

    class FakeWebSocket:
        async def close(self, code, reason):
            return None

    await manager.attach_connection(token, FakeWebSocket())
    tab = AuthorizedTabState(
        tab_session_id="tab-session",
        tab_id=42,
        url="https://careers.example.com/jobs/123",
        title="Python 开发工程师",
        collector_key="universal",
        authorized_at=now(),
    )
    await manager.authorize_tab(tab)

    assert await manager.validate_active_token(token) is True
    loaded = await manager.get_authorized_tab()
    assert loaded == tab
    assert loaded is not tab


async def test_reconnect_tolerates_already_closed_websocket(clock):
    _, now = clock
    manager = BrowserSessionManager(now=now)
    challenge = await manager.issue_pairing_code()
    token = await manager.redeem_pairing_code(challenge.code)

    class ClosedWebSocket:
        async def close(self, code, reason):
            raise WebSocketDisconnect(code=1006)

    class ActiveWebSocket:
        async def close(self, code, reason):
            return None

    await manager.attach_connection(token, ClosedWebSocket())
    await manager.attach_connection(token, ActiveWebSocket())

    assert await manager.validate_active_token(token) is True
    assert (await manager.get_status()).connected is True


async def test_same_token_reconnect_preserves_authorized_tab_and_task_identity(
    clock,
):
    _, now = clock
    manager = BrowserSessionManager(now=now)
    challenge = await manager.issue_pairing_code()
    token = await manager.redeem_pairing_code(challenge.code)

    class FakeWebSocket:
        async def close(self, code, reason):
            return None

    first_connection = await manager.attach_connection(
        token,
        FakeWebSocket(),
    )
    tab = AuthorizedTabState(
        tab_session_id="tab-session",
        tab_id=42,
        url="https://careers.example.com/jobs/123",
        title="Python 开发工程师",
        collector_key="universal",
        authorized_at=now(),
    )
    await manager.authorize_tab(tab)
    await manager.bind_task_page_identity(
        7,
        "tab-session",
        "universal:stable",
    )

    assert await manager.detach_connection(first_connection) is True
    await manager.attach_connection(token, FakeWebSocket())

    assert await manager.get_authorized_tab() == tab
    assert await manager.task_page_identity_matches(
        7,
        "tab-session",
        "universal:stable",
    )


def test_protocol_models_reject_unknown_fields_and_versions():
    assert PROTOCOL_VERSION == 1
    with pytest.raises(ValidationError):
        PairingRequest(code="123456", unexpected=True)
    with pytest.raises(ValidationError):
        ProtocolEnvelope(
            protocol_version=2,
            message_id="message-1",
            message_type="heartbeat",
            timestamp=datetime(2026, 10, 29, tzinfo=timezone.utc),
            payload={},
        )
