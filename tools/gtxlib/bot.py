"""Telegram bot. Nema servera: GitHub Action ga probudi svakih pola sata, on odradi svoje i ugasi se.

Privatnost: repo je javan, a javni su i logovi akcija. Zato se ovdje nikad ne ispisuje sadržaj
poruka, a slobodan tekst se u repo upisuje samo uz izričit pristanak (/cuvaj da) ili ako je
repo privatan. ID vlasnika se čuva šifrovan ključem izvedenim iz tokena bota.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import secrets
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

from .intake import check_event
from .state import World, title_of
from .store import LEVELS, new_event_id, parse_at, read_json, stamp, write_json

SLOT_HOURS = 3            # toliko akcija smije kasniti, a da poruka još ima smisla
REPLY_SECONDS = 150       # poslije poruke kratko čekamo, pa odgovor stiže odmah
QUIZ_COUNT = 3
HELP = ("/danas: šta je za danas\n/status: gdje sam i da li kasnim\n/plan: naredni dani\n"
        "/kviz: tri brza pitanja\n/upisi 20 gledao seriju: dodaj vrijeme učenja\n"
        "/pauza 3: tri dana bez podsjetnika\n/nastavi: kraj pauze\n"
        "/cuvaj da ili /cuvaj ne: smijem li snimati tvoje tekstove\n\n"
        "Budim se svakih pola sata, pa odgovor ponekad kasni. Kvizovi pokazuju rezultat odmah.")


class Api:
    def __init__(self, token: str, base: str = "https://api.telegram.org"):
        self.token, self.base = token, base

    def __call__(self, method: str, wait: int = 0, **params):
        request = urllib.request.Request(f"{self.base}/bot{self.token}/{method}",
                                         data=json.dumps(params).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=wait + 30) as response:
                return json.loads(response.read())["result"]
        except urllib.error.HTTPError as e:
            # bez URL-a, jer sadrži token
            reason = json.loads(e.read() or b"{}").get("description", "")
            raise RuntimeError(f"Telegram {method}: {e.code} {reason}") from None


def _stream(token: str, nonce: str, label: str) -> bytes:
    return hmac.new(token.encode(), f"gtx:{label}:{nonce}".encode(), hashlib.sha256).digest()


def seal(token: str, chat: int) -> str:
    nonce, plain = secrets.token_hex(8), str(chat).encode().ljust(24)
    body = bytes(a ^ b for a, b in zip(plain, _stream(token, nonce, "chat"))).hex()
    return f"{nonce}.{body}.{_stream(token, nonce + body, 'tag').hex()[:24]}"


def unseal(token: str, sealed: str) -> int | None:
    try:
        nonce, body, tag = sealed.split(".")
        if not hmac.compare_digest(tag, _stream(token, nonce + body, "tag").hex()[:24]):
            return None
        return int(bytes(a ^ b for a, b in zip(bytes.fromhex(body), _stream(token, nonce, "chat"))).decode())
    except ValueError:
        return None


class Bot:
    def __init__(self, api, world: World, token: str, chat_override: int | None = None,
                 private_repo: bool = False, rng: random.Random | None = None):
        self.api, self.world, self.token = api, world, token
        self.private_repo, self.rng = private_repo, rng or random.Random()
        self.state_path = world.data.root / "data" / "telegram" / "state.json"
        self.state = read_json(self.state_path, {})
        self.before = json.dumps(self.state, sort_keys=True)
        self.chat = chat_override or (unseal(token, self.state["owner"]) if self.state.get("owner") else None)
        self.answers: list[tuple[dict, bool, str]] = []
        self.wrote = False
        self.interactive = False
        self.failed = False

    # pomoćno ------------------------------------------------------------------
    @property
    def may_save(self) -> bool:
        return self.private_repo or bool(self.state.get("save_text"))

    @property
    def local(self) -> datetime:
        return self.world.now.astimezone(self.world.data.tz)

    def say(self, text: str, **extra) -> None:
        self.api("sendMessage", chat_id=self.chat, text=text[:4000], **extra)

    def add(self, **fields) -> None:
        now = self.world.now
        event = check_event(self.world.content, {"id": new_event_id(now), "at": stamp(now),
                                                 "source": "telegram", **fields}, now)
        self.world.data.add_event(event)
        self.world.refresh()
        self.wrote = True

    # dolazne poruke -------------------------------------------------------------
    def handle(self, update: dict) -> None:
        if "poll_answer" in update:
            self.on_answer(update["poll_answer"])
        elif "callback_query" in update:
            self.on_button(update["callback_query"])
        elif "message" in update:
            self.on_message(update["message"])

    def on_message(self, message: dict) -> None:
        chat, text = message["chat"], (message.get("text") or "").strip()
        if chat.get("type") != "private":
            return
        if self.chat is None:
            if text.startswith("/start"):
                self.chat = chat["id"]
                self.state["owner"] = seal(self.token, self.chat)
                self.welcome()
            return
        if chat["id"] != self.chat:
            return
        self.interactive = True
        if text.startswith("/"):
            command, _, rest = text.partition(" ")
            self.on_command(command.split("@")[0].lower(), rest.strip())
        elif text:
            self.on_text(text)
        else:
            self.say("Za sada razumijem samo tekst. Govor vježbaj sa agentom ili na sajtu.")

    def welcome(self) -> None:
        self.say("Povezani smo. Od sada javljam plan ujutro, kviz oko podneva i podsjetnik ako dan prođe prazan.\n\n"
                 "Važno: GitHub repo je javan. Zato ne snimam ono što mi pišeš, samo da si odgovorio. "
                 "Ako želiš da Claude ispravlja tvoje rečenice, pošalji /cuvaj da, ali tada su javno vidljive.\n\n"
                 + HELP)
        self.interactive = True

    def on_command(self, command: str, rest: str) -> None:
        if command == "/danas":
            self.say(self.today_text())
        elif command == "/status":
            self.say(self.status_text())
        elif command == "/plan":
            self.say(self.plan_text())
        elif command == "/kviz":
            if not self.send_quiz(QUIZ_COUNT):
                self.say("Trenutno nemam novih pitanja za tvoj nivo.")
        elif command == "/upisi":
            number, _, note = rest.partition(" ")
            if not number.isdigit() or not 1 <= int(number) <= 240:
                self.say("Napiši ovako: /upisi 20 gledao seriju")
                return
            self.add(kind="log", ref="free", minutes=int(number), **({"note": note} if note and self.may_save else {}))
            self.say(f"Upisano {number} min. Danas ukupno {self.world.pace['today_minutes']} min.")
        elif command == "/pauza":
            days = int(rest) if rest.isdigit() else 0
            if not 1 <= days <= 30:
                self.say("Napiši broj dana od 1 do 30, npr. /pauza 3")
                return
            last = self.world.today + timedelta(days=days - 1)
            self.add(kind="pause", **{"from": self.world.today.isoformat(), "to": last.isoformat()})
            self.world.replan()
            self.say(f"Pauza do {last:%d.%m.} uključivo. Ti dani se ne računaju kao kašnjenje.")
        elif command == "/nastavi":
            self.add(kind="resume", **{"from": self.world.today.isoformat()})
            self.world.replan()
            self.say("Nastavljamo.\n\n" + self.today_text())
        elif command == "/cuvaj":
            if rest.lower() not in ("da", "ne"):
                self.say("Napiši /cuvaj da ili /cuvaj ne.")
                return
            self.state["save_text"] = rest.lower() == "da"
            self.say("Od sada snimam tvoje odgovore da bi ih Claude ispravljao. Repo je javan, pa ne piši imena, "
                     "adrese ni išta što ne bi objavio." if self.state["save_text"]
                     else "Od sada ne snimam tekstove. Ono što je ranije upisano ostaje u istoriji repoa.")
        else:
            self.say(HELP)

    def on_text(self, text: str) -> None:
        ask = self.state.pop("ask", None)
        words = len(text.split())
        note = f"P: {ask['en']} O: {text}" if ask else text
        self.add(kind="checkin", ref="free", minutes=max(1, min(5, round(words / 10))),
                 **({"note": note} if self.may_save else {}))
        if self.may_save:
            self.say("Sačuvano. Ispravku dobijaš poslije sljedećeg planiranja.")
        elif ask:
            self.say(f"Pročitano, {words} riječi. Tekst nisam snimio. Ako želiš ispravku, kopiraj ga agentu "
                     "ili uključi /cuvaj da.")
        else:
            self.say("Primljeno. Za spisak naredbi pošalji /pomoc.")

    def on_button(self, query: dict) -> None:
        if query["from"]["id"] != self.chat:
            return
        try:
            self.api("answerCallbackQuery", callback_query_id=query["id"])
        except RuntimeError:
            pass        # dugme pritisnuto davno, Telegram više ne čeka potvrdu
        kind, _, value = query.get("data", "").partition(":")
        if kind == "time" and value.isdigit():
            self.interactive = True
            self.say(self.fit_text(int(value)))

    def on_answer(self, answer: dict) -> None:
        poll = self.state.get("polls", {}).pop(answer["poll_id"], None)
        if not poll or (answer.get("user") or {}).get("id") != self.chat or not answer.get("option_ids"):
            return
        question = self.world.content.questions.get(poll["q"])
        if question:
            given = poll["options"][answer["option_ids"][0]]
            self.answers.append((question, given == question["answer"], given))

    def save_answers(self) -> None:
        """Svi odgovori iz jednog prolaza idu u jedan događaj."""
        if not self.answers:
            return
        evidence, mistakes = {}, []
        for q, ok, given in self.answers:
            row = evidence.setdefault(q["comp"], {"comp": q["comp"], "correct": 0, "total": 0,
                                                  "options": 1 + len(q["wrong"])})
            row["correct"] += ok
            row["total"] += 1
            if not ok:
                mistakes.append({"comp": q["comp"], "q": q["q"], "given": given, "right": q["answer"]})
        self.add(kind="quiz", ref="telegram", minutes=max(1, round(len(self.answers) / 2)),
                 evidence=list(evidence.values()), mistakes=mistakes)
        self.answers = []

    # tekstovi -------------------------------------------------------------------
    def today_text(self) -> str:
        todo = self.world.todo()
        if not todo:
            return "Danas nema otvorenih zadataka."
        head = "Danas:" if todo[0]["date"] == self.world.today.isoformat() else "Sljedeće na redu:"
        if todo[0]["late"]:
            head = "Prvo zaostalo, pa današnje:"
        lines = [f"• {t['title']}, {t['minutes']} min" + (" (sa agentom)" if t["where"] == "agent" else "")
                 for t in todo[:6]]
        return "\n".join([head, *lines, "", self.world.data.profile["site"]])

    def status_text(self) -> str:
        w = self.world
        names = {s["id"]: s["name"] for s in w.content.skills}
        lines = [f"{w.pace['label']}. {w.pace['detail']}", ""]
        for s in w.snapshot["skills"].values():
            row = next(r for r in s["levels"] if r["level"] == s["working"])
            lines.append(f"{names[s['id']]}: radi na {s['working']}, dokazano {row['proven']} od {row['total']}")
        if w.pace["streak"] > 1:
            lines += ["", f"Dana zaredom: {w.pace['streak']}"]
        return "\n".join(lines)

    def plan_text(self) -> str:
        out = []
        for day in self.world.plan_days():
            if day["date"] >= self.world.today.isoformat():
                out.append(f"{date.fromisoformat(day['date']):%d.%m.} {day['focus']}")
                out += [f"  {'✓' if t['done'] else '•'} {t['title']}, {t['minutes']} min" for t in day["tasks"]]
        return "\n".join(out) or "Plan je prazan."

    def fit_text(self, minutes: int) -> str:
        picked, left = [], minutes
        for t in self.world.todo():
            if t["minutes"] <= left:
                picked.append(t)
                left -= t["minutes"]
        if not picked:
            return "Za tako kratko vrijeme najbolje je ponoviti riječi: " + self.world.data.profile["site"] + "#/radi/words"
        return f"Za {minutes} min uradi ovo:\n" + "\n".join(f"• {t['title']}, {t['minutes']} min" for t in picked)

    # slanje po rasporedu ----------------------------------------------------------
    def due(self, slot: str, at: str) -> bool:
        """Je li vrijeme za ovu poruku i nije li već poslata danas?"""
        hour, minute = map(int, at.split(":"))
        start = self.local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        today = self.world.today.isoformat()
        sent = self.state.get("sent", {}).get(today, [])
        if not start <= self.local < start + timedelta(hours=SLOT_HOURS) or slot in sent:
            return False
        # upisuje se prije slanja: bolje jedna izgubljena poruka nego ista svakih pola sata
        self.state["sent"] = {today: [*sent, slot]}
        return True

    def quiet_days(self) -> int:
        """Koliko dana zaredom nije bilo ničega, ne računajući danas."""
        days = [d for d, m in self.world.pace["minutes"].items() if m]
        start = date.fromisoformat(self.world.data.profile["start_date"])
        last = date.fromisoformat(max(days)) if days else start - timedelta(days=1)
        return max(0, (self.world.today - last).days - 1)

    def run_schedule(self) -> None:
        w, times = self.world, self.world.data.profile["telegram"]
        self.run_queue()
        if w.pace["code"] == "paused":
            return
        today = next((p for p in w.plan_days() if p["date"] == w.today.isoformat()), None)
        open_today = [t for t in (today or {"tasks": []})["tasks"] if not t["done"]]
        quiet = self.quiet_days()
        if open_today and self.due("morning", times["morning"]):
            self.morning(quiet)
        started = bool(w.events)
        if open_today and started and quiet < 7 and self.due("quiz", times["quiz"]):
            self.send_quiz(1 if quiet >= 3 else QUIZ_COUNT)
        if open_today and not w.pace["today_minutes"] and quiet < 7 and self.due("reminder", times["reminder"]):
            first = min(open_today, key=lambda t: t["minutes"])
            self.say(f"Dan još nije upisan. Najkraće što možeš: {first['title']}, {first['minutes']} min.\n"
                     f"{w.data.profile['site']}")
        if w.today.weekday() == 6 and started:
            if self.due("evening", times["evening"]):
                self.weekly()
        elif (started and quiet < 7 and w.today.weekday() in times["checkin_weekdays"]
              and self.due("evening", times["evening"])):
            self.ask_personal()

    def morning(self, quiet: int) -> None:
        w = self.world
        if quiet >= 7 and w.today.weekday() != 0:
            return                      # poslije sedmice tišine javljam se samo ponedjeljkom
        if not w.events:
            opening = "Dobro jutro. Sve te čeka spremno za prvi dan."
        elif quiet >= 3:
            opening = f"Dobro jutro. {quiet} dana bez engleskog. Vrati se sa pet minuta, ostalo ćemo složiti."
        else:
            opening = f"Dobro jutro. {w.pace['label']}: {w.pace['detail'][0].lower()}{w.pace['detail'][1:]}"
        buttons = [[{"text": f"{m} min", "callback_data": f"time:{m}"} for m in (10, 20, 30, 45)]]
        self.say(f"{opening}\n\n{self.today_text()}\n\nKoliko danas imaš vremena?",
                 reply_markup={"inline_keyboard": buttons})
        self.interactive = True

    def weekly(self) -> None:
        w = self.world
        week = (w.today - timedelta(days=6)).isoformat()
        minutes = sum(m for d, m in w.pace["minutes"].items() if d >= week)
        before = next((h for h in reversed(w.history) if h["date"] < week), None)
        names = {s["id"]: s["name"] for s in w.content.skills}
        lines = [f"Sedmica: {minutes} min rada. {w.pace['label']}.", ""]
        for sid, s in w.snapshot["skills"].items():
            lines.append(f"{names[sid]}: {s['points'] - (before['skills'][sid] if before else 0):+.0f}")
        self.say("\n".join(lines) + "\n\nBrojevi su promjena u poenima. Minus znači da nešto treba obnoviti.")

    def ask_personal(self, item: dict | None = None) -> None:
        pool, asked = self.world.content.checkins, self.state.setdefault("asked", [])
        if item is None:
            top = LEVELS.index(self.world.snapshot["skills"]["speaking"]["working"])
            allowed = [i for i, c in enumerate(pool) if LEVELS.index(c["level"]) <= top]
            fresh = [i for i in allowed if i not in asked]
            if not fresh:
                asked.clear()
                fresh = allowed
            index = self.rng.choice(fresh)
            asked.append(index)
            item = pool[index]
        text = f"{item['en']}\n({item['bs']})"
        if item.get("starter"):
            text += f"\n\nMožeš početi ovako: {item['starter']}"
        self.say(text + "\n\nOdgovori na engleskom, dvije rečenice su dosta.")
        self.state["ask"] = {"en": item["en"], "at": stamp(self.world.now)}
        self.interactive = True

    def pick_questions(self, count: int) -> list[dict]:
        """Prvo slabe tačke, zatim ono na čemu se radi, pa sljedeće na redu."""
        w, used = self.world, self.state.setdefault("used", [])
        level = w.snapshot["skills"]["grammar"]["working"].lower()
        rank = {"stale": 0, "active": 1, "new": 3, "proven": 4}
        rows = []
        for q in w.content.questions.values():
            if q["type"] != "mc" or "text" in q or q["id"] in used or not q["comp"].startswith(level):
                continue
            if len(q["q"]) > 280 or any(len(o) > 100 for o in [q["answer"], *q["wrong"]]):
                continue
            learned = f"lesson:{q['comp']}" in {e.get("ref") for e in w.events}
            score = rank[w.learner.comp_status(q["comp"], w.now)]
            rows.append((min(score, 1) if learned and score != 4 else score,
                         w.content.comps[q["comp"]]["order"], self.rng.random(), q))
        picked, comps = [], set()
        for *_, q in sorted(rows, key=lambda r: r[:3]):
            if q["comp"] not in comps:
                picked.append(q)
                comps.add(q["comp"])
            if len(picked) == count:
                break
        return picked

    def send_quiz(self, count: int, questions: list[dict] | None = None) -> int:
        questions = questions or self.pick_questions(count)
        if not questions and self.state.get("used"):
            self.state["used"] = []
            questions = self.pick_questions(count)
        for q in questions:
            options = [q["answer"], *q["wrong"]]
            self.rng.shuffle(options)
            sent = self.api("sendPoll", chat_id=self.chat, question=q["q"], type="quiz", is_anonymous=False,
                            options=[{"text": o} for o in options], correct_option_ids=[options.index(q["answer"])],
                            explanation=q.get("why", "")[:200])
            self.state.setdefault("polls", {})[sent["poll"]["id"]] = {"q": q["id"], "options": options,
                                                                      "at": stamp(self.world.now)}
            self.state["used"] = [*self.state.get("used", []), q["id"]][-60:]
        self.interactive = self.interactive or bool(questions)
        return len(questions)

    def run_queue(self) -> None:
        """Poruke koje je Claude pripremio pri planiranju."""
        done = self.state.get("queue_done", [])
        rows = read_json(self.world.data.root / "data" / "telegram" / "queue.json", [])
        for item in rows:
            at = datetime.fromisoformat(item["at"])
            at = at if at.tzinfo else at.replace(tzinfo=self.world.data.tz)
            if item["id"] in done or not at <= self.world.now < at + timedelta(hours=12):
                continue
            done = self.state["queue_done"] = [*done, item["id"]][-100:]
            if "text" in item:
                self.say(item["text"])
                self.interactive = True
            elif "ask" in item:
                self.ask_personal(item["ask"])
            else:
                self.send_quiz(1, [self.world.content.questions[item["quiz"]]])

    # jedan prolaz -------------------------------------------------------------------
    def tidy(self) -> None:
        old = self.world.now - timedelta(days=3)
        if self.state.get("polls"):
            self.state["polls"] = {k: v for k, v in self.state["polls"].items() if parse_at(v["at"]) > old}
        if self.state.get("ask") and parse_at(self.state["ask"]["at"]) < self.world.now - timedelta(days=1):
            del self.state["ask"]

    def tick(self, wait: int = REPLY_SECONDS) -> bool:
        """Vraća True ako se nešto u repou promijenilo."""
        offset = self.drain(None, 0)
        self.save_answers()
        if self.chat is not None:
            try:
                self.run_schedule()
            except RuntimeError as e:
                print("raspored prekinut:", e)
                self.failed = True
            deadline = time.monotonic() + wait
            while self.interactive and (left := deadline - time.monotonic()) > 1:
                offset = self.drain(offset, min(25, int(left)))
            self.save_answers()
        self.tidy()
        if json.dumps(self.state, sort_keys=True) != self.before:
            write_json(self.state_path, self.state)
            self.wrote = True
        if offset is not None:
            self.api("getUpdates", offset=offset, timeout=0, limit=1)      # potvrdi obrađeno
        return self.wrote

    def drain(self, offset: int | None, wait: int) -> int | None:
        params = {"timeout": wait, "allowed_updates": ["message", "poll_answer", "callback_query"]}
        if offset is not None:
            params["offset"] = offset
        for update in self.api("getUpdates", wait=wait, **params):
            offset = update["update_id"] + 1
            try:
                self.handle(update)
            except Exception as e:      # jedna čudna poruka ne smije zaustaviti ostale
                print("preskočena poruka:", type(e).__name__)
        return offset


def main() -> int:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN nije postavljen, bot miruje.")
        return 0
    override = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    bot = Bot(Api(token, os.environ.get("TELEGRAM_API", "https://api.telegram.org")), World(now=datetime.now(timezone.utc)),
              token, int(override) if override else None, os.environ.get("GTX_REPO_PRIVATE") == "true")
    changed = bot.tick(int(os.environ.get("GTX_BOT_WAIT", REPLY_SECONDS)))
    print("bot je prošao;", "ima promjena" if changed else "bez promjena")
    return 1 if bot.failed else 0
