import pytest
from pydantic import ValidationError

from app.config import load_settings
from app.tool_schemas import OLLAMA_TOOLS, OrderStatusArgs, SupportTicketArgs


def test_order_id_must_be_an_integer():
    with pytest.raises(ValidationError):
        OrderStatusArgs.model_validate({"order_id": "1001"})


def test_tool_arguments_reject_extra_fields():
    with pytest.raises(ValidationError):
        OrderStatusArgs.model_validate({"order_id": 1001, "database_path": "data.db"})


def test_ticket_description_must_contain_text():
    with pytest.raises(ValidationError):
        SupportTicketArgs.model_validate({"order_id": 1001, "description": "   "})


def test_ticket_description_has_a_500_character_limit():
    with pytest.raises(ValidationError):
        SupportTicketArgs.model_validate({"order_id": 1001, "description": "x" * 501})


def test_settings_default_to_the_phase_one_simulation(monkeypatch):
    monkeypatch.delenv("AGENT_MODE", raising=False)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_TIMEOUT_SECONDS", raising=False)

    settings = load_settings()

    assert settings.agent_mode == "simulation"
    assert settings.ollama_host == "http://localhost:11434"
    assert settings.ollama_model == "qwen3:8b"
    assert settings.ollama_timeout_seconds > 0


def test_settings_reject_invalid_mode(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "remote")
    with pytest.raises(ValueError, match="AGENT_MODE"):
        load_settings()


def test_only_the_three_business_tools_are_exposed():
    names = {tool["function"]["name"] for tool in OLLAMA_TOOLS}
    assert names == {"get_order_status", "get_shipping_status", "create_support_ticket"}
    assert all("database_path" not in str(tool) for tool in OLLAMA_TOOLS)
