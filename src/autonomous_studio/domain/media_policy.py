"""Shared scene-media policy, evaluated from the project's creation snapshot only."""

from collections.abc import Mapping
from copy import deepcopy


class MediaPolicyError(ValueError):
    """A planning contract violation that must not trigger automatic replanning."""


def authentic_media_enabled(project) -> bool:
    # Older projects keep their original media behavior, regardless of current settings.
    return project.creation_settings.get("authentic_media_enabled", True) is not False


def media_policy_prompt(enabled: bool) -> str:
    if enabled:
        return "Authentic media is permitted, subject to rights and relevance review. "
    return (
        "Authentic media is disabled. Every image scene or background must use direct "
        "generation: source_type=generated / kind=generated_image and matching generated "
        "visual strategies. Do not request archival or authentic images, searches, or "
        "search fallbacks. Leave search_query empty. Keep code diagrams and their local "
        "assets available. Describe the actual focal subject, intended framing, quiet "
        "overlay-safe space and motion-safe margins. Preserve the image request budget; "
        "fail clearly if it cannot cover the plan rather than choosing an unrelated code scene. "
    )


def enforce_media_policy(enabled: bool, assets, visuals=()) -> None:
    if enabled:
        return
    for item in [*assets, *visuals]:
        if isinstance(item, Mapping):
            from types import SimpleNamespace

            item = SimpleNamespace(**item)
        choices = (
            getattr(item, "kind", ""),
            getattr(item, "source_type", ""),
            getattr(item, "visual_type", ""),
            getattr(item, "visual_strategy", ""),
        )
        if any(value == "authentic_image" or value.startswith("archival") for value in choices):
            raise MediaPolicyError(
                "Media planning contract: authentic media is disabled; "
                f"{getattr(item, 'id', getattr(item, 'shot_id', 'visual'))} must use "
                "a direct generated image choice. Revise the visual plan."
            )


def media_response_schema(schema: dict, enabled: bool) -> dict:
    """Restrict provider choices without changing persisted/legacy model schemas."""
    if enabled:
        return schema
    result = deepcopy(schema)
    definitions = result.get("$defs", {})
    excluded = {
        name
        for name, definition in definitions.items()
        if definition.get("properties", {}).get("kind", {}).get("const") == "authentic_image"
    }
    forbidden_refs = {f"#/$defs/{name}" for name in excluded}

    def visit(node):
        if isinstance(node, list):
            for child in node:
                visit(child)
        elif isinstance(node, dict):
            for key in ("anyOf", "oneOf"):
                if key in node:
                    node[key] = [v for v in node[key] if v.get("$ref") not in forbidden_refs]
            if "discriminator" in node:
                mapping = node["discriminator"].get("mapping", {})
                node["discriminator"]["mapping"] = {
                    key: value for key, value in mapping.items() if value not in forbidden_refs
                }
            if "enum" in node:
                node["enum"] = [
                    v
                    for v in node["enum"]
                    if not isinstance(v, str)
                    or (v != "authentic_image" and not v.startswith("archival"))
                ]
            for child in node.values():
                visit(child)

    for name in excluded:
        definitions.pop(name)
    visit(result)
    return result
