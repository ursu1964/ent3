"""Recovery daemon and owner CLI integration against isolated PostgreSQL and Unix sockets."""

from __future__ import annotations

import base64
import os
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy.exc import SQLAlchemyError

from ent3.persistence.generation_anchor import GenerationAnchor, UnixAnchorServer
from ent3.persistence.owner_authorization import owner_admin_main
from ent3.persistence.recovery import RecoveryTransition
from ent3.persistence.recovery_authority import (
    AuthoritySocketRequest,
    OwnerAuthorizationEvidence,
    OwnerTransitionIntent,
    RecoveryAuthorityError,
    send_recovery_authority_request,
)
from ent3.persistence.recovery_service import (
    RecoveryAuthorityDaemon,
    RecoveryDaemonConfig,
    RecoveryDatabaseConfig,
    TransitionPeer,
    load_daemon_config,
)

_HOST = os.environ.get("ENT3_RECOVERY_TEST_DB_HOST", "127.0.0.1")
_PORT = int(os.environ.get("ENT3_RECOVERY_TEST_DB_PORT", "55432"))
_DATABASE = os.environ.get("ENT3_RECOVERY_SERVICE_TEST_DB_NAME", "")
_PASSWORD_FILE = Path(os.environ.get("ENT3_RECOVERY_TEST_DB_PASSWORD_FILE", "/nonexistent"))
_BOOTSTRAP_PASSWORD = Path(
    os.environ.get("ENT3_RECOVERY_TEST_BOOTSTRAP_DB_PASSWORD_FILE", "/nonexistent")
)

pytestmark = pytest.mark.skipif(
    not _DATABASE or _DATABASE in {"ent3_dev", "ent3_test"} or not _PASSWORD_FILE.is_file(),
    reason="isolated recovery service PostgreSQL credentials are not configured",
)


def _connect_bootstrap() -> psycopg.Connection[object]:
    return psycopg.connect(
        host=_HOST,
        port=_PORT,
        dbname=_DATABASE,
        user="ent3_bootstrap",
        password=_BOOTSTRAP_PASSWORD.read_text(encoding="utf-8").rstrip("\r\n"),
        autocommit=True,
    )


@pytest.fixture(autouse=True)
def _clear_database() -> None:
    with _connect_bootstrap() as connection:
        connection.execute(
            "TRUNCATE ent3.tenants, ent3.restore_epochs, ent3.recovery_transition_records CASCADE"
        )


