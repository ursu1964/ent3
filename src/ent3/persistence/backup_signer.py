"""Local authenticated Ed25519 signer for canonical backup manifests."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import signal
import socket
import stat
import struct
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from ent3.persistence.backup_manifest import MAX_MANIFEST_BYTES, parse_canonical_manifest

MAX_FRAME_BYTES: Final[int] = MAX_MANIFEST_BYTES + 1024
_FRAME: Final[struct.Struct] = struct.Struct("!I")
_LOGGER = logging.getLogger(__name__)


class SignerError(RuntimeError):
    """A signer request failed without exposing key or manifest material."""


def public_key_bytes(key: Ed25519PublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def key_id(key: Ed25519PublicKey) -> str:
    return hashlib.sha256(public_key_bytes(key)).hexdigest()


def load_protected_private_key(path: Path) -> Ed25519PrivateKey:
    """Load only a regular, non-symlink private key owned by this service at mode 0400."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise SignerError("signing key could not be opened safely") from exc
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode):
            raise SignerError("signing key must be a regular file")
        if metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) != 0o400:
            raise SignerError("signing key owner or mode is unsafe")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            key_data = stream.read(16 * 1024 + 1)
        if len(key_data) > 16 * 1024:
            raise SignerError("signing key file is unexpectedly large")
        loaded = serialization.load_pem_private_key(key_data, password=None)
    except (ValueError, TypeError) as exc:
        raise SignerError("signing key could not be loaded") from exc
    finally:
        os.close(fd)
    if not isinstance(loaded, Ed25519PrivateKey):
        raise SignerError("signing key must use Ed25519")
    return loaded


def load_pinned_public_key(path: Path, expected_key_id: str) -> Ed25519PublicKey:
    """Load a public key only when its raw-key fingerprint matches the configured pin."""
    if path.is_symlink() or not path.is_file():
        raise SignerError("pinned public key must be a regular non-symlink file")
    try:
        loaded = serialization.load_pem_public_key(path.read_bytes())
    except (ValueError, TypeError) as exc:
        raise SignerError("pinned public key could not be loaded") from exc
    if not isinstance(loaded, Ed25519PublicKey) or key_id(loaded) != expected_key_id:
        raise SignerError("pinned public key does not match its configured fingerprint")
    return loaded


