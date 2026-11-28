import asyncio
from datetime import date

import pytest
from test_longform_live import FakeTelegram, OfflineStudio, command

from autonomous_studio.config import Settings
from autonomous_studio.hitl.worker import TelegramWorker
from autonomous_studio.providers.gemini_voices import (
    CATALOG_CHECKED_ON,
    CATALOG_SOURCE,
    PREBUILT_VOICES,
    SUPPORTED_TTS_MODELS,
    normalize_gemini_voice,
)
from autonomous_studio.workflow import Studio


def test_documented_catalog_maintenance_contract():
    assert CATALOG_SOURCE == "https://aistudio.google.com/docs/speech-generation#prebuilt-voices"
    assert date.fromisoformat(CATALOG_CHECKED_ON) == date(2026, 11, 15)
    assert len(PREBUILT_VOICES) == len({v.casefold() for v in PREBUILT_VOICES}) == 30
    assert Settings().longform_tts_model in SUPPORTED_TTS_MODELS
    for model in SUPPORTED_TTS_MODELS:
        for name in PREBUILT_VOICES:
            assert normalize_gemini_voice(name.swapcase(), model) == name
    for name in ("Aoede ", "Aode", "voice_custom", "coral"):
        with pytest.raises(ValueError, match="Unknown Gemini"):
            normalize_gemini_voice(name, Settings().longform_tts_model)
    with pytest.raises(ValueError, match="No reviewed"):
        normalize_gemini_voice("Aoede", "unreviewed-tts-model")


