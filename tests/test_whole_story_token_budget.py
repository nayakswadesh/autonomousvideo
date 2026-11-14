"""Offline coverage for the scoped whole-story output allowance."""

import asyncio
import hashlib
import json

import pytest
from pydantic import ValidationError

from autonomous_studio.config import Settings
from autonomous_studio.domain.longform_policy import LongFormCreativePolicy
from autonomous_studio.providers.openai import IncompleteResponseError, OpenAIClient


class FakeHTTP:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def json(self, url, payload, headers=None, **kwargs):
        self.calls.append(payload)
        return self.replies.pop(0)


def completed(text):
    return {
        "status": "completed",
        "output": [{"content": [{"type": "output_text", "text": text}]}],
    }


def test_whole_story_setting_defaults_and_environment_are_independent(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("STUDIO_MAX_OUTPUT_TOKENS", raising=False)
    monkeypatch.delenv("STUDIO_LONGFORM_SCRIPT_MAX_OUTPUT_TOKENS", raising=False)
    assert Settings().longform_script_max_output_tokens == 20000
    defaults = Settings.environment()
    assert defaults.max_output_tokens == defaults.longform_script_max_output_tokens == 20000
    monkeypatch.setenv("STUDIO_MAX_OUTPUT_TOKENS", "12000")
    assert Settings.environment().longform_script_max_output_tokens == 20000
    monkeypatch.setenv("STUDIO_LONGFORM_SCRIPT_MAX_OUTPUT_TOKENS", "16000")
    configured = Settings.environment()
    assert configured.max_output_tokens == 12000
    assert configured.longform_script_max_output_tokens == 16000


@pytest.mark.parametrize("budget", [1000, 20000])
def test_whole_story_setting_accepts_safe_boundaries(budget):
    settings = Settings(longform_script_max_output_tokens=budget)
    assert settings.longform_script_max_output_tokens == budget


@pytest.mark.parametrize("budget", [999, 20001])
def test_whole_story_setting_rejects_unsafe_budgets(budget, monkeypatch, tmp_path):
    with pytest.raises(ValidationError):
        Settings(longform_script_max_output_tokens=budget)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STUDIO_LONGFORM_SCRIPT_MAX_OUTPUT_TOKENS", str(budget))
    with pytest.raises(ValidationError):
        Settings.environment()


@pytest.mark.parametrize("default_budget", [12000, 20000])
def test_default_payload_and_cache_identity_are_unchanged(tmp_path, default_budget):
    settings = Settings(
        api_key="test", max_output_tokens=default_budget,
        longform_script_max_output_tokens=16000,
    )
    http = FakeHTTP([completed("short")])
    client = OpenAIClient(settings, tmp_path, http)
    asyncio.run(client.response("model", "prompt"))
    legacy_payload = {
        "model": "model", "input": "prompt", "store": False,
        "max_output_tokens": default_budget, "reasoning": {"effort": "medium"},
    }
    assert http.calls == [legacy_payload]
    legacy_key = hashlib.sha256(json.dumps(legacy_payload, sort_keys=True).encode()).hexdigest()
    assert client.trace[-1]["cache_key"] == legacy_key
    asyncio.run(client.response("model", "prompt", max_output_tokens=None))
    asyncio.run(client.response("model", "prompt", max_output_tokens=default_budget))
    assert len(http.calls) == 1
    assert all(item["cache_hit"] for item in client.trace[1:])


def test_override_uses_separate_cache_and_does_not_leak_to_next_call(tmp_path):
    settings = Settings(
        api_key="test", max_output_tokens=12000, longform_script_max_output_tokens=20000,
    )
    http = FakeHTTP([completed("default"), completed("whole story")])
    client = OpenAIClient(settings, tmp_path, http)
    default = asyncio.run(client.response("model", "prompt"))
    story = asyncio.run(client.response(
        "model", "prompt", max_output_tokens=settings.longform_script_max_output_tokens,
    ))
    assert [payload["max_output_tokens"] for payload in http.calls] == [12000, 20000]
    assert client.trace[0]["cache_key"] != client.trace[1]["cache_key"]
    assert asyncio.run(client.response("model", "prompt")) == default
    assert asyncio.run(client.response("model", "prompt", max_output_tokens=20000)) == story
    assert len(http.calls) == 2
    assert settings.max_output_tokens == 12000
    assert all(item["cache_hit"] for item in client.trace[2:])


def test_incomplete_diagnostics_record_effective_override_without_retry(tmp_path):
    incomplete = {
        "id": "resp-story-limit", "model": "model", "status": "incomplete",
        "incomplete_details": {"reason": "max_output_tokens"},
        "usage": {"output_tokens": 16000},
    }
    http = FakeHTTP([incomplete])
    client = OpenAIClient(Settings(api_key="test", max_output_tokens=12000), tmp_path, http)
    client.longform_creative_policy = LongFormCreativePolicy()
    with pytest.raises(IncompleteResponseError, match="max_output_tokens"):
        asyncio.run(client.response("model", "prompt", max_output_tokens=16000))
    assert len(http.calls) == 1
    receipts = list(tmp_path.glob("*.incomplete-1.json"))
    assert len(receipts) == 1
    receipt = json.loads(receipts[0].read_text(encoding="utf-8"))
    assert receipt["configured_max_output_tokens"] == 16000
    assert receipt["id"] == incomplete["id"]
    assert receipt["usage"] == incomplete["usage"]
    assert receipt["incomplete_details"] == incomplete["incomplete_details"]
    assert not list(tmp_path.glob("*.incomplete-2.json"))
