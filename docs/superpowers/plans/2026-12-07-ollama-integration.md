# Local Ollama Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a locally hosted Qwen3 8B support agent with validated tool execution, bounded orchestration, safe ticket confirmation, and a deterministic offline mode.

**Architecture:** Keep `app/agent.py` as the deterministic simulation and add `app/ollama_agent.py` for SDK calls, tool validation, execution, and model replies. `app/main.py` selects the mode and owns short-lived per-conversation messages and pending ticket proposals; all database operations continue through `app/tools.py`.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic, SQLite, the official Ollama Python SDK, pytest, Qwen3 8B.

**Spec:** `docs/superpowers/specs/2026-12-07-local-ollama-integration-design.md`

## Global Constraints

- Use `AGENT_MODE` (`simulation` or `ollama`, default `simulation`), `OLLAMA_HOST` (default `http://localhost:11434`), `OLLAMA_MODEL` (default `qwen3:8b`), and `OLLAMA_TIMEOUT_SECONDS`.
- The model-visible tools are `get_order_status`, `get_shipping_status`, and `create_support_ticket` only.
- Validate tool names and arguments before dispatch; do not expose SQL, database paths, or arbitrary Python functions to the model.
- Allow at most three tool execution rounds for one customer message.
- Ticket creation requires a separate `confirmed: true` request and uses the stored proposal arguments for that conversation.
- Keep the system prompt and at most the latest 20 conversation messages in the in-memory context.
- Automated tests must use a fake Ollama client and must not download models or require a GPU.
- Do not add retrieval, a frontend, additional providers, or an agent framework in Phase 2.
- Do not commit generated databases, model files, secrets, or virtual environments.
- Branch names and commit messages must not contain “codex”.

---

## File Structure

- `app/config.py` parses and validates runtime settings from environment variables.
- `app/tool_schemas.py` contains strict Pydantic argument models and only the three model-visible JSON tool declarations.
- `app/ollama_agent.py` runs the Ollama chat/tool loop, validates calls, calls existing business functions, caps execution, and pauses ticket writes for confirmation.
- `app/main.py` selects the configured mode and stores per-conversation messages and pending ticket proposals.
- `requirements.txt` adds the Ollama SDK.
- `.env.example` documents local runtime settings without credentials.
- `tests/test_tool_schemas.py`, `tests/test_ollama_agent.py`, and `tests/test_api.py` cover validation, orchestration, and the HTTP flow without a live Ollama process.
- `README.md` and `ROADMAP.md` explain local setup, model use, hardware status, and completed Phase 2 work.

## Task 1: Add Runtime Settings and Strict Tool Schemas

**Files:**

- Create: `app/config.py`
- Create: `app/tool_schemas.py`
- Create: `.env.example`
- Create: `tests/test_tool_schemas.py`
- Modify: `requirements.txt`

**Interfaces:**

- `load_settings() -> Settings` reads the four documented environment variables. `Settings` has `agent_mode: Literal["simulation", "ollama"]`, `ollama_host: str`, `ollama_model: str`, and `ollama_timeout_seconds: float`.
- `OrderStatusArgs`, `ShippingStatusArgs`, and `SupportTicketArgs` are strict Pydantic models. Each rejects unknown fields; IDs are positive integers; ticket descriptions are 1–500 non-whitespace characters.
- `OLLAMA_TOOLS` is a list of exactly three Ollama JSON tool schemas. No schema includes `database_path` or customer ID.

- [x] **Step 1: Write failing schema and setting tests**

```python
import pytest
from pydantic import ValidationError

from app.config import load_settings
from app.tool_schemas import OrderStatusArgs, SupportTicketArgs


def test_order_id_must_be_an_integer():
    with pytest.raises(ValidationError):
        OrderStatusArgs.model_validate({"order_id": "1001"})


def test_tool_arguments_reject_extra_fields():
    with pytest.raises(ValidationError):
        OrderStatusArgs.model_validate({"order_id": 1001, "database_path": "data.db"})


def test_ticket_description_must_contain_text():
    with pytest.raises(ValidationError):
        SupportTicketArgs.model_validate({"order_id": 1001, "description": "   "})


def test_settings_default_to_the_phase_one_simulation(monkeypatch):
    monkeypatch.delenv("AGENT_MODE", raising=False)
    settings = load_settings()
    assert settings.agent_mode == "simulation"
    assert settings.ollama_model == "qwen3:8b"
```

