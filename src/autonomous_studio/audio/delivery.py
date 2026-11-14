"""Persisted delivery direction for new long-form projects, not spoken content."""


def new_longform_delivery_profile():
    """Return a fresh snapshot so later defaults cannot change a saved performance."""
    return {
        "name": "conversational-explainer",
        "style": (
            "Explain the story to an interested newcomer in an unhurried, conversational "
            "voice. Vary cadence naturally: move lightly through connective phrases, "
            "articulate unfamiliar terms and consequential statements deliberately, and "
            "let a completed insight settle. Use selective emphasis and natural sentence "
            "endings, not constant dramatic stress or a uniformly slow recital. Keep the "
            "same narrator identity and comfortable pitch across blocks. Do not add "
            "theatrical breaths, filler or exaggerated suspense."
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
