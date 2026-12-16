"""Per-trainee data: plans, workout logs and AI usage, one JSON file per trainee."""

import json
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .catalog import default_plan, new_id

_lock = threading.RLock()


class TrainingStore:
    def __init__(self, data_dir: Path) -> None:
        self.dir = data_dir / "trainees"
        self.dir.mkdir(parents=True, exist_ok=True)

    # ---------- raw file access ----------
    def _path(self, user_id: str) -> Path:
        safe = "".join(c for c in user_id if c.isalnum())
        return self.dir / f"{safe}.json"

    def load(self, user_id: str) -> Dict[str, Any]:
        p = self._path(user_id)
        if not p.exists():
            return {"plans": [], "logs": [], "aiUsage": {}}
        return json.loads(p.read_text(encoding="utf-8"))

    def save(self, user_id: str, data: Dict[str, Any]) -> None:
        p = self._path(user_id)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)

    def init_trainee(self, user_id: str) -> None:
        with _lock:
            data = self.load(user_id)
            if not data["plans"]:
                data["plans"].append(default_plan())
                self.save(user_id, data)

    # ---------- plans ----------
    def list_plans(self, user_id: str) -> List[Dict[str, Any]]:
        return self.load(user_id)["plans"]

    def active_plan(self, user_id: str) -> Optional[Dict[str, Any]]:
        return next((p for p in self.list_plans(user_id) if p.get("status") == "active"), None)

    def get_plan(self, user_id: str, plan_id: str) -> Optional[Dict[str, Any]]:
        return next((p for p in self.list_plans(user_id) if p.get("planId") == plan_id), None)

    def add_plan(self, user_id: str, plan: Dict[str, Any]) -> Dict[str, Any]:
        with _lock:
            data = self.load(user_id)
            # Only one draft at a time keeps the UI simple.
            data["plans"] = [p for p in data["plans"] if p.get("status") != "draft"]
            data["plans"].append(plan)
            self.save(user_id, data)
        return plan

    def activate_plan(self, user_id: str, plan_id: str) -> Dict[str, Any]:
        with _lock:
            data = self.load(user_id)
            target = next((p for p in data["plans"] if p["planId"] == plan_id), None)
            if not target:
                raise ValueError("Plan not found")
            for p in data["plans"]:
                if p["status"] == "active":
                    p["status"] = "archived"
                    p["archivedAt"] = datetime.now(timezone.utc).isoformat()
            target["status"] = "active"
            target["activatedAt"] = datetime.now(timezone.utc).isoformat()
            self.save(user_id, data)
            return target

    def discard_draft(self, user_id: str, plan_id: str) -> None:
        with _lock:
            data = self.load(user_id)
            data["plans"] = [
                p for p in data["plans"] if not (p["planId"] == plan_id and p["status"] == "draft")
            ]
            self.save(user_id, data)

    def replace_exercise(
        self, user_id: str, plan_id: str, day_id: str, ex_id: str, new_ex: Dict[str, Any]
    ) -> Dict[str, Any]:
        with _lock:
            data = self.load(user_id)
            for plan in data["plans"]:
                if plan["planId"] != plan_id:
                    continue
                for day in plan["days"]:
                    if day["dayId"] != day_id:
                        continue
                    for i, ex in enumerate(day["exercises"]):
                        if ex["exId"] == ex_id:
                            new_ex["exId"] = new_id()
                            new_ex["replaced"] = {"name": ex["name"], "at": date.today().isoformat()}
                            day["exercises"][i] = new_ex
                            self.save(user_id, data)
                            return new_ex
        raise ValueError("Exercise not found")

    # ---------- logs ----------
    def list_logs(self, user_id: str) -> List[Dict[str, Any]]:
        logs = self.load(user_id)["logs"]
        return sorted(logs, key=lambda l: (l.get("date", ""), l.get("createdAt", "")), reverse=True)

    def add_log(self, user_id: str, log: Dict[str, Any]) -> Dict[str, Any]:
        with _lock:
            data = self.load(user_id)
            log["logId"] = new_id()
            log["createdAt"] = datetime.now(timezone.utc).isoformat()
            data["logs"].append(log)
            self.save(user_id, data)
        return log

    def delete_log(self, user_id: str, log_id: str) -> None:
        with _lock:
            data = self.load(user_id)
            data["logs"] = [l for l in data["logs"] if l["logId"] != log_id]
            self.save(user_id, data)

    # ---------- AI usage limit ----------
    def consume_ai(self, user_id: str, daily_limit: int) -> int:
        """Counts one AI call. Returns calls left today, raises if over the limit."""
        today = date.today().isoformat()
        with _lock:
            data = self.load(user_id)
            usage = data.get("aiUsage") or {}
            if usage.get("date") != today:
                usage = {"date": today, "count": 0}
            if usage["count"] >= daily_limit:
                raise PermissionError("הגעת למגבלת הבקשות ל-AI להיום. אפשר לנסות שוב מחר.")
            usage["count"] += 1
            data["aiUsage"] = usage
            self.save(user_id, data)
            return daily_limit - usage["count"]

    def refund_ai(self, user_id: str) -> None:
        with _lock:
            data = self.load(user_id)
            usage = data.get("aiUsage") or {}
            if usage.get("count", 0) > 0:
                usage["count"] -= 1
                data["aiUsage"] = usage
                self.save(user_id, data)
