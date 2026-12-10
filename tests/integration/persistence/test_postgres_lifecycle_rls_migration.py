"""Disposable PostgreSQL acceptance tests for the PERS-S01 migration.

These tests are opt-in. They create and drop uniquely named databases on an
explicitly pinned isolated cluster; port 55432 is rejected because it is the
persistent development endpoint. The harness requires the committed role
inventory and authorized migrator SET memberships, including both global-event
roles. It verifies those memberships without changing them.
"""

from __future__ import annotations

import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.exc import SQLAlchemyError

_ENABLED = os.environ.get("ENT3_PERS_S01_TEST_ENABLED") == "1"
pytestmark = pytest.mark.skipif(
    not _ENABLED,
    reason="requires the separately approved, pinned disposable PostgreSQL cluster",
)
_REPOSITORY = Path(__file__).resolve().parents[3]
_NEW_REVISION = "e9c4a71d6b20"
_OLD_REVISION = "ad4c2b9e6f10"
_PERSISTENT_CLUSTER_IDS = {"7715809776317497387"}
_POLICIES = {
    "lifecycle_events_app_select",
    "lifecycle_events_app_insert",
    "lifecycle_events_app_scope_guard",
    "global_lifecycle_read",
    "global_lifecycle_insert",
    "lifecycle_events_global_scope_guard",
}
_MIGRATION_REQUIRED_ROLES = {
    "ent3_app",
    "ent3_approval_mutator",
    "ent3_audit_reader",
    "ent3_audit_writer",
    "ent3_backup",
    "ent3_global_event_reader",
    "ent3_global_event_writer",
    "ent3_identity_sync",
    "ent3_migrator",
    "ent3_outbox_dispatcher",
    "ent3_recovery",
    "ent3_recovery_ops",
    "ent3_recovery_service",
    "ent3_retention",
}
_APP_FORBIDDEN_SET_ROLE_TARGETS = tuple(sorted(_MIGRATION_REQUIRED_ROLES - {"ent3_app"})) + (
    "ent3_bootstrap",
)
_PROTECTED_TABLES = {
    "principal_memberships",
    "policy_versions",
    "tasks",
    "executions",
    "action_attempts",
    "approver_authority",
    "approvals",
    "approval_transitions",
    "approval_consumptions",
    "security_audit_events",
    "lifecycle_events",
    "outbox_deliveries",
    "approval_replay_tombstones",
    "retention_holds",
    "tenants",
    "projects",
    "principals",
    "restore_epochs",
    "recovery_transition_records",
}
_POLICIES_BY_TABLE = {
    **{
        table: {"tenant_project_scope"}
        for table in (
            "principal_memberships",
            "policy_versions",
            "tasks",
            "executions",
            "action_attempts",
            "approver_authority",
            "approval_consumptions",
            "outbox_deliveries",
            "retention_holds",
        )
    },
    "approvals": {"tenant_project_scope", "recovery_ops_all_approvals"},
    "approval_transitions": {
        "tenant_project_scope",
        "recovery_ops_all_approval_transitions",
    },
    "approval_replay_tombstones": {
        "tenant_project_scope",
        "recovery_ops_all_replay_tombstones",
    },
    "security_audit_events": {"tenant_project_scope", "recovery_ops_global_audit"},
    "tenants": {"tenant_scope"},
    "projects": {"project_scope"},
    "principals": {"principal_membership_scope", "audit_writer_principal_identity"},
    "restore_epochs": {
        "restore_epoch_recovery_only",
        "recovery_state_validation",
        "recovery_state_consumption",
        "recovery_ops_all_restore_epochs",
    },
    "lifecycle_events": _POLICIES,
    "recovery_transition_records": {"recovery_transition_records_ops"},
}


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.fail(f"required isolated-test setting is absent: {name}")
    return value


def _read_password(path_value: str) -> str:
    path = Path(path_value)
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        pytest.fail("isolated-test credential is not a regular non-symlink file")
    if (st.st_uid, stat.S_IMODE(st.st_mode)) != (os.getuid(), 0o600):
        pytest.fail("isolated-test credential ownership or mode is unsafe")
    value = path.read_text(encoding="utf-8").rstrip("\r\n")
    if not value:
        pytest.fail("isolated-test credential is empty")
    return value


def _connection(database: str, user: str, password_env: str) -> psycopg.Connection:
    return psycopg.connect(
        host=_required("ENT3_PERS_S01_TEST_HOST"),
        port=int(_required("ENT3_PERS_S01_TEST_PORT")),
        dbname=database,
        user=user,
        password=_read_password(_required(password_env)),
        connect_timeout=5,
        autocommit=True,
    )


def _verify_cluster_connection(
    connection: psycopg.Connection, expected_database: str = "postgres"
) -> None:
    port = int(_required("ENT3_PERS_S01_TEST_PORT"))
    if port == 55432:
        pytest.fail("refusing PERS-S01 migration test on persistent port 55432")
    expected = _required("ENT3_PERS_S01_TEST_CLUSTER_ID")
    if not re.fullmatch(r"[0-9]{10,30}", expected):
        pytest.fail("isolated PostgreSQL cluster identifier pin is malformed")
    if expected in _PERSISTENT_CLUSTER_IDS:
        pytest.fail("refusing PERS-S01 test with a persistent cluster identifier")
    row = connection.execute(
        "SELECT system_identifier::text, current_database() FROM pg_catalog.pg_control_system()"
    ).fetchone()
    if row != (expected, expected_database):
        pytest.fail("administrative connection identity does not match the isolated cluster pin")


def _verify_cluster() -> None:
    with _connection(
        "postgres",
        _required("ENT3_PERS_S01_TEST_ADMIN_USER"),
        "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE",
    ) as connection:
        _verify_cluster_connection(connection)


