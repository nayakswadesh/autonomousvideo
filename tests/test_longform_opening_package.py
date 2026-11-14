"""The chosen hook must lead into a coherent opening, not a terminology survey."""

import asyncio

from test_longform_story_first import (
    EXAMPLE,
    FakeClient,
    audit_payload,
    fixture_story,
    script_replies,
    treatment_payload,
)

from autonomous_studio.config import Settings
from autonomous_studio.domain.models import State
from autonomous_studio.providers.longform import (
    MockLongFormResearch,
    OpenAILongFormDirector,
)
from autonomous_studio.workflow import Studio
from autonomous_studio.workflow.engine import load_brief


def test_opening_package_flows_through_existing_treatment_writer_and_audit_calls():
    brief, plan, treatment, scripted = fixture_story()
    client = FakeClient([
        treatment_payload(treatment), *script_replies(scripted), audit_payload(),
    ])
    director = OpenAILongFormDirector(client)
    revised = asyncio.run(director.develop_treatment(
        brief, plan, [], story_contract_version=2,
    ))
    _, audit = asyncio.run(director.write_script(revised, []))
    assert audit.passed
    treatment_prompt = client.calls[0][1]
    for requirement in (
        "Choose a coherent opening package, not an isolated hook sentence",
        "specific viewer question, one honest visible moment",
        "not simply the broadest coverage of the topic",
        "develop that detail before changing direction",
        "existing reveal field",
        "story_choice.evidence_rationale",
        "not a finished image prompt or a full script",
        "Do not manufacture a misconception",
        "A reveal is not a checklist of scientific points",
        "Early value need not exhaust the answer",
        "Apply this omission test to each candidate",
        "Briefly explain why the selected essentials are indispensable",
        "Do not mark tangential examples",
    ):
        assert requirement in treatment_prompt
    first_chapter = client.calls[1][1]
    assert "Execute the opening moment and immediate development" in first_chapter
    assert "not replace them with a terminology catalogue" in first_chapter
    assert "the next sentences must develop it" in first_chapter
    assert "An early reward may sharpen the puzzle" in first_chapter
    assert "return to that observation" in first_chapter
    assert "repeat it only when a later assertion would otherwise mislead" in first_chapter
    assert "Exercise editorial discretion to omit optional findings" in first_chapter
    assert "Conditional safeguards apply to assertions actually made" in first_chapter
    assert "Distinguish essential narrative content from conditional factual safeguards" in (
        first_chapter
    )
    assert all("Execute the opening moment and immediate development" not in call[1]
               for call in client.calls[2:-1])
    audit_prompt = client.calls[-1][1]
    assert "Inspect the complete opening paragraph" in audit_prompt
    assert "not a new blocking validator" in audit_prompt
    assert "actual thumbnail, image and final title do not yet exist" in audit_prompt
    assert "do not demand the complete answer in the opening" in audit_prompt
    assert "Check meaning, not caveat recital" in audit_prompt
    assert "do not require omitted optional findings or their caveats" in audit_prompt
    assert "retain coverage checks for the approved essential claims" in audit_prompt
    assert "Distinguish essential narrative content from conditional factual safeguards" in (
        audit_prompt
    )
    assert len(client.calls) == len(treatment.chapters) + 2
    assert all(call[0] == "gpt-6.1-sol" for call in client.calls[:-1])
    assert client.calls[-1][0] == "gpt-6-luna"


def test_weak_opening_remains_an_advisory_finding_not_an_automatic_rewrite():
    _, _, treatment, scripted = fixture_story()
    reply = audit_payload()
    reply["editorial_review"]["narrative_momentum"] = {
        "status": "warning",
        "finding": "The opening abandons its striking detail for a terminology catalogue.",
        "chapter_ids": [treatment.chapters[0].id],
    }
    client = FakeClient([*script_replies(scripted), reply])
    _, report = asyncio.run(OpenAILongFormDirector(client).write_script(treatment, []))
    assert report.passed
    assert any(issue.code == "narrative_momentum" and issue.severity == "warning"
               for issue in report.issues)
    assert len(client.calls) == len(treatment.chapters) + 1


def test_explicit_treatment_restart_from_script_review_preserves_research_and_approvals(tmp_path):
    class LocalStudio(Studio):
        def configure_live(self, _project):
            pass

    class FixtureResearch(MockLongFormResearch):
        async def research(self, _brief, _plan):
            return load_brief(EXAMPLE).research.model_copy(deep=True)

    studio = LocalStudio(tmp_path, settings=Settings(api_key="test"))
    studio.longform_research = FixtureResearch()
    project = studio.create_longform_topic("An unrelated science topic")
    treatment = asyncio.run(studio.run(project.id))
    assert treatment.state == State.TREATMENT_APPROVAL
    old_treatment_id = treatment.pending().id
    studio.decide(project.id, "treatment", "approve", actor="test-human")
    script = asyncio.run(studio.run(project.id))
    assert script.state == State.SCRIPT_APPROVAL
    old_script_id = script.pending().id
    research = script.spec.brief.research.model_dump(mode="json")
    research_plan = script.longform_research_plan.model_dump(mode="json")
    profile = script.creation_settings["longform_delivery_profile"].copy()
    old_artifacts = list(script.artifacts)
    revised = studio.revise(
        project.id, "treatment: Rechoose a coherent opening using existing research.",
        approval_id=old_script_id, expected_version=1, actor="test-human",
    )
    assert revised.version == 2 and revised.state == State.LONGFORM_RESEARCHED
    assert revised.spec.chapters == []
    assert revised.spec.brief.research.model_dump(mode="json") == research
    assert revised.longform_research_plan.model_dump(mode="json") == research_plan
    assert revised.creation_settings["longform_delivery_profile"] == profile
    decisions = {item.id: item.decision for item in revised.approvals}
    assert decisions[old_treatment_id] == "approve"
    assert decisions[old_script_id] == "revise"
    for artifact in old_artifacts:
        studio.repo.verify(revised, artifact)

    class NoResearch:
        async def plan(self, *_args):
            raise AssertionError("Research must not be rerun")

        async def research(self, *_args):
            raise AssertionError("Evidence gathering must not be rerun")

    restarted = LocalStudio(tmp_path)
    restarted.longform_research = NoResearch()
    result = asyncio.run(restarted.run(project.id))
    assert result.state == State.TREATMENT_APPROVAL
    assert result.version == 2 and result.pending().gate == "treatment"
    assert result.pending().id not in {old_treatment_id, old_script_id}
    assert all(not chapter.narration_blocks for chapter in result.spec.chapters)
    assert result.spec.brief.research.model_dump(mode="json") == research
    assert result.longform_research_plan.model_dump(mode="json") == research_plan
