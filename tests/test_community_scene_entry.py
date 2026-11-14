from autonomous_studio.audio.alignment import estimated_words, phrase_start, tokens
from autonomous_studio.domain.models import LongFormChapter
from autonomous_studio.rendering.semantic_diagrams import EditorialCloseScene
from autonomous_studio.workflow.motion_planning import plan_motion_chapter
from autonomous_studio.workflow.semantic_integration import (
    align_scene_to_measured_speech,
    normalize_scene_time_placeholders,
)
from autonomous_studio.workflow.semantic_scene_contract import build_scene_contract
from autonomous_studio.workflow.spoken_units import chapter_units, combined_speech


def test_closing_choices_enter_before_later_question_anchor_and_align_in_order():
    speech = (
        "That explains the discovery. Dinosaurs or insects—which surprised you more? "
        "Tell us in the comments. Like this video. Share with a friend. Subscribe for more."
    )
    chapter = LongFormChapter(
        id="ch1", order=1, title="A discovery", purpose="Explain the discovery",
        question="What changed?", reveal="The result matters.", target_duration=20,
        spoken_unit_version=2,
        narration_blocks=[{"id": "b1", "text": speech, "estimated_duration": 20}],
    ).model_dump(mode="json")
    units = chapter_units(chapter)
    chapter["evidence_claim_ids"] = ["c1"]
    opening = {
        "id": "opening", "start": 0, "duration": 4,
        "spoken_unit_ids": [units[0]["id"]], "narration_block_ids": ["b1"],
        "visual_type": "generated_image", "purpose": "Show the discovery",
        "asset_ref": "image", "narration_anchor": "That explains the discovery",
        "overlay_text": [], "overlay_anchors": [], "claim_ids": [],
    }
    close = {
        "id": "close", "start": 4, "duration": 16,
        "spoken_unit_ids": [unit["id"] for unit in units[1:]],
        "narration_block_ids": ["b1"], "visual_type": "outro",
        "purpose": "Invite a response", "asset_ref": "close_asset",
        "narration_anchor": "which surprised you more?",
        "design_family": "editorial_close", "design_treatment": "community_close",
        "screen_title": "Which surprised you more?",
        "overlay_text": ["Which surprised you more?", "Like", "Share", "Subscribe"],
        "overlay_anchors": [
            "which surprised you more?", "Like this video",
            "Share with a friend", "Subscribe for more",
        ],
        "claim_ids": [],
        "screen_blueprint": {
            "supporting_copy": [""] * 4,
            "graphic_intents": [
                {"mode": "none", "subject": "", "state": "", "visual_change": "none"}
                for _ in range(4)
            ],
            "community_roles": ["comment", "like", "share", "subscribe"],
            "community_options": ["Dinosaurs", "insects"],
            "special_copy": {}, "end_screen_side": "right",
        },
    }
    chapter["visual_beats"] = [opening, close]
    project = {
        "id": "fixture", "spec": {"chapters": [chapter]},
        "longform_visual_plan": {"assets": [
            {"id": "image", "kind": "generated_image"},
            {"id": "close_asset", "kind": "code_rendered"},
        ]},
        "longform_media": {"image": {}, "close_asset": {}},
    }
    # Match ASR's separate word timestamps across the em dash in the real failure.
    words = estimated_words(" ".join(tokens(speech)), 20)
    window = {"block_id": "b1", "start": 0, "end": 20, "words": words}
    plan, _ = plan_motion_chapter(project, "ch1", [window], family_first=True)
    shot = plan.shots[-1]
    assert abs(shot.start - phrase_start(speech, "Dinosaurs", words)) < 0.001
    assert plan.shots[0].end == shot.start
    block, combined = combined_speech(chapter, close, {"b1": window})
    contract = build_scene_contract(close, "editorial_close", "community_close")
    data = contract.assemble(
        {"actions": [{}, {}, {}, {}]}, beat=close, narration=block["text"],
        topic="A discovery", duration=shot.end - shot.start,
    )
    scene = EditorialCloseScene.model_validate(
        normalize_scene_time_placeholders(data, shot.end - shot.start)
    )
    aligned, _ = align_scene_to_measured_speech(
        scene, block["text"], combined, shot.start, shot.end
    )
    assert 0 < aligned.response_option_ats[0] < aligned.response_option_ats[1]
    assert aligned.response_option_ats[-1] < aligned.actions[0].at
