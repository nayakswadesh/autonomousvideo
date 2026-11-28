"""Replay paid research offline, then optionally queue its framework-fixed continuation."""

import argparse
import asyncio
import json
import shutil
from pathlib import Path

from autonomous_studio.config import Settings
from autonomous_studio.domain.models import State
from autonomous_studio.providers.longform import OpenAILongFormResearch
from autonomous_studio.providers.openai import OpenAIClient
from autonomous_studio.storage.repository import digest
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "9dac2f109665"
EVIDENCE = "28b24553b1de3d397c33df702ada484475fbfedca17570dccff484852f7a4ef3"
CONVERSION = "b84b643d8a72f608b38e99516f56f263da313897377cb88afd4260224042513f"
RESPONSE = "resp_0be8c2a85f74af46006afaaea5fc5087d2af360aee6cac4a9d"


class NoNetwork:
    async def json(self, *args, **kwargs):
        raise AssertionError("Recovery must use saved research responses; no network permitted")


async def main(apply=False):
    studio = Studio(ROOT / "projects/live")
    project = studio.repo.load(PROJECT)
    if (
        project.version != 1 or project.state != State.LONGFORM_FOUNDATION_READY
        or project.pending() or project.last_error_code != "provider_validation"
        or "claims.5.numeric" not in (project.last_error or "")
        or "value is above upper bound" not in (project.last_error or "")
    ):
        raise ValueError("Project no longer matches the reviewed research failure")
    root = studio.repo.project_dir(PROJECT)
    cache = root / "provider-cache"
    conversion_path = cache / f"{CONVERSION}.json"
    response = json.loads(conversion_path.read_text(encoding="utf-8"))
    if response.get("id") != RESPONSE or response.get("status") != "completed":
        raise ValueError("Unexpected saved conversion response")
    original_hash = digest(conversion_path)
    replay = ROOT / "output/diagnostics/research-bounds-20261116/provider-cache"
    replay.mkdir(parents=True, exist_ok=True)
    for key in (EVIDENCE, CONVERSION):
        shutil.copyfile(cache / f"{key}.json", replay / f"{key}.json")
    settings = Settings.environment().model_copy(update=project.live_models)
    client = OpenAIClient(settings, replay, NoNetwork())
    client.longform_creative_policy = project.longform_creative_policy
    research = await OpenAILongFormResearch(client).research(
        project.spec.brief, project.longform_research_plan
    )
    corrections = client.trace[-1].get("research_numeric_normalizations", [])
    if (
        len(client.trace) != 2 or not all(item["cache_hit"] for item in client.trace)
        or client.trace[-1]["cache_key"] != CONVERSION
        or len(corrections) != 1 or corrections[0]["claim_id"] != "c6"
        or corrections[0]["after"] != {"lower": 3.45, "upper": 3.5}
    ):
        raise ValueError("Replay did not match the authorized narrow normalization")
    report = {
        "project": PROJECT, "version": project.version,
        "response_id": RESPONSE, "original_response_sha256": original_hash,
        "research_provider_calls": 0, "cached_responses_replayed": len(client.trace),
        "claims_validated": len(research.claims), "sources_validated": len(research.sources),
        "normalizations": corrections, "approval_granted": False,
    }
    if apply:
        with studio.repo.lock(PROJECT):
            current = studio.repo.load(PROJECT)
            if current.model_dump_json() != project.model_dump_json():
                raise ValueError("Project changed during verification; no recovery applied")
            rejected = cache / f"{CONVERSION}.rejected.json"
            rejection = json.loads(rejected.read_text(encoding="utf-8"))
            if (
                rejection.get("response_id") != RESPONSE
                or "value is above upper bound" not in rejection.get("reason", "")
                or digest(conversion_path) != original_hash
            ):
                raise ValueError("Saved provider/rejection receipts changed")
            output = studio.repo.attempt_dir(current, "research-bounds-recovery")
            studio._json(current, output, "project-before.json",
                         current.model_dump(mode="json"), "local_recovery_snapshot")
            studio._json(current, output, "original-rejection.json", rejection,
                         "local_recovery_original_rejection")
            studio._json(current, output, "validated-research.json",
                         research.model_dump(mode="json"), "local_recovery_validated_research")
            report["resume_queued"] = True
            studio._json(current, output, "recovery.json", report, "local_recovery_report")
            rejected.unlink()  # Only the validated rejection marker; original response unchanged.
            current.last_error = current.last_error_code = None
            studio.repo.save(current, "research_numeric_bounds_recovery_requested", report)
            report["report"] = str(output / "recovery.json")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    asyncio.run(main(parser.parse_args().apply))
