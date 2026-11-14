"""Downstream provenance follows used speech without imposing research coverage."""

import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest

from autonomous_studio.domain.models import LongFormChapter, NarrationBlock
from autonomous_studio.providers.longform_visuals import (
    MockLongFormVisualPlanner,
    VisualBeatDraft,
    _bind_spoken_evidence,
    _planning_chapter,
)
from autonomous_studio.workflow.motion_planning import plan_motion_chapter


def chapter_fixture():
    return LongFormChapter(
        id="chapter", order=1, title="A connected story", purpose="Follow a change",
        reveal="Understand the change", target_duration=20,
        evidence_claim_ids=["chapter_only"], essential_claim_ids=["chapter_only"],
        evidence_source_ids=["source"],
        narration_blocks=[
            NarrationBlock(
                id="cited", text="Water warms under the afternoon sun.", estimated_duration=10,
                claim_ids=["used_b", "used_a", "used_b"],
            ),
            NarrationBlock(
                id="connective", text="Now follow what happens next.", estimated_duration=10,
            ),
        ],
    )


def test_visual_director_receives_speech_without_research_obligations():
    chapter = chapter_fixture()
    before = chapter.model_dump(mode="json")
    payload = _planning_chapter(chapter)
    assert not {
        "evidence_claim_ids", "evidence_source_ids", "essential_claim_ids", "visual_beats",
    } & payload.keys()
    assert all("claim_ids" not in block for block in payload["narration_blocks"])
    assert [block["text"] for block in payload["narration_blocks"]] == [
        block.text for block in chapter.narration_blocks
    ]
    assert chapter.model_dump(mode="json") == before


@pytest.mark.parametrize("version", [1, 2, 3])
def test_spoken_evidence_uses_only_assigned_blocks_for_whole_story(version):
    chapter = chapter_fixture()
    before = chapter.model_dump(mode="json")
    beats = [
        VisualBeatDraft(
            id=f"beat_{index}", chapter_id=chapter.id, narration_block_ids=block_ids,
            visual_type="generated_image", treatment="ken_burns",
            purpose="Follow the approved spoken story", asset_id=f"asset_{index}",
            claim_ids=["model_invented"],
        )
        for index, block_ids in enumerate([
            ["cited"], ["connective"], ["cited", "connective"],
        ])
    ]
    _bind_spoken_evidence(
        SimpleNamespace(story_contract_version=version, chapters=[chapter]),
        SimpleNamespace(beats=beats),
    )
    assert beats[0].claim_ids == beats[2].claim_ids == ["used_a", "used_b"]
    assert beats[1].claim_ids == ([] if version == 3 else ["chapter_only"])
    assert chapter.model_dump(mode="json") == before


@pytest.mark.parametrize("version", [1, 2, 3])
def test_mock_visual_planner_preserves_uncited_whole_story_beats(version):
    chapter = chapter_fixture()
    spec = SimpleNamespace(
        story_contract_version=version, chapters=[chapter],
        brief=SimpleNamespace(duration=20, topic="Water"),
    )
    policy = SimpleNamespace(
        minimum_visual_beats=2, maximum_visual_beats=2,
        maximum_authentic_candidates=2, maximum_generated_requests=2,
    )
    draft = asyncio.run(MockLongFormVisualPlanner().plan(spec, policy, []))
    assert draft.beats[0].claim_ids == ["used_a", "used_b"]
    assert draft.beats[1].claim_ids == ([] if version == 3 else ["chapter_only"])
    assert [beat.visual_type for beat in draft.beats] == ["authentic_image", "generated_image"]
    assert [asset.kind for asset in draft.assets] == ["authentic_image", "generated_image"]


@pytest.mark.parametrize("version", [None, 1, 2, 3])
@pytest.mark.parametrize("beat_claims", [[], ["used_a"]])
def test_motion_provenance_preserves_beat_links_without_v3_chapter_fallback(version, beat_claims):
    chapter = chapter_fixture().model_dump(mode="json")
    chapter["visual_beats"] = [
        {
            "id": f"beat_{index}", "start": index * 10, "duration": 10,
            "narration_block_ids": [block["id"]], "visual_type": "generated_image",
            "purpose": "Follow the approved spoken story", "asset_ref": "image",
            "overlay_text": [], "claim_ids": beat_claims,
        }
        for index, block in enumerate(chapter["narration_blocks"])
    ]
    project = {
        "id": "provenance_test",
        "spec": {
            "chapters": [chapter],
            "brief": {"research": {"claims": [
                {"id": "chapter_only"}, {"id": "used_a"}, {"id": "used_b"},
            ]}},
        },
        "longform_visual_plan": {"assets": [{
            "id": "image", "kind": "generated_image", "prompt": "A sunlit pool of water",
        }]},
        "longform_media": {"image": {"path": "unused-offline.png"}},
    }
    if version is not None:
        project["spec"]["story_contract_version"] = version
    before = deepcopy(project)
    windows = [
        {"block_id": "cited", "start": 0.1, "end": 9.9},
        {"block_id": "connective", "start": 10.1, "end": 19.9},
    ]
    plan, _ = plan_motion_chapter(project, chapter["id"], windows)
    expected = beat_claims or ([] if version == 3 else ["chapter_only"])
    assert [shot.claim_ids for shot in plan.shots] == [expected, expected]
    assert [shot.kind for shot in plan.shots] == ["camera", "camera"]
    assert project == before
