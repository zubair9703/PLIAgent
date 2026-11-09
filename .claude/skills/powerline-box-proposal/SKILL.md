---
name: powerline-box-proposal
description: Build or explain every Astra box-proposal input, knowledge attachment, detector/existing-box context and coordinate contract for initial and correction rounds.
---

# Prepare complete proposal context

Read [the input contract](references/input-contract.md), then inspect current
`provider.py`, `images.py`, `knowledge.py`, `reference_focus.py` and `revisions.py`.

1. Identify the exact target view and its original-image transform before adding
   galleries or overlays. Attach role metadata to every image.
2. Include ontology definitions, frozen knowledge, focused jumper guidance, task,
   schema, findings, revision lineage and applicable detector/existing boxes.
3. Follow the distinct initial, correction, ordinary QA and comparative QA attachment
   manifests. Never describe a reference gallery as a target coordinate frame.
4. Parse strictly, validate locally and map model pixels to original pixels once.
5. Preserve round 0, construct corrections separately, and keep boundary-spanning
   objects intact. Identity ambiguity requires a larger view or human review.
6. Verify transforms, all prompt inputs, legitimate overlaps and failed-candidate
   preservation using fixtures. Do not treat box count as accuracy.

Use the [message templates](../powerline-react-workflow/references/messages.md) as
the source for task instructions rather than maintaining another divergent prompt.
