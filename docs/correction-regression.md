# Correction regression and proposal preservation

During `site-a-five-high-fast-003`, the user observed that later corrections damaged
the initial proposals. Inspection of saved responses confirmed two workflow problems:

- The old crop merger retained an original box unless the crop fully contained it,
  then appended new crop boxes. A cable or insulator crossing the crop boundary could
  therefore acquire another, partial box for the same visible object.
- Structurally valid correction output replaced the selected annotations even when
  the model marked it uncertain. Later crop rounds then operated on that enlarged set.

For Site A image `0018`, the high-effort initial response proposed 26 boxes. Applying
the old merge rule produced 41 after the first crop and 45 after the second. All three
responses reported uncertainty. The counts alone are not accuracy evidence, but the
boundary-spanning original boxes and overlapping partial crop proposals expose the
identity ambiguity that the old workflow failed to handle.

The run was interrupted cleanly. Saved responses, checkpoints, source files and previous
completed runs were retained. Local evidence and reconstructed previews are available
under `outputs/site-a-five-high-fast-003/correction-investigation/`.

## Corrected behavior

The first valid full-image proposal and its preview are saved separately. Correction
attempts create candidate revisions. Uncertain candidates remain held for review;
they cannot replace the selected proposal. A same-class crop proposal overlapping a
retained boundary-spanning box raises an identity ambiguity and stops further automatic
correction of that image. Both proposals remain available for inspection; no overlap
threshold silently deletes a potentially distinct object.

Other corrections must pass structural validation and visual QA. The QA adapter receives
the source, candidate overlay and previous overlay, with explicit attachment roles.
QA checks for lost correct objects, fragmentation, duplicates and degraded classifications
or extents. Failed or incomplete QA keeps the prior proposal. Review previews always
represent the selected annotations. Approval still requires successful QA or an explicit
human decision; preserving the initial proposal does not certify its accuracy.

Operational resume of the affected legacy run saves the former corrected records and
overlays, restores the initial valid proposals and routes those images directly to
human review. It does not repeat their interrupted correction calls. Already approved
records and ordinary human-review resumes are not automatically rewritten.

## Verification

A local replay of the actual `0018` initial and first-crop responses makes no hosted
calls. Under the fixed graph it retains the original 26 boxes, holds the correction
separately and pauses for review with `crop_object_identity_ambiguous`. The old final
45-box version is preserved for comparison.

The complete offline suite passed 71 tests with the opt-in hosted test skipped. Checks
cover distinct overlapping objects, crop identity ambiguity, uncertain edits, failed
and incomplete QA, successful candidate promotion, cancellation while QA is pending,
legacy recovery idempotency, recovery from an invalid initial response, notebook execution
and restart, and exclusion of private paths from the new QA payload. Ruff passed.

The new comparative QA attachment is covered by mocked adapter/workflow tests. The
resumed hosted run exercises restored review records and ordinary QA for the remaining
images; it is not evidence that every model comparison will detect every regression.
Because execution was interrupted for this software change, the combined run is not
a clean effort/speed benchmark against the earlier medium/standard run.
