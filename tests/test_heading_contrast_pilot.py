"""The experimental renderer must not alter the production renderer."""
import runpy
from pathlib import Path

from PIL import Image

from autonomous_studio.rendering import editorial


def pilot():
    return runpy.run_path(str(Path(__file__).parents[1] / "scripts/compare_shorts_heading_contrast.py"))


def test_pilot_chooses_dark_on_light_and_light_on_dark():
    policy = pilot()["HeadingPolicy"]()
    policy.samples = {"light": [Image.new("RGB", (40, 30), "#eee9dd")],
                      "dark": [Image.new("RGB", (40, 30), "#101923")]}
    policy.choose()
    assert policy.choices["light"]["colour"] == "#101923"
    assert policy.choices["dark"]["colour"] == "#f0efe8"
    assert all(item["alpha"] == 0 for item in policy.choices.values())


def test_pilot_requires_stable_backing_for_changing_background():
    policy = pilot()["HeadingPolicy"]()
    policy.samples = {"heading": [Image.new("RGB", (40, 30), "white"),
                                  Image.new("RGB", (40, 30), "black")]}
    policy.choose()
    choice = policy.choices["heading"]
    assert choice["alpha"] > 0
    for crop in policy.samples["heading"]:
        results = policy.treatments("heading", [(0, 0, 40, 30)], crop,
                                    Image.new("RGBA", crop.size), choice["colour"])
        assert results[0][1] == choice["alpha"]
        assert results[0][2] >= 4.5


def test_pilot_does_not_replace_production_scene():
    original = editorial.scene
    experiment = pilot()
    rendered = experiment["pilot_renderer"](experiment["HeadingPolicy"]())
    assert rendered is not original
    assert editorial.scene is original
    assert "pilot_policy" not in vars(editorial)
