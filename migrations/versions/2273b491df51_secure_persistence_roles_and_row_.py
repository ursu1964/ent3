"""secure persistence roles and row policies

Revision ID: 2273b491df51
Revises: 8cf0aeed9de5
Create Date: 2026-12-05 15:08:20.686213
"""

from __future__ import annotations

from alembic import op

revision = "2273b491df51"
down_revision = "8cf0aeed9de5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("REVOKE ALL ON SCHEMA ent3 FROM PUBLIC")
    op.execute(
        "GRANT USAGE ON SCHEMA ent3 TO ent3_app, ent3_approval_mutator, ent3_audit_writer, ent3_identity_sync, ent3_global_event_reader, ent3_global_event_writer, ent3_retention, ent3_recovery, ent3_audit_reader"
    )
    op.execute("GRANT CREATE ON SCHEMA ent3 TO ent3_approval_mutator, ent3_audit_writer")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA ent3 FROM PUBLIC, ent3_app")
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA ent3 TO ent3_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON ent3.tenants, ent3.projects, ent3.principals, ent3.principal_memberships, ent3.policy_versions, ent3.approver_authority TO ent3_identity_sync"
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON ent3.tasks, ent3.executions, ent3.action_attempts, ent3.lifecycle_events, ent3.outbox_deliveries TO ent3_app"
    )
    op.execute(
        "GRANT SELECT ON ent3.approvals, ent3.approval_transitions, ent3.approval_consumptions, ent3.security_audit_events TO ent3_app"
    )
    op.execute("GRANT SELECT, UPDATE ON ent3.approvals TO ent3_approval_mutator")
    op.execute(
        "GRANT SELECT, INSERT ON ent3.approval_transitions, ent3.approval_consumptions TO ent3_approval_mutator"
    )
    op.execute(
        "GRANT SELECT, INSERT ON ent3.security_audit_events TO ent3_audit_writer, ent3_approval_mutator"
    )
    op.execute("GRANT SELECT ON ent3.lifecycle_events TO ent3_global_event_reader")
    op.execute("GRANT INSERT ON ent3.lifecycle_events TO ent3_global_event_writer")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON ent3.restore_epochs, ent3.approval_replay_tombstones TO ent3_recovery"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON ent3.retention_holds TO ent3_retention")
    op.execute("GRANT SELECT ON ent3.security_audit_events TO ent3_audit_reader")

    scoped_tables = (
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
        "outbox_deliveries",
        "approval_replay_tombstones",
        "retention_holds",
    )
    for table in scoped_tables:
        op.execute(f"ALTER TABLE ent3.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE ent3.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_project_scope ON ent3.{table} "
            "USING (tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid "
            "AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid "
            "AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid)"
        )

    for table in ("tenants", "projects", "principals", "restore_epochs"):
        op.execute(f"ALTER TABLE ent3.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE ent3.{table} FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_scope ON ent3.tenants USING (tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid) WITH CHECK (tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid)"
    )
    op.execute(
        "CREATE POLICY project_scope ON ent3.projects USING (tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid) WITH CHECK (tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid)"
    )
    op.execute(
        "CREATE POLICY principal_membership_scope ON ent3.principals USING (principal_id IN (SELECT principal_id FROM ent3.principal_memberships WHERE tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid))"
    )
    op.execute(
        "CREATE POLICY restore_epoch_recovery_only ON ent3.restore_epochs TO ent3_recovery USING (true) WITH CHECK (true)"
    )
    op.execute(
        "CREATE POLICY global_lifecycle_read ON ent3.lifecycle_events TO ent3_global_event_reader USING (tenant_id IS NULL AND project_id IS NULL)"
    )
    op.execute(
        "CREATE POLICY global_lifecycle_insert ON ent3.lifecycle_events TO ent3_global_event_writer WITH CHECK (tenant_id IS NULL AND project_id IS NULL)"
    )

    op.execute("""
    CREATE FUNCTION ent3.reject_evidence_mutation() RETURNS trigger
    LANGUAGE plpgsql SET search_path = pg_catalog, ent3 AS $$
    BEGIN
        RAISE EXCEPTION 'authoritative evidence is append-only' USING ERRCODE = '42501';
    END $$
    """)
    for table in ("approval_transitions", "approval_consumptions", "security_audit_events"):
        op.execute(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON ent3.{table} FOR EACH ROW EXECUTE FUNCTION ent3.reject_evidence_mutation()"
        )

    op.execute("""
    CREATE FUNCTION ent3.transition_approval(
        p_approval_id text, p_previous_status text, p_new_status text,
        p_actor_id text, p_reason_code text, p_expected_revision bigint
    ) RETURNS text
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, ent3
    SET row_security = on AS $$
    DECLARE a ent3.approvals%ROWTYPE; v_now timestamptz := clock_timestamp();
    BEGIN
        SELECT * INTO a FROM ent3.approvals
        WHERE approval_id = p_approval_id
          AND tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
          AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid
        FOR UPDATE;
        IF NOT FOUND OR a.revision <> p_expected_revision OR a.status <> p_previous_status THEN
            RETURN 'state_conflict';
        END IF;
        IF (p_previous_status, p_new_status) NOT IN
          (('pending','approved'), ('pending','rejected'), ('pending','cancelled'), ('approved','revoked')) THEN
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
          a.revision + 1, a.status, p_new_status, p_actor_id, p_reason_code, v_now, clock_timestamp());
        RETURN 'changed';
    END $$
    """)
    op.execute(
        "ALTER FUNCTION ent3.transition_approval(text,text,text,text,text,bigint) OWNER TO ent3_approval_mutator"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.transition_approval(text,text,text,text,text,bigint) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION ent3.transition_approval(text,text,text,text,text,bigint) TO ent3_app"
    )

    op.execute("""
    CREATE FUNCTION ent3.consume_approval(
        p_approval_id text, p_task_id uuid, p_execution_id uuid, p_action_attempt_id uuid,
        p_requester_id text, p_action text, p_resource_id text, p_policy_version text,
        p_idempotency_key text, p_request_digest bytea, p_correlation_id text,
        p_expected_revision bigint
    ) RETURNS TABLE(outcome text, consumption_id uuid, approval_revision bigint,
                    approver_id text, historical boolean)
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = pg_catalog, ent3
    SET row_security = on AS $$
    DECLARE a ent3.approvals%ROWTYPE; act ent3.action_attempts%ROWTYPE;
      ident ent3.principals%ROWTYPE; auth ent3.approver_authority%ROWTYPE;
      v_epoch uuid; v_now timestamptz; v_consumption ent3.approval_consumptions%ROWTYPE;
      v_digest bytea;
    BEGIN
        -- Recovery intentionally fails closed until an independently protected epoch anchor is implemented.
        RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, NULL::bigint, NULL::text, false;
        RETURN;
    END $$
    """)
    op.execute(
        "ALTER FUNCTION ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint) OWNER TO ent3_approval_mutator"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint) TO ent3_app"
    )


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint)"
    )
    op.execute("DROP FUNCTION IF EXISTS ent3.transition_approval(text,text,text,text,text,bigint)")
    for table in ("approval_transitions", "approval_consumptions", "security_audit_events"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON ent3.{table}")
    op.execute("DROP FUNCTION IF EXISTS ent3.reject_evidence_mutation()")
