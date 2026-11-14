import asyncio
import io
import json

import pytest
from PIL import Image
from test_live import FakeHTTP, response

from autonomous_studio.config import Settings
from autonomous_studio.domain.models import ImageBrief
from autonomous_studio.providers.archival import ArchivalMediaError, WikimediaCommonsMedia
from autonomous_studio.providers.archival_relevance import OpenAIArchivalVerifier, RelevanceDecision
from autonomous_studio.providers.openai import OpenAIClient
from autonomous_studio.workflow import Studio


class Pictures:
    def __init__(self, count=4):
        self.downloads = []
        self.count = count

    async def get_json(self, *args, **kwargs):
        return {"query": {"pages": [
            {"pageid": index, "title": f"File:candidate-{index}.jpg", "imageinfo": [{
                "mime": "image/jpeg", "url": f"https://example.org/{index}.jpg",
                "descriptionurl": f"https://example.org/page/{index}",
                "extmetadata": {"LicenseShortName": {"value": "Public domain"}},
            }]} for index in range(self.count)
        ]}}

    async def get(self, url, *args, **kwargs):
        self.downloads.append(url)
        buffer = io.BytesIO()
        Image.new("RGB", (800, 800), "#b4c8d5").save(buffer, "JPEG")
        return buffer.getvalue()


class Verifier:
    model = "fixture"

    def __init__(self, matches):
        self.matches = iter(matches)
        self.requirements = []

    async def verify(self, picture, requirement, metadata):
        assert picture.size == (864, 1536)
        self.requirements.append(requirement)
        return RelevanceDecision(matched=next(self.matches), reason="Visible fixture subject checked")


def setup(tmp_path, brief):
    studio = Studio(tmp_path)
    project = studio.create(brief)
    image = ImageBrief(id="subject", prompt="A conceptual subject illustration for fallback",
                       source_type="archival", search_query="subject photograph",
                       visual_requirement="Cattle visibly standing in a pasture, not a printed page",
                       shot_ids=["hook"])
    output = studio.repo.attempt_dir(project, "archive") / "subject.png"
    return studio, project, image, output


def test_rejected_catalogue_is_not_selected_and_second_candidate_can_match(tmp_path, brief):
    studio, project, image, output = setup(tmp_path, brief)
    http, verifier = Pictures(), Verifier([False, True])
    result = asyncio.run(WikimediaCommonsMedia(http, studio.repo, verifier).acquire(
        project, image, output))
    assert len(http.downloads) == 2
    assert verifier.requirements == [image.visual_requirement] * 2
    metadata = json.loads(studio.repo.verify(project, result.metadata).read_text(encoding="utf-8"))
    assert metadata["source_page"].endswith("/1")
    assert [r["status"] for r in metadata["relevance_reviews"]] == ["rejected", "accepted"]


def test_three_rejections_raise_for_existing_generation_fallback(tmp_path, brief):
    studio, project, image, output = setup(tmp_path, brief)
    http = Pictures()
    with pytest.raises(ArchivalMediaError, match="visually relevant"):
        asyncio.run(WikimediaCommonsMedia(http, studio.repo, Verifier([False] * 3)).acquire(
            project, image, output))
    assert len(http.downloads) == 3
    assert not output.exists()
    assert len(json.loads(output.with_suffix(".relevance.json").read_text())["candidates"]) == 3


def test_unverified_media_is_not_silently_accepted(tmp_path, brief):
    studio, project, image, output = setup(tmp_path, brief)
    with pytest.raises(ArchivalMediaError, match="verification is unavailable"):
        asyncio.run(WikimediaCommonsMedia(Pictures(), studio.repo).acquire(project, image, output))


def test_verifier_service_failure_is_not_disguised_as_irrelevance(tmp_path, brief):
    studio, project, image, output = setup(tmp_path, brief)
    class Broken:
        async def verify(self, *args):
            raise RuntimeError("Provider service unavailable")
    with pytest.raises(RuntimeError, match="service unavailable"):
        asyncio.run(WikimediaCommonsMedia(Pictures(), studio.repo, Broken()).acquire(
            project, image, output))


def test_document_can_be_selected_when_it_is_the_requested_subject(tmp_path, brief):
    studio, project, image, output = setup(tmp_path, brief)
    image.visual_requirement = "The original printed manuscript page, including visible handwriting"
    result = asyncio.run(WikimediaCommonsMedia(Pictures(), studio.repo, Verifier([True])).acquire(
        project, image, output))
    assert result.visual.path


def test_verifier_uses_luna_image_input_schema_and_records_usage(tmp_path):
    http = FakeHTTP([response(json.dumps({"matched": False, "reason": "A printed seed catalogue"}))])
    verifier = OpenAIArchivalVerifier(OpenAIClient(Settings(api_key="test"), tmp_path, http))
    result = asyncio.run(verifier.verify(Image.new("RGB", (864, 1536)),
                                        "A cattle photograph", {"title": "seed catalogue"}))
    assert not result.matched
    payload = http.calls[0][1]
    assert payload["model"] == "gpt-6-luna"
    content = payload["input"][0]["content"]
    assert content[1]["type"] == "input_image"
    assert "A cattle photograph" in content[0]["text"]
    assert len(verifier.trace) == 1
