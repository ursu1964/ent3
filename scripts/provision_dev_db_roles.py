"""Provision ENT3 local PostgreSQL roles without exposing passwords to the shell."""

from __future__ import annotations

from pathlib import Path

import psycopg
from psycopg import sql

SECRET_DIR = Path("/home/user/.config/ent3/secrets")
BOOTSTRAP_FILE = SECRET_DIR / "postgres_bootstrap_password"
LOGIN_ROLES = {
    "ent3_migrator": SECRET_DIR / "postgres_migrator_password",
    "ent3_app": SECRET_DIR / "postgres_app_password",
}
GROUP_ROLES = (
    "ent3_approval_mutator",
    "ent3_audit_writer",
    "ent3_recovery",
    "ent3_recovery_ops",
    "ent3_retention",
    "ent3_audit_reader",
    "ent3_outbox_dispatcher",
    "ent3_global_event_reader",
    "ent3_global_event_writer",
    "ent3_identity_sync",
)


def main() -> None:
    bootstrap_password = BOOTSTRAP_FILE.read_text(encoding="utf-8").rstrip("\r\n")
    if not bootstrap_password:
        raise RuntimeError("bootstrap password file is empty")
    with psycopg.connect(
        host="127.0.0.1",
        port=55432,
        dbname="ent3_dev",
        user="ent3_bootstrap",
        password=bootstrap_password,
        connect_timeout=5,
        autocommit=True,
    ) as connection:
        existing = set(
            connection.execute(
                "SELECT rolname FROM pg_roles WHERE rolname LIKE 'ent3_%'"
            ).fetchall()
        )
        names = {row[0] for row in existing}
        expected = set(LOGIN_ROLES) | set(GROUP_ROLES)
        if names & expected:
            raise RuntimeError(
                "one or more target ENT3 roles already exist; refusing to replace them"
            )

        for role in GROUP_ROLES:
            connection.execute(
                sql.SQL(
                    "CREATE ROLE {} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOINHERIT NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role))
            )
        for role in LOGIN_ROLES:
            connection.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role))
            )
            password = LOGIN_ROLES[role].read_bytes().strip()
            if not password:
                raise RuntimeError(f"restricted credential file for {role} is empty")
            # libpq negotiates and transmits a SCRAM verifier, not the cleartext password.
            connection.pgconn.change_password(role.encode(), password)

        connection.execute("GRANT ent3_audit_writer TO ent3_approval_mutator")
        for group_role in GROUP_ROLES:
            connection.execute(
                sql.SQL("GRANT {} TO ent3_migrator").format(sql.Identifier(group_role))
            )
        connection.execute("REVOKE CONNECT ON DATABASE ent3_dev FROM PUBLIC")
        connection.execute("ALTER DATABASE ent3_dev OWNER TO ent3_migrator")
        connection.execute("CREATE DATABASE ent3_test OWNER ent3_migrator")
        connection.execute("REVOKE CONNECT ON DATABASE ent3_test FROM PUBLIC")
        connection.execute("GRANT CONNECT ON DATABASE ent3_dev, ent3_test TO ent3_app")
        connection.execute("GRANT CONNECT ON DATABASE ent3_test TO ent3_migrator")
        print("Provisioned ENT3 database roles and isolated ent3_test database.")


if __name__ == "__main__":
    main()
