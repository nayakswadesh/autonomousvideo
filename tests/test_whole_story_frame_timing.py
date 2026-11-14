"""Chapter and visual-beat durations must agree on the same integer frame budget."""

import asyncio
import math

import pytest
from test_whole_story_writing import fixture_spec, script_payload

from autonomous_studio.domain.frame_timing import chapter_frame_durations
from autonomous_studio.domain.models import LongFormVisualPolicy
from autonomous_studio.providers.longform_visuals import (
    MockLongFormVisualPlanner,
    materialize_visual_plan,
)
from autonomous_studio.providers.whole_story import CompleteStoryDraft, assemble_story


@pytest.mark.parametrize("fps", [24, 30])
@pytest.mark.parametrize("weights", [[137, 218, 119], [1, 1, 1], [1, 9, 2, 11]])
def test_weighted_chapters_share_exact_total_frames(fps, weights):
    durations = chapter_frame_durations(210, fps, weights)
    assert sum(round(d * fps) for d in durations) == 210 * fps
    assert math.isclose(sum(durations), 210, abs_tol=1e-10)
    assert all(math.isclose(d * fps, round(d * fps), abs_tol=1e-10) for d in durations)
    assert durations == chapter_frame_durations(210, fps, weights)


@pytest.mark.parametrize("fps", [24, 30])
def test_complete_story_materializes_with_unequal_frame_aligned_chapters(fps):
    spec = fixture_spec(3)
    spec.brief.fps = fps
    payload = script_payload(spec)
    for section, extra in zip(payload["sections"], [37, 83, 12], strict=True):
        section["narration_blocks"][0]["text"] += " additional" * extra
    scripted = assemble_story(spec, CompleteStoryDraft.model_validate(payload))
    speech = [b.text for c in scripted.chapters for b in c.narration_blocks]
    policy = LongFormVisualPolicy()
    draft = asyncio.run(MockLongFormVisualPlanner().plan(scripted, policy, []))
    planned, _ = materialize_visual_plan(scripted, draft, policy, authentic={})
    assert [b.text for c in planned.chapters for b in c.narration_blocks] == speech
    for chapter in planned.chapters:
        assert math.isclose(
            sum(b.duration for b in chapter.visual_beats), chapter.target_duration, abs_tol=1e-10
        )
    assert sum(round(c.target_duration * fps) for c in planned.chapters) == 210 * fps


def test_direction_with_uneven_section_count_starts_on_frame_grid():
    spec = fixture_spec(11)
    assert sum(round(c.target_duration * spec.brief.fps) for c in spec.chapters) == 5040
    assert all(
        math.isclose(c.target_duration * spec.brief.fps, round(c.target_duration * spec.brief.fps))
        for c in spec.chapters
    )
