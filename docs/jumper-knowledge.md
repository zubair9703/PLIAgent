# Jumper complexity knowledge

The user requested biased knowledge samples from Tower 2 Site A after reviewing the
initial hosted annotations. The selected source is `dataset/400KVT2SA`, matching the
400 kV test photographs. It contributes **167 structurally valid jumper labels across
37 images**. The separate `220KVT2SA` folder has no imported jumper-class labels.

`config/jumper-knowledge.json` selects six source images by SHA-256, without modifying
their original labels or changing the ontology. The source scenes were inspected to
choose useful viewing contexts; this is not a certification of every source box.

| Source filename stem | Valid jumper labels | Selection purpose |
|---|---:|---|
| `DJI_20260329095645_0042_Z` | 10 | Dense multi-level loops and tower crossings |
| `DJI_20260329095410_0031_Z` | 6 | Oblique parallel loops obscured by lattice members |
| `DJI_20260329095529_0037_Z` | 4 | Side view and visible termination context |
| `DJI_20260329094928_0016_Z` | 5 | Overlapping cable paths near insulators and rings |
| `DJI_20260329095513_0036_Z` | 4 | Frontal paired loops around a central support |
| `DJI_20260329095758_0047_Z` | 1 | Individual loop beside a suspension string |

The supplemental gallery shows all **30 valid jumper boxes** across these six scenes,
using colored, numbered labels. It preserves enough surrounding structure to reason
about visible paths and terminations. The original class-balanced gallery remains;
other component classes are not displaced by the jumper emphasis.

Guidance asks Astra to trace visible cable continuity, keep distinguishable parallel
loops separate, avoid treating a projected crossing as a connection, distinguish
neighboring hardware classes, and request detail or review for ambiguous occlusions.
An axis-aligned box around a curved loop necessarily includes some background. The
model must not invent hidden routes or copy a source box to a different target.

Curated source images matching any target hash are excluded. Replacement scenes come
only from the configured source group and are ranked by overlapping source boxes and
label count. Those measures are context-selection heuristics, not measured visual
complexity, object confidence or ground truth for cable connections. If fewer eligible
scenes remain, fewer panels are sent; excluded targets are never reintroduced.

The policy and source hashes are frozen in each knowledge snapshot. Source paths and
original source boxes stay local; only the required gallery pixels, labels, display
geometry and guidance are transmitted during explicitly enabled hosted inference.
Changing the policy requires a new run ID. Existing review runs retain their old context.

```sh
uv run powerline build-knowledge dataset
uv run powerline knowledge-status
```

CLI and notebook runs enable the focus by default. For a different knowledge corpus,
provide a compatible policy or use `--no-knowledge-focus`. Python callers set
`knowledge_focus_path=Path("config/jumper-knowledge.json")`. The notebook displays the
selected focused gallery through `show_knowledge` without embedding images in its
committed output.

Local inspection artifacts are saved under `outputs/jumper-knowledge-preview`.
The change is validated using mocked inference, source/gallery coordinate checks,
target exclusion, snapshot versioning and recovery tests. A new held-out hosted run is
needed to assess whether these references improve annotation quality; the biased
knowledge images themselves must not be presented as an unbiased accuracy evaluation.
