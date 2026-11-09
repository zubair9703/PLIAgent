# AGENTS.md — Annotation Agent

> **Architecture update requested 2026-11-08:** The user requested direct OpenAI
> Responses API inference and a bounded ReAct loop inside LangGraph. For that
> migration, [CLAUDE.md](CLAUDE.md) and
> [the implementation handoff](docs/claude-code-handoff.md) supersede the older
> bridge-only requirements below. This delivery contains instructions and skills
> only; the running code still uses the bridge. Preserve all geometry, validation,
> persistence, privacy, human-review and approved-only export guarantees. The
> sections below describe the existing implementation until migration is performed.

## Project purpose

Build a local, Python-based image annotation application. An existing **Code-Bridge** package is the external driver of the LangGraph workflow. LangGraph controls annotation execution. A hosted **Astra visual model** performs image reasoning through a dedicated inference adapter. Python performs deterministic image processing, coordinate conversion, validation, preview generation, and export.

This file is for the development agent working in this repository. Codex may use these instructions to build the software, but **a Codex agent is not part of the application's runtime architecture**.

## Non-negotiable architecture

1. **Code-Bridge drives LangGraph.** It is the external entry point for starting, streaming, resuming, and cancelling graph executions. Inspect the supplied bridge package and its actual API before implementing the integration. If its literal package/import name is `codex_bridge`, preserve that name; the conceptual runtime component is Code-Bridge.
2. **LangGraph is the only annotation-workflow orchestrator.** It owns the graph state, node sequence, conditional routing, retry limits, checkpoints, and human-review interruptions.
3. **Astra is the visual reasoning provider.** LangGraph calls Astra through a small provider adapter. The adapter must use a verified, supported connection method. Do not invent an endpoint, SDK, authentication flow, model identifier, or bridge capability.
4. **Python owns deterministic work.** Image loading, hashing, resizing, cropping, coordinate transforms, validation, rendering, serialization, and export must be implemented locally and deterministically.
5. **Knowledge retrieval is conditional.** Exact annotation reuse is checked first. DINOv3 and Qdrant are used only when normal matching cannot establish an exact reusable annotation and semantic reference retrieval is useful.
6. **Similar is not identical.** A visually similar image may be supplied to Astra as a reference example. Never copy its bounding boxes to a different image unless a verified geometric transform maps them correctly.
7. **Quality assurance is visual as well as structural.** Generate overlays/previews and send them to Astra for visual inspection. Valid JSON alone does not prove that an annotation is correct.
8. **Corrections are bounded.** Configure a maximum correction-attempt count. Route unresolved cases to human review; never create an unbounded retry loop.
9. **Persist resumable state.** Use a LangGraph-compatible SQLite checkpointer or the repository's existing supported persistence implementation. Keep image binaries and large previews on the filesystem, not in SQLite.
10. **No runtime Codex agent.** Do not add a separate Codex planner, Codex agent loop, or Codex-controlled annotation logic. Use the supplied Code-Bridge package as the only external graph driver. If that package has an internal process/runtime dependency, document it as part of the bridge implementation; do not build a second application-level agent around it.

## Coding criteria

Write code that is **neat, clean, direct, and human-readable**.

- Prefer a small number of clear functions over layers of classes and factories.
- Do not create a class, wrapper, registry, manager, base class, or abstraction unless it removes real duplication or is required by a library/API.
- Avoid one-line helper functions that merely rename another function or add no meaningful separation.
- Keep functions focused. Separate I/O, transformations, validation, and orchestration when that makes behavior easier to understand or test.
- Use descriptive names. Avoid cryptic abbreviations and overly generic names such as `process_data` when a more specific name is possible.
- Add type hints to public functions and shared workflow state. Use comments to explain non-obvious decisions, not to narrate each line.
- Keep business rules in plain Python functions; do not bury them in graph wiring or provider-specific code.
- Do not use the visual model for arithmetic, schema validation, file operations, or coordinate conversion.
- Avoid premature concurrency. Add parallelism only after profiling shows a bottleneck and shared-state behavior is safe.
- Do not introduce microservices, Docker, a web server, a task queue, Kubernetes, or a cloud database unless explicitly requested.
- Do not introduce a new dependency when the standard library or an existing project dependency is sufficient.
- Use `uv` for dependency and environment management. Inspect `pyproject.toml`, Python version constraints, and `uv.lock` before changing dependencies. Do not replace or regenerate the lockfile without a reason.
- Keep configuration in a small number of readable files. Do not duplicate ontology or class-ID definitions in Python constants.
- Preserve existing repository conventions when they do not conflict with this architecture.

