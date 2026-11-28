"""Rebuild reuse accepts image-only empty batches without weakening scene checks."""

import asyncio
import json
from contextlib import nullcontext
from types import SimpleNamespace as NS

import pytest
from pydantic import TypeAdapter

from autonomous_studio.domain.models import LongFormSpec, State
from autonomous_studio.domain.semantic import SemanticDecision, SemanticDecisionBatch
from autonomous_studio.rendering.semantic_diagrams import Scene
from autonomous_studio.workflow import Studio


def setup(monkeypatch, *, image_schema=1, image_kind="camera"):
    import autonomous_studio.rendering.longform as rendering
    import autonomous_studio.workflow.motion_planning as motion
    import autonomous_studio.workflow.semantic_integration as semantic

    scene = {
        "id": "code-beat", "family": "editorial_frame", "treatment": "statement_reveal",
        "topic": "A sample", "title": "The result", "narration": "The sample changed.",
        "duration": 4, "lines": [{"label": "Sample changed", "anchor": "sample changed",
                                   "symbol": "box", "at": 0.1}],
    }
    code = SemanticDecisionBatch(schema_version=2, chapter_id="code", decisions=[SemanticDecision(
        beat_id="code-beat", mode="diagram", scene_json=json.dumps(scene),
        chosen_because="An approved statement explains the result.",
        rejected_alternative="No alternative scene needed.",
    )])
    image = SemanticDecisionBatch(schema_version=image_schema, chapter_id="image", decisions=[])
    beat = NS(id="code-beat", model_dump=lambda **_: {"id": "code-beat"})
    chapters = [NS(id="code", visual_beats=[beat]), NS(id="image", visual_beats=[])]
    approval = NS(id="old-review", gate="prototype", decision="pending")
    project = NS(
        id="project", spec=LongFormSpec.model_construct(
            chapters=chapters, brief=NS(width=1920, height=1080, fps=24)
        ), state=State.LONGFORM_REVIEW_APPROVAL, version=1,
        longform_visual_plan=True, longform_voices={"voice": True}, longform_media={"image": True},
        longform_semantic_decisions={"code": code, "image": image},
        longform_semantic_hashes={"code": "code-v2", "image": f"image-v{image_schema}"},
        longform_word_timings={}, longform_chapter_hashes={"old": "hash"},
        longform_chapters={"old": True}, creation_settings={},
        last_error=None, last_error_code=None,
        pending=lambda: approval, model_dump=lambda **_: {},
    )
    saved, validations, runs = [], [], []
    repo = NS(lock=lambda _: nullcontext(), load=lambda _: project,
              save=lambda p, event, report: saved.append((event, report)))
    studio = Studio.__new__(Studio)
    studio.repo = repo

    async def resume(project_id):
        runs.append(project_id)
        return project

    studio.run = resume
    monkeypatch.setattr(rendering, "narration_windows", lambda *_: [(NS(id="block"), None, 0, 4)])
    monkeypatch.setattr(motion, "plan_motion_chapter", lambda p, c, w, **_: (
        NS(shots=[NS(kind="fact_reveal" if c == "code" else image_kind)]), {}
    ))
    monkeypatch.setattr(semantic, "semantic_input_hash",
                        lambda p, c, b, *, schema_version=2: f"{c.id}-v{schema_version}")
    monkeypatch.setattr(semantic, "validate_decision_inputs",
                        lambda p, c, batch, b: validations.append((c, batch.model_dump())))
    return studio, project, approval, saved, validations, runs


@pytest.mark.parametrize("image_schema", [1, 2])
def test_mixed_chapter_rebuild_preserves_scenes_and_upgrades_only_empty_metadata(
    monkeypatch, image_schema
):
    studio, project, approval, saved, validations, runs = setup(
        monkeypatch, image_schema=image_schema
    )
    original_code = project.longform_semantic_decisions["code"].model_dump()
    original_code["decisions"][0]["scene_json"] = TypeAdapter(Scene).validate_json(
        original_code["decisions"][0]["scene_json"]
    ).model_dump_json()
    original_voice = project.longform_voices.copy()
    result = asyncio.run(studio.rebuild_longform("project", reuse_approved_semantic=True))
    assert result.version == 2 and result.state == State.LONGFORM_SEMANTIC_PLANNING
    assert result.longform_semantic_decisions["code"].model_dump() == original_code
    assert result.longform_semantic_decisions["image"].schema_version == 2
    assert result.longform_semantic_decisions["image"].decisions == []
    assert result.longform_semantic_hashes == {"code": "code-v2", "image": "image-v2"}
    assert result.longform_voices == original_voice
    assert all(batch["schema_version"] == 2 for _, batch in validations)
    assert approval.decision == "superseded"
    assert runs == ["project"] and len(saved) == 1
    assert result.creation_settings["semantic_replay_only_version"] == 2


@pytest.mark.parametrize("failure", ["stale", "missing", "nonempty-v1", "designed-but-empty"])
def test_rebuild_still_rejects_missing_changed_or_incomplete_scene_inputs(monkeypatch, failure):
    studio, project, approval, saved, _, runs = setup(
        monkeypatch, image_kind="fact_reveal" if failure == "designed-but-empty" else "camera"
    )
    if failure == "stale":
        project.longform_semantic_hashes["image"] = "changed"
    elif failure == "missing":
        project.longform_semantic_decisions.pop("image")
    elif failure == "nonempty-v1":
        project.longform_semantic_decisions["image"].decisions.append(SemanticDecision(
            beat_id="old", mode="keep", scene_json="", chosen_because="Legacy keep decision.",
            rejected_alternative="No alternative chosen.",
        ))
    with pytest.raises(ValueError):
        asyncio.run(studio.rebuild_longform("project", reuse_approved_semantic=True))
    assert project.version == 1 and approval.decision == "pending"
    assert not saved and not runs
