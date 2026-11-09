"""Astra's submitted boxes are exported; images it never finished are not."""

import json
from pathlib import Path

import pytest
from conftest import ScriptedClient, submit_reply, text_reply
from PIL import Image

from powerline_agent.api import run_annotation
from powerline_agent.exports import publish_exports
from powerline_agent.images import image_record
from powerline_agent.schemas import read_ontology


def exported_coco(result: dict) -> dict:
    return json.loads(Path(result["export_paths"]["coco"]).read_text())


async def test_submitted_boxes_are_exported_with_exact_geometry(settings, target_id):
    result = await run_annotation(settings, client=ScriptedClient([submit_reply("call_1")]))
    coco = exported_coco(result)
    assert coco["annotations"][0]["bbox"] == [100, 100, 100, 200]
    assert coco["annotations"][0]["category_id"] == 6
    assert coco["categories"][6]["name"] == "Insulator - Perfect"

    label = Path(result["export_paths"]["yolo"]) / "labels" / f"{target_id}.txt"
    class_index, x_center, y_center, width, height = label.read_text().split()
    assert class_index == "6"
    assert float(x_center) == pytest.approx(150 / 640)
    assert float(y_center) == pytest.approx(200 / 480)
    assert float(width) == pytest.approx(100 / 640)
    assert float(height) == pytest.approx(200 / 480)

    exported = Path(result["export_paths"]["images"]) / f"{target_id}.png"
    with Image.open(exported) as image:
        assert image.size == (640, 480)
    assert image_record(exported)["width"] == 640


async def test_explicit_empty_submission_is_exported_as_a_negative(settings, target_id):
    client = ScriptedClient([submit_reply("call_1", boxes=[])])
    result = await run_annotation(settings, client=client)
    assert len(exported_coco(result)["images"]) == 1
    label = Path(result["export_paths"]["yolo"]) / "labels" / f"{target_id}.txt"
    assert label.read_text() == ""


async def test_image_without_a_submission_is_not_a_negative_example(settings, target_id):
    result = await run_annotation(settings, client=ScriptedClient([text_reply()]))
    assert exported_coco(result)["images"] == []
    manifest = json.loads(Path(result["export_paths"]["manifest"]).read_text())
    assert manifest["annotated_image_ids"] == []
    assert manifest["excluded"] == {target_id: "no_annotations"}


async def test_export_is_repeatable(settings):
    result = await run_annotation(settings, client=ScriptedClient([submit_reply("call_1")]))
    run_dir = settings.output_dir / settings.run_id
    ontology = read_ontology(run_dir / "ontology.json")
    records = [json.loads(path.read_text()) for path in run_dir.glob("images/*/record.json")]
    repeated = publish_exports(records, ontology, run_dir, ("coco", "yolo"))
    assert repeated == result["export_paths"]
