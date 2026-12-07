"""FastAPI entry point for the local TechNova simulation."""

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.agent import handle_message
from app.config import Settings, load_settings
from app.database import initialize_database
from app.ollama_agent import OllamaAgent, OllamaUnavailableError

pending_tickets: dict[str, dict] = {}
conversations: dict[str, dict[str, Any]] = {}
settings: Settings = load_settings()
_ollama_client = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    conversation_id: str = Field(default="demo", min_length=1, max_length=80)
    confirmed: bool = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _ollama_client
    initialize_database()
    yield
    if _ollama_client is not None:
        _ollama_client.close()
        _ollama_client = None


app = FastAPI(title="TechNova Support Agent", lifespan=lifespan)


def create_ollama_agent() -> OllamaAgent:
    """Build the SDK client lazily so simulation mode needs no running Ollama."""
    global _ollama_client
    if _ollama_client is None:
        from ollama import Client

        _ollama_client = Client(
            host=settings.ollama_host,
            timeout=settings.ollama_timeout_seconds,
        )
    return OllamaAgent(_ollama_client, settings.ollama_model)


@app.post("/chat")
def chat(request: ChatRequest) -> dict:
    if settings.agent_mode == "ollama":
        return _ollama_chat(request)

    pending = pending_tickets.get(request.conversation_id)
    result = handle_message(
        request.message,
        confirmed=request.confirmed,
        pending_ticket=pending,
    )
    if result["pending_ticket"]:
        pending_tickets[request.conversation_id] = result["pending_ticket"]
    elif request.confirmed:
        pending_tickets.pop(request.conversation_id, None)
    return result


def _ollama_chat(request: ChatRequest) -> dict[str, Any]:
    state = conversations.setdefault(
        request.conversation_id,
        {"messages": [], "pending_tool": None},
    )
    pending_tool = state["pending_tool"]
    messages = list(state["messages"])

    # While an action is pending, do not let an unconfirmed message alter its
    # arguments or enter model context. Only the stored proposal is confirmed.
    if not request.confirmed and pending_tool is None:
        messages.append({"role": "user", "content": request.message})
    messages = messages[-20:]

    try:
        result = create_ollama_agent().reply(
            messages,
            pending_tool=pending_tool,
            confirmed=request.confirmed,
        )
    except OllamaUnavailableError as error:
        state["messages"] = messages
        raise HTTPException(
            status_code=503,
            detail=(
                "Local Ollama is unavailable. Check that Ollama is running and "
                "OLLAMA_MODEL is installed."
            ),
        ) from error

    state["messages"] = result["messages"][-20:]
    state["pending_tool"] = result["pending_tool"]
    return result
