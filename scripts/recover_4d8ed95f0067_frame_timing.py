"""Replay the saved visual choices after authorized frame-only chapter normalization."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from autonomous_studio.config import Settings
from autonomous_studio.domain.frame_timing import chapter_frame_durations
from autonomous_studio.domain.models import State
from autonomous_studio.providers.http import HTTP
from autonomous_studio.providers.longform_visuals import (
    OpenAILongFormVisualPlanner,
    WikimediaCommonsDiscovery,
)
from autonomous_studio.workflow import Studio
from autonomous_studio.workflow.longform_visuals import (
    SavedVisualResponseReplay,
    prepare_longform_visual_plan,
)

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "4d8ed95f0067"


class ExistingAcceptedDiscovery:
    """Fetch metadata for the exact previously reviewed Commons files; no new selection."""

    def __init__(self, http, ledger):
        self.commons = WikimediaCommonsDiscovery(http)
        self.accepted = {
            r["asset_id"]: r["source_page"]
            for r in ledger["candidates"]
            if r.get("status") == "accepted"
        }

    async def discover(self, request, spec):
        if request.id not in self.accepted:
            raise ValueError("No accepted archival candidate in the saved review ledger")
        return await self.commons.discover_exact(request, self.accepted[request.id])


async def main():
    studio = Studio(ROOT / "projects/live")
    with studio.repo.lock(PROJECT):
        project = studio.repo.load(PROJECT)
        if (
            project.version != 1
            or project.state != State.LONGFORM_VISUAL_PLANNING
            or project.pending()
            or not project.last_error
            or "chapter visual beats must fill the chapter duration" not in project.last_error
        ):
            raise ValueError("Project no longer matches the reviewed frame-timing failure")
        original = project.model_dump(mode="json")
        root = studio.repo.project_dir(PROJECT)
        trace = [
            a
            for a in project.current_artifacts("provider_usage")
            if "longform-visual-plan-attempt-" in a.path
        ][-1]
        records = json.loads(studio.repo.verify(project, trace).read_text(encoding="utf-8"))
        planner_records = [r for r in records if r.get("chapter_id")]
        if [r["chapter_id"] for r in planner_records] != ["ch1", "ch1", "ch2", "ch2", "ch3", "ch3"]:
            raise ValueError("Saved planner responses do not match the expected chapter sequence")
        before = [c.target_duration for c in project.spec.chapters]
        after = chapter_frame_durations(project.spec.brief.duration, project.spec.brief.fps, before)
        for chapter, duration in zip(project.spec.chapters, after, strict=True):
            chapter.target_duration = duration
        # Frame allocation is the only approved-script metadata being changed.
        checked = project.spec.model_dump(mode="json")
        for chapter, duration in zip(checked["chapters"], before, strict=True):
            chapter["target_duration"] = duration
        if checked != original["spec"]:
            raise ValueError("Recovery changed more than chapter timing")
        output = studio.repo.attempt_dir(project, "frame-timing-recovery")
        studio._json(project, output, "project-before.json", original, "local_recovery_snapshot")
        ledger = json.loads((root / "archival-reviews/v001.json").read_text(encoding="utf-8"))
        settings = Settings().model_copy(update=project.live_models)
        original_client = SimpleNamespace(
            settings=settings,
            cache=root / "provider-cache",
            trace=[],
            longform_creative_policy=project.longform_creative_policy,
        )
        replay = SavedVisualResponseReplay(original_client, planner_records)
        # The replay cannot continue live or post a new provider request.
        replay.http = HTTP()
        studio.live_client = replay
        studio.longform_visual_planner = OpenAILongFormVisualPlanner(replay)
        studio.authentic_media_discovery = ExistingAcceptedDiscovery(replay.http, ledger)
        project.longform_visual_plan_attempts = 0
        report = {
            "chapter_seconds_before": before,
            "chapter_seconds_after": after,
            "fps": project.spec.brief.fps,
            "total_frames": sum(round(d * project.spec.brief.fps) for d in after),
            "planning_responses_reused": len(planner_records),
            "new_openai_calls": 0,
            "approved_speech_unchanged": True,
            "original_trace": trace.path,
            "approval_granted": False,
        }
        try:
            await prepare_longform_visual_plan(studio, project, output)
            replay.assert_complete()
            await studio._request(project, "visual_plan", output)
            studio._transition(project, State.VISUAL_PLAN_APPROVAL)
            studio._json(project, output, "recovery.json", report, "local_recovery_report")
            studio.repo.save(project, "frame_timing_locally_recovered", report)
        except Exception as exc:
            project.last_error = str(exc)
            project.last_error_code = "provider_validation"
            studio.repo.save(project, "frame_timing_recovery_stopped", {"error": str(exc)})
            raise
        print(
            json.dumps(
                {
                    "project": PROJECT,
                    "state": project.state,
                    "new_openai_calls": 0,
                    "next_gate": "visual_plan",
                    "report": str(output / "recovery.json"),
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
