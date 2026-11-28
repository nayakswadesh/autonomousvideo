"""Acquired image pixels stay clean until timed rendering adds approved reveals."""

from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from autonomous_studio.providers import longform_media
from autonomous_studio.storage.repository import Repository


@pytest.fixture(params=["generated_image", "authentic_image"])
def acquisition(request, tmp_path, monkeypatch):
    repo = Repository(tmp_path)
    saves = []
    monkeypatch.setattr(repo, "save", lambda *args: saves.append(args))
    asset = SimpleNamespace(
        id="image-1", kind=request.param, beat_ids=["beat-1"], model="test-image",
        source_page="https://commons.wikimedia.org/wiki/File:Test.png",
        attribution="Test photographer; CC BY 4.0",
    )
    beat = SimpleNamespace(id="beat-1", overlay_text=["Reveal later", "Then this fact"])
    project = SimpleNamespace(
        id="a" * 12, version=1, pipeline="live", creation_settings={},
        approvals=[SimpleNamespace(gate="visual_plan", version=1, decision="approve")],
        spec=SimpleNamespace(chapters=[SimpleNamespace(visual_beats=[beat])]),
        longform_visual_plan=SimpleNamespace(
            rights=SimpleNamespace(status="clear"), assets=[asset],
        ),
        longform_visual_policy=SimpleNamespace(maximum_generated_requests=1),
        longform_media={}, artifacts=[],
    )
    pixels = Image.new("RGB", (1920, 1080), "#e8e8e8")
    draw = ImageDraw.Draw(pixels)
    draw.rectangle((0, 800, 1919, 1079), fill="#3679ac")
    draw.ellipse((950, 100, 1650, 1000), fill="#dab135")
    calls = []

    async def generated(_studio, _project, _asset, output):
        calls.append("generated_image")
        pixels.save(output)
        output.with_suffix(".prompt.json").write_text("{}", encoding="utf-8")

    async def authentic(_studio, _asset, output):
        calls.append("authentic_image")
        pixels.save(output)
        original = output.with_suffix(".original.png")
        pixels.save(original)
        return original, pixels.size

    # No live client is installed: both provider boundaries are entirely offline.
    monkeypatch.setattr(longform_media, "_openai_image", generated)
    monkeypatch.setattr(longform_media, "_commons_image", authentic)
    return SimpleNamespace(
        studio=SimpleNamespace(repo=repo), project=project, asset=asset,
        pixels=pixels, calls=calls, saves=saves,
    )


def _acquire(case):
    # Stub providers do not suspend; avoid a socket-backed Windows event loop.
    operation = longform_media.acquire_longform_media(case.studio, case.project)
    with pytest.raises(StopIteration):
        operation.send(None)


@pytest.mark.parametrize("fresh_epoch", [None, "new-creative-revision"])
def test_acquired_full_and_clean_pixels_match_provider_with_approved_overlays(
    acquisition, fresh_epoch,
):
    case = acquisition
    if fresh_epoch is not None:
        case.project.creation_settings["fresh_media_epoch"] = fresh_epoch
    _acquire(case)

    assert case.calls == [case.asset.kind]
    full = case.project.longform_media[case.asset.id]
    clean = next(a for a in case.project.artifacts if a.role == "longform_visual_clean")
    for artifact in (full, clean):
        with Image.open(case.studio.repo.verify(case.project, artifact)) as image:
            assert image.mode == case.pixels.mode
            assert image.size == case.pixels.size
            assert image.tobytes() == case.pixels.tobytes()
    assert clean.input_reference == full.id
    assert clean.provenance.asset_id == case.asset.id
    assert len(case.saves) == 1


@pytest.mark.parametrize("fresh_epoch", [None, "new-creative-revision"])
def test_existing_acquired_artifacts_are_verified_without_overwriting(acquisition, fresh_epoch):
    case = acquisition
    if fresh_epoch is not None:
        case.project.creation_settings["fresh_media_epoch"] = fresh_epoch
    repo, project = case.studio.repo, case.project
    path = repo.project_dir(project.id) / "images" / "v001" / "image-1.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    clean_path = path.with_suffix(".clean.png")
    # Deliberately different legacy pixels must not be silently repaired.
    Image.new("RGB", (1920, 1080), "#993322").save(path)
    case.pixels.save(clean_path)
    full = repo.artifact(project, path, "longform_visual")
    clean = repo.artifact(project, clean_path, "longform_visual_clean")
    project.longform_media[case.asset.id] = full
    project.artifacts.extend([full, clean])
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (path, clean_path)}

    _acquire(case)

    assert case.calls == []
    assert case.saves == []
    assert project.longform_media[case.asset.id] is full
    assert project.artifacts == [full, clean]
    for artifact_path, snapshot in before.items():
        assert (artifact_path.read_bytes(), artifact_path.stat().st_mtime_ns) == snapshot
