from __future__ import annotations

import asyncio
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_semantic_variants import fixture

from autonomous_studio.domain.motion import MotionPlan
from autonomous_studio.domain.presentation import PRESENTATION_POLICY
from autonomous_studio.rendering.longform_motion import frame_for_shot, render_motion_silent
from autonomous_studio.rendering.presentation import feasible_presentations, render_presentation
from autonomous_studio.storage.repository import Repository
from autonomous_studio.workflow import Studio
from autonomous_studio.workflow.engine import load_brief
from autonomous_studio.workflow.presentation_selection import (
    apply_saved_presentations,
    select_presentations,
)


def make_plan(project_id, chapter, ids, family="concept_contrast", treatment="juxtaposition"):
    shots = []
    for i, beat in enumerate(ids):
        scene = fixture(family, treatment, False)
        scene.id = f"scene-{beat}"
        start = i * 14
        shots.append(
            {
                "id": beat,
                "kind": "semantic_diagram",
                "scene": scene.model_dump(),
                "start": start,
                "end": start + 14,
                "intent": "compare",
                "viewer_takeaway": "The approved spoken comparison",
                "why_this_template": "The approved relationship remains unchanged",
                "narration_block_ids": ["b1"],
                "claim_ids": ["c1"],
                "cues": [
                    {
                        "at_seconds": start + 1,
                        "narration_excerpt": "first concept",
                        "action": "reveal_step",
                        "step_index": 0,
                    },
                    {
                        "at_seconds": start + 8,
                        "narration_excerpt": "second concept",
                        "action": "reveal_step",
                        "step_index": 1,
                    },
                ],
            }
        )
    return MotionPlan.model_validate(
        {
            "project_id": project_id,
            "chapter_id": chapter,
            "comparison_name": "production-test",
            "width": 960,
            "height": 540,
            "fps": 24,
            "shots": shots,
        }
    )


def project_for(plans):
    return SimpleNamespace(
        id="123456abcdef",
        version=1,
        creation_settings={"longform_presentation_policy": PRESENTATION_POLICY},
        longform_presentation_selections={},
        spec=SimpleNamespace(
            closed_captions=True,
            brief=SimpleNamespace(width=960, height=540),
            chapters=[
                SimpleNamespace(
                    id=p.chapter_id, visual_beats=[SimpleNamespace(id=s.id) for s in p.shots]
                )
                for p in plans
            ],
        ),
    )


def test_variety_across_chapters_is_balanced_and_does_not_change_approved_scenes():
    p1 = make_plan("123456abcdef", "ch1", ["a", "b"])
    p2 = make_plan("123456abcdef", "ch2", ["c", "d", "e", "f"])
    project = project_for([p1, p2])
    first, _ = select_presentations(project, p1)
    second, _ = select_presentations(project, p2)
    choices = [s.presentation_variant for s in [*first.shots, *second.shots]]
    assert len(set(choices)) == 3
    assert all(a != b for a, b in zip(choices, choices[1:]))
    assert max(choices.count(c) for c in choices) - min(choices.count(c) for c in choices) <= 1
    assert [s.scene for s in first.shots] == [s.scene for s in p1.shots]
    assert [s.cues for s in first.shots] == [s.cues for s in p1.shots]
    reloaded = deepcopy(project)
    repeated, report = select_presentations(reloaded, p2)
    assert repeated == second
    assert all(x["reused"] for x in report["selections"])


def test_one_layout_failure_uses_another_without_rewriting_or_ai_calls(monkeypatch):
    from autonomous_studio.rendering import presentation

    original = presentation.validate_presentation

    def reject_one(scene, variant, **kwargs):
        if variant == "editorial_columns":
            raise ValueError("fixture layout cannot fit")
        return original(scene, variant, **kwargs)

    monkeypatch.setattr(presentation, "validate_presentation", reject_one)
    plan = make_plan("123456abcdef", "ch1", ["a", "b", "c"])
    selected, report = select_presentations(project_for([plan]), plan)
    assert all(s.presentation_variant != "editorial_columns" for s in selected.shots)
    assert all("editorial_columns" in r["rejected"] for r in report["selections"])
    monkeypatch.setattr(
        presentation,
        "validate_presentation",
        lambda *a, **k: (_ for _ in ()).throw(ValueError("no fit")),
    )
    with pytest.raises(ValueError, match="No readable presentation"):
        select_presentations(project_for([plan]), plan)


def test_old_project_stays_original_unknown_treatment_stays_original_and_bad_variant_rejected():
    plan = make_plan("123456abcdef", "ch1", ["a"])
    project = project_for([plan])
    project.creation_settings = {}
    selected, report = select_presentations(project, plan)
    assert selected == plan and not report["selections"]
    assert apply_saved_presentations(project, plan) == plan
    scene = fixture("concept_contrast", "juxtaposition", False)
    with pytest.raises(ValueError, match="Unsupported presentation"):
        render_presentation(scene, 12, "not-a-variant")
    project.creation_settings["longform_presentation_policy"] = PRESENTATION_POLICY
    with pytest.raises(ValueError, match="prepare scenes first"):
        apply_saved_presentations(project, plan)


def test_subtitle_preflight_excludes_original_mosaic_but_keeps_both_new_layouts():
    scene = fixture("synthesis", "mosaic", True)
    candidates, rejected = feasible_presentations(scene, size=(960, 540), captions=True)
    assert "original" in rejected
    assert set(candidates) == {"staggered_tiles", "spotlight_stack"}


