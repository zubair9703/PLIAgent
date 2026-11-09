"""Labeled dataset examples and the two reference galleries shown to Astra."""

import hashlib
import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

from .images import IMAGE_SUFFIXES, image_record, load_primary, save_png
from .schemas import (
    AnnotationError,
    Ontology,
    RunSettings,
    read_json,
    write_json,
)

# These objects sit side by side or overlap, so one box in a tile would suggest one is enough.
CLASSES_WITH_ALL_LABELS_DRAWN = {
    "conductor_perfect",
    "corona_ring",
    "insulator_perfect",
    "vibration_damper",
}


def load_labeled_examples(dataset_dir: Path, ontology: Ontology) -> dict:
    """Read COCO labels, skipping invalid boxes rather than repairing them.

    Returns every valid labeled box as a reference, plus an exact-reuse lookup. An image
    with any invalid or unmapped box is left out of the lookup: partial labels are not
    a complete annotation of that image.
    """
    class_by_name = {}
    for component in ontology.classes:
        for name in [component.name, *component.aliases]:
            class_by_name[name] = component.id

    references = []
    exact_boxes = {}
    skipped_boxes = 0

    for label_file in sorted(dataset_dir.rglob("*.coco.json")):
        data = read_json(label_file)
        source_group = label_file.relative_to(dataset_dir).parts[0]
        category_names = {category["id"]: category["name"] for category in data["categories"]}

        items_by_image: dict[int, list[dict]] = {}
        for item in data["annotations"]:
            items_by_image.setdefault(item["image_id"], []).append(item)

        for declared in data["images"]:
            items = items_by_image.get(declared["id"], [])
            path = (label_file.parent / declared["file_name"]).resolve()
            if path.suffix.lower() not in IMAGE_SUFFIXES or not path.is_file():
                skipped_boxes += len(items)
                continue
            image = image_record(path)
            if (image["width"], image["height"]) != (declared["width"], declared["height"]):
                skipped_boxes += len(items)
                continue

            image_boxes = []
            for item in items:
                x, y, width, height = item["bbox"]
                box = [x, y, x + width, y + height]
                class_id = class_by_name.get(category_names.get(item["category_id"]))
                box_is_valid = (
                    width > 0
                    and height > 0
                    and x >= 0
                    and y >= 0
                    and box[2] <= image["width"]
                    and box[3] <= image["height"]
                )
                if class_id is None or not box_is_valid:
                    skipped_boxes += 1
                    continue
                image_boxes.append({"class_id": class_id, "bbox_xyxy": box})
                references.append(
                    {
                        "reference_id": f"{image['sha256'][:16]}-{item['id']}",
                        "source_group": source_group,
                        "class_id": class_id,
                        "bbox_xyxy": box,
                        "image": image,
                    }
                )

            labels_are_complete = len(image_boxes) == len(items)
            if image_boxes and labels_are_complete:
                exact_boxes[image["sha256"]] = image_boxes

    return {"references": references, "exact_boxes": exact_boxes, "skipped_boxes": skipped_boxes}


def margin_crop(boxes: list[list[float]], image: dict, margin_fraction: float) -> list[int]:
    """Return the whole-pixel rectangle around the boxes plus a proportional margin."""
    x_min, y_min = min(box[0] for box in boxes), min(box[1] for box in boxes)
    x_max, y_max = max(box[2] for box in boxes), max(box[3] for box in boxes)
    margin = max(6, margin_fraction * max(x_max - x_min, y_max - y_min))
    return [
        max(0, math.floor(x_min - margin)),
        max(0, math.floor(y_min - margin)),
        min(image["width"], math.ceil(x_max + margin)),
        min(image["height"], math.ceil(y_max + margin)),
    ]


def paste_crop(
    gallery: Image.Image,
    source_path: str,
    crop: list[int],
    left: int,
    top: int,
    max_width: int,
    max_height: int,
) -> tuple[list[int], float, float]:
    """Paste a scaled crop into the gallery. Returns its source size and its two scales."""
    picture = load_primary(Path(source_path)).crop(crop)
    source_size = list(picture.size)
    scale = min(max_width / picture.width, max_height / picture.height)
    new_size = (max(1, round(picture.width * scale)), max(1, round(picture.height * scale)))
    picture = picture.resize(new_size, Image.Resampling.LANCZOS)
    gallery.paste(picture, (left, top))
    return source_size, picture.width / source_size[0], picture.height / source_size[1]


def to_gallery_box(
    box: list[float], crop: list[int], left: int, top: int, scale_x: float, scale_y: float
) -> list[float]:
    """Convert a box from original-photo pixels to its position in the gallery."""
    return [
        left + (box[0] - crop[0]) * scale_x,
        top + (box[1] - crop[1]) * scale_y,
        left + (box[2] - crop[0]) * scale_x,
        top + (box[3] - crop[1]) * scale_y,
    ]


