# Existing-box correction context

This experiment adds the selected Astra proposals to later annotation calls, without
changing the ontology, source images, reference selection, or model settings. Enable it
with `--correction-context existing_boxes` or the same `RunRequest.correction_context`
field from a notebook. The default remains `none`; the setting is saved with the run.

Round 0 receives the full prepared target and the reference galleries. Corrections
add a numbered overlay aligned with their prepared target, plus all selected box IDs,
classes, original coordinates, crop-visible intersections, and review flags. Python
marks each box inside, crossing, or outside the crop. Off-crop boxes have no visible
intersection. Canonical geometry is never clipped to create the illustration.

The model is asked to check the existing proposals as hypotheses, preserve supported
objects, describe edits by box index, and avoid clipped duplicates of retained objects.
Its crop response replaces only wholly contained boxes; boundary-spanning objects
remain selected unless a later human decision changes them. An uncertain candidate
is held separately. A later correction receives the selected revision, not a silently
promoted uncertain candidate. Comparative QA is still required for automatic promotion.

The saved experiment is `site-a-existing-boxes-004`, using the same five samples as
`site-a-five-high-fast-003`, with Astra high effort / fast speed, two correction attempts,
one transport retry, and 300 seconds per call. Its state directory is
`.state/site-a-existing-boxes-004`. Initial annotation calls are fresh; the old target
annotations are not imported as approved knowledge. The approved-label knowledge
snapshot, 20-example gallery, and six-scene jumper gallery are checked against the
previous run by hash. Source hashes and prepared round-0 image hashes are also checked.

Artifacts are in `outputs/site-a-existing-boxes-004/`: `live.html` compares revisions,
`viewer.html` shows selected results, `experiment-report.json` records timing and
per-round candidates/context counts, and `verification.json` records artifact checks.
Each correction's `context-N.json` and `existing-boxes-N.png` record what prior boxes
were supplied. `events.jsonl` contains safe progress metadata, not model responses.

The historical comparison is not a controlled accuracy benchmark: initial model
responses can differ, and the historical run used the unsafe merger before it was
repaired. Box-count growth and references to existing IDs describe observed behavior;
they do not measure precision/recall. A conservative boundary-overlap guard can hold
distinct but unresolved cables for review. That is not proof that they are duplicates.

Verification includes five tests for crop transformations, overlapping boxes, aligned
overlays, private-path exclusion, both correction rounds, selected-revision preservation,
and the explicit CLI option. The complete offline suite passed 76 tests, with only the
opt-in hosted smoke test skipped. Ruff check and format check passed. The requested
hosted exercise is separate from the offline tests.

## Hosted result: 7 November 2026

Processing finished in 509.346 seconds (8m29s), including knowledge preparation and
exports. Measured inference totaled 461.972 seconds (7m42s). Eleven hosted responses
completed, including two preview-QA responses, with no transport or parsing failures.

| Sample suffix | Initial boxes | Round 1 candidate | Round 2 candidate | Selected boxes | Status | Image time |
|---|---:|---:|---:|---:|---|---:|
| 0005 | 0 | 2 | 2 | 0 | needs_review | 59.068s |
| 0018 | 25 | 26 | not run | 25 | needs_review | 137.720s |
| 0020 | 99 | 102 | not run | 99 | needs_review | 207.344s |
| 0037 | 0 | not needed | not needed | 0 | approved | 35.177s |
| 0038 | 0 | not needed | not needed | 0 | approved | 44.352s |

The 0018 correction received 25 selected boxes: 11 inside the crop and 14 crossing
its boundary. The 0020 correction received 99: 47 inside, 10 crossing, and 42 outside.
Both responses referred to supplied box indices, described localized edits, and stated
that boundary-crossing objects were omitted from their replacement lists. Their complete
candidates grew by one and three boxes respectively, compared with historical first-crop
growth of 26 to 41 and 100 to 118. Different initial proposals and the corrected workflow
prevent attributing this difference solely to the additional inputs.

Both component-heavy candidates remained uncertain. Same-class overlap between new
proposals and retained boundary-spanning jumper boxes triggered the conservative identity
guard, so these images stopped before round 2 and retained their initial proposals.
The overlaps do not establish duplicates; the model also reported unresolved occlusion
and routing. No positive annotation set passed automatic approval in this exercise.
For 0005, the initial proposal was empty, so both correction calls had an empty existing
box list and do not test the benefit of supplying nonempty prior annotations.

Artifact checks verified all five source and prepared-image hashes, both reference
galleries, every correction context against its selected revision, overlay dimensions,
canonical geometry, safe event fields, and approved-only COCO/YOLO exports. The two
QA-approved empty images were exported. The three review images, including uncertain
empty 0005, were excluded. Selected unapproved proposals contain 124 boxes in total.
`round-comparison.png` provides the five-image, round-by-round contact sheet.
