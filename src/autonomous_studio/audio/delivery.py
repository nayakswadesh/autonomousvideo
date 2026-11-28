"""Persisted delivery direction for new long-form projects, not spoken content."""


def new_longform_delivery_profile():
    """Return a fresh snapshot so later defaults cannot change a saved performance."""
    return {
        "name": "conversational-explainer-v2",
        "style": (
            "Explain to an interested newcomer in a conversational voice. Keep one "
            "consistent narrator identity and comfortable pitch across blocks. Follow "
            "the block's selective delivery notes with natural cadence and restrained "
            "emphasis; ordinary connective passages need no added drama."
        ),
    }


def gemini_delivery_profile(project):
    """Shorts and older projects retain their exact previous request and signature."""
    if (
        project.spec.format != "youtube_longform"
        or project.spec.brief.voice.provider != "gemini"
    ):
        return None
    return project.creation_settings.get("longform_delivery_profile")