## Coordinate and annotation rules

- Use one canonical internal bounding-box representation: pixel coordinates `(x_min, y_min, x_max, y_max)` in the original image's top-left-origin coordinate system.
- Record the source image dimensions and every resize/crop transform required to map model-visible coordinates back to the original image.
- Validate finite numeric coordinates, positive width/height, image bounds, and ontology membership before export.
- Do not assume class IDs are zero-based. Read the explicit export mapping from the ontology/configuration and validate it.
- Preserve overlapping boxes when they represent distinct valid objects/classes. Overlap alone is not a reason to delete an annotation.
- Keep COCO and YOLO serialization in separate, small export functions that consume validated canonical records.

## Workflow and state rules

- Use a single shared LangGraph state schema for the current run. Keep it typed and compact.
- Store paths and metadata in graph state; do not put raw image bytes or large arrays into checkpoints.
- Give each run a stable `run_id`; make save/export operations idempotent for that run.
- Use explicit statuses such as `pending`, `running`, `needs_review`, `approved`, `rejected`, `completed`, and `failed` where applicable.
- Track correction attempts per image or region, not only as a global counter, so one difficult image does not consume every other image's retry budget.
- Human review must be resumable from a persisted checkpoint.
- Stream useful progress events through Code-Bridge without exposing secrets, image bytes, or unnecessarily large model payloads.

## Security and privacy

- Never hard-code API keys, tokens, passwords, or private URLs.
- Load credentials from environment variables or the existing approved secret mechanism. Provide `.env.example` with names only, never real values.
- Do not log full prompts, image content, credentials, or sensitive file paths by default. Log run IDs, image IDs, durations, statuses, and safe error summaries.
- Send only the image data and context required for the annotation task to the configured hosted provider. Document that hosted inference sends submitted image content outside the local machine.

## Required development sequence

1. Inspect the existing repository and the supplied Code-Bridge package. Report the actual bridge API, lifecycle, event format, and supported resume/cancel behavior before changing integration code.
2. Confirm how Astra is accessed in this environment. Do not infer that Code-Bridge automatically provides Astra inference.
3. Implement and test the smallest Code-Bridge-to-LangGraph vertical slice.
4. Add ontology loading, dataset discovery, exact-match reuse, and image preparation.
5. Add the Astra provider adapter and strict response parsing.
6. Add deterministic validation, preview generation, and visual QA.
7. Add bounded correction routing, optional human review, persistence, and exports.
8. Profile the end-to-end path and optimize only measured bottlenecks.

## Verification expectations

- Add tests for coordinate conversions, crop/resize transforms, ontology validation, exact-match reuse, response parsing, export formats, retry bounds, and graph resume behavior.
- Mock external bridge and Astra calls in unit tests. Do not require paid/hosted inference for the normal test suite.
- Add at least one end-to-end test using a tiny fixture dataset and a mocked visual provider.
- Run the repository's configured formatter, linter, and tests. First inspect the project to discover the actual commands; do not invent commands or claim tests passed when they were not run.
- Update the relevant documentation whenever an interface or workflow behavior changes.

## Source-of-truth documents

- `docs/architecture.md` — component boundaries and architecture diagram.
- `docs/workflow.md` — LangGraph stages, routing, and failure handling.
- `docs/interfaces.md` — Code-Bridge and Astra integration contracts.
- `docs/data-contracts.md` — shared state and annotation records.
- `docs/implementation-plan.md` — staged build and acceptance criteria.
- `.agents/skills/annotation-agent-engineering/SKILL.md` — reusable implementation procedure.

When instructions conflict, preserve the non-negotiable architecture and data-integrity rules above. Explain any unavoidable conflict before changing the design.
