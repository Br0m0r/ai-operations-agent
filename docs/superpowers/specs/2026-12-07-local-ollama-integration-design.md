# Local Ollama Integration Design

## Goal and scope

Phase 2 adds real local language-model orchestration to TechNova while preserving the Phase 1 deterministic simulation as an offline, testable mode. Ollama is the only model runtime in scope, with Qwen3 8B as the first model to evaluate. This phase does not add policy retrieval, a browser interface, another provider, or an agent framework.

## Architecture

`POST /chat` selects the configured mode. In `simulation` mode, it continues to call the deterministic handler. In `ollama` mode, an Ollama-backed agent sends the conversation and three explicit function schemas to the local Ollama chat API through the official Python SDK.

The model can propose calls to `get_order_status`, `get_shipping_status`, and `create_support_ticket`. Application code validates the tool name and arguments against strict Pydantic input models, then dispatches only through the existing functions in `app/tools.py`. Database access remains behind those functions, and customer ownership continues to be checked by the backend.

For read-only tools, the application appends the tool result to the conversation and asks the model to produce the customer-facing response. A maximum of three tool execution rounds is allowed for one customer message. The model cannot select arbitrary Python functions, pass a database path, or submit SQL.

## Ticket confirmation and conversation context

When the model proposes `create_support_ticket`, the application validates and stores the proposed arguments for the conversation and returns a confirmation prompt without executing the write. Only a later request with `confirmed: true` for that same conversation may execute that stored proposal. The request message itself cannot replace the stored arguments during confirmation. After execution, the actual ticket result is returned to the model for its final response and the pending write is cleared.

Conversation messages and pending confirmations remain in memory, keyed by `conversation_id`, consistent with the local single-process scope of this project. Keep only the most recent 20 messages per conversation. A process restart clears this context; persistent session storage and multi-worker synchronization are out of scope.

## Configuration and errors

Use environment variables `AGENT_MODE` (`simulation` or `ollama`, default `simulation`), `OLLAMA_HOST` (default `http://localhost:11434`), `OLLAMA_MODEL` (default `qwen3:8b`), and `OLLAMA_TIMEOUT_SECONDS` (a bounded request timeout). No API key or external service is required. Do not silently fall back to simulation when Ollama mode is selected, because that would hide a failed model integration.

If the Ollama server is unreachable, the model is missing, a call times out, or the response cannot be validated, return a concise actionable API error and do not execute an unvalidated tool. Invalid tool names, unknown argument fields, invalid IDs, empty or oversized ticket descriptions, and attempts beyond the tool limit are rejected. Raw database or runtime exceptions are not returned to the caller.

## Hardware and setup

Ollama is installed separately from Python dependencies, and model weights remain outside Git. The project documents Windows installation, `ollama pull qwen3:8b`, and a local smoke check. The user's Radeon RX 9060 XT appears in Ollama's current Linux AMD ROCm list but not its current Windows ROCm list; Windows also has Vulkan support for additional GPUs. GPU acceleration must therefore be checked on the actual installed Ollama and AMD driver stack. CPU execution remains available for functional evaluation if it is acceptably responsive.

## Tests and evaluation

Use a fake Ollama client to test request history and tool schemas without depending on the installed runtime. Test valid order and shipping tool calls, unknown tool rejection, malformed and extra arguments, ownership enforcement through the existing tools, multi-step execution, the three-round limit, conversation history truncation, Ollama unavailable/timeout behavior, and ticket proposal/confirmation/execution as separate requests. Add a documented local smoke-test command that uses the actual selected model; do not make automated tests download a model or require a GPU.

## Files and interfaces

- `app/ollama_agent.py`: owns Ollama prompts, request history, tool-call loop, validation, execution limit, confirmation pause, and final response.
- `app/main.py`: selects simulation or Ollama mode, stores per-conversation message history and pending tool calls, and maps runtime errors to API responses.
- `app/tool_schemas.py`: declares the three model-visible JSON schemas and strict Pydantic argument models; it exposes no database functions or connection details.
- `requirements.txt`: includes the official Ollama Python SDK.
- `.env.example`: documents local mode, host, model, and timeout settings without secrets.
- `tests/test_ollama_agent.py` and `tests/test_api.py`: exercise the Ollama orchestration with a fake client and the HTTP confirmation flow without a live model.
- `README.md` and `ROADMAP.md`: explain Ollama installation, model download, runtime configuration, GPU caveat, simulation mode, and Phase 2 status.

## Security and educational boundary

Tool calling is a request from the model, not permission to execute a function. The application owns the tool allowlist, validates arguments, enforces order ownership through the existing business functions, enforces the execution cap, and separately gates ticket creation on explicit confirmation. This is a local learning project, not an authenticated public support service.
