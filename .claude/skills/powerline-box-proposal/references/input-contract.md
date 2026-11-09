# Everything Astra receives to propose, correct and review boxes

This document separates observed baseline behavior from the requested successor.
Read the current `src/powerline_agent/provider.py` when editing implementation. The
new ReAct inputs described here are specifications until implemented.

## 1. What a box proposal is

A proposal is a class ID, a rectangle and any unresolved review flags. It is not an
approved annotation. Astra proposes view-pixel geometry; Python validates it and
converts it into the original image's coordinate frame. A candidate revision holds
a complete annotation set and its source response, preview, findings and lineage.

The pipeline handles object presence, class identity, extent and missing instances.
It does not certify electrical condition or infer concealed hardware. “Perfect” in
existing class names means visually intact in the supplied image.

## 2. Local preparation before Astra

1. Recursively discover images; decode and hash them. For the supplied MPO-in-JPG
   samples use the primary frame. Record 5184 × 3888 dimensions where observed;
   do not hard-code that size for all datasets. Preserve the established pixel frame
   without implicit EXIF rotation; any future orientation transform must be explicit.
2. Load the ontology and explicit export mappings. Validate user-supplied labeled
   knowledge and quarantine invalid source boxes rather than clip them silently.
3. Freeze the knowledge/ontology versions for the run. Check compatible approved
   exact-image reuse before fresh inference or detector prediction.
4. Prepare a full overview with longest edge capped at 3072, preserving aspect ratio
   and avoiding upscaling. A 5184 × 3888 image becomes 3072 × 2304.
5. If a compatible detector is configured and exact reuse did not apply, predict and
   retain its raw results as D0. Render the aligned detector overlay and metadata.
6. Select reference examples and focused jumper context. Save the role manifest and
   transform on disk; only the necessary selected pixels/context go to the API.

## 3. Ontology content

Load full definitions from `config/ontology.json`; do not duplicate them in Python.
The current IDs are:

| ID | Key | Required extent/identity rule |
| --- | --- | --- |
| 0 | `arcing_horns` | Distinguishable protective horn, not whole insulator assembly |
| 1 | `conductor_perfect` | Distinct visible conductor span; preserve parallel spans |
| 2 | `corona_ring` | Ring itself; preserve configured name “Coronary Ring” |
| 3 | `cotter_pin` | Visibly present pin with enough detail |
| 4 | `cotter_pin_missing` | Clearly empty mounting location; no absence inference from blur |
| 5 | `earthing_wire` | Identity supported by position/attachment, not thinness alone |
| 6 | `insulator_perfect` | One whole visible string or continuous unit, not each disc |
| 7 | `jumper_perfect` | Distinct visible jumper loop/segment; preserve separate overlaps |
| 8 | `pg_clamp` | Clamp hardware, excluding long adjacent cables |
| 9 | `vibration_damper` | Connected identifiable damper assembly |

For an added class, supply the accepted new definition, inclusion/exclusion cues,
box policy and mappings in the same ontology payload. Do not keep a hard-coded
ten-class filter in the provider, schema, notebook, gallery or exporter.

## 4. Knowledge supplied with the target

`dataset/` supplies labeled references. `test_dataset/` supplies evaluation targets.
The baseline validates source labels and constructs a frozen reference snapshot; it
does not fine-tune Astra. Similar references never authorize box copying.

Current general gallery metadata contains:

- Snapshot ID and selection policy.
- Each example's `slot`, `reference_id`, `class_id`, `class_name`,
  `gallery_bbox_xyxy` and `source_crop_size` when present.
- A gallery image with highlighted labeled components. The latest exercise selected
  two examples per current class, for 20 examples.

Current focused jumper metadata contains:

- Focus `name`, `class_key`, textual `guidance` and scene `panels`.
- Each panel's `slot`, `selection_note`, `source_crop_size` and labels.
- Each label's `label`, `reference_id`, `class_id`, `gallery_bbox_xyxy` and
  `touches_source_edge`.
- The gallery selected by `config/jumper-knowledge.json`: six Tower 2 Site A scenes
  with 30 labels in the latest exercise. Selection is deliberately focused on
  parallel paths, crossings, occlusion and attachment context.

