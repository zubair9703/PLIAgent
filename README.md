# Powerline component annotation agent

For the requested **direct OpenAI API + LangGraph ReAct** successor, see
[CLAUDE.md](CLAUDE.md) and the [Claude Code implementation handoff](docs/claude-code-handoff.md).
These are instructions and project skills; the runtime described below has not yet
been migrated.

A local Python application for **CLI and Jupyter**. Code-Bridge drives LangGraph;
LangGraph owns annotation routing; Astra supplies visual judgments; Python handles
images, geometry, validation, previews, and exports. There is no separate application
planner or model-controlled tool loop.

For a plain-language explanation of responsibilities, knowledge, round inputs,
corrections, QA and exports, read [the detailed agent guide](docs/agent-guide.md).

## Setup

Python 3.12+, `uv`, and (for real inference) the installed Codex CLI and an existing
ChatGPT login are required. Run commands from this project root:

```sh
uv sync --extra notebook
uv run powerline doctor
uv run powerline doctor --provider-check
```

The last command checks the account/model catalog without inference. The supplied
bridge archive is preserved; its source and documented extensions live under
`src/codex_bridge`. See [the discovery report](docs/bridge-discovery.md).

## Notebook

Open [notebooks/powerline_annotation.ipynb](notebooks/powerline_annotation.ipynb):

```sh
uv run --extra notebook jupyter lab
```

Select the project environment's Python kernel. The notebook uses top-level `await`
and defaults to an offline synthetic demonstration. It shows progress, canonical
annotation tables, source/overlay pairs, review decisions, restart recovery, and
exports. Set `RUN_LIVE = True` to use the configured `test_dataset` input; the initial
live selection is limited to one image. Change `RUN_ID` when changing configuration.
`KNOWLEDGE_DIR` defaults to `dataset`. Even the offline demo validates the source
labels locally and displays the selected reference gallery. The offline provider
returns synthetic boxes, so its output does not measure knowledge effectiveness.

Clear notebook outputs before sharing: executed cells can contain images and local
paths. The delivered notebook has no saved outputs.

## CLI

Create and run a reproducible offline demonstration:

```sh
uv run python -c "from pathlib import Path; from powerline_agent.demo import create_demo_images; create_demo_images(Path('outputs/demo-inputs'))"
uv run powerline annotate outputs/demo-inputs --provider demo --run-id knowledge-demo
uv run powerline status knowledge-demo
```

Real annotation explicitly enables hosted inference:

```sh
uv run powerline annotate test_dataset --knowledge dataset --limit 1 --run-id sample-001 --allow-hosted
```

Remove `--limit 1` for the full dataset after inspecting the sample. Submitted images,
derived crops, overlays, selected labeled reference crops, and required ontology context leave the local machine through
the configured hosted provider. The bridge uses your Codex ChatGPT login; no API key
or invented Astra endpoint is used. Use `codex login` if needed. Default model settings
are `gpt-6-astra`, medium effort, standard speed, a 120-second turn deadline, one
transport retry, and two correction rounds per image. All images are processed
sequentially. Model availability and service options are checked at request time.

Development tests are separate from normal annotation. The optional live smoke test
is a one-time connection check, not an additional test repeated for every image.
Normal new-image annotation includes proposal generation and visual QA; exact reuse
skips proposal generation but still receives visual QA.

To include existing target boxes during corrections, add
`--correction-context existing_boxes`. The notebook/Python equivalent is
`RunRequest(..., correction_context="existing_boxes")`. This opt-in setting sends
the selected proposal as numbered boxes and an aligned overlay, including crop-boundary
flags. Round 0 is still a fresh annotation pass. The default is `none`. Existing labels
are hypotheses to check, and corrections still require validation and visual QA.

## Review and recovery

Clear results are automatically approved only after local validation and visual QA.
Unresolved images are collected for review after the remaining images are processed.
Use `--require-review` to require human approval of all results.

The first valid proposal is preserved. Corrections are saved as separate revisions;
uncertain crop results cannot overwrite it. A crop that may duplicate an object crossing
its boundary goes to review. Other corrections must pass visual QA against the previous
overlay before becoming the selected annotations. The viewer and notebook expose the
initial proposal and correction history so a reviewer can compare them.

Inspect `outputs/RUN_ID/viewer.html`, previews, and `review-template.json`. Copy the
review template to a decision file and replace its placeholder rejection decisions.
Supply one decision for every pending image:

