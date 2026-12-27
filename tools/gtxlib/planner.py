"""Plan po danima.

Automatski planer pravi razuman plan za svaki dan koji niko nije isplanirao. Claude ga jednom
dnevno pregleda i zamijeni boljim (polje "by": "claude"); takve dane ovaj kod ne dira.
"""
from __future__ import annotations

from datetime import date, timedelta

from .model import Learner
from .pace import is_study_day, paused_days
from .store import Content, Data

HORIZON = 4
MATCH_DAYS = 7
EXAM_READY = 0.70
EXAM_REST_DAYS = 10
WINDOW = 4
WORDS_MIN, MAIN_MIN = 8, 12
TESTED = ["grammar", "vocabulary", "listening", "reading"]
ROTATION = ["listening", "speaking", "reading", "writing", "listening", "speaking"]


# povezivanje događaja sa zadacima ------------------------------------------
def match_tasks(data: Data, plans: dict, events: list[dict]) -> dict[str, str]:
    """Vraća {id zadatka: id događaja}. Jedan događaj završava najviše jedan zadatak."""
    done: dict[str, str] = {}
    tasks = [(date.fromisoformat(day), t) for day, p in sorted(plans.items()) for t in p["tasks"]]
    by_id = {t["id"] for _, t in tasks}
    for e in events:
        if e.get("task") in by_id:
            done.setdefault(e["task"], e["id"])
    for e in events:
        if not e.get("ref") or e["id"] in done.values():
            continue
        day = data.local_day(e["at"])
        options = [(abs((d - day).days), d, t["id"]) for d, t in tasks
                   if t["ref"] == e["ref"] and t["id"] not in done and abs((d - day).days) <= MATCH_DAYS]
        if options:
            done[min(options)[2]] = e["id"]
    return done


def task(day: str, n: int, ref: str, title: str, minutes: int, why: str) -> dict:
    return {"id": f"{day}-{n}", "ref": ref, "title": title, "minutes": minutes,
            "where": "agent" if ref.startswith("agent:") else "site", "why": why}