- [x] **Step 2: Run tests and confirm failure because the settings and schemas do not exist**

Run: `python -m pytest tests/test_tool_schemas.py -q`

Expected: collection fails with `ModuleNotFoundError` for `app.config`.

- [x] **Step 3: Add the minimal settings, strict Pydantic inputs, schemas, and dependency**

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class OrderStatusArgs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    order_id: int = Field(gt=0)
```

Use the same strict configuration for the shipping and ticket arguments. Strip ticket descriptions with a Pydantic field validator before checking that their length is between 1 and 500. Make `load_settings()` reject unsupported modes and non-positive or non-numeric timeouts. Add the supported Ollama Python SDK dependency to `requirements.txt`; include local defaults and no API key in `.env.example`.

- [x] **Step 4: Run schema tests and the existing Phase 1 tests**

Run: `python -m pytest tests/test_tool_schemas.py tests/test_tools.py tests/test_agent.py -q`

Expected: all selected tests pass; no database or model is created by schema tests.

- [x] **Step 5: Commit the tested configuration and schema boundary**

```powershell
git add app/config.py app/tool_schemas.py .env.example requirements.txt tests/test_tool_schemas.py
git commit -m "feat: define validated Ollama tool schemas"
git push
```

## Task 2: Implement the Bounded Ollama Tool Loop

**Files:**

- Create: `app/ollama_agent.py`
- Create: `tests/test_ollama_agent.py`
- Use: `app/tool_schemas.py`, `app/tools.py`, `app/database.py`

**Interfaces:**

- `OllamaAgent(client, model: str, database_path: Path = DEFAULT_DATABASE_PATH, max_tool_rounds: int = 3)` accepts an object with the official SDK-compatible `chat(model=..., messages=..., tools=..., stream=False)` method.
- `OllamaAgent.reply(messages: list[dict], pending_tool: dict | None = None, confirmed: bool = False) -> dict` returns `response`, updated `messages`, `tool_calls`, `confirmation_required`, and `pending_tool`.
- Each model call exposes only `OLLAMA_TOOLS`; dispatch maps the three exact schema names to their strict input models and existing functions.

- [x] **Step 1: Write fake-client tests for read tools, invalid calls, limits, and ticket confirmation**

```python
def test_valid_order_tool_call_returns_database_result(agent, fake_client):
    fake_client.responses = [
        assistant_tool_call("get_order_status", {"order_id": 1001}),
        assistant_text("Order #1001 is processing."),
    ]

    result = agent.reply([{"role": "user", "content": "Where is order 1001?"}])

    assert result["response"] == "Order #1001 is processing."
    assert result["tool_calls"][0]["tool"] == "get_order_status"
    assert fake_client.calls[1]["messages"][-1]["role"] == "tool"


def test_ticket_proposal_does_not_write_before_confirmation(agent, database_path, fake_client):
    fake_client.responses = [assistant_tool_call(
        "create_support_ticket",
        {"order_id": 1001, "description": "Damaged package"},
    )]

    result = agent.reply([{"role": "user", "content": "Open a ticket"}])

    assert result["confirmation_required"] is True
    assert result["tool_calls"] == []
    assert count_tickets(database_path) == 0
