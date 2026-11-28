"""Build both the plain transcript sidecar and the styled landscape caption track."""

from pathlib import Path

from PIL import ImageColor

from autonomous_studio.rendering.short_captions import (
    ACTIVE_COLOR,
    PLATE,
    TEXT_COLOR,
    CaptionLayout,
    caption_cards,
    caption_font,
)

CAPTION_STYLE_VERSION = "landscape-bold-word-highlight-1"
LAYOUT = CaptionLayout(8, 48, 192, 1728, 970, 1021, 1046, 24, break_on_dash=True)
_FONTS = Path(__file__).resolve().parents[1] / "assets/fonts"


def block_caption_cards(text, timings, start, end):
    return caption_cards(text, end - start, timings, offset=start, layout=LAYOUT)


def landscape_caption_style():
    return {"version": CAPTION_STYLE_VERSION, "font": caption_font(LAYOUT.font_size).getname()[0]}


def caption_text(card):
    return " ".join(card.words).replace("— ", "—")


def _time(seconds, scale, decimal):
    elapsed = round(seconds * scale)
    hours, elapsed = divmod(elapsed, 3600 * scale)
    minutes, elapsed = divmod(elapsed, 60 * scale)
    seconds, fraction = divmod(elapsed, scale)
    return f"{hours:02}:{minutes:02}:{seconds:02}{decimal}{fraction:0{len(str(scale)) - 1}}"


def write_srt(cards, path):
    path.write_text(
        "\n\n".join(
            f"{index}\n{_time(card.start, 1000, ',')} --> {_time(card.end, 1000, ',')}\n"
            f"{caption_text(card)}"
            for index, card in enumerate(cards, 1)
        ) + "\n",
        encoding="utf-8",
    )


def _ass_color(color):
    r, g, b = ImageColor.getrgb(color)
    return f"&H{b:02X}{g:02X}{r:02X}&"


def _ass_text(value):
    # Guard literal backslashes from ASS line-break/spacing commands.
    return value.replace("\\", "\\\u2060").replace("{", r"\{").replace("}", r"\}")


def _ass_line(card, active):
    words = []
    for index, word in enumerate(card.words):
        copy = _ass_text(word)
        if index == active:
            copy = r"{\1c" + _ass_color(ACTIVE_COLOR) + "}" + copy + r"{\1c}"
        words.append(copy)
    line = " ".join(words).replace("— ", "—")
    center = (LAYOUT.top + LAYOUT.bottom) // 2
    # Match libass's line-height sizing to the font size used for Pillow fit checks.
    line_height = sum(caption_font(card.font_size).getmetrics())
    return rf"{{\an5\pos(960,{center})\q2\fs{line_height}}}{line}"


def _ass_plate(card):
    left, top, right, bottom = card.plate
    width, height = right - left, bottom - top
    radius = 12
    rgb = "#" + "".join(f"{channel:02x}" for channel in PLATE[:3])
    style = rf"{{\an7\pos({left},{top})\1c{_ass_color(rgb)}\1a&H{255 - PLATE[3]:02X}&\p1}}"
    # A vector plate shared by every active-word state in the caption group.
    return style + (
        f"m {radius} 0 l {width - radius} 0 "
        f"b {width - 5} 0 {width} 5 {width} {radius} l {width} {height - radius} "
        f"b {width} {height - 5} {width - 5} {height} {width - radius} {height} "
        f"l {radius} {height} b 5 {height} 0 {height - 5} 0 {height - radius} "
        f"l 0 {radius} b 0 5 5 0 {radius} 0"
    )


def _ass_states(card):
    cursor = card.start
    for index, (start, end) in enumerate(card.word_times):
        if start > cursor:
            yield cursor, start, None
        yield start, end, index
        cursor = end
    if card.end > cursor:
        yield cursor, card.end, None


def write_ass(cards, path):
    font = landscape_caption_style()["font"]
    primary = "&H00" + _ass_color(TEXT_COLOR)[2:-1]
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Caption,{font},{LAYOUT.font_size},{primary},{primary},&H00000000,&H00000000,"
        "-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1\n\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    with path.open("w", encoding="utf-8") as stream:
        stream.write(header)
        for card in cards:
            events = [(0, card.start, card.end, _ass_plate(card))]
            events.extend(
                (1, start, end, _ass_line(card, active))
                for start, end, active in _ass_states(card)
            )
            for layer, start, end, text in events:
                start_time, end_time = _time(start, 100, "."), _time(end, 100, ".")
                if start_time != end_time:
                    stream.write(
                        f"Dialogue: {layer},{start_time},{end_time},Caption,,0,0,0,,{text}\n"
                    )


def caption_filter(path):
    def escaped(file):
        return file.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")

    return f"subtitles=filename='{escaped(path)}':fontsdir='{escaped(_FONTS)}'"
