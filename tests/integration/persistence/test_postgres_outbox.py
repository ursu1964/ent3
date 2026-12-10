from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from sqlalchemy import event as sqlalchemy_event
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from ent3.persistence.config import DatabaseSettings, make_session_factory
from ent3.persistence.context import TenantProjectContext
from ent3.persistence.events import validate_event
from ent3.persistence.models import ActionAttempt, Execution, LifecycleEvent, OutboxDelivery, Task
from ent3.persistence.repositories import IdempotencyConflict, TaskRepository
from ent3.persistence.uow import UnitOfWork
from ent3.version import __version__


def _settings(prefix: str) -> DatabaseSettings:
    default_password_file = (
        "postgres_app_password" if prefix == "ENT3_TEST_DB_" else "postgres_bootstrap_password"
    )
    return DatabaseSettings(
        host=os.environ.get(f"{prefix}HOST", "127.0.0.1"),
        port=int(os.environ.get(f"{prefix}PORT", "55432")),
        database=os.environ.get(f"{prefix}NAME", "ent3_test"),
        username=os.environ.get(f"{prefix}USER", "ent3_app"),
        password_file=Path(
            os.environ.get(
                f"{prefix}PASSWORD_FILE",
                f"/home/user/.config/ent3/secrets/{default_password_file}",
            )
        ),
    )


def _seed_scope() -> tuple[TenantProjectContext, str]:
    bootstrap = _settings("ENT3_BOOTSTRAP_DB_")
    if not bootstrap.password_file.is_file():
        pytest.skip("ENT3_BOOTSTRAP_DB_PASSWORD_FILE is not provisioned")
    tenant_id, project_id = uuid4(), uuid4()
    principal_id = f"integration:{uuid4()}"
    now = datetime.now(UTC)
    digest = hashlib.sha256(principal_id.encode()).digest()
    with psycopg.connect(
        host=bootstrap.host,
        port=bootstrap.port,
        dbname=os.environ.get("ENT3_TEST_DB_NAME", "ent3_test"),
        user=os.environ.get("ENT3_BOOTSTRAP_DB_USER", "ent3_bootstrap"),
        password=bootstrap.password_file.read_text(encoding="utf-8").rstrip("\r\n"),
        autocommit=True,
    ) as connection:
        connection.execute(
            "INSERT INTO ent3.tenants (tenant_id, tenant_key, created_at, revision) "
            "VALUES (%s, %s, %s, 0)",
            (tenant_id, f"integration:{tenant_id}", now),
        )
        connection.execute(
            "INSERT INTO ent3.projects (project_id, tenant_id, project_key, created_at, revision) "
            "VALUES (%s, %s, %s, %s, 0)",
            (project_id, tenant_id, f"integration:{project_id}", now),
        )
        connection.execute(
            "INSERT INTO ent3.policy_versions "
            "(tenant_id, project_id, policy_version, content_digest, active_from, created_at) "
            "VALUES (%s, %s, 'integration-v1', %s, %s, %s)",
            (tenant_id, project_id, bytes(32), now, now),
        )
        connection.execute(
            "INSERT INTO ent3.principals "
            "(principal_id, kind, issuer, subject_digest, identity_source, source_revision, "
            "last_verified_at, valid_until, identity_revision, source_state, created_at) "
            "VALUES (%s, 'human', 'integration-test', %s, 'test-fixture', '1', %s, %s, 0, "
            "'available', %s)",
            (principal_id, digest, now, now + timedelta(days=1), now),
        )
    return TenantProjectContext(tenant_id=tenant_id, project_id=project_id), principal_id


