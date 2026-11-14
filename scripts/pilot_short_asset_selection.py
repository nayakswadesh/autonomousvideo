"""Isolated asset-choice prompt experiment; production modules and live projects are read-only."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

from autonomous_studio.config import Settings
from autonomous_studio.domain.longform_policy import LongFormCreativePolicy
from autonomous_studio.domain.models import AssetPlan, VideoProject
from autonomous_studio.providers.asset_planner import (
    OpenAIAssetPlanner,
    normalize_asset_plan,
    validate_asset_plan,
)
from autonomous_studio.providers.openai import OpenAIClient, output_text
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "projects/live"
OUT = ROOT / "output/shorts-asset-selection-pilot"
PROJECTS = ["06257470409c", "1297bf74db9b", "79ed9067c79e", "5007302cd086"]

GUIDANCE = """
Select image-backed versus standalone presentation by the spoken idea, not by a default
associated with its shot kind. Compare both options. Choose imagery when a recognisable
physical subject, setting, anatomy, object or relationship makes that exact spoken idea
easier to understand. Choose standalone graphics when the comparison, qualification,
inference or numerical relationship is the visual subject and an image would add only
decoration or compete for attention. Do not satisfy a quota or force more image shots.
Use existing visual_rationale to state concretely what the image contributes, or why a
standalone arrangement communicates better. Do not invent extra schema fields or visual
actions. Preserve uncertainty and approved narration. The image budget is a ceiling, not
a target. Reuse one relevant image across consecutive scenes where it actually fits.

ACTUAL SHORTS RENDERER CAPABILITIES (apply to both plain and image-backed versions):
- qualitative_comparison: two or three vertically stacked outlined text cards, populated
  from approved alternatives. Cards enter with existing cues. No automatic acquisition or
  drawing of animal silhouettes, icons, arrows, custom shapes, or connections between cards.
- study_design: two to four staged text/bullet entries from approved steps. It does not
  draw experiments, icons, samples, convergence diagrams or target-localised highlights.
- metric_pair: two stacked metric/text boxes, each with its existing cue; no shared scale.
- metric_set: stacked labelled-value cards; no new graphical system is inferred.
- big_metric: a prominent number and supporting text; plain version has a neutral motif.
- image-backed versions add ONE full-frame background image behind that SAME existing
  geometry. The image is not a separate illustration in each card and overlays do not
  automatically point to or track image objects. Do not claim they do in a rationale.
- titles occupy approximately the upper-middle third, cards/lists the middle-to-lower
  portion, and captions the bottom. Respect this occupied area in image composition.
  Keep the useful image subject visible, not concealed behind the text. If a proposed image
  cannot convey useful content in the remaining space, prefer the standalone option.
- Physical resemblance can benefit from genuine subject imagery, but do not invent proof
  of predator deception or use irrelevant animal pictures. Qualitative epistemic distinctions
  can work perfectly well as text cards. Observational study findings can benefit from
  meaningful physical context; neither study nor comparison automatically needs an image.
