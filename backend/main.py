import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .services import progress as prog
from .services.catalog import new_id
from .services.claude_coach import ClaudeCoach, ClaudeNotConfigured
from .services.security import (
    LoginLimiter,
    create_access_token,
    decode_access_token,
    hash_password,
    init_secret,
    verify_password,
)
from .services.training_store import TrainingStore
from .services.user_store import UserStore

load_dotenv()

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR") or APP_DIR.parent / "data")
FRONTEND_DIR = APP_DIR.parent / "frontend"
DATA_DIR.mkdir(parents=True, exist_ok=True)

REGISTRATION_CODE = (os.getenv("REGISTRATION_CODE") or "").strip()
AI_DAILY_LIMIT = int(os.getenv("AI_DAILY_LIMIT") or 10)

init_secret(DATA_DIR)
app = FastAPI(title="Training App")
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

users = UserStore(DATA_DIR)
store = TrainingStore(DATA_DIR)
coach_ai = ClaudeCoach()
limiter = LoginLimiter()
bearer = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------- auth helpers
def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> Dict[str, Any]:
    if creds is None or (creds.scheme or "").lower() != "bearer":
        raise HTTPException(401, "Not authenticated")
    payload = decode_access_token(creds.credentials)
    user = users.get_by_id(str((payload or {}).get("sub") or ""))
    if not user:
        raise HTTPException(401, "Invalid or expired token")
    return user


def is_coach(user: Dict[str, Any]) -> bool:
    return user.get("role") == "coach"


def target_user(
    user: Dict[str, Any] = Depends(current_user), userId: Optional[str] = Query(default=None)
) -> Dict[str, Any]:
    """The trainee being viewed: yourself, or (coach only) another trainee via ?userId=."""
    if not userId or userId == user["userId"]:
        return user
    if not is_coach(user):
        raise HTTPException(403, "Only a coach can view other trainees.")
    other = users.get_by_id(userId)
    if not other:
        raise HTTPException(404, "Trainee not found")
    return other


def auth_response(user: Dict[str, Any]) -> Dict[str, Any]:
    return {"access_token": create_access_token(user_id=user["userId"]), "user": users.to_public(user)}


# ---------------------------------------------------------------- models
class RegisterRequest(BaseModel):
    email: str
    name: str = ""
    password: str
    inviteCode: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


class Profile(BaseModel):
    name: str = Field("", max_length=60)
    age: Optional[int] = Field(None, ge=8, le=100)
    experience: str = Field("", max_length=200)
    goal: str = Field("", max_length=200)
    daysPerWeek: Optional[int] = Field(None, ge=1, le=7)
    sessionMinutes: Optional[int] = Field(None, ge=15, le=180)
    trainsAlone: Optional[bool] = None
    notes: str = Field("", max_length=600)


class SetIn(BaseModel):
    weight: Optional[float] = Field(None, ge=0, le=1000)
    reps: Optional[float] = Field(None, ge=0, le=1000)


class EntryIn(BaseModel):
    exId: str = ""
    name: str = Field(..., max_length=120)
    nameEn: str = Field("", max_length=120)
    unit: str = "reps"
    weighted: bool = True
    sets: List[SetIn] = Field(default_factory=list, max_length=12)


class LogIn(BaseModel):
    date: str = Field(default_factory=lambda: date.today().isoformat(), max_length=10)
    planId: str = ""
    dayId: str = ""
    dayName: str = Field("", max_length=60)
    notes: str = Field("", max_length=600)
    entries: List[EntryIn] = Field(default_factory=list, max_length=20)


class AlternativesRequest(BaseModel):
    planId: str
    dayId: str
    exId: str
    reason: str = Field("", max_length=300)


class ReplaceRequest(BaseModel):
    planId: str
    dayId: str
    exId: str
    exercise: Dict[str, Any]


class VideoRequest(BaseModel):
    planId: str
    dayId: str
    exId: str
    videoUrl: str = Field("", max_length=400)


class NewPlanRequest(BaseModel):
    request: str = Field("", max_length=600)


class NewTraineeRequest(BaseModel):
    email: str
    name: str = ""
    password: str


