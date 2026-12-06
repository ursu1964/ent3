"""Explicit database tenant/project context."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.orm import Session


class TenantProjectContext(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tenant_id: UUID
    project_id: UUID


def set_transaction_context(session: Session, context: TenantProjectContext) -> None:
    """Set RLS context transaction-locally; pooled connections cannot retain it."""
    session.execute(
        text(
            "SELECT set_config('ent3.tenant_id', :tenant_id, true), "
            "set_config('ent3.project_id', :project_id, true)"
        ),
        {"tenant_id": str(context.tenant_id), "project_id": str(context.project_id)},
    )
