"""Review-only, topic-independent portrait flow and cutaway renderers.

Neither renderer accepts project IDs or contains subject-specific drawing code.
Illustrations and normalized attachment points are supplied assets, not inferred.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from PIL import Image, ImageDraw, ImageOps
from autonomous_studio.rendering.editorial import face

WHITE = "#f2f7f2"
TEAL = "#8be5cd"
GOLD = "#ffd795"


@dataclass
class FlowStage:
    label: str
    detail: str
    graphic: Image.Image
    at: float
    anchor: str


@dataclass
class Part:
    label: str
    detail: str
    point: tuple[float, float]
    at: float
    anchor: str


def lines_for(draw, value, w, size, bold=False):
    font = face(size, bold)
    lines, line = [], ""
    for word in value.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) > w:
            if not line:
                raise ValueError(f"Word exceeds slot: {word}")
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def copy(draw, value, box, size, color=WHITE, bold=False):
    """Wrap into an explicit slot and fail rather than silently clip words."""
    x, y, w, h = box
    font = face(size, bold)
    lines = lines_for(draw, value, w, size, bold)
    step = size + 6
    if len(lines) * step > h:
        raise ValueError(f"Text exceeds slot: {value}")
    for i, line in enumerate(lines):
        draw.text((x, y+i*step), line, font=font, fill=color)


def canvas(background, heading, family):
    im = ImageOps.fit(background.convert("RGB"), (540, 960)).convert("RGBA")
    tint = Image.new("RGBA", im.size, (7, 22, 27, 50))
    im = Image.alpha_composite(im, tint).convert("RGB")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((22, 23, 518, 191), radius=23, fill="#102a30")
    copy(d, family.upper(), (40, 39, 460, 25), 16, TEAL)
    copy(d, heading, (40, 78, 460, 104), 36, bold=True)
    # Always leave an actual, identical caption-safe area in both designs.
    d.rounded_rectangle((23, 858, 517, 939), radius=16, fill="#102a30")
    copy(d, "Caption-safe area (review sketch)", (40, 883, 460, 30), 18, "#bdcdce")
    return im


def flow(background, heading, stages, t):
    assert 2 <= len(stages) <= 4
    assert [s.at for s in stages] == sorted(s.at for s in stages)
    im = canvas(background, heading, "process flow / causal spine")
    d = ImageDraw.Draw(im)
    gap = 28
    height = (540-gap*(len(stages)-1))/len(stages)
    active = max((i for i, s in enumerate(stages) if s.at <= t), default=-1)
    for i, stage in enumerate(stages):
        y = int(267+i*(height+gap))
        live = t >= stage.at
        d.rounded_rectangle((29, y, 511, int(y+height)), radius=22,
                            fill="#102a30", outline=TEAL if i == active else "#51696a", width=2)
        icon = stage.graphic.copy().convert("RGBA")
        icon.thumbnail((70, 70))
        if not live:
            icon.putalpha(icon.getchannel("A").point(lambda a: int(a*.35)))
        im.paste(icon, (54+(70-icon.width)//2, int(y+(height-icon.height)/2)), icon)
        label_h = len(lines_for(d, stage.label, 333, 26, True))*32
        detail_h = len(lines_for(d, stage.detail, 333, 18))*24
        if label_h+detail_h+8 > height-20:
            raise ValueError("Stage copy exceeds the card's usable height")
        group_y = y+(height-label_h-detail_h-8)/2
        copy(d, stage.label, (151, group_y, 333, label_h), 26,
             WHITE if live else "#98aaa9", True)
        copy(d, stage.detail, (151, group_y+label_h+8, 333, detail_h), 18,
             "#d3dfda" if live else "#98aaa9")
        if i < len(stages)-1:
            ay = int(y+height)
            d.line((92, ay+2, 92, ay+gap-6), fill="#708f8b", width=3)
            d.polygon([(92, ay+gap-3), (86, ay+gap-11), (98, ay+gap-11)], fill=TEAL)
            if live and active == i:
                cy = ay+4+int((math.sin(t*3)+1)/2*(gap-14))
                d.ellipse((88, cy-4, 96, cy+4), fill=GOLD)
    return im


def cutaway(background, heading, exterior, section, parts, t):
    assert 2 <= len(parts) <= 3
    assert all(0 <= v <= 1 for p in parts for v in p.point)
    im = canvas(background, heading, "spatial cutaway / labelled section")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((22, 235, 518, 823), radius=26, fill="#102a30")
    # One invariant viewport for all subjects; never draw their anatomy here.
    x, y, w, h = 40, 270, 460, 340
    whole = ImageOps.contain(exterior.convert("RGBA"), (w, h))
    inside = ImageOps.contain(section.convert("RGBA"), (w, h))
    assert whole.size == inside.size, "Asset pair must use matching registration"
    iw, ih = whole.size
    ox, oy = x+(w-iw)//2, y+(h-ih)//2
    im.paste(whole, (ox, oy), whole)
    progress = min(1, max(0, t/.9))
    amount = int(iw*progress)
    if amount:
        d.rectangle((ox, oy, ox+amount, oy+ih), fill="#102a30")
        crop = inside.crop((0, 0, amount, ih))
        im.paste(crop, (ox, oy), crop)
    if 0 < progress < 1:
        d.line((ox+amount, oy, ox+amount, oy+ih), fill=TEAL, width=2)
    # Arrange callouts by spatial position, while keeping each independent cue time.
    ordered = sorted(parts, key=lambda p: p.point[0])
    cardw = (460-12*(len(parts)-1))/len(parts)
    for i, part in enumerate(ordered):
        if t < part.at:
            continue
        px, py = ox+part.point[0]*iw, oy+part.point[1]*ih
        cx, cy = 40+i*(cardw+12), 668
        color = TEAL if i % 2 == 0 else GOLD
        d.line((px, py, px, 633, cx+cardw/2, cy), fill=color, width=2)
        d.ellipse((px-5, py-5, px+5, py+5), fill=color)
        d.rounded_rectangle((cx, cy, cx+cardw, 797), radius=14,
                            fill="#193a40", outline=color, width=2)
        label_h = len(lines_for(d, part.label, cardw-24, 24, True))*30
        detail_h = len(lines_for(d, part.detail, cardw-24, 17))*23
        if label_h+detail_h+8 > 109:
            raise ValueError("Part copy exceeds the callout's usable height")
        group_y = cy+(129-label_h-detail_h-8)/2
        copy(d, part.label, (cx+12, group_y, cardw-24, label_h), 24, color, True)
        copy(d, part.detail, (cx+12, group_y+label_h+8, cardw-24, detail_h), 17)
    copy(d, "Schematic / not to scale", (40, 828, 460, 25), 15, WHITE)
    return im
