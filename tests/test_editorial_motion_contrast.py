from types import SimpleNamespace

import pytest

from PIL import Image
from pydantic import TypeAdapter

from autonomous_studio.domain.models import Presentation, Shot, ShotLook, VoiceSegment
from autonomous_studio.rendering.contrast import local_backing
from autonomous_studio.rendering.editorial import (
    _camera_artwork,
    _display_copy_key,
    metric_card_value,
    scene,
)
from autonomous_studio.rendering.renderer import _render_gallery_still
from autonomous_studio.rendering.short_captions import BOTTOM, TOP, estimated_caption_cards


def _project(shot):
    style = SimpleNamespace(background="#101923", foreground="#f0efe8", accent="#eab878")
    brief = SimpleNamespace(width=540, height=960, duration=shot.duration, visual_style=style)
    look = ShotLook(shot_id=shot.id, eyebrow="Method", headline="Reconstructing motion")
    spec = SimpleNamespace(brief=brief, shots=[shot], presentation=Presentation(shots=[look]),
                           closed_captions=False)
    return SimpleNamespace(spec=spec, prepared_voices=[])


def _study():
    return TypeAdapter(Shot).validate_python({
        "kind": "study_design", "id": "method", "start": 0, "duration": 9,
        "motion": "draw", "title": "Reconstructing motion",
        "steps": ["galaxy flows were reconstructed", "distances and velocities supplied data"],
    })


def test_thumbnail_omits_narration_captions_but_keeps_the_designed_frame():
    shot = _study()
    shot.voice_segments = [VoiceSegment(
        shot_id=shot.id, spoken_text="These labels explain the study.", estimated_duration=8.5,
    )]
    project = _project(shot)
    project.spec.closed_captions = True
    thumbnail = _render_gallery_still(project, shot, None)
    video_frame = scene(project, shot, 0.85, captions=estimated_caption_cards(project, shot))
    assert project.spec.closed_captions
    assert thumbnail.crop((0, 0, 540, TOP)).tobytes() == (
        video_frame.crop((0, 0, 540, TOP)).tobytes()
    )
    assert thumbnail.crop((0, TOP, 540, BOTTOM + 1)).tobytes() != (
        video_frame.crop((0, TOP, 540, BOTTOM + 1)).tobytes()
    )
    project.spec.closed_captions = False
    assert scene(project, shot, 0.85, captions=()).tobytes() == (
        _render_gallery_still(project, shot, None).tobytes()
    )


@pytest.mark.parametrize("kind,content", [
    ("hero_image", {}),
    ("study_design", {"steps": ["First observation", "A second clue", "The result"]}),
    ("qualitative_comparison", {"alternatives": ["A proposed explanation", "Measured evidence"]}),
    ("timeline", {"labels": ["The first observation", "A new measurement", "A later discovery"]}),
])
def test_caption_band_is_clear_of_scene_text(kind, content):
    shot = TypeAdapter(Shot).validate_python({
        "kind": kind, "id": "safe-band", "start": 0, "duration": 9,
        "title": "Following the evidence", "subtitle": "A clue worth exploring", **content,
    })
    project = _project(shot)
    project.spec.closed_captions = True
    records = []
    scene(project, shot, 0.85, captions=(), records=records)
    assert records
    assert all(item["box"][3] <= TOP or item["box"][1] > BOTTOM for item in records)