@contextmanager
def _disposable_database() -> Iterator[str]:
    _verify_cluster()
    database = f"ent3_pers_s01_{uuid4().hex}"
    admin_user = _required("ENT3_PERS_S01_TEST_ADMIN_USER")
    created = False
    try:
        with _connection("postgres", admin_user, "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE") as admin:
            _verify_cluster_connection(admin)
            admin.execute(
                sql.SQL("CREATE DATABASE {} OWNER ent3_migrator").format(sql.Identifier(database))
            )
            created = True
        with _connection(database, admin_user, "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE") as admin:
            _verify_cluster_connection(admin, database)
            admin.execute(
                sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(
                    sql.Identifier(database)
                )
            )
            admin.execute(
                sql.SQL(
                    "GRANT CONNECT ON DATABASE {} TO ent3_bootstrap, ent3_migrator, "
                    "ent3_app, ent3_backup"
                ).format(sql.Identifier(database))
            )
        yield database
    finally:
        if created:
            with _connection(
                "postgres", admin_user, "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE"
            ) as admin:
                _verify_cluster_connection(admin)
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                        sql.Identifier(database)
                    )
                )


def _upgrade(monkeypatch: pytest.MonkeyPatch, database: str, revision: str) -> None:
    _verify_cluster()
    monkeypatch.setenv("ENT3_MIGRATION_DB_HOST", _required("ENT3_PERS_S01_TEST_HOST"))
    monkeypatch.setenv("ENT3_MIGRATION_DB_PORT", _required("ENT3_PERS_S01_TEST_PORT"))
    monkeypatch.setenv("ENT3_MIGRATION_DB_NAME", database)
    monkeypatch.setenv("ENT3_MIGRATION_DB_USER", "ent3_migrator")
    monkeypatch.setenv(
        "ENT3_MIGRATION_DB_PASSWORD_FILE",
        _required("ENT3_PERS_S01_TEST_MIGRATOR_PASSWORD_FILE"),
    )
    config = Config(str(_REPOSITORY / "alembic.ini"))
    config.set_main_option("script_location", str(_REPOSITORY / "migrations"))
    command.upgrade(config, revision)
    _verify_cluster()


def _assert_expected_migration_database_error(error: SQLAlchemyError, message: str) -> None:
    original = getattr(error, "orig", None)
    assert original is not None, "expected a wrapped PostgreSQL error"
    assert message in str(original), f"unexpected PostgreSQL diagnostic: {original}"
    assert getattr(original, "sqlstate", None) == "P0001"


def _assert_migrator_global_role_memberships() -> None:
    admin_user = _required("ENT3_PERS_S01_TEST_ADMIN_USER")
    roles = ("ent3_global_event_reader", "ent3_global_event_writer")
    with _connection("postgres", admin_user, "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE") as admin:
        _verify_cluster_connection(admin)
        for role in roles:
            row = admin.execute(
                "SELECT pg_catalog.pg_has_role('ent3_migrator', %s, 'MEMBER'), "
                "pg_catalog.pg_has_role('ent3_migrator', %s, 'SET'), "
                "m.admin_option, m.inherit_option, m.set_option "
                "FROM pg_catalog.pg_auth_members AS m "
                "JOIN pg_catalog.pg_roles AS member ON member.oid = m.member "
                "JOIN pg_catalog.pg_roles AS granted ON granted.oid = m.roleid "
                "WHERE member.rolname = 'ent3_migrator' AND granted.rolname = %s",
                (role, role, role),
            ).fetchone()
            if row != (True, True, False, False, True):
                pytest.fail(
                    f"approved migrator SET ROLE membership is absent or inconsistent: {role}"
                )


def _grant_backup_readonly_fixture(database: str) -> None:
    """Apply the approved backup role's read-only grants in this disposable database."""
    with _connection(
        database,
        _required("ENT3_PERS_S01_TEST_ADMIN_USER"),
        "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE",
    ) as admin:
        _verify_cluster_connection(admin, database)
        admin.execute("GRANT USAGE ON SCHEMA ent3 TO ent3_backup")
        admin.execute("GRANT SELECT ON ALL TABLES IN SCHEMA ent3 TO ent3_backup")


def _event_values(
    event_id: str,
    tenant_id: str | None,
    project_id: str | None,
) -> tuple[object, ...]:
    return (
        event_id,
        tenant_id,
        project_id,
        "task",
        str(uuid4()),
        "task.submitted",
        "system_transition",
        "ent3.lifecycle",
        "1.0",
        "2026-01-01T00:00:00Z",
        "2026-01-01T00:00:00Z",
        "integration-test",
        "0.3.0",
        "internal",
        "not_required",
        "{}",
    )


def _insert_event(
    connection: psycopg.Connection,
    event_id: str,
    tenant_id: str | None,
    project_id: str | None,
) -> None:
    connection.execute(
        "INSERT INTO ent3.lifecycle_events "
        "(event_id, tenant_id, project_id, aggregate_type, aggregate_id, event_type, "
        "event_class, schema_name, schema_version, observed_at, recorded_at, source, "
        "source_version, classification, redaction_state, envelope) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)",
        _event_values(event_id, tenant_id, project_id),
    )


def _seed_scopes(connection: psycopg.Connection) -> dict[str, str]:
    tenant_a, tenant_b = str(uuid4()), str(uuid4())
    project_a, project_a2, project_b = str(uuid4()), str(uuid4()), str(uuid4())
    event_a, event_a2, event_b, event_global = (str(uuid4()) for _ in range(4))
    now = "2026-01-01T00:00:00Z"
    for tenant_id, project_id in (
        (tenant_a, project_a),
        (tenant_a, project_a2),
        (tenant_b, project_b),
    ):
        project_key = f"test:{project_id}"
        connection.execute(
            "INSERT INTO ent3.tenants (tenant_id, tenant_key, created_at, revision) "
            "VALUES (%s, %s, %s, 0) ON CONFLICT (tenant_id) DO NOTHING",
            (tenant_id, f"test:{tenant_id}", now),
        )
        connection.execute(
            "INSERT INTO ent3.projects "
            "(project_id, tenant_id, project_key, created_at, revision) "
            "VALUES (%s, %s, %s, %s, 0)",
            (project_id, tenant_id, project_key, now),
        )
    _insert_event(connection, event_a, tenant_a, project_a)
    _insert_event(connection, event_a2, tenant_a, project_a2)
    _insert_event(connection, event_b, tenant_b, project_b)
    _insert_event(connection, event_global, None, None)
    return {
        "tenant_a": tenant_a,
        "project_a": project_a,
        "event_a": event_a,
        "project_a2": project_a2,
        "event_a2": event_a2,
        "tenant_b": tenant_b,
        "project_b": project_b,
        "event_b": event_b,
        "event_global": event_global,
    }


