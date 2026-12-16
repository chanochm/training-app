"""Claude API calls for exercise alternatives and new plans.

Uses httpx directly (like the Gemini recommender in Cooking-Assistant) and asks the
model to answer through a tool whose input schema is the JSON we need.
"""

import json
import os
import re
from typing import Any, Dict, List

import httpx

API_URL = "https://api.anthropic.com/v1/messages"

SAFETY_RULES = """
Safety rules you always follow:
- The trainee may be a teenager. For anyone under 18: no 1-rep-max testing, no training to failure on
  compound lifts, prefer dumbbells, machines and cables over heavy barbell lifts, especially if they train
  alone without a spotter. Technique before load.
- If the trainee trains alone, never program heavy barbell bench press or barbell back squat without safety
  arms/spotter; pick safer equivalents.
- Never recommend supplements, diets or weight-cutting.
- If the user mentions pain, choose pain-free alternatives and say in one short sentence that persistent or
  sharp pain should be checked by a doctor or physiotherapist.
- Write all user-facing text in Hebrew. Exercise "nameEn" is the common English name (used for video search).
"""

EXERCISE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "Hebrew name"},
        "nameEn": {"type": "string", "description": "Common English name, e.g. 'cable face pull'"},
        "sets": {"type": "integer", "minimum": 1, "maximum": 6},
        "repsMin": {"type": "integer", "minimum": 1, "maximum": 120},
        "repsMax": {"type": "integer", "minimum": 1, "maximum": 120},
        "unit": {"type": "string", "enum": ["reps", "sec"]},
        "perSide": {"type": "boolean"},
        "weighted": {"type": "boolean", "description": "false for bodyweight-only exercises"},
        "restSec": {"type": "integer", "minimum": 30, "maximum": 300},
        "cues": {"type": "string", "description": "1-3 short technique cues in Hebrew"},
    },
    "required": ["name", "nameEn", "sets", "repsMin", "repsMax", "unit", "perSide", "weighted", "restSec", "cues"],
}

ALTERNATIVES_TOOL = {
    "name": "give_alternatives",
    "description": "Return 3 alternative exercises for the requested one.",
    "input_schema": {
        "type": "object",
        "properties": {
            "alternatives": {
                "type": "array",
                "minItems": 2,
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "properties": {
                        "exercise": EXERCISE_SCHEMA,
                        "why": {"type": "string", "description": "One Hebrew sentence: why this fits the request"},
                    },
                    "required": ["exercise", "why"],
                },
            },
            "note": {"type": "string", "description": "Optional short Hebrew note (e.g. about pain)"},
        },
        "required": ["alternatives"],
    },
}

PLAN_TOOL = {
    "name": "give_plan",
    "description": "Return a complete new training plan.",
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Hebrew plan name"},
            "summary": {"type": "string", "description": "2-4 Hebrew sentences: what changed and why, based on the progress"},
            "notes": {"type": "string", "description": "Short Hebrew notes: warm-up, effort, progression"},
            "days": {
                "type": "array",
                "minItems": 2,
                "maxItems": 6,
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "exercises": {"type": "array", "minItems": 3, "maxItems": 9, "items": EXERCISE_SCHEMA},
                    },
                    "required": ["name", "exercises"],
                },
            },
        },
        "required": ["name", "summary", "notes", "days"],
    },
}


class ClaudeNotConfigured(RuntimeError):
    pass


class ClaudeCoach:
    def __init__(self) -> None:
        self.api_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
        self.model = (os.getenv("CLAUDE_MODEL") or "claude-sonnet-5-5").strip()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _call(self, system: str, user_text: str, tool: Dict[str, Any], max_tokens: int) -> Dict[str, Any]:
        if not self.configured:
            raise ClaudeNotConfigured("ANTHROPIC_API_KEY is not set on the server.")
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system + SAFETY_RULES + f"\nAnswer only by calling the {tool['name']} tool.",
            "tools": [tool],
            "messages": [{"role": "user", "content": user_text}],
        }
        res = httpx.post(
            API_URL,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=body,
            timeout=120,
        )
        if res.status_code != 200:
            raise RuntimeError(f"Claude API error {res.status_code}: {res.text[:300]}")
        data = res.json()
        for block in data.get("content") or []:
            if block.get("type") == "tool_use" and block.get("name") == tool["name"]:
                return block.get("input") or {}
        # Fallback: the model answered in text; try to pull JSON out of it.
        text = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        raise RuntimeError("Claude did not return a structured answer.")

    def alternatives(
        self, profile: Dict[str, Any], exercise: Dict[str, Any], reason: str, day: Dict[str, Any]
    ) -> Dict[str, Any]:
        system = (
            "You are an experienced strength coach. Suggest exercise substitutions that train the same "
            "muscles and movement pattern, fit a normal commercial gym, and address the trainee's reason."
        )
        user = json.dumps(
            {
                "trainee": profile,
                "exerciseToReplace": {k: exercise.get(k) for k in ("name", "nameEn", "sets", "repsMin", "repsMax", "unit")},
                "reason": reason or "לא צוינה סיבה",
                "otherExercisesThisDay": [e.get("name") for e in day.get("exercises", []) if e is not exercise],
                "instruction": "Give 3 alternatives, easiest to learn first. Do not repeat exercises already in this day.",
            },
            ensure_ascii=False,
        )
        out = self._call(system, user, ALTERNATIVES_TOOL, max_tokens=4000)
        return {"alternatives": out.get("alternatives") or [], "note": out.get("note") or ""}

    def new_plan(
        self,
        profile: Dict[str, Any],
        current_plan: Dict[str, Any],
        progress: List[Dict[str, Any]],
        weeks_on_plan: float,
        request: str,
    ) -> Dict[str, Any]:
        system = (
            "You are an experienced strength coach writing the trainee's next training block. Base it on their "
            "real progress: keep what works, progress exercises that stalled with a variation, respect their "
            "schedule and session length, and cover all major muscle groups across the week."
        )
        plan_view = {
            "name": current_plan.get("name"),
            "days": [
                {
                    "name": d["name"],
                    "exercises": [
                        f"{e['name']} ({e.get('nameEn','')}) {e['sets']}x{e['repsMin']}-{e['repsMax']}"
                        + (" sec" if e.get("unit") == "sec" else "")
                        for e in d["exercises"]
                    ],
                }
                for d in current_plan.get("days", [])
            ],
        }
        user = json.dumps(
            {
                "trainee": profile,
                "currentPlan": plan_view,
                "weeksOnCurrentPlan": round(weeks_on_plan, 1),
                "recentProgress": progress,
                "traineeRequest": request or "",
            },
            ensure_ascii=False,
        )
        return self._call(system, user, PLAN_TOOL, max_tokens=12000)
