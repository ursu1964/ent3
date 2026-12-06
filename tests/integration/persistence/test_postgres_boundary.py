"""Security-boundary checks against the isolated PostgreSQL integration database."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import text

from ent3.persistence.config import DatabaseSettings


def _connection() -> psycopg.Connection:
    password_path = Path(
        os.environ.get(
            "ENT3_TEST_DB_PASSWORD_FILE",
            "/home/user/.config/ent3/secrets/postgres_app_password",
        )
    )
    if not password_path.is_file():
        pytest.skip("ENT3_TEST_DB_PASSWORD_FILE is not provisioned")
    return psycopg.connect(
        host=os.environ.get("ENT3_TEST_DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("ENT3_TEST_DB_PORT", "55432")),
        dbname=os.environ.get("ENT3_TEST_DB_NAME", "ent3_test"),
        user=os.environ.get("ENT3_TEST_DB_USER", "ent3_app"),
        password=password_path.read_text(encoding="utf-8").rstrip("\r\n"),
        autocommit=True,
    )


def test_postgresql18_schema_and_runtime_role_boundary() -> None:
    with _connection() as connection:
        version = connection.execute(
            "SELECT current_setting('server_version_num')::integer"
        ).fetchone()[0]
        assert version >= 180000
        role = connection.execute(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
        assert role == (False, False)
        assert connection.execute(
            "SELECT pg_has_role(current_user, 'ent3_approval_mutator', 'MEMBER'), "
            "pg_has_role(current_user, 'ent3_audit_writer', 'MEMBER'), "
            "pg_has_role(current_user, 'ent3_global_event_reader', 'MEMBER'), "
            "pg_has_role(current_user, 'ent3_global_event_writer', 'MEMBER'), "
            "EXISTS (SELECT 1 FROM pg_class WHERE relnamespace='ent3'::regnamespace "
            "AND relname IN ('approvals','approval_transitions','approval_consumptions', "
            "'security_audit_events') AND pg_get_userbyid(relowner)=current_user)"
        ).fetchone() == (False, False, False, False, False)
        assert connection.execute(
            "SELECT has_table_privilege(current_user, 'ent3.approvals', 'UPDATE'), "
            "has_table_privilege(current_user, 'ent3.approval_consumptions', 'INSERT'), "
            "has_table_privilege(current_user, 'ent3.approval_transitions', 'INSERT'), "
            "has_table_privilege(current_user, 'ent3.security_audit_events', 'INSERT'), "
            "has_table_privilege(current_user, 'ent3.security_audit_events', 'UPDATE'), "
            "has_table_privilege(current_user, 'ent3.security_audit_events', 'DELETE'), "
            "has_table_privilege(current_user, 'ent3.retention_holds', 'INSERT'), "
            "has_table_privilege(current_user, 'ent3.retention_holds', 'UPDATE')"
        ).fetchone() == (False, False, False, False, False, False, False, False)
        audit_function = connection.execute(
            "SELECT pg_get_userbyid(proowner), prosecdef, proconfig, "
            "coalesce(proacl::text, '') FROM pg_proc "
            "WHERE oid='ent3.write_approval_transition_audit(uuid)'::regprocedure"
        ).fetchone()
        assert audit_function is not None
        assert audit_function[:3] == (
            "ent3_audit_writer",
            True,
            ["search_path=pg_catalog", "row_security=on"],
        )
        assert "{=X/" not in audit_function[3]
        assert "ent3_app=X/ent3_audit_writer" in audit_function[3]
        assert connection.execute(
            "SELECT has_schema_privilege('ent3_audit_writer', 'ent3', 'CREATE')"
        ).fetchone() == (False,)
        assert (
            connection.execute(
                "SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
                "WHERE n.nspname='ent3' AND p.proname='consume_approval'"
            ).fetchone()[0]
            == 1
        )
        consume_acl = connection.execute(
            "SELECT has_function_privilege('ent3_app', p.oid, 'EXECUTE'), "
            "has_function_privilege('ent3_recovery_service', p.oid, 'EXECUTE'), "
            "EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl, "
            "acldefault('f', p.proowner))) a WHERE a.grantee=0 "
            "AND a.privilege_type='EXECUTE') "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
            "WHERE n.nspname='ent3' AND p.proname='consume_approval'"
        ).fetchone()
        assert consume_acl == (False, True, False)
        consume_function = connection.execute(
            "SELECT pg_get_userbyid(proowner), prosecdef, proconfig "
            "FROM pg_proc WHERE oid='ent3.consume_approval(text,uuid,uuid,uuid,text,text,"
            "text,text,text,bytea,text,bigint)'::regprocedure"
        ).fetchone()
        assert consume_function == (
            "ent3_recovery_ops",
            True,
            ["search_path=pg_catalog, ent3", "row_security=on"],
        )
        assert connection.execute(
            "SELECT has_table_privilege('ent3_recovery_service', 'ent3.restore_epochs', 'SELECT'), "
            "has_table_privilege('ent3_recovery_service', 'ent3.restore_epochs', 'INSERT'), "
            "has_table_privilege('ent3_recovery_service', 'ent3.restore_epochs', 'UPDATE'), "
            "has_table_privilege('ent3_recovery_service', 'ent3.restore_epochs', 'DELETE'), "
            "has_table_privilege('ent3_recovery_service', "
            "'ent3.approval_replay_tombstones', 'INSERT'), "
            "has_table_privilege('ent3_recovery_service', "
            "'ent3.approval_replay_tombstones', 'UPDATE'), "
            "has_table_privilege('ent3_recovery_service', 'ent3.approval_consumptions', 'SELECT'), "
            "has_table_privilege('ent3_recovery_service', 'ent3.security_audit_events', 'SELECT')"
        ).fetchone() == (False, False, False, False, False, False, False, False)
        lock_function = connection.execute(
            "SELECT pg_get_userbyid(proowner), prosecdef, proconfig, "
            "coalesce(proacl::text, '') FROM pg_proc "
            "WHERE oid='ent3.lock_recovery_state()'::regprocedure"
        ).fetchone()
        assert lock_function is not None
        assert lock_function[:3] == (
            "ent3_recovery_ops",
            True,
            ["search_path=pg_catalog", "row_security=on"],
        )
        assert "{=X/" not in lock_function[3]


def test_missing_and_incorrect_scope_context_remains_default_deny() -> None:
    with _connection() as connection:
        assert connection.execute("SELECT row_security_active('ent3.tasks'::regclass)").fetchone()[
            0
        ]
        assert connection.execute("SELECT count(*) FROM ent3.tasks").fetchone()[0] == 0
        with connection.transaction():
            connection.execute(
                "SELECT set_config('ent3.tenant_id', '00000000-0000-0000-0000-000000000001', "
                "true), set_config('ent3.project_id', "
                "'00000000-0000-0000-0000-000000000002', true)"
            )
            assert connection.execute("SELECT count(*) FROM ent3.tasks").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM ent3.tasks").fetchone()[0] == 0


def test_scoped_pool_context_does_not_leak_between_transactions() -> None:
    settings = DatabaseSettings(
        host=os.environ.get("ENT3_TEST_DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("ENT3_TEST_DB_PORT", "55432")),
        database=os.environ.get("ENT3_TEST_DB_NAME", "ent3_test"),
        username=os.environ.get("ENT3_TEST_DB_USER", "ent3_app"),
        password_file=Path(
            os.environ.get(
                "ENT3_TEST_DB_PASSWORD_FILE",
                "/home/user/.config/ent3/secrets/postgres_app_password",
            )
        ),
        pool_size=1,
        max_overflow=0,
    )
    engine = settings.make_engine()
    try:
        with engine.connect() as connection:
            with connection.begin():
                connection.execute(
                    text(
                        "SELECT set_config('ent3.tenant_id', :tenant, true), "
                        "set_config('ent3.project_id', :project, true)"
                    ),
                    {
                        "tenant": "00000000-0000-0000-0000-000000000001",
                        "project": "00000000-0000-0000-0000-000000000002",
                    },
                )
            with connection.begin():
                assert connection.execute(
                    text("SELECT current_setting('ent3.tenant_id', true)")
                ).scalar() in (None, "")
                assert connection.execute(text("SELECT count(*) FROM ent3.tasks")).scalar() == 0
    finally:
        engine.dispose()


def test_runtime_cannot_assert_or_mutate_authoritative_audit_rows() -> None:
    with _connection() as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute(
                    "INSERT INTO ent3.security_audit_events "
                    "(event_id, policy_version, outcome, denial_reason, correlation_id, "
                    "occurred_at, recorded_at, safe_fields) VALUES "
                    "(%s, 'test-v1', 'DENY', 'test', 'test-correlation', now(), now(), '{}')",
                    ("00000000-0000-0000-0000-000000000099",),
                )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("UPDATE ent3.security_audit_events SET outcome='ALLOW'")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("DELETE FROM ent3.security_audit_events")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute(
                    "SELECT ent3.write_approval_transition_audit(%s)",
                    ("00000000-0000-0000-0000-000000000099",),
                )


def test_runtime_cannot_mutate_approval_or_consumption_evidence() -> None:
    with _connection() as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("UPDATE ent3.approvals SET status='revoked'")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("DELETE FROM ent3.approvals")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("DELETE FROM ent3.approval_consumptions")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with connection.transaction():
                connection.execute("DELETE FROM ent3.approval_transitions")


def test_approval_consumption_fails_closed_without_recovery_anchor() -> None:
    with _connection() as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("SELECT * FROM ent3.lock_recovery_state()")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute(
                "SELECT * FROM ent3.consume_approval(%s, %s, %s, %s, %s, %s, "
                "%s, %s, %s, %s, %s, %s)",
                (
                    "missing-approval",
                    "00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000002",
                    "00000000-0000-0000-0000-000000000003",
                    "principal",
                    "document.read",
                    "resource",
                    "policy-v1",
                    "request-key",
                    bytes(32),
                    "test-correlation",
                    None,
                ),
            )