def _has_top_level_or(expression: str) -> bool:
    depth = 0
    in_string = False
    lower = expression.lower()
    index = 0
    while index < len(expression):
        char = expression[index]
        if char == "'":
            if in_string and index + 1 < len(expression) and expression[index + 1] == "'":
                index += 2
                continue
            in_string = not in_string
        elif not in_string:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif depth == 0 and lower[index : index + 2] == "or":
                before = index == 0 or not (lower[index - 1].isalnum() or lower[index - 1] == "_")
                after_index = index + 2
                after = after_index == len(expression) or not (
                    lower[after_index].isalnum() or lower[after_index] == "_"
                )
                if before and after:
                    return True
        index += 1
    return False


def _strip_expression_outer_parens(expression: str) -> str:
    """Strip only redundant outer grouping, retaining grouping around OR terms."""
    value = expression.strip()
    while value.startswith("(") and value.endswith(")"):
        depth = 0
        in_string = False
        encloses_all = True
        index = 0
        while index < len(value):
            char = value[index]
            if char == "'":
                if in_string and index + 1 < len(value) and value[index + 1] == "'":
                    index += 2
                    continue
                in_string = not in_string
            elif not in_string:
                if char == "(":
                    depth += 1
                elif char == ")":
                    depth -= 1
                    if depth == 0 and index != len(value) - 1:
                        encloses_all = False
                        break
            index += 1
        if not encloses_all or depth != 0 or in_string:
            break
        inner = value[1:-1].strip()
        if _has_top_level_or(inner):
            break
        value = inner
    return value


