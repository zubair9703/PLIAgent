# Powerline annotation agent guide

Responsibilities inputs and annotation rounds

Updated 8 November 2026. Examples use the hosted five-image exercise completed on 7 November 2026.

This application finds powerline components in photographs and proposes labeled bounding boxes. It checks the box data, asks Astra to inspect visual results, and exports only approved images. Uncertain images stay available for human review.

This guide explains the implemented agent, including the optional existing-box correction mode used in the latest exercise. The proposed ReAct extension has not been implemented. Pages 4 to 7 explain each round and its inputs.

![Round 1 and round 2 are available correction attempts, not mandatory passes. Failed QA can return to correction within budget or go to review.](../outputs/documentation/assets/workflow.png)

## The five terms used throughout this guide

| Term | Meaning |
| --- | --- |
| Ontology | The allowed component classes, their definitions and numeric IDs. |
| Proposal | Boxes returned by Astra before final approval. |
| Selected proposal | The version currently kept in the image record. It can still need review. |
| Candidate | A correction stored separately while its quality is unresolved. |
| Visual QA | Astra checks the source image and annotation overlay for visual errors. |

A visible preview does not mean an annotation is approved. Always check the image status before using labels for training or other downstream work.

# What the agent handles

Both the command line and Jupyter notebook use the same application. The notebook configures runs and displays results; it does not contain a second annotation workflow.

| Component | Responsibility |
| --- | --- |
| Code-Bridge | Starts, streams, resumes and cancels the LangGraph execution. The package name is codex_bridge. |
| LangGraph | Controls node order, conditional routes, correction limits, checkpoints and human-review interruptions. |
| Astra adapter | Sends the prepared images and required context to gpt-6-astra; returns the model response. |
| Local Python | Loads images, calculates hashes and coordinates, validates boxes, draws previews and writes exports. |
| SQLite and files | SQLite holds compact state and metadata. Images, responses and previews remain in files. |

## Work handled for a run

- Discover images recursively, check that they decode, and record their original dimensions and SHA-256 hashes.
- Load the ontology, validate labeled knowledge, select examples, and check exact compatible annotation reuse.
- Prepare the overview and requested crops, recording every coordinate transform.
- Request annotation, inspect uncertain regions, preserve revisions and run visual QA.
- Collect unresolved images for review while continuing through the rest of the batch.
- Stream safe progress events, save resumable checkpoints, and respond to cancellation.
- Produce canonical records, previews, an HTML viewer, a run report, and separate COCO and YOLO exports.

Processing is sequential. The bridge uses its existing authenticated inference connection. Its internal process dependency does not add another application-level planner; LangGraph owns the workflow.

# Inputs classes and knowledge

The main inputs are target images, an ontology file, optional labeled knowledge, and run settings. dataset is the labeled knowledge source. test_dataset contains the photographs used in the sample exercises.

| ID | Class | What a box represents |
| --- | --- | --- |
| 0 | Arcing horns | A distinguishable protective horn. |
| 1 | Conductor - Perfect | A distinct visible conductor span. |
| 2 | Coronary Ring | The visible corona or grading ring; the source spelling is preserved. |
| 3 | Cotter pin | A retaining pin that is visibly present. |
| 4 | Cotter pin missing | A clearly empty mounting location, not an imagined pin. |
| 5 | Earthing Wire | A grounding or shield wire supported by attachment and position. |
| 6 | Insulator - Perfect | One whole visible string or continuous unit, not individual discs. |
| 7 | Jumper Cable - Perfect | A distinguishable visible jumper loop or segment. |
| 8 | PG clamp | The parallel-groove clamp hardware. |
| 9 | Vibration Damper | One connected, identifiable damper assembly. |

Perfect describes visible appearance only. Blur, occlusion or an unseen mounting point does not establish that a cotter pin is missing. Distinct overlapping objects can legitimately have overlapping boxes.

## How knowledge is used

Python validates the supplied COCO labels and freezes a knowledge snapshot. The supplied dataset contained 287 images and 3,117 boxes: 3,053 passed structural validation and 64 out-of-bounds boxes were quarantined. Source labels were adopted as user-supplied knowledge; this does not certify that every source label was visually rechecked.

The latest run sent 20 general examples, two per class, plus six Tower 2 Site A scenes containing 30 jumper labels. The jumper guidance covers parallel paths, crossings, occlusion and attachment context. These selected examples supply context; they do not train Astra weights.

