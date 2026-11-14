import asyncio
import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from autonomous_studio.config import Settings
from autonomous_studio.providers.archival_relevance import RelevanceDecision
from autonomous_studio.providers.longform_visuals import (
    AuthenticRequestDraft,
    WikimediaCommonsDiscovery,
)
from autonomous_studio.workflow import Studio


class Pictures:
    def __init__(self):
        self.downloads = []
        self.queries = []

    async def get_json(self, url, *args, **kwargs):
        self.queries.append(url)
        return {"query": {"pages": [
            {"title": f"File:Brown treesnake candidate {index}.jpg", "imageinfo": [{
                "mime": "image/jpeg", "width": 1200, "height": 900,
                "thumburl": f"https://example.org/{index}.jpg",
                "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{index}.jpg",
                "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"}},
            }]} for index in range(5)
        ]}}

    async def get(self, url, *args, **kwargs):
        self.downloads.append(url)
        buffer = io.BytesIO()
        Image.new("RGB", (1200, 900), "#b4c8d5").save(buffer, "JPEG")
        return buffer.getvalue()


class Verifier:
    model = "fixture"

    def __init__(self, answers):
        self.answers = iter(answers)
        self.requirements = []

    async def verify(self, picture, requirement, metadata):
        assert picture.size == (720, 540)  # Preserve the source, not a portrait crop.
        self.requirements.append(requirement)
        return RelevanceDecision(matched=next(self.answers), reason="Visible subject reviewed")


def request_and_context(discovery, *, opening=True):
    request = AuthenticRequestDraft(
        id="image", beat_ids=["beat"], search_query="brown treesnake on branch",
        fallback_prompt="A contemporary natural-history illustration of a brown treesnake.",
    )
    beat = SimpleNamespace(id="beat", purpose="Show the snake rather than a bait worker",
                           hook_headline="One snake, two tactics" if opening else "",
                           narration_anchor="A brown treesnake can constrict a mammal")
    beats = [beat] if opening else [SimpleNamespace(id="earlier"), beat]
    discovery.set_visual_context(SimpleNamespace(beats=beats, assets=[request]))
    return request


def test_reject_worker_then_accept_visible_snake_and_persist_decisions(tmp_path):
    http, verifier = Pictures(), Verifier([False, True])
    path = tmp_path / "reviews.json"
    discovery = WikimediaCommonsDiscovery(http, verifier=verifier, review_path=path)
    request = request_and_context(discovery)
    result = asyncio.run(discovery.discover(request, SimpleNamespace()))
    assert result.source_page.endswith("1.jpg")
    assert len(http.downloads) == 2
    assert all("prominent focal point" in x for x in verifier.requirements)
    assert all("Show the snake rather than a bait worker" in x for x in verifier.requirements)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert [x["status"] for x in report["candidates"]] == [
        "checking", "rejected", "checking", "accepted",
    ]


def test_three_rejections_leave_existing_generated_fallback_available():
    http, verifier = Pictures(), Verifier([False] * 3)
    discovery = WikimediaCommonsDiscovery(http, verifier=verifier)
    request = request_and_context(discovery, opening=False)
    with pytest.raises(ValueError, match="three-candidate shortlist"):
        asyncio.run(discovery.discover(request, SimpleNamespace()))
    assert len(http.downloads) == 3
    assert all("opening visual" not in x for x in verifier.requirements)
    assert request.fallback_prompt.startswith("A contemporary")


def test_review_service_failure_stops_instead_of_approving_or_generating(tmp_path):
    class Broken:
        async def verify(self, *args):
            raise RuntimeError("service unavailable")
    discovery = WikimediaCommonsDiscovery(
        Pictures(), verifier=Broken(), review_path=tmp_path / "reviews.json",
    )
    request = request_and_context(discovery)
    with pytest.raises(RuntimeError, match="visual review failed"):
        asyncio.run(discovery.discover(request, SimpleNamespace()))
    report = json.loads((tmp_path / "reviews.json").read_text(encoding="utf-8"))
    assert report["candidates"][-1]["status"] == "error"


def test_live_longform_configures_landscape_luna_verifier(tmp_path):
    studio = Studio(tmp_path, settings=Settings(api_key="test"))
    project = studio.create_longform_topic("An unrelated science topic")
    studio.configure_live(project)
    discovery = studio.authentic_media_discovery
    assert discovery.verifier.model == "gpt-6-luna"
    assert discovery.verifier.landscape is True
    assert discovery.review_path == (
        studio.repo.project_dir(project.id) / "archival-reviews/v001.json"
    )


def test_missing_verifier_cannot_silently_accept_a_live_candidate():
    discovery = WikimediaCommonsDiscovery(Pictures())
    request = request_and_context(discovery)
    with pytest.raises(RuntimeError, match="verification is unavailable"):
        asyncio.run(discovery.discover(request, SimpleNamespace()))


