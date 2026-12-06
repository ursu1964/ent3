"""Provider-neutral, fail-closed recovery-state validation contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator


class RecoveryFailure(StrEnum):
    MISSING = "missing"
    MALFORMED = "malformed"
    INVALID_EVIDENCE = "invalid_evidence"
    EPOCH_MISMATCH = "epoch_mismatch"
    INACTIVE = "inactive"
    STALE = "stale"
    ROLLED_BACK_GENERATION = "rolled_back_generation"
    UNAUTHORIZED_ACTIVATION = "unauthorized_activation"
    PROVIDER_UNAVAILABLE = "provider_unavailable"


class RecoveryTransition(StrEnum):
    PREPARE = "prepare"
    ACTIVATE = "activate"
    DEACTIVATE = "deactivate"
    ROTATE_EPOCH = "rotate_epoch"


class RecoveryState(BaseModel):
    """Signed state document supplied by an independently protected authority."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    format_version: int = Field(ge=1, le=1)
    authority_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    epoch_id: UUID
    previous_epoch_id: UUID | None = None
    generation: PositiveInt
    active: bool
    transition: RecoveryTransition
    actor_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:@-]+$")
    backup_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    issued_at: datetime
    expires_at: datetime
    signature: str = Field(min_length=80, max_length=256, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("issued_at", "expires_at")
    @classmethod
    def require_aware_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recovery timestamps must include a timezone")
        return value.astimezone(UTC)


class RecoveryVerification(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    verified: bool
    authority_id: str | None = None
    generation: int | None = None
    transition_authorized: bool = False
    failure: RecoveryFailure | None = None


class RecoveryStateProvider(Protocol):
    """Loads and verifies external state; implementations declare their trust class."""

    @property
    def test_only(self) -> bool: ...

    def load(self) -> RecoveryState | None: ...

    def verify(self, state: RecoveryState) -> RecoveryVerification: ...


class RecoveryValidation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    allowed: bool
    epoch_id: UUID | None = None
    generation: int | None = None
    failure: RecoveryFailure | None = None


def validate_recovery_state(
    provider: RecoveryStateProvider,
    *,
    database_epoch_id: UUID,
    highest_seen_generation: int,
    now: datetime | None = None,
) -> RecoveryValidation:
    """Validate state against database epoch and a separately retained generation floor."""
    instant = now or datetime.now(UTC)
    if instant.tzinfo is None or instant.utcoffset() is None:
        return RecoveryValidation(allowed=False, failure=RecoveryFailure.MALFORMED)
    try:
        state = provider.load()
    except Exception:
        return RecoveryValidation(allowed=False, failure=RecoveryFailure.PROVIDER_UNAVAILABLE)
    if state is None:
        return RecoveryValidation(allowed=False, failure=RecoveryFailure.MISSING)
    try:
        verification = provider.verify(state)
    except Exception:
        return RecoveryValidation(
            allowed=False,
            epoch_id=state.epoch_id,
            generation=state.generation,
            failure=RecoveryFailure.INVALID_EVIDENCE,
        )
    if (
        not verification.verified
        or verification.authority_id != state.authority_id
        or verification.generation != state.generation
    ):
        return RecoveryValidation(
            allowed=False,
            epoch_id=state.epoch_id,
            generation=state.generation,
            failure=RecoveryFailure.INVALID_EVIDENCE,
        )
    if not state.active:
        return RecoveryValidation(
            allowed=False,
            epoch_id=state.epoch_id,
            generation=state.generation,
            failure=RecoveryFailure.INACTIVE,
        )
    if (
        state.transition is not RecoveryTransition.ACTIVATE
        or not verification.transition_authorized
    ):
        return RecoveryValidation(
            allowed=False,
            epoch_id=state.epoch_id,
            generation=state.generation,
            failure=RecoveryFailure.UNAUTHORIZED_ACTIVATION,
        )
    if state.epoch_id != database_epoch_id:
        return RecoveryValidation(
            allowed=False,
            epoch_id=state.epoch_id,
            generation=state.generation,
            failure=RecoveryFailure.EPOCH_MISMATCH,
        )
    if state.generation < highest_seen_generation:
        return RecoveryValidation(
            allowed=False,
            epoch_id=state.epoch_id,
            generation=state.generation,
            failure=RecoveryFailure.ROLLED_BACK_GENERATION,
        )
    if state.issued_at > instant or state.expires_at <= instant:
        return RecoveryValidation(
            allowed=False,
            epoch_id=state.epoch_id,
            generation=state.generation,
            failure=RecoveryFailure.STALE,
        )
    return RecoveryValidation(allowed=True, epoch_id=state.epoch_id, generation=state.generation)


def require_runtime_provider(provider: RecoveryStateProvider) -> None:
    """Reject test authorities before a provider can be selected by an app runtime."""
    if provider.test_only:
        raise PermissionError("synthetic recovery providers are test-only")
