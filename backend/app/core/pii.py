"""PII encryption-at-rest primitives (PostgreSQL pgcrypto AES-256 + AES-256-GCM file protection)."""

from __future__ import annotations

import os
from typing import Optional

import sqlalchemy as sa
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy.types import Text, TypeDecorator

from app.core.config import settings
from app.core.secrets import get_secrets_provider

_FILE_MAGIC = b"SKLPII1\x00"
_FILE_AAD = b"skillora-upload-v1"
_FILE_SALT = b"skillora-upload-salt-v1"


def get_pii_encryption_key() -> str:
    """Resolve active symmetric PII encryption key via SecretsProvider (never persisted in DB)."""
    provider_key = get_secrets_provider().get_secret("PII_ENCRYPTION_KEY")
    if provider_key:
        return provider_key
    return settings.PII_ENCRYPTION_KEY


def _derive_file_key(raw_key: Optional[str] = None) -> bytes:
    secret = (raw_key or get_pii_encryption_key()).encode("utf-8")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_FILE_SALT,
        info=_FILE_AAD,
    )
    return hkdf.derive(secret)


def encrypt_file_bytes(data: bytes, key: Optional[str] = None) -> bytes:
    """Encrypt uploaded resume bytes with authenticated AES-256-GCM."""
    if data.startswith(_FILE_MAGIC):
        return data
    aes_key = _derive_file_key(key)
    nonce = os.urandom(12)
    ciphertext = AESGCM(aes_key).encrypt(nonce, data, _FILE_AAD)
    return _FILE_MAGIC + nonce + ciphertext


def decrypt_file_bytes(blob: bytes, key: Optional[str] = None) -> bytes:
    """Decrypt encrypted upload bytes; passes through unencrypted legacy files."""
    if not blob.startswith(_FILE_MAGIC):
        return blob
    payload = blob[len(_FILE_MAGIC):]
    nonce, ciphertext = payload[:12], payload[12:]
    aes_key = _derive_file_key(key)
    return AESGCM(aes_key).decrypt(nonce, ciphertext, _FILE_AAD)


def write_encrypted_file(path: str, data: bytes) -> None:
    """Write data to disk encrypted with AES-256-GCM."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    encrypted = encrypt_file_bytes(data)
    with open(path, "wb") as f:
        f.write(encrypted)


def read_encrypted_file(path: str) -> bytes:
    """Read and decrypt an uploaded file from disk."""
    with open(path, "rb") as f:
        blob = f.read()
    return decrypt_file_bytes(blob)


def secure_delete_file(path: Optional[str]) -> bool:
    """Overwrite small file buffers safely and remove from disk."""
    if not path:
        return False
    try:
        if os.path.isfile(path):
            size = os.path.getsize(path)
            if 0 < size <= 20 * 1024 * 1024:
                with open(path, "wb") as f:
                    f.write(os.urandom(size))
                    f.flush()
            os.remove(path)
            return True
    except OSError:
        try:
            if os.path.exists(path):
                os.remove(path)
                return True
        except OSError:
            return False
    return False


def mask_email(email: Optional[str]) -> str:
    """Mask email for safe logging or non-owner displays."""
    if not email or "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "*" if local else "*"
    else:
        masked_local = local[:2] + "*" * min(4, len(local) - 2)
    return f"{masked_local}@{domain}"


class PgpEncryptedText(TypeDecorator):
    """
    Transparent PostgreSQL pgcrypto AES-256 column type.

    Writes hex-encoded OpenPGP AES-256 ciphertext compatible with `scripts/rotate_pii_key.py`.
    Decrypts transparently on SELECT when value matches hex OpenPGP payload shape.
    """

    impl = Text
    cache_ok = False

    def bind_expression(self, bindvalue):
        key_param = sa.bindparam(
            "pii_sym_key_enc",
            value=get_pii_encryption_key(),
            type_=Text,
            unique=True,
        )
        return sa.func.encode(
            sa.func.pgp_sym_encrypt(sa.cast(bindvalue, Text), key_param, "cipher-algo=aes256"),
            "hex",
        )

    def column_expression(self, col):
        key_param = sa.bindparam(
            "pii_sym_key_dec",
            value=get_pii_encryption_key(),
            type_=Text,
            unique=True,
        )
        hex_re = sa.literal("^[0-9a-fA-F]+$", type_=Text)
        hex_enc = sa.literal("hex", type_=Text)
        return sa.case(
            (
                sa.and_(
                    col.is_not(None),
                    col.op("~")(hex_re),
                    sa.func.length(col) > 64,
                ),
                sa.func.pgp_sym_decrypt(sa.func.decode(col, hex_enc), key_param),
            ),
            else_=col,
        )
