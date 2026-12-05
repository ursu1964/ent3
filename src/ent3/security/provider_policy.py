"""Model-provider, data-classification and tool-execution allow policies."""

from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from ent3.security.decisions import DenialReason


class ProviderKind(StrEnum):
    LOCAL_OLLAMA = "local_ollama"
    EXTERNAL = "external"


class DataClass(StrEnum):
    SYNTHETIC = "synthetic"
    APPROVED_NON_SENSITIVE = "approved_non_sensitive"
    SENSITIVE = "sensitive"
    UNKNOWN = "unknown"


class ProviderRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    data_class: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    data_approval_id: str | None = None


class ProviderDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    allowed: bool
    denial_reason: DenialReason | None = None


class DataApprovalVerifier(Protocol):
    """Verify an explicit data-class approval for the exact provider request scope."""

    def is_approved(self, request: ProviderRequest) -> bool:
        """Return true only for a current authorization covering this data/request."""


class ProviderPolicy:
    """Permit only explicitly listed local Ollama models and approved dev data."""

    def __init__(
        self,
        *,
        allowed_ollama_models: frozenset[str] = frozenset(),
        data_approval_verifier: DataApprovalVerifier | None = None,
    ) -> None:
        self._models = allowed_ollama_models
        self._data_approval_verifier = data_approval_verifier

    def evaluate(self, request: ProviderRequest) -> ProviderDecision:
        if request.provider != ProviderKind.LOCAL_OLLAMA.value:
            return ProviderDecision(allowed=False, denial_reason=DenialReason.PROVIDER_DISALLOWED)
        if request.model_id not in self._models:
            return ProviderDecision(allowed=False, denial_reason=DenialReason.MODEL_DISALLOWED)
        if request.data_class == DataClass.SYNTHETIC.value:
            return ProviderDecision(allowed=True)
        if request.data_class == DataClass.APPROVED_NON_SENSITIVE.value:
            try:
                approved = (
                    bool(request.data_approval_id)
                    and self._data_approval_verifier is not None
                    and self._data_approval_verifier.is_approved(request)
                )
            except Exception:
                approved = False
            if not approved:
                return ProviderDecision(
                    allowed=False,
                    denial_reason=DenialReason.DATA_CLASS_DISALLOWED,
                )
            return ProviderDecision(allowed=True)
        if request.data_class not in {item.value for item in DataClass}:
            return ProviderDecision(allowed=False, denial_reason=DenialReason.DATA_CLASS_DISALLOWED)
        return ProviderDecision(allowed=False, denial_reason=DenialReason.DATA_CLASS_DISALLOWED)


class ToolExecutionPolicy(Protocol):
    """Contract for tools; untrusted execution stays disabled pending isolation acceptance."""

    def permits_untrusted_execution(self) -> bool:
        """Return true only after a separately approved isolation gate has passed."""


class DisabledToolExecutionPolicy:
    def permits_untrusted_execution(self) -> bool:
        return False
