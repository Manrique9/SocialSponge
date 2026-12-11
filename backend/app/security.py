import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from .config import settings

ALGO = "HS256"


def hash_password(pw: str) -> str:
    # bcrypt only uses the first 72 bytes (newer versions raise above that).
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=settings.bcrypt_rounds)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def _make(sub: int, kind: str, ttl: timedelta, token_version: int) -> str:
    now = datetime.now(UTC)
    payload = {"sub": str(sub), "typ": kind, "tv": token_version, "iat": now, "exp": now + ttl}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGO)


def create_access_token(user_id: int, token_version: int) -> str:
    return _make(user_id, "access", timedelta(minutes=settings.access_token_minutes), token_version)


def create_refresh_token(user_id: int, token_version: int) -> str:
    return _make(user_id, "refresh", timedelta(days=settings.refresh_token_days), token_version)


def decode_token(token: str, kind: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None
    return payload if payload.get("typ") == kind else None


def new_reset_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def hash_code(code: str) -> str:
    return hashlib.sha256((code + settings.secret_key).encode()).hexdigest()
