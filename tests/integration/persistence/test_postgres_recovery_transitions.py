"""Controlled recovery lifecycle integration against an isolated PostgreSQL database."""

from __future__ import annotations

import base64
import hashlib
import os
import queue
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ent3.persistence.config import DatabaseSettings, make_session_factory
from ent3.persistence.generation_anchor import GenerationAnchor, LedgerRecord
from ent3.persistence.recovery import RecoveryTransition
from ent3.persistence.recovery_authority import (
    OwnerAuthorizationEvidence,
    RecoveryAuthority,
    RecoveryAuthorityError,
    RecoveryDocument,
    TransitionProposal,
)
from ent3.persistence.recovery_database import (
    PostgresRecoveryTransitionAdapter,
    RecoveryDatabaseError,
    RecoveryTransitionCoordinator,
)

_HOST = os.environ.get("ENT3_RECOVERY_TEST_DB_HOST", "127.0.0.1")
_PORT = int(os.environ.get("ENT3_RECOVERY_TEST_DB_PORT", "55432"))
_DATABASE = os.environ.get("ENT3_RECOVERY_TRANSITION_TEST_DB_NAME", "")
_SERVICE_PASSWORD = Path(os.environ.get("ENT3_RECOVERY_TEST_DB_PASSWORD_FILE", "/nonexistent"))
_BOOTSTRAP_PASSWORD = Path(
    os.environ.get("ENT3_RECOVERY_TEST_BOOTSTRAP_DB_PASSWORD_FILE", "/nonexistent")
)
_APP_PASSWORD = Path(
    os.environ.get("ENT3_RECOVERY_TEST_APP_DB_PASSWORD_FILE", "/nonexistent")
)

pytestmark = pytest.mark.skipif(
    not _DATABASE or _DATABASE in {"ent3_dev", "ent3_test"} or not _SERVICE_PASSWORD.is_file(),
    reason="isolated recovery transition PostgreSQL credentials are not configured",
)


class SignedOwnerAuthorization:
    test_only = True

    def __init__(self, *, key_id: str, private_key: Ed25519PrivateKey) -> None:
        self.key_id = key_id
        self.private_key = private_key

    def authorize(
        self,
        proposal: TransitionProposal,
        request_digest: str,
        *,
        current_epoch: UUID | None,
        current_generation: int,
        recovery_evidence_digest: str,
        evidence: OwnerAuthorizationEvidence | None,
    ) -> OwnerAuthorizationEvidence:
        del evidence
        now = datetime.now(UTC)
        evidence = OwnerAuthorizationEvidence(
            authorization_ref=f"owner-auth:{proposal.transition_id}",
            transition_id=proposal.transition_id,
            transition=proposal.transition,
            current_epoch=current_epoch,
            current_generation=current_generation,
            recovery_evidence_digest=recovery_evidence_digest,
            request_digest=request_digest,
            actor_id=proposal.actor_id,
            authorized_at=now - timedelta(seconds=1),
            expires_at=now + timedelta(minutes=4),
            key_id=self.key_id,
            signature="A" * 86,
        )
        signature = (
            base64.urlsafe_b64encode(self.private_key.sign(evidence.signed_payload()))
            .rstrip(b"=")
            .decode("ascii")
        )
        return evidence.model_copy(update={"signature": signature})


class TransitionFixture:
    def __init__(self, *, tmp_path: Path) -> None:
        self.authority_id = f"synthetic-recovery:{uuid4()}"
        self.actor_id = f"recovery-owner:{uuid4()}"
        self.database = _database_adapter()
        self.anchor_dir = tmp_path / "anchor"
        self.anchor_dir.mkdir()
        self.anchor = GenerationAnchor(self.anchor_dir, self.authority_id)
        self.recovery_key = Ed25519PrivateKey.generate()
        self.owner_key = Ed25519PrivateKey.generate()
        self.owner_key_id = "synthetic-owner-key"
        state_dir = tmp_path / "state"
        state_dir.mkdir()
        self.authority = RecoveryAuthority(
            authority_id=self.authority_id,
            key_id="synthetic-recovery-key",
            state_path=state_dir / "state.json",
            private_key=self.recovery_key,
            public_key=self.recovery_key.public_key(),
            anchor=self.anchor,
            owner_authorization=SignedOwnerAuthorization(
                key_id=self.owner_key_id, private_key=self.owner_key
            ),
            owner_public_keys={self.owner_key_id: self.owner_key.public_key()},
            database=self.database,
        )
        self.coordinator = RecoveryTransitionCoordinator(
            database=self.database, authority=self.authority
        )
        self.actor_id = _seed_actor(self.actor_id)

    def proposal(
        self,
        transition: RecoveryTransition,
        epoch_id: UUID,
        *,
        previous_epoch_id: UUID | None = None,
    ) -> TransitionProposal:
        return TransitionProposal(
            transition=transition,
            epoch_id=epoch_id,
            previous_epoch_id=previous_epoch_id,
            actor_id=self.actor_id,
            backup_id=f"synthetic-backup:{uuid4()}",
            lifetime_seconds=3600,
        )

    def latest(self) -> tuple[RecoveryDocument, LedgerRecord]:
        return self.authority.latest_anchored_transition()


