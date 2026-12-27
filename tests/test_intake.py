import json

from helpers import CONTENT, START, Case, timedelta, unittest
from gtxlib import check, intake
from gtxlib.store import stamp

NOW = START + timedelta(hours=1)
RAW = {"v": 1, "id": "20261228T090000-ab12", "at": "2026-12-28T09:00:00Z", "kind": "practice",
       "ref": "practice:a1.grammar.be", "minutes": 4,
       "r": [["a1.grammar.be.01", 1], ["a1.grammar.be.02", 0, "are"], ["a1.grammar.be.04", 1]]}


class FakeGitHub:
    def __init__(self, issues):
        self.issues, self.calls = issues, []

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))
        return self.issues if method == "GET" else None


def issue(number, body, login="bagi002", title="[gtx] rezultat"):
    return {"number": number, "title": title, "user": {"login": login}, "body": body}


class Intake(Case):
    def test_site_result_becomes_evidence(self):
        added, _ = intake.take(CONTENT, self.data, [RAW], NOW)
        e = added[0]
        self.assertEqual(e["evidence"], [{"comp": "a1.grammar.be", "correct": 1, "total": 2, "options": 4},
                                         {"comp": "a1.grammar.be", "correct": 1, "total": 1}])
        self.assertEqual(e["mistakes"][0]["right"], "is")
        self.assertEqual(check.run(self.data, NOW), [])

    def test_same_event_only_once(self):
        intake.take(CONTENT, self.data, [RAW], NOW)
        self.assertEqual(intake.take(CONTENT, self.data, [RAW], NOW), ([], 1))

    def test_bad_input_writes_nothing(self):
        bad = [{**RAW, "r": [["nema.toga", 1]]}, {**RAW, "id": "../../x"}, {**RAW, "kind": "hack"},
               {**RAW, "at": "2030-01-01T00:00:00Z"}, {**RAW, "ref": "lesson:nema"}, {**RAW, "minutes": 9999}, "tekst", {}]
        for row in bad:
            with self.assertRaises(intake.Bad, msg=row):
                intake.take(CONTENT, self.data, [{**RAW, "id": "20261228T090000-ffff"}, row], NOW)
        self.assertEqual(self.data.events(), [])

    def test_unknown_fields_are_dropped(self):
        raw = {"id": "20261228T090000-ab13", "at": stamp(START), "source": "agent", "kind": "conversation",
               "minutes": 10, "evidence": [{"comp": "a1.speaking.introduce", "correct": 6, "total": 10}],
               "email": "tajna@primjer.ba"}
        self.assertNotIn("email", intake.take(CONTENT, self.data, [raw], NOW)[0][0])

    def test_exam_gets_its_group(self):
        raw = {**RAW, "kind": "exam", "ref": "exam:a1.grammar"}
        self.assertEqual(intake.take(CONTENT, self.data, [raw], NOW)[0][0]["group"], "a1.grammar")

    def test_word_practice_and_word_exam(self):
        row = [["w:mother:type", 1], ["w:father:mc", 0, "brother"]]
        practice = intake.take(CONTENT, self.data, [{**RAW, "kind": "words", "ref": "words", "r": row}], NOW)[0][0]
        self.assertNotIn("evidence", practice)
        self.assertEqual(practice["words"], [["mother", 1, "type"], ["father", 0, "mc"]])
        exam = {**RAW, "id": "20261228T090000-ab14", "kind": "exam", "ref": "exam:a1.vocabulary", "r": row}
        self.assertEqual(len(intake.take(CONTENT, self.data, [exam], NOW)[0][0]["evidence"]), 2)

    def test_only_owner_issues_count(self):
        body = "Rezultat\n```json\n" + json.dumps({"events": [RAW]}) + "\n```"
        github = FakeGitHub([issue(1, body, login="neko"), issue(2, body), issue(3, "{}", title="Drugo"), issue(4, "nije json")])
        report = intake.ingest_issues(CONTENT, self.data, github, "Bagi002", NOW)
        self.assertEqual([(r["issue"], r["ok"]) for r in report], [(2, True), (4, False)])
        intake.close_issues(github, report, "Stanje")
        touched = {p for m, p, _ in github.calls if m == "PATCH"}
        self.assertEqual(touched, {"/issues/2", "/issues/4"})


if __name__ == "__main__":
    unittest.main()
