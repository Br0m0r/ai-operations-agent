from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import handle_message
from app.database import initialize_database
from app.ollama_agent import OllamaUnavailableError


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    database_path = tmp_path / "test.db"
    initialize_database(database_path)
    main.pending_tickets.clear()
    main.conversations.clear()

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
    main.conversations.clear()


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


class FakeOllamaAgent:
    def __init__(self, replies=None, error=None):
        self.replies = list(replies or [])
        self.error = error
        self.calls = []

    def reply(self, messages, pending_tool=None, confirmed=False):
        self.calls.append({
            "messages": messages,
            "pending_tool": pending_tool,
            "confirmed": confirmed,
        })
        if self.error:
            raise self.error
        return self.replies.pop(0)


def use_fake_ollama(client, monkeypatch, fake_agent):
    monkeypatch.setattr(
        main,
        "settings",
        SimpleNamespace(agent_mode="ollama"),
        raising=False,
    )
    monkeypatch.setattr(
        main,
        "create_ollama_agent",
        lambda: fake_agent,
        raising=False,
    )


def ollama_result(messages, response="Done.", pending_tool=None, confirmation_required=False):
    return {
        "response": response,
        "messages": messages + [{"role": "assistant", "content": response}],
        "tool_calls": [],
        "confirmation_required": confirmation_required,
        "pending_tool": pending_tool,
    }


def test_ollama_mode_saves_pending_ticket_and_uses_stored_args(client, monkeypatch):
    proposal = {"tool": "create_support_ticket", "arguments": {
        "order_id": 1001, "description": "Damaged package"
    }}
    fake_agent = FakeOllamaAgent(replies=[
        ollama_result([], "Confirm?", proposal, True),
        ollama_result([], "Ticket opened."),
    ])
    use_fake_ollama(client, monkeypatch, fake_agent)

    initial = client.post("/chat", json={
        "conversation_id": "ticket-1",
        "message": "Please create a ticket",
    })
    confirmed = client.post("/chat", json={
        "conversation_id": "ticket-1",
        "message": "change it to order 1002",
        "confirmed": True,
    })

    assert initial.json()["confirmation_required"] is True
    assert fake_agent.calls[1]["pending_tool"]["arguments"]["order_id"] == 1001
    assert all("change it to order 1002" not in str(call["messages"]) for call in fake_agent.calls)
    assert confirmed.json()["confirmation_required"] is False


def test_confirmation_in_another_conversation_has_no_pending_tool(client, monkeypatch):
    proposal = {"tool": "create_support_ticket", "arguments": {
        "order_id": 1001, "description": "Damaged package"
    }}
    fake_agent = FakeOllamaAgent(replies=[
        ollama_result([], "Confirm?", proposal, True),
        ollama_result([], "There is no pending support action to confirm."),
    ])
    use_fake_ollama(client, monkeypatch, fake_agent)

    client.post("/chat", json={
        "conversation_id": "ticket-1",
        "message": "Please create a ticket",
    })
    response = client.post("/chat", json={
        "conversation_id": "ticket-2",
        "message": "Yes",
        "confirmed": True,
    })

    assert fake_agent.calls[1]["pending_tool"] is None
    assert response.json()["tool_calls"] == []


def test_ollama_conversation_keeps_only_the_latest_20_messages(client, monkeypatch):
    fake_agent = FakeOllamaAgent(replies=[ollama_result([])])
    use_fake_ollama(client, monkeypatch, fake_agent)
    main.conversations["history"] = {
        "messages": [{"role": "user", "content": str(index)} for index in range(25)],
        "pending_tool": None,
    }

    response = client.post("/chat", json={
        "conversation_id": "history",
        "message": "new question",
    })

    sent_messages = fake_agent.calls[0]["messages"]
    assert len(sent_messages) == 20
    assert sent_messages[0]["content"] == "6"
    assert sent_messages[-1]["content"] == "new question"
    assert response.status_code == 200


def test_ollama_unavailable_returns_sanitized_503(client, monkeypatch):
    fake_agent = FakeOllamaAgent(error=OllamaUnavailableError("secret host detail"))
    use_fake_ollama(client, monkeypatch, fake_agent)

    response = client.post("/chat", json={"message": "Where is order 1001?"})

    assert response.status_code == 503
    assert "secret host detail" not in response.text
