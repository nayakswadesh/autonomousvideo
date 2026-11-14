"""Boundary cases for the approximate editorial contrast validation gate."""
import pytest

from autonomous_studio.rendering.contrast import text_contrast_passes


@pytest.mark.parametrize("estimate,passes", [
    (4.40, False),
    (4.44, False),
    (4.449, False),
    (4.45, True),
    (4.488552277012765, True),  # Actual transient estimate from 8310272f1ed0.
    (4.49, True),              # Recorded value used by render preflight.
    (4.50, True),
    (5.0, True),
])
def test_one_decimal_validation_boundary(estimate, passes):
    assert text_contrast_passes(estimate) is passes
