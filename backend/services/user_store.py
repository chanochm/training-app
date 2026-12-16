import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
_lock = threading.Lock()


class UserStore:
    """Users kept in data/users.json, same approach as Cooking-Assistant."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.users_path = self.data_dir / "users.json"

    def _read(self) -> List[Dict[str, Any]]:
        if not self.users_path.exists():
            return []
        return json.loads(self.users_path.read_text(encoding="utf-8"))

    def _write(self, users: List[Dict[str, Any]]) -> None:
        tmp = self.users_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.users_path)

    @staticmethod
    def normalize_email(email: str) -> str:
        return (email or "").strip().lower()

    @staticmethod
    def validate_email(email: str) -> bool:
        e = UserStore.normalize_email(email)
        return bool(e) and bool(_EMAIL_RE.match(e))

    def count(self) -> int:
        return len(self._read())

    def list_users(self) -> List[Dict[str, Any]]:
        return self._read()

    def get_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        key = self.normalize_email(email)
        return next((u for u in self._read() if u.get("email") == key), None)

    def get_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        uid = (user_id or "").strip()
        if not uid:
            return None
        return next((u for u in self._read() if u.get("userId") == uid), None)

    def create_user(self, *, email: str, name: str, password_hash: str, role: str) -> Dict[str, Any]:
        if not self.validate_email(email):
            raise ValueError("כתובת אימייל לא תקינה.")
        key = self.normalize_email(email)
        with _lock:
            users = self._read()
            if any(u.get("email") == key for u in users):
                raise ValueError("כבר קיים חשבון עם האימייל הזה.")
            user: Dict[str, Any] = {
                "userId": uuid.uuid4().hex[:16],
                "email": key,
                "name": (name or "").strip()[:60] or key.split("@")[0],
                "passwordHash": password_hash,
                "role": role,  # "coach" can see and manage all trainees
                "profile": {},
                "createdAt": datetime.now(timezone.utc).isoformat(),
            }
            users.append(user)
            self._write(users)
        return user

    def update_profile(self, user_id: str, profile: Dict[str, Any], name: Optional[str] = None) -> Dict[str, Any]:
        with _lock:
            users = self._read()
            for u in users:
                if u.get("userId") == user_id:
                    u["profile"] = profile
                    if name:
                        u["name"] = name.strip()[:60]
                    self._write(users)
                    return u
        raise ValueError("User not found")

    @staticmethod
    def to_public(user: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "userId": user.get("userId"),
            "email": user.get("email"),
            "name": user.get("name"),
            "role": user.get("role", "trainee"),
            "profile": user.get("profile") or {},
            "createdAt": user.get("createdAt"),
        }
