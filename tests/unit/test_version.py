from __future__ import annotations

import tomllib
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from ent3.persistence.events import security_audit_to_envelope
from ent3.security.audit import SecurityAuditEvent
from ent3.security.decisions import DecisionOutcome
from ent3.version import __version__


def test_security_audit_envelope_uses_installed_distribution_version() -> None:
    audit = SecurityAuditEvent(
        event_id=uuid4(),
        correlation_id="test:version-source",
        action=None,
        policy_version="test-policy-v1",
        outcome=DecisionOutcome.ALLOW,
        occurred_at=datetime(2026, 12, 7, tzinfo=UTC),
    )

    envelope = security_audit_to_envelope(audit)

    assert envelope.source_version == __version__


def test_package_metadata_and_lock_use_authoritative_application_version() -> None:
    repository_root = Path(__file__).parents[2]
    pyproject = tomllib.loads((repository_root / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((repository_root / "uv.lock").read_text(encoding="utf-8"))
    root_package = next(package for package in lock["package"] if package["name"] == "ent3")

    assert pyproject["project"]["version"] == root_package["version"] == __version__
