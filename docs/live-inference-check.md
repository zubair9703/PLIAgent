# Hosted Astra check — 6 November 2026

The user explicitly enabled hosted inference after offline verification. Two images
from `test_dataset` were run through the existing CLI → Code-Bridge → LangGraph →
Astra adapter, using the `dataset` knowledge snapshot and 20 labeled reference crops.
The original source images and labels were unchanged.

Configuration: `gpt-6-astra`, medium reasoning, standard speed, 3072-pixel overview,
two correction rounds per image, one transport retry, and a 300-second turn timeout
for this check. The application's default timeout remains 120 seconds.

| Run ID | Valid hosted responses | Final draft boxes | Outcome |
|---|---:|---:|---|
| `astra-hosted-sample-001` | 1 annotation + 2 crop inspections | 113 | `needs_review` |
| `astra-hosted-sample-002` | 1 annotation + 2 crop inspections | 20 | `needs_review` |

One additional call in the second run timed out; its single permitted retry succeeded.
All six returned responses passed strict parsing and their saved canonical boxes passed
ontology, finite-coordinate, positive-area and image-bounds validation. Progress events
contained metadata only. The first run was reopened in a fresh process without new
inference or duplicate exports, retaining its persisted human-review interruption.

Both images still had unresolved class/coverage and small-hardware uncertainty after
the bounded corrections. Missing cotter pins were not inferred from invisible details.
The wide scene also accumulated overlapping draft proposals through crop inspection;
its box count is not a verified object count. Neither image was approved. COCO and YOLO
exports correctly exclude both images, so neither becomes a false negative example.

These runs verify real hosted image transmission, structured responses, knowledge
attachment, coordinate validation, bounded correction/retry and persisted review.
They do **not** establish annotation accuracy or an automatically approved result.
Neither run reached `review_preview`: unresolved proposals went to human review before
the source/overlay QA node. Hosted overlay QA remains unverified by these samples.

Local artifacts are under `outputs/astra-hosted-sample-001` and
`outputs/astra-hosted-sample-002`: `viewer.html`, original-coordinate draft records,
previews, response audit files, `report.json`, `review-template.json`, and a compact
`live-verification.json`. These private local artifacts are excluded from version control.

Inspect the source and preview before supplying review decisions. Review is available
through the existing notebook cells or:

```sh
uv run powerline status astra-hosted-sample-002
uv run powerline resume astra-hosted-sample-002 --decisions decisions.json
```

The separate optional `tests/test_live.py` provider smoke test was not invoked in this
check; the actual application graph was exercised instead. Offline tests remain the
default and no hosted inference is enabled automatically for future runs.

## Subsequent five-image Site A batch

At the user's request, `site-a-random-five-001` uniformly sampled five of the 38 images
in `test_dataset/400KV_Tower_1_Site_A/image`, without replacement, using saved seed
`2933423366`. Processing remained sequential. Safe events and draft overlays were
streamed to a local, automatically refreshing `live.html`; selection, timing and
verification JSON files and a combined `preview-summary.png` are saved with the run.

| Filename suffix | Image processing time | Final box count | Status |
|---|---:|---:|---|
| `0002_Z.JPG` | 5m 58s | 0 | approved negative |
| `0007_Z.JPG` | 3m 15s | 63 | needs review |
| `0010_Z.JPG` | 2m 11s | 22 | needs review |
| `0023_Z.JPG` | 3m 25s | 16 | needs review |
| `0034_Z.JPG` | 1m 47s | 0 | approved negative |

End-to-end wall time, including setup, repair/resume, export and final display update,
was **1003.566 seconds (16m 44s)**. Measured inference waits totaled **946.876 seconds
(15m 47s)**. Per-image intervals use streamed `image.started` / `image.finished`
timestamps. The exact values are in `timing-report.json`.

The first image exposed a QA contract bug: an informational note was incorrectly
treated as failure even though Astra returned `qa_passed=true`, no uncertainty and
no detail requests. The graph now uses the explicit QA verdict; uncertainty, invalid
geometry, requested detail regions and review flags still prevent approval. The
adapter instructions clarify the distinction. The same durable run was interrupted
and resumed after the fix. Its first-image time includes extra calls and repair time;
it is not a clean baseline benchmark. Twenty focused workflow/provider tests and Ruff
checks passed, including a regression test for successful QA with an informational note.

This batch received 17 valid hosted responses, including four overlay-QA responses,
with no transport failures. One active QA call was interrupted during repair and has
no saved response. Hosted source/overlay QA and automatic approval are now verified
for the two negative images. Neither contains identifiable requested ontology classes.
The other three images retain 101 draft boxes for human review; they and their image
files are excluded from training exports. COCO/YOLO contain only the two approved
negative examples. No annotation-accuracy claim is made for the unresolved boxes.

