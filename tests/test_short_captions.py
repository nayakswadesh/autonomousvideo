import asyncio
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops, ImageColor

from autonomous_studio.providers.http import RemoteError
from autonomous_studio.rendering.short_captions import (
    ACTIVE_COLOR,
    FONT_SIZE,
    LEFT,
    RIGHT,
    SHORTS_CAPTION_LAYOUT,
    caption_cards,
    caption_font,
    draw_caption,
    prepare_short_captions,
)


def test_short_caption_band_clears_youtube_controls():
    cards = caption_cards("These words stay visible.", 2)
    assert cards
    for card in cards:
        assert card.plate[1] >= 960 * 0.67
        assert card.plate[3] <= 960 * 0.74
    assert SHORTS_CAPTION_LAYOUT.bottom * 2 == 1408


def test_cards_keep_approved_text_and_fit_long_words():
    text = "A plant called Kalanchoë daigremontiana. " + "Extraordinarily" * 8
    cards = caption_cards(text, 6)
    assert [word for card in cards for word in card.words] == text.split()
    assert all(1 <= len(card.words) <= 4 and card.start < card.end for card in cards)
    assert all(LEFT <= card.plate[0] < card.plate[2] <= RIGHT for card in cards)
    assert all(card.font_size == FONT_SIZE for card in cards[:-1])
    assert cards[-1].font_size < FONT_SIZE
    assert all(not card.word_times for card in cards)
    assert "Bold" in caption_font().getname()[1]


def test_highlight_changes_only_the_active_word_pixels():
    words = [
        {"word": "Bees", "start": 0, "end": 0.4},
        {"word": "visit", "start": 0.4, "end": 0.7},
        {"word": "flowers", "start": 0.7, "end": 1.2},
    ]
    cards = caption_cards("Bees visit flowers.", 1.4, words, offset=0.2)
    card, = cards
    assert card.word_times[0] == pytest.approx((0.2, 0.6))
    first = Image.new("RGBA", (540, 960), "white")
    second = first.copy()
    records = []
    draw_caption(first, cards, 0.3, records)
    draw_caption(second, cards, 0.75)
    bounds = ImageChops.difference(first.convert("RGB"), second.convert("RGB")).getbbox()
    assert bounds[2] <= card.word_positions[2]
    assert records[0]["text"] == "Bees visit flowers."
    assert records[0]["contrast_estimate"] >= 4.5
    assert first.getpixel((card.plate[0] + 8, card.plate[1] + 8)) == second.getpixel(
        (card.plate[0] + 8, card.plate[1] + 8)
    )
    assert any(color == ImageColor.getrgb(ACTIVE_COLOR)
               for _, color in first.convert("RGB").getcolors(540 * 960))


def test_ambiguous_word_spans_keep_the_text_without_highlighting():
    words = [
        {"word": "Bees", "start": 0.1, "end": 0.1},
        {"word": "visit", "start": 0.1, "end": 0.4},
        {"word": "flowers", "start": 0.4, "end": 1.0},
    ]
    card, = caption_cards("Bees visit flowers.", 1, words)
    assert card.words == ("Bees", "visit", "flowers.")
    assert not card.word_times


def test_preparation_uses_verified_narration_once_and_skips_captions_off(tmp_path):
    clip = tmp_path / "narration.wav"
    calls = []
    artifact = SimpleNamespace(sha256="audio-digest")
    asset = SimpleNamespace(duration=1.4, artifact=artifact)
    segment = SimpleNamespace(offset=0.2, spoken_text="Bees visit flowers.", estimated_duration=2.0)
    shots = [
        SimpleNamespace(id=f"s{i}", kind="hero_image", duration=2.0, voice_segments=[segment])
        for i in range(2)
    ]
    project = SimpleNamespace(
        id="test", spec=SimpleNamespace(closed_captions=False, shots=shots),
        prepared_voices=[
            SimpleNamespace(shot_id=s.id, segment_index=0, asset=asset) for s in shots
        ],
    )

    def verify(_, given):
        assert given is artifact
        return clip

    async def timeout(path):
        calls.append(path)
        raise RemoteError("OpenAI transcription", kind="timeout")

    repo = SimpleNamespace(verify=verify)
    assert asyncio.run(prepare_short_captions(project, repo, timeout)) == ({}, 0)
    assert not calls
    project.spec.closed_captions = True
    plan, failures = asyncio.run(prepare_short_captions(project, repo, timeout))
    assert calls == [clip]
    assert failures == 1
    assert set(plan) == {"s0", "s1"}
    assert plan["s0"] == plan["s1"]
    assert plan["s0"][0].words == ("Bees", "visit", "flowers.")
    assert not plan["s0"][0].word_times

    calls.clear()

    async def transcribe(path):
        calls.append(path)
        return [
            {"word": "Bees", "start": 0.1, "end": 0.5},
            {"word": "visit", "start": 0.5, "end": 0.8},
            {"word": "flowers", "start": 0.8, "end": 1.2},
        ]

    measured, failures = asyncio.run(prepare_short_captions(project, repo, transcribe))
    assert calls == [clip]
    assert failures == 0
    assert measured["s0"] == measured["s1"]
    assert measured["s0"][0].start == pytest.approx(0.3)
    assert len(measured["s0"][0].word_times) == 3
