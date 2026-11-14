"""One authorised text-only experiment; saved live project remains read-only."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from autonomous_studio.config import Settings
from autonomous_studio.domain.longform_policy import LongFormCreativePolicy
from autonomous_studio.providers.openai import OpenAIClient, output_text

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/shorts-two-part-experiment/8eeaa9c2cb10"
PROJECT = ROOT / "projects/live/8eeaa9c2cb10/project.json"


class Script(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    hook: str
    narration: str
    payoff: str
    next_question: str
    claims_used: list[str]


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    standalone: Script
    part_one: Script
    part_two: Script
    added_story_value: str
    weaknesses_of_split: str


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    before = hashlib.sha256(PROJECT.read_bytes()).hexdigest()
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    brief = project["spec"]["brief"]
    baseline = " ".join(
        v["spoken_text"]
        for shot in project["spec"]["shots"]
        for v in shot.get("voice_segments", [])
    )
    instruction = """Write a private script-only editorial experiment for this science-history
channel. Return ONE complete standalone Short and an alternative consisting of TWO connected
Shorts. Both formats must use only the supplied research. Do not imitate the baseline's wording.
The point is to discover whether extra time produces a more comprehensible and rewarding story,
not simply more facts. The viewer is new to diving and must understand each important term.

Standalone: approximately 60 seconds, target 100-115 spoken words. Deliver a specific strong
opening question or observation, a causal middle and a satisfying answer to the actual hook.
Preserve essential qualifications without making a disclaimer the final payoff. Do not spend
the opening on names and dates without an immediate reason to care. The entire story is complete.

Alternative: approximately 120 seconds TOTAL across TWO independently publishable episodes,
target 105-125 spoken words per episode, NOT one script chopped in half. Part 1 must repay its
opening promise before raising a different, specific, consequential question for Part 2. The
natural candidate is pressure danger despite reaching the surface, followed by the engineering
question of how a fatal opening was possible. Judge the evidence and choose a better split if
appropriate. Each episode needs its own hook, causal progression and real payoff. Part 2 may be
encountered first in the feed: orient a newcomer in one economical sentence, not a lengthy recap.
Do not start Part 2 with 'In Part 1' or make Part 1 an advertisement for an absent answer. Give
Part 1 a brief natural invitation to the connected episode, without promising buttons or links
that may not exist. Part 2 should finish the whole story, not manufacture a Part 3. A return to
an earlier image/idea is optional; never force a grammatical loop or withhold the answer.

The story concerns real deaths. Be inviting through clarity, stakes and a meaningful discovery,
not gore, exaggerated blame or a cheerful twist. Explicitly distinguish the four divers from
the surface-worker casualty when mentioning totals. Do not assert that every victim died in the
same microscopic way, that blood definitely boiled, or that an order was given to open the
connection. The forensic gas findings may be described precisely (three examined divers);
the proposed boiling interpretation must remain tentative if used, and can simply be omitted.
Do not invent the diver's last thoughts, a spoken command, exact elapsed times or detailed
anatomical mechanisms. The 1982 rule / not-retrofitted safeguard is supported but do not invent
the mechanical design or claim any retrofit would guarantee survival. Use conversational,
connected narration, natural pauses through punctuation, no scene directions or inline sources.
Choose useful supported details, not every research claim. Research subject narrations and
the baseline are context, not mandatory story beats or mandatory wording. next_question is empty
for standalone and final part; for Part 1 it records the exact question the next episode answers.
hook must be the exact first spoken sentence; payoff describes an answer actually heard in the
script. claims_used is editorial traceability only and must use supplied IDs. Do not assign
scores or promise virality. Explain concretely what the second format adds and where it weakens.
"""
    prompt = (
        instruction
        + "\nINPUT:\n"
        + json.dumps(
            {
                "topic": brief["topic"],
                "audience": brief["audience"],
                "research": brief["research"],
                "baseline_script": baseline,
            },
            ensure_ascii=False,
        )
    )
    (OUT / "request.txt").write_text(prompt, encoding="utf-8")
    settings = Settings.environment().model_copy(update={"max_output_tokens": 6000})
    client = OpenAIClient(settings, OUT / "cache")
    client.longform_creative_policy = LongFormCreativePolicy()  # one creative attempt, no repair
    response = await client.response(
        "gpt-6.1-sol", prompt, schema=Experiment.model_json_schema(), reasoning_effort="medium"
    )
    (OUT / "response.json").write_text(json.dumps(response, indent=2), encoding="utf-8")
    draft = Experiment.model_validate_json(output_text(response))
    (OUT / "scripts.json").write_text(draft.model_dump_json(indent=2), encoding="utf-8")
    claims = {c["id"] for c in brief["research"]["claims"]}
    checks = {}
    for key in ("standalone", "part_one", "part_two"):
        script = getattr(draft, key)
        checks[key] = {
            "words": len(script.narration.split()),
            "hook_matches_opening": script.narration.startswith(script.hook),
            "unknown_claim_ids": sorted(set(script.claims_used) - claims),
        }
    assert hashlib.sha256(PROJECT.read_bytes()).hexdigest() == before
    checks.update(
        model=response.get("model"),
        usage=response.get("usage"),
        live_project_unchanged=True,
        baseline_words=len(baseline.split()),
    )
    (OUT / "checks.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    parts = [
        "# Byford Dolphin: standalone versus two connected Shorts\n",
        "Private script experiment. Production settings and completed project unchanged. "
        "No images, audio, renders, approvals or uploads were generated. Runtime targets "
        "are editorial estimates; no TTS timing has been measured.\n",
        "## Existing completed script\n",
        baseline + "\n",
    ]
    for key, label in (
        ("standalone", "A — Standalone"),
        ("part_one", "B — Part 1"),
        ("part_two", "B — Part 2"),
    ):
        script = getattr(draft, key)
        parts += [
            f"## {label}: {script.title}\n",
            f"{checks[key]['words']} words.\n",
            script.narration + "\n",
            "**Payoff:** " + script.payoff + "\n",
        ]
        if script.next_question:
            parts.append("**Question carried forward:** " + script.next_question + "\n")
    parts += [
        "## Writer's explanation, for editorial review\n",
        draft.added_story_value + "\n",
        draft.weaknesses_of_split + "\n",
    ]
    (OUT / "script-comparison.md").write_text("\n".join(parts), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=True), flush=True)
    print(OUT / "script-comparison.md", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
