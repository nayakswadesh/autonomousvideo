"""Reuse the saved closing response after removal of a false semantic prerequisite."""

import json
from pathlib import Path

from autonomous_studio.domain.models import State
from autonomous_studio.storage.repository import digest
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "4d8ed95f0067"
KEY = "a4a08ca2f92752f0d52a798c70a05792f1973ec29b822d0f2fd020062b62cd9f"
REASON = "semantic diagram needs claim links to the approved speech"


def main():
    studio = Studio(ROOT / "projects/live")
    with studio.repo.lock(PROJECT):
        project = studio.repo.load(PROJECT)
        if (
            project.version != 1
            or project.state != State.LONGFORM_SEMANTIC_PLANNING
            or project.pending()
            or project.last_error
            != ("Family-first scene ch3-beat5 failed first-draft validation: " + REASON)
        ):
            raise ValueError("Project no longer matches the reviewed semantic failure")
        root = studio.repo.project_dir(PROJECT)
        cache = root / "provider-cache" / f"{KEY}.json"
        rejected = cache.with_name(f"{KEY}.rejected.json")
        response = json.loads(cache.read_text(encoding="utf-8"))
        rejection = json.loads(rejected.read_text(encoding="utf-8"))
        if (
            response.get("status") != "completed"
            or rejection.get("response_id") != response["id"]
            or rejection.get("reason") != REASON
        ):
            raise ValueError("Saved response or rejection changed; inspect before recovery")
        output = studio.repo.attempt_dir(project, "semantic-claims-recovery")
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
            "original-rejection.json",
            rejection,
            "local_recovery_original_rejection",
        )
        report = {
            "cached_response_sha256": digest(cache),
            "response_id": response["id"],
            "revalidated_scene": "ch3-beat5",
            "new_recovery_model_calls": 0,
            "approved_spec_unchanged": True,
            "completed_semantic_chapters_retained": list(project.longform_semantic_decisions),
            "prepared_voice_blocks_retained": len(project.longform_voices),
        }
        studio._json(project, output, "recovery.json", report, "local_recovery_report")
        rejected.unlink()
        project.last_error = project.last_error_code = None
        studio.repo.save(project, "semantic_claim_prerequisite_recovery_requested", report)
        print(
            json.dumps(
                {
                    "project": PROJECT,
                    "resume_queued": True,
                    "completed_semantic_chapters_retained": list(
                        project.longform_semantic_decisions
                    ),
                    "cached_response_reusable": True,
                    "report": str(output / "recovery.json"),
                }
            )
        )


if __name__ == "__main__":
    main()
