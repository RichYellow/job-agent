from contextlib import contextmanager
from datetime import datetime, timezone

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.dependencies import get_browser_session_manager
from app.api.routes.browser_extension import (
    get_browser_disconnect_handler,
    get_browser_event_dispatcher,
)
from app.main import app
from app.schemas.browser_extension import AuthorizedTabState, ProtocolEnvelope
from app.services.browser_session import BrowserSessionManager


@pytest.fixture
def protocol_context():
    manager = BrowserSessionManager()
    async def ignore_event(*_args):
        return None

    async def ignore_disconnect():
        return None

    app.dependency_overrides[get_browser_session_manager] = lambda: manager
    app.dependency_overrides[get_browser_event_dispatcher] = (
        lambda: ignore_event
    )
    app.dependency_overrides[get_browser_disconnect_handler] = (
        lambda: ignore_disconnect
    )
    with TestClient(app) as client:
        yield client, manager
    app.dependency_overrides.clear()


def create_token(client: TestClient) -> str:
    challenge = client.post("/api/browser-extension/pairing-code")
    assert challenge.status_code == 201
    paired = client.post(
        "/api/browser-extension/pair",
        json={"code": challenge.json()["code"]},
    )
    assert paired.status_code == 200
    return paired.json()["token"]


def test_authorized_tab_separates_collector_and_operation_adapter():
    state = AuthorizedTabState(
        tab_session_id="universal-tab",
        tab_id=9,
        url="https://careers.example.com/jobs/123",
        title="Python Engineer",
        collector_key="universal",
        adapter_key=None,
        authorized_at=datetime.now(timezone.utc),
    )

    assert state.collector_key == "universal"
    assert state.adapter_key is None


def test_authorized_tab_derives_legacy_collector_from_adapter():
    state = AuthorizedTabState(
        tab_session_id="legacy-tab",
        tab_id=7,
        url="http://127.0.0.1:8000/ui/mock-application",
        title="模拟申请",
        adapter_key="mock",
        authorized_at=datetime.now(timezone.utc),
    )

    assert state.collector_key == "mock"
    assert state.adapter_key == "mock"


@contextmanager
def connected_extension(client: TestClient, token: str):
    with client.websocket_connect(
        f"/api/browser-extension/ws?token={token}",
        headers={"origin": "chrome-extension://jobpilot-test"},
    ) as websocket:
        yield websocket


def test_local_client_can_pair_extension(protocol_context):
    client, _ = protocol_context

    token = create_token(client)

    assert len(token) >= 32
    status = client.get("/api/browser-extension/status")
    assert status.status_code == 200
    assert status.json()["connected"] is False


def test_universal_collection_messages_are_valid_protocol_events():
    timestamp = datetime.now(timezone.utc)
    for message_type in ("collect_job_page", "job_page_collected"):
        envelope = ProtocolEnvelope(
            message_id=f"{message_type}-1",
            message_type=message_type,
            task_id=1,
            tab_session_id="tab-session-1",
            timestamp=timestamp,
            payload={},
        )
        assert envelope.message_type == message_type


def test_websocket_rejects_invalid_token(protocol_context):
    client, _ = protocol_context

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with connected_extension(client, "invalid-token"):
            pass

    assert exc_info.value.code == 1008


def test_websocket_rejects_non_extension_origin(protocol_context):
    client, _ = protocol_context
    token = create_token(client)

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/browser-extension/ws?token={token}",
            headers={"origin": "https://untrusted.example"},
        ):
            pass

    assert exc_info.value.code == 1008