Exact reuse requires compatible approved labels and the same image hash, dimensions and ontology. Reused labels still require visual QA. Similar-image boxes are never copied to a new target. No exact knowledge/test matches were found for these exercises; DINOv3 and Qdrant retrieval remain deferred.

# Round 0 the initial annotation

For a new image without exact reusable annotations, round 0 asks Astra to find all identifiable instances. The image is shown as a complete overview so the model can see the surrounding tower and cable layout.

| Input sent to Astra | Content in the latest exercise |
| --- | --- |
| Target image | Whole primary frame, resized to 3072 x 2304 pixels. |
| General reference image | One gallery containing 20 labeled component examples. |
| Focused reference image | One gallery with six Tower 2 Site A scenes and 30 jumper labels. |
| Ontology and instructions | All ten class definitions and IDs; whole-string, overlap, missing-pin and uncertainty rules. |
| Image metadata | Image ID, original and submitted dimensions, exact resize transform and attachment roles. |
| Reference metadata | Example class IDs, gallery boxes, source crop sizes, snapshot ID and focused guidance. |
| Previous target information | Previous findings and target annotation labels are empty. There is no target annotation overlay. |
| Required response format | A strict JSON schema for annotations, findings, detail regions, uncertainty and the QA verdict field. |

## What Astra returns

Each proposed object has a class ID, a pixel box and optional review flags. The response also identifies its task and image, gives brief findings, lists regions needing closer inspection, and reports uncertainty. The qa_passed field is part of the shared response format; an annotation response alone cannot approve an image.

## What the application does next

Python parses the response, checks its identity and geometry, and maps boxes into original-image pixels. The first valid proposal and its overlay are preserved. Clear results proceed to visual QA. Actionable detail requests can trigger round 1. Unresolvable uncertainty goes to review.

Each model call starts a fresh ephemeral thread. The model receives the explicitly supplied context; it does not inherit this chat or an earlier inference thread. Persistent run history belongs to the application.

# Round 1 the first correction

Round 1 consumes one correction attempt. It is triggered when the graph has an actionable issue. If the previous response requested detail regions, Python encloses those regions in one crop taken from the original photograph. A correction without a detail region can instead repeat full-image annotation.

## What is sent with the crop

The target crop is the first attachment. Astra also receives the same ontology, knowledge galleries, coordinate rules and response schema, plus the previous call's brief findings and the crop/resize transform. It is asked to return a complete crop replacement list, not to annotate the reference galleries.

| Correction mode | Additional target context |
| --- | --- |
| none | The default. No existing target boxes or their overlay are supplied. With both knowledge galleries, there are three image attachments. |
| existing_boxes | Used in the latest exercise. Adds the selected proposal's numbered overlay and structured box metadata. With both knowledge galleries, there are four attachments. |

## Existing box metadata

For every selected annotation, the adapter sends its index, annotation ID, class ID/name, original box, visible intersection in crop pixels, review flags, and relation to the crop. The selected revision ID identifies the source proposal. Boxes outside the crop have no visible intersection; only intersecting boxes are drawn in the aligned overlay.

| Relation | How it is handled |
| --- | --- |
| Inside | The existing object is fully contained. Its box can be replaced in the correction candidate. |
| Crosses boundary | Only part of the existing box is in the crop. Python retains the original; Astra is told not to add a clipped duplicate. |
| Outside | The existing box is outside the crop. Python retains it. |

The model must check existing annotations against visible evidence. It can describe corrections using box numbers, but the response is still a list of proposed boxes, not a list of edit commands. Python constructs a separate full-image candidate from retained boxes and crop proposals.

Uncertain candidates stay separate. A same-class crop proposal overlapping a retained boundary-spanning box triggers an identity ambiguity. This is a reason for review, not proof of a duplicate and not permission to delete legitimate overlaps.

# Round 2 and the stopping rules

Round 2 is the second correction attempt. It is available only if an actionable issue remains, the correction budget allows it, and no immediate-review condition has stopped the image. The default maximum is two correction attempts per image.

## Inputs to round 2

- A new target crop based on the previous response's detail regions, or another full-image view when the graph chooses annotation without a crop.
- The same frozen general and jumper reference galleries, ontology, task instructions and response schema.
- The latest brief findings and the exact transform for this submitted view.
- With existing_boxes enabled: the currently selected proposal's boxes, numbered overlay and source revision ID.

The crop is read from the original photograph. It is not a resized screenshot of the previous crop. Requested regions are mapped back to original coordinates before the next image is prepared.

## Selected does not mean the last response

