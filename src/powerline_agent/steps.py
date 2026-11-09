"""The steps of the annotation workflow. graph.py connects them in order."""

import hashlib
from pathlib import Path
from typing import Any

from langgraph.config import get_stream_writer
from openai import AsyncOpenAI
from pydantic import ValidationError

from .astra import TOOL_ARGUMENTS, TOOL_DEFINITIONS, call_astra, to_api_input
from .exports import publish_exports
from .images import IMAGE_SUFFIXES, image_record, prepare_view
from .inputs import (
    DETECTOR_POLICY,
    NEW_CLASS_POLICY,
    PLANNER_POLICY,
    annotate_message,
    inspect_view_message,
)
from .references import prepare_knowledge
from .schemas import AgentState, AnnotationError, RunSettings, read_json, read_ontology, write_json
from .tools import (
    get_view,
    new_annotation,
    predict_boxes,
    save_annotations,
    submit_annotations,
    tool_error,
)


def report(settings: RunSettings, event: str, image_id: str | None = None, **details: Any) -> None:
    get_stream_writer()(
        {"run_id": settings.run_id, "event": event, "image_id": image_id, **details}
    )


def remaining_budget(settings: RunSettings, counts: dict[str, int]) -> dict[str, int]:
    return {
        "planner_turns": settings.max_planner_turns - counts["planner_turns"],
        "view_requests": settings.max_view_requests - counts["view_requests"],
    }


def finish(status: str, reason: str) -> dict:
    """The state update that ends work on the current image."""
    return {"next_step": "finish_image", "finish_status": status, "finish_reason": reason}


def save_message(image_folder: Path, number: int, message: dict) -> None:
    """Write a message once. A re-executed step keeps the first saved copy."""
    path = image_folder / "messages" / f"{number:04}.json"
    if not path.exists():
        write_json(path, {"number": number, **message})


def prepare_run(settings: RunSettings, state: AgentState) -> dict:
    """Freeze the ontology, list the input images and build the reference galleries."""
    run_folder = settings.run_folder
    run_folder.mkdir(parents=True, exist_ok=True)
    ontology = read_ontology(settings.ontology_path)
    write_json(run_folder / "ontology.json", ontology.model_dump())

    # Find the input images.
    found_paths: set[Path] = set()
    for path in settings.inputs:
        if not path.exists():
            raise AnnotationError("An input path does not exist")
        candidates = [path] if path.is_file() else path.rglob("*")
        for candidate in candidates:
            if candidate.suffix.lower() in IMAGE_SUFFIXES and candidate.is_file():
                found_paths.add(candidate)
    if not found_paths:
        raise AnnotationError("No supported images were found")

    # Record each image. An unreadable file is kept in the list so it can be reported.
    manifest = []
    for path in sorted(found_paths)[: settings.image_limit]:
        try:
            manifest.append(image_record(path))
        except (OSError, ValueError):
            image_id = hashlib.sha256(str(path).encode()).hexdigest()[:24]
            manifest.append({"image_id": image_id, "path": str(path), "error": "image_unreadable"})
    write_json(run_folder / "manifest.json", manifest)

    report(settings, "knowledge.loading")
    target_hashes = {item["sha256"] for item in manifest if "sha256" in item}
    prepare_knowledge(settings, ontology, target_hashes)
    report(settings, "run.prepared", image_count=len(manifest))

    return {
        "run_id": settings.run_id,
        "ontology_digest": ontology.digest,
        "image_ids": [item["image_id"] for item in manifest],
        "index": 0,
        "results": {},
        "status": "running",
    }


def start_image(settings: RunSettings, state: AgentState) -> dict:
    """Reset the per-image budgets, then decide how work on this image begins."""
    run_folder = settings.run_folder
    image = read_json(run_folder / "manifest.json")[state["index"]]
    image_id = image["image_id"]
    image_folder = settings.image_folder(image_id)
    write_json(
        image_folder / "record.json",
        {
            "image": image,
            "ontology_digest": state["ontology_digest"],
            "status": "running",
            "annotations": [],
            "findings": [],
            "finish_reason": "",
        },
    )
    report(settings, "image.started", image_id)

    counts = {"planner_turns": 0, "view_requests": 0}
    update: dict[str, Any] = {
        "image_id": image_id,
        "message_count": 0,
        "counts": counts,
        "view_ids": [],
        "pending_call": None,
    }

    # Prepare the whole-image view that every submitted box is measured against.
    failure = image.get("error")
    if not failure:
        picture_path = image_folder / "views" / "overview.png"
        try:
            if image_record(Path(image["path"]))["sha256"] != image["sha256"]:
                failure = "source_changed"
            else:
                transform = prepare_view(image, picture_path, settings.longest_edge)
                write_json(
                    picture_path.with_suffix(".json"),
                    {
                        "view_id": "overview",
                        "image": str(picture_path.relative_to(run_folder)),
                        "transform": transform,
                    },
                )
        except (OSError, ValueError):
            failure = "image_unreadable"
    if failure:
        return update | finish("failed", failure)

    # This exact file already has labels in the dataset, so no model call is needed.
    ontology = read_ontology(run_folder / "ontology.json")
    known_boxes = read_json(run_folder / "knowledge" / "exact.json").get(image["sha256"])
    if known_boxes is not None:
        annotations = []
        for index, box in enumerate(known_boxes):
            annotations.append(
                new_annotation(
                    image_id,
                    index,
                    box["class_id"],
                    box["bbox_xyxy"],
                    "exact_reuse",
                    [],
                    {"run_id": settings.run_id},
                )
            )
        save_annotations(settings, image, ontology, annotations, [])
        report(settings, "image.exact_reuse", image_id)
        return update | finish("annotated", "exact_reuse")

    update["next_step"] = "detect"
    return update


