"""Image-backed headings use stable fill/backing; other typography stays unchanged."""
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw
from pydantic import TypeAdapter

from autonomous_studio.domain.models import Presentation, Shot, ShotLook
from autonomous_studio.rendering import editorial
from autonomous_studio.rendering.contrast import HeadingContrastPolicy, displayed_contrast


def project_for(shot):
    return SimpleNamespace(spec=SimpleNamespace(
        brief=SimpleNamespace(width=540, height=960, duration=shot.duration,
                              visual_style=SimpleNamespace(background="#101923",
                                                           foreground="#f0efe8", accent="#eab878")),
        shots=[shot], closed_captions=False,
        presentation=Presentation(shots=[ShotLook(shot_id=shot.id)])), prepared_voices=[])


@pytest.mark.parametrize("background,expected", [("#eee9dd", "#101923"),
                                                 ("#101923", "#f0efe8")])
def test_production_selects_readable_fill_once_per_shot(tmp_path, background, expected):
    image = tmp_path / "source.png"
    Image.new("RGB", (540, 960), background).save(image)
    shot = TypeAdapter(Shot).validate_python(dict(kind="kinetic_title", id="title", start=0,
                                                duration=4, title="A readable question?"))
    project = project_for(shot)
    original = project.spec.brief.width, project.spec.brief.height
    choices = []
    for progress in (0.0, 0.37, 0.65, 1.0):
        records = []
        frame = editorial.scene(project, shot, progress, image, records=records)
        record = next(r for r in records if r["text"] == shot.title.upper())
        choices.append((record["text_color"], record["backing_alpha"]))
        assert record["outline_alpha"] == 0
        assert record["contrast_estimate"] >= 4.5
        assert frame.getpixel((5, 5)) == Image.new("RGB", (1, 1), background).getpixel((0, 0))
    assert set(choices) == {(expected, 0)}
    assert (project.spec.brief.width, project.spec.brief.height) == original


def test_production_uses_backing_for_busy_image(tmp_path):
    image = Image.new("RGB", (540, 960), "white")
    draw = ImageDraw.Draw(image)
    for y in range(0, 960, 12):
        draw.rectangle((0, y, 539, y + 5), fill="black")
    path = tmp_path / "busy.png"
    image.save(path)
    shot = TypeAdapter(Shot).validate_python(dict(kind="kinetic_title", id="busy", start=0,
                                                duration=4, title="Read this clearly"))
    records = []
    editorial.scene(project_for(shot), shot, 0.65, path, records=records)
    heading = next(r for r in records if r["text"] == shot.title.upper())
    assert heading["backing_alpha"] > 0
    assert heading["outline_alpha"] == 0
    assert heading["contrast_estimate"] >= 4.5


def test_reported_contrast_is_measured_without_assumed_extra_backing():
    pale = Image.new("RGB", (20, 20), "#eeeeee")
    assert displayed_contrast(pale, "#f0efe8") < 1.1
    assert displayed_contrast(pale, "#101923") > 4.5


def test_moving_background_uses_one_backing_strength():
    policy = HeadingContrastPolicy()
    policy.samples = {"heading": [Image.new("RGB", (40, 30), "white"),
                                  Image.new("RGB", (40, 30), "black")]}
    policy.choose()
    assert policy.choices["heading"]["alpha"] > 0
    assert not policy.samples
