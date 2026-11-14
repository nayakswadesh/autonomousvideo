"""Isolated wrapping prototypes for two long-form treatments. No production imports this."""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw
from pydantic import TypeAdapter

from autonomous_studio.rendering import semantic_diagrams as s
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.rendering.longform_motion import _caption, _captions
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/adaptive-longform-card-pilot"
CONTEXT = ROOT / "output/diagnostics/ca1d2309560c-text-boxes/frame-context.json"
PROJECT = ROOT / "projects/live/ca1d2309560c"


def fit(value, width, size, floor, bold=True):
    draw = s._Draw(Image.new("RGB", (1, 1)))
    chosen, lines = s._wrapped_card_lines(draw, value, width, size=size,
                                         minimum=floor, max_lines=2, bold=bold)
    assert " ".join(lines) == " ".join(value.split()), "Approved words must be preserved"
    return dict(size=chosen, lines=lines, height=len(lines)*(chosen+4), bold=bold)


@lru_cache(maxsize=128)
def causal_layout(values, scale):
    # Same width/type size for all peers; wider cards before smaller lettering.
    for size in range(24, 19, -1):
        for width in (182, 206, 226, 246):
            try:
                labels = [fit(v[0], width-24, size, size) for v in values]
            except ValueError:
                continue
            break
        else:
            continue
        break
    else:
        raise ValueError("Causal label cannot fit two lines above the 20px floor")
    for detail_size in range(18, 15, -1):
        try:
            details = [fit(v[1], 282, detail_size, detail_size, False) for v in values]
        except ValueError:
            continue
        break
    else:
        raise ValueError("Causal supporting copy cannot fit its two-line column")
    label_height = max(v["height"] for v in labels)
    height = max(178, 118+label_height+18)
    detail_height = max(v["height"] for v in details)
    detail_top = 186+height+12
    if detail_top+detail_height > 440:
        raise ValueError("Causal copy exceeds the reserved caption boundary")
    return dict(width=width, height=height, label_height=height-130,
                label_top=304, detail_top=detail_top, detail_height=detail_height,
                labels=labels, details=details)


@lru_cache(maxsize=128)
def guided_layout(values, scale):
    available = 284
    n = len(values)
    assert 2 <= n <= 3
    # Prefer the current fonts, then widen, then use explicit readable floors.
    for shrink in range(4):
        ls, ds = max(20, 23-shrink), max(14, 16-shrink)
        for width in (300, 320, 340, 350):
            copies, heights = [], []
            try:
                for label, detail, graphic in values:
                    inset = 53 if graphic else 12
                    label_copy = fit(label, width-inset-12, ls, ls)
                    detail_copy = fit(detail, width-inset-12, ds, ds, False)
                    content = label_copy["height"]+(6+detail_copy["height"] if detail else 0)
                    heights.append(max(70, content+24))
                    copies.append((label_copy, detail_copy, content, inset))
            except ValueError:
                continue
            height = max(heights)
            gap = 14
            total = n*height+(n-1)*gap
            if total <= available:
                top = 148+(available-total)/2
                return dict(left=910-width, width=width, height=height, gap=gap,
                            top=top, copies=copies)
    raise ValueError("Guided callouts cannot fit two lines above their font floors")


def block(d, item, x, y, width, color, owner, records, align="left"):
    font, lines = item["size"], item["lines"]
    for i, line in enumerate(lines):
        before = len(records)
        draw_x = x
        if align == "center":
            bounds = d.raw.textbbox((0,0), line, font=s._font(font,item["bold"]))
            draw_x += (width-(bounds[2]-bounds[0])/s._RENDER_SCALE.get())/2
        s._text(d, (draw_x, y+i*(font+4)), line, font, color, item["bold"], "lt")
        rec = records[before]
        rec["owner"] = list(owner)
        rec["source_lines"] = list(lines)
        rec["font_size"] = font
        for bounds in rec["bounds"]:
            if (bounds[0] < owner[0]-.5 or bounds[1] < owner[1]-.5
                    or bounds[2] > owner[2]+.5 or bounds[3] > owner[3]+.5):
                raise ValueError(f"Text escapes its own box: {line}")


