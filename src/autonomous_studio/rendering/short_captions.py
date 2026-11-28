"""Single-line Shorts captions with optional measured word highlighting."""

import logging
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

from autonomous_studio.audio.alignment import tokens
from autonomous_studio.providers.http import RemoteError
from autonomous_studio.rendering.contrast import contrast_ratio

FONT_SIZE = 30
LEFT, RIGHT = 32, 438
# 540x960 design coordinates. Leave the bottom quarter clear for Shorts UI.
TOP, BASELINE, BOTTOM = 650, 687, 704
PADDING = 14
PLATE = (14, 17, 19, 234)
TEXT_COLOR = "#f5f5f1"
ACTIVE_COLOR = "#ffdb70"
PAUSE_SECONDS = 0.32
RIGHT_BINDING = frozenset({
    "a", "an", "the", "to", "of", "in", "on", "at", "with", "from", "for", "into", "and",
})
LOG = logging.getLogger(__name__)
_PLATE_ON_WHITE = tuple(round(channel * PLATE[3] / 255 + 255 - PLATE[3]) for channel in PLATE[:3])
_CONTRAST = round(min(
    contrast_ratio(ImageColor.getrgb(color), _PLATE_ON_WHITE)
    for color in (TEXT_COLOR, ACTIVE_COLOR)
), 2)


@lru_cache(maxsize=32)
def caption_font(size=FONT_SIZE):
    try:
        return ImageFont.truetype("segoeuib.ttf", size)
    except OSError:
        fallback = Path(__file__).resolve().parents[1] / "assets/fonts/BarlowCondensed-Bold.ttf"
        return ImageFont.truetype(str(fallback), size)


def _alignment_tokens(word):
    value = "".join(
        char for char in unicodedata.normalize("NFD", word) if not unicodedata.combining(char)
    )
    parts = tokens(value)
    if parts[-1:] == ["s"] and value.casefold().endswith(("'s", "’s")):
        return parts[:-1]
    return parts


def _word_matches(script, observed, duration):
    expected, owners = [], []
    for index, word in enumerate(script):
        parts = _alignment_tokens(word)
        expected.extend(parts)
        owners.extend([index] * len(parts))
    actual = [(token, item) for item in observed for token in _alignment_tokens(item["word"])]
    matcher = SequenceMatcher(None, expected, [token for token, _ in actual], autojunk=False)
    if matcher.ratio() < 0.8:
        return {}
    mapped = defaultdict(list)
    for left, right, count in matcher.get_matching_blocks():
        for offset in range(count):
            mapped[owners[left + offset]].append(actual[right + offset][1])
    matches = {}
    for index, items in mapped.items():
        start = float(items[0]["start"])
        end = min(duration, float(items[-1]["end"]))
        whole_word = len(items) == len(_alignment_tokens(script[index]))
        if whole_word and 0 <= start <= end and start < duration:
            matches[index] = (start, end)
    return matches


def _word_boundaries(script, matches, duration):
    starts = Counter(pair[0] for pair in matches.values())
    anchors = {index: pair[0] for index, pair in matches.items() if starts[pair[0]] == 1}
    anchors.setdefault(0, 0.0)
    anchors[len(script)] = duration
    boundaries = [0.0] * (len(script) + 1)
    edges = sorted(anchors)
    for left, right in zip(edges, edges[1:]):
        weights = [max(1, len(word)) for word in script[left:right]]
        seconds_per_unit = (anchors[right] - anchors[left]) / sum(weights)
        boundaries[left] = anchors[left]
        for index, weight in enumerate(weights, left + 1):
            boundaries[index] = boundaries[index - 1] + seconds_per_unit * weight
    boundaries[-1] = duration
    return boundaries


def _line_layout(words, font):
    """Measure the individually positioned words, including any glyph overhang."""
    x = 0.0
    positions, boxes = [], []
    for word in words:
        positions.append(x)
        boxes.append(font.getbbox(word, anchor="ls"))
        x += font.getlength(word + " ")
    left = min(position + box[0] for position, box in zip(positions, boxes, strict=True))
    right = max(position + box[2] for position, box in zip(positions, boxes, strict=True))
    top = min(box[1] for box in boxes)
    bottom = max(box[3] for box in boxes)
    return positions, (left, top, right, bottom)


@dataclass(frozen=True)
class CaptionCard:
    start: float
    end: float
    words: tuple[str, ...]
    font_size: int
    word_positions: tuple[float, ...]
    plate: tuple[int, int, int, int]
    word_times: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class CaptionLayout:
    max_words: int
    font_size: int
    left: int
    right: int
    top: int
    baseline: int
    bottom: int
    padding: int
    break_on_dash: bool = False


SHORTS_CAPTION_LAYOUT = CaptionLayout(4, FONT_SIZE, LEFT, RIGHT, TOP, BASELINE, BOTTOM, PADDING)


