import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
_SECRET: Optional[str] = None


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, password_hash: str) -> bool:
    if not plain or not password_hash:
        return False
    return pwd_context.verify(plain, password_hash)


def init_secret(data_dir: Path) -> None:
    """Use JWT_SECRET_KEY if set; otherwise create a random one once and keep it in data/.

    Unlike a hard-coded fallback, this never leaves the app signing tokens with a known key.
    """
    global _SECRET
    key = (os.getenv("JWT_SECRET_KEY") or "").strip()
    if not key:
        path = data_dir / ".jwt_secret"
        if path.exists():
            key = path.read_text().strip()
        else:
            key = secrets.token_urlsafe(48)
            path.write_text(key)
            try:
                path.chmod(0o600)
            except OSError:
                pass
    _SECRET = key


def create_access_token(*, user_id: str, expires_days: int = 60) -> str:
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": user_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=expires_days)).timestamp()),
    }
    return jwt.encode(payload, _SECRET, algorithm="HS256")


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, _SECRET, algorithms=["HS256"])
    except JWTError:
        return None


class LoginLimiter:
    """Blocks an email for 15 minutes after 8 failed logins."""

    def __init__(self, max_failures: int = 8, window_sec: int = 900) -> None:
        self.max = max_failures
        self.window = window_sec
        self._fails: Dict[str, list] = {}
        self._lock = threading.Lock()

    def blocked(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            fails = [t for t in self._fails.get(key, []) if now - t < self.window]
            self._fails[key] = fails
            return len(fails) >= self.max

    def fail(self, key: str) -> None:
        with self._lock:
            self._fails.setdefault(key, []).append(time.time())

    def reset(self, key: str) -> None:
        with self._lock:
            self._fails.pop(key, None)
