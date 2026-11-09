# Verified integration baseline

Inspected 6 November 2026 before implementation. The original archive remains unchanged.

The supplied `codex_bridge` is source code, with no package manifest. It requires Python
3.12 and Pydantic 2, and exports `CodexClient`, `CodexConfig`, `CodexError`, and `Reply`.
Its README was tested with Codex CLI 0.165.0; the installed executable is 0.166.0.

`async with CodexClient(config)` launches `codex app-server --listen stdio://`, performs
`initialize` / `initialized`, and verifies the restricted child configuration. Transport
is newline-delimited JSON RPC. `account()` returns only account type and plan type;
`models()` lists model options. The client uses the existing Codex ChatGPT login,
explicitly removes API-key environment variables from its child, and disables native
tools, execution environments, plugins, MCP, web, and multi-agent execution.

`await ask(prompt, on_delta=..., output_schema=..., instructions=...)` starts a fresh
ephemeral thread and one inference turn. Stream notifications include
`item/agentMessage/delta`, `item/completed`, and `turn/completed`. `Reply` includes text,
model, thread ID, turn ID, stream-delta count, and item types. Model text deltas are not
application progress events and must not be logged as such.

The original client has no image argument, graph invocation, or graph resume API.
On exception/cancellation it attempts `turn/interrupt`, then closes the process.
Its ephemeral threads are not the application's durable state. Graph lifecycle
functions in `codex_bridge.graph_driver` are an explicitly requested local extension.

Read-only startup succeeded outside the development filesystem sandbox. The existing
ChatGPT login was detected and `gpt-6-astra` was advertised with text and image input,
medium effort, and the standard/priority service options. Catalog advertisement is
not a completed inference test. No live image inference was performed during discovery.

The installed app-server's generated JSON Schema confirms `turn/start.input` supports
`localImage` with `path` and `detail`, and `outputSchema` constrains the final response.
The image extension uses these actual fields, keeps the restrictions, and validates
the returned final JSON locally. See https://learn.chatgpt.com/docs/app-server.

The Codex process is an internal dependency of the supplied inference bridge. It is
not a separate application planner; LangGraph owns all annotation routing and retries.

The project initially had no pyproject, lockfile, tests, or installed environment.
Compatible versions were inspected in the adjacent reference environment: Python
3.12.14, LangGraph 1.2.20, SQLite checkpointer 3.1.3, Pydantic 2.14.3, and Pillow 12.3.0.
All 125 supplied JPG files decode as 5184×3888 RGB MPO primary frames, orientation 1.
