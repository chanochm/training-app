"""Default exercise data and the starting plan given to new trainees."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List
from urllib.parse import quote_plus


def video_search_url(query: str) -> str:
    return "https://www.youtube.com/results?search_query=" + quote_plus(f"{query} proper form")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def make_exercise(
    name: str,
    name_en: str,
    sets: int,
    reps_min: int,
    reps_max: int,
    rest_sec: int,
    cues: str = "",
    unit: str = "reps",
    per_side: bool = False,
    weighted: bool = True,
    video_url: str = "",
) -> Dict[str, Any]:
    return {
        "exId": new_id(),
        "name": name,
        "nameEn": name_en,
        "sets": sets,
        "repsMin": reps_min,
        "repsMax": reps_max,
        "unit": unit,  # "reps" or "sec"
        "perSide": per_side,
        "weighted": weighted,
        "restSec": rest_sec,
        "cues": cues,
        "videoUrl": video_url,
    }


def default_plan() -> Dict[str, Any]:
    """3x/week full-body plan for a teen with some experience who trains alone."""
    ex = make_exercise
    days: List[Dict[str, Any]] = [
        {
            "dayId": new_id(),
            "name": "אימון A",
            "exercises": [
                ex("גובלט סקוואט", "dumbbell goblet squat", 3, 8, 12, 120,
                   "משקולת צמודה לחזה, חזה זקוף, ברכיים בכיוון האצבעות, יורדים עמוק ככל שהגב נשאר ישר."),
                ex("לחיצת חזה עם משקולות יד", "dumbbell bench press", 3, 8, 12, 120,
                   "שכמות צמודות לספסל, מרפקים בזווית של כ-45 מעלות מהגוף, יורדים לאט."),
                ex("פולי עליון", "lat pulldown", 3, 8, 12, 90,
                   "מושכים את המוט אל החזה העליון, לא מאחורי הראש. מושכים עם המרפקים, בלי להתנדנד."),
                ex("דדליפט רומני עם משקולות יד", "dumbbell romanian deadlift", 3, 10, 12, 90,
                   "ברכיים רכות, דוחפים את הישבן אחורה, גב ישר. יורדים רק עד שמרגישים מתיחה בירך האחורית."),
                ex("לחיצת כתפיים בישיבה עם משקולות יד", "seated dumbbell shoulder press", 3, 10, 12, 90,
                   "גב צמוד למשענת, בטן אסופה, לא מקשתים את הגב התחתון."),
                ex("פלאנק", "plank", 3, 30, 45, 60,
                   "גוף בקו ישר מהראש עד העקבים, בטן וישבן מכווצים.", unit="sec", weighted=False),
            ],
        },
        {
            "dayId": new_id(),
            "name": "אימון B",
            "exercises": [
                ex("לחיצת רגליים", "leg press machine", 3, 10, 15, 120,
                   "גב תחתון צמוד למשענת, לא נועלים את הברכיים בסוף התנועה."),
                ex("חתירה בכבל בישיבה", "seated cable row", 3, 8, 12, 90,
                   "חזה זקוף, מושכים לבטן ומקרבים שכמות, בלי לזרוק את הגוף אחורה."),
                ex("לחיצת חזה בשיפוע עם משקולות יד", "incline dumbbell bench press", 3, 8, 12, 90,
                   "ספסל בשיפוע 30-45 מעלות, יורדים לאט לצידי החזה."),
                ex("ספליט סקוואט בולגרי", "dumbbell bulgarian split squat", 3, 8, 10, 90,
                   "רגל אחורית על ספסל, רוב המשקל על הרגל הקדמית, גו זקוף.", per_side=True),
                ex("Face Pull בכבל", "cable face pull", 3, 12, 15, 60,
                   "חבל בגובה הפנים, מושכים לכיוון המצח ופותחים ידיים לצדדים."),
                ex("Dead Bug", "dead bug exercise", 3, 8, 8, 60,
                   "גב תחתון צמוד לרצפה כל הזמן, תנועה איטית.", per_side=True, weighted=False),
            ],
        },
        {
            "dayId": new_id(),
            "name": "אימון C",
            "exercises": [
                ex("היפ ת'ראסט", "hip thrust", 3, 10, 12, 90,
                   "שכמות על הספסל, סנטר לחזה, דוחפים עם העקבים ומכווצים ישבן למעלה."),
                ex("מכונת לחיצת חזה", "chest press machine", 3, 8, 12, 90,
                   "ידיות בגובה אמצע החזה, דוחפים בלי לנעול מרפקים."),
                ex("מתח בעזרת מכונה", "assisted pull up machine", 3, 6, 10, 120,
                   "יותר משקל עזר = יותר קל. רושמים את משקל העזר; פחות משקל עזר זו התקדמות."),
                ex("כפיפת ברכיים במכונה", "leg curl machine", 2, 12, 15, 60,
                   "תנועה מבוקרת, בלי להרים את האגן מהמושב."),
                ex("פשיטת ברכיים במכונה", "leg extension machine", 2, 12, 15, 60,
                   "עוצרים שנייה למעלה, יורדים לאט."),
                ex("הרחקת כתפיים לצדדים", "dumbbell lateral raise", 3, 12, 15, 60,
                   "מרימים עד גובה הכתפיים, משקל קל, בלי תנופה."),
                ex("כפיפת מרפקים בכבל", "cable bicep curl", 2, 10, 15, 60,
                   "מרפקים צמודים לגוף, בלי להניע את הגב."),
                ex("פשיטת מרפקים בכבל", "cable tricep pushdown", 2, 10, 15, 60,
                   "מרפקים צמודים לגוף, פושטים עד הסוף."),
                ex("פלאנק צידי", "side plank", 2, 20, 30, 60,
                   "גוף בקו ישר, אגן לא נופל.", unit="sec", per_side=True, weighted=False),
            ],
        },
    ]
    return {
        "planId": new_id(),
        "name": "תכנית Full Body – 3 אימונים בשבוע",
        "status": "active",  # active | draft | archived
        "source": "default",
        "notes": "חימום 7-8 דקות לפני כל אימון. עוצרים כל סט כשנשארו 1-2 חזרות בכוח.",
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "days": days,
    }
