import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
import jwt
from config import JWT_ALGORITHM, JWT_EXPIRY_MINUTES, JWT_SECRET


class AuthError(Exception):
    """Raised when authentication or JWT verification fails."""


def hash_password(plain_password: str) -> str:
    if not plain_password or len(plain_password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256${salt.hex()}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    try:
        algorithm, salt_hex, hash_hex = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected_dk = bytes.fromhex(hash_hex)
        actual_dk = hashlib.pbkdf2_hmac(
            "sha256", plain_password.encode("utf-8"), salt, 120_000
        )
        return hmac.compare_digest(actual_dk, expected_dk)
    except Exception:
        return False


def create_access_token(
    user_id: int,
    username: str,
    secret: str = JWT_SECRET,
    expires_minutes: int = JWT_EXPIRY_MINUTES,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "user_id": user_id,
        "username": username,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, secret: str = JWT_SECRET) -> dict:
    if not token or not isinstance(token, str):
        raise AuthError("Missing authentication token.")
    try:
        payload = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
        if "user_id" not in payload or "username" not in payload:
            raise AuthError("Malformed token claims.")
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Session expired. Please log in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("Invalid authentication token.") from exc