def _split_top_level_and(expression: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    in_string = False
    start = 0
    index = 0
    lower = expression.lower()
    while index < len(expression):
        char = expression[index]
        if char == "'":
            if in_string and index + 1 < len(expression) and expression[index + 1] == "'":
                index += 2
                continue
            in_string = not in_string
        elif not in_string:
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif depth == 0 and lower[index : index + 3] == "and":
                before = index == 0 or not (lower[index - 1].isalnum() or lower[index - 1] == "_")
                after_index = index + 3
                after = after_index == len(expression) or not (
                    lower[after_index].isalnum() or lower[after_index] == "_"
                )
                if before and after:
                    parts.append(expression[start:index].strip())
                    start = after_index
                    index = after_index
                    continue
        index += 1
    if parts:
        parts.append(expression[start:].strip())
    return parts


def _literal_cast_parent_function(expression: str, position: int) -> str | None:
    """Return the innermost function containing an explicit text literal cast."""
    stack: list[str | None] = []
    in_string = False
    index = 0
    while index < position:
        char = expression[index]
        if char == "'":
            if in_string and index + 1 < position and expression[index + 1] == "'":
                index += 2
                continue
            in_string = not in_string
        elif not in_string:
            if char == "(":
                match = re.search(r"([a-zA-Z_][a-zA-Z_0-9]*)\s*$", expression[:index])
                stack.append(match.group(1).lower() if match is not None else None)
            elif char == ")" and stack:
                stack.pop()
        index += 1
    return stack[-1] if stack else None


def _policy_expression_tree(expression: str | None) -> object:
    """Canonicalize only redundant grouping, whitespace, and PostgreSQL text casts.

    Boolean operators, identifiers, literals, function arguments, casts to UUID,
    and all other syntax remain in the comparison. This avoids treating a changed
    predicate as equivalent merely because its parentheses were removed.
    """
    if expression is None:
        return None
    value = _strip_expression_outer_parens(expression)
    terms = _split_top_level_and(value)
    if terms:
        return ("and", tuple(_policy_expression_tree(term) for term in terms))

    compact: list[str] = []
    in_string = False
    index = 0
    while index < len(value):
        char = value[index]
        if char == "'":
            compact.append(char)
            if in_string and index + 1 < len(value) and value[index + 1] == "'":
                compact.append("'")
                index += 2
                continue
            in_string = not in_string
        elif not in_string and value[index : index + 6].lower() == "::text":
            # pg_get_expr adds explicit text casts to string constants passed to
            # these committed text functions. Preserve casts on identifiers and
            # on string literals used in predicates or other contexts.
            preceding = value[:index].rstrip()
            if preceding.endswith("'") and _literal_cast_parent_function(
                value, index
            ) in {"current_setting", "nullif"}:
                index += 6
                continue
            compact.extend(value[index : index + 6].lower())
            index += 6
            continue
        elif in_string:
            compact.append(char)
        elif not char.isspace():
            compact.append(char.lower())
        index += 1
    return "".join(compact)


def test_policy_expression_normalization_preserves_quoted_literals() -> None:
    assert _policy_expression_tree("tenant_id = 'TenantA'") != _policy_expression_tree(
        "tenant_id = 'tenanta'"
    )
    assert _policy_expression_tree("tenant_id = 'x::text'") != _policy_expression_tree(
        "tenant_id = 'x'"
    )
    assert _policy_expression_tree("tenant_id = 'it''s'::text") != _policy_expression_tree(
        "tenant_id = 'ITS'"
    )


def test_policy_expression_normalization_preserves_uuid_cast_grouping() -> None:
    catalog_expression = (
        "tenant_id=(nullif(current_setting('ent3.tenant_id',true),''))::uuid"
    )
    expected_expression = (
        "tenant_id=(NULLIF(current_setting('ent3.tenant_id', true), ''))::uuid"
    )
    ungrouped_expression = "tenant_id=NULLIF(current_setting('ent3.tenant_id', true), '')::uuid"
    other_scope_expression = (
        "tenant_id=(NULLIF(current_setting('ent3.project_id', true), ''))::uuid"
    )

    assert _policy_expression_tree(catalog_expression) == _policy_expression_tree(
        expected_expression
    )
    assert _policy_expression_tree(catalog_expression) != _policy_expression_tree(
        ungrouped_expression
    )
    assert _policy_expression_tree(catalog_expression) != _policy_expression_tree(
        other_scope_expression
    )
    assert _policy_expression_tree("tenant_id::uuid = 'TenantA'") != _policy_expression_tree(
        "tenant_id::text = 'TenantA'"
    )
    assert _policy_expression_tree("tenant_id::text = 'TenantA'") != _policy_expression_tree(
        "tenant_id = 'TenantA'"
    )
    catalog_text_arguments = (
        "tenant_id=(nullif(current_setting('ent3.tenant_id'::text,true),''::text))::uuid"
    )
    implicit_text_arguments = (
        "tenant_id=(nullif(current_setting('ent3.tenant_id',true),''))::uuid"
    )
    assert _policy_expression_tree(catalog_text_arguments) == _policy_expression_tree(
        implicit_text_arguments
    )
    assert _policy_expression_tree("tenant_id = 'TenantA'") != _policy_expression_tree(
        "tenant_id <> 'TenantA'"
    )
    assert _policy_expression_tree("tenant_id = 'TenantA'") != _policy_expression_tree(
        "tenant_id = 'tenantA'"
    )
    assert _policy_expression_tree(
        "tenant_id = 'TenantA' AND (project_id IS NULL OR project_id = 'ProjectA')"
    ) != _policy_expression_tree(
        "tenant_id = 'TenantA' AND project_id IS NULL OR project_id = 'ProjectA'"
    )


def _assert_catalog(connection: psycopg.Connection) -> None:
    role_rows = connection.execute(
        "SELECT rolname FROM pg_catalog.pg_roles WHERE rolname::text = ANY(%s)",
        (list(_MIGRATION_REQUIRED_ROLES),),
    ).fetchall()
    assert {row[0] for row in role_rows} == _MIGRATION_REQUIRED_ROLES
    outbox_dispatcher = connection.execute(
        "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolinherit, "
        "rolreplication, rolbypassrls FROM pg_catalog.pg_roles "
        "WHERE rolname = 'ent3_outbox_dispatcher'"
    ).fetchone()
    assert outbox_dispatcher == (True, False, False, False, False, False, False)

    protected = connection.execute(
        "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
        "pg_catalog.pg_get_userbyid(c.relowner) "
        "FROM pg_catalog.pg_class AS c "
        "JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'ent3' AND c.relkind IN ('r', 'p') "
        "AND c.relname::text = ANY(%s)",
        (list(_PROTECTED_TABLES),),
    ).fetchall()
    assert {row[0] for row in protected} == _PROTECTED_TABLES
    assert all(row[1:] == (True, True, "ent3_migrator") for row in protected)

    policy_rows = connection.execute(
        "SELECT tablename, policyname FROM pg_catalog.pg_policies "
        "WHERE schemaname = 'ent3' AND tablename = ANY(%s)",
        (list(_PROTECTED_TABLES),),
    ).fetchall()
    actual_policy_inventory = {(table, policy) for table, policy in policy_rows}
    expected_policy_inventory = {
        (table, policy)
        for table, policies_for_table in _POLICIES_BY_TABLE.items()
        for policy in policies_for_table
    }
    assert actual_policy_inventory == expected_policy_inventory

    public_grants = connection.execute(
        "SELECT 'table:' || c.relname || ':' || acl.privilege_type "
        "FROM pg_catalog.pg_class AS c "
        "JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace "
        "CROSS JOIN LATERAL pg_catalog.aclexplode("
        "COALESCE(c.relacl, pg_catalog.acldefault('r', c.relowner))"
        ") AS acl "
        "WHERE n.nspname = 'ent3' AND c.relname::text = ANY(%s) AND acl.grantee = 0 "
        "UNION ALL "
        "SELECT 'column:' || c.relname || '.' || a.attname || ':' || acl.privilege_type "
        "FROM pg_catalog.pg_class AS c "
        "JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace "
        "JOIN pg_catalog.pg_attribute AS a ON a.attrelid = c.oid "
        "CROSS JOIN LATERAL pg_catalog.aclexplode(a.attacl) AS acl "
        "WHERE n.nspname = 'ent3' AND c.relname::text = ANY(%s) "
        "AND a.attnum > 0 AND NOT a.attisdropped AND acl.grantee = 0",
        (list(_PROTECTED_TABLES), list(_PROTECTED_TABLES)),
    ).fetchall()
    assert public_grants == []

    policies = connection.execute(
        "SELECT policyname, permissive, roles::text[], cmd, qual, with_check "
        "FROM pg_catalog.pg_policies "
        "WHERE schemaname = 'ent3' AND tablename = 'lifecycle_events'"
    ).fetchall()
    by_name = {row[0]: row[1:] for row in policies}
    assert set(by_name) == _POLICIES
    assert len(policies) == len(_POLICIES)
    # PostgreSQL 18's catalog deparser encloses NULLIF before applying the UUID
    # cast. Keep the comparison exact rather than stripping inner parentheses.
    app_tenant = "tenant_id=(nullif(current_setting('ent3.tenant_id',true),''))::uuid"
    app_project = "project_id=(nullif(current_setting('ent3.project_id',true),''))::uuid"
    app_scope = (
        "and",
        (
            app_tenant,
            app_project,
        ),
    )
    global_scope = ("and", ("tenant_idisnull", "project_idisnull"))
    expected = {
        "lifecycle_events_app_select": ("PERMISSIVE", ["ent3_app"], "SELECT", app_scope, None),
        "lifecycle_events_app_insert": ("PERMISSIVE", ["ent3_app"], "INSERT", None, app_scope),
        "lifecycle_events_app_scope_guard": (
            "RESTRICTIVE",
            ["ent3_app"],
            "ALL",
            app_scope,
            app_scope,
        ),
        "global_lifecycle_read": (
            "PERMISSIVE",
            ["ent3_global_event_reader"],
            "SELECT",
            global_scope,
            None,
        ),
        "global_lifecycle_insert": (
            "PERMISSIVE",
            ["ent3_global_event_writer"],
            "INSERT",
            None,
            global_scope,
        ),
        "lifecycle_events_global_scope_guard": (
            "RESTRICTIVE",
            ["ent3_global_event_reader", "ent3_global_event_writer"],
            "ALL",
            global_scope,
            global_scope,
        ),
    }
    for name, (permissive, roles, command_name, qual, with_check) in expected.items():
        actual = by_name[name]
        assert actual[0] == permissive
        assert set(actual[1]) == set(roles)
        assert actual[2] == command_name
        assert _policy_expression_tree(actual[3]) == qual
        assert _policy_expression_tree(actual[4]) == with_check

    privilege_cursor = connection.execute(
        "SELECT "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', 'SELECT') "
        "AS app_table_select, "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', 'INSERT') "
        "AS app_table_insert, "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', 'UPDATE') "
        "AS app_table_update, "
        "pg_catalog.has_any_column_privilege('ent3_app', 'ent3.lifecycle_events', 'UPDATE') "
        "AS app_any_column_update, "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', 'DELETE') "
        "AS app_table_delete, "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', 'TRUNCATE') "
        "AS app_table_truncate, "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', 'REFERENCES') "
        "AS app_table_references, "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', 'TRIGGER') "
        "AS app_table_trigger, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'SELECT') AS reader_table_select, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'INSERT') AS reader_table_insert, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'UPDATE') AS reader_table_update, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'DELETE') AS reader_table_delete, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'TRUNCATE') AS reader_table_truncate, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'REFERENCES') AS reader_table_references, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'TRIGGER') AS reader_table_trigger, "
        "pg_catalog.has_any_column_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'INSERT') AS reader_any_column_insert, "
        "pg_catalog.has_any_column_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'UPDATE') AS reader_any_column_update, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'SELECT') AS writer_table_select, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'INSERT') AS writer_table_insert, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'UPDATE') AS writer_table_update, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'DELETE') AS writer_table_delete, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'TRUNCATE') AS writer_table_truncate, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'REFERENCES') AS writer_table_references, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'TRIGGER') AS writer_table_trigger, "
        "pg_catalog.has_any_column_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'SELECT') AS writer_any_column_select, "
        "pg_catalog.has_any_column_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'UPDATE') AS writer_any_column_update, "
        "pg_catalog.has_table_privilege('ent3_app', 'ent3.lifecycle_events', "
        "'SELECT WITH GRANT OPTION') AS app_select_grant_option, "
        "pg_catalog.has_table_privilege('ent3_global_event_reader', "
        "'ent3.lifecycle_events', 'SELECT WITH GRANT OPTION') AS reader_select_grant_option, "
        "pg_catalog.has_table_privilege('ent3_global_event_writer', "
        "'ent3.lifecycle_events', 'INSERT WITH GRANT OPTION') AS writer_insert_grant_option"
    )
    actual_privileges = dict(
        zip(
            (column.name for column in privilege_cursor.description),
            privilege_cursor.fetchone(),
            strict=True,
        )
    )
    expected_privileges = {
        "app_table_select": True,
        "app_table_insert": True,
        "app_table_update": False,
        "app_any_column_update": False,
        "app_table_delete": False,
        "app_table_truncate": False,
        "app_table_references": False,
        "app_table_trigger": False,
        "reader_table_select": True,
        "reader_table_insert": False,
        "reader_table_update": False,
        "reader_table_delete": False,
        "reader_table_truncate": False,
        "reader_table_references": False,
        "reader_table_trigger": False,
        "reader_any_column_insert": False,
        "reader_any_column_update": False,
        "writer_table_select": False,
        "writer_table_insert": True,
        "writer_table_update": False,
        "writer_table_delete": False,
        "writer_table_truncate": False,
        "writer_table_references": False,
        "writer_table_trigger": False,
        "writer_any_column_select": False,
        "writer_any_column_update": False,
        "app_select_grant_option": False,
        "reader_select_grant_option": False,
        "writer_insert_grant_option": False,
    }
    assert actual_privileges.keys() == expected_privileges.keys()
    for privilege_name, expected_value in expected_privileges.items():
        actual_value = actual_privileges[privilege_name]
        assert actual_value is expected_value, (
            f"{privilege_name}: expected {expected_value}, got {actual_value}"
        )

    app_role_memberships = connection.execute(
        "SELECT role_name FROM unnest(%s::text[]) AS role_name "
        "WHERE pg_catalog.pg_has_role('ent3_app', role_name, 'MEMBER')",
        (list(_APP_FORBIDDEN_SET_ROLE_TARGETS),),
    ).fetchall()
    assert app_role_memberships == []

    migrator_memberships = connection.execute(
        "SELECT granted.rolname, m.admin_option, m.inherit_option, m.set_option "
        "FROM pg_catalog.pg_auth_members AS m "
        "JOIN pg_catalog.pg_roles AS member ON member.oid = m.member "
        "JOIN pg_catalog.pg_roles AS granted ON granted.oid = m.roleid "
        "WHERE member.rolname = 'ent3_migrator' ORDER BY granted.rolname"
    ).fetchall()
    assert migrator_memberships == [
        (name, False, False, True)
        for name in (
            "ent3_approval_mutator",
            "ent3_audit_writer",
            "ent3_global_event_reader",
            "ent3_global_event_writer",
            "ent3_recovery_ops",
        )
    ]
    assert connection.execute(
        "SELECT count(*) FROM pg_catalog.pg_auth_members AS m "
        "JOIN pg_catalog.pg_roles AS member ON member.oid = m.member "
        "JOIN pg_catalog.pg_roles AS granted ON granted.oid = m.roleid "
        "WHERE member.rolname IN ('ent3_app', 'ent3_global_event_reader', "
        "'ent3_global_event_writer', 'ent3_outbox_dispatcher') "
        "OR granted.rolname IN ('ent3_app', 'ent3_outbox_dispatcher') "
        "OR (granted.rolname IN ('ent3_global_event_reader', 'ent3_global_event_writer') "
        "AND member.rolname <> 'ent3_migrator')"
    ).fetchone() == (0,)

    backup_role = connection.execute(
        "SELECT oid, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
        "rolinherit, rolreplication, rolbypassrls "
        "FROM pg_catalog.pg_roles WHERE rolname = 'ent3_backup'"
    ).fetchone()
    assert backup_role is not None, "isolated backup-role compatibility case is mandatory"
    backup_oid, *backup_attributes = backup_role
    assert backup_attributes == [True, False, False, False, False, False, True]
    backup_privileges = connection.execute(
        "SELECT c.relname, pg_catalog.has_table_privilege('ent3_backup', c.oid, 'SELECT'), "
        "pg_catalog.has_table_privilege('ent3_backup', c.oid, 'INSERT'), "
        "pg_catalog.has_table_privilege('ent3_backup', c.oid, 'UPDATE'), "
        "pg_catalog.has_table_privilege('ent3_backup', c.oid, 'DELETE'), "
        "pg_catalog.has_table_privilege('ent3_backup', c.oid, 'TRUNCATE'), "
        "pg_catalog.has_table_privilege('ent3_backup', c.oid, 'REFERENCES'), "
        "pg_catalog.has_table_privilege('ent3_backup', c.oid, 'TRIGGER'), "
        "pg_catalog.has_table_privilege('ent3_backup', c.oid, 'SELECT WITH GRANT OPTION') "
        ", EXISTS (SELECT 1 FROM pg_catalog.pg_attribute AS a "
        "WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped "
        "AND pg_catalog.has_column_privilege('ent3_backup', c.oid, a.attnum, "
        "'SELECT WITH GRANT OPTION')) "
        "FROM pg_catalog.pg_class AS c JOIN pg_catalog.pg_namespace AS n "
        "ON n.oid = c.relnamespace WHERE n.nspname = 'ent3' "
        "AND c.relkind IN ('r', 'p') ORDER BY c.relname"
    ).fetchall()
    assert {row[0] for row in backup_privileges} == _PROTECTED_TABLES
    assert all(
        row[1:] == (True, False, False, False, False, False, False, False, False)
        for row in backup_privileges
    )
    assert connection.execute(
        "SELECT count(*) FROM pg_catalog.pg_auth_members WHERE member = %s OR roleid = %s",
        (backup_oid, backup_oid),
    ).fetchone() == (0,)
    assert connection.execute(
        "SELECT pg_catalog.has_schema_privilege('ent3_backup', 'ent3', 'CREATE'), "
        "EXISTS (SELECT 1 FROM pg_catalog.pg_proc AS p "
        "JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace "
        "WHERE n.nspname = 'ent3' AND "
        "pg_catalog.has_function_privilege('ent3_backup', p.oid, 'EXECUTE')), "
        "EXISTS (SELECT 1 FROM pg_catalog.pg_class AS c "
        "JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'ent3' AND c.relowner = "
        "(SELECT oid FROM pg_catalog.pg_roles WHERE rolname = 'ent3_backup'))"
    ).fetchone() == (False, False, False)


def test_fresh_migration_catalog_and_owner_default_deny(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _disposable_database() as database:
        _upgrade(monkeypatch, database, "head")
        _grant_backup_readonly_fixture(database)
        with _connection(
            database, "ent3_bootstrap", "ENT3_PERS_S01_TEST_BOOTSTRAP_PASSWORD_FILE"
        ) as admin:
            seeded = _seed_scopes(admin)
        with _connection(
            database, "ent3_migrator", "ENT3_PERS_S01_TEST_MIGRATOR_PASSWORD_FILE"
        ) as migrator:
            _assert_catalog(migrator)
            assert migrator.execute(
                "SELECT pg_catalog.row_security_active('ent3.lifecycle_events'::regclass), "
                "count(*) FROM ent3.lifecycle_events"
            ).fetchone() == (True, 0)
            assert migrator.execute(
                "SELECT pg_catalog.has_table_privilege('ent3_app', "
                "'ent3.lifecycle_events', 'SELECT'), "
                "pg_catalog.has_table_privilege('ent3_app', "
                "'ent3.lifecycle_events', 'INSERT'), "
                "pg_catalog.has_table_privilege('ent3_app', "
                "'ent3.lifecycle_events', 'UPDATE'), "
                "pg_catalog.has_any_column_privilege('ent3_app', "
                "'ent3.lifecycle_events', 'UPDATE')"
            ).fetchone() == (True, True, False, False)
        with _connection(
            database, "ent3_backup", "ENT3_PERS_S01_TEST_BACKUP_PASSWORD_FILE"
        ) as backup:
            assert backup.execute(
                "SELECT count(*) FROM ent3.lifecycle_events "
                "WHERE tenant_id IS NOT NULL AND project_id IS NOT NULL"
            ).fetchone() == (3,)
            assert backup.execute(
                "SELECT count(*) FROM ent3.lifecycle_events "
                "WHERE tenant_id IS NULL AND project_id IS NULL"
            ).fetchone() == (1,)
            assert backup.execute(
                "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = ANY(%s::uuid[])",
                ([seeded["event_a"], seeded["event_a2"], seeded["event_b"]],),
            ).fetchone() == (3,)
            assert backup.execute(
                "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = %s",
                (seeded["event_global"],),
            ).fetchone() == (1,)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                backup.execute("INSERT INTO ent3.lifecycle_events DEFAULT VALUES")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                backup.execute("UPDATE ent3.lifecycle_events SET event_type = event_type")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                backup.execute("DELETE FROM ent3.lifecycle_events")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                backup.execute("TRUNCATE ent3.lifecycle_events")
        assert seeded["event_global"]


def test_upgrade_reproduces_pre_fix_gap_then_enforces_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _disposable_database() as database:
        _upgrade(monkeypatch, database, _OLD_REVISION)
        with _connection(
            database, "ent3_bootstrap", "ENT3_PERS_S01_TEST_BOOTSTRAP_PASSWORD_FILE"
        ) as admin:
            pre_fix = admin.execute(
                "SELECT c.relrowsecurity, c.relforcerowsecurity "
                "FROM pg_catalog.pg_class AS c "
                "WHERE c.oid = 'ent3.lifecycle_events'::regclass"
            ).fetchone()
            assert pre_fix == (False, False)
            seeded = _seed_scopes(admin)

        with _connection(database, "ent3_app", "ENT3_PERS_S01_TEST_APP_PASSWORD_FILE") as app:
            # Reproduce the pre-fix failure: no context still exposes a known
            # other-project event when RLS has not yet been enabled.
            assert app.execute(
                "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = %s",
                (seeded["event_b"],),
            ).fetchone() == (1,)

        _upgrade(monkeypatch, database, "head")
        _grant_backup_readonly_fixture(database)
        with _connection(database, "ent3_app", "ENT3_PERS_S01_TEST_APP_PASSWORD_FILE") as app:
            _assert_catalog(app)
            assert app.execute(
                "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = %s",
                (seeded["event_b"],),
            ).fetchone() == (0,)
            with app.transaction():
                app.execute(
                    "SELECT set_config('ent3.tenant_id', %s, true), "
                    "set_config('ent3.project_id', %s, true)",
                    (seeded["tenant_a"], seeded["project_a"]),
                )
                assert app.execute(
                    "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = %s",
                    (seeded["event_a"],),
                ).fetchone() == (1,)
                assert app.execute(
                    "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = %s",
                    (seeded["event_a2"],),
                ).fetchone() == (0,)
                assert app.execute(
                    "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = %s",
                    (seeded["event_b"],),
                ).fetchone() == (0,)
                assert app.execute(
                    "SELECT count(*) FROM ent3.lifecycle_events "
                    "WHERE tenant_id IS NULL AND project_id IS NULL"
                ).fetchone() == (0,)
                # Correct-scope append succeeds without RETURNING.
                _insert_event(app, str(uuid4()), seeded["tenant_a"], seeded["project_a"])
            assert app.execute(
                "SELECT current_setting('ent3.tenant_id', true), "
                "current_setting('ent3.project_id', true)"
            ).fetchone() in ((None, None), ("", ""))
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with app.transaction():
                    app.execute(
                        "SELECT set_config('ent3.tenant_id', %s, true), "
                        "set_config('ent3.project_id', %s, true)",
                        (seeded["tenant_a"], seeded["project_a"]),
                    )
                    _insert_event(app, str(uuid4()), seeded["tenant_a"], seeded["project_a2"])
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with app.transaction():
                    app.execute(
                        "SELECT set_config('ent3.tenant_id', %s, true), "
                        "set_config('ent3.project_id', %s, true)",
                        (seeded["tenant_a"], seeded["project_a"]),
                    )
                    _insert_event(
                        app,
                        str(uuid4()),
                        None,
                        None,
                    )
            with pytest.raises(RuntimeError, match="rollback scope reset"):
                with app.transaction():
                    app.execute(
                        "SELECT set_config('ent3.tenant_id', %s, true), "
                        "set_config('ent3.project_id', %s, true)",
                        (seeded["tenant_a"], seeded["project_a"]),
                    )
                    raise RuntimeError("rollback scope reset")
            assert app.execute(
                "SELECT current_setting('ent3.tenant_id', true), "
                "current_setting('ent3.project_id', true)"
            ).fetchone() in ((None, None), ("", ""))
            with pytest.raises(psycopg.errors.InvalidTextRepresentation):
                with app.transaction():
                    app.execute(
                        "SELECT set_config('ent3.tenant_id', 'not-a-uuid', true), "
                        "set_config('ent3.project_id', %s, true)",
                        (seeded["project_a"],),
                    )
                    app.execute("SELECT count(*) FROM ent3.lifecycle_events").fetchone()
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with app.transaction():
                    app.execute("UPDATE ent3.lifecycle_events SET event_type = event_type")

        assert seeded["tenant_b"] and seeded["project_b"]
        with _connection(database, "ent3_app", "ENT3_PERS_S01_TEST_APP_PASSWORD_FILE") as app:
            for role in _APP_FORBIDDEN_SET_ROLE_TARGETS:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    app.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(role)))


