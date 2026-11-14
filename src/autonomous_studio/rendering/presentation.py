"""Presentation registry and executable layout checks; no creative/model decisions."""

from __future__ import annotations

from dataclasses import dataclass

from autonomous_studio.rendering import semantic_diagrams as semantic
from autonomous_studio.rendering.semantic_variants import NAMES, VARIANTS, render_variant

PRESENTATION_RENDER_VERSION = "approved-layouts-1"


@dataclass(frozen=True)
class Presentation:
    id: str
    name: str
    family: str
    treatment: str
    graphics: str = "approved visibility; present, absent or mixed"
    item_counts: tuple[int, ...] = ()
    copy_policy: str = "Existing scene slots; measured wrapping; no shortening or dropped reveals"
    caption_policy: str = "Executable preflight; reserve production two-line panel when enabled"


REGISTRY = {
    key: tuple(
        Presentation(
            v,
            "Current design" if v == "original" else NAMES[v],
            *key,
            item_counts=(3, 4) if key == ("synthesis", "mosaic") else (),
        )
        for v in ("original", *variants)
    )
    for key, variants in VARIANTS.items()
}


def registered(scene, variant):
    if variant == "original":
        return
    if variant not in {item.id for item in REGISTRY.get((scene.family, scene.treatment), ())}:
        raise ValueError(f"Unsupported presentation {variant} for {scene.family}/{scene.treatment}")


def render_presentation(scene, now, variant="original", *, size=(960, 540), records=None):
    registered(scene, variant)
    if variant != "original":
        return render_variant(scene, now, variant, size=size, records=records)
    token = semantic._TEXT_BOUNDS.set(records)
    try:
        return semantic.render_frame(scene, now, size=size, presentation="production")
    finally:
        semantic._TEXT_BOUNDS.reset(token)


def validate_presentation(scene, variant, *, size=(1920, 1080), captions=False):
    """Preflight the selected renderer, including intermediate entrances and captions."""
    registered(scene, variant)
    end = max(0, scene.duration - 0.001)
    times = {0.0, end}
    for _, at in semantic.scene_cues(scene):
        times.update(min(end, max(0, at + offset)) for offset in (0.001, 0.24, 0.49))
    token = semantic._STRICT_TEXT_FIT.set(True)
    try:
        # Work in normalised design coordinates but paint at the requested native size.
        for now in sorted(times):
            records = []
            render_presentation(scene, now, variant, size=size, records=records)
            boxes = [b for r in records for b in r["bounds"]]
            bottom = 442 if captions else 520  # production two-line panel starts at 442
            if any(b[0] < 20 or b[1] < 20 or b[2] > 940 or b[3] > bottom for b in boxes):
                raise ValueError("Text enters subtitle or frame-safe area")
            for i, a in enumerate(boxes):
                for b in boxes[i + 1 :]:
                    if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                        raise ValueError("Visible text groups overlap")
    finally:
        semantic._STRICT_TEXT_FIT.reset(token)


def feasible_presentations(scene, *, size=(1920, 1080), captions=False):
    accepted, rejected = [], {}
    for choice in REGISTRY.get((scene.family, scene.treatment), ()):
        try:
            if choice.item_counts and len(scene.inputs) not in choice.item_counts:
                raise ValueError("Unsupported item count")
            validate_presentation(scene, choice.id, size=size, captions=captions)
        except ValueError as exc:
            rejected[choice.id] = str(exc)
        else:
            accepted.append(choice.id)
    if not accepted:
        raise ValueError(f"No readable presentation for {scene.id}: {rejected}")
    return accepted, rejected
