"""Resume after the approved community-close provenance validation fix."""
import json
from pathlib import Path

from autonomous_studio.domain.models import State
from autonomous_studio.workflow import Studio
from autonomous_studio.workflow.longform_production import preflight_longform_motion

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "4d8ed95f0067"


def main():
    studio = Studio(ROOT / "projects/live")
    with studio.repo.lock(PROJECT):
        project = studio.repo.load(PROJECT)
        if (project.version != 1 or project.state != State.LONGFORM_AUDIO_PREPARING
                or project.pending()
                or project.last_error != "Evidence-bearing shot ch3-beat5 needs claim IDs"):
            raise ValueError("Project changed from the reviewed failure; nothing resumed")
        before = project.model_dump(mode="json")
        preflight_longform_motion(project)
        if before != project.model_dump(mode="json"):
            raise ValueError("Read-only preflight unexpectedly changed the project")
        report = {"preflight": "passed", "approved_spec_unchanged": True,
                  "prepared_voice_blocks_retained": len(project.longform_voices),
                  "word_alignment_blocks_retained": len(project.longform_word_timings),
                  "recovery_provider_calls": 0, "approval_granted": False}
        output = studio.repo.attempt_dir(project, "close-provenance-recovery")
        studio._json(project, output, "project-before.json", before, "local_recovery_snapshot")
        studio._json(project, output, "recovery.json", report, "local_recovery_report")
        studio.repo.save(project, "community_close_preflight_revalidated", report)
    resumed = studio.request_retry(PROJECT, version=1)
    print(json.dumps({"project": PROJECT, "state": resumed.state,
                      "resume_queued": resumed.last_error is None,
                      "prepared_voice_blocks_retained": len(resumed.longform_voices),
                      "report": str(output / "recovery.json")}))


if __name__ == "__main__":
    main()
