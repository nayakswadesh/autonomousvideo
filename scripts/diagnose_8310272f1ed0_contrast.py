"""Read-only replay of renderer contrast preflight; no project recovery or providers."""
import json
from pathlib import Path

from pilot_short_asset_selection import load_project
from render_short_asset_selection_pilot import existing_image
from autonomous_studio.rendering.editorial import scene, caption_sample_progresses, _HEADING_POLICIES
from autonomous_studio.rendering.object_motion import motion_sample_progresses
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/diagnostics/8310272f1ed0-contrast"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p = load_project("8310272f1ed0")
    state = p.model_dump_json()
    path = ROOT / "projects/live" / p.id / "project.json"
    before = digest(path)
    rows, context = [], []
    for shot in p.spec.shots:
        image = existing_image(p, shot.id)
        look = next(s for s in p.spec.presentation.shots if s.shot_id == shot.id)
        context.append(dict(shot_id=shot.id, kind=shot.kind, motion=shot.motion,
                            duration=shot.duration, start=shot.start, title=shot.title,
                            headline=look.headline, image=str(image), strategy=look.visual_strategy,
                            speech=" ".join(v.spoken_text for v in shot.voice_segments)))
        samples = set(caption_sample_progresses(p, shot))
        samples.update((.05, .25, .5, .75, .95))
        samples.update(motion_sample_progresses(shot, p))
        for progress in sorted(samples):
            boxes = []
            frame = scene(p, shot, progress, image, records=boxes)
            for box in boxes:
                rows.append(dict(shot_id=shot.id, progress=progress, **box))
            bad = [b for b in boxes if b.get("contrast_estimate", 99) < 4.5]
            if bad:
                frame.save(OUT / f"{shot.id}-{progress:.5f}.png")
        print(f"Checked {shot.id}", flush=True)
    violations = [r for r in rows if r.get("contrast_estimate", 99) < 4.5]
    policies = [dict(key=str(k), choices=v.choices) for k, v in _HEADING_POLICIES.items()]
    write_json(OUT / "preflight.json", dict(project_id=p.id, version=p.version, state=p.state,
                                            violations=violations, context=context, rows=rows, policies=policies))
    assert p.model_dump_json() == state
    assert digest(path) == before
    assert load_project(p.id).model_dump_json() == state
    print(json.dumps(dict(violations=violations, boxes_checked=len(rows)), ensure_ascii=True))


if __name__ == "__main__":
    main()