def test_selection_survives_repository_restart_and_changes_cache_key(tmp_path):
    from autonomous_studio.rendering.longform import chapter_input_hash

    studio = Studio(tmp_path)
    brief = load_brief(Path(__file__).resolve().parents[1] / "examples/longform-pilot.yaml")
    project = studio.create(brief)
    project = asyncio.run(studio.run(project.id))
    chapter = project.spec.chapters[0]
    plan = make_plan(project.id, chapter.id, ["a"])
    project.creation_settings["longform_presentation_policy"] = PRESENTATION_POLICY
    selected, _ = select_presentations(project, plan)
    studio.repo.save(project, "test_presentations_saved", {})
    reloaded = Repository(tmp_path).load(project.id)
    assert apply_saved_presentations(reloaded, plan) == selected
    reloaded.longform_media = {}
    reloaded.longform_voices = {}
    chapter.visual_beats = []
    chapter.narration_blocks = []
    before = chapter_input_hash(reloaded, chapter, None)
    current = reloaded.longform_presentation_selections[chapter.id]["a"]
    current.variant = (
        "editorial_columns" if current.variant != "editorial_columns" else "stacked_bands"
    )
    assert chapter_input_hash(reloaded, chapter, None) != before
    reloaded.spec.closed_captions = not reloaded.spec.closed_captions
    with pytest.raises(ValueError, match="prepare scenes first"):
        apply_saved_presentations(reloaded, plan)


@pytest.mark.parametrize("captions", [False, True])
def test_production_dispatch_and_encoded_clip_respect_saved_variant(tmp_path, captions):
    from autonomous_studio.rendering.ffmpeg import FFmpeg

    plan = make_plan("123456abcdef", "ch1", ["a"])
    scene = fixture("concept_contrast", "juxtaposition", False)
    # Short encoding proof, all reveals inside the short clip.
    scene.duration = 3
    scene.left.at, scene.right.at = 0.1, 1.2
    shot = plan.shots[0]
    shot.scene, shot.end, shot.presentation_variant = scene.model_dump(), 3, "stacked_bands"
    data = {**shot.model_dump(), "_semantic_scene": scene}
    assert (
        frame_for_shot(data, 2, (960, 540), {}).tobytes()
        == render_presentation(scene, 2, "stacked_bands").tobytes()
    )
    srt = tmp_path / "captions.srt"
    srt.write_text(
        "1\n00:00:00,100 --> 00:00:02,900\n"
        "A longer subtitle tests the reserved space while the two concepts appear "
        "with the original reveal order and timing.\n",
        encoding="utf-8",
    )
    output = tmp_path / f"variant-captions-{captions}.mp4"
    render_motion_silent(None, None, plan, output, captions_path=srt if captions else None)
    qa = FFmpeg().inspect(output)
    assert qa["decodable"] and qa["width"] == 960 and abs(qa["duration"] - 3) < 0.1


def test_new_longform_topics_enable_variety_without_applying_it_to_shorts(tmp_path):
    from autonomous_studio.config import Settings

    studio = Studio(tmp_path, settings=Settings())
    longform = studio.create_longform_topic("A new unrelated documentary topic")
    assert longform.creation_settings["longform_presentation_policy"] == PRESENTATION_POLICY
    short = studio.create_topic("A new unrelated short topic")
    assert "longform_presentation_policy" not in short.creation_settings


def test_semantic_stage_saves_layout_before_render_and_reuses_without_another_call(
    tmp_path, monkeypatch
):
    from autonomous_studio.domain.semantic import SemanticDecisionBatch
    from autonomous_studio.workflow import longform_production, visual_reveal_timing

    plan = make_plan("123456abcdef", "ch1", ["a"])
    project = project_for([plan])
    project.pipeline, project.artifacts = "live", []
    project.longform_semantic_decisions, project.longform_semantic_hashes = {}, {}
    project.longform_semantic_models, project.longform_word_timings = {}, {}
    project.live_models, project.longform_voices = {}, {}
    project.spec.brief.fps = 24
    project.spec.chapters[0].narration_blocks = []
    project.spec.chapters[0].model_dump = lambda **_: {}
    project.model_dump = lambda **_: {}
    project.current_artifacts = lambda: project.artifacts
    monkeypatch.setattr(longform_production, "narration_windows", lambda *_: [])
    monkeypatch.setattr(longform_production, "plan_motion_chapter", lambda *a, **k: (plan, {}))
    monkeypatch.setattr(longform_production, "semantic_input_hash", lambda *a, **k: "stable-input")
    monkeypatch.setattr(longform_production, "validate_decision_inputs", lambda *a, **k: None)
    monkeypatch.setattr(
        longform_production, "apply_semantic_decisions", lambda *a, **k: (plan, {"applied": 1})
    )
    monkeypatch.setattr(
        visual_reveal_timing, "validate_measured_reveal_tails", lambda *a, **k: None
    )

    class Repo:
        saves = []

        def attempt_dir(self, *_):
            return tmp_path

        def artifact(self, project, path, role):
            return SimpleNamespace(role=role)

        def save(self, project, *_):
            self.saves.append(deepcopy(project.longform_presentation_selections))

    class Director:
        calls = 0

        async def propose(self, *_):
            self.calls += 1
            return SemanticDecisionBatch(chapter_id="ch1", decisions=[])

    repo, director = Repo(), Director()
    studio = SimpleNamespace(repo=repo, longform_semantic_director=director)
    asyncio.run(longform_production.prepare_longform_semantic_decisions(studio, project))
    first = deepcopy(project.longform_presentation_selections)
    asyncio.run(longform_production.prepare_longform_semantic_decisions(studio, project))
    assert director.calls == 1
    assert len(repo.saves) == 1 and repo.saves[0] == first
    assert project.longform_presentation_selections == first
    assert (tmp_path / "presentation-selection-report.json").is_file()
    assert (tmp_path / "motion-plan.json").is_file()