def detect_components(settings: RunSettings, detector: Any, state: AgentState) -> dict:
    """Run the ML detector if one is configured, then write the first message for the model."""
    image_id = state["image_id"]
    run_folder = settings.run_folder
    image_folder = settings.image_folder(image_id)
    record = read_json(image_folder / "record.json")
    image = record["image"]
    ontology = read_ontology(run_folder / "ontology.json")

    detector_result = None
    record["detector"] = {"status": "off"}
    if settings.detector_weights is not None:
        saved_result_path = image_folder / "detections.json"
        try:
            if saved_result_path.exists():
                detector_result = read_json(saved_result_path)  # Ran before a restart.
            elif detector is None:
                raise AnnotationError("The detector could not be loaded")
            else:
                detector_result = predict_boxes(detector, settings, image, ontology)
                write_json(saved_result_path, detector_result)
        except Exception as error:  # Any detector problem must leave the photo for the model.
            reason = str(error) if isinstance(error, AnnotationError) else type(error).__name__
            record["detector"] = {"status": "failed", "reason": reason}
            report(settings, "detector.failed", image_id, reason=reason)

    if detector_result is not None:
        detection_count = len(detector_result["detections"])
        record["detector"] = {"status": "used", "detections": detection_count}
        report(settings, "detector.finished", image_id, detections=detection_count)
    write_json(image_folder / "record.json", record)

    # New instructions apply only when their inputs are present.
    new_classes = read_json(run_folder / "knowledge" / "new-classes.json")
    policy = PLANNER_POLICY
    if detector_result is not None:
        policy += DETECTOR_POLICY
    if new_classes:
        policy += NEW_CLASS_POLICY

    knowledge_path = run_folder / "knowledge" / "context.json"
    knowledge = read_json(knowledge_path) if knowledge_path.exists() else None
    save_message(image_folder, 0, {"role": "system", "origin": "application", "text": policy})
    save_message(
        image_folder,
        1,
        annotate_message(
            settings.run_id,
            image,
            read_json(image_folder / "views" / "overview.json"),
            ontology,
            knowledge,
            remaining_budget(settings, state["counts"]),
            detector_result,
            new_classes,
        ),
    )
    return {"message_count": 2}


async def ask_astra(settings: RunSettings, client: AsyncOpenAI, state: AgentState) -> dict:
    """Ask the model for its next action, sending only what is new since its last response."""
    counts = dict(state["counts"])
    image_id = state["image_id"]
    image_folder = settings.image_folder(image_id)
    if counts["planner_turns"] >= settings.max_planner_turns:
        return finish("no_annotations", "budget_exhausted")

    number = state["message_count"]
    saved_path = image_folder / "messages" / f"{number:04}.json"
    if saved_path.exists():
        # This step already ran before a restart, so reuse its response.
        message = read_json(saved_path)
    else:
        message_files = sorted((image_folder / "messages").glob("*.json"))[:number]
        history = [read_json(path) for path in message_files]

        # OpenAI already holds everything up to its last response.
        last_response = None
        for old_message in reversed(history):
            if old_message["role"] == "assistant":
                last_response = old_message
                break

        options: dict[str, Any] = {
            "tools": TOOL_DEFINITIONS,
            "parallel_tool_calls": False,
            "store": True,
        }
        if counts["planner_turns"] == settings.max_planner_turns - 1:
            # Out of turns: make sure the paid work ends with annotations.
            options["tool_choice"] = {"type": "function", "name": "submit_annotations"}

        new_messages = history
        if last_response:
            options["previous_response_id"] = last_response["response_id"]
            new_messages = history[last_response["number"] + 1 :]

        input_items = []
        for new_message in new_messages:
            input_items.append(
                to_api_input(new_message, settings.run_folder, settings.image_detail)
            )
        message = await call_astra(client, settings, input_items, **options)
        save_message(image_folder, number, message)

    counts["planner_turns"] += 1
    report(settings, "agent.turn", image_id, budget=remaining_budget(settings, counts))

    update = {"message_count": number + 1, "counts": counts}
    function_calls = [item for item in message["output"] if item["type"] == "function_call"]
    if not function_calls:
        return update | finish("no_annotations", "no_tool_call")
    if len(function_calls) > 1 or message["response_status"] != "completed":
        return update | finish("no_annotations", "invalid_model_response")

    call = function_calls[0]
    update["pending_call"] = {
        "call_id": call["call_id"],
        "name": call["name"],
        "arguments": call["arguments"],
    }
    update["next_step"] = "tools"
    return update


