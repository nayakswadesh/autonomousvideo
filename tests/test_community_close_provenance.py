"""Exempt the approved audience close, not factual scenes or unknown provenance."""

import json
from copy import deepcopy

import pytest

from autonomous_studio.audio.alignment import estimated_words
from autonomous_studio.domain.motion import MotionPlan, validate_motion_plan
from autonomous_studio.domain.semantic import SemanticDecision, SemanticDecisionBatch
from autonomous_studio.workflow.semantic_integration import (
    apply_semantic_decisions,
    validate_decision_inputs,
)
from autonomous_studio.workflow.semantic_scene_contract import build_scene_contract


def fixture():
    speech = "Which change surprised you? Tell us in the comments."
    project = {
        "id": "example",
        "spec": {
            "chapters": [
                {
                    "id": "ch1",
                    "target_duration": 4,
                    "narration_blocks": [{"id": "b1", "text": speech, "claim_ids": []}],
                    "evidence_claim_ids": ["c1"],
                    "visual_beats": [
                        {
                            "id": "close",
                            "visual_type": "outro",
                            "design_family": "editorial_close",
                            "design_treatment": "community_close",
                            "narration_block_ids": ["b1"],
                            "claim_ids": [],
                        }
                    ],
                }
            ]
        },
        "longform_media": {},
    }
    plan = {
        "schema_version": 1,
        "project_id": "example",
        "chapter_id": "ch1",
        "comparison_name": "closing-test",
        "width": 960,
        "height": 540,
        "fps": 24,
        "shots": [
            {
                "id": "close",
                "kind": "fact_reveal",
                "intent": "establish",
                "start": 0,
                "end": 4,
                "viewer_takeaway": "Invite audience responses.",
                "why_this_template": "Timing scaffold for the approved family.",
                "narration_block_ids": ["b1"],
                "claim_ids": [],
                "line_1": "Which change surprised you?",
                "cues": [
                    {
                        "at_seconds": 0.1,
                        "narration_excerpt": "Which change surprised you",
                        "action": "show_line_1",
                    }
                ],
            }
        ],
    }
    return project, plan, [{"block_id": "b1", "start": 0, "end": 4}]


def test_approved_community_close_timing_scaffold_needs_no_claim():
    project, plan, windows = fixture()
    before = deepcopy(project)
    validate_motion_plan(MotionPlan.model_validate(plan), project, windows)
    assert project == before
    assert plan["shots"][0]["claim_ids"] == []


@pytest.mark.parametrize(
    "change",
    [
        "other_treatment",
        "other_family",
        "missing_beat",
        "different_beat",
        "factual_block",
        "factual_beat",
    ],
)
def test_exemption_cannot_hide_factual_or_unapproved_shots(change):
    project, plan, windows = fixture()
    chapter = project["spec"]["chapters"][0]
    if change == "other_treatment":
        chapter["visual_beats"][0]["design_treatment"] = "recap_grid"
    elif change == "other_family":
        chapter["visual_beats"][0]["design_family"] = "concept_contrast"
    elif change == "missing_beat":
        chapter["visual_beats"] = []
    elif change == "different_beat":
        chapter["visual_beats"][0]["id"] = "other"
    elif change == "factual_block":
        chapter["narration_blocks"][0]["claim_ids"] = ["c1"]
    else:
        chapter["visual_beats"][0]["claim_ids"] = ["c1"]
    with pytest.raises(ValueError, match="needs claim IDs"):
        validate_motion_plan(MotionPlan.model_validate(plan), project, windows)


def test_community_close_still_rejects_unknown_claims():
    project, plan, windows = fixture()
    plan["shots"][0]["claim_ids"] = ["invented"]
    with pytest.raises(ValueError, match="Unknown claim"):
        validate_motion_plan(MotionPlan.model_validate(plan), project, windows)


def test_compiled_community_close_retains_the_same_narrow_exemption():
    project, plan, windows = fixture()
    shot = plan["shots"][0]
    shot.pop("line_1")
    shot.update(
        kind="semantic_diagram",
        scene={
            "id": "close",
            "topic": "A changing animal",
            "title": "Your response",
            "duration": 4,
            "family": "editorial_close",
            "treatment": "community_close",
            "narration": project["spec"]["chapters"][0]["narration_blocks"][0]["text"],
            "actions": [
                {
                    "role": "comment",
                    "label": "Tell us in the comments",
                    "anchor": "Which change surprised you",
                    "at": 0.1,
                }
            ],
        },
        cues=[
            {
                "at_seconds": 0.1,
                "narration_excerpt": "Which change surprised you",
                "action": "reveal_step",
                "step_index": 0,
            }
        ],
    )
    validate_motion_plan(MotionPlan.model_validate(plan), project, windows)
    shot["scene"]["treatment"] = "recap_grid"
    with pytest.raises(ValueError, match="needs claim IDs"):
        validate_motion_plan(MotionPlan.model_validate(plan), project, windows)


def semantic_fixture():
    project, plan, windows = fixture()
    windows[0]["words"] = estimated_words(
        project["spec"]["chapters"][0]["narration_blocks"][0]["text"],
        4,
    )
    beat = project["spec"]["chapters"][0]["visual_beats"][0]
    beat.update(
        screen_title="Your response",
        overlay_text=["Which change surprised you?"],
        overlay_anchors=["Which change surprised you"],
        screen_blueprint={
            "supporting_copy": [""],
            "special_copy": {},
            "community_roles": ["comment"],
            "graphic_intents": [
                {"mode": "none", "subject": "", "state": "", "visual_change": "none"}
            ],
        },
    )
    contract = build_scene_contract(beat, "editorial_close", "community_close")
    scene = contract.assemble(
        {"actions": [{}]},
        beat=beat,
        narration=project["spec"]["chapters"][0]["narration_blocks"][0]["text"],
        topic="A changing animal",
        duration=4,
    )
    scene["actions"][0]["at"] = 0.1
    batch = SemanticDecisionBatch(
        schema_version=2,
        chapter_id="ch1",
        decisions=[
            SemanticDecision(
                beat_id="close",
                mode="diagram",
                scene_json=json.dumps(scene),
                chosen_because="Preserve the approved audience invitation.",
                rejected_alternative="No scientific claim is made in this audience close.",
            ),
        ],
    )
    return project, MotionPlan.model_validate(plan), windows, batch


def test_uncited_close_passes_full_semantic_input_and_motion_compilation():
    project, base, windows, batch = semantic_fixture()
    before = deepcopy(project)
    result, report = apply_semantic_decisions(project, "ch1", base, windows, batch)
    assert report["applied"] == 1
    assert result.shots[0].kind == "semantic_diagram"
    assert result.shots[0].claim_ids == []
    assert project == before


@pytest.mark.parametrize("changed", ["narration", "label"])
def test_uncited_scene_must_still_preserve_approved_speech_and_labels(changed):
    project, base, _, batch = semantic_fixture()
    scene = json.loads(batch.decisions[0].scene_json)
    if changed == "narration":
        scene["narration"] += " An unapproved sentence."
        error = "changed approved narration"
    else:
        scene["actions"][0]["label"] = "A different question"
        error = "changed approved reveal copy"
    batch.decisions[0].scene_json = json.dumps(scene)
    with pytest.raises(ValueError, match=error):
        validate_decision_inputs(project, "ch1", batch, base)
