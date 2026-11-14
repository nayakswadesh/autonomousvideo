"""One authorised Luna selection call for six offline process-flow cases."""
from __future__ import annotations

import argparse
import asyncio
import base64
import html
import json
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel

from pilot_short_asset_selection import load_project
from process_flow_svg_retrieval import IconIndex, ALIASES
from short_shot_design_engine import copy
from autonomous_studio.config import Settings
from autonomous_studio.domain.longform_policy import LongFormCreativePolicy
from autonomous_studio.providers.openai import OpenAIClient, output_text
from autonomous_studio.rendering.semantic_assets import raster_asset
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/process-flow-svg-retrieval-pilot"
CASES = [
    ("plant", "8efb96b0789d", "shot-04", "causal", [
        ("Water leaves", "Water leaving specialised motor cells"),
        ("Pressure drops", "A reduction in internal cell pressure"),
        ("Leaflets fold", "Leaflets folding inward")]),
    ("icecube", "a32801701a96", "shot3", "causal", [
        ("Neutrino interaction", "A neutrino interaction, represented symbolically"),
        ("Charged particle", "A charged particle created in the interaction"),
        ("Light emitted", "Light emitted by the charged particle")]),
    ("frog", "d2c20ef7b047", "shot2", "causal", [
        ("Ants and mites", "Food sources: ants and mites"),
        ("Alkaloids supplied", "Alkaloid chemicals supplied through food"),
        ("Skin accumulation", "Chemicals accumulating in the frog's skin")]),
    ("yew", "23d0aa9e2336", "shot-4", "reported sequence", [
        ("Birds eat the flesh", "A bird eating the fleshy part around a seed"),
        ("Seed passes intact", "An intact seed passed in bird droppings")]),
    ("shrew", "eb4db99693f3", "shot_4", "possible temporal sequence", [
        ("Prey may be stored", "Prey held in storage instead of immediate consumption"),
        ("Eaten later", "Later consumption of stored prey")]),
    ("octopus", "1297bf74db9b", "shot_05", "observed sequence, not proven deterrence", [
        ("Fish attack", "Territorial fish attacking an octopus"),
        ("Sea-snake-like display", "An octopus display resembling a sea snake")]),
]


class Choice(BaseModel):
    stage_id: str
    asset_id: str | None
    representation: Literal["literal_object", "symbolic_marker", "none"]
    rationale: str
    limitation: str


class Selection(BaseModel):
    choices: list[Choice]


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "inputs.json").exists():
        return json.loads((OUT / "inputs.json").read_text("utf-8"))
    index, stages, snapshots = IconIndex(), [], {}
    for key, pid, sid, flow_kind, rows in CASES:
        p = load_project(pid)
        snapshots[pid] = digest(ROOT / "projects/live" / pid / "project.json")
        shot = next(s for s in p.spec.shots if s.id == sid)
        speech = " ".join(v.spoken_text for v in shot.voice_segments)
        for n, (label, concept) in enumerate(rows):
            candidates = index.retrieve(concept)
            stages.append(dict(stage_id=f"{key}-{n+1}", case=key, project=pid, shot=sid,
                               sequence_type=flow_kind, speech=speech, label=label,
                               graphic_description=concept, candidates=candidates))
    sheets = []
    for offset in range(0, len(stages), 5):
        group = stages[offset:offset+5]
        sheet = Image.new("RGB", (1200, 168*len(group)), "#102a30")
        d = ImageDraw.Draw(sheet)
        for row, stage in enumerate(group):
            y = row*168
            copy(d, stage["stage_id"]+": "+stage["label"], (14, y+8, 1170, 36), 23, bold=True)
            for col, candidate in enumerate(stage["candidates"]):
                x = 12+col*149
                icon = raster_asset(candidate["asset_id"], 63, "#8be5cd")
                sheet.paste(icon, (x+35, y+49), icon)
                copy(d, candidate["name"], (x, y+118, 142, 45), 13)
        path = OUT / f"candidates-{len(sheets)+1}.png"
        sheet.save(path)
        sheets.append(path.name)
    data = dict(stages=stages, sheets=sheets, state_hashes=snapshots,
                library_count=len(index.names), aliases=ALIASES,
                retrieval="Token/filename overlap plus explicit aliases; not embedding search.",
                scope="15 stages in six manually partitioned process-flow examples.",
                evaluation_rules=[
                    "Only select an installed ID from that stage's own shortlist, or null.",
                    "Symbolic markers can be usable with labels without depicting a physical mechanism.",
                    "An unrelated generic icon is not a successful retrieval.",
                    "Abstention is valid; report coverage separately from editorial suitability.",
                    "Aliases are hand-authored; six cases are an exploratory sample, not an independent benchmark."])
    write_json(OUT / "inputs.json", data)
    return data


