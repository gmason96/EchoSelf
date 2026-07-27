"""Authentication, sessions, hashing, signed URLs, and rate limiting.

No custom cryptography: scrypt (stdlib KDF) for passwords/codes, HMAC-SHA256
for session tokens and signed media URLs. Session cookies are HttpOnly +
SameSite=Lax; state-changing endpoints only accept JSON bodies, which
combined with SameSite blocks classic HTML-form CSRF.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time

from .config import get_settings

SESSION_COOKIE = "echoself_session"
SESSION_TTL_SECONDS = 14 * 24 * 3600

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


# ------------------------------------------------------------ password/code hashing


def hash_secret(secret: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        secret.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, maxmem=64 * 1024 * 1024
    )
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_secret(secret: str, stored: str) -> bool:
    try:
        scheme, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            secret.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, maxmem=64 * 1024 * 1024
        )
        return hmac.compare_digest(expected, actual)
    except Exception:
        return False


# ------------------------------------------------------------ signed tokens


def _sign(payload: bytes) -> str:
    key = get_settings().resolved_secret_key().encode()
    return base64.urlsafe_b64encode(hmac.new(key, payload, hashlib.sha256).digest()).decode().rstrip("=")


def issue_session_token(user_id: str) -> str:
    body = json.dumps({"uid": user_id, "iat": int(time.time()), "nonce": secrets.token_hex(8)})
    payload = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    return f"{payload}.{_sign(payload.encode())}"


def verify_session_token(token: str) -> str | None:
    """Returns user_id or None."""
    try:
        payload, signature = token.split(".", 1)
        if not hmac.compare_digest(signature, _sign(payload.encode())):
            return None
        body = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if int(time.time()) - int(body["iat"]) > SESSION_TTL_SECONDS:
            return None
        return str(body["uid"])
    except Exception:
        return None


def sign_media_url(path: str, ttl_seconds: int = 300) -> str:
    """Short-lived signed URL path for private media (voice samples)."""
    expires = int(time.time()) + ttl_seconds
    sig = _sign(f"{path}:{expires}".encode())
    return f"/v1/media/{path}?expires={expires}&sig={sig}"


def verify_media_sig(path: str, expires: str, sig: str) -> bool:
    try:
        if int(expires) < time.time():
            return False
        return hmac.compare_digest(sig, _sign(f"{path}:{expires}".encode()))
    except Exception:
        return False


# ------------------------------------------------------------ rate limiting


class RateLimiter:
    """Fixed-window in-memory limiter. Per-process only — production should
    put a shared limiter (e.g. Redis) in front; documented in SECURITY.md."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, tuple[int, float]] = {}

    def allow(self, key: str, limit: int, window_seconds: float = 60.0) -> bool:
        now = time.time()
        with self._lock:
            count, start = self._hits.get(key, (0, now))
            if now - start > window_seconds:
                count, start = 0, now
            count += 1
            self._hits[key] = (count, start)
            return count <= limit

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()