def test_connected_extension_updates_heartbeat_and_authorized_tab(
    protocol_context,
):
    client, _ = protocol_context
    token = create_token(client)
    timestamp = datetime(2026, 10, 29, 9, 0, tzinfo=timezone.utc)

    with connected_extension(client, token) as websocket:
        assert client.get("/api/browser-extension/status").json()[
            "connected"
        ] is True
        websocket.send_json(
            {
                "protocol_version": 1,
                "message_id": "heartbeat-1",
                "message_type": "heartbeat",
                "task_id": None,
                "tab_session_id": None,
                "timestamp": timestamp.isoformat(),
                "payload": {},
            }
        )
        assert websocket.receive_json()["payload"] == {
            "message_id": "heartbeat-1"
        }
        websocket.send_json(
            {
                "protocol_version": 1,
                "message_id": "tab-1",
                "message_type": "tab_authorized",
                "task_id": None,
                "tab_session_id": "tab-session-1",
                "timestamp": timestamp.isoformat(),
                "payload": {
                    "tab_id": 42,
                    "url": "http://127.0.0.1:8000/ui/mock-application",
                    "title": "模拟申请",
                    "adapter_key": "mock",
                },
            }
        )
        assert websocket.receive_json()["payload"] == {
            "message_id": "tab-1"
        }

        status = client.get("/api/browser-extension/status").json()
        assert datetime.fromisoformat(
            status["last_heartbeat_at"].replace("Z", "+00:00")
        ) == timestamp
        authorized_tab = status["authorized_tab"]
        assert datetime.fromisoformat(
            authorized_tab.pop("authorized_at").replace("Z", "+00:00")
        ) == timestamp
        assert authorized_tab == {
            "tab_session_id": "tab-session-1",
            "tab_id": 42,
            "url": "http://127.0.0.1:8000/ui/mock-application",
            "title": "模拟申请",
            "collector_key": "mock",
            "adapter_key": "mock",
        }

    assert client.get("/api/browser-extension/status").json()[
        "connected"
    ] is False


def test_second_extension_connection_closes_first(protocol_context):
    client, _ = protocol_context
    first_token = create_token(client)
    second_token = create_token(client)

    with connected_extension(client, first_token) as first:
        with connected_extension(client, second_token):
            with pytest.raises(WebSocketDisconnect) as exc_info:
                first.receive_json()
            assert exc_info.value.code == 4001
            with pytest.raises(WebSocketDisconnect) as reconnect_error:
                with connected_extension(client, first_token):
                    pass
            assert reconnect_error.value.code == 1008


async def test_duplicate_message_id_is_only_registered_once():
    manager = BrowserSessionManager()

    assert await manager.register_message_id("same-message") is True
    assert await manager.register_message_id("same-message") is False


@pytest.mark.parametrize(
    "message_type",
    [
        "inspect_job",
        "job_inspected",
        "fill_message",
        "message_filled",
        "page_changed",
    ],
)
def test_current_job_message_types_are_allowed(message_type):
    envelope = ProtocolEnvelope(
        message_id=f"message-{message_type}",
        message_type=message_type,
        task_id=1,
        tab_session_id="tab-session-1",
        timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
        payload={},
    )

    assert envelope.message_type == message_type


def test_protocol_rejects_unknown_type_and_page_event_without_tab_session():
    with pytest.raises(ValueError):
        ProtocolEnvelope(
            message_id="unknown",
            message_type="click_submit",
            task_id=1,
            tab_session_id="tab-session-1",
            timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
            payload={},
        )
    with pytest.raises(ValueError):
        ProtocolEnvelope(
            message_id="page-no-session",
            message_type="page_changed",
            task_id=1,
            timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
            payload={},
        )


@pytest.mark.parametrize(
    ("message", "expected_code"),
    [
        ("x" * 65_537, 1009),
        (
            {
                "protocol_version": 2,
                "message_id": "wrong-version",
                "message_type": "heartbeat",
                "timestamp": "2026-10-29T09:00:00+00:00",
                "payload": {"token": "must-not-be-recorded"},
            },
            1003,
        ),
    ],
    ids=["oversized", "wrong-version"],
)
def test_websocket_rejects_oversized_or_invalid_messages(
    protocol_context,
    message,
    expected_code,
):
    client, _ = protocol_context
    token = create_token(client)

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with connected_extension(client, token) as websocket:
            if isinstance(message, str):
                websocket.send_text(message)
            else:
                websocket.send_json(message)
            websocket.receive_json()

    assert exc_info.value.code == expected_code
    status = client.get("/api/browser-extension/status").json()
    assert status["last_heartbeat_at"] is None
    assert status["authorized_tab"] is None
