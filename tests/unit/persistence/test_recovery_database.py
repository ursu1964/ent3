from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from ent3.persistence.recovery import RecoveryTransition
from ent3.persistence.recovery_authority import RecoveryDocument
from ent3.persistence.recovery_database import PostgresRecoveryServiceAdapter


def document() -> RecoveryDocument:
    return RecoveryDocument(
        format_version=1,
        authority_id="test-recovery",
        epoch_id=uuid4(),
        previous_epoch_id=None,
        generation=7,
        active=True,
        transition=RecoveryTransition.ACTIVATE,
        actor_id="test-owner",
        backup_id="test-backup",
        authorization_ref="test-auth",
        issued_at=datetime(2026, 12, 5, 12, tzinfo=UTC),
        expires_at=datetime(2026, 12, 5, 12, 5, tzinfo=UTC),
        key_id="test-key",
        signature="A" * 86,
    )


def locked_state(state: RecoveryDocument) -> dict[str, object]:
    return {
        "restore_epoch": state.epoch_id,
        "authority_generation": state.generation,
        "authority_state_digest": hashlib.sha256(state.encoded()).digest(),
        "authority_active": True,
        "authorization_expires_at": state.expires_at,
    }


def test_locked_database_state_must_match_signed_authority_state() -> None:
    state = document()
    now = state.issued_at + timedelta(seconds=1)
    assert PostgresRecoveryServiceAdapter._matches_locked_state(locked_state(state), state, now)

    for field, value in (
        ("restore_epoch", uuid4()),
        ("authority_generation", state.generation - 1),
        ("authority_state_digest", bytes(32)),
        ("authority_active", False),
        ("authorization_expires_at", state.expires_at - timedelta(seconds=1)),
    ):
        stale = locked_state(state)
        stale[field] = value
        assert not PostgresRecoveryServiceAdapter._matches_locked_state(stale, state, now)


def test_expired_or_future_signed_state_is_rejected_against_database_time() -> None:
    state = document()
    assert not PostgresRecoveryServiceAdapter._matches_locked_state(
        locked_state(state), state, state.expires_at
    )
    assert not PostgresRecoveryServiceAdapter._matches_locked_state(
        locked_state(state), state, state.issued_at - timedelta(seconds=1)
    )
