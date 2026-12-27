from helpers import CONTENT, Case, unittest
from gtxlib.model import PROVEN

BE = "a1.grammar.be"


class Model(Case):
    def status(self, comp=BE, day=0):
        w = self.world(day, 1)
        return w.learner.comp_status(comp, w.now)

    def test_nothing_is_known_at_the_start(self):
        w = self.world()
        self.assertEqual(w.snapshot["points"], 0)
        self.assertTrue(all(s["reached"] is None and s["points"] == 0 for s in w.snapshot["skills"].values()))
        self.assertEqual({w.learner.comp_status(c, w.now) for c in CONTENT.comps}, {"new"})

    def test_one_lucky_answer_proves_nothing(self):
        self.event(evidence=self.answers(BE, 1, 1))
        self.assertEqual(self.status(), "active")

    def test_solid_result_proves(self):
        self.event(evidence=self.answers(BE, 10, 10))
        self.assertEqual(self.status(), "proven")

    def test_guessing_counts_as_zero(self):
        self.event(evidence=self.answers(BE, 5, 20, options=4))
        w = self.world(0, 1)
        self.assertEqual(w.learner.mastery(BE, w.now), 0)

    def test_right_after_a_lesson_is_not_enough(self):
        self.event(kind="lesson", evidence=self.answers(BE, 8, 8))
        self.assertEqual(self.status(), "active")

    def test_bad_start_can_be_fixed(self):
        self.event(0, evidence=self.answers(BE, 3, 10))
        self.event(1, evidence=self.answers(BE, 10, 10))
        self.assertEqual(self.status(day=1), "active")
        self.event(2, evidence=self.answers(BE, 10, 10))
        self.assertEqual(self.status(day=2), "proven")

    def test_knowledge_fades_without_practice(self):
        self.event(evidence=self.answers(BE, 10, 10))
        self.assertEqual(self.status(day=30), "proven")
        self.assertEqual(self.status(day=70), "stale")

    def test_exam_proves_whole_block_except_what_was_missed(self):
        comps = CONTENT.group("A1", "grammar")
        evidence = [{"comp": c, "correct": 2, "total": 2, "options": 4} for c in comps]
        evidence[3]["correct"] = 0
        self.event(kind="exam", ref="exam:a1.grammar", group="a1.grammar", evidence=evidence)
        w = self.world(0, 1)
        self.assertEqual(w.learner.comp_status(comps[3], w.now), "active")
        self.assertEqual(w.snapshot["skills"]["grammar"]["reached"], "A1")
        self.assertEqual(w.snapshot["skills"]["grammar"]["working"], "A2")

    def test_failed_exam_proves_nothing(self):
        comps = CONTENT.group("A1", "grammar")
        self.event(kind="exam", ref="exam:a1.grammar", group="a1.grammar",
                   evidence=[{"comp": c, "correct": 1, "total": 2, "options": 4} for c in comps])
        w = self.world(0, 1)
        self.assertFalse([c for c in comps if w.learner.comp_status(c, w.now) == "proven"])

    def test_words_need_spaced_repetition(self):
        self.event(0, kind="words", words=[["mother", 1, "mc"], ["father", 1, "type"], ["sister", 0, "type"]])
        words = self.world(0, 1).learner.words
        self.assertEqual([words[w]["streak"] for w in ("mother", "father", "sister")], [2, 3, 0])
        self.event(0, 1, kind="words", words=[["mother", 1, "mc"]])
        self.assertEqual(self.world(0, 2).learner.words["mother"]["streak"], 2, "isti dan se ne računa ponovo")
        self.event(4, kind="words", words=[["mother", 1, "mc"]])
        self.assertEqual(self.world(4, 1).learner.words["mother"]["streak"], 3)
        self.assertEqual(self.world(1).learner.due_words(self.world(1).today), ["sister"])

    def test_topic_is_proven_by_known_words(self):
        ids = CONTENT.words_by_comp["a1.vocabulary.people"]
        self.event(kind="words", words=[[w, 1, "type"] for w in ids[:-3]])
        w = self.world(0, 1)
        self.assertGreaterEqual(w.learner.mastery("a1.vocabulary.people", w.now), PROVEN - 1e-9)
        self.assertEqual(w.learner.comp_status("a1.vocabulary.people", w.now), "proven")

    def test_history_has_one_row_per_day(self):
        self.event(0, evidence=self.answers(BE, 10, 10))
        self.assertEqual([h["date"] for h in self.world(3).history],
                         ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31"])


if __name__ == "__main__":
    unittest.main()