class AutoPlanner:
    def __init__(self, content: Content, data: Data, learner: Learner, events: list[dict], now):
        self.content, self.data, self.learner, self.now = content, data, learner, now
        self.done_refs: dict[str, date] = {}
        for e in events:
            if e.get("ref"):
                self.done_refs[e["ref"]] = data.local_day(e["at"])
        self.paused = paused_days(events)
        self.planned: dict[str, date] = {}
        self.turn = 0

    def seen(self, plan: dict) -> None:
        for t in plan["tasks"]:
            self.planned[t["ref"]] = date.fromisoformat(plan["date"])
        if plan["tasks"]:
            self.turn += 1

    def _status(self, comp: str) -> str:
        return self.learner.comp_status(comp, self.now)

    def _level(self, skill: str) -> str:
        return self.learner.skill(skill, self.now)["working"]

    def _name(self, skill: str) -> str:
        return next(s["name"] for s in self.content.skills if s["id"] == skill)

    # izbor zadataka -----------------------------------------------------------
    def exam(self, skill: str, day: date):
        """Kada dosadašnji odgovori izgledaju dobro, ispit nivoa štedi sedmice lekcija."""
        level = self._level(skill)
        row = next(r for r in self.learner.skill(skill, self.now)["levels"] if r["level"] == level)
        ref = f"exam:{level.lower()}.{skill}"
        last = self.done_refs.get(ref)
        if row["net"] is None or row["net"] < EXAM_READY or ref in self.planned:
            return None
        if last and (day - last).days < EXAM_REST_DAYS:
            return None
        return ref, f"Ispit: {self._name(skill)} {level}", 12, (
            f"Dosadašnji odgovori na {level} su dobri. Ako položiš, preskačeš cijeli blok.")

    def _last(self, ref: str) -> date:
        return max(self.done_refs.get(ref, date.min), self.planned.get(ref, date.min))

    def grammar(self, day: date):
        """Svaka stavka ide redom: objašnjenje, pa provjera poslije bar dva dana. Ako provjera ne
        donese dokaz, slijedi drugačije objašnjenje sa agentom. Uporedo se radi najviše WINDOW stavki."""
        comps = [c for c in self.content.group(self._level("grammar"), "grammar") if self._status(c) != "proven"]
        options = []
        for order, comp in enumerate(comps[:WINDOW]):
            taught = max(self._last(f"lesson:{comp}"), self._last(f"agent:{comp}"))
            tested = self._last(f"practice:{comp}")
            if max(taught, tested) > day - timedelta(days=2):
                continue
            title = self.content.comps[comp]["title"]
            if taught > tested:
                pick = (f"practice:{comp}", f"Provjera: {title}", 8, "Objašnjenje je iza tebe, sada treba dokaz.")
                options.append((0, taught, order, pick))
            elif tested > date.min:
                pick = (f"agent:{comp}", f"Drugačije objašnjenje: {title}", 12, "Provjera još nije donijela dokaz, pa probaj uz razgovor.")
                options.append((2, tested, order, pick))
            elif comp in self.content.lessons:
                pick = (f"lesson:{comp}", f"Lekcija: {title}", self.content.lessons[comp]["minutes"], "Sljedeća nedokazana stavka.")
                options.append((1, day, order, pick))
            else:
                pick = (f"agent:{comp}", f"Nova tema sa agentom: {title}", 12, "Sljedeća nedokazana stavka.")
                options.append((1, day, order, pick))
        return min(options, key=lambda o: o[:3])[3] if options else None

    def receptive(self, skill: str):
        level = self._level(skill)
        for tid, text in self.content.texts.items():
            if text["comp"].startswith(f"{level.lower()}.{skill}."):
                ref = f"text:{tid}"
                if ref not in self.done_refs and ref not in self.planned and self._status(text["comp"]) != "proven":
                    return ref, f"{self._name(skill)}: {text['title']}", 8, self._can(text["comp"])
        return self.with_agent(skill)

    def with_agent(self, skill: str):
        level = self._level(skill)
        ids = [c for c in self.content.group(level, skill) if self._status(c) != "proven"]
        # prvo ono što nije skoro rađeno ni planirano
        ids.sort(key=lambda c: (max(self.planned.get(f"agent:{c}", date.min),
                                    self.done_refs.get(f"agent:{c}", date.min)),
                                self.content.comps[c]["order"]))
        for comp in ids:
            title = self.content.comps[comp]["title"]
            if comp.endswith(".pronunciation"):
                return f"practice:{comp}", f"Izgovor: {title.split(': ')[-1]}", 8, self._can(comp)
            return f"agent:{comp}", f"{self._name(skill)} sa agentom: {title}", 12, self._can(comp)
        return None

    def _can(self, comp: str) -> str:
        return f"Cilj: {self.content.comps[comp]['can']}."

    # dan ----------------------------------------------------------------------
    def make(self, day: date) -> dict:
        key = day.isoformat()
        plan = {"date": key, "by": "auto", "focus": "", "tasks": []}
        if not is_study_day(day, self.data.profile, self.paused):
            plan["focus"] = "Odmor"
            return plan
        if "placement" not in self.done_refs and "placement" not in self.planned:
            plan["focus"] = "Gdje sam sada?"
            plan["tasks"] = [
                task(key, 1, "placement", "Početni test", 20,
                     "Krećemo od nule, a ovdje pokazuješ šta već znaš. Test staje čim postane pretežak."),
                task(key, 2, "agent:a1.speaking.introduce", "Govor sa agentom: Predstavljanje", 10,
                     "Prvi snimak stanja za govor."),
            ]
            return self._finish(plan)
        budget = self.data.profile["pace"]["minutes_per_day"]
        picks = [("words", "Riječi", min(WORDS_MIN, budget), "Ponavljanje kojem je došao rok i nekoliko novih.")]
        main = None
        for skill in TESTED:
            main = main or self.exam(skill, day)
        main = main or self.grammar(day)
        if main:
            picks.append(main)
        spent = sum(p[2] for p in picks)
        skill = ROTATION[self.turn % len(ROTATION)]
        extra = self.receptive(skill) if skill in ("listening", "reading") else self.with_agent(skill)
        if extra and (spent + extra[2] <= budget + 5 or not main):
            picks.append(extra)
        plan["tasks"] = [task(key, i + 1, *p) for i, p in enumerate(picks)]
        plan["focus"] = plan["tasks"][-1 if not main else 1]["title"]
        return self._finish(plan)

    def _finish(self, plan: dict) -> dict:
        self.seen(plan)
        return plan


def ensure(content: Content, data: Data, learner: Learner, events: list[dict], now,
           horizon: int = HORIZON) -> list[str]:
    """Popuni sljedećih `horizon` dana. Automatske buduće dane pravi iznova prema novom stanju,
    a prošlost, današnji dan i Claudeove dane ne dira. Vraća datume koji su se promijenili."""
    today = data.local_day(now)
    first = max(today, date.fromisoformat(data.profile["start_date"]))
    plans = data.plans()
    started = bool(events)
    auto = AutoPlanner(content, data, learner, events, now)
    changed = []
    days = [first + timedelta(days=i) for i in range(horizon)]
    fixed = {}
    for d in days:
        p = plans.get(d.isoformat())
        if p and (p["by"] != "auto" or (d == today and started)):
            fixed[d] = p
    for p in plans.values():
        if today - timedelta(days=EXAM_REST_DAYS) <= date.fromisoformat(p["date"]) < first and p["tasks"]:
            auto.turn += 1
    for p in fixed.values():
        for t in p["tasks"]:
            auto.planned[t["ref"]] = date.fromisoformat(p["date"])
    for d in days:
        if d in fixed:
            auto.turn += 1 if fixed[d]["tasks"] else 0
            continue
        new = auto.make(d)
        if new != plans.get(d.isoformat()):
            data.save_plan(new)
            changed.append(d.isoformat())
    return changed