Final checks reproduced the seeded selection, verified unchanged source hashes,
validated all canonical geometry, confirmed all five previews, and checked approved-only
exports and safe progress events. `execution-notes.json` records the repair; the complete
stream remains in `events.jsonl`.


## Second five-image batch with jumper knowledge

`site-a-random-five-002` used seed `2059964433` to sample five distinct images from
the 33 remaining Site A images after excluding the first batch. It used the new
`tower2-sitea-jumper-complexity-v1` policy: six curated Tower 2 Site A contexts with
30 valid jumper labels, alongside the 20 general component examples. The frozen
knowledge snapshot is `975cb497389be77c5376a08b2732a0ac1eae9bb6644187f2b0c203582c400d99`.
The model, reasoning, speed, timeout and correction/retry limits matched the prior batch.
No runtime implementation changed during this run.

| Filename suffix | Image time | Final boxes | Jumper proposals | Status |
|---|---:|---:|---:|---|
| `0005_Z.JPG` | 2m 34s | 4 | 0 | needs_review |
| `0018_Z.JPG` | 4m 33s | 46 | 14 | needs_review |
| `0020_Z.JPG` | 4m 57s | 121 | 9 | needs_review |
| `0037_Z.JPG` | 1m 49s | 0 | 0 | approved negative |
| `0038_Z.JPG` | 1m 55s | 0 | 0 | approved negative |

Wall time was **955.223 seconds (15m 55s)**;
measured inference waits totaled **935.448 seconds
(15m 35s)**. There were 14 valid hosted responses,
including three source/overlay QA responses, with no transport failures. All five
images received the focused knowledge context.

The two approved images are negative examples. Three unresolved images retain
171 draft boxes, including 23 jumper proposals, and are excluded from COCO/YOLO
training exports. Their counts are proposals, not verified object counts; crop
corrections and occlusions still require review for coverage, identity and possible
duplicate proposals. Small unresolved hardware was not treated as proof of missing pins.
This was a new random batch, not a paired before/after accuracy evaluation of the policy.

Final checks reproduced the random selection, verified unchanged source hashes,
validated canonical geometry, verified both gallery hashes and focused provenance,
confirmed five previews, checked approved-only COCO/YOLO exports, and verified that
progress events contain metadata only. Artifacts under `outputs/site-a-random-five-002`
include `live.html`, `preview-summary.png`, `timing-report.json`, `events.jsonl`,
`review-summary.json`, `review-template.json`, and `verification.json`.


## High/fast rerun and correction repair

`site-a-five-high-fast-003` used the same five inputs and reference gallery pixels as
`site-a-random-five-002`, with high reasoning and fast (priority) service. A separate
state directory forced fresh annotation calls instead of reusing approved negatives.
The bridge verified both overrides before inference.

The user identified regression during later corrections. Execution was interrupted
while `0020` was in its second crop pass. The old merger combined uncertain partial
crop boxes with retained whole-object boxes. The correction-preservation fix and its
local replay evidence are documented in [correction-regression.md](correction-regression.md).

After 71 offline tests passed, the same run was resumed. Its first three initial drafts
were restored, their old corrected versions were archived, and those images went to
review without new correction calls. Only the two untouched images received new hosted
annotation and ordinary visual QA.

| Image suffix | Selected initial boxes | Archived corrected boxes | Final status |
|---|---:|---:|---|
| `0005` | 0 | 4 | needs review |
| `0018` | 26 | 45 | needs review |
| `0020` | 100 | 118 | needs review |
| `0037` | 0 | — | approved negative |
| `0038` | 0 | — | approved negative |

There were 12 saved valid hosted responses, including two ordinary overlay-QA responses,
with no transport failures. One active correction was cancelled without a saved response.
The three review images retain 126 initial draft boxes (14 jumper proposals); none is
exported. Only the two QA-approved negative images enter COCO/YOLO exports. In particular,
`0005` remains a review case, not an approved negative just because its initial set is empty.

Wall time includes the software repair interruption. This is not a clean benchmark of
high/fast versus medium/standard, and restored initial drafts are not certified ground
truth. Final checks verified original image and initial model-input hashes, unchanged
knowledge/gallery hashes, canonical geometry, three recovery backups, selected-versus-
initial revision equality, metadata-only progress, and approved-only exports.

Artifacts include `viewer.html` with revision links, `correction-investigation/index.html`,
`correction-recovery.json`, `repair-summary.json`, `verification.json`, `timing-report.json`
and the saved event stream. Resume review using the isolated state directory:

```sh
uv run powerline resume site-a-five-high-fast-003 --state-dir .state/site-a-five-high-fast-003 --decisions decisions.json
```
