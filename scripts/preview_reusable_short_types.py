"""Apply two frozen, topic-independent designs to six saved Shorts beats."""
from __future__ import annotations

import html
import io
import json
import math
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageOps
import resvg_py

from pilot_short_asset_selection import load_project
from render_short_asset_selection_pilot import existing_image
from short_shot_design_engine import FlowStage, Part, flow, cutaway, copy
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.rendering.semantic_assets import raster_asset
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/reusable-shorts-shot-types"
CONTRACTS = {
    "process_flow": {
        "purpose": "An explicitly spoken causal sequence, not an arbitrary list of facts.",
        "inputs": ["heading", "context image", "2-4 ordered stages"],
        "stage": ["label", "short detail", "graphic asset", "spoken cue"],
        "layout": "One portrait spine; same card geometry, spacing, typography and connectors for every topic.",
        "motion": "Sequential emphasis and connector travel; stages remain visible for continuity.",
        "not_supported": "Automatic physical simulation or invented intermediate steps. Icons do not become animated organisms.",
    },
    "spatial_cutaway": {
        "purpose": "Expose a spoken interior, containing part, layer or overlapping structure.",
        "inputs": ["heading", "context image", "registered exterior/section asset pair", "2-3 labelled parts"],
        "part": ["label", "short detail", "normalized point on section asset", "spoken cue"],
        "layout": "One fixed section viewport; same spatially ordered callout cards, leader paths and typography.",
        "motion": "Exterior-to-section wipe; each callout enters at its cue.",
        "not_supported": "Guessing interior anatomy from an exterior photo, universal subject coordinates or generic icons used as anatomical sections.",
    },
    "shared": {
        "canvas": [540, 960], "caption_reserve": [23, 858, 517, 939],
        "assets": "Subject graphics are inputs. Changing the subject must not change the renderer.",
        "review_status": "Offline hand-populated design test, not an autonomous planner integration.",
    },
}

# Subject artwork is intentionally separate from the renderer. Each pair has the
# same 500x360 viewBox and registration; it could later be sourced or generated.
ART = {
    "yew": (
        '<ellipse cx="250" cy="190" rx="113" ry="143" fill="#c95263" stroke="#ffc6c5" stroke-width="4"/>'
        '<ellipse cx="250" cy="74" rx="68" ry="24" fill="#592e3a"/>'
        '<path d="M250 333v22" stroke="#8be5cd" stroke-width="8"/>',
        '<path d="M157 96 C126 213 154 333 250 333 C346 333 374 213 343 96 L313 113 '
        'C336 214 311 292 250 292 C189 292 164 214 187 113 Z" fill="#d96574" '
        'stroke="#ffb1bb" stroke-width="4"/>'
        '<ellipse cx="250" cy="196" rx="49" ry="88" fill="#b4a668" stroke="#f5e4a2" stroke-width="4"/>'
        '<path d="M250 333v22" stroke="#8be5cd" stroke-width="8"/>',
    ),
    "sun": (
        '<circle cx="250" cy="180" r="143" fill="#c86926" opacity=".25"/>'
        '<circle cx="250" cy="180" r="104" fill="#f7b94d" stroke="#ffe5a0" stroke-width="4"/>'
        '<circle cx="218" cy="150" r="35" fill="#ffd88a" opacity=".5"/>',
        '<circle cx="250" cy="180" r="151" fill="#db8331" opacity=".22" stroke="#ffc885" stroke-width="3"/>'
        '<circle cx="250" cy="180" r="125" fill="none" stroke="#ffb456" stroke-dasharray="5 8" stroke-width="3"/>'
        '<path d="M250 76 A104 104 0 1 0 354 180 L250 180Z" fill="#f3b84a" stroke="#ffe6a1" stroke-width="4"/>'
        '<path d="M250 76 L250 180 L354 180 A104 104 0 0 0 250 76" fill="#fce3a1" stroke="#ffe6a1" stroke-width="4"/>'
        '<circle cx="250" cy="180" r="46" fill="#fff1c5"/>',
    ),
    "plates": (
        '<path d="M35 158 Q145 148 250 158 L465 158 L465 187 L35 187Z" fill="#81b8bd"/>'
        '<path d="M35 188 L465 188 L465 234 L35 234Z" fill="#ac9874"/>'
        '<path d="M280 188 L325 118 L360 188Z" fill="#b1a37f"/>',
        '<path d="M35 146 L465 146 L465 174 L35 174Z" fill="#538e9d" opacity=".8"/>'
        '<path d="M35 181 L215 181 L391 300 L369 331 L198 215 L35 215Z" fill="#8be5cd" stroke="#cdf9e9" stroke-width="3"/>'
        '<path d="M223 175 L465 175 L465 238 L317 238Z" fill="#d5ad78" stroke="#ffe1ad" stroke-width="3"/>'
        '<path d="M35 249 L204 249 L340 341 L35 341Z" fill="#804f45" opacity=".55"/>',
    ),
}