If round 1 is held because it is uncertain, its boxes do not replace the selected proposal. Round 2 can therefore receive the round-0 boxes together with findings from round 1. If a correction passes its required checks and becomes selected, later work can use that newer selected version.

Example: round 0 has 25 boxes and round 1 proposes a 26-box candidate. If that candidate is held, the selected version remains 25 boxes. Merely being the newest response does not give a candidate authority to overwrite the earlier result.

| Condition | Next step |
| --- | --- |
| Clear valid proposal | Prepare its overlay and request visual QA. |
| Actionable detail request with budget remaining | Prepare another correction view. |
| Uncertainty without an actionable detail region | Route to human review. |
| Ambiguous crop object identity | Route to review immediately. |
| Correction budget exhausted | Keep the selected proposal and route to review. |
| Transport fails after its retry | Route the image to review. |

A transport retry repeats a failed inference request. It is separate from a correction round. One transport retry is allowed by default. Round 1 or round 2 is not required for every image, and QA is a separate task rather than another numbered correction round.

# Visual QA and approval

Structural validation checks whether a box record is legal. Visual QA checks whether the annotations make sense in the image. Both are needed for automatic approval.

## What is checked locally

Python checks valid JSON/schema fields, task and image identity, ontology membership, finite numeric coordinates, positive box dimensions and image bounds. It records the transform and preserves distinct overlapping annotations. A valid rectangle can still surround the wrong object; structural checks cannot decide visual correctness.

## What Astra receives for visual QA

| Attachment order | Ordinary QA | QA for a correction candidate |
| --- | --- | --- |
| 1 | Full source overview | Full source overview |
| 2 | Selected annotation overlay | Candidate annotation overlay |
| 3 | General reference gallery | Previous selected overlay |
| 4 | Focused jumper gallery | General reference gallery |
| 5 | Not applicable | Focused jumper gallery |

This ordering assumes both reference galleries were selected. Galleries are optional; exact reuse may reach QA without them. The source and each target overlay have matching dimensions. QA also receives class and annotation IDs for numbered boxes, findings, ontology and image metadata.

## What QA returns and how approval works

The task is review_preview. Astra returns a QA verdict, findings, uncertainty and any detail regions; its annotation list must be empty. QA checks missed objects, class mistakes and box alignment. Candidate QA also checks for lost correct objects, duplicates, fragmentation and worse extents compared with the previous overlay.

Automatic approval requires a successful visual verdict with no unresolved uncertainty, detail request, review flags or structural issue. Informational findings alone do not fail QA. A successful candidate is promoted; a failed or incomplete candidate QA leaves the prior selected proposal intact.

Uncertain annotation candidates can go directly to further bounded correction or review without a QA call. In the latest exercise, the two empty images received QA; the uncertain component-heavy candidates were held before QA.

An empty annotation set needs the same approval discipline. Zero boxes with uncertainty is an unresolved image, not a valid negative training example. require_review can force human review even after the automatic checks pass.

# Image sizes and coordinates

The sample photographs are 5184 x 3888 pixels. They are JPG files that decode as MPO images; Python uses the primary frame. The original pixel frame is preserved without implicit EXIF rotation.

Prepared target images preserve aspect ratio and use a longest-edge cap of 3072 pixels. Small crops are not enlarged. The bridge requests image_detail="original" for the prepared image; this does not mean the whole 5184 x 3888 source is submitted. Internal model preprocessing is not exposed.

| Sample suffix | Round 0 | Round 1 target | Round 2 target |
| --- | --- | --- | --- |
| 0005 | 3072 x 2304 | 254 x 245 | 254 x 145 |
| 0018 | 3072 x 2304 | 3072 x 2676 | Not run |
| 0020 | 3072 x 2304 | 3072 x 1769 | Not run |
| 0037 | 3072 x 2304 | Not needed | Not needed |
| 0038 | 3072 x 2304 | Not needed | Not needed |

These are the actual dimensions in site-a-existing-boxes-004. Existing-box overlays exactly match their crop. QA source and overlays were 3072 x 2304. The general reference gallery was 1280 x 1500; the jumper gallery was 1360 x 1560.

## How coordinates stay correct

Astra returns (x_min, y_min, x_max, y_max) in pixels of the first attached target image, with the origin at its top-left corner. Python maps those values into original-image pixels. The canonical record always uses that original frame.

```text
x_original = crop_left + x_visible * crop_width / visible_width
y_original = crop_top + y_visible * crop_height / visible_height
```

