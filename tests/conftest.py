"""A scripted stand-in for the OpenAI client, so normal tests never use the network."""

import itertools
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from openai.types.responses import ResponseFunctionToolCall
from PIL import Image

from powerline_agent.images import image_record
from powerline_agent.schemas import RunSettings

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESPONSE_NUMBERS = itertools.count(1)
ONE_BOX = [{"class_id": 6, "bbox_xyxy": [100, 100, 200, 300], "review_flags": []}]


class ScriptedClient:
    """Returns prepared replies in order and records every request it receives."""

    def __init__(self, replies: list):
        self.replies = list(replies)
        self.requests: list[dict] = []
        self.responses = SimpleNamespace(create=self.create)

    async def create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class Column(list):
    """Stands in for a tensor column of detector results."""

    def tolist(self) -> list:
        return list(self)


class FakeDetector:
    """Returns prepared boxes the way an Ultralytics detection model does."""

    task = "detect"
    ckpt = {"train_args": {"imgsz": 1280}}

    def __init__(self, rows: list | None = None, names: dict | None = None, error=None):
        self.rows = rows or []
        ontology = json.loads((PROJECT_ROOT / "config" / "ontology.json").read_text())
        self.names = names or {item["id"]: item["name"] for item in ontology["classes"]}
        self.error = error
        self.calls = 0

    def predict(self, picture, **options):
        self.calls += 1
        if self.error:
            raise self.error
        boxes = SimpleNamespace(
            xyxy=Column(row[0] for row in self.rows),
            cls=Column(row[1] for row in self.rows),
            conf=Column(row[2] for row in self.rows),
        )
        return [SimpleNamespace(boxes=boxes)]


def model_reply(output: list, text: str = "", status: str = "completed") -> SimpleNamespace:
    return SimpleNamespace(
        id=f"resp_{next(RESPONSE_NUMBERS)}",
        model="gpt-6-astra",
        service_tier="fast",
        status=status,
        usage=None,
        output=output,
        output_text=text,
    )


def tool_reply(name: str, arguments: dict, call_id: str) -> SimpleNamespace:
    call = ResponseFunctionToolCall(
        type="function_call", call_id=call_id, name=name, arguments=json.dumps(arguments)
    )
    return model_reply([call])


def text_reply(text: str = "I have finished.") -> SimpleNamespace:
    return model_reply([], text)


def submit_reply(call_id: str, boxes: list | None = None) -> SimpleNamespace:
    arguments = {
        "annotations": ONE_BOX if boxes is None else boxes,
        "findings": ["One continuous visible insulator string."],
    }
    return tool_reply("submit_annotations", arguments, call_id)


def read_record(settings: RunSettings, image_id: str) -> dict:
    path = settings.output_dir / settings.run_id / "images" / image_id / "record.json"
    return json.loads(path.read_text())


def read_messages(settings: RunSettings, image_id: str) -> list[dict]:
    directory = settings.output_dir / settings.run_id / "images" / image_id / "messages"
    return [json.loads(path.read_text()) for path in sorted(directory.glob("*.json"))]


@pytest.fixture
def target_image(tmp_path: Path) -> Path:
    directory = tmp_path / "targets"
    directory.mkdir()
    path = directory / "target.png"
    Image.effect_noise((640, 480), 40).convert("RGB").save(path)
    return path


@pytest.fixture
def settings(tmp_path: Path, target_image: Path) -> RunSettings:
    return RunSettings(
        inputs=[target_image],
        run_id="test-run",
        allow_hosted=True,
        ontology_path=PROJECT_ROOT / "config" / "ontology.json",
        knowledge_dir=None,
        knowledge_focus_path=None,
        knowledge_examples_path=None,
        output_dir=tmp_path / "outputs",
        state_dir=tmp_path / "state",
    )


@pytest.fixture
def detector_settings(settings: RunSettings, tmp_path: Path) -> RunSettings:
    weights = tmp_path / "components.pt"
    weights.write_bytes(b"test weights")
    return settings.model_copy(update={"run_id": "detector-run", "detector_weights": weights})


@pytest.fixture
def custom_ontology(tmp_path: Path) -> Path:
    folder = tmp_path / "custom-config"
    folder.mkdir()
    path = folder / "ontology.json"
    path.write_text((PROJECT_ROOT / "config" / "ontology.json").read_text())
    return path


@pytest.fixture
def overlay_image(tmp_path: Path) -> Path:
    path = tmp_path / "overlay.png"
    Image.effect_noise((400, 300), 60).convert("RGB").save(path)
    return path


@pytest.fixture
def target_id(target_image: Path) -> str:
    return image_record(target_image)["image_id"]