# These six payloads are applications of the contracts, not six renderer designs.
CASES = [
    dict(key="plant", family="process_flow", project="8efb96b0789d", shot="shot-04",
         heading="How a leaf folds", stages=[
             ("Water leaves", "Specialised motor cells", "drop", "water leaves"),
             ("Pressure drops", "Inside those cells", "gauge", "internal pressure drops"),
             ("Leaflets fold", "Inward movement", "leaf", "folding the leaflets inward")]),
    dict(key="icecube", family="process_flow", project="a32801701a96", shot="shot3",
         heading="From interaction to light", stages=[
             ("Neutrino interaction", "A possible starting event", "atom", "a neutrino interaction"),
             ("Charged particle", "Can be created", "pulse", "a charged particle"),
             ("Light emitted", "The detectable clue", "sparkle", "emits light")]),
    dict(key="frog", family="process_flow", project="d2c20ef7b047", shot="shot2",
         heading="From diet to skin", stages=[
             ("Ants and mites", "Food sources", "bug", "ants and mites"),
             ("Alkaloids supplied", "For many frog species", "flask", "can supply alkaloids"),
             ("Skin accumulation", "Chemicals from the diet", "drop", "accumulate in their skin")]),
    dict(key="yew", family="spatial_cutaway", project="23d0aa9e2336", shot="shot-2",
         heading="A cup around one seed", parts=[
             ("Fleshy cup", "Called an aril", (.32, .59), "a fleshy cup"),
             ("One seed", "Inside the cup", (.50, .53), "one seed")]),
    dict(key="sun", family="spatial_cutaway", project="8f6651918976", shot="shot_03",
         heading="Where the probe flies", parts=[
             ("Outer atmosphere", "The corona", (.76, .30), "outer atmosphere"),
             ("Visible Sun", "Not a landing site", (.292, .50), "not landing")]),
    dict(key="plates", family="spatial_cutaway", project="982ecc92b54e", shot="s7",
         heading="One plate beneath another", parts=[
             ("Sinking plate", "Moves beneath", (.59, .70), "one can sink"),
             ("Overlying plate", "Schematic section", (.79, .54), "beneath another")]),
]


def svg_asset(body, path):
    value = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 360">'+body+'</svg>'
    path.write_text(value, encoding="utf-8")
    return Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=value, width=500, height=360))).convert("RGBA")


def normalized(value):
    return re.findall(r"\w+", value.casefold())


