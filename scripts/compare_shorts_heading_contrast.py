"""Read-only, local contrast pilot; never install its renderer into production.

Reuse approved art, text, geometry and camera motion. Choose one heading colour
and backing strength from nine sampled camera positions, then retain it throughout
the shot. Only large display text is changed; all other production logic is reused.
"""

import inspect
import json
import math
import sqlite3
from pathlib import Path

from PIL import Image, ImageDraw

from autonomous_studio.domain.models import VideoProject
from autonomous_studio.rendering import editorial
from autonomous_studio.rendering.contrast import BACKING_COLORS, local_backing
from autonomous_studio.rendering.ffmpeg import FFmpeg

ROOT = Path(__file__).resolve().parents[1] / "projects/live"
COLOURS = ("#f0efe8", "#101923")


def load_project(project_id):
    with sqlite3.connect(f"{(ROOT / 'studio.sqlite3').as_uri()}?mode=ro", uri=True) as db:
        row = db.execute("SELECT body FROM projects WHERE id=?", (project_id,)).fetchone()
    if not row:
        raise ValueError(f"Project not found: {project_id}")
    return VideoProject.model_validate_json(row[0])


def underlay(background, layer, bounds):
    return Image.alpha_composite(
        background.crop(bounds).convert("RGBA"), layer.crop(bounds)
    ).convert("RGB")


class HeadingPolicy:
    def __init__(self):
        self.samples = {}
        self.choices = {}

    def colour(self, value, original):
        return self.choices.get(value, {}).get("colour", original)

    def treatments(self, value, bounds, background, layer, colour):
        crops = [underlay(background, layer, box) for box in bounds]
        if value not in self.choices:
            self.samples.setdefault(value, []).extend(crops)
            return [(box, *local_backing(crop, (0, 0, *crop.size), colour))
                    for box, crop in zip(bounds, crops, strict=True)]
        choice = self.choices[value]
        results = []
        for box, crop in zip(bounds, crops, strict=True):
            backing = Image.new("RGB", crop.size, choice["backing"])
            composed = Image.blend(crop, backing, choice["alpha"] / 255)
            # Measure the displayed backing, not a hypothetical outline surrogate.
            # local_backing may propose extra protection; require none for this proof.
            extra, ratio, _ = local_backing(composed, (0, 0, *crop.size), colour)
            if extra:
                raise ValueError(f"Sampled heading backing insufficient: {value}")
            results.append((box, choice["alpha"], ratio, choice["backing"]))
        return results

    def choose(self):
        for value, crops in self.samples.items():
            candidates = []
            for colour in COLOURS:
                for backing in BACKING_COLORS:
                    # Use the same backing and strength for every line and camera sample.
                    for alpha in (*range(0, 256, 8), 255):
                        ratios = []
                        for crop in crops:
                            composed = Image.blend(
                                crop, Image.new("RGB", crop.size, backing), alpha / 255
                            )
                            extra, ratio, _ = local_backing(
                                composed, (0, 0, *crop.size), colour
                            )
                            if extra:
                                break
                            ratios.append(ratio)
                        else:
                            candidates.append({"colour": colour, "backing": backing,
                                               "alpha": alpha, "min_ratio": min(ratios)})
                            break
            if not candidates:
                raise ValueError(f"No readable heading treatment for {value}")
            self.choices[value] = min(candidates, key=lambda item: item["alpha"])


