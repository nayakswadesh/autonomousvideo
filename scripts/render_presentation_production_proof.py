"""Offline production proof on an in-memory project copy; no live state or API writes."""
# ruff: noqa: I001 -- initialise workflow before importing the chapter renderer

from __future__ import annotations

import json
from pathlib import Path

from autonomous_studio.workflow import Studio  # noqa: F401
from autonomous_studio.domain.motion import MotionPlan
from autonomous_studio.domain.presentation import PRESENTATION_POLICY
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.rendering.longform import render_chapter
from autonomous_studio.storage.repository import Repository, digest, write_json
from autonomous_studio.workflow.presentation_selection import select_presentations

ROOT = Path(__file__).resolve().parents[1]


def preview_frames():
    output = ROOT / "output/presentation-production-proof"
    elapsed, seen, ffmpeg = 0.0, set(), FFmpeg()
    for folder in sorted(output.glob("chapter_*")):
        plan = json.loads((folder / "motion-plan.json").read_text(encoding="utf-8"))
        for shot in plan["shots"]:
            variant = shot.get("presentation_variant", "original")
            if variant != "original" and variant not in seen:
                ffmpeg.run(
                    [
                        "-ss",
                        elapsed + shot["end"] - 0.6,
                        "-i",
                        output / "review.mp4",
                        "-frames:v",
                        1,
                        output / f"{variant}.png",
                    ]
                )
                seen.add(variant)
        elapsed += plan["shots"][-1]["end"]
    print("Encoded variants inspected:", sorted(seen))


def main():
    repo = Repository(ROOT / "projects/live")
    project = repo.load("0414b832065b").model_copy(deep=True)
    project.creation_settings["longform_presentation_policy"] = PRESENTATION_POLICY
    project.longform_presentation_selections = {}
    output = ROOT / "output/presentation-production-proof"
    output.mkdir(parents=True, exist_ok=True)
    source_hashes, movies, plans, reports = {}, [], {}, {}
    for chapter in project.spec.chapters:
        source = repo.verify(project, project.longform_chapters[chapter.id])
        source_hashes[str(source)] = digest(source)
        source_plan = MotionPlan.model_validate_json(
            (source.parent / "motion-plan.json").read_text(encoding="utf-8")
        )
        selected, report = select_presentations(project, source_plan)
        plans[chapter.id] = selected
        reports[chapter.id] = report
    # Persist the decisions before any encoding, just like the live production stage.
    write_json(output / "presentation-selection-report.json", reports)
    write_json(output / "project-copy.json", project.model_dump(mode="json"))
    for chapter in project.spec.chapters:
        destination = output / chapter.id
        destination.mkdir(exist_ok=True)
        movie, _ = render_chapter(
            repo,
            project,
            chapter,
            project.longform_music,
            destination,
            motion_plan_override=plans[chapter.id],
        )
        movies.append(movie)
        print(f"Rendered {chapter.id}", flush=True)
    playlist = output / "chapters.txt"
    playlist.write_text("\n".join(f"file '{p.as_posix()}'" for p in movies), encoding="utf-8")
    ffmpeg = FFmpeg()
    ffmpeg.run(
        [
            "-f",
            "concat",
            "-safe",
            0,
            "-i",
            playlist,
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            output / "review.mp4",
        ]
    )
    assert all(digest(Path(path)) == sha for path, sha in source_hashes.items())
    write_json(
        output / "proof-qa.json",
        {
            "video": ffmpeg.inspect(output / "review.mp4"),
            "original_chapters_unchanged": True,
            "live_project_unchanged": repo.load(project.id).creation_settings.get(
                "longform_presentation_policy"
            )
            != PRESENTATION_POLICY,
            "api_calls": 0,
            "source_chapter_hashes": source_hashes,
        },
    )
    print(output / "review.mp4", flush=True)


if __name__ == "__main__":
    main()