Treat these numbers as the observed baseline, not immutable limits for new ontologies.
For an added class, ensure its accepted example is actually selected and attached;
adding a row to a configuration file without sending its example is insufficient.
Keep gallery coordinates labeled as reference coordinates. Enlarging a tiny reference
for display does not add evidence about a blurry pin in the target.

## 5. Complete shared payload

| Field | Who supplies it | Meaning |
| --- | --- | --- |
| `task` | Graph | Annotation, crop inspection, detector refinement or QA |
| `run_id`, `image_id`, round | Python | Stable provenance; baseline provider currently sends image ID, target adds run/round |
| `coordinate_frame` | Python | `model_image_pixels` for Astra responses |
| `target_view_id` | Python | Target addition identifying exactly which prepared view is authoritative |
| `submitted_dimensions` | Python | Width and height of that view |
| `original_dimensions` | Python | Width and height of primary source |
| `transform` | Python | `image_id`, original width/height, original-pixel `crop_xyxy`, visible width/height |
| `ontology` | Config snapshot | All active class IDs, keys, definitions, aliases and export mappings |
| `ontology_digest` | Python | Target addition to bind requests/results to frozen semantics |
| `previous_findings` | Saved response/QA | Brief observable issues; empty on fresh initial proposal |
| `finding_revision_id` | Python | Target addition distinguishing held-candidate findings from selected boxes |
| `annotation_labels` | Python | Current QA overlay indices, annotation IDs and class IDs |
| `attachment_roles` | Python | Ordered image-role manifest |
| `knowledge` | Snapshot selection | General/focused/new-class reference metadata and associated images |
| `existing_annotation_labels` | Python | Selected-box geometry, identities and crop relationships when supplied |
| `existing_revision_id` | Python | Revision whose boxes appear in the existing overlay |
| `previous_annotation_labels` | Python | Numbered baseline labels for comparative QA |
| `detector` | Optional adapter | Target addition: model/result IDs, scores, class coverage and provenance |
| `remaining_budget`, allowed tools | Graph | Target additions for bounded ReAct decisions |
| strict output/tool schema | Application | Required fields and types; not inferred from the image |
| system/task instructions | Application | Policies in the message reference, including uncertainty and stopping |

Runtime paths, credentials, full dataset manifests and unrelated conversation history
are not visual inputs. The API sees the actual prepared image content and serialized
context, not a magical link to local files or knowledge folders.

## 6. Round 0: initial proposal

Fresh Astra-only attachment order:

1. Target whole-image overview.
2. General reference gallery, if selected.
3. Focused jumper gallery, if selected.
4. Added-class reference gallery, if required and not included in the general gallery.

The baseline fresh round 0 has empty previous findings/annotation labels and no
existing target overlay. The target ReAct design also includes current tool schemas
and budgets. Tool observations may provide further views before the initial proposal.
The prompt asks for all identifiable requested instances, not just prominent ones.

Detector-assisted round 0 adds an aligned detector overlay immediately after the
target and structured detection metadata. References follow it. Astra must verify
predictions, correct wrong classes/extents and search the entire view for omissions.
The raw detector result stays D0; the first refined Astra proposal is R0. Keeping
these distinct permits later accuracy and regression comparisons.

Exact reuse skips fresh R0 inference and detector work, but still sends the reused
annotation source/overlay to visual QA. If correction is needed, select the required
reference context before requesting it.

## 7. Round 1: first correction

Triggered by an actionable finding, requested detail region or QA defect. It is not
mandatory for every image. The current graph encloses requested detail regions into
one crop; the target ReAct graph may select a specific useful crop or broader overview
through `get_view` before submitting a bounded correction.

Inputs:

1. Newly prepared source crop or overview; crops are read from original pixels.
2. Numbered overlay of the selected baseline aligned to that exact view.
3. The same frozen general/focused/new-class reference context as appropriate.
4. Latest findings and their source revision; applicable QA defects.
5. All selected-box metadata, selected revision ID, requested scope, transform,
   schema, ontology and remaining budget.

Every existing box carries:

