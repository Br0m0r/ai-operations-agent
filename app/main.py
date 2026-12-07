"""FastAPI entry point for the local TechNova simulation."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.agent import handle_message
from app.database import initialize_database

pending_tickets: dict[str, dict] = {}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    conversation_id: str = Field(default="demo", min_length=1, max_length=80)
    confirmed: bool = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="TechNova Support Agent", lifespan=lifespan)


@app.post("/chat")
def chat(request: ChatRequest) -> dict:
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
