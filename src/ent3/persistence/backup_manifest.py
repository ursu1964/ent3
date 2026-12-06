"""Canonical, bounded backup manifest model and verification helpers."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

HexDigest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128)]
MAX_MANIFEST_BYTES = 64 * 1024
MEASURED_RELATIONS = frozenset(
    {
        "tasks",
        "approvals",
        "approval_consumptions",
        "security_audit_events",
        "approval_replay_tombstones",
        "lifecycle_events",
        "outbox_deliveries",
    }
)


class RowMeasurement(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    row_count: Annotated[int, Field(ge=0)]
    sha256: HexDigest


class BackupManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, populate_by_name=True)

    manifest_schema: Literal["ent3.backup-manifest.v1"] = Field(alias="schema")
    backup_id: UUID
    database: Identifier
    database_host: Identifier
    database_port: Annotated[int, Field(ge=1, le=65535)]
    server_version: Identifier
    server_version_num: Annotated[int, Field(ge=10000)]
    alembic_revision: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    started_at: datetime
    completed_at: datetime
    consistency: Literal["exported_snapshot", "verified_quiescent_snapshot"]
    dump_filename: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    dump_plaintext_size: Annotated[int, Field(gt=0)]
    dump_size: Annotated[int, Field(gt=0)]
    dump_sha256: HexDigest
    recipient_fingerprint: HexDigest
    signer_key_id: HexDigest
    tool_versions: dict[Identifier, Identifier]
    measurements: dict[Identifier, RowMeasurement]
    dump_exit_status: Literal[0]
    manifest_encrypt_exit_status: Literal[0]

    @field_validator("started_at", "completed_at")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("manifest timestamps must be timezone aware")
        return value.astimezone(UTC)

    @field_validator("database_host")
    @classmethod
    def host_is_literal_address(cls, value: str) -> str:
        import ipaddress

        try:
            ipaddress.ip_address(value)
        except ValueError as exc:
            raise ValueError("database host must be an explicit IP address") from exc
        return value

    @field_validator("dump_filename")
    @classmethod
    def filename_is_bounded_basename(cls, value: str) -> str:
        if re.fullmatch(r"[0-9a-f-]{36}\.dump\.age", value) is None:
            raise ValueError("dump filename is not a canonical backup artifact name")
        return value

    @field_validator("measurements")
    @classmethod
    def expected_measurement_set(
        cls, value: dict[str, RowMeasurement]
    ) -> dict[str, RowMeasurement]:
        if set(value) != MEASURED_RELATIONS:
            raise ValueError("manifest must contain exactly the approved row measurements")
        return value

    @field_validator("completed_at")
    @classmethod
    def completion_not_before_start(cls, value: datetime, info: object) -> datetime:
        started = getattr(info, "data", {}).get("started_at")
        if isinstance(started, datetime) and value < started:
            raise ValueError("manifest completion precedes start")
        return value


def canonical_manifest_bytes(manifest: BackupManifest) -> bytes:
    """Serialize the validated manifest in its sole accepted byte representation."""
    encoded = json.dumps(
        manifest.model_dump(mode="json", by_alias=True),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(encoded) > MAX_MANIFEST_BYTES:
        raise ValueError("manifest exceeds the protocol size limit")
    return encoded


def parse_canonical_manifest(payload: bytes) -> BackupManifest:
    """Reject duplicate-key JSON, noncanonical bytes, and unsupported fields."""
    if not payload or len(payload) > MAX_MANIFEST_BYTES:
        raise ValueError("manifest size is outside the protocol bounds")

    def unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("manifest contains a duplicate field")
            result[key] = value
        return result

    try:
        json.loads(payload, object_pairs_hook=unique_pairs)
        parsed = BackupManifest.model_validate_json(payload, strict=True)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("manifest is not valid UTF-8 JSON") from exc
    if canonical_manifest_bytes(parsed) != payload:
        raise ValueError("manifest bytes are not canonical")
    return parsed


def sha256_hex(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()