def run_tool(settings: RunSettings, state: AgentState) -> dict:
    """Check and run the requested tool, then save the observation before moving on."""
    image_id = state["image_id"]
    image_folder = settings.image_folder(image_id)
    image = read_json(image_folder / "record.json")["image"]
    counts = dict(state["counts"])
    view_ids = list(state["view_ids"])
    call = state["pending_call"]
    tool_name = call["name"]
    number = state["message_count"]

    saved_path = image_folder / "messages" / f"{number:04}.json"
    attachments = None
    if saved_path.exists():
        # This tool already ran before a restart, so reuse its result.
        saved_message = read_json(saved_path)
        output = saved_message["output"]
        attachments = saved_message.get("attachments")
    elif tool_name not in TOOL_ARGUMENTS:
        output = tool_error("unknown_tool")
    else:
        try:
            arguments = TOOL_ARGUMENTS[tool_name].model_validate_json(call["arguments"])
        except ValidationError:
            output = tool_error("invalid_arguments")
        else:
            if tool_name == "get_view":
                output, attachments = get_view(
                    arguments,
                    settings=settings,
                    image=image,
                    known_view_ids=view_ids,
                    can_create_view=counts["view_requests"] < settings.max_view_requests,
                )
            else:
                output = submit_annotations(
                    arguments,
                    call_id=call["call_id"],
                    settings=settings,
                    image=image,
                    ontology=read_ontology(settings.run_folder / "ontology.json"),
                )

    save_message(
        image_folder,
        number,
        {
            "role": "tool",
            "origin": "application",
            "call_id": call["call_id"],
            "name": tool_name,
            "output": output,
            "attachments": attachments,
        },
    )
    next_number = number + 1

    succeeded = output["status"] == "ok"
    if tool_name == "get_view" and succeeded:
        if output["view_id"] != "overview" and output["view_id"] not in view_ids:
            view_ids.append(output["view_id"])
            counts["view_requests"] += 1
        # The new picture follows the tool result as its own message.
        save_message(
            image_folder,
            next_number,
            inspect_view_message(
                settings.run_id,
                image,
                attachments["view"],
                read_ontology(settings.run_folder / "ontology.json"),
                remaining_budget(settings, counts),
            ),
        )
        next_number += 1

    report(
        settings,
        "tool.completed",
        image_id,
        tool=tool_name if tool_name in TOOL_ARGUMENTS else "unknown",
        status=output["status"],
        code=output.get("code"),
    )
    update = {
        "counts": counts,
        "view_ids": view_ids,
        "message_count": next_number,
        "pending_call": None,
    }
    if tool_name == "submit_annotations" and succeeded:
        return update | finish("annotated", "annotations_submitted")
    return update | {"next_step": "agent"}


def finish_image(settings: RunSettings, state: AgentState) -> dict:
    image_id = state["image_id"]
    image_folder = settings.image_folder(image_id)
    status = state["finish_status"]
    reason = state["finish_reason"]

    record = read_json(image_folder / "record.json")
    record["status"] = status
    record["finish_reason"] = reason
    write_json(image_folder / "record.json", record)
    report(settings, "image.finished", image_id, status=status, reason=reason)

    next_index = state["index"] + 1
    has_more_images = next_index < len(state["image_ids"])
    return {
        "index": next_index,
        "results": state["results"] | {image_id: status},
        "next_step": "select_image" if has_more_images else "export",
    }


def export_labels(settings: RunSettings, state: AgentState) -> dict:
    run_folder = settings.run_folder
    records = [read_json(path) for path in sorted((run_folder / "images").glob("*/record.json"))]
    ontology = read_ontology(run_folder / "ontology.json")
    export_paths = publish_exports(records, ontology, run_folder, settings.formats)
    report(settings, "export.completed")
    return {"export_paths": export_paths, "status": "complete"}
