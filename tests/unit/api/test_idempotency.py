from __future__ import annotations

import base64
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from ent3.api.idempotency import (
    EpochMismatchError,
    HMACKeyMaterial,
    IdempotencyKeyError,
    IdempotencyNamespace,
    ParsedIdempotencyKey,
    encode_lookup_message,
    lookup_aliases,
    namespace_for_principal,
    parse_idempotency_key,
)
from ent3.security.principals import AuthenticatedPrincipal, PrincipalKind


def _principal(
    issuer: str = "issuer.example", subject: str = "subject/1"
) -> AuthenticatedPrincipal:
    now = datetime.now(UTC)
    return AuthenticatedPrincipal(
        issuer=issuer,
        subject=subject,
        kind=PrincipalKind.HUMAN,
        tenant_id="tenant/1",
        project_ids=frozenset({"project/1"}),
        issued_at=now,
        expires_at=now + timedelta(minutes=5),
        validation_id=uuid4(),
    )


def _key(epoch: int = 7, random_bytes: bytes = b"r" * 32) -> str:
    token = base64.urlsafe_b64encode(random_bytes).decode("ascii").rstrip("=")
    return f"e{epoch}.{token}"


def test_key_grammar_requires_canonical_base64url_for_exactly_32_bytes() -> None:
    parsed = parse_idempotency_key(_key())
    assert parsed.epoch == 7
    assert parsed.random_key == b"r" * 32
    for bad in (
        "e07." + _key().split(".", 1)[1],
        "e7." + _key().split(".", 1)[1] + "=",
        "e7." + ("A" * 42) + "B",
        "e7." + base64.urlsafe_b64encode(b"short").decode().rstrip("="),
    ):
        with pytest.raises(IdempotencyKeyError):
            parse_idempotency_key(bad)


def test_epoch_uses_signed_64_bit_bounds_and_parsed_keys_are_validated() -> None:
    assert parse_idempotency_key(_key(epoch=(1 << 63) - 1)).epoch == (1 << 63) - 1
    with pytest.raises(IdempotencyKeyError):
        parse_idempotency_key(_key(epoch=1 << 63))
    with pytest.raises(IdempotencyKeyError):
        parse_idempotency_key("e-1." + _key().split(".", 1)[1])
    with pytest.raises(IdempotencyKeyError):
        parse_idempotency_key(_key(random_bytes=b"short"))
    with pytest.raises(IdempotencyKeyError):
        ParsedIdempotencyKey(epoch=-1, random_key=b"r" * 32)
    with pytest.raises(IdempotencyKeyError):
        ParsedIdempotencyKey(epoch=True, random_key=b"r" * 32)  # type: ignore[arg-type]
    with pytest.raises(IdempotencyKeyError):
        ParsedIdempotencyKey(epoch=0, random_key=b"short")
    valid = ParsedIdempotencyKey(epoch=0, random_key=b"r" * 32)
    object.__setattr__(valid, "epoch", True)
    with pytest.raises(IdempotencyKeyError):
        encode_lookup_message(
            valid,
            IdempotencyNamespace(
                tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
                project_id=UUID("00000000-0000-0000-0000-000000000002"),
                operation_id="task.submit",
                api_version=1,
                principal_issuer="issuer.example",
                principal_subject="user:42",
            ),
        )
    malformed = ParsedIdempotencyKey(epoch=0, random_key=b"r" * 32)
    object.__setattr__(malformed, "random_key", bytearray(b"r" * 32))
    with pytest.raises(IdempotencyKeyError):
        encode_lookup_message(
            malformed,
            IdempotencyNamespace(
                tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
                project_id=UUID("00000000-0000-0000-0000-000000000002"),
                operation_id="task.submit",
                api_version=1,
                principal_issuer="issuer.example",
                principal_subject="user:42",
            ),
        )


