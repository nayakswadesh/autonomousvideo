"""Offline design sketches, not production shot types or provider requests."""
from __future__ import annotations

import html
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from pilot_short_asset_selection import load_project
from render_short_asset_selection_pilot import existing_image
from autonomous_studio.rendering.editorial import face
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/shorts-flow-cutaway-designs"
INK = "#f5f3e9"
TEAL = "#7ce2c3"
AMBER = "#ffd38b"


def text(draw, xy, value, size=24, fill=INK, bold=False):
    draw.text(xy, value, font=face(size, bold), fill=fill)


def base(image):
    im = ImageOps.fit(image.convert("RGB"), (540, 960)).convert("RGBA")
    shade = Image.new("RGBA", im.size)
    d = ImageDraw.Draw(shade)
    for y in range(960):
        alpha = int(85 + 90 * max(0, (y - 720) / 240))
        d.line((0, y, 540, y), fill=(8, 23, 28, alpha))
    return Image.alpha_composite(im, shade).convert("RGB")


def leaf(draw, x, y, folded):
    draw.line((x, y - 38, x, y + 40), fill=TEAL, width=4)
    for side in (-1, 1):
        for dy in (-22, 0, 22):
            spread = 48 - 33 * folded
            draw.ellipse((x + side * spread - 13, y + dy - 7,
                          x + side * spread + 13, y + dy + 7), fill=TEAL)
            draw.line((x, y + dy + 7, x + side * spread, y + dy), fill=TEAL, width=2)


def flow(background, t):
    im = base(background)
    d = ImageDraw.Draw(im)
    text(d, (30, 35), "PROCESS FLOW / DESIGN SKETCH", 17, TEAL)
    d.rounded_rectangle((22, 70, 518, 199), radius=18, fill="#10282c")
    text(d, (30, 80), "A touch becomes", 42, bold=True)
    text(d, (30, 128), "a movement", 42, bold=True)
    labels = [("Water leaves", "specialised motor cells"),
              ("Pressure drops", "inside those cells"),
              ("Leaflets fold inward", "a visible movement")]
    for i, (title, detail) in enumerate(labels):
        y = 270 + 170 * i
        active = t >= i * 1.5
        d.rounded_rectangle((27, y, 513, y + 137), radius=22,
                            fill="#102d32" if active else "#172a2d",
                            outline=TEAL if active else "#647477", width=2)
        if active:
            x, cy = 94, y + 68
            if i < 2:
                r = 35 if i == 0 else 25
                d.ellipse((x-r, cy-r, x+r, cy+r), outline=TEAL, width=3)
                if i == 0:
                    dx = int(8 * math.sin(t * 3))
                    for off in (-16, 0, 16):
                        d.ellipse((x-12+dx, cy+off-4, x-4+dx, cy+off+4), fill="#8edfff")
                    d.line((x+19, cy, x+51, cy), fill="#8edfff", width=3)
                    d.polygon([(x+51, cy), (x+43, cy-5), (x+43, cy+5)], fill="#8edfff")
                else:
                    d.line((x+35, cy-18, x+35, cy+18), fill=AMBER, width=3)
                    d.polygon([(x+35, cy+23), (x+29, cy+13), (x+41, cy+13)], fill=AMBER)
            else:
                leaf(d, x, cy, min(1, max(0, (t-3)/1.2)))
            text(d, (164, y+32), title, 26, bold=True)
            text(d, (164, y+72), detail, 20)
        else:
            text(d, (164, y+49), "Next", 23, "#b0c4c6")
        if i < 2:
            d.line((270, y+140, 270, y+158), fill=TEAL, width=3)
            d.polygon([(270, y+164), (264, y+156), (276, y+156)], fill=TEAL)
    text(d, (30, 838), "But why close at all?", 28, AMBER, True)
    text(d, (30, 892), "Conceptual sequence / not to scale", 17, "#c3d4d3")
    return im