def cue_time(speech, phrase, duration):
    words, cue = normalized(speech), normalized(phrase)
    starts = [i for i in range(len(words)-len(cue)+1) if words[i:i+len(cue)] == cue]
    assert len(starts) == 1, f"Ambiguous or missing cue: {phrase}"
    return starts[0]/len(words)*duration


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Persist the contracts independently of subject data, then apply them unchanged.
    write_json(OUT / "design-contracts.json", CONTRACTS)
    engine_sha = digest(Path(__file__).with_name("short_shot_design_engine.py"))
    ff, results, sections = FFmpeg(), [], []
    for case in CASES:
        folder = OUT / case["family"] / case["key"]
        folder.mkdir(parents=True, exist_ok=True)
        p = load_project(case["project"])
        before_state = p.model_dump_json()
        shot = next(s for s in p.spec.shots if s.id == case["shot"])
        speech = " ".join(v.spoken_text for v in shot.voice_segments)
        background = Image.open(existing_image(p, shot.id)).convert("RGB")
        duration = shot.duration
        if case["family"] == "process_flow":
            stages = [FlowStage(label, detail, raster_asset("phosphor/"+icon, 90, "#8be5cd"),
                                cue_time(speech, cue, duration), cue)
                      for label, detail, icon, cue in case["stages"]]
            def render(t):
                return flow(background, case["heading"], stages, t)
            metadata = [dict(label=s.label, detail=s.detail, cue=s.anchor, at=s.at,
                             graphic="phosphor/"+case["stages"][i][2]) for i, s in enumerate(stages)]
        else:
            whole, section = [svg_asset(body, folder / f"{name}.svg")
                              for body, name in zip(ART[case["key"]], ("exterior", "section"))]
            parts = [Part(label, detail, point, cue_time(speech, cue, duration), cue)
                     for label, detail, point, cue in case["parts"]]
            def render(t):
                return cutaway(background, case["heading"], whole, section, parts, t)
            metadata = [dict(label=a.label, detail=a.detail, point=a.point, cue=a.anchor, at=a.at) for a in parts]
        proto = next(a for a in reversed(p.artifacts) if a.role == "prototype")
        movie = ROOT / "projects/live" / p.id / proto.path
        assert digest(movie) == proto.sha256
        # Check every preview frame for copy-slot fit, not just its final state.
        frames = (render(i/12) for i in range(math.ceil(duration*12)))
        ff.encode(frames, 540, 960, 12, folder / "proposed-silent.mp4")
        ff.run(["-ss", shot.start, "-t", duration, "-i", movie,
                "-i", folder / "proposed-silent.mp4", "-filter_complex",
                "[0:v]scale=540:960,setsar=1,fps=12[l];[1:v]setsar=1[r];[l][r]hstack=inputs=2[v]",
                "-map", "[v]", "-map", "0:a:0", "-t", duration,
                "-c:v", "libx264", "-threads", 1, "-preset", "veryfast", "-crf", 21,
                "-c:a", "aac", "-movflags", "+faststart", folder / "comparison.mp4"])
        ff.run(["-ss", shot.start+duration*.85, "-i", movie, "-frames:v", 1, folder / "existing.png"])
        old = ImageOps.fit(Image.open(folder / "existing.png").convert("RGB"), (540, 960))
        final = render(duration)
        final.save(folder / "proposed.png")
        board = Image.new("RGB", (1112, 1030), "#091d23")
        d = ImageDraw.Draw(board)
        copy(d, "EXISTING PROTOTYPE", (12, 12, 520, 32), 22, bold=True)
        copy(d, "SAME REUSABLE DESIGN", (570, 12, 520, 32), 22, "#8be5cd", True)
        board.paste(old, (8, 58))
        board.paste(final, (564, 58))
        board.save(folder / "board.png")
        assert before_state == p.model_dump_json()
        assert load_project(p.id).model_dump_json() == before_state, "Live project changed during review"
        result = dict(key=case["key"], family=case["family"], project=p.id, shot=shot.id,
                      narration=speech, current_kind=shot.kind, original_reasoning=shot.shot_type_reasoning,
                      heading=case["heading"], slots=metadata, duration=duration, engine_sha256=engine_sha,
                      qa=ff.inspect(folder / "comparison.mp4"))
        results.append(result)
        write_json(folder / "payload.json", result)
        write_json(OUT / "results.json", results)
        rel = f'{case["family"]}/{case["key"]}'
        sections.append(f'<h2>{html.escape(case["family"])}: {html.escape(case["key"])}</h2>'
                        f'<p>{p.id} / {shot.id}: {html.escape(speech)}</p>'
                        f'<p>Original {shot.kind}: {html.escape(shot.shot_type_reasoning)}</p>'
                        f'<img src="{rel}/board.png"><video controls preload="none" src="{rel}/comparison.mp4"></video>')
        print(f'Ready: {rel}', flush=True)
    assert len(results) == 6
    assert len({r["engine_sha256"] for r in results}) == 1
    (OUT / "index.html").write_text('<!doctype html><meta charset="utf-8"><title>Reusable Shorts designs</title>'
        '<style>body{max-width:1200px;margin:30px auto;padding:20px;background:#091d23;color:#f2f7f2;'
        'font:18px system-ui}img,video{width:100%}h2{margin-top:65px}p{line-height:1.5}</style>'
        '<h1>Two reusable shot designs, six applications</h1><p>Each family uses exactly one renderer. '
        'Left: original prototype clip. Right: proposed renderer. Existing audio is retained. '
        'Cue times are estimated from word positions, not measured alignment. '
        'Inputs are populated manually to test design generality; this is not an autonomous planner trial. '
        'The right reserves caption space; it does not yet burn in captions. '
        'Section assets are original schematic SVGs, not validated scientific diagrams. '
        'No paid API calls, production modifications or project state changes.</p>'+''.join(sections), encoding="utf-8")


if __name__ == "__main__":
    main()
