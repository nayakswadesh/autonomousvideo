"""Deterministic layout variety, after final scene assembly and measured alignment."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict

from pydantic import TypeAdapter

from autonomous_studio.domain.presentation import PRESENTATION_POLICY, PresentationSelection
from autonomous_studio.rendering.presentation import (
    PRESENTATION_RENDER_VERSION,
    REGISTRY,
    feasible_presentations,
    validate_presentation,
)
from autonomous_studio.rendering.semantic_diagrams import Scene


def enabled(project):
    settings = (
        project.get("creation_settings", {})
        if isinstance(project, dict)
        else getattr(project, "creation_settings", {})
    )
    return settings.get("longform_presentation_policy") == PRESENTATION_POLICY


def fingerprint(project, scene):
    return hashlib.sha256(
        json.dumps(
            {
                "scene": scene.model_dump(mode="json"),
                "version": project.version,
                "captions": project.spec.closed_captions,
                "size": [project.spec.brief.width, project.spec.brief.height],
                "renderer": PRESENTATION_RENDER_VERSION,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


def _scene(shot):
    return TypeAdapter(Scene).validate_python(shot.scene)


def select_presentations(project, plan):
    """Mutate only studio-owned selection state; never modify approved scene content."""
    if not enabled(project):
        return plan, {"policy": "original", "selections": []}
    counts, last = defaultdict(Counter), {}
    for chapter in project.spec.chapters:
        if chapter.id == plan.chapter_id:
            break
        ids = {beat.id for beat in chapter.visual_beats}
        for beat in chapter.visual_beats:
            saved = project.longform_presentation_selections.get(chapter.id, {}).get(beat.id)
            if saved and saved.project_version == project.version and beat.id in ids:
                key = (saved.family, saved.treatment)
                counts[key][saved.variant] += 1
                last[key] = saved.variant
    saved_chapter = project.longform_presentation_selections.get(plan.chapter_id, {})
    selected, shots, report = {}, [], []
    for shot in plan.shots:
        if shot.kind != "semantic_diagram":
            shots.append(shot)
            continue
        scene = _scene(shot)
        key = (scene.family, scene.treatment)
        if key not in REGISTRY:
            shots.append(shot)
            continue
        signature = fingerprint(project, scene)
        saved = saved_chapter.get(shot.id)
        if saved and saved.scene_fingerprint == signature:
            validate_presentation(
                scene,
                saved.variant,
                size=(plan.width, plan.height),
                captions=project.spec.closed_captions,
            )
            choice = saved
            reused = True
        else:
            candidates, rejected = feasible_presentations(
                scene, size=(plan.width, plan.height), captions=project.spec.closed_captions
            )
            # No immediate repetition if any compatible alternative exists.
            pool = [v for v in candidates if v != last.get(key)] or candidates

            def priority(v):
                seed = f"{project.id}:{project.version}:{shot.id}:{v}"
                return counts[key][v], hashlib.sha256(seed.encode()).hexdigest()

            variant = min(pool, key=priority)
            choice = PresentationSelection(
                project_version=project.version,
                scene_fingerprint=signature,
                family=scene.family,
                treatment=scene.treatment,
                variant=variant,
                reason="Least-used compatible layout; avoid immediate repetition; stable tie-break",
                rejected=rejected,
            )
            reused = False
        selected[shot.id] = choice
        counts[key][choice.variant] += 1
        last[key] = choice.variant
        shots.append(shot.model_copy(update={"presentation_variant": choice.variant}))
        report.append({"beat_id": shot.id, "reused": reused, **choice.model_dump(mode="json")})
    project.longform_presentation_selections[plan.chapter_id] = selected
    return plan.model_copy(update={"shots": shots}), {
        "policy": PRESENTATION_POLICY,
        "renderer": PRESENTATION_RENDER_VERSION,
        "selections": report,
    }


def apply_saved_presentations(project, plan):
    """Reconstruction and rendering must read the durable selection, never reroll it."""
    if not enabled(project):
        return plan
    shots = []
    saved_chapter = project.longform_presentation_selections.get(plan.chapter_id, {})
    for shot in plan.shots:
        if shot.kind == "semantic_diagram":
            scene = _scene(shot)
            if (scene.family, scene.treatment) in REGISTRY:
                saved = saved_chapter.get(shot.id)
                if saved is None or saved.scene_fingerprint != fingerprint(project, scene):
                    raise ValueError(
                        f"{shot.id} has no matching saved presentation; prepare scenes first"
                    )
                validate_presentation(
                    scene,
                    saved.variant,
                    size=(plan.width, plan.height),
                    captions=project.spec.closed_captions,
                )
                shot = shot.model_copy(update={"presentation_variant": saved.variant})
        shots.append(shot)
    return plan.model_copy(update={"shots": shots})
