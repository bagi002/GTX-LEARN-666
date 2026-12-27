import { h, dayName, shortDate, monthYear, many } from "./dom.js";
import { LEVELS, issueUrl, makeBuilder, newId, resultPayload, rightAnswers } from "./core.js";
import { pointsChart, trail } from "./charts.js";
import { runSession, scoreLine } from "./runner.js";
import * as outbox from "./outbox.js";
import * as speech from "./speech.js";

const main = document.getElementById("main"), bar = document.getElementById("outbox");
let state, content;

const load = async (name) => {
  const r = await fetch(`${name}.json`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${name}: ${r.status}`);
  return r.json();
};
const needContent = async () => (content ??= await load("content"));
const skillName = (id) => state.skills_meta.find((s) => s.id === id).name;
const comp = (id) => state.comps.find((c) => c.id === id);
const num = (x) => String(Math.round(x));
const signed = (x) => { const r = Math.round(x); return `${r > 0 ? "+" : r < 0 ? "−" : ""}${Math.abs(r)}`; };
const STATUS = { proven: ["Dokazano", "good"], active: ["U radu", "warn"], stale: ["Treba obnoviti", "bad"], new: ["Nedokazano", ""] };
const statusMark = (s) => h("span", { class: `mark small ${STATUS[s][1]}` }, (s === "proven" ? "✓ " : "") + STATUS[s][0]);

function linkFor(ref, task) {
  const t = task ? `?t=${task}` : "", [head, tail] = [ref.split(":")[0], ref.slice(ref.indexOf(":") + 1)];
  if (head === "lesson") return `#/lekcija/${tail}${t}`;
  if (head === "agent") return `#/agent/${tail}${t}`;
  return `#/radi/${ref}${t}`;
}

// slanje rezultata -------------------------------------------------------------
function batch() {
  const rows = outbox.pending();
  if (!rows.length) return null;
  let events = rows.map((r) => r.event), link = issueUrl(state.repo, events);
  while (!link.short && events.length > 1) { events = events.slice(0, -1); link = issueUrl(state.repo, events); }
  return { events, link, rows };
}
function sendButton(label, cls = "btn") {
  const b = batch();
  if (!b) return "";
  const ids = b.events.map((e) => e.id), after = () => { outbox.markSent(ids); setTimeout(renderOutbox, 300); watch(); };
  if (b.link.short) return h("a", { class: cls, href: b.link.url, target: "_blank", rel: "noopener", onclick: after }, label);
  return h("button", { class: cls, onclick: async (e) => {
    await navigator.clipboard.writeText(b.link.body);
    e.target.textContent = "Kopirano, zalijepi u poruku na GitHubu";
    window.open(b.link.fallback, "_blank", "noopener");
    after();
  } }, label);
}
function renderOutbox() {
  const rows = outbox.pending();
  if (!rows.length) return bar.replaceChildren();
  const waiting = rows.every((r) => r.sentAt), old = rows.some((r) => r.sentAt && Date.now() - r.sentAt > 15 * 60e3);
  bar.replaceChildren(h("div", { class: "notice" },
    h("span", {}, waiting && !old ? "Rezultat je na putu, stanje se osvježava za par minuta."
      : `${waiting ? "Nije potvrđeno" : "Neposlano"}: ${many(rows.length, "rezultat", "rezultata", "rezultata")}.`),
    waiting && !old ? h("button", { class: "btn link", onclick: refresh }, "Provjeri") : sendButton(waiting ? "Pošalji ponovo" : "Pošalji", "btn")));
}
async function refresh() {
  try {
    state = await load("state");
    const before = outbox.pending().length;
    outbox.settle(state.recent.map((e) => e.id));
    if (document.querySelector(".run")) return;      // ne diraj stranicu usred vježbe
    renderOutbox();
    if (outbox.pending().length < before) route();
  } catch { /* bez mreže ostaje staro stanje */ }
}
let timer;
function watch() {
  clearInterval(timer);
  let left = 20;
  timer = setInterval(() => {
    if (!left-- || !outbox.pending().some((r) => r.sentAt)) return clearInterval(timer);
    if (!document.hidden) refresh();
  }, 30e3);
}

// pregledi -----------------------------------------------------------------------
function taskList(tasks) {
  const mine = new Set(outbox.pending().map((r) => r.event.ref));
  return h("ul", { class: "tasks" }, tasks.map((t) => {
    const local = mine.has(t.ref);
    return h("li", { class: t.done || local ? "done" : "" }, h("h3", {}, t.title),
      h("p", { class: "why small soft" }, `${t.minutes} min${t.where === "agent" ? ", sa agentom" : ""}. `, t.late ? h("span", { class: "mark warn" }, "Zaostalo. ") : "", t.why),
      t.done ? h("span", { class: "mark good" }, "✓ Urađeno") : local ? h("span", { class: "soft small" }, "Čeka slanje")
        : h("a", { class: "btn", href: linkFor(t.ref, t.id) }, "Počni"));
  }));
}

function home() {
  const { pace, skills, history, words, todo } = state, g = pace.goal;
  const today = state.plan.find((p) => p.date === state.today);
  const doneToday = (today?.tasks ?? []).filter((t) => t.done);
  const first = todo[0], ahead = first && first.date > state.today;
  const facts = [];
  if (pace.streak > 1) facts.push(h("li", {}, h("b", {}, many(pace.streak, "dan", "dana", "dana")), " zaredom"));
  if (words.seen) facts.push(h("li", {}, h("b", { class: "num" }, words.known), " dokazanih riječi"));
  facts.push(h("li", {}, "Cilj ", h("b", {}, g.level), g.needed_per_day ? `, treba ${g.needed_per_day} min dnevno do ${shortDate(g.target_date)}` : g.eta ? `, ${state.recent.length ? "ovim tempom" : "ako zaista krećeš od nule"} ${monthYear(g.eta)}` : ""));

  const week = history.length > 1 ? history[Math.max(0, history.length - 8)] : null;
  let trend = "Grafikon počinje poslije drugog dana učenja.";
  if (week) {
    const d = skills.map((s) => [skillName(s.id), s.points - week.skills[s.id]]).sort((a, b) => b[1] - a[1]);
    const flat = d.filter((x) => Math.round(x[1]) === 0).map((x) => x[0].toLowerCase()), down = d.filter((x) => Math.round(x[1]) < 0);
    trend = `${signed(state.points - week.points)} poena od ${shortDate(week.date)}` + (Math.round(d[0][1]) > 0 ? `, najviše ${d[0][0].toLowerCase()} (${signed(d[0][1])})` : "") + "."
      + (down.length ? ` Pada: ${down.map((x) => `${x[0].toLowerCase()} (${signed(x[1])})`).join(", ")}.` : "") + (flat.length && flat.length < 6 ? ` Stoji: ${flat.join(", ")}.` : "");
  }
  return [
    h("section", { class: "hero" }, h("h1", {}, pace.label + "."), h("p", { class: "detail" }, pace.detail), trail(state), h("ul", { class: "facts small" }, facts)),
    h("div", { class: "two" },
      h("section", {}, h("h2", {}, "Danas"),
        doneToday.length || (first && !ahead) ? taskList([...(ahead ? [] : todo), ...doneToday])
          : h("p", { class: "soft" }, today && !today.tasks.length ? "Danas je odmor." : state.today < state.start_date ? "Još nema obaveza." : "Nema otvorenih zadataka."),
        ahead ? [h("h2", { style: "margin:2rem 0 .875rem" }, `Ako želiš naprijed: ${dayName(first.date)} ${shortDate(first.date)}`), taskList(todo)] : "",
        todo.length && words.due.length && !todo.some((t) => t.ref === "words") ? h("p", { style: "margin-top:1rem" }, h("a", { href: "#/radi/words" }, `Ponovi ${many(words.due.length, "riječ", "riječi", "riječi")} kojima je došao rok`)) : ""),
      h("section", {}, h("h2", {}, "Vještine"), skillRows(), legend())),
    h("section", {}, h("h2", {}, "Napredak"), h("p", { class: "soft", style: "margin-bottom:1rem" }, trend),
      history.length > 1 ? [pointsChart(history), h("details", {}, h("summary", {}, "Prikaži kao tabelu"), historyTable())] : ""),
    state.weak.length ? h("section", {}, h("h2", {}, "Slabe tačke"), h("ul", { class: "list" }, state.weak.slice(0, 4).map((w) =>
      h("li", {}, h("a", { href: `#/vjestine/${w.id.split(".")[1]}` }, h("span", {}, w.title), h("span", { class: "soft num" }, `${num(w.raw * 100)} % tačno`)))))) : "",
  ];
}
const legend = () => h("p", { class: "legend small soft" }, h("span", {}, h("i"), "dokazano"), h("span", {}, h("i", { class: "part" }), "u radu"), h("span", {}, h("i", { class: "none" }), "nedokazano"));
function skillRows() {
  return h("ul", { class: "skills" }, state.skills.map((s) => {
    const l = s.levels.find((x) => x.level === s.working);
    return h("li", {}, h("a", { href: `#/vjestine/${s.id}` }, h("span", { class: "nm" }, skillName(s.id)), h("span", { class: "lv" }, s.working),
      h("span", { class: "meter", "aria-hidden": "true" }, h("i", { class: "part", style: `width:${Math.max(l.progress, l.proven / l.total) * 100}%` }), h("i", { style: `width:${l.proven / l.total * 100}%` })),
      h("span", { class: "small soft num" }, `${l.proven} od ${l.total}`)));
  }));
}
function historyTable() {
  const rows = [...state.history].reverse().slice(0, 30);
  return h("div", { class: "scroll" }, h("table", { class: "num" }, h("thead", {}, h("tr", {}, h("th", {}, "Dan"), h("th", {}, "Ukupno"), state.skills.map((s) => h("th", {}, skillName(s.id))))),
    h("tbody", {}, rows.map((r) => h("tr", {}, h("td", {}, shortDate(r.date)), h("td", {}, num(r.points)), state.skills.map((s) => h("td", {}, num(r.skills[s.id]))))))));
}

async function drills() {
  const c = await needContent();
  const texts = (kind) => LEVELS.map((lv) => [lv, c.texts.filter((t) => t.kind === kind && t.comp.startsWith(lv.toLowerCase()))]).filter((x) => x[1].length);
  const row = (href, title, right) => h("li", {}, h("a", { href }, h("span", {}, title), right));
  const seen = (ref) => (state.done_refs.includes(ref) ? h("span", { class: "mark good small" }, "✓ Rađeno") : "");
  return [
    h("section", { class: "hero" }, h("h1", {}, "Vježbe"), h("p", { class: "detail" }, "Plan bira umjesto tebe, ali ovdje možeš uzeti šta želiš. Sve se jednako računa.")),
    h("section", {}, h("h2", {}, "Brzo"), h("ul", { class: "list" },
      row("#/radi/words", "Riječi", h("span", { class: "soft small" }, state.words.due.length ? `${state.words.due.length} čeka` : "nove")),
      row("#/radi/placement", "Početni test", seen("placement") || h("span", { class: "soft small" }, "oko 20 min")),
      LEVELS.slice(0, 3).map((l) => row(`#/radi/practice:${l.toLowerCase()}.speaking.pronunciation`, `Izgovor ${l}`, h("span", { class: "soft small" }, "treba mikrofon"))),
      row("#/upis", "Upiši vrijeme ručno", h("span", { class: "soft small" }, "serija, knjiga, razgovor")))),
    h("section", {}, h("h2", {}, "Ispiti nivoa"), h("p", { class: "soft", style: "margin-bottom:1rem" }, "Znaš već? Položi ispit i preskoči cijeli blok. Treba oko 85 % tačno."),
      h("div", { class: "exams" }, ["grammar", "vocabulary", "reading", "listening"].flatMap((s) => [h("b", {}, skillName(s)), ...LEVELS.map((l) => {
        const lv = state.skills.find((x) => x.id === s).levels.find((x) => x.level === l), ok = lv.proven >= 0.8 * lv.total;
        return h("a", { class: `btn plain ${ok ? "ok" : ""}`, href: `#/radi/exam:${l.toLowerCase()}.${s}`, "aria-label": `${skillName(s)} ${l}${ok ? ", dokazano" : ""}` }, ok ? `✓ ${l}` : l);
      })]))),
    h("section", {}, h("h2", {}, "Lekcije"), h("ul", { class: "list" }, c.lessons.sort((a, b) => state.comps.findIndex((x) => x.id === a.comp) - state.comps.findIndex((x) => x.id === b.comp))
      .map((l) => row(`#/lekcija/${l.id}`, l.title, statusMark(comp(l.comp).status))))),
    ...[["reading", "Čitanje"], ["listening", "Slušanje"]].map(([k, name]) => h("section", {}, h("h2", {}, name), texts(k).map(([lv, list]) =>
      h("details", { open: state.skills.find((s) => s.id === k).working === lv }, h("summary", {}, `${lv}, ${many(list.length, "tekst", "teksta", "tekstova")}`),
        h("ul", { class: "list" }, list.map((t) => row(`#/radi/text:${t.id}`, t.title, seen(`text:${t.id}`)))))))),
  ];
}

async function skillsView(active = "grammar") {
  const c = await needContent();
  const s = state.skills.find((x) => x.id === active) ?? state.skills[0], hasQ = new Set(c.questions.map((q) => q.comp));
  return [
    h("section", { class: "hero" }, h("h1", {}, "Vještine"), h("p", { class: "detail" }, "Sve počinje kao nedokazano. Stavka postaje dokazana kada je potvrdiš na više tačnih odgovora, a vremenom blijedi ako je ne koristiš.")),
    h("section", {}, skillRows(), legend()),
    h("section", { id: "detalji" }, h("h2", {}, skillName(s.id)), h("p", { class: "soft" }, s.reached ? `Dostignut nivo: ${s.reached}. Sada radiš na ${s.working}.` : `Još nema dostignutog nivoa. Radiš na ${s.working}.`),
      s.levels.map((l) => {
        const meta = state.levels_meta.find((x) => x.id === l.level);
        return h("details", { open: l.level === s.working }, h("summary", {}, `${l.level} ${meta.name.toLowerCase()}, ${l.proven} od ${l.total}`),
          state.comps.filter((x) => x.level === l.level && x.skill === s.id).map((x) => h("div", { class: "comp" }, h("h3", {}, x.title), statusMark(x.status),
            h("p", { class: "small soft" }, `Umijem: ${x.can}.`),
            h("p", { class: "go" }, x.lesson ? h("a", { href: `#/lekcija/${x.id}` }, "Lekcija") : "",
              hasQ.has(x.id) || x.skill === "vocabulary" ? h("a", { href: `#/radi/practice:${x.id}` }, "Provjeri me") : "",
              ["speaking", "writing"].includes(x.skill) && !x.id.endsWith("pronunciation") ? h("a", { href: `#/agent/${x.id}` }, "Vježbaj sa agentom") : ""))));
      })),
  ];
}

function planView() {
  const past = state.plan.filter((p) => p.date < state.today), next = state.plan.filter((p) => p.date >= state.today);
  const days = (list) => h("ul", { class: "days" }, list.map((p) => h("li", { class: p.date === state.today ? "now" : "" },
    h("div", { class: "dt" }, p.date === state.today ? "Danas" : `${dayName(p.date)} ${shortDate(p.date)}`),
    h("div", {}, h("h3", {}, p.focus), p.note ? h("p", { class: "small soft" }, p.note) : "",
      h("ul", { class: "small" }, p.tasks.map((t) => h("li", {}, t.done ? h("span", { class: "mark good" }, "✓ ") : p.date < state.today ? h("span", { class: "soft" }, "– ") : "",
        p.date < state.today || t.done ? t.title : h("a", { href: linkFor(t.ref, t.id) }, t.title), h("span", { class: "soft" }, `, ${t.minutes} min`))))))));
  const total = past.flatMap((p) => p.tasks), done = total.filter((t) => t.done).length;
  return [
    h("section", { class: "hero" }, h("h1", {}, "Plan"), h("p", { class: "detail" }, `Plan stoji nekoliko dana unaprijed i mijenja se poslije svakog rezultata. Dogovor je ${state.pace.minutes_per_day} min dnevno.`)),
    h("section", {}, h("h2", {}, "Slijedi"), next.length ? days(next) : h("p", { class: "soft" }, "Plan se upravo pravi, pogledaj ponovo kasnije.")),
    past.length ? h("section", {}, h("h2", {}, "Iza tebe"), h("p", { class: "soft", style: "margin-bottom:1rem" }, `Urađeno ${done} od ${many(total.length, "zadatka", "zadatka", "zadataka")} u posljednje dvije sedmice.`), days([...past].reverse())) : "",
  ];
}

async function lessonView(id, task) {
  const l = (await needContent()).lessons.find((x) => x.id === id);
  if (!l) return missing();
  const body = h("div", { class: "lesson" });
  body.innerHTML = l.body;       // naš HTML, napravljen i očišćen pri gradnji sajta (tools/gtxlib/site.py)
  return [h("section", { class: "hero" }, h("h1", {}, l.title), h("p", { class: "detail" }, `${l.minutes} min. ${comp(l.comp).title}, ${comp(l.comp).level}.`)), body,
    h("div", { class: "row" }, h("a", { class: "btn", href: `#/radi/lesson:${id}${task ? `?t=${task}` : ""}` }, "Vježbaj ovo"),
      speech.canHear ? h("button", { class: "btn plain", onclick: () => speech.speak([...body.querySelectorAll("ul:last-of-type li")].map((li) => ({ who: "A", say: li.textContent })), 0.85) }, "Poslušaj primjere") : "")];
}

function agentView(id, task) {
  const c = comp(id);
  if (!c) return missing();
  const ref = `agent:${id}`;
  const withRepo = `Radimo engleski. Repo je ${state.repo}. Pročitaj AGENTS.md i uradi sa mnom zadatak ${ref}${task ? ` (${task})` : ""}. Na kraju upiši rezultat u repo.`;
  const example = { events: [{ at: new Date().toISOString().slice(0, 19) + "Z", source: "agent", kind: ["writing", "speaking"].includes(c.skill) ? c.skill : "conversation", ref, minutes: 12,
    evidence: [{ comp: id, correct: 6, total: 10 }], mistakes: [{ comp: "a1.grammar.be", q: "U razgovoru", given: "I is tired", right: "I am tired" }], note: "Kratak komentar bez ličnih podataka" }] };
  const alone = `Ti si moj učitelj engleskog. Moj maternji je bosanski, a dokazan nivo za ovu vještinu je ${state.skills.find((s) => s.id === c.skill).reached ?? "početnički"}.
Vježbamo: ${c.title} (${c.level}). Cilj: ${c.can}.
Govori kratko i jednostavno na engleskom, objašnjavaj na bosanskom kad zapnem. Traži da ja pričam više od tebe. Ne hvali me bez razloga.
Računaj da ne znam ništa dok ne pokažem. Poslije desetak minuta ocijeni od 0 do 10: razumljivost, tačnost, raspon riječi, samostalnost, i uzmi prosjek. 10 znači da potpuno ispunjavam cilj za ovaj nivo.
Na kraju mi daj samo ovaj JSON, sa stvarnim vrijednostima. U "comp" za greške koristi samo oznake koje su ti date ovdje: ${id}, a1.grammar.be, a1.grammar.articles, a1.grammar.present-simple, a1.grammar.questions, a2.grammar.past-simple, a2.grammar.past-irregular.
${JSON.stringify(example, null, 1)}`;
  const area = h("textarea", { class: "field", id: "json", spellcheck: "false" }), note = h("p", { class: "small", role: "status" });
  const save = () => {
    try {
      const raw = area.value, value = JSON.parse(raw.slice(raw.indexOf("{"), raw.lastIndexOf("}") + 1));
      const rows = value.events ?? [value];
      const fine = (r) => r.kind && Number.isFinite(r.minutes) && (r.evidence ?? []).every((x) => comp(x.comp) && x.correct >= 0 && x.correct <= x.total);
      if (!rows.length || !rows.every(fine)) throw new Error();
      rows.forEach((r, i) => outbox.add({ ...r, mistakes: (r.mistakes ?? []).filter((m) => comp(m.comp)), at: r.at ?? new Date().toISOString().slice(0, 19) + "Z", source: "agent", id: newId(new Date(Date.now() + i * 1000)) }));
      area.value = "";
      note.textContent = "Spremno. Pošalji ga dugmetom na vrhu.";
      renderOutbox();
      scrollTo({ top: 0 });
    } catch { note.textContent = "Ovo nije potpun rezultat. Zalijepi cijeli JSON koji je agent dao na kraju."; }
  };
  return [h("section", { class: "hero" }, h("h1", {}, c.title), h("p", { class: "detail" }, `${skillName(c.skill)}, ${c.level}. Umijem: ${c.can}.`)),
    h("section", {}, h("h2", {}, "Claude sa pristupom repou"), h("p", { class: "soft", style: "margin-bottom:1rem" }, "Najbolji put: sam čita stanje i sam upisuje rezultat."), h("p", {}, copyButton("Kopiraj uputu", withRepo))),
    h("section", { class: "form" }, h("h2", {}, "Bilo koji drugi agent ili glasovni razgovor"), h("p", { class: "soft" }, "Dobija punu uputu, a na kraju ti daje rezultat koji ovdje zalijepiš."), h("p", {}, copyButton("Kopiraj punu uputu", alone, "btn plain")),
      h("div", {}, h("label", { for: "json" }, "Rezultat od agenta"), area), note, h("button", { class: "btn", onclick: save }, "Dodaj rezultat"))];
}
function copyButton(label, text, cls = "btn") {
  return h("button", { class: cls, onclick: async (e) => {
    const b = e.currentTarget;
    try { await navigator.clipboard.writeText(text); b.textContent = "Kopirano"; } catch { b.after(h("textarea", { class: "field", readonly: true, value: text })); b.textContent = "Kopiraj tekst ispod"; }
    setTimeout(() => { b.textContent = label; }, 2500);
  } }, label);
}

function logView() {
  const minutes = h("input", { class: "field", id: "m", type: "number", min: 1, max: 240, inputmode: "numeric", required: true }), what = h("input", { class: "field", id: "w", maxlength: 120, placeholder: "npr. serija bez prevoda" });
  return [h("section", { class: "hero" }, h("h1", {}, "Upiši vrijeme"), h("p", { class: "detail" }, "Računa se u ritam, ali ne dokazuje znanje. Opis je javno vidljiv na GitHubu.")),
    h("form", { class: "form", onsubmit: (e) => {
      e.preventDefault();
      const at = new Date();
      outbox.add({ id: newId(at), at: at.toISOString().slice(0, 19) + "Z", source: "manual", kind: "log", ref: "free", minutes: Number(minutes.value), ...(what.value.trim() ? { note: what.value.trim() } : {}) });
      location.hash = "#/";
    } }, h("div", {}, h("label", { for: "m" }, "Minuta"), minutes), h("div", {}, h("label", { for: "w" }, "Šta si radio (nije obavezno)"), what), h("button", { class: "btn" }, "Dodaj"))];
}

const missing = () => [h("section", { class: "hero" }, h("h1", {}, "Ovo ne postoji."), h("p", { class: "detail" }, h("a", { href: "#/" }, "Nazad na početak")))];

function refTitle(ref) {
  const [head, tail] = [ref.split(":")[0], ref.slice(ref.indexOf(":") + 1)];
  if (ref === "placement") return "Početni test";
  if (ref === "words") return "Riječi";
  if (head === "exam") { const [l, s] = tail.split("."); return `Ispit: ${skillName(s)} ${l.toUpperCase()}`; }
  if (head === "text") return content.texts.find((t) => t.id === tail)?.title ?? tail;
  return comp(tail)?.title ?? ref;
}
const INTRO = {
  placement: "Počinje od A1 i ide dalje samo ako prođeš. Ne pogađaj: „Ne znam“ je koristan odgovor, jer od njega zavisi plan. Odgovore vidiš na kraju.",
  exam: "Bez pomoći i bez ispravljanja usput. Računa se samo ako ga završiš. Ko pogađa, sebi oduzima bodove.",
};

async function doView(ref, task) {
  await needContent();
  const spec = (() => { try { return makeBuilder(content, state, { canHear: speech.canHear }).forRef(ref); } catch { return null; } })();
  if (!spec) return missing();
  const title = refTitle(ref), intro = INTRO[ref.split(":")[0]];
  if (!spec.blocks && !spec.questions.length) return [h("section", { class: "hero" }, h("h1", {}, title), h("p", { class: "detail" }, ref === "words" ? "Danas nema riječi za ponavljanje, a sve nove na ovom nivou su dokazane." : "Za ovo još nema pitanja na sajtu. Vježbaj sa agentom."))];
  const start = async () => {
    bar.replaceChildren();
    const result = await runSession(main, { title, spec });
    if (!result) { location.hash = "#/"; return; }
    const payload = resultPayload({ ref, kind: spec.kind, task, minutes: result.minutes, answers: result.answers });
    const stored = outbox.add(payload);
    bar.replaceChildren();
    main.replaceChildren(...resultView(title, spec, result, payload, stored).filter(Boolean));
    scrollTo({ top: 0 });
    main.focus({ preventScroll: true });
  };
  if (!intro) return start;       // bez uvoda: vježba odmah preuzima stranicu
  return [h("section", { class: "hero" }, h("h1", {}, title), h("p", { class: "detail" }, intro),
    !speech.canHear && ref === "placement" ? h("p", { class: "detail" }, "Ovaj preglednik ne može čitati naglas, pa slušanje preskačemo.") : "",
    h("p", { style: "margin-top:1.5rem" }, h("button", { class: "btn", onclick: start }, "Počni")))];
}

function resultView(title, spec, result, payload, stored) {
  const s = scoreLine(result.answers), wrong = result.answers.filter((a) => !a.ok), share = s.good / s.total;
  const verdict = spec.kind === "exam" ? (share >= 0.85 ? "Ovo bi trebalo dokazati cijeli blok. Konačno stanje vidiš kada se rezultat upiše." : "Još nije dovoljno za cijeli blok. Ono što si pogriješio ulazi u plan.")
    : spec.blocks ? (result.passed.length ? `Prošao si ${result.passed.join(", ")}. Plan od sutra kreće od toga.` : "Krećemo od samog početka, i to je sasvim u redu. Sada tačno znamo odakle.")
      : spec.kind === "lesson" ? "Prava provjera dolazi za dva dana, kad se lekcija slegne." : "";
  return [
    h("section", { class: "hero" }, h("h1", { class: "small", style: "font-size:1.125rem;letter-spacing:0" }, title), h("p", { class: "score num", style: "margin-top:.75rem" }, `${s.good}/${s.total}`), verdict ? h("p", { class: "detail" }, verdict) : "",
      h("div", { class: "row", style: "margin-top:1.5rem" }, stored ? sendButton("Sačuvaj rezultat") : copyButton("Kopiraj rezultat", issueUrl(state.repo, [payload]).body), h("a", { class: "btn plain", href: "#/" }, "Kasnije")),
      h("p", { class: "small soft", style: "margin-top:.75rem" }, stored ? "Otvara se GitHub sa popunjenom porukom, samo je potvrdi. Do tada rezultat čeka u ovom pregledniku."
        : "Ovaj preglednik ne dozvoljava čuvanje. Kopiraj rezultat i zalijepi ga kao novi Issue na GitHubu.")),
    wrong.length ? h("section", {}, h("h2", {}, "Šta popraviti"), h("ul", { class: "review" }, wrong.map(({ q, given }) => h("li", {},
      q.text ? h("p", { class: "small soft" }, q.text.title) : q.hint ? h("p", { class: "small soft" }, q.hint) : "",
      h("p", {}, q.q.replace("___", "…")), h("p", {}, h("span", { class: "mark good" }, "Tačno: "), rightAnswers(q)[0], given ? h("span", { class: "soft" }, `, a ti: ${given}`) : ""),
      q.why && !q.hint ? h("p", { class: "small soft" }, q.why) : "")))) : "",
    result.answers.some((a) => a.q.text?.kind === "listening") ? h("section", {}, h("h2", {}, "Tekst snimka"), [...new Set(result.answers.map((a) => a.q.text).filter((t) => t?.kind === "listening"))].map((t) =>
      h("details", {}, h("summary", {}, t.title), h("div", { class: "text", lang: "en" }, t.script.map((l) => l.say).join("\n"))))) : "",
  ];
}

// putanje ------------------------------------------------------------------------
let turn = 0;
async function route() {
  const mine = ++turn;
  speech.hush();
  document.onkeydown = null;
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?"), [page, ...rest] = path.split("/"), arg = decodeURIComponent(rest.join("/"));
  const task = new URLSearchParams(query).get("t") ?? undefined;
  const views = { "": home, vjezbe: drills, vjestine: () => skillsView(arg || undefined), plan: planView, lekcija: () => lessonView(arg, task), agent: () => agentView(arg, task), upis: logView, radi: () => doView(arg, task) };
  document.querySelectorAll("[data-tab]").forEach((a) => (a.dataset.tab === page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  try {
    const view = await (views[page] ?? missing)();
    if (mine !== turn) return;
    if (typeof view === "function") view();
    else main.replaceChildren(...view.flat().filter(Boolean));
  } catch (e) {
    console.error(e);
    main.replaceChildren(h("p", { class: "wait" }, "Stranica se nije učitala. Provjeri internet i osvježi."));
  }
  if (!main.querySelector(".run")) renderOutbox();
  const heading = main.querySelector("h1")?.textContent;
  document.title = page && heading ? `${heading.replace(/\.$/, "")} · GTX engleski` : "GTX engleski";
  if (page === "vjestine" && arg) document.getElementById("detalji")?.scrollIntoView();
  else scrollTo({ top: 0 });
}

try {
  state = await load("state");
  outbox.settle(state.recent.map((e) => e.id));
  addEventListener("hashchange", () => { route(); main.focus({ preventScroll: true }); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && outbox.pending().length) refresh(); });
  if (outbox.pending().some((r) => r.sentAt)) watch();
  await route();
} catch (e) {
  console.error(e);
  main.replaceChildren(h("p", { class: "wait" }, "Stanje se nije učitalo. Provjeri internet i osvježi stranicu."));
}
