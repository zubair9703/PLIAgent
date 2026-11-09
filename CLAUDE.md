# Powerline annotation agent

## Scope and status

This file instructs Claude Code when developing this repository. Claude Code is a
development tool, not a component of the annotation application's runtime.

The user requested the architecture below on 2026-11-08 and explicitly scoped this
delivery to **instructions and skills**. The Python application has not yet been
migrated. Inspect source before claiming that any target feature works.

The new design supersedes older instructions requiring Code-Bridge. Preserve the
existing data-integrity, review, notebook and persistence guarantees. Existing
runtime documentation describes the bridge-based baseline; use
[the handoff](docs/claude-code-handoff.md) to distinguish it from the target.

## Target architecture

```text
CLI / notebook
       |
Shared async powerline_agent API
       |
LangGraph: bounded ReAct decisions, tools, checkpoints, review
       |                         |
Python tools                 OpenAI Responses API
images / geometry            gpt-6-astra
optional ML detector         proposal / correction / visual QA
       |
SQLite metadata + filesystem artifacts + COCO / YOLO exports
```

- Remove `codex_bridge` from the active runtime during migration. Move its useful
  deterministic lifecycle functions into `powerline_agent`; do not merely rename
  its inference subprocess or retain it as an indirect dependency.
- Use the official OpenAI Python SDK and `OPENAI_API_KEY` for direct Responses API
  calls. Do not use Codex CLI authentication or a Claude API model for annotation.
- LangGraph alone owns orchestration, tool dispatch, budgets, checkpointing,
  cancellation and human-review interruptions. ReAct runs inside this graph.
- Astra chooses permitted inspection actions and proposes annotations. Python
  executes tools and enforces geometry, class membership, persistence and approval.
- A configured compatible ML detector supplies draft boxes before Astra refinement.
  No detector means Astra-only proposals. Exact approved-image reuse comes first.
- An accepted new-class example extends a versioned ontology and reference snapshot.
  It does not automatically train a detector or prove detection accuracy.

## Essential invariants

1. Canonical boxes are finite `(x_min, y_min, x_max, y_max)` pixels in the original
   primary image, top-left origin. Validate positive area and image bounds.
2. Record every crop, resize and detector preprocessing transform. Astra returns
   coordinates in its declared target view; Python maps them back exactly once.
3. Preserve all ten existing ontology IDs and explicit COCO/YOLO mappings in
   `config/ontology.json`. New classes add IDs; never renumber old classes.
4. Box complete visible insulator strings. Missing cotter pins require a visible
   empty mounting location. Blur, hidden geometry and occlusion mean uncertainty.
5. Preserve distinct overlapping objects, especially jumper cables. Overlap alone
   never justifies deletion or merging. Reference-image boxes never become target
   boxes without a verified geometric mapping.
6. Preserve the initial proposal and every correction candidate. Promote a
   correction only after structural checks and comparative visual QA. A later
   response is not inherently better. Failed QA leaves the selected baseline intact.
7. Keep unresolved images `needs_review`. Export only approved records, including
   explicitly approved empty images. Do not turn failures into negative examples.
8. Use stable `run_id` checkpoint thread IDs. API response IDs are separate.
   Repeated calls, review submission and export must be idempotent.
9. Persist compact state and artifact references; never image bytes/base64 in
   SQLite. Materialize image messages transiently when calling OpenAI.
10. Record system, human, AI and tool messages with provenance and call IDs. Public
    progress streams exclude full prompts, raw responses, credentials and images.
    Do not request or fabricate hidden chain-of-thought; use brief observable findings.
11. CLI and notebook share package functions. Notebook cells use top-level `await`,
    with no `asyncio.run()`, event-loop patching or `sys.path` changes.
12. Cancellation closes inference streams/resources and preserves checkpoints.
    A request interrupted before durable receipt may need to be issued again;
    do not promise exactly-once hosted billing.

## Which skill to use

Read only the skills and references relevant to the requested work.

| Task | Claude Code skill |
| --- | --- |
| Replace bridge transport and lifecycle integration | [/powerline-openai-migration](.claude/skills/powerline-openai-migration/SKILL.md) |
| Build ReAct routing, tools, messages and durable execution | [/powerline-react-workflow](.claude/skills/powerline-react-workflow/SKILL.md) |
| Build or explain Astra proposal inputs and correction rounds | [/powerline-box-proposal](.claude/skills/powerline-box-proposal/SKILL.md) |
| Use detector weights to supply proposals to Astra | [/powerline-model-proposals](.claude/skills/powerline-model-proposals/SKILL.md) |
| Accept an example for a new class and detect it | [/powerline-new-class](.claude/skills/powerline-new-class/SKILL.md) |
| Implement visual QA, revision selection, review and exports | [/powerline-qa-review-export](.claude/skills/powerline-qa-review-export/SKILL.md) |

