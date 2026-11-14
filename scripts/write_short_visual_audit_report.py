"""Editorial synthesis of the saved read-only 30-project snapshot."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "output/analysis/recent-30-shorts-visual-audits"

# These are human editorial assessments of the narration, not further model calls.
NOTES = {
    ("5aa797ec4e42", "shot-03"): ("Strong", "A polyp has named exterior and interior parts; a labelled schematic adds information."),
    ("06257470409c", "shot_02"): ("Conditional", "Hidden channel geometry is relevant, but no measured shape or dimensions are supplied; use a clearly conceptual section."),
    ("23d0aa9e2336", "shot-2"): ("Strong", "The cup around a seed is a direct inside/outside relationship."),
    ("23d0aa9e2336", "shot-4"): ("Strong", "Eating fruit and passing the intact seed is an explicit narrated sequence."),
    ("8eeaa9c2cb10", "shot_03"): ("Conditional", "This shot narrates one premature action. A multi-step flow needs adjacent spoken context; do not invent intermediate operations."),
    ("7d26ace2ea94", "shot_02"): ("Strong", "Locating the internal sound-producing anatomy adds more than a whale profile alone."),
    ("7d26ace2ea94", "shot_03"): ("Strong", "Above 200 dB is an open lower bound, not a closed interval or exact point."),
    ("7d26ace2ea94", "shot_07"): ("Strong", "Up to 70 km is a modelled upper bound; do not portray it as a measured typical distance."),
    ("d2c20ef7b047", "shot2"): ("Strong", "Food-derived chemicals accumulating in skin supports a qualified source-to-destination flow."),
    ("8efb96b0789d", "shot-02"): ("Strong", "The location of sensitive tissue inside the small leaf joint is spatial information."),
    ("8efb96b0789d", "shot-03"): ("Strong", "Contact and ion/water movement form an explicit causal progression."),
    ("8efb96b0789d", "shot-04"): ("Strong", "Water loss, pressure drop and folding are three explicit causal stages."),
    ("8f6651918976", "shot_03"): ("Strong", "A Sun-layer schematic directly separates corona entry from a surface landing."),
    ("8f6651918976", "shot_04"): ("Conditional", "A dimension marker on a shield image may add enough clarity without a separate cutaway scene."),
    ("8f6651918976", "shot_07"): ("Conditional", "Sparse particles and less energy transfer can be shown with an image overlay; a multi-stage process is not necessary."),
    ("890840d02992", "shot_02"): ("Strong", "Anatomical location and muscle-to-tendon continuity benefit from a labelled cutaway."),
    ("77f45ea42919", "sh3"): ("Strong", "The radioactive source being inside equipment is an explicit containment relationship; avoid inventing a specific device layout."),
    ("99a941f3caca", "shot_02"): ("Strong", "350,000-400,000 is an interval; retain the study/date qualification and avoid an invented midpoint."),
    ("f6433923316b", "shot04"): ("Weak", "The sentence states one causal relationship. A downward force arrow on the bird is likely clearer than a separate process diagram."),
    ("2e9783841fa7", "shot_06"): ("Conditional", "This is evidence plus a model leading to an inference, not a physical process. A convergence treatment or improved study diagram fits better."),
    ("982ecc92b54e", "s6"): ("Strong", "Locating plates in the outer shell is genuine structural information."),
    ("982ecc92b54e", "s7"): ("Strong", "One plate below another is directly spatial; preserve the motion as well as the section."),
    ("6cea25c59921", "shot_2"): ("Strong", "An inhabited-to-evacuated settlement provides two spoken states; do not fabricate damage or authentic historical photographs."),
    ("0d203993f976", "shot_4"): ("Weak", "The sentence does not name the readings or inference steps. An instrument image can communicate it without an invented flow."),
    ("eb4db99693f3", "shot_2"): ("Strong", "Two intervals with different units need separately labelled scales, not directly comparable bar lengths."),
    ("eb4db99693f3", "shot_4"): ("Strong", "Storage followed by later consumption is a clear two-stage temporal relationship; retain the may qualifier."),
    ("5007302cd086", "shot_02"): ("Conditional", "Light and motion are inputs to an inference. Connected study-design cards may suffice; do not portray weighing as a direct observation."),
    ("5007302cd086", "shot_03"): ("Strong", "Radiation has two narrated effects; use branches for heating and erosion rather than inventing a strict heat-then-erosion sequence."),
    ("5007302cd086", "shot_05"): ("Strong", "The estimate and plus/minus amount can be explicit; do not invent a confidence level or probability distribution."),
    ("c2326fc45c0d", "shot3"): ("Conditional", "The underground journey is relevant, but precise routes and cross-sectional geology are not supplied; use an illustrative schematic."),
    ("1297bf74db9b", "shot_05"): ("Conditional", "Attack followed by display is an observed sequence; arrows must not imply proven successful deterrence."),
    ("a32801701a96", "shot3"): ("Strong", "Interaction, charged particle and emitted light are an explicit explanatory chain."),
    ("79ed9067c79e", "shot_3"): ("Conditional", "A cutaway can locate the brain, but cannot itself establish the proposed protective mechanism; preserve the simulation qualifiers."),
}


def main():
    rows = json.loads((OUT / "projects.json").read_text(encoding="utf-8"))
    summary = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
    flat = []
    for project in rows:
        for item in project["opportunities"]:
            assessment, note = NOTES[(project["id"], item["shot_id"])]
            flat.append({"project_id": project["id"], "topic": project["topic"],
                         "audit_version": project["audit_version"], **item,
                         "editorial_assessment": assessment, "editorial_note": note})
    assert len(flat) == len(NOTES) == 33
    counts = Counter(item["editorial_assessment"] for item in flat)
    (OUT / "reviewed-opportunities.json").write_text(
        json.dumps(flat, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "reviewed-opportunities.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)
    report = ["# Review of the latest 30 Shorts visual-type audits\n",
              "Snapshot reviewed 3 November 2026 (Asia/Kolkata). Projects were selected by "
              "creation time, not latest update time, so a revised old project does not count "
              "as a fresh project. The sample spans 6 October-3 November 2026. It includes "
              "29 completed projects and one in ASSETS_PREPARING. No production state was changed.\n",
              "## Findings\n",
              "All 30 projects have audits. All 203 shots have an assessment, all suggested shot "
              "IDs map to saved shots, and the audit versions match current project versions. "
              "170 assessments prefer the existing type; 33 suggest one of the four alternatives. "
              "22 projects contain at least one suggestion. Counts are one latest saved audit per "
              "distinct project, not accumulated draft counts.\n",
              "| Suggested addition | Shots | Distinct projects | Share of assessed shots |\n"
              "| --- | ---: | ---: | ---: |"]
    for kind in ("process_flow", "spatial_cutaway", "range_estimate", "before_after"):
        n = summary["audit_counts"][kind]
        report.append(f"| {kind} | {n} | {len(summary['projects_by_type'][kind])} | {n/203:.1%} |")
    report += ["\n22 of the 33 suggestions concern existing hero-image shots. That signals a "
               "need to explain relationships within imagery, not a mandate to replace good "
               "images with text diagrams.\n",
               "## What the audit can and cannot establish\n",
               "The production prompt restricts this advisory to exactly four possible additions: "
               "process_flow, spatial_cutaway, before_after and range_estimate. It is not an "
               "open-ended search for every missing visual type. The same director call chooses "
               "the production shot and supplies the advisory suggestion; it is not an independent "
               "visual quality assessment, renderer feasibility check or viewer-retention experiment.\n",
               "The audit asks whether an alternative would materially clarify the same narrated "
               "claim, with a short rationale. It cannot establish that a complex new animation is "
               "justified or that the necessary geometry, stage descriptions or numerical semantics "
               "are available. My review of all 33 suggestions classifies "
               f"{counts['Strong']} as strong candidates, {counts['Conditional']} as conditional, "
               f"and {counts['Weak']} as weak candidates for a new standalone shot type. These "
               "are editorial judgements, not new model scores or measured outcomes.\n",
               "## Recommended interpretation\n",
               "**Process flow:** Highest frequency, but distinguish physical causal sequences, "
               "temporal sequences and evidence-to-inference diagrams. Strong examples are "
               "touch-me-not water loss/pressure/folding and IceCube interaction/particle/light. "
               "Peregrine descent needs only a force arrow over imagery; Voyager's unnamed readings "
               "do not supply enough detail for a useful multi-step flow. Do not invent stages.\n",
               "**Spatial cutaway:** A close second, with recurring anatomy, containment and "
               "geology examples. Coral polyps, the whale nose and the yew cup/seed are useful "
               "pilots. An image-led labelled section may be better than a code-only diagram. "
               "For the Strid and Silfra, do not fabricate surveyed underground geometry. "
               "Your previous cutaway pilot was not persuasive: frequency here justifies another "
               "careful pilot, not automatic rollout.\n",
               "**Range estimate:** A smaller but coherent need. Support two-ended intervals, "
               "plus/minus uncertainty, open lower bounds and upper bounds as distinct behaviours. "
               "They must not all become a shaded min/max bar. Existing metric layouts already "
               "show qualifiers; a range treatment is justified when geometry makes the bounds "
               "easier to understand. Unlike units must retain separate scales.\n",
               "**Before/after:** One suggestion is not enough evidence to prioritise a general "
               "renderer now. A restrained paired-image treatment could pilot the settlement "
               "evacuation without inventing damage or claiming generated imagery is archival.\n",
               "## Suggested pilots, not implementation authorisation\n",
               "1. Process flow: 8efb96b0789d shot-04, and a32801701a96 shot3.\n"
               "2. Spatial cutaway: 7d26ace2ea94 shot_02, and 23d0aa9e2336 shot-2.\n"
               "3. Range display: 5007302cd086 shot_05 or 99a941f3caca shot_02.\n"
               "4. Keep before_after deferred unless a compelling pilot topic emerges.\n",
               "These should be comparisons with the current image/metric scene, preserving "
               "narration and factual scope. Long-form families offer reusable ideas, but their "
               "horizontal layouts and contracts are not drop-in Shorts implementations. "
               "No new renderer, audit rule or planner prompt has been implemented by this review.\n",
               "## All 30 projects\n",
               "| Project | Topic | Audited shots | Suggested additions |\n"
               "| --- | --- | ---: | --- |"]
    for row in rows:
        kinds = Counter(o["suggested_kind"] for o in row["opportunities"])
        text = ", ".join(f"{k} × {v}" for k, v in kinds.items()) or "Keep current"
        report.append(f"| {row['id']} | {row['topic'].strip(chr(34)).replace('|', '/')} | "
                      f"{row['audit_count']}/{row['shot_count']} | {text} |")
    report += ["\n## Every suggested addition, reviewed\n"]
    for kind in ("process_flow", "spatial_cutaway", "range_estimate", "before_after"):
        report.append(f"### {kind}\n")
        for item in flat:
            if item["suggested_kind"] != kind:
                continue
            report += [f"**{item['project_id']} / {item['shot_id']} — "
                       f"{item['editorial_assessment']}** ({item['current_kind']} → {kind})\n",
                       f"Topic: {item['topic']}\n", f"> {item['narration']}\n",
                       f"Saved advisory: {item['reason']}\n",
                       f"Review: {item['editorial_note']}\n"]
    report += ["## Evidence and reproducibility\n",
               "Read-only SQLite snapshot: `projects.json`; counts: `summary.json`; all 33 "
               "suggestions with narration, saved rationale and editorial notes: "
               "`reviewed-opportunities.json` / `reviewed-opportunities.csv`. Reproduce the "
               "snapshot with `scripts/review_recent_short_visual_audits.py` and the synthesis "
               "with `scripts/write_short_visual_audit_report.py`. If new projects are created, "
               "rerunning the snapshot changes which 30 are selected; the manual review map "
               "must then be updated rather than silently reusing old assessments.\n"]
    (OUT / "review.md").write_text("\n".join(report), encoding="utf-8")
    print(json.dumps({"assessments": dict(counts), "review": str(OUT / 'review.md')}))


if __name__ == "__main__":
    main()