```

Also cover an unrecognized tool name, extra fields, string order IDs, an unowned order, three allowed execution rounds, a fourth-call stop, and a successful confirmed ticket followed by a model final response.

- [x] **Step 2: Run the orchestration tests and confirm they fail because `OllamaAgent` is missing**

Run: `python -m pytest tests/test_ollama_agent.py -q`

Expected: collection fails with `ModuleNotFoundError` for `app.ollama_agent`.

- [x] **Step 3: Implement one validated model/tool round at a time**

Start with a deep copy of the supplied history. Call `client.chat` with `stream=False`, `model`, messages, and the fixed schemas. If the assistant has no tool calls, append its assistant text and return it. Otherwise, validate each function name and arguments, execute only the allowlisted read functions, append the assistant tool call and a JSON-serialized `role="tool"` result, and ask the model again. Count executed tools across the whole turn; stop before executing a fourth.

When a valid ticket proposal appears, return its validated name and arguments as `pending_tool` and a user confirmation prompt. Do not call `create_support_ticket` in that path. On a confirmed turn, execute only the stored proposal, append the real ticket result, clear the proposal in the returned result, and request a final assistant response. Convert SDK connection, HTTP, and timeout failures to one project exception without returning raw exception text.

- [x] **Step 4: Run the Ollama-agent tests and all Phase 1 tests**

Run: `python -m pytest tests/test_ollama_agent.py tests/test_tool_schemas.py tests/test_tools.py tests/test_agent.py -q`

Expected: all selected tests pass without importing a live Ollama process or calling a model.

- [x] **Step 5: Commit the tested orchestration layer**

```powershell
git add app/ollama_agent.py tests/test_ollama_agent.py
git commit -m "feat: add bounded local tool orchestration"
git push
```

## Task 3: Wire Mode Selection, Conversation Context, and Confirmation into FastAPI

**Files:**

- Modify: `app/main.py`
- Modify: `tests/test_api.py`
- Use: `app/config.py`, `app/agent.py`, `app/ollama_agent.py`

**Interfaces:**

- Keep `ChatRequest(message: str, conversation_id: str = "demo", confirmed: bool = False)`.
- `conversations` maps each conversation ID to a message list and optional validated pending tool proposal.
- `AGENT_MODE=simulation` continues to use `handle_message`; `AGENT_MODE=ollama` creates a local Ollama SDK client and uses `OllamaAgent`.
- `POST /chat` returns the existing response keys plus the same `tool_calls` and `confirmation_required` fields in either mode. A runtime failure in Ollama mode maps to HTTP 503 with a short local setup message.

- [x] **Step 1: Add failing API tests for Ollama mode, isolated context, and confirmation**

```python
def test_ollama_mode_saves_pending_ticket_and_uses_stored_args(client, fake_agent, monkeypatch):
    monkeypatch.setattr(main, "settings", settings_with_mode("ollama"))
    monkeypatch.setattr(main, "create_ollama_agent", lambda: fake_agent)

    proposal = client.post("/chat", json={
        "conversation_id": "ticket-1",
        "message": "Please create a ticket",
    })
    confirmed = client.post("/chat", json={
        "conversation_id": "ticket-1",
        "message": "change it to order 1002",
        "confirmed": True,
    })

    assert proposal.json()["confirmation_required"] is True
    assert fake_agent.confirmed_proposal["arguments"]["order_id"] == 1001
    assert confirmed.json()["confirmation_required"] is False
