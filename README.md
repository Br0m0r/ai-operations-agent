# TechNova AI Operations Agent

A small local AI customer support project for a fictional electronics retailer. Phase 1 demonstrates how an application can route customer requests to safe, predefined business functions. The current agent is deterministic so the business flow can be understood and tested before adding a real language model.

## What works in Phase 1

- Look up order and shipping information in SQLite.
- Enforce a fixed simulated customer identity in the backend.
- Create a support ticket only after the customer confirms the proposed ticket.
- Expose the simulated agent through a FastAPI `/chat` endpoint.
- Keep pending ticket details in simple in-memory conversation context.
- Store fictional refund, shipping, and warranty policies in Markdown for later retrieval work.

## Architecture

```text
Chat client / API caller
        |
        v
FastAPI (`app/main.py`)
        |
        v
Deterministic agent (`app/agent.py`)
        |
        v
Named business tools (`app/tools.py`)
        |
        v
SQLite (`app/database.py`)
```

The API never accepts SQL. It passes a message to the simulated agent, which selects from three Python functions. Each order lookup includes the fixed customer's ID in its database query. The database is generated locally at `data/technova.db` on first API startup and is ignored by Git.

## Requirements

- Python 3.11 or newer
- Git

No paid service, API key, Ollama installation, or GPU is needed for Phase 1. Ollama and the local model are introduced in Phase 2.

## Install and run

On Windows PowerShell, from the project directory:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

If the `py` launcher is unavailable, use the full path to your Python executable in the first command. Open `http://127.0.0.1:8000/docs` to try the local API.

## Example

Send `POST /chat` with:

```json
{
  "conversation_id": "demo",
  "message": "Where is order #1001?"
}
```

The response includes the order status and a `get_order_status` tool record. To create a ticket, first send a request such as `Open a support ticket for order #1001 about a damaged package`. The agent returns the proposed details and sets `confirmation_required` to `true`. Repeat with the same `conversation_id` and `"confirmed": true` to execute `create_support_ticket` once.

## Run tests

```powershell
python -m pytest
```

The tests use temporary SQLite databases, so they do not depend on or modify the local demo database.

## Learning milestones

See [ROADMAP.md](ROADMAP.md) for completed and pending phases. The next step is to replace deterministic intent routing with local Ollama function calling while keeping the same Python tools and ownership checks. Policy retrieval, embeddings, ChromaDB, and the chat interface remain later milestones.

## Technologies and concepts

- Python, FastAPI, Pydantic, SQLite, Markdown, Pytest
- Tool execution through an application-controlled function boundary
- Backend ownership checks and confirmation before a write operation
- Deterministic simulation as a testable baseline for later LLM orchestration
