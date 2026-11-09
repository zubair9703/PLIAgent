# Accepting an example of a new class

Status: target workflow, not an existing CLI command. An example teaches the runtime
what to look for through reference context. It does not change Astra's weights or
automatically extend a closed-set detector.

## User interaction

Accept an example through both notebook and a CLI JSON manifest. Require the image
and a user-confirmed bounding box identifying the intended component. A whole image
with several possible components needs a selection/correction before activation.
The system may suggest a box, but mark it proposed until the user confirms it.
An explicit instruction to register an already labeled example supplies that
confirmation; do not ask for the same approval again.

The registration input contains:

| Field | Requirement |
| --- | --- |
| Stable class key and display name | Unique; clear distinction from existing classes |
| Definition | Observable identity and purpose of the label |
| Inclusion/exclusion cues | Distinguishing features and likely confusions |
| Box policy | Whole assembly, visible extent or explicit component unit |
| Canonical class ID | Unused integer, chosen explicitly or proposed for acceptance |
| COCO and YOLO IDs | Unique explicit export mappings; do not infer canonical equality |
| Positive example | Image reference and original-pixel xyxy box |
| Optional examples/negatives | Different viewpoints and labeled lookalikes improve assessment |
| Approval/provenance | Actual user decision, source, registration ID and timestamp |

Example manifest structure, with a deliberately illustrative new class:

```json
{
  "registration_id": "spacer-example-001",
  "class": {
    "id": 10,
    "key": "bundle_spacer",
    "name": "Bundle spacer",
    "definition": "Visible spacer hardware holding parallel bundled conductors apart.",
    "coco_id": 10,
    "yolo_id": 10,
    "inclusion_cues": ["Hardware connecting distinct conductors in the same bundle"],
    "exclusion_cues": ["Vibration damper weights and a single PG clamp"],
    "box_policy": "Bound the visible connected spacer assembly; exclude long cable spans."
  },
  "positive_examples": [
    {"image": "examples/spacer.jpg", "bbox_xyxy": [120, 180, 340, 320]}
  ],
  "negative_examples": [],
  "approval": {"approved": true, "note": "User-selected example and class definition."}
}
```

This example neither registers a class now nor proves `examples/spacer.jpg` exists.
Validate its fields against an actual user-supplied image before use. The `approval`
field records a real UI/CLI submission; a model cannot manufacture approval by
generating this JSON. ID 10 is illustrative; check the active ontology for collisions.

## Validate and version atomically

1. Decode the primary image, hash it and record dimensions. Validate finite,
   positive-area, in-bounds coordinates in the original pixel frame.
2. Check class key/name/aliases and semantic conflicts with current classes. Ask for
   the distinction only if it is unclear; do not silently relabel an existing class.
3. Verify canonical/export ID uniqueness and the exporter's mapping constraints.
   Preserve IDs 0–9 and every previously assigned identity. Never reuse a retired ID
   for a different meaning. The current exporter requires YOLO IDs contiguous from
   zero; those explicit export IDs may differ from canonical IDs. Preserve existing
   mappings when appending a class and validate the entire new mapping.
4. Store a new immutable ontology version and example record with source hash,
   accepted geometry, definition version, registration ID and approval provenance.
5. Write an example crop with enough context and a labeled reference panel. Preserve
   its crop/resize transform. Store negatives as negative examples, not target boxes.
6. Atomically publish a new knowledge snapshot/ontology pointer only after all files
   validate. Repeating an identical registration returns the same version/IDs;
   changed content under the same registration ID is an explicit conflict.

New metadata fields must be introduced in typed contracts deliberately; the current
strict `Component` schema will reject arbitrary new keys. Keep recognition cues in
the reference schema or extend the ontology schema with a versioned migration.

## Detection after registration

New runs use the extended ontology and snapshot. The planner receives the new
definition, accepted positive image/box, display transform and any counterexamples.
It searches target images for instances supported by those cues, proposes view-pixel
boxes, requests closer context when necessary and runs ordinary/comparative QA with
the same new-class examples.

Do not restrict the returned class schema to the original ten IDs. Do not omit a
class because it has fewer than the normal two examples. Force at least the accepted
new-class example into relevant context; record which references were actually sent.
An example is a hypothesis about appearance, not proof of target presence.

If the configured detector explicitly supports the class, map its predictions and
have Astra correct/QA them. If it does not, label coverage `not_supported` and use
Astra's reference-based search for the new class while retaining detector proposals
for older classes. A promptable/open-vocabulary model may be used only if its actual
API and demonstrated capability are verified; do not assume any `.pt` model supports it.

## Isolation and reuse

- An in-progress or resumed run keeps its frozen ontology and knowledge. Do not add
  the class invisibly midway through a run; create a new run or explicit migration.
- Exact reuse includes ontology/coverage compatibility. An old approved image with
  no new-class search cannot be considered complete under the extended ontology,
  particularly when it was previously an empty negative.
- Old boxes may seed a new review only with provenance and a search for uncovered
  classes. Do not call that exact complete reuse.
- Existing COCO/YOLO exports remain unchanged. New exports use the new mapping and
  include it alongside the versioned ontology; preserve old ID meanings.

## Review, evaluation and training boundary

Low visibility, ambiguous similarity or unresolved class confusion routes to review.
One example is enough to register a class and attempt reference-guided detection,
not enough to guarantee reliable recall/precision. Do not claim detection capability
was verified without target-image results.

Evaluate on different images containing positive instances, clear absences and
confusing older classes. Keep knowledge examples separate from held-out evaluation.
Measure per-class misses, false positives, class errors and localization with matched
human labels. Include the new class in visual QA and manual correction examples.

Training is a separate optional user-requested workflow: collect reviewed labeled
examples, split by site/tower/scene to reduce leakage, train/evaluate and register a
new detector version. Do not silently start it during example registration.

## Suggested interfaces to implement

Add shared package functions for registration, inspection of accepted examples and
run configuration with a selected ontology version. Expose them in notebook cells and
CLI commands with discoverable help. Choose final names when implementing, update
tests/docs together, and mark proposed commands as proposed until they exist.

Acceptance tests cover duplicate registration, ID collision, invalid/ambiguous box,
metadata migration, restart during publication, original-ID preservation, new-class
prompt inclusion, unsupported detector fallback, independent evaluation, export
round trips and old-run snapshot isolation.
