"""Install authenticated, atomic recovery lifecycle operations.

Revision ID: ad4c2b9e6f10
Revises: 8d3f0b2a1c74
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision = "ad4c2b9e6f10"
down_revision = "8d3f0b2a1c74"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE ent3.recovery_transition_records (
            transition_id uuid PRIMARY KEY,
            signed_state bytea NOT NULL,
            state_digest bytea NOT NULL CHECK (octet_length(state_digest) = 32),
            anchor_record_digest bytea NOT NULL CHECK (octet_length(anchor_record_digest) = 32),
            authority_id text NOT NULL CHECK (length(authority_id) BETWEEN 1 AND 128),
            restore_epoch uuid NOT NULL,
            previous_epoch_id uuid,
            generation bigint NOT NULL CHECK (generation > 0),
            transition text NOT NULL CHECK (transition IN
                ('prepare', 'deactivate', 'rotate_epoch', 'activate')),
            active boolean NOT NULL,
            actor_id text NOT NULL CHECK (length(actor_id) BETWEEN 1 AND 512),
            backup_id text NOT NULL CHECK (length(backup_id) BETWEEN 1 AND 128),
            authorization_ref text NOT NULL CHECK (length(authorization_ref) BETWEEN 1 AND 128),
            issued_at timestamptz NOT NULL,
            expires_at timestamptz NOT NULL CHECK (expires_at > issued_at),
            recorded_at timestamptz NOT NULL,
            applied_at timestamptz,
            verified_at timestamptz,
            audit_event_id uuid,
            verification_audit_event_id uuid,
            invalidated_approval_count bigint NOT NULL DEFAULT 0
                CHECK (invalidated_approval_count >= 0),
            UNIQUE (generation),
            CHECK (octet_length(signed_state) BETWEEN 1 AND 16384),
            CHECK (active = (transition = 'activate')),
            CHECK (transition <> 'prepare' OR previous_epoch_id IS NULL),
            CHECK (transition <> 'rotate_epoch' OR previous_epoch_id IS NOT NULL),
            CHECK (transition <> 'rotate_epoch' OR restore_epoch <> previous_epoch_id)
        )
        """
    )
    op.execute("ALTER TABLE ent3.recovery_transition_records ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ent3.recovery_transition_records FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY recovery_transition_records_ops ON ent3.recovery_transition_records "
        "FOR ALL TO ent3_recovery_ops USING (true) WITH CHECK (true)"
    )
    op.execute(
        "CREATE POLICY recovery_ops_all_restore_epochs ON ent3.restore_epochs "
        "FOR ALL TO ent3_recovery_ops USING (true) WITH CHECK (true)"
    )
    op.execute(
        "CREATE POLICY recovery_ops_all_approvals ON ent3.approvals "
        "FOR ALL TO ent3_recovery_ops USING (true) WITH CHECK (true)"
    )
    op.execute(
        "CREATE POLICY recovery_ops_all_approval_transitions ON ent3.approval_transitions "
        "FOR ALL TO ent3_recovery_ops USING (true) WITH CHECK (true)"
    )
    op.execute(
        "CREATE POLICY recovery_ops_all_replay_tombstones ON ent3.approval_replay_tombstones "
        "FOR ALL TO ent3_recovery_ops USING (true) WITH CHECK (true)"
    )
    op.execute(
        "CREATE POLICY recovery_ops_global_audit ON ent3.security_audit_events "
        "FOR ALL TO ent3_recovery_ops USING (tenant_id IS NULL AND project_id IS NULL) "
        "WITH CHECK (tenant_id IS NULL AND project_id IS NULL)"
    )
    # The restricted audit writer must resolve recovery-owner identities while writing
    # approval-transition evidence. It has no login and receives SELECT only here.
    op.execute(
        "CREATE POLICY audit_writer_principal_identity ON ent3.principals "
        "FOR SELECT TO ent3_audit_writer USING (principal_id = "
        "NULLIF(current_setting('ent3.audit_principal_id', true), ''))"
    )
    op.execute("GRANT SELECT ON ent3.principals TO ent3_audit_writer")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON ent3.recovery_transition_records TO ent3_recovery_ops"
    )
    op.execute(
        "GRANT SELECT, UPDATE (state, current, authority_generation, recovery_state_digest, "
        "authority_active, authorization_expires_at, verified_at) "
        "ON ent3.restore_epochs TO ent3_recovery_ops"
    )
    op.execute("GRANT INSERT ON ent3.restore_epochs TO ent3_recovery_ops")
    op.execute(
        "GRANT SELECT, UPDATE (status, remaining_uses, revision, updated_at) "
        "ON ent3.approvals TO ent3_recovery_ops"
    )
    op.execute("GRANT SELECT, INSERT ON ent3.approval_transitions TO ent3_recovery_ops")
    op.execute("GRANT SELECT, INSERT ON ent3.approval_replay_tombstones TO ent3_recovery_ops")
    op.execute("GRANT INSERT ON ent3.security_audit_events TO ent3_recovery_ops")
    op.execute("GRANT SELECT ON ent3.principals, ent3.approval_consumptions TO ent3_recovery_ops")
    op.execute("GRANT USAGE ON SCHEMA ent3 TO ent3_recovery_service")

    op.execute("GRANT CREATE ON SCHEMA ent3 TO ent3_recovery_ops")
    op.execute(
        """
        CREATE FUNCTION ent3.guard_recovery_transition_record()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog
        AS $function$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'recovery transition evidence is append-only'
                    USING ERRCODE = '42501';
            END IF;
            IF ROW(NEW.transition_id, NEW.signed_state, NEW.state_digest,
                   NEW.anchor_record_digest, NEW.authority_id, NEW.restore_epoch,
                   NEW.previous_epoch_id, NEW.generation, NEW.transition, NEW.active,
                   NEW.actor_id, NEW.backup_id, NEW.authorization_ref, NEW.issued_at,
                   NEW.expires_at, NEW.recorded_at)
               IS DISTINCT FROM
               ROW(OLD.transition_id, OLD.signed_state, OLD.state_digest,
                   OLD.anchor_record_digest, OLD.authority_id, OLD.restore_epoch,
                   OLD.previous_epoch_id, OLD.generation, OLD.transition, OLD.active,
                   OLD.actor_id, OLD.backup_id, OLD.authorization_ref, OLD.issued_at,
                   OLD.expires_at, OLD.recorded_at)
               OR (OLD.applied_at IS NOT NULL AND NEW.applied_at IS DISTINCT FROM OLD.applied_at)
               OR (OLD.verified_at IS NOT NULL AND NEW.verified_at IS DISTINCT FROM OLD.verified_at)
               OR (OLD.audit_event_id IS NOT NULL
                   AND NEW.audit_event_id IS DISTINCT FROM OLD.audit_event_id)
               OR (OLD.verification_audit_event_id IS NOT NULL
                   AND NEW.verification_audit_event_id IS DISTINCT FROM OLD.verification_audit_event_id)
               OR NEW.invalidated_approval_count < OLD.invalidated_approval_count THEN
                RAISE EXCEPTION 'recovery transition evidence cannot be rewritten'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END
        $function$
        """
    )
    op.execute("ALTER FUNCTION ent3.guard_recovery_transition_record() OWNER TO ent3_recovery_ops")
    op.execute(
        "CREATE TRIGGER recovery_transition_record_append_only "
        "BEFORE UPDATE OR DELETE ON ent3.recovery_transition_records "
        "FOR EACH ROW EXECUTE FUNCTION ent3.guard_recovery_transition_record()"
    )
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.guard_recovery_transition_record() "
        "FROM PUBLIC, ent3_recovery_service"
    )

    op.execute(
        """
        CREATE FUNCTION ent3.record_recovery_transition(
            p_transition_id uuid, p_signed_state bytea, p_anchor_record_digest bytea
        ) RETURNS TABLE(transition_id uuid, generation bigint, state_digest bytea,
                        transition text, active boolean)
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        DECLARE
            v_doc jsonb;
            v_current ent3.restore_epochs%ROWTYPE;
            v_existing ent3.recovery_transition_records%ROWTYPE;
            v_epoch uuid;
            v_previous uuid;
            v_generation bigint;
            v_transition text;
            v_active boolean;
            v_state_digest bytea;
            v_now timestamptz := clock_timestamp();
        BEGIN
            IF SESSION_USER <> 'ent3_recovery_service' THEN
                RAISE EXCEPTION 'recovery service identity required' USING ERRCODE = '42501';
            END IF;
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            IF p_transition_id IS NULL OR p_signed_state IS NULL
               OR octet_length(p_signed_state) NOT BETWEEN 1 AND 16384
               OR p_anchor_record_digest IS NULL
               OR octet_length(p_anchor_record_digest) <> 32 THEN
                RAISE EXCEPTION 'recovery transition record is malformed' USING ERRCODE = '22023';
            END IF;
            BEGIN
                v_doc := pg_catalog.convert_from(p_signed_state, 'UTF8')::jsonb;
            EXCEPTION WHEN OTHERS THEN
                RAISE EXCEPTION 'recovery transition document is malformed' USING ERRCODE = '22023';
            END;
            IF pg_catalog.jsonb_typeof(v_doc) <> 'object'
               OR (SELECT count(*) FROM pg_catalog.jsonb_object_keys(v_doc)) <> 14
               OR v_doc - ARRAY[
                    'format_version', 'authority_id', 'epoch_id', 'previous_epoch_id',
                    'generation', 'active', 'transition', 'actor_id', 'backup_id',
                    'authorization_ref', 'issued_at', 'expires_at', 'key_id', 'signature'
                  ]::text[] <> '{}'::jsonb
               OR v_doc->>'format_version' <> '1'
               OR v_doc->>'transition' NOT IN ('prepare','deactivate','rotate_epoch','activate')
               OR v_doc->>'active' NOT IN ('true','false')
               OR length(v_doc->>'authority_id') NOT BETWEEN 1 AND 128
               OR length(v_doc->>'actor_id') NOT BETWEEN 1 AND 512
               OR length(v_doc->>'backup_id') NOT BETWEEN 1 AND 128
               OR length(v_doc->>'authorization_ref') NOT BETWEEN 1 AND 128
               OR length(v_doc->>'key_id') NOT BETWEEN 1 AND 128
               OR length(v_doc->>'signature') NOT BETWEEN 80 AND 128 THEN
                RAISE EXCEPTION 'recovery transition document fields are invalid'
                    USING ERRCODE = '22023';
            END IF;
            v_epoch := (v_doc->>'epoch_id')::uuid;
            v_previous := NULLIF(v_doc->>'previous_epoch_id', '')::uuid;
            v_generation := (v_doc->>'generation')::bigint;
            v_transition := v_doc->>'transition';
            v_active := (v_doc->>'active')::boolean;
            v_state_digest := pg_catalog.sha256(p_signed_state);
            IF v_generation < 1 OR v_active <> (v_transition = 'activate')
               OR (v_transition = 'prepare' AND v_previous IS NOT NULL)
               OR (v_transition = 'rotate_epoch' AND v_previous IS NULL)
               OR (v_transition = 'rotate_epoch' AND v_epoch = v_previous)
               OR (v_doc->>'issued_at')::timestamptz > v_now
               OR (v_doc->>'expires_at')::timestamptz <= v_now
               OR (v_doc->>'expires_at')::timestamptz <= (v_doc->>'issued_at')::timestamptz
               OR (v_doc->>'expires_at')::timestamptz -
                  (v_doc->>'issued_at')::timestamptz > interval '1 hour' THEN
                RAISE EXCEPTION 'recovery transition is stale or inconsistent'
                    USING ERRCODE = '22023';
            END IF;

            SELECT * INTO v_existing FROM ent3.recovery_transition_records AS r
            WHERE r.transition_id = p_transition_id FOR UPDATE;
            IF FOUND THEN
                IF v_existing.signed_state <> p_signed_state
                   OR v_existing.anchor_record_digest <> p_anchor_record_digest THEN
                    RAISE EXCEPTION 'transition identifier was already used'
                        USING ERRCODE = '23505';
                END IF;
                RETURN QUERY SELECT v_existing.transition_id, v_existing.generation,
                    v_existing.state_digest, v_existing.transition, v_existing.active;
                RETURN;
            END IF;

            SELECT * INTO v_current FROM ent3.restore_epochs AS e WHERE e.current IS TRUE;
            IF FOUND THEN
                IF v_generation <> COALESCE(v_current.authority_generation, 0) + 1 THEN
                    RAISE EXCEPTION 'recovery transition generation is stale or duplicated'
                        USING ERRCODE = '40001';
                END IF;
                IF v_transition = 'prepare'
                   OR (v_transition = 'deactivate' AND
                       (v_current.authority_active IS NOT TRUE OR v_current.state <> 'verified'
                        OR v_epoch <> v_current.restore_epoch
                        OR v_previous IS DISTINCT FROM v_current.previous_epoch))
                   OR (v_transition = 'rotate_epoch' AND
                       (v_current.authority_active IS TRUE OR v_current.state <> 'invalidated'
                        OR v_epoch = v_current.restore_epoch
                        OR v_previous IS DISTINCT FROM v_current.restore_epoch))
                   OR (v_transition = 'activate' AND
                       (v_current.authority_active IS TRUE OR v_current.state <> 'verified'
                        OR v_epoch <> v_current.restore_epoch
                        OR v_previous IS DISTINCT FROM v_current.previous_epoch)) THEN
                    RAISE EXCEPTION 'recovery transition is not allowed from current database state'
                        USING ERRCODE = '55000';
                END IF;
            ELSE
                IF v_transition <> 'prepare' OR v_generation <> 1 OR v_previous IS NOT NULL THEN
                    RAISE EXCEPTION 'initial recovery state must be generation-one prepare'
                        USING ERRCODE = '55000';
                END IF;
            END IF;

            INSERT INTO ent3.recovery_transition_records (
                transition_id, signed_state, state_digest, anchor_record_digest,
                authority_id, restore_epoch, previous_epoch_id, generation, transition,
                active, actor_id, backup_id, authorization_ref, issued_at, expires_at, recorded_at
            ) VALUES (
                p_transition_id, p_signed_state, v_state_digest, p_anchor_record_digest,
                v_doc->>'authority_id', v_epoch, v_previous, v_generation, v_transition,
                v_active, v_doc->>'actor_id', v_doc->>'backup_id', v_doc->>'authorization_ref',
                (v_doc->>'issued_at')::timestamptz, (v_doc->>'expires_at')::timestamptz, v_now
            );
            RETURN QUERY SELECT p_transition_id, v_generation, v_state_digest,
                v_transition, v_active;
        END
        $function$
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.record_recovery_transition(uuid,bytea,bytea) FROM PUBLIC"
    )
    op.execute(
        """
        CREATE FUNCTION ent3.apply_recovery_transition(p_transition_id uuid)
        RETURNS TABLE(transition_id uuid, restore_epoch uuid, authority_generation bigint,
                      authority_active boolean, invalidated_approvals bigint, audit_event_id uuid)
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        DECLARE
            v_record ent3.recovery_transition_records%ROWTYPE;
            v_current ent3.restore_epochs%ROWTYPE;
            v_approval ent3.approvals%ROWTYPE;
            v_now timestamptz := clock_timestamp();
            v_audit uuid;
            v_invalidated bigint := 0;
        BEGIN
            IF SESSION_USER <> 'ent3_recovery_service' THEN
                RAISE EXCEPTION 'recovery service identity required' USING ERRCODE = '42501';
            END IF;
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            SELECT * INTO v_record FROM ent3.recovery_transition_records AS r
            WHERE r.transition_id = p_transition_id FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'recovery transition record is unavailable' USING ERRCODE = '02000';
            END IF;
            IF v_record.applied_at IS NOT NULL THEN
                RETURN QUERY SELECT v_record.transition_id, v_record.restore_epoch,
                    v_record.generation, v_record.active, v_record.invalidated_approval_count,
                    v_record.audit_event_id;
                RETURN;
            END IF;
            IF v_record.expires_at <= v_now THEN
                RAISE EXCEPTION 'recovery transition authorization expired' USING ERRCODE = '42501';
            END IF;
            SELECT * INTO v_current FROM ent3.restore_epochs AS e WHERE e.current IS TRUE FOR UPDATE;
            IF FOUND THEN
                IF v_record.generation <> COALESCE(v_current.authority_generation, 0) + 1 THEN
                    RAISE EXCEPTION 'recovery transition generation changed after record'
                        USING ERRCODE = '40001';
                END IF;
                IF v_record.transition = 'deactivate' AND
                   (v_current.authority_active IS NOT TRUE OR v_current.state <> 'verified'
                    OR v_record.restore_epoch <> v_current.restore_epoch) THEN
                    RAISE EXCEPTION 'deactivation requires the verified active epoch'
                        USING ERRCODE = '55000';
                ELSIF v_record.transition = 'rotate_epoch' AND
                   (v_current.authority_active IS TRUE OR v_current.state <> 'invalidated'
                    OR v_record.previous_epoch_id IS DISTINCT FROM v_current.restore_epoch
                    OR v_record.restore_epoch = v_current.restore_epoch) THEN
                    RAISE EXCEPTION 'epoch rotation requires prior deactivation and a fresh epoch'
                        USING ERRCODE = '55000';
                ELSIF v_record.transition = 'activate' AND
                   (v_current.authority_active IS TRUE OR v_current.state <> 'verified'
                    OR v_current.verified_at IS NULL
                    OR v_record.restore_epoch <> v_current.restore_epoch
                    OR v_record.previous_epoch_id IS DISTINCT FROM v_current.previous_epoch) THEN
                    RAISE EXCEPTION 'activation requires verified current recovery state'
                        USING ERRCODE = '55000';
                ELSIF v_record.transition = 'prepare' THEN
                    RAISE EXCEPTION 'prepare is only valid before a current epoch exists'
                        USING ERRCODE = '55000';
                END IF;
            ELSIF v_record.transition <> 'prepare' OR v_record.generation <> 1 THEN
                RAISE EXCEPTION 'initial recovery state must be generation-one prepare'
                    USING ERRCODE = '55000';
            END IF;

            IF v_record.transition = 'prepare' THEN
                INSERT INTO ent3.restore_epochs (
                    restore_epoch, previous_epoch, backup_identity_digest, authorized_actor_id,
                    authorization_ref, state, current, authority_generation,
                    recovery_state_digest, authority_active, authorization_expires_at,
                    started_at, verified_at, audit_event_id
                ) VALUES (
                    v_record.restore_epoch, NULL,
                    pg_catalog.sha256(pg_catalog.convert_to(v_record.backup_id, 'UTF8')),
                    v_record.actor_id, v_record.authorization_ref, 'preparing', true,
                    v_record.generation, v_record.state_digest, false, v_record.expires_at,
                    v_now, NULL, NULL
                );
            ELSIF v_record.transition = 'deactivate' THEN
                UPDATE ent3.restore_epochs
                SET state = 'invalidated', authority_generation = v_record.generation,
                    recovery_state_digest = v_record.state_digest, authority_active = false,
                    authorization_expires_at = v_record.expires_at, verified_at = NULL
                WHERE ent3.restore_epochs.restore_epoch = v_current.restore_epoch
                  AND ent3.restore_epochs.current IS TRUE;
            ELSIF v_record.transition = 'rotate_epoch' THEN
                UPDATE ent3.restore_epochs SET current = false
                WHERE ent3.restore_epochs.restore_epoch = v_current.restore_epoch
                  AND ent3.restore_epochs.current IS TRUE;
                FOR v_approval IN
                    SELECT * FROM ent3.approvals AS a
                    WHERE a.issued_restore_epoch = v_current.restore_epoch
                      AND a.status IN ('pending','approved')
                    ORDER BY a.tenant_id, a.project_id, a.approval_pk
                    FOR UPDATE
                LOOP
                    PERFORM pg_catalog.set_config('ent3.tenant_id', v_approval.tenant_id::text, true);
                    PERFORM pg_catalog.set_config('ent3.project_id', v_approval.project_id::text, true);
                    PERFORM pg_catalog.set_config(
                        'ent3.audit_principal_id', v_record.actor_id, true
                    );
                    UPDATE ent3.approvals SET status = 'revoked', remaining_uses = 0,
                        revision = revision + 1, updated_at = v_now
                    WHERE approval_pk = v_approval.approval_pk;
                    INSERT INTO ent3.approval_transitions (
                        transition_id, tenant_id, project_id, approval_pk, revision,
                        previous_status, new_status, actor_id, reason_code, occurred_at, recorded_at
                    ) VALUES (
                        pg_catalog.gen_random_uuid(), v_approval.tenant_id, v_approval.project_id,
                        v_approval.approval_pk, v_approval.revision + 1, v_approval.status,
                        'revoked', v_record.actor_id, 'recovery_epoch_rotated', v_now, v_now
                    );
                    INSERT INTO ent3.approval_replay_tombstones (
                        tenant_id, project_id, approval_id, terminal_state,
                        terminal_at, consumption_digest, restore_epoch
                    ) VALUES (
                        v_approval.tenant_id, v_approval.project_id, v_approval.approval_id,
                        'revoked', v_now, NULL, v_current.restore_epoch
                    ) ON CONFLICT (tenant_id, project_id, approval_id) DO NOTHING;
                    v_invalidated := v_invalidated + 1;
                END LOOP;
                INSERT INTO ent3.restore_epochs (
                    restore_epoch, previous_epoch, backup_identity_digest, authorized_actor_id,
                    authorization_ref, state, current, authority_generation,
                    recovery_state_digest, authority_active, authorization_expires_at,
                    started_at, verified_at, audit_event_id
                ) VALUES (
                    v_record.restore_epoch, v_record.previous_epoch_id,
                    pg_catalog.sha256(pg_catalog.convert_to(v_record.backup_id, 'UTF8')),
                    v_record.actor_id, v_record.authorization_ref, 'preparing', true,
                    v_record.generation, v_record.state_digest, false, v_record.expires_at,
                    v_now, NULL, NULL
                );
            ELSE
                UPDATE ent3.restore_epochs
                SET authority_generation = v_record.generation,
                    recovery_state_digest = v_record.state_digest,
                    authority_active = true,
                    authorization_expires_at = v_record.expires_at
                WHERE ent3.restore_epochs.restore_epoch = v_current.restore_epoch
                  AND ent3.restore_epochs.current IS TRUE
                  AND ent3.restore_epochs.state = 'verified'
                  AND ent3.restore_epochs.verified_at IS NOT NULL;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'activation requires successful verification'
                        USING ERRCODE = '55000';
                END IF;
            END IF;

            v_audit := v_record.transition_id;
            INSERT INTO ent3.security_audit_events (
                event_id, decision_id, tenant_id, project_id, principal_id, principal_kind,
                action, resource_id, policy_version, outcome, denial_reason, correlation_id,
                approval_id, approval_pk, occurred_at, recorded_at, schema_name,
                schema_version, safe_fields
            ) VALUES (
                v_audit, NULL, NULL, NULL, NULL, NULL, 'security.change',
                'recovery-authority', 'ent3.recovery-transition.v1', 'ALLOW', NULL,
                'recovery-transition:' || v_record.transition_id::text,
                NULL, NULL, v_record.issued_at, v_now, 'ent3.recovery-transition', '1.0',
                pg_catalog.jsonb_build_object(
                    'transition_id', v_record.transition_id,
                    'transition', v_record.transition,
                    'authority_id', v_record.authority_id,
                    'epoch_id', v_record.restore_epoch,
                    'previous_epoch_id', v_record.previous_epoch_id,
                    'generation', v_record.generation,
                    'state_digest', pg_catalog.encode(v_record.state_digest, 'hex'),
                    'anchor_record_digest', pg_catalog.encode(v_record.anchor_record_digest, 'hex'),
                    'actor_id', v_record.actor_id,
                    'authorization_ref', v_record.authorization_ref,
                    'backup_id', v_record.backup_id,
                    'invalidated_approvals', v_invalidated
                )
            );
            UPDATE ent3.recovery_transition_records
            SET applied_at = v_now, audit_event_id = v_audit,
                invalidated_approval_count = v_invalidated
            WHERE ent3.recovery_transition_records.transition_id = p_transition_id;
            RETURN QUERY SELECT p_transition_id, v_record.restore_epoch,
                v_record.generation, v_record.active, v_invalidated, v_audit;
        END
        $function$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION ent3.apply_recovery_transition(uuid) FROM PUBLIC")

    op.execute(
        """
        CREATE FUNCTION ent3.verify_recovery_transition(p_transition_id uuid)
        RETURNS TABLE(transition_id uuid, restore_epoch uuid, authority_generation bigint,
                      verified_at timestamptz, audit_event_id uuid)
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        DECLARE
            v_record ent3.recovery_transition_records%ROWTYPE;
            v_current ent3.restore_epochs%ROWTYPE;
            v_now timestamptz := clock_timestamp();
            v_audit uuid;
        BEGIN
            IF SESSION_USER <> 'ent3_recovery_service' THEN
                RAISE EXCEPTION 'recovery service identity required' USING ERRCODE = '42501';
            END IF;
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            SELECT * INTO v_record FROM ent3.recovery_transition_records AS r
            WHERE r.transition_id = p_transition_id FOR UPDATE;
            IF NOT FOUND OR v_record.applied_at IS NULL THEN
                RAISE EXCEPTION 'applied recovery transition is unavailable' USING ERRCODE = '02000';
            END IF;
            IF v_record.verified_at IS NOT NULL THEN
                RETURN QUERY SELECT v_record.transition_id, v_record.restore_epoch,
                    v_record.generation, v_record.verified_at,
                    v_record.verification_audit_event_id;
                RETURN;
            END IF;
            IF v_record.transition NOT IN ('prepare','rotate_epoch') OR v_record.active THEN
                RAISE EXCEPTION 'only a current inactive preparation or rotation can be verified'
                    USING ERRCODE = '55000';
            END IF;
            SELECT * INTO v_current FROM ent3.restore_epochs AS e
            WHERE e.restore_epoch = v_record.restore_epoch AND e.current IS TRUE FOR UPDATE;
            IF NOT FOUND OR v_current.state <> 'preparing'
               OR v_current.authority_active IS TRUE
               OR v_current.authority_generation <> v_record.generation
               OR v_current.recovery_state_digest <> v_record.state_digest THEN
                RAISE EXCEPTION 'current recovery epoch does not match the recorded preparation'
                    USING ERRCODE = '55000';
            END IF;
            IF v_record.previous_epoch_id IS NOT NULL AND EXISTS (
                SELECT 1 FROM ent3.approvals AS a
                WHERE a.issued_restore_epoch = v_record.previous_epoch_id
                  AND a.status IN ('pending','approved')
            ) THEN
                RAISE EXCEPTION 'pre-restore approvals remain executable'
                    USING ERRCODE = '55000';
            END IF;
            IF v_record.transition = 'rotate_epoch'
               AND (SELECT count(*) FROM ent3.approval_replay_tombstones AS t
                    JOIN ent3.approvals AS a ON a.tenant_id=t.tenant_id
                     AND a.project_id=t.project_id AND a.approval_id=t.approval_id
                    WHERE a.issued_restore_epoch=v_record.previous_epoch_id
                      AND a.status='revoked' AND t.terminal_state='revoked')
                   < v_record.invalidated_approval_count THEN
                RAISE EXCEPTION 'pre-restore replay tombstones are incomplete'
                    USING ERRCODE = '55000';
            END IF;
            UPDATE ent3.restore_epochs AS e SET state = 'verified', verified_at = v_now
            WHERE e.restore_epoch = v_record.restore_epoch AND e.current IS TRUE
              AND e.state = 'preparing' AND e.authority_active IS FALSE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'recovery verification state changed concurrently'
                    USING ERRCODE = '40001';
            END IF;
            v_audit := pg_catalog.gen_random_uuid();
            INSERT INTO ent3.security_audit_events (
                event_id, decision_id, tenant_id, project_id, principal_id, principal_kind,
                action, resource_id, policy_version, outcome, denial_reason, correlation_id,
                approval_id, approval_pk, occurred_at, recorded_at, schema_name,
                schema_version, safe_fields
            ) VALUES (
                v_audit, NULL, NULL, NULL, NULL, NULL, 'security.change',
                'recovery-authority', 'ent3.recovery-transition.v1', 'ALLOW', NULL,
                'recovery-verified:' || v_record.transition_id::text,
                NULL, NULL, v_now, v_now, 'ent3.recovery-verification', '1.0',
                pg_catalog.jsonb_build_object(
                    'transition_id', v_record.transition_id,
                    'epoch_id', v_record.restore_epoch,
                    'generation', v_record.generation,
                    'checks', pg_catalog.jsonb_build_array(
                        'current_epoch_matches_record', 'epoch_inactive',
                        'no_executable_pre_restore_approvals',
                        'replay_tombstones_complete'
                    )
                )
            );
            UPDATE ent3.recovery_transition_records
            SET verified_at = v_now, verification_audit_event_id = v_audit
            WHERE ent3.recovery_transition_records.transition_id = p_transition_id;
            RETURN QUERY SELECT p_transition_id, v_record.restore_epoch,
                v_record.generation, v_now, v_audit;
        END
        $function$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION ent3.verify_recovery_transition(uuid) FROM PUBLIC")

    op.execute(
        """
        CREATE FUNCTION ent3.recovery_activation_ready()
        RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = pg_catalog
        SET row_security = on
        AS $function$
        BEGIN
            IF SESSION_USER <> 'ent3_recovery_service' THEN
                RAISE EXCEPTION 'recovery service identity required' USING ERRCODE = '42501';
            END IF;
            PERFORM pg_catalog.pg_advisory_xact_lock(484821117083);
            RETURN EXISTS (
                SELECT 1 FROM ent3.restore_epochs AS e
                WHERE e.current IS TRUE AND e.state = 'verified'
                  AND e.verified_at IS NOT NULL AND e.authority_active IS FALSE
            );
        END
        $function$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION ent3.recovery_activation_ready() FROM PUBLIC")

    for signature in (
        "ent3.record_recovery_transition(uuid,bytea,bytea)",
        "ent3.apply_recovery_transition(uuid)",
        "ent3.verify_recovery_transition(uuid)",
        "ent3.recovery_activation_ready()",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO ent3_recovery_service")
        op.execute(f"ALTER FUNCTION {signature} OWNER TO ent3_recovery_ops")
    # Ownership changes apply the new owner's default function ACLs. Revoke again
    # while acting as the owner so the guard trigger function remains private.
    op.execute("SET LOCAL ROLE ent3_recovery_ops")
    op.execute(
        "REVOKE ALL ON FUNCTION ent3.guard_recovery_transition_record() "
        "FROM PUBLIC, ent3_recovery_service"
    )
    op.execute("RESET ROLE")
    op.execute("REVOKE CREATE ON SCHEMA ent3 FROM ent3_recovery_ops")


def downgrade() -> None:
    for signature in (
        "ent3.verify_recovery_transition(uuid)",
        "ent3.apply_recovery_transition(uuid)",
        "ent3.record_recovery_transition(uuid,bytea,bytea)",
        "ent3.recovery_activation_ready()",
        "ent3.guard_recovery_transition_record()",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC, ent3_recovery_service")
    op.execute("DROP FUNCTION IF EXISTS ent3.verify_recovery_transition(uuid)")
    op.execute("DROP FUNCTION IF EXISTS ent3.apply_recovery_transition(uuid)")
    op.execute("DROP FUNCTION IF EXISTS ent3.record_recovery_transition(uuid,bytea,bytea)")
    op.execute("DROP FUNCTION IF EXISTS ent3.recovery_activation_ready()")
    op.execute(
        "DROP TRIGGER IF EXISTS recovery_transition_record_append_only "
        "ON ent3.recovery_transition_records"
    )
    op.execute("DROP FUNCTION IF EXISTS ent3.guard_recovery_transition_record()")
    op.execute("DROP POLICY IF EXISTS audit_writer_principal_identity ON ent3.principals")
    for table, policy in (
        ("recovery_transition_records", "recovery_transition_records_ops"),
        ("restore_epochs", "recovery_ops_all_restore_epochs"),
        ("approvals", "recovery_ops_all_approvals"),
        ("approval_transitions", "recovery_ops_all_approval_transitions"),
        ("approval_replay_tombstones", "recovery_ops_all_replay_tombstones"),
        ("security_audit_events", "recovery_ops_global_audit"),
    ):
        op.execute(f"DROP POLICY IF EXISTS {policy} ON ent3.{table}")
    op.execute("DROP TABLE IF EXISTS ent3.recovery_transition_records")
