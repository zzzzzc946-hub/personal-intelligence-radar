from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pir.core.contracts.enums import CandidateKind, ContentType
from pir.core.contracts.provider import AwareDatetime, ProviderEnvelope


class CandidateBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_url: str | None = None
    provider_fields: dict[str, Any] = Field(default_factory=dict, exclude=True)


class EventCandidate(CandidateBase):
    kind: Literal[CandidateKind.EVENT] = CandidateKind.EVENT
    external_id: str | None = None
    title: str = Field(min_length=1)
    summary: str | None = None
    category: str | None = None
    observed_at: AwareDatetime


class ContentCandidate(CandidateBase):
    kind: Literal[CandidateKind.CONTENT] = CandidateKind.CONTENT
    platform_content_id: str = Field(min_length=1)
    content_type: ContentType
    title: str | None = None
    description: str | None = None
    author_external_id: str | None = None
    published_at: AwareDatetime | None = None
    interaction_metrics: dict[str, int | float | None] = Field(default_factory=dict)


class AccountCandidate(CandidateBase):
    kind: Literal[CandidateKind.ACCOUNT] = CandidateKind.ACCOUNT
    platform_account_id: str = Field(min_length=1)
    display_name: str | None = None
    profile_url: str | None = None


Candidate = Annotated[
    EventCandidate | ContentCandidate | AccountCandidate,
    Field(discriminator="kind"),
]


class ProviderResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    envelope: ProviderEnvelope
    candidates: list[Candidate] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
