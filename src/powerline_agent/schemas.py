"""Validated records shared by the graph, the tools and the exports."""

import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

STRICT_RECORD = ConfigDict(extra="forbid", allow_inf_nan=False)


class AnnotationError(ValueError):
    """An application-authored error message that is safe to show to the user."""


def check_box(value: Any) -> Any:
    """Require four finite numbers describing a rectangle with positive area."""
    if not isinstance(value, list | tuple) or len(value) != 4:
        raise ValueError("A box needs exactly four coordinates")
    if any(type(number) not in (int, float) or not math.isfinite(number) for number in value):
        raise ValueError("Box coordinates must be finite numbers")
    if value[2] <= value[0] or value[3] <= value[1]:
        raise ValueError("A box must have positive width and height")
    return list(value)


def check_identifier(value: str) -> str:
    """Model-supplied IDs name local files, so they must never be able to form a path."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise ValueError("Identifiers may only contain letters, digits, _ and -")
    return value


Box = Annotated[list[float], BeforeValidator(check_box)]
Identifier = Annotated[str, AfterValidator(check_identifier)]

# Current OpenAI models documented with image input and function calling (checked 2026-11-09).
SupportedModel = Literal["gpt-6-astra", "gpt-6.1-sol", "gpt-6.1-terra", "gpt-6-luna"]
# The effort values all of those models accept. gpt-6-astra rejects "none" with HTTP 400.
ReasoningEffort = Literal["low", "medium", "high", "xhigh", "max"]
# "default" is standard processing. "ultrafast" is left out: its docs describe WebSocket
# response.create events, and this application uses plain HTTP requests.
ServiceTier = Literal["default", "fast"]


def write_json(path: Path, value: Any) -> None:
    """Write through a temporary file so a crash never leaves a partial artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


class Component(BaseModel):
    model_config = STRICT_RECORD
    id: int
    key: str
    name: str
    definition: str
    aliases: list[str] = Field(default_factory=list)
    appearance_notes: list[str] = Field(default_factory=list)
    example_images: list[str] = Field(default_factory=list)
    coco_id: int = Field(ge=0)
    yolo_id: int = Field(ge=0)


class Ontology(BaseModel):
    model_config = STRICT_RECORD
    name: str
    version: str
    classes: list[Component] = Field(min_length=1)

    @model_validator(mode="after")
    def mappings_are_unambiguous(self) -> "Ontology":
        for field in ("id", "key", "name", "coco_id", "yolo_id"):
            values = [getattr(component, field) for component in self.classes]
            if len(set(values)) != len(values):
                raise ValueError(f"Duplicate ontology {field}")
        if sorted(component.yolo_id for component in self.classes) != list(
            range(len(self.classes))
        ):
            raise ValueError("YOLO class indices must be contiguous from zero")
        return self

    @property
    def digest(self) -> str:
        return hashlib.sha256(json.dumps(self.model_dump(), sort_keys=True).encode()).hexdigest()


def read_ontology(path: Path) -> Ontology:
    return Ontology.model_validate_json(path.read_text(encoding="utf-8"))


class RunSettings(BaseModel):
    model_config = STRICT_RECORD
    # Increase when saved runs can no longer be resumed. Version 4 added the detector step,
    # so runs started before it cannot continue.
    runtime_version: int = 4
    inputs: list[Path] = Field(min_length=1)
    run_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
    allow_hosted: bool = False
    ontology_path: Path = Path("config/ontology.json")
    knowledge_dir: Path | None = Path("dataset")
    knowledge_focus_path: Path | None = Path("config/jumper-knowledge.json")
    knowledge_examples_path: Path | None = Path("config/reference-examples.json")
    output_dir: Path = Path("outputs")
    state_dir: Path = Path(".state")
    image_limit: int | None = Field(default=None, gt=0)
    model: SupportedModel = "gpt-6-astra"
    effort: ReasoningEffort = "high"
    service_tier: ServiceTier = "fast"
    image_detail: Literal["low", "high", "auto", "original"] = "original"
    request_timeout_seconds: float = Field(default=300, gt=0)
    transport_retries: int = Field(default=1, ge=0, le=3)
    longest_edge: int = Field(default=3072, ge=64, le=4096)
    max_planner_turns: int = Field(default=12, ge=1)
    max_view_requests: int = Field(default=6, ge=0)
    # Leave detector_weights empty to have Astra/Sol find every component on its own.
    detector_weights: Path | None = None
    detector_confidence: float = Field(default=0.25, gt=0, lt=1)
    detector_device: str = "cpu"
    formats: tuple[Literal["coco", "yolo"], ...] = ("coco", "yolo")

    @property
    def run_folder(self) -> Path:
        return self.output_dir / self.run_id

    def image_folder(self, image_id: str) -> Path:
        return self.run_folder / "images" / image_id


class BoxProposal(BaseModel):
    model_config = STRICT_RECORD
    class_id: int
    bbox_xyxy: Box
    review_flags: list[str]


# Tool arguments have no defaults: OpenAI strict function schemas require every field.
class GetView(BaseModel):
    """Inspect a prepared view, or a region of it, at higher effective resolution."""

    model_config = STRICT_RECORD
    parent_view_id: Identifier
    region_xyxy: Box | None
    reason: str


class SubmitAnnotations(BaseModel):
    """Submit the final, complete list of boxes for the whole image, in overview pixels."""

    model_config = STRICT_RECORD
    annotations: list[BoxProposal]
    findings: list[str]


class AgentState(TypedDict, total=False):
    """Compact checkpointed state: identifiers and counters, never image data."""

    run_id: str
    ontology_digest: str
    image_ids: list[str]
    index: int
    image_id: str
    message_count: int
    counts: dict[str, int]
    view_ids: list[str]
    pending_call: dict[str, Any] | None
    next_step: str
    finish_status: str
    finish_reason: str
    results: dict[str, str]
    export_paths: dict[str, str]
    status: str
