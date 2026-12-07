# TechNova AI Operations Agent

A small local AI customer support project for a fictional electronics retailer. The application can run in a deterministic simulation mode or use a local Ollama model to route customer requests to safe, predefined business functions.

## What works

- Look up order and shipping information in SQLite.
- Enforce a fixed simulated customer identity in the backend.
- Create a support ticket only after the customer confirms the proposed ticket.
- Expose the simulated agent through a FastAPI `/chat` endpoint.
- Keep pending ticket details in simple in-memory conversation context.
- Store fictional refund, shipping, and warranty policies in Markdown for later retrieval work.
- Optionally connect the same `/chat` endpoint to Ollama with validated tool calls and a bounded execution loop.
- Keep per-conversation model history in memory and require separate confirmation before creating a ticket.

## Architecture

```text
Chat client / API caller
        |
        v
FastAPI (`app/main.py`)
        |
        v
Simulation mode (`app/agent.py`) or Ollama mode (`app/ollama_agent.py`)
        |
        v
Named business tools (`app/tools.py`)
        |
        v
SQLite (`app/database.py`)
```

The API never accepts SQL. The model or simulation selects only from three named Python functions. Model arguments are validated before dispatch, and each order lookup includes the fixed customer's ID in its database query. Ticket proposals are stored until a later request explicitly confirms them. The database is generated locally at `data/technova.db` on first API startup and is ignored by Git.

## Requirements

- Python 3.11 or newer
- Git
- Ollama for model-backed mode (optional when using the deterministic simulation)

No paid service or external API key is needed. The simulation mode works without Ollama or a GPU.

## Install and run

On Windows PowerShell, from the project directory:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

If the `py` launcher is unavailable, use the full path to your Python executable in the first command. Open `http://127.0.0.1:8000/docs` to try the local API.

## Use a local Ollama model

Install Ollama for Windows from [the official download page](https://ollama.com/download), then open a fresh PowerShell window and check that its local API responds:

```powershell
ollama --version
Invoke-RestMethod http://localhost:11434/api/version
ollama pull qwen3:8b
ollama list
```

Model weights are stored by Ollama outside this repository. They are several gigabytes and are not committed to Git. To use the real model, set the mode and start FastAPI in the same PowerShell window:

```powershell
$env:AGENT_MODE = "ollama"
$env:OLLAMA_MODEL = "qwen3:8b"
$env:OLLAMA_HOST = "http://localhost:11434"
$env:OLLAMA_TIMEOUT_SECONDS = "120"
python -m uvicorn app.main:app --reload
```

To return to the offline simulation, set `$env:AGENT_MODE = "simulation"` and restart FastAPI. The sample values in `.env.example` are documentation; the application reads environment variables directly and does not load a `.env` file.

The RX 9060 XT is listed in Ollama's current Linux AMD ROCm table but not its current Windows ROCm table. Ollama also documents Vulkan support for additional GPUs. Check actual device use with `ollama ps` after making a model request; the result depends on the installed Ollama version and AMD driver. See Ollama's [Windows requirements](https://github.com/ollama/ollama/blob/main/docs/windows.mdx) and [GPU support list](https://github.com/ollama/ollama/blob/main/docs/gpu.mdx).

If the API returns `503`, check that Ollama is running with `Invoke-RestMethod http://localhost:11434/api/version`, confirm the selected name with `ollama list`, and ensure `OLLAMA_MODEL` matches it. The automated test suite uses a fake client; a successful local Qwen3 tool-call smoke test and GPU-backend observation are still pending.

## Example

Send `POST /chat` with:

```json
{
  "conversation_id": "demo",
  "message": "Where is order #1001?"
}
```

The response includes the order status and a `get_order_status` tool record. This request works in both simulation and Ollama mode.

To create a ticket, first send a request such as `Open a support ticket for order #1001 about a damaged package`. The agent returns the proposed details and sets `confirmation_required` to `true`. Repeat with the same `conversation_id` and `"confirmed": true` to execute `create_support_ticket` once. The confirmation request uses the stored proposal; new text in the confirmation request cannot change its order or description.

In Ollama mode, only the three predefined business tools are available. The application rejects unknown tools or invalid arguments, checks order ownership, and stops after three tool calls for one request. Conversation state is held in memory and resets when the server restarts.

For Ollama mode, set `AGENT_MODE=ollama` and make the same request after starting the local server. To test ticket confirmation, first send the ticket request, inspect the proposed order and description, then send another request with the same conversation ID and `"confirmed": true`.

## Run tests

```powershell
python -m pytest
```

The tests use temporary SQLite databases, so they do not depend on or modify the local demo database.

## Learning milestones

See [ROADMAP.md](ROADMAP.md) for completed and pending phases. Policy retrieval, embeddings, ChromaDB, and the chat interface remain later milestones.

## Technologies and concepts

- Python, FastAPI, Pydantic, SQLite, Markdown, Pytest
- Tool execution through an application-controlled function boundary
- Backend ownership checks and confirmation before a write operation
- Deterministic simulation as a testable offline baseline for local LLM orchestration