class AdaptivePictures(Pictures):
    def __init__(self, modes):
        super().__init__()
        self.modes = modes

    async def get_json(self, url, *args, **kwargs):
        result = await super().get_json(url, *args, **kwargs)
        for index, page in enumerate(result["query"]["pages"]):
            page["imageinfo"][0]["url"] = f"https://example.org/original/{index}.jpg"
            if index < len(self.modes) and self.modes[index] == "no_original":
                page["imageinfo"][0].pop("url")
            if index < len(self.modes) and self.modes[index] == "original_over_cap":
                page["imageinfo"][0]["size"] = 25_000_001
        return result

    async def get(self, url, *args, **kwargs):
        self.downloads.append(url)
        index = int(url.rsplit("/", 1)[-1].split(".")[0])
        mode = self.modes[index] if index < len(self.modes) else "normal"
        if mode == "unreadable":
            return b"not an image"
        size = (1200, 900)
        if mode in {"wide", "no_original", "original_too_small", "original_over_cap"}:
            size = (1920, 642) if "/original/" in url else (960, 321)
        if mode == "original_too_small" and "/original/" in url:
            size = (960, 321)
        buffer = io.BytesIO()
        Image.new("RGB", size, "#b4c8d5").save(buffer, "GIF" if mode == "unsupported" else "PNG")
        return buffer.getvalue()


class RecordingVerifier:
    model = "fixture"

    def __init__(self):
        self.sizes = []

    async def verify(self, picture, *args):
        self.sizes.append(picture.size)
        return RelevanceDecision(matched=True, reason="Visible subject matches")


def test_wide_preview_uses_adequate_original_before_visual_review(tmp_path):
    http, verifier = AdaptivePictures(["wide"]), RecordingVerifier()
    path = tmp_path / "reviews.json"
    discovery = WikimediaCommonsDiscovery(http, verifier=verifier, review_path=path)
    result = asyncio.run(discovery.discover(request_and_context(discovery), SimpleNamespace()))
    assert result.source_page.endswith("0.jpg")
    assert http.downloads == ["https://example.org/0.jpg", "https://example.org/original/0.jpg"]
    assert verifier.sizes == [(960, 321)]  # Presentation resizing is not source validation.
    record = json.loads(path.read_text("utf-8"))["candidates"][-1]
    assert record["status"] == "accepted"
    assert record["preview_dimensions"] == [960, 321]
    assert record["review_source_dimensions"] == [1920, 642]
    assert record["review_image_source"] == "original"


@pytest.mark.parametrize("mode", ["no_original", "unreadable", "unsupported",
                                  "original_too_small", "original_over_cap"])
def test_unusable_media_is_skipped_before_reviewing_next_candidate(tmp_path, mode):
    http, verifier = AdaptivePictures([mode]), RecordingVerifier()
    path = tmp_path / "reviews.json"
    discovery = WikimediaCommonsDiscovery(http, verifier=verifier, review_path=path)
    result = asyncio.run(discovery.discover(request_and_context(discovery), SimpleNamespace()))
    assert result.source_page.endswith("1.jpg")
    assert len(verifier.sizes) == 1
    records = json.loads(path.read_text("utf-8"))["candidates"]
    assert records[1]["status"] == "rejected"
    assert records[1]["rejection_kind"] == "candidate_media_invalid"
    assert records[-1]["status"] == "accepted"
    if mode == "original_over_cap":
        assert "https://example.org/original/0.jpg" not in http.downloads


def test_three_unusable_candidates_raise_normal_fallback_signal(tmp_path):
    http, verifier = AdaptivePictures(["unreadable"] * 5), RecordingVerifier()
    discovery = WikimediaCommonsDiscovery(http, verifier=verifier)
    with pytest.raises(ValueError, match="three-candidate shortlist"):
        asyncio.run(discovery.discover(request_and_context(discovery), SimpleNamespace()))
    assert len(http.downloads) == 3
    assert verifier.sizes == []


def test_verifier_value_error_remains_a_service_failure(tmp_path):
    class BrokenVerifier:
        async def verify(self, *args):
            raise ValueError("invalid provider response")

    discovery = WikimediaCommonsDiscovery(
        Pictures(), verifier=BrokenVerifier(), review_path=tmp_path / "reviews.json")
    with pytest.raises(RuntimeError, match="visual review failed"):
        asyncio.run(discovery.discover(request_and_context(discovery), SimpleNamespace()))
    assert json.loads((tmp_path / "reviews.json").read_text("utf-8"))["candidates"][-1]["status"] == "error"


def test_unusable_shortlist_reaches_generated_fallback_and_visual_approval(tmp_path, monkeypatch):
    from pathlib import Path

    from autonomous_studio.domain.models import State
    from autonomous_studio.workflow.engine import load_brief

    http, verifier = AdaptivePictures(["unreadable"] * 5), RecordingVerifier()
    discovery = WikimediaCommonsDiscovery(http, verifier=verifier)
    # This test isolates media validation from query matching, covered separately.
    monkeypatch.setattr(discovery, "_relevant", lambda *args: True)
    studio = Studio(tmp_path, authentic_media_discovery=discovery)
    brief = load_brief(Path(__file__).resolve().parents[1] / "examples/longform-pilot.yaml")
    project = asyncio.run(studio.run(studio.create(brief).id))
    studio.decide(project.id, "treatment", "approve", actor="test")
    project = asyncio.run(studio.run(project.id))
    studio.decide(project.id, "script", "approve", actor="test")
    project = asyncio.run(studio.run(project.id))
    assert project.state == State.VISUAL_PLAN_APPROVAL
    assert project.last_error is None
    assert any(asset.kind == "generated_image" for asset in project.longform_visual_plan.assets)
    assert project.longform_visual_plan.cost.generated_request_count <= (
        project.longform_visual_policy.maximum_generated_requests)
    assert verifier.sizes == []
    assert http.downloads
