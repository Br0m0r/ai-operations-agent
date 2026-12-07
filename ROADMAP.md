# Development roadmap

## Phase 1 — Simulation

- [x] Set up the Python and FastAPI project
- [x] Create and seed the local SQLite database
- [x] Add order status, shipping status, and support ticket tools
- [x] Add a deterministic agent simulation and confirmation flow
- [x] Add initial tests and local run instructions
- [x] Create the public GitHub repository and push the milestone

## Phase 2 — Real LLM integration

- [ ] Connect the agent to local Ollama and evaluate Qwen3 8B tool calling
- [ ] Validate model-produced tool arguments and cap execution steps
- [ ] Add basic conversation context

## Phase 3 — Policy retrieval

- [ ] Start with simple Markdown policy lookup
- [ ] Add local embeddings and ChromaDB semantic retrieval
- [ ] Ground answers in retrieved policies and cite document names
- [ ] Add a no-answer path when policy evidence is missing

## Phase 4 — Portfolio finish

- [ ] Add a minimal chat interface
- [ ] Show responses and tool executions in the interface
- [ ] Add evaluation examples and screenshots
- [ ] Finalize setup guide and publish a stable `v1.0.0` release
