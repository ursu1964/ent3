"""SQLAlchemy models for the ENT3 modular-monolith persistence schema."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "ent3"


class Base(DeclarativeBase):
    metadata = MetaData(
        schema=SCHEMA,
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        },
    )


class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = (CheckConstraint("revision >= 0", name="revision_nonnegative"),)

    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_key"),
        UniqueConstraint("tenant_id", "project_id"),
        ForeignKeyConstraint(["tenant_id"], ["ent3.tenants.tenant_id"]),
        CheckConstraint("revision >= 0", name="revision_nonnegative"),
    )

    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)


class Principal(Base):
    __tablename__ = "principals"
    __table_args__ = (
        UniqueConstraint("issuer", "subject_digest"),
        CheckConstraint("kind IN ('human', 'workload')", name="kind_allowed"),
        CheckConstraint(
            "source_state IN ('available', 'unavailable')", name="source_state_allowed"
        ),
        CheckConstraint("valid_until > last_verified_at", name="freshness_interval"),
        CheckConstraint("identity_revision >= 0", name="revision_nonnegative"),
        CheckConstraint("octet_length(subject_digest) = 32", name="subject_digest_sha256"),
    )

    principal_id: Mapped[str] = mapped_column(String(512), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    issuer: Mapped[str] = mapped_column(String(256), nullable=False)
    subject_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    identity_source: Mapped[str] = mapped_column(String(128), nullable=False)
    source_revision: Mapped[str] = mapped_column(String(256), nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    identity_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_state: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PrincipalMembership(Base):
    __tablename__ = "principal_memberships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(["principal_id"], ["ent3.principals.principal_id"]),
        CheckConstraint("membership_state IN ('active', 'revoked')", name="state_allowed"),
        CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="valid_interval"),
        CheckConstraint("revision >= 0", name="revision_nonnegative"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    principal_id: Mapped[str] = mapped_column(String(512), primary_key=True)
    membership_state: Mapped[str] = mapped_column(String(16), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False)


class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        CheckConstraint("octet_length(content_digest) = 32", name="content_digest_sha256"),
        CheckConstraint("active_to IS NULL OR active_to > active_from", name="active_interval"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    policy_version: Mapped[str] = mapped_column(String(128), primary_key=True)
    content_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    active_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    active_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", "task_id"),
        UniqueConstraint("tenant_id", "project_id", "submitter_id", "idempotency_key"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(["submitter_id"], ["ent3.principals.principal_id"]),
        CheckConstraint(
            "state IN ('submitted', 'queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="state_allowed",
        ),
        CheckConstraint("row_version >= 0", name="row_version_nonnegative"),
        CheckConstraint("octet_length(submission_digest) = 32", name="submission_digest_sha256"),
    )

    task_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    submitter_id: Mapped[str] = mapped_column(String(512), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    submission_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="submitted")
    row_version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    request_ref: Mapped[str | None] = mapped_column(String(512))
    payload_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    terminal_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Execution(Base):
    __tablename__ = "executions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", "execution_id", "task_id"),
        UniqueConstraint("tenant_id", "project_id", "task_id", "attempt_no"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "task_id"],
            ["ent3.tasks.tenant_id", "ent3.tasks.project_id", "ent3.tasks.task_id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "policy_version"],
            [
                "ent3.policy_versions.tenant_id",
                "ent3.policy_versions.project_id",
                "ent3.policy_versions.policy_version",
            ],
        ),
        CheckConstraint("attempt_no > 0", name="attempt_positive"),
        CheckConstraint("row_version >= 0", name="row_version_nonnegative"),
        CheckConstraint(
            "finished_at IS NULL OR started_at IS NOT NULL", name="finish_requires_start"
        ),
        CheckConstraint(
            "state IN ('created', 'planning', 'running', 'succeeded', 'failed', "
            "'cancelled', 'outcome_unknown')",
            name="state_allowed",
        ),
    )

    execution_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="created")
    row_version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_ref: Mapped[str | None] = mapped_column(String(512))


class ActionAttempt(Base):
    __tablename__ = "action_attempts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", "action_attempt_id"),
        UniqueConstraint("tenant_id", "project_id", "execution_id", "attempt_no"),
        UniqueConstraint("tenant_id", "project_id", "idempotency_key"),
        UniqueConstraint("tenant_id", "project_id", "task_id", "execution_id", "action_attempt_id"),
        UniqueConstraint(
            "tenant_id",
            "project_id",
            "task_id",
            "execution_id",
            "action_attempt_id",
            "principal_id",
            "action_code",
            "resource_id",
            "policy_version",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "task_id"],
            ["ent3.tasks.tenant_id", "ent3.tasks.project_id", "ent3.tasks.task_id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "execution_id", "task_id"],
            [
                "ent3.executions.tenant_id",
                "ent3.executions.project_id",
                "ent3.executions.execution_id",
                "ent3.executions.task_id",
            ],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "policy_version"],
            [
                "ent3.policy_versions.tenant_id",
                "ent3.policy_versions.project_id",
                "ent3.policy_versions.policy_version",
            ],
        ),
        ForeignKeyConstraint(["principal_id"], ["ent3.principals.principal_id"]),
        CheckConstraint("attempt_no > 0", name="attempt_positive"),
        CheckConstraint("row_version >= 0", name="row_version_nonnegative"),
        CheckConstraint("octet_length(request_digest) = 32", name="request_digest_sha256"),
        CheckConstraint(
            "finished_at IS NULL OR started_at IS NOT NULL", name="finish_requires_start"
        ),
        CheckConstraint(
            "state IN ('proposed', 'authorized', 'started', 'succeeded', 'denied', "
            "'cancelled', 'failed', 'outcome_unknown', 'reconciled')",
            name="state_allowed",
        ),
    )

    action_attempt_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    execution_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    principal_id: Mapped[str] = mapped_column(String(512), nullable=False)
    action_code: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    request_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="proposed")
    row_version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RestoreEpoch(Base):
    __tablename__ = "restore_epochs"
    __table_args__ = (
        CheckConstraint(
            "(authority_generation IS NULL AND recovery_state_digest IS NULL "
            "AND authorization_expires_at IS NULL) OR "
            "(authority_generation >= 1 AND octet_length(recovery_state_digest) = 32 "
            "AND authorization_expires_at IS NOT NULL)",
            name="recovery_evidence_consistent",
        ),
        CheckConstraint(
            "state IN ('preparing', 'invalidated', 'verified', 'blocked')", name="state_allowed"
        ),
        CheckConstraint(
            "(state = 'verified') = (verified_at IS NOT NULL)", name="verified_time_consistent"
        ),
    )

    restore_epoch: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    previous_epoch: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("ent3.restore_epochs.restore_epoch")
    )
    backup_identity_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    authorized_actor_id: Mapped[str] = mapped_column(String(512), nullable=False)
    authorization_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    authority_generation: Mapped[int | None] = mapped_column(BigInteger)
    recovery_state_digest: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    authority_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    authorization_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    audit_event_id: Mapped[UUID | None] = mapped_column(Uuid)


class RecoveryTransitionRecord(Base):
    __tablename__ = "recovery_transition_records"
    __table_args__ = (
        UniqueConstraint("generation"),
        CheckConstraint("generation > 0", name="generation_positive"),
        CheckConstraint(
            "transition IN ('prepare', 'deactivate', 'rotate_epoch', 'activate')",
            name="transition_allowed",
        ),
        CheckConstraint("active = (transition = 'activate')", name="active_matches_transition"),
        CheckConstraint("octet_length(state_digest) = 32", name="state_digest_sha256"),
        CheckConstraint("octet_length(anchor_record_digest) = 32", name="anchor_digest_sha256"),
        CheckConstraint("octet_length(signed_state) BETWEEN 1 AND 16384", name="state_bounded"),
        CheckConstraint("expires_at > issued_at", name="valid_interval"),
        CheckConstraint("invalidated_approval_count >= 0", name="invalidated_count_nonnegative"),
    )

    transition_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    signed_state: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    state_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    anchor_record_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    authority_id: Mapped[str] = mapped_column(String(128), nullable=False)
    restore_epoch: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    previous_epoch_id: Mapped[UUID | None] = mapped_column(Uuid)
    generation: Mapped[int] = mapped_column(BigInteger, nullable=False)
    transition: Mapped[str] = mapped_column(String(16), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(512), nullable=False)
    backup_id: Mapped[str] = mapped_column(String(128), nullable=False)
    authorization_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    audit_event_id: Mapped[UUID | None] = mapped_column(Uuid)
    verification_audit_event_id: Mapped[UUID | None] = mapped_column(Uuid)
    invalidated_approval_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        UniqueConstraint("approval_id"),
        UniqueConstraint("tenant_id", "project_id", "approval_pk"),
        UniqueConstraint(
            "tenant_id",
            "project_id",
            "task_id",
            "execution_id",
            "action_attempt_id",
            "requested_by",
            "action",
            "resource_id",
            "policy_version",
            "approval_pk",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "task_id"],
            ["ent3.tasks.tenant_id", "ent3.tasks.project_id", "ent3.tasks.task_id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "execution_id", "task_id"],
            [
                "ent3.executions.tenant_id",
                "ent3.executions.project_id",
                "ent3.executions.execution_id",
                "ent3.executions.task_id",
            ],
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "project_id",
                "task_id",
                "execution_id",
                "action_attempt_id",
                "requested_by",
                "action",
                "resource_id",
                "policy_version",
            ],
            [
                "ent3.action_attempts.tenant_id",
                "ent3.action_attempts.project_id",
                "ent3.action_attempts.task_id",
                "ent3.action_attempts.execution_id",
                "ent3.action_attempts.action_attempt_id",
                "ent3.action_attempts.principal_id",
                "ent3.action_attempts.action_code",
                "ent3.action_attempts.resource_id",
                "ent3.action_attempts.policy_version",
            ],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "policy_version"],
            [
                "ent3.policy_versions.tenant_id",
                "ent3.policy_versions.project_id",
                "ent3.policy_versions.policy_version",
            ],
        ),
        ForeignKeyConstraint(["issued_restore_epoch"], ["ent3.restore_epochs.restore_epoch"]),
        ForeignKeyConstraint(["requested_by"], ["ent3.principals.principal_id"]),
        ForeignKeyConstraint(["approver_id"], ["ent3.principals.principal_id"]),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "authority_id"],
            [
                "ent3.approver_authority.tenant_id",
                "ent3.approver_authority.project_id",
                "ent3.approver_authority.authority_id",
            ],
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled', 'revoked', "
            "'expired', 'consumed')",
            name="status_allowed",
        ),
        CheckConstraint("remaining_uses IN (0, 1)", name="single_use_only"),
        CheckConstraint("revision >= 0", name="revision_nonnegative"),
        CheckConstraint("octet_length(scope_digest) = 32", name="scope_digest_sha256"),
        CheckConstraint(
            "status <> 'approved' OR (approver_id IS NOT NULL AND authority_id IS NOT NULL)",
            name="approved_has_authority",
        ),
    )

    approval_pk: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    approval_id: Mapped[str] = mapped_column(String(128), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    execution_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    action_attempt_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    issued_restore_epoch: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    requested_by: Mapped[str] = mapped_column(String(512), nullable=False)
    approver_id: Mapped[str | None] = mapped_column(String(512))
    authority_id: Mapped[UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    scope_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    remaining_uses: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ApproverAuthority(Base):
    __tablename__ = "approver_authority"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", "authority_id"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(["principal_id"], ["ent3.principals.principal_id"]),
        CheckConstraint("grant_revision >= 0", name="revision_nonnegative"),
        CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="valid_interval"),
        CheckConstraint("valid_until > last_verified_at", name="freshness_interval"),
        CheckConstraint(
            "source_state IN ('available', 'unavailable')", name="source_state_allowed"
        ),
    )

    authority_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    principal_id: Mapped[str] = mapped_column(String(512), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    grant_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_revision: Mapped[str] = mapped_column(String(256), nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_state: Mapped[str] = mapped_column(String(16), nullable=False)


class ApprovalTransition(Base):
    __tablename__ = "approval_transitions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", "approval_pk", "revision"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "approval_pk"],
            [
                "ent3.approvals.tenant_id",
                "ent3.approvals.project_id",
                "ent3.approvals.approval_pk",
            ],
        ),
        ForeignKeyConstraint(["actor_id"], ["ent3.principals.principal_id"]),
        CheckConstraint("revision > 0", name="revision_positive"),
        CheckConstraint(
            "previous_status IS NULL OR previous_status IN ('pending', 'approved', "
            "'rejected', 'cancelled', 'revoked', 'expired', 'consumed')",
            name="previous_status_allowed",
        ),
        CheckConstraint(
            "new_status IN ('pending', 'approved', 'rejected', 'cancelled', 'revoked', "
            "'expired', 'consumed')",
            name="new_status_allowed",
        ),
    )

    transition_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    approval_pk: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(16))
    new_status: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(512), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(128))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ApprovalConsumption(Base):
    __tablename__ = "approval_consumptions"
    __table_args__ = (
        UniqueConstraint("approval_pk"),
        UniqueConstraint("approval_pk", "idempotency_key"),
        UniqueConstraint("action_attempt_id", "idempotency_key"),
        UniqueConstraint("decision_id"),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "project_id",
                "task_id",
                "execution_id",
                "action_attempt_id",
                "requester_id",
                "action",
                "resource_id",
                "policy_version",
                "approval_pk",
            ],
            [
                "ent3.approvals.tenant_id",
                "ent3.approvals.project_id",
                "ent3.approvals.task_id",
                "ent3.approvals.execution_id",
                "ent3.approvals.action_attempt_id",
                "ent3.approvals.requested_by",
                "ent3.approvals.action",
                "ent3.approvals.resource_id",
                "ent3.approvals.policy_version",
                "ent3.approvals.approval_pk",
            ],
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "project_id",
                "task_id",
                "execution_id",
                "action_attempt_id",
                "requester_id",
                "action",
                "resource_id",
                "policy_version",
            ],
            [
                "ent3.action_attempts.tenant_id",
                "ent3.action_attempts.project_id",
                "ent3.action_attempts.task_id",
                "ent3.action_attempts.execution_id",
                "ent3.action_attempts.action_attempt_id",
                "ent3.action_attempts.principal_id",
                "ent3.action_attempts.action_code",
                "ent3.action_attempts.resource_id",
                "ent3.action_attempts.policy_version",
            ],
        ),
        ForeignKeyConstraint(["restore_epoch"], ["ent3.restore_epochs.restore_epoch"]),
        ForeignKeyConstraint(["requester_id"], ["ent3.principals.principal_id"]),
        ForeignKeyConstraint(["approver_id"], ["ent3.principals.principal_id"]),
        CheckConstraint("octet_length(request_identity_digest) = 32", name="request_digest_sha256"),
        CheckConstraint("use_ordinal = 1", name="single_use_ordinal"),
        CheckConstraint(
            "approval_revision >= 0 AND identity_revision >= 0 AND authority_revision >= 0",
            name="revisions_nonnegative",
        ),
    )

    consumption_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    approval_pk: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    action_attempt_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    restore_epoch: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    use_ordinal: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_identity_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    execution_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    requester_id: Mapped[str] = mapped_column(String(512), nullable=False)
    approver_id: Mapped[str] = mapped_column(String(512), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    approval_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    identity_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    authority_revision: Mapped[int] = mapped_column(BigInteger, nullable=False)
    decision_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    consumed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SecurityAuditEvent(Base):
    __tablename__ = "security_audit_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(["principal_id"], ["ent3.principals.principal_id"]),
        ForeignKeyConstraint(["approval_pk"], ["ent3.approvals.approval_pk"]),
        CheckConstraint("(tenant_id IS NULL) = (project_id IS NULL)", name="scope_pair"),
        CheckConstraint(
            "outcome IN ('ALLOW', 'DENY', 'REQUIRE_HUMAN_APPROVAL')", name="outcome_allowed"
        ),
        CheckConstraint(
            "(outcome = 'ALLOW' AND denial_reason IS NULL) OR "
            "(outcome <> 'ALLOW' AND denial_reason IS NOT NULL)",
            name="outcome_reason_consistent",
        ),
        CheckConstraint(
            "action IS NULL OR action IN ('document.read', 'document.summarize', "
            "'document.extract', 'source.read', 'inference.invoke', 'tool.execute', "
            "'state.change', 'configuration.change', 'security.change', "
            "'infrastructure.change', 'financial.action', 'provider.external.call', "
            "'prohibited')",
            name="action_allowed",
        ),
        CheckConstraint("octet_length(safe_fields::text) <= 16384", name="payload_bounded"),
    )

    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    decision_id: Mapped[UUID | None] = mapped_column(Uuid, unique=True)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid)
    project_id: Mapped[UUID | None] = mapped_column(Uuid)
    principal_id: Mapped[str | None] = mapped_column(String(512))
    principal_kind: Mapped[str | None] = mapped_column(String(16))
    action: Mapped[str | None] = mapped_column(String(128))
    resource_id: Mapped[str | None] = mapped_column(String(128))
    policy_version: Mapped[str] = mapped_column(String(128), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    denial_reason: Mapped[str | None] = mapped_column(String(64))
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    approval_id: Mapped[str | None] = mapped_column(String(128))
    approval_pk: Mapped[UUID | None] = mapped_column(Uuid)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    schema_name: Mapped[str] = mapped_column(
        String(64), nullable=False, default="ent3.event-envelope"
    )
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False, default="1.0")
    safe_fields: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)


class LifecycleEvent(Base):
    __tablename__ = "lifecycle_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_id", "event_id"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(["causation_id"], ["ent3.lifecycle_events.event_id"]),
        ForeignKeyConstraint(["parent_event_id"], ["ent3.lifecycle_events.event_id"]),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "correction_of"],
            [
                "ent3.lifecycle_events.tenant_id",
                "ent3.lifecycle_events.project_id",
                "ent3.lifecycle_events.event_id",
            ],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "supersedes"],
            [
                "ent3.lifecycle_events.tenant_id",
                "ent3.lifecycle_events.project_id",
                "ent3.lifecycle_events.event_id",
            ],
        ),
        CheckConstraint("(tenant_id IS NULL) = (project_id IS NULL)", name="scope_pair"),
        CheckConstraint("octet_length(envelope::text) <= 65536", name="envelope_size"),
        CheckConstraint("recorded_at >= observed_at", name="recorded_after_observation"),
        CheckConstraint(
            "correction_of IS NULL OR (tenant_id IS NOT NULL AND correction_of <> event_id)",
            name="correction_scope_and_not_self",
        ),
        CheckConstraint(
            "supersedes IS NULL OR (tenant_id IS NOT NULL AND supersedes <> event_id)",
            name="supersedes_scope_and_not_self",
        ),
    )

    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid)
    project_id: Mapped[UUID | None] = mapped_column(Uuid)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    aggregate_version: Mapped[int | None] = mapped_column(BigInteger)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    event_class: Mapped[str] = mapped_column(String(48), nullable=False)
    schema_name: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(128), nullable=False)
    source_version: Mapped[str] = mapped_column(String(128), nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(128))
    causation_id: Mapped[UUID | None] = mapped_column(Uuid)
    parent_event_id: Mapped[UUID | None] = mapped_column(Uuid)
    correction_of: Mapped[UUID | None] = mapped_column(Uuid)
    supersedes: Mapped[UUID | None] = mapped_column(Uuid)
    correction_reason: Mapped[str | None] = mapped_column(String(128))
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    classification: Mapped[str] = mapped_column(String(16), nullable=False)
    redaction_state: Mapped[str] = mapped_column(String(24), nullable=False)
    envelope: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)


class OutboxDelivery(Base):
    __tablename__ = "outbox_deliveries"
    __table_args__ = (
        UniqueConstraint("destination", "event_id"),
        UniqueConstraint("destination", "idempotency_key"),
        ForeignKeyConstraint(
            ["tenant_id", "project_id", "event_id"],
            [
                "ent3.lifecycle_events.tenant_id",
                "ent3.lifecycle_events.project_id",
                "ent3.lifecycle_events.event_id",
            ],
        ),
        CheckConstraint("attempt_count >= 0", name="attempt_count_nonnegative"),
        CheckConstraint(
            "delivery_state IN ('pending', 'leased', 'published', 'dead_letter')",
            name="state_allowed",
        ),
        CheckConstraint(
            "(lease_owner IS NULL AND lease_token IS NULL AND lease_until IS NULL) OR "
            "(lease_owner IS NOT NULL AND lease_token IS NOT NULL AND lease_until IS NOT NULL)",
            name="lease_consistent",
        ),
    )

    outbox_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    event_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    destination: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    last_error_code: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RetentionHold(Base):
    __tablename__ = "retention_holds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(["actor_id"], ["ent3.principals.principal_id"]),
        ForeignKeyConstraint(["audit_event_id"], ["ent3.security_audit_events.event_id"]),
        CheckConstraint("(tenant_id IS NULL) = (project_id IS NULL)", name="scope_pair"),
        CheckConstraint(
            "released_at IS NULL OR released_at > created_at", name="release_after_create"
        ),
    )

    hold_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid)
    project_id: Mapped[UUID | None] = mapped_column(Uuid)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(512), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    audit_event_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)


class ApprovalReplayTombstone(Base):
    __tablename__ = "approval_replay_tombstones"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "project_id"], ["ent3.projects.tenant_id", "ent3.projects.project_id"]
        ),
        ForeignKeyConstraint(["restore_epoch"], ["ent3.restore_epochs.restore_epoch"]),
        CheckConstraint(
            "terminal_state IN ('consumed', 'revoked', 'expired', 'cancelled')",
            name="terminal_state_allowed",
        ),
        CheckConstraint(
            "consumption_digest IS NULL OR octet_length(consumption_digest) = 32",
            name="digest_sha256",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    approval_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    terminal_state: Mapped[str] = mapped_column(String(16), nullable=False)
    terminal_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumption_digest: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    restore_epoch: Mapped[UUID] = mapped_column(Uuid, nullable=False)


Index(
    "uq_restore_epochs_current",
    RestoreEpoch.current,
    unique=True,
    postgresql_where=text("current IS TRUE"),
)
Index(
    "ix_tasks_scope_created", Task.tenant_id, Task.project_id, Task.created_at.desc(), Task.task_id
)
Index(
    "ix_executions_scope_task_attempt",
    Execution.tenant_id,
    Execution.project_id,
    Execution.task_id,
    Execution.attempt_no,
)
Index(
    "ix_approvals_scope_status_expiry",
    Approval.tenant_id,
    Approval.project_id,
    Approval.status,
    Approval.expires_at,
)
Index(
    "ix_audit_scope_recorded",
    SecurityAuditEvent.tenant_id,
    SecurityAuditEvent.project_id,
    SecurityAuditEvent.recorded_at.desc(),
)
Index(
    "ix_events_scope_recorded",
    LifecycleEvent.tenant_id,
    LifecycleEvent.project_id,
    LifecycleEvent.recorded_at.desc(),
)
Index(
    "ix_outbox_pending_available",
    OutboxDelivery.available_at,
    OutboxDelivery.lease_until,
    postgresql_where=text("published_at IS NULL AND delivery_state IN ('pending', 'leased')"),
)