# ---------------------------------------------------------------- helpers
def clean_exercise(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only known fields with sane values (AI output and client input both pass through here)."""

    def to_int(v: Any, lo: int, hi: int, default: int) -> int:
        try:
            return max(lo, min(hi, int(v)))
        except (TypeError, ValueError):
            return default

    reps_min = to_int(raw.get("repsMin"), 1, 120, 8)
    reps_max = max(reps_min, to_int(raw.get("repsMax"), 1, 120, 12))
    video = str(raw.get("videoUrl") or "").strip()
    if video and not video.startswith("https://"):
        video = ""
    return {
        "exId": new_id(),
        "name": str(raw.get("name") or "תרגיל")[:120],
        "nameEn": str(raw.get("nameEn") or "")[:120],
        "sets": to_int(raw.get("sets"), 1, 6, 3),
        "repsMin": reps_min,
        "repsMax": reps_max,
        "unit": "sec" if raw.get("unit") == "sec" else "reps",
        "perSide": bool(raw.get("perSide")),
        "weighted": raw.get("weighted", True) is not False,
        "restSec": to_int(raw.get("restSec"), 30, 300, 90),
        "cues": str(raw.get("cues") or "")[:400],
        "videoUrl": video,
    }


def find_exercise(plan: Dict[str, Any], day_id: str, ex_id: str):
    day = next((d for d in plan.get("days", []) if d["dayId"] == day_id), None)
    ex = next((e for e in (day or {}).get("exercises", []) if e["exId"] == ex_id), None)
    if not day or not ex:
        raise HTTPException(404, "Exercise not found")
    return day, ex


def ai_profile(user: Dict[str, Any]) -> Dict[str, Any]:
    p = dict(user.get("profile") or {})
    p.pop("name", None)
    return p


async def run_ai(user_id: str, fn, *args):
    try:
        left = store.consume_ai(user_id, AI_DAILY_LIMIT)
    except PermissionError as exc:
        raise HTTPException(429, str(exc)) from exc
    try:
        result = await run_in_threadpool(fn, *args)
    except ClaudeNotConfigured as exc:
        store.refund_ai(user_id)
        raise HTTPException(503, "ה-AI לא מוגדר בשרת (חסר ANTHROPIC_API_KEY).") from exc
    except Exception as exc:
        store.refund_ai(user_id)
        raise HTTPException(502, f"הבקשה ל-AI נכשלה, נסה שוב. ({exc})") from exc
    return result, left


# ---------------------------------------------------------------- pages
@app.get("/")
@app.get("/login")
async def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/manifest.webmanifest")
async def manifest() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {"ok": True, "aiConfigured": coach_ai.configured}


@app.get("/api/config")
async def config() -> Dict[str, Any]:
    return {
        "aiEnabled": coach_ai.configured,
        "aiDailyLimit": AI_DAILY_LIMIT,
        "registrationOpen": users.count() == 0 or bool(REGISTRATION_CODE),
        "needsInviteCode": users.count() > 0 and bool(REGISTRATION_CODE),
        "firstUser": users.count() == 0,
    }


# ---------------------------------------------------------------- auth
@app.post("/api/auth/register")
async def register(body: RegisterRequest) -> Dict[str, Any]:
    first = users.count() == 0
    if not first:
        if not REGISTRATION_CODE:
            raise HTTPException(403, "ההרשמה סגורה. המאמן יכול להוסיף מתאמנים.")
        if body.inviteCode.strip() != REGISTRATION_CODE:
            raise HTTPException(403, "קוד הצטרפות שגוי.")
    if len(body.password.strip()) < 8:
        raise HTTPException(400, "הסיסמה צריכה להיות לפחות 8 תווים.")
    try:
        user = users.create_user(
            email=body.email,
            name=body.name,
            password_hash=hash_password(body.password.strip()),
            role="coach" if first else "trainee",
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    store.init_trainee(user["userId"])
    return auth_response(user)


@app.post("/api/auth/login")
async def login(body: LoginRequest) -> Dict[str, Any]:
    key = users.normalize_email(body.email)
    if limiter.blocked(key):
        raise HTTPException(429, "יותר מדי ניסיונות. נסה שוב בעוד 15 דקות.")
    user = users.get_by_email(key)
    if not user or not verify_password(body.password.strip(), user.get("passwordHash", "")):
        limiter.fail(key)
        raise HTTPException(401, "אימייל או סיסמה שגויים.")
    limiter.reset(key)
    return auth_response(user)


@app.get("/api/me")
async def me(user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    return users.to_public(user)


@app.put("/api/profile")
async def update_profile(body: Profile, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    profile = body.model_dump(exclude={"name"})
    updated = users.update_profile(target["userId"], profile, name=body.name or None)
    return users.to_public(updated)


# ---------------------------------------------------------------- plan
@app.get("/api/plan")
async def get_plan(target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    uid = target["userId"]
    store.init_trainee(uid)
    plans = store.list_plans(uid)
    active = next((p for p in plans if p["status"] == "active"), None)
    draft = next((p for p in plans if p["status"] == "draft"), None)
    logs = store.list_logs(uid)
    hist = prog.history(logs)
    hints: Dict[str, Any] = {}
    for day in (active or {}).get("days", []):
        for ex in day["exercises"]:
            sessions = hist.get(prog.exercise_key(ex), [])
            hints[ex["exId"]] = {
                "last": sessions[-1] if sessions else None,
                "suggestion": prog.suggestion(ex, sessions),
            }
    last_day = logs[0].get("dayId") if logs else None
    return {
        "trainee": users.to_public(target),
        "plan": active,
        "draft": draft,
        "hints": hints,
        "lastDayId": last_day,
        "archived": [
            {"planId": p["planId"], "name": p["name"], "createdAt": p.get("createdAt")}
            for p in plans
            if p["status"] == "archived"
        ],
    }


@app.post("/api/plan/replace-exercise")
async def replace_exercise(body: ReplaceRequest, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    plan = store.get_plan(target["userId"], body.planId)
    if not plan:
        raise HTTPException(404, "Plan not found")
    find_exercise(plan, body.dayId, body.exId)
    new_ex = store.replace_exercise(target["userId"], body.planId, body.dayId, body.exId, clean_exercise(body.exercise))
    return {"exercise": new_ex}


@app.post("/api/plan/exercise-video")
async def set_video(body: VideoRequest, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    url = body.videoUrl.strip()
    if url and not url.startswith("https://"):
        raise HTTPException(400, "הקישור צריך להתחיל ב-https://")
    plan = store.get_plan(target["userId"], body.planId)
    if not plan:
        raise HTTPException(404, "Plan not found")
    _, ex = find_exercise(plan, body.dayId, body.exId)
    data = store.load(target["userId"])
    for p in data["plans"]:
        for d in p["days"]:
            for e in d["exercises"]:
                if e["exId"] == ex["exId"]:
                    e["videoUrl"] = url
    store.save(target["userId"], data)
    return {"ok": True}


@app.post("/api/plans/{plan_id}/activate")
async def activate(plan_id: str, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    try:
        return {"plan": store.activate_plan(target["userId"], plan_id)}
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.delete("/api/plans/{plan_id}")
async def discard(plan_id: str, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    store.discard_draft(target["userId"], plan_id)
    return {"ok": True}


# ---------------------------------------------------------------- logs & progress
@app.get("/api/logs")
async def list_logs(target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    return {"logs": store.list_logs(target["userId"])[:200]}


@app.post("/api/logs")
async def add_log(body: LogIn, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    try:
        date.fromisoformat(body.date)
    except ValueError as exc:
        raise HTTPException(400, "תאריך לא תקין") from exc
    log = body.model_dump()
    log["entries"] = [
        {**e, "sets": [s for s in e["sets"] if s.get("reps")]} for e in log["entries"]
    ]
    log["entries"] = [e for e in log["entries"] if e["sets"]]
    if not log["entries"]:
        raise HTTPException(400, "לא נרשמו סטים.")
    return {"log": store.add_log(target["userId"], log)}


@app.delete("/api/logs/{log_id}")
async def delete_log(log_id: str, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    store.delete_log(target["userId"], log_id)
    return {"ok": True}


@app.get("/api/progress")
async def get_progress(target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    logs = store.list_logs(target["userId"])
    hist = prog.history(logs)
    exercises = []
    for key, sessions in hist.items():
        last = sessions[-1]
        exercises.append(
            {
                "key": key,
                "name": last["name"],
                "unit": last["unit"],
                "weighted": last["weighted"],
                "series": prog.series(sessions),
            }
        )
    exercises.sort(key=lambda e: e["series"][-1]["date"] or "", reverse=True)
    dates = sorted({l["date"] for l in logs})
    return {"exercises": exercises, "workoutCount": len(logs), "workoutDates": dates}


# ---------------------------------------------------------------- AI
@app.post("/api/ai/alternatives")
async def ai_alternatives(body: AlternativesRequest, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    plan = store.get_plan(target["userId"], body.planId)
    if not plan:
        raise HTTPException(404, "Plan not found")
    day, ex = find_exercise(plan, body.dayId, body.exId)
    result, left = await run_ai(target["userId"], coach_ai.alternatives, ai_profile(target), ex, body.reason, day)
    alts = [
        {"exercise": clean_exercise(a.get("exercise") or {}), "why": str(a.get("why") or "")[:300]}
        for a in result["alternatives"]
    ]
    return {"alternatives": alts, "note": result["note"][:400], "aiCallsLeft": left}


@app.post("/api/ai/new-plan")
async def ai_new_plan(body: NewPlanRequest, target: Dict[str, Any] = Depends(target_user)) -> Dict[str, Any]:
    uid = target["userId"]
    current = store.active_plan(uid)
    if not current:
        raise HTTPException(400, "אין תכנית פעילה.")
    started = current.get("activatedAt") or current.get("createdAt")
    try:
        weeks = (datetime.now(timezone.utc) - datetime.fromisoformat(started)).days / 7
    except (TypeError, ValueError):
        weeks = 0
    summary = prog.summary_for_ai(store.list_logs(uid))
    out, left = await run_ai(uid, coach_ai.new_plan, ai_profile(target), current, summary, weeks, body.request)
    days = [
        {
            "dayId": new_id(),
            "name": str(d.get("name") or f"אימון {i + 1}")[:60],
            "exercises": [clean_exercise(e) for e in (d.get("exercises") or [])][:9],
        }
        for i, d in enumerate(out.get("days") or [])
    ]
    days = [d for d in days if d["exercises"]]
    if not days:
        raise HTTPException(502, "ה-AI החזיר תכנית ריקה, נסה שוב.")
    plan = {
        "planId": new_id(),
        "name": str(out.get("name") or "תכנית חדשה")[:80],
        "summary": str(out.get("summary") or "")[:800],
        "notes": str(out.get("notes") or "")[:800],
        "status": "draft",
        "source": "claude",
        "request": body.request,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "days": days,
    }
    store.add_plan(uid, plan)
    return {"draft": plan, "aiCallsLeft": left}


# ---------------------------------------------------------------- coach
@app.get("/api/coach/trainees")
async def coach_trainees(user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    if not is_coach(user):
        raise HTTPException(403, "Coach only")
    out = []
    for u in users.list_users():
        logs = store.list_logs(u["userId"])
        out.append(
            {
                **users.to_public(u),
                "workouts": len(logs),
                "lastWorkout": logs[0]["date"] if logs else None,
            }
        )
    return {"trainees": out}


@app.post("/api/coach/trainees")
async def coach_add_trainee(body: NewTraineeRequest, user: Dict[str, Any] = Depends(current_user)) -> Dict[str, Any]:
    if not is_coach(user):
        raise HTTPException(403, "Coach only")
    if len(body.password.strip()) < 8:
        raise HTTPException(400, "הסיסמה צריכה להיות לפחות 8 תווים.")
    try:
        new_user = users.create_user(
            email=body.email, name=body.name, password_hash=hash_password(body.password.strip()), role="trainee"
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    store.init_trainee(new_user["userId"])
    return {"trainee": users.to_public(new_user)}


@app.exception_handler(HTTPException)
async def http_error(_, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