class ManifestSignerService:
    """Sign bounded canonical manifests after checking Linux Unix-socket peer credentials.

    Socket filesystem access should be granted to a dedicated socket group. The additional
    UID check means membership in that group alone does not grant signing authority.
    """

    def __init__(
        self,
        *,
        socket_path: Path,
        signing_key: Ed25519PrivateKey,
        authorized_uid: int,
        socket_gid: int | None = None,
    ) -> None:
        if authorized_uid < 0 or (socket_gid is not None and socket_gid < 0):
            raise ValueError("peer UID and socket GID must be nonnegative")
        self.socket_path = socket_path
        self._key = signing_key
        self._authorized_uid = authorized_uid
        self._socket_gid = socket_gid
        self._listener: socket.socket | None = None
        self._socket_identity: tuple[int, int] | None = None

    @property
    def signer_key_id(self) -> str:
        return key_id(self._key.public_key())

    def start(self) -> None:
        if self._listener is not None:
            raise SignerError("signer socket is already running")
        if self.socket_path.exists() or self.socket_path.is_symlink():
            raise SignerError("refusing to replace an existing signer socket path")
        self.socket_path.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            listener.bind(str(self.socket_path))
            os.chmod(self.socket_path, 0o660)
            if self._socket_gid is not None:
                os.chown(self.socket_path, -1, self._socket_gid)
            metadata = self.socket_path.lstat()
            if not stat.S_ISSOCK(metadata.st_mode):
                raise SignerError("signer endpoint is not a Unix socket")
            self._socket_identity = (metadata.st_dev, metadata.st_ino)
            listener.listen(8)
            listener.settimeout(0.25)
            self._listener = listener
        except Exception:
            listener.close()
            self._remove_owned_socket()
            raise

    def serve_forever(self, stop_event: threading.Event) -> None:
        if self._listener is None:
            self.start()
        listener = self._listener
        if listener is None:
            raise SignerError("signer socket failed to start")
        while not stop_event.is_set():
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                if stop_event.is_set():
                    break
                raise
            with connection:
                connection.settimeout(3.0)
                self._handle_connection(connection)

    def close(self) -> None:
        listener, self._listener = self._listener, None
        if listener is not None:
            listener.close()
        self._remove_owned_socket()

    def _remove_owned_socket(self) -> None:
        identity = self._socket_identity
        self._socket_identity = None
        if identity is None:
            return
        try:
            metadata = self.socket_path.lstat()
        except FileNotFoundError:
            return
        if stat.S_ISSOCK(metadata.st_mode) and (metadata.st_dev, metadata.st_ino) == identity:
            self.socket_path.unlink()

    def _handle_connection(self, connection: socket.socket) -> None:
        try:
            if not hasattr(socket, "SO_PEERCRED"):
                self._reply(connection, ok=False, error="peer_credentials_unavailable")
                return
            raw_peer = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            _pid, peer_uid, _peer_gid = struct.unpack("3i", raw_peer)
            if peer_uid != self._authorized_uid:
                _LOGGER.warning("backup signer rejected unauthorized peer")
                self._reply(connection, ok=False, error="unauthorized_peer")
                return
            request = self._read_frame(connection)
            value = json.loads(request)
            if (
                not isinstance(value, dict)
                or set(value) != {"manifest"}
                or not isinstance(value["manifest"], str)
            ):
                self._reply(connection, ok=False, error="invalid_request")
                return
            encoded_manifest = value["manifest"]
            manifest = base64.urlsafe_b64decode(
                encoded_manifest + "=" * (-len(encoded_manifest) % 4)
            )
            parse_canonical_manifest(manifest)
            signature = self._key.sign(manifest)
            encoded = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
            self._reply(connection, ok=True, signature=encoded)
        except (ValueError, TypeError, json.JSONDecodeError):
            self._reply(connection, ok=False, error="invalid_manifest")
        except (OSError, SignerError):
            _LOGGER.warning("backup signer request failed")
            try:
                self._reply(connection, ok=False, error="request_failed")
            except OSError:
                pass

    @staticmethod
    def _read_frame(connection: socket.socket) -> bytes:
        header = _read_exact(connection, _FRAME.size)
        size = _FRAME.unpack(header)[0]
        if not 1 <= size <= MAX_FRAME_BYTES:
            raise ValueError("request frame size is invalid")
        return _read_exact(connection, size)

    @staticmethod
    def _reply(connection: socket.socket, **values: object) -> None:
        payload = json.dumps(values, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(payload) > 1024:
            raise OSError("signer response exceeds its size limit")
        connection.sendall(_FRAME.pack(len(payload)) + payload)


class ManifestSignerClient:
    """Request a detached signature from the local peer-authenticated signer socket."""

    def __init__(self, socket_path: Path, *, timeout: float = 3.0) -> None:
        self.socket_path = socket_path
        self.timeout = timeout

    def sign(self, canonical_manifest: bytes) -> bytes:
        if len(canonical_manifest) > MAX_MANIFEST_BYTES:
            raise SignerError("manifest exceeds the protocol size limit")
        parse_canonical_manifest(canonical_manifest)
        request = json.dumps(
            {"manifest": base64.urlsafe_b64encode(canonical_manifest).decode("ascii").rstrip("=")},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        if len(request) > MAX_FRAME_BYTES:
            raise SignerError("signer request exceeds the protocol size limit")
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(self.timeout)
        try:
            connection.connect(str(self.socket_path))
            connection.sendall(_FRAME.pack(len(request)) + request)
            response = json.loads(ManifestSignerService._read_frame(connection))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise SignerError("manifest signer is unavailable or returned invalid data") from exc
        finally:
            connection.close()
        if not isinstance(response, dict) or response.get("ok") is not True:
            raise SignerError("manifest signer rejected the request")
        if set(response) != {"ok", "signature"} or not isinstance(response["signature"], str):
            raise SignerError("manifest signer returned an invalid response")
        encoded = response["signature"]
        try:
            signature = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        except ValueError as exc:
            raise SignerError("manifest signer returned an invalid signature") from exc
        if len(signature) != 64:
            raise SignerError("manifest signer returned an invalid signature")
        return signature


def verify_manifest_signature(
    canonical_manifest: bytes,
    signature: bytes,
    public_key: Ed25519PublicKey,
    *,
    expected_key_id: str,
) -> None:
    """Verify canonical bytes and signature against a separately pinned public key."""
    parse_canonical_manifest(canonical_manifest)
    if key_id(public_key) != expected_key_id:
        raise SignerError("manifest public key pin mismatch")
    try:
        public_key.verify(signature, canonical_manifest)
    except InvalidSignature as exc:
        raise SignerError("manifest signature verification failed") from exc


def _read_exact(connection: socket.socket, size: int) -> bytes:
    result = bytearray()
    while len(result) < size:
        chunk = connection.recv(size - len(result))
        if not chunk:
            raise ValueError("peer closed an incomplete signer frame")
        result.extend(chunk)
    return bytes(result)


def main(argv: Sequence[str] | None = None) -> int:
    """Serve the manifest-signing socket; key generation is intentionally not provided."""
    import argparse
    import sys
    import tomllib

    parser = argparse.ArgumentParser(prog="ent3-backup-authority")
    subparsers = parser.add_subparsers(dest="operation", required=True)
    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument("--config", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        config = tomllib.loads(arguments.config.read_text(encoding="utf-8"))
        socket_path = Path(config["socket_path"])
        private_key_path = Path(config["private_key_file"])
        authorized_uid = config["authorized_uid"]
        socket_gid = config["socket_gid"]
        if type(authorized_uid) is not int or type(socket_gid) is not int:
            raise ValueError("UID and GID must be integers")
        service = ManifestSignerService(
            socket_path=socket_path,
            signing_key=load_protected_private_key(private_key_path),
            authorized_uid=authorized_uid,
            socket_gid=socket_gid,
        )
        stop_event = threading.Event()
        signal.signal(signal.SIGTERM, lambda _signum, _frame: stop_event.set())
        signal.signal(signal.SIGINT, lambda _signum, _frame: stop_event.set())
        try:
            service.serve_forever(stop_event)
        finally:
            service.close()
        return 0
    except (OSError, KeyError, TypeError, ValueError, SignerError):
        print("ent3-backup-authority: signer startup or service failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