def test_qualitative_comparison_sizes_all_cards_from_the_longest_label():
    shot = TypeAdapter(Shot).validate_python({
        "kind": "qualitative_comparison",
        "id": "islands",
        "start": 0,
        "duration": 7,
        "title": "Calendar time and geology",
        "alternatives": [
            "Calendar dates: separated",
            "Continental crust: not divided by the line",
        ],
        "motion": "reveal",
    })
    project = _project(shot)
    records = []
    final_frame = scene(project, shot, 0.85, records=records)
    labels = [item for item in records if item["text"] in shot.alternatives]
    assert [item["text"] for item in labels] == shot.alternatives
    assert [item["lines"] for item in labels] == [1, 2]
    assert {item["font_size"] for item in labels} == {31}
    first, second = [item["box"] for item in labels]
    assert (first[0], first[2], first[3] - first[1]) == (
        second[0], second[2], second[3] - second[1]
    )
    assert second[1] > first[3]
    assert all(item["contrast_estimate"] >= 4.5 for item in labels)

    # At this point only the first card has finished entering.
    early = scene(project, shot, 0.2)
    for box, visible in ((first, True), (second, False)):
        point = (42, (box[1] + box[3]) // 2)
        assert final_frame.getpixel(point) == (234, 184, 120)
        assert (early.getpixel(point) == final_frame.getpixel(point)) is visible


@pytest.mark.parametrize(("left", "right"), [
    ("Water loss + sugar conversion.", "  WATER LOSS and  sugar conversion  "),
    ("Curie’s result.", "Curie's result"),
])
def test_display_copy_matches_cosmetic_variants(left, right):
    assert _display_copy_key(left) == _display_copy_key(right)


@pytest.mark.parametrize(("left", "right"), [
    ("−16 °C", "16 °C"),
    ("+ 16 °C", "16 °C"),
    ("< 30%", "30%"),
    ("A + B", "A and B"),
    ("80% of original water", "80% of final mass"),
    ("Lab result", "Lab result only"),
    ("Does it freeze?", "Does it freeze"),
])
def test_display_copy_keeps_signs_units_and_qualifications(left, right):
    assert _display_copy_key(left) != _display_copy_key(right)


def test_study_copy_dedup_preserves_spoken_caption_and_timed_reveal():
    shot = _study()
    shot.entrance_cues = ["galaxy flows", "distances and velocities"]
    shot.voice_segments = [VoiceSegment(
        shot_id=shot.id,
        spoken_text="First, galaxy flows were reconstructed using distances and velocities.",
        offset=0.2,
        estimated_duration=7.0,
    )]
    project = _project(shot)
    project.spec.closed_captions = True
    look = project.spec.presentation.shots[0]
    look.eyebrow = "Galaxy flows were reconstructed."
    look.annotation = "Laboratory result"
    early, late = [], []
    before_cue = scene(project, shot, 0.06, records=early)
    after_cue = scene(project, shot, 0.60, records=late)
    for records in (early, late):
        texts = [record["text"] for record in records]
        assert shot.voice_segments[0].spoken_text in texts
        assert "Galaxy flows were reconstructed." not in texts
        assert "Laboratory result" in texts
    # Preflight records the layout even at zero opacity. Check actual pixels for timing.
    label_region = (74, 409, 498, 465)
    assert before_cue.crop(label_region).getcolors() == [(424 * 56, (16, 25, 35))]
    assert len(after_cue.crop(label_region).getcolors()) > 1
    assert [r["text"] for r in late].count(shot.steps[0]) == 1


def test_local_contrast_only_adds_backing_when_needed():
    dark = Image.new("RGB", (540, 960), (22, 27, 32))
    pale = Image.new("RGB", (540, 960), (225, 225, 220))
    rect = (42, 210, 498, 330)
    assert local_backing(dark, rect, "#f0efe8")[0] == 0
    alpha, ratio, _ = local_backing(pale, rect, "#f0efe8")
    assert alpha > 0 and ratio >= 4.5


def test_study_design_preserves_bullets_order_and_needs_no_dark_artwork_cards(tmp_path):
    path = tmp_path / "dark.png"
    Image.new("RGB", (540, 960), (22, 27, 32)).save(path)
    shot = _study()
    project = _project(shot)
    early = scene(project, shot, 0.2, path)
    late_records = []
    late = scene(project, shot, 0.85, path, records=late_records)
    assert early.getpixel((48, 424)) != early.getpixel((48, 554))
    assert late.getpixel((48, 554)) != early.getpixel((48, 554))
    steps = [item for item in late_records if item["text"] in shot.steps]
    assert [item["text"] for item in steps] == shot.steps
    assert all(item["backing_alpha"] == 0 for item in steps)
    assert all(item["contrast_estimate"] >= 4.5 for item in steps)


def test_bright_artwork_gets_dark_title_without_outline_or_exposure_change(tmp_path):
    path = tmp_path / "bright.png"
    Image.new("RGB", (540, 960), (240, 230, 216)).save(path)
    shot = _study()
    records = []
    scene(_project(shot), shot, 0.85, path, records=records)
    heading = next(item for item in records if item["text"] == "RECONSTRUCTING MOTION")
    assert heading["backing_alpha"] == 0
    assert heading["outline_alpha"] == 0
    assert heading["text_color"] == "#101923"
    assert heading["contrast_estimate"] >= 4.5


def test_camera_motion_changes_crop_but_not_source_image():
    source = Image.linear_gradient("L").convert("RGB").resize((540, 960))
    original = source.tobytes()
    start = _camera_artwork(source, (540, 960), "parallax", 0.0)
    end = _camera_artwork(source, (540, 960), "parallax", 1.0)
    assert start.tobytes() != end.tobytes()
    assert source.tobytes() == original


@pytest.mark.parametrize("colour", [(240, 230, 216), (22, 27, 32)])
def test_image_scene_preserves_uncovered_pixels_and_local_contrast(tmp_path, colour):
    path = tmp_path / "art.png"
    Image.new("RGB", (540, 960), colour).save(path)
    shot = _study()
    records = []
    result = scene(_project(shot), shot, 0.85, path, records=records)
    # Top and bottom corners used to be darkened even when no text occupies them.
    for point in [(5, 5), (5, 950), (535, 480)]:
        assert result.getpixel(point) == colour
    assert records
    assert all(item["contrast_estimate"] >= 4.5 for item in records)
    steps = [item for item in records if item["text"] in shot.steps]
    assert len(steps) == len(shot.steps)
    if colour[0] > 200:
        assert all(item["backing_alpha"] > 0 for item in steps)
    else:
        assert all(item["backing_alpha"] == 0 for item in steps)


def test_metric_card_does_not_repeat_its_category():
    assert metric_card_value("large galaxies", "≈100,000 large galaxies") == "≈100,000"
    assert metric_card_value("mass", "≈100 quadrillion solar masses") == (
        "≈100 quadrillion solar masses"
    )


@pytest.mark.parametrize("metric", [
    ">200 dB re 1 μPa, peak-to-peak", "5 mW", "Up to 70 km",
])
def test_big_metric_preserves_scientific_units_and_original_case(metric):
    shot = TypeAdapter(Shot).validate_python({
        "kind": "big_metric", "id": "metric", "start": 0, "duration": 8,
        "title": "Measured level", "metric": metric,
    })
    records = []
    scene(_project(shot), shot, 0.85, records=records)
    rendered_text = [item["text"] for item in records]
    assert metric in rendered_text
    assert metric.upper() not in rendered_text