def _build_service(
    tmp_path: Path,
    *,
    db_port: int = _PORT,
    anchor_path: Path | None = None,
    validation_enabled: bool = True,
):
    anchor_dir = tmp_path / "anchor-ledger"
    anchor_dir.mkdir()
    anchor_socket = anchor_path or tmp_path / "anchor.sock"
    recovery_dir = tmp_path / "recovery-state"
    recovery_dir.mkdir(mode=0o700)
    replay_dir = recovery_dir / "owner-authorizations"
    replay_dir.mkdir(mode=0o700)
    socket_dir = tmp_path / "run"
    socket_dir.mkdir(mode=0o700)
    password_file = recovery_dir / "database-password"
    password_file.write_text(_PASSWORD_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    password_file.chmod(0o400)
    recovery_key = Ed25519PrivateKey.generate()
    owner_key = Ed25519PrivateKey.generate()
    recovery_key_path = recovery_dir / "recovery-key.pem"
    owner_private_path = recovery_dir / "owner-key.pem"
    owner_public_path = recovery_dir / "owner-key.pub"
    recovery_key_path.write_bytes(
        recovery_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    owner_private_path.write_bytes(
        owner_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    owner_public_path.write_bytes(
        owner_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    recovery_key_path.chmod(0o400)
    owner_private_path.chmod(0o400)
    owner_public_path.chmod(0o444)
    actor_id = f"owner:{uuid4()}"
    config = RecoveryDaemonConfig(
        authority_id=f"test-recovery:{uuid4()}",
        recovery_key_id="recovery-key-test",
        recovery_private_key_file=recovery_key_path,
        state_file=recovery_dir / "state.json",
        owner_default_key_id="owner-key-test",
        owner_public_key_files={"owner-key-test": owner_public_path},
        owner_authorization_ledger=replay_dir,
        database=RecoveryDatabaseConfig(
            host=_HOST,
            port=db_port,
            database=_DATABASE,
            username="ent3_recovery_service",
            password_file=password_file,
            connect_timeout=1,
        ),
        anchor_socket=anchor_socket,
        authority_socket=socket_dir / "authority.sock",
        socket_gid=os.getegid(),
        validation_enabled=validation_enabled,
        validation_uids=[os.getuid() + 1] if validation_enabled else [],
        transition_peers=[TransitionPeer(uid=os.getuid(), actor_id=actor_id)],
    )
    return config, actor_id, owner_key, owner_private_path


def _start_anchor(
    config: RecoveryDaemonConfig, tmp_path: Path
) -> tuple[UnixAnchorServer, threading.Thread]:
    ledger_dir = tmp_path / "anchor-ledger"
    ledger_dir.mkdir(exist_ok=True)
    anchor = GenerationAnchor(ledger_dir, config.authority_id)
    server = UnixAnchorServer(
        config.anchor_socket,
        anchor,
        allowed_uids={os.getuid()},
        socket_gid=os.getegid(),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    deadline = time.monotonic() + 2
    while not config.anchor_socket.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    return server, thread


def _write_daemon_config(path: Path, config: RecoveryDaemonConfig) -> None:
    peer = config.transition_peers[0]
    owner_key_id, owner_public_path = next(iter(config.owner_public_key_files.items()))
    lines = [
        f'authority_id = "{config.authority_id}"',
        f'recovery_key_id = "{config.recovery_key_id}"',
        f'recovery_private_key_file = "{config.recovery_private_key_file}"',
        f'state_file = "{config.state_file}"',
        f'owner_default_key_id = "{config.owner_default_key_id}"',
        f'owner_public_key_files = {{ "{owner_key_id}" = "{owner_public_path}" }}',
        f'owner_authorization_ledger = "{config.owner_authorization_ledger}"',
        f'anchor_socket = "{config.anchor_socket}"',
        f'authority_socket = "{config.authority_socket}"',
        f"socket_gid = {config.socket_gid}",
        f"validation_enabled = {str(config.validation_enabled).lower()}",
        f"validation_uids = [{', '.join(str(uid) for uid in config.validation_uids)}]",
        "",
        "[database]",
        f'host = "{config.database.host}"',
        f"port = {config.database.port}",
        f'database = "{config.database.database}"',
        f'username = "{config.database.username}"',
        f'password_file = "{config.database.password_file}"',
        f"connect_timeout = {config.database.connect_timeout}",
        "",
        "[[transition_peers]]",
        f"uid = {peer.uid}",
        f'actor_id = "{peer.actor_id}"',
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    path.chmod(0o600)


def _stop_anchor(server: UnixAnchorServer, thread: threading.Thread, socket_path: Path) -> None:
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)
    socket_path.unlink(missing_ok=True)


def _run_daemon(daemon: RecoveryAuthorityDaemon) -> tuple[threading.Event, threading.Thread]:
    stopped = threading.Event()
    thread = threading.Thread(target=daemon.serve, args=(stopped,), daemon=True)
    thread.start()
    return stopped, thread


def _stop_daemon(
    daemon: RecoveryAuthorityDaemon, stopped: threading.Event, thread: threading.Thread
) -> None:
    stopped.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert daemon._server is None


@pytest.mark.parametrize("validation_enabled", [False, True])
def test_daemon_start_owner_cli_transition_and_safe_shutdown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    validation_enabled: bool,
) -> None:
    config, actor_id, owner_key, owner_private_path = _build_service(
        tmp_path, validation_enabled=validation_enabled
    )
    anchor_server, anchor_thread = _start_anchor(config, tmp_path)
    daemon_config_path = tmp_path / "recovery-service.toml"
    _write_daemon_config(daemon_config_path, config)
    daemon = RecoveryAuthorityDaemon.from_file(daemon_config_path)
    try:
        daemon.start()
        stopped, daemon_thread = _run_daemon(daemon)
        epoch = uuid4()
        owner_config_path = tmp_path / "owner-cli.toml"
        owner_config_path.write_text(
            f'socket_path = "{config.authority_socket}"\n'
            'key_id = "owner-key-test"\n'
            f'private_key_file = "{owner_private_path}"\n',
            encoding="utf-8",
        )
        owner_config_path.chmod(0o600)
        confirmation = f"authorize prepare generation 0 actor {actor_id} epoch {epoch}"
        monkeypatch.setattr("builtins.input", lambda _prompt: confirmation)
        result = owner_admin_main(
            [
                "--config",
                str(owner_config_path),
                "--transition",
                "prepare",
                "--epoch",
                str(epoch),
                "--backup-id",
                "synthetic-backup:daemon-test",
            ]
        )
        assert result == 0
        assert daemon._authority.anchor.head().generation == 1
        with _connect_bootstrap() as connection:
            assert connection.execute(
                "SELECT state, authority_generation, authority_active "
                "FROM ent3.restore_epochs WHERE current IS TRUE"
            ).fetchone() == ("preparing", 1, False)
        _stop_daemon(daemon, stopped, daemon_thread)
        assert not config.authority_socket.exists()
    finally:
        if daemon._server is not None:
            daemon._server.close()
            daemon._engine.dispose()
        _stop_anchor(anchor_server, anchor_thread, config.anchor_socket)


@pytest.mark.parametrize("validation_enabled", [False, True])
def test_unauthorized_peer_and_forged_owner_signature_are_rejected(
    tmp_path: Path, validation_enabled: bool
) -> None:
    config, _actor_id, _owner_key, _owner_private_path = _build_service(
        tmp_path, validation_enabled=validation_enabled
    )
    anchor_server, anchor_thread = _start_anchor(config, tmp_path)
    denied_config = config.model_copy(
        update={
            "transition_peers": [TransitionPeer(uid=os.getuid() + 10_000, actor_id="other")],
            "validation_uids": [os.getuid() + 1] if validation_enabled else [],
        }
    )
    daemon = RecoveryAuthorityDaemon(denied_config)
    try:
        daemon.start()
        stopped, daemon_thread = _run_daemon(daemon)
        denied = send_recovery_authority_request(
            denied_config.authority_socket,
            AuthoritySocketRequest(
                operation="challenge",
                intent=OwnerTransitionIntent(
                    transition=RecoveryTransition.PREPARE,
                    epoch_id=uuid4(),
                    backup_id="synthetic-backup:unauthorized",
                    lifetime_seconds=600,
                ),
            ),
        )
        assert not denied.ok
        assert denied.error == "PermissionError"
        assert daemon._authority.anchor.head().generation == 0
        _stop_daemon(daemon, stopped, daemon_thread)

        daemon = RecoveryAuthorityDaemon(config)
        daemon.start()
        stopped, daemon_thread = _run_daemon(daemon)
        intent = OwnerTransitionIntent(
            transition=RecoveryTransition.PREPARE,
            epoch_id=uuid4(),
            backup_id="synthetic-backup:forged-owner",
            lifetime_seconds=600,
        )
        challenge_reply = send_recovery_authority_request(
            config.authority_socket,
            AuthoritySocketRequest(operation="challenge", intent=intent),
        )
        challenge = challenge_reply.challenge
        assert challenge_reply.ok and challenge is not None
        forged_private = Ed25519PrivateKey.generate()
        signature = base64.urlsafe_b64encode(forged_private.sign(challenge.signed_payload()))
        evidence = OwnerAuthorizationEvidence.from_challenge(
            challenge, signature.rstrip(b"=").decode("ascii")
        )
        forged = send_recovery_authority_request(
            config.authority_socket,
            AuthoritySocketRequest(
                operation="transition", proposal=challenge.proposal, authorization=evidence
            ),
        )
        assert not forged.ok
        assert daemon._authority.anchor.head().generation == 0
        _stop_daemon(daemon, stopped, daemon_thread)
    finally:
        if daemon._server is not None:
            daemon._server.close()
            daemon._engine.dispose()
        _stop_anchor(anchor_server, anchor_thread, config.anchor_socket)


@pytest.mark.parametrize("validation_enabled", [False, True])
def test_signed_transition_expiry_and_replay_protections_in_both_validation_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, validation_enabled: bool
) -> None:
    config, _actor_id, owner_key, _owner_private_path = _build_service(
        tmp_path, validation_enabled=validation_enabled
    )
    anchor_server, anchor_thread = _start_anchor(config, tmp_path)
    daemon = RecoveryAuthorityDaemon(config)
    try:
        daemon.start()
        stopped, daemon_thread = _run_daemon(daemon)
        intent = OwnerTransitionIntent(
            transition=RecoveryTransition.PREPARE,
            epoch_id=uuid4(),
            backup_id="synthetic-backup:validation-mode-test",
            lifetime_seconds=600,
        )
        expired_challenge_reply = send_recovery_authority_request(
            config.authority_socket, AuthoritySocketRequest(operation="challenge", intent=intent)
        )
        expired_challenge = expired_challenge_reply.challenge
        assert expired_challenge_reply.ok and expired_challenge is not None
        expired = OwnerAuthorizationEvidence.from_challenge(expired_challenge, "A" * 86)
        expired = expired.model_copy(
            update={
                "authorized_at": datetime.now(UTC) - timedelta(minutes=3),
                "expires_at": datetime.now(UTC) - timedelta(minutes=2),
            }
        )
        expired_signature = base64.urlsafe_b64encode(owner_key.sign(expired.signed_payload()))
        expired = expired.model_copy(
            update={"signature": expired_signature.rstrip(b"=").decode("ascii")}
        )
        expired_reply = send_recovery_authority_request(
            config.authority_socket,
            AuthoritySocketRequest(
                operation="transition",
                proposal=expired_challenge.proposal,
                authorization=expired,
            ),
        )
        assert not expired_reply.ok
        assert daemon._authority.anchor.head().generation == 0

        challenge_reply = send_recovery_authority_request(
            config.authority_socket, AuthoritySocketRequest(operation="challenge", intent=intent)
        )
        challenge = challenge_reply.challenge
        assert challenge_reply.ok and challenge is not None
        unsigned = OwnerAuthorizationEvidence.from_challenge(challenge, "A" * 86)
        signature = base64.urlsafe_b64encode(owner_key.sign(unsigned.signed_payload()))
        evidence = unsigned.model_copy(update={"signature": signature.rstrip(b"=").decode("ascii")})
        request = AuthoritySocketRequest(
            operation="transition", proposal=challenge.proposal, authorization=evidence
        )
        anchor = daemon._authority.anchor
        original_compare_and_advance = anchor.compare_and_advance

        def fail_anchor_publication(_request: object) -> object:
            raise OSError("synthetic anchor publication failure")

        monkeypatch.setattr(anchor, "compare_and_advance", fail_anchor_publication)
        first_attempt = send_recovery_authority_request(config.authority_socket, request)
        assert not first_attempt.ok
        assert daemon._authority.anchor.head().generation == 0
        replay_marker = (
            config.owner_authorization_ledger / f"{challenge.proposal.transition_id}.used"
        )
        assert replay_marker.is_file()

        # The state is still eligible for PREPARE; denial now comes from the consumed
        # authorization ID, not from lifecycle state having advanced after a prior success.
        monkeypatch.setattr(anchor, "compare_and_advance", original_compare_and_advance)
        replay = send_recovery_authority_request(config.authority_socket, request)
        assert not replay.ok
        assert daemon._authority.anchor.head().generation == 0
        assert replay_marker.is_file()

        fresh_reply = send_recovery_authority_request(
            config.authority_socket, AuthoritySocketRequest(operation="challenge", intent=intent)
        )
        fresh_challenge = fresh_reply.challenge
        assert fresh_reply.ok and fresh_challenge is not None
        fresh_unsigned = OwnerAuthorizationEvidence.from_challenge(fresh_challenge, "A" * 86)
        fresh_signature = base64.urlsafe_b64encode(owner_key.sign(fresh_unsigned.signed_payload()))
        fresh_evidence = fresh_unsigned.model_copy(
            update={"signature": fresh_signature.rstrip(b"=").decode("ascii")}
        )
        committed = send_recovery_authority_request(
            config.authority_socket,
            AuthoritySocketRequest(
                operation="transition",
                proposal=fresh_challenge.proposal,
                authorization=fresh_evidence,
            ),
        )
        assert committed.ok
        assert daemon._authority.anchor.head().generation == 1
        _stop_daemon(daemon, stopped, daemon_thread)
    finally:
        if daemon._server is not None:
            daemon._server.close()
            daemon._engine.dispose()
        _stop_anchor(anchor_server, anchor_thread, config.anchor_socket)


def test_missing_credentials_invalid_configuration_and_database_outage_fail_startup(
    tmp_path: Path,
) -> None:
    config, _actor, _owner, _owner_private = _build_service(tmp_path)
    missing_password_config = config.model_copy(
        update={
            "database": config.database.model_copy(
                update={"password_file": tmp_path / "missing-password"}
            )
        }
    )
    with pytest.raises(RecoveryAuthorityError):
        RecoveryAuthorityDaemon(missing_password_config)

    invalid_config = tmp_path / "invalid.toml"
    invalid_config.write_text("unexpected = true\n", encoding="utf-8")
    invalid_config.chmod(0o600)
    with pytest.raises(RecoveryAuthorityError, match="configuration"):
        load_daemon_config(invalid_config)

    unavailable_db = RecoveryAuthorityDaemon(
        config.model_copy(update={"database": config.database.model_copy(update={"port": 1})})
    )
    with pytest.raises(SQLAlchemyError):
        unavailable_db.start()
    unavailable_db._engine.dispose()


def test_unavailable_anchor_fails_before_authority_socket_is_opened(tmp_path: Path) -> None:
    config, _actor, _owner, _owner_private = _build_service(
        tmp_path, anchor_path=tmp_path / "missing-anchor.sock"
    )
    daemon = RecoveryAuthorityDaemon(config)
    with pytest.raises(OSError):
        daemon.start()
    assert not config.authority_socket.exists()
    daemon._engine.dispose()


def test_restart_reconciles_exact_anchor_ahead_transition_after_database_failure(
    tmp_path: Path,
) -> None:
    config, _actor_id, owner_key, _owner_private_path = _build_service(tmp_path)
    anchor_server, anchor_thread = _start_anchor(config, tmp_path)
    bootstrap = _connect_bootstrap()
    bootstrap.execute(
        """CREATE FUNCTION ent3.test_recovery_service_audit_failure() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog AS $$
        BEGIN
          IF NEW.schema_name = 'ent3.recovery-transition' THEN
            RAISE EXCEPTION 'injected isolated audit failure';
          END IF;
          RETURN NEW;
        END $$"""
    )
    bootstrap.execute(
        "CREATE TRIGGER test_recovery_service_audit_failure "
        "BEFORE INSERT ON ent3.security_audit_events "
        "FOR EACH ROW EXECUTE FUNCTION ent3.test_recovery_service_audit_failure()"
    )
    bootstrap.close()
    daemon = RecoveryAuthorityDaemon(config)
    try:
        daemon.start()
        stopped, daemon_thread = _run_daemon(daemon)
        intent = OwnerTransitionIntent(
            transition=RecoveryTransition.PREPARE,
            epoch_id=uuid4(),
            backup_id="synthetic-backup:restart-reconcile",
            lifetime_seconds=600,
        )
        challenge_reply = send_recovery_authority_request(
            config.authority_socket,
            AuthoritySocketRequest(operation="challenge", intent=intent),
        )
        challenge = challenge_reply.challenge
        assert challenge_reply.ok and challenge is not None
        signature = base64.urlsafe_b64encode(owner_key.sign(challenge.signed_payload()))
        evidence = OwnerAuthorizationEvidence.from_challenge(
            challenge, signature.rstrip(b"=").decode("ascii")
        )
        failed = send_recovery_authority_request(
            config.authority_socket,
            AuthoritySocketRequest(
                operation="transition",
                proposal=challenge.proposal,
                authorization=evidence,
            ),
        )
        assert not failed.ok
        assert daemon._authority.anchor.head().generation == 1
        with _connect_bootstrap() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM ent3.restore_epochs WHERE current IS TRUE"
                ).fetchone()[0]
                == 0
            )
        _stop_daemon(daemon, stopped, daemon_thread)
    finally:
        if daemon._server is not None:
            daemon._server.close()
            daemon._engine.dispose()
        with _connect_bootstrap() as connection:
            connection.execute(
                "DROP TRIGGER test_recovery_service_audit_failure ON ent3.security_audit_events"
            )
            connection.execute("DROP FUNCTION ent3.test_recovery_service_audit_failure()")

    restarted = RecoveryAuthorityDaemon(config)
    try:
        restarted.start()
        with _connect_bootstrap() as connection:
            assert connection.execute(
                "SELECT state, authority_generation, authority_active "
                "FROM ent3.restore_epochs WHERE current IS TRUE"
            ).fetchone() == ("preparing", 1, False)
        assert restarted._authority.anchor.head().generation == 1
    finally:
        restarted._engine.dispose()
        _stop_anchor(anchor_server, anchor_thread, config.anchor_socket)
