"""Conversion-only numeric cleanup does not weaken shared claim validation."""

import asyncio
import json
from copy import deepcopy

import pytest
from test_longform_research_catalog import (
    EXAMPLE,
    URL_A,
    URL_B,
    FakeHTTP,
    completed,
    conversion_payload,
)

from autonomous_studio.config import Settings
from autonomous_studio.domain.longform_policy import LongFormCreativePolicy
from autonomous_studio.domain.models import NumericClaim
from autonomous_studio.providers.longform import (
    LongFormResearchConversionDraft,
    MockLongFormResearch,
    OpenAILongFormResearch,
    normalize_research_numeric_bounds,
)
from autonomous_studio.providers.openai import OpenAIClient, ProviderValidationError
from autonomous_studio.workflow.engine import load_brief


def payload(value=3.5, lower=3.5, upper=3.45):
    draft = conversion_payload()
    draft["claims"][0].update(
        kind="numeric", text="Life was present around 3.5 to 3.45 billion years ago.",
        value=value, lower=lower, upper=upper, unit="billion years ago",
    )
    return draft


@pytest.mark.parametrize("value,lower,upper", [(3.5, 3.5, 3.45), (3.47, 3.5, 3.45), (-3, -2, -4)])
def test_reversed_bounds_normalize_without_altering_evidence(value, lower, upper):
    original = payload(value, lower, upper)
    saved = deepcopy(original)
    normalized, corrections = normalize_research_numeric_bounds(original)
    assert original == saved
    assert len(corrections) == 1
    assert corrections[0]["claim_index"] == 0
    assert corrections[0]["claim_id"] == "c7"
    claim = LongFormResearchConversionDraft.model_validate(normalized).claims[0]
    assert claim.lower == upper and claim.upper == lower and claim.value == value
    normalized["claims"][0].update(lower=lower, upper=upper)
    assert normalized == saved
    # The shared NumericClaim validator (including Shorts) is unchanged.
    with pytest.raises(ValueError):
        NumericClaim.model_validate(saved["claims"][0])


@pytest.mark.parametrize("value,lower,upper", [
    (3.6, 3.5, 3.45), (3.4, 3.5, 3.45), (3.5, 3.45, 3.5),
    (3.5, None, 3.45), (3.5, 3.5, None), (3.5, None, None), (3.5, 3.5, 3.5),
])
def test_other_bounds_are_not_changed(value, lower, upper):
    original = payload(value, lower, upper)
    normalized, corrections = normalize_research_numeric_bounds(original)
    assert normalized == original
    assert corrections == []
    if value in (3.6, 3.4) or (lower is None and upper == 3.45):
        with pytest.raises(ValueError):
            LongFormResearchConversionDraft.model_validate(normalized)


@pytest.mark.parametrize("value", [True, "3.5", float("nan"), float("inf")])
def test_nonfinite_or_nonnumeric_values_are_not_normalized(value):
    _, corrections = normalize_research_numeric_bounds(payload(value=value))
    assert corrections == []


@pytest.mark.parametrize("bad", [None, [], {"claims": None}, {"claims": [None]}])
def test_malformed_data_is_left_to_existing_schema(bad):
    normalized, corrections = normalize_research_numeric_bounds(bad)
    assert normalized == bad and corrections == []


@pytest.mark.parametrize("valid", [True, False])
def test_live_conversion_normalizes_without_new_calls_or_receipt_edits(tmp_path, valid):
    brief = load_brief(EXAMPLE)
    plan = asyncio.run(MockLongFormResearch().plan(brief)).model_copy(
        update={"minimum_distinct_sources": 2}
    )
    original = completed(json.dumps(payload(value=3.5 if valid else 3.6)))
    original_copy = deepcopy(original)
    http = FakeHTTP([completed("Source evidence.", urls=(URL_A, URL_B)), original])
    client = OpenAIClient(Settings(api_key="test"), tmp_path, http)
    client.longform_creative_policy = LongFormCreativePolicy()
    if valid:
        research = asyncio.run(OpenAILongFormResearch(client).research(brief, plan))
        assert (research.claims[0].lower, research.claims[0].upper) == (3.45, 3.5)
        assert client.trace[-1]["research_numeric_normalizations"]
    else:
        with pytest.raises(ProviderValidationError, match="value is above upper bound"):
            asyncio.run(OpenAILongFormResearch(client).research(brief, plan))
    assert len(http.calls) == 2  # Existing evidence + conversion calls only.
    assert all(call["model"] == "gpt-6-luna" for call in http.calls)
    assert original == original_copy
    assert json.loads(client.cache.joinpath(client.trace[-1]["cache_key"] + ".json").read_text(
        encoding="utf-8"
    )) == original_copy
