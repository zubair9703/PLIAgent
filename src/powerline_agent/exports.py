"""COCO and YOLO writers that consume only finished canonical records."""

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from .images import load_primary, validate_annotations
from .schemas import AnnotationError, Ontology, write_json

AnnotatedImage = tuple[dict, list[dict]]


def export_coco(annotated: list[AnnotatedImage], ontology: Ontology, destination: Path) -> None:
    category_ids = {component.id: component.coco_id for component in ontology.classes}
    images, annotations = [], []
    for image_number, (image, boxes) in enumerate(annotated, 1):
        images.append(
            {
                "id": image_number,
                "file_name": f"images/{image['image_id']}.png",
                "width": image["width"],
                "height": image["height"],
            }
        )
        for box in boxes:
            x_min, y_min, x_max, y_max = box["bbox_xyxy"]
            annotations.append(
                {
                    "id": len(annotations) + 1,
                    "image_id": image_number,
                    "category_id": category_ids[box["class_id"]],
                    "bbox": [x_min, y_min, x_max - x_min, y_max - y_min],
                    "area": (x_max - x_min) * (y_max - y_min),
                    "iscrowd": 0,
                    "canonical_id": box["annotation_id"],
                }
            )
    write_json(
        destination,
        {
            "images": images,
            "annotations": annotations,
            "categories": [{"id": c.coco_id, "name": c.name} for c in ontology.classes],
        },
    )


def export_yolo(annotated: list[AnnotatedImage], ontology: Ontology, directory: Path) -> None:
    class_indices = {component.id: component.yolo_id for component in ontology.classes}
    labels_dir = directory / "labels"
    labels_dir.mkdir(parents=True)
    for image, boxes in annotated:
        lines = []
        for box in boxes:
            x_min, y_min, x_max, y_max = box["bbox_xyxy"]
            values = (
                (x_min + x_max) / (2 * image["width"]),
                (y_min + y_max) / (2 * image["height"]),
                (x_max - x_min) / image["width"],
                (y_max - y_min) / image["height"],
            )
            lines.append(
                f"{class_indices[box['class_id']]} " + " ".join(f"{value:.12g}" for value in values)
            )
        # An image Astra submitted with no boxes gets an empty file: a negative example.
        (labels_dir / f"{image['image_id']}.txt").write_text(
            "".join(line + "\n" for line in lines), encoding="utf-8"
        )
    ordered = sorted(ontology.classes, key=lambda component: component.yolo_id)
    (directory / "classes.txt").write_text(
        "".join(component.name + "\n" for component in ordered), encoding="utf-8"
    )


def publish_exports(
    records: list[dict], ontology: Ontology, run_dir: Path, formats: tuple[str, ...]
) -> dict[str, str]:
    """Publish annotated images to a content-addressed folder, so repeats change nothing."""
    # Re-validate every annotated image. Failed images are never exported.
    annotated = []
    for record in sorted(records, key=lambda item: item["image"]["image_id"]):
        if record["status"] != "annotated":
            continue
        image = record["image"]
        with Path(image["path"]).open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != image["sha256"]:
                raise AnnotationError("A source image changed before export")
        if record["ontology_digest"] != ontology.digest:
            raise AnnotationError("An annotated image uses a different ontology")
        validate_annotations(record["annotations"], image, ontology)
        annotated.append((image, record["annotations"]))

    # Photos reusing dataset labels were never searched for classes added later.
    original_class_ids = [c.id for c in ontology.classes if not c.example_images]
    all_class_ids = [c.id for c in ontology.classes]
    classes_searched = {}
    for record in records:
        if record["status"] == "annotated":
            reused = record["finish_reason"] == "exact_reuse"
            classes_searched[record["image"]["image_id"]] = (
                original_class_ids if reused else all_class_ids
            )

    content = json.dumps(
        [[image, boxes] for image, boxes in annotated] + [ontology.digest, list(formats)],
        sort_keys=True,
    )
    root = run_dir / "exports"
    root.mkdir(parents=True, exist_ok=True)
    destination = root / hashlib.sha256(content.encode()).hexdigest()[:20]
    if not destination.exists():
        staging = Path(tempfile.mkdtemp(prefix=".pending-", dir=root))
        try:
            (staging / "images").mkdir()
            for image, _ in annotated:
                load_primary(Path(image["path"])).save(
                    staging / "images" / f"{image['image_id']}.png"
                )
            if "coco" in formats:
                export_coco(annotated, ontology, staging / "annotations.coco.json")
            if "yolo" in formats:
                export_yolo(annotated, ontology, staging / "yolo")
            write_json(
                staging / "manifest.json",
                {
                    "ontology_version": ontology.version,
                    "ontology_digest": ontology.digest,
                    "annotated_image_ids": [image["image_id"] for image, _ in annotated],
                    "classes_searched": classes_searched,
                    "excluded": {
                        record["image"]["image_id"]: record["status"]
                        for record in records
                        if record["status"] != "annotated"
                    },
                },
            )
            os.replace(staging, destination)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    paths = {
        "manifest": str(destination / "manifest.json"),
        "images": str(destination / "images"),
    }
    if "coco" in formats:
        paths["coco"] = str(destination / "annotations.coco.json")
    if "yolo" in formats:
        paths["yolo"] = str(destination / "yolo")
    return paths
