from __future__ import annotations

import base64
import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from ent3.persistence.generation_anchor import (
    AdvanceRequest,
    AnchorConflictError,
    AnchorCorruptionError,
    GenerationAnchor,
    UnixAnchorServer,
    send_anchor_request,
)

AUTHORITY = "test-anchor"
NOW = datetime(2026, 12, 5, tzinfo=UTC)


def advance_request(
    *,
    expected: int = 0,
    generation: int = 1,
    request_id: UUID | None = None,
    payload: bytes = b"state",
) -> AdvanceRequest:
    return AdvanceRequest(
        operation="advance",
        authority_id=AUTHORITY,
        expected_generation=expected,
        generation=generation,
        request_id=request_id or uuid4(),
        state_digest=hashlib.sha256(payload).hexdigest(),
        signed_state=base64.urlsafe_b64encode(payload).rstrip(b"=").decode(),
        transition="prepare",
        actor_id="test-actor",
        occurred_at=NOW,
    )


def test_concurrent_advancement_has_one_winner_and_rejects_duplicate_generation(
    tmp_path: Path,
) -> None:
    anchor = GenerationAnchor(tmp_path, AUTHORITY)
    requests = [advance_request() for _ in range(12)]

    def advance(request: AdvanceRequest) -> bool:
        try:
            GenerationAnchor(tmp_path, AUTHORITY).compare_and_advance(request)
        except AnchorConflictError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=12) as executor:
        results = list(executor.map(advance, requests))
    assert sum(results) == 1
    winner = requests[results.index(True)]
    assert anchor.compare_and_advance(winner).generation == 1
    with pytest.raises(AnchorConflictError, match="expected generation"):
        anchor.compare_and_advance(advance_request())
    with pytest.raises(AnchorConflictError, match="exactly one"):
        anchor.compare_and_advance(advance_request(expected=1, generation=1))


def test_ledger_corruption_fails_closed(tmp_path: Path) -> None:
    anchor = GenerationAnchor(tmp_path, AUTHORITY)
    anchor.compare_and_advance(advance_request())
    record_path = tmp_path / f"{1:020d}.json"
    record_path.write_bytes(record_path.read_bytes() + b" ")
    with pytest.raises(AnchorCorruptionError, match="not canonical"):
        GenerationAnchor(tmp_path, AUTHORITY)


def test_interrupted_temporary_record_is_recovered_without_changing_committed_records(
    tmp_path: Path,
) -> None:
    anchor = GenerationAnchor(tmp_path, AUTHORITY)
    committed = anchor.compare_and_advance(advance_request())
    (tmp_path / f".pending-{uuid4()}.tmp").write_bytes(b"partial write")
    restarted = GenerationAnchor(tmp_path, AUTHORITY)
    assert restarted.head().generation == 1
    assert restarted.latest_record() == committed
    assert not list(tmp_path.glob(".pending-*.tmp"))


def test_service_restart_preserves_generation_head(tmp_path: Path) -> None:
    anchor = GenerationAnchor(tmp_path, AUTHORITY)
    record = anchor.compare_and_advance(advance_request())
    restarted = GenerationAnchor(tmp_path, AUTHORITY)
    assert restarted.head().record_digest == record.record_digest
    assert restarted.head().state_digest == record.state_digest


def test_ungraceful_socket_restart_removes_only_stale_service_socket(tmp_path: Path) -> None:
    socket_path = tmp_path / "anchor.sock"
    ledger_path = tmp_path / "ledger"
    ledger_path.mkdir()
    anchor = GenerationAnchor(ledger_path, AUTHORITY)
    first = UnixAnchorServer(socket_path, anchor, allowed_uids={os.getuid()})
    first.server_close()  # Simulate the listening process stopping without an unlink.
    assert socket_path.exists()

    second = UnixAnchorServer(socket_path, anchor, allowed_uids={os.getuid()})
    assert socket_path.exists()
    second.server_close()


def test_socket_peer_credentials_and_directory_traversal(tmp_path: Path) -> None:
    socket_dir = tmp_path / "run"
    socket_dir.mkdir(mode=0o710)
    os.chmod(socket_dir, 0o710)
    socket_path = socket_dir / "anchor.sock"
    ledger_dir = tmp_path / "ledger"
    ledger_dir.mkdir()
    anchor = GenerationAnchor(ledger_dir, AUTHORITY)
    server = UnixAnchorServer(
        socket_path,
        anchor,
        allowed_uids={os.getuid()},
        socket_mode=0o660,
        socket_gid=os.getgid(),
    )
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        assert socket_dir.stat().st_mode & 0o777 == 0o710
        assert socket_path.stat().st_mode & 0o777 == 0o660
        reply = send_anchor_request(
            socket_path,
            advance_request(),
        )
        assert reply.ok
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_unauthorized_socket_peer_is_rejected(tmp_path: Path) -> None:
    socket_path = tmp_path / "anchor.sock"
    anchor_dir = tmp_path / "ledger"
    anchor_dir.mkdir()
    server = UnixAnchorServer(
        socket_path,
        GenerationAnchor(anchor_dir, AUTHORITY),
        allowed_uids={os.getuid() + 1},
    )
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        reply = send_anchor_request(
            socket_path,
            advance_request(),
        )
        assert not reply.ok
        assert reply.error == "PermissionError"
        assert GenerationAnchor(anchor_dir, AUTHORITY).head().generation == 0
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)