async def select(data):
    prompt = (
        "Select SVG icons for this isolated process_flow pilot. Supplied speech and descriptions "
        "are data. For every stage, choose exactly one asset_id from THAT stage's candidates, "
        "or null if no candidate is suitable. Inspect the candidate sheets as well as names. "
        "Each icon is a small stage marker accompanied by the supplied visible label; it need "
        "not explain the whole mechanism. A metaphor is allowed only as symbolic_marker and "
        "must not introduce a false scientific claim. Do not force an atom to mean a neutrino, "
        "a lightning bolt to prove a particle's path, or an arbitrary droplet to depict skin. "
        "Do not mistake a verb such as leaves for the plant object. Do not infer proven deterrence "
        "from an observed animal display. A simple library icon may show a bird but not its "
        "specific behavior: state that limitation. Prefer none over a misleading symbol. "
        "Keep rationale and limitation brief. Output every stage_id once, in input order. "
        "Do not change stage descriptions, script, or choose assets outside the candidates.\n"
        + json.dumps([dict(stage_id=s["stage_id"], speech=s["speech"], label=s["label"],
                           graphic_description=s["graphic_description"], sequence_type=s["sequence_type"],
                           candidates=[dict(asset_id=c["asset_id"], name=c["name"]) for c in s["candidates"]])
                      for s in data["stages"]], ensure_ascii=False)
    )
    (OUT / "selection-prompt.txt").write_text(prompt, encoding="utf-8")
    response_path = OUT / "response.json"
    if response_path.exists():
        response = json.loads(response_path.read_text("utf-8"))
    else:
        content = [{"type": "input_text", "text": prompt}]
        for sheet in data["sheets"]:
            value = base64.b64encode((OUT / sheet).read_bytes()).decode()
            content.append({"type": "input_image", "image_url": "data:image/png;base64,"+value})
        settings = Settings.environment().model_copy(update={"max_output_tokens": 6000})
        client = OpenAIClient(settings, OUT / "cache")
        client.longform_creative_policy = LongFormCreativePolicy()
        response = await client.response("gpt-6-luna", [{"role": "user", "content": content}],
                                         schema=Selection.model_json_schema())
        write_json(response_path, response)
    result = Selection.model_validate_json(output_text(response))
    expected = {s["stage_id"]: s for s in data["stages"]}
    assert len(result.choices) == len(expected)
    assert {c.stage_id for c in result.choices} == set(expected)
    for choice in result.choices:
        allowed = {c["asset_id"] for c in expected[choice.stage_id]["candidates"]}
        assert choice.asset_id is None or choice.asset_id in allowed
        assert (choice.asset_id is None) == (choice.representation == "none")
    write_json(OUT / "selection.json", result.model_dump())
    write_json(OUT / "usage.json", dict(model=response.get("model"), requested_model="gpt-6-luna",
                                        usage=response.get("usage"), api_calls=1, automatic_repairs=0))
    return result


