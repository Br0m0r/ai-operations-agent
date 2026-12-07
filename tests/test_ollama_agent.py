from contextlib import closing
from types import SimpleNamespace

import pytest
import httpx

from app.database import get_connection, initialize_database
from app.ollama_agent import OllamaAgent, OllamaUnavailableError


def assistant_tool_call(name, arguments):
    function = SimpleNamespace(name=name, arguments=arguments)
    call = SimpleNamespace(type="function", function=function)
    message = SimpleNamespace(role="assistant", content="", tool_calls=[call])
    return SimpleNamespace(message=message)


def assistant_text(content):
    message = SimpleNamespace(role="assistant", content=content, tool_calls=[])
    return SimpleNamespace(message=message)


class FakeOllamaClient:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        if not self.responses:
            raise AssertionError("FakeOllamaClient has no response queued")
        return self.responses.pop(0)


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path / "test.db"
    initialize_database(path)
    return path


@pytest.fixture
def fake_client():
    return FakeOllamaClient()


@pytest.fixture
def agent(fake_client, database_path):
    return OllamaAgent(fake_client, "qwen3:8b", database_path=database_path)


def ticket_count(database_path):
    with closing(get_connection(database_path)) as connection, connection:
        return connection.execute("SELECT COUNT(*) FROM support_tickets").fetchone()[0]


def test_valid_order_tool_call_returns_database_result(agent, fake_client):
    fake_client.responses = [
        assistant_tool_call("get_order_status", {"order_id": 1001}),
        assistant_text("Order #1001 is processing."),
    ]

    result = agent.reply([{"role": "user", "content": "Where is order 1001?"}])

    assert result["response"] == "Order #1001 is processing."
    assert result["tool_calls"][0]["tool"] == "get_order_status"
    assert fake_client.calls[0]["stream"] is False
    assert fake_client.calls[1]["messages"][-1]["role"] == "tool"
    assert fake_client.calls[1]["messages"][-1]["tool_name"] == "get_order_status"


def test_valid_shipping_tool_call_returns_tracking_result(agent, fake_client):
    fake_client.responses = [
        assistant_tool_call("get_shipping_status", {"order_id": 1003}),
        assistant_text("Order #1003 is delivered."),
    ]

    result = agent.reply([{"role": "user", "content": "Track order 1003"}])

    assert result["tool_calls"][0]["result"]["status"] == "delivered"
    assert "TN-TRACK-1003" in fake_client.calls[1]["messages"][-1]["content"]


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("delete_order", {"order_id": 1001}),
        ("get_order_status", {"order_id": "1001"}),
        ("get_order_status", {"order_id": 1001, "database_path": "other.db"}),
    ],
)
def test_invalid_tool_call_is_not_executed(agent, fake_client, name, arguments):
    fake_client.responses = [assistant_tool_call(name, arguments)]

    result = agent.reply([{"role": "user", "content": "Check my order"}])

    assert result["tool_calls"] == []
    assert "safely" in result["response"].lower()
    assert len(fake_client.calls) == 1


def test_unowned_order_returns_no_order_data(agent, fake_client):
    fake_client.responses = [
        assistant_tool_call("get_order_status", {"order_id": 1002}),
        assistant_text("I could not find that order for this customer."),
    ]

    result = agent.reply([{"role": "user", "content": "Where is order 1002?"}])

    assert result["tool_calls"][0]["result"] is None
    assert result["response"] == "I could not find that order for this customer."


def test_tool_loop_stops_after_three_executions(agent, fake_client):
    fake_client.responses = [
        assistant_tool_call("get_order_status", {"order_id": 1001}),
        assistant_tool_call("get_shipping_status", {"order_id": 1001}),
        assistant_tool_call("get_order_status", {"order_id": 1003}),
        assistant_tool_call("get_order_status", {"order_id": 1001}),
    ]

    result = agent.reply([{"role": "user", "content": "Look up my order"}])

    assert len(result["tool_calls"]) == 3
    assert "limit" in result["response"].lower()
    assert fake_client.calls[-1]["tools"] == []


@pytest.mark.parametrize(
    "error",
    [
        ConnectionError("private host details"),
        httpx.ReadTimeout("private timeout details"),
    ],
)
def test_ollama_transport_errors_are_sanitized(agent, fake_client, error):
    fake_client.error = error

    with pytest.raises(OllamaUnavailableError) as raised:
        agent.reply([{"role": "user", "content": "Where is order 1001?"}])

    assert "private" not in str(raised.value)


def test_ticket_proposal_does_not_write_before_confirmation(agent, database_path, fake_client):
    fake_client.responses = [
        assistant_tool_call(
            "create_support_ticket",
            {"order_id": 1001, "description": "Damaged package"},
        )
    ]

    result = agent.reply([{"role": "user", "content": "Open a ticket"}])

    assert result["confirmation_required"] is True
    assert result["tool_calls"] == []
    assert result["pending_tool"]["arguments"] == {
        "order_id": 1001,
        "description": "Damaged package",
    }
    assert ticket_count(database_path) == 0


def test_ticket_confirmation_executes_stored_proposal(agent, database_path, fake_client):
    fake_client.responses = [
        assistant_tool_call(
            "create_support_ticket",
            {"order_id": 1001, "description": "Damaged package"},
        ),
        assistant_text("Your support ticket is now open."),
    ]
    history = [{"role": "user", "content": "Open a ticket"}]
    proposal = agent.reply(history)

    result = agent.reply(
        proposal["messages"],
        pending_tool=proposal["pending_tool"],
        confirmed=True,
    )

    assert result["confirmation_required"] is False
    assert result["pending_tool"] is None
    assert result["tool_calls"][0]["tool"] == "create_support_ticket"
    assert ticket_count(database_path) == 1
    assert result["response"] == "Your support ticket is now open."


def test_ticket_confirmation_cannot_change_stored_arguments(agent, database_path, fake_client):
    fake_client.responses = [
        assistant_tool_call(
            "create_support_ticket",
            {"order_id": 1001, "description": "Damaged package"},
        ),
        assistant_text("Confirmed ticket for the previously proposed order."),
    ]
    proposal = agent.reply([{"role": "user", "content": "Open a ticket"}])

    result = agent.reply(
        proposal["messages"],
        pending_tool=proposal["pending_tool"],
        confirmed=True,
    )

    executed = result["tool_calls"][0]["result"]
    assert executed["order_id"] == 1001
    assert executed["description"] == "Damaged package"
    assert ticket_count(database_path) == 1
