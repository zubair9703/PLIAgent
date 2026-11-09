"""Behaviour of the bounded ReAct loop, driven by scripted model replies."""

import asyncio
import json
import shutil

import httpx
import pytest
from conftest import (
    FakeDetector,
    ScriptedClient,
    read_messages,
    read_record,
    submit_reply,
    text_reply,
    tool_reply,
)
from openai import APIConnectionError

import powerline_agent.steps as steps_module
from powerline_agent.api import run_annotation
from powerline_agent.schemas import AnnotationError

CROP_REQUEST = {"parent_view_id": "overview", "region_xyxy": [0, 0, 320, 240], "reason": "Detail"}
OTHER_CROP = {"parent_view_id": "overview", "region_xyxy": [320, 240, 640, 480], "reason": "Detail"}


async def test_inspect_then_submit_finishes_the_image(settings, target_id):
    client = ScriptedClient(
        [tool_reply("get_view", CROP_REQUEST, "call_1"), submit_reply("call_2")]
    )
    result = await run_annotation(settings, client=client)

    assert result["status"] == "complete"
    assert result["results"] == {target_id: "annotated"}
    assert len(client.requests) == 2
    record = read_record(settings, target_id)
    assert record["finish_reason"] == "annotations_submitted"
    assert record["annotations"][0]["bbox_xyxy"] == [100, 100, 200, 300]

    messages = read_messages(settings, target_id)
    roles = [message["role"] for message in messages]
    assert roles == ["system", "user", "assistant", "tool", "user", "assistant", "tool"]
    assert messages[3]["call_id"] == "call_1"


async def test_boxes_are_mapped_from_overview_to_original_pixels(settings, target_id):
    settings = settings.model_copy(update={"longest_edge": 320})
    boxes = [{"class_id": 6, "bbox_xyxy": [50, 50, 100, 150], "review_flags": []}]
    await run_annotation(settings, client=ScriptedClient([submit_reply("call_1", boxes)]))
    assert read_record(settings, target_id)["annotations"][0]["bbox_xyxy"] == [100, 100, 200, 300]


async def test_review_flags_are_kept_with_the_box(settings, target_id):
    boxes = [{"class_id": 3, "bbox_xyxy": [5, 5, 15, 15], "review_flags": ["blurred"]}]
    await run_annotation(settings, client=ScriptedClient([submit_reply("call_1", boxes)]))
    assert read_record(settings, target_id)["annotations"][0]["review_flags"] == ["blurred"]


async def test_overlapping_boxes_are_preserved(settings, target_id):
    box = {"class_id": 7, "bbox_xyxy": [50, 50, 300, 300], "review_flags": []}
    await run_annotation(settings, client=ScriptedClient([submit_reply("call_1", [box, box])]))
    assert len(read_record(settings, target_id)["annotations"]) == 2


async def test_invalid_box_returns_an_error_and_astra_can_try_again(settings, target_id):
    outside = [{"class_id": 6, "bbox_xyxy": [0, 0, 700, 100], "review_flags": []}]
    client = ScriptedClient([submit_reply("call_1", outside), submit_reply("call_2")])
    result = await run_annotation(settings, client=client)
    tool_outputs = [m["output"] for m in read_messages(settings, target_id) if m["role"] == "tool"]
    assert tool_outputs[0]["code"] == "invalid_box"
    assert result["results"] == {target_id: "annotated"}


async def test_unknown_tool_executes_nothing(settings, target_id):
    client = ScriptedClient([tool_reply("delete_files", {"path": "/"}, "call_1"), text_reply()])
    await run_annotation(settings, client=client)
    assert read_messages(settings, target_id)[3]["output"]["code"] == "unknown_tool"


async def test_malformed_arguments_return_a_safe_error(settings, target_id):
    client = ScriptedClient([tool_reply("get_view", {"unexpected": 1}, "call_1"), text_reply()])
    await run_annotation(settings, client=client)
    assert read_messages(settings, target_id)[3]["output"] == {
        "status": "error",
        "code": "invalid_arguments",
    }


async def test_model_supplied_ids_cannot_form_a_path(settings, target_id):
    escape = {"parent_view_id": "../../manifest", "region_xyxy": None, "reason": "Escape"}
    client = ScriptedClient([tool_reply("get_view", escape, "call_1"), text_reply()])
    await run_annotation(settings, client=client)
    assert read_messages(settings, target_id)[3]["output"]["code"] == "invalid_arguments"


