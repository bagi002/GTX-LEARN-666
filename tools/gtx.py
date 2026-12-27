#!/usr/bin/env python3
"""GTX komandna linija. Pokreni bez argumenata za spisak naredbi."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gtxlib import check, intake, state  # noqa: E402
from gtxlib.store import Data, load_content, new_event_id, stamp  # noqa: E402

REPORT = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "gtx-ingest.json"


def out(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_status(a) -> int:
    w = state.World()
    if a.json:
        out(w.full())
    else:
        print(state.render_status(w), end="")
    return 0


def material(w: state.World, ref: str) -> dict:
    """Sve što agentu treba da odradi zadatak."""
    c = w.content
    head, _, tail = ref.partition(":")
    if ref == "words":
        due = w.learner.due_words(w.today)[:15]
        level = w.snapshot["skills"]["vocabulary"]["working"].lower()
        new = [i for i, x in c.words.items() if i not in w.learner.words and x["comp"].startswith(level)][:8]
        return {"ponovi": [c.words[i] for i in due], "nove": [c.words[i] for i in new]}
    if head == "text":
        return c.texts[tail]
    if head in ("lesson", "practice", "agent"):
        comp = c.comps[tail]
        info = {"comp": comp, "status": w.learner.comp_status(tail, w.now),
                "greske": [m for m in w.mistakes(200) if m["comp"] == tail][:10]}
        if tail in c.lessons:
            info["lekcija"] = f"content/lessons/{tail}.md"
        info["pitanja"] = [c.questions[q] for q in c.by_comp.get(tail, [])]
        return info
    if ref == "placement" or head == "exam":
        return {"napomena": "Ovo se radi na sajtu.", "link": w.data.profile["site"] + "#/radi/" + ref}
    return {}


def cmd_next(a) -> int:
    w = state.World()
    todo = [t for t in w.todo() if not a.agent or t["where"] == "agent"]
    if not todo:
        print("Nema otvorenih zadataka. Pogledaj plan: python3 tools/gtx.py status")
        return 0
    first = todo[0]
    out({"zadatak": first, "materijal": material(w, first["ref"]), "poslije": [t["title"] for t in todo[1:5]]})
    return 0


def cmd_show(a) -> int:
    w = state.World()
    intake.check_ref(w.content, a.ref)
    out(material(w, a.ref))
    return 0


def pair(raw: str) -> dict:
    comp, _, result = raw.partition("=")
    correct, _, total = result.partition("/")
    return {"comp": comp, "correct": float(correct), "total": float(total)}


def cmd_log(a) -> int:
    data = Data()
    content = load_content(data.root)
    now = datetime.now(timezone.utc)
    if a.json:
        raw = json.loads(sys.stdin.read() if a.json == "-" else Path(a.json).read_text(encoding="utf-8"))
        rows = raw["events"] if isinstance(raw, dict) and "events" in raw else raw if isinstance(raw, list) else [raw]
        rows = [{"at": stamp(now), **r} for r in rows]
    else:
        if not a.kind:
            raise intake.Bad("treba --kind ili --json")
        mistakes = []
        for m in a.mistake:
            parts = m.split("|")
            if len(parts) != 3:
                raise intake.Bad("--mistake ide kao comp|napisano|tačno")
            mistakes.append({"comp": parts[0], "q": "U razgovoru", "given": parts[1], "right": parts[2]})
        words = []
        for item in a.word:
            word, _, ok = item.partition("=")
            words.append([word, int(ok or 1), "type"])
        rows = [{"id": new_event_id(now), "at": stamp(now), "source": a.source, "kind": a.kind, "ref": a.ref,
                 "minutes": a.minutes, "evidence": [pair(e) for e in a.evidence], "words": words,
                 "mistakes": mistakes, "note": a.note}]
    before = state.World(data, content).snapshot
    added, repeated = intake.take(content, data, rows)
    after = state.World(data, content).snapshot
    for e in added:
        print("upisano:", data.event_path(e).relative_to(data.root))
    if repeated:
        print("već postoji:", repeated)
    for skill, s in after["skills"].items():
        delta = s["points"] - before["skills"][skill]["points"]
        if abs(delta) >= 0.05:
            print(f"  {skill}: {delta:+.1f} poena, sada {s['points']}")
    return 0


def cmd_plan(a) -> int:
    changed = state.World().replan()
    print("promijenjeni dani:", ", ".join(changed) or "nijedan")
    return 0


def cmd_check(a) -> int:
    problems = check.run(Data())
    for p in problems:
        print("GREŠKA", p)
    print("Provjera:", f"{len(problems)} grešaka" if problems else "sve je u redu")
    return 1 if problems else 0


def cmd_status_file(a) -> int:
    w = state.World()
    (w.data.root / "STATUS.md").write_text(state.render_status(w), encoding="utf-8")
    return 0


def cmd_build(a) -> int:
    from gtxlib import site
    site.build(state.World(), Path(a.out))
    print("sajt je u", a.out)
    return 0


def cmd_ingest(a) -> int:
    github, owner = intake.github_from_env()
    if a.finish:
        rows = json.loads(REPORT.read_text(encoding="utf-8"))
        w = state.World()
        intake.close_issues(github, rows, f"**{w.pace['label']}.** {w.pace['detail']}\n\n{w.data.profile['site']}")
        return 0
    data = Data()
    rows = intake.ingest_issues(load_content(data.root), data, github, owner)
    REPORT.write_text(json.dumps(rows), encoding="utf-8")
    if any(r["ok"] and r["ids"] for r in rows):
        state.World().replan()
    print(f"obrađeno Issue-a: {len(rows)}")
    return 0


def cmd_bot(a) -> int:
    from gtxlib import bot
    return bot.main()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="gdje sam, kasnim li, šta je u planu")
    s.add_argument("--json", action="store_true")
    s.set_defaults(run=cmd_status)
    s = sub.add_parser("next", help="sljedeći zadatak sa materijalom")
    s.add_argument("--agent", action="store_true", help="samo zadaci koji se rade sa agentom")
    s.set_defaults(run=cmd_next)
    s = sub.add_parser("show", help="materijal za jednu oznaku, npr. agent:a1.speaking.daily")
    s.add_argument("ref")
    s.set_defaults(run=cmd_show)
    s = sub.add_parser("log", help="upiši šta je urađeno")
    s.add_argument("--kind", choices=sorted(intake.KINDS - {"pause", "resume"}))
    s.add_argument("--ref")
    s.add_argument("--minutes", type=int, default=0)
    s.add_argument("--evidence", action="append", default=[], metavar="COMP=7/10")
    s.add_argument("--word", action="append", default=[], metavar="ID=1|0")
    s.add_argument("--mistake", action="append", default=[], metavar="COMP|NAPISANO|TAČNO")
    s.add_argument("--note", default="")
    s.add_argument("--source", choices=["agent", "manual"], default="agent")
    s.add_argument("--json", metavar="FAJL ili -")
    s.set_defaults(run=cmd_log)
    sub.add_parser("plan", help="popuni automatski plan za naredne dane").set_defaults(run=cmd_plan)
    sub.add_parser("check", help="provjeri sadržaj, događaje i planove").set_defaults(run=cmd_check)
    sub.add_parser("status-file", help="obnovi STATUS.md (radi GitHub Action)").set_defaults(run=cmd_status_file)
    s = sub.add_parser("build", help="napravi sajt")
    s.add_argument("--out", default="dist")
    s.set_defaults(run=cmd_build)
    s = sub.add_parser("ingest", help="upiši rezultate iz Issue-a (radi GitHub Action)")
    s.add_argument("--finish", action="store_true")
    s.set_defaults(run=cmd_ingest)
    sub.add_parser("bot", help="jedan prolaz Telegram bota (radi GitHub Action)").set_defaults(run=cmd_bot)
    a = p.parse_args()
    try:
        return a.run(a)
    except intake.Bad as e:
        print("GREŠKA", e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
