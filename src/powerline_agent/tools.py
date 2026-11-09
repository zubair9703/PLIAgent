"""The actions the model may request, and the ML detector run. Python executes them all."""

import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

from .images import draw_boxes, load_primary, prepare_view, to_original, validate_annotations
from .schemas import (
    GetView,
    Ontology,
    RunSettings,
    SubmitAnnotations,
    check_box,
    read_json,
    write_json,
)


def tool_error(code: str) -> dict:
    return {"status": "error", "code": code}


def new_annotation(
    image_id: str,
    index: int,
    class_id: int,
    box: list[float],
    source: str,
    review_flags: list[str],
    provenance: dict,
) -> dict:
    """Create a canonical box whose ID is the same if the same work is repeated."""
    check_box(box)
    identity = json.dumps([image_id, class_id, box, index])
    return {
        "annotation_id": hashlib.sha256(identity.encode()).hexdigest()[:24],
        "image_id": image_id,
        "class_id": class_id,
        "bbox_xyxy": [float(value) for value in box],
        "review_flags": list(review_flags),
        "source": source,
        "provenance": provenance,
    }


def save_annotations(
    settings: RunSettings,
    image: dict,
    ontology: Ontology,
    annotations: list[dict],
    findings: list[str],
) -> None:
    """Draw the final boxes over the overview and store them in the image record."""
    image_folder = settings.image_folder(image["image_id"])
    overview = read_json(image_folder / "views" / "overview.json")
    draw_boxes(
        image_folder / "views" / "overview.png",
        annotations,
        overview["transform"],
        ontology,
        image_folder / "annotated.png",
    )
    record = read_json(image_folder / "record.json")
    record["annotations"] = annotations
    record["findings"] = findings
    write_json(image_folder / "record.json", record)


def get_view(
    arguments: GetView,
    *,
    settings: RunSettings,
    image: dict,
    known_view_ids: list[str],
    can_create_view: bool,
) -> tuple[dict, dict | None]:
    """Return a tool observation and, on success, the view whose picture comes next."""
    views_folder = settings.image_folder(image["image_id"]) / "views"
    parent_path = views_folder / f"{arguments.parent_view_id}.json"
    if not parent_path.exists():
        return tool_error("unknown_view"), None

    view_id = arguments.parent_view_id
    crop = None
    if arguments.region_xyxy is not None:
        # The region is in the parent view's pixels; the crop is cut from the original photo.
        parent_transform = read_json(parent_path)["transform"]
        try:
            region = to_original(arguments.region_xyxy, parent_transform)
        except ValueError:
            return tool_error("invalid_region"), None
        crop = [
            max(0, math.floor(region[0])),
            max(0, math.floor(region[1])),
            min(image["width"], math.ceil(region[2])),
            min(image["height"], math.ceil(region[3])),
        ]
        # The same crop always gets the same ID, so a repeated request reuses the saved view.
        if crop == [0, 0, image["width"], image["height"]]:
            view_id = "overview"
        else:
            view_id = "view-" + hashlib.sha256(json.dumps(crop).encode()).hexdigest()[:12]

    if view_id != "overview" and view_id not in known_view_ids and not can_create_view:
        return tool_error("view_budget_exhausted"), None

    view_path = views_folder / f"{view_id}.json"
    if not view_path.exists():
        picture_path = view_path.with_suffix(".png")
        transform = prepare_view(image, picture_path, settings.longest_edge, crop)
        write_json(
            view_path,
            {
                "view_id": view_id,
                "image": str(picture_path.relative_to(settings.run_folder)),
                "transform": transform,
            },
        )

    view = read_json(view_path)
    observation = {
        "status": "ok",
        "view_id": view_id,
        "coordinate_frame": "model_image_pixels",
        "submitted_dimensions": [
            view["transform"]["visible_width"],
            view["transform"]["visible_height"],
        ],
        "transform": view["transform"],
        "image_attached_in_next_message": True,
    }
    return observation, {"view": view}


