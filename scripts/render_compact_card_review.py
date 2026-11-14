"""Render three saved beats for layout review; no provider calls or project mutations."""

from __future__ import annotations

import json
import math
from pathlib import Path

from pydantic import TypeAdapter

from autonomous_studio.workflow import Studio  # Initialize workflow imports before renderers.

# isort: split

from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.rendering.longform_motion import _caption, _captions
from autonomous_studio.rendering.semantic_diagrams import Scene, render_frame
from autonomous_studio.storage.repository import write_json


def main():
    root = Path(__file__).resolve().parents[1]
    studio = Studio(root / "projects/live")
    project = studio.repo.load("3d2237d40117")
    project_root = studio.repo.project_dir(project.id)
    output = project_root / "comparisons/compact-text-cards"
    output.mkdir(parents=True, exist_ok=False)
    plan_artifact = next(
        a for a in reversed(project.artifacts)
        if a.role == "longform_motion_plan" and "chapter-2-" in a.path
    )
    plan_path = studio.repo.verify(project, plan_artifact)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    source = studio.repo.verify(project, project.current_artifacts("prototype")[-1])
    captions = _captions(plan_path.parent / "captions.srt")
    fps, width, height = plan["fps"], plan["width"], plan["height"]
    prefix_frames = round(project.spec.chapters[0].target_duration * fps)
    ffmpeg = FFmpeg()
    manifest = []
    for beat_id, poster_second in (("ch2-beat5", 127), ("ch2-beat7", 148), ("ch2-beat8", 168)):
        shot = next(shot for shot in plan["shots"] if shot["id"] == beat_id)
        scene = TypeAdapter(Scene).validate_python(shot["scene"])
        start_frame = math.ceil(shot["start"] * fps - 1e-8)
        end_frame = math.ceil(shot["end"] * fps - 1e-8)
        global_start = (prefix_frames + start_frame) / fps
        seconds = (end_frame - start_frame) / fps
        before = output / f"{beat_id}-before.mp4"
        after = output / f"{beat_id}-after.mp4"
        silent = output / f"{beat_id}-picture.mp4"
        ffmpeg.run([
            "-ss", global_start, "-i", source, "-t", seconds,
            "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
            "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", before,
        ])

        def frame_at(chapter_time):
            frame = render_frame(
                scene, chapter_time - shot["start"], size=(width, height),
                presentation="production",
            )
            caption = next(
                (text for start, end, text in captions if start <= chapter_time < end), None
            )
            if caption:
                _caption(frame, caption)
            return frame

        ffmpeg.encode(
            (frame_at(index / fps) for index in range(start_frame, end_frame)),
            width, height, fps, silent,
        )
        ffmpeg.run([
            "-i", silent, "-ss", global_start, "-i", source,
            "-map", "0:v:0", "-map", "1:a:0", "-t", seconds,
            "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart", after,
        ])
        ffmpeg.run([
            "-ss", poster_second, "-i", source, "-frames:v", "1",
            output / f"{beat_id}-before.png",
        ])
        frame_at(poster_second - prefix_frames / fps).save(output / f"{beat_id}-after.png")
        qa = ffmpeg.inspect(after)
        if not qa["decodable"] or not qa["has_audio"] or not qa["has_video"]:
            raise ValueError(f"review clip failed QA: {beat_id}")
        if abs(qa["duration"] - seconds) > 0.15:
            raise ValueError(f"review clip duration changed: {beat_id}")
        manifest.append({"beat": beat_id, "start": global_start, "duration": seconds, "qa": qa})
        print(f"Ready: {after}", flush=True)
    write_json(output / "manifest.json", manifest)


if __name__ == "__main__":
    main()