Simple example: suppose a crop begins at (1000, 500), covers 800 x 600 original pixels, and is submitted at 400 x 300. A model box (50, 40, 150, 140) becomes (1100, 580, 1300, 780) in the original image. This arithmetic is performed locally, not by Astra.

For the existing-box overlay, Python calculates the visible intersection of each selected box with the crop. That clipping affects only the illustration. It never changes the saved original box.

Cropping can reveal detail lost in the overview, but it also removes surrounding context. Zooming cannot recover detail that was never recorded or resolve a component hidden behind the tower.

# A real example from the five image exercise

Run site-a-existing-boxes-004 used the same five Site A images, high reasoning, fast speed, two correction attempts and existing-box context. It completed processing in 8m29s, including 7m42s of measured inference. Eleven hosted responses completed with no transport or parsing failures.

| Sample | Round 0 | Round 1 | Round 2 | Selected | Outcome |
| --- | --- | --- | --- | --- | --- |
| 0005 | 0 | 2 | 2 | 0 | Review |
| 0018 | 25 | 26 | Not run | 25 | Review |
| 0020 | 99 | 102 | Not run | 99 | Review |
| 0037 | 0 | Not needed | Not needed | 0 | Approved empty |
| 0038 | 0 | Not needed | Not needed | 0 | Approved empty |

Round 1 and round 2 counts are complete candidate totals, including retained boxes. They are not the number of new detections and are not accuracy scores.

![Image 0018: the 26-box candidate stayed separate; the selected result remained the 25-box initial draft.](../outputs/documentation/assets/sample_0018.png)

For 0018, the first correction received 25 existing boxes: 11 inside the crop and 14 crossing its boundary. Astra referred to existing indices and proposed one additional horn. Its remaining jumper ambiguity kept the candidate in review.

For 0020, the correction received 99 boxes: 47 inside, 10 crossing and 42 outside. Its candidate totaled 102. Both 0018 and 0020 stopped before round 2 because the identity guard and unresolved visual questions required review. For 0005, the selected set was empty, so both correction calls received zero existing boxes.

Earlier first-crop totals grew from 26 to 41 on 0018 and from 100 to 118 on 0020. Smaller changes in this exercise are encouraging, but the initial responses and merge behavior differed. There is no measured accuracy gain without a controlled comparison and human-reviewed reference labels.

The earlier merger could retain a whole-object box while appending a partial crop box for the same object. It also replaced the selected draft with uncertain output. The repaired workflow stores candidates separately and preserves the selected version until its promotion checks pass.

# Review saved state and exports

Unresolved images are collected while the graph finishes the remaining batch. The run then pauses for review with a durable checkpoint. An image can keep a useful selected draft while its status is needs_review.

| Status or revision | Meaning |
| --- | --- |
| proposed / initial | A draft exists and has not been finally approved. |
| held_for_review | A correction exists separately and has not replaced the selected version. |
| pending_qa / accepted | A candidate is awaiting QA / has passed promotion checks. |
| needs_review | A human decision is required before export. |
| approved | Eligible for export after structural validation. Approval origin is retained. |
| rejected / failed | Rejected by review / could not be processed successfully. Excluded from export. |
| cancelled / completed | Run was stopped / has no remaining pending work; per-image results still matter. |

## Human decisions

Approve accepts the selected proposal. Correct supplies a complete replacement list of original-pixel boxes and class IDs. Reject excludes the image. A decision batch must cover every pending image. Corrections are revalidated and previews regenerated. Human approval is recorded separately from model QA.

For a correct decision, supply all objects that should remain, not just the edited boxes. Review templates contain placeholder rejection decisions; replace those placeholders deliberately before submitting the file.

## Persistence and cancellation

A stable run_id identifies SQLite checkpoints. Model thread IDs are ephemeral and separate. Ctrl-C, notebook interruption or cancel_run stops active work and closes resources. After restart, resume with the same run ID and state directory. Saved successful responses can be reused; a call interrupted before its response was saved may need to run again.

The same run ID and unchanged request do not duplicate completed annotations or export revisions. Change the run ID when changing configuration or source content. Resume verifies source hashes. The graph processes one foreground run owner at a time.

## What is exported

Canonical records keep original-pixel xyxy boxes and provenance. COCO uses x, y, width, height. YOLO uses explicit mapped class IDs and normalized center/size values. Exported images are primary-frame PNGs. Only approved images are exported; an approved empty image is a valid negative. Pending, review, rejected and failed images are excluded entirely. YOLO output is unsplit.

# Using the CLI and notebook

