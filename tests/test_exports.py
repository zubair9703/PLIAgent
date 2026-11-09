"""Astra's submitted boxes are exported; images it never finished are not."""

import json
import shutil
from pathlib import Path

import pytest
from conftest import ScriptedClient, submit_reply, text_reply
from PIL import Image

from powerline_agent.api import add_new_class, run_annotation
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


async def test_new_class_box_is_exported_and_recorded(
    settings, target_id, custom_ontology, overlay_image
):
    add_new_class("Bird guard", "A spiked guard.", [overlay_image], ontology_path=custom_ontology)
    settings = settings.model_copy(update={"ontology_path": custom_ontology})
    boxes = [{"class_id": 10, "bbox_xyxy": [100, 100, 200, 300], "review_flags": []}]
    client = ScriptedClient([submit_reply("call_1", boxes)])
    result = await run_annotation(settings, client=client)

    coco = exported_coco(result)
    assert coco["annotations"][0]["category_id"] == 10
    assert {"id": 10, "name": "Bird guard"} in coco["categories"]
    label = Path(result["export_paths"]["yolo"]) / "labels" / f"{target_id}.txt"
    assert label.read_text().split()[0] == "10"
    manifest = json.loads(Path(result["export_paths"]["manifest"]).read_text())
    assert manifest["classes_searched"][target_id] == list(range(11))


async def test_photo_with_dataset_labels_was_not_searched_for_new_classes(
    settings, target_id, target_image, custom_ontology, overlay_image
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
    add_new_class("Bird guard", "A spiked guard.", [overlay_image], ontology_path=custom_ontology)
    settings = settings.model_copy(
        update={"ontology_path": custom_ontology, "knowledge_dir": root.parent}
    )
    client = ScriptedClient([])
    result = await run_annotation(settings, client=client)
    assert client.requests == []
    manifest = json.loads(Path(result["export_paths"]["manifest"]).read_text())
    assert manifest["classes_searched"][target_id] == list(range(10))