def test_environment_precedence_and_legacy_fallback(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # Never load or alter the installation .env.
    for key in ("STUDIO_GEMINI_TTS_VOICE", "STUDIO_LONGFORM_TTS_VOICE",
                "STUDIO_AUTHENTIC_MEDIA_ENABLED"):
        monkeypatch.delenv(key, raising=False)
    defaults = Settings.environment().shared_creation_settings()
    assert defaults["gemini_tts_voice"] == "Aoede"
    assert defaults["gemini_tts_voice_source"] == "built_in_default"
    assert defaults["authentic_media_enabled"] is True
    monkeypatch.setenv("STUDIO_LONGFORM_TTS_VOICE", "kore")
    legacy = Settings.environment().shared_creation_settings()
    assert legacy["gemini_tts_voice"] == "Kore"
    assert legacy["gemini_tts_voice_source"] == "legacy_environment_default"
    monkeypatch.setenv("STUDIO_GEMINI_TTS_VOICE", "puck")
    monkeypatch.setenv("STUDIO_AUTHENTIC_MEDIA_ENABLED", "false")
    shared = Settings.environment().shared_creation_settings()
    assert shared["gemini_tts_voice"] == "Puck"
    assert shared["gemini_tts_voice_source"] == "environment_default"
    assert shared["authentic_media_enabled"] is False


@pytest.mark.parametrize("provider", ["gemini", "openai"])
def test_preferences_survive_restart_snapshot_both_formats_and_preserve_old(tmp_path, provider):
    settings = Settings(api_key="test", tts_provider=provider, gemini_tts_voice="Kore")
    studio = OfflineStudio(tmp_path, settings=settings)
    worker = TelegramWorker(studio, FakeTelegram(studio.repo), lambda: studio)
    old = studio.create_longform_topic("An existing approved project")
    old.creation_settings.pop("opening_composition_policy")
    old.creation_settings.pop("authentic_media_enabled")
    old.creation_settings.pop("gemini_tts_voice")
    studio.repo.save(old, "legacy_test_fixture", {})
    before = studio.repo.load(old.id).model_dump(mode="json")
    asyncio.run(worker.process(command(1, "/authenticmedia no")))
    asyncio.run(worker.process(command(2, "/geminivoice pUcK")))
    # A new repository object proves durability rather than an in-memory cache.
    restarted = OfflineStudio(tmp_path, settings=settings)
    adapter = FakeTelegram(restarted.repo)
    worker = TelegramWorker(restarted, adapter, lambda: restarted)
    prefs = worker.creation_settings()
    assert prefs["authentic_media_enabled"] is False
    assert prefs["authentic_media_source"] == "telegram_saved"
    assert prefs["gemini_tts_voice_source"] == "telegram_saved"
    for create in (restarted.create_topic, restarted.create_longform_topic):
        project = create("A future project", creation_settings=prefs)
        assert project.creation_settings["gemini_tts_voice"] == "Puck"
        assert project.creation_settings["authentic_media_enabled"] is False
        assert project.spec.brief.voice.voice_id == ("Puck" if provider == "gemini" else "coral")
        assert project.live_models["longform_tts_model"] == settings.longform_tts_model
        assert project.live_models["tts_model"] == settings.tts_model
    assert restarted.repo.load(old.id).model_dump(mode="json") == before
    asyncio.run(worker.process(command(3, "/geminivoice reset")))
    asyncio.run(worker.process(command(4, "/authenticmedia reset")))
    assert restarted.repo.get_runtime(worker.gemini_voice_key) is None
    assert restarted.repo.get_runtime(worker.authentic_media_key) is None
    assert worker.creation_settings()["gemini_tts_voice"] == "Kore"
    assert worker.creation_settings()["authentic_media_enabled"] is True


def test_invalid_commands_do_not_persist_and_queries_show_choices(tmp_path, monkeypatch):
    studio = OfflineStudio(tmp_path, settings=Settings(api_key="test"))
    adapter = FakeTelegram(studio.repo)
    worker = TelegramWorker(studio, adapter, lambda: studio)
    asyncio.run(worker.process(command(1, "/geminivoice Kore")))
    calls = []
    original = studio.repo.set_runtime_audited

    def record(*args, **kwargs):
        calls.append(args[0])
        return original(*args, **kwargs)

    monkeypatch.setattr(studio.repo, "set_runtime_audited", record)
    for index, text in enumerate(("/geminivoice invented", "/geminivoice Kore extra",
                                  "/authenticmedia maybe", "/authenticmedia no extra",
                                  "/geminivoice", "/authenticmedia", "/settings", "/help"), 2):
        asyncio.run(worker.process(command(index, text)))
    assert worker.gemini_voice_key not in calls
    assert worker.authentic_media_key not in calls
    assert studio.repo.get_runtime(worker.gemini_voice_key) == "Kore"
    messages = str(adapter.sent)
    assert "Supported choices:" in messages and "Sulafat" in messages
    assert "Authentic media (Shorts and long-form): yes" in messages
    assert "takes effect when Gemini is used" in messages
    assert "/authenticmedia yes|no|reset" in messages


def test_invalid_creation_voice_rejected_before_project_persist(tmp_path):
    studio = Studio(tmp_path, settings=Settings(api_key="test"))
    for create in (studio.create_topic, studio.create_longform_topic):
        with pytest.raises(ValueError, match="Unknown Gemini"):
            create("A future project", creation_settings={"gemini_tts_voice": "invented"})
    assert studio.repo.all_projects() == []


def test_defaults_legacy_creation_override_and_explicit_fresh_opening_policy(tmp_path):
    studio = Studio(tmp_path, settings=Settings(api_key="test", longform_tts_voice="Kore"))
    short = studio.create_topic("Short default")
    long = studio.create_longform_topic("Long default")
    assert short.spec.brief.voice.voice_id == long.spec.brief.voice.voice_id == "Kore"
    assert short.creation_settings["authentic_media_enabled"] is True
    assert long.creation_settings["opening_composition_policy"] == "subject-safe-v1"
    assert "opening_composition_policy" not in short.creation_settings
    explicit = studio.create(long.spec.brief, pipeline="live")
    assert explicit.creation_settings["opening_composition_policy"] == "subject-safe-v1"
    assert explicit.creation_settings["gemini_tts_voice"] == "Kore"
    assert explicit.creation_settings["authentic_media_enabled"] is True
    explicit_short = studio.create(short.spec.brief, pipeline="live")
    assert explicit_short.creation_settings["gemini_tts_voice"] == "Kore"
    assert "opening_composition_policy" not in explicit_short.creation_settings
    for create in (studio.create_topic, studio.create_longform_topic):
        project = create("Legacy override", creation_settings={"longform_tts_voice": "puck"})
        assert project.spec.brief.voice.voice_id == "Puck"


@pytest.mark.parametrize("shared", [False, True])
def test_reset_returns_to_environment_including_legacy_voice(tmp_path, monkeypatch, shared):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("STUDIO_LONGFORM_TTS_VOICE", "Kore")
    monkeypatch.setenv("STUDIO_AUTHENTIC_MEDIA_ENABLED", "false")
    monkeypatch.delenv("STUDIO_GEMINI_TTS_VOICE", raising=False)
    if shared:
        monkeypatch.setenv("STUDIO_GEMINI_TTS_VOICE", "Sulafat")
    settings = Settings.environment()
    studio = OfflineStudio(tmp_path, settings=settings)
    worker = TelegramWorker(studio, FakeTelegram(studio.repo), lambda: studio)
    for index, text in enumerate(("/authenticmedia yes", "/geminivoice Puck",
                                  "/authenticmedia reset", "/geminivoice reset"), 1):
        asyncio.run(worker.process(command(index, text)))
    prefs = worker.creation_settings()
    assert prefs["authentic_media_enabled"] is False
    assert prefs["authentic_media_source"] == "environment_default"
    assert prefs["gemini_tts_voice"] == ("Sulafat" if shared else "Kore")
    assert prefs["gemini_tts_voice_source"] == (
        "environment_default" if shared else "legacy_environment_default"
    )
    for create in (studio.create_topic, studio.create_longform_topic):
        project = create("Environment default")
        assert project.creation_settings["authentic_media_enabled"] is False
        assert project.spec.brief.voice.voice_id == prefs["gemini_tts_voice"]
