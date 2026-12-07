from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from ent3.persistence.recovery import RecoveryTransition
from ent3.persistence.recovery_authority import RecoveryDocument
from ent3.persistence.recovery_database import PostgresRecoveryServiceAdapter
from ent3.security.actions import Action
from ent3.security.approvals import ApprovalConsumptionOutcome, ApprovalScope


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


def test_approval_consumption_remains_fail_closed_independent_of_socket_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Authority:
        test_only = False

        def __init__(self) -> None:
            self.validation_calls = 0

        def validate_current_state(self) -> RecoveryDocument:
            self.validation_calls += 1
            raise RuntimeError("anchor or database recovery state unavailable")

    class IdentityTrust:
        test_only = False

    class Rows:
        def one_or_none(self) -> dict[str, object]:
            return {"restore_epoch": uuid4()}

    class Mappings:
        def mappings(self) -> Rows:
            return Rows()

    class Session:
        def __enter__(self) -> Session:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def in_transaction(self) -> bool:
            return True

        def execute(self, _statement: object) -> Mappings:
            return Mappings()

        def rollback(self) -> None:
            pass

    authority = Authority()
    adapter = PostgresRecoveryServiceAdapter(
        session_factory=Session,  # type: ignore[arg-type]
        recovery_authority=authority,
        identity_trust=IdentityTrust(),  # type: ignore[arg-type]
        identity_audience="test-audience",
    )
    # This unit isolates the state-validation boundary; the adapter still invokes its own
    # recovery authority and maps any unavailable proof to RECOVERY_BLOCKED.
    monkeypatch.setattr(adapter, "require_runtime", lambda: None)
    result = adapter.consume(
        approval_id="approval-test",
        scope=ApprovalScope(
            requested_by="requester-test",
            tenant_id="tenant-test",
            project_id="project-test",
            task_id="00000000-0000-0000-0000-000000000001",
            execution_id="00000000-0000-0000-0000-000000000002",
            action_attempt_id="00000000-0000-0000-0000-000000000003",
            action=Action.DOCUMENT_READ,
            resource_id="resource-test",
            policy_version="policy-test",
        ),
        identity_evidence=b"unused because recovery verification fails first",
        expected_revision=None,
    )
    assert result.outcome is ApprovalConsumptionOutcome.RECOVERY_BLOCKED
    assert authority.validation_calls == 1