def test_hmac_matches_independent_known_answer_vector() -> None:
    namespace = IdempotencyNamespace(
        tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
        project_id=UUID("00000000-0000-0000-0000-000000000002"),
        operation_id="task.submit",
        api_version=1,
        principal_issuer="https://issuer.example",
        principal_subject="user:42",
    )
    parsed = parse_idempotency_key(_key(epoch=7, random_bytes=bytes(range(32))))
    expected_message = (
        "454e5433004944454d004b45592d4c4f4f4b5550000001010000001000000000000000000000000000000001"
        "020000001000000000000000000000000000000002030000001668747470733a2f2f6973737565722e657861"
        "6d706c650400000007757365723a3432050000000b7461736b2e7375626d6974060000000200010700000008"
        "00000000000000070800000020000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f"
    )
    assert encode_lookup_message(parsed, namespace).hex() == expected_message
    aliases = lookup_aliases(
        _key(epoch=7, random_bytes=bytes(range(32))),
        namespace=namespace,
        active_epoch=7,
        key_materials=[HMACKeyMaterial("known-v1", b"known test key")],
    )
    assert aliases[0].digest.hex() == (
        "3bab1d2dc3d9060980ef80056527ec64f6f4f2d17f227d9c3a1c60ea30ffb134"
    )


def test_epoch_mismatch_fails_before_alias_creation() -> None:
    principal = _principal()
    namespace = namespace_for_principal(tenant_id=uuid4(), project_id=uuid4(), principal=principal)
    with pytest.raises(EpochMismatchError):
        lookup_aliases(
            _key(epoch=6),
            namespace=namespace,
            active_epoch=7,
            key_materials=[HMACKeyMaterial("k1", b"test-only-secret")],
        )
    with pytest.raises(IdempotencyKeyError):
        lookup_aliases(
            _key(epoch=1),
            namespace=namespace,
            active_epoch=True,  # type: ignore[arg-type]
            key_materials=[HMACKeyMaterial("k1", b"test-only-secret")],
        )


def test_hmac_namespace_binds_scope_issuer_subject_operation_api_and_epoch() -> None:
    principal = _principal()
    namespace = namespace_for_principal(tenant_id=uuid4(), project_id=uuid4(), principal=principal)
    key = _key()
    material = [HMACKeyMaterial("v1", b"test-only-secret")]
    baseline = lookup_aliases(key, namespace=namespace, active_epoch=7, key_materials=material)[
        0
    ].digest
    variants = [
        replace(namespace, tenant_id=uuid4()),
        replace(namespace, project_id=uuid4()),
        replace(namespace, principal_issuer="another-issuer.example"),
        replace(namespace, principal_subject="subject/2"),
        replace(namespace, operation_id="task.other"),
        replace(namespace, api_version=2),
    ]
    for variant in variants:
        digest = lookup_aliases(key, namespace=variant, active_epoch=7, key_materials=material)[
            0
        ].digest
        assert digest != baseline
    assert (
        lookup_aliases(_key(epoch=8), namespace=namespace, active_epoch=8, key_materials=material)[
            0
        ].digest
        != baseline
    )


def test_aliases_are_returned_for_each_key_version_and_redact_secrets() -> None:
    key = _key()
    principal = _principal()
    namespace = namespace_for_principal(tenant_id=uuid4(), project_id=uuid4(), principal=principal)
    aliases = lookup_aliases(
        key,
        namespace=namespace,
        active_epoch=7,
        key_materials=[
            HMACKeyMaterial("old", b"old-test-key"),
            HMACKeyMaterial("new", b"new-test-key"),
        ],
    )
    assert [alias.key_version for alias in aliases] == ["old", "new"]
    assert aliases[0].digest != aliases[1].digest
    assert "test" not in repr(HMACKeyMaterial("v", b"test-secret"))
    assert "random_key=<redacted>" in repr(parse_idempotency_key(key))


def test_duplicate_versions_and_empty_keysets_fail_closed() -> None:
    principal = _principal()
    namespace = namespace_for_principal(tenant_id=uuid4(), project_id=uuid4(), principal=principal)
    with pytest.raises(IdempotencyKeyError):
        lookup_aliases(_key(), namespace=namespace, active_epoch=7, key_materials=[])
    with pytest.raises(IdempotencyKeyError):
        lookup_aliases(
            _key(),
            namespace=namespace,
            active_epoch=7,
            key_materials=[HMACKeyMaterial("same", b"one"), HMACKeyMaterial("same", b"two")],
        )


def test_hmac_key_material_requires_immutable_bytes_and_valid_version() -> None:
    with pytest.raises(ValueError):
        HMACKeyMaterial("v1", "not bytes")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        HMACKeyMaterial("", b"secret")
    with pytest.raises(ValueError):
        HMACKeyMaterial(1, b"secret")  # type: ignore[arg-type]
