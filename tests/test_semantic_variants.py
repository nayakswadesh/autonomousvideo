import pytest
from PIL import ImageColor
from pydantic import TypeAdapter

from autonomous_studio.rendering.contrast import contrast_ratio
from autonomous_studio.rendering.semantic_diagrams import Scene, render_frame
from autonomous_studio.rendering.semantic_variants import VARIANTS, render_variant


def copy_of_length(length):
    return ("Wide words " * 12)[: length - 2].rstrip() + " W" if length > 2 else "WW"


def fixture(family, treatment, graphics, n=4):
    data = {
        "id": "layout-test",
        "topic": "Independent layout stress test",
        "title": copy_of_length(66),
        "duration": 14,
        "family": family,
        "treatment": treatment,
    }

    def step(anchor, at, *, limit=34, detail=42):
        return {
            "label": copy_of_length(limit),
            "detail": copy_of_length(detail),
            "anchor": anchor,
            "at": at,
            "symbol": "pump",
            "asset_concept": "code/pump",
            "graphic_visible": graphics,
        }

    if family == "claim_boundary":
        data.update(
            narration="The supported finding comes first. Its necessary limit follows.",
            claim=step("supported finding", 1),
            limit=step("necessary limit", 8, limit=45),
        )
        data["limit"]["graphic_visible"] = False
    elif family == "concept_contrast":
        data.update(
            narration="The first concept is explained. The second concept differs.",
            left=step("first concept", 1, detail=60),
            right=step("second concept", 8, detail=60),
        )
    elif family == "synthesis":
        anchors = ["first idea", "second idea", "third idea", "fourth idea"][:n]
        data.update(
            narration=". ".join(anchors + ["The combined takeaway follows."]),
            inputs=[step(anchor, 1 + index * 2) for index, anchor in enumerate(anchors)],
            takeaway=copy_of_length(64),
            takeaway_anchor="combined takeaway",
            takeaway_at=11,
        )
    else:
        data.update(
            narration="The observation comes first. The inference follows that evidence.",
            observed=copy_of_length(48),
            inference=copy_of_length(70),
            observed_anchor="observation",
            inference_anchor="inference",
            reveal_at=1,
            inference_at=8,
            observed_asset_concept="code/signal" if graphics else None,
            inference_asset_concept="code/pump" if graphics else None,
        )
    return TypeAdapter(Scene).validate_python(data)


CASES = [
    (family, treatment, variant)
    for (family, treatment), variants in VARIANTS.items()
    for variant in variants
]


@pytest.mark.parametrize("family,treatment,variant", CASES)
@pytest.mark.parametrize("graphics", [False, True])
def test_maximum_copy_wraps_and_remains_in_caption_safe_area(family, treatment, variant, graphics):
    scene = fixture(family, treatment, graphics)
    original = scene.model_dump_json()
    records = []
    result = render_variant(scene, 13, variant, records=records)
    assert result.size == (960, 540)
    assert scene.model_dump_json() == original
    for record in records:
        assert record["bounds"]
        for left, top, right, bottom in record["bounds"]:
            assert 40 <= left < right <= 920
            assert 35 <= top < bottom <= 463
        assert (
            contrast_ratio(
                ImageColor.getrgb(record["foreground"]), ImageColor.getrgb(record["background"])
            )
            >= 4.5
        )
    texts = {record["text"] for record in records}
    if family in {"claim_boundary", "synthesis"}:
        assert copy_of_length(42) not in texts  # No invented supporting-copy slot.


@pytest.mark.parametrize("family,treatment,variant", CASES)
def test_reveals_never_appear_before_their_approved_cue(family, treatment, variant):
    scene = fixture(family, treatment, False)
    if family == "claim_boundary":
        reveals = [("claim.label", scene.claim.at), ("limit.label", scene.limit.at)]
    elif family == "concept_contrast":
        reveals = [("left.label", scene.left.at), ("right.label", scene.right.at)]
    elif family == "synthesis":
        reveals = [(f"inputs.{i}.label", item.at) for i, item in enumerate(scene.inputs)]
        reveals.append(("takeaway", scene.takeaway_at))
    else:
        reveals = [("observed", scene.reveal_at), ("inference", scene.inference_at)]
    for role, at in reveals:
        before, after = [], []
        render_variant(scene, at - 0.001, variant, records=before)
        render_variant(scene, at + 0.001, variant, records=after)
        assert role not in {record["role"] for record in before}
        assert role in {record["role"] for record in after}


@pytest.mark.parametrize("variant", VARIANTS[("synthesis", "mosaic")])
def test_three_input_mosaic_and_context_do_not_change_production(variant):
    scene = fixture("synthesis", "mosaic", True, n=3)
    before = render_frame(scene, 13, presentation="production").tobytes()
    records = []
    render_variant(scene, 13, variant, size=(1920, 1080), records=records)
    assert len([x for x in records if x["role"].startswith("inputs.")]) == 3
    assert render_frame(scene, 13, presentation="production").tobytes() == before


def test_unrelated_variant_cannot_be_used_for_another_contract():
    scene = fixture("claim_boundary", "bounded_statement", False)
    with pytest.raises(ValueError, match="contract"):
        render_variant(scene, 3, "editorial_columns")


@pytest.mark.parametrize("family,treatment,variant", CASES)
@pytest.mark.parametrize("graphics", [False, True, "mixed"])
def test_two_line_subtitle_clearance_at_reveals_and_during_entrances(
    family, treatment, variant, graphics
):
    scene = fixture(family, treatment, bool(graphics))
    if graphics == "mixed":
        if family == "synthesis":
            scene.inputs[1].graphic_visible = False
        elif family == "concept_contrast":
            scene.left.graphic_visible = False
        elif family == "evidence":
            scene.observed_asset_concept = None
    original = scene.model_dump_json()
    # Actual production two-line subtitle panel begins at y=442 at 960x540.
    # Refined layouts reserve a further 10px gap for both text and composition.
    bottom = 432 if variant in {"staggered_tiles", "spotlight_stack", "evidence_path"} else 442
    for now in [0, 1.001, 1.24, 3.001, 5.001, 7.001, 8.001, 8.24, 11.001, 13]:
        records = []
        render_variant(scene, now, variant, records=records)
        for record in records:
            assert all(box[3] <= bottom for box in record["bounds"]), record
        # No distinct text groups may collide with one another either.
        for index, record in enumerate(records):
            for other in records[index + 1 :]:
                for a in record["bounds"]:
                    for b in other["bounds"]:
                        assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
    assert scene.model_dump_json() == original


@pytest.mark.parametrize("variant", VARIANTS[("synthesis", "mosaic")])
@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("size", [(960, 540), (1280, 720), (1920, 1080)])
def test_compact_mosaic_maximum_takeaway_above_two_line_subtitles(variant, n, size):
    scene = fixture("synthesis", "mosaic", True, n=n)
    records = []
    render_variant(scene, 13, variant, size=size, records=records)
    takeaway = next(item for item in records if item["role"] == "takeaway")
    assert takeaway["text"] == scene.takeaway
    assert takeaway["font_size"] >= 19
    assert max(box[3] for box in takeaway["bounds"]) <= 432
