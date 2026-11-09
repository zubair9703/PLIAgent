# Data contracts

`powerline_agent.contracts` contains validated public records and the sole
`WorkflowState` TypedDict. `config/ontology.json` is the class-definition source of
truth: the ten selected names and internal IDs are preserved. Each class has a stable
key, definition, aliases where applicable, and explicit `coco_id` / `yolo_id` fields.
Internal IDs need not begin at zero. YOLO export indices must be unique and contiguous
from zero; no implicit ID offset is applied.

An image record contains a stable locally assigned image ID, source path, SHA-256,
original width/height, and decoded format. Identity is never inferred from filename or
dimensions alone. Sources use the unrotated primary raster; MPO-in-JPG files are
supported. Preview/export PNGs use this same raster geometry.

An annotation contains `annotation_id`, `image_id`, `class_id`, `bbox_xyxy`,
`coordinate_frame=original_image_pixels`, source, status, review flags, and provenance.
Boxes are finite numbers `(x_min, y_min, x_max, y_max)` with top-left origin, positive
area, and bounds `0 <= x_min < x_max <= width`, similarly for y. Strings, booleans,
NaN, infinity, unknown classes, and duplicate annotation IDs are invalid. Overlap does
not imply duplication. IDs are assigned locally, not taken from provider output.

Each prepared view records the image ID, original dimensions, actual integer crop
rectangle, and visible dimensions. For view coordinates:

```
x_original = crop_left + x_view * crop_width / visible_width
y_original = crop_top  + y_view * crop_height / visible_height
```

Record the actual Pillow geometry after rounding; never reconstruct transforms from
filenames. Contact-sheet artifacts include local tile offsets and sizes; sheets are
used for browsing rather than model coordinate proposals.

An opt-in existing-box correction context additionally persists `existing_overlay_path`,
`existing_revision_id`, and `existing_annotation_labels`. Each label has an index,
stable annotation ID, class ID/name, canonical `original_bbox_xyxy`, crop-coordinate
`visible_bbox_xyxy` (null outside the crop), `crop_relation`, and review flags. Relations
are `inside`, `crosses_boundary`, or `outside`. Visible intersections are illustration
geometry only; canonical boxes are unchanged. Private paths remain local to the adapter.

The visual response contains task, image ID, `coordinate_frame=model_image_pixels`,
annotations, `qa_passed`, findings, detail regions, and uncertainty. Preview QA returns
findings rather than replacement annotations. The provider receives a JSON schema and
all fields are parsed again locally. Full invalid raw text is not logged or persisted.
Validated responses and concise findings are private audit artifacts.

Graph state contains request metadata, ontology/manifest/context/response/record paths,
knowledge snapshot/reference context paths and a snapshot-specific reuse namespace,
image IDs, current position, per-image corrections, current transport attempt, routing
issues, review IDs, statuses, and export paths. It contains no raster arrays, image
bytes, model client, open SQLite connection, or raw model response.

Per-image artifact records include canonical annotations, approval/QA state, attempt
count, preview path, response-audit paths, and any explicit human decision. Exact reuse
requires an approved compatible record and is revalidated and visually checked anew.

Knowledge snapshots contain source SHA-256 inventory, canonical adopted source records,
valid reference boxes, an exact-match index, per-class counts and quarantine reasons.
COCO categories map by exact ontology name/alias, never by source numeric ID. Complete
source records have `approval_origin=user_supplied_knowledge`, `qa_passed=false` and
`visually_reinspected=false` at snapshot level. Partial images have `needs_review`
status and are absent from the exact index; valid individual boxes can remain examples.
Source labels are adopted under the user's instruction, without fabricating model QA.

Reference context stores a snapshot ID, selected reference IDs, class names/IDs, original
crop boxes and pixel sizes, displayed sizes, gallery box geometry, excluded target hashes and the gallery
SHA-256. Provider payloads include only the subset needed to interpret the gallery.
Small example crops are enlarged for legibility; source pixel sizes are retained and
the provider is explicitly told that enlargement does not resolve missing visual detail.
Target annotation provenance includes the snapshot and reference IDs used; human edits
retain run-level knowledge provenance in their image record. No reference box is used
as a target proposal except verified exact-image reuse.

An optional knowledge focus policy identifies one ontology `class_key`, eligible source
groups, a bounded scene count, preferred source SHA-256 values, selection notes and
interpretation guidance. It contains no duplicated ontology class IDs. Its full contents
participate in snapshot identity and are saved as `focus-policy.json`. A missing class,
ineligible preferred image or source group without valid focused labels is rejected.

The supplemental focused gallery retains every valid annotation of that class in each
selected scene. Panel metadata records source image hashes, source crop geometry, visible
sizes, gallery origin, every source/reference ID, displayed boxes, source-edge flags and
selection reasons. Base and focused reference IDs are merged into target provenance.
Each gallery has an independently checked SHA-256. Target hashes are excluded from both.
Only display geometry and guidance are sent to the model; source paths and source-pixel
boxes remain local. A biased source panel is context, never a target proposal.

COCO maps boxes to `[x_min,y_min,width,height]`; its numeric IDs derive deterministically
from local canonical IDs and remain stable when reviewed images are added. YOLO maps
to explicit export index plus normalized center x/y and width/height. Only approved
images are copied into export image folders. Empty labels represent validated or
human-approved negatives, never missing annotations. Export manifests record ontology,
run ID, canonical provenance, and excluded statuses. YOLO output is intentionally unsplit.

## Proposal revisions

`record.json.annotations` contains the selected full-image proposal. The first valid
proposal is preserved under `initial_revision_path`; `active_revision_path` identifies
the selected revision when available. `pending_revision_path` references a correction
awaiting visual QA, not an exportable replacement. `proposal_history` records revision
IDs, preview/record paths, annotation counts, issues and dispositions (`initial`,
`held_for_review`, `pending_qa`, `accepted`, `rejected_by_qa`, or `qa_not_completed`).
Revision JSON and PNG files stay on disk, outside graph checkpoints.

The correction policy is `staged_visual_qa_v1`. An operationally interrupted legacy
record can retain `legacy-corrected-record.json` plus its overlay while restoring the
initial valid proposal. `correction_recovery_requires_review` prevents another ambiguous
correction call. Recovery does not certify the initial proposal or approve it for export.