Project skills live at `.claude/skills/<name>/SKILL.md`. Supporting documents are
implementation specifications, not installed runtime features. `/skill-name` invokes
a development procedure; it is not a new `powerline` CLI subcommand.

## Repository map

- `src/powerline_agent/contracts.py`: request, ontology, annotation and graph schemas.
- `api.py`, `cli.py`, `notebook.py`: shared execution and presentation interfaces.
- `workflow.py`: current graph; replace fixed inference routing with bounded ReAct.
- `provider.py`: current prompts, attachment payload and strict response parsing.
- `images.py`, `revisions.py`: transforms, previews, staged correction policy.
- `knowledge.py`, `reference_focus.py`: exact reuse, galleries and jumper examples.
- `storage.py`, `imports.py`, `exports.py`: persistence and validated interchange.
- `dataset/`: user-supplied labeled knowledge; `test_dataset/`: evaluation images.
- `config/jumper-knowledge.json`: Tower 2 Site A focused jumper selection.
- `notebooks/powerline_annotation.ipynb`: shared-API demonstration.
- `tests/`: offline regression and opt-in live coverage.

## Configuration policy

Keep settings in typed run requests and a small number of versioned files.
Target exercise profile: `gpt-6-astra`, high effort, fast service tier, 3072-pixel
longest edge, two correction rounds, one transport retry, sequential processing,
both export formats, existing-box context enabled and automatic approval after QA.
The current runtime still defaults to medium/standard and optional existing-box
context. Do not silently reinterpret old requests when implementing new defaults.
Hosted inference remains explicitly enabled per run; the offline demo stays default
in the notebook. Honor authorization already given for the requested run.

Use `OPENAI_API_KEY` from the environment and name-only `.env.example` entries.
Do not log credentials or load `.env` implicitly without documenting that choice.
Validate model, image-detail and service-tier support against official OpenAI docs
and the installed SDK. Never silently substitute a model or service tier.

## Coding criteria: simple, neat and human-readable

- Write code another developer can understand on the first reading. Prefer the
  clearest correct solution over clever, compressed or overly generic code.
- Use descriptive names for functions, variables, files and configuration fields.
  Avoid unexplained abbreviations and vague names such as `process_data`.
- Keep functions focused and reasonably short. Separate image I/O, geometry,
  validation, inference and graph routing when that makes the flow easier to follow.
- Prefer plain functions and typed records. Add a class, wrapper, factory or registry
  only when it removes real duplication or a library/resource lifecycle requires it.
- Avoid one-line forwarding helpers, deep inheritance, hidden side effects and
  speculative abstractions. Do not build a general framework for one workflow.
- Keep business rules in readable Python functions; graph wiring and provider code
  should make their calls explicit rather than hide those rules.
- Add type hints to public functions and shared data. Use short docstrings for
  contracts and comments for non-obvious reasons, not narration of every statement.
- Keep configuration and ontology definitions in their source files. Avoid duplicated
  constants, prompts and validation logic that can drift apart.
- Handle errors clearly with specific exceptions and actionable safe summaries.
  Do not silently swallow failures, clip invalid boxes or disguise a fallback.
- Use consistent Ruff formatting. Test observable behavior and important invariants;
  avoid redundant tests that merely repeat the implementation.
- Keep changes scoped and dependencies minimal. Optimize only measured bottlenecks;
  preserve readability, sequential behavior and correctness first.

Apply these criteria to every skill, implementation change and code review.

## Development and verification

Use Python 3.12+ and `uv`. Inspect `pyproject.toml` and `uv.lock` before dependency
changes. Prefer existing small functions over new registries, factories or services.
Add `openai` when implementing the adapter; make detector dependencies optional.
Do not add a web server, queue, cloud database or a second agent framework.

Current verification commands:

```sh
uv sync --extra notebook
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest -q
uv run --extra notebook jupyter lab
```

Use mocks for normal tests. Preserve coverage of MPO primary-frame decoding,
transforms, explicit ID mappings, overlaps, exact reuse, parsing, bounded retries,
cancellation, persisted review, notebook restart and CLI/notebook equivalence.
Add meaningful tests for message replay, tool-call idempotence, ML provenance,
new-class versioning and correction rollback. Execute the notebook in a clean kernel
with hosted calls disabled and clear committed outputs.

An opt-in live smoke test must use the new API path before claiming direct OpenAI
inference works. Existing bridge-run reports are historical evidence only.

For implementation order, acceptance criteria, full message templates, complete
proposal inputs and external specification sources, read
[docs/claude-code-handoff.md](docs/claude-code-handoff.md).
