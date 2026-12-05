"""Explicit resource and authorization scope contracts."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from ent3.security.identifiers import CanonicalIdentifier


class ResourceType(StrEnum):
    DOCUMENT = "document"
    SOURCE_CODE = "source_code"
    MODEL = "model"
    TOOL = "tool"
    TASK = "task"
    APPROVAL = "approval"
    POLICY = "policy"
    EXTERNAL_PROVIDER = "external_provider"


class ResourceRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    resource_type: str = Field(min_length=1, max_length=64)
    resource_id: CanonicalIdentifier
    tenant_id: CanonicalIdentifier
    project_id: CanonicalIdentifier
