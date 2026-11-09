# Implemented interfaces

## Shared application API

Import from `powerline_agent.api`:

| Function | Contract |
|---|---|
| `await start_run(RunRequest(...), provider=None)` | Validate a request and return a live `RunHandle` through Code-Bridge. Existing identical run IDs continue persisted state without duplicating completed work. |
| `async for event in stream_run(handle)` | Consume one safe progress stream. Interrupting the consumer cancels unfinished execution. |
| `await cancel_run(handle)` | Cancel and wait for provider/checkpointer cleanup. |
| `await resume_run(run_id, state_dir=..., decisions=None, provider=None)` | Reconstruct resources and continue the saved graph. Decisions resume a review interrupt. |
| `inspect_run(run_id, state_dir=...)` | Read saved status and report metadata. |
| `export_run(run_id, state_dir=...)` | Revalidate approved source records and publish/reuse an export revision. Refuses an active run. |

`provider` injection is for offline tests. Production calls use `AstraProvider`; demo
mode is explicit and is never a silent fallback after an Astra failure. One stream
consumer is supported per handle. `handle.task` resolves to the final compact graph
state or raises; a handle is ephemeral and must not be reused after a kernel restart.
Use the persisted run ID instead. Calls from notebooks use top-level `await`; only the
CLI owns `asyncio.run()`.

`RunRequest.knowledge_dir` selects the labeled COCO source; Python defaults to `None`
for explicit library configuration, while the CLI and notebook default to `dataset`.
`examples_per_class` defaults to two (one to three allowed). The graph owns knowledge
loading, exact matching and reference selection. `powerline build-knowledge dataset`
prepares a local snapshot independently; `powerline knowledge-status` inspects it.
`powerline_agent.knowledge.build_knowledge` and `knowledge_status` are also available
as deterministic local Python functions. Notebook displays use `show_knowledge`.

`RunRequest.knowledge_focus_path` optionally supplies the biased context policy. The
CLI's `--knowledge-focus` and notebook's `KNOWLEDGE_FOCUS` default to
`config/jumper-knowledge.json`; `--no-knowledge-focus` / `None` disables it. The Python
API defaults this field to `None`. `build_knowledge(..., focus_path=...)` freezes the
same policy during explicit local builds. Missing preferred sources fail validation
rather than silently choosing unrelated examples.

## Code-Bridge

`codex_bridge.graph_driver` supplies async `start_run`, `resume_run`, `cancel_run`, and
an async-generator `stream_run`. It invokes `graph.astream` with durable checkpoints
and `thread_id=run_id`. Review resumes use LangGraph `Command(resume=decisions)`;
operational resumes pass `None`. The application owns resource construction and gives
the driver an async completion callback for cleanup. In-process cancellation propagates
to active inference. Cross-process cancellation is unsupported in this release.

The original `CodexClient.ask(prompt, on_delta=..., output_schema=..., instructions=...)`
remains compatible. Added keyword arguments are `image_paths` and `image_detail`.
These become verified `localImage` RPC inputs. Final response text prefers
`phase=final_answer` and avoids concatenating commentary into structured JSON.
See `bridge-discovery.md` for original methods, lifecycle, and wire notifications.

## Astra provider

`await infer(task, image_id, context, ontology) -> str` accepts `annotate`, `inspect_crop`,
or `review_preview`. `context` contains prepared-image paths, their exact transform,
brief findings, and overlay label IDs. Paths are consumed locally; the prompt contains
IDs and geometry, not private filesystem paths. The bridge attaches only the required
prepared images. Optional `context.knowledge` identifies the saved gallery and its
examples. The adapter appends the gallery after the target (and overlay for QA), supplies
explicit attachment roles and sanitized example metadata, and instructs the model never
to copy reference boxes or annotate gallery panels. Local source paths and filenames
are excluded from the model prompt. A resource-owning provider exposes `await close()`.

When enabled and eligible, `context.knowledge.focus` adds a `focused_reference_examples`
attachment after the general gallery. Its wider panels display all valid jumper labels
for each selected source scene. The adapter sends the focus guidance and panel labels
to annotation, crop inspection and overlay QA using the same connection. The first
attachment remains the sole target coordinate frame; reference labels never enter
the target annotation list through deterministic code.

Candidate correction QA may also attach a `previous_annotation_overlay`, following
the source and candidate overlay and preceding reference galleries. The adapter sends
its sanitized label IDs, not its filesystem path. QA must reject lost correct objects,
duplicated or fragmented objects, and degraded class/extent judgments. Uncertain
corrections are held for human review without replacing the selected annotations.

`RunRequest.correction_context="existing_boxes"` (CLI `--correction-context existing_boxes`)
also supplies the currently selected target annotations during correction inference.
The default remains `none` for compatibility. Round 0 receives no existing annotations.
Later `annotate` / `inspect_crop` calls receive a numbered `existing_target_annotation_overlay`
aligned exactly with the submitted target, before reference galleries. Sanitized metadata
includes stable annotation IDs, classes, original boxes, crop-visible intersections,
review flags, and `inside` / `crosses_boundary` / `outside` relations. Python calculates
the intersections; clipping is display-only and never changes canonical geometry.
The source revision ID is persisted alongside each context. A held correction does not
become the next call's selected baseline. Existing labels are hypotheses, not ground truth.
The model must preserve supported annotations, explain edits by box index, and avoid
returning clipped duplicates of boundary-spanning boxes retained by Python. Changes to
such objects require review. Candidate validation and comparative QA remain mandatory.

`parse_response` rejects malformed JSON, duplicate fields, extra fields, wrong task or
image IDs, wrong coordinate frames, invalid numeric boxes, and oversized text. JSON
schema is supplied to the model but never substitutes for local validation. Transport
errors expose safe summaries. The graph owns one bounded transport retry and per-image
correction limits; the adapter does not orchestrate work.

`qa_passed` is the explicit preview-QA verdict. `findings` may include informational
observations even when QA passes; a nonempty note alone is not a failed verdict.
Uncertainty, requested detail regions, invalid geometry and annotation review flags
still block automatic approval.

## Progress events

Events contain `run_id`, optional `image_id`, `event`, UTC `timestamp`, `status`, and
optional `duration_seconds`. Stages include dataset loading, image preparation,
knowledge loading, reference selection, inference, validation, preview rendering, QA,
review, exports, and completion.
`image.started` and `image.finished` delimit each image's processing interval;
`image.finished.status` reports its approved, needs_review, or failed outcome. These
events support per-image timing and live preview displays without another workflow loop.
No image bytes, prompts, raw response text, credentials, or input paths appear in normal
progress events. Artifacts and final reports intentionally contain local paths.

## Review decisions

Supply a dictionary keyed by every currently pending image ID. Values use action
`approve`, `correct`, or `reject`, plus optional `note`. Only `correct` supplies
`annotations`, a complete image replacement list of class IDs, canonical pixel boxes,
and optional review flags. Validate the full decision batch before writing records.
Human approval is an explicit override recorded separately from automated QA.
