"""Measured, caption-safe layouts for causal mechanism and guided cutaway cards.

Sizes are computed from every sibling before animation starts. Approved copy is
wrapped before bounded font reduction; no narration or copy is rewritten.
"""
from functools import lru_cache
from PIL import Image
from autonomous_studio.rendering import semantic_diagrams as s

def fit(value, width, size, floor, bold=True):
    draw = s._Draw(Image.new("RGB", (1, 1)))
    chosen, lines = s._wrapped_card_lines(draw, value, width, size=size,
                                         minimum=floor, max_lines=2, bold=bold)
    assert " ".join(lines) == " ".join(value.split()), "Approved words must be preserved"
    return dict(size=chosen, lines=lines, height=len(lines)*(chosen+4), bold=bold)


@lru_cache(maxsize=128)
def causal_layout(values, scale):
    # Same width/type size for all peers; wider cards before smaller lettering.
    for size in range(24, 19, -1):
        for width in (182, 206, 226, 246):
            try:
                labels = [fit(v[0], width-24, size, size) for v in values]
            except ValueError:
                continue
            break
        else:
            continue
        break
    else:
        raise ValueError("Causal label cannot fit two lines above the 20px floor")
    for detail_size in range(18, 15, -1):
        try:
            details = [fit(v[1], 282, detail_size, detail_size, False) for v in values]
        except ValueError:
            continue
        break
    else:
        raise ValueError("Causal supporting copy cannot fit its two-line column")
    label_height = max(v["height"] for v in labels)
    height = max(178, 118+label_height+18)
    detail_height = max(v["height"] for v in details)
    detail_top = 186+height+12
    if detail_top+detail_height > 440:
        raise ValueError("Causal copy exceeds the reserved caption boundary")
    return dict(width=width, height=height, label_height=height-130,
                label_top=304, detail_top=detail_top, detail_height=detail_height,
                labels=labels, details=details)


@lru_cache(maxsize=128)
def guided_layout(values, scale):
    available = 284
    n = len(values)
    if not 1 <= n <= 3:
        raise ValueError("Guided callouts require one to three parts")
    # Prefer the current fonts, then widen, then use explicit readable floors.
    for shrink in range(4):
        ls, ds = max(20, 23-shrink), max(14, 16-shrink)
        for width in (300, 320, 340, 350):
            copies, heights = [], []
            try:
                for label, detail, graphic in values:
                    inset = 53 if graphic else 12
                    label_copy = fit(label, width-inset-12, ls, ls)
                    detail_copy = fit(detail, width-inset-12, ds, ds, False)
                    content = label_copy["height"]+(6+detail_copy["height"] if detail else 0)
                    heights.append(max(70, content+24))
                    copies.append((label_copy, detail_copy, content, inset))
            except ValueError:
                continue
            height = max(heights)
            gap = 14
            total = n*height+(n-1)*gap
            if total <= available:
                top = 148+(available-total)/2
                return dict(left=910-width, width=width, height=height, gap=gap,
                            top=top, copies=copies)
    raise ValueError("Guided callouts cannot fit two lines above their font floors")


def block(d, item, x, y, width, color, owner, records, align="left"):
    font, lines = item["size"], item["lines"]
    for i, line in enumerate(lines):
        before = len(records)
        draw_x = x
        if align == "center":
            bounds = d.raw.textbbox((0,0), line, font=s._font(font,item["bold"]))
            draw_x += (width-(bounds[2]-bounds[0])/s._RENDER_SCALE.get())/2
        s._text(d, (draw_x, y+i*(font+4)), line, font, color, item["bold"], "lt")
        rec = records[before]
        rec["owner"] = list(owner)
        rec["source_lines"] = list(lines)
        rec["font_size"] = font
        for bounds in rec["bounds"]:
            if (bounds[0] < owner[0]-.5 or bounds[1] < owner[1]-.5
                    or bounds[2] > owner[2]+.5 or bounds[3] > owner[3]+.5):
                raise ValueError(f"Text escapes its own box: {line}")