def test_task_event_outbox_commit_and_durable_idempotency() -> None:
    context, principal_id = _seed_scope()
    engine = _settings("ENT3_TEST_DB_").make_engine()
    sessions = make_session_factory(engine)
    request = {"operation": "integration-test", "sequence": str(uuid4())}
    key = f"integration:{uuid4()}"
    try:
        with UnitOfWork(sessions, context) as uow:
            assert (
                uow.session.scalar(
                    text("SELECT row_security_active('ent3.lifecycle_events'::regclass)")
                )
                is True
            )
            first = TaskRepository(uow.session, context).create_with_outbox(
                submitter_id=principal_id,
                idempotency_key=key,
                canonical_request=request,
                classification="internal",
                destination="integration-test",
                correlation_id=f"integration:{uuid4()}",
                now=datetime.now(UTC),
            )
            task_id = first.task_id

        # A new UOW checks durable identity and refuses a changed request.
        retry_engine = _settings("ENT3_TEST_DB_").make_engine(pool_size=1, max_overflow=0)
        retry_sessions = make_session_factory(retry_engine)
        with UnitOfWork(retry_sessions, context) as uow:
            retry = TaskRepository(uow.session, context).create_with_outbox(
                submitter_id=principal_id,
                idempotency_key=key,
                canonical_request=request,
                classification="internal",
                destination="integration-test",
                correlation_id=f"integration:{uuid4()}",
                now=datetime.now(UTC),
            )
            assert retry.task_id == task_id
        retry_engine.dispose()

        with pytest.raises(IdempotencyConflict):
            with UnitOfWork(sessions, context) as uow:
                TaskRepository(uow.session, context).create_with_outbox(
                    submitter_id=principal_id,
                    idempotency_key=key,
                    canonical_request={"different": "request"},
                    classification="internal",
                    destination="integration-test",
                    correlation_id=f"integration:{uuid4()}",
                    now=datetime.now(UTC),
                )

        with UnitOfWork(sessions, context) as uow:
            assert (
                uow.session.scalar(
                    select(func.count()).select_from(Task).where(Task.task_id == task_id)
                )
                == 1
            )
            event = uow.session.scalar(
                select(LifecycleEvent).where(
                    LifecycleEvent.aggregate_id == task_id,
                    LifecycleEvent.tenant_id == context.tenant_id,
                    LifecycleEvent.project_id == context.project_id,
                )
            )
            assert event is not None
            validated_event = validate_event(event.envelope)
            assert validated_event.event_type == "task.submitted"
            assert validated_event.source_version == __version__
            with pytest.raises(ValueError):
                validate_event({**event.envelope, "event_type": "unregistered.event"})
            deliveries = uow.session.scalars(
                select(OutboxDelivery).where(
                    OutboxDelivery.event_id == event.event_id,
                    OutboxDelivery.tenant_id == context.tenant_id,
                    OutboxDelivery.project_id == context.project_id,
                )
            ).all()
            assert len(deliveries) == 1
            with pytest.raises(IntegrityError):
                with UnitOfWork(sessions, context) as duplicate_uow:
                    duplicate_uow.session.add(
                        OutboxDelivery(
                            tenant_id=context.tenant_id,
                            project_id=context.project_id,
                            event_id=event.event_id,
                            destination="integration-test",
                            idempotency_key=f"integration:{uuid4()}",
                            available_at=datetime.now(UTC),
                            attempt_count=0,
                            delivery_state="pending",
                            created_at=datetime.now(UTC),
                        )
                    )
                    duplicate_uow.session.flush()
            with pytest.raises(IntegrityError):
                with UnitOfWork(sessions, context) as duplicate_uow:
                    duplicate_uow.session.add(
                        OutboxDelivery(
                            tenant_id=context.tenant_id,
                            project_id=context.project_id,
                            event_id=event.event_id,
                            destination="integration-test",
                            idempotency_key=f"integration:{uuid4()}",
                            available_at=datetime.now(UTC),
                            attempt_count=0,
                            delivery_state="pending",
                            created_at=datetime.now(UTC),
                        )
                    )
                    duplicate_uow.session.flush()

            wrong_context = TenantProjectContext(tenant_id=uuid4(), project_id=uuid4())
            with pytest.raises(IntegrityError):
                with UnitOfWork(sessions, wrong_context) as wrong_uow:
                    wrong_uow.session.add(
                        OutboxDelivery(
                            tenant_id=wrong_context.tenant_id,
                            project_id=wrong_context.project_id,
                            event_id=event.event_id,
                            destination="integration-cross-scope",
                            idempotency_key=f"integration:{uuid4()}",
                            available_at=datetime.now(UTC),
                            attempt_count=0,
                            delivery_state="pending",
                            created_at=datetime.now(UTC),
                        )
                    )
                    wrong_uow.session.flush()

            with pytest.raises(IntegrityError):
                with UnitOfWork(sessions, context) as inconsistent_uow:
                    inconsistent_uow.session.add(
                        Execution(
                            tenant_id=context.tenant_id,
                            project_id=context.project_id,
                            task_id=uuid4(),
                            attempt_no=1,
                            state="created",
                            row_version=0,
                            policy_version="integration-v1",
                        )
                    )
                    inconsistent_uow.session.flush()

            with pytest.raises(IntegrityError):
                with UnitOfWork(sessions, context) as inconsistent_uow:
                    inconsistent_uow.session.add(
                        ActionAttempt(
                            tenant_id=context.tenant_id,
                            project_id=context.project_id,
                            task_id=task_id,
                            execution_id=uuid4(),
                            attempt_no=1,
                            principal_id=principal_id,
                            action_code="document.read",
                            resource_id="integration-resource",
                            policy_version="integration-v1",
                            request_digest=bytes(32),
                            idempotency_key=f"integration:{uuid4()}",
                            state="proposed",
                            row_version=0,
                            created_at=datetime.now(UTC),
                        )
                    )
                    inconsistent_uow.session.flush()

            # Existing data is invisible under a different tenant or project context.
            for other_context in (
                TenantProjectContext(tenant_id=uuid4(), project_id=context.project_id),
                TenantProjectContext(tenant_id=context.tenant_id, project_id=uuid4()),
            ):
                with UnitOfWork(sessions, other_context) as other_uow:
                    assert (
                        other_uow.session.scalar(
                            select(func.count()).select_from(Task).where(Task.task_id == task_id)
                        )
                        == 0
                    )

        rollback_key = f"integration:rollback:{uuid4()}"
        rollback_request = {"operation": "rollback", "id": str(uuid4())}
        rolled_task_id: UUID | None = None
        with pytest.raises(RuntimeError, match="injected after outbox intent"):
            with UnitOfWork(sessions, context) as uow:
                rolled = TaskRepository(uow.session, context).create_with_outbox(
                    submitter_id=principal_id,
                    idempotency_key=rollback_key,
                    canonical_request=rollback_request,
                    classification="internal",
                    destination="integration-test",
                    correlation_id=f"integration:{uuid4()}",
                    now=datetime.now(UTC),
                )
                rolled_task_id = rolled.task_id
                uow.session.flush()
                raise RuntimeError("injected after outbox intent")
        assert rolled_task_id is not None
        with UnitOfWork(sessions, context) as uow:
            assert uow.session.get(Task, rolled_task_id) is None
            assert (
                uow.session.scalar(
                    select(func.count())
                    .select_from(LifecycleEvent)
                    .where(LifecycleEvent.aggregate_id == rolled_task_id)
                )
                == 0
            )
            assert (
                uow.session.scalar(
                    select(func.count())
                    .select_from(OutboxDelivery)
                    .join(
                        LifecycleEvent,
                        (LifecycleEvent.event_id == OutboxDelivery.event_id)
                        & (LifecycleEvent.tenant_id == OutboxDelivery.tenant_id)
                        & (LifecycleEvent.project_id == OutboxDelivery.project_id),
                    )
                    .where(
                        LifecycleEvent.aggregate_id == rolled_task_id,
                        LifecycleEvent.tenant_id == context.tenant_id,
                        LifecycleEvent.project_id == context.project_id,
                    )
                )
                == 0
            )
    finally:
        engine.dispose()


