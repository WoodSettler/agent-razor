"""Session token signing and expiry validation."""

import hashlib
import hmac
import time


def sign_token(user_id: str, secret: str, ttl_seconds: int = 3600) -> str:
    expires = int(time.time()) + ttl_seconds
    payload = f"{user_id}:{expires}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()[:16]
    return f"{payload}:{sig}"


def is_expired(token: str) -> bool:
    parts = token.split(":")
    if len(parts) != 3:
        return True
    return int(parts[1]) < int(time.time())