def _settings(*, user: str, password_file: Path) -> DatabaseSettings:
    return DatabaseSettings(
        host=_HOST,
        port=_PORT,
        database=_DATABASE,
        username=user,
        password_file=password_file,
        pool_size=2,
        max_overflow=1,
    )


def _database_adapter() -> PostgresRecoveryTransitionAdapter:
    settings = _settings(user="ent3_recovery_service", password_file=_SERVICE_PASSWORD)
    return PostgresRecoveryTransitionAdapter(make_session_factory(settings.make_engine()))


def _connect(role: str, *, application_name: str | None = None) -> psycopg.Connection:
    passwords = {
        "ent3_bootstrap": _BOOTSTRAP_PASSWORD,
        "ent3_app": _APP_PASSWORD,
        "ent3_recovery_service": _SERVICE_PASSWORD,
    }
    return psycopg.connect(
        host=_HOST,
        port=_PORT,
        dbname=_DATABASE,
        user=role,
        password=passwords[role].read_text(encoding="utf-8").rstrip("\r\n"),
        connect_timeout=5,
        application_name=application_name,
    )


@pytest.fixture(autouse=True)
def _empty_synthetic_database() -> None:
    with _connect("ent3_bootstrap", application_name="p4-transition-cleanup") as connection:
        connection.execute(
            "TRUNCATE ent3.tenants, ent3.restore_epochs, ent3.recovery_transition_records CASCADE"
        )


def _seed_actor(actor_id: str) -> str:
    now = datetime.now(UTC)
    with _connect("ent3_bootstrap") as connection:
        connection.execute(
            "INSERT INTO ent3.principals "
            "(principal_id, kind, issuer, subject_digest, identity_source, source_revision, "
            "last_verified_at, valid_until, identity_revision, source_state, created_at) "
            "VALUES (%s, 'human', 'synthetic-recovery-owner', %s, 'synthetic-test', '1', "
            "%s, %s, 1, 'available', %s)",
            (
                actor_id,
                hashlib.sha256(actor_id.encode()).digest(),
                now,
                now + timedelta(days=1),
                now,
            ),
        )
    return actor_id


