"""Offline model, default and review contracts for whole-story directions."""

import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from autonomous_studio.config import Settings
from autonomous_studio.domain.longform_feedback import (
    relevant_longform_feedback,
    requests_exact_opening,
)
from autonomous_studio.domain.longform_policy import LongFormCreativePolicy
from autonomous_studio.domain.models import (
    Approval,
    LongFormChapter,
    LongFormNarrative,
    LongFormSpec,
    LongFormStoryDesign,
    NarrationBlock,
    State,
)
from autonomous_studio.hitl.adapters import review_message
from autonomous_studio.workflow import Studio
from autonomous_studio.workflow.engine import load_brief

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "longform-pilot.yaml"


def direction():
    brief = load_brief(EXAMPLE)
    return LongFormSpec(
        story_contract_version=3,
        closing_contract_version=3,
        brief=brief,
        narrative=LongFormNarrative(
            hook="Follow the change.", viewer_promise="Understand the change."
        ),
        story_design=LongFormStoryDesign(
            narrative_thread="Follow one subject as its condition changes.",
            approach="Transformation with a demonstration",
            approach_rationale="The changing subject makes the mechanism understandable.",
            payoff="The starting condition gains a new explanatory meaning.",
        ),
        story_factual_boundaries=["Do not imply a universal sequence."],
        chapters=[
            LongFormChapter(
                id="ch1",
                order=1,
                title="A connected change",
                purpose="Follow the subject.",
                reveal="Make the change understandable.",
                target_duration=brief.duration,
                narration_blocks=[
                    NarrationBlock(
                        id="ch1_b1",
                        text="Follow the change.",
                        estimated_duration=3,
                    )
                ],
            )
        ],
    )


def test_whole_story_roundtrip_and_legacy_defaults():
    spec = direction()
    restored = LongFormSpec.model_validate_json(spec.model_dump_json())
    assert restored == spec
    assert restored.chapters[0].question == ""
    assert restored.story_design.central_tension == ""
    assert restored.narrative.opening_exact is False
    assert restored.story_choice is None
    assert not restored.chapters[0].essential_claim_ids
    assert restored.story_factual_boundaries == ["Do not imply a universal sequence."]
    assert restored.story_user_requirements == []
    assert LongFormSpec(brief=spec.brief).story_contract_version == 1
    assert LongFormNarrative(hook="An old approved sentence.").opening_exact is False
    exact = LongFormNarrative(hook="Keep this exact sentence.", opening_exact=True)
    assert LongFormNarrative.model_validate_json(exact.model_dump_json()).opening_exact


def test_whole_story_does_not_require_assigned_claims_or_matching_sources():
    payload = direction().model_dump(mode="json")
    claim_id = payload["brief"]["research"]["claims"][0]["id"]
    # Saved optional essential metadata does not impose a coverage obligation on v3.
    payload["chapters"][0]["essential_claim_ids"] = [claim_id]
    payload["chapters"][0]["narration_blocks"][0]["claim_ids"] = [claim_id]
    assert LongFormSpec.model_validate(payload).chapters[0].evidence_claim_ids == []


@pytest.mark.parametrize("with_chapters", [False, True])
def test_whole_story_checks_optional_story_choice_provenance(with_chapters):
    payload = direction().model_dump(mode="json")
    if not with_chapters:
        payload["chapters"] = []
    payload["story_choice"] = {
        "question_id": "refined_angle",
        "supporting_claim_ids": ["invented"],
        "evidence_rationale": "This supporting evidence must exist in the research catalog.",
    }
    with pytest.raises(ValidationError, match="story choice references missing"):
        LongFormSpec.model_validate(payload)


@pytest.mark.parametrize(
    "field", ["evidence_claim_ids", "essential_claim_ids", "evidence_source_ids"]
)
def test_whole_story_rejects_unknown_chapter_provenance(field):
    payload = direction().model_dump(mode="json")
    payload["chapters"][0][field] = ["invented"]
    with pytest.raises(ValidationError, match="missing"):
        LongFormSpec.model_validate(payload)


@pytest.mark.parametrize(
    "mutation, message",
    [
        ("claim", "valid claims"),
        ("duration", "durations must fill"),
        ("order", "contiguous display order"),
    ],
)
def test_whole_story_keeps_reference_and_production_validation(mutation, message):
    payload = direction().model_dump(mode="json")
    chapter = payload["chapters"][0]
    if mutation == "claim":
        chapter["narration_blocks"][0]["claim_ids"] = ["invented"]
    elif mutation == "duration":
        chapter["target_duration"] -= 1
    else:
        chapter["order"] = 2
    with pytest.raises(ValidationError, match=message):
        LongFormSpec.model_validate(payload)


