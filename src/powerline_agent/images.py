"""Image preparation, coordinate conversion, box validation and overlays."""

import hashlib
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, UnidentifiedImageError

from .schemas import AnnotationError, Ontology, check_box

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".mpo"}


def load_primary(path: Path) -> Image.Image:
    """Decode the first frame. Labels refer to the unrotated raster, so EXIF is dropped."""
    with Image.open(path) as source:
        source.seek(0)
        source.load()
        image = source.convert("RGB")
        image.info.clear()
        return image


def save_png(image: Image.Image, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".image-", dir=destination.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            image.save(stream, "PNG")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def image_record(path: Path) -> dict:
    """Hash the file and read its header. Full decoding happens when a view is prepared."""
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    try:
        with Image.open(path) as source:
            source.seek(0)
            width, height = source.size
            image_format = source.format or "unknown"
    except (OSError, ValueError, UnidentifiedImageError) as error:
        raise AnnotationError("Image header could not be read") from error
    return {
        "image_id": hashlib.sha256(f"{path.resolve()}{digest}".encode()).hexdigest()[:24],
        "path": str(path.resolve()),
        "sha256": digest,
        "width": width,
        "height": height,
        "format": image_format,
    }


def prepare_view(
    image: dict, destination: Path, longest_edge: int, crop: list[int] | None = None
) -> dict:
    """Save a crop of the original, shrunk (never enlarged) to the longest-edge limit.

    Returns the transform that maps the saved view back to the original image.
    """
    raster = load_primary(Path(image["path"]))
    if raster.size != (image["width"], image["height"]):
        raise AnnotationError("Source dimensions changed during the run")
    # Pillow crops whole pixels, so the transform must record the rounded rectangle.
    region = [round(value) for value in (crop or [0, 0, image["width"], image["height"]])]
    check_box(region)
    raster = raster.crop(region)
    raster.thumbnail((longest_edge, longest_edge), Image.Resampling.LANCZOS)
    save_png(raster, destination)
    return {
        "image_id": image["image_id"],
        "original_width": image["width"],
        "original_height": image["height"],
        "crop_xyxy": [float(value) for value in region],
        "visible_width": raster.width,
        "visible_height": raster.height,
    }


def to_original(box: list[float], transform: dict) -> list[float]:
    """Convert a box from view pixels to original-image pixels. It is never clipped."""
    check_box(box)
    x_min, y_min, x_max, y_max = box
    if (
        x_min < 0
        or y_min < 0
        or x_max > transform["visible_width"]
        or y_max > transform["visible_height"]
    ):
        raise AnnotationError("Box lies outside the submitted view")
    left, top, right, bottom = transform["crop_xyxy"]
    scale_x = (right - left) / transform["visible_width"]
    scale_y = (bottom - top) / transform["visible_height"]
    return [
        left + x_min * scale_x,
        top + y_min * scale_y,
        left + x_max * scale_x,
        top + y_max * scale_y,
    ]


def validate_annotations(annotations: list[dict], image: dict, ontology: Ontology) -> None:
    class_ids = {component.id for component in ontology.classes}
    seen_ids = set()
    for annotation in annotations:
        check_box(annotation["bbox_xyxy"])
        if annotation["image_id"] != image["image_id"]:
            raise AnnotationError("Annotation belongs to a different image")
        if annotation["class_id"] not in class_ids:
            raise AnnotationError("Annotation uses a class outside the ontology")
        if annotation["annotation_id"] in seen_ids:
            raise AnnotationError("Duplicate annotation ID")
        seen_ids.add(annotation["annotation_id"])
        x_min, y_min, x_max, y_max = annotation["bbox_xyxy"]
        if x_min < 0 or y_min < 0 or x_max > image["width"] or y_max > image["height"]:
            raise AnnotationError("Annotation lies outside the original image")


def draw_boxes(
    view_path: Path,
    annotations: list[dict],
    transform: dict,
    ontology: Ontology,
    destination: Path,
) -> None:
    """Draw numbered boxes over a view. Numbers follow the order of the annotation list."""
    raster = load_primary(view_path)
    draw = ImageDraw.Draw(raster)
    names = {component.id: component.name for component in ontology.classes}
    left, top, right, bottom = transform["crop_xyxy"]
    scale_x = transform["visible_width"] / (right - left)
    scale_y = transform["visible_height"] / (bottom - top)
    line_width = max(2, round(max(raster.size) / 800))

    for number, annotation in enumerate(annotations, 1):
        x_min, y_min, x_max, y_max = annotation["bbox_xyxy"]
        box_on_view = [
            (x_min - left) * scale_x,
            (y_min - top) * scale_y,
            (x_max - left) * scale_x,
            (y_max - top) * scale_y,
        ]
        color = (255, 70 + annotation["class_id"] * 19 % 150, 40)
        draw.rectangle(box_on_view, outline=color, width=line_width)
        draw.text(
            (box_on_view[0], max(0, box_on_view[1] - line_width * 5)),
            f"{number}: {names[annotation['class_id']]}",
            fill=color,
            font_size=max(14, line_width * 5),
        )
    save_png(raster, destination)