def _seed_approval(epoch_id: UUID, actor_id: str) -> dict[str, object]:
    now = datetime.now(UTC)
    tenant_id, project_id, task_id, execution_id, attempt_id = (uuid4() for _ in range(5))
    requester_id, approver_id = f"requester:{uuid4()}", f"approver:{uuid4()}"
    approval_pk, authority_id = uuid4(), uuid4()
    approval_id = f"approval:{uuid4()}"
    resource_id, policy_version = f"resource:{uuid4()}", "transition-test-v1"
    idempotency_key = f"idempotency:{uuid4()}"
    digest = hashlib.sha256(f"request:{approval_id}".encode()).digest()
    with _connect("ent3_bootstrap") as connection:
        connection.execute(
            "INSERT INTO ent3.tenants VALUES (%s,%s,%s,0)",
            (tenant_id, f"transition-test:{tenant_id}", now),
        )
        connection.execute(
            "INSERT INTO ent3.projects VALUES (%s,%s,%s,%s,0)",
            (project_id, tenant_id, f"transition-test:{project_id}", now),
        )
        for principal_id in (requester_id, approver_id):
            connection.execute(
                "INSERT INTO ent3.principals "
                "(principal_id, kind, issuer, subject_digest, identity_source, source_revision, "
                "last_verified_at, valid_until, identity_revision, source_state, created_at) "
                "VALUES (%s,'human','synthetic-transition-test',%s,'synthetic-test','1',%s,%s,1,"
                "'available',%s)",
                (
                    principal_id,
                    hashlib.sha256(principal_id.encode()).digest(),
                    now,
                    now + timedelta(days=1),
                    now,
                ),
            )
            connection.execute(
                "INSERT INTO ent3.principal_memberships VALUES (%s,%s,%s,'active',%s,NULL,1)",
                (tenant_id, project_id, principal_id, now),
            )
        connection.execute(
            "INSERT INTO ent3.policy_versions VALUES (%s,%s,%s,%s,%s,NULL,%s)",
            (tenant_id, project_id, policy_version, bytes(32), now - timedelta(minutes=1), now),
        )
        connection.execute(
            "INSERT INTO ent3.tasks "
            "(task_id,tenant_id,project_id,submitter_id,idempotency_key,submission_digest,"
            "state,row_version,classification,created_at,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,'submitted',0,'internal',%s,%s)",
            (
                task_id,
                tenant_id,
                project_id,
                requester_id,
                f"task:{task_id}",
                digest,
                now,
                now,
            ),
        )
        connection.execute(
            "INSERT INTO ent3.executions "
            "(execution_id,tenant_id,project_id,task_id,attempt_no,state,row_version,"
            "policy_version) "
            "VALUES (%s,%s,%s,%s,1,'created',0,%s)",
            (execution_id, tenant_id, project_id, task_id, policy_version),
        )
        connection.execute(
            "INSERT INTO ent3.action_attempts "
            "(action_attempt_id,tenant_id,project_id,task_id,execution_id,attempt_no,principal_id,"
            "action_code,resource_id,policy_version,request_digest,idempotency_key,state,row_version,"
            "created_at) VALUES (%s,%s,%s,%s,%s,1,%s,'document.read',%s,%s,%s,%s,'proposed',0,%s)",
            (
                attempt_id,
                tenant_id,
                project_id,
                task_id,
                execution_id,
                requester_id,
                resource_id,
                policy_version,
                digest,
                idempotency_key,
                now,
            ),
        )
        connection.execute(
            "INSERT INTO ent3.approver_authority "
            "(authority_id,tenant_id,project_id,principal_id,action,resource_id,grant_revision,"
            "source_revision,last_verified_at,valid_until,valid_from,source_state) "
            "VALUES (%s,%s,%s,%s,'document.read',%s,1,'1',%s,%s,%s,'available')",
            (
                authority_id,
                tenant_id,
                project_id,
                approver_id,
                resource_id,
                now,
                now + timedelta(days=1),
                now - timedelta(minutes=1),
            ),
        )
        connection.execute(
            "INSERT INTO ent3.approvals "
            "(approval_pk,approval_id,tenant_id,project_id,task_id,execution_id,action_attempt_id,"
            "issued_restore_epoch,requested_by,approver_id,authority_id,action,resource_id,"
            "policy_version,scope_digest,status,expires_at,remaining_uses,revision,created_at,"
            "updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'document.read',%s,%s,%s,"
            "'approved',%s,1,4,%s,%s)",
            (
                approval_pk,
                approval_id,
                tenant_id,
                project_id,
                task_id,
                execution_id,
                attempt_id,
                epoch_id,
                requester_id,
                approver_id,
                authority_id,
                resource_id,
                policy_version,
                digest,
                now + timedelta(hours=1),
                now,
                now,
            ),
        )
    return {
        "tenant_id": tenant_id,
        "project_id": project_id,
        "task_id": task_id,
        "execution_id": execution_id,
        "attempt_id": attempt_id,
        "requester_id": requester_id,
        "approval_pk": approval_pk,
        "approval_id": approval_id,
        "resource_id": resource_id,
        "policy_version": policy_version,
        "idempotency_key": idempotency_key,
        "digest": digest,
    }


