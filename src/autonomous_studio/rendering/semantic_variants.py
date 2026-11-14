"""Approved alternative compositions for existing semantic scene contracts.

These layouts consume the same validated Scene objects. They never rewrite copy,
add reveals, change anchors, resolve new assets or infer additional relationships.
"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw

from autonomous_studio.rendering import semantic_diagrams as semantic
from autonomous_studio.rendering.editorial import face

VARIANTS = {
    ("claim_boundary", "bounded_statement"): ("margin_note", "scope_ribbon"),
    ("concept_contrast", "juxtaposition"): ("editorial_columns", "stacked_bands"),
    ("synthesis", "mosaic"): ("staggered_tiles", "spotlight_stack"),
    ("evidence", "signal_to_inference"): ("evidence_path", "linked_rows"),
}
NAMES = {
    "margin_note": "Statement + margin note",
    "scope_ribbon": "Emphasis + scope ribbon",
    "editorial_columns": "Open editorial columns",
    "stacked_bands": "Stacked comparison bands",
    "staggered_tiles": "Compact staggered tiles",
    "spotlight_stack": "Compact spotlight list",
    "evidence_path": "Open evidence path",
    "linked_rows": "Linked observation rows",
}


@lru_cache(maxsize=2048)
def _validate_glyphs(value, size, bold, scale):
    # Font availability is invariant for identical copy/font/scale across frames.
    semantic.validate_display_glyphs(value, size=size, bold=bold)


def ease(now, at, duration=0.48):
    value = min(1.0, max(0.0, (now - at) / duration))
    return 1 - (1 - value) ** 3


class Canvas:
    def __init__(self, scene, size, *, dark, records):
        self.scale = size[0] / 960
        self.dark = dark
        self.bg = "#0c1929" if dark else "#f7f4ed"
        self.ink = "#f5f5ee" if dark else "#152e3d"
        self.muted = "#b1c2d2" if dark else "#536773"
        self.teal = "#8bd8c4" if dark else "#176659"
        self.gold = "#edc58a" if dark else "#855a2a"
        self.image = Image.new("RGB", size, self.bg)
        self.draw = ImageDraw.Draw(self.image)
        self.records = records if records is not None else []
        self.box((46, 29, 88, 33), self.teal, radius=2)
        self.copy(scene.title, (46, 43, 910, 112), 35, bold=True, minimum=27, role="title")
        self.line([(46, 123), (914, 123)], "#2b4054" if dark else "#d7dfdc", 1)

    def xy(self, values):
        return tuple(round(value * self.scale) for value in values)

    def box(self, rect, fill, *, radius=14, outline=None, width=1):
        self.draw.rounded_rectangle(
            self.xy(rect),
            radius=round(radius * self.scale),
            fill=fill,
            outline=outline,
            width=max(1, round(width * self.scale)),
        )

    def line(self, points, color, width=2):
        self.draw.line(
            [self.xy(point) for point in points],
            fill=color,
            width=max(1, round(width * self.scale)),
            joint="curve",
        )

    def circle(self, x, y, radius, fill, outline=None):
        self.draw.ellipse(
            self.xy((x - radius, y - radius, x + radius, y + radius)),
            fill=fill,
            outline=outline,
            width=max(1, round(self.scale)),
        )

    def copy(
        self,
        value,
        rect,
        size=28,
        *,
        bold=False,
        color=None,
        minimum=19,
        align="left",
        role="copy",
        background=None,
    ):
        """Wrap measured, exact copy; reject instead of truncating or dropping it."""
        if not value:
            return
        _validate_glyphs(value, size, bold, self.scale)
        x0, y0, x1, y1 = self.xy(rect)
        for current in range(size, minimum - 1, -1):
            font = face(round(current * self.scale), display=bold)
            lines = []
            for paragraph in value.splitlines():
                line = ""
                for word in paragraph.split():
                    candidate = (line + " " + word).strip()
                    if line and self.draw.textlength(candidate, font=font) > x1 - x0:
                        lines.append(line)
                        line = word
                    else:
                        line = candidate
                lines.append(line)
            step = round(current * self.scale * 1.14)
            ink_height = font.getbbox("Ag", anchor="lt")[3]
            height = (len(lines) - 1) * step + ink_height
            if height > y1 - y0 or any(
                self.draw.textlength(line, font=font) > x1 - x0 for line in lines
            ):
                continue
            y = y0 + (y1 - y0 - height) / 2
            boxes = []
            for index, line in enumerate(lines):
                width = self.draw.textlength(line, font=font)
                x = x0 + (x1 - x0 - width) / 2 if align == "center" else x0
                position = (x, y + index * step)
                bounds = self.draw.textbbox(position, line, font=font, anchor="lt")
                self.draw.text(position, line, font=font, fill=color or self.ink, anchor="lt")
                boxes.append(tuple(round(v / self.scale, 2) for v in bounds))
            self.records.append(
                {
                    "role": role,
                    "text": value,
                    "font_size": current,
                    "bounds": boxes,
                    "rect": rect,
                    "foreground": color or self.ink,
                    "background": background or self.bg,
                }
            )
            return
        raise ValueError(f"Variant {role} does not fit its safe area: {value}")

    def tag(self, value, rect, color=None):
        self.copy(
            value, rect, 14, bold=True, minimum=14, color=color or self.muted, role="decoration"
        )

    def step_asset(self, step, x, y, size, color):
        if step.graphic_visible:
            semantic._paint_step_asset(self.image, step, x, y, size, color)

    def evidence_asset(self, concept, x, y, size, color):
        if concept:
            semantic._paint_asset(self.image, concept, "box", x, y, size, color)


def _bounded(canvas, scene, now, variant):
    c = canvas
    if variant == "margin_note":
        if now >= scene.claim.at:
            c.tag("SUPPORTED FINDING", (62, 157, 610, 183), c.teal)
            c.box((62, 202, 67, 374), c.teal, radius=2)
            left = 194 if scene.claim.graphic_visible else 88
            c.step_asset(scene.claim, 132, 282, 82, c.teal)
            c.copy(
                scene.claim.label,
                (left, 210, 635, 362),
                43,
                bold=True,
                minimum=29,
                role="claim.label",
            )
        if now >= scene.limit.at:
            p = ease(now, scene.limit.at)
            top = 188 + 14 * (1 - p)
            c.box((684, top + 4, 906, top + 246), "#e3ded2")
            c.box((680, top, 902, top + 242), "#efe6d4", outline="#d9c9a9")
            c.tag("SCOPE NOTE", (701, top + 18, 879, top + 44), c.gold)
            c.copy(
                scene.limit.label,
                (701, top + 59, 878, top + 217),
                29,
                bold=True,
                minimum=22,
                role="limit.label",
                background="#efe6d4",
            )
            c.line([(643, 284), (665, 284), (665, top + 108), (680, top + 108)], "#a37d4c", 2)
    else:
        if now >= scene.claim.at:
            c.tag("SUPPORTED FINDING", (76, 151, 880, 178), c.teal)
            left = 212 if scene.claim.graphic_visible else 77
            c.step_asset(scene.claim, 136, 246, 94, c.teal)
            c.copy(
                scene.claim.label,
                (left, 188, 874, 306),
                46,
                bold=True,
                minimum=29,
                role="claim.label",
            )
            c.line([(left, 320), (left + (873 - left) * ease(now, scene.claim.at), 320)], c.teal, 3)
        if now >= scene.limit.at:
            c.box((74, 350, 887, 454), "#243344", outline="#536275")
            c.box((74, 350, 80, 454), c.gold, radius=2)
            c.tag("SCOPE", (99, 363, 210, 386), c.gold)
            c.copy(
                scene.limit.label,
                (99, 393, 861, 442),
                30,
                bold=True,
                minimum=24,
                role="limit.label",
                background="#243344",
            )


def _contrast(canvas, scene, now, variant):
    c = canvas
    if variant == "editorial_columns":
        c.line([(480, 166), (480, 443)], "#d2dcd9", 1)
        for index, (item, x, color) in enumerate(
            (
                (scene.left, 65, c.teal),
                (scene.right, 530, c.gold),
            )
        ):
            if now < item.at:
                continue
            dy = 12 * (1 - ease(now, item.at))
            c.box((x, 158, x + 38, 162), color, radius=2)
            if item.graphic_visible:
                c.circle(x + 179, 230 + dy, 49, "#e8eeea")
                c.step_asset(item, x + 179, 230 + dy, 82, color)
            top = 296 if item.graphic_visible else 208
            prefix = "left" if index == 0 else "right"
            c.copy(
                item.label,
                (x, top + dy, x + 361, top + 91 + dy),
                34,
                bold=True,
                minimum=25,
                role=prefix + ".label",
            )
            c.copy(
                item.detail,
                (
                    x,
                    399 if item.graphic_visible else 327,
                    x + 361,
                    451 if item.graphic_visible else 394,
                ),
                20,
                minimum=18,
                color=c.muted,
                role=prefix + ".detail",
            )
        if now >= scene.right.at:
            c.circle(480, 302, 24, c.bg)
            c.copy(
                "≠",
                (462, 280, 498, 324),
                29,
                minimum=29,
                color=c.teal,
                align="center",
                role="decoration",
            )
    else:
        for index, (item, color) in enumerate(((scene.left, c.teal), (scene.right, c.gold))):
            if now < item.at:
                continue
            y = 158 + index * 159
            dx = 15 * (1 - ease(now, item.at))
            c.box((64 + dx, y, 897 + dx, y + 128), "#172b3d", outline="#31485b")
            c.box((64 + dx, y + 16, 69 + dx, y + 112), color, radius=2)
            c.step_asset(item, 826 + dx, y + 64, 81, color)
            right = 755 if item.graphic_visible else 869
            prefix = "left" if index == 0 else "right"
            c.copy(
                item.label,
                (91 + dx, y + 15, right + dx, y + 70),
                34,
                bold=True,
                minimum=26,
                role=prefix + ".label",
                background="#172b3d",
            )
            c.copy(
                item.detail,
                (91 + dx, y + 78, right + dx, y + 117),
                20,
                minimum=18,
                color=c.muted,
                role=prefix + ".detail",
                background="#172b3d",
            )
        if now >= scene.right.at:
            c.copy(
                "≠",
                (453, 286, 507, 317),
                26,
                minimum=26,
                color=c.gold,
                align="center",
                role="decoration",
            )


def _mosaic(canvas, scene, now, variant):
    c = canvas
    if variant == "staggered_tiles":
        positions = [(60, 148), (492, 148), (60, 264), (492, 264)]
        if len(scene.inputs) == 3:
            positions[2] = (276, 264)
        for index, (item, (x, y)) in enumerate(zip(scene.inputs, positions, strict=False)):
            if now < item.at:
                continue
            dy = 10 * (1 - ease(now, item.at))
            c.box((x, y + 3 + dy, x + 408, y + 107 + dy), "#e2e4df")
            c.box((x, y + dy, x + 408, y + 104 + dy), "#ffffff", outline="#d3ded9")
            color = ("#176659", "#315d83", "#855a2a", "#5c507d")[index]
            c.box((x + 16, y + 15 + dy, x + 20, y + 89 + dy), color, radius=2)
            c.step_asset(item, x + 76, y + 52 + dy, 76, color)
            left = x + 134 if item.graphic_visible else x + 38
            c.copy(
                item.label,
                (left, y + 17 + dy, x + 382, y + 88 + dy),
                29,
                bold=True,
                minimum=22,
                role=f"inputs.{index}.label",
                background="#ffffff",
            )
        if now >= scene.takeaway_at:
            c.box((96, 384, 864, 432), "#dcebe4", radius=10)
            c.copy(
                scene.takeaway,
                (112, 387, 848, 429),
                25,
                bold=True,
                minimum=19,
                role="takeaway",
                align="center",
                background="#dcebe4",
            )
    else:
        active = max((i for i, item in enumerate(scene.inputs) if now >= item.at), default=-1)
        height = 50 if len(scene.inputs) == 4 else 64
        for index, item in enumerate(scene.inputs):
            if now < item.at:
                continue
            y = 148 + index * (height + 8)
            fill = "#233b4b" if index == active else "#132638"
            c.box((65, y, 896, y + height), fill, outline="#304b5c")
            color = c.teal if index == active else c.muted
            c.copy(
                f"{index + 1:02d}",
                (81, y + 8, 117, y + height - 8),
                20,
                minimum=20,
                color=color,
                role="decoration",
                background=fill,
            )
            c.step_asset(item, 159, y + height / 2, min(54, height - 6), c.teal)
            left = 206 if item.graphic_visible else 139
            c.copy(
                item.label,
                (left, y + 8, 869, y + height - 8),
                30,
                bold=True,
                minimum=24,
                color=c.ink if index == active else c.muted,
                role=f"inputs.{index}.label",
                background=fill,
            )
        if now >= scene.takeaway_at:
            c.line([(65, 383), (65 + 831 * ease(now, scene.takeaway_at), 383)], c.gold, 2)
            c.copy(
                scene.takeaway,
                (77, 390, 884, 430),
                27,
                bold=True,
                minimum=19,
                color=c.gold,
                role="takeaway",
            )


def _evidence(canvas, scene, now, variant):
    c = canvas
    if variant == "evidence_path":
        if now >= scene.reveal_at:
            c.tag("OBSERVATION", (67, 151, 445, 177), c.teal)
            if scene.observed_asset_concept:
                c.circle(252, 237, 80, "#e5eee8")
                c.evidence_asset(scene.observed_asset_concept, 252, 237, 132, c.teal)
            top = 333 if scene.observed_asset_concept else 199
            c.copy(scene.observed, (67, top, 451, 432), 34, bold=True, minimum=24, role="observed")
        if now >= scene.inference_at:
            p = ease(now, scene.inference_at)
            end = (469 + 58 * p, 246 + 26 * p)
            c.line([(460, 244), end], "#a8824d", 3)
            if p > 0.9:
                c.line([(end[0] - 9, end[1] - 10), end, (end[0] - 13, end[1] + 2)], "#a8824d", 3)
            c.tag("SUPPORTED INFERENCE", (549, 151, 900, 177), c.gold)
            if scene.inference_asset_concept:
                c.circle(727, 250, 67, "#eee4d1")
                c.evidence_asset(scene.inference_asset_concept, 727, 250, 110, c.gold)
            top = 325 if scene.inference_asset_concept else 219
            c.copy(
                scene.inference, (549, top, 900, 432), 32, bold=True, minimum=23, role="inference"
            )
    else:
        for index, (value, concept, at, label, color) in enumerate(
            (
                (
                    scene.observed,
                    scene.observed_asset_concept,
                    scene.reveal_at,
                    "OBSERVATION",
                    c.teal,
                ),
                (
                    scene.inference,
                    scene.inference_asset_concept,
                    scene.inference_at,
                    "WHAT IT SUPPORTS",
                    c.gold,
                ),
            )
        ):
            if now < at:
                continue
            y = 156 + index * 160
            fill = "#162c3d" if index == 0 else "#2b3038"
            c.box((89, y, 902, y + 134), fill, outline="#385064" if index == 0 else "#726044")
            c.box((89, y + 15, 94, y + 119), color, radius=2)
            if concept:
                c.evidence_asset(concept, 159, y + 69, 101, color)
            left = 237 if concept else 116
            c.tag(label, (left, y + 11, 877, y + 36), color)
            c.copy(
                value,
                (left, y + 46, 875, y + 121),
                34,
                bold=True,
                minimum=25,
                role="observed" if index == 0 else "inference",
                background=fill,
            )
        if now >= scene.inference_at:
            p = ease(now, scene.inference_at)
            c.line([(67, 218), (67, 218 + 157 * p)], c.gold, 2)
            c.line([(67, 375), (87, 375)], c.gold, 2)


def render_variant(scene, now, variant, *, size=(960, 540), records=None):
    """Render a variant with the approved scene's exact data and cue times."""
    key = (scene.family, scene.treatment)
    if variant not in VARIANTS.get(key, ()):
        raise ValueError("Variant does not implement this treatment contract")
    if size[0] < 960 or size[0] * 540 != size[1] * 960:
        raise ValueError("Variant output requires at least 960x540 and exact 16:9")
    dark = variant in {"scope_ribbon", "stacked_bands", "spotlight_stack", "linked_rows"}
    scale = semantic._RENDER_SCALE.set(size[0] / 960)
    presentation = semantic._PRESENTATION.set("production")
    time_token = semantic._NOW.set(now)
    try:
        canvas = Canvas(scene, size, dark=dark, records=records)
        if scene.opening_label and scene.opening_at <= now < semantic._family_cues(scene)[0][1]:
            canvas.copy(
                scene.opening_label,
                (48, 127, 860, 149),
                17,
                minimum=15,
                color=canvas.muted,
                role="opening_label",
            )
        renderers = {
            "claim_boundary": _bounded,
            "concept_contrast": _contrast,
            "synthesis": _mosaic,
            "evidence": _evidence,
        }
        renderers[scene.family](canvas, scene, now, variant)
        return canvas.image
    finally:
        semantic._NOW.reset(time_token)
        semantic._PRESENTATION.reset(presentation)
        semantic._RENDER_SCALE.reset(scale)
