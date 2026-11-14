"""The whole-story contract must replace, rather than accumulate, old obligations."""

import asyncio
import json
from pathlib import Path

import pytest

from autonomous_studio.config import Settings
from autonomous_studio.domain.longform_policy import LongFormCreativePolicy
from autonomous_studio.domain.models import LongFormSpec
from autonomous_studio.providers.longform import (
    MockLongFormDirector,
    MockLongFormResearch,
    OpenAILongFormDirector,
    continuity_report,
    script_editorial_contract,
)
from autonomous_studio.providers.openai import (
    IncompleteResponseError,
    ProviderValidationError,
    strict_schema,
    validate_strict_schema,
)
from autonomous_studio.providers.whole_story import (
    CompleteStoryDraft,
    StoryDirectionDraft,
    assemble_story,
    direction_spec,
)
from autonomous_studio.workflow.engine import load_brief

ROOT = Path(__file__).resolve().parents[1]


def direction_payload(count=2):
    brief = load_brief(ROOT / "examples/longform-pilot.yaml")
    ending = brief.engagement_ending.model_dump(mode="json")
    ending["enabled"] = False
    return {
        "summary": "Follow a concrete transformation and understand why it unfolds this way.",
        "audience_promise": "Understand how the subject changes through a connected explanation.",
        "opening_proposal": "An unexpected change is already underway.",
        "opening_development": "Develop the visible change before adding terminology.",
        "narrative_thread": "Follow the changing subject and explain its consequences.",
        "approach": "Transformation with explanation",
        "approach_rationale": "The changing subject gives a newcomer something concrete to follow.",
        "resolution": "The changes form a connected transformation rather than isolated events.",
        "sections": [
            {
                "title": f"Development {i}",
                "purpose": "Advance the same continuous story.",
                "development": "Explain the next change and why it matters.",
                "transition": "",
            }
            for i in range(count)
        ],
        "factual_boundaries": ["Do not present an uncertain mechanism as established."],
        "engagement_ending": ending,
    }


def fixture_spec(count=2):
    brief = load_brief(ROOT / "examples/longform-pilot.yaml")
    brief.engagement_ending.enabled = False
    return direction_spec(brief, StoryDirectionDraft.model_validate(direction_payload(count)))


def script_payload(spec):
    return {
        "opening_sentence": "The change begins before you notice it.",
        "sections": [
            {
                "chapter_id": c.id,
                "narration_blocks": [
                    {
                        "text": ("The change begins before you notice it. " if c.order == 1 else "")
                        + (
                            "This is an illustrative bridge—not an additional "
                            "measured scientific finding."
                        ),
                        "claim_ids": [],
                        "delivery_direction": "Let the contrast settle.",
                        "landing_after": "idea_landing",
                    }
                ],
            }
            for c in spec.chapters
        ],
    }


def audit_payload():
    return {
        "passed": True,
        "issues": [],
        "editorial_review": {
            name: {
                "status": "pass",
                "finding": "The completed story meets the agreed editorial requirement.",
                "chapter_ids": [],
            }
            for name in (
                "factual_integrity",
                "promise_payoff",
                "newcomer_clarity",
                "narrative_momentum",
            )
        },
    }


class Client:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.settings = Settings(api_key="test", longform_script_max_output_tokens=18000)
        self.longform_creative_policy = LongFormCreativePolicy()
        self.trace = []
        self.rejections = []

    async def response(self, model, prompt, **kwargs):
        self.calls.append((model, prompt, kwargs))
        value = self.replies.pop(0)
        if isinstance(value, Exception):
            raise value
        return {
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "content": [
                        {"type": "output_text", "text": json.dumps(value)},
                    ],
                }
            ],
        }

    def reject_last(self, failure):
        self.rejections.append(failure)


def test_whole_story_schemas_are_strict_api_compatible():
    for schema in (StoryDirectionDraft, CompleteStoryDraft):
        validate_strict_schema(strict_schema(schema.model_json_schema()))
    direction = StoryDirectionDraft.model_json_schema()
    assert "essential_claim_ids" not in json.dumps(direction)
    assert "target_duration" not in json.dumps(direction)
    assert "evidence_claim_ids" not in json.dumps(direction)


@pytest.mark.parametrize("count", [1, 3, 6])
def test_one_writing_call_and_one_audit_for_whole_story(count):
    spec = fixture_spec(count)
    client = Client([script_payload(spec), audit_payload()])
    result, report = asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert report.passed
    assert len(client.calls) == 2
    assert client.calls[0][0] == "gpt-6.1-sol"
    assert client.calls[1][0] == "gpt-6-luna"
    assert client.calls[0][2]["max_output_tokens"] == 18000
    assert "max_output_tokens" not in client.calls[1][2]
    assert result.narrative.hook == script_payload(spec)["opening_sentence"]
    assert all(not c.essential_claim_ids and not c.evidence_claim_ids for c in result.chapters)
    assert any(i.code == "script_too_short" and i.severity == "warning" for i in report.issues)
    assert not any(i.severity == "error" for i in report.issues)
    assert "essential_claim_ids" not in client.calls[0][1]
    assert "prior_chapters" not in client.calls[0][1]
    assert "handoff_contracts" not in client.calls[1][1]