def _consume(connection: psycopg.Connection, case: dict[str, object]) -> tuple[object, ...]:
    connection.execute(
        "SELECT set_config('ent3.tenant_id',%s,true), set_config('ent3.project_id',%s,true)",
        (str(case["tenant_id"]), str(case["project_id"])),
    )
    connection.execute("SELECT * FROM ent3.lock_recovery_state()").fetchone()
    return cast(
        tuple[object, ...],
        connection.execute(
            "SELECT outcome,consumption_id FROM ent3.consume_approval(%s,%s,%s,%s,%s,"
            "'document.read',%s,%s,%s,%s,%s,%s)",
            (
                case["approval_id"],
                case["task_id"],
                case["execution_id"],
                case["attempt_id"],
                case["requester_id"],
                case["resource_id"],
                case["policy_version"],
                case["idempotency_key"],
                case["digest"],
                f"transition-race:{uuid4()}",
                4,
            ),
        ).fetchone(),
    )


def _race_proposal(fixture: TransitionFixture, epoch_id: UUID) -> TransitionProposal:
    document, _ = fixture.latest()
    return fixture.proposal(
        RecoveryTransition.DEACTIVATE,
        epoch_id,
        previous_epoch_id=document.previous_epoch_id,
    )


def _wait_for_lock(application_name: str) -> None:
    deadline = time.monotonic() + 5
    with _connect("ent3_bootstrap") as connection:
        while time.monotonic() < deadline:
            row = connection.execute(
                "SELECT wait_event_type FROM pg_catalog.pg_stat_activity WHERE application_name=%s",
                (application_name,),
            ).fetchone()
            if row is not None and row[0] == "Lock":
                return
            time.sleep(0.02)
    raise AssertionError(f"connection {application_name} did not wait for recovery lock")


def _activate_initial_epoch(fixture: TransitionFixture) -> UUID:
    epoch = uuid4()
    prepared = fixture.coordinator.transition(fixture.proposal(RecoveryTransition.PREPARE, epoch))
    fixture.coordinator.verify_prepared_transition(prepared.transition_id)
    activated = fixture.coordinator.transition(fixture.proposal(RecoveryTransition.ACTIVATE, epoch))
    assert activated.active
    return epoch


