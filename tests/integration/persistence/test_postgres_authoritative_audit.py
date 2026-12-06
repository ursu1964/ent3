from __future__ import annotations

import hashlib
import os
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from sqlalchemy import text

from ent3.persistence.config import DatabaseSettings, make_session_factory
from ent3.persistence.context import TenantProjectContext
from ent3.persistence.repositories import SecurityAuditRepository
from ent3.persistence.uow import UnitOfWork
from ent3.security.actions import Action
from ent3.security.audit import SecurityAuditEvent
from ent3.security.decisions import DecisionOutcome, DenialReason
from ent3.security.principals import PrincipalKind


def _settings(prefix: str, default_password: str) -> DatabaseSettings:
    return DatabaseSettings(
        host=os.environ.get(f"{prefix}HOST", "127.0.0.1"),
        port=int(os.environ.get(f"{prefix}PORT", "55432")),
        database=os.environ.get(f"{prefix}NAME", "ent3_test"),
        username=os.environ.get(f"{prefix}USER", "ent3_app"),
        password_file=Path(
            os.environ.get(
                f"{prefix}PASSWORD_FILE",
                f"/home/user/.config/ent3/secrets/{default_password}",
            )
        ),
    )


def _seed_approval_transition(
    *, include_membership: bool = True
) -> tuple[TenantProjectContext, str, str]:
    admin = _settings("ENT3_BOOTSTRAP_DB_", "postgres_bootstrap_password")
    tenant_id, project_id = uuid4(), uuid4()
    task_id, execution_id, action_attempt_id = uuid4(), uuid4(), uuid4()
    epoch_id, authority_id, approval_pk, transition_id = uuid4(), uuid4(), uuid4(), uuid4()
    principal_id = f"audit-test:{uuid4()}"
    approval_id = f"approval:{uuid4()}"
    resource_id = f"resource:{uuid4()}"
    now = datetime.now(UTC)
    digest = hashlib.sha256(principal_id.encode()).digest()
    request_digest = hashlib.sha256(b"audit-test-request").digest()
    with psycopg.connect(
        host=admin.host,
        port=admin.port,
        dbname=os.environ.get("ENT3_TEST_DB_NAME", "ent3_test"),
        user=os.environ.get("ENT3_BOOTSTRAP_DB_USER", "ent3_bootstrap"),
        password=admin.password_file.read_text(encoding="utf-8").rstrip("\r\n"),
        autocommit=True,
    ) as connection:
        connection.execute(
            "INSERT INTO ent3.tenants VALUES (%s, %s, %s, 0)",
            (tenant_id, f"audit-test:{tenant_id}", now),
        )
        connection.execute(
            "INSERT INTO ent3.projects VALUES (%s, %s, %s, %s, 0)",
            (project_id, tenant_id, f"audit-test:{project_id}", now),
        )
        connection.execute(
            "INSERT INTO ent3.principals "
            "(principal_id, kind, issuer, subject_digest, identity_source, source_revision, "
            "last_verified_at, valid_until, identity_revision, source_state, created_at) "
            "VALUES (%s, 'human', %s, %s, 'test-fixture', '1', %s, %s, 0, 'available', %s)",
            (principal_id, f"issuer:{uuid4()}", digest, now, now + timedelta(days=1), now),
        )
        if include_membership:
            connection.execute(
                "INSERT INTO ent3.principal_memberships VALUES (%s, %s, %s, 'active', %s, NULL, 1)",
                (tenant_id, project_id, principal_id, now),
            )
        connection.execute(
            "INSERT INTO ent3.policy_versions VALUES (%s, %s, 'test-v1', %s, %s, NULL, %s)",
            (tenant_id, project_id, bytes(32), now, now),
        )
        connection.execute(
            "INSERT INTO ent3.tasks "
            "(task_id, tenant_id, project_id, submitter_id, idempotency_key, submission_digest, "
            "state, row_version, classification, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, 'submitted', 0, 'internal', %s, %s)",
            (task_id, tenant_id, project_id, principal_id, f"task:{task_id}", digest, now, now),
        )
        connection.execute(
            "INSERT INTO ent3.executions "
            "(execution_id, tenant_id, project_id, task_id, attempt_no, state, row_version, "
            "policy_version) VALUES (%s, %s, %s, %s, 1, 'created', 0, 'test-v1')",
            (execution_id, tenant_id, project_id, task_id),
        )
        connection.execute(
            "INSERT INTO ent3.action_attempts "
            "(action_attempt_id, tenant_id, project_id, task_id, execution_id, attempt_no, "
            "principal_id, action_code, resource_id, policy_version, request_digest, "
            "idempotency_key, state, row_version, created_at) "
            "VALUES (%s, %s, %s, %s, %s, 1, %s, 'document.read', %s, 'test-v1', %s, %s, "
            "'proposed', 0, %s)",
            (
                action_attempt_id,
                tenant_id,
                project_id,
                task_id,
                execution_id,
                principal_id,
                resource_id,
                request_digest,
                f"attempt:{action_attempt_id}",
                now,
            ),
        )
        connection.execute(
            "INSERT INTO ent3.restore_epochs "
            "(restore_epoch, backup_identity_digest, authorized_actor_id, authorization_ref, "
            "state, current, started_at, verified_at) "
            "VALUES (%s, %s, %s, 'integration-fixture', 'verified', false, %s, %s)",
            (epoch_id, bytes(32), principal_id, now, now),
        )
        connection.execute(
            "INSERT INTO ent3.approver_authority "
            "(authority_id, tenant_id, project_id, principal_id, action, resource_id, "
            "grant_revision, source_revision, last_verified_at, "
            "valid_until, valid_from, source_state) "
            "VALUES (%s, %s, %s, %s, 'document.read', %s, 1, '1', %s, %s, %s, 'available')",
            (
                authority_id,
                tenant_id,
                project_id,
                principal_id,
                resource_id,
                now,
                now + timedelta(days=1),
                now,
            ),
        )
        connection.execute(
            "INSERT INTO ent3.approvals "
            "(approval_pk, approval_id, tenant_id, project_id, task_id, execution_id, "
            "action_attempt_id, issued_restore_epoch, requested_by, approver_id, authority_id, "
            "action, resource_id, policy_version, scope_digest, status, expires_at, "
            "remaining_uses, "
            "revision, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'document.read', %s, "
            "'test-v1', %s, 'approved', %s, 1, 1, %s, %s)",
            (
                approval_pk,
                approval_id,
                tenant_id,
                project_id,
                task_id,
                execution_id,
                action_attempt_id,
                epoch_id,
                principal_id,
                principal_id,
                authority_id,
                resource_id,
                digest,
                now + timedelta(hours=1),
                now,
                now,
            ),
        )
        with connection.transaction():
            connection.execute(
                "SELECT set_config('ent3.tenant_id', %s, true), "
                "set_config('ent3.project_id', %s, true)",
                (str(tenant_id), str(project_id)),
            )
            if include_membership:
                connection.execute(
                    "INSERT INTO ent3.approval_transitions "
                    "(transition_id, tenant_id, project_id, approval_pk, revision, "
                    "previous_status, new_status, actor_id, reason_code, occurred_at, recorded_at) "
                    "VALUES (%s, %s, %s, %s, 1, 'pending', 'approved', "
                    "%s, 'test_approval', %s, %s)",
                    (transition_id, tenant_id, project_id, approval_pk, principal_id, now, now),
                )
            else:
                with pytest.raises(psycopg.errors.ForeignKeyViolation):
                    with connection.transaction():
                        connection.execute(
                            "INSERT INTO ent3.approval_transitions "
                            "(transition_id, tenant_id, project_id, approval_pk, revision, "
                            "previous_status, new_status, actor_id, reason_code, occurred_at, "
                            "recorded_at) "
                            "VALUES (%s, %s, %s, %s, 1, 'pending', 'approved', "
                            "%s, 'test_approval', %s, %s)",
                            (
                                transition_id,
                                tenant_id,
                                project_id,
                                approval_pk,
                                principal_id,
                                now,
                                now,
                            ),
                        )
                assert (
                    connection.execute(
                        "SELECT count(*) FROM ent3.approval_transitions WHERE transition_id=%s",
                        (transition_id,),
                    ).fetchone()[0]
                    == 0
                )
                assert (
                    connection.execute(
                        "SELECT count(*) FROM ent3.security_audit_events WHERE event_id=%s",
                        (transition_id,),
                    ).fetchone()[0]
                    == 0
                )
    return (
        TenantProjectContext(tenant_id=tenant_id, project_id=project_id),
        principal_id,
        approval_id,
    )


