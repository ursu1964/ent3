"""remove inherited and historical grants from approval consumption overloads

Revision ID: 6c2a8b7d4e91
Revises: 5b6ec9d81340
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision = "6c2a8b7d4e91"
down_revision = "5b6ec9d81340"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute(
        """
        DO $migration$
        DECLARE fn record; grant_row record;
        BEGIN
            FOR fn IN
                SELECT p.oid::regprocedure AS signature, p.proowner,
                       coalesce(p.proacl, acldefault('f', p.proowner)) AS acl
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'ent3' AND p.proname = 'consume_approval'
            LOOP
                EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', fn.signature);
                FOR grant_row IN
                    SELECT DISTINCT a.grantee
                    FROM aclexplode(fn.acl) AS a
                    WHERE a.privilege_type = 'EXECUTE'
                      AND a.grantee <> 0
                      AND a.grantee <> fn.proowner
                LOOP
                    EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %I',
                                   fn.signature, pg_get_userbyid(grant_row.grantee));
                END LOOP;
            END LOOP;
        END
        $migration$
        """
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION "
        "ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint) "
        "TO ent3_recovery"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    # Keep the application and PUBLIC execution boundary closed on downgrade.
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute(
        "REVOKE ALL ON FUNCTION "
        "ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint) "
        "FROM ent3_recovery"
    )
    op.execute("RESET ROLE")