def causal(scene, now, records):
    im, d, fg, sub = s._base(scene, True)
    layout = causal_layout(tuple((v.label, v.detail) for v in scene.stages), s._RENDER_SCALE.get())
    xs = (174, 480, 786)
    w, h = layout["width"], layout["height"]
    # The same renderer-owned legend now uses the unused space above the row.
    s._text(d, (480, 147), "CAUSE / MEDIATOR / EFFECT", 18, sub, True, "mm")
    for i, (x, stage) in enumerate(zip(xs, scene.stages)):
        active = now >= stage.at
        if i:
            lo, hi = xs[i-1]+w/2+4, x-w/2-4
            d.line([(lo, 283), (hi, 283)], fill=s.CYAN if active else "#365266", width=5)
            if active:
                px = lo+s._progress(now, stage.at, .8)*(hi-lo)
                d.ellipse((px-6, 277, px+6, 289), fill=s.GOLD)
        rect = (x-w/2, 186, x+w/2, 186+h)
        s._box(d, rect, "#24465a" if active else "#1b3343", s.CYAN if active else "#4a6879")
        s._paint_step_asset(im, stage, x, 253, 78, s.GOLD if active else "#6f8995")
        if active:
            label = layout["labels"][i]
            label_y = layout["label_top"]+(layout["label_height"]-label["height"])/2
            block(d, label, x-w/2+12, label_y, w-24, fg,
                  (rect[0]+12, 304, rect[2]-12, rect[3]-12), records, "center")
            detail = layout["details"][i]
            detail_y = layout["detail_top"]+(layout["detail_height"]-detail["height"])/2
            block(d, detail, x-141, detail_y, 282, sub,
                  (x-141, layout["detail_top"], x+141, layout["detail_top"]+layout["detail_height"]), records, "center")
    return im, layout


def guided(scene, now, records):
    im, d, fg, sub = s._base(scene, True)
    s._box(d, (70, 140, 930, 437), "#15364b")
    subject = s._paint_asset(im, scene.base_asset_concept, scene.symbol, 310, 287, 280, s.BLUE)
    values = tuple((v.label, v.detail, bool(v.graphic_visible and v.asset_concept)) for v in scene.parts)
    layout = guided_layout(values, s._RENDER_SCALE.get())
    for i, part in enumerate(scene.parts):
        if now < part.at:
            continue
        x, y = layout["left"], layout["top"]+i*(layout["height"]+layout["gap"])
        w, h = layout["width"], layout["height"]
        color = s.ORANGE if i % 2 else s.CYAN
        ax, ay = subject[0]+part.x*subject[2], subject[1]+part.y*subject[3]
        d.line([(ax, ay), (x, y+h/2)], fill=color, width=3)
        d.ellipse((ax-6, ay-6, ax+6, ay+6), fill=color)
        s._box(d, (x, y, x+w, y+h), s.PAPER)
        label, detail, content_height, inset = layout["copies"][i]
        if values[i][2]:
            s._paint_asset(im, part.asset_concept, part.symbol, x+30, y+h/2, 34, s.BLUE)
        top = y+(h-content_height)/2
        owner = (x+inset, y+10, x+w-12, y+h-10)
        block(d, label, x+inset, top, w-inset-12, s.INK, owner, records)
        if part.detail:
            block(d, detail, x+inset, top+label["height"]+6, w-inset-12, "#47636c", owner, records)
    return im, {k:v for k,v in layout.items() if k != "copies"}


def render(scene, now, size=(1920,1080), caption=None):
    records = []
    tokens = [(s._RENDER_SCALE, s._RENDER_SCALE.set(size[0]/960)),
              (s._PRESENTATION, s._PRESENTATION.set("production")),
              (s._NOW, s._NOW.set(now)),
              (s._STRICT_TEXT_FIT, s._STRICT_TEXT_FIT.set(True)),
              (s._TEXT_BOUNDS, s._TEXT_BOUNDS.set(records))]
    try:
        function = causal if (scene.family,scene.treatment)==("causal","mechanism") else guided
        frame, layout = function(scene, now, records)
        boxes = [box for rec in records for box in rec["bounds"]]
        for box in boxes:
            if box[0]<20 or box[2]>940 or box[1]<20 or box[3]>440:
                raise ValueError("Text violates the frame/caption reserve")
        for i,a in enumerate(boxes):
            for b in boxes[i+1:]:
                if a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]:
                    raise ValueError("Text groups overlap")
        if caption:
            _caption(frame, caption)
        return frame, dict(layout=layout, text_boxes=records)
    finally:
        for variable, token in reversed(tokens):
            variable.reset(token)