def test_full_epoch_rotation_audit_rollback_and_restart(tmp_path: Path) -> None:
    fixture = TransitionFixture(tmp_path=tmp_path)
    epoch = uuid4()
    prepared = fixture.coordinator.transition(fixture.proposal(RecoveryTransition.PREPARE, epoch))
    assert (prepared.generation, prepared.active) == (1, False)
    with pytest.raises(RecoveryDatabaseError, match="verification"):
        fixture.coordinator.transition(fixture.proposal(RecoveryTransition.ACTIVATE, epoch))
    assert fixture.anchor.head().generation == 1
    verified_at = fixture.coordinator.verify_prepared_transition(prepared.transition_id)
    assert verified_at.tzinfo is not None
    active = fixture.coordinator.transition(fixture.proposal(RecoveryTransition.ACTIVATE, epoch))
    assert (active.generation, active.active) == (2, True)
    case = _seed_approval(epoch, fixture.actor_id)

    deactivate = _race_proposal(fixture, epoch)
    with _connect("ent3_bootstrap") as connection:
        connection.execute(
            """CREATE FUNCTION ent3.test_fail_recovery_audit() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN
              IF NEW.schema_name = 'ent3.recovery-transition' THEN
                RAISE EXCEPTION 'synthetic recovery audit failure';
              END IF;
              RETURN NEW;
            END $$"""
        )
        connection.execute(
            "CREATE TRIGGER test_fail_recovery_audit BEFORE INSERT ON ent3.security_audit_events "
            "FOR EACH ROW EXECUTE FUNCTION ent3.test_fail_recovery_audit()"
        )
    with pytest.raises(RecoveryDatabaseError, match="failed closed"):
        fixture.coordinator.transition(deactivate)
    anchored_inactive, anchored_record = fixture.latest()
    assert anchored_inactive.active is False
    assert anchored_record.generation == 3
    with pytest.raises(RecoveryAuthorityError):
        fixture.authority.validate_current_state()
    with _connect("ent3_bootstrap") as connection:
        assert connection.execute(
            "SELECT authority_generation,authority_active FROM ent3.restore_epochs "
            "WHERE current IS TRUE"
        ).fetchone() == (2, True)
        assert connection.execute(
            "SELECT status,revision,remaining_uses FROM ent3.approvals WHERE approval_pk=%s",
            (case["approval_pk"],),
        ).fetchone() == ("approved", 4, 1)
        connection.execute("DROP TRIGGER test_fail_recovery_audit ON ent3.security_audit_events")
        connection.execute("DROP FUNCTION ent3.test_fail_recovery_audit()")
    reconciled = fixture.coordinator.transition(deactivate)
    assert (reconciled.generation, reconciled.active) == (3, False)

    rotated_epoch = uuid4()
    rotated = fixture.coordinator.transition(
        fixture.proposal(
            RecoveryTransition.ROTATE_EPOCH,
            rotated_epoch,
            previous_epoch_id=epoch,
        )
    )
    assert (rotated.generation, rotated.active, rotated.invalidated_approvals) == (4, False, 1)
    with _connect("ent3_bootstrap") as connection:
        approval = connection.execute(
            "SELECT status,revision,remaining_uses FROM ent3.approvals WHERE approval_pk=%s",
            (case["approval_pk"],),
        ).fetchone()
        assert approval == ("revoked", 5, 0)
        assert connection.execute(
            "SELECT terminal_state,restore_epoch FROM ent3.approval_replay_tombstones "
            "WHERE approval_id=%s",
            (case["approval_id"],),
        ).fetchone() == ("revoked", epoch)
        assert connection.execute(
            "SELECT new_status,actor_id,reason_code FROM ent3.approval_transitions "
            "WHERE approval_pk=%s ORDER BY revision DESC LIMIT 1",
            (case["approval_pk"],),
        ).fetchone() == ("revoked", fixture.actor_id, "recovery_epoch_rotated")
    fixture.coordinator.verify_prepared_transition(rotated.transition_id)
    activated = fixture.coordinator.transition(
        fixture.proposal(
            RecoveryTransition.ACTIVATE,
            rotated_epoch,
            previous_epoch_id=epoch,
        )
    )
    assert (activated.generation, activated.active) == (5, True)

    restarted_anchor = GenerationAnchor(fixture.anchor_dir, fixture.authority_id)
    restarted_authority = RecoveryAuthority(
        authority_id=fixture.authority_id,
        key_id="synthetic-recovery-key",
        state_path=tmp_path / "state" / "state.json",
        private_key=fixture.recovery_key,
        public_key=fixture.recovery_key.public_key(),
        anchor=restarted_anchor,
        owner_authorization=SignedOwnerAuthorization(
            key_id=fixture.owner_key_id, private_key=fixture.owner_key
        ),
        owner_public_keys={fixture.owner_key_id: fixture.owner_key.public_key()},
        database=fixture.database,
    )
    assert restarted_authority.validate_current_state().generation == 5
    with _connect("ent3_bootstrap") as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM ent3.security_audit_events WHERE "
                "schema_name IN ('ent3.recovery-transition','ent3.recovery-verification')"
            ).fetchone()[0]
            == 7
        )


def test_recovery_transition_function_grants_and_generation_replay(tmp_path: Path) -> None:
    fixture = TransitionFixture(tmp_path=tmp_path)
    epoch = _activate_initial_epoch(fixture)
    document, _record = fixture.latest()
    with _connect("ent3_bootstrap") as bootstrap:
        assert bootstrap.execute(
            "SELECT has_function_privilege('ent3_app', "
            "'ent3.record_recovery_transition(uuid,bytea,bytea)','EXECUTE'), "
            "has_function_privilege('public', "
            "'ent3.apply_recovery_transition(uuid)','EXECUTE')"
        ).fetchone() == (False, False)
    with _connect("ent3_app") as app, pytest.raises(psycopg.errors.InsufficientPrivilege):
        app.execute(
            "SELECT * FROM ent3.record_recovery_transition(%s,%s,%s)",
            (uuid4(), document.encoded(), bytes(32)),
        )
    stale = document.model_copy(update={"generation": 1})
    with _connect("ent3_recovery_service") as service, service.transaction():
        with pytest.raises(psycopg.Error):
            service.execute(
                "SELECT * FROM ent3.record_recovery_transition(%s,%s,%s)",
                (uuid4(), stale.encoded(), bytes(32)),
            )
    # A duplicated generation is rejected even when the transition identifier differs.
    now = datetime.now(UTC)
    generation_six = fixture.authority._sign(  # type: ignore[attr-defined]
        RecoveryDocument.model_validate(
            {
                "format_version": 1,
                "authority_id": fixture.authority_id,
                "epoch_id": epoch,
                "previous_epoch_id": None,
                "generation": 3,
                "active": False,
                "transition": RecoveryTransition.DEACTIVATE,
                "actor_id": fixture.actor_id,
                "backup_id": f"synthetic-backup:{uuid4()}",
                "authorization_ref": f"owner-auth:{uuid4()}",
                "issued_at": now,
                "expires_at": now + timedelta(minutes=20),
                "key_id": "synthetic-recovery-key",
                "signature": "A" * 86,
            }
        )
    )
    with _connect("ent3_recovery_service") as service:
        with service.transaction():
            service.execute(
                "SELECT * FROM ent3.record_recovery_transition(%s,%s,%s)",
                (uuid4(), generation_six.encoded(), bytes.fromhex("1" * 64)),
            )
        with pytest.raises(psycopg.errors.UniqueViolation):
            with service.transaction():
                service.execute(
                    "SELECT * FROM ent3.record_recovery_transition(%s,%s,%s)",
                    (uuid4(), generation_six.encoded(), bytes.fromhex("2" * 64)),
                )