def pilot_renderer(policy):
    """Compile a private scene copy; production function and module globals stay intact."""
    if "_heading_policy" in inspect.signature(editorial.scene).parameters:
        # After cutover, compare the original experiment with its production implementation.
        def render(*args, **kwargs):
            return editorial.scene(*args, **kwargs, _heading_policy=policy)
        return render
    source = inspect.getsource(editorial.scene)
    marker = '        bounds_by_line = _text_line_bounds(glyphs, size)'
    assert source.count(marker) == 1
    source = source.replace(marker, '''        if display:
            color = pilot_policy.colour(value, color)
            coloured = Image.new("RGBA", glyphs.size, color)
            coloured.putalpha(glyphs.getchannel("A"))
            glyphs = coloured
''' + marker)
    marker = '        if records is not None and len(records) > before:'
    source = source.replace(marker, '''        if display:
            treatments = pilot_policy.treatments(
                value, bounds_by_line, background_small, layer, color
            )
''' + marker, 1)
    source = source.replace('"backing_alpha": 0 if display else max(item[1] for item in treatments)',
                            '"backing_alpha": max(item[1] for item in treatments)')
    source = source.replace('"outline_alpha": max(item[1] for item in treatments) if display else 0',
                            '"outline_alpha": 0')
    start = source.index('        if display and any(alpha for _, alpha, _, _ in treatments):')
    end = source.index('            panel = Image.new("RGBA", (540, 960))', start)
    source = source[:start] + '        if any(alpha for _, alpha, _, _ in treatments):\n' + source[end:]
    namespace = dict(vars(editorial), pilot_policy=policy)
    exec(compile(source, "<isolated-heading-contrast-pilot>", "exec"), namespace)
    return namespace["scene"]


def legacy_renderer():
    """Preserve the before view for this comparison tool only, never in production."""
    source = inspect.getsource(editorial.scene)
    if "_heading_policy" not in inspect.signature(editorial.scene).parameters:
        return editorial.scene
    source = source.replace("if display and image_path:", "if False:")
    source = source.replace("display and not image_path", "display")
    source = source.replace("_heading_policy = _shot_heading_policy(project, shot, image_path)",
                            "_heading_policy = None")
    namespace = dict(vars(editorial))
    exec(compile(source, "<isolated-legacy-contrast-comparison>", "exec"), namespace)
    return namespace["scene"]


def comparison(before, after):
    size = (540, 960)
    board = Image.new("RGB", (1080, 1008), "#101923")
    draw = ImageDraw.Draw(board)
    for x, label, frame in [(0, "BEFORE: white + outline", before),
                             (540, "AFTER: adaptive fill / local backing", after)]:
        draw.text((x + 14, 12), label, font=editorial.face(22), fill="white")
        board.paste(frame.resize(size, Image.Resampling.LANCZOS), (x, 48))
    return board


def main():
    manifest = []
    baseline = legacy_renderer()
    for project_id, shot_index in [("157ae4164473", 0), ("157ae4164473", 1),
                                    ("890840d02992", 0)]:
        project = load_project(project_id)
        shot = project.spec.shots[shot_index]
        look = next(item for item in project.spec.presentation.shots if item.shot_id == shot.id)
        asset = next(item for item in project.artifacts if item.id == look.image_ref)
        image = ROOT / project_id / asset.path
        output = ROOT / project_id / "comparisons/adaptive-heading-contrast" / shot.id
        output.mkdir(parents=True, exist_ok=True)
        policy = HeadingPolicy()
        render = pilot_renderer(policy)
        # Only render a detached model at phone-review resolution; originals stay untouched.
        review = project.model_copy(deep=True)
        review.spec.brief.width, review.spec.brief.height = 540, 960
        for index in range(9):
            render(review, shot, index / 8, image_path=image)
        policy.choose()
        before = baseline(project, shot, 0.65, image_path=image)
        after = render(project, shot, 0.65, image_path=image)
        before.save(output / "before.png")
        after.save(output / "after.png")
        comparison(before, after).save(output / "comparison.png")
        fps = 12
        def frames():
            for index in range(math.ceil(shot.duration * fps)):
                progress = index / (shot.duration * fps)
                yield comparison(
                    baseline(review, shot, progress, image_path=image),
                    render(review, shot, progress, image_path=image),
                )
        video = output / "side-by-side.mp4"
        ffmpeg = FFmpeg()
        ffmpeg.encode(frames(), 1080, 1008, fps, video)
        item = {"project": project_id, "shot": shot.id, "policies": policy.choices,
                "duration": shot.duration, "fps": fps, "audio": "silent comparison",
                "video": str(video), "probe": ffmpeg.inspect(video)}
        (output / "comparison.json").write_text(json.dumps(item, indent=2), encoding="utf-8")
        manifest.append(item)
        print(json.dumps(item), flush=True)
    return manifest


if __name__ == "__main__":
    main()
