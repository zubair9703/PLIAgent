"""What Astra receives must keep the established payload fields and image order."""

import json
from pathlib import Path

import pytest
from conftest import FakeDetector, ScriptedClient, read_record, submit_reply, text_reply, tool_reply
from PIL import Image

from powerline_agent.api import add_new_class, run_annotation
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


ONE_DETECTION = ([100.0, 100.0, 200.0, 300.0], 6, 0.9)


def first_payload(client: ScriptedClient) -> tuple[dict, str]:
    system, user = client.requests[0]["input"]
    return json.loads(user["content"][0]["text"]), system["content"]


async def test_without_a_detector_only_the_usual_inputs_are_sent(settings):
    client = ScriptedClient([submit_reply("call_1")])
    await run_annotation(settings, client=client)
    payload, policy = first_payload(client)
    assert "detector" not in payload and "new_classes" not in payload
    assert payload["attachment_roles"] == ["target"]
    assert "detector_overlay" not in policy and "new_class_example" not in policy


async def test_detector_adds_only_its_own_inputs(settings, detector_settings, tmp_path):
    dataset = write_dataset(tmp_path / "dataset")
    reference_id = image_record(dataset / "SITE" / "train" / "reference.png")["sha256"][:16] + "-5"
    picks = tmp_path / "picks.json"
    picks.write_text(json.dumps({"examples": [{"reference_id": reference_id, "variant": "test"}]}))
    gallery = {"knowledge_dir": dataset, "knowledge_examples_path": picks}

    plain = ScriptedClient([submit_reply("call_1")])
    await run_annotation(settings.model_copy(update=gallery), client=plain)
    with_detector = ScriptedClient([submit_reply("call_1")])
    await run_annotation(
        detector_settings.model_copy(update=gallery),
        client=with_detector,
        detector=FakeDetector([ONE_DETECTION]),
    )

    plain_payload, _ = first_payload(plain)
    payload, policy = first_payload(with_detector)
    assert payload["attachment_roles"] == ["target", "detector_overlay", "reference_examples"]
    images = [
        b for b in with_detector.requests[0]["input"][1]["content"] if b["type"] == "input_image"
    ]
    assert len(images) == 3
    assert "detector_overlay" in policy

    detector_input = payload.pop("detector")
    assert detector_input["model"] == "components.pt"
    assert detector_input["not_covered_class_ids"] == []
    payload["attachment_roles"].remove("detector_overlay")
    for changed_field in ("run_id",):
        payload.pop(changed_field), plain_payload.pop(changed_field)
    assert payload == plain_payload


async def test_detector_boxes_are_given_in_overview_pixels(detector_settings, target_id):
    settings = detector_settings.model_copy(update={"longest_edge": 320})
    client = ScriptedClient([submit_reply("call_1", boxes=[])])
    await run_annotation(settings, client=client, detector=FakeDetector([ONE_DETECTION]))
    proposal = first_payload(client)[0]["detector"]["detections"][0]
    assert proposal["bbox_xyxy"] == [50.0, 50.0, 100.0, 150.0]
    assert (proposal["number"], proposal["class_id"], proposal["score"]) == (1, 6, 0.9)
    assert read_record(settings, target_id)["detector"] == {"status": "used", "detections": 1}
    saved = settings.output_dir / settings.run_id / "images" / target_id / "detections.json"
    assert json.loads(saved.read_text())["detections"][0]["bbox_xyxy"] == [
        100.0,
        100.0,
        200.0,
        300.0,
    ]


async def test_detector_classes_are_matched_by_name_and_alias(detector_settings):
    names = {3: "Cotter ping missing", 7: "Bird nest"}
    rows = [([10.0, 10.0, 40.0, 40.0], 3, 0.8), ([50.0, 50.0, 90.0, 90.0], 7, 0.8)]
    client = ScriptedClient([submit_reply("call_1")])
    await run_annotation(detector_settings, client=client, detector=FakeDetector(rows, names=names))
    detector_input = first_payload(client)[0]["detector"]
    assert [item["class_id"] for item in detector_input["detections"]] == [4]
    assert 4 not in detector_input["not_covered_class_ids"]
    assert 6 in detector_input["not_covered_class_ids"]


async def test_no_detections_still_goes_to_the_model(detector_settings):
    client = ScriptedClient([submit_reply("call_1")])
    await run_annotation(detector_settings, client=client, detector=FakeDetector([]))
    assert first_payload(client)[0]["detector"]["detections"] == []


async def test_detector_failure_continues_with_the_model_alone(detector_settings, target_id):
    client = ScriptedClient([submit_reply("call_1")])
    result = await run_annotation(
        detector_settings, client=client, detector=FakeDetector(error=RuntimeError("boom"))
    )
    assert result["results"] == {target_id: "annotated"}
    assert "detector" not in first_payload(client)[0]
    assert read_record(detector_settings, target_id)["detector"] == {
        "status": "failed",
        "reason": "RuntimeError",
    }


async def test_missing_weights_file_continues_with_the_model_alone(detector_settings, target_id):
    settings = detector_settings.model_copy(update={"detector_weights": Path("missing.pt")})
    client = ScriptedClient([submit_reply("call_1")])
    result = await run_annotation(settings, client=client)
    assert result["results"] == {target_id: "annotated"}
    assert read_record(settings, target_id)["detector"]["status"] == "failed"


async def test_new_class_example_is_attached_and_not_covered_by_the_detector(
    detector_settings, custom_ontology, overlay_image
):
    add_new_class(
        "Bird guard",
        "A spiked guard on a crossarm.",
        [overlay_image],
        ontology_path=custom_ontology,
    )
    settings = detector_settings.model_copy(update={"ontology_path": custom_ontology})
    client = ScriptedClient([submit_reply("call_1")])
    await run_annotation(settings, client=client, detector=FakeDetector([ONE_DETECTION]))

    payload, policy = first_payload(client)
    assert payload["attachment_roles"] == ["target", "detector_overlay", "new_class_example"]
    assert payload["new_classes"][0]["class_id"] == 10
    assert payload["new_classes"][0]["name"] == "Bird guard"
    assert payload["detector"]["not_covered_class_ids"] == [10]
    assert "new_class_example" in policy


async def test_invalid_detector_boxes_are_not_sent_to_the_model(detector_settings):
    rows = [
        ([float("nan"), 10.0, 40.0, 40.0], 6, 0.8),
        ([40.0, 10.0, 10.0, 40.0], 6, 0.8),
        ([10.0, 10.0, 9000.0, 40.0], 6, 0.8),
        ([10.0, 10.0, 40.0, 40.0], 6, 0.8),
    ]
    client = ScriptedClient([submit_reply("call_1")])
    await run_annotation(detector_settings, client=client, detector=FakeDetector(rows))
    assert len(first_payload(client)[0]["detector"]["detections"]) == 1
