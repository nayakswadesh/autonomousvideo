from types import SimpleNamespace

from PIL import Image

from autonomous_studio.rendering import semantic_diagrams as diagrams


def test_text_row_wraps_before_shrinking_and_measures_all_cards():
    draw = diagrams._Draw(Image.new("RGB", (960, 540)))
    items = [
        SimpleNamespace(label="Mobility", detail=""),
        SimpleNamespace(label="Egg-laying reproduction", detail=""),
    ]
    height, copies = diagrams._compact_text_cards(draw, items, 150)
    assert copies[0][0] == copies[1][0] == 23
    assert len(copies[0][1]) == 1 and len(copies[1][1]) > 1
    assert " ".join(copies[1][1]) == items[1].label
    assert height >= max(copy[-1] for copy in copies) + 40


def test_text_row_accounts_for_supporting_copy_and_heading():
    draw = diagrams._Draw(Image.new("RGB", (960, 540)))
    item = SimpleNamespace(label="One observation", detail="A supporting explanation")
    height, copies = diagrams._compact_text_cards(draw, [item], 180, heading_height=28)
    assert copies[0][3]
    assert height >= copies[0][-1] + 68