```

Also assert an unrelated conversation cannot confirm the pending proposal, history retains the system prompt plus only the latest 20 messages, and an unavailable Ollama client yields HTTP 503 without leaking exception details.

- [x] **Step 2: Run the focused API tests and verify the new mode tests fail**

Run: `python -m pytest tests/test_api.py -q`

Expected: new Ollama-mode tests fail because `main` has no Ollama mode or per-conversation messages yet; existing simulation tests continue to pass.

- [x] **Step 3: Add mode selection and per-conversation state**

Load settings once from the environment, make the SDK client lazily, and preserve the current deterministic route. In Ollama mode, prepend the system prompt only when building each model request, then pass the conversation's most recent 20 non-system messages. Store the returned history and pending proposal under the request's `conversation_id`. If `confirmed` is true, ignore the new message for tool arguments and pass only the saved proposal to the agent. Clear it after success or safe rejection. Do not fall back to simulation when Ollama mode fails.

Map only the agent's known unavailable/timeout exceptions to a 503 response. Keep database and internal exception details in server logs, not the HTTP response.

- [x] **Step 4: Run all tests, including the HTTP confirmation flow**

Run: `python -m pytest -q`

Expected: all tests pass, including Phase 1 behavior, fake-client tool orchestration, and Ollama-mode HTTP requests.

- [x] **Step 5: Commit and push the API integration**

```powershell
git add app/main.py tests/test_api.py
git commit -m "feat: connect Ollama mode to the chat API"
git push
```

## Task 4: Install the Local Runtime, Verify Qwen3, and Document Phase 2

**Files:**

- Modify: `README.md`
- Modify: `ROADMAP.md`
- Modify: `AGENTS.md`
- Local environment only: Ollama runtime and the external Qwen3 8B model cache; never add these files to Git.

**Interfaces:**

- README setup documents Ollama for Windows, `ollama pull qwen3:8b`, environment variables, both agent modes, and a safe `/chat` call.
- ROADMAP Phase 2 checkboxes become complete only after automated tests and the local smoke test succeed.
- Runtime logs and `ollama ps` are used to observe the backend/model and GPU residency; no generated model or database data enters Git.

- [ ] **Step 1: Confirm the Ollama installer and CLI are available**

Check `Get-Command ollama`, `ollama --version`, and `Invoke-RestMethod http://localhost:11434/api/version`. If Ollama is absent, use only the official Windows installer from [ollama.com/download](https://ollama.com/download), then open a fresh PowerShell process and repeat the checks. Do not install an unofficial AMD build.

- [ ] **Step 2: Download the requested model and verify its local record**

Run `ollama pull qwen3:8b` followed by `ollama list`. Confirm the model name is exactly `qwen3:8b`. Leave the model cache outside the repository.

- [ ] **Step 3: Run an API smoke request in Ollama mode**

```powershell
$env:AGENT_MODE = "ollama"
$env:OLLAMA_MODEL = "qwen3:8b"
python -m uvicorn app.main:app --reload
```

In a second terminal, POST `{"conversation_id":"smoke","message":"Where is order #1001?"}` to `http://127.0.0.1:8000/chat`. Confirm the response includes the real `get_order_status` result. Then call `ollama ps` and record whether the model is using GPU, CPU, or a mix. If the Windows driver cannot accelerate the RX 9060 XT, record that limitation and retain the working CPU result if response time is usable.

- [x] **Step 4: Finish user-facing setup documentation and roadmap state**

Document Python and Ollama setup commands, one read-only example, the confirmation exchange, switching to simulation, common connection/model-not-found errors, the current Windows GPU support caveat, and the fact that local runtime/GPU verification is still pending. Mark Phase 2 complete only if the fake-client suite and local model smoke request both pass; do not infer GPU use from the hardware model name.

This machine does not yet have Ollama installed. The official 1.88 GiB Windows installer transferred at approximately 130–230 KiB/s in this session, so installation and the subsequent multi-gigabyte model pull remain pending rather than delaying the verified code milestone.

- [x] **Step 5: Run final checks and publish the documentation update**

Run: `python -m pytest -q`, `python -m compileall -q app tests`, and `git diff --check`. Confirm `data/technova.db` and a representative `models/example.gguf` path match `.gitignore`. Then commit and push the documentation and plan status:

```powershell
git add README.md ROADMAP.md AGENTS.md
git add docs/superpowers/plans/2026-12-07-ollama-integration.md
git commit -m "docs: document local Qwen3 setup"
git push
```

## Plan Self-Review

- **Spec coverage:** The four tasks cover strict schemas, bounded orchestration, ownership and confirmation, mode selection, in-memory context, error mapping, fake-client tests, Windows Ollama setup, model download, GPU observation, README, and roadmap updates.
- **Placeholder scan:** All steps name commands, files, behavior, expected test outcomes, and commit actions. No implementation step is delegated to an undefined TODO.
- **Interface consistency:** Task 1 defines schemas/config; Task 2 consumes those and returns messages, pending proposal, and tool events; Task 3 stores that exact state and calls Task 2; Task 4 documents the resulting interface and validates the real runtime.
- **Commit naming:** Every proposed commit message is descriptive and contains no prohibited term.
