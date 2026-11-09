import json

import pytest
from conftest import PROJECT_ROOT
from PIL import Image

from powerline_agent.api import add_new_class
from powerline_agent.images import (
    image_record,
    load_primary,
    prepare_view,
    to_original,
    validate_annotations,
)
from powerline_agent.schemas import AnnotationError, Ontology, check_box, read_ontology

ONTOLOGY = Ontology.model_validate_json((PROJECT_ROOT / "config/ontology.json").read_text())


def annotation(
    image_id: str, box: list[float], class_id: int = 6, annotation_id: str = "a"
) -> dict:
    return {
        "annotation_id": annotation_id,
        "image_id": image_id,
        "class_id": class_id,
        "bbox_xyxy": box,
    }


def test_mpo_uses_the_primary_frame(tmp_path):
    path = tmp_path / "pair.jpg"
    first, second = Image.new("RGB", (64, 48), "red"), Image.new("RGB", (64, 48), "blue")
    first.save(path, format="MPO", save_all=True, append_images=[second])
    assert image_record(path)["format"] == "MPO"
    red, green, blue = load_primary(path).getpixel((30, 30))
    assert red > 200 and blue < 60


def test_view_box_maps_back_to_original_pixels():
    transform = {
        "crop_xyxy": [1000, 500, 1800, 1100],
        "visible_width": 400,
        "visible_height": 300,
    }
    assert to_original([50, 40, 150, 140], transform) == [1100, 580, 1300, 780]


def test_prepared_view_is_capped_and_never_enlarged(tmp_path):
    source = tmp_path / "large.png"
    Image.new("RGB", (5184, 3888)).save(source)
    image = image_record(source)
    transform = prepare_view(image, tmp_path / "overview.png", 3072)
    assert (transform["visible_width"], transform["visible_height"]) == (3072, 2304)
    crop = prepare_view(image, tmp_path / "crop.png", 3072, [10, 10, 110, 60])
    assert (crop["visible_width"], crop["visible_height"]) == (100, 50)


def test_box_outside_view_is_rejected_not_clipped():
    transform = {"crop_xyxy": [0, 0, 100, 100], "visible_width": 100, "visible_height": 100}
    with pytest.raises(AnnotationError):
        to_original([50, 50, 101, 90], transform)


@pytest.mark.parametrize(
    "box", [[5, 5, 5, 9], [9, 5, 5, 9], [0, 0, float("inf"), 9], [1, 2, 3], [True, 0, 4, 4]]
)
def test_invalid_box_values_are_rejected(box):
    with pytest.raises(ValueError):
        check_box(box)


def test_annotation_outside_image_or_ontology_is_rejected(tmp_path, target_image):
    image = image_record(target_image)
    with pytest.raises(AnnotationError):
        validate_annotations([annotation(image["image_id"], [0, 0, 641, 10])], image, ONTOLOGY)
    with pytest.raises(AnnotationError):
        validate_annotations([annotation(image["image_id"], [0, 0, 9, 9], 99)], image, ONTOLOGY)


def test_overlapping_boxes_are_preserved(target_image):
    image = image_record(target_image)
    first = annotation(image["image_id"], [10, 10, 100, 100])
    second = annotation(image["image_id"], [10, 10, 100, 100], annotation_id="b")
    validate_annotations([first, second], image, ONTOLOGY)


def test_ten_existing_class_ids_and_mappings_are_unchanged():
    data = json.loads((PROJECT_ROOT / "config/ontology.json").read_text())
    assert [item["id"] for item in data["classes"]] == list(range(10))
    assert all(item["id"] == item["coco_id"] == item["yolo_id"] for item in data["classes"])


def test_hand_picked_examples_cover_every_class_with_valid_labels():
    from powerline_agent.references import load_labeled_examples

    config = json.loads((PROJECT_ROOT / "config/reference-examples.json").read_text())
    references = load_labeled_examples(PROJECT_ROOT / "dataset", ONTOLOGY)["references"]
    references_by_id = {reference["reference_id"]: reference for reference in references}
    class_ids_by_key = {component.key: component.id for component in ONTOLOGY.classes}

    for example in config["examples"]:
        reference = references_by_id[example["reference_id"]]
        assert reference["class_id"] == class_ids_by_key[example["class_key"]]
        assert example["variant"]
    assert {example["class_key"] for example in config["examples"]} == set(class_ids_by_key)


def test_every_class_has_appearance_notes():
    assert all(component.appearance_notes for component in ONTOLOGY.classes)


def test_conductor_tile_draws_every_conductor_but_other_classes_stay_single(tmp_path, target_image):
    from powerline_agent.references import build_reference_gallery

    image = image_record(target_image)

    def label(reference_id, class_id, box):
        return {
            "reference_id": reference_id,
            "class_id": class_id,
            "bbox_xyxy": box,
            "image": image,
            "source_group": "SITE",
        }

    upper_conductor = label("a", 1, [100, 100, 300, 120])
    lower_conductor = label("b", 1, [100, 130, 300, 150])
    horn = label("c", 0, [100, 100, 200, 200])
    other_horn = label("d", 0, [150, 150, 260, 260])
    far_conductor = label("e", 1, [100, 440, 300, 460])
    ring = label("f", 2, [300, 200, 400, 300])
    overlapping_ring = label("g", 2, [320, 220, 420, 320])
    references = [
        upper_conductor,
        lower_conductor,
        horn,
        other_horn,
        far_conductor,
        ring,
        overlapping_ring,
    ]

    slots = build_reference_gallery(
        [upper_conductor, horn, ring], references, ONTOLOGY, tmp_path / "gallery.png"
    )

    assert len(slots[0]["other_labeled_boxes"]) == 1
    assert "other_labeled_boxes" not in slots[1]
    assert len(slots[2]["other_labeled_boxes"]) == 1


def test_new_class_takes_the_next_ids_and_keeps_existing_ones(custom_ontology, overlay_image):
    before = json.loads(custom_ontology.read_text())["classes"]
    added = add_new_class(
        "Bird guard", "A spiked guard.", [overlay_image], ontology_path=custom_ontology
    )
    after = json.loads(custom_ontology.read_text())["classes"]

    assert after[:10] == before
    assert (added["id"], added["coco_id"], added["yolo_id"], added["key"]) == (
        10,
        10,
        10,
        "bird_guard",
    )
    assert (custom_ontology.parent / added["example_images"][0]).is_file()
    read_ontology(custom_ontology)
    assert sum('{"id"' in line for line in custom_ontology.read_text().splitlines()) == 11


def test_repeating_a_new_class_changes_nothing(custom_ontology, overlay_image):
    first = add_new_class(
        "Bird guard", "A spiked guard.", [overlay_image], ontology_path=custom_ontology
    )
    text = custom_ontology.read_text()
    second = add_new_class(
        "Bird guard", "A spiked guard.", [overlay_image], ontology_path=custom_ontology
    )
    assert second["id"] == first["id"]
    assert custom_ontology.read_text() == text


@pytest.mark.parametrize(
    "name, definition",
    [
        ("Bird guard", "Something else."),
        ("Insulator - Perfect", "A clash with an existing name."),
        ("cotter ping missing", "A clash with an existing alias."),
    ],
)
def test_conflicting_new_class_is_refused(custom_ontology, overlay_image, name, definition):
    add_new_class("Bird guard", "A spiked guard.", [overlay_image], ontology_path=custom_ontology)
    with pytest.raises(AnnotationError):
        add_new_class(name, definition, [overlay_image], ontology_path=custom_ontology)
