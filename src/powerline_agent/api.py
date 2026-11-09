"""The function the CLI and notebooks call to start or resume a run."""

import fcntl
from collections.abc import Callable

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from openai import AsyncOpenAI

from .graph import build_graph
from .schemas import AnnotationError, RunSettings, read_json, write_json

# Per-image budgets are what bound the work; this only has to stay out of their way.
GRAPH_RECURSION_LIMIT = 1_000_000


async def run_annotation(
    settings: RunSettings,
    *,
    client: AsyncOpenAI | None = None,
    on_event: Callable[[dict], None] | None = None,
) -> dict:
    """Annotate the images in settings, resuming if this run ID has already started."""
    if not settings.allow_hosted:
        raise AnnotationError("Hosted inference is disabled; enable it to send images to OpenAI")

    # Use absolute paths, so a run behaves the same from any working folder.
    absolute_paths = {"inputs": [path.expanduser().resolve() for path in settings.inputs]}
    for field in (
        "ontology_path",
        "knowledge_dir",
        "knowledge_focus_path",
        "knowledge_examples_path",
        "output_dir",
        "state_dir",
    ):
        path = getattr(settings, field)
        absolute_paths[field] = path.expanduser().resolve() if path else None
    settings = settings.model_copy(update=absolute_paths)

    settings.run_folder.mkdir(parents=True, exist_ok=True)
    settings.state_dir.mkdir(parents=True, exist_ok=True)

    # A run must keep its original settings from start to finish.
    settings_path = settings.run_folder / "settings.json"
    current_settings = settings.model_dump(mode="json")
    if settings_path.exists() and read_json(settings_path) != current_settings:
        raise AnnotationError("This run ID was started with different settings; use a new run ID")
    write_json(settings_path, current_settings)

    with (settings.run_folder / ".lock").open("a") as lock_file:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AnnotationError("Another process is already working on this run") from None

        needs_own_client = client is None
        if needs_own_client:
            client = AsyncOpenAI(max_retries=0)

        try:
            database = str(settings.state_dir / "checkpoints.sqlite")
            async with AsyncSqliteSaver.from_conn_string(database) as checkpointer:
                graph = build_graph(settings, client, checkpointer)
                config = {
                    "configurable": {"thread_id": settings.run_id},
                    "recursion_limit": GRAPH_RECURSION_LIMIT,
                }

                snapshot = await graph.aget_state(config)
                if snapshot.values.get("status") != "complete":
                    # None continues from the last checkpoint.
                    graph_input = None if snapshot.next else {"run_id": settings.run_id}
                    async for event in graph.astream(
                        graph_input, config, stream_mode="custom", durability="sync"
                    ):
                        if on_event:
                            on_event(event)
                    snapshot = await graph.aget_state(config)

                return {
                    "run_id": settings.run_id,
                    "status": snapshot.values.get("status"),
                    "results": snapshot.values.get("results", {}),
                    "export_paths": snapshot.values.get("export_paths", {}),
                }
        finally:
            if needs_own_client:
                await client.close()
