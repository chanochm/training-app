"""Progress history per exercise and double-progression suggestions."""

from typing import Any, Dict, List, Optional


def exercise_key(ex: Dict[str, Any]) -> str:
    """Exercises are matched across plans by English name, falling back to the Hebrew one."""
    return (ex.get("nameEn") or ex.get("name") or "").strip().lower()


def is_assisted(ex: Dict[str, Any]) -> bool:
    return "assisted" in exercise_key(ex)


def _valid_sets(entry: Dict[str, Any]) -> List[Dict[str, float]]:
    out = []
    for s in entry.get("sets") or []:
        try:
            reps = float(s.get("reps") or 0)
            weight = float(s.get("weight") or 0)
        except (TypeError, ValueError):
            continue
        if reps > 0:
            out.append({"reps": reps, "weight": weight})
    return out


def history(logs: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """key -> list of sessions (oldest first) with date and sets."""
    by_key: Dict[str, List[Dict[str, Any]]] = {}
    for log in sorted(logs, key=lambda l: (l.get("date", ""), l.get("createdAt", ""))):
        for entry in log.get("entries") or []:
            sets = _valid_sets(entry)
            if not sets:
                continue
            by_key.setdefault(exercise_key(entry), []).append(
                {
                    "date": log.get("date"),
                    "name": entry.get("name"),
                    "unit": entry.get("unit", "reps"),
                    "weighted": entry.get("weighted", True),
                    "sets": sets,
                }
            )
    return by_key


def _weight_step(weight: float) -> float:
    if weight < 40:
        return 2.0
    return 5.0


def suggestion(ex: Dict[str, Any], sessions: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """What to aim for next time, based on the last session of this exercise."""
    if not sessions:
        return None
    last = sessions[-1]
    sets = last["sets"]
    reps_max = float(ex.get("repsMax") or 0)
    reps_min = float(ex.get("repsMin") or 0)
    target_sets = int(ex.get("sets") or len(sets))
    top_weight = max(s["weight"] for s in sets)
    hit_top = len(sets) >= target_sets and all(s["reps"] >= reps_max for s in sets[:target_sets])
    unit_word = "שניות" if ex.get("unit") == "sec" else "חזרות"

    if not hit_top:
        return {
            "action": "repeat",
            "weight": top_weight if ex.get("weighted", True) else None,
            "text": f"להישאר עם אותו משקל ולנסות להגיע ל-{int(reps_max)} {unit_word} בכל הסטים.",
        }
    if not ex.get("weighted", True):
        step = 5 if ex.get("unit") == "sec" else 2
        return {
            "action": "progress",
            "weight": None,
            "text": f"הגעת לקצה הטווח. להוסיף {step} {unit_word}, או לבחור גרסה קשה יותר.",
        }
    step = _weight_step(top_weight)
    if is_assisted(ex):
        new_w = max(top_weight - step, 0)
        return {
            "action": "progress",
            "weight": new_w,
            "text": f"הגעת לקצה הטווח. להוריד משקל עזר ל-{new_w:g} ק\"ג ולהתחיל מ-{int(reps_min)} חזרות.",
        }
    new_w = top_weight + step
    return {
        "action": "progress",
        "weight": new_w,
        "text": f"הגעת לקצה הטווח! לעלות למשקל הבא (בערך {new_w:g} ק\"ג) ולהתחיל מ-{int(reps_min)} חזרות.",
    }


def series(sessions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One point per session: top weight, best reps and total volume."""
    out = []
    for s in sessions:
        sets = s["sets"]
        out.append(
            {
                "date": s["date"],
                "topWeight": max(x["weight"] for x in sets),
                "bestReps": max(x["reps"] for x in sets),
                "volume": round(sum(x["weight"] * x["reps"] for x in sets), 1),
                "sets": sets,
            }
        )
    return out


def summary_for_ai(logs: List[Dict[str, Any]], max_sessions: int = 6) -> List[Dict[str, Any]]:
    """Compact history the model can read: the last few sessions per exercise."""
    out = []
    for key, sessions in history(logs).items():
        recent = sessions[-max_sessions:]
        out.append(
            {
                "exercise": recent[-1]["name"],
                "key": key,
                "sessions": [
                    {"date": s["date"], "sets": [f"{x['weight']:g}x{x['reps']:g}" for x in s["sets"]]}
                    for s in recent
                ],
            }
        )
    return out
