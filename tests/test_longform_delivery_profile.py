"""Delivery metadata is isolated from approved words, Shorts and legacy audio."""

import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_longform_story_first import (
    FakeClient,
    audit_payload,
    fixture_story,
    script_replies,
)

from autonomous_studio.audio.delivery import (
    gemini_delivery_profile,
    new_longform_delivery_profile,
)
from autonomous_studio.config import Settings
from autonomous_studio.domain.models import NarrationBlock, VoiceSegment
from autonomous_studio.providers.gemini_tts import gemini_cache_path, gemini_speech_payload
from autonomous_studio.providers.longform import OpenAILongFormDirector
from autonomous_studio.providers.mock import tone
from autonomous_studio.workflow import Studio
from autonomous_studio.workflow.longform_production import _voice_signature, prepare_longform_audio


def new_project(tmp_path):
    studio = Studio(tmp_path, settings=Settings(api_key="test", gemini_api_key="test"))
    return studio, studio.create_longform_topic("How a seed becomes a tree")


def test_profile_is_snapshotted_only_on_new_longform_projects(tmp_path):
    studio, project = new_project(tmp_path)
    saved = studio.repo.load(project.id)
    expected = new_longform_delivery_profile()
    assert saved.creation_settings["longform_delivery_profile"] == expected
    # Each factory result is a new dictionary, not a mutable global shared by projects.
    fresh = new_longform_delivery_profile()
    fresh["style"] = "A different future default"
    assert studio.repo.load(project.id).creation_settings["longform_delivery_profile"] == expected
    short = studio.create_topic("A short topic", duration=55, production_mode="full")
    assert "longform_delivery_profile" not in short.creation_settings
    assert gemini_delivery_profile(short) is None
    # Even an accidentally supplied profile cannot change Shorts delivery.
    short.creation_settings["longform_delivery_profile"] = expected
    assert gemini_delivery_profile(short) is None


def test_legacy_project_has_no_implicit_profile_and_preserves_old_signature(tmp_path):
    _, project = new_project(tmp_path)
    project.creation_settings.pop("longform_delivery_profile")
    block = NarrationBlock(id="b1", text="A seed can become a tree.", estimated_duration=3)
    expected = {
        "text": block.text,
        "direction": block.delivery_direction,
        "voice": project.spec.brief.voice.model_dump(mode="json"),
        "model": project.live_models["longform_tts_model"],
        "fresh_media_epoch": project.creation_settings.get("fresh_media_epoch"),
    }
    signature = hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
    assert gemini_delivery_profile(project) is None
    assert _voice_signature(project, block) == signature


def test_delivery_profile_changes_metadata_and_audio_identity_not_words(tmp_path):
    _, project = new_project(tmp_path)
    words = "It grows slowly: roots first, then leaves. Why does that matter?"
    block = NarrationBlock(id="b1", text=words, estimated_duration=5)
    segment = VoiceSegment(shot_id=block.id, spoken_text=words, estimated_duration=5)
    voice = project.spec.brief.voice
    profile = gemini_delivery_profile(project)
    before = gemini_speech_payload(project.live_models["longform_tts_model"], segment, voice)
    after = gemini_speech_payload(
        project.live_models["longform_tts_model"], segment, voice, delivery_profile=profile
    )
    old_style = (
        f"{voice.style}. {segment.delivery_direction}. "
        "One consistent documentary narrator across adjoining clips. "
        "Speak naturally with meaningful emphasis and room to absorb important ideas; "
        "do not rush or add, omit, or paraphrase words. "
        f"Language: {voice.language}."
    )
    assert before["input"][0]["content"][0]["annotations"][0]["style"] == old_style
    assert before["input"][0]["content"][0]["text"] == words
    assert after["input"][0]["content"][0]["text"] == words == block.text
    assert after["generation_config"] == before["generation_config"]
    assert gemini_cache_path(Path("cache"), before) != gemini_cache_path(Path("cache"), after)
    first = _voice_signature(project, block)
    project.creation_settings["longform_delivery_profile"]["style"] += " Emphasize the discovery."
    assert _voice_signature(project, block) != first
    unchanged = _voice_signature(project, block)
    project.live_models["director_model"] = "an-unrelated-writing-model"
    assert _voice_signature(project, block) == unchanged


def test_gemini_profile_does_not_change_openai_voice_identity(tmp_path):
    _, project = new_project(tmp_path)
    project.spec.brief.voice.provider = "openai"
    block = NarrationBlock(id="b1", text="A clear idea.", estimated_duration=2)
    before = _voice_signature(project, block)
    project.creation_settings["longform_delivery_profile"]["style"] = "Different Gemini direction"
    assert gemini_delivery_profile(project) is None
    assert _voice_signature(project, block) == before


@pytest.mark.parametrize("receipt_present", [False, True])
def test_gemini_reservation_and_synthesis_use_same_profile_payload(tmp_path, receipt_present):
    studio, project = new_project(tmp_path)
    _, _, _, scripted = fixture_story()
    project.spec.chapters = scripted.chapters[:1]
    project.spec.chapters[0].narration_blocks = project.spec.chapters[0].narration_blocks[:1]
    project.longform_visual_plan = SimpleNamespace()
    output = studio.repo.project_dir(project.id) / "audio" / f"v{project.version:03d}"
    output.mkdir(parents=True)
    music = output / "music.wav"
    tone(music, 0.2, "music")
    project.longform_music = studio.repo.artifact(project, music, "longform_music")
    cache = tmp_path / "voice-cache"
    cache.mkdir()
    studio.live_client = SimpleNamespace(settings=studio.settings, cache=cache)
    block = project.spec.chapters[0].narration_blocks[0]
    segment = VoiceSegment(
        shot_id=block.id, spoken_text=block.text, estimated_duration=block.estimated_duration,
        delivery_direction=block.delivery_direction,
    )
    payload = gemini_speech_payload(
        project.live_models["longform_tts_model"], segment, project.spec.brief.voice,
        delivery_profile=gemini_delivery_profile(project),
    )
    receipt = gemini_cache_path(cache, payload, project.creation_settings.get("fresh_media_epoch"))
    if receipt_present:
        receipt.write_bytes(b"existing receipt")
    (output / f"{block.id}.job.json").write_text("{}", encoding="utf-8")

    class ReachedSynthesis(Exception):
        pass

    class RecordingVoice:
        async def synthesize(self, *_args):
            raise ReachedSynthesis

    studio.voice = RecordingVoice()
    expected = ReachedSynthesis if receipt_present else ValueError
    with pytest.raises(expected):
        asyncio.run(prepare_longform_audio(studio, project))


def test_cognitive_pacing_is_an_advisory_warning_without_extra_calls():
    _, _, treatment, scripted = fixture_story()
    audit = audit_payload()
    audit["editorial_review"]["narrative_momentum"] = {
        "status": "error", "finding": "Several conceptual distinctions arrive before an example.",
        "chapter_ids": [treatment.chapters[0].id],
    }
    client = FakeClient([*script_replies(scripted), audit])
    _, report = asyncio.run(OpenAILongFormDirector(client).write_script(treatment, []))
    assert report.passed
    assert report.editorial_review.narrative_momentum.status == "warning"
    assert len(client.calls) == len(treatment.chapters) + 1
    assert all(call[0] == "gpt-6.1-sol" for call in client.calls[:-1])
    assert client.calls[-1][0] == "gpt-6-luna"
