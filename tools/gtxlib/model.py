"""Procjena znanja.

Pravilo cijelog sistema: ništa se ne računa kao znanje dok nije dokazano.

Za svaku vještinu iz mape znanja vodimo dva broja: koliko je bodova osvojeno (c) i
koliko je bilo moguće (t). Znanje je

    m = c / (t + PRIOR)

PRIOR su zamišljeni netačni odgovori s kojima svako počinje, pa bez dokaza m iznosi 0,
a jedan sretan pogodak ne znači ništa. Dokazi s vremenom blijede (HALF_LIFE_DAYS), a novi
potiskuju stare, pa se vidi i napredak i zaboravljanje.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .store import LEVELS, SKILLS, Content, Data, parse_at

PRIOR = 2.5
PROVEN = 0.70
HALF_LIFE_DAYS = 60
FRESH_ITEMS = 10          # toliko novih zadataka prepolovi težinu starih
LESSON_WEIGHT = 0.5       # vježba odmah poslije lekcije vrijedi pola
LEVEL_SHARE = 0.8         # nivo je dostignut kada je dokazano 80 % njegovih stavki
WORD_KNOWN = 3
WORD_DAYS = [1, 1, 3, 8, 20, 45, 90, 150]


def adjusted(evidence: dict) -> tuple[float, float]:
    """Bodovi umanjeni za očekivano pogađanje kod ponuđenih odgovora."""
    c, t = float(evidence["correct"]), float(evidence["total"])
    options = evidence.get("options", 0)
    if options > 1:
        c = max(0.0, c - (t - c) / (options - 1))
    return c, t


class Learner:
    def __init__(self, content: Content, data: Data):
        self.content = content
        self.data = data
        self.comps: dict[str, dict] = {}
        self.words: dict[str, dict] = {}

    # primanje dokaza ------------------------------------------------------
    def apply(self, event: dict) -> None:
        at = parse_at(event["at"])
        weight = LESSON_WEIGHT if event["kind"] == "lesson" else 1.0
        for word, ok, how in event.get("words", []):
            self._word(word, ok, how, self.data.local_day(at))
        rows = [(e["comp"], *adjusted(e), float(e["correct"])) for e in event.get("evidence", [])]
        if event.get("group"):
            # ispit nivoa: ukupan rezultat vrijedi za cijeli blok, osim za stavke na kojima
            # je bilo grešaka; njih treba dokazati posebno
            level, skill = event["group"].split(".")
            c, t = sum(r[1] for r in rows), sum(r[2] for r in rows)
            own: dict[str, list[float]] = {}
            for comp, rc, rt, _ in rows:
                cell = own.setdefault(comp, [0.0, 0.0])
                cell[0] += rc
                cell[1] += rt
            for comp in self.content.group(level, skill):
                if comp not in own or own[comp][0] >= 0.5 * own[comp][1]:
                    self._evidence(comp, c, t, at, 1.0)
        for comp, c, t, right in rows:
            self._evidence(comp, c, t, at, weight)
            if comp in self.comps:      # za prikaz i za odluku o ispitu: samo direktni odgovori
                s = self.comps[comp]
                s["right"] += right
                s["net"] += c
                s["asked"] += t
        for comp in self.content.comps:
            if self.mastery(comp, at) >= PROVEN:
                self.comps.setdefault(comp, self._blank(at))["proven_once"] = True

    @staticmethod
    def _blank(at: datetime) -> dict:
        return {"c": 0.0, "t": 0.0, "right": 0.0, "net": 0.0, "asked": 0.0, "at": at, "proven_once": False}

    def _evidence(self, comp: str, c: float, t: float, at: datetime, weight: float) -> None:
        if t <= 0 or comp not in self.content.comps:
            return
        s = self.comps.setdefault(comp, self._blank(at))
        keep = self._fade(s["at"], at) * 0.5 ** (t / FRESH_ITEMS)
        s["c"] = s["c"] * keep + c * weight
        s["t"] = s["t"] * keep + t * weight
        s["at"] = at

    @staticmethod
    def _fade(since: datetime, at: datetime) -> float:
        return 0.5 ** (max(0.0, (at - since).total_seconds() / 86400) / HALF_LIFE_DAYS)

    def _word(self, word: str, ok, how: str, day: date) -> None:
        s = self.words.get(word)
        if s is None:
            # prvi susret: ko odmah zna, ne mora ponavljati iz početka
            streak = (WORD_KNOWN if how == "type" else 2) if ok else 0
            self.words[word] = {"streak": streak, "due": day + timedelta(days=WORD_DAYS[streak])}
            return
        if ok:
            if day < s["due"]:
                return      # ponavljanje prije roka ne dokazuje da je zapamćeno
            s["streak"] = min(s["streak"] + 1, len(WORD_DAYS) - 1)
        else:
            s["streak"] = 1 if s["streak"] >= 4 else 0
        s["due"] = day + timedelta(days=WORD_DAYS[s["streak"]])

    # stanje ---------------------------------------------------------------
    def mastery(self, comp: str, at: datetime) -> float:
        s = self.comps.get(comp)
        m = 0.0
        if s and s["t"] > 0:
            fade = self._fade(s["at"], at)
            m = s["c"] * fade / (s["t"] * fade + PRIOR)
        ids = self.content.words_by_comp.get(comp)
        if ids:
            known = sum(1 for w in ids if self.words.get(w, {}).get("streak", 0) >= WORD_KNOWN)
            m = max(m, PROVEN * min(1.0, known / (LEVEL_SHARE * len(ids))))
        return m

    def comp_status(self, comp: str, at: datetime) -> str:
        if self.mastery(comp, at) >= PROVEN - 1e-9:
            return "proven"
        s = self.comps.get(comp)
        if s and s["proven_once"]:
            return "stale"
        touched = (s and s["t"] > 0) or any(
            w in self.words for w in self.content.words_by_comp.get(comp, []))
        return "active" if touched else "new"

    def skill(self, skill: str, at: datetime) -> dict:
        levels, reached, open_level = [], None, None
        points = 0.0
        for level in LEVELS:
            ids = self.content.group(level, skill)
            proven = sum(1 for c in ids if self.comp_status(c, at) == "proven")
            part = sum(min(1.0, self.mastery(c, at) / PROVEN) for c in ids) / len(ids)
            points += 100 * part
            net = sum(self.comps[c]["net"] for c in ids if c in self.comps)
            asked = sum(self.comps[c]["asked"] for c in ids if c in self.comps)
            done = proven >= LEVEL_SHARE * len(ids)
            if open_level is None:
                if done:
                    reached = level
                else:
                    open_level = level
            levels.append({"level": level, "proven": proven, "total": len(ids),
                           "progress": round(part, 3),
                           "net": round(net / asked, 3) if asked >= 4 else None})
        return {"id": skill, "reached": reached, "working": open_level or LEVELS[-1],
                "points": round(points, 1), "levels": levels}

    def snapshot(self, at: datetime) -> dict:
        skills = {s: self.skill(s, at) for s in SKILLS}
        overall = sum(s["points"] for s in skills.values()) / len(SKILLS)
        return {"points": round(overall, 1), "skills": skills}

    def due_words(self, day: date) -> list[str]:
        rows = [(s["due"], w) for w, s in self.words.items() if s["due"] <= day and w in self.content.words]
        return [w for _, w in sorted(rows)]


def overall_level(snapshot: dict) -> str | None:
    """Ukupan nivo je onaj koji su dostigle sve vještine: najslabija odlučuje."""
    reached = [LEVELS.index(s["reached"]) if s["reached"] else -1 for s in snapshot["skills"].values()]
    return LEVELS[min(reached)] if min(reached) >= 0 else None


def replay(content: Content, data: Data, events: list[dict], now: datetime) -> tuple[Learner, list[dict]]:
    """Prođe sve događaje redom i zapamti stanje na kraju svakog dana."""
    learner = Learner(content, data)
    if not events:
        return learner, []
    history, i = [], 0
    day, today = data.local_day(events[0]["at"]), data.local_day(now)
    while day <= today:
        end = min(data.day_end(day), now)
        while i < len(events) and data.local_day(events[i]["at"]) <= day:
            learner.apply(events[i])
            i += 1
        shot = learner.snapshot(end)
        history.append({"date": day.isoformat(), "points": shot["points"],
                        "skills": {k: v["points"] for k, v in shot["skills"].items()}})
        day += timedelta(days=1)
    return learner, history
