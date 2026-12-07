"""Atomic recovery-authorized approval consumption on a dedicated PostgreSQL database."""

from __future__ import annotations

import hashlib
import os
import queue
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from sqlalchemy import Engine

from ent3.persistence.config import DatabaseSettings, make_session_factory
from ent3.persistence.recovery_database import (
    PostgresRecoveryServiceAdapter,
    _request_digest,
)
from ent3.security.actions import Action
from ent3.security.approvals import (
    ApprovalConsumptionOutcome,
    ApprovalConsumptionResult,
    ApprovalScope,
)

_HOST = os.environ.get("ENT3_RECOVERY_TEST_DB_HOST", "127.0.0.1")
_PORT = int(os.environ.get("ENT3_RECOVERY_TEST_DB_PORT", "55432"))
_DATABASE = os.environ.get("ENT3_RECOVERY_TEST_DB_NAME", "")
_SERVICE_PASSWORD = Path(os.environ.get("ENT3_RECOVERY_TEST_DB_PASSWORD_FILE", "/nonexistent"))
_BOOTSTRAP_PASSWORD = Path(
    os.environ.get("ENT3_RECOVERY_TEST_BOOTSTRAP_DB_PASSWORD_FILE", "/nonexistent")
)
_APP_PASSWORD = Path(
    os.environ.get("ENT3_RECOVERY_TEST_APP_DB_PASSWORD_FILE", "/nonexistent")
)

pytestmark = pytest.mark.skipif(
    not _DATABASE or _DATABASE in {"ent3_dev", "ent3_test"} or not _SERVICE_PASSWORD.is_file(),
    reason="isolated recovery PostgreSQL test credentials are not configured",
)


@dataclass(frozen=True)
class ConsumptionCase:
    tenant_id: UUID
    project_id: UUID
    task_id: UUID
    execution_id: UUID
    action_attempt_id: UUID
    restore_epoch: UUID
    requester_id: str
    approver_id: str
    authority_id: UUID
    approval_pk: UUID
    approval_id: str
    resource_id: str
    policy_version: str
    idempotency_key: str
    correlation_id: str
    digest: bytes
    revision: int

    def arguments(self, **updates: object) -> tuple[object, ...]:
        values: dict[str, object] = {
            "approval_id": self.approval_id,
            "task_id": self.task_id,
            "execution_id": self.execution_id,
            "action_attempt_id": self.action_attempt_id,
            "requester_id": self.requester_id,
            "action": Action.DOCUMENT_READ.value,
            "resource_id": self.resource_id,
            "policy_version": self.policy_version,
            "idempotency_key": self.idempotency_key,
            "request_digest": self.digest,
            "correlation_id": self.correlation_id,
            "expected_revision": self.revision,
        }
        values.update(updates)
        return tuple(
            values[name]
            for name in (
                "approval_id",
                "task_id",
                "execution_id",
                "action_attempt_id",
                "requester_id",
                "action",
                "resource_id",
                "policy_version",
                "idempotency_key",
                "request_digest",
                "correlation_id",
                "expected_revision",
            )
        )


def _password(path: Path) -> str:
    return path.read_text(encoding="utf-8").rstrip("\r\n")


def _connect(role: str, *, application_name: str | None = None) -> psycopg.Connection:
    password_path = {
        "ent3_bootstrap": _BOOTSTRAP_PASSWORD,
        "ent3_app": _APP_PASSWORD,
        "ent3_recovery_service": _SERVICE_PASSWORD,
    }[role]
    return psycopg.connect(
        host=_HOST,
        port=_PORT,
        dbname=_DATABASE,
        user=role,
        password=_password(password_path),
        connect_timeout=5,
        application_name=application_name,
    )