def test_whole_story_treatment_presentations(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create(load_brief(EXAMPLE))
    project.spec = direction()
    approval = Approval(
        id="review", project_id=project.id, gate="treatment", version=1, artifact_ids=[]
    )
    for text in (
        Studio._longform_treatment_text(project.spec),
        review_message(project, approval).text,
    ):
        for expected in (
            "Approach:",
            "Narrative thread:",
            "Approach rationale:",
            "Payoff:",
            "Factual boundaries:",
            "Development:",
        ):
            assert expected in text
        for absent in (
            "Essential",
            "Claims:",
            "Central tension:",
            "Question:",
            "(210s)",
            "Estimated speech:",
            "Planned timeline:",
        ):
            assert absent not in text


def test_new_live_default_and_reading_saved_contracts(tmp_path):
    studio = Studio(tmp_path, settings=Settings(api_key="offline-test"))
    project = studio.create_longform_topic("A changing landscape")
    assert project.spec.story_contract_version == 3
    assert studio.repo.load(project.id).spec.story_contract_version == 3
    for version in (1, 2):
        saved = studio.create(load_brief(EXAMPLE))
        saved.spec.story_contract_version = version
        studio.repo.save(saved, "fixture", {})
        assert studio.repo.load(saved.id).spec.story_contract_version == version
    assert studio.create(load_brief(EXAMPLE)).spec.story_contract_version == 1


@pytest.mark.parametrize("old_version", [1, 2])
@pytest.mark.parametrize(
    "gate,message,expected_version,expected_state",
    [
        ("treatment", "Develop the direction further.", 3, State.LONGFORM_RESEARCHED),
        ("script", "treatment: Choose a fresh direction.", 3, State.LONGFORM_RESEARCHED),
        ("script", "research: Start fresh research.", 3, State.LONGFORM_FOUNDATION_READY),
        ("script", "Improve the transitions.", None, State.LONGFORM_SCRIPTING),
        (None, "treatment: Replan after failure.", 3, State.LONGFORM_RESEARCHED),
        (None, "restart: Start a new direction after failure.", 3, State.LONGFORM_RESEARCHED),
        (None, "Improve the failed draft.", None, State.LONGFORM_SCRIPTING),
    ],
)
def test_fresh_direction_upgrades_but_script_revision_keeps_approval(
    tmp_path,
    old_version,
    gate,
    message,
    expected_version,
    expected_state,
):
    studio = Studio(tmp_path)
    project = studio.create(load_brief(EXAMPLE))
    spec = direction().model_dump(mode="json")
    spec["story_contract_version"] = old_version
    if old_version == 2:
        claim = spec["brief"]["research"]["claims"][0]
        spec["chapters"][0].update(
            essential_claim_ids=[claim["id"]],
            evidence_claim_ids=[claim["id"]],
            evidence_source_ids=claim["source_ids"],
        )
    project.spec = LongFormSpec.model_validate(spec)
    project.state = State.TREATMENT_APPROVAL if gate == "treatment" else State.LONGFORM_SCRIPTING
    if gate:
        project.approvals.append(
            Approval(
                id="review",
                project_id=project.id,
                gate=gate,
                version=project.version,
                artifact_ids=[],
            )
        )
    else:
        project.last_error = "Offline failure fixture"
        project.last_error_code = "provider_validation"
    studio.repo.save(project, "fixture", {})
    revised = studio.revise(project.id, message)
    assert revised.version == 2
    assert revised.spec.story_contract_version == (expected_version or old_version)
    assert revised.state == expected_state
    assert not revised.spec.chapters or not revised.spec.chapters[0].narration_blocks
    assert not revised.pending()
    if expected_version == 3:
        assert revised.longform_creative_policy == LongFormCreativePolicy()
        assert studio.repo.load(project.id).longform_creative_policy == LongFormCreativePolicy()
    else:
        # Intentional compatibility: an old approved treatment keeps its contract
        # and repair behavior through script-only revisions, without migration.
        assert revised.longform_creative_policy is None


@pytest.mark.parametrize(
    "message,locks",
    [
        ("Keep this opening sentence exactly", True),
        ("Preserve the hook exactly.", True),
        ("Approved. Please keep the proposed opening wording verbatim.", True),
        ("Approve", False),
        ("Keep this opening sentence engaging.", False),
        ("Do not keep this opening sentence exactly.", False),
        ("We should discuss whether to preserve the hook exactly.", False),
        ("Keep the progression exactly.", False),
    ],
)
def test_only_explicit_opening_wording_locks(message, locks):
    assert requests_exact_opening(message) is locks


def approval_fixture(studio, version=3):
    project = studio.create(load_brief(EXAMPLE))
    payload = direction().model_dump(mode="json")
    payload["story_contract_version"] = version
    payload["chapters"][0]["narration_blocks"] = []
    if version == 2:
        claim = payload["brief"]["research"]["claims"][0]
        payload["chapters"][0].update(
            essential_claim_ids=[claim["id"]],
            evidence_claim_ids=[claim["id"]],
            evidence_source_ids=claim["source_ids"],
        )
    project.spec = LongFormSpec.model_validate(payload)
    project.state = State.TREATMENT_APPROVAL
    project.approvals.append(
        Approval(
            id="review",
            project_id=project.id,
            gate="treatment",
            version=1,
            artifact_ids=[],
        )
    )
    studio.repo.save(project, "fixture", {})
    return project


@pytest.mark.parametrize(
    "message,locks",
    [
        ("  Keep this opening sentence exactly. Use a warmer middle.  ", True),
        ("Make the explanation accessible to newcomers.", False),
        ("Approved", False),
        ("   ", False),
    ],
)
def test_new_treatment_approval_preserves_original_requirements_and_writer_input(
    tmp_path, message, locks
):
    studio = Studio(tmp_path)
    project = approval_fixture(studio)
    original = "Preserve the user's explicit audience requirement."
    project.spec.story_user_requirements = [original]
    studio.repo.save(project, "fixture_requirements", {})
    approved = studio.decide(project.id, "treatment", "approve", message=message)
    expected = [original, message] if message.strip() else [original]
    assert approved.spec.story_user_requirements == expected
    assert approved.spec.narrative.opening_exact is locks
    assert studio.repo.load(project.id).spec.story_user_requirements == expected

    class Writer:
        async def write_script(self, spec, feedback):
            assert spec.story_user_requirements == expected
            assert spec.narrative.opening_exact is locks
            assert all(value.strip() in feedback for value in expected)
            raise RuntimeError("writer input inspected")

    studio.longform_director = Writer()
    with pytest.raises(RuntimeError, match="writer input inspected"):
        asyncio.run(studio._step_longform(approved))
    revised = studio.revise(project.id, "Improve the transitions.")
    assert revised.spec.story_user_requirements == expected
    assert revised.spec.narrative.opening_exact is locks


@pytest.mark.parametrize("old_version", [1, 2])
def test_old_approval_messages_are_not_reinterpreted(tmp_path, old_version):
    studio = Studio(tmp_path)
    project = approval_fixture(studio, old_version)
    message = "Keep this opening sentence exactly."
    approved = studio.decide(project.id, "treatment", "approve", message=message)
    assert approved.spec.story_user_requirements == []
    assert not approved.spec.narrative.opening_exact
    assert message not in relevant_longform_feedback(approved)
    # Reading/configuring old approved work does not pin a new policy or contract.
    studio.settings = Settings(api_key="offline-test")
    studio.configure_live(approved)
    assert approved.spec.story_contract_version == old_version
    assert approved.longform_creative_policy is None
    assert studio.live_client.longform_creative_policy is None


def test_rejected_and_historical_approvals_do_not_become_requirements(tmp_path):
    studio = Studio(tmp_path)
    project = approval_fixture(studio)
    message = "Keep this opening sentence exactly."
    rejected = studio.decide(project.id, "treatment", "reject", message=message)
    assert rejected.spec.story_user_requirements == []
    assert not rejected.spec.narrative.opening_exact
    assert message not in relevant_longform_feedback(rejected)
    # A stored approval without structured requirements remains historical even
    # when the current direction has the new format marker.
    rejected.feedback[-1].decision = "approve"
    assert message not in relevant_longform_feedback(rejected)


def test_fresh_replan_persists_zero_repairs_before_provider_failure(tmp_path):
    from autonomous_studio.providers.openai import IncompleteResponseError

    class OfflineStudio(Studio):
        def configure_live(self, project):
            super().configure_live(project)
            assert self.live_client.longform_creative_policy == LongFormCreativePolicy()
            assert self.repo.load(project.id).longform_creative_policy == LongFormCreativePolicy()
            studio = self

            class FailingDirector:
                async def develop_treatment(self, *args, **kwargs):
                    assert kwargs["story_contract_version"] == 3
                    assert (
                        studio.live_client.longform_creative_policy.repair_limits["treatment"] == 0
                    )
                    raise IncompleteResponseError("offline incomplete response")

            self.longform_director = FailingDirector()

    studio = OfflineStudio(tmp_path, settings=Settings(api_key="offline-test"))
    project = approval_fixture(studio, 1)
    project.pipeline = "live"
    studio.repo.save(project, "fixture_live", {})
    revised = studio.revise(project.id, "Replan this direction.")
    assert revised.longform_creative_policy == LongFormCreativePolicy()
    with pytest.raises(IncompleteResponseError):
        asyncio.run(studio.run(project.id))
    stored = studio.repo.load(project.id)
    assert stored.last_error_code == "provider_incomplete"
    assert stored.longform_creative_policy == LongFormCreativePolicy()


def test_configure_live_initializes_only_missing_v3_policy(tmp_path):
    studio = Studio(tmp_path, settings=Settings(api_key="offline-test"))
    project = approval_fixture(studio)
    studio.configure_live(project)
    assert studio.repo.load(project.id).longform_creative_policy == LongFormCreativePolicy()
    assert studio.live_client.longform_creative_policy == LongFormCreativePolicy()
    policy = LongFormCreativePolicy()
    policy.repair_limits["script"] = 1
    project.longform_creative_policy = policy
    studio.repo.save(project, "explicit_policy", {})
    studio.configure_live(project)
    assert studio.repo.load(project.id).longform_creative_policy.repair_limits["script"] == 1
