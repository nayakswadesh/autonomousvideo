"""New presentation snapshots preserve old renders and approved spoken words."""

from types import SimpleNamespace

from PIL import Image, ImageDraw
from test_motion_planning import _fixture

from autonomous_studio.domain.models import VoiceSegment, VoiceSpec
from autonomous_studio.domain.motion import CameraMove
from autonomous_studio.providers.gemini_tts import gemini_cache_path, gemini_speech_payload
from autonomous_studio.rendering.longform_motion import _opening_headline, render_motion_thumbnail
from autonomous_studio.workflow.motion_planning import plan_motion_chapter


def test_new_project_snapshot_reaches_motion_but_legacy_layout_stays_legacy():
    project, windows = _fixture()
    project["longform_visual_plan"]["assets"][0].update(
        prompt="Contemporary editorial illustration of a mineral",
        direction={"overlay_safe_region": "right", "focal_placement": "left"},
    )
    project["longform_visual_plan"]["assets"][2]["prompt"] = (
        "Contemporary editorial illustration of a closed book"
    )
    project["spec"]["chapters"][0]["visual_beats"][0].update(
        hook_headline="WHAT CHANGES?", thumbnail_headline="A SURPRISING CHANGE"
    )
    legacy, _ = plan_motion_chapter(project, "ch1", windows, family_first=True)
    assert legacy.shots[0].headline_layout == "legacy"
    project["creation_settings"] = {"opening_composition_policy": "subject-safe-v1"}
    updated, _ = plan_motion_chapter(project, "ch1", windows, family_first=True)
    assert updated.shots[0].headline_layout == "subject_safe"
    assert updated.shots[0].text_zone == "upper_right"


def test_headline_uses_reserved_side_without_obscuring_opposite_subject():
    source = Image.new("RGB", (1280, 720), "#eef0dd")
    ImageDraw.Draw(source).ellipse((70, 210, 440, 580), fill="#29a766")
    rendered = _opening_headline(
        source.copy(), "WHAT HAPPENS INSIDE?", text_zone="middle_right", subject_safe=True
    )
    assert rendered.crop((0, 0, 570, 720)).tobytes() == source.crop((0, 0, 570, 720)).tobytes()
    right = (670, 0, 1280, 720)
    assert rendered.crop(right).tobytes() != source.crop(right).tobytes()


def test_new_thumbnail_does_not_inherit_video_zoom(tmp_path):
    source_path = tmp_path / "source.png"
    source = Image.new("RGB", (1280, 720), "#eef0dd")
    ImageDraw.Draw(source).rectangle((0, 400, 100, 650), fill="#29a766")
    source.save(source_path)
    clean = SimpleNamespace(provenance=SimpleNamespace(asset_id="image-1"))
    project = SimpleNamespace(
        creation_settings={"opening_composition_policy": "subject-safe-v1"},
        longform_media={"image-1": object()},
        current_artifacts=lambda role: [clean] if role == "longform_visual_clean" else [],
    )
    repo = SimpleNamespace(verify=lambda *_: source_path)
    shot = CameraMove(
        id="opening", kind="camera", intent="establish", start=0, end=8,
        viewer_takeaway="A small subject changes", why_this_template="A visible subject",
        narration_block_ids=["block-1"], asset_ref="image-1",
        cues=[{"action": "start_move", "at_seconds": 0, "duration_seconds": 0.4,
               "narration_excerpt": "A small subject"}],
        zoom_start=1.5, zoom_end=1.6, text_zone="middle_right",
        hook_headline="WHAT CHANGES?", thumbnail_headline="WHAT HAPPENS INSIDE?",
    )
    output = tmp_path / "thumbnail.png"
    assert render_motion_thumbnail(repo, project, SimpleNamespace(shots=[shot]), output)
    with Image.open(output) as rendered:
        assert rendered.size == (1280, 720)
        assert rendered.getpixel((30, 500)) == (41, 167, 102)


def test_new_delivery_metadata_is_concise_and_cache_tracks_voice_and_direction(tmp_path):
    segment = VoiceSegment(
        shot_id="one", spoken_text="The result was different.", estimated_duration=3,
        delivery_direction="Stress 'different', then let the result settle",
    )
    voice = VoiceSpec(provider="gemini", voice_id="Aoede")
    profile = {"name": "conversational-explainer-v2", "style": "One warm, steady narrator."}
    payload = gemini_speech_payload("gemini-3.8-flash-tts", segment, voice,
                                    delivery_profile=profile)
    content = payload["input"][0]["content"][0]
    assert content["text"] == segment.spoken_text
    assert content["annotations"][0]["style"].count(profile["style"]) == 1
    assert segment.delivery_direction in content["annotations"][0]["style"]
    assert "One consistent documentary narrator" not in content["annotations"][0]["style"]
    original = gemini_cache_path(tmp_path, payload)
    changed_voice = gemini_speech_payload(
        "gemini-3.8-flash-tts", segment, voice.model_copy(update={"voice_id": "Gacrux"}),
        delivery_profile=profile,
    )
    changed_notes = gemini_speech_payload(
        "gemini-3.8-flash-tts", segment.model_copy(update={"delivery_direction": "Neutral"}),
        voice, delivery_profile=profile,
    )
    assert original != gemini_cache_path(tmp_path, changed_voice)
    assert original != gemini_cache_path(tmp_path, changed_notes)
    legacy = gemini_speech_payload("gemini-3.8-flash-tts", segment, voice)
    assert "One consistent documentary narrator" in (
        legacy["input"][0]["content"][0]["annotations"][0]["style"]
    )
