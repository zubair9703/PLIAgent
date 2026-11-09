"""What Astra receives must keep the established payload fields and image order."""

import json

import pytest
from conftest import ScriptedClient, submit_reply, text_reply, tool_reply
from PIL import Image

from powerline_agent.api import run_annotation
from powerline_agent.images import image_record
from powerline_agent.schemas import AnnotationError

CROP_REQUEST = {"parent_view_id": "overview", "region_xyxy": [10, 10, 110, 60], "reason": "Detail"}
SHARED_FIELDS = {
    "task",
    "image_id",
    "coordinate_frame",
    "submitted_dimensions",
    "original_dimensions",
    "transform",
    "ontology",
    "attachment_roles",
}


def write_dataset(root):
    """Create a labeled COCO folder using a different image from the target."""
    folder = root / "SITE" / "train"
    folder.mkdir(parents=True)
    Image.effect_noise((640, 480), 90).convert("RGB").save(folder / "reference.png")
    (folder / "_annotations.coco.json").write_text(
        json.dumps(
            {
                "categories": [{"id": 1, "name": "Insulator - Perfect"}],
                "images": [{"id": 0, "file_name": "reference.png", "width": 640, "height": 480}],
                "annotations": [
                    {"id": 5, "image_id": 0, "category_id": 1, "bbox": [50, 50, 90, 90]}
                ],
            }
        )
    )
    return root


async def test_first_message_has_target_then_references(settings, tmp_path):
    dataset = write_dataset(tmp_path / "dataset")
    reference_file = dataset / "SITE" / "train" / "reference.png"
    reference_id = image_record(reference_file)["sha256"][:16] + "-5"
    picks = tmp_path / "picks.json"
    picks.write_text(json.dumps({"examples": [{"reference_id": reference_id, "variant": "test"}]}))
    settings = settings.model_copy(
        update={"knowledge_dir": dataset, "knowledge_examples_path": picks}
    )
    client = ScriptedClient([submit_reply("call_1")])
    await run_annotation(settings, client=client)

    system, user = client.requests[0]["input"]
    assert system["role"] == "system"
    payload = json.loads(user["content"][0]["text"])
    images = [block for block in user["content"] if block["type"] == "input_image"]
    assert SHARED_FIELDS <= set(payload)
    assert payload["task"] == "annotate"
    assert payload["attachment_roles"] == ["target", "reference_examples"]
    assert len(images) == 2
    assert payload["knowledge"]["examples"][0]["slot"] == "R1"
    assert payload["remaining_budget"] == {"planner_turns": 12, "view_requests": 6}


async def test_request_is_configured_for_the_tools_only(settings):
    client = ScriptedClient([submit_reply("call_1")])
    await run_annotation(settings, client=client)
    request = client.requests[0]
    assert request["model"] == "gpt-6-astra"
    assert request["reasoning"] == {"effort": "high"}
    assert request["service_tier"] == "fast"
    assert request["store"] is True
    assert request["parallel_tool_calls"] is False
    assert [tool["name"] for tool in request["tools"]] == ["get_view", "submit_annotations"]


async def test_requested_crop_is_attached_after_its_tool_result(settings):
    client = ScriptedClient([tool_reply("get_view", CROP_REQUEST, "call_1"), text_reply()])
    await run_annotation(settings, client=client)
    second_request = client.requests[1]["input"]
    assert second_request[-2]["type"] == "function_call_output"
    assert second_request[-2]["call_id"] == "call_1"
    last = second_request[-1]
    assert json.loads(last["content"][0]["text"])["task"] == "inspect_view"
    image = [block for block in last["content"] if block["type"] == "input_image"][0]
    assert image["image_url"].startswith("data:image/png;base64,")
    assert image["detail"] == "original"


async def test_each_turn_sends_only_what_is_new(settings):
    first_reply = tool_reply("get_view", CROP_REQUEST, "call_1")
    client = ScriptedClient([first_reply, text_reply()])
    await run_annotation(settings, client=client)
    first, second = client.requests
    assert "previous_response_id" not in first
    assert [item["role"] for item in first["input"]] == ["system", "user"]
    assert second["previous_response_id"] == first_reply.id
    assert [item.get("type", item.get("role")) for item in second["input"]] == [
        "function_call_output",
        "user",
    ]
    assert "ontology" not in json.loads(second["input"][1]["content"][0]["text"])


async def test_saved_messages_have_no_image_bytes_or_machine_paths(settings, target_id, tmp_path):
    client = ScriptedClient(
        [tool_reply("get_view", CROP_REQUEST, "call_1"), submit_reply("call_2")]
    )
    await run_annotation(settings, client=client)
    messages_dir = settings.output_dir / settings.run_id / "images" / target_id / "messages"
    saved = "".join(path.read_text() for path in sorted(messages_dir.glob("*.json")))
    assert "data:image" not in saved
    assert str(tmp_path) not in saved


async def test_run_from_before_this_version_cannot_be_resumed(settings):
    run_dir = settings.output_dir / settings.run_id
    run_dir.mkdir(parents=True)
    resolved = settings.model_copy(
        update={
            "inputs": [path.resolve() for path in settings.inputs],
            "ontology_path": settings.ontology_path.resolve(),
            "output_dir": settings.output_dir.resolve(),
            "state_dir": settings.state_dir.resolve(),
        }
    )
    old_settings = resolved.model_dump(mode="json")
    old_settings["runtime_version"] = 2
    (run_dir / "settings.json").write_text(json.dumps(old_settings))
    client = ScriptedClient([])
    with pytest.raises(AnnotationError):
        await run_annotation(settings, client=client)
    assert client.requests == []
