# Direct OpenAI migration contract

Status: requested implementation, not implemented by this instruction package.
Names of new modules/settings below are proposed contracts. Existing symbol names
are identified explicitly.

## 1. Replace both uses of the bridge

The current bridge serves two separate purposes:

| Current usage | Actual current API | Replacement |
| --- | --- | --- |
| Inference in `provider.py` | `CodexClient(CodexConfig(...))`, async enter, `ask(prompt, instructions=..., image_paths=..., image_detail=..., output_schema=...)`, `close()` | Small async OpenAI Responses adapter |
| Lifecycle in `api.py` | `graph_driver.start_run`, `resume_run`, `stream_run`, `cancel_run`, `RunHandle` | Deterministic package-owned lifecycle module |

The graph driver currently calls `graph.astream` with custom events, stable thread
IDs and synchronous durability. It resumes human interruptions with
`Command(resume=decision)` and operational interruption with `None`. Its handle
contains an asyncio task and event queue. Cancellation awaits cleanup. Preserve
these behaviors, not the old inference subprocess.

Keep the public API in `powerline_agent.api`: async `start_run`, `resume_run`,
`cancel_run`, async-iterator `stream_run`, and the existing inspection/export functions.
`inspect_run` and `export_run` are currently synchronous; do not accidentally change
call sites by pretending that every existing function is async.

## 2. Provider contract

Use the official `openai` package with `AsyncOpenAI`. Resolve credentials through
`OPENAI_API_KEY`; keep tokens out of request records and SQLite. No credential is
needed for the offline provider. Do not transfer Codex/ChatGPT login material into
API requests. Use the SDK's normal OpenAI endpoint; do not invent a private endpoint.