def other_labels_in_crop(
    reference: dict, references: list[dict], crop: list[int]
) -> list[list[float]]:
    """Return the photo's other labels of this class that show in the crop, cut to its edges."""
    boxes = []
    for other in references:
        if other["reference_id"] == reference["reference_id"]:
            continue
        if other["class_id"] != reference["class_id"]:
            continue
        if other["image"]["sha256"] != reference["image"]["sha256"]:
            continue
        x_min, y_min, x_max, y_max = other["bbox_xyxy"]
        visible = [
            max(crop[0], x_min),
            max(crop[1], y_min),
            min(crop[2], x_max),
            min(crop[3], y_max),
        ]
        if visible[2] > visible[0] and visible[3] > visible[1]:
            boxes.append(visible)
    return boxes


def build_reference_gallery(
    examples: list[dict], references: list[dict], ontology: Ontology, destination: Path
) -> list:
    """Draw one red-boxed crop per example and return each slot's gallery metadata."""
    names = {component.id: component.name for component in ontology.classes}
    keys = {component.id: component.key for component in ontology.classes}
    columns, cell_width, cell_height = 6, 320, 300
    rows = max(1, math.ceil(len(examples) / columns))
    gallery = Image.new("RGB", (columns * cell_width, rows * cell_height), "white")
    drawing = ImageDraw.Draw(gallery)
    metadata = []
    for index, reference in enumerate(examples):
        crop = margin_crop([reference["bbox_xyxy"]], reference["image"], 0.35)
        left = index % columns * cell_width + 8
        top = index // columns * cell_height + 8
        source_size, scale_x, scale_y = paste_crop(
            gallery, reference["image"]["path"], crop, left, top, cell_width - 16, cell_height - 56
        )
        gallery_box = to_gallery_box(reference["bbox_xyxy"], crop, left, top, scale_x, scale_y)
        drawing.rectangle(gallery_box, outline="red", width=2)
        class_name = names[reference["class_id"]]
        drawing.text(
            (left, top + cell_height - 52),
            f"R{index + 1} | {reference['class_id']}: {class_name}",
            fill="black",
            font_size=13,
        )
        slot = {
            "slot": f"R{index + 1}",
            "reference_id": reference["reference_id"],
            "class_id": reference["class_id"],
            "class_name": class_name,
            "gallery_bbox_xyxy": gallery_box,
            "source_crop_size": source_size,
        }
        if keys[reference["class_id"]] in CLASSES_WITH_ALL_LABELS_DRAWN:
            other_boxes = []
            for box in other_labels_in_crop(reference, references, crop):
                other_box = to_gallery_box(box, crop, left, top, scale_x, scale_y)
                drawing.rectangle(other_box, outline="red", width=2)
                other_boxes.append(other_box)
            slot["other_labeled_boxes"] = other_boxes
        if "variant" in reference:
            slot["variant"] = reference["variant"]
            drawing.text(
                (left, top + cell_height - 36), reference["variant"], fill="dimgray", font_size=12
            )
        metadata.append(slot)
    if examples:
        save_png(gallery, destination)
    return metadata


def select_jumper_scenes(references: list[dict], policy: dict, excluded_hashes: set[str]) -> list:
    """Prefer curated scenes, then fill any excluded slots with the busiest jumper scenes.

    Box overlap only ranks scene complexity. It says nothing about cable identity and
    never justifies merging or deleting target annotations.
    """
    known_hashes = {reference["image"]["sha256"] for reference in references}
    preferred = {
        scene["sha256"]: (position, scene["note"])
        for position, scene in enumerate(policy["preferred_images"])
    }
    if not set(preferred) <= known_hashes:
        raise AnnotationError("A preferred jumper image has no valid labels in the dataset")
    by_image: dict[str, list[dict]] = {}
    for reference in references:
        if (
            reference["class_id"] == policy["class_id"]
            and reference["source_group"] in policy["source_groups"]
            and reference["image"]["sha256"] not in excluded_hashes
        ):
            by_image.setdefault(reference["image"]["sha256"], []).append(reference)
    scenes = []
    for digest, scene_references in by_image.items():
        overlap_pairs = 0
        for position, first in enumerate(scene_references):
            a_left, a_top, a_right, a_bottom = first["bbox_xyxy"]
            for second in scene_references[position + 1 :]:
                b_left, b_top, b_right, b_bottom = second["bbox_xyxy"]
                if min(a_right, b_right) > max(a_left, b_left) and min(a_bottom, b_bottom) > max(
                    a_top, b_top
                ):
                    overlap_pairs += 1
        priority, note = preferred.get(
            digest, (len(preferred), "Additional context ranked by jumper-box overlap and count")
        )
        scenes.append(
            {
                "references": scene_references,
                "selection_note": note,
                "overlap_pairs": overlap_pairs,
                "priority": priority,
                "sha256": digest,
            }
        )
    scenes.sort(
        key=lambda scene: (
            scene["priority"],
            -scene["overlap_pairs"],
            -len(scene["references"]),
            scene["sha256"],
        )
    )
    return scenes[: policy["max_images"]]


