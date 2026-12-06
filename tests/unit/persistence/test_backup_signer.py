from __future__ import annotations

import base64
import json
import os
import socket
import struct
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ent3.persistence.backup_manifest import (
    MEASURED_RELATIONS,
    BackupManifest,
    RowMeasurement,
    canonical_manifest_bytes,
)
from ent3.persistence.backup_signer import (
    MAX_FRAME_BYTES,
    ManifestSignerClient,
    ManifestSignerService,
    SignerError,
    key_id,
    load_protected_private_key,
    verify_manifest_signature,
)


def _manifest(private_key: Ed25519PrivateKey) -> BackupManifest:
    now = datetime.now(UTC)
    empty_hash = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    return BackupManifest(
        manifest_schema="ent3.backup-manifest.v1",
        backup_id=uuid4(),
        database="ent3_synthetic",
        database_host="127.0.0.1",
        database_port=55432,
        server_version="18.7",
        server_version_num=180007,
        alembic_revision="8d3f0b2a1c74",
        started_at=now,
        completed_at=now,
        consistency="verified_quiescent_snapshot",
        dump_filename=f"{uuid4()}.dump.age",
        dump_plaintext_size=10,
        dump_size=10,
        dump_sha256=empty_hash,
        recipient_fingerprint=empty_hash,
        signer_key_id=key_id(private_key.public_key()),
        tool_versions={"pg_dump": "pg_dump 18.7", "age": "age 1.2"},
        measurements={
            table: RowMeasurement(row_count=0, sha256=empty_hash) for table in MEASURED_RELATIONS
        },
        dump_exit_status=0,
        manifest_encrypt_exit_status=0,
    )


@pytest.fixture
def signer_server(tmp_path: Path) -> Iterator[tuple[Path, Ed25519PrivateKey]]:
    key = Ed25519PrivateKey.generate()
    endpoint = tmp_path / "signer" / "manifest.sock"
    endpoint.parent.mkdir(mode=0o700)
    service = ManifestSignerService(
        socket_path=endpoint,
        signing_key=key,
        authorized_uid=os.geteuid(),
    )
    service.start()
    stop = threading.Event()
    worker = threading.Thread(target=service.serve_forever, args=(stop,), daemon=True)
    worker.start()
    try:
        yield endpoint, key
    finally:
        stop.set()
        service.close()
        worker.join(timeout=2)


def test_authenticated_socket_signs_only_canonical_bounded_manifest(
    signer_server: tuple[Path, Ed25519PrivateKey],
) -> None:
    endpoint, private_key = signer_server
    manifest = canonical_manifest_bytes(_manifest(private_key))
    signature = ManifestSignerClient(endpoint).sign(manifest)
    verify_manifest_signature(
        manifest,
        signature,
        private_key.public_key(),
        expected_key_id=key_id(private_key.public_key()),
    )


def test_unauthorized_peer_uid_is_rejected(tmp_path: Path) -> None:
    endpoint = tmp_path / "unauthorized.sock"
    key = Ed25519PrivateKey.generate()
    service = ManifestSignerService(
        socket_path=endpoint,
        signing_key=key,
        authorized_uid=os.geteuid() + 1,
    )
    service.start()
    stop = threading.Event()
    worker = threading.Thread(target=service.serve_forever, args=(stop,), daemon=True)
    worker.start()
    try:
        manifest = canonical_manifest_bytes(_manifest(key))
        with pytest.raises(SignerError, match="rejected"):
            ManifestSignerClient(endpoint).sign(manifest)
    finally:
        stop.set()
        service.close()
        worker.join(timeout=2)


def test_noncanonical_manifest_is_rejected_by_socket_service(
    signer_server: tuple[Path, Ed25519PrivateKey],
) -> None:
    endpoint, private_key = signer_server
    canonical = canonical_manifest_bytes(_manifest(private_key))
    request = json.dumps(
        {"manifest": base64.urlsafe_b64encode(canonical + b" ").decode("ascii").rstrip("=")},
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(str(endpoint))
        connection.sendall(struct.pack("!I", len(request)) + request)
        length = struct.unpack("!I", _read_exact(connection, 4))[0]
        reply = json.loads(_read_exact(connection, length))
    assert reply == {"error": "invalid_manifest", "ok": False}


def test_oversized_signer_frame_is_not_accepted(
    signer_server: tuple[Path, Ed25519PrivateKey],
) -> None:
    endpoint, _private_key = signer_server
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(str(endpoint))
        connection.sendall(struct.pack("!I", MAX_FRAME_BYTES + 1))
        length = struct.unpack("!I", _read_exact(connection, 4))[0]
        reply = json.loads(_read_exact(connection, length))
    assert reply["ok"] is False


def test_private_key_file_requires_owner_only_read_access(tmp_path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    path = tmp_path / "manifest-private.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    path.chmod(0o600)
    with pytest.raises(SignerError, match="mode"):
        load_protected_private_key(path)
    path.chmod(0o400)
    loaded = load_protected_private_key(path)
    assert loaded.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ) == key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _read_exact(connection: socket.socket, length: int) -> bytes:
    payload = bytearray()
    while len(payload) < length:
        chunk = connection.recv(length - len(payload))
        if not chunk:
            raise AssertionError("signer closed a frame early")
        payload.extend(chunk)
    return bytes(payload)