def test_direction_can_refine_question_and_uses_no_evidence_assignments():
    spec = fixture_spec(1)
    plan = asyncio.run(MockLongFormResearch().plan(spec.brief))
    payload = direction_payload(1)
    payload["engagement_ending"]["enabled"] = spec.brief.engagement_ending.enabled
    client = Client([payload])
    result = asyncio.run(
        OpenAILongFormDirector(client).develop_treatment(
            spec.brief,
            plan,
            [],
            story_contract_version=3,
        )
    )
    assert result.story_contract_version == 3
    assert not result.story_choice
    assert not result.chapters[0].question
    assert not result.chapters[0].evidence_claim_ids
    assert result.story_design.approach == payload["approach"]
    assert len(client.calls) == 1
    assert "Transformation:" in client.calls[0][1] and "Person or pursuit:" in client.calls[0][1]
    assert sum(c.target_duration for c in result.chapters) == result.brief.duration


def test_studio_assembles_exact_speech_and_global_catalog_references():
    spec = fixture_spec()
    payload = script_payload(spec)
    claim = spec.brief.research.claims[-1]
    exact = "A bridge—with punctuation: and a deliberate landing."
    payload["sections"][1]["narration_blocks"][0]["text"] = exact
    payload["sections"][1]["narration_blocks"][0]["claim_ids"] = [claim.id]
    result = assemble_story(spec, CompleteStoryDraft.model_validate(payload))
    block = result.chapters[1].narration_blocks[0]
    assert block.text == exact
    assert block.id == "ch2_narration_1"
    assert result.chapters[1].evidence_claim_ids == [claim.id]
    assert set(result.chapters[1].evidence_source_ids) == set(claim.source_ids)
    assert sum(c.target_duration for c in result.chapters) == spec.brief.duration
    assert result.chapters[0].target_duration != result.chapters[1].target_duration
    assert not spec.chapters[0].narration_blocks
    assert LongFormSpec.model_validate(result.model_dump(mode="json")).story_contract_version == 3


@pytest.mark.parametrize("bad", ["wrong_id", "missing_section", "unknown_claim", "locked_opening"])
def test_invalid_complete_story_stops_without_redraft_or_chapter_fallback(bad):
    spec = fixture_spec()
    payload = script_payload(spec)
    if bad == "wrong_id":
        payload["sections"][0]["chapter_id"] = "unknown"
    elif bad == "missing_section":
        payload["sections"].pop()
    elif bad == "unknown_claim":
        payload["sections"][0]["narration_blocks"][0]["claim_ids"] = ["invented"]
    else:
        spec.narrative.opening_exact = True
    client = Client([payload])
    with pytest.raises(ProviderValidationError):
        asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert len(client.calls) == 1
    assert not spec.chapters[0].narration_blocks


def test_explicitly_locked_opening_preserved():
    spec = fixture_spec(1)
    spec.narrative.opening_exact = True
    payload = script_payload(spec)
    payload["opening_sentence"] = spec.narrative.hook
    payload["sections"][0]["narration_blocks"][0]["text"] = (
        spec.narrative.hook + " The explanation follows."
    )
    assert (
        assemble_story(spec, CompleteStoryDraft.model_validate(payload)).narrative.hook
        == spec.narrative.hook
    )


def test_material_factual_audit_failure_is_not_downgraded():
    spec = fixture_spec()
    audit = audit_payload()
    audit["passed"] = False
    audit["issues"] = [
        {
            "code": "unsupported_cause",
            "message": "The stated cause is not supported.",
            "chapter_ids": ["ch1"],
            "severity": "error",
        }
    ]
    client = Client([script_payload(spec), audit])
    with pytest.raises(ProviderValidationError, match="stated cause"):
        asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert len(client.calls) == 2


def test_unbounded_natural_blocks_and_editorial_density_warning():
    spec = fixture_spec(1)
    payload = script_payload(spec)
    blocks = payload["sections"][0]["narration_blocks"]
    blocks.extend([dict(blocks[0], text="A useful connective phrase.") for _ in range(9)])
    audit = audit_payload()
    audit["editorial_review"]["narrative_momentum"]["status"] = "error"
    client = Client([payload, audit])
    result, report = asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert report.passed and len(result.chapters[0].narration_blocks) == 10
    assert report.editorial_review.narrative_momentum.status == "warning"
    assert "essential_claim_ids_by_chapter" not in script_editorial_contract(spec)


