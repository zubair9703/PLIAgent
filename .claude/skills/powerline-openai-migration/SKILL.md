---
name: powerline-openai-migration
description: Replace this project's Code-Bridge runtime with direct OpenAI Responses API inference while preserving shared CLI/notebook lifecycle, cancellation and checkpoints.
---

# Migrate the inference and execution boundary

Read [CLAUDE.md](../../../CLAUDE.md) and the [migration contract](references/migration.md).
This is a development skill; invocation does not itself run hosted inference.

1. Inspect `api.py`, `provider.py`, `contracts.py`, `src/codex_bridge/graph_driver.py`,
   `pyproject.toml` and `uv.lock`. Identify every active bridge import and CLI option.
2. Preserve the public start/stream/inspect/cancel/resume/export API. Move the useful
   lifecycle implementation into `powerline_agent`, with no workflow decisions in it.
3. Implement the official async OpenAI adapter, credential checks, explicit model
   settings, schema parsing, stream cleanup and graph-owned retry accounting.
4. Test the smallest offline vertical slice before changing ReAct routing. Keep
   legacy checkpoints readable or explicitly migrate them with a schema version.
5. Remove active bridge imports, packaging and login requirements only after their
   replacements pass. Update README, `.env.example`, docs and notebook together.
6. Report actual offline checks separately from an opt-in direct API smoke test.

Do not substitute Codex subprocess calls, an Anthropic inference adapter, or an
OpenAI Agents SDK loop for the requested direct Responses API and LangGraph design.
