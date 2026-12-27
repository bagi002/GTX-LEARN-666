"""Provjera cijelog repoa prije spajanja: sadržaj, događaji i planovi."""
from __future__ import annotations

import re
from datetime import date, datetime

from .intake import Bad, check_event, check_ref
from .store import LEVELS, SKILLS, Data, load_content, read_json


def check_question(q: dict) -> list[str]:
    bad = []
    if q["type"] == "mc":
        options = [q.get("answer"), *q.get("wrong", [])]
        if len(options) < 2 or not all(isinstance(o, str) and o for o in options):
            bad.append("treba answer i bar jedan wrong")
        elif len({o.lower() for o in options}) != len(options):
            bad.append("ponuđeni odgovori se ponavljaju")
    elif q["type"] == "type":
        if not q.get("accept"):
            bad.append("treba bar jedan accept")
    elif q["type"] == "order":
        if len(q.get("answer", "").split()) < 3:
            bad.append("rečenica za slaganje je prekratka")
    elif q["type"] != "say":
        bad.append(f"nepoznat tip {q['type']}")
    if not q.get("q"):
        bad.append("nedostaje q")
    return bad


def check_plan(content, day: str, plan: dict) -> list[str]:
    bad = []
    if plan.get("date") != day:
        bad.append(f"date mora biti {day}")
    date.fromisoformat(day)
    if plan.get("by") not in ("auto", "claude", "me"):
        bad.append("by mora biti auto, claude ili me")
    ids = set()
    for t in plan.get("tasks", []):
        missing = {"id", "ref", "title", "minutes", "where", "why"} - set(t)
        if missing:
            bad.append(f"zadatku nedostaje {', '.join(sorted(missing))}")
            continue
        if not re.fullmatch(re.escape(day) + r"-\d+", t["id"]) or t["id"] in ids:
            bad.append(f"neispravan ili ponovljen id {t['id']}")
        ids.add(t["id"])
        if t["where"] not in ("site", "agent"):
            bad.append(f"{t['id']}: where mora biti site ili agent")
        if not isinstance(t["minutes"], int) or not 1 <= t["minutes"] <= 120:
            bad.append(f"{t['id']}: minutes mora biti od 1 do 120")
        try:
            check_ref(content, t["ref"])
        except Bad as e:
            bad.append(f"{t['id']}: {e}")
    return bad


def run(data: Data, now: datetime | None = None) -> list[str]:
    problems: list[str] = []
    try:
        content = load_content(data.root)
    except (ValueError, KeyError, TypeError) as e:
        return [f"content: {e!r}"]
    for cid, c in content.comps.items():
        if c["level"] not in LEVELS or c["skill"] not in SKILLS or not cid.startswith(f"{c['level'].lower()}.{c['skill']}."):
            problems.append(f"curriculum: {cid} se ne slaže sa nivoom ili vještinom")
    for qid, q in content.questions.items():
        if q["comp"] not in content.comps:
            problems.append(f"{qid}: nepoznata vještina {q['comp']}")
        problems += [f"{qid}: {b}" for b in check_question(q)]
    for wid, w in content.words.items():
        if w["comp"] not in content.comps:
            problems.append(f"riječ {wid}: nepoznata tema {w['comp']}")
        if not re.search(rf"(?<!\w){re.escape(w['en'])}(?!\w)", w["ex"], re.I):
            problems.append(f"riječ {wid}: primjer ne sadrži riječ {w['en']}")
    for lid, lesson in content.lessons.items():
        if lesson["comp"] != lid or lid not in content.comps:
            problems.append(f"lekcija {lid}: comp mora biti isti kao ime fajla")
        elif not content.by_comp.get(lid):
            problems.append(f"lekcija {lid}: nema nijednog pitanja za vježbu")
    for path in sorted((data.root / "data" / "events").glob("*/*.json")):
        raw = read_json(path)
        try:
            clean = check_event(content, raw, now)
            if path != data.event_path(clean):
                problems.append(f"{path.name}: ime ili folder ne odgovara događaju")
            if clean != raw:
                extra = sorted(set(raw) - set(clean)) or "format vrijednosti"
                problems.append(f"{path.name}: nije u čistom obliku ({extra})")
        except Bad as e:
            problems.append(f"{path.name}: {e}")
    for day, plan in data.plans().items():
        try:
            problems += [f"plan {day}: {b}" for b in check_plan(content, day, plan)]
        except (ValueError, KeyError, TypeError) as e:
            problems.append(f"plan {day}: {e!r}")
    for item in read_json(data.root / "data" / "telegram" / "queue.json", []):
        if not isinstance(item, dict) or not {"id", "at"} <= set(item) or len({"text", "ask", "quiz"} & set(item)) != 1:
            problems.append("telegram/queue.json: stavka treba id, at i tačno jedno od text, ask, quiz")
        elif "quiz" in item and content.questions.get(item["quiz"], {}).get("type") != "mc":
            problems.append(f"telegram/queue.json: {item['id']} traži pitanje koje nije mc")
    return problems