def stress(scene, variant):
    candidate = scene.model_copy(deep=True)
    items = candidate.stages if candidate.family=="causal" else candidate.parts
    if variant == "short":
        for i,item in enumerate(items):
            item.label = ("First stage", "Next stage", "Final stage")[i]
            item.detail = "Short explanation"
    elif variant == "mixed":
        items[0].label, items[0].detail = "Short label", "Brief detail"
    elif variant in ("plus50", "plus70"):
        multiplier = 1.5 if variant=="plus50" else 1.7
        for item in items:
            for field in ("label", "detail"):
                original = getattr(item, field)
                words = original.split()
                value, cursor = original, 0
                while words and len(value)<math.ceil(len(original)*multiplier):
                    value += " "+words[cursor % len(words)]
                    cursor += 1
                setattr(item, field, value)
    return candidate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stills-only", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    source_hashes = {str(p):digest(p) for p in [PROJECT/"project.json",
                     ROOT/"src/autonomous_studio/rendering/semantic_diagrams.py"]}
    contexts = json.loads(CONTEXT.read_text("utf-8"))
    all_cases, html = [], []
    ff = FFmpeg()
    movie = PROJECT/"artifacts/v001-longform-review-371d7dd4/review.mp4"
    for context in contexts:
        scene = TypeAdapter(s.Scene).validate_python(context["shot"]["scene"])
        folder = OUT/scene.id
        folder.mkdir(exist_ok=True)
        captions = _captions(Path(context["plan"]).parent/"captions.srt")
        active_caption = next((t for a,b,t in captions if a<=context["chapter_time"]<b), None)
        for variant in ("original_copy", "short", "mixed", "plus50", "plus70"):
            trial = stress(scene, variant)
            for caption_on in (False, True):
                name = f"{variant}-captions-{'on' if caption_on else 'off'}"
                try:
                    frame, qa = render(trial, trial.duration-.001,
                                       caption=(active_caption or "Illustrative two-line caption to check clearance and readable space at the bottom of the frame.") if caption_on else None)
                    frame.save(folder/f"{name}.png")
                    all_cases.append(dict(beat=scene.id, variant=variant, captions=caption_on,
                                          passed=True, **qa))
                except ValueError as exc:
                    all_cases.append(dict(beat=scene.id, variant=variant, captions=caption_on,
                                          passed=False, error=str(exc)))
        write_json(OUT/"layout-checks.json", all_cases)
        actual = [c for c in all_cases if c["beat"]==scene.id and c["variant"]=="original_copy"]
        assert all(c["passed"] for c in actual), actual
        if not args.stills_only:
            plan = json.loads(Path(context["plan"]).read_text("utf-8"))
            fps = plan["fps"]
            start = math.ceil(context["shot"]["start"]*fps-1e-8)
            end = math.ceil(context["shot"]["end"]*fps-1e-8)
            duration = (end-start)/fps
            global_start = context["chapter_start"]+start/fps
            def frames():
                for index in range(start,end):
                    absolute = index/fps
                    subtitle = next((t for a,b,t in captions if a<=absolute<b), None)
                    yield render(scene, absolute-context["shot"]["start"], caption=subtitle)[0]
            ff.encode(frames(), 1920,1080,fps,folder/"proposed-silent.mp4")
            ff.run(["-ss",global_start,"-t",duration,"-i",movie,"-vn","-c:a","pcm_s16le",folder/"existing-audio.wav"])
            ff.mux(folder/"proposed-silent.mp4",folder/"existing-audio.wav",folder/"proposed-with-audio.mp4")
            ff.run(["-ss",global_start,"-t",duration,"-i",movie,
                    "-i",folder/"proposed-with-audio.mp4","-filter_complex",
                    "[0:v]scale=960:540,setsar=1[l];[1:v]scale=960:540,setsar=1[r];[l][r]hstack=inputs=2[v]",
                    "-map","[v]","-map","0:a:0","-t",duration,"-c:v","libx264","-threads",1,
                    "-preset","veryfast","-crf",21,"-c:a","aac","-movflags","+faststart",folder/"comparison.mp4"])
            write_json(folder/"media-qa.json",ff.inspect(folder/"comparison.mp4"))
        html.append(f'<h2>{scene.id}: {scene.family}/{scene.treatment}</h2>'
                    f'<p>Left: original review. Right: isolated trial. Original audio and cue times retained.</p>'
                    f'<video controls preload="none" src="{scene.id}/comparison.mp4"></video>'
                    f'<p><a href="{scene.id}/proposed-with-audio.mp4">Full-resolution proposed shot</a></p>'
                    + ''.join(f'<h3>{v}</h3><img src="{scene.id}/{v}-captions-on.png">'
                              for v in ("original_copy","short","mixed","plus50","plus70")))
        print(f"Ready: {scene.id}",flush=True)
    assert all(digest(Path(path))==value for path,value in source_hashes.items())
    write_json(OUT/"source-integrity.json",dict(unchanged=True,sha256=source_hashes))
    (OUT/"index.html").write_text('<!doctype html><meta charset="utf-8"><title>Adaptive card layout pilot</title>'
        '<style>body{background:#0b1a27;color:#f4f0e8;font:18px system-ui;max-width:1500px;'
        'margin:30px auto;padding:22px}img,video{width:100%}h2{margin-top:65px}p{line-height:1.5}</style>'
        '<h1>Two isolated card-layout trials</h1><p>Production renderer and live project unchanged. '
        'No AI calls. Existing copy, images, narration and cues are reused. '
        'Longer-copy samples repeat words solely to test layout; they are synthetic and bypass '
        'production character caps. They are not proposed script revisions.</p>'+''.join(html),encoding="utf-8")


if __name__ == "__main__":
    main()
