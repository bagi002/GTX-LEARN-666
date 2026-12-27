"""Ulaz rezultata: sa sajta i od agenata (preko GitHub Issue-a) i direktno iz komandne linije.

Sve što ulazi je nepovjerljivo dok ne prođe ovu provjeru: prepisuju se samo poznata polja,
a ID-jevi moraju postojati u sadržaju.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

from .store import Content, Data, new_event_id, parse_at, stamp

KINDS = {"test", "exam", "lesson", "practice", "words", "reading", "listening", "speaking", "writing",
         "conversation", "quiz", "checkin", "log", "pause", "resume"}
SOURCES = {"site", "agent", "telegram", "manual"}
ID = re.compile(r"^\d{8}T\d{6}-[0-9a-f]{4,8}$")
REF = re.compile(r"^[a-z0-9:.\-]{1,80}$")
TITLE = "[gtx]"


class Bad(ValueError):
    pass


def text(value, limit: int) -> str:
    if not isinstance(value, str):
        raise Bad("očekivan je tekst")
    return " ".join(value.split())[:limit]


def number(value, lo: float, hi: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise Bad(f"{name} mora biti između {lo} i {hi}")
    return value


def check_ref(content: Content, ref: str) -> str:
    if not isinstance(ref, str) or not REF.match(ref):
        raise Bad(f"neispravna oznaka: {ref!r}")
    head, _, tail = ref.partition(":")
    known = (ref in ("placement", "words", "telegram", "free")
             or (head in ("lesson", "practice", "agent") and tail in content.comps)
             or (head == "text" and tail in content.texts)
             or (head == "exam" and tail.count(".") == 1 and content.group(*tail.split("."))))
    if not known:
        raise Bad(f"nepoznata oznaka: {ref}")
    if head == "lesson" and tail not in content.lessons:
        raise Bad(f"lekcija ne postoji: {tail}")
    return ref


def check_event(content: Content, raw: dict, now: datetime | None = None) -> dict:
    """Vraća čist događaj ili baca Bad."""
    if not isinstance(raw, dict):
        raise Bad("događaj mora biti objekat")
    now = now or datetime.now(timezone.utc)
    try:
        at = parse_at(raw["at"])
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise Bad(f"neispravno vrijeme: {e}") from e
    if at > now + timedelta(hours=26):
        raise Bad("vrijeme je u budućnosti")
    if raw.get("kind") not in KINDS:
        raise Bad(f"nepoznata vrsta: {raw.get('kind')!r}")
    if raw.get("source") not in SOURCES:
        raise Bad(f"nepoznat izvor: {raw.get('source')!r}")
    if not isinstance(raw.get("id"), str) or not ID.match(raw["id"]):
        raise Bad("neispravan ID događaja")
    out = {"id": raw["id"], "at": stamp(at), "source": raw["source"], "kind": raw["kind"]}
    if raw["kind"] in ("pause", "resume"):
        try:
            out["from"] = datetime.strptime(raw["from"], "%Y-%m-%d").date().isoformat()
            if raw["kind"] == "pause":
                out["to"] = datetime.strptime(raw["to"], "%Y-%m-%d").date().isoformat()
        except (KeyError, TypeError, ValueError) as e:
            raise Bad("pauza treba datume from i to") from e
        return out
    if raw.get("ref"):
        out["ref"] = check_ref(content, raw["ref"])
    if raw.get("task"):
        out["task"] = text(raw["task"], 20)
    out["minutes"] = round(number(raw.get("minutes", 0), 0, 240, "minutes"))
    if raw.get("group"):
        level, _, skill = text(raw["group"], 40).partition(".")
        if not content.group(level, skill):
            raise Bad(f"nepoznat blok: {raw['group']}")
        out["group"] = f"{level}.{skill}"
    rows = []
    for e in raw.get("evidence", []):
        if e.get("comp") not in content.comps:
            raise Bad(f"nepoznata vještina: {e.get('comp')!r}")
        total = number(e.get("total"), 0.5, 100, "total")
        row = {"comp": e["comp"], "correct": number(e.get("correct"), 0, total, "correct"), "total": total}
        if e.get("options"):
            row["options"] = int(number(e["options"], 2, 10, "options"))
        rows.append(row)
    if rows:
        out["evidence"] = rows
    words = []
    for w in raw.get("words", []):
        if not isinstance(w, list) or len(w) != 3 or w[0] not in content.words or w[2] not in ("type", "mc"):
            raise Bad(f"neispravna riječ: {w!r}")
        words.append([w[0], 1 if w[1] else 0, w[2]])
    if words:
        out["words"] = words
    mistakes = []
    for m in raw.get("mistakes", [])[:60]:
        if m.get("comp") not in content.comps:
            raise Bad(f"nepoznata vještina kod greške: {m.get('comp')!r}")
        mistakes.append({"comp": m["comp"], "q": text(m.get("q", ""), 300),
                         "given": text(m.get("given", ""), 200), "right": text(m.get("right", ""), 200)})
    if mistakes:
        out["mistakes"] = mistakes
    if raw.get("note"):
        out["note"] = text(raw["note"], 1000)
    return out


def right_answer(q: dict) -> str:
    return q.get("answer") or (q.get("accept") or [q.get("q", "")])[0]


def expand(content: Content, raw: dict) -> dict:
    """Sajt šalje samo [pitanje, tačno, odgovor]; ovdje od toga nastaju dokazi po vještinama."""
    tally: dict[tuple, list] = {}
    words, mistakes = [], []
    for row in raw.get("r", []):
        if not isinstance(row, list) or not 2 <= len(row) <= 3 or not isinstance(row[0], str):
            raise Bad("neispravan red rezultata")
        qid, ok, given = row[0], bool(row[1]), row[2] if len(row) == 3 else ""
        if qid.startswith("w:"):
            _, wid, how = (qid.split(":") + ["", ""])[:3]
            word = content.words.get(wid)
            if not word or how not in ("type", "mc"):
                raise Bad(f"nepoznata riječ: {qid}")
            words.append([wid, int(ok), how])
            comp, options = word["comp"], 4 if how == "mc" else 0
            shown, right = f"{word['bs']}: {word['ex']}", word["en"]
            if raw.get("kind") == "words":
                if not ok:
                    mistakes.append({"comp": comp, "q": shown, "given": given, "right": right})
                continue
        else:
            q = content.questions.get(qid)
            if not q:
                raise Bad(f"nepoznato pitanje: {qid}")
            comp, options = q["comp"], 1 + len(q["wrong"]) if q["type"] == "mc" else 0
            shown, right = q["q"], right_answer(q)
        cell = tally.setdefault((comp, options), [0, 0])
        cell[0] += ok
        cell[1] += 1
        if not ok:
            mistakes.append({"comp": comp, "q": shown, "given": given, "right": right})
    evidence = []
    for (comp, options), (c, t) in tally.items():
        evidence.append({"comp": comp, "correct": c, "total": t, **({"options": options} if options else {})})
    event = {k: raw[k] for k in ("id", "at", "kind", "ref", "task", "minutes", "note") if k in raw}
    event.update(source="site", evidence=evidence, words=words, mistakes=mistakes)
    if raw.get("kind") == "exam" and isinstance(raw.get("ref"), str):
        event["group"] = raw["ref"].partition(":")[2]
    return event


def parse_body(body: str) -> list[dict]:
    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", body or "", re.S)
    raw = match[1] if match else (body or "").strip()
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as e:
        raise Bad(f"nije ispravan JSON: {e.msg}") from e
    rows = value.get("events") if isinstance(value, dict) and "events" in value else [value]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise Bad("očekujem od 1 do 50 događaja")
    return rows


def take(content: Content, data: Data, rows: list[dict], now: datetime | None = None) -> tuple[list[dict], int]:
    """Prvo provjeri sve, pa tek onda upiši. Isti događaj se nikad ne upisuje dvaput."""
    clean = [check_event(content, expand(content, r) if isinstance(r, dict) and "r" in r
                         else ({**r, "source": r.get("source", "agent"),
                                "id": r.get("id") or new_event_id(parse_at(r["at"]))}
                               if isinstance(r, dict) and "at" in r else r), now)
             for r in rows]
    added, repeated = [], 0
    for e in clean:
        if data.has_event(e["id"]):
            repeated += 1
            continue
        data.add_event(e)
        added.append(e)
    return added, repeated


# GitHub ---------------------------------------------------------------------
class GitHub:
    def __init__(self, repo: str, token: str, base: str = "https://api.github.com"):
        self.repo, self.token, self.base = repo, token, base

    def call(self, method: str, path: str, body=None):
        request = urllib.request.Request(
            f"{self.base}/repos/{self.repo}{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                     "User-Agent": "gtx-learn"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read() or b"null")


def ingest_issues(content: Content, data: Data, github: GitHub, owner: str,
                  now: datetime | None = None) -> list[dict]:
    """Upiše rezultate iz otvorenih Issue-a vlasnika. Tuđe Issue-e potpuno ignoriše."""
    report = []
    for issue in github.call("GET", "/issues?state=open&per_page=100"):
        mine = (issue.get("user") or {}).get("login", "").lower() == owner.lower()
        if not mine or "pull_request" in issue or not issue["title"].lower().startswith(TITLE):
            continue
        try:
            added, repeated = take(content, data, parse_body(issue["body"]), now)
            report.append({"issue": issue["number"], "ok": True, "ids": [e["id"] for e in added], "repeated": repeated})
        except Bad as e:
            report.append({"issue": issue["number"], "ok": False, "error": str(e)})
    return report


def close_issues(github: GitHub, report: list[dict], summary: str) -> None:
    for row in report:
        path = f"/issues/{row['issue']}"
        if row["ok"]:
            body = f"Upisano: {len(row['ids'])}." + (f" Već je postojalo: {row['repeated']}." if row["repeated"] else "")
            github.call("POST", path + "/comments", {"body": body + "\n\n" + summary})
            github.call("PATCH", path, {"state": "closed", "state_reason": "completed"})
        else:
            # Issue se zatvara i kad nije ispravan, inače bi se ista poruka ponavljala pri svakom prolazu.
            github.call("POST", path + "/comments", {
                "body": f"Nisam mogao upisati ovaj rezultat: {row['error']}. Ništa nije izgubljeno: "
                        "rezultat je i dalje na sajtu pod „Neposlano“, pa ga pošalji ponovo."})
            github.call("PATCH", path, {"state": "closed", "state_reason": "not_planned"})


def github_from_env() -> tuple[GitHub, str]:
    repo = os.environ["GITHUB_REPOSITORY"]
    return GitHub(repo, os.environ["GITHUB_TOKEN"], os.environ.get("GITHUB_API_URL", "https://api.github.com")), repo.split("/")[0]
