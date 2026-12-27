"""Jedno mjesto koje spaja model, ritam i plan u stanje koje čitaju sajt, bot, agenti i STATUS.md."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import pace, planner
from .model import WORD_KNOWN, overall_level, replay
from .store import Content, Data, load_content, stamp


class World:
    def __init__(self, data: Data | None = None, content: Content | None = None, now: datetime | None = None):
        self.data = data or Data()
        self.content = content or load_content(self.data.root)
        self.now = now or datetime.now(timezone.utc)
        self.refresh()

    def refresh(self) -> None:
        self.events = self.data.events()
        self.learner, self.history = replay(self.content, self.data, self.events, self.now)
        self.today = self.data.local_day(self.now)
        self.plans = self.data.plans()
        self.done = planner.match_tasks(self.data, self.plans, self.events)
        self.pace = pace.assess(self.content, self.data, self.events, self.history, self.today)
        self.snapshot = self.learner.snapshot(self.now)

    def replan(self) -> list[str]:
        changed = planner.ensure(self.content, self.data, self.learner, self.events, self.now)
        self.refresh()
        return changed

    # pogledi ------------------------------------------------------------------
    def plan_days(self) -> list[dict]:
        lo = (self.today - timedelta(days=14)).isoformat()
        rows = []
        for day, p in sorted(self.plans.items()):
            if day >= lo:
                rows.append({**p, "tasks": [{**t, "done": t["id"] in self.done} for t in p["tasks"]]})
        return rows

    def todo(self) -> list[dict]:
        """Nezavršeni zadaci: zaostali (bez dnevnih riječi), pa današnji, pa prvi naredni dan."""
        out, today = [], self.today.isoformat()
        ahead = {t["ref"] for p in self.plan_days() if p["date"] >= today for t in p["tasks"]}
        last_done = {e["ref"]: self.data.local_day(e["at"]).isoformat() for e in self.events if e.get("ref")}
        for p in self.plan_days():
            left = [t for t in p["tasks"] if not t["done"]]
            if p["date"] < today:
                recent = p["date"] >= (self.today - timedelta(days=7)).isoformat()
                out += [{**t, "date": p["date"], "late": True} for t in left
                        if recent and t["ref"] != "words" and t["ref"] not in ahead
                        and last_done.get(t["ref"], "") < p["date"]]
            elif p["date"] == today:
                out += [{**t, "date": p["date"], "late": False} for t in left]
            elif not out and left:
                out += [{**t, "date": p["date"], "late": False} for t in left]
        return out

    def weak(self, limit: int = 6) -> list[dict]:
        rows = []
        for comp, s in self.learner.comps.items():
            status = self.learner.comp_status(comp, self.now)
            if status in ("active", "stale") and s["asked"] >= 2:
                rows.append({"id": comp, "title": self.content.comps[comp]["title"], "status": status,
                             "raw": round(s["right"] / s["asked"], 2), "mastery": round(self.learner.mastery(comp, self.now), 2)})
        rows = [r for r in rows if r["status"] == "stale" or r["raw"] < 0.8]
        rows.sort(key=lambda r: (r["status"] != "stale", r["raw"]))
        return rows[:limit]

    def mistakes(self, limit: int = 15) -> list[dict]:
        rows = [{**m, "at": e["at"]} for e in reversed(self.events) for m in e.get("mistakes", [])]
        return rows[:limit]

    def words(self) -> dict:
        known = sum(1 for s in self.learner.words.values() if s["streak"] >= WORD_KNOWN)
        return {"known": known, "seen": len(self.learner.words), "total": len(self.content.words),
                "due": self.learner.due_words(self.today)}

    def full(self) -> dict:
        comps = []
        for cid, c in self.content.comps.items():
            s = self.learner.comps.get(cid)
            comps.append({"id": cid, "level": c["level"], "skill": c["skill"], "title": c["title"], "can": c["can"],
                          "status": self.learner.comp_status(cid, self.now),
                          "mastery": round(self.learner.mastery(cid, self.now), 3),
                          "items": round(s["asked"]) if s else 0, "lesson": cid in self.content.lessons})
        pace_view = {k: v for k, v in self.pace.items() if k != "minutes"}
        lo = (self.today - timedelta(days=119)).isoformat()
        return {
            "generated": stamp(self.now), "today": self.today.isoformat(),
            "start_date": self.data.profile["start_date"], "level": overall_level(self.snapshot),
            "points": self.snapshot["points"], "skills": list(self.snapshot["skills"].values()),
            "pace": pace_view, "minutes": self.pace["minutes"],
            "history": [h for h in self.history if h["date"] >= lo],
            "comps": comps, "words": {**self.words(), "state": {w: [s["streak"], s["due"].isoformat()]
                                                                for w, s in self.learner.words.items()}},
            "plan": self.plan_days(), "todo": self.todo(), "weak": self.weak(), "mistakes": self.mistakes(),
            "done_refs": sorted({e["ref"] for e in self.events if e.get("ref")}),
            "recent": [{"id": e["id"], "at": e["at"], "kind": e["kind"], "ref": e.get("ref"), "source": e["source"],
                        "minutes": e.get("minutes", 0), "score": score(e)} for e in self.events[-60:]][::-1],
        }


def score(event: dict) -> list[int] | None:
    rows = event.get("evidence") or []
    if rows:
        return [round(sum(r["correct"] for r in rows)), round(sum(r["total"] for r in rows))]
    if event.get("words"):
        return [sum(1 for w in event["words"] if w[1]), len(event["words"])]
    return None


def title_of(content: Content, ref: str | None) -> str:
    if not ref:
        return "Slobodna aktivnost"
    head, _, tail = ref.partition(":")
    names = {s["id"]: s["name"] for s in content.skills}
    if ref == "placement":
        return "Početni test"
    if ref == "words":
        return "Riječi"
    if ref == "telegram":
        return "Telegram kviz"
    if head == "exam":
        level, _, skill = tail.partition(".")
        return f"Ispit: {names.get(skill, skill)} {level.upper()}"
    if head == "text" and tail in content.texts:
        return content.texts[tail]["title"]
    if tail in content.comps:
        prefix = {"lesson": "Lekcija", "practice": "Provjera", "agent": "Sa agentom"}.get(head, head)
        return f"{prefix}: {content.comps[tail]['title']}"
    return ref


def render_status(w: World) -> str:
    """STATUS.md: isto stanje za ljude i agente koji mogu samo čitati."""
    p, snap = w.pace, w.snapshot
    names = {s["id"]: s["name"] for s in w.content.skills}
    out = ["# Stanje", "",
           "<!-- Ovaj fajl pravi tools/gtx.py. Ne mijenjaj ga rukom. -->", "",
           f"Osvježeno {w.now.astimezone(w.data.tz):%d.%m.%Y. %H:%M}.", "",
           f"**{p['label']}.** {p['detail']}", "",
           f"- Ukupan nivo: **{overall_level(snap) or 'još nedokazan'}** ({snap['points']:.0f} od 400 poena)",
           f"- Cilj: {p['goal']['level']}, još oko {p['goal']['hours_left']} h rada"
           + (f", ovim tempom {date.fromisoformat(p['goal']['eta']):%m.%Y}" if p["goal"]["eta"] else ""),
           f"- Riječi: {w.words()['known']} dokazano, {len(w.words()['due'])} za ponavljanje", "",
           "## Vještine", "", "| Vještina | Radi na | Dokazano na tom nivou | Poeni |", "|---|---|---|---|"]
    for s in snap["skills"].values():
        row = next(r for r in s["levels"] if r["level"] == s["working"])
        out.append(f"| {names[s['id']]} | {s['working']} | {row['proven']} od {row['total']} | {s['points']:.0f} |")
    out += ["", "## Plan", ""]
    for day in w.plan_days():
        if day["date"] < w.today.isoformat():
            continue
        out.append(f"**{date.fromisoformat(day['date']):%d.%m.%Y.}** {day['focus']} ({day['by']})")
        out += [f"- [{'x' if t['done'] else ' '}] {t['title']}, {t['minutes']} min (`{t['ref']}`)" for t in day["tasks"]]
        out.append("")
    late = [t for t in w.todo() if t["late"]]
    if late:
        out += ["## Zaostalo", ""] + [f"- {t['title']} (`{t['ref']}`, od {t['date']})" for t in late] + [""]
    if w.weak():
        out += ["## Slabe tačke", ""]
        out += [f"- {r['title']}: {round(r['raw'] * 100)} % tačno (`{r['id']}`)"
                + (", treba obnoviti" if r["status"] == "stale" else "") for r in w.weak()]
        out.append("")
    if w.mistakes():
        out += ["## Posljednje greške", ""]
        out += [f"- {m['q']} " + (f"Odgovor „{m['given']}“" if m.get("given") else "Bez odgovora")
                + f", tačno je „{m.get('right', '')}“. (`{m['comp']}`)" for m in w.mistakes(8)]
        out.append("")
    return "\n".join(out).rstrip() + "\n"
