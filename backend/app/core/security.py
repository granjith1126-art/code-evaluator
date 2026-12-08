import hashlib
import hmac
import secrets
import time
from typing import Optional
import jwt
from app.core.config import settings

ALGORITHM = "HS256"
_PBKDF2_ITERATIONS = 120_000
_LEGACY_SALT = "code-evaluator-salt-2026"


def create_access_token(data: dict, expires_delta_seconds: int = 86400) -> str:
    to_encode = data.copy()
    expire = int(time.time()) + expires_delta_seconds
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return None


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${derived}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if hashed_password.startswith("pbkdf2_sha256$"):
        try:
            _, iter_str, salt, expected_hex = hashed_password.split("$", 3)
            derived = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                salt.encode("utf-8"),
                int(iter_str),
            ).hex()
            return hmac.compare_digest(derived, expected_hex)
        except Exception:
            return False

    # Backward compatibility for seeded legacy SHA-256 hashes
    legacy_hash = hashlib.sha256((plain_password + _LEGACY_SALT).encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy_hash, hashed_password)