@pytest.mark.parametrize("table", ("tasks", "lifecycle_events", "outbox_deliveries"))
def test_failure_after_each_outbox_write_boundary_rolls_back_all_rows(table: str) -> None:
    context, principal_id = _seed_scope()
    engine = _settings("ENT3_TEST_DB_").make_engine()
    sessions = make_session_factory(engine)
    key = f"integration:failure:{table}:{uuid4()}"
    fired = False

    def fail_after_insert(conn, cursor, statement, parameters, execution_context, executemany):
        nonlocal fired
        if not fired and statement.lstrip().lower().startswith(f"insert into ent3.{table}"):
            fired = True
            raise RuntimeError(f"injected after {table} insertion")

    sqlalchemy_event.listen(engine, "after_cursor_execute", fail_after_insert)
    try:
        with pytest.raises(RuntimeError, match=f"injected after {table}"):
            with UnitOfWork(sessions, context) as uow:
                TaskRepository(uow.session, context).create_with_outbox(
                    submitter_id=principal_id,
                    idempotency_key=key,
                    canonical_request={"event": table, "nonce": str(uuid4())},
                    classification="internal",
                    destination="integration-test",
                    correlation_id=f"integration:{uuid4()}",
                    now=datetime.now(UTC),
                )
        assert fired
    finally:
        sqlalchemy_event.remove(engine, "after_cursor_execute", fail_after_insert)

    try:
        with UnitOfWork(sessions, context) as uow:
            assert (
                uow.session.scalar(
                    select(func.count()).select_from(Task).where(Task.idempotency_key == key)
                )
                == 0
            )
            assert (
                uow.session.scalar(
                    select(func.count())
                    .select_from(LifecycleEvent)
                    .where(LifecycleEvent.envelope["data"]["idempotency_ref"].as_string() == key)
                )
                == 0
            )
            assert (
                uow.session.scalar(
                    select(func.count())
                    .select_from(OutboxDelivery)
                    .join(
                        LifecycleEvent,
                        (LifecycleEvent.event_id == OutboxDelivery.event_id)
                        & (LifecycleEvent.tenant_id == OutboxDelivery.tenant_id)
                        & (LifecycleEvent.project_id == OutboxDelivery.project_id),
                    )
                    .where(LifecycleEvent.envelope["data"]["idempotency_ref"].as_string() == key)
                )
                == 0
            )
    finally:
        engine.dispose()
