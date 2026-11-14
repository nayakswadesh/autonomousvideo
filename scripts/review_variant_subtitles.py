"""Render review variants through the existing production caption painter."""
# ruff: noqa: I001 -- workflow initialisation must precede rendering imports

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw
from pydantic import TypeAdapter

from autonomous_studio.workflow import Studio  # noqa: F401 - initialise workflow imports
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.rendering.longform_motion import _caption, _captions, _font, _wrapped
from autonomous_studio.rendering.semantic_diagrams import Scene
from autonomous_studio.rendering.semantic_variants import NAMES, render_variant

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "output/treatment-variants-review"
OUT = SOURCE / "subtitles-refined"


def caption_at(cues, now):
    return next((text for start, end, text in cues if start <= now < end), "")


def caption_top(text):
    image = Image.new("RGB", (960, 540))
    lines = _wrapped(ImageDraw.Draw(image), text, _font("Barlow-Regular.ttf", 24), 860)
    return 540 - len(lines) * 30 - 28 - 10, len(lines)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    ffmpeg, audit, comparisons = FFmpeg(), [], []
    sections = []
    for row in rows:
        scene = TypeAdapter(Scene).validate_python(row["scene"])
        key = scene.treatment
        target = OUT / key
        target.mkdir(exist_ok=True)
        cues = _captions(Path(row["source"]).parent / "captions.srt")
        duration, start = row["duration"], row["start"]
        names, stills, movies = [], [], []
        for variant in row["variants"]:
            samples, collisions = [], []
            for i in range(math.ceil(duration * 24)):
                now = i / 24
                text = caption_at(cues, start + now)
                if not text:
                    continue
                records = []
                render_variant(scene, now, variant, records=records)
                top, lines = caption_top(text)
                overlaps = [r["role"] for r in records if any(b[3] > top for b in r["bounds"])]
                sample = {
                    "at": now,
                    "text": text,
                    "caption_top": top,
                    "caption_lines": lines,
                    "overlapping_roles": overlaps,
                }
                samples.append(sample)
                if overlaps:
                    collisions.append(sample)
            # Show the most demanding real caption alongside fully revealed content.
            chosen = max(
                samples, key=lambda x: (len(x["overlapping_roles"]), x["caption_lines"], x["at"])
            )
            image = render_variant(scene, chosen["at"], variant, size=(1920, 1080))
            _caption(image, chosen["text"])
            image.save(target / f"{variant}.png")
            stills.append(image)
            names.append(NAMES[variant])
            silent = target / f"{variant}-silent.mp4"
            movie = target / f"{variant}.mp4"
            previous = SOURCE / "subtitles" / key / f"{variant}.mp4"
            if (
                variant not in {"staggered_tiles", "spotlight_stack", "evidence_path"}
                and previous.exists()
                and not movie.exists()
            ):
                shutil.copy2(previous, movie)
            if not movie.exists():

                def frames():
                    for i in range(math.ceil(duration * 24)):
                        now = i / 24
                        frame = render_variant(scene, now, variant, size=(1280, 720))
                        text = caption_at(cues, start + now)
                        if text:
                            _caption(frame, text)
                        yield frame

                ffmpeg.encode(frames(), 1280, 720, 24, silent)
                ffmpeg.mux(silent, SOURCE / key / "original-audio.wav", movie)
            movies.append(movie)
            audit.append(
                {
                    "treatment": key,
                    "variant": variant,
                    "collision_frame_count": len(collisions),
                    "first_collision": collisions[0] if collisions else None,
                    "sample": chosen,
                    "qa": ffmpeg.inspect(movie),
                }
            )
            print(f"{variant}: {len(collisions)} subtitle collision frames", flush=True)
        board = Image.new("RGB", (2400, 820), "#101d2a")
        d = ImageDraw.Draw(board)
        d.text(
            (28, 22),
            row["name"] + " / production subtitles",
            font=_font("BarlowCondensed-Bold.ttf", 42),
            fill="white",
        )
        for i, (name, image) in enumerate(zip(names, stills, strict=True)):
            d.text(
                (28 + i * 1190, 88),
                name,
                font=_font("BarlowCondensed-Bold.ttf", 30),
                fill="#b4cbd4",
            )
            board.paste(image.resize((1150, 647), Image.Resampling.LANCZOS), (28 + i * 1190, 140))
        board.save(target / "subtitle-board.png")
        labels = Image.new("RGB", (1920, 60), "#101d2a")
        for i, name in enumerate(names):
            ImageDraw.Draw(labels).text(
                (20 + i * 960, 12), name, font=_font("BarlowCondensed-Bold.ttf", 28), fill="white"
            )
        labels.save(target / "labels.png")
        comparison = target / "comparison.mp4"
        ffmpeg.run(
            [
                "-i",
                movies[0],
                "-i",
                movies[1],
                "-i",
                target / "labels.png",
                "-filter_complex",
                "[0:v]scale=960:540[a];[1:v]scale=960:540[b];"
                "[a][b]hstack,pad=1920:600:0:60:color=0x101d2a[c];"
                "[c][2:v]overlay=0:0[v]",
                "-map",
                "[v]",
                "-map",
                "0:a:0",
                "-t",
                duration,
                "-r",
                24,
                "-c:v",
                "libx264",
                "-threads",
                1,
                "-preset",
                "veryfast",
                "-crf",
                19,
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
                comparison,
            ]
        )
        comparisons.append(comparison)
        sections.append(
            f'<h2>{row["name"]}</h2><img src="{key}/subtitle-board.png">'
            f'<video controls src="{key}/comparison.mp4"></video>'
            + "".join(
                f'<h3>{NAMES[v]}</h3><video controls preload="none" src="{key}/{v}.mp4"></video>'
                for v in row["variants"]
            )
            + '<h3>Two-line subtitle stress test (static typography test)</h3>'
            + f'<img src="{key}/two-line-stress-board.png">'
        )
    concat = OUT / "reel-inputs.txt"
    concat.write_text("\n".join(f"file '{p.as_posix()}'" for p in comparisons), encoding="utf-8")
    ffmpeg.run(
        [
            "-f",
            "concat",
            "-safe",
            0,
            "-i",
            concat,
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            OUT / "subtitle-comparison-reel.mp4",
        ]
    )
    (OUT / "audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    (OUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Subtitled design review</title>'
        "<style>body{background:#101d2a;color:white;font:18px system-ui;max-width:1500px;"
        "margin:40px auto;padding:24px}img,video{width:100%;margin:16px 0}h2{margin-top:60px}"
        "</style><h1>Refined variants with production subtitles</h1><p>Original chapter "
        "captions and production caption painter. No narration or scene timing changed. "
        "Captions that cross scene boundaries are retained exactly as in production.</p>"
        + "".join(sections),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
