import pytest

from autonomous_studio.rendering import semantic_diagrams as diagrams
from autonomous_studio.workflow.semantic_integration import normalize_scene_time_placeholders
from autonomous_studio.workflow.semantic_scene_contract import (
    build_scene_contract,
    validate_scene_fidelity,
)


def range_scene(treatment="scale"):
    beat = {
        "id": "range-beat",
        "design_family": "range",
        "design_treatment": treatment,
        "screen_title": "Estimated mass",
        "overlay_text": ["15–40 tonnes", "Fossil completeness matters"],
        "overlay_anchors": ["fifteen to forty tonnes", "how complete the fossil is"],
        "screen_blueprint": {
            "supporting_copy": ["", ""],
            "graphic_intents": [
                {"mode": "none", "subject": "", "state": "", "visual_change": "none"},
                {"mode": "none", "subject": "", "state": "", "visual_change": "none"},
            ],
            "special_copy": {},
        },
        "visual_data": {"values": [15, 40], "unit": "tonnes", "dates": []},
    }
    contract = build_scene_contract(beat, "range", treatment)
    assert set(contract.response_schema["properties"]) == {"symbol", "asset_concept"}
    data = contract.assemble(
        {"symbol": "box", "asset_concept": None}, beat=beat,
        narration="An estimated fifteen to forty tonnes depends on how complete the fossil is.",
        topic="Prehistoric animals", duration=12.5,
    )
    scene = diagrams.RangeScene.model_validate(normalize_scene_time_placeholders(data, 12.5))
    return beat, scene


@pytest.mark.parametrize("treatment", ["scale", "context"])
def test_text_led_range_retains_approved_visibility_through_scene_validation(treatment):
    beat, scene = range_scene(treatment)
    assert scene.model_dump()["graphic_visible"] is False
    validate_scene_fidelity(beat, scene)
    assert diagrams.scene_asset_report(scene) == []
    assert (scene.low, scene.high, scene.unit) == (15, 40, "tonnes")
    with pytest.raises(ValueError, match="graphic visibility"):
        validate_scene_fidelity(beat, scene.model_copy(update={"graphic_visible": True}))


@pytest.mark.parametrize("treatment", ["scale", "context"])
def test_range_renderer_obeys_visibility_and_legacy_default(treatment, monkeypatch):
    _, scene = range_scene(treatment)
    calls = []
    monkeypatch.setattr(diagrams, "_paint_asset", lambda *args: calls.append(args))
    scene.asset_concept = "a requested illustration"
    frame = diagrams._range(scene, 5.0)
    assert frame.size == (960, 540)
    assert not calls
    old_payload = scene.model_dump(exclude={"graphic_visible"})
    legacy = diagrams.RangeScene.model_validate(old_payload)
    assert legacy.graphic_visible is True
    diagrams._range(legacy, 5.0)
    assert len(calls) == 1
