# Runtime architecture

```mermaid
flowchart TD
    CLI[CLI] --> API[Shared async Python API]
    NB[Jupyter notebook] --> API
    API --> BRIDGE[Code-Bridge graph driver]
    BRIDGE --> GRAPH[LangGraph: sole workflow orchestrator]
    GRAPH --> PY[Deterministic Python functions]
    GRAPH --> ADAPTER[Astra provider adapter]
    ADAPTER --> CLIENT[Supplied codex_bridge inference client]
    CLIENT --> ASTRA[Hosted gpt-6-astra]
    GRAPH <--> SQL[SQLite checkpoints]
    PY <--> META[SQLite run and approved-label metadata]
    PY --> FILES[Filesystem artifacts and exports]
    LABELS[dataset: labeled COCO knowledge] --> PY
    PY --> SNAP[Hashed knowledge snapshots and labeled reference gallery]
    SNAP --> ADAPTER
    GRAPH --> REVIEW[Persisted human-review interrupt]
    REVIEW --> BRIDGE
```

The supplied bridge originally exposed inference only. Its original API and process
lifecycle are recorded in `bridge-discovery.md`. The user-authorized graph-driver
extension now starts, streams, resumes, and cancels compiled LangGraph executions.
It contains no annotation reasoning or conditional annotation routing. The shared
application API constructs resources and validates requests; it does not run a second
annotation loop. Notebook display helpers only present saved artifacts.

The bridge's Codex app-server process is an internal inference dependency. Native
tools, environments, web, plugins, MCP, and multi-agent features remain disabled.
Astra receives image inputs and a response schema; it never writes files or chooses
application workflow steps. The provider has no retry loop: retry routing is in LangGraph.

Python performs primary-frame decoding, SHA-256 hashing, resizing/cropping, coordinate
conversion, validation, rendering, import, and separate COCO/YOLO serialization.
Shared records use Pydantic; workflow state is one compact TypedDict. Transient clients,
SQLite connections, execution tasks and image arrays never enter checkpoint state.

Exact compatible approved annotations are checked before inference. Reused proposals
still undergo visual QA. Demo and hosted results have separate reuse namespaces.
Knowledge source labels are adopted separately from model output. Complete compatible
source images can seed exact reuse. For unmatched targets, deterministic Python selects
class-balanced labeled crops and builds a reference gallery. Target hashes are excluded.
The adapter attaches that gallery as appearance context; source coordinates are never
copied to a different target. DINOv3/Qdrant are deferred until measurements establish a
need. These examples do not train model weights or implement semantic similarity search.

The optional configured focus adds a separate, bounded source-scene gallery for complex
jumpers from Tower 2 Site A. Python chooses and renders the labeled scenes; the same
Astra adapter receives their guidance and sanitized display metadata. LangGraph still
owns when reference selection occurs. No additional reasoning agent or workflow loop
is introduced, and all ten ontology IDs remain unchanged.

Invalid source boxes are quarantined without clipping. An image with invalid source
annotations cannot seed complete reuse; its individually valid boxes may be examples.
Immutable knowledge metadata snapshots are keyed by source hashes, ontology and source
root. Gallery pixels are saved per run. Checkpoints retain only snapshot/context paths.

A per-run file lock prevents duplicate process ownership. SQLite persistence and
filesystem artifacts survive kernel/process restart. Cancellation affects the foreground
handle; no daemon, web API, task queue, or cloud database is introduced. JupyterLab is
an optional user interface, not the application's workflow server.

All original images remain untouched. The image coordinate frame is the unrotated
primary raster, including MPO-in-JPG samples. Published exports are separate PNGs with
matching dimensions and no implicit EXIF rotation.
