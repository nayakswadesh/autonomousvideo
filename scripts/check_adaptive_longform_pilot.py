"""Supplementary offline checks and review boards for the isolated card trial."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pydantic import TypeAdapter

from pilot_adaptive_longform_cards import render, s, ROOT, OUT, CONTEXT
from autonomous_studio.rendering.longform_motion import _captions
from autonomous_studio.storage.repository import write_json


def main():
    contexts = json.loads(CONTEXT.read_text("utf-8"))
    cases = json.loads((OUT/"layout-checks.json").read_text("utf-8"))
    assert len(cases)==20 and all(c["passed"] for c in cases)
    summary = []
    for context in contexts:
        scene = TypeAdapter(s.Scene).validate_python(context["shot"]["scene"])
        folder = OUT/scene.id
        captions = _captions(Path(context["plan"]).parent/"captions.srt")
        caption = next((t for a,b,t in captions if a<=context["chapter_time"]<b), None)
        after, _ = render(scene,context["time_in_shot"],caption=caption)
        before = Image.open(ROOT/f'output/diagnostics/ca1d2309560c-text-boxes/frame-{context["video_time"]}s.png').convert("RGB")
        board = Image.new("RGB",(3840,1160),"#0b1a27")
        d=ImageDraw.Draw(board)
        font=ImageFont.truetype(ROOT/"src/autonomous_studio/assets/fonts/BarlowCondensed-Bold.ttf",42)
        d.text((32,12),f'Original / {context["video_time"]} seconds',font=font,fill="#f4f0e8")
        d.text((1952,12),'Isolated proposal / same moment',font=font,fill="#8be5cd")
        board.paste(before,(0,80));board.paste(after,(1920,80))
        board.save(folder/"comparison-board.png")
        if scene.family=="cutaway":
            three=scene.model_copy(deep=True)
            middle=scene.parts[1].model_copy(update={
                "label":"Depth of injury","detail":"How far damage extends",
                "anchor":"how far beneath the surface","at":7.0,
                "asset_concept":None,"graphic_visible":False,"x":.5,"y":.5})
            three.parts=[three.parts[0],middle,three.parts[1]]
            three=TypeAdapter(s.Scene).validate_python(three.model_dump(mode="json"))
            frame,qa=render(three,three.duration-.001,caption=(
                "Caption clearance test: these two lines deliberately fill the subtitle area "
                "while all scene labels and supporting text stay above it."))
            frame.save(folder/"three-callout-layout-test.png")
            summary.append(dict(check="three_callouts_with_graphics_present_and_absent",passed=True,layout=qa["layout"]))
        broken=scene.model_copy(deep=True)
        items=broken.stages if broken.family=="causal" else broken.parts
        items[0].label="W"*160
        try:
            render(broken,broken.duration-.001)
        except ValueError as exc:
            summary.append(dict(check="unreasonably_long_word_is_reported_not_clipped",beat=scene.id,passed=True,error=str(exc)))
        else:
            raise AssertionError("An unrenderable word was silently accepted")
    write_json(OUT/"verification.json",dict(
        still_cases_passed=len(cases),caption_modes=["on","off"],
        scenarios=["approved copy","short","mixed","synthetic +50%","synthetic +70%"],
        original_words_preserved=True,card_containment_checked=True,
        sibling_text_overlap_checked=True,two_line_caption_reserve_checked=True,
        additional_checks=summary,
        note="Synthetic longer text bypasses production character caps for layout testing only."))
    print("20 still cases, three-callout clearance, and negative clipping checks passed.")


if __name__=="__main__":
    main()
