import json
import random

from helpers import CONTENT, START, Case, World, timedelta, unittest
from gtxlib.bot import Bot, seal, unseal

TOKEN, ME = "123:tajni-token", 555001


class FakeApi:
    def __init__(self, *batches):
        self.batches, self.sent, self.n = list(batches), [], 0

    def __call__(self, method, wait=0, **params):
        if method == "getUpdates":
            return self.batches.pop(0) if self.batches and "limit" not in params else []
        self.sent.append((method, params))
        self.n += 1
        return {"poll": {"id": f"poll{self.n}"}}

    @property
    def texts(self):
        return [p.get("text") or p.get("question") for _, p in self.sent]


def message(text, chat=ME, uid=1):
    return {"update_id": uid, "message": {"chat": {"id": chat, "type": "private"}, "text": text}}


class BotTest(Case):
    def bot(self, *batches, day=0, hours=0, linked=True, **kw):
        path = self.root / "data" / "telegram" / "state.json"
        if linked and not path.exists():
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps({"owner": seal(TOKEN, ME)}))
        api = FakeApi(*batches)
        b = Bot(api, World(self.data, CONTENT, START + timedelta(days=day, hours=hours)), TOKEN,
                rng=random.Random(1), **kw)
        b.wrote_repo = b.tick(wait=0)
        return b, api

    def all_files(self):
        return "".join(p.read_text() for p in (self.root / "data").rglob("*.json"))

    def test_seal(self):
        self.assertEqual(unseal(TOKEN, seal(TOKEN, ME)), ME)
        self.assertIsNone(unseal("drugi", seal(TOKEN, ME)))
        self.assertIsNone(unseal(TOKEN, "smeće"))

    def test_first_start_links_and_hides_the_id(self):
        _, api = self.bot([message("/start")], linked=False, hours=5)
        self.assertIn("Povezani smo", api.texts[0])
        self.assertNotIn(str(ME), self.all_files())
        self.assertEqual(self.bot(hours=5)[0].chat, ME)

    def test_strangers_are_ignored(self):
        _, api = self.bot([message("/status", chat=999)], hours=9.6 - 0.5 + 3)
        self.assertEqual([p for _, p in api.sent if p.get("chat_id") != ME], [])
        self.assertEqual(len(self.data.events()), 0)

    def test_quiet_without_changes(self):
        b, api = self.bot(day=-1, hours=0)
        self.assertEqual(api.sent, [])
        self.assertFalse(b.wrote_repo)

    def test_morning_once(self):
        self.world(-1).replan()
        _, api = self.bot(hours=-1)
        self.assertEqual(len(api.sent), 1)
        self.assertIn("Početni test", api.texts[0])
        self.assertEqual(self.bot(hours=-0.5)[1].sent, [])

    def test_reminder_only_when_nothing_done(self):
        self.world(-1).replan()
        _, api = self.bot(hours=9)
        self.assertIn("Dan još nije upisan", api.texts[0])
        self.event(1, 0, minutes=10)
        self.world(1).replan()
        self.assertFalse([t for t in self.bot(day=1, hours=9)[1].texts if "nije upisan" in t])

    def test_quiz_goes_out_and_comes_back(self):
        self.world(-1).replan()
        self.event(0, 1, kind="lesson", ref="lesson:a1.grammar.be", minutes=10, evidence=self.answers("a1.grammar.be", 3, 6))
        _, api = self.bot(hours=4)
        polls = [p for m, p in api.sent if m == "sendPoll"]
        self.assertEqual(len(polls), 3)
        self.assertFalse(polls[0]["is_anonymous"])
        self.assertTrue(polls[0]["question"] in [CONTENT.questions[q]["q"] for q in CONTENT.by_comp["a1.grammar.be"]])
        answers = [{"update_id": i, "poll_answer": {"poll_id": f"poll{i + 1}", "user": {"id": ME},
                                                    "option_ids": [p["correct_option_ids"][0] if i else
                                                                   (p["correct_option_ids"][0] + 1) % 4]}}
                   for i, p in enumerate(polls)]
        self.bot(answers, hours=4.5)
        quiz = self.data.events()[-1]
        self.assertEqual((quiz["kind"], sum(e["correct"] for e in quiz["evidence"]), len(quiz["mistakes"])), ("quiz", 2, 1))

    def test_text_is_not_stored_by_default(self):
        self.bot([message("My secret is that I hate Mondays")], hours=4)
        self.assertEqual(self.data.events()[0]["kind"], "checkin")
        self.assertNotIn("secret", self.all_files())

    def test_text_is_stored_with_consent_or_private_repo(self):
        self.bot([message("/cuvaj da"), message("I has two cats", uid=2)], hours=4)
        self.assertIn("I has two cats", self.data.events()[0]["note"])
        self.bot([message("/cuvaj ne", uid=3), message("nešto lično", uid=4)], hours=4.2)
        self.assertNotIn("note", self.data.events()[-1])
        self.bot([message("privatni repo", uid=5)], hours=4.4, private_repo=True)
        self.assertIn("privatni repo", self.data.events()[-1]["note"])

    def test_personal_question_in_the_evening(self):
        self.world(0).replan()
        self.event(1, 0, minutes=10)
        _, api = self.bot(day=1, hours=10.6)
        self.assertTrue([t for t in api.texts if "Odgovori na engleskom" in t])

    def test_pause_silences_and_resume_wakes(self):
        self.world(-1).replan()
        self.bot([message("/pauza 3")], hours=1)
        self.assertEqual(self.bot(day=1, hours=-1)[1].sent, [])
        self.assertIn("Nastavljamo", self.bot([message("/nastavi")], day=1, hours=0)[1].texts[0])

    def test_log_minutes_and_bad_input(self):
        _, api = self.bot([message("/upisi 20 podcast"), message("/upisi puno", uid=2)], hours=4)
        self.assertEqual(self.data.events()[0]["minutes"], 20)
        self.assertIn("Napiši ovako", api.texts[1])

    def test_buttons_fit_the_time(self):
        self.world(-1).replan()
        press = {"update_id": 1, "callback_query": {"id": "q", "from": {"id": ME}, "data": "time:10"}}
        _, api = self.bot([press], hours=4)
        self.assertIn("Predstavljanje", api.sent[1][1]["text"])

    def test_claude_queue(self):
        path = self.root / "data" / "telegram" / "queue.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps([{"id": "q1", "at": "2026-12-28T14:00", "text": "Poruka od Claudea"}]))
        self.assertEqual(self.bot(hours=3)[1].sent, [])
        self.assertEqual(self.bot(hours=4.1)[1].texts, ["Poruka od Claudea"])
        self.assertEqual(self.bot(hours=4.5)[1].sent, [])

    def test_long_silence_is_not_nagging(self):
        self.world(-1).replan()
        self.event(0, minutes=10)
        total = 0
        for day in range(9, 16):
            self.world(day).replan()
            for hour in range(-2, 13):
                total += len(self.bot(day=day, hours=hour)[1].sent)
        self.assertLessEqual(total, 3)

    def test_failed_send_is_not_repeated(self):
        self.world(-1).replan()

        class Broken(FakeApi):
            def __call__(self, method, wait=0, **params):
                if method == "sendMessage":
                    raise RuntimeError("Telegram sendMessage: 403")
                return super().__call__(method, wait, **params)
        self.bot(hours=-3)
        b = Bot(Broken(), World(self.data, CONTENT, START - timedelta(hours=1)), TOKEN)
        self.assertTrue(b.tick(wait=0))
        self.assertTrue(b.failed)
        self.assertEqual(self.bot(hours=-0.5)[1].sent, [])


if __name__ == "__main__":
    unittest.main()
