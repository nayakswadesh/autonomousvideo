"""Exempt the approved audience close, not factual scenes or unknown provenance."""

from copy import deepcopy

import pytest

from autonomous_studio.domain.motion import MotionPlan, validate_motion_plan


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
