from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from ent3.persistence.recovery_service import RecoveryDaemonConfig


def config_values(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "authority_id": "dev-recovery",
        "recovery_key_id": "recovery-ed25519-dev-01",
        "recovery_private_key_file": Path("/etc/ent3/recovery/recovery-ed25519-private.pem"),
        "state_file": Path("/var/lib/ent3/recovery/state.json"),
        "owner_default_key_id": "owner-ed25519-dev-01",
        "owner_public_key_files": {
            "owner-ed25519-dev-01": Path("/etc/ent3/recovery/owner-ed25519-public.pem")
        },
        "owner_authorization_ledger": Path("/var/lib/ent3/recovery/owner-authorizations"),
        "database": {
            "host": "127.0.0.1",
            "port": 55432,
            "database": "ent3_dev",
            "password_file": Path("/etc/ent3/recovery/db-password"),
        },
        "anchor_socket": Path("/run/ent3-anchor/anchor.sock"),
        "authority_socket": Path("/run/ent3-recovery/authority.sock"),
        "socket_gid": 977,
        "validation_enabled": False,
        "validation_uids": [],
        "transition_peers": [{"uid": 1000, "actor_id": "owner-uid-1000"}],
    }
    values.update(overrides)
    return values


def test_explicit_disabled_validation_configuration_is_valid() -> None:
    config = RecoveryDaemonConfig.model_validate(config_values())
    assert config.validation_enabled is False
    assert config.validation_uids == []
    assert config.transition_peers[0].uid == 1000


def test_explicit_enabled_validation_requires_nonempty_distinct_peer_list() -> None:
    config = RecoveryDaemonConfig.model_validate(
        config_values(validation_enabled=True, validation_uids=[2001])
    )
    assert config.validation_enabled is True
    assert config.validation_uids == [2001]


@pytest.mark.parametrize(
    "overrides",
    [
        {"validation_enabled": True, "validation_uids": []},
        {"validation_enabled": False, "validation_uids": [2001]},
        {"validation_enabled": True, "validation_uids": [-1]},
        {"validation_enabled": True, "validation_uids": [2001, 2001]},
        {"validation_enabled": True, "validation_uids": [1000]},
        {
            "validation_enabled": True,
            "validation_uids": [2001],
            "transition_peers": [
                {"uid": 1000, "actor_id": "owner-uid-1000"},
                {"uid": 2001, "actor_id": "unexpected-overlap"},
            ],
        },
        {"validation_enabled": 0, "validation_uids": []},
    ],
)
def test_inconsistent_validation_configuration_is_rejected(
    overrides: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        RecoveryDaemonConfig.model_validate(config_values(**overrides))


def test_validation_enabled_is_required() -> None:
    values = config_values()
    del values["validation_enabled"]
    with pytest.raises(ValidationError, match="validation_enabled"):
        RecoveryDaemonConfig.model_validate(values)


def test_validation_uids_is_required() -> None:
    values = config_values()
    del values["validation_uids"]
    with pytest.raises(ValidationError, match="validation_uids"):
        RecoveryDaemonConfig.model_validate(values)
