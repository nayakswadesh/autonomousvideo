"""Offline review pack: existing scene contracts, assets, narration and measured cues."""

from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw
from pydantic import TypeAdapter

from autonomous_studio.rendering.editorial import face
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.rendering.semantic_diagrams import Scene, render_frame
from autonomous_studio.rendering.semantic_variants import NAMES, VARIANTS, render_variant

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/treatment-variants-review"
SOURCES = [
    ("Bounded statement", "0414b832065b", "v004-chapter-2-c400da55", "ch2-beat4"),
    ("Juxtaposition", "97440dde8519", "v001-chapter-1-7bde33d0", "ch1-beat2"),
    ("Mosaic", "0414b832065b", "v005-chapter-1-82e2adbe", "ch1-beat3"),
    ("Signal to inference", "3d2237d40117", "v002-chapter-3-eaa7e7db", "ch3-beat2"),
]


def heading(image, text, xy, size=28, fill="#edf4f4"):
    ImageDraw.Draw(image).text(xy, text, font=face(size, display=True), fill=fill)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ffmpeg = FFmpeg()
    manifest, cards, compares = [], [], []
    for number, (name, project, folder, beat) in enumerate(SOURCES, 1):
        directory = ROOT / "projects/live" / project / "artifacts" / folder
        plan = json.loads((directory / "motion-plan.json").read_text(encoding="utf-8"))
        shot = next(s for s in plan["shots"] if s["id"] == beat)
        scene = TypeAdapter(Scene).validate_python(shot["scene"])
        original = scene.model_dump_json()
        duration = shot["end"] - shot["start"]
        key = scene.treatment
        target = OUT / key
        target.mkdir(exist_ok=True)
        audio = target / "original-audio.wav"
        ffmpeg.run(
            [
                "-ss",
                shot["start"],
                "-i",
                directory / "chapter.mp4",
                "-t",
                duration,
                "-vn",
                "-c:a",
                "pcm_s16le",
                audio,
            ]
        )
        baseline = target / "baseline.mp4"
        ffmpeg.run(
            [
                "-ss",
                shot["start"],
                "-i",
                directory / "chapter.mp4",
                "-t",
                duration,
                "-vf",
                "scale=1280:720",
                "-r",
                24,
                "-c:v",
                "libx264",
                "-threads",
                1,
                "-preset",
                "veryfast",
                "-crf",
                20,
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
                baseline,
            ]
        )
        stills = [
            render_frame(scene, duration - 0.05, size=(1920, 1080), presentation="production")
        ]
        stills[0].save(target / "baseline.png")
        variants = VARIANTS[(scene.family, scene.treatment)]
        for variant in variants:
            records = []
            still = render_variant(
                scene, duration - 0.05, variant, size=(1920, 1080), records=records
            )
            still.save(target / f"{variant}.png")
            stills.append(still)
            (target / f"{variant}-layout.json").write_text(
                json.dumps(records, indent=2), encoding="utf-8"
            )
            silent = target / f"{variant}-silent.mp4"
            if not (target / f"{variant}.mp4").exists():
                frames = (
                    render_variant(scene, i / 24, variant, size=(1280, 720))
                    for i in range(math.ceil(duration * 24))
                )
                ffmpeg.encode(frames, 1280, 720, 24, silent)
                ffmpeg.mux(silent, audio, target / f"{variant}.mp4")
            print(f"Ready: {key} / {variant}", flush=True)
        labels = ["Current production", *[NAMES[v] for v in variants]]
        board = Image.new("RGB", (2520, 685), "#101d2a")
        heading(board, f"{number:02d}   {name.upper()}", (36, 24), 38)
        heading(
            board,
            "Same approved words, illustrations and spoken cues / two additional visual treatments",
            (36, 78),
            23,
            "#b4cbd4",
        )
        for i, (still, label) in enumerate(zip(stills, labels, strict=True)):
            x = 36 + i * 828
            heading(board, label, (x, 135), 27)
            board.paste(still.resize((792, 446), Image.Resampling.LANCZOS), (x, 182))
        heading(
            board,
            f"{project} / {beat}   |   Review only: production unchanged",
            (36, 649),
            21,
            "#b4cbd4",
        )
        board.save(target / "design-board.png")
        cards.append((name, variants, stills[1:]))
        bar = Image.new("RGB", (1920, 54), "#101d2a")
        for i, label in enumerate(labels):
            heading(bar, label, (i * 640 + 16, 12), 23)
        bar.save(target / "comparison-labels.png")
        comparison = target / "comparison.mp4"
        ffmpeg.run(
            [
                "-i",
                baseline,
                "-i",
                target / f"{variants[0]}.mp4",
                "-i",
                target / f"{variants[1]}.mp4",
                "-i",
                target / "comparison-labels.png",
                "-filter_complex",
                "[0:v]scale=640:360[a];[1:v]scale=640:360[b];[2:v]scale=640:360[c];[a][b][c]hstack=inputs=3,pad=1920:414:0:54:color=0x101d2a[base];[base][3:v]overlay=0:0[v]",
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
        compares.append(comparison)
        assert scene.model_dump_json() == original
        manifest.append(
            {
                "name": name,
                "project": project,
                "beat": beat,
                "source": str(directory / "chapter.mp4"),
                "start": shot["start"],
                "duration": duration,
                "scene": scene.model_dump(mode="json"),
                "variants": list(variants),
                "qa": ffmpeg.inspect(comparison),
            }
        )
    overview = Image.new("RGB", (1680, 2260), "#101d2a")
    heading(overview, "EIGHT ADDITIONAL DESIGNS", (34, 24), 44)
    heading(
        overview,
        "Existing contracts / original speech timing / no production changes",
        (34, 80),
        25,
        "#b4cbd4",
    )
    for row, (name, variants, stills) in enumerate(cards):
        top = 145 + row * 500
        heading(overview, name.upper(), (34, top), 28)
        for col, (variant, still) in enumerate(zip(variants, stills, strict=True)):
            x = 34 + col * 826
            heading(overview, NAMES[variant], (x, top + 44), 25, "#b4cbd4")
            overview.paste(still.resize((792, 446), Image.Resampling.LANCZOS), (x, top + 84))
    overview.save(OUT / "overview.png")
    concat = OUT / "reel-inputs.txt"
    concat.write_text("\n".join(f"file '{p.as_posix()}'" for p in compares), encoding="utf-8")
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
            OUT / "comparison-reel.mp4",
        ]
    )
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    sections = []
    for name, variants, _ in cards:
        key = next(row["scene"]["treatment"] for row in manifest if row["name"] == name)
        sections.append(
            f'<section><h2>{name}</h2><a href="{key}/design-board.png">'
            f'<img src="{key}/design-board.png"></a><video controls preload="metadata" '
            f'src="{key}/comparison.mp4"></video><div class="individual">'
            + "".join(
                f'<article><h3>{NAMES[v]}</h3><video controls preload="none" '
                f'poster="{key}/{v}.png" src="{key}/{v}.mp4"></video></article>'
                for v in variants
            )
            + "</div></section>"
        )
    (OUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Treatment design review</title>'
        '<style>body{background:#101d2a;color:#edf4f4;font:18px system-ui;max-width:1500px;'
        'margin:40px auto;padding:0 24px}p{color:#b4cbd4}section{margin:60px 0}'
        'img,video{width:100%;border-radius:10px}video{margin:16px 0}'
        '.individual{display:grid;grid-template-columns:1fr 1fr;gap:28px}'
        'h3{font-size:20px}</style><h1>Eight additional visual designs</h1>'
        '<p>Current production on the left; two new designs in the middle and right. '
        'Original narration and measured cue timing are reused. Individual variants omit '
        'burned-in subtitles to isolate the design; the bottom caption area remains reserved. '
        'No project state, assets or production routing changed.</p>'
        + "".join(sections),
        encoding="utf-8",
    )
    print(OUT / "index.html", flush=True)


if __name__ == "__main__":
    main()