```json
{
  "IMAGE_ID": {"action": "approve", "note": "Inspected source and overlay"},
  "OTHER_IMAGE_ID": {"action": "reject"}
}
```

A `correct` decision requires a complete replacement `annotations` list containing
`class_id`, original-pixel `bbox_xyxy`, and optional `review_flags`. An explicitly
approved empty list is a reviewed negative image. Invalid edits cannot be exported.
Human approval is recorded separately from automated QA; it does not fabricate a QA pass.

```sh
uv run powerline resume sample-001 --decisions decisions.json
uv run powerline resume sample-001
uv run powerline export sample-001
```

The second command resumes operational interruption without a review decision; if
review is pending, it remains paused. Ctrl-C or notebook cell interruption cancels
the active graph and closes its inference client. Completed SQLite checkpoints remain.
An abrupt process/kernel loss can repeat a call whose response was not saved; already
saved responses are reused. Cancellation is foreground/in-process, not a background
service. Only one process may own a run. A changed source image requires a new run ID.

## Knowledge from `dataset`

`dataset` is the labeled knowledge source. `test_dataset` is the separate annotation
input used for software testing and live sample runs; it is never automatically added
to knowledge. This uses labeled examples as model context, without training model weights.

```sh
uv run powerline build-knowledge dataset
uv run powerline knowledge-status
```

The build finds nested `*.coco.json` files, maps category **names and aliases** to the
existing ontology, hashes source files, validates every box, and publishes a versioned
local snapshot. Source category numbers vary across folders and are not treated as
ontology IDs. Original images and annotations are never edited.

For the supplied dataset, validation found **287 images, 3,117 source boxes, and 3,053
valid reference boxes across all ten classes**. The remaining **64 boxes are outside
image bounds** and appear in the snapshot's `quarantine.json`; they are not clipped or
used as examples. The 43 affected images cannot supply complete annotations for exact
reuse, leaving 244 exact-reusable images. Individual valid boxes on those partial
images can still provide visual examples. Adoption records your instruction to use the
source labels; it does not claim a manual visual reinspection of every label.

The graph first checks complete, exact SHA-256/dimension/ontology-compatible reuse.
Reused annotations still pass through visual QA. Otherwise it creates a gallery with
up to `--examples-per-class 2` labeled crops for each class, preferring larger examples,
distinct source images, and source-group diversity. Every current target image hash
is excluded from reference selection. The gallery is passed to annotation, targeted
inspection, and visual QA. Reference coordinates never become target coordinates.
Selection is deterministic and class-balanced; DINOv3/Qdrant semantic search is deferred.

The default CLI and notebook also apply `config/jumper-knowledge.json`. This explicitly
biases an additional gallery toward **400 kV Tower 2 Site A**, which has 167 valid
jumper boxes across 37 source images. Six curated scenes carry 30 valid jumper labels:
dense loops, parallel cables, tower occlusion, side views and termination context.
The 20 general examples remain available. Larger scene panels retain all valid jumper
boxes in each selected image, so the model can compare cable routes and nearby hardware.

Focused guidance emphasizes visible continuity, separate parallel cables, crossing
versus connection ambiguity, visible-only extents, and uncertainty at occlusions.
It never permits copying source boxes or inventing hidden paths. If a curated image is
in the target batch, it is excluded; a distinct eligible Tower 2 Site A scene is chosen
using box-overlap/count as a context-ranking heuristic. This is intentional example
bias, not model training, semantic retrieval, or evidence of improved accuracy.

The focus policy is validated and included in the knowledge snapshot identity. Changing
it requires a new run ID; existing runs retain their saved policy and galleries. Use
`--no-knowledge-focus` to keep only general examples, particularly with a different
knowledge dataset that does not contain the configured source images. Python callers
enable the focus using `knowledge_focus_path=Path("config/jumper-knowledge.json")`;
the library default is `None` to preserve explicit configuration and old runs.

There are no exact image-hash matches between the supplied knowledge and test folders.
Their integration therefore exercises visual example context rather than copying labels.
Each result records its knowledge snapshot and reference IDs. Resume keeps that snapshot;
changed source labels take effect in a **new run ID**. A changed reference image requires
a new snapshot if its saved gallery has not yet been built.

