"""Small offline structural checks and three-topic contact sheets."""
import json
from pathlib import Path
from PIL import Image, ImageDraw

from short_shot_design_engine import FlowStage, Part, flow, cutaway, copy
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/reusable-shorts-shot-types"


def main():
    rows = json.loads((OUT / "results.json").read_text("utf-8"))
    assert len(rows) == 6
    assert all(r["qa"]["decodable"] and r["qa"]["has_audio"] for r in rows)
    assert len({r["engine_sha256"] for r in rows}) == 1
    bg = Image.new("RGB", (540, 960), "#44707a")
    graphic = Image.new("RGBA", (90, 90), (130, 220, 210, 255))
    for n in (2, 3, 4):
        stages = [FlowStage(f"Stage {i+1}", "Short explanation", graphic, i, f"cue {i}") for i in range(n)]
        for t in (0, 1.5, 6):
            assert flow(bg, "A topic-independent process", stages, t).size == (540, 960)
    for n in (2, 3):
        parts = [Part(f"Part {i+1}", "Spatial role", ((i+1)/(n+1), .5), i, f"cue {i}") for i in range(n)]
        for t in (0, .5, 6):
            assert cutaway(bg, "A topic-independent section", graphic, graphic, parts, t).size == (540, 960)
    for family in ("process_flow", "spatial_cutaway"):
        selected = [r for r in rows if r["family"] == family]
        assert len(selected) == 3
        board = Image.new("RGB", (1080, 700), "#091d23")
        for i, r in enumerate(selected):
            im = Image.open(OUT / family / r["key"] / "proposed.png").convert("RGB")
            board.paste(im.resize((350, 622), Image.Resampling.LANCZOS), (i*360+5, 60))
            copy(ImageDraw.Draw(board), r["key"].title(), (i*360+12, 15, 335, 36), 26, bold=True)
        board.save(OUT / f"{family}-three-topics.png")
    write_json(OUT / "verification.json", {
        "six_examples": True, "three_subjects_per_family": True,
        "all_comparison_clips_decodable_with_original_audio": True,
        "same_recorded_renderer_hash_for_all_examples": True,
        "flow_2_3_4_stage_checks": "passed",
        "cutaway_2_3_part_checks": "passed",
        "no_production_or_live_project_writes": True,
        "current_renderer_sha256": digest(Path(__file__).with_name("short_shot_design_engine.py")),
        "limitations": ["No automated planner/asset-acquisition test", "No full production contrast or caption QA", "Schematic artwork requires factual review"]})
    print("Six comparison clips and generic slot-count checks passed.")


if __name__ == "__main__":
    main()
