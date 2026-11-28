import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_auto_assets as asset_tests
from PIL import Image
from test_auto_assets import Planner, image_response, setup_project
from test_live import FakeHTTP

from autonomous_studio.config import Settings
from autonomous_studio.domain.media_policy import (
    MediaPolicyError,
    authentic_media_enabled,
    media_response_schema,
)
from autonomous_studio.domain.models import Approval, AssetPlan, LongFormVisualPolicy
from autonomous_studio.providers.asset_planner import OpenAIAssetPlanner
from autonomous_studio.providers.images import OpenAIImages
from autonomous_studio.providers.longform import MockLongFormDirector, MockLongFormResearch
from autonomous_studio.providers.longform_media import acquire_longform_media
from autonomous_studio.providers.longform_visuals import (
    MockAuthenticMediaDiscovery,
    MockLongFormVisualPlanner,
    OpenAILongFormVisualPlanner,
    chapter_visual_response_schema,
    materialize_visual_plan,
)
from autonomous_studio.providers.openai import OpenAIClient
from autonomous_studio.workflow import Studio
from autonomous_studio.workflow.assets import prepare_assets
from autonomous_studio.workflow.engine import load_brief
from autonomous_studio.workflow.longform_visuals import prepare_longform_visual_plan

catalog = asset_tests.catalog


def forbidden(*args, **kwargs):
    pytest.fail("Archive discovery/review/download must not be called")


def lf_project(tmp_path):
    brief = load_brief(Path(__file__).resolve().parents[1] / "examples/longform-pilot.yaml")
    research = asyncio.run(MockLongFormResearch().plan(brief))
    treatment = asyncio.run(MockLongFormDirector().develop_treatment(brief, research, []))
    spec, _ = asyncio.run(MockLongFormDirector().write_script(treatment, []))
    studio = Studio(tmp_path / "projects")
    project = studio.create(brief)
    project.spec = spec
    project.longform_visual_policy = LongFormVisualPolicy()
    return studio, project


@pytest.mark.parametrize(
    "saved,expected",
    [
        ({}, True),
        ({"authentic_media_enabled": True}, True),
        ({"authentic_media_enabled": False}, False),
    ],
)
def test_snapshot_policy_legacy_default(saved, expected):
    assert authentic_media_enabled(SimpleNamespace(creation_settings=saved)) is expected


@pytest.mark.parametrize("partitioned", [False, True])
def test_disabled_schema_has_no_archive_choices_or_dangling_refs(partitioned):
    originals = [
        AssetPlan.model_json_schema(),
        chapter_visual_response_schema(partitioned=partitioned),
    ]
    for original in originals:
        schema = media_response_schema(original, False)
        encoded = json.dumps(schema)
        assert '"archival"' not in encoded
        assert '"authentic_image"' not in encoded
        assert '"archival_image' not in encoded

        def walk(node):
            if isinstance(node, dict):
                if "$ref" in node:
                    target = schema
                    for part in node["$ref"].removeprefix("#/").split("/"):
                        target = target[part]
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(schema)
        assert media_response_schema(original, True) == original


def test_shorts_disabled_acquires_generated_with_zero_archive_calls(
    tmp_path, brief, catalog, monkeypatch
):
    studio, project = setup_project(tmp_path, brief, catalog)
    project.creation_settings["authentic_media_enabled"] = False
    studio.asset_planner = Planner()
    studio.media = SimpleNamespace(acquire=forbidden)
    monkeypatch.setattr(
        "autonomous_studio.providers.archival_relevance.OpenAIArchivalVerifier", forbidden
    )
    http = FakeHTTP([image_response(), image_response()])
    studio.auto_images = OpenAIImages(
        OpenAIClient(Settings(api_key="test"), tmp_path / "cache", http), studio.repo
    )
    asyncio.run(prepare_assets(studio, project, studio.repo.attempt_dir(project, "assets")))
    assert len(http.calls) == 2
    assert len(project.generated_visuals) == 2
    assert all(v.source_type == "generated" for v in project.generated_visuals)
    assert not any(
        "No suitable rights-compatible" in change for change in project.production_changes
    )


