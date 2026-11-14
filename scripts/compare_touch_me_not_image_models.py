"""Isolated, exact-prompt image model comparison; never saves the live project."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
from pathlib import Path
from unittest.mock import patch

from autonomous_studio.config import Settings
from autonomous_studio.domain.models import AssetPlan, VideoProject
from autonomous_studio.providers.images import OpenAIImages
from autonomous_studio.providers.openai import OpenAIClient
from autonomous_studio.storage.repository import Repository, digest, write_json
from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "projects/live/8efb96b0789d"
SOURCE = LIVE / "artifacts/v002-assets_preparing-0f5bf634"
OUT = ROOT / "output/imagegen/touch-me-not-image2-vs-flare"
MODEL = "gpt-image-2.5-flare"
REFERENCE = None


def estimated_cost(usage):
    """Standard USD token-rate estimate, not an invoice or fixed per-image price."""
    if not usage:
        return None
    details = usage.get("input_tokens_details", {})
    text = details.get("text_tokens", 0)
    images = details.get("image_tokens", 0)
    return round((text * 5 + images * 8 + usage["output_tokens"] * 30) / 1_000_000, 6)


async def generate(image_ids=None):
    variant = MODEL.rsplit("-", 1)[-1]
    OUT.mkdir(parents=True, exist_ok=True)
    original_hash = digest(LIVE / "project.json")
    original = VideoProject.model_validate_json((LIVE / "project.json").read_text("utf-8"))
    plan = AssetPlan.model_validate_json((SOURCE / "asset-plan.json").read_text("utf-8"))
    selected = [image for image in plan.images if not image_ids or image.id in image_ids]
    if image_ids and {image.id for image in selected} != set(image_ids):
        raise ValueError("Requested image IDs are not in the saved asset plan")
    # Preflight saved requests before any paid request. Historic prompts can differ
    # from today's production wrapper; replay those exact payloads, not a rewrite.
    saved = {}
    for image in selected:
        request = json.loads((SOURCE / f"{image.id}.prompt.json").read_text("utf-8"))
        assert request["model"] == "gpt-image-2"
        assert request["size"] == "864x1536" and request["quality"] == "medium"
        assert request["n"] == 1 and request["output_format"] == "png"
        assert (SOURCE / f"{image.id}.png").is_file()
        baseline = json.loads((SOURCE / f"{image.id}.usage.json").read_text("utf-8"))
        assert baseline["request"] == request
        assert digest(SOURCE / f"{image.id}.png") == baseline["sha256"]
        if REFERENCE:
            assert (REFERENCE / f"{image.id}-flare.png").is_file()
        saved[image.id] = request
    repo = Repository(OUT / "isolated-store")
    try:
        project = repo.load(original.id)
    except ValueError:
        project = original.model_copy(deep=True)
        project.auto_assets.image_model = MODEL
        project.auto_assets.max_image_requests = len(selected)
        project.image_requests = 0
        project.artifacts = []
        project.revision = 0
        repo.create(project)
    assert project.auto_assets.image_model == MODEL
    client = OpenAIClient(Settings.environment(), repo.project_dir(project.id) / "provider-cache")
    client.settings.require_key()
    adapter = OpenAIImages(client, repo)
    folder = repo.project_dir(project.id) / "comparison-images"
    folder.mkdir(parents=True, exist_ok=True)
    manifest = {
        "project_id": original.id,
        "original_version": original.version,
        "live_project_sha256_before": original_hash,
        "baseline": "Existing production Image 2 outputs, not newly generated controls",
        "test_model": MODEL,
        "quality": "medium",
        "size": "864x1536",
        "new_request_cap": len(selected),
        "automatic_retries": 0,
        "cost_note": "Estimates use standard rates: $5/M text input, $8/M image input, $30/M image output; exclude taxes/discounts.",
        "images": [],
    }
    for image in selected:
        output = folder / f"{image.id}.png"
        expected = {**saved[image.id], "model": MODEL}
        print(f"Generating {image.id}: exact saved prompt; {MODEL}", flush=True)
        # Test-only substitution: the production adapter retains its accounting,
        # validation, cache and single-attempt HTTP logic, but replays the receipt.
        # Fingerprint and usage receipt both use this identical saved payload.
        with patch("autonomous_studio.providers.images.image_payload", return_value=expected):
            artifact = await adapter.generate(project, image, output)
        repo.save(project, "comparison_image_complete", {"image_id": image.id})
        baseline_usage = json.loads((SOURCE / f"{image.id}.usage.json").read_text("utf-8"))
        new_usage = json.loads(output.with_suffix(".usage.json").read_text("utf-8"))
        assert new_usage["request"] == expected
        shutil.copyfile(SOURCE / f"{image.id}.png", OUT / f"{image.id}-image2.png")
        shutil.copyfile(output, OUT / f"{image.id}-{variant}.png")
        write_json(OUT / f"{image.id}-request.json", expected)
        write_json(OUT / f"{image.id}-{variant}-usage.json", new_usage)
        manifest["images"].append({
            "id": image.id,
            "shot_ids": image.shot_ids,
            "baseline_file": f"{image.id}-image2.png",
            "test_file": f"{image.id}-{variant}.png",
            "prompt_file": f"{image.id}-request.json",
            "baseline_usage": baseline_usage.get("usage"),
            f"{variant}_usage": new_usage.get("usage"),
            "baseline_estimated_usd": estimated_cost(baseline_usage.get("usage")),
            f"{variant}_estimated_usd": estimated_cost(new_usage.get("usage")),
            f"{variant}_latency_seconds": artifact.latency_seconds,
            "cache_hit": new_usage["cache_hit"],
        })
        write_json(OUT / "manifest.json", manifest)
        print(f"Completed {image.id}; usage saved", flush=True)
    assert digest(LIVE / "project.json") == original_hash, "Live project snapshot changed"
    manifest["live_project_unchanged"] = True
    write_json(OUT / "manifest.json", manifest)
    boards()


def boards():
    manifest = json.loads((OUT / "manifest.json").read_text("utf-8"))
    variant = manifest["test_model"].rsplit("-", 1)[-1]
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 22)
    small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 17)
    thumbs = []
    for entry in manifest["images"]:
        pictures = [(OUT / entry["baseline_file"], "Image 2 - existing")]
        if REFERENCE:
            pictures.append((REFERENCE / f"{entry['id']}-flare.png", "2.5 Flare - existing"))
        pictures.append((OUT / entry.get("test_file", entry.get("flare_file")),
                         f"2.5 {variant.title()} - new"))
        board = Image.new("RGB", (452 * len(pictures), 872), "#18212b")
        draw = ImageDraw.Draw(board)
        for column, (path, label) in enumerate(pictures):
            x = 12 + column * 452
            draw.text((x + 12, 12), label, font=font, fill="white")
            with Image.open(path) as im:
                # Preview resampling only: preserve each full image, no crops or colour changes.
                preview = ImageOps.contain(im.convert("RGB"), (428, 760))
                board.paste(preview, (x, 51))
        draw.text((24, 825), entry["id"] + " | same prompt, medium, 864 x 1536", font=small, fill="white")
        board.save(OUT / f"{entry['id']}-comparison.jpg", quality=94)
        thumbs.append(board.resize((678, round(872 * 678 / board.width)), Image.Resampling.LANCZOS))
    columns = min(2, len(thumbs))
    rows = (len(thumbs) + columns - 1) // columns
    row_height = max(thumb.height for thumb in thumbs)
    grid = Image.new("RGB", (678 * columns, row_height * rows), "#18212b")
    for index, thumb in enumerate(thumbs):
        grid.paste(thumb, ((index % columns) * 678, (index // columns) * row_height))
    grid.save(OUT / ("all-four-comparisons.jpg" if len(thumbs) == 4 else "comparisons.jpg"), quality=94)
    print(json.dumps({"folder": str(OUT), "completed": len(manifest["images"]),
                      "baseline_estimated_usd": sum(e["baseline_estimated_usd"] or 0 for e in manifest["images"]),
                      f"{variant}_estimated_usd": sum(e[f"{variant}_estimated_usd"] or 0 for e in manifest["images"])}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--boards-only", action="store_true")
    parser.add_argument("--project-id", default="8efb96b0789d")
    parser.add_argument("--source-dir", default="artifacts/v002-assets_preparing-0f5bf634")
    parser.add_argument("--image-id", action="append")
    parser.add_argument("--model", choices=("gpt-image-2.5-flare", "gpt-image-2.5-sunburst"), default=MODEL)
    parser.add_argument("--reference-comparison")
    parser.add_argument("--output", default="output/imagegen/touch-me-not-image2-vs-flare")
    args = parser.parse_args()
    LIVE = (ROOT / "projects/live" / args.project_id).resolve()
    SOURCE = (LIVE / args.source_dir).resolve()
    OUT = (ROOT / args.output).resolve()
    MODEL = args.model
    REFERENCE = (ROOT / args.reference_comparison).resolve() if args.reference_comparison else None
    assert LIVE.is_relative_to(ROOT / "projects/live")
    assert SOURCE.is_relative_to(LIVE)
    assert OUT.is_relative_to(ROOT / "output/imagegen")
    assert REFERENCE is None or REFERENCE.is_relative_to(ROOT / "output/imagegen")
    if args.boards_only:
        boards()
    else:
        asyncio.run(generate(args.image_id))