def test_global_role_boundaries_and_insert_returning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _disposable_database() as database:
        _upgrade(monkeypatch, database, "head")
        with _connection(
            database, "ent3_bootstrap", "ENT3_PERS_S01_TEST_BOOTSTRAP_PASSWORD_FILE"
        ) as admin:
            seeded = _seed_scopes(admin)
        _assert_migrator_global_role_memberships()
        with _connection(
            database, "ent3_migrator", "ENT3_PERS_S01_TEST_MIGRATOR_PASSWORD_FILE"
        ) as migrator:
            global_id = str(uuid4())
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with migrator.transaction():
                    migrator.execute("SET LOCAL ROLE ent3_global_event_reader")
                    migrator.execute("INSERT INTO ent3.lifecycle_events DEFAULT VALUES")

            with migrator.transaction():
                migrator.execute("SET LOCAL ROLE ent3_global_event_reader")
                assert migrator.execute(
                    "SELECT count(*) FROM ent3.lifecycle_events "
                    "WHERE tenant_id IS NULL AND project_id IS NULL"
                ).fetchone() == (1,)
                assert migrator.execute(
                    "SELECT count(*) FROM ent3.lifecycle_events WHERE event_id = %s",
                    (seeded["event_a"],),
                ).fetchone() == (0,)

            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with migrator.transaction():
                    migrator.execute("SET LOCAL ROLE ent3_global_event_writer")
                    migrator.execute("SELECT count(*) FROM ent3.lifecycle_events")

            with migrator.transaction():
                migrator.execute("SET LOCAL ROLE ent3_global_event_writer")
                _insert_event(migrator, global_id, None, None)

            # The scope pair and project FK are valid, but the writer's
            # restrictive global policy rejects this cross-scope insert.
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with migrator.transaction():
                    migrator.execute("SET LOCAL ROLE ent3_global_event_writer")
                    values = _event_values(str(uuid4()), seeded["tenant_a"], seeded["project_a"])
                    migrator.execute(
                        "INSERT INTO ent3.lifecycle_events "
                        "(event_id, tenant_id, project_id, aggregate_type, aggregate_id, "
                        "event_type, event_class, schema_name, schema_version, observed_at, "
                        "recorded_at, source, source_version, classification, redaction_state, "
                        "envelope) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                        "%s, %s, %s, %s, %s::jsonb)",
                        values,
                    )

            # An authorized global insert without RETURNING succeeds. RETURNING
            # requires SELECT and must fail for this INSERT-only capability.
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                with migrator.transaction():
                    migrator.execute("SET LOCAL ROLE ent3_global_event_writer")
                    values = _event_values(str(uuid4()), None, None)
                    migrator.execute(
                        "INSERT INTO ent3.lifecycle_events "
                        "(event_id, tenant_id, project_id, aggregate_type, aggregate_id, "
                        "event_type, event_class, schema_name, schema_version, observed_at, "
                        "recorded_at, source, source_version, classification, redaction_state, "
                        "envelope) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                        "%s, %s, %s, %s, %s::jsonb) RETURNING event_id",
                        values,
                    )
            assert global_id


