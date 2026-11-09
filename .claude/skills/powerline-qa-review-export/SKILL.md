---
name: powerline-qa-review-export
description: Preserve initial annotations, visually compare correction candidates, resume human review, and export only approved canonical records in CLI and notebooks.
---

# Preserve quality through the complete workflow

Read [the quality workflow](references/quality-workflow.md) and inspect
`revisions.py`, `workflow.py`, `storage.py`, `exports.py` and related tests.

1. Validate every proposal, including detector-derived, new-class and reused records.
2. Render aligned source/candidate/baseline views and send them to Astra with the
   same ontology and relevant knowledge. QA returns findings, not replacement boxes.
3. Promote only an unambiguous passing candidate. Failed/unfinished QA preserves
   the selected baseline; review previews always show the selected version.
4. Persist unresolved cases and accept validated approve/correct/reject decisions.
   Human provenance remains distinct from automated visual QA.
5. Publish separate COCO and YOLO exports atomically from approved canonical data.
6. Verify cancellation, restart, repeated decisions/exports, clean-kernel notebook
   execution and equivalence with the CLI. Keep public progress streams redacted.

More rounds or more boxes do not prove improvement. Use matched human references
and identical initial proposals when evaluating the new ReAct design.
