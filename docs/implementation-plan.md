# Implementation and acceptance

The accepted CLI-and-notebook plan is implemented in dependency order:

1. Inspect and report the actual supplied bridge and supported image protocol.
2. Establish a uv-managed Python package and a bridge-driven LangGraph vertical slice.
3. Add ontology, dataset discovery, original-raster image preparation, transforms and reuse.
4. Extend image input and add strict Astra response parsing without a separate agent loop.
5. Add visual QA, bounded corrections, checkpointed review and deterministic exports.
6. Expose shared async entry points through CLI and a clean-output notebook.
7. Verify the offline workflow, real-file processing, restart behavior and export formats.
8. Incorporate `dataset` as versioned labeled knowledge: validate/adopt source labels,
   quarantine invalid boxes, match complete exact images first, then provide bounded
   class-balanced visual examples to the same Astra adapter. Keep `test_dataset` separate.
9. Add the requested jumper emphasis using six curated Tower 2 Site A scenes alongside
   the general gallery. Freeze the policy in knowledge snapshots, retain distinct
   overlapping labels, record gallery transforms, and exclude target images from both
   reference galleries. Apply the same context to annotation, detail inspection and QA.
10. Preserve initial proposals and stage corrections separately. Hold crop identity
    ambiguity for review and require visual comparison before promoting any correction.
    Recover unapproved legacy corrections on operational resume with their old records
    and previews archived. See `correction-regression.md` for the observed failure.

The normal suite mocks hosted reasoning. It covers all supplied test_dataset files for
decoding/geometry, representative images from both sites through the full mocked graph,
strict model responses, class mappings, crop/resize transforms, exact reuse, correction
and transport bounds, cancellation, human review, new-process resume, and export
round trips. CLI/Python results are compared. The notebook runs twice in fresh kernels
without duplicate inference or exports, and its canonical output is compared with CLI
output. Knowledge tests cover differing source category IDs, aliases, overlaps, partial
annotation quarantine, duplicate source content, target exclusion, snapshot versions,
prompt privacy, and saved knowledge across review/restart. The supplied knowledge and
test photographs are exercised together using a mock provider. These tests establish software behavior, not
annotation accuracy on unlabeled photographs.

Focused-context checks cover curated selection, deterministic replacements when a
target is excluded, preservation of all valid jumper labels, source-to-gallery geometry,
policy validation, gallery integrity, combined reference provenance and recovery with
the original policy after configuration changes. Hosted evaluation of this focused
context remains separate from the offline software checks.

Configured commands are `uv run ruff check .`, `uv run ruff format --check .`, and
`uv run pytest -q`. The separately gated live test uses one prepared
`test_dataset` image and requires `POWERLINE_LIVE_TEST=1`. Do not claim live provider
success merely because the model catalog advertises image input.

Run reports aggregate preparation, inference, QA, validation, rendering and export
measurements. Synthetic-provider timings are not Astra latency benchmarks. Keep the
sequential baseline. DINOv3/Qdrant, batching, and concurrency remain deferred until
real-use measurements demonstrate a benefit.

Acceptance requires safe explicit export mappings, no invalid records exported, no
unresolved images exported as negative examples, persisted review and cancellation
recovery, idempotent publication, cleared delivered notebook outputs, and no secrets or
image/model payloads in ordinary progress logs. Hosted input transmission and remaining
unverified integration behavior must be reported plainly.