Use the Responses API. The verified Astra model page lists `gpt-6-astra` with image
input, structured outputs and function calling. Model availability for a particular
account still needs checking. A model listing alone does not prove image/tool calls
work. [Official model reference](https://developers.openai.com/api/docs/models/gpt-6-astra).

Proposed request configuration:

| Application field | API field / treatment |
| --- | --- |
| `model` | `model="gpt-6-astra"`; record returned model |
| `effort` | `reasoning={"effort": "high"}` for the user's exercise profile |
| `speed="fast"` | `service_tier="fast"`; record actual returned tier |
| `speed="standard"` | `service_tier="default"` |
| `image_detail` | `detail="original"` on supported `input_image` blocks |
| `turn_timeout_seconds` | Explicit async request timeout; current baseline is 120 seconds, exercise profile 300 |
| `transport_retries` | Graph-owned; SDK client `max_retries=0` |
| `allow_hosted` | Local precondition before any image or reference leaves the machine |
| retention | Explicit `store=False` for the local-history baseline |

`fast` is an API service tier, not a free-standing `speed` argument.
[Fast mode documentation](https://developers.openai.com/api/docs/guides/fast-mode).
Do not infer that the old bridge's `ultrafast` setting is universally supported;
validate it for the requested model/account or reject it clearly. No silent downgrade.

For a planner turn, supply strict function definitions and
`parallel_tool_calls=False`. For a QA call, use no tools and a strict JSON response
schema through `text.format`. The existing `VisualResponse` and strict parser are a
useful starting point. Validate refusals, incomplete responses and absent output
separately; do not parse a missing response as an empty annotation set.

## 3. Images and context assembly

Read the [proposal input contract](../../powerline-box-proposal/references/input-contract.md).
Build `input_text` and `input_image` content blocks. Encode locally prepared PNGs
as data URLs transiently, or use another explicitly supported upload mechanism with
documented retention/cleanup. Do not pass a local path as an API image URL.

Every image must have a role, hash, dimensions and transform in a local manifest.
The target frame remains explicit even when galleries and earlier overlays appear
in the message history. Send only selected references, never the entire dataset by
default. Rehydrate image bytes from artifact paths; never persist base64 in graph state.

The application retains the 3072-pixel longest-edge cap and prepares smaller crops
without enlargement. API `original` refers to the submitted image. Re-check current
model sizing limits before changing preparation.
[Image input guidance](https://developers.openai.com/api/docs/guides/images-vision).

## 4. Role mapping and replay

Use the [message contract](../../powerline-react-workflow/references/messages.md).
System, user, assistant function calls and tool outputs are distinct records. In
Responses API, a tool result is a `function_call_output` item with the matching
`call_id`, not an arbitrary `role="tool"` Chat Completions payload.

For the local `store=False` baseline, reconstruct the complete necessary input
history from the local journal. Preserve provider output items needed for tool-call
continuation, including supported opaque reasoning items. If required by the chosen
model, request supported encrypted continuation content and preserve it opaquely;
never manufacture or expose it as readable reasoning. Verify the installed SDK's
replay schema before implementation. Do not depend on `previous_response_id` for
responses that were not stored remotely.

Re-send immutable system/task instructions with each request. Keep per-image
histories separate. QA gets an explicit independent context assembled from artifacts,
not a replay of the planner's persuasion or final claims.
[Function-call history](https://developers.openai.com/api/docs/guides/function-calling),
[conversation state](https://developers.openai.com/api/docs/guides/conversation-state).

## 5. Errors, streaming and cancellation

- Stream safe application events immediately. Accumulate provider deltas privately;
  only complete valid tool arguments may execute. Never execute streamed fragments.
- One retry per logical transport request by default. Count attempts durably before
  dispatch; use bounded backoff for transient transport/rate-limit/server failures.
  Do not retry missing credentials, unsupported models/settings or rejected schemas.
- Invalid output is an explicit validation failure, not a successful negative image.
  A model repair attempt is budgeted separately from a transport retry.
- Catch and sanitize SDK errors without embedding response bodies or local paths.
- Propagate `asyncio.CancelledError`; close the stream and client, release run locks,
  finalize safe events, and preserve completed checkpoints and artifacts.
- Foreground disconnect/cancellation does not prove the remote request stopped
  executing or stopped accruing usage. Do not add background API jobs to the baseline.
- Save elapsed wall time, provider/model timing when available, usage and actual tier.
  Do not present guessed internal model latency as measured time.

## 6. Migration sequence and compatibility

1. Snapshot the current behavior through existing tests. Inspect versions before
   adding `openai` with `uv`; update the lockfile only for this justified change.
2. Move graph lifecycle into the application and update its callers/tests. Preserve
   async resource ownership, process lock and repeated-cell behavior.
3. Extract prompt/context building from the old transport. Implement the direct
   adapter and mock its request/stream lifecycle before live calls.
4. Version run schemas. Old requests containing `codex_binary` must not be silently
   resumed through a different provider. Provide explicit migration or an actionable
   compatibility error and a documented continuation/new-run path.
5. Preserve old approved records, image IDs and export history. Do not mutate saved
   knowledge snapshots or old ontology files during migration.
6. Update `pyproject.toml` package inclusion, environment names, CLI diagnostics,
   docs and notebook. Remove active bridge imports and its runtime source/package
   after checks pass; preserve historical archives/reports as historical material.
7. Implement ReAct against the verified adapter. No bridge fallback hidden behind
   an OpenAI-named class.

## 7. Required evidence

Offline: payload/image-order tests; strict parsing; no API call when hosted disabled;
retry bounds without SDK multiplication; cancellation during streaming; durable
resume; replayed tool results; CLI/notebook parity; no sensitive progress fields.

Live opt-in: one authorized `test_dataset` image through the direct API, with a real
image response, at least one tool-call/result continuation and a source/overlay QA
response. Record settings, timestamps, status and safe artifacts. This validates
connectivity and contracts, not overall annotation accuracy. Existing bridge smoke
tests must be rewritten before they can verify this adapter.