Run commands from the project root. The CLI and notebook call the same asynchronous API. Hosted examples below send target images, overlays and selected knowledge examples to the configured provider.

| Setting | Application default | Latest hosted exercise |
| --- | --- | --- |
| Model | gpt-6-astra | gpt-6-astra |
| Reasoning / speed | medium / standard | high / fast |
| Correction context | none | existing_boxes |
| Correction limit / retry | 2 / 1 | 2 / 1 |
| Call timeout | 120 seconds | 300 seconds |
| Target longest edge | 3072 pixels | 3072 pixels |

## CLI example

```text
uv run powerline annotate test_dataset --limit 1 \
  --knowledge dataset --knowledge-focus config/jumper-knowledge.json \
  --run-id guide-sample-001 --state-dir .state/guide-sample-001 \
  --effort high --speed fast --turn-timeout 300 \
  --correction-context existing_boxes --allow-hosted
```

## Notebook example

Launch with uv sync --extra notebook, then uv run --extra notebook jupyter lab. Open notebooks/powerline_annotation.ipynb. Its offline fixture is enabled by default. This direct API example uses top-level await:

```python
from pathlib import Path
from powerline_agent.api import RunRequest, start_run, stream_run

request = RunRequest(
    inputs=[Path("test_dataset")], image_limit=1,
    knowledge_dir=Path("dataset"),
    knowledge_focus_path=Path("config/jumper-knowledge.json"),
    run_id="guide-notebook-001", state_dir=Path(".state/guide-notebook-001"),
    allow_hosted=True, effort="high", speed="fast",
    turn_timeout_seconds=300, correction_context="existing_boxes",
)
handle = await start_run(request)
async for event in stream_run(handle):
    print(event)
```

Python callers set knowledge paths explicitly; the CLI and supplied notebook default to dataset and the configured jumper focus. Use cancel_run(handle), inspect_run(...), resume_run(...) and export_run(...) from powerline_agent.api. Do not use asyncio.run() in notebook cells.

## Other commands

doctor checks the environment. build-knowledge validates source labels; knowledge-status shows the snapshot. import-labels accepts existing COCO, YOLO or canonical labels. status inspects a saved run. resume continues a stopped run or accepts review decisions with --decisions. export republishes approved records. For saved-run commands, always use the original --state-dir.

# Finding results and understanding the limits

Unless a full folder is shown, the artifact paths below are relative to outputs/RUN_ID. The state directory is separate.

| Artifact or location | What it tells you |
| --- | --- |
| outputs/RUN_ID/request.json | The frozen request and selected settings. |
| images/IMAGE_ID/context-N.json | Prepared view, transform, findings and optional existing-box context. |
| images/IMAGE_ID/revisions/ | Initial and candidate JSON records with their separate PNG previews. |
| images/IMAGE_ID/record.json | Currently selected annotations, status and revision history. |
| viewer.html and report.json | Browse selected results and inspect run totals, exclusions and timing. |
| events.jsonl | Safe progress events with IDs, stages, timestamps and durations. |
| exports/current.json | Paths to the current, atomically published COCO/YOLO export revision. |
| .state or the chosen state folder | SQLite checkpoint and metadata files used to resume the run. |

The latest exercise also has live.html, experiment-report.json, verification.json and round-comparison.png under outputs/site-a-existing-boxes-004. These presentation artifacts supplement the standard run outputs.

## Privacy and limits

Hosted inference transmits the prepared image content and required context outside the local machine. Ordinary events exclude prompts, image bytes, raw response text and private paths. Local audit artifacts can contain images, validated responses and local paths. Keep notebook outputs cleared before sharing.

The application uses a LangGraph workflow with conditional routes. It is not currently a ReAct tool-selection loop. Astra can request detail regions, but it cannot independently invoke tools or control exports. A bounded adaptive inspection loop is a proposed extension, not a delivered feature.

Whole-object identity across crops, occlusion, blurred pins and reference-label quality remain limitations. The conservative overlap guard may hold legitimate distinct cables for review. More rounds or more boxes do not establish better accuracy. The latest software verification passed 76 offline tests and Ruff; this validates behavior, not dataset accuracy.

## Where to read the implementation detail

Architecture and routing: docs/architecture.md and docs/workflow.md. Input and response contracts: docs/interfaces.md and docs/data-contracts.md. Correction history and the latest exercise: docs/correction-regression.md and docs/existing-box-context.md. Class definitions: config/ontology.json. These project files and the saved exercise artifacts are the factual sources for this guide.