def test_migration_precondition_failure_leaves_old_revision_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _disposable_database() as database:
        _upgrade(monkeypatch, database, _OLD_REVISION)
        with _connection(
            database,
            _required("ENT3_PERS_S01_TEST_ADMIN_USER"),
            "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE",
        ) as admin:
            admin.execute("ALTER TABLE ent3.lifecycle_events ENABLE ROW LEVEL SECURITY")

        with pytest.raises(SQLAlchemyError) as failure:
            _upgrade(monkeypatch, database, "head")
        _assert_expected_migration_database_error(
            failure.value, "PERS-S01 precondition failed: unexpected existing RLS state"
        )

        with _connection(
            database,
            _required("ENT3_PERS_S01_TEST_ADMIN_USER"),
            "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE",
        ) as admin:
            assert admin.execute("SELECT version_num FROM alembic_version").fetchone() == (
                _OLD_REVISION,
            )
            assert admin.execute(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_catalog.pg_class "
                "WHERE oid = 'ent3.lifecycle_events'::regclass"
            ).fetchone() == (True, False)
            assert admin.execute(
                "SELECT count(*) FROM pg_catalog.pg_policies "
                "WHERE schemaname = 'ent3' AND tablename = 'lifecycle_events'"
            ).fetchone() == (2,)
            assert admin.execute(
                "SELECT pg_catalog.has_table_privilege('ent3_app', "
                "'ent3.lifecycle_events', 'UPDATE')"
            ).fetchone() == (True,)


