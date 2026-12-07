from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import handle_message
from app.database import initialize_database


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    database_path = tmp_path / "test.db"
    initialize_database(database_path)
    main.pending_tickets.clear()

    def handle_test_message(message, *, confirmed=False, pending_ticket=None):
        return handle_message(
            message,
            database_path,
            confirmed=confirmed,
            pending_ticket=pending_ticket,
        )

    monkeypatch.setattr(main, "handle_message", handle_test_message)
    with TestClient(main.app) as test_client:
        yield test_client
    main.pending_tickets.clear()


def test_chat_endpoint_returns_tool_result(client: TestClient):
    response = client.post("/chat", json={"message": "Where is order #1001?"})
    assert response.status_code == 200
    assert response.json()["tool_calls"][0]["tool"] == "get_order_status"


def test_chat_endpoint_waits_for_ticket_confirmation(client: TestClient):
    request = client.post(
        "/chat",
        json={
            "conversation_id": "ticket-demo",
            "message": "Open a support ticket for order #1001 about a damaged package",
        },
    )
    confirmation = client.post(
        "/chat",
        json={
            "conversation_id": "ticket-demo",
            "message": "Yes, please",
            "confirmed": True,
        },
    )

    assert request.json()["confirmation_required"] is True
    assert request.json()["tool_calls"] == []
    assert confirmation.json()["tool_calls"][0]["tool"] == "create_support_ticket"
