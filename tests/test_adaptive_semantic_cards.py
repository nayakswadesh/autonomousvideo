"""Production regression coverage for measured causal and guided cards."""
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from autonomous_studio.rendering import semantic_diagrams as s
from autonomous_studio.rendering.adaptive_semantic_cards import causal_layout, guided_layout


def scene_for(family):
    root = Path(__file__).resolve().parents[1] / 'examples'
    name = 'semantic_extended_studies.json' if family == 'causal' else 'semantic_diagrams.json'
    values = json.loads((root / name).read_text('utf-8'))
    value = next(v for v in values if v['family'] == family and
                 v['treatment'] == ('mechanism' if family == 'causal' else 'guided'))
    scene = TypeAdapter(s.Scene).validate_python(value)
    items = scene.stages if family == 'causal' else scene.parts
    for i, item in enumerate(items):
        item.label = ('Cooling reduces blood flow', 'Thawing can add injury',
                      'Later poor flow may kill tissue')[i] if family == 'causal' else (
                      'Four degrees: apparent depth', 'Blisters distinguish degrees', 'Depth of injury')[i]
        item.detail = 'Findings after rewarming relate to depth.'
        item.asset_concept = None
        item.graphic_visible = False
    if family == 'cutaway':
        scene.base_asset_concept = None
    return scene


@pytest.mark.parametrize('family', ['causal', 'cutaway'])
@pytest.mark.parametrize('size', [(960, 540), (1920, 1080)])
@pytest.mark.parametrize('length', ['short', 'mixed', 'original', 'long'])
def test_production_cards_preserve_words_inside_their_slots(family, size, length):
    scene = scene_for(family)
    if family == 'cutaway':
        # The approved two-callout layout; three-part capacity is checked separately.
        scene.parts = scene.parts[:2]
    items = scene.stages if family == 'causal' else scene.parts
    if length in {'short', 'mixed'}:
        for item in items[:1] if length == 'mixed' else items:
            item.label, item.detail = 'Short label', 'Brief detail'
    if length == 'long':
        for item in items:
            item.label += ' ' + ' '.join(item.label.split()[:2])
            item.detail += ' ' + ' '.join(item.detail.split()[:3])
    records = []
    token = s._TEXT_BOUNDS.set(records)
    strict = s._STRICT_TEXT_FIT.set(True)
    try:
        frame = s.render_frame(scene, scene.duration - .001, size=size, presentation='production')
    finally:
        s._STRICT_TEXT_FIT.reset(strict)
        s._TEXT_BOUNDS.reset(token)
    assert frame.size == size
    owned = [r for r in records if 'owner' in r]
    assert owned
    rendered = ' '.join(' '.join(r['source_lines']) for r in owned)
    for item in items:
        assert item.label in rendered and item.detail in rendered
    for record in owned:
        left, top, right, bottom = record['owner']
        assert bottom <= 440
        for x0, y0, x1, y1 in record['bounds']:
            assert left - .5 <= x0 <= x1 <= right + .5
            assert top - .5 <= y0 <= y1 <= bottom + .5


@pytest.mark.parametrize('family', ['causal', 'cutaway'])
def test_card_geometry_is_shared_and_does_not_depend_on_reveal_time(family):
    scene = scene_for(family)
    if family == 'causal':
        layout = causal_layout(tuple((v.label, v.detail) for v in scene.stages), 1)
        assert {v['size'] for v in layout['labels']} == {24}
        assert layout['detail_top'] + layout['detail_height'] <= 440
    else:
        layout = guided_layout(tuple((v.label, v.detail, False) for v in scene.parts), 1)
        assert layout['top'] + len(scene.parts)*layout['height'] + (len(scene.parts)-1)*layout['gap'] <= 432
    for now in (0, scene.duration / 2, scene.duration - .001):
        assert s.render_frame(scene, now, presentation='production').size == (960, 540)


@pytest.mark.parametrize('count', [1, 2, 3])
def test_guided_callouts_support_each_registered_part_count(count):
    values = tuple(('A measured depth', 'Explain the change clearly', i % 2 == 0) for i in range(count))
    layout = guided_layout(values, 1)
    assert len(layout['copies']) == count
    assert layout['top'] + count*layout['height'] + (count-1)*layout['gap'] <= 432


@pytest.mark.parametrize('family', ['causal', 'cutaway'])
def test_impossible_copy_reports_an_error_instead_of_clipping(family):
    scene = scene_for(family)
    items = scene.stages if family == 'causal' else scene.parts
    items[0].label = 'W' * 160
    with pytest.raises(ValueError, match='cannot fit'):
        s.render_frame(scene, scene.duration - .001, presentation='production')
