"""Visualise isolated background choices with identical copy, audio and renderer."""

from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

from autonomous_studio.domain.models import AssetPlan, VideoProject
from autonomous_studio.rendering.editorial import face, scene
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/shorts-asset-selection-pilot"
LIVE = ROOT / "projects/live"
CODE = {
    "qualitative_comparison",
    "study_design",
    "metric_pair",
    "metric_set",
    "big_metric",
    "timeline",
    "comparison",
    "data_chart",
}


def existing_image(project, shot_id):
    look = next(item for item in project.spec.presentation.shots if item.shot_id == shot_id)
    if not look.image_ref:
        return None
    artifact = next(a for a in project.artifacts if a.id == look.image_ref)
    path = LIVE / project.id / artifact.path
    assert path.resolve().is_relative_to((LIVE / project.id).resolve())
    assert digest(path) == artifact.sha256
    return path


def caption_title(image, text, xy, size=30):
    ImageDraw.Draw(image).text(xy, text, font=face(size, True), fill="#e9f0f2")


def main():
    ffmpeg, entries, sections = FFmpeg(), [], []
    results = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    for result in results:
        if not result["validation_passed"]:
            continue
        folder = OUT / result["project_id"]
        project = VideoProject.model_validate_json(
            (folder / "original-project.json").read_text(encoding="utf-8")
        )
        plan = AssetPlan.model_validate_json((folder / "pilot-plan.json").read_text("utf-8"))
        proposed = {look.shot_id: look for look in plan.display}
        has_image = {shot for image in plan.images for shot in image.shot_ids}
        selected = [
            s
            for s in project.spec.shots
            if s.kind in CODE and (bool(existing_image(project, s.id)) != (s.id in has_image))
        ]
        # One unchanged abstract comparison is a deliberate control per project.
        controls = [
            s
            for s in project.spec.shots
            if s.kind == "qualitative_comparison"
            and s not in selected
            and existing_image(project, s.id) is None
            and s.id not in has_image
        ]
        if controls:
            selected.append(controls[0])
        if not selected:
            continue
        video = next(a for a in reversed(project.artifacts) if a.role == "prototype")
        original_movie = LIVE / project.id / video.path
        assert digest(original_movie) == video.sha256
        for shot in selected:
            target = folder / shot.id
            target.mkdir(exist_ok=True)
            old_path = existing_image(project, shot.id)
            if shot.id in has_image:
                # Do not silently substitute an irrelevant existing asset for a new image.
                if old_path is None:
                    write_json(
                        target / "needs-image.json",
                        {
                            "reason": "Newly image-led choice",
                            "briefs": [
                                i.model_dump(mode="json")
                                for i in plan.images
                                if shot.id in i.shot_ids
                            ],
                        },
                    )
                    print(f"Needs image: {project.id}/{shot.id}", flush=True)
                    continue
                new_path = old_path
            else:
                new_path = None
            changed = bool(old_path) != bool(new_path)
            copy_project = project.model_copy(deep=True)
            # Keep every letter, cue, box and colour under the SAME current renderer.
            # Only the supplied background path changes in these previews.
            a = scene(project, shot, 0.9, old_path)
            b = scene(copy_project, shot, 0.9, new_path)
            a.save(target / "current.png")
            b.save(target / "pilot.png")
            board = Image.new("RGB", (1200, 1265), "#101923")
            caption_title(board, project.spec.brief.topic.strip('"')[:75], (28, 20), 30)
            caption_title(board, f"{shot.id} / {shot.kind}", (28, 63), 23)
            caption_title(board, "Current asset choice", (28, 112), 28)
            caption_title(
                board, "Refined choice" if changed else "Unchanged control", (626, 112), 28
            )
            board.paste(a.resize((540, 960), Image.Resampling.LANCZOS), (28, 158))
            board.paste(b.resize((540, 960), Image.Resampling.LANCZOS), (626, 158))
            caption_title(
                board, "Identical narration, copy, timing and production template", (28, 1156), 24
            )
            caption_title(board, "Background choice only; no live project replaced", (28, 1197), 24)
            board.save(target / "comparison.png")
            records = []
            for progress in (0.05, 0.25, 0.5, 0.75, 0.95):
                scene(copy_project, shot, progress, new_path, records=records)
            contrast = [r["contrast_estimate"] for r in records if "contrast_estimate" in r]
            assert not contrast or min(contrast) >= 4.5
            movie = target / "comparison.mp4"
            clip_project = project.model_copy(deep=True)
            clip_project.spec.brief.width, clip_project.spec.brief.height = 540, 960
            clip_copy = copy_project.model_copy(deep=True)
            clip_copy.spec.brief.width, clip_copy.spec.brief.height = 540, 960
            if not movie.exists():
                audio = target / "existing-audio.wav"
                ffmpeg.run(
                    [
                        "-ss",
                        shot.start,
                        "-i",
                        original_movie,
                        "-t",
                        shot.duration,
                        "-vn",
                        "-c:a",
                        "pcm_s16le",
                        audio,
                    ]
                )

                def frames():
                    for i in range(math.ceil(shot.duration * 24)):
                        progress = min(0.999999, i / 24 / shot.duration)
                        left = scene(clip_project, shot, progress, old_path)
                        right = scene(clip_copy, shot, progress, new_path) if changed else left
                        frame = Image.new("RGB", (1080, 1020), "#101923")
                        frame.paste(left, (0, 60))
                        frame.paste(right, (540, 60))
                        caption_title(frame, "Current choice", (16, 15), 25)
                        caption_title(
                            frame,
                            "Refined choice" if changed else "Unchanged control",
                            (556, 15),
                            25,
                        )
                        yield frame

                ffmpeg.encode(frames(), 1080, 1020, 24, target / "silent.mp4")
                ffmpeg.mux(target / "silent.mp4", audio, movie)
            record = {
                "project": project.id,
                "shot": shot.id,
                "kind": shot.kind,
                "background_changed": changed,
                "before_image": bool(old_path),
                "after_image": bool(new_path),
                "copy_and_audio_unchanged": True,
                "proposed_strategy": proposed[shot.id].visual_strategy,
                "rationale": proposed[shot.id].visual_rationale,
                "minimum_text_contrast": min(contrast) if contrast else None,
                "qa": ffmpeg.inspect(movie),
            }
            entries.append(record)
            write_json(OUT / "preview-manifest.json", entries)
            rel = f"{project.id}/{shot.id}"
            sections.append(
                f"<h2>{project.spec.brief.topic} / {shot.id}</h2>"
                f'<p>{record["rationale"]}</p><img src="{rel}/comparison.png">'
                f'<video controls preload="none" src="{rel}/comparison.mp4"></video>'
            )
            print(f"Ready: {rel}; background changed={changed}", flush=True)
    (OUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Shorts asset selection pilot</title>'
        "<style>body{background:#101923;color:#edf3f4;font:18px system-ui;max-width:1200px;"
        "margin:30px auto;padding:24px}img,video{width:100%;max-height:900px;object-fit:contain}"
        "h2{margin-top:55px}p{line-height:1.5;color:#b8cbd2}</style>"
        "<h1>Background choice: current versus refined</h1><p>The same current production "
        "renderer, original approved display copy, subtitles and existing audio are used "
        "on both sides. Only the image-versus-plain-background choice changes. Archival "
        "source-search proposals were not executed; these comparisons do not evaluate "
        "new image prompts or archival discovery. Live projects are unchanged.</p>"
        + "".join(sections),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