async def test_last_turn_forces_astra_to_submit(settings, target_id):
    settings = settings.model_copy(update={"max_planner_turns": 2})
    client = ScriptedClient(
        [tool_reply("get_view", CROP_REQUEST, "call_1"), submit_reply("call_2")]
    )
    result = await run_annotation(settings, client=client)
    assert "tool_choice" not in client.requests[0]
    assert client.requests[1]["tool_choice"] == {"type": "function", "name": "submit_annotations"}
    assert result["results"] == {target_id: "annotated"}


async def test_running_out_of_turns_without_boxes_stops_paid_work(settings, target_id):
    settings = settings.model_copy(update={"max_planner_turns": 2})
    client = ScriptedClient(
        [
            tool_reply("get_view", CROP_REQUEST, "call_1"),
            tool_reply("get_view", CROP_REQUEST, "call_2"),
            text_reply("must not be requested"),
        ]
    )
    result = await run_annotation(settings, client=client)
    assert len(client.requests) == 2
    assert result["results"] == {target_id: "no_annotations"}
    assert read_record(settings, target_id)["finish_reason"] == "budget_exhausted"


async def test_repeated_view_is_cached_and_costs_no_view_budget(settings, target_id):
    settings = settings.model_copy(update={"max_view_requests": 1})
    client = ScriptedClient(
        [
            tool_reply("get_view", CROP_REQUEST, "call_1"),
            tool_reply("get_view", CROP_REQUEST, "call_2"),
            submit_reply("call_3"),
        ]
    )
    await run_annotation(settings, client=client)
    outputs = [m["output"] for m in read_messages(settings, target_id) if m["role"] == "tool"]
    assert [output["status"] for output in outputs] == ["ok", "ok", "ok"]
    assert outputs[0]["view_id"] == outputs[1]["view_id"]


async def test_running_out_of_views_still_lets_astra_submit(settings, target_id):
    settings = settings.model_copy(update={"max_view_requests": 1})
    client = ScriptedClient(
        [
            tool_reply("get_view", CROP_REQUEST, "call_1"),
            tool_reply("get_view", OTHER_CROP, "call_2"),
            submit_reply("call_3"),
        ]
    )
    result = await run_annotation(settings, client=client)
    outputs = [m["output"] for m in read_messages(settings, target_id) if m["role"] == "tool"]
    assert outputs[1]["code"] == "view_budget_exhausted"
    assert result["results"] == {target_id: "annotated"}


async def test_text_reply_without_a_submission_produces_no_annotations(settings, target_id):
    client = ScriptedClient([text_reply("These boxes all look correct.")])
    result = await run_annotation(settings, client=client)
    assert result["results"] == {target_id: "no_annotations"}
    assert read_record(settings, target_id)["annotations"] == []


async def test_no_request_is_made_without_hosted_permission(settings):
    client = ScriptedClient([])
    with pytest.raises(AnnotationError):
        await run_annotation(settings.model_copy(update={"allow_hosted": False}), client=client)
    assert client.requests == []


async def test_image_already_labeled_in_the_dataset_needs_no_api_call(
    settings, target_id, target_image
):
    root = target_image.parent.parent / "dataset" / "SITE"
    root.mkdir(parents=True)
    shutil.copy(target_image, root / "target.png")
    (root / "_annotations.coco.json").write_text(
        json.dumps(
            {
                "categories": [{"id": 1, "name": "Insulator - Perfect"}],
                "images": [{"id": 0, "file_name": "target.png", "width": 640, "height": 480}],
                "annotations": [{"id": 1, "image_id": 0, "category_id": 1, "bbox": [5, 5, 50, 90]}],
            }
        )
    )
    settings = settings.model_copy(update={"knowledge_dir": root.parent})
    client = ScriptedClient([])
    result = await run_annotation(settings, client=client)
    assert client.requests == []
    assert result["results"] == {target_id: "annotated"}
    annotation = read_record(settings, target_id)["annotations"][0]
    assert annotation["source"] == "exact_reuse"
    assert annotation["bbox_xyxy"] == [5, 5, 55, 95]


async def test_restart_after_saved_tool_result_does_not_repeat_it(settings, target_id, monkeypatch):
    """Fail after the tool saved its result but before the graph could advance."""
    real_writer = steps_module.get_stream_writer

    def failing_writer():
        def write(event):
            if event["event"] == "tool.completed":
                raise OSError("simulated crash")
            real_writer()(event)

        return write

    monkeypatch.setattr(steps_module, "get_stream_writer", failing_writer)
    executed = []
    real_submit = steps_module.submit_annotations

    def counting_submit(*args, **kwargs):
        executed.append(kwargs["call_id"])
        return real_submit(*args, **kwargs)

    monkeypatch.setattr(steps_module, "submit_annotations", counting_submit)
    first = ScriptedClient([submit_reply("call_1")])
    with pytest.raises(OSError):
        await run_annotation(settings, client=first)
    assert executed == ["call_1"]

    monkeypatch.setattr(steps_module, "get_stream_writer", real_writer)
    second = ScriptedClient([])
    result = await run_annotation(settings, client=second)

    assert executed == ["call_1"]
    assert second.requests == []
    assert result["results"] == {target_id: "annotated"}
    tool_calls = [m["call_id"] for m in read_messages(settings, target_id) if m["role"] == "tool"]
    assert tool_calls == ["call_1"]


