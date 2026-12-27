// Čista logika bez stranice: ocjenjivanje odgovora i sastavljanje testova. Pokriveno sa tests/core.test.mjs.

export const LEVELS = ["A1", "A2", "B1", "B2"];
export const PLACEMENT_PASS = 0.6;

const SHORT = [
  [/\bwon't\b/g, "will not"], [/\bcan't\b/g, "can not"], [/\bcannot\b/g, "can not"], [/\bshan't\b/g, "shall not"],
  [/n't\b/g, " not"], [/'m\b/g, " am"], [/'re\b/g, " are"], [/'ll\b/g, " will"], [/'ve\b/g, " have"],
];

export function normal(text) {
  let t = String(text).toLowerCase().replace(/[’‘`´]/g, "'");
  for (const [from, to] of SHORT) t = t.replace(from, to);
  return t.replace(/[.,!?;:"“”„()]/g, (c, i, s) => (/\d/.test(s[i - 1] ?? "") && /\d/.test(s[i + 1] ?? "") ? c : " "))
    .replace(/[\s-]+/g, " ").trim();
}

export function rightAnswers(q) {
  return q.accept ?? [q.answer ?? q.q];
}

export function grade(q, given) {
  if (q.type === "say") return sayScore(q.q, given) >= 0.8;
  const g = normal(given);
  return g !== "" && rightAnswers(q).some((a) => normal(a) === g);
}

// Udio riječi iz rečenice koje je preglednik čuo, istim redom.
export function sayScore(target, heard) {
  const a = normal(target).split(" "), b = normal(heard).split(" ");
  const row = new Array(b.length + 1).fill(0);
  for (const x of a) {
    let corner = 0;
    b.forEach((y, j) => {
      const up = row[j + 1];
      row[j + 1] = x === y ? corner + 1 : Math.max(up, row[j]);
      corner = up;
    });
  }
  return a.length ? row[b.length] / a.length : 0;
}

export function nearMiss(target, given) {
  const a = normal(target), b = normal(given);
  if (a.length < 4 || a === b || Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  const swapped = a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2);
  return swapped || a.slice(i + 1) === b.slice(i + 1) || a.slice(i) === b.slice(i + 1) || a.slice(i + 1) === b.slice(i);
}

export function shuffle(list, rng = Math.random) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

const inGroup = (comp, level, skill) => comp.startsWith(`${level.toLowerCase()}.${skill}.`);

export function wordQuestion(word, how, words, rng = Math.random) {
  const gap = word.ex.replace(new RegExp(`(?<!\\w)${word.en.replace(/[^\w\s]/g, "\\$&")}(?!\\w)`, "i"), "___");
  const q = { id: `w:${word.id}:${how}`, comp: word.comp, type: how, word, hint: word.bs, q: gap, why: word.ex };
  if (how === "type") return { ...q, accept: [word.en] };
  // slične riječi iz iste teme, ali nikad dvije sa istim prevodom
  const others = shuffle(words.filter((w) => w.comp === word.comp && w.id !== word.id && w.bs !== word.bs), rng);
  return { ...q, answer: word.en, wrong: others.slice(0, 3).map((w) => w.en) };
}

// Ravnomjerno uzima po jedno iz svake grupe dok ne skupi dovoljno.
export function spread(items, key, count, rng = Math.random) {
  const groups = new Map();
  for (const x of shuffle(items, rng)) groups.set(key(x), [...(groups.get(key(x)) ?? []), x]);
  const queues = shuffle([...groups.values()], rng), out = [];
  while (out.length < count && queues.some((q) => q.length)) {
    for (const q of queues) if (q.length && out.length < count) out.push(q.shift());
  }
  return out;
}

export function makeBuilder(content, state, { canHear = true, rng = Math.random } = {}) {
  const { questions, words, texts } = content;
  const comps = new Map(state.comps.map((c) => [c.id, c]));
  const free = questions.filter((q) => !q.text && q.type !== "say");
  const ofText = (t) => questions.filter((q) => q.id.startsWith(`${t.id}.q`)).map((q) => ({ ...q, text: t }));
  const textsOf = (level, kind) => texts.filter((t) => t.kind === kind && inGroup(t.comp, level, kind));
  const undone = (t) => !state.done_refs.includes(`text:${t.id}`);

  const pickText = (list) => {
    const mixed = shuffle(list, rng);
    return mixed.find(undone) ?? mixed[0];
  };
  const wordSet = (level, count) =>
    spread(words.filter((w) => inGroup(w.comp, level, "vocabulary")), (w) => w.comp, count, rng)
      .map((w, i) => wordQuestion(w, i % 2 ? "mc" : "type", words, rng));

  function placementBlock(level) {
    const grammar = spread(free.filter((q) => inGroup(q.comp, level, "grammar")), (q) => q.comp, 6, rng);
    const block = [...grammar, ...wordSet(level, 5)];
    for (const kind of canHear ? ["reading", "listening"] : ["reading"]) {
      const t = pickText(textsOf(level, kind));
      if (t) block.push(...ofText(t));
    }
    return block;
  }

  function exam(level, skill) {
    if (skill === "grammar") return spread(free.filter((q) => inGroup(q.comp, level, skill)), (q) => q.comp, 20, rng);
    if (skill === "vocabulary") return wordSet(level, 20);
    const list = textsOf(level, skill);
    const byComp = [...new Set(list.map((t) => t.comp))];
    return byComp.flatMap((c) => ofText(pickText(list.filter((t) => t.comp === c))));
  }

  function practice(comp, count = 10) {
    const [level, skill, slug] = comp.split(".");
    if (slug === "pronunciation") return shuffle(questions.filter((q) => q.comp === comp && q.type === "say"), rng).slice(0, 6);
    if (skill === "vocabulary") {
      return shuffle(words.filter((w) => w.comp === comp), rng).slice(0, 12).map((w) => wordQuestion(w, "type", words, rng));
    }
    if (skill === "reading" || skill === "listening") {
      const list = textsOf(level, skill).filter((t) => t.comp === comp);
      return list.length ? ofText(pickText(list)) : [];
    }
    return shuffle(free.filter((q) => q.comp === comp), rng).slice(0, count);
  }

  function dailyWords(fresh = 8, review = 15) {
    const byId = new Map(words.map((w) => [w.id, w]));
    const due = state.words.due.slice(0, review).map((id) => byId.get(id)).filter(Boolean);
    const level = state.skills.find((s) => s.id === "vocabulary").working;
    const next = words.filter((w) => inGroup(w.comp, level, "vocabulary") && !state.words.state[w.id]
      && comps.get(w.comp)?.status !== "proven").slice(0, fresh);
    return [...shuffle(due, rng), ...next].map((w) => wordQuestion(w, "type", words, rng));
  }

  // Vraća opis vježbe za oznaku iz plana, ili null ako se ne radi na sajtu.
  function forRef(ref) {
    const [head, tail] = [ref.split(":")[0], ref.slice(ref.indexOf(":") + 1)];
    if (ref === "placement") return { kind: "test", quiet: true, blocks: LEVELS.map((l) => ({ level: l, make: () => placementBlock(l) })) };
    if (ref === "words") return { kind: "words", questions: dailyWords() };
    if (head === "exam") {
      const [level, skill] = tail.split(".");
      return { kind: "exam", quiet: true, questions: exam(level.toUpperCase(), skill) };
    }
    if (head === "lesson") return { kind: "lesson", questions: practice(tail, 6) };
    if (head === "practice") return { kind: tail.includes(".vocabulary.") ? "words" : "practice", questions: practice(tail) };
    if (head === "text") {
      const t = texts.find((x) => x.id === tail);
      return t ? { kind: t.kind, questions: ofText(t) } : null;
    }
    return null;
  }
  return { forRef, placementBlock, exam, practice, dailyWords };
}

export function newId(at = new Date(), rng = Math.random) {
  const stamp = at.toISOString().slice(0, 19).replace(/[-:]/g, "");
  return `${stamp}-${Math.floor(rng() * 0x10000).toString(16).padStart(4, "0")}`;
}

export function resultPayload({ ref, kind, task, minutes, answers }, at = new Date()) {
  return {
    v: 1, id: newId(at), at: at.toISOString().slice(0, 19) + "Z", kind, ref, ...(task ? { task } : {}), minutes,
    r: answers.map(({ q, ok, given }) => (ok || !given ? [q.id, ok ? 1 : 0] : [q.id, 0, String(given).slice(0, 120)])),
  };
}

export const URL_LIMIT = 7000;

export function issueUrl(repo, events) {
  const body = "Rezultat sa sajta. Samo potvrdi slanje, ostalo se radi automatski.\n\n```json\n" + JSON.stringify({ events }) + "\n```\n";
  const title = `[gtx] ${events.length === 1 ? events[0].ref ?? events[0].kind : `${events.length} rezultata`}`;
  const base = `https://github.com/${repo}/issues/new`;
  const url = `${base}?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
  return { url, short: url.length <= URL_LIMIT, body, fallback: `${base}?title=${encodeURIComponent(title)}` };
}