def build_jumper_gallery(scenes: list[dict], policy: dict, destination: Path) -> list:
    """Draw wider jumper scenes with every valid jumper label numbered."""
    palette = ["#ff3131", "#00c9e8", "#ffe036", "#ff70ed", "#7de13c", "#ff9a34"]
    columns, cell_width, cell_height = 2, 680, 520
    rows = max(1, math.ceil(len(scenes) / columns))
    gallery = Image.new("RGB", (columns * cell_width, rows * cell_height), "white")
    drawing = ImageDraw.Draw(gallery)
    panels = []
    for index, scene in enumerate(scenes):
        image = scene["references"][0]["image"]
        crop = margin_crop(
            [reference["bbox_xyxy"] for reference in scene["references"]],
            image,
            policy["context_margin_fraction"],
        )
        left = index % columns * cell_width + 10
        top = index // columns * cell_height + 10
        source_size, scale_x, scale_y = paste_crop(
            gallery, image["path"], crop, left, top, cell_width - 20, cell_height - 80
        )
        labels = []
        for ordinal, reference in enumerate(scene["references"], 1):
            x_min, y_min, x_max, y_max = reference["bbox_xyxy"]
            gallery_box = to_gallery_box(reference["bbox_xyxy"], crop, left, top, scale_x, scale_y)
            label = f"J{index + 1}.{ordinal}"
            color = palette[(ordinal - 1) % len(palette)]
            drawing.rectangle(gallery_box, outline=color, width=2)
            drawing.text(
                (gallery_box[0] + 2, max(top, gallery_box[1] - 14)),
                label,
                fill=color,
                stroke_width=1,
                stroke_fill="black",
                font_size=13,
            )
            labels.append(
                {
                    "label": label,
                    "reference_id": reference["reference_id"],
                    "class_id": reference["class_id"],
                    "gallery_bbox_xyxy": gallery_box,
                    "touches_source_edge": x_min <= 0
                    or y_min <= 0
                    or x_max >= image["width"]
                    or y_max >= image["height"],
                }
            )
        drawing.text(
            (left, top + cell_height - 43), scene["selection_note"], fill="black", font_size=13
        )
        panels.append(
            {
                "slot": f"J{index + 1}",
                "selection_note": scene["selection_note"],
                "source_crop_size": source_size,
                "labels": labels,
            }
        )
    if scenes:
        save_png(gallery, destination)
    return panels


def prepare_knowledge(settings: RunSettings, ontology: Ontology, target_hashes: set[str]) -> None:
    """Freeze this run's reference galleries and exact-reuse lookup on disk."""
    knowledge_folder = settings.run_folder / "knowledge"

    # Copy examples of user-added classes into the run, so a later change can't affect it.
    new_classes = []
    for component in ontology.classes:
        if not component.example_images:
            continue
        run_images = []
        for example_image in component.example_images:
            source = settings.ontology_path.parent / example_image
            if not source.is_file():
                raise AnnotationError(f"The example image for {component.name} is missing")
            destination = knowledge_folder / "new-class-examples" / source.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            run_images.append(str(destination.relative_to(settings.run_folder)))
        new_classes.append(
            {
                "class_id": component.id,
                "name": component.name,
                "definition": component.definition,
                "images": run_images,
            }
        )
    write_json(knowledge_folder / "new-classes.json", new_classes)

    if settings.knowledge_dir is None:
        write_json(knowledge_folder / "exact.json", {})
        return

    labeled = load_labeled_examples(settings.knowledge_dir, ontology)
    references = labeled["references"]

    examples = []
    if settings.knowledge_examples_path is not None:
        references_by_id = {reference["reference_id"]: reference for reference in references}
        for item in read_json(settings.knowledge_examples_path)["examples"]:
            reference = references_by_id.get(item["reference_id"])
            if reference is None:
                raise AnnotationError("A hand-picked example has no valid label in the dataset")
            if reference["image"]["sha256"] not in target_hashes:
                examples.append(reference | {"variant": item["variant"]})
    gallery_path = knowledge_folder / "reference-gallery.png"
    gallery_metadata = build_reference_gallery(examples, references, ontology, gallery_path)

    context = {
        "snapshot_id": hashlib.sha256(json.dumps(references, sort_keys=True).encode()).hexdigest(),
        "selection": "class_balanced_examples",
        "skipped_boxes": labeled["skipped_boxes"],
        "gallery_path": str(gallery_path.relative_to(settings.run_folder)),
        "examples": gallery_metadata,
        "focus": None,
    }

    if settings.knowledge_focus_path is not None:
        policy = read_json(settings.knowledge_focus_path)
        for component in ontology.classes:
            if component.key == policy["class_key"]:
                policy["class_id"] = component.id
        focus_path = knowledge_folder / "jumper-context-gallery.png"
        scenes = select_jumper_scenes(references, policy, target_hashes)
        context["selection"] = "class_balanced_with_focused_contexts"
        context["focus"] = {
            "name": policy["name"],
            "class_key": policy["class_key"],
            "guidance": policy["guidance"],
            "gallery_path": str(focus_path.relative_to(settings.run_folder)),
            "panels": build_jumper_gallery(scenes, policy, focus_path),
        }

    write_json(knowledge_folder / "context.json", context)
    write_json(knowledge_folder / "exact.json", labeled["exact_boxes"])
