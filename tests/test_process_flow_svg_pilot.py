"""Pure local tests for the isolated experiment, not production resolution."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from process_flow_svg_retrieval import IconIndex


def test_retrieval_returns_only_installed_unique_ids():
    index = IconIndex()
    result = index.retrieve("A temperature measurement", limit=5)
    assert result and len(result) <= 5
    assert len({r["asset_id"] for r in result}) == len(result)
    assert all(r["name"] in index.names for r in result)
    assert any(r["name"] == "thermometer" for r in result)


def test_unknown_subject_abstains_instead_of_nearest_arbitrary_icon():
    assert IconIndex().retrieve("quuxxyz blorpfzzz") == []


def test_alias_is_recorded_and_deterministic():
    index = IconIndex()
    a = index.retrieve("reserved electricity")
    assert a == index.retrieve("reserved electricity")
    # No unsupported semantic understanding is claimed for unfamiliar phrasing.
    b = index.retrieve("heat")
    assert any("heat" in r["alias_terms"] for r in b)
