"""Inspect fixed heading policy at a transient text position; read-only RCA."""
from pathlib import Path
from PIL import Image
from pilot_short_asset_selection import load_project
from render_short_asset_selection_pilot import existing_image
from autonomous_studio.rendering.editorial import scene
from autonomous_studio.rendering.contrast import HeadingContrastPolicy, local_backing
from autonomous_studio.storage.repository import write_json

OUT = Path(__file__).resolve().parents[1] / "output/diagnostics/8310272f1ed0-contrast"


def main():
    traces = []
    original = HeadingContrastPolicy.treatments
    def traced(policy, value, bounds, background, layer, colour):
        result = original(policy, value, bounds, background, layer, colour)
        if value.startswith("8 acute") and value in policy.choices:
            items = []
            for box, alpha, ratio, backing in result:
                crop = Image.alpha_composite(background.crop(box).convert("RGBA"), layer.crop(box)).convert("RGB")
                wanted_alpha, wanted_ratio, wanted_backing = local_backing(crop, (0, 0, *crop.size), colour)
                items.append(dict(bounds=box, actual_fixed_alpha=alpha, fixed_ratio=ratio,
                                  adaptive_alpha=wanted_alpha, adaptive_ratio=wanted_ratio,
                                  adaptive_backing=wanted_backing))
            traces.append(dict(text=value, choice=policy.choices[value], lines=items))
        return result
    HeadingContrastPolicy.treatments = traced
    p = load_project("8310272f1ed0")
    shot = next(s for s in p.spec.shots if s.id == "shot_05")
    path = existing_image(p, shot.id)
    out = []
    for width, height in ((1080,1920), (540,960)):
        review = p.model_copy(deep=True)
        review.spec.brief.width, review.spec.brief.height = width, height
        for progress in [i/8 for i in range(9)]+[.7027450980392157,.7220915032679739,.7456209150326798]:
            records = []
            scene(review, shot, progress, path, records=records)
            record = next(r for r in records if r["text"].startswith("8 acute"))
            out.append(dict(canvas=[width,height], progress=progress,
                            global_time=shot.start+progress*shot.duration, record=record, trace=traces[-1]))
    write_json(OUT / "transient-trace.json", out)
    for row in out:
        if row["record"]["contrast_estimate"] < 4.5:
            print(row)


if __name__ == "__main__":
    main()