CLI and notebook defaults enable `dataset`. Python callers specify
`RunRequest(inputs=[Path("test_dataset")], knowledge_dir=Path("dataset"), ...)`.
Use `--no-knowledge` or `knowledge_dir=None` only to explicitly disable examples.
Snapshots live in `.state/knowledge`, run galleries in `outputs/RUN_ID/knowledge`, and
the notebook displays counts, quarantined-label locations, and the exact gallery used.
The notebook's `KNOWLEDGE_FOCUS` setting controls the biased gallery and displays its
selection notes and cable interpretation guidance. See [the curated jumper examples](docs/jumper-knowledge.md).

## Existing labels and exact reuse

The ontology preserves the selected ten class IDs in `config/ontology.json`. It defines
whole insulator strings and boxes for clearly visible missing-pin mounting locations.
The original class spelling `Coronary Ring` is preserved. Overlap alone never removes
boxes. `Perfect` describes visible appearance, not a certified equipment condition.

```sh
uv run powerline import-labels annotations.coco.json --images /path/to/images --format coco
uv run powerline import-labels /path/to/labels --images /path/to/images --format yolo --class-map classes.json --approved
```

Imports are unapproved by default. `--approved` explicitly adopts validated source
labels as reviewed. YOLO requires a JSON mapping of source indices to ontology IDs or
exact names/aliases; numeric IDs are never guessed. Canonical records/manifests are
also supported. Missing label files are not imported as negative examples.

Reuse requires approved status, exact SHA-256, matching dimensions, and matching
ontology content. Demo and real-provider annotations use separate reuse namespaces;
knowledge-guided results additionally use their snapshot ID. Explicitly adopted
imports remain eligible for exact reuse. No DINOv3/Qdrant dependency is installed.

## Outputs

Each run stores an input manifest, ontology snapshot, canonical records, prepared
images, transforms, validated responses, previews, a contact sheet, HTML viewer, safe
events, and `report.json`. SQLite files under `.state` hold checkpoints and metadata.
No image bytes or arrays are checkpointed. Proposal/QA artifacts are private files;
ordinary progress logs contain only IDs, statuses, timestamps, and timings.

`exports/current.json` points to an atomically published export revision. COCO includes
stable numeric IDs; YOLO includes normalized labels and explicit `classes.json`.
Images are exported as unrotated primary-frame PNGs, matching canonical coordinates.
Only approved images appear in either export. Failed, pending, and rejected images
are excluded entirely. The YOLO dataset is unsplit; assign independent scenes to
training/validation before training. Export manifests retain provenance and exclusions.

## Verification

```sh
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest -q
```

Normal tests mock all model reasoning. They decode every supplied `test_dataset` image,
validate every supplied knowledge label, run photographs from both sites with the real
reference gallery through the mocked workflow, and execute the notebook twice in clean
kernels. Notebook and CLI canonical annotations and COCO exports are compared. Tests
also cover frozen knowledge across restart, invalid-box quarantine, snapshot idempotency,
and exclusion of target images from references. Those test photographs are unlabeled, so pipeline checks
and object counts do not establish annotation accuracy. Jupyter tests require local
loopback ports for the kernel. The original dataset is never modified.

An optional real-model test sends one prepared image from `test_dataset`:

```sh
POWERLINE_LIVE_TEST=1 uv run pytest tests/test_live.py -q
```

This uses account inference allowance; it is skipped by default. Reports contain
per-stage timing totals. Profile the real inference path before enabling concurrency
or adding semantic retrieval. See [architecture](docs/architecture.md),
[workflow](docs/workflow.md), [interfaces](docs/interfaces.md), and
[data contracts](docs/data-contracts.md).

A user-authorized hosted check on two test images has now returned valid Astra
responses through the full application graph. Both images remained `needs_review`;
neither was automatically approved or exported. Hosted overlay QA was not reached.
See the [live verification record](docs/live-inference-check.md) for the exact scope,
retry outcome, saved artifacts, and remaining limitations.

A subsequent five-image random Site A batch also exercised hosted overlay QA:
two images were approved as negative examples and three remain in human review.
Its streamed previews, per-image timings, seed and verification artifacts are under
`outputs/site-a-random-five-001`. Total elapsed time was 16m 44s, including a QA-note
handling repair and checkpoint resume; that overhead is recorded separately in the
execution notes and included in the first image's timing.
