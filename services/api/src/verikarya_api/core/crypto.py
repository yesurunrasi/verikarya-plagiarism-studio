"""AES-256-GCM envelope encryption for per-tenant external API credentials & secrets."""

from __future__ import annotations

import json
import secrets
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .config import settings

NONCE_BYTES = 12  # 96-bit NIST-recommended GCM nonce
KEY_BYTES = 32  # 256-bit AES key


def _derive_tenant_key(master_secret: str, tenant_id: str) -> bytes:
    """Derive a tenant-bound 256-bit AES key via HKDF-SHA256."""
    cleaned_master = master_secret.strip()
    if len(cleaned_master) < 32:
        raise ValueError(
            "VERIKARYA_KMS_MASTER_KEY (>=32 chars) wajib dikonfigurasi untuk enkripsi kredensial."
        )
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_BYTES,
        salt=b"verikarya-v3-kms-envelope-v1",
        info=f"tenant:{tenant_id}".encode(),
    )
    return hkdf.derive(cleaned_master.encode("utf-8"))


def encrypt_provider_credentials(
    payload: dict[str, Any],
    *,
    tenant_id: str,
    master_key: str | None = None,
) -> tuple[bytes, bytes]:
    """Encrypt JSON credentials with AES-256-GCM and tenant-scoped AAD."""
    secret = master_key if master_key is not None else settings.kms_master_key
    aes_key = _derive_tenant_key(secret, tenant_id)
    nonce = secrets.token_bytes(NONCE_BYTES)
    plaintext = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    aad = f"verikarya:provider-config:{tenant_id}".encode()
    ciphertext = AESGCM(aes_key).encrypt(nonce, plaintext, aad)
    return (ciphertext, nonce)


def decrypt_provider_credentials(
    ciphertext: bytes,
    nonce: bytes,
    *,
    tenant_id: str,
    master_key: str | None = None,
) -> dict[str, Any]:
    """Decrypt and authenticate AES-256-GCM credentials, failing closed on tamper."""
    if len(nonce) != NONCE_BYTES or not ciphertext:
        raise ValueError("Format ciphertext atau nonce KMS tidak valid.")
    secret = master_key if master_key is not None else settings.kms_master_key
    aes_key = _derive_tenant_key(secret, tenant_id)
    aad = f"verikarya:provider-config:{tenant_id}".encode()
    try:
        raw = AESGCM(aes_key).decrypt(nonce, ciphertext, aad)
        data = json.loads(raw.decode("utf-8"))
    except (InvalidTag, ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Dekripsi kredensial provider gagal (kunci atau AAD tidak cocok).") from exc
    if not isinstance(data, dict):
        raise ValueError("Payload kredensial terdekripsi tidak valid.")
    return data


def mask_secret_key(raw_key: str) -> str:
    """Never echo plaintext secrets; display only last 4 chars when >= 8 chars."""
    cleaned = raw_key.strip()
    if len(cleaned) < 8:
        return "****"
    return f"****{cleaned[-4:]}"
