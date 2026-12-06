from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from ent3.persistence.recovery import (
    RecoveryFailure,
    RecoveryState,
    RecoveryTransition,
    RecoveryVerification,
    require_runtime_provider,
    validate_recovery_state,
)

NOW = datetime(2026, 12, 5, tzinfo=UTC)
EPOCH = UUID("00000000-0000-0000-0000-000000000101")


class SyntheticAuthority:
    test_only = True

    def __init__(self, state: RecoveryState | None, *, verified: bool = True) -> None:
        self.state = state
        self.verified = verified

    def load(self) -> RecoveryState | None:
        return self.state

    def verify(self, state: RecoveryState) -> RecoveryVerification:
        return RecoveryVerification(
            verified=self.verified,
            authority_id=state.authority_id,
            generation=state.generation,
            transition_authorized=True,
        )


def state(**updates: object) -> RecoveryState:
    values: dict[str, object] = {
        "format_version": 1,
        "authority_id": "isolated-test-authority",
        "epoch_id": EPOCH,
        "generation": 3,
        "active": True,
        "transition": RecoveryTransition.ACTIVATE,
        "actor_id": "test-operator",
        "backup_id": "backup-test-1",
        "issued_at": NOW - timedelta(minutes=1),
        "expires_at": NOW + timedelta(minutes=1),
        "signature": "a" * 96,
    }
    values.update(updates)
    return RecoveryState.model_validate(values)


def test_missing_state_fails_closed() -> None:
    result = validate_recovery_state(
        SyntheticAuthority(None), database_epoch_id=EPOCH, highest_seen_generation=3, now=NOW
    )
    assert result.failure is RecoveryFailure.MISSING


def test_invalid_signature_evidence_fails_closed() -> None:
    result = validate_recovery_state(
        SyntheticAuthority(state(), verified=False),
        database_epoch_id=EPOCH,
        highest_seen_generation=3,
        now=NOW,
    )
    assert result.failure is RecoveryFailure.INVALID_EVIDENCE


def test_epoch_mismatch_fails_closed() -> None:
    result = validate_recovery_state(
        SyntheticAuthority(state()),
        database_epoch_id=UUID("00000000-0000-0000-0000-000000000102"),
        highest_seen_generation=3,
        now=NOW,
    )
    assert result.failure is RecoveryFailure.EPOCH_MISMATCH


def test_inactive_state_fails_closed() -> None:
    result = validate_recovery_state(
        SyntheticAuthority(state(active=False)),
        database_epoch_id=EPOCH,
        highest_seen_generation=3,
        now=NOW,
    )
    assert result.failure is RecoveryFailure.INACTIVE


def test_unauthorized_activation_fails_closed() -> None:
    class UnauthorizedAuthority(SyntheticAuthority):
        def verify(self, recovery_state: RecoveryState) -> RecoveryVerification:
            return RecoveryVerification(
                verified=True,
                authority_id=recovery_state.authority_id,
                generation=recovery_state.generation,
                transition_authorized=False,
            )

    result = validate_recovery_state(
        UnauthorizedAuthority(state()),
        database_epoch_id=EPOCH,
        highest_seen_generation=3,
        now=NOW,
    )
    assert result.failure is RecoveryFailure.UNAUTHORIZED_ACTIVATION


def test_stale_and_rolled_back_generation_fail_closed() -> None:
    stale = validate_recovery_state(
        SyntheticAuthority(state(expires_at=NOW)),
        database_epoch_id=EPOCH,
        highest_seen_generation=3,
        now=NOW,
    )
    rolled_back = validate_recovery_state(
        SyntheticAuthority(state(generation=2)),
        database_epoch_id=EPOCH,
        highest_seen_generation=3,
        now=NOW,
    )
    assert stale.failure is RecoveryFailure.STALE
    assert rolled_back.failure is RecoveryFailure.ROLLED_BACK_GENERATION


def test_valid_synthetic_state_and_runtime_rejection() -> None:
    provider = SyntheticAuthority(state())
    result = validate_recovery_state(
        provider, database_epoch_id=EPOCH, highest_seen_generation=3, now=NOW
    )
    assert result.allowed
    with pytest.raises(PermissionError, match="test-only"):
        require_runtime_provider(provider)


def test_malformed_state_is_rejected_by_schema() -> None:
    with pytest.raises(ValueError):
        RecoveryState.model_validate({"format_version": 1})
