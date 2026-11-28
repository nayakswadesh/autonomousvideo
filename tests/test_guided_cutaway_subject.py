"""A guided cutaway must resolve its whole subject, not merely its callout icons."""

import asyncio
from copy import deepcopy

import pytest

from autonomous_studio.providers.openai import strict_schema, validate_strict_schema
from autonomous_studio.rendering.semantic_assets import (
    detailed_subject_asset,
    resolve_scene_symbols,
    resolve_unresolved_scene_assets,
)
from autonomous_studio.workflow.semantic_scene_contract import (
    bind_required_graphic_assets,
    build_scene_contract,
)


def fixture():
    beat = {
        "id": "parts", "screen_title": "Inside the subject",
        "overlay_text": ["Core", "Outer layer"],
        "overlay_anchors": ["central core", "outer layer"],
        "screen_blueprint": {
            "supporting_copy": ["", ""],
            "graphic_intents": [
                {"mode": "none", "subject": "", "state": "", "visual_change": "none"},
                {"mode": "none", "subject": "", "state": "", "visual_change": "none"},
            ], "special_copy": {},
        },
    }
    contract = build_scene_contract(beat, "cutaway", "guided")
    data = contract.assemble(
        {"symbol": "star-interior", "base_asset_concept": "a star showing core and outer layers",
         "parts": [{"symbol": "box", "asset_concept": None, "x": 0.5, "y": 0.5},
                   {"symbol": "box", "asset_concept": None, "x": 0.8, "y": 0.5}]},
        beat=beat, narration="The central core lies inside an outer layer.",
        topic="A star", duration=9,
    )
    return beat, contract, data


def test_guided_subject_schema_exposes_required_nonnullable_asset():
    _, contract, _ = fixture()
    field = contract.response_schema["properties"]["base_asset_concept"]
    assert field["type"] == "string" and field["minLength"] > 0
    assert "whole-subject" in field["description"]
    strict = strict_schema(contract.response_schema)
    validate_strict_schema(strict)
    assert "base_asset_concept" in strict["required"]


@pytest.mark.parametrize("base", [None, "", "box", "code/box", "illustrate:box"])
def test_missing_base_does_not_fall_back_to_unregistered_symbol(base):
    beat, contract, data = fixture()
    data["base_asset_concept"] = base
    with pytest.raises(ValueError, match="guided cutaway needs a base illustration"):
        bind_required_graphic_assets(data, beat, contract)


@pytest.mark.parametrize("base", ["a star showing core and outer layers", "sun"])
def test_unknown_or_generic_base_enters_existing_illustration_path_once(base):
    beat, contract, data = fixture()
    data["base_asset_concept"] = base
    original = deepcopy(data)
    bound, _ = bind_required_graphic_assets(data, beat, contract)
    assert data == original
    assert bound["base_asset_concept"] == f"illustrate:{base}"
    # Symbol normalization must preserve the required request until procurement.
    bound, _ = resolve_scene_symbols(bound, preserve_unresolved=True)
    assert bound["base_asset_concept"] == f"illustrate:{base}"
    calls = []

    class Resolver:
        async def resolve(self, concept):
            calls.append(concept)
            return "solar cross-section study"

    resolved, _ = asyncio.run(resolve_unresolved_scene_assets(bound, Resolver()))
    assert calls == [f"illustrate:{base}"]
    assert detailed_subject_asset(resolved["base_asset_concept"])
    assert resolved["parts"] == bound["parts"]


def test_exact_detailed_local_base_needs_no_generation():
    beat, contract, data = fixture()
    data["base_asset_concept"] = "solar cross-section study"
    bound, _ = bind_required_graphic_assets(data, beat, contract)

    class Resolver:
        async def resolve(self, _concept):
            pytest.fail("Existing detailed local asset must be reused")

    resolved, _ = asyncio.run(resolve_unresolved_scene_assets(bound, Resolver()))
    assert resolved["base_asset_concept"] == "solar cross-section study"


def test_legacy_beat_without_blueprint_still_requests_its_subject():
    beat, _, data = fixture()
    beat.pop("screen_blueprint")
    contract = build_scene_contract(beat, "cutaway", "guided")
    data["base_asset_concept"] = "sun"
    bound, _ = bind_required_graphic_assets(data, beat, contract)
    assert bound["base_asset_concept"] == "illustrate:sun"


def test_failed_subject_generation_cannot_become_a_neutral_box():
    beat, contract, data = fixture()
    bound, _ = bind_required_graphic_assets(data, beat, contract)

    class Resolver:
        async def resolve(self, _concept):
            return None

    with pytest.raises(ValueError, match="required illustration could not be resolved"):
        asyncio.run(resolve_unresolved_scene_assets(bound, Resolver()))