def test_overall_ceiling_still_enforced():
    spec = fixture_spec(1)
    payload = script_payload(spec)
    payload["sections"][0]["narration_blocks"][0]["text"] += " word" * 2000
    result = assemble_story(spec, CompleteStoryDraft.model_validate(payload))
    report = continuity_report(result)
    assert not report.passed
    assert any(i.code == "script_exceeds_expansion_limit" for i in report.issues)


def test_mock_contract_supports_new_whole_story_spec():
    brief = load_brief(ROOT / "examples/longform-pilot.yaml")
    plan = asyncio.run(MockLongFormResearch().plan(brief))
    director = MockLongFormDirector()
    spec = asyncio.run(director.develop_treatment(brief, plan, [], story_contract_version=3))
    result, report = asyncio.run(director.write_script(spec, []))
    assert report.passed and result.story_contract_version == 3


def test_story_direction_comment_requirement_is_explicit_in_prompt_and_field_schema():
    spec = fixture_spec(1)
    plan = asyncio.run(MockLongFormResearch().plan(spec.brief))
    client = Client([direction_payload(1)])
    asyncio.run(
        OpenAILongFormDirector(client).develop_treatment(
            spec.brief,
            plan,
            [],
            story_contract_version=3,
        )
    )
    prompt = client.calls[0][1]
    assert "engagement_ending.comment_question must be the complete spoken line" in prompt
    assert "A question alone is insufficient" in prompt
    assert "suggested_pinned_comment is separate metadata" in prompt
    schema = client.calls[0][2]["schema"]
    ending = schema["$defs"]["StoryDirectionEnding"]
    description = ending["properties"]["comment_question"]["description"]
    assert "complete spoken line" in description
    assert "explicit invitation to answer in the comments" in description
    validate_strict_schema(strict_schema(schema))


@pytest.mark.parametrize(
    "invitation, valid",
    [
        ("Which change inside the chrysalis surprised you most?", False),
        ("Which change inside the chrysalis surprised you most? Tell us in the comments.", True),
    ],
)
def test_story_direction_still_validates_complete_comment_invitation(invitation, valid):
    spec = fixture_spec(1)
    spec.brief.engagement_ending.enabled = True
    payload = direction_payload(1)
    payload["engagement_ending"].update(enabled=True, comment_question=invitation)
    draft = StoryDirectionDraft.model_validate(payload)
    if valid:
        result = direction_spec(spec.brief, draft)
        assert result.engagement_ending.comment_question == invitation
    else:
        with pytest.raises(ValueError, match="explicit comments destination"):
            direction_spec(spec.brief, draft)


@pytest.mark.parametrize("opening", ["“What changed?”", "Dr. Curie measured the sample."])
def test_opening_copy_handles_quotes_and_abbreviations_without_splitting(opening):
    spec = fixture_spec(1)
    payload = script_payload(spec)
    payload["opening_sentence"] = opening
    payload["sections"][0]["narration_blocks"][0]["text"] = opening + " The explanation follows."
    result = assemble_story(spec, CompleteStoryDraft.model_validate(payload))
    assert continuity_report(result).passed
    assert result.chapters[0].narration_blocks[0].text == opening + " The explanation follows."


def test_legacy_policy_none_does_not_enable_redrafts():
    spec = fixture_spec(1)
    payload = script_payload(spec)
    payload["sections"][0]["chapter_id"] = "invalid"
    client = Client([payload])
    client.longform_creative_policy = None
    with pytest.raises(ProviderValidationError):
        asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert len(client.calls) == 1
    assert client.longform_creative_policy.repair_limits["script"] == 0


def test_incomplete_script_stops_without_continuation_or_chapter_fallback():
    spec = fixture_spec(1)
    client = Client([IncompleteResponseError("max_output_tokens")])
    with pytest.raises(IncompleteResponseError):
        asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert len(client.calls) == 1
    assert not spec.chapters[0].narration_blocks


def test_legacy_generated_research_requirements_are_not_story_instructions():
    spec = fixture_spec(1)
    obsolete = "Mandatory legacy coverage instruction to include every claim in each chapter."
    spec.brief.research.requirements.append(obsolete)
    client = Client([script_payload(spec), audit_payload()])
    asyncio.run(OpenAILongFormDirector(client).write_script(spec, []))
    assert all(obsolete not in prompt for _, prompt, _ in client.calls)
    assert "approved_progression" in client.calls[1][1]
    audit_input = json.loads(client.calls[1][1].split("\n", 1)[1])
    assert (
        audit_input["direction"]["approved_progression"][0]["development"]
        == spec.chapters[0].reveal
    )


@pytest.mark.parametrize("captions", [False, True])
def test_assembly_preserves_caption_setting_and_speech_delivery(captions):
    spec = fixture_spec(1)
    spec.closed_captions = captions
    result = assemble_story(spec, CompleteStoryDraft.model_validate(script_payload(spec)))
    assert result.closed_captions == captions
    assert result.chapters[0].narration_blocks[0].delivery_direction == "Let the contrast settle."
    assert result.chapters[0].narration_blocks[0].landing_after == "idea_landing"
