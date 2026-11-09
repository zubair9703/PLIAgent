# Implemented annotation workflow

1. Validate the request, snapshot the ontology, discover images and hash/decode them.
2. Build/reuse a validated snapshot of the configured labeled knowledge folder. Persist
   its path and snapshot-specific reuse namespace before selecting an input image.
3. Select the next image; mark undecodable images failed and continue the rest. Check
   exact approved reuse by hash, dimensions, ontology digest, provider mode and knowledge
   version; also consider complete adopted knowledge and explicitly approved imports.
4. For unmatched images, select bounded class-balanced examples excluding all run input
   hashes, render one labeled gallery per run, and record the reference IDs. Prepare an
   overview and persist the exact crop/resize transform.
   If a focus policy is configured, also select its curated source scenes and render
   wider labeled contexts. Exclude target hashes before both selections. Fill unavailable
   curated slots from eligible source groups using deterministic overlap/count ranking;
   never reinterpret overlap as proof of connectivity or use it to remove target boxes.
5. Reserve an inference attempt in a checkpoint, call Astra, strictly parse and save a
   validated response, then convert proposals into original-image coordinates.
6. Preserve the first valid proposal and its preview. Route actionable detail requests
   to a crop, but save corrections as separate candidates. A candidate can replace
   boxes fully contained in its crop; overlap with a retained same-class box crossing
   the crop boundary is an identity ambiguity requiring review. Neither overlap nor
   uncertainty permits automatic deduplication, fragmentation or replacement.
   With `correction_context=existing_boxes`, later inference calls also receive the
   selected proposal's numbered overlay and deterministic crop-coordinate metadata.
   Boundary-spanning boxes are identified as retained context; the model must not
   return clipped duplicates of them. A held candidate never silently becomes the
   next correction's baseline. The default `none` preserves the original input mode.
7. Render a full-resolution preview, prepare a source/overlay pair, and run visual QA.
   If examples were selected, include the same reference gallery in annotation, crop
   inspection and QA calls. Reused images still require visual QA even without a gallery.
8. Uncertain corrections remain separate from the selected proposal. A structurally
   valid, certain candidate is shown to QA with the source, candidate overlay and
   previous overlay. Promote it only after visual QA passes without regressions.
   Failed or incomplete QA preserves the previous selected proposal. Automatically
   approve only a structural and visual pass; otherwise correct within the remaining
   budget or place the image in the review queue.
9. Process subsequent images before pausing the run for human review.
10. Publish approved outputs, report exclusions, and either finish or persist a review
    interruption. Resume with a complete validated decision batch and republish outputs.

All node sequencing and routing live in `workflow.py`. Default correction budget is
two rounds per image; a detail-inspection round consumes that budget. Failed transport
gets one retry per request with bounded backoff. Exhausted transport, unresolvable
uncertainty, invalid repeated output, and exhausted corrections require review. There
is no confidence threshold pretending that model confidence is calibrated.

A successful annotation call alone does not approve an image. Empty annotations also
require visual QA or explicit human approval. Invalid proposals do not become canonical
records or exports. Human corrections are validated and previews regenerated; human
approval is recorded without pretending the model passed QA on those edits.

`run_id` is stable across restart. Completed responses are cached by image/task/attempt
so replay after a checkpoint gap can reuse them. Calls interrupted before saving their
response may repeat. Correction counters and call-attempt reservation are checkpointed.
Side-effecting writes are idempotent; source files are immutable inputs.
Knowledge snapshots remain fixed across resume. Changing labels affects new runs only;
gallery creation verifies reference image hashes and a saved gallery is hash-checked
before reuse. Duplicate source content is excluded from exact matching so conflicting
label sets cannot win through insertion order.
Focus policy contents participate in snapshot identity and the reuse namespace. Old
checkpoints without a focus retain their original general-example behavior. Updated
policies apply to new runs, not an already interrupted human-review run.

Status values include pending, running, needs_review, approved, rejected, completed,
failed, and cancelled where applicable. Completed means the run has no pending work;
reports separately count failed/rejected images. An all-decode-failed dataset is failed.
Review templates default to placeholder rejection so unattended execution cannot approve
unresolved images accidentally.

Cancellation shuts down foreground execution and preserves the last durable checkpoint.
Resume reconstructs clients and verifies source hashes. SQLite failure stops execution;
no successful resumability is claimed if a checkpoint cannot be written. Export failures
leave earlier published revisions intact. The latest manifest points to a fully built,
versioned export directory.

Correction history is saved under each image's `revisions/` directory, with separate
JSON and PNG artifacts. `record.json.annotations` always represents the selected
proposal; a pending candidate is referenced separately. Viewers expose the initial
proposal and each held, rejected or accepted correction. Review previews are regenerated
from the selected annotations, so a rejected candidate cannot remain the displayed result.

Operational resume of a legacy interrupted run recovers its initial valid response if
the old merger had overwritten it with unapproved corrections. The old record and
overlay are retained for review. The affected image goes directly to human review;
approved records and ordinary review-decision resumes are not automatically rewritten.