def test_ddl_failure_rolls_back_entire_lifecycle_rls_migration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _disposable_database() as database:
        _upgrade(monkeypatch, database, _OLD_REVISION)
        with _connection(
            database,
            _required("ENT3_PERS_S01_TEST_ADMIN_USER"),
            "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE",
        ) as admin:
            admin.execute(
                "CREATE FUNCTION public.pers_s01_abort_policy_ddl() "
                "RETURNS event_trigger LANGUAGE plpgsql AS $$ "
                "BEGIN IF TG_TAG = 'CREATE POLICY' THEN "
                "RAISE EXCEPTION 'injected PERS-S01 atomicity failure'; "
                "END IF; END $$"
            )
            admin.execute(
                "CREATE EVENT TRIGGER pers_s01_abort_policy_ddl "
                "ON ddl_command_start WHEN TAG IN ('CREATE POLICY') "
                "EXECUTE FUNCTION public.pers_s01_abort_policy_ddl()"
            )

        try:
            with pytest.raises(SQLAlchemyError) as failure:
                _upgrade(monkeypatch, database, "head")
            _assert_expected_migration_database_error(
                failure.value, "injected PERS-S01 atomicity failure"
            )
        finally:
            with _connection(
                database,
                _required("ENT3_PERS_S01_TEST_ADMIN_USER"),
                "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE",
            ) as admin:
                admin.execute("DROP EVENT TRIGGER IF EXISTS pers_s01_abort_policy_ddl")
                admin.execute("DROP FUNCTION IF EXISTS public.pers_s01_abort_policy_ddl()")

        with _connection(
            database,
            _required("ENT3_PERS_S01_TEST_ADMIN_USER"),
            "ENT3_PERS_S01_TEST_ADMIN_PASSWORD_FILE",
        ) as admin:
            assert admin.execute("SELECT version_num FROM alembic_version").fetchone() == (
                _OLD_REVISION,
            )
            assert admin.execute(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_catalog.pg_class "
                "WHERE oid = 'ent3.lifecycle_events'::regclass"
            ).fetchone() == (False, False)
            assert admin.execute(
                "SELECT policyname FROM pg_catalog.pg_policies "
                "WHERE schemaname = 'ent3' AND tablename = 'lifecycle_events' "
                "ORDER BY policyname"
            ).fetchall() == [("global_lifecycle_insert",), ("global_lifecycle_read",)]
            assert admin.execute(
                "SELECT pg_catalog.has_table_privilege('ent3_app', "
                "'ent3.lifecycle_events', 'UPDATE'), "
                "pg_catalog.has_any_column_privilege('ent3_app', "
                "'ent3.lifecycle_events', 'UPDATE')"
            ).fetchone() == (True, True)


