"""force lifecycle-event row security and append-only application access

Revision ID: e9c4a71d6b20
Revises: ad4c2b9e6f10
Create Date: 2026-12-08 00:00:00.000000
"""

from __future__ import annotations

from alembic import op

revision = "e9c4a71d6b20"
down_revision = "ad4c2b9e6f10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Refuse to normalize an unknown live state. This migration is designed for
    # the exact migration-source baseline where lifecycle_events has two
    # dormant global policies and RLS has not yet been enabled.
    op.execute(
        """
        DO $$
        DECLARE
            lifecycle_oid oid;
            policy_count integer;
            expected_roles text[] := ARRAY[
                'ent3_app', 'ent3_approval_mutator', 'ent3_audit_reader',
                'ent3_audit_writer', 'ent3_backup', 'ent3_global_event_reader',
                'ent3_global_event_writer', 'ent3_identity_sync', 'ent3_migrator',
                'ent3_outbox_dispatcher', 'ent3_recovery', 'ent3_recovery_ops',
                'ent3_recovery_service', 'ent3_retention'
            ];
            expected_memberships text[] := ARRAY[
                'ent3_approval_mutator', 'ent3_audit_writer', 'ent3_recovery_ops',
                'ent3_global_event_reader', 'ent3_global_event_writer'
            ];
        BEGIN
            SELECT c.oid INTO lifecycle_oid
            FROM pg_catalog.pg_class AS c
            JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname = 'ent3' AND c.relname = 'lifecycle_events'
              AND c.relkind = 'r';

            IF lifecycle_oid IS NULL THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: lifecycle_events is absent';
            END IF;

            IF current_user <> 'ent3_migrator' THEN
                RAISE EXCEPTION 'PERS-S01 requires the ent3_migrator execution role';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM unnest(expected_roles) AS expected(role_name)
                LEFT JOIN pg_catalog.pg_roles AS role_row
                  ON role_row.rolname::text = expected.role_name
                WHERE role_row.oid IS NULL
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: required ENT3 role inventory is incomplete';
            END IF;

            IF (SELECT pg_catalog.pg_get_userbyid(c.relowner)
                FROM pg_catalog.pg_class AS c WHERE c.oid = lifecycle_oid)
               <> 'ent3_migrator'
            THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: unexpected table owner';
            END IF;

            IF EXISTS (
                SELECT 1 FROM pg_catalog.pg_class AS c
                WHERE c.oid = lifecycle_oid
                  AND (c.relrowsecurity OR c.relforcerowsecurity)
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: unexpected existing RLS state';
            END IF;

            SELECT count(*) INTO policy_count
            FROM pg_catalog.pg_policies AS p
            WHERE p.schemaname = 'ent3' AND p.tablename = 'lifecycle_events';

            IF policy_count <> 2
               OR NOT EXISTS (
                    SELECT 1 FROM pg_catalog.pg_policies AS p
                    WHERE p.schemaname = 'ent3'
                      AND p.tablename = 'lifecycle_events'
                      AND p.policyname = 'global_lifecycle_read'
                      AND p.permissive = 'PERMISSIVE'
                      AND p.roles = ARRAY['ent3_global_event_reader']::name[]
                      AND p.cmd = 'ALL'
                      AND lower(regexp_replace(coalesce(p.qual, ''), '[[:space:]]', '', 'g'))
                          IN (
                              '((tenant_idisnull)and(project_idisnull))',
                              '(tenant_idisnull)and(project_idisnull)',
                              '(tenant_idisnullandproject_idisnull)',
                              'tenant_idisnullandproject_idisnull'
                          )
                      AND p.with_check IS NULL
                )
               OR NOT EXISTS (
                    SELECT 1 FROM pg_catalog.pg_policies AS p
                    WHERE p.schemaname = 'ent3'
                      AND p.tablename = 'lifecycle_events'
                      AND p.policyname = 'global_lifecycle_insert'
                      AND p.permissive = 'PERMISSIVE'
                      AND p.roles = ARRAY['ent3_global_event_writer']::name[]
                      AND p.cmd = 'ALL'
                      AND p.qual IS NULL
                      AND lower(regexp_replace(coalesce(p.with_check, ''), '[[:space:]]', '', 'g'))
                          IN (
                              '((tenant_idisnull)and(project_idisnull))',
                              '(tenant_idisnull)and(project_idisnull)',
                              '(tenant_idisnullandproject_idisnull)',
                              'tenant_idisnullandproject_idisnull'
                          )
                )
            THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: unexpected lifecycle policy set';
            END IF;

            IF NOT EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles
                WHERE rolname = 'ent3_app' AND rolcanlogin
                  AND NOT rolsuper AND NOT rolbypassrls AND NOT rolinherit
                  AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication
            ) OR NOT EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles
                WHERE rolname = 'ent3_migrator' AND rolcanlogin
                  AND NOT rolsuper AND NOT rolbypassrls AND NOT rolinherit
                  AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication
            ) OR NOT EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles
                WHERE rolname = 'ent3_global_event_reader' AND NOT rolcanlogin
                  AND NOT rolsuper AND NOT rolbypassrls AND NOT rolinherit
                  AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication
            ) OR NOT EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles
                WHERE rolname = 'ent3_global_event_writer' AND NOT rolcanlogin
                  AND NOT rolsuper AND NOT rolbypassrls AND NOT rolinherit
                  AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication
            ) OR NOT EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles
                WHERE rolname = 'ent3_outbox_dispatcher' AND rolcanlogin
                  AND NOT rolsuper AND NOT rolbypassrls AND NOT rolinherit
                  AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: unexpected role attributes';
            END IF;

            IF pg_catalog.pg_has_role(
                   'ent3_app', 'ent3_global_event_reader', 'MEMBER'
               ) OR pg_catalog.pg_has_role(
                   'ent3_app', 'ent3_global_event_writer', 'MEMBER'
               ) OR pg_catalog.pg_has_role(
                   'ent3_app', 'ent3_outbox_dispatcher', 'MEMBER'
               ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: app has privileged role membership';
            END IF;

            IF NOT pg_catalog.has_table_privilege(
                    'ent3_app', lifecycle_oid, 'SELECT'
               ) OR NOT pg_catalog.has_table_privilege(
                    'ent3_app', lifecycle_oid, 'INSERT'
               ) OR NOT pg_catalog.has_table_privilege(
                    'ent3_app', lifecycle_oid, 'UPDATE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_app', lifecycle_oid, 'DELETE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_app', lifecycle_oid, 'TRUNCATE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_app', lifecycle_oid, 'REFERENCES'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_app', lifecycle_oid, 'TRIGGER'
               ) OR NOT pg_catalog.has_table_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'SELECT'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'INSERT'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'UPDATE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'DELETE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'TRUNCATE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'REFERENCES'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'TRIGGER'
               ) OR pg_catalog.has_any_column_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'INSERT'
               ) OR pg_catalog.has_any_column_privilege(
                    'ent3_global_event_reader', lifecycle_oid, 'UPDATE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'SELECT'
               ) OR NOT pg_catalog.has_table_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'INSERT'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'UPDATE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'DELETE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'TRUNCATE'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'REFERENCES'
               ) OR pg_catalog.has_table_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'TRIGGER'
               ) OR pg_catalog.has_any_column_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'SELECT'
               ) OR pg_catalog.has_any_column_privilege(
                    'ent3_global_event_writer', lifecycle_oid, 'UPDATE'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'SELECT'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'INSERT'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'UPDATE'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'DELETE'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'TRUNCATE'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'REFERENCES'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'TRIGGER'
               ) OR pg_catalog.has_any_column_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'SELECT'
               ) OR pg_catalog.has_any_column_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'INSERT'
               ) OR pg_catalog.has_any_column_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'UPDATE'
               ) OR pg_catalog.has_any_column_privilege(
                   'ent3_outbox_dispatcher', lifecycle_oid, 'REFERENCES'
               ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: unexpected effective table privileges';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_roles AS r
                WHERE r.rolname IN ('ent3_app', 'ent3_outbox_dispatcher')
                  AND EXISTS (
                      SELECT 1 FROM pg_catalog.pg_auth_members AS m
                      WHERE m.member = r.oid OR m.roleid = r.oid
                  )
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: application/global role membership is unexpected';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_auth_members AS m
                JOIN pg_catalog.pg_roles AS member_role ON member_role.oid = m.member
                JOIN pg_catalog.pg_roles AS granted_role ON granted_role.oid = m.roleid
                WHERE member_role.rolname = 'ent3_migrator'
                  AND granted_role.rolname::text <> ALL(expected_memberships)
            ) OR EXISTS (
                SELECT 1
                FROM pg_catalog.pg_auth_members AS m
                JOIN pg_catalog.pg_roles AS member_role ON member_role.oid = m.member
                JOIN pg_catalog.pg_roles AS granted_role ON granted_role.oid = m.roleid
                WHERE member_role.rolname = 'ent3_migrator'
                  AND granted_role.rolname::text = ANY(expected_memberships)
                  AND (m.admin_option OR m.inherit_option OR NOT m.set_option)
            ) OR EXISTS (
                SELECT 1
                FROM unnest(expected_memberships) AS expected(role_name)
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM pg_catalog.pg_auth_members AS m
                    JOIN pg_catalog.pg_roles AS member_role ON member_role.oid = m.member
                    JOIN pg_catalog.pg_roles AS granted_role ON granted_role.oid = m.roleid
                    WHERE member_role.rolname = 'ent3_migrator'
                      AND granted_role.rolname::text = expected.role_name
                      AND NOT m.admin_option AND NOT m.inherit_option AND m.set_option
                )
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: ent3_migrator membership or SET ROLE boundary is unexpected';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_auth_members AS m
                JOIN pg_catalog.pg_roles AS member_role ON member_role.oid = m.member
                JOIN pg_catalog.pg_roles AS granted_role ON granted_role.oid = m.roleid
                WHERE member_role.rolname::text = ANY(expected_memberships)
                  OR (granted_role.rolname::text = ANY(expected_memberships)
                      AND member_role.rolname <> 'ent3_migrator')
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: capability role has an unexpected membership path';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_roles AS r
                WHERE r.rolname::text = ANY(expected_memberships)
                  AND (r.rolcanlogin OR r.rolsuper OR r.rolbypassrls OR r.rolinherit)
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: capability role can log in or escalate';
            END IF;

            IF pg_catalog.has_table_privilege(
                   'ent3_app', lifecycle_oid, 'SELECT WITH GRANT OPTION'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_app', lifecycle_oid, 'INSERT WITH GRANT OPTION'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_app', lifecycle_oid, 'UPDATE WITH GRANT OPTION'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', lifecycle_oid, 'SELECT WITH GRANT OPTION'
               ) OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', lifecycle_oid, 'INSERT WITH GRANT OPTION'
               ) OR EXISTS (
                   SELECT 1
                   FROM pg_catalog.pg_attribute AS a
                   WHERE a.attrelid = lifecycle_oid
                     AND a.attnum > 0 AND NOT a.attisdropped
                     AND EXISTS (
                         SELECT 1
                         FROM (VALUES
                             ('ent3_app', 'SELECT'), ('ent3_app', 'INSERT'),
                             ('ent3_app', 'UPDATE'), ('ent3_app', 'REFERENCES'),
                             ('ent3_global_event_reader', 'SELECT'),
                             ('ent3_global_event_reader', 'INSERT'),
                             ('ent3_global_event_reader', 'UPDATE'), ('ent3_global_event_reader', 'REFERENCES'),
                             ('ent3_global_event_writer', 'SELECT'),
                             ('ent3_global_event_writer', 'INSERT'),
                             ('ent3_global_event_writer', 'UPDATE'), ('ent3_global_event_writer', 'REFERENCES')
                         ) AS grant_check(role_name, privilege_name)
                         WHERE pg_catalog.has_column_privilege(
                             grant_check.role_name, lifecycle_oid, a.attnum,
                             grant_check.privilege_name || ' WITH GRANT OPTION'
                         )
                     )
               ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: unexpected privilege grant option';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_class AS c
                CROSS JOIN LATERAL pg_catalog.aclexplode(
                    coalesce(c.relacl, pg_catalog.acldefault('r', c.relowner))
                ) AS acl
                WHERE c.oid = lifecycle_oid AND acl.grantee = 0
            ) OR EXISTS (
                SELECT 1
                FROM pg_catalog.pg_attribute AS a
                CROSS JOIN LATERAL pg_catalog.aclexplode(a.attacl) AS acl
                WHERE a.attrelid = lifecycle_oid
                  AND a.attnum > 0 AND NOT a.attisdropped
                  AND acl.grantee = 0
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: PUBLIC has table or column privileges';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_roles AS backup_role
                WHERE backup_role.rolname = 'ent3_backup'
                  AND (
                      backup_role.rolsuper
                      OR NOT backup_role.rolcanlogin
                      OR backup_role.rolcreatedb
                      OR backup_role.rolcreaterole
                      OR backup_role.rolreplication
                      OR NOT backup_role.rolbypassrls
                      OR backup_role.rolinherit
                      OR EXISTS (
                          SELECT 1 FROM pg_catalog.pg_auth_members AS membership
                          WHERE membership.member = backup_role.oid
                             OR membership.roleid = backup_role.oid
                      )
                      OR pg_catalog.has_table_privilege(
                          backup_role.rolname, lifecycle_oid, 'INSERT'
                      )
                      OR pg_catalog.has_table_privilege(
                          backup_role.rolname, lifecycle_oid, 'UPDATE'
                      )
                      OR pg_catalog.has_table_privilege(
                          backup_role.rolname, lifecycle_oid, 'DELETE'
                      )
                      OR pg_catalog.has_table_privilege(
                          backup_role.rolname, lifecycle_oid, 'TRUNCATE'
                      )
                      OR pg_catalog.has_table_privilege(
                          backup_role.rolname, lifecycle_oid, 'REFERENCES'
                      )
                      OR pg_catalog.has_table_privilege(
                          backup_role.rolname, lifecycle_oid, 'TRIGGER'
                      )
                      OR pg_catalog.has_any_column_privilege(
                          backup_role.rolname, lifecycle_oid, 'INSERT'
                      )
                      OR pg_catalog.has_any_column_privilege(
                          backup_role.rolname, lifecycle_oid, 'UPDATE'
                      )
                      OR pg_catalog.has_table_privilege(
                          backup_role.rolname, lifecycle_oid, 'SELECT WITH GRANT OPTION'
                      )
                      OR EXISTS (
                          SELECT 1
                          FROM pg_catalog.pg_attribute AS a
                          WHERE a.attrelid = lifecycle_oid
                            AND a.attnum > 0 AND NOT a.attisdropped
                            AND (
                                pg_catalog.has_column_privilege(
                                    backup_role.rolname, lifecycle_oid, a.attnum,
                                    'SELECT WITH GRANT OPTION'
                                )
                                OR
                                pg_catalog.has_column_privilege(
                                    backup_role.rolname, lifecycle_oid, a.attnum,
                                    'INSERT WITH GRANT OPTION'
                                )
                                OR pg_catalog.has_column_privilege(
                                    backup_role.rolname, lifecycle_oid, a.attnum,
                                    'UPDATE WITH GRANT OPTION'
                                )
                            )
                      )
                      OR pg_catalog.has_schema_privilege(
                          backup_role.rolname, 'ent3', 'CREATE'
                      )
                      OR EXISTS (
                          SELECT 1
                          FROM pg_catalog.pg_proc AS function_row
                          JOIN pg_catalog.pg_namespace AS function_schema
                            ON function_schema.oid = function_row.pronamespace
                          WHERE function_schema.nspname = 'ent3'
                            AND pg_catalog.has_function_privilege(
                                backup_role.rolname, function_row.oid, 'EXECUTE'
                            )
                      )
                      OR EXISTS (
                          SELECT 1 FROM pg_catalog.pg_class AS object_row
                          JOIN pg_catalog.pg_namespace AS object_schema
                            ON object_schema.oid = object_row.relnamespace
                          WHERE object_schema.nspname = 'ent3'
                            AND object_row.relowner = backup_role.oid
                      )
                  )
            ) THEN
                RAISE EXCEPTION 'PERS-S01 precondition failed: ent3_backup boundary is not read-only BYPASSRLS';
            END IF;
        END
        $$
        """
    )

    op.execute("REVOKE UPDATE ON TABLE ent3.lifecycle_events FROM ent3_app")
    op.execute(
        """
        DO $$
        DECLARE
            col_name text;
        BEGIN
            FOR col_name IN
                SELECT a.attname
                FROM pg_catalog.pg_attribute AS a
                WHERE a.attrelid = 'ent3.lifecycle_events'::regclass
                  AND a.attnum > 0
                  AND NOT a.attisdropped
            LOOP
                EXECUTE format(
                    'REVOKE UPDATE (%I) ON TABLE ent3.lifecycle_events FROM ent3_app',
                    col_name
                );
            END LOOP;

            IF pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'UPDATE'
               )
               OR pg_catalog.has_any_column_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'UPDATE'
               )
            THEN
                RAISE EXCEPTION
                    'PERS-S01 failed: effective table or column UPDATE remains for ent3_app';
            END IF;
        END
        $$
        """
    )

    op.execute("DROP POLICY global_lifecycle_read ON ent3.lifecycle_events")
    op.execute("DROP POLICY global_lifecycle_insert ON ent3.lifecycle_events")
    op.execute(
        """
        CREATE POLICY lifecycle_events_app_select
        ON ent3.lifecycle_events
        AS PERMISSIVE FOR SELECT TO ent3_app
        USING (
            tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
            AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY lifecycle_events_app_insert
        ON ent3.lifecycle_events
        AS PERMISSIVE FOR INSERT TO ent3_app
        WITH CHECK (
            tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
            AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY lifecycle_events_app_scope_guard
        ON ent3.lifecycle_events
        AS RESTRICTIVE FOR ALL TO ent3_app
        USING (
            tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
            AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('ent3.tenant_id', true), '')::uuid
            AND project_id = NULLIF(current_setting('ent3.project_id', true), '')::uuid
        )
        """
    )
    op.execute(
        """
        CREATE POLICY global_lifecycle_read
        ON ent3.lifecycle_events
        AS PERMISSIVE FOR SELECT TO ent3_global_event_reader
        USING (tenant_id IS NULL AND project_id IS NULL)
        """
    )
    op.execute(
        """
        CREATE POLICY global_lifecycle_insert
        ON ent3.lifecycle_events
        AS PERMISSIVE FOR INSERT TO ent3_global_event_writer
        WITH CHECK (tenant_id IS NULL AND project_id IS NULL)
        """
    )
    op.execute(
        """
        CREATE POLICY lifecycle_events_global_scope_guard
        ON ent3.lifecycle_events
        AS RESTRICTIVE FOR ALL
        TO ent3_global_event_reader, ent3_global_event_writer
        USING (tenant_id IS NULL AND project_id IS NULL)
        WITH CHECK (tenant_id IS NULL AND project_id IS NULL)
        """
    )

    op.execute("ALTER TABLE ent3.lifecycle_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ent3.lifecycle_events FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_catalog.pg_class AS c
                WHERE c.oid = 'ent3.lifecycle_events'::regclass
                  AND c.relrowsecurity AND c.relforcerowsecurity
            ) THEN
                RAISE EXCEPTION 'PERS-S01 failed: lifecycle_events RLS is not enabled and forced';
            END IF;

            IF pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'UPDATE'
               )
               OR pg_catalog.has_any_column_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'UPDATE'
               )
               OR NOT pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'SELECT'
               )
               OR NOT pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'INSERT'
               )
               OR NOT pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'SELECT'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'INSERT'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'SELECT'
               )
               OR NOT pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'INSERT'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'SELECT WITH GRANT OPTION'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'INSERT WITH GRANT OPTION'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events',
                   'SELECT WITH GRANT OPTION'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events',
                   'INSERT WITH GRANT OPTION'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'DELETE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'TRUNCATE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'REFERENCES'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_app', 'ent3.lifecycle_events', 'TRIGGER'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'UPDATE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'DELETE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'TRUNCATE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'REFERENCES'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'TRIGGER'
               )
               OR pg_catalog.has_any_column_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'INSERT'
               )
               OR pg_catalog.has_any_column_privilege(
                   'ent3_global_event_reader', 'ent3.lifecycle_events', 'UPDATE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'SELECT'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'UPDATE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'DELETE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'TRUNCATE'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'REFERENCES'
               )
               OR pg_catalog.has_table_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'TRIGGER'
               )
               OR pg_catalog.has_any_column_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'SELECT'
               )
               OR pg_catalog.has_any_column_privilege(
                   'ent3_global_event_writer', 'ent3.lifecycle_events', 'UPDATE'
               ) THEN
                RAISE EXCEPTION 'PERS-S01 failed: effective lifecycle privilege verification failed';
            END IF;

            IF (
                SELECT count(*) FROM pg_catalog.pg_policies AS p
                WHERE p.schemaname = 'ent3' AND p.tablename = 'lifecycle_events'
            ) <> 6 THEN
                RAISE EXCEPTION 'PERS-S01 failed: unexpected lifecycle policy count';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_class AS c
                JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = 'ent3'
                  AND c.relname IN (
                      'principal_memberships', 'policy_versions', 'tasks', 'executions',
                      'action_attempts', 'approver_authority', 'approvals',
                      'approval_transitions', 'approval_consumptions', 'security_audit_events',
                      'lifecycle_events', 'outbox_deliveries', 'approval_replay_tombstones',
                      'retention_holds', 'tenants', 'projects', 'principals', 'restore_epochs',
                      'recovery_transition_records'
                  )
                  AND (pg_catalog.pg_get_userbyid(c.relowner) <> 'ent3_migrator'
                       OR NOT c.relrowsecurity OR NOT c.relforcerowsecurity)
            ) THEN
                RAISE EXCEPTION 'PERS-S01 failed: protected-table owner or forced-RLS state differs';
            END IF;

            IF (
                SELECT count(*)
                FROM pg_catalog.pg_class AS c
                JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
                WHERE n.nspname = 'ent3' AND c.relkind IN ('r', 'p')
                  AND c.relname IN (
                      'principal_memberships', 'policy_versions', 'tasks', 'executions',
                      'action_attempts', 'approver_authority', 'approvals',
                      'approval_transitions', 'approval_consumptions', 'security_audit_events',
                      'lifecycle_events', 'outbox_deliveries', 'approval_replay_tombstones',
                      'retention_holds', 'tenants', 'projects', 'principals', 'restore_epochs',
                      'recovery_transition_records'
                  )
            ) <> 19 THEN
                RAISE EXCEPTION 'PERS-S01 failed: protected-table inventory is incomplete';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM (VALUES
                    ('lifecycle_events_app_select', 'PERMISSIVE', ARRAY['ent3_app']::name[], 'SELECT', true, false),
                    ('lifecycle_events_app_insert', 'PERMISSIVE', ARRAY['ent3_app']::name[], 'INSERT', false, true),
                    ('lifecycle_events_app_scope_guard', 'RESTRICTIVE', ARRAY['ent3_app']::name[], 'ALL', true, true),
                    ('global_lifecycle_read', 'PERMISSIVE', ARRAY['ent3_global_event_reader']::name[], 'SELECT', true, false),
                    ('global_lifecycle_insert', 'PERMISSIVE', ARRAY['ent3_global_event_writer']::name[], 'INSERT', false, true),
                    ('lifecycle_events_global_scope_guard', 'RESTRICTIVE', ARRAY['ent3_global_event_reader', 'ent3_global_event_writer']::name[], 'ALL', true, true)
                ) AS expected(policyname, permissive, roles, cmd, needs_qual, needs_check)
                LEFT JOIN pg_catalog.pg_policies AS p
                  ON p.schemaname = 'ent3'
                 AND p.tablename = 'lifecycle_events'
                 AND p.policyname = expected.policyname
                WHERE p.policyname IS NULL
                   OR p.permissive <> expected.permissive
                   OR p.roles <> expected.roles
                   OR p.cmd <> expected.cmd
                   OR (expected.needs_qual AND p.qual IS NULL)
                   OR (NOT expected.needs_qual AND p.qual IS NOT NULL)
                   OR (expected.needs_check AND p.with_check IS NULL)
                   OR (NOT expected.needs_check AND p.with_check IS NOT NULL)
            ) THEN
                RAISE EXCEPTION 'PERS-S01 failed: lifecycle policy inventory or command boundary differs';
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "PERS-S01 RLS remediation is forward-only; create a reviewed forward migration instead"
    )
