"""grant scoped read access for ambiguous-commit reconciliation

Revision ID: 5b6ec9d81340
Revises: 4a9d2c7e6f10
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision = "5b6ec9d81340"
down_revision = "4a9d2c7e6f10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "GRANT SELECT ON ent3.approvals, ent3.approval_transitions, "
        "ent3.approval_consumptions, ent3.action_attempts, "
        "ent3.security_audit_events TO ent3_recovery"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE SELECT ON ent3.approvals, ent3.approval_transitions, "
        "ent3.approval_consumptions, ent3.action_attempts, "
        "ent3.security_audit_events FROM ent3_recovery"
    )
