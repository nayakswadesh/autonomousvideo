"""Studio-owned presentation decisions, separate from model scene contracts."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

PRESENTATION_POLICY = "balanced-layouts-1"


class PresentationSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy: str = PRESENTATION_POLICY
    project_version: int = Field(ge=1)
    scene_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    family: str
    treatment: str
    variant: str
    reason: str
    rejected: dict[str, str] = Field(default_factory=dict)
