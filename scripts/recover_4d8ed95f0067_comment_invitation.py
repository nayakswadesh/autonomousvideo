"""Apply the user-authorized comment-line correction; never call a provider."""

import asyncio
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from autonomous_studio.config import Settings
from autonomous_studio.domain.models import LongFormVisualPolicy, State
from autonomous_studio.providers.openai import output_text
from autonomous_studio.providers.whole_story import StoryDirectionDraft, direction_spec
from autonomous_studio.storage.repository import digest
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "4d8ed95f0067"
KEY = "900c19b2e3e4206b371090506c15a03829b5d3112ded757254003d7585755263"
RESPONSE = "resp_001bda639a967161006af864dee83487d2892ace54e7355094"
QUESTION = "Which change inside the chrysalis surprised you most?"
ERROR = "engagement_ending.comment_question needs an explicit comments destination"


async def main():
    studio = Studio(ROOT / "projects/live")
    with studio.repo.lock(PROJECT):
        project = studio.repo.load(PROJECT)
        if (
            project.version != 1
            or project.state != State.LONGFORM_RESEARCHED
            or project.pending()
            or ERROR not in (project.last_error or "")
        ):
            raise ValueError("Project changed from the reviewed failure; nothing repaired")
        root = studio.repo.project_dir(PROJECT)
        cache = root / "provider-cache" / f"{KEY}.json"
        raw = json.loads(cache.read_text(encoding="utf-8"))
        if raw.get("id") != RESPONSE or raw.get("status") != "completed":
            raise ValueError("Unexpected saved response; nothing repaired")
        original_hash = digest(cache)
        original = json.loads(output_text(raw))
        if original["engagement_ending"]["comment_question"] != QUESTION:
            raise ValueError("Saved comment question changed; nothing repaired")
        corrected = deepcopy(original)
        corrected["engagement_ending"]["comment_question"] = QUESTION + " Tell us in the comments."
        comparison = deepcopy(corrected)
        comparison["engagement_ending"]["comment_question"] = QUESTION
        if comparison != original:
            raise ValueError("Correction would change more than the authorized field")
        treatment = direction_spec(
            project.spec.brief,
            StoryDirectionDraft.model_validate(corrected),
        )
        treatment.closed_captions = project.spec.closed_captions
        if (
            project.longform_creative_policy
            and project.longform_creative_policy.schema_version >= 2
        ):
            for chapter in treatment.chapters:
                chapter.spoken_unit_version = 2
        output = studio.repo.attempt_dir(project, "comment-invitation-recovery")
        studio._json(
            project,
            output,
            "project-before.json",
            project.model_dump(mode="json"),
            "local_recovery_snapshot",
        )
        studio._json(
            project,
            output,
            "corrected-direction.json",
            corrected,
            "local_story_direction_correction",
        )
        report = {
            "response_id": RESPONSE,
            "original_response_sha256": original_hash,
            "original_cache_path": str(cache.relative_to(root)),
            "changed_field": "engagement_ending.comment_question",
            "before": QUESTION,
            "after": corrected["engagement_ending"]["comment_question"],
            "other_generated_fields_unchanged": True,
            "additional_provider_calls": 0,
            "revalidated": True,
            "approval_granted": False,
        }
        studio._json(project, output, "recovery.json", report, "local_recovery_report")
        project.spec = treatment
        # Attribute the existing receipt, without editing it or pretending it is a new response.
        studio.live_client = SimpleNamespace(
            settings=Settings(),
            trace=[
                {
                    "response": raw,
                    "cache_hit": True,
                    "requested_model": raw["model"],
                    "cache_key": KEY,
                    "cache_path": str(cache),
                    "local_correction": report,
                }
            ],
        )
        studio.record_trace(project, output, "longform-treatment")
        studio._json(
            project,
            output,
            "treatment.json",
            treatment.model_dump(mode="json"),
            "longform_treatment",
        )
        review = output / "treatment-review.md"
        budget = (
            project.longform_visual_policy or LongFormVisualPolicy()
        ).maximum_generated_requests
        review.write_text(studio._longform_treatment_text(treatment, budget), encoding="utf-8")
        project.artifacts.append(studio.repo.artifact(project, review, "treatment_review"))
        if digest(cache) != original_hash:
            raise ValueError("Original provider receipt unexpectedly changed")
        await studio._request(project, "treatment", output)
        studio._transition(project, State.TREATMENT_APPROVAL)
        studio.repo.save(project, "comment_invitation_locally_recovered", report)
        print(
            json.dumps(
                {
                    "project": PROJECT,
                    "version": project.version,
                    "state": project.state,
                    "next_gate": "treatment",
                    "provider_calls": 0,
                    "approval_granted": False,
                    "report": str(output / "recovery.json"),
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