def test_forward_only_downgrade_protection(monkeypatch: pytest.MonkeyPatch) -> None:
    with _disposable_database() as database:
        _upgrade(monkeypatch, database, "head")
        _grant_backup_readonly_fixture(database)
        monkeypatch.setenv("ENT3_MIGRATION_DB_HOST", _required("ENT3_PERS_S01_TEST_HOST"))
        monkeypatch.setenv("ENT3_MIGRATION_DB_PORT", _required("ENT3_PERS_S01_TEST_PORT"))
        monkeypatch.setenv("ENT3_MIGRATION_DB_NAME", database)
        monkeypatch.setenv("ENT3_MIGRATION_DB_USER", "ent3_migrator")
        monkeypatch.setenv(
            "ENT3_MIGRATION_DB_PASSWORD_FILE",
            _required("ENT3_PERS_S01_TEST_MIGRATOR_PASSWORD_FILE"),
        )
        config = Config(str(_REPOSITORY / "alembic.ini"))
        config.set_main_option("script_location", str(_REPOSITORY / "migrations"))
        with pytest.raises(RuntimeError, match="forward-only"):
            command.downgrade(config, _OLD_REVISION)
        with _connection(
            database, "ent3_migrator", "ENT3_PERS_S01_TEST_MIGRATOR_PASSWORD_FILE"
        ) as migrator:
            assert migrator.execute("SELECT version_num FROM alembic_version").fetchone() == (
                _NEW_REVISION,
            )
            _assert_catalog(migrator)