def _seed_case(
    *,
    approval_lifetime: timedelta = timedelta(minutes=20),
    requester_lifetime: timedelta = timedelta(minutes=30),
    approver_lifetime: timedelta = timedelta(minutes=30),
    authority_lifetime: timedelta = timedelta(minutes=30),
) -> ConsumptionCase:
    now = datetime.now(UTC)
    tenant_id, project_id, task_id, execution_id, action_attempt_id = (uuid4() for _ in range(5))
    approval_pk, authority_id = uuid4(), uuid4()
    requester_id = f"issuer.test::requester-{uuid4()}"
    approver_id = f"issuer.test::approver-{uuid4()}"
    approval_id = f"approval:{uuid4()}"
    resource_id, policy_version = f"resource:{uuid4()}", "recovery-test-v1"
    idempotency_key, correlation_id = f"idem:{uuid4()}", f"corr:{uuid4()}"
    scope = ApprovalScope(
        requested_by=requester_id,
        tenant_id=str(tenant_id),
        project_id=str(project_id),
        task_id=str(task_id),
        execution_id=str(execution_id),
        action_attempt_id=str(action_attempt_id),
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        action=Action.DOCUMENT_READ,
        resource_id=resource_id,
        policy_version=policy_version,
    )
    digest = _request_digest(scope)
    requester_digest = hashlib.sha256(requester_id.encode()).digest()
    approver_digest = hashlib.sha256(approver_id.encode()).digest()

    with _connect("ent3_bootstrap") as connection:
        connection.execute(
            "INSERT INTO ent3.tenants VALUES (%s, %s, %s, 0)",
            (tenant_id, f"recovery-test:{tenant_id}", now),
        )
        connection.execute(
            "INSERT INTO ent3.projects VALUES (%s, %s, %s, %s, 0)",
            (project_id, tenant_id, f"recovery-test:{project_id}", now),
        )
        for principal_id, subject_digest, valid_until in (
            (requester_id, requester_digest, now + requester_lifetime),
            (approver_id, approver_digest, now + approver_lifetime),
        ):
            last_verified_at = min(now, valid_until - timedelta(seconds=1))
            connection.execute(
                """INSERT INTO ent3.principals
                (principal_id, kind, issuer, subject_digest, identity_source, source_revision,
                 last_verified_at, valid_until, identity_revision, source_state, created_at)
                VALUES (%s, 'human', 'issuer.test', %s, 'synthetic-isolated-test', '1',
                        %s, %s, 7, 'available', %s)""",
                (principal_id, subject_digest, last_verified_at, valid_until, now),
            )
            connection.execute(
                "INSERT INTO ent3.principal_memberships VALUES (%s,%s,%s,'active',%s,NULL,9)",
                (tenant_id, project_id, principal_id, now),
            )
        recovery_epoch = _ensure_recovery_state(connection, requester_id, now)
        connection.execute(
            "INSERT INTO ent3.policy_versions VALUES (%s,%s,%s,%s,%s,NULL,%s)",
            (tenant_id, project_id, policy_version, bytes(32), now - timedelta(minutes=1), now),
        )
        connection.execute(
            """INSERT INTO ent3.tasks
            (task_id, tenant_id, project_id, submitter_id, idempotency_key, submission_digest,
             state, row_version, classification, created_at, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,'submitted',0,'internal',%s,%s)""",
            (
                task_id,
                tenant_id,
                project_id,
                requester_id,
                f"task:{task_id}",
                requester_digest,
                now,
                now,
            ),
        )
        connection.execute(
            """INSERT INTO ent3.executions
            (execution_id, tenant_id, project_id, task_id, attempt_no, state, row_version,
             policy_version) VALUES (%s,%s,%s,%s,1,'created',0,%s)""",
            (execution_id, tenant_id, project_id, task_id, policy_version),
        )
        connection.execute(
            """INSERT INTO ent3.action_attempts
            (action_attempt_id, tenant_id, project_id, task_id, execution_id, attempt_no,
             principal_id, action_code, resource_id, policy_version, request_digest,
             idempotency_key, state, row_version, created_at)
            VALUES (%s,%s,%s,%s,%s,1,%s,'document.read',%s,%s,%s,%s,'proposed',0,%s)""",
            (
                action_attempt_id,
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
            """INSERT INTO ent3.approver_authority
            (authority_id, tenant_id, project_id, principal_id, action, resource_id,
             grant_revision, source_revision, last_verified_at, valid_until, valid_from,
             source_state)
            VALUES (%s,%s,%s,%s,'document.read',%s,13,'1',%s,%s,%s,'available')""",
            (
                authority_id,
                tenant_id,
                project_id,
                approver_id,
                resource_id,
                min(now, now + authority_lifetime - timedelta(seconds=1)),
                now + authority_lifetime,
                now - timedelta(minutes=1),
            ),
        )
        connection.execute(
            """INSERT INTO ent3.approvals
            (approval_pk, approval_id, tenant_id, project_id, task_id, execution_id,
             action_attempt_id, issued_restore_epoch, requested_by, approver_id, authority_id,
             action, resource_id, policy_version, scope_digest, status, expires_at,
             remaining_uses, revision, created_at, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'document.read',%s,%s,%s,'approved',
                    %s,1,4,%s,%s)""",
            (
                approval_pk,
                approval_id,
                tenant_id,
                project_id,
                task_id,
                execution_id,
                action_attempt_id,
                recovery_epoch,
                requester_id,
                approver_id,
                authority_id,
                resource_id,
                policy_version,
                digest,
                now + approval_lifetime,
                now,
                now,
            ),
        )
    return ConsumptionCase(
        tenant_id=tenant_id,
        project_id=project_id,
        task_id=task_id,
        execution_id=execution_id,
        action_attempt_id=action_attempt_id,
        restore_epoch=recovery_epoch,
        requester_id=requester_id,
        approver_id=approver_id,
        authority_id=authority_id,
        approval_pk=approval_pk,
        approval_id=approval_id,
        resource_id=resource_id,
        policy_version=policy_version,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        digest=digest,
        revision=4,
    )


def _ensure_recovery_state(connection: psycopg.Connection, actor_id: str, now: datetime) -> UUID:
    row = connection.execute(
        "SELECT restore_epoch FROM ent3.restore_epochs WHERE current IS TRUE"
    ).fetchone()
    if row is not None:
        connection.execute(
            "UPDATE ent3.restore_epochs SET authority_active=true, state='verified', "
            "authority_generation=11, recovery_state_digest=%s, "
            "authorization_expires_at=%s, verified_at=%s WHERE restore_epoch=%s",
            (
                hashlib.sha256(b"synthetic-active-state").digest(),
                now + timedelta(hours=1),
                now,
                row[0],
            ),
        )
        return row[0]
    epoch = uuid4()
    connection.execute(
        """INSERT INTO ent3.restore_epochs
        (restore_epoch, backup_identity_digest, authorized_actor_id, authorization_ref,
         state, current, started_at, verified_at, authority_generation,
         recovery_state_digest, authority_active, authorization_expires_at)
        VALUES (%s,%s,%s,'synthetic-isolated-test','verified',true,%s,%s,11,%s,true,%s)""",
        (
            epoch,
            bytes(32),
            actor_id,
            now,
            now,
            hashlib.sha256(b"synthetic-active-state").digest(),
            now + timedelta(hours=1),
        ),
    )
    return epoch


def _consume(
    case: ConsumptionCase,
    *,
    application_name: str | None = None,
    connection: psycopg.Connection | None = None,
    **updates: object,
) -> tuple[object, ...]:
    owns_connection = connection is None
    active_connection = connection or _connect(
        "ent3_recovery_service", application_name=application_name
    )
    try:
        with active_connection.transaction():
            active_connection.execute(
                "SELECT set_config('ent3.tenant_id', %s, true), "
                "set_config('ent3.project_id', %s, true)",
                (str(case.tenant_id), str(case.project_id)),
            )
            active_connection.execute("SELECT * FROM ent3.lock_recovery_state()").fetchone()
            return active_connection.execute(
                """SELECT outcome, consumption_id, approval_revision, approver_id, historical
                FROM ent3.consume_approval(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                case.arguments(**updates),
            ).fetchone()
    finally:
        if owns_connection:
            active_connection.close()


def _evidence(case: ConsumptionCase) -> tuple[object, ...]:
    with _connect("ent3_bootstrap") as connection:
        return connection.execute(
            """SELECT a.status, a.revision, a.remaining_uses, act.state, act.row_version,
                 (SELECT count(*) FROM ent3.approval_consumptions c
                  WHERE c.approval_pk=a.approval_pk),
                 (SELECT count(*) FROM ent3.approval_transitions t
                  WHERE t.approval_pk=a.approval_pk AND t.new_status='consumed'),
                 (SELECT count(*) FROM ent3.security_audit_events e
                  WHERE e.approval_pk=a.approval_pk AND e.outcome='ALLOW'),
                 (SELECT count(*) FROM ent3.security_audit_events e
                  JOIN ent3.approval_consumptions c ON c.decision_id=e.decision_id
                  WHERE c.approval_pk=a.approval_pk AND e.correlation_id=%s)
            FROM ent3.approvals a
            JOIN ent3.action_attempts act ON act.action_attempt_id=a.action_attempt_id
            WHERE a.approval_pk=%s""",
            (case.correlation_id, case.approval_pk),
        ).fetchone()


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
    raise AssertionError(f"connection {application_name} did not reach the lock wait")


def test_recovery_service_role_is_restricted_and_success_is_atomic() -> None:
    case = _seed_case()
    with _connect("ent3_bootstrap") as connection:
        assert connection.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolinherit, rolbypassrls "
            "FROM pg_roles WHERE rolname='ent3_recovery_service'"
        ).fetchone() == (False, False, False, False, False)
        assert connection.execute(
            """SELECT
                has_database_privilege('ent3_recovery_service', current_database(), 'CONNECT'),
                has_database_privilege('ent3_recovery_service', 'ent3_dev', 'CONNECT'),
                has_database_privilege('ent3_recovery_service', 'ent3_test', 'CONNECT'),
                pg_has_role('ent3_recovery_service', 'ent3_approval_mutator', 'MEMBER'),
                pg_has_role('ent3_recovery_service', 'ent3_recovery_ops', 'MEMBER')"""
        ).fetchone() == (True, False, False, False, False)
        assert connection.execute(
            "SELECT has_table_privilege('ent3_recovery_service', 'ent3.approvals', 'UPDATE'), "
            "has_table_privilege('ent3_recovery_service', 'ent3.approval_consumptions', 'INSERT'), "
            "has_table_privilege('ent3_recovery_service', 'ent3.security_audit_events', 'INSERT')"
        ).fetchone() == (False, False, False)
        assert connection.execute(
            """SELECT p.proname FROM pg_proc p
            JOIN pg_namespace n ON n.oid=p.pronamespace
            WHERE n.nspname='ent3'
              AND has_function_privilege('ent3_recovery_service', p.oid, 'EXECUTE')
            ORDER BY p.proname"""
        ).fetchall() == [
            ("apply_recovery_transition",),
            ("consume_approval",),
            ("lock_recovery_state",),
            ("reconcile_approval_consumption",),
            ("record_recovery_transition",),
            ("recovery_activation_ready",),
            ("verify_recovery_transition",),
        ]
        assert connection.execute(
            """SELECT
                has_function_privilege(
                    'ent3_app',
                    'ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint)',
                    'EXECUTE'
                ),
                has_function_privilege(
                    'public',
                    'ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint)',
                    'EXECUTE'
                )"""
        ).fetchone() == (False, False)

    result = _consume(case)
    assert result[0] == ApprovalConsumptionOutcome.CONSUMED.value
    assert result[2:] == (case.revision + 1, case.approver_id, False)
    assert _evidence(case) == ("consumed", case.revision + 1, 0, "authorized", 1, 1, 1, 2, 1)


def test_duplicate_is_historical_evidence_and_has_no_new_permit() -> None:
    case = _seed_case()
    first = _consume(case)
    second = _consume(case)
    assert first[0] == "consumed" and first[4] is False
    assert second[0] == "consumed" and second[4] is True
    assert not ApprovalConsumptionResult(
        outcome=ApprovalConsumptionOutcome.CONSUMED,
        consumption_id=str(second[1]),
        historical=True,
    ).consumed
    assert _evidence(case)[5:] == (1, 1, 2, 1)


def test_conflicting_idempotency_identity_is_rejected() -> None:
    case = _seed_case()
    _consume(case)
    conflict = _consume(case, request_digest=bytes([0xA5]) * 32)
    assert conflict[0] == ApprovalConsumptionOutcome.IDEMPOTENCY_CONFLICT.value
    assert _evidence(case)[5:] == (1, 1, 2, 1)


def test_exact_action_attempt_binding_and_stale_revision() -> None:
    case = _seed_case()
    changed_attempt = _consume(case, action_attempt_id=uuid4())
    stale_revision = _consume(case, expected_revision=case.revision - 1)
    assert changed_attempt[0] == ApprovalConsumptionOutcome.SCOPE_MISMATCH.value
    assert stale_revision[0] == ApprovalConsumptionOutcome.STALE_REVISION.value
    assert _evidence(case)[5:] == (0, 0, 0, 0)


@pytest.mark.parametrize(
    ("seed_values", "expected"),
    [
        ({"requester_lifetime": timedelta(seconds=-1)}, "identity_stale"),
        ({"authority_lifetime": timedelta(seconds=-1)}, "approver_unauthorized"),
    ],
)
def test_stale_identity_and_approver_authority_are_rejected(
    seed_values: dict[str, timedelta], expected: str
) -> None:
    case = _seed_case(**seed_values)
    result = _consume(case)
    assert result[0] == expected
    assert _evidence(case)[5:] == (0, 0, 0, 0)


def test_audit_failure_rolls_back_consumption_transition_and_attempt() -> None:
    case = _seed_case()
    failing_correlation = f"fail-audit:{uuid4()}"
    with _connect("ent3_bootstrap") as connection:
        connection.execute(
            """CREATE FUNCTION ent3.test_fail_consumption_audit() RETURNS trigger
            LANGUAGE plpgsql SET search_path=pg_catalog AS $body$
            BEGIN
                IF NEW.schema_name='ent3.approval-consumption'
                   AND NEW.correlation_id LIKE 'fail-audit:%' THEN
                    RAISE EXCEPTION 'injected isolated audit failure';
                END IF;
                RETURN NEW;
            END $body$"""
        )
        connection.execute(
            "CREATE TRIGGER test_fail_consumption_audit BEFORE INSERT "
            "ON ent3.security_audit_events FOR EACH ROW "
            "EXECUTE FUNCTION ent3.test_fail_consumption_audit()"
        )
    try:
        with pytest.raises(psycopg.errors.RaiseException, match="injected isolated audit failure"):
            _consume(case, correlation_id=failing_correlation)
    finally:
        with _connect("ent3_bootstrap") as connection:
            connection.execute(
                "DROP TRIGGER test_fail_consumption_audit ON ent3.security_audit_events"
            )
            connection.execute("DROP FUNCTION ent3.test_fail_consumption_audit()")
    evidence = _evidence(case)
    assert evidence[:5] == ("approved", case.revision, 1, "proposed", 0)
    assert evidence[5:8] == (0, 0, 0)


def test_ambiguous_commit_reconciles_as_historical_without_reexecution() -> None:
    case = _seed_case()
    # The first client commits but deliberately discards its reply, modelling lost ACK.
    with _connect("ent3_recovery_service") as connection:
        with connection.transaction():
            connection.execute(
                "SELECT set_config('ent3.tenant_id', %s, true), "
                "set_config('ent3.project_id', %s, true)",
                (str(case.tenant_id), str(case.project_id)),
            )
            connection.execute("SELECT * FROM ent3.lock_recovery_state()")
            connection.execute(
                "SELECT * FROM ent3.consume_approval(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                case.arguments(),
            ).fetchone()
    settings = DatabaseSettings(
        host=_HOST,
        port=_PORT,
        database=_DATABASE,
        username="ent3_recovery_service",
        password_file=_SERVICE_PASSWORD,
        pool_size=1,
        max_overflow=0,
    )
    engine: Engine = settings.make_engine()
    adapter = object.__new__(PostgresRecoveryServiceAdapter)
    adapter._session_factory = make_session_factory(engine)
    try:
        reconciled = adapter._reconcile_ambiguous_commit(
            approval_id=case.approval_id,
            scope=ApprovalScope(
                requested_by=case.requester_id,
                tenant_id=str(case.tenant_id),
                project_id=str(case.project_id),
                task_id=str(case.task_id),
                execution_id=str(case.execution_id),
                action_attempt_id=str(case.action_attempt_id),
                idempotency_key=case.idempotency_key,
                correlation_id=case.correlation_id,
                action=Action.DOCUMENT_READ,
                resource_id=case.resource_id,
                policy_version=case.policy_version,
            ),
        )
    finally:
        engine.dispose()
    assert reconciled is not None
    assert reconciled.outcome is ApprovalConsumptionOutcome.CONSUMED
    assert reconciled.historical is True
    assert reconciled.consumed is False
    assert _evidence(case)[5:] == (1, 1, 2, 1)


def test_expired_approval_and_recovery_state_during_lock_wait() -> None:
    approval_case = _seed_case(approval_lifetime=timedelta(seconds=0.6))
    approval_app = f"expiry-approval-{uuid4()}"
    _assert_expiry_after_lock_wait(approval_case, approval_app, expected="expired")

    recovery_case = _seed_case()
    with _connect("ent3_bootstrap") as connection:
        connection.execute(
            "UPDATE ent3.restore_epochs SET authorization_expires_at=%s WHERE restore_epoch=%s",
            (datetime.now(UTC) + timedelta(seconds=0.6), recovery_case.restore_epoch),
        )
    recovery_app = f"expiry-recovery-{uuid4()}"
    _assert_expiry_after_lock_wait(recovery_case, recovery_app, expected="recovery_blocked")


def _assert_expiry_after_lock_wait(
    case: ConsumptionCase, application_name: str, *, expected: str
) -> None:
    locker = _connect("ent3_recovery_service")
    locker.execute("SELECT pg_advisory_xact_lock(484821117083)")
    result_queue: queue.Queue[tuple[object, ...]] = queue.Queue()
    worker = threading.Thread(
        target=lambda: result_queue.put(_consume(case, application_name=application_name)),
        daemon=True,
    )
    worker.start()
    try:
        _wait_for_lock(application_name)
        time.sleep(0.8)
        locker.commit()
        worker.join(timeout=5)
        assert not worker.is_alive()
        assert result_queue.get_nowait()[0] == expected
        assert _evidence(case)[5:8] == (0, 0, 0)
    finally:
        locker.rollback()
        locker.close()


def test_independent_sessions_serialize_single_use_consumption() -> None:
    case = _seed_case()
    barrier = threading.Barrier(3)
    results: queue.Queue[tuple[object, ...]] = queue.Queue()

    def consume_worker() -> None:
        barrier.wait()
        results.put(_consume(case, application_name=f"race-consume-{uuid4()}"))

    workers = [threading.Thread(target=consume_worker) for _ in range(2)]
    for worker in workers:
        worker.start()
    barrier.wait()
    for worker in workers:
        worker.join(timeout=5)
        assert not worker.is_alive()
    outcomes = [results.get_nowait() for _ in workers]
    assert sum(result[0] == "consumed" and result[4] is False for result in outcomes) == 1
    assert sum(result[0] == "consumed" and result[4] is True for result in outcomes) == 1
    assert _evidence(case)[5:] == (1, 1, 2, 1)


def test_revocation_and_consumption_serialize_in_both_orders() -> None:
    revoked_first = _seed_case()
    app = _connect("ent3_app")
    app.execute(
        "SELECT set_config('ent3.tenant_id', %s, true), set_config('ent3.project_id', %s, true)",
        (str(revoked_first.tenant_id), str(revoked_first.project_id)),
    )
    assert (
        app.execute(
            "SELECT ent3.transition_approval(%s,'approved','revoked',%s,'test_revocation',%s)",
            (revoked_first.approval_id, revoked_first.approver_id, revoked_first.revision),
        ).fetchone()[0]
        == "changed"
    )
    waiting_name = f"revoke-first-consumer-{uuid4()}"
    result_queue: queue.Queue[tuple[object, ...]] = queue.Queue()
    worker = threading.Thread(
        target=lambda: result_queue.put(_consume(revoked_first, application_name=waiting_name)),
        daemon=True,
    )
    worker.start()
    _wait_for_lock(waiting_name)
    app.commit()
    worker.join(timeout=5)
    app.close()
    assert not worker.is_alive()
    assert result_queue.get_nowait()[0] == "revoked"
    assert _evidence(revoked_first)[5:8] == (0, 0, 0)

    consumed_first = _seed_case()
    service = _connect("ent3_recovery_service")
    service.execute(
        "SELECT set_config('ent3.tenant_id', %s, true), set_config('ent3.project_id', %s, true)",
        (str(consumed_first.tenant_id), str(consumed_first.project_id)),
    )
    service.execute("SELECT * FROM ent3.lock_recovery_state()")
    assert (
        service.execute(
            "SELECT outcome FROM ent3.consume_approval(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            consumed_first.arguments(),
        ).fetchone()[0]
        == "consumed"
    )
    revoke_name = f"consume-first-revoker-{uuid4()}"
    revoke_queue: queue.Queue[str] = queue.Queue()

    def revoke_worker() -> None:
        with _connect("ent3_app", application_name=revoke_name) as revoke_connection:
            revoke_connection.execute(
                "SELECT set_config('ent3.tenant_id', %s, true), "
                "set_config('ent3.project_id', %s, true)",
                (str(consumed_first.tenant_id), str(consumed_first.project_id)),
            )
            value = revoke_connection.execute(
                "SELECT ent3.transition_approval(%s,'approved','revoked',%s,'test_revocation',%s)",
                (consumed_first.approval_id, consumed_first.approver_id, consumed_first.revision),
            ).fetchone()[0]
            revoke_queue.put(value)

    revoker = threading.Thread(target=revoke_worker, daemon=True)
    revoker.start()
    _wait_for_lock(revoke_name)
    service.commit()
    service.close()
    revoker.join(timeout=5)
    assert not revoker.is_alive()
    assert revoke_queue.get_nowait() == "state_conflict"
    assert _evidence(consumed_first)[:3] == ("consumed", consumed_first.revision + 1, 0)
