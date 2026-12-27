"""Čitanje i pisanje svega što je na disku. Jedini modul koji zna gdje šta stoji."""
from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(os.environ.get("GTX_ROOT", Path(__file__).resolve().parents[2]))
SKILLS = ["vocabulary", "grammar", "reading", "listening", "speaking", "writing"]
LEVELS = ["A1", "A2", "B1", "B2"]


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_at(text: str) -> datetime:
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError(f"vrijeme bez zone: {text}")
    return value.astimezone(timezone.utc)


def stamp(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Content:
    skills: list
    levels: list
    comps: dict
    questions: dict
    words: dict
    texts: dict
    lessons: dict
    checkins: list
    by_comp: dict = field(default_factory=dict)
    words_by_comp: dict = field(default_factory=dict)

    def group(self, level: str, skill: str) -> list[str]:
        prefix = f"{level.lower()}.{skill}."
        return [c for c in self.comps if c.startswith(prefix)]


def parse_front_matter(raw: str) -> tuple[dict, str]:
    match = re.match(r"---\n(.*?)\n---\n(.*)", raw, re.S)
    if not match:
        raise ValueError("nedostaje zaglavlje između linija ---")
    meta = {}
    for line in match[1].splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, match[2].strip()


def load_content(root: Path = ROOT) -> Content:
    base = root / "content"
    curriculum = read_json(base / "curriculum.json")
    comps = {c["id"]: c for c in curriculum["competencies"]}
    questions, words, texts, lessons = {}, {}, {}, {}
    for path in sorted((base / "questions").glob("*.json")):
        for q in read_json(path)["questions"]:
            if q["id"] in questions:
                raise ValueError(f"dvaput isto pitanje: {q['id']}")
            questions[q["id"]] = {**q, "comp": q["id"].rsplit(".", 1)[0]}
    for path in sorted((base / "words").glob("*.json")):
        for w in read_json(path)["words"]:
            if w["id"] in words:
                raise ValueError(f"dvaput ista riječ: {w['id']}")
            words[w["id"]] = w
    for kind in ("reading", "listening"):
        for path in sorted((base / kind).glob("*.json")):
            text = read_json(path)
            texts[text["id"]] = {**text, "kind": kind}
            for q in text["questions"]:
                questions[q["id"]] = {**q, "comp": text["comp"], "text": text["id"]}
    texts = dict(sorted(texts.items(), key=lambda kv: (kv[1]["comp"][:2], comps[kv[1]["comp"]]["order"], kv[0])))
    for path in sorted((base / "lessons").glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        lessons[path.stem] = {"id": path.stem, "comp": meta["comp"], "title": meta["title"],
                              "minutes": int(meta["minutes"]), "body": body}
    checkins = read_json(base / "telegram" / "checkins.json")["checkins"]
    content = Content(curriculum["skills"], curriculum["levels"], comps, questions, words, texts,
                      lessons, checkins)
    for q in questions.values():
        content.by_comp.setdefault(q["comp"], []).append(q["id"])
    for w in words.values():
        content.words_by_comp.setdefault(w["comp"], []).append(w["id"])
    return content


class Data:
    """Podaci o učeniku: profil, događaji, plan."""

    def __init__(self, root: Path = ROOT):
        self.root = root
        self.profile = read_json(root / "data" / "profile.json")
        self.tz = ZoneInfo(self.profile["timezone"])

    # događaji -------------------------------------------------------------
    def events(self) -> list[dict]:
        rows = [read_json(p) for p in (self.root / "data" / "events").glob("*/*.json")]
        return sorted(rows, key=lambda e: (e["at"], e["id"]))

    def event_path(self, event: dict) -> Path:
        return self.root / "data" / "events" / event["at"][:7] / f"{event['id']}.json"

    def add_event(self, event: dict) -> Path:
        path = self.event_path(event)
        if path.exists():
            raise FileExistsError(event["id"])
        write_json(path, event)
        return path

    def has_event(self, event_id: str) -> bool:
        return any((self.root / "data" / "events").glob(f"*/{event_id}.json"))

    # plan -----------------------------------------------------------------
    def plans(self) -> dict[str, dict]:
        return {p.stem: read_json(p) for p in sorted((self.root / "data" / "plan").glob("*.json"))}

    def save_plan(self, plan: dict) -> None:
        write_json(self.root / "data" / "plan" / f"{plan['date']}.json", plan)

    def drop_plan(self, day: str) -> None:
        (self.root / "data" / "plan" / f"{day}.json").unlink(missing_ok=True)

    # vrijeme --------------------------------------------------------------
    def local_day(self, at: datetime | str) -> date:
        if isinstance(at, str):
            at = parse_at(at)
        return at.astimezone(self.tz).date()

    def day_end(self, day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=self.tz) + timedelta(days=1)


def new_event_id(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(2)
