"""write authoritative approval transition audit through a constrained function

Revision ID: 91d8a4c02e6f
Revises: cb543777cb8c
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision = "91d8a4c02e6f"
down_revision = "cb543777cb8c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ent3.security_audit_events "
        "FROM ent3_app, ent3_approval_mutator"
    )
    op.execute("GRANT SELECT, INSERT ON ent3.security_audit_events TO ent3_audit_writer")
    op.execute(
        "GRANT SELECT ON ent3.approval_transitions, ent3.approvals, ent3.principals, "
        "ent3.principal_memberships TO ent3_audit_writer"
    )

    op.execute(
        """
        CREATE FUNCTION ent3.write_approval_transition_audit(p_transition_id uuid)
        RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        DECLARE
            v_transition ent3.approval_transitions%ROWTYPE;
            v_approval ent3.approvals%ROWTYPE;
            v_event_id uuid;
            v_outcome text;
            v_reason text;
        BEGIN
            SELECT * INTO v_transition
            FROM ent3.approval_transitions
            WHERE transition_id = p_transition_id
              AND tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
              AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'approval transition is outside the current scope'
                    USING ERRCODE = '42501';
            END IF;

            SELECT * INTO v_approval
            FROM ent3.approvals
            WHERE approval_pk = v_transition.approval_pk
              AND tenant_id = v_transition.tenant_id
              AND project_id = v_transition.project_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'approval transition has no scoped approval'
                    USING ERRCODE = '23503';
            END IF;

            v_event_id := v_transition.transition_id;
            v_outcome := CASE WHEN v_transition.new_status IN ('approved', 'consumed')
                              THEN 'ALLOW' ELSE 'DENY' END;
            v_reason := CASE WHEN v_outcome = 'ALLOW' THEN NULL
                             ELSE COALESCE(v_transition.reason_code,
                                           'approval_transition_' || v_transition.new_status) END;

            INSERT INTO ent3.security_audit_events (
                event_id, decision_id, tenant_id, project_id, principal_id,
                principal_kind, action, resource_id, policy_version, outcome,
                denial_reason, correlation_id, approval_id, approval_pk,
                occurred_at, recorded_at, schema_name, schema_version, safe_fields
            )
            SELECT v_event_id, NULL, v_transition.tenant_id, v_transition.project_id,
                   v_transition.actor_id, p.kind, v_approval.action, v_approval.resource_id,
                   v_approval.policy_version, v_outcome, v_reason,
                   'approval-transition:' || v_transition.transition_id::text,
                   v_approval.approval_id, v_approval.approval_pk,
                   v_transition.occurred_at, clock_timestamp(),
                   'ent3.approval-transition', '1.0',
                   jsonb_build_object(
                       'transition_id', v_transition.transition_id,
                       'revision', v_transition.revision,
                       'previous_status', v_transition.previous_status,
                       'new_status', v_transition.new_status,
                       'actor_id', v_transition.actor_id,
                       'reason_code', v_transition.reason_code
                   )
            FROM ent3.principals p
            WHERE p.principal_id = v_transition.actor_id
            ON CONFLICT (event_id) DO NOTHING;

            IF NOT FOUND AND NOT EXISTS (
                SELECT 1 FROM ent3.security_audit_events WHERE event_id = v_event_id
            ) THEN
                RAISE EXCEPTION 'approval actor identity is unavailable'
                    USING ERRCODE = '23503';
            END IF;
            RETURN v_event_id;
        END
        $function$
        """
    )
    op.execute(
        "ALTER FUNCTION ent3.write_approval_transition_audit(uuid) OWNER TO ent3_audit_writer"
    )
    op.execute("SET LOCAL ROLE ent3_audit_writer")
    op.execute("REVOKE ALL ON FUNCTION ent3.write_approval_transition_audit(uuid) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION ent3.write_approval_transition_audit(uuid) TO ent3_app, ent3_approval_mutator"
    )
    op.execute("RESET ROLE")

    op.execute(
        """
        CREATE FUNCTION ent3.audit_approval_transition_insert()
        RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        BEGIN
            PERFORM ent3.write_approval_transition_audit(NEW.transition_id);
            RETURN NEW;
        END
        $function$
        """
    )
    op.execute("ALTER FUNCTION ent3.audit_approval_transition_insert() OWNER TO ent3_audit_writer")
    op.execute("SET LOCAL ROLE ent3_audit_writer")
    op.execute("REVOKE ALL ON FUNCTION ent3.audit_approval_transition_insert() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION ent3.audit_approval_transition_insert() TO ent3_migrator")
    op.execute("RESET ROLE")
    op.execute("REVOKE CREATE ON SCHEMA ent3 FROM ent3_audit_writer")
    op.execute(
        "CREATE TRIGGER approval_transition_audit AFTER INSERT ON ent3.approval_transitions "
        "FOR EACH ROW EXECUTE FUNCTION ent3.audit_approval_transition_insert()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS approval_transition_audit ON ent3.approval_transitions")
    op.execute("SET LOCAL ROLE ent3_audit_writer")
    op.execute("DROP FUNCTION IF EXISTS ent3.audit_approval_transition_insert()")
    op.execute("DROP FUNCTION IF EXISTS ent3.write_approval_transition_audit(uuid)")
    op.execute("RESET ROLE")
    op.execute("GRANT CREATE ON SCHEMA ent3 TO ent3_audit_writer")
    op.execute("GRANT INSERT ON ent3.security_audit_events TO ent3_approval_mutator")
    op.execute("GRANT INSERT ON ent3.security_audit_events TO ent3_audit_writer")
