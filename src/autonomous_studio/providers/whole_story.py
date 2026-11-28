"""Whole-story long-form writing. Research is material, not a coverage agenda."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Literal

from pydantic import Field

from autonomous_studio.domain.frame_timing import chapter_frame_durations
from autonomous_studio.domain.longform_feedback import remove_image_quotas
from autonomous_studio.domain.longform_policy import creative_attempts, tag_last_trace
from autonomous_studio.domain.models import (
    EngagementEnding,
    LongFormChapter,
    LongFormNarrative,
    LongFormSpec,
    LongFormStoryDesign,
    Model,
    NarrationBlock,
)
from autonomous_studio.providers.openai import ProviderValidationError, output_text

APPROACH_GUIDANCE = (
    "Transformation: follow a recognizable subject changing; explain mechanisms when "
    "a change makes them useful. Avoid a stage catalogue. "
    "Investigation: develop a genuine puzzle through clues and explanations; do not "
    "withhold basic context or invent a controversy. "
    "Person or pursuit: follow a documented objective, obstacles, decisions and consequences; "
    "do not invent dialogue, private thoughts or a lone-genius history. "
    "Consequence: follow what a change sets in motion; distinguish causal links from "
    "chronology and conditional scenarios. "
    "Explanation or demonstration: make a phenomenon intuitive through a concrete example; "
    "avoid definitions first and unrelated interesting facts. "
    "These are possibilities, not an exhaustive taxonomy or mandatory sequence. Combine "
    "them or choose another approach when it serves one coherent viewing experience."
)

EDITORIAL_PRIORITIES = [
    "Choose an experience worth following and a clear audience promise.",
    "Let each passage develop the preceding one and motivate what follows.",
    "Control information load: develop consequential ideas; omit secondary detail before "
    "compressing explanations. A fact's relevance alone does not justify speaking it.",
    "Vary rhythm and emphasis with purpose; let important understanding settle without "
    "mechanical pauses or constant intensity.",
    "Deliver a satisfying resolution. A twist, recap, conflict, question at every boundary "
    "or fixed reward interval is not required. Useful callbacks are allowed.",
]
FACTUAL_SAFEGUARDS = (
    "Research supplies available supported material, not mandatory spoken content. "
    "Do not invent empirical events, quotations, precise measurements or consequential "
    "scientific causes. Preserve uncertainty where losing it changes the meaning. "
    "Questions, transitions, ordinary connective language, clearly framed hypothetical "
    "situations and illustrative analogies need no claim ID per sentence. Do not present "
    "an analogy as an observed event. A finding omitted from the story has no coverage "
    "obligation; an omission that makes an assertion materially misleading is different."
)

AUDIENCE_ORIENTATION = (
    "When narrowing a broad topic to a specific example, establish what the example is "
    "and why we are following it before relying on its particulars. Keep example-specific "
    "facts distinct from general explanations. Introduce unfamiliar names and technical "
    "terms through their role in the story, using ordinary language first when helpful. "
    "Give only the context needed for the next development; omit names that do not earn "
    "their cognitive cost. Do not force definitions for familiar words or a glossary-like "
    "introduction. Make important connections explicit: how a new entity relates to the "
    "subject, why an observation matters, and how an explanation follows from what the "
    "viewer already knows. Briefly orient changes of time, place, scale or viewpoint when "
    "the connection would otherwise be unclear. Let the chosen narrative progression "
    "carry the story; retain distinctions, caveats and repetition when they resolve a "
    "likely misunderstanding or advance the story, rather than repeatedly correcting an "
    "unestablished misconception. Research remains material to choose from, not a "
    "compulsory inventory of claims or terminology."
)

OPENING_PROMISE = (
    "Make the audience promise concrete and newcomer-readable, earned by the story's "
    "development and resolution. The opening and its immediate development should make "
    "clear what experience or understanding the viewer can expect. Avoid an unexplained "
    "proper name or technical term as the primary hook unless that name matters to the "
    "audience's question. Express one honest promise that a later title and single "
    "thumbnail headline can share without requiring identical words. Use the existing "
    "promise and opening fields; do not add a separate opening package or prescribe a "
    "question, transformation or other opening formula for every topic."
)

BLOCK_DELIVERY = (
    "Write delivery_direction for every narration block in this same complete-story "
    "response, considering its place in the whole story. Keep notes selective, concrete "
    "and brief: identify a meaningful phrase to emphasize, a contrast to distinguish, "
    "a phrase to let settle, or a gentle energy change when useful. Ordinary connective "
    "blocks can use simple neutral direction; do not demand an elaborate performance "
    "for every sentence. Keep a consistent narrator identity across blocks. Put all "
    "performance notes in delivery_direction metadata, never in text or opening_sentence; "
    "those fields contain only the words to be spoken."
)


class DirectionSection(Model):
    title: str = Field(min_length=1, max_length=120)
    purpose: str = Field(min_length=1, max_length=500)
    development: str = Field(min_length=1, max_length=1500)
    transition: str = Field(default="", max_length=500)


class StoryDirectionEnding(EngagementEnding):
    comment_question: str = Field(
        default="",
        description=(
            "When engagement is enabled, the complete spoken line: one topic-specific "
            "question followed by an explicit invitation to answer in the comments. "
            "A question alone is insufficient. Include the word 'comments' or an explicit "
            "destination such as 'reply below'. suggested_pinned_comment is separate metadata "
            "and does not satisfy this requirement."
        ),
    )


class StoryDirectionDraft(Model):
    summary: str = Field(min_length=1, max_length=1500)
    audience_promise: str = Field(min_length=1, max_length=700)
    opening_proposal: str = Field(min_length=1, max_length=500)
    opening_development: str = Field(min_length=1, max_length=1000)
    narrative_thread: str = Field(min_length=1, max_length=1000)
    approach: str = Field(min_length=1, max_length=200)
    approach_rationale: str = Field(min_length=1, max_length=700)
    resolution: str = Field(min_length=15, max_length=500)
    sections: list[DirectionSection] = Field(min_length=1)
    factual_boundaries: list[str] = Field(default_factory=list)
    engagement_ending: StoryDirectionEnding


class StoryBlockDraft(Model):
    text: str = Field(min_length=1)
    claim_ids: list[str] = Field(default_factory=list)
    delivery_direction: str = Field(default="conversational documentary", max_length=200)
    landing_after: Literal["ordinary", "idea_landing", "chapter_turn"] = "ordinary"


class StorySectionScript(Model):
    chapter_id: str
    narration_blocks: list[StoryBlockDraft] = Field(min_length=1)


class CompleteStoryDraft(Model):
    opening_sentence: str = Field(min_length=1)
    sections: list[StorySectionScript] = Field(min_length=1)


def research_catalog(research):
    """Carry evidence, not legacy generated requirements or prewritten narration."""
    return {
        "claims": [claim.model_dump(mode="json") for claim in research.claims],
        "sources": [source.model_dump(mode="json") for source in research.sources],
    }


def opening_matches(speech, opening):
    """Check the copied prefix without splitting quotes, abbreviations or punctuation."""
    return (
        bool(opening.strip())
        and speech.startswith(opening)
        and (len(speech) == len(opening) or speech[len(opening)].isspace())
    )


def ensure_policy(client):
    """Fresh whole-story work never inherits the legacy two-attempt fallback."""
    if getattr(client, "longform_creative_policy", None) is None:
        from autonomous_studio.domain.longform_policy import LongFormCreativePolicy

        client.longform_creative_policy = LongFormCreativePolicy()


def editorial_contract(spec):
    ending = spec.engagement_ending or spec.brief.engagement_ending
    lines = (
        [ending.comment_question, ending.like_prompt, ending.share_prompt, ending.subscribe_reason]
        if spec.closing_contract_version == 3
        else [ending.comment_question, ending.subscribe_reason, ending.like_and_share_prompt]
    )
    return {
        "priorities": EDITORIAL_PRIORITIES,
        "factual_safeguards": FACTUAL_SAFEGUARDS,
        "audience_promise": spec.narrative.viewer_promise,
        "intended_resolution": spec.narrative.conclusion,
        "factual_boundaries": spec.story_factual_boundaries,
        "user_requirements": spec.story_user_requirements,
        "opening_intention": spec.narrative.hook,
        "exact_first_sentence": spec.narrative.hook if spec.narrative.opening_exact else None,
        "exact_ending_lines": [line for line in lines if line.strip()] if ending.enabled else [],
        "closing_order": "Resolve the story, then comment, like, share, subscribe when enabled.",
        "preferred_timeline_seconds": spec.brief.duration_policy.target_seconds,
        "expansion_maximum_seconds": spec.brief.duration_policy.expansion_maximum_seconds,
    }


def _closing_version(ending):
    return 3 if ending.like_prompt and ending.share_prompt else 2


def direction_spec(brief, draft):
    """Assign technical structure without asking the writer to allocate seconds/evidence."""
    from autonomous_studio.providers.longform import validate_comment_invitation

    ending = draft.engagement_ending
    if ending.enabled != brief.engagement_ending.enabled:
        raise ValueError("story direction changed the requested engagement setting")
    if ending.enabled:
        validate_comment_invitation(ending.comment_question)
        if brief.engagement_ending.like_prompt and brief.engagement_ending.share_prompt:
            if (
                not ending.like_prompt.strip()
                or not ending.share_prompt.strip()
                or not ending.subscribe_reason.strip()
            ):
                raise ValueError("story direction needs separate enabled closing actions")
    count = len(draft.sections)
    durations = chapter_frame_durations(brief.duration, brief.fps, [1.0] * count)
    chapters = []
    for index, section in enumerate(draft.sections, 1):
        development = section.development
        if index == 1:
            development = draft.opening_development + "\n" + development
        chapters.append(
            LongFormChapter(
                id=f"ch{index}",
                order=index,
                title=section.title,
                purpose=section.purpose,
                question="",
                reveal=development,
                transition=section.transition,
                target_duration=durations[index - 1],
            )
        )
    return LongFormSpec(
        story_contract_version=3,
        closing_contract_version=_closing_version(ending),
        brief=brief,
        treatment_summary=draft.summary,
        narrative=LongFormNarrative(
            viewer_promise=draft.audience_promise,
            hook=draft.opening_proposal,
            thesis=draft.narrative_thread,
            conclusion=draft.resolution,
        ),
        story_design=LongFormStoryDesign(
            narrative_thread=draft.narrative_thread,
            approach=draft.approach,
            approach_rationale=draft.approach_rationale,
            payoff=draft.resolution,
        ),
        story_factual_boundaries=draft.factual_boundaries,
        chapters=chapters,
        engagement_ending=ending,
        closed_captions=False,
    )


async def develop_direction(director, brief, plan, feedback):
    ensure_policy(director.client)
    brief_context = brief.model_dump(mode="json")
    brief_context["research"] = research_catalog(brief.research)
    prompt = (
        "Propose a coherent viewing experience and story direction for a newcomer, not "
        "an evidence-coverage outline. Choose the strongest supported angle within the user's "
        "topic. Explain your chosen approach briefly. " + APPROACH_GUIDANCE + "\n"
        "Approve a promise, concrete opening and immediate development, a connected progression "
        "and a satisfying resolution. Choose as many sections as genuine developments require; "
        "one is valid. Section purposes and developments are story intentions, not claims to "
        "recite. Do not impose a central conflict or a question on every section. "
        "Candidate research questions can be refined or replaced with another supported framing; "
        "do not manufacture a premise or change the user's topic. "
        "Do not assign required claims, per-section evidence lists, image quotas or exact "
        "durations. The complete script will be written together after approval. "
        "When engagement is enabled, write short separate spoken closing actions: a specific "
        "question inviting answers in comments, like, share, then subscribe with a reason. "
        "engagement_ending.comment_question must be the complete spoken line: one "
        "topic-specific question followed by an explicit invitation to answer in the comments. "
        "A question alone is insufficient. For example: 'Which change surprised you most? "
        "Tell us in the comments.' suggested_pinned_comment is separate metadata and does "
        "not satisfy this requirement. "
        "Preserve whether engagement is enabled. Do not include production directions in these "
        "spoken lines. Return factual boundaries only where they materially affect this story. "
        + OPENING_PROMISE
        + "\n"
        + AUDIENCE_ORIENTATION
        + "\n"
        + FACTUAL_SAFEGUARDS
        + "\n"
        + json.dumps(
            {
                "brief": brief_context,
                "research_starting_questions": plan.model_dump(mode="json"),
                "editorial_priorities": EDITORIAL_PRIORITIES,
                "human_feedback": [remove_image_quotas(x, clauses=True) for x in feedback],
            },
            ensure_ascii=False,
        )
    )
    attempts = creative_attempts(director.client, "treatment")
    failure = ""
    for attempt in range(attempts):
        response = await director.client.response(
            director.client.settings.story_model,
            prompt + ("\nRepair this specific failure: " + failure if failure else ""),
            schema=StoryDirectionDraft.model_json_schema(),
            background=True,
            reasoning_effort="medium",
        )
        try:
            return direction_spec(
                brief, StoryDirectionDraft.model_validate_json(output_text(response))
            )
        except ValueError as exc:
            failure = str(exc)[:1800]
            director.client.reject_last(failure)
            if attempt == attempts - 1:
                raise ProviderValidationError(
                    "Long-form story direction", failure, repair_count=attempt
                ) from exc


def assemble_story(spec, draft):
    """Keep speech byte-for-byte; assign identities, evidence and provisional durations."""
    from autonomous_studio.providers.longform import _words

    expected = [chapter.id for chapter in spec.chapters]
    if [section.chapter_id for section in draft.sections] != expected:
        raise ValueError("complete story must retain the approved section identities and order")
    first = draft.sections[0].narration_blocks[0].text
    if not opening_matches(first, draft.opening_sentence):
        raise ValueError("opening_sentence must match the first complete spoken sentence")
    if spec.narrative.opening_exact and draft.opening_sentence != spec.narrative.hook:
        raise ValueError("complete story changed explicitly locked opening wording")
    result = deepcopy(spec)
    claims = {claim.id: claim for claim in spec.brief.research.claims}
    weights = []
    for chapter, section in zip(result.chapters, draft.sections):
        chapter.narration_blocks = []
        chapter.visual_beats = []
        for index, block in enumerate(section.narration_blocks, 1):
            if not set(block.claim_ids) <= claims.keys():
                raise ValueError("complete story references missing research claims")
            words = len(_words(block.text))
            if not words:
                raise ValueError("narration block must contain spoken words")
            if block.landing_after == "chapter_turn" and (
                chapter.order == len(result.chapters) or index != len(section.narration_blocks)
            ):
                raise ValueError("chapter_turn belongs only after a nonfinal section's final block")
            chapter.narration_blocks.append(
                NarrationBlock(
                    **block.model_dump(mode="json"),
                    id=f"{chapter.id}_narration_{index}",
                    estimated_duration=words / spec.brief.voice.pace_wpm * 60,
                )
            )
        chapter.evidence_claim_ids = sorted(
            {c for block in chapter.narration_blocks for c in block.claim_ids}
        )
        chapter.evidence_source_ids = sorted(
            {s for c in chapter.evidence_claim_ids for s in claims[c].source_ids}
        )
        chapter.essential_claim_ids = []
        weights.append(sum(block.estimated_duration for block in chapter.narration_blocks))
    durations = chapter_frame_durations(result.brief.duration, result.brief.fps, weights)
    for chapter, duration in zip(result.chapters, durations, strict=True):
        chapter.target_duration = duration
    result.narrative.hook = draft.opening_sentence
    result.candidate_hooks = []
    return LongFormSpec.model_validate(result.model_dump(mode="json"))


async def audit_story(director, spec, feedback=()):
    from autonomous_studio.providers.longform import (
        ContinuityAuditDraft,
        StoryFirstAuditDraft,
        editorial_review_issues,
        normalize_continuity_audit,
    )

    prompt = (
        "Audit this completed spoken story. Check factual assertions actually made against "
        "the available research, material contradictions, materially misleading omissions, "
        "the agreed promise and resolution, and explicit user instructions. "
        "Compare the script with the approved section progression; a material departure "
        "requires direction review, while improved wording or transitions do not. "
        "Valid claim IDs alone do not establish support: compare meaning. "
        "Unused research is not missing "
        "content. No essential-claim coverage or per-section evidence obligations apply. "
        "Narrative connective language and illustrative analogies need no claim ID. "
        "Only specific consequential factual errors, broken explicit user commitments, "
        "or an unfulfilled approved promise justify blocking findings. Editorial issues "
        "including density, rhythm, repetition, weak development and excessive background "
        "are warnings for human review. Do not require a central conflict, fixed reward "
        "interval, question at each boundary, recap or extra evidence coverage. Give concrete "
        "findings with section IDs. Use pass or warning for newcomer_clarity and "
        "narrative_momentum; never impose an invented numerical retention score. "
        "Evaluate the complete opening, not only its first sentence. Do not claim to have "
        "seen a thumbnail or render that does not yet exist.\n"
        + json.dumps(
            {
                "contract": editorial_contract(spec),
                "direction": {
                    "thread": spec.story_design.narrative_thread,
                    "approach": spec.story_design.approach,
                    "approved_progression": [
                        {
                            "chapter_id": c.id,
                            "purpose": c.purpose,
                            "development": c.reveal,
                            "transition": c.transition,
                        }
                        for c in spec.chapters
                    ],
                },
                "script": [
                    {
                        "chapter_id": c.id,
                        "blocks": [b.model_dump(mode="json") for b in c.narration_blocks],
                    }
                    for c in spec.chapters
                ],
                "research": research_catalog(spec.brief.research),
                "user_requirements": spec.story_user_requirements,
                "human_feedback": list(feedback),
            },
            ensure_ascii=False,
        )
    )
    response = await director.client.response(
        director.client.settings.continuity_model,
        prompt,
        schema=StoryFirstAuditDraft.model_json_schema(),
        background=True,
        reasoning_effort="low",
    )
    tag_last_trace(director.client, stage="whole_story_audit")
    audit = StoryFirstAuditDraft.model_validate_json(output_text(response))
    for name in ("newcomer_clarity", "narrative_momentum"):
        dimension = getattr(audit.editorial_review, name)
        if dimension.status == "error":
            dimension.status = "warning"
    issues = normalize_continuity_audit(
        ContinuityAuditDraft(
            passed=audit.passed,
            issues=[*audit.issues, *editorial_review_issues(audit.editorial_review)],
        )
    )
    return issues, audit.editorial_review


async def write_whole_story(director, spec, feedback):
    from autonomous_studio.providers.longform import continuity_report

    ensure_policy(director.client)
    contract = editorial_contract(spec)
    prompt = (
        "Write the complete spoken documentary in ONE connected composition. You have the "
        "whole approved direction and research; do not independently write miniature essays "
        "for each section. Preserve the agreed topic, promise, progression and resolution. "
        "Use the approach as editorial guidance, not a template. "
        "Choose only material that serves this story. Research relevance is not a spoken "
        "coverage obligation. Section headings are not narration. Return sections with "
        "the supplied chapter IDs in order, and as many natural thought blocks as needed; "
        "there is no uniform block count, equal-length requirement or per-section word budget. "
        "Write the opening and its immediate development together, not an isolated slogan. "
        "Improve opening wording within the approved intention unless exact_first_sentence "
        "is explicitly locked; copy the actual first sentence into opening_sentence. "
        "Use claim_ids where useful for factual traceability, drawing from the full research "
        "catalog regardless of section. Empty claim lists are valid for narrative language. "
        "Do not invent IDs or empirical details. Never add visual directions, citations or "
        "markup to spoken text. Keep delivery_direction about vocal performance. Mark "
        "idea_landing selectively after consequential thoughts; use chapter_turn only on "
        "a nonfinal section's final block. Ordinary joins need no forced pause. "
        "Resolve the story before the enabled closing actions, using the approved closing "
        "lines once in their given order. Do not add recap filler or pad to reach a duration. "
        "The target guides scope; the ceiling remains a production limit. "
        + OPENING_PROMISE
        + "\n"
        + AUDIENCE_ORIENTATION
        + "\n"
        + BLOCK_DELIVERY
        + "\n"
        + FACTUAL_SAFEGUARDS
        + "\n"
        + json.dumps(
            {
                "editorial_contract": contract,
                "story": {
                    "topic": spec.brief.topic,
                    "audience": spec.brief.audience,
                    "summary": spec.treatment_summary,
                    "design": spec.story_design.model_dump(mode="json"),
                    "sections": [
                        {
                            "chapter_id": c.id,
                            "title": c.title,
                            "purpose": c.purpose,
                            "development": c.reveal,
                            "transition": c.transition,
                        }
                        for c in spec.chapters
                    ],
                },
                "research": research_catalog(spec.brief.research),
                "human_feedback": feedback,
            },
            ensure_ascii=False,
        )
    )
    attempts = creative_attempts(director.client, "script")
    failure = ""
    for attempt in range(attempts):
        response = await director.client.response(
            director.client.settings.story_model,
            prompt
            + (
                "\nRepair this specific failure in the complete story: " + failure
                if failure
                else ""
            ),
            schema=CompleteStoryDraft.model_json_schema(),
            background=True,
            reasoning_effort="medium",
            max_output_tokens=director.client.settings.longform_script_max_output_tokens,
        )
        tag_last_trace(director.client, stage="whole_story_writing")
        try:
            result = assemble_story(
                spec, CompleteStoryDraft.model_validate_json(output_text(response))
            )
            report = continuity_report(result)
            if report.passed:
                issues, editorial = await audit_story(director, result, feedback)
                report = continuity_report(result, issues, editorial_review=editorial)
            if report.passed:
                return result, report
            failure = "; ".join(i.message for i in report.issues if i.severity == "error")[:1800]
        except ValueError as exc:
            failure = str(exc)[:1800]
        director.client.reject_last(failure)
        if attempt == attempts - 1:
            raise ProviderValidationError(
                "Long-form complete script", failure, repair_count=attempt
            )
