# Optional ML proposal contract

Status: requested feature; the inspected baseline has no detector integration.
The application must still work with no detector installed or configured.

## Selection and capability

Use a detector only when the user/configuration supplies an intended model and the
adapter can verify its runtime, task and class coverage. A weights file somewhere
on disk does not authorize choosing it, downloading another model or training.
Keep detector packages in an optional dependency group/extra. A minimal baseline
may support one verified local backend; a plugin registry is unnecessary.

Example backend choices include a supplied Ultralytics detection checkpoint or an
ONNX detector with documented preprocessing/output schema. Inspect the actual
installed library and model before using backend-specific APIs. Do not claim arbitrary
classification, segmentation or OBB outputs are already compatible axis-aligned boxes.

## Configuration and manifest

Require:

- Detector ID, backend/version, local weights path and cryptographic weight hash.
- Task type, expected input dimensions, RGB/BGR convention and preprocessing policy.
- Explicit model-class-ID to ontology-ID mapping; never use display order as a map.
- Supported ontology digest or declared subset of class IDs. New classes can remain
  uncovered; record that without rejecting an otherwise useful old-class detector.
- Thresholds, NMS/postprocessing mode, maximum detections, device and precision.
- Failure policy: `astra_fallback` or `require_detector`, selected explicitly.

Resolve and hash weights locally; send a model/result identifier to Astra, not the
weights or sensitive absolute path. Record both raw model class ID and canonical
ontology ID for every mapped box. Unknown classes are reported/excluded from valid
proposals, not silently reassigned.

## Prediction interface

A small adapter may expose a typed `predict(image, config)` function returning a
list of original-image-pixel detections and metadata. Do not force every backend
into a heavyweight class hierarchy. Keep expensive loading outside per-image calls
and use one sequential owned model instance.

Each detection includes stable detection ID, source image/view ID, mapped class ID,
original `bbox_xyxy`, detector score, raw class ID, model hash, settings fingerprint,
preprocessing transform and elapsed time. Detector scores belong to the detector;
do not reinterpret them as calibrated correctness probabilities or Astra confidence.

If a backend already returns boxes in the source image's pixels, record that fact
and avoid another inverse resize. For raw letterboxed outputs, Python reverses
padding/scale before mapping to original source pixels. Verify this with asymmetric
test images and non-square crops. Decode MPO to its primary raster before prediction.

## Detector -> Astra -> QA

1. Exact compatible approved reuse first. Otherwise run the configured compatible
   detector once and save immutable raw result D0.
2. Validate classes and geometry. Keep invalid-detection diagnostics, but never send
   invalid geometry as a valid proposal. Respect configured detector postprocessing;
   do not add generic cross-class NMS that destroys valid component overlaps.
3. Render a numbered detector overlay aligned with the Astra target overview.
4. Supply raw view, overlay, structured boxes/scores, class coverage, ontology,
   general examples, focused jumper context and any new-class examples.
5. Astra produces the complete refined R0 list. It may keep, remove, reclassify,
   resize or add boxes based on target evidence. Require explicit brief changes
   tied to detection IDs and preserve the raw source/provenance separately.
6. Validate and render R0, then independent visual QA. If D0 was structurally valid,
   include its overlay as a comparison reference to identify damaging refinement;
   it is a proposal baseline, never presumed ground truth.
7. Use the same two bounded correction rounds and selected-baseline protection as
   Astra-only runs. Unresolved cases go to human review; approval is never based on
   detector confidence alone.

For refined boxes without a trustworthy one-to-one match to D0, use a new annotation
ID and record candidate-level detector provenance. Do not invent a parent detection
just because the boxes overlap. Preserve object identity only when the mapping is
explicit and supported.

## Empty or partial detections

No detections can mean absence, an unsupported class, poor recall, resolution loss
or failure. These states must be distinct. Astra still inspects the full target for
all requested classes. A detector trained for the original ten classes does not
become an eleven-class detector when a new example is registered.

With `astra_fallback`, a missing/incompatible/failed detector emits a safe event and
continues through Astra with the fallback reason recorded. With `require_detector`,
stop the affected work clearly and retain resumable state. Neither policy converts
an error into an approved negative.

## Execution and verification

Avoid blocking the notebook event loop. If inference must run in a thread, document
that cancelling its waiter does not terminate an already executing backend call.
For prompt cancellation where needed, use a bounded local subprocess with explicit
termination/join; no service or task queue is required. Never publish results after
the owning run has been cancelled without checking its state.

Tests: mappings with nonmatching/noncontiguous IDs; transformed/cropped pixels;
empty outputs; unknown labels; incompatible model; true overlaps; preserved raw
predictions; cancellation; cached repeated predictions; model hash changes; missing
new-class coverage; corrected and QA-rejected revisions. A mocked detector suffices
for normal CI. A real-model smoke test requires supplied weights and verifies the
adapter separately from hosted Astra inference.

Measure detector loading, prediction, Astra calls, QA, I/O and total wall time
separately. Do not claim the detector improves accuracy merely because it reduces
inference time or provides more boxes.
