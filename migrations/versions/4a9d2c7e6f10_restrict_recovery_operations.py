"""restrict recovery operations to the recovery authority role

Revision ID: 4a9d2c7e6f10
Revises: 91d8a4c02e6f
Create Date: 2026-12-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "4a9d2c7e6f10"
down_revision = "91d8a4c02e6f"
branch_labels = None
depends_on = None


_CONSUME_SIGNATURE = (
    "ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint)"
)
_CONSUME_DECLARATION = """
ent3.consume_approval(
    p_approval_id text, p_task_id uuid, p_execution_id uuid, p_action_attempt_id uuid,
    p_requester_id text, p_action text, p_resource_id text, p_policy_version text,
    p_idempotency_key text, p_request_digest bytea, p_correlation_id text,
    p_expected_revision bigint
)
"""


def upgrade() -> None:
    op.add_column(
        "restore_epochs",
        sa.Column("authority_generation", sa.BigInteger(), nullable=True),
        schema="ent3",
    )
    op.add_column(
        "restore_epochs",
        sa.Column("recovery_state_digest", sa.LargeBinary(length=32), nullable=True),
        schema="ent3",
    )
    op.add_column(
        "restore_epochs",
        sa.Column("authorization_expires_at", sa.DateTime(timezone=True), nullable=True),
        schema="ent3",
    )
    op.create_check_constraint(
        op.f("ck_restore_epochs_recovery_evidence_consistent"),
        "restore_epochs",
        "(authority_generation IS NULL AND recovery_state_digest IS NULL "
        "AND authorization_expires_at IS NULL) OR "
        "(authority_generation >= 1 AND octet_length(recovery_state_digest) = 32 "
        "AND authorization_expires_at IS NOT NULL)",
        schema="ent3",
    )

    op.execute("GRANT SELECT ON ent3.restore_epochs TO ent3_approval_mutator")
    op.execute(
        "CREATE POLICY recovery_state_validation ON ent3.restore_epochs "
        "FOR SELECT TO ent3_approval_mutator USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION ent3.lock_current_recovery_state()
        RETURNS TABLE(
            restore_epoch uuid,
            authority_generation bigint,
            recovery_state_digest bytea,
            authorization_expires_at timestamptz
        )
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        BEGIN
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            RETURN QUERY
            SELECT e.restore_epoch, e.authority_generation,
                   e.recovery_state_digest, e.authorization_expires_at
            FROM ent3.restore_epochs AS e
            WHERE e.current IS TRUE
            ORDER BY e.restore_epoch
            LIMIT 1;
        END
        $function$
        """
    )
    op.execute("ALTER FUNCTION ent3.lock_current_recovery_state() OWNER TO ent3_approval_mutator")
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute("REVOKE ALL ON FUNCTION ent3.lock_current_recovery_state() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION ent3.lock_current_recovery_state() TO ent3_recovery")
    op.execute("RESET ROLE")

    # Keep the existing consumption body fail-closed while ensuring every future
    # implementation takes the same transaction-scoped recovery-state lock first.
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_CONSUME_DECLARATION} RETURNS TABLE(
            outcome text, consumption_id uuid, approval_revision bigint,
            approver_id text, historical boolean
        )
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog, ent3
        SET row_security = on
        AS $function$
        BEGIN
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, NULL::bigint,
                                NULL::text, false;
        END
        $function$
        """
    )

    # Revoke execute from every overload. The repository currently has exactly one; any
    # additional historical overload stays disabled and is surfaced by the catalog test.
    op.execute(
        """
        DO $migration$
        DECLARE fn record;
        BEGIN
            FOR fn IN
                SELECT p.oid::regprocedure AS signature
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'ent3' AND p.proname = 'consume_approval'
            LOOP
                EXECUTE format(
                    'REVOKE ALL ON FUNCTION %s FROM PUBLIC, ent3_app, ent3_recovery',
                    fn.signature
                );
            END LOOP;
        END
        $migration$
        """
    )
    op.execute(f"GRANT EXECUTE ON FUNCTION {_CONSUME_SIGNATURE} TO ent3_recovery")
    op.execute("RESET ROLE")

    # Recovery state changes must only occur through a future controlled operation.
    # ent3_recovery remains a NOLOGIN service capability role, not an unrestricted DML role.
    op.execute(
        "REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ent3.restore_epochs, "
        "ent3.approval_replay_tombstones FROM ent3_recovery"
    )

    # Revocation and consumption use one lock order: recovery state, then approval row.
    # The lock is acquired before transition_approval takes its row lock.
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ent3.transition_approval(
            p_approval_id text, p_previous_status text, p_new_status text,
            p_actor_id text, p_reason_code text, p_expected_revision bigint
        ) RETURNS text
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog, ent3
        SET row_security = on
        AS $function$
        DECLARE a ent3.approvals%ROWTYPE; v_now timestamptz := clock_timestamp();
        BEGIN
            IF p_new_status = 'revoked' THEN
                PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            END IF;
            SELECT * INTO a FROM ent3.approvals
            WHERE approval_id = p_approval_id
              AND tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
              AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid
            FOR UPDATE;
            IF NOT FOUND OR a.revision <> p_expected_revision OR a.status <> p_previous_status THEN
                RETURN 'state_conflict';
            END IF;
            IF (p_previous_status, p_new_status) NOT IN
              (('pending','approved'), ('pending','rejected'), ('pending','cancelled'),
               ('approved','revoked')) THEN
                RETURN 'invalid_transition';
            END IF;
            IF p_new_status = 'approved' AND NOT EXISTS (
                SELECT 1 FROM ent3.approver_authority aa
                JOIN ent3.principal_memberships pm USING (tenant_id, project_id, principal_id)
                JOIN ent3.principals p ON p.principal_id = aa.principal_id
                WHERE aa.authority_id = a.authority_id AND aa.tenant_id = a.tenant_id
                  AND aa.project_id = a.project_id AND aa.principal_id = p_actor_id
                  AND aa.action = a.action AND aa.resource_id = a.resource_id
                  AND aa.revoked_at IS NULL AND aa.source_state = 'available'
                  AND aa.last_verified_at <= v_now AND aa.valid_until > v_now
                  AND aa.valid_from <= v_now AND (aa.valid_to IS NULL OR aa.valid_to > v_now)
                  AND pm.membership_state = 'active' AND pm.valid_from <= v_now
                  AND (pm.valid_to IS NULL OR pm.valid_to > v_now)
                  AND p.revoked_at IS NULL AND p.source_state = 'available'
                  AND p.last_verified_at <= v_now AND p.valid_until > v_now
            ) THEN RETURN 'approver_unauthorized'; END IF;
            IF p_new_status = 'cancelled' AND p_actor_id <> a.requested_by THEN
                RETURN 'canceller_unauthorized';
            END IF;
            IF p_new_status IN ('approved','rejected','cancelled') AND a.expires_at <= v_now THEN
                RETURN 'approval_expired';
            END IF;
            UPDATE ent3.approvals SET status = p_new_status, revision = revision + 1,
              approver_id = CASE WHEN p_new_status = 'approved' THEN p_actor_id ELSE approver_id END,
              updated_at = v_now WHERE approval_pk = a.approval_pk;
            INSERT INTO ent3.approval_transitions(
              transition_id, tenant_id, project_id, approval_pk, revision,
              previous_status, new_status, actor_id, reason_code, occurred_at, recorded_at
            ) VALUES (gen_random_uuid(), a.tenant_id, a.project_id, a.approval_pk,
              a.revision + 1, a.status, p_new_status, p_actor_id, p_reason_code, v_now,
              clock_timestamp());
            RETURN 'changed';
        END
        $function$
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION "
        "ent3.transition_approval(text,text,text,text,text,bigint) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION "
        "ent3.transition_approval(text,text,text,text,text,bigint) TO ent3_app"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    # Do not restore the former PUBLIC/app authorization path on downgrade.
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute(f"REVOKE ALL ON FUNCTION {_CONSUME_SIGNATURE} FROM ent3_recovery")
    op.execute("RESET ROLE")
    op.execute("DROP FUNCTION IF EXISTS ent3.lock_current_recovery_state()")
    op.execute("DROP POLICY IF EXISTS recovery_state_validation ON ent3.restore_epochs")
    op.execute("REVOKE SELECT ON ent3.restore_epochs FROM ent3_approval_mutator")
    op.drop_constraint(
        op.f("ck_restore_epochs_recovery_evidence_consistent"),
        "restore_epochs",
        schema="ent3",
        type_="check",
    )
    op.drop_column("restore_epochs", "authorization_expires_at", schema="ent3")
    op.drop_column("restore_epochs", "recovery_state_digest", schema="ent3")
    op.drop_column("restore_epochs", "authority_generation", schema="ent3")
