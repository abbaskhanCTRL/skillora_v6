import hmac
import hashlib
import base64
import time
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Union
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from app.core.config import settings

# RFC 9106 recommended Argon2id parameters
ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

def hash_password(password: str) -> str:
    """Hashes a password using Argon2id."""
    return ph.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plain password against an Argon2id hash."""
    try:
        return ph.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, Exception):
        return False

def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Creates a signed JWT access token explicitly tagged as token_type='access'."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({
        "token_type": "access",
        "exp": int(expire.timestamp()),
        "iat": int(now.timestamp()),
    })
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt

def create_raw_refresh_token() -> str:
    """Generates an opaque cryptographically random refresh token."""
    return secrets.token_urlsafe(48)

def hash_token(token: str) -> str:
    """Computes a SHA-256 hash of a refresh or reset token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def create_refresh_token(data: Dict[str, Any]) -> str:
    """Creates a longer-lived refresh JWT explicitly tagged as token_type='refresh'."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({
        "token_type": "refresh",
        "exp": int(expire.timestamp()),
        "iat": int(now.timestamp()),
    })
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """Decodes and validates a JWT token."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return payload
    except Exception:
        return None

def compute_blind_index(value: str) -> str:
    """Computes an HMAC-SHA256 blind index for searchable encrypted fields."""
    canonical = value.strip().lower().encode("utf-8")
    key = settings.BLIND_INDEX_KEY.encode("utf-8")
    return hmac.new(key, canonical, hashlib.sha256).hexdigest()

def generate_api_key() -> Dict[str, str]:
    """Generates an sk_ prefixed API key and its secure HMAC digest (Section 1.7)."""
    prefix = secrets.token_hex(4)
    secret = secrets.token_urlsafe(32)
    full_key = f"sk_{prefix}.{secret}"
    key_digest = hmac.new(
        settings.API_KEY_SALT.encode("utf-8"),
        full_key.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    return {
        "full_key": full_key,
        "prefix": prefix,
        "key_digest": key_digest
    }

def verify_api_key(full_key: str, expected_digest: str) -> bool:
    """Constant-time verification of an API key against HMAC digest."""
    digest = hmac.new(
        settings.API_KEY_SALT.encode("utf-8"),
        full_key.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(digest, expected_digest)

