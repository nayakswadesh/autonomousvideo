"""Documented prebuilt voices, checked 2026-11-15.

Source: https://aistudio.google.com/docs/speech-generation#prebuilt-voices
The featured catalog applies to the documented TTS models below. Extended
library/custom voices are deliberately outside this deterministic allowlist.
Maintenance: review the source and update the dated catalog/model contract test
when adding a TTS model; no network lookup or synthesis is needed to save a voice.
"""

CATALOG_CHECKED_ON = "2026-11-15"
CATALOG_SOURCE = "https://aistudio.google.com/docs/speech-generation#prebuilt-voices"
PREBUILT_VOICES = (
    "Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus", "Aoede",
    "Callirrhoe", "Autonoe", "Enceladus", "Iapetus", "Umbriel", "Algieba",
    "Despina", "Erinome", "Algenib", "Rasalgethi", "Laomedeia", "Achernar",
    "Alnilam", "Schedar", "Gacrux", "Pulcherrima", "Achird", "Zubenelgenubi",
    "Vindemiatrix", "Sadachbia", "Sadaltager", "Sulafat",
)
SUPPORTED_TTS_MODELS = frozenset({
    "gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts",
    "gemini-3.1-flash-tts-preview", "gemini-2.5-pro-preview-tts",
})


def prebuilt_voices(model: str) -> tuple[str, ...]:
    if model not in SUPPORTED_TTS_MODELS:
        raise ValueError(f"No reviewed prebuilt voice catalog for TTS model {model}")
    return PREBUILT_VOICES


def normalize_gemini_voice(name: str, model: str) -> str:
    for voice in prebuilt_voices(model):
        if name.casefold() == voice.casefold():
            return voice
    raise ValueError("Unknown Gemini prebuilt voice; use /geminivoice to see supported choices")
