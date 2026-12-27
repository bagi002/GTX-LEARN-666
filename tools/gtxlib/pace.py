"""Kasnim li? Poredi dogovoreni tempo sa stvarnim radom i stvarnim napretkom."""
from __future__ import annotations

from datetime import date, timedelta

from .store import LEVELS, Content, Data

WINDOW = 14
TEXT = {
    "waiting": "Još nisi krenuo",
    "first": "Prvi dan",
    "ahead": "Ispred plana",
    "on": "U ritmu",
    "slipping": "Malo kaskaš",
    "behind": "Kaskaš",
    "stuck": "Radiš, ali se ne pomjeraš",
    "paused": "Pauza",
}


def paused_days(events: list[dict]) -> set[str]:
    days: set[str] = set()
    for e in events:
        if e["kind"] == "pause":
            d, last = date.fromisoformat(e["from"]), date.fromisoformat(e["to"])
            while d <= last:
                days.add(d.isoformat())
                d += timedelta(days=1)
        elif e["kind"] == "resume":
            days = {d for d in days if d < e["from"]}
    return days


def is_study_day(day: date, profile: dict, paused: set[str]) -> bool:
    return (day >= date.fromisoformat(profile["start_date"])
            and day.weekday() not in profile["pace"]["rest_days"]
            and day.isoformat() not in paused)


def minutes_by_day(data: Data, events: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in events:
        if e.get("minutes"):
            key = data.local_day(e["at"]).isoformat()
            out[key] = out.get(key, 0) + e["minutes"]
    return out


def hours_left(content: Content, points: float, target: float) -> float:
    left = 0.0
    for i, level in enumerate(content.levels):
        lo, hi = 100 * i, 100 * (i + 1)
        part = max(0.0, min(hi, target) - max(lo, points)) / 100
        left += part * level["hours"]
    return left


def assess(content: Content, data: Data, events: list[dict], history: list[dict], today: date) -> dict:
    profile = data.profile
    per_day = profile["pace"]["minutes_per_day"]
    start = date.fromisoformat(profile["start_date"])
    paused = paused_days(events)
    minutes = minutes_by_day(data, events)
    points = history[-1]["points"] if history else 0.0

    first = max(start, today - timedelta(days=WINDOW - 1))
    due_days = [d for d in (first + timedelta(days=i) for i in range((today - first).days))
                if is_study_day(d, profile, paused)]
    expected = per_day * len(due_days)
    window_from = today - timedelta(days=WINDOW - 1)
    done = sum(m for d, m in minutes.items() if window_from.isoformat() <= d <= today.isoformat())

    before = [h["points"] for h in history if h["date"] < window_from.isoformat()]
    base = before[-1] if before else 0.0
    gain = points - base
    level_hours = content.levels[min(int(base // 100), len(LEVELS) - 1)]["hours"]
    expected_gain = expected / 60 / level_hours * 100

    ratio = done / expected if expected else None
    if today.isoformat() in paused:
        code = "paused"
    elif not events and today < start:
        code = "waiting"
    elif ratio is None:
        code = "first"
    elif ratio >= 0.85 and len(due_days) >= 8 and gain < 0.4 * expected_gain:
        code = "stuck"
    elif ratio >= 1.2:
        code = "ahead"
    elif ratio >= 0.85:
        code = "on"
    elif ratio >= 0.6:
        code = "slipping"
    else:
        code = "behind"
    knows_more = code in ("slipping", "behind") and len(due_days) >= 5 and gain >= expected_gain
    if knows_more:
        code = "slipping"

    streak, d = 0, today
    while d >= start or minutes.get(d.isoformat()):
        if minutes.get(d.isoformat(), 0) >= 5:
            streak += 1
        elif d != today and is_study_day(d, profile, paused):
            break
        d -= timedelta(days=1)

    goal = profile["goal"]
    target = 100 * (LEVELS.index(goal["level"]) + 1)
    hours = hours_left(content, points, target)
    study_per_week = 7 - len(profile["pace"]["rest_days"])
    weekly_hours = per_day * study_per_week / 60
    begin = max(today, start)
    eta = begin + timedelta(weeks=hours / weekly_hours) if weekly_hours else None
    needed = None
    if goal.get("target_date"):
        left = (date.fromisoformat(goal["target_date"]) - begin).days * study_per_week / 7
        needed = round(hours * 60 / left) if left > 0 else None

    debt = max(0, expected - done)
    return {
        "code": code, "label": TEXT[code],
        "detail": ("Znanje je ispred očekivanog, ali rada nema dovoljno. " if knows_more else "")
        + _detail(code, debt, done, expected, gain, per_day, start),
        "expected_minutes": expected, "done_minutes": done, "debt_minutes": debt,
        "today_minutes": minutes.get(today.isoformat(), 0), "minutes_per_day": per_day,
        "gain": round(gain, 1), "expected_gain": round(expected_gain, 1),
        "expected_points": round(base + expected_gain, 1),
        "streak": streak, "minutes": minutes,
        "goal": {"level": goal["level"], "points": target, "target_date": goal.get("target_date"),
                 "hours_left": round(hours), "eta": eta.isoformat() if eta else None,
                 "needed_per_day": needed},
    }


def _detail(code, debt, done, expected, gain, per_day, start) -> str:
    if code == "waiting":
        return f"Dogovoren početak je {start:%d.%m.%Y}. Možeš početi i ranije."
    if code == "paused":
        return "Dogovorena pauza, ovi dani se ne računaju kao kašnjenje."
    if code == "first":
        return "Tek krećeš, kašnjenja još nema."
    if code == "stuck":
        return (f"Odradio si {done} od {expected} dogovorenih minuta, ali je znanje poraslo samo {gain:+.0f}. "
                "Treba promijeniti način vježbanja, a ne samo dodati vrijeme.")
    if code in ("slipping", "behind"):
        extra = max(5, round(debt / 5 / 5) * 5)
        return (f"Fali ti {debt} min u posljednje dvije sedmice. Nadoknadiš ih sa {extra} min dnevno više "
                f"kroz pet dana, ili smanji dogovor ako je {per_day} min previše.")
    if code == "ahead":
        return f"Odradio si {done} min, a dogovor je bio {expected}."
    return f"Odradio si {done} od {expected} dogovorenih minuta u posljednje dvije sedmice."
