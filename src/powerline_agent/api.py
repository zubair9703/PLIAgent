"""The functions the CLI and notebooks call: run the agent, and add a new component."""

import fcntl
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from openai import AsyncOpenAI
from PIL import Image

from .graph import build_graph
from .images import load_primary, save_png
from .schemas import AnnotationError, Ontology, RunSettings, read_json, read_ontology, write_json

# Per-image budgets are what bound the work; this only has to stay out of their way.
GRAPH_RECURSION_LIMIT = 1_000_000


async def run_annotation(
    settings: RunSettings,
    *,
    client: AsyncOpenAI | None = None,
    detector: Any = None,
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
        "detector_weights",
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

        # A detector that can't load is reported on each photo, and the model works alone.
        # Checking the file first also stops Ultralytics from trying to download weights.
        if detector is None and settings.detector_weights and settings.detector_weights.is_file():
            try:
                from ultralytics import YOLO  # Optional dependency, so only imported here.

                loaded_model = YOLO(str(settings.detector_weights))
                if loaded_model.task == "detect":
                    detector = loaded_model
            except Exception:
                detector = None

        try:
            database = str(settings.state_dir / "checkpoints.sqlite")
            async with AsyncSqliteSaver.from_conn_string(database) as checkpointer:
                graph = build_graph(settings, client, detector, checkpointer)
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


def add_new_class(
    name: str,
    definition: str,
    example_images: list[Path],
    *,
    ontology_path: Path = Path("config/ontology.json"),
    longest_edge: int = 3072,
) -> dict:
    """Add a component that Astra/Sol will look for, taught by images with a box drawn on them.

    Existing class IDs never change. Repeating the same request changes nothing.
    """
    name = name.strip()
    definition = definition.strip()
    if not name or not definition or not example_images:
        raise AnnotationError("A new class needs a name, a definition and an example image")

    pictures = []
    for image_path in example_images:
        picture = load_primary(Path(image_path))
        picture.thumbnail((longest_edge, longest_edge), Image.Resampling.LANCZOS)
        pictures.append(picture)

    ontology_path = ontology_path.expanduser().resolve()
    ontology = read_ontology(ontology_path)

    # The same name again is either a harmless repeat or a conflict.
    for component in ontology.classes:
        known_names = [known.lower() for known in [component.name, *component.aliases]]
        if name.lower() not in known_names:
            continue

        is_repeat = (
            component.example_images
            and component.definition == definition
            and len(component.example_images) == len(pictures)
        )
        if is_repeat:
            for stored_name, picture in zip(component.example_images, pictures, strict=True):
                if load_primary(ontology_path.parent / stored_name).tobytes() != picture.tobytes():
                    is_repeat = False
        if is_repeat:
            return component.model_dump()
        raise AnnotationError(f"A class named {component.name} already exists")

    key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    if not key or key in [component.key for component in ontology.classes]:
        raise AnnotationError("That name can't be turned into a new unique class key")

    example_names = []
    for number, picture in enumerate(pictures, start=1):
        example_name = f"new-class-examples/{key}-{number}.png"
        save_png(picture, ontology_path.parent / example_name)
        example_names.append(example_name)

    new_component = {
        "id": max(component.id for component in ontology.classes) + 1,
        "key": key,
        "name": name,
        "definition": definition,
        "coco_id": max(component.coco_id for component in ontology.classes) + 1,
        "yolo_id": max(component.yolo_id for component in ontology.classes) + 1,
        "example_images": example_names,
    }

    # Keep the file's one-class-per-line layout: add the new class after the last one.
    lines = ontology_path.read_text(encoding="utf-8").splitlines()
    last_class = max(i for i, line in enumerate(lines) if line.strip().startswith('{"id"'))
    indent = lines[last_class][: len(lines[last_class]) - len(lines[last_class].lstrip())]
    lines[last_class] = lines[last_class].rstrip().rstrip(",") + ","
    lines.insert(last_class + 1, indent + json.dumps(new_component, ensure_ascii=False))
    new_text = "\n".join(lines) + "\n"
    Ontology.model_validate_json(new_text)

    temporary_path = ontology_path.with_suffix(".json.pending")
    temporary_path.write_text(new_text, encoding="utf-8")
    os.replace(temporary_path, ontology_path)
    return new_component
