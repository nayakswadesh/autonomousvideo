"""Separate, explicitly labelled two-line caption stress boards, without API calls."""
# ruff: noqa: I001 -- import review helper first to initialise workflow imports

from __future__ import annotations

import json

from PIL import Image, ImageDraw
from pydantic import TypeAdapter

from scripts.review_variant_subtitles import OUT, SOURCE, caption_top
from autonomous_studio.rendering.longform_motion import _caption, _font
from autonomous_studio.rendering.semantic_diagrams import Scene
from autonomous_studio.rendering.semantic_variants import NAMES, render_variant


def main():
    rows = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    results = []
    for row in rows:
        scene = TypeAdapter(Scene).validate_python(row["scene"])
        (OUT / scene.treatment).mkdir(parents=True, exist_ok=True)
        # Use a longer extract from the same approved narration. This is a static
        # typography test, not a proposed change to production caption grouping.
        words = scene.narration.split()
        text = " ".join(words[: min(22, len(words))])
        if caption_top(text)[1] == 1:
            text += " " + text
        top, lines = caption_top(text)
        board = Image.new("RGB", (2400, 820), "#101d2a")
        draw = ImageDraw.Draw(board)
        draw.text(
            (28, 22),
            row["name"] + " / TWO-LINE STRESS TEST",
            font=_font("BarlowCondensed-Bold.ttf", 42),
            fill="white",
        )
        for i, variant in enumerate(row["variants"]):
            records = []
            image = render_variant(
                scene, scene.duration - 0.05, variant, size=(1920, 1080), records=records
            )
            overlaps = [r["role"] for r in records if any(b[3] > top for b in r["bounds"])]
            _caption(image, text)
            draw.text(
                (28 + i * 1190, 88),
                NAMES[variant],
                font=_font("BarlowCondensed-Bold.ttf", 30),
                fill="#b4cbd4",
            )
            board.paste(image.resize((1150, 647), Image.Resampling.LANCZOS), (28 + i * 1190, 140))
            results.append(
                {
                    "variant": variant,
                    "lines": lines,
                    "caption_top": top,
                    "overlapping_text_roles": overlaps,
                }
            )
        board.save(OUT / scene.treatment / "two-line-stress-board.png")
    (OUT / "two-line-stress-audit.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
