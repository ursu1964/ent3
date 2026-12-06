"""implement recovery-authorized atomic approval consumption

Revision ID: 8d3f0b2a1c74
Revises: 6c2a8b7d4e91
Create Date: 2026-12-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "8d3f0b2a1c74"
down_revision = "6c2a8b7d4e91"
branch_labels = None
depends_on = None

_CONSUME_SIGNATURE = (
    "ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint)"
)


def upgrade() -> None:
    op.add_column(
        "restore_epochs",
        sa.Column(
            "authority_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        schema="ent3",
    )

    op.execute(
        "GRANT SELECT ON ent3.approvals, ent3.action_attempts, ent3.principals, "
        "ent3.principal_memberships, ent3.approver_authority, ent3.policy_versions, "
        "ent3.restore_epochs, ent3.approval_consumptions, ent3.approval_transitions, "
        "ent3.security_audit_events TO ent3_recovery_ops"
    )
    op.execute(
        "GRANT UPDATE (status, remaining_uses, revision, updated_at) ON ent3.approvals "
        "TO ent3_recovery_ops"
    )
    op.execute("GRANT UPDATE (state, row_version) ON ent3.action_attempts TO ent3_recovery_ops")
    op.execute(
        "GRANT INSERT ON ent3.approval_consumptions, ent3.approval_transitions TO ent3_recovery_ops"
    )
    op.execute(
        "GRANT SELECT ON ent3.approval_consumptions, ent3.approvals, ent3.principals "
        "TO ent3_audit_writer"
    )
    op.execute(
        "REVOKE ALL ON ent3.restore_epochs, ent3.approval_replay_tombstones, "
        "ent3.approvals, ent3.action_attempts, ent3.approval_consumptions, "
        "ent3.approval_transitions, ent3.security_audit_events FROM ent3_recovery"
    )
    # This trigger-only guard inherited PostgreSQL's default PUBLIC EXECUTE grant. It is
    # not a service operation and must not appear in the recovery login's effective grants.
    op.execute("REVOKE ALL ON FUNCTION ent3.reject_evidence_mutation() FROM PUBLIC")
    op.execute(
        "CREATE POLICY recovery_state_consumption ON ent3.restore_epochs "
        "FOR SELECT TO ent3_recovery_ops USING (true)"
    )
    op.execute("GRANT CREATE ON SCHEMA ent3 TO ent3_recovery_ops")
    op.execute("GRANT USAGE ON SCHEMA ent3 TO ent3_recovery_ops")

    # Remove the earlier lock endpoint and install the reviewed fixed endpoint. The lock is
    # transaction-scoped and is shared with the revocation function's first lock operation.
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.lock_current_recovery_state() "
        "FROM PUBLIC, ent3_app, ent3_recovery"
    )
    op.execute("DROP FUNCTION ent3.lock_current_recovery_state()")
    op.execute("RESET ROLE")

    op.execute("SET LOCAL ROLE ent3_recovery_ops")
    op.execute(
        """
        CREATE FUNCTION ent3.lock_recovery_state()
        RETURNS TABLE(
            restore_epoch uuid,
            authority_generation bigint,
            authority_state_digest bytea,
            authority_active boolean,
            authorization_expires_at timestamptz
        )
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        BEGIN
            IF SESSION_USER <> 'ent3_recovery_service' THEN
                RAISE EXCEPTION 'recovery service identity required'
                    USING ERRCODE = '42501';
            END IF;
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            RETURN QUERY
            SELECT e.restore_epoch, e.authority_generation, e.recovery_state_digest,
                   (e.authority_active AND e.state = 'verified'),
                   e.authorization_expires_at
            FROM ent3.restore_epochs AS e
            WHERE e.current IS TRUE;
        END
        $function$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION ent3.lock_recovery_state() FROM PUBLIC")
    op.execute(
        """
        DO $grant$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles
                       WHERE rolname = 'ent3_recovery_service') THEN
                GRANT EXECUTE ON FUNCTION ent3.lock_recovery_state()
                    TO ent3_recovery_service;
            END IF;
        END
        $grant$
        """
    )

    op.execute("RESET ROLE")
    op.execute(
        """
        DO $grant$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles
                       WHERE rolname = 'ent3_recovery_service') THEN
                GRANT USAGE ON SCHEMA ent3 TO ent3_recovery_service;
            END IF;
        END
        $grant$
        """
    )
    op.execute("GRANT CREATE ON SCHEMA ent3 TO ent3_audit_writer")
    op.execute("SET LOCAL ROLE ent3_audit_writer")
    op.execute(
        """
        CREATE FUNCTION ent3.write_approval_consumption_audit(
            p_consumption_id uuid, p_correlation_id text
        ) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        DECLARE
            v_consumption ent3.approval_consumptions%ROWTYPE;
            v_approval ent3.approvals%ROWTYPE;
            v_principal ent3.principals%ROWTYPE;
            v_event_id uuid;
        BEGIN
            IF p_correlation_id IS NULL OR length(p_correlation_id) > 128 THEN
                RAISE EXCEPTION 'invalid consumption correlation identifier'
                    USING ERRCODE = '22023';
            END IF;
            SELECT * INTO v_consumption
            FROM ent3.approval_consumptions AS c
            WHERE c.consumption_id = p_consumption_id
              AND c.tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
              AND c.project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'consumption is outside the current scope'
                    USING ERRCODE = '42501';
            END IF;
            SELECT * INTO v_approval
            FROM ent3.approvals AS a
            WHERE a.approval_pk = v_consumption.approval_pk
              AND a.tenant_id = v_consumption.tenant_id
              AND a.project_id = v_consumption.project_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'consumption has no scoped approval'
                    USING ERRCODE = '23503';
            END IF;
            SELECT * INTO v_principal
            FROM ent3.principals AS p
            WHERE p.principal_id = v_consumption.requester_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'consumption requester identity is unavailable'
                    USING ERRCODE = '23503';
            END IF;

            v_event_id := v_consumption.decision_id;
            INSERT INTO ent3.security_audit_events (
                event_id, decision_id, tenant_id, project_id, principal_id,
                principal_kind, action, resource_id, policy_version, outcome,
                denial_reason, correlation_id, approval_id, approval_pk,
                occurred_at, recorded_at, schema_name, schema_version, safe_fields
            ) VALUES (
                v_event_id, v_consumption.decision_id, v_consumption.tenant_id,
                v_consumption.project_id, v_consumption.requester_id, v_principal.kind,
                v_consumption.action, v_consumption.resource_id,
                v_consumption.policy_version, 'ALLOW', NULL, p_correlation_id,
                v_approval.approval_id, v_consumption.approval_pk,
                v_consumption.consumed_at, clock_timestamp(),
                'ent3.approval-consumption', '1.0',
                jsonb_build_object(
                    'consumption_id', v_consumption.consumption_id,
                    'action_attempt_id', v_consumption.action_attempt_id,
                    'approval_revision', v_consumption.approval_revision,
                    'identity_revision', v_consumption.identity_revision,
                    'authority_revision', v_consumption.authority_revision,
                    'restore_epoch', v_consumption.restore_epoch
                )
            ) ON CONFLICT (event_id) DO NOTHING;
            IF NOT FOUND AND NOT EXISTS (
                SELECT 1 FROM ent3.security_audit_events AS e
                WHERE e.event_id = v_event_id
                  AND e.decision_id = v_consumption.decision_id
                  AND e.outcome = 'ALLOW'
            ) THEN
                RAISE EXCEPTION 'consumption audit evidence was not persisted'
                    USING ERRCODE = '23505';
            END IF;
            RETURN v_event_id;
        END
        $function$
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.write_approval_consumption_audit(uuid,text) FROM PUBLIC"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION ent3.write_approval_consumption_audit(uuid,text) "
        "TO ent3_recovery_ops"
    )
    op.execute("RESET ROLE")
    op.execute("REVOKE CREATE ON SCHEMA ent3 FROM ent3_audit_writer")

    # Install the read-only commit reconciler under the same restricted owner.
    op.execute("GRANT CREATE ON SCHEMA ent3 TO ent3_recovery_ops")
    op.execute("SET LOCAL ROLE ent3_recovery_ops")
    op.execute(
        """
        CREATE FUNCTION ent3.reconcile_approval_consumption(
            p_approval_id text, p_action_attempt_id uuid,
            p_idempotency_key text, p_request_digest bytea
        ) RETURNS TABLE(
            outcome text, consumption_id uuid, approval_revision bigint,
            approver_id text, historical boolean
        )
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog, ent3
        SET row_security = on
        AS $function$
        DECLARE
            v_consumption ent3.approval_consumptions%ROWTYPE;
            v_tenant uuid;
            v_project uuid;
        BEGIN
            IF SESSION_USER <> 'ent3_recovery_service' THEN
                RAISE EXCEPTION 'recovery service identity required'
                    USING ERRCODE = '42501';
            END IF;
            IF p_approval_id IS NULL OR length(p_approval_id) NOT BETWEEN 1 AND 128
               OR p_action_attempt_id IS NULL
               OR p_idempotency_key IS NULL
               OR length(p_idempotency_key) NOT BETWEEN 1 AND 128
               OR p_request_digest IS NULL OR octet_length(p_request_digest) <> 32 THEN
                RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;
            v_tenant := NULLIF(current_setting('ent3.tenant_id', true), '')::uuid;
            v_project := NULLIF(current_setting('ent3.project_id', true), '')::uuid;
            IF v_tenant IS NULL OR v_project IS NULL THEN
                RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;

            SELECT c.* INTO v_consumption
            FROM ent3.approval_consumptions AS c
            JOIN ent3.approvals AS a ON a.approval_pk = c.approval_pk
            WHERE a.approval_id = p_approval_id
              AND a.tenant_id = v_tenant AND a.project_id = v_project
              AND c.action_attempt_id = p_action_attempt_id
              AND c.idempotency_key = p_idempotency_key;
            IF NOT FOUND THEN
                RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;
            IF v_consumption.request_identity_digest <> p_request_digest THEN
                RETURN QUERY SELECT 'idempotency_conflict', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM ent3.security_audit_events AS e
                WHERE e.decision_id = v_consumption.decision_id
                  AND e.outcome = 'ALLOW'
            ) THEN
                RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;
            RETURN QUERY SELECT 'consumed', v_consumption.consumption_id,
                                v_consumption.approval_revision,
                                v_consumption.approver_id::text, true;
        END
        $function$
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION "
        "ent3.reconcile_approval_consumption(text,uuid,text,bytea) FROM PUBLIC"
    )
    op.execute(
        """
        DO $grant$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles
                       WHERE rolname = 'ent3_recovery_service') THEN
                GRANT EXECUTE ON FUNCTION
                    ent3.reconcile_approval_consumption(text,uuid,text,bytea)
                    TO ent3_recovery_service;
            END IF;
        END
        $grant$
        """
    )
    op.execute("RESET ROLE")

    # Replace the earlier placeholder owned by the approval mutator. Dropping it under its
    # current owner lets the reviewed implementation be created directly by recovery_ops.
    op.execute("SET LOCAL ROLE ent3_approval_mutator")
    op.execute(f"REVOKE ALL ON FUNCTION {_CONSUME_SIGNATURE} FROM PUBLIC, ent3_app, ent3_recovery")
    op.execute(f"DROP FUNCTION {_CONSUME_SIGNATURE}")
    op.execute("RESET ROLE")

    op.execute("SET LOCAL ROLE ent3_recovery_ops")
    op.execute(
        """
        CREATE FUNCTION ent3.consume_approval(
            p_approval_id text, p_task_id uuid, p_execution_id uuid,
            p_action_attempt_id uuid, p_requester_id text, p_action text,
            p_resource_id text, p_policy_version text, p_idempotency_key text,
            p_request_digest bytea, p_correlation_id text,
            p_expected_revision bigint
        ) RETURNS TABLE(
            outcome text, consumption_id uuid, approval_revision bigint,
            approver_id text, historical boolean
        )
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog, ent3
        SET row_security = on
        AS $function$
        DECLARE
            a ent3.approvals%ROWTYPE;
            act ent3.action_attempts%ROWTYPE;
            requester ent3.principals%ROWTYPE;
            requester_membership ent3.principal_memberships%ROWTYPE;
            approver ent3.principals%ROWTYPE;
            approver_membership ent3.principal_memberships%ROWTYPE;
            auth ent3.approver_authority%ROWTYPE;
            policy ent3.policy_versions%ROWTYPE;
            recovery ent3.restore_epochs%ROWTYPE;
            prior ent3.approval_consumptions%ROWTYPE;
            v_now timestamptz;
            v_tenant uuid;
            v_project uuid;
            v_consumption uuid;
            v_decision uuid;
        BEGIN
            IF SESSION_USER <> 'ent3_recovery_service' THEN
                RAISE EXCEPTION 'recovery service identity required'
                    USING ERRCODE = '42501';
            END IF;
            IF p_approval_id IS NULL OR length(p_approval_id) NOT BETWEEN 1 AND 128
               OR p_requester_id IS NULL OR length(p_requester_id) NOT BETWEEN 1 AND 512
               OR p_action IS NULL OR length(p_action) NOT BETWEEN 1 AND 128
               OR p_resource_id IS NULL OR length(p_resource_id) NOT BETWEEN 1 AND 128
               OR p_policy_version IS NULL OR length(p_policy_version) NOT BETWEEN 1 AND 128
               OR p_idempotency_key IS NULL
               OR length(p_idempotency_key) NOT BETWEEN 1 AND 128
               OR p_correlation_id IS NULL
               OR length(p_correlation_id) NOT BETWEEN 1 AND 128
               OR p_request_digest IS NULL OR octet_length(p_request_digest) <> 32
               OR p_task_id IS NULL OR p_execution_id IS NULL
               OR p_action_attempt_id IS NULL THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;

            v_tenant := NULLIF(current_setting('ent3.tenant_id', true), '')::uuid;
            v_project := NULLIF(current_setting('ent3.project_id', true), '')::uuid;
            IF v_tenant IS NULL OR v_project IS NULL THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;

            -- Recovery-state lock always precedes approval and identity row locks.
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            SELECT * INTO recovery FROM ent3.restore_epochs AS e
            WHERE e.current IS TRUE;
            IF NOT FOUND OR recovery.authority_active IS NOT TRUE
               OR recovery.state <> 'verified'
               OR recovery.authority_generation IS NULL
               OR recovery.recovery_state_digest IS NULL
               OR octet_length(recovery.recovery_state_digest) <> 32
               OR recovery.authorization_expires_at IS NULL
               OR recovery.authorization_expires_at <= clock_timestamp() THEN
                RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;

            SELECT * INTO a FROM ent3.approvals AS approval
            WHERE approval.approval_id = p_approval_id
              AND approval.tenant_id = v_tenant
              AND approval.project_id = v_project
            FOR UPDATE;
            IF NOT FOUND THEN
                RETURN QUERY SELECT 'missing', NULL::uuid, NULL::bigint, NULL::text, false;
                RETURN;
            END IF;

            IF a.task_id <> p_task_id OR a.execution_id <> p_execution_id
               OR a.action_attempt_id <> p_action_attempt_id
               OR a.requested_by <> p_requester_id OR a.action <> p_action
               OR a.resource_id <> p_resource_id OR a.policy_version <> p_policy_version THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;

            SELECT * INTO act FROM ent3.action_attempts AS attempt
            WHERE attempt.action_attempt_id = p_action_attempt_id
              AND attempt.tenant_id = a.tenant_id
              AND attempt.project_id = a.project_id
              AND attempt.task_id = p_task_id
              AND attempt.execution_id = p_execution_id
              AND attempt.principal_id = p_requester_id
              AND attempt.action_code = p_action
              AND attempt.resource_id = p_resource_id
              AND attempt.policy_version = p_policy_version;
            IF NOT FOUND THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;
            IF act.idempotency_key <> p_idempotency_key THEN
                RETURN QUERY SELECT 'idempotency_conflict', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;

            -- Identical retries return evidence only; they never create a second permit.
            SELECT * INTO prior FROM ent3.approval_consumptions AS c
            WHERE c.approval_pk = a.approval_pk
               OR (c.action_attempt_id = p_action_attempt_id
                   AND c.idempotency_key = p_idempotency_key)
            ORDER BY c.consumed_at
            LIMIT 1;
            IF FOUND THEN
                IF prior.approval_pk = a.approval_pk
                   AND prior.action_attempt_id = p_action_attempt_id
                   AND prior.idempotency_key = p_idempotency_key
                   AND prior.request_identity_digest = p_request_digest
                   AND prior.tenant_id = v_tenant AND prior.project_id = v_project
                   AND prior.task_id = p_task_id AND prior.execution_id = p_execution_id
                   AND prior.requester_id = p_requester_id AND prior.action = p_action
                   AND prior.resource_id = p_resource_id
                   AND prior.policy_version = p_policy_version THEN
                    RETURN QUERY SELECT 'consumed', prior.consumption_id,
                                        prior.approval_revision, prior.approver_id::text, true;
                ELSIF prior.action_attempt_id = p_action_attempt_id
                      AND prior.idempotency_key = p_idempotency_key THEN
                    RETURN QUERY SELECT 'idempotency_conflict', NULL::uuid, NULL::bigint,
                                        NULL::text, false;
                ELSE
                    RETURN QUERY SELECT 'replayed', NULL::uuid, NULL::bigint,
                                        NULL::text, false;
                END IF;
                RETURN;
            END IF;

            IF act.request_digest <> p_request_digest THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, NULL::bigint,
                                    NULL::text, false;
                RETURN;
            END IF;

            v_now := clock_timestamp();
            IF a.status = 'revoked' THEN
                RETURN QUERY SELECT 'revoked', NULL::uuid, a.revision, a.approver_id::text, false;
                RETURN;
            END IF;
            IF a.status <> 'approved' THEN
                RETURN QUERY SELECT 'not_approved', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            IF p_expected_revision IS NOT NULL AND a.revision <> p_expected_revision THEN
                RETURN QUERY SELECT 'stale_revision', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            IF a.expires_at <= v_now THEN
                RETURN QUERY SELECT 'expired', NULL::uuid, a.revision, a.approver_id::text, false;
                RETURN;
            END IF;
            IF a.issued_restore_epoch <> recovery.restore_epoch THEN
                RETURN QUERY SELECT 'recovery_blocked', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            IF a.remaining_uses <> 1 THEN
                RETURN QUERY SELECT 'no_remaining_usage', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            IF act.state <> 'proposed' THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;

            SELECT * INTO requester FROM ent3.principals AS p
            WHERE p.principal_id = p_requester_id;
            IF NOT FOUND OR requester.revoked_at IS NOT NULL
               OR requester.source_state <> 'available'
               OR requester.last_verified_at > v_now OR requester.valid_until <= v_now THEN
                RETURN QUERY SELECT 'identity_stale', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            SELECT * INTO requester_membership FROM ent3.principal_memberships AS pm
            WHERE pm.tenant_id = v_tenant AND pm.project_id = v_project
              AND pm.principal_id = p_requester_id;
            IF NOT FOUND OR requester_membership.membership_state <> 'active'
               OR requester_membership.valid_from > v_now
               OR (requester_membership.valid_to IS NOT NULL
                   AND requester_membership.valid_to <= v_now) THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;

            SELECT * INTO policy FROM ent3.policy_versions AS pv
            WHERE pv.tenant_id = v_tenant AND pv.project_id = v_project
              AND pv.policy_version = p_policy_version;
            IF NOT FOUND OR policy.active_from > v_now
               OR (policy.active_to IS NOT NULL AND policy.active_to <= v_now) THEN
                RETURN QUERY SELECT 'policy_version_mismatch', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;

            SELECT aa.* INTO auth
            FROM ent3.approver_authority AS aa
            WHERE aa.authority_id = a.authority_id
              AND aa.tenant_id = v_tenant AND aa.project_id = v_project
              AND aa.principal_id = a.approver_id
              AND aa.action = p_action AND aa.resource_id = p_resource_id
              AND aa.revoked_at IS NULL AND aa.source_state = 'available'
              AND aa.last_verified_at <= v_now AND aa.valid_until > v_now
              AND aa.valid_from <= v_now
              AND (aa.valid_to IS NULL OR aa.valid_to > v_now);
            IF NOT FOUND THEN
                RETURN QUERY SELECT 'approver_unauthorized', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            SELECT * INTO approver FROM ent3.principals AS p
            WHERE p.principal_id = a.approver_id AND p.kind = 'human'
              AND p.revoked_at IS NULL AND p.source_state = 'available'
              AND p.last_verified_at <= v_now AND p.valid_until > v_now;
            IF NOT FOUND THEN
                RETURN QUERY SELECT 'approver_unauthorized', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            SELECT * INTO approver_membership FROM ent3.principal_memberships AS pm
            WHERE pm.tenant_id = v_tenant AND pm.project_id = v_project
              AND pm.principal_id = a.approver_id
              AND pm.membership_state = 'active' AND pm.valid_from <= v_now
              AND (pm.valid_to IS NULL OR pm.valid_to > v_now);
            IF NOT FOUND THEN
                RETURN QUERY SELECT 'approver_unauthorized', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;

            v_consumption := pg_catalog.gen_random_uuid();
            v_decision := pg_catalog.gen_random_uuid();
            UPDATE ent3.action_attempts AS attempt
            SET state = 'authorized', row_version = attempt.row_version + 1
            WHERE attempt.action_attempt_id = p_action_attempt_id
              AND attempt.tenant_id = v_tenant AND attempt.project_id = v_project
              AND attempt.task_id = p_task_id AND attempt.execution_id = p_execution_id
              AND attempt.principal_id = p_requester_id
              AND attempt.action_code = p_action AND attempt.resource_id = p_resource_id
              AND attempt.policy_version = p_policy_version
              AND attempt.idempotency_key = p_idempotency_key
              AND attempt.request_digest = p_request_digest
              AND attempt.state = 'proposed'
              AND attempt.row_version = act.row_version;
            IF NOT FOUND THEN
                RETURN QUERY SELECT 'scope_mismatch', NULL::uuid, a.revision,
                                    a.approver_id::text, false;
                RETURN;
            END IF;
            UPDATE ent3.approvals AS approval
            SET status = 'consumed', remaining_uses = 0,
                revision = approval.revision + 1, updated_at = v_now
            WHERE approval.approval_pk = a.approval_pk;
            INSERT INTO ent3.approval_consumptions (
                consumption_id, approval_pk, action_attempt_id, restore_epoch,
                use_ordinal, idempotency_key, request_identity_digest,
                tenant_id, project_id, task_id, execution_id, requester_id,
                approver_id, action, resource_id, policy_version,
                approval_revision, identity_revision, authority_revision,
                decision_id, consumed_at
            ) VALUES (
                v_consumption, a.approval_pk, p_action_attempt_id,
                recovery.restore_epoch, 1, p_idempotency_key, p_request_digest,
                v_tenant, v_project, p_task_id, p_execution_id, p_requester_id,
                a.approver_id, p_action, p_resource_id, p_policy_version,
                a.revision + 1, requester.identity_revision, auth.grant_revision,
                v_decision, v_now
            );
            INSERT INTO ent3.approval_transitions (
                transition_id, tenant_id, project_id, approval_pk, revision,
                previous_status, new_status, actor_id, reason_code,
                occurred_at, recorded_at
            ) VALUES (
                pg_catalog.gen_random_uuid(), v_tenant, v_project, a.approval_pk,
                a.revision + 1, 'approved', 'consumed', p_requester_id,
                'approved_action_consumed', v_now, clock_timestamp()
            );
            PERFORM ent3.write_approval_consumption_audit(v_consumption, p_correlation_id);
            RETURN QUERY SELECT 'consumed', v_consumption, a.revision + 1,
                                a.approver_id::text, false;
        END
        $function$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {_CONSUME_SIGNATURE} FROM PUBLIC, ent3_app, ent3_recovery")
    op.execute(
        f"""
        DO $grant$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles
                       WHERE rolname = 'ent3_recovery_service') THEN
                GRANT EXECUTE ON FUNCTION {_CONSUME_SIGNATURE} TO ent3_recovery_service;
            END IF;
        END
        $grant$
        """
    )
    op.execute("RESET ROLE")
    op.execute("REVOKE CREATE ON SCHEMA ent3 FROM ent3_recovery_ops")


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON FUNCTION {_CONSUME_SIGNATURE} FROM PUBLIC, ent3_app")
    op.execute("REVOKE ALL ON FUNCTION ent3.lock_recovery_state() FROM PUBLIC, ent3_recovery")
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.write_approval_consumption_audit(uuid,text) "
        "FROM PUBLIC, ent3_approval_mutator"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.reconcile_approval_consumption(text,uuid,text,bytea) "
        "FROM PUBLIC, ent3_recovery_service"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS ent3.consume_approval(text,uuid,uuid,uuid,text,text,text,text,text,bytea,text,bigint)"
    )
    op.execute("DROP FUNCTION IF EXISTS ent3.reconcile_approval_consumption(text,uuid,text,bytea)")
    op.execute("DROP FUNCTION IF EXISTS ent3.write_approval_consumption_audit(uuid,text)")
    op.execute("DROP FUNCTION IF EXISTS ent3.lock_recovery_state()")
    op.execute("DROP POLICY IF EXISTS recovery_state_consumption ON ent3.restore_epochs")
    op.drop_column("restore_epochs", "authority_active", schema="ent3")