| Key | Meaning |
| --- | --- |
| `index` | Number drawn on overlay; local display identity |
| `annotation_id` | Stable saved object ID within the revision |
| `class_id`, `class_name` | Ontology identity |
| `original_bbox_xyxy` | Original-pixel box, for context only |
| `visible_bbox_xyxy` | Intersection transformed into current target-view pixels, or null |
| `crop_relation` | `inside`, `crosses_boundary` or `outside` |
| `review_flags` | Questions to resolve, not instructions to approve |
| target provenance additions | Source detector/result IDs and score when applicable |

Python retains crossing/outside baseline objects. Astra's crop output supplies the
complete replacement list for contained objects plus distinguishable new objects.
It must not append clipped copies of retained cables. Existing boxes are hypotheses;
correct them when evidence supports it, but never discard a crossing object just
because only a fragment is visible. Ambiguous identity requires a larger view or review.

The current implementation defaults to no existing-box context; it only supplies
this context with `correction_context="existing_boxes"`. The latest exercise enabled
it. The successor specification enables it for all corrections by default.

## 8. Round 2: second correction

Uses the same input categories as round 1, but with new view selection, latest
findings and current budget. The selected baseline can still be R0 if R1 was held
or rejected. Include `existing_revision_id` and `finding_revision_id` separately.

Example: R0 has 25 boxes; R1 proposes 26 but is held. R2 receives the selected
25-box baseline plus R1 findings. It does not silently inherit the held 26 boxes.
If R1 passed comparative QA and became selected, R2 may use that accepted revision.

Maximum two submitted corrections by default. A failed transport retry is a repeat
of the same request, not another numbered correction. Exhausted corrections or
non-actionable uncertainty lead to human review. QA is a separate task, not “round 3.”

## 9. Visual QA inputs

| Image order | Ordinary QA | Correction-comparison QA |
| --- | --- | --- |
| 1 | Source overview | Source overview |
| 2 | Selected overlay | Candidate overlay |
| 3 | General gallery if present | Selected baseline overlay |
| following | Focused/new-class galleries if present | General/focused/new-class galleries if present |

The role manifest is authoritative when optional galleries change attachment count.
Source and annotation overlays have identical dimensions/framing. Include numbered
candidate/baseline labels, ontology and knowledge, model coverage, findings and change
summary. For tiny hardware, additional matched source/overlay crops may be supplied
within budget with explicit view IDs; never compare different coordinate frames.

QA must return an empty annotation list, a verdict, findings, uncertainty and any
detail regions. It does not edit boxes. Corrections require another proposal step.

## 10. Response and geometry rules

The existing visual response uses `task`, `image_id`, `coordinate_frame`,
`annotations`, `qa_passed`, `findings`, `detail_regions` and `uncertain`. Each proposed
box contains `class_id`, four `bbox_xyxy` values and `review_flags`. The target
ReAct proposal tool uses the same box structure plus view/revision/scope metadata;
QA keeps the visual-response structure. Generate strict schemas from typed models.

Reject duplicate JSON keys, unknown fields, non-finite values, boolean coordinates,
wrong task/image/view identity, invalid class IDs, non-positive area and out-of-bounds
geometry. Reject malformed output rather than quietly extracting a JSON-looking
substring. Validate bounds again after original-coordinate conversion. No blanket
clipping or overlap-based deduplication.

For a view prepared from original crop `[left, top, right, bottom]`:

```text
x_original = left + x_view * (right - left) / visible_width
y_original = top  + y_view * (bottom - top) / visible_height
```

Use actual saved dimensions, including any integer crop rounding. For detector
letterboxing, invert the detector's preprocessing before applying a source crop
offset; do not double-scale results already returned in source pixels.

Example: original crop `(1000,500,1800,1100)` prepared at `400×300` maps view box
`(50,40,150,140)` to original box `(1100,580,1300,780)`. Perform this locally.

## 11. Prevent the observed regression

The earlier merger retained boundary boxes and appended new crop detections, which
could duplicate/fragment objects; uncertain corrections could replace better drafts.
Preserve the repaired policy: separate immutable candidates, explicit selected
revision, comparative QA before promotion, and selected-version review previews.
Same-class overlap with retained crop objects flags identity ambiguity; it is not
proof those objects are duplicates. Better context and conservative stopping matter
more than increasing the number of rounds.