def test_recovery_deactivation_wins_race_against_consumption(tmp_path: Path) -> None:
    fixture = TransitionFixture(tmp_path=tmp_path)
    epoch = _activate_initial_epoch(fixture)
    case = _seed_approval(epoch, fixture.actor_id)
    proposal = _race_proposal(fixture, epoch)
    completed: queue.Queue[object] = queue.Queue()
    thread = threading.Thread(
        target=lambda: _run_transition(fixture.coordinator, proposal, completed), daemon=True
    )
    with _connect("ent3_bootstrap") as bootstrap:
        bootstrap.execute(
            """CREATE FUNCTION ent3.test_delay_recovery_audit() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog AS $$
            BEGIN
              IF NEW.schema_name = 'ent3.recovery-transition' THEN PERFORM pg_sleep(0.7); END IF;
              RETURN NEW;
            END $$"""
        )
        bootstrap.execute(
            "CREATE TRIGGER test_delay_recovery_audit BEFORE INSERT ON ent3.security_audit_events "
            "FOR EACH ROW EXECUTE FUNCTION ent3.test_delay_recovery_audit()"
        )
    thread.start()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if fixture.anchor.head().generation == 3:
            break
        time.sleep(0.01)
    assert fixture.anchor.head().generation == 3
    result: queue.Queue[tuple[object, ...] | BaseException] = queue.Queue()

    def consume_waiter() -> None:
        try:
            with _connect(
                "ent3_recovery_service", application_name="p4-consume-waits-for-revoke"
            ) as c:
                with c.transaction():
                    result.put(_consume(c, case))
        except BaseException as exc:
            result.put(exc)

    consumer = threading.Thread(target=consume_waiter, daemon=True)
    consumer.start()
    _wait_for_lock("p4-consume-waits-for-revoke")
    thread.join(timeout=5)
    consumer.join(timeout=5)
    with _connect("ent3_bootstrap") as bootstrap:
        bootstrap.execute("DROP TRIGGER test_delay_recovery_audit ON ent3.security_audit_events")
        bootstrap.execute("DROP FUNCTION ent3.test_delay_recovery_audit()")
    transition_result = completed.get_nowait()
    assert isinstance(transition_result, object)
    consume_result = result.get_nowait()
    if isinstance(consume_result, BaseException):
        raise consume_result
    assert consume_result[0] == "recovery_blocked"
    with _connect("ent3_bootstrap") as bootstrap:
        assert (
            bootstrap.execute(
                "SELECT count(*) FROM ent3.approval_consumptions WHERE approval_pk=%s",
                (case["approval_pk"],),
            ).fetchone()[0]
            == 0
        )
        assert (
            bootstrap.execute(
                "SELECT status FROM ent3.approvals WHERE approval_pk=%s",
                (case["approval_pk"],),
            ).fetchone()[0]
            == "approved"
        )


def _run_transition(
    coordinator: RecoveryTransitionCoordinator,
    proposal: TransitionProposal,
    result: queue.Queue[object],
) -> None:
    try:
        result.put(coordinator.transition(proposal))
    except BaseException as exc:
        result.put(exc)