def test_approval_transition_creates_database_derived_audit_atomically() -> None:
    context, principal_id, approval_id = _seed_approval_transition()
    engine = _settings("ENT3_TEST_DB_", "postgres_app_password").make_engine()
    sessions = make_session_factory(engine)
    try:
        event = SecurityAuditEvent(
            event_id=uuid4(),
            correlation_id=f"audit-test:{uuid4()}",
            principal_id=principal_id,
            principal_kind=PrincipalKind.HUMAN,
            tenant_id=str(context.tenant_id),
            project_id=str(context.project_id),
            action=Action.DOCUMENT_READ,
            resource_id="untrusted-assertion",
            policy_version="untrusted-policy",
            outcome=DecisionOutcome.DENY,
            denial_reason=DenialReason.APPROVAL_INVALID,
            occurred_at=datetime.now(UTC),
            approval_id=approval_id,
        )
        with UnitOfWork(sessions, context) as uow:
            row = SecurityAuditRepository(uow.session, context).append(event)
            assert row.approval_id == approval_id
            assert row.action == Action.DOCUMENT_READ.value
            assert row.resource_id != "untrusted-assertion"
            assert row.outcome == "ALLOW"
            assert row.safe_fields["new_status"] == "approved"
            event_id = row.event_id

        with UnitOfWork(sessions, context) as uow:
            assert uow.session.get(type(row), event_id) is not None
    finally:
        engine.dispose()