Generated images may provide a concrete unlabelled subject or physical illustration.
They must not fabricate scientific data, documentary evidence, chart geometry or extra text.
Do not promise bespoke diagrams or motion that the template cannot implement. No custom
rendering code will be generated from prose. No new shot types are available in this test.
"""

LEGAL_STRATEGIES = """
VALID STRATEGY NAMES, WITHOUT A DEFAULT PREFERENCE:
qualitative_comparison, study_design, metric_set: diagram OR image_with_diagram_overlay
OR archival_image_with_diagram_overlay. If an image is used behind their existing cards/list,
the strategy MUST include diagram_overlay, even if the image is just physical context.
metric_pair: diagram OR image_with_metric_overlay OR archival_image_with_metric_overlay.
big_metric: text_only_intentional OR image_with_metric_overlay
OR archival_image_with_metric_overlay.
timeline: image_with_timeline_overlay OR archival_image_with_timeline_overlay.
comparison/data_chart: chart OR image_with_chart_overlay OR archival_image_with_chart_overlay.
title/hero/rank/outro: generated_image OR archival_image. Map: map, with no assigned image.
These are naming/compatibility restrictions, not instructions to favour either presentation.
"""


def load_project(project_id):
    with sqlite3.connect(f"file:{(LIVE / 'studio.sqlite3').as_posix()}?mode=ro", uri=True) as db:
        row = db.execute("SELECT body FROM projects WHERE id=?", (project_id,)).fetchone()
    return VideoProject.model_validate_json(row[0])


class Captured(Exception):
    pass


class CaptureClient:
    def __init__(self, settings):
        self.settings = settings

    async def response(self, model, prompt, **kwargs):
        self.model, self.prompt, self.kwargs = model, prompt, kwargs
        raise Captured()


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    settings = Settings.environment().model_copy(update={"max_output_tokens": 8000})
    results = []
    for project_id in PROJECTS:
        project = load_project(project_id)
        folder = OUT / project_id
        folder.mkdir(exist_ok=True)
        source = LIVE / project_id / "project.json"
        before = digest(source)
        write_json(folder / "original-project.json", project.model_dump(mode="json"))
        capture = CaptureClient(settings)
        try:
            await OpenAIAssetPlanner(capture).plan(project.model_copy(deep=True))
        except Captured:
            pass
        original = (
            "Use diagram for qualitative_comparison, study_design and metric_set scenes, or "
            "image_with_diagram_overlay when an illustration helps; these are explanatory "
            "graphics, not numerical bar charts or dated timelines. "
        )
        assert capture.prompt.count(original) == 1, "Production prompt changed; inspect first"
        prompt = capture.prompt.replace(original, GUIDANCE + LEGAL_STRATEGIES + "\n", 1)
        frozen = [
            {
                "shot_id": look.shot_id,
                "eyebrow": look.eyebrow,
                "headline": look.headline,
                "annotation": look.annotation,
            }
            for look in project.spec.presentation.shots
        ]
        prompt += (
            "\nISOLATED COMPARISON CONTROL: Keep all existing display copy below EXACTLY "
            "unchanged, including null/empty values. Keep the same series_label. Choose "
            "image assignments and visual strategies afresh using the guidance above; "
            "do not infer that existing shot kind mandates a background choice. "
            "Narration, shot kind, timing, alternatives and numerical slots are locked.\n"
            + json.dumps(
                {
                    "series_label": project.spec.presentation.series_label,
                    "frozen_display_copy": frozen,
                },
                ensure_ascii=False,
            )
        )
        response_path = folder / "response.json"
        if not response_path.exists():
            (folder / "production-prompt.txt").write_text(capture.prompt, encoding="utf-8")
            (folder / "pilot-prompt.txt").write_text(prompt, encoding="utf-8")
        client = OpenAIClient(settings, folder / "cache")
        client.longform_creative_policy = LongFormCreativePolicy()  # no creative repair
        if response_path.exists():
            response = json.loads(response_path.read_text(encoding="utf-8"))
        else:
            response = await client.response(capture.model, prompt, **capture.kwargs)
            write_json(response_path, response)
        raw = AssetPlan.model_validate_json(output_text(response))
        write_json(folder / "raw-plan.json", raw.model_dump(mode="json"))
        raw_error, local_labels = None, []
        try:
            plan = normalize_asset_plan(project, raw)
            validate_asset_plan(project, plan)
        except (ValueError, TypeError) as exc:
            raw_error = str(exc)
            # Preserve the first request's failure. A local, explicitly recorded preview-only
            # correction changes the strategy NAME, not its requested visual or narration.
            if project_id == PROJECTS[0]:
                by_shot = {s.id: s for s in project.spec.shots}
                for look in plan.display:
                    if by_shot[look.shot_id].kind in {
                        "qualitative_comparison",
                        "study_design",
                        "metric_set",
                    } and look.visual_strategy in {"generated_image", "archival_image"}:
                        old = look.visual_strategy
                        look.visual_strategy = (
                            "archival_image_with_diagram_overlay"
                            if old == "archival_image"
                            else "image_with_diagram_overlay"
                        )
                        local_labels.append(
                            {"shot_id": look.shot_id, "from": old, "to": look.visual_strategy}
                        )
                validate_asset_plan(project, plan)
            else:
                write_json(folder / "validation.json", {"passed": False, "error": raw_error})
                print(f"{project_id}: first plan failed; no repair: {raw_error}", flush=True)
                results.append(
                    {
                        "project_id": project_id,
                        "validation_passed": False,
                        "error": raw_error,
                        "usage": response.get("usage"),
                    }
                )
                write_json(OUT / "results.json", results)
                continue
        write_json(
            folder / "validation.json",
            {
                "raw_passed": raw_error is None,
                "raw_error": raw_error,
                "preview_passed": True,
                "preview_only_strategy_renaming": local_labels,
            },
        )
        write_json(folder / "pilot-plan.json", plan.model_dump(mode="json"))
        prior = {look.shot_id: look for look in project.spec.presentation.shots}
        changes = []
        for look in plan.display:
            old = prior[look.shot_id]
            copy_same = all(
                getattr(look, key) == getattr(old, key)
                for key in ("eyebrow", "headline", "annotation")
            )
            changes.append(
                {
                    "shot_id": look.shot_id,
                    "kind": next(s.kind for s in project.spec.shots if s.id == look.shot_id),
                    "previous": old.visual_strategy,
                    "proposed": look.visual_strategy,
                    "copy_unchanged": copy_same,
                    "rationale": look.visual_rationale,
                }
            )
        assert digest(source) == before
        record = {
            "project_id": project_id,
            "topic": project.spec.brief.topic,
            "requested_model": capture.model,
            "model": response.get("model"),
            "usage": response.get("usage"),
            "validation_passed": True,
            "raw_validation_passed": raw_error is None,
            "preview_only_strategy_renaming": local_labels,
            "image_budget": project.auto_assets.max_image_requests,
            "planned_generated_images": sum(i.source_type == "generated" for i in plan.images),
            "live_project_sha256": before,
            "changes": changes,
        }
        write_json(folder / "assessment-input.json", record)
        results.append(record)
        write_json(OUT / "results.json", results)
        print(json.dumps(record, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