def caption_cards(text, duration, observed=(), *, offset=0.0, layout=SHORTS_CAPTION_LAYOUT):
    if layout.break_on_dash:
        text = text.replace("—", "— ")
    script = text.split()
    if not script or duration <= 0:
        return ()
    matches = _word_matches(script, observed, duration)
    starts = _word_boundaries(script, matches, duration)
    available = layout.right - layout.left - 2 * layout.padding
    standard = caption_font(layout.font_size)
    cards = []
    first = 0
    while first < len(script):
        stop = first
        while stop < min(len(script), first + layout.max_words):
            if stop > first:
                _, (left, _, right, _) = _line_layout(script[first:stop + 1], standard)
                pause = (stop in matches and stop - 1 in matches
                         and matches[stop][0] - matches[stop - 1][1] >= PAUSE_SECONDS)
                if right - left > available or pause:
                    break
            stop += 1
            word = script[stop - 1]
            if (layout.break_on_dash and word.endswith("—")) or word.endswith(
                (".", "?", "!", ";", ":")
            ) or (
                stop - first >= 2 and word.endswith(",")
            ):
                break
        while (
            stop - first > 1
            and stop < len(script)
            and script[stop - 1].casefold() in RIGHT_BINDING
        ):
            stop -= 1
        words = tuple(script[first:stop])
        size = layout.font_size
        positions, (left, top, right, bottom) = _line_layout(words, standard)
        while (
            right - left > available
            or layout.baseline + top < layout.top
            or layout.baseline + bottom > layout.bottom
        ):
            if len(words) > 1:
                stop -= 1
                words = words[:-1]
            elif size > 1:
                size -= 1
            else:
                raise ValueError("Caption cannot fit the safe area")
            positions, (left, top, right, bottom) = _line_layout(words, caption_font(size))
        x = (layout.left + layout.right - right - left) / 2
        end = starts[stop]
        if stop - 1 in matches and end - matches[stop - 1][1] >= PAUSE_SECONDS:
            end = min(end, max(starts[first], matches[stop - 1][1]) + 0.12)
        times = [matches.get(index) for index in range(first, stop)]
        # A complete group with distinct, physically usable word intervals is required.
        if all(pair is not None for pair in times):
            measured = tuple(
                (offset + pair[0], offset + min(pair[1], next_time[0]))
                for pair, next_time in zip(times, [*times[1:], (end, end)], strict=True)
            )
            if any(stop - start < 0.035 for start, stop in measured):
                measured = ()
        else:
            measured = ()
        cards.append(CaptionCard(
            offset + starts[first], offset + end, words, size,
            tuple(x + position for position in positions),
            (
                round(x + left - layout.padding), layout.top,
                round(x + right + layout.padding), layout.bottom,
            ),
            measured,
        ))
        first = stop
    return tuple(cards)


def _caption_segments(shot, assets):
    if shot.kind == "source_card":
        return
    for index, segment in enumerate(sorted(shot.voice_segments, key=lambda item: item.offset)):
        asset = assets.get((shot.id, index))
        duration = asset.duration if asset else segment.estimated_duration
        duration = min(duration, shot.duration - segment.offset)
        if duration > 0 and segment.spoken_text.strip():
            yield index, segment, asset, duration


def estimated_caption_cards(project, shot):
    if not project.spec.closed_captions:
        return ()
    assets = {(v.shot_id, v.segment_index): v.asset for v in project.prepared_voices}
    return tuple(
        card
        for _, segment, _, duration in _caption_segments(shot, assets)
        for card in caption_cards(segment.spoken_text, duration, offset=segment.offset)
    )


def caption_progresses(shot, cards):
    return {(card.start + card.end) / (2 * shot.duration) for card in cards}


async def prepare_short_captions(project, repo, transcribe=None):
    """Read existing narration clips. Fail open to readable, unhighlighted text."""
    if not project.spec.closed_captions:
        return {}, 0
    assets = {(v.shot_id, v.segment_index): v.asset for v in project.prepared_voices}
    transcripts, schedule = {}, {}
    for shot in project.spec.shots:
        cards = []
        for index, segment, asset, duration in _caption_segments(shot, assets):
            observed = ()
            if transcribe is not None and asset is not None:
                key = asset.artifact.sha256
                if key not in transcripts:
                    audio = repo.verify(project, asset.artifact)
                    try:
                        transcripts[key] = await transcribe(audio)
                    except (RemoteError, ValueError, OSError) as exc:
                        LOG.warning("Shorts caption timing unavailable for %s/%s/%s (%s)",
                                    project.id, shot.id, index, type(exc).__name__)
                        transcripts[key] = ()
                observed = transcripts[key]
            cards.extend(
                caption_cards(segment.spoken_text, duration, observed, offset=segment.offset)
            )
        schedule[shot.id] = tuple(cards)
    return schedule, sum(not words for words in transcripts.values())


def draw_caption(layer, cards, elapsed, records=None):
    card = next((item for item in cards if item.start <= elapsed < item.end), None)
    if card is None:
        return
    # Keep glyphs in the same place on every frame, changing only the active word's fill.
    left, top, right, bottom = card.plate
    overlay = Image.new("RGBA", (right - left + 1, bottom - top + 1))
    draw = ImageDraw.Draw(overlay)
    draw.rounded_rectangle((0, 0, right - left, bottom - top), radius=9, fill=PLATE)
    active = next(
        (i for i, (start, end) in enumerate(card.word_times) if start <= elapsed < end), None
    )
    font = caption_font(card.font_size)
    for i, (word, x) in enumerate(zip(card.words, card.word_positions, strict=True)):
        draw.text((x - left, BASELINE - top), word, anchor="ls", font=font,
                  fill=ACTIVE_COLOR if i == active else TEXT_COLOR)
    layer.alpha_composite(overlay, (left, top))
    if records is not None:
        records.append({
            "text": " ".join(card.words), "rect": card.plate, "font_size": card.font_size,
            "contrast_estimate": _CONTRAST,
        })
