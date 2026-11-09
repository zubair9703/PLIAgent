---
name: powerline-model-proposals
description: Integrate an optional local object detector as a source of draft boxes for Astra refinement and visual QA, with explicit class mapping, transforms and provenance.
---

# Use ML detections as proposals

Read [the detector contract](references/detector-contract.md). Inspect configured
weights and installed inference capabilities; never guess that a file is compatible.

1. Check exact approved-image reuse first. Otherwise use an explicitly configured
   compatible detector when available, or record the Astra-only fallback.
2. Validate model metadata, class mapping, preprocessing and original-pixel outputs.
3. Persist raw detections separately, with model hash, scores, settings and timing.
4. Give Astra the source, aligned prediction overlay, structured boxes and full
   knowledge context. Require full-scene missed-object inspection as well as repairs.
5. Preserve detector provenance through revisions; detector confidence is not an
   Astra confidence value and does not grant approval.
6. Test unsupported classes, empty predictions, missing weights, detector errors,
   duplicate/overlapping objects, transforms and cancellation. Then use the ordinary
   staged QA/review/export path.

Do not install a heavyweight detector stack, download weights, train a model or use
a cloud detector merely because this optional integration is documented.
