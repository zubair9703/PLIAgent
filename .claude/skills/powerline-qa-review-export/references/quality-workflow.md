# Quality, review, persistence and export

These requirements preserve the existing working behavior while adding direct API,
ReAct, detector and new-class capabilities. Target additions are explicitly identified.

## Structural validation

Validate strict response/tool schema, task/image/view identity, ontology membership,
finite numeric coordinates, positive dimensions and image bounds. Preserve distinct
overlapping boxes. Convert coordinates in Python and validate the canonical result.
An invalid proposal remains evidence of a failed attempt, not a negative annotation.

## Revision lifecycle

Maintain immutable initial and candidate records with source, prompt/config versions,
ontology/snapshot, parent revision, response/tool IDs, detector lineage when present,
findings, flags, annotations and preview artifacts.

| Disposition | Effect |
| --- | --- |
| `initial` | Preserve R0 as the first selected draft, without approving it |
| `held_for_review` | Retain a candidate separately because it has uncertainty/issues |
| `pending_qa` | Structurally acceptable candidate awaiting visual comparison |
| `accepted` | QA and local promotion checks passed; candidate may become selected |
| `rejected_by_qa` | Keep prior selection; preserve rejected candidate for inspection |
| `qa_not_completed` | Keep prior selection after interrupted/failed QA |

Candidate selection and image approval are separate. An accepted revision does not
override a run-level human-review requirement. Empty proposals follow the same rules.

## Visual QA

Use the independent QA system/human templates from the message reference. Ordinary
QA receives source and selected overlay. Correction QA receives source, candidate
and selected-baseline overlays. Both receive active ontology, relevant galleries,
numbered labels, findings, view transforms and applicable detector/new-class context.

Check misses, unsupported objects, wrong classes, extents, missing-pin evidence,
whole-string policy and separate overlapping cable identities. Comparative QA also
checks lost valid objects, duplicated boundary fragments, merged loops and degradation.
QA returns findings/verdict, never replacement boxes. An informational finding alone
does not fail QA; actionable defects, uncertainty, detail requests or review flags do.

Local promotion requires structural success, matching version/revision IDs, a passing
visual verdict and no unresolved issue. Stale QA cannot approve a newer candidate.
On failure, keep the earlier selected proposal and inspect another useful view if
budget remains; otherwise stop for review. Do not automatically prefer the final round.

For detector-derived R0, keep raw D0 available for comparison. Detector scores cannot
overrule visual evidence. For a new class, QA receives the same accepted definition
and references used for detection. Reused annotations also undergo visual QA.

## Human review

Finish independent batch images, then persist a LangGraph interruption containing
pending image IDs and safe summaries. The UI shows source, selected overlay,
candidate history and correction differences. Never show a rejected candidate as
the selected result. Preserve selected boxes even if the image remains unresolved.

Decision bodies are the current `approve`, `correct`, `reject` semantics:

- Approve accepts the reviewed selected set.
- Correct supplies a **complete** replacement list in original-image pixels, not
  merely changed boxes. Validate it and regenerate previews.
- Reject excludes the image from valid exports.

Target addition: bind decisions to run/image, ontology and selected revision ID,
record a decision ID, and reject stale/conflicting repeats. Identical repeated
submissions return the already-applied result. Batch decisions must cover the pending
review set unless partial-review support is deliberately implemented and tested.

Human decisions are authoritative user input after validation; record human provenance
without forging a model QA pass. A human-corrected approved result need not be sent
back into an automatic correction loop that could undo the user's edits.

## Persistence and cancellation

Use SQLite checkpoints/compact metadata and filesystem images, previews, messages,
responses and revisions. Keep stable run IDs as graph thread IDs, separate from
OpenAI response IDs. Use atomic file replacement and idempotent revision/export keys.

The run manifest freezes input hashes, ontology, knowledge, prompt/provider/model
settings, detector hash/settings and runtime schema version. Same run ID with changed
inputs/settings is rejected or explicitly migrated; it is not silently overwritten.
Keep a single foreground owner/process lock. Reconstruct resources after notebook
restart; persisted handles are not Python task objects.

Support cancellation from Ctrl-C, cell interruption and `cancel_run`. Close the
stream/client, stop local work as supported, release locks and preserve checkpoints.
Operational resume supplies no human decision; review resume supplies validated
decisions. Never reset retries/corrections on restart. Preserve saved successful
responses to avoid unnecessary repeated hosted calls.

## Safe progress and local inspection

Stream allowlisted event fields: run/image ID, stage/event, round, safe tool name,
status, count, duration, budget remaining and safe error code. Do not stream raw
provider chunks, full prompts, message bodies, base64 or machine-specific paths.

Persist full application message history locally as references and JSON content for
explicit inspection, with API secrets excluded. Record model-call timing, tool timing,
QA/correction timing and total run wall time distinctly. Token usage and actual
service tier may be reported when returned by the provider. Do not enable automatic
cloud tracing of image/message payloads by inheriting ambient tracing configuration.

## Export rules

Consume only validated approved canonical records. Produce separate small serializers:
COCO uses configured category IDs and pixel xywh; YOLO uses configured class IDs and
normalized center/width/height. Write original primary-frame images consistently
with their exported coordinates and record the ontology/mapping version.

Only an approved image with zero boxes is a valid negative. Pending, running,
needs_review, failed and rejected images are excluded, not exported with empty labels.
Do not mix unreviewed new-class attempts into training data. A new ontology's export
must use its own compatible mapping and coverage.

Keep canonical records, source/overlay previews, static HTML viewer, run report,
correction summaries and both export formats. Publish atomically and idempotently;
repeated export does not append duplicate images or annotations. Show incomplete
coverage clearly in the report. Existing exports are unsplit; do not invent train/test
splits unless requested and evaluated for site/tower leakage.

## Notebook and CLI parity

Both call the same package API. The notebook configures paths, ontology/knowledge,
provider settings, optional detector and accepted new-class version. Offline fixture
execution stays the default; live images require explicit enablement.

Include progress, annotation tables, source/overlay previews, round comparison,
review cells, cancel/inspect/resume and exports. Use top-level `await`, project-relative
paths, no `sys.path` edits, and cleared outputs in the committed notebook.
Preserve `uv sync --extra notebook` and `uv run --extra notebook jupyter lab`.

## Meaningful verification

Retain the existing transformation, MPO, class mapping, parsing, overlap, reuse,
retry, review and export tests. Extend fixtures for:

- Worsening crop correction held without changing selected boxes.
- Stale/mismatched QA verdict, failed QA transport and cancelled QA.
- ML-only false positive removed, missed object added and uncertain new class held.
- Approved empty image versus failed/unsupported-model empty result.
- Exact reuse blocked by an added-class coverage change.
- Complete human correction, rejection and idempotent review replay.
- Tool/message replay after restart, budgets preserved and no image bytes in SQLite.
- CLI and clean-kernel notebook producing equivalent canonical results.
- COCO/YOLO round-trip dimensions, class IDs, box counts and excluded image IDs.
- Progress streams and saved public reports excluding sensitive data.

Use the same five sample images, frozen knowledge, saved initial proposals and
comparable budgets for a controlled correction comparison. Random fresh R0 calls
can vary, so they cannot isolate the effect of ReAct or existing-box context.
Measure matched-object precision/recall, class/extent errors, harmful edits, review
rate, time and usage against human references. More boxes or more accepted images
alone are not accuracy evidence.