def causal(scene, now, records):
    im, d, fg, sub = s._base(scene, True)
    layout = causal_layout(tuple((v.label, v.detail) for v in scene.stages), s._RENDER_SCALE.get())
    xs = (174, 480, 786)
    w, h = layout["width"], layout["height"]
    # The same renderer-owned legend now uses the unused space above the row.
    s._text(d, (480, 147), "CAUSE / MEDIATOR / EFFECT", 18, sub, True, "mm")
    for i, (x, stage) in enumerate(zip(xs, scene.stages)):
        active = now >= stage.at
        if i:
            lo, hi = xs[i-1]+w/2+4, x-w/2-4
            d.line([(lo, 283), (hi, 283)], fill=s.CYAN if active else "#365266", width=5)
            if active:
                px = lo+s._progress(now, stage.at, .8)*(hi-lo)
                d.ellipse((px-6, 277, px+6, 289), fill=s.GOLD)
        rect = (x-w/2, 186, x+w/2, 186+h)
        s._box(d, rect, "#24465a" if active else "#1b3343", s.CYAN if active else "#4a6879")
        s._paint_step_asset(im, stage, x, 253, 78, s.GOLD if active else "#6f8995")
        if active:
            label = layout["labels"][i]
            label_y = layout["label_top"]+(layout["label_height"]-label["height"])/2
            block(d, label, x-w/2+12, label_y, w-24, fg,
                  (rect[0]+12, 304, rect[2]-12, rect[3]-12), records, "center")
            detail = layout["details"][i]
            detail_y = layout["detail_top"]+(layout["detail_height"]-detail["height"])/2
            block(d, detail, x-141, detail_y, 282, sub,
                  (x-141, layout["detail_top"], x+141, layout["detail_top"]+layout["detail_height"]), records, "center")
    return im, layout


def guided(scene, now, records):
    im, d, fg, sub = s._base(scene, True)
    s._box(d, (70, 140, 930, 437), "#15364b")
    subject = s._paint_asset(im, scene.base_asset_concept, scene.symbol, 310, 287, 280, s.BLUE)
    values = tuple((v.label, v.detail, bool(v.graphic_visible and v.asset_concept)) for v in scene.parts)
    layout = guided_layout(values, s._RENDER_SCALE.get())
    for i, part in enumerate(scene.parts):
        if now < part.at:
            continue
        x, y = layout["left"], layout["top"]+i*(layout["height"]+layout["gap"])
        w, h = layout["width"], layout["height"]
        color = s.ORANGE if i % 2 else s.CYAN
        ax, ay = subject[0]+part.x*subject[2], subject[1]+part.y*subject[3]
        d.line([(ax, ay), (x, y+h/2)], fill=color, width=3)
        d.ellipse((ax-6, ay-6, ax+6, ay+6), fill=color)
        s._box(d, (x, y, x+w, y+h), s.PAPER)
        label, detail, content_height, inset = layout["copies"][i]
        if values[i][2]:
            s._paint_asset(im, part.asset_concept, part.symbol, x+30, y+h/2, 34, s.BLUE)
        top = y+(h-content_height)/2
        owner = (x+inset, y+10, x+w-12, y+h-10)
        block(d, label, x+inset, top, w-inset-12, s.INK, owner, records)
        if part.detail:
            block(d, detail, x+inset, top+label["height"]+6, w-inset-12, "#47636c", owner, records)
    return im, {k:v for k,v in layout.items() if k != "copies"}


def render_cards(scene, now):
    records = s._TEXT_BOUNDS.get()
    token = None
    if records is None:
        records = []
        token = s._TEXT_BOUNDS.set(records)
    try:
        renderer = causal if scene.family == "causal" else guided
        return renderer(scene, now, records)[0]
    finally:
        if token is not None:
            s._TEXT_BOUNDS.reset(token)
