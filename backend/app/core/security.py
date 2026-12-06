"""Security utilities: Argon2 password hashing, JWT tokens, and Fernet encryption."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Literal
import uuid

from cryptography.fernet import Fernet, InvalidToken
import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hasher = PasswordHash.recommended()

TokenType = Literal["access", "refresh"]


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2."""
    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    return password_hasher.verify(plain_password, hashed_password)


def create_jwt_token(
    subject: str,
    token_type: TokenType,
    extra_claims: Dict[str, Any] | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT access or refresh token and return (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    jti = str(uuid.uuid4())

    if token_type == "access":
        expires_at = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        secret = settings.JWT_SECRET_KEY
    else:
        expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        secret = settings.JWT_REFRESH_SECRET_KEY

    payload: Dict[str, Any] = {
        "sub": subject,
        "jti": jti,
        "token_type": token_type,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)

    encoded = jwt.encode(payload, secret, algorithm=settings.JWT_ALGORITHM)
    return encoded, jti, expires_at


def decode_jwt_token(token: str, expected_type: TokenType) -> Dict[str, Any]:
    """Decode and validate a JWT token, enforcing expected token_type."""
    settings = get_settings()
    secret = (
        settings.JWT_SECRET_KEY
        if expected_type == "access"
        else settings.JWT_REFRESH_SECRET_KEY
    )
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except InvalidTokenError as exc:
        raise ValueError("Invalid or expired authentication token.") from exc

    if payload.get("token_type") != expected_type:
        raise ValueError("Invalid token type.")
    if not payload.get("sub") or not payload.get("jti"):
        raise ValueError("Malformed authentication token claims.")
    return payload


def _get_fernet() -> Fernet:
    """Build a Fernet instance from FIELD_ENCRYPTION_KEY."""
    settings = get_settings()
    if not settings.FIELD_ENCRYPTION_KEY:
        raise ValueError(
            "FIELD_ENCRYPTION_KEY is not configured. Generate one with Fernet.generate_key()."
        )
    return Fernet(settings.FIELD_ENCRYPTION_KEY.encode("utf-8"))


def encrypt_sensitive_value(plaintext: str) -> str:
    """Encrypt sensitive values such as RTSP URLs containing camera credentials."""
    if not plaintext:
        return ""
    token = _get_fernet().encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_sensitive_value(ciphertext: str) -> str:
    """Decrypt a previously encrypted sensitive value."""
    if not ciphertext:
        return ""
    try:
        plain = _get_fernet().decrypt(ciphertext.encode("utf-8"))
        return plain.decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt sensitive value with current key.") from exc
