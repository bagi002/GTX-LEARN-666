import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import * as core from "../site/js/core.js";

const out = join(mkdtempSync(join(tmpdir(), "gtx-")), "dist");
execFileSync("python3", [new URL("../tools/gtx.py", import.meta.url).pathname, "build", "--out", out]);
const content = JSON.parse(readFileSync(join(out, "content.json")));
const real = JSON.parse(readFileSync(join(out, "state.json")));
// prazno stanje, da testovi ne zavise od stvarnog napretka
const state = { ...real, done_refs: [], comps: real.comps.map((c) => ({ ...c, status: "new" })),
  skills: real.skills.map((s) => ({ ...s, working: "A1" })), words: { due: [], state: {} } };
const build = core.makeBuilder(content, state);

test("isti odgovor u raznim oblicima", () => {
  const q = { type: "type", accept: ["is not"] };
  for (const a of ["isn't", "Isn’t", " is  not ", "is not."]) assert.ok(core.grade(q, a), a);
  assert.ok(!core.grade(q, "not is"));
  assert.ok(!core.grade(q, ""));
  assert.ok(core.grade({ type: "type", accept: ["can't"] }, "cannot"));
  assert.ok(core.grade({ type: "type", accept: ["9:45", "9.45"] }, "9.45"));
  assert.ok(!core.grade({ type: "type", accept: ["9:45"] }, "9:54"));
});

test("svako pitanje prihvata svoj tačan odgovor i odbija pogrešne", () => {
  for (const q of content.questions) {
    for (const a of core.rightAnswers(q)) assert.ok(core.grade(q, a), q.id);
    for (const w of q.wrong ?? []) assert.ok(!core.grade(q, w), `${q.id}: ${w}`);
  }
});

test("svaka riječ ima prazninu u rečenici i četiri različita odgovora", () => {
  for (const w of content.words) {
    const q = core.wordQuestion(w, "mc", content.words);
    assert.ok(q.q.includes("___"), w.id);
    assert.equal(new Set([q.answer, ...q.wrong].map(core.normal)).size, 4, w.id);
  }
});

test("greška u kucanju nije isto što i druga riječ", () => {
  assert.ok(core.nearMiss("mother", "mothr"));
  assert.ok(core.nearMiss("mother", "mohter"));
  assert.ok(core.nearMiss("mother", "mothher"));
  assert.ok(!core.nearMiss("mother", "father"));
  assert.ok(!core.nearMiss("mother", "mother"));
  assert.ok(!core.nearMiss("hot", "hat"));
});

test("izgovor se ocjenjuje po riječima koje su prepoznate", () => {
  assert.equal(core.sayScore("She works in a big hospital.", "she works in a big hospital"), 1);
  assert.ok(core.sayScore("She works in a big hospital.", "she walks in the pig hospital") < 0.8);
  assert.equal(core.sayScore("Where is it?", ""), 0);
});

test("početni test pokriva četiri vještine na svakom nivou", () => {
  for (const level of core.LEVELS) {
    const block = build.placementBlock(level);
    const skills = new Set(block.map((q) => q.comp.split(".")[1]));
    assert.deepEqual([...skills].sort(), ["grammar", "listening", "reading", "vocabulary"], level);
    assert.ok(block.length >= 18 && block.length <= 24, `${level}: ${block.length}`);
    assert.equal(new Set(block.map((q) => q.id)).size, block.length);
  }
  const deaf = core.makeBuilder(content, state, { canHear: false }).placementBlock("A1");
  assert.ok(!deaf.some((q) => q.comp.includes("listening")));
});

test("ispit pokriva svaku stavku bloka", () => {
  for (const level of core.LEVELS) {
    for (const skill of ["grammar", "vocabulary", "reading", "listening"]) {
      const all = state.comps.filter((c) => c.level === level && c.skill === skill).map((c) => c.id);
      const got = new Set(build.exam(level, skill).map((q) => q.comp));
      assert.deepEqual([...got].sort(), all.sort(), `${level} ${skill}`);
    }
  }
});

test("svaki zadatak iz plana može da se otvori na sajtu", () => {
  for (const day of real.plan) {
    for (const t of day.tasks.filter((x) => x.where === "site")) {
      const s = build.forRef(t.ref);
      assert.ok(s && (s.blocks || s.questions.length), t.ref);
    }
  }
  assert.equal(build.forRef("agent:a1.speaking.daily"), null);
});

test("rezultat stane u link ka GitHubu", () => {
  const answers = build.placementBlock("A1").concat(build.placementBlock("A2")).map((q, i) => ({ q, ok: i % 2, given: "neki odgovor" }));
  const payload = core.resultPayload({ ref: "placement", kind: "test", minutes: 20, answers });
  assert.match(payload.id, /^\d{8}T\d{6}-[0-9a-f]{4}$/);
  const link = core.issueUrl("a/b", [payload]);
  assert.ok(link.short, String(link.url.length));
  assert.deepEqual(JSON.parse(link.body.match(/```json\n(.*)\n```/)[1]).events, [payload]);
});