@pytest.mark.parametrize("saved_plan", [False, True])
def test_shorts_policy_violation_never_retries_or_acquires(tmp_path, brief, saved_plan):
    studio, project = setup_project(tmp_path, brief, tmp_path / "unused-catalog.yaml")
    project.creation_settings["authentic_media_enabled"] = False
    plan = asyncio.run(Planner().plan(project))
    plan.images[0].source_type = "archival"
    plan.images[0].search_query = "real subject"
    calls = []

    class BadPlanner:
        async def plan(self, *args):
            calls.append(1)
            return plan

    studio.asset_planner = BadPlanner()
    studio.media = SimpleNamespace(acquire=forbidden)
    studio.auto_images = SimpleNamespace(generate=forbidden)
    if saved_plan:
        project.asset_plan = plan
    with pytest.raises(MediaPolicyError, match="planning contract"):
        asyncio.run(prepare_assets(studio, project, tmp_path))
    assert len(calls) == (0 if saved_plan else 1)
    assert project.image_requests == 0


@pytest.mark.parametrize("enabled", [True, False])
def test_shorts_prompt_and_schema_follow_snapshot(tmp_path, brief, enabled):
    _, project = setup_project(tmp_path, brief, tmp_path / "unused-catalog.yaml")
    project.creation_settings["authentic_media_enabled"] = enabled

    class Captured(Exception):
        pass

    class Client:
        settings = Settings(api_key="test")

        async def response(self, model, prompt, *, schema):
            assert ("Prefer source_type=archival" in prompt) is enabled
            assert ("archival_image_with_diagram_overlay" in prompt) is enabled
            assert ('"archival"' in json.dumps(schema)) is enabled
            assert json.loads(prompt.split("\n", 1)[1])["authentic_media_enabled"] is enabled
            raise Captured

    with pytest.raises(Captured):
        asyncio.run(OpenAIAssetPlanner(Client()).plan(project))


@pytest.mark.parametrize("outcome", ["success", "budget", "image_failure"])
def test_longform_disabled_plans_and_acquires_without_archive_calls(tmp_path, monkeypatch, outcome):
    studio, project = lf_project(tmp_path)
    project.creation_settings["authentic_media_enabled"] = False
    studio.authentic_media_discovery = SimpleNamespace(discover=forbidden, discover_exact=forbidden)
    monkeypatch.setattr("autonomous_studio.providers.longform_media._commons_image", forbidden)
    requests = []

    async def generated(studio, project, asset, path):
        requests.append(asset.id)
        if outcome == "image_failure":
            raise ValueError("image service failed")
        Image.new("RGB", (1920, 1080)).save(path)
        path.with_suffix(".prompt.json").write_text("{}")

    monkeypatch.setattr("autonomous_studio.providers.longform_media._openai_image", generated)
    asyncio.run(
        prepare_longform_visual_plan(studio, project, studio.repo.attempt_dir(project, "visuals"))
    )
    assert {a.kind for a in project.longform_visual_plan.assets} == {
        "generated_image",
        "code_rendered",
    }
    assert not project.longform_visual_plan.rights.attribution_lines
    assert not project.longform_visual_plan.rationale.lower().count("search request(s)")
    project.approvals.append(
        Approval(
            id="test-media",
            project_id=project.id,
            gate="visual_plan",
            version=project.version,
            artifact_ids=[],
            decision="approve",
        )
    )
    project.pipeline = "live"
    if outcome == "budget":
        project.longform_visual_policy.maximum_generated_requests = 0
    if outcome != "success":
        with pytest.raises(ValueError, match="budget" if outcome == "budget" else "image service"):
            asyncio.run(acquire_longform_media(studio, project))
        assert len(requests) == (0 if outcome == "budget" else 1)
        assert not project.longform_media
        return
    asyncio.run(acquire_longform_media(studio, project))
    assert len(requests) == project.longform_visual_plan.cost.generated_request_count > 0
    assert len(project.longform_media) == len(project.longform_visual_plan.assets)


