from helpers import CONTENT, Case, unittest


class Pace(Case):
    def code(self, day, hours=0):
        return self.world(day, hours).pace["code"]

    def test_before_and_on_first_day(self):
        self.assertEqual(self.code(-1), "waiting")
        self.assertEqual(self.code(0), "first")

    def test_behind_after_missed_days(self):
        w = self.world(3)
        self.assertEqual(w.pace["code"], "behind")
        self.assertEqual(w.pace["debt_minutes"], 90)

    def test_on_track(self):
        for day in range(4):
            self.event(day, minutes=28)
        self.assertEqual(self.code(4), "on")

    def test_work_without_progress_is_named(self):
        for day in (0, 1, 2, 3, 4, 5, 7, 8, 9, 10):
            self.event(day, minutes=30)
        self.assertEqual(self.code(11), "stuck")

    def test_pause_and_rest_days_are_not_debt(self):
        self.event(0, minutes=30)
        self.event(1, kind="pause", **{"from": "2026-12-29", "to": "2027-01-02"})
        self.assertEqual(self.code(2), "paused")
        self.assertEqual(self.world(7).pace["debt_minutes"], 0)       # pauza do subote, nedjelja odmor

    def test_resume_ends_pause_early(self):
        self.event(0, kind="pause", **{"from": "2026-12-28", "to": "2027-01-10"})
        self.event(2, kind="resume", **{"from": "2026-12-30"})
        self.assertEqual(self.world(4).pace["expected_minutes"], 60)

    def test_streak_survives_rest_day(self):
        for day in (4, 5, 7):
            self.event(day, minutes=20)
        self.assertEqual(self.world(7, 1).pace["streak"], 3)


class Plan(Case):
    def refs(self, w, day):
        return [t["ref"] for t in w.plans[day]["tasks"]]

    def test_first_day_finds_out_where_i_am(self):
        w = self.world(-1)
        w.replan()
        self.assertEqual(self.refs(w, "2026-12-28"), ["placement", "agent:a1.speaking.introduce"])
        self.assertEqual(len(w.plans), 4)

    def test_no_repeats_and_within_budget(self):
        w = self.world(-1)
        w.replan()
        refs = [t["ref"] for p in w.plans.values() for t in p["tasks"] if t["ref"] != "words"]
        self.assertEqual(len(refs), len(set(refs)))
        for p in w.plans.values():
            self.assertLessEqual(sum(t["minutes"] for t in p["tasks"]), 35)

    def test_good_placement_leads_to_exams_not_lessons(self):
        self.world(-1).replan()
        rows = [{"comp": c, "correct": 1, "total": 1, "options": 4} for c in CONTENT.group("A1", "grammar")[:6]]
        self.event(0, kind="test", ref="placement", minutes=15, evidence=rows)
        w = self.world(0, 1)
        w.replan()
        self.assertIn("exam:a1.grammar", self.refs(w, "2026-12-29"))
        self.assertEqual(self.refs(w, "2026-12-28")[0], "placement", "današnji dan ostaje kakav je bio")

    def test_claude_days_are_kept(self):
        plan = {"date": "2026-12-29", "by": "claude", "focus": "Moj izbor", "tasks": [
            {"id": "2026-12-29-1", "ref": "words", "title": "Riječi", "minutes": 10, "where": "site", "why": "x"}]}
        self.data.save_plan(plan)
        w = self.world(0)
        w.replan()
        self.assertEqual(w.plans["2026-12-29"], plan)

    def test_task_done_early_or_late(self):
        self.world(-1).replan()
        self.event(-1, kind="test", ref="placement", minutes=10)
        w = self.world(0)
        self.assertIn("2026-12-28-1", w.done)
        self.event(2, kind="conversation", ref="agent:a1.speaking.introduce", minutes=10)
        self.assertIn("2026-12-28-2", self.world(2, 1).done)

    def test_missed_task_shows_as_late_once(self):
        self.world(-1).replan()
        w = self.world(1)
        w.replan()
        todo = [t["ref"] for t in w.todo()]
        self.assertEqual(todo.count("placement"), 1)

    def test_rest_day(self):
        w = self.world(5)
        w.replan()
        self.assertEqual(w.plans["2027-01-03"]["tasks"], [])
        self.assertEqual(w.plans["2027-01-03"]["focus"], "Odmor")

    def test_months_of_automatic_plans_stay_valid(self):
        """Prođi 120 dana radeći sve po planu, da planer nigdje ne zapne."""
        from gtxlib.check import check_plan
        for day in range(120):
            w = self.world(day)
            w.replan()
            plan = w.plans[w.today.isoformat()]
            self.assertEqual(check_plan(CONTENT, plan["date"], plan), [])
            self.assertEqual(bool(plan["tasks"]), w.today.weekday() != 6, plan["date"])
            for i, t in enumerate(plan["tasks"]):
                comp = t["ref"].split(":")[-1]
                if t["ref"].startswith("text:"):
                    comp = comp.rsplit(".", 1)[0]
                fields = {}
                if t["ref"].startswith("exam:"):
                    level, skill = comp.split(".")
                    fields = {"group": comp, "evidence": [{"comp": c, "correct": 3, "total": 3} for c in CONTENT.group(level.upper(), skill)]}
                elif comp in CONTENT.comps:
                    fields = {"evidence": self.answers(comp, 9, 10)}
                self.event(day, 0.1 * (i + 1), kind="lesson" if t["ref"].startswith("lesson") else "practice",
                           ref=t["ref"], minutes=t["minutes"], **fields)
        self.assertGreater(w.snapshot["points"], 60)


if __name__ == "__main__":
    unittest.main()