def submit_annotations(
    arguments: SubmitAnnotations,
    *,
    call_id: str,
    settings: RunSettings,
    image: dict,
    ontology: Ontology,
) -> dict:
    """Validate Astra's final boxes, convert them to original pixels and save them."""
    image_folder = settings.image_folder(image["image_id"])
    overview = read_json(image_folder / "views" / "overview.json")

    try:
        annotations = []
        for index, proposal in enumerate(arguments.annotations):
            annotation = new_annotation(
                image["image_id"],
                index,
                proposal.class_id,
                to_original(proposal.bbox_xyxy, overview["transform"]),
                "astra",
                proposal.review_flags,
                {"run_id": settings.run_id, "call_id": call_id},
            )
            annotations.append(annotation)
        validate_annotations(annotations, image, ontology)
    except ValueError:
        return tool_error("invalid_box")

    save_annotations(settings, image, ontology, annotations, arguments.findings)
    return {"status": "ok", "annotation_count": len(annotations)}


def predict_boxes(detector: Any, settings: RunSettings, image: dict, ontology: Ontology) -> dict:
    """Run the ML detector on one photo, draw its boxes and return everything to save."""
    image_folder = settings.image_folder(image["image_id"])
    overview = read_json(image_folder / "views" / "overview.json")
    transform = overview["transform"]

    class_id_by_name = {}
    class_name_by_id = {}
    for component in ontology.classes:
        class_name_by_id[component.id] = component.name
        for name in [component.name, *component.aliases]:
            class_id_by_name[name] = component.id

    image_size = detector.ckpt["train_args"]["imgsz"]
    started = time.perf_counter()
    result = detector.predict(
        load_primary(Path(image["path"])),
        imgsz=image_size,
        conf=settings.detector_confidence,
        device=settings.detector_device,
        verbose=False,
    )[0]
    seconds = time.perf_counter() - started

    # Detections stay in original pixels. Proposals are the same boxes in overview pixels,
    # which is the frame the model answers in.
    scale_x = transform["visible_width"] / transform["original_width"]
    scale_y = transform["visible_height"] / transform["original_height"]
    detections = []
    proposals = []
    invalid_boxes = 0
    columns = (result.boxes.xyxy.tolist(), result.boxes.cls.tolist(), result.boxes.conf.tolist())
    for box, raw_class, score in zip(*columns, strict=True):
        raw_name = detector.names[int(raw_class)]
        class_id = class_id_by_name.get(raw_name)
        if class_id is None:
            continue  # Listed below as a class the ontology doesn't have.

        x_min, y_min, x_max, y_max = box
        # Written as positive checks so that a NaN coordinate fails every one of them.
        box_is_valid = (
            x_max > x_min
            and y_max > y_min
            and x_min >= 0
            and y_min >= 0
            and x_max <= image["width"]
            and y_max <= image["height"]
        )
        if not box_is_valid:
            invalid_boxes += 1
            continue

        detections.append(
            {
                "raw_class_id": int(raw_class),
                "raw_class_name": raw_name,
                "class_id": class_id,
                "score": score,
                "bbox_xyxy": box,
            }
        )
        proposals.append(
            {
                "number": len(detections),
                "class_id": class_id,
                "class_name": class_name_by_id[class_id],
                "score": score,
                "bbox_xyxy": [x_min * scale_x, y_min * scale_y, x_max * scale_x, y_max * scale_y],
            }
        )

    overlay_path = image_folder / "detector-overlay.png"
    draw_boxes(
        image_folder / "views" / "overview.png", detections, transform, ontology, overlay_path
    )

    with settings.detector_weights.open("rb") as weights_file:
        weights_hash = hashlib.file_digest(weights_file, "sha256").hexdigest()

    covered_class_ids = set()
    unmatched_class_names = []
    for raw_name in detector.names.values():
        if raw_name in class_id_by_name:
            covered_class_ids.add(class_id_by_name[raw_name])
        else:
            unmatched_class_names.append(raw_name)

    return {
        "detections": detections,
        "covered_class_ids": sorted(covered_class_ids),
        "unmatched_class_names": unmatched_class_names,
        "invalid_boxes": invalid_boxes,
        "image_size": image_size,
        "confidence": settings.detector_confidence,
        "seconds": round(seconds, 3),
        "proposals": proposals,
        "overlay": str(overlay_path.relative_to(settings.run_folder)),
        "model_name": settings.detector_weights.name,
        "weights_sha256": weights_hash,
        "not_covered_class_ids": [c.id for c in ontology.classes if c.id not in covered_class_ids],
    }