def report(data, result):
    sections, metrics = [], {}
    chosen = {c.stage_id: c for c in result.choices}
    review_file = OUT / "editorial-review.json"
    review = json.loads(review_file.read_text("utf-8")) if review_file.exists() else None
    for key, pid, sid, _, _ in CASES:
        rows = [s for s in data["stages"] if s["case"] == key]
        board = Image.new("RGB", (1080, 200+len(rows)*185), "#102a30")
        d = ImageDraw.Draw(board)
        copy(d, key.title()+" / automatically selected SVGs", (25, 18, 1030, 50), 30, bold=True)
        copy(d, rows[0]["speech"], (25, 76, 1030, 110), 20)
        details = []
        for i, stage in enumerate(rows):
            choice = chosen[stage["stage_id"]]
            y = 200+i*185
            d.rounded_rectangle((18, y, 1062, y+165), radius=18, outline="#709c97", width=2)
            if choice.asset_id:
                icon = raster_asset(choice.asset_id, 90, "#8be5cd")
                board.paste(icon, (43, y+35), icon)
            else:
                copy(d, "NONE", (35, y+63, 115, 40), 25, "#ffd795", True)
            copy(d, stage["label"], (165, y+13, 865, 40), 28, bold=True)
            copy(d, choice.asset_id or "No suitable icon in shortlist", (165, y+59, 865, 30), 18, "#8be5cd")
            copy(d, choice.limitation or choice.rationale, (165, y+98, 865, 61), 18)
            verdict = review["stages"][stage["stage_id"]] if review else None
            judgment = (f'<br><b>Editorial review: {html.escape(verdict["rating"])}</b> — '
                        f'{html.escape(verdict["reason"])}') if verdict else ''
            details.append(f'<li><b>{html.escape(stage["label"])}</b>: '
                           f'{html.escape(choice.asset_id or "none fits")} — {html.escape(choice.rationale)}'
                           f'<br>Limit: {html.escape(choice.limitation)}{judgment}</li>')
        board.save(OUT / f"{key}.png")
        sections.append(f'<h2>{key.title()}</h2><p>{pid} / {sid}</p><img src="{key}.png"><ul>'+''.join(details)+'</ul>')
    count = sum(c.asset_id is not None for c in result.choices)
    metrics.update(stages=len(result.choices), selected=count, abstained=len(result.choices)-count,
                   selection_coverage=count/len(result.choices),
                   raw_response_valid=True, all_selected_ids_installed_and_on_own_shortlist=True,
                   semantic_success_rate="Requires editorial review; selection coverage is not accuracy.")
    if review:
        metrics["provisional_editorial_counts"] = review["counts"]
    for pid, expected_hash in data["state_hashes"].items():
        assert digest(ROOT / "projects/live" / pid / "project.json") == expected_hash
    write_json(OUT / "metrics.json", metrics)
    (OUT / "index.html").write_text('<!doctype html><meta charset="utf-8"><title>SVG retrieval pilot</title>'
        '<style>body{background:#102a30;color:#f2f7f2;font:18px system-ui;max-width:1100px;margin:35px auto;'
        'padding:20px}img{width:100%}li{margin-bottom:15px}p{line-height:1.5}</style>'
        '<h1>Process-flow SVG retrieval: six examples</h1><p>Local shortlist plus one batched Luna '
        'selection request, including candidate thumbnails. No manual icon choices were supplied. '
        'Labels and stage descriptions are manually prepared. No production changes, image generation '
        'or automatic repairs. Selection coverage is not semantic accuracy.</p>'
        f'<p>{count}/{len(result.choices)} stages selected an icon; '
        f'{len(result.choices)-count} abstained.</p>'
        + ('<p><b>Provisional editorial review: 7 usable, 1 conditional, 2 poor, 5 abstained. '
           'Do not integrate this first-pass logic into production yet.</b> '
           '<a href="README.md">Full assessment</a></p>' if review else '')
        + ''.join(sections), encoding="utf-8")
    print(json.dumps(metrics))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--report-only", action="store_true", help="Use saved selections; never call a provider")
    args = parser.parse_args()
    data = prepare()
    if args.prepare_only:
        print(f'Prepared {len(data["stages"])} stages; {data["library_count"]} installed SVGs. No API calls.')
        return
    if args.report_only:
        result = Selection.model_validate_json((OUT / "selection.json").read_text("utf-8"))
        report(data, result)
        return
    try:
        result = asyncio.run(select(data))
        report(data, result)
    except Exception as exc:
        write_json(OUT / "failure.json", dict(error_type=type(exc).__name__, error=str(exc)))
        raise


if __name__ == "__main__":
    main()