def test_longform_contradiction_stops_discovery_and_download_without_retry(tmp_path):
    studio, project = lf_project(tmp_path)
    legacy = asyncio.run(
        MockLongFormVisualPlanner().plan(project.spec, project.longform_visual_policy, [])
    )
    project.creation_settings["authentic_media_enabled"] = False
    calls = []

    class BadPlanner:
        async def plan(self, *args, **kwargs):
            assert kwargs["authentic_media_enabled"] is False
            calls.append(1)
            return legacy

    studio.longform_visual_planner = BadPlanner()
    studio.authentic_media_discovery = SimpleNamespace(discover=forbidden)
    with pytest.raises(MediaPolicyError):
        asyncio.run(prepare_longform_visual_plan(studio, project, tmp_path))
    assert len(calls) == 1
    assert project.longform_visual_plan_attempts == 1
    with pytest.raises(MediaPolicyError):
        materialize_visual_plan(
            project.spec, legacy, project.longform_visual_policy, {}, authentic_media_enabled=False
        )
    found = {
        request.id: asyncio.run(MockAuthenticMediaDiscovery().discover(request, project.spec))
        for request in legacy.assets
        if request.kind == "authentic_image"
    }
    _, project.longform_visual_plan = materialize_visual_plan(
        project.spec, legacy, project.longform_visual_policy, found
    )
    with pytest.raises(MediaPolicyError):
        asyncio.run(acquire_longform_media(studio, project))


def test_longform_opening_prompt_and_disabled_choices(tmp_path):
    _, project = lf_project(tmp_path)

    class Captured(Exception):
        pass

    class Client:
        settings = SimpleNamespace(director_model="approved-model")
        longform_creative_policy = SimpleNamespace(
            schema_version=1, repair_limits={"visual_chapter": 0}
        )

        async def response(self, model, prompt, **kwargs):
            assert model == "approved-model"
            for text in (
                "one concise headline for the thumbnail",
                "separate publication field",
                "same honest story promise",
                "thumbnail size",
                "text_zone",
                "opposite side",
                "motion-safe margins",
                "no baked text",
                "central answer prematurely",
            ):
                assert text in prompt
            assert "Use a sourced authentic image" not in prompt
            assert "Every authentic_image fallback_prompt" not in prompt
            assert '"authentic_image"' not in json.dumps(kwargs["schema"])
            raise Captured

    with pytest.raises(Captured):
        asyncio.run(
            OpenAILongFormVisualPlanner(Client()).plan(
                project.spec, project.longform_visual_policy, [], authentic_media_enabled=False
            )
        )


def test_malformed_archival_choice_is_policy_error_before_schema_validation(tmp_path, brief):
    studio, project = setup_project(tmp_path, brief, tmp_path / "unused-catalog.yaml")
    project.creation_settings["authentic_media_enabled"] = False
    plan = asyncio.run(Planner().plan(project)).model_dump(mode="json")
    plan["images"][0]["source_type"] = "archival"
    plan["images"][0]["search_query"] = ""
    calls = []

    class Client:
        settings = Settings(api_key="test")

        async def response(self, *args, **kwargs):
            calls.append(1)
            return {
                "status": "completed",
                "output": [{"content": [{"type": "output_text", "text": json.dumps(plan)}]}],
            }

        def reject_last(self, reason):
            assert isinstance(reason, MediaPolicyError)

    studio.asset_planner = OpenAIAssetPlanner(Client())
    studio.media = SimpleNamespace(acquire=forbidden)
    studio.auto_images = SimpleNamespace(generate=forbidden)
    with pytest.raises(MediaPolicyError, match="planning contract"):
        asyncio.run(prepare_assets(studio, project, tmp_path))
    assert len(calls) == 1
    assert project.asset_plan_attempts == 1
    assert project.image_requests == 0


def test_shorts_disabled_budget_and_image_failure_remain_visible(tmp_path, brief):
    from autonomous_studio.providers.images import AssetPreparationError

    studio, project = setup_project(tmp_path, brief, tmp_path / "unused-catalog.yaml")
    project.creation_settings["authentic_media_enabled"] = False
    image = asyncio.run(Planner().plan(project)).images[0]
    http = FakeHTTP([{"data": []}])
    provider = OpenAIImages(
        OpenAIClient(Settings(api_key="test"), tmp_path / "cache", http), studio.repo
    )
    project.image_requests = project.auto_assets.max_image_requests
    with pytest.raises(AssetPreparationError, match="budget"):
        asyncio.run(provider.generate(project, image, tmp_path / "budget.png"))
    assert not http.calls
    project.image_requests = 0
    with pytest.raises(AssetPreparationError, match="encoded image"):
        asyncio.run(provider.generate(project, image, tmp_path / "failed.png"))
    assert len(http.calls) == 1
    assert not project.generated_visuals