def cutaway(background, t):
    im = base(background)
    d = ImageDraw.Draw(im)
    text(d, (30, 35), "SPATIAL CUTAWAY / DESIGN SKETCH", 17, TEAL)
    d.rounded_rectangle((22, 70, 518, 199), radius=18, fill="#10282c")
    text(d, (30, 80), "A cup around", 42, bold=True)
    text(d, (30, 128), "a single seed", 42, bold=True)
    d.rounded_rectangle((25, 255, 515, 785), radius=32, fill="#10282c")
    # Simplified longitudinal section of an open fleshy cup, not a separate inset.
    d.ellipse((145, 378, 395, 695), fill="#c44d59", outline="#ff9ba1", width=3)
    d.ellipse((182, 377, 358, 650), fill="#10282c")
    d.rectangle((184, 368, 356, 485), fill="#10282c")
    d.ellipse((220, 447, 322, 627), fill="#a29a59", outline="#e6d999", width=3)
    d.line((270, 694, 270, 730), fill=TEAL, width=6)
    if t >= .6:
        text(d, (53, 292), "Fleshy cup", 29, "#ffb4bb", True)
        text(d, (53, 329), "called an aril", 21)
        d.line((142, 358, 151, 443, 175, 468), fill="#ffb4bb", width=3)
        d.ellipse((170, 463, 180, 473), fill="#ffb4bb")
    if t >= 2.2:
        text(d, (306, 696), "One seed", 27, AMBER, True)
        text(d, (306, 733), "inside the cup", 20)
        d.line((311, 684, 337, 654, 285, 541), fill=AMBER, width=3)
        d.ellipse((280, 536, 290, 546), fill=AMBER)
    text(d, (30, 830), "Not a solid berry", 29, bold=True)
    text(d, (30, 892), "Simplified botanical section / not to scale", 17, "#c3d4d3")
    return im


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ff = FFmpeg()
    cases = [("8efb96b0789d", "shot-04", "process_flow", flow),
             ("23d0aa9e2336", "shot-2", "spatial_cutaway", cutaway)]
    records, sections = [], []
    for pid, sid, kind, designer in cases:
        p = load_project(pid)
        shot = next(s for s in p.spec.shots if s.id == sid)
        folder = OUT / kind
        folder.mkdir(exist_ok=True)
        image_path = existing_image(p, sid)
        assert image_path, "Do not substitute an unrelated background"
        source = Image.open(image_path).convert("RGB")
        video = next(a for a in reversed(p.artifacts) if a.role == "prototype")
        movie = ROOT / "projects/live" / pid / video.path
        assert digest(movie) == video.sha256
        ff.run(["-ss", str(shot.start + shot.duration * .6), "-i", movie,
                "-frames:v", "1", folder / "existing.png"])
        before = ImageOps.fit(Image.open(folder / "existing.png").convert("RGB"), (540, 960))
        after = designer(source, 5)
        after.save(folder / "proposed.png")
        def pair(t):
            board = Image.new("RGB", (1112, 1040), "#0a191e")
            d = ImageDraw.Draw(board)
            text(d, (16, 12), "SAVED PROTOTYPE FRAME", 21, bold=True)
            text(d, (572, 12), "PROPOSED DESIGN SKETCH", 21, TEAL, True)
            board.paste(before, (8, 58))
            board.paste(designer(source, t), (564, 58))
            return board
        pair(5).save(folder / "comparison.png")
        ff.encode((pair(i/12) for i in range(72)), 1112, 1040, 12, folder / "motion.mp4")
        record = dict(project=pid, shot=sid, existing_kind=shot.kind, proposed_kind=kind,
                      narration=" ".join(v.spoken_text for v in shot.voice_segments),
                      original_reasoning=shot.shot_type_reasoning,
                      original_duration=shot.duration, qa=ff.inspect(folder / "motion.mp4"),
                      note="Silent six-second design sketch; illustrative timings, not speech alignment. "
                           "Left is an actual frame from the saved prototype; right is offline code art.")
        records.append(record)
        sections.append(f'<h2>{kind}: {pid} / {sid}</h2><p>{html.escape(record["narration"])}</p>'
                        f'<p>Existing planner: {html.escape(record["original_reasoning"])}</p>'
                        f'<img src="{kind}/comparison.png"><video controls src="{kind}/motion.mp4"></video>')
        print(f"Ready: {kind}", flush=True)
    write_json(OUT / "examples.json", records)
    (OUT / "index.html").write_text('<!doctype html><meta charset="utf-8"><title>Shorts shot designs</title>'
        '<style>body{background:#0a191e;color:#edf3ee;font:18px system-ui;max-width:1200px;'
        'margin:30px auto}img,video{width:100%}p{line-height:1.5}h2{margin-top:50px}</style>'
        '<h1>Process flow and spatial cutaway</h1><p>Review-only design sketches. '
        'No production changes or paid model calls. Motion tests are silent; entrances '
        'are illustrative, not synced to the original narration. Existing images are reused. '
        'Schematic geometry requires subject review before publication.</p>'+''.join(sections), encoding="utf-8")


if __name__ == "__main__":
    main()