async def test_saved_model_response_is_reused_after_restart(settings, target_id, monkeypatch):
    """A response saved before the checkpoint advanced must not be requested again."""
    real_writer = steps_module.get_stream_writer

    def failing_writer():
        def write(event):
            if event["event"] == "agent.turn":
                raise OSError("simulated crash")
            real_writer()(event)

        return write

    monkeypatch.setattr(steps_module, "get_stream_writer", failing_writer)
    first = ScriptedClient([submit_reply("call_1")])
    with pytest.raises(OSError):
        await run_annotation(settings, client=first)

    monkeypatch.setattr(steps_module, "get_stream_writer", real_writer)
    second = ScriptedClient([])
    result = await run_annotation(settings, client=second)
    assert second.requests == []
    assert result["results"] == {target_id: "annotated"}


async def test_transport_failure_retries_once_then_stops_resumably(settings, target_id):
    request = httpx.Request("POST", "https://example.invalid")
    outage = APIConnectionError(request=request)
    client = ScriptedClient([outage, outage])
    with pytest.raises(APIConnectionError):
        await run_annotation(settings, client=client)
    assert len(client.requests) == 2

    result = await run_annotation(settings, client=ScriptedClient([submit_reply("call_1")]))
    assert result["results"] == {target_id: "annotated"}


async def test_changed_settings_are_rejected_for_the_same_run(settings):
    await run_annotation(settings, client=ScriptedClient([submit_reply("call_1")]))
    with pytest.raises(AnnotationError):
        await run_annotation(settings.model_copy(update={"max_view_requests": 1}), client=None)


async def test_rerunning_a_complete_run_changes_nothing(settings):
    first = await run_annotation(settings, client=ScriptedClient([submit_reply("call_1")]))
    unused = ScriptedClient([])
    assert await run_annotation(settings, client=unused) == first
    assert unused.requests == []


async def test_sqlite_holds_no_image_data(settings):
    client = ScriptedClient(
        [tool_reply("get_view", CROP_REQUEST, "call_1"), submit_reply("call_2")]
    )
    await run_annotation(settings, client=client)
    database = (settings.state_dir / "checkpoints.sqlite").read_bytes()
    assert b"data:image" not in database
    assert b"base64" not in database


async def test_unreadable_image_fails_without_inference(settings, tmp_path):
    bad = tmp_path / "targets" / "corrupt.png"
    bad.write_bytes(b"not an image")
    settings = settings.model_copy(update={"inputs": [bad]})
    client = ScriptedClient([])
    result = await run_annotation(settings, client=client)
    assert client.requests == []
    assert list(result["results"].values()) == ["failed"]


async def test_cancellation_preserves_progress_and_allows_resume(settings, target_id):
    started = asyncio.Event()

    class HangingClient(ScriptedClient):
        async def create(self, **request):
            started.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(run_annotation(settings, client=HangingClient([])))
    await asyncio.wait_for(started.wait(), timeout=10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    result = await run_annotation(settings, client=ScriptedClient([submit_reply("call_1")]))
    assert result["results"] == {target_id: "annotated"}


async def test_restart_does_not_run_the_detector_again(detector_settings, target_id, monkeypatch):
    """Fail after detections were saved but before the graph could advance."""
    real_writer = steps_module.get_stream_writer

    def failing_writer():
        def write(event):
            if event["event"] == "detector.finished":
                raise OSError("simulated crash")
            real_writer()(event)

        return write

    detector = FakeDetector([([100.0, 100.0, 200.0, 300.0], 6, 0.9)])
    monkeypatch.setattr(steps_module, "get_stream_writer", failing_writer)
    with pytest.raises(OSError):
        await run_annotation(detector_settings, client=ScriptedClient([]), detector=detector)
    assert detector.calls == 1

    monkeypatch.setattr(steps_module, "get_stream_writer", real_writer)
    client = ScriptedClient([submit_reply("call_1")])
    result = await run_annotation(detector_settings, client=client, detector=detector)

    assert detector.calls == 1
    assert result["results"] == {target_id: "annotated"}