def test_audit_failure_rolls_back_approval_transition() -> None:
    _seed_approval_transition(include_membership=False)


def test_concurrent_revocation_waits_for_recovery_state_lock() -> None:
    context, principal_id, approval_id = _seed_approval_transition()
    attempted = threading.Event()
    finished = threading.Event()
    result: list[str] = []
    failure: list[BaseException] = []
    worker_engine = _settings("ENT3_TEST_DB_", "postgres_app_password").make_engine()

    def revoke() -> None:
        try:
            with worker_engine.connect() as conn:
                with conn.begin():
                    conn.execute(
                        text(
                            "SELECT set_config('ent3.tenant_id', :tenant, true), "
                            "set_config('ent3.project_id', :project, true)"
                        ),
                        {
                            "tenant": str(context.tenant_id),
                            "project": str(context.project_id),
                        },
                    )
                    attempted.set()
                    value = conn.execute(
                        text(
                            "SELECT ent3.transition_approval(:approval_id, 'approved', "
                            "'revoked', :actor_id, 'test_concurrent_revoke', 1)"
                        ),
                        {"approval_id": approval_id, "actor_id": principal_id},
                    ).scalar_one()
                    result.append(value)
        except BaseException as exc:
            failure.append(exc)
        finally:
            finished.set()

    engine = _settings("ENT3_TEST_DB_", "postgres_app_password").make_engine()
    worker = threading.Thread(target=revoke, daemon=True)
    try:
        with engine.connect() as lock_connection, lock_connection.begin():
            lock_connection.execute(text("SELECT pg_advisory_xact_lock(484821117083)"))
            worker.start()
            assert attempted.wait(timeout=3)
            time.sleep(0.15)
            assert not finished.is_set()
        assert finished.wait(timeout=5)
        worker.join(timeout=1)
        assert not failure
        assert result == ["changed"]
    finally:
        engine.dispose()
        worker_engine.dispose()
