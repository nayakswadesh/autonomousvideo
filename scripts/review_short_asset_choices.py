"""Read-only review of image-versus-code choices in the saved 30-project sample."""
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/analysis/recent-30-shorts-visual-audits"
sample = json.loads((OUT / "projects.json").read_text(encoding="utf-8"))
ids = {r["id"] for r in sample}
db = sqlite3.connect(f"file:{(ROOT / 'projects/live/studio.sqlite3').as_posix()}?mode=ro", uri=True)
projects = [json.loads(r[0]) for r in db.execute("SELECT body FROM projects")]
db.close()
data, missing = [], []
counts, strategies = defaultdict(Counter), Counter()
code = {"big_metric", "metric_pair", "metric_set", "map", "comparison", "data_chart",
        "timeline", "qualitative_comparison", "study_design"}
for project in projects:
    if project["id"] not in ids:
        continue
    presentation = project["spec"].get("presentation")
    if not presentation:
        missing.append(project["id"])
        continue
    shots = {s["id"]: s for s in project["spec"]["shots"]}
    for look in presentation["shots"]:
        shot = shots[look["shot_id"]]
        strategies[look["visual_strategy"]] += 1
        if shot["kind"] not in code:
            continue
        image = bool(look.get("image_ref"))
        counts[shot["kind"]]["image_backed" if image else "standalone"] += 1
        data.append({"project": project["id"], "topic": project["spec"]["brief"]["topic"],
                     "shot_id": shot["id"], "kind": shot["kind"],
                     "strategy": look["visual_strategy"], "image": image,
                     "rationale": look["visual_rationale"],
                     "narration": " ".join(v["spoken_text"]
                                            for v in shot.get("voice_segments", []))})
(OUT / "asset-choice-review.json").write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
summary = {"counts": dict(counts), "strategies": dict(strategies),
           "projects_without_final_asset_plan": missing}
(OUT / "asset-choice-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))
for kind in ("qualitative_comparison", "study_design", "metric_pair"):
    for item in [r for r in data if r["kind"] == kind][:10]:
        print(json.dumps(item, ensure_ascii=True))
