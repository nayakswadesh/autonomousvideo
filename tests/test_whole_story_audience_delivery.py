"""Offline request contracts for orientation, honest promises and selective delivery."""

import asyncio
from copy import deepcopy

import pytest
from test_longform_delivery_profile import new_project
from test_whole_story_writing import (
    Client,
    audit_payload,
    direction_payload,
    fixture_spec,
    script_payload,
)

from autonomous_studio.audio.delivery import (
    gemini_delivery_profile,
    new_longform_delivery_profile,
)
from autonomous_studio.domain.models import NarrationBlock, VoiceSegment
from autonomous_studio.providers.gemini_tts import gemini_cache_path, gemini_speech_payload
from autonomous_studio.providers.longform import MockLongFormResearch, OpenAILongFormDirector
from autonomous_studio.providers.whole_story import (
    AUDIENCE_ORIENTATION,
    BLOCK_DELIVERY,
    OPENING_PROMISE,
)
from autonomous_studio.workflow.longform_production import _voice_signature


@pytest.mark.parametrize(
    "topic",
    [
        "How cities move water: follow one neighborhood pump",
        "How error correction recovers a damaged message",
        "How a port changed as trade routes shifted over centuries",
        "Why a familiar kitchen kettle boils",
    ],
)
def test_existing_direction_and_script_requests_carry_generic_guidance(topic):
    spec = fixture_spec(1)
    spec.brief.topic = topic
    plan = asyncio.run(MockLongFormResearch().plan(spec.brief))
    client = Client([direction_payload(1), script_payload(spec), audit_payload()])
    director = OpenAILongFormDirector(client)
    asyncio.run(director.develop_treatment(spec.brief, plan, [], story_contract_version=3))
    _, report = asyncio.run(director.write_script(spec, []))

    # The existing direction, whole-story writing and audit calls, with approved routing.
    assert len(client.calls) == 3
    assert [call[0] for call in client.calls] == [
        client.settings.story_model,
        client.settings.story_model,
        client.settings.continuity_model,
    ]
    assert report.passed
    for _, prompt, _ in client.calls[:2]:
        assert topic in prompt
        assert AUDIENCE_ORIENTATION in prompt
        assert OPENING_PROMISE in prompt
    assert BLOCK_DELIVERY in client.calls[1][1]
    assert BLOCK_DELIVERY not in client.calls[0][1]
    guidance = AUDIENCE_ORIENTATION + OPENING_PROMISE + BLOCK_DELIVERY
    for project_term in ("monarch", "milkweed", "chrysalis"):
        assert project_term not in guidance.lower()


def test_clarity_warning_does_not_redraft_or_change_approved_direction():
    spec = fixture_spec(1)
    spec.narrative.opening_exact = True
    before = spec.model_dump(mode="json")
    payload = script_payload(spec)
    payload["opening_sentence"] = spec.narrative.hook
    payload["sections"][0]["narration_blocks"][0]["text"] = (
        spec.narrative.hook + " The connection follows."
    )
    audit = audit_payload()
    audit["editorial_review"]["newcomer_clarity"].update(
        status="error",
        finding="The example needs context and its connection to the topic is unclear.",
        chapter_ids=["ch1"],
    )
    client = Client([payload, audit])
    result, report = asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert report.passed
    assert report.editorial_review.newcomer_clarity.status == "warning"
    assert len(client.calls) == 2
    assert not client.rejections
    assert result.narrative.hook == spec.narrative.hook
    assert spec.model_dump(mode="json") == before


def test_block_notes_reach_metadata_and_cache_without_changing_script_words(tmp_path):
    _, project = new_project(tmp_path)
    spec = fixture_spec(1)
    payload = script_payload(spec)
    draft_block = payload["sections"][0]["narration_blocks"][0]
    draft_block["delivery_direction"] = "Emphasize 'before you notice'; let the contrast settle."
    client = Client([payload, audit_payload()])
    result, _ = asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    block = result.chapters[0].narration_blocks[0]
    segment = VoiceSegment(
        shot_id=block.id, spoken_text=block.text,
        estimated_duration=block.estimated_duration,
        delivery_direction=block.delivery_direction,
    )
    model = project.live_models["longform_tts_model"]
    voice = project.spec.brief.voice
    request = gemini_speech_payload(
        model, segment, voice, delivery_profile=gemini_delivery_profile(project),
    )
    content = request["input"][0]["content"][0]
    assert content["text"] == block.text == draft_block["text"]
    assert block.delivery_direction in content["annotations"][0]["style"]
    assert block.delivery_direction not in content["text"]
    assert result.narrative.hook == payload["opening_sentence"]
    segment.delivery_direction = "Neutral conversational delivery."
    changed = gemini_speech_payload(
        model, segment, voice, delivery_profile=gemini_delivery_profile(project),
    )
    assert gemini_cache_path(tmp_path, changed) != gemini_cache_path(tmp_path, request)


def test_future_v2_profile_does_not_replace_saved_v1_snapshot(tmp_path):
    studio, project = new_project(tmp_path)
    legacy = {
        "name": "conversational-explainer",
        "style": (
            "Explain the story to an interested newcomer in an unhurried, conversational "
            "voice. Vary cadence naturally: move lightly through connective phrases, "
            "articulate unfamiliar terms and consequential statements deliberately, and "
            "let a completed insight settle. Use selective emphasis and natural sentence "
            "endings, not constant dramatic stress or a uniformly slow recital. Keep the "
            "same narrator identity and comfortable pitch across blocks. Do not add "
            "theatrical breaths, filler or exaggerated suspense."
        ),
    }
    project.creation_settings["longform_delivery_profile"] = deepcopy(legacy)
    studio.repo.save(project, "fixture", {})
    block = NarrationBlock(id="b1", text="The explanation follows.", estimated_duration=2)
    segment = VoiceSegment(shot_id=block.id, spoken_text=block.text, estimated_duration=2)

    def request(saved):
        return gemini_speech_payload(
            saved.live_models["longform_tts_model"], segment, saved.spec.brief.voice,
            delivery_profile=gemini_delivery_profile(saved),
        )

    old_request = request(project)
    old_signature = _voice_signature(project, block)
    future = studio.create_longform_topic("How messages travel")
    assert future.creation_settings["longform_delivery_profile"] == new_longform_delivery_profile()
    assert new_longform_delivery_profile()["name"] == "conversational-explainer-v2"
    saved = studio.repo.load(project.id)
    assert gemini_delivery_profile(saved) == legacy
    assert request(saved) == old_request
    assert _voice_signature(saved, block) == old_signature
    assert gemini_cache_path(tmp_path, request(saved)) == gemini_cache_path(tmp_path, old_request)
    assert gemini_cache_path(tmp_path, request(future)) != gemini_cache_path(tmp_path, old_request)
