import { h, many } from "./dom.js";
import { grade, nearMiss, rightAnswers, shuffle, sayScore, PLACEMENT_PASS } from "./core.js";
import * as speech from "./speech.js";

const RATE = { A1: 0.82, A2: 0.9, B1: 0.97, B2: 1 };
const SAY_TRIES = 3;

// Vodi jednu vježbu od prvog pitanja do kraja i vraća { answers, minutes, blocks } ili null ako je prekinuta.
export function runSession(root, { title, spec }) {
  return new Promise((resolve) => {
    const answers = [], passed = [];
    let queue = [], block = 0, shown = 0, seconds = 0, since = Date.now();
    const blocks = spec.blocks ?? [{ make: () => spec.questions }];
    const fill = h("i"), counter = h("p", { class: "soft num small", style: "margin-top:.5rem" }), stage = h("div");
    const quit = h("button", { class: "btn link", onclick: stop }, spec.kind === "exam" ? "Odustani" : "Završi");
    root.replaceChildren(h("div", { class: "run" },
      h("div", { class: "runhead" }, h("h1", { class: "small", style: "font-size:1.0625rem;letter-spacing:0" }, title), quit),
      h("div", { class: "bar", role: "presentation" }, fill), counter, stage));

    let armed = false;
    function stop() {
      if (spec.kind === "exam" && !armed) {
        armed = true;
        quit.textContent = "Sigurno? Ispit se neće računati";
        return;
      }
      finish(spec.kind === "exam");
    }
    function finish(aborted) {
      speech.hush();
      document.onkeydown = null;
      resolve(aborted || !answers.length ? null : { answers, minutes: Math.max(1, Math.round(seconds / 60)), passed });
    }
    // vrijeme na jednom pitanju je ograničeno, da zaboravljen tab ne izgleda kao učenje
    function clock(limit = 90) {
      seconds += Math.min(limit, (Date.now() - since) / 1000);
      since = Date.now();
    }
    function begin() {
      queue = blocks[block].make().map((q) => ({ q }));
      shown = 0;
      queue.length ? next() : finish(false);
    }
    function next() {
      speech.hush();
      if (!queue.length) return endBlock();
      const item = queue.shift();
      shown++;
      fill.style.width = `${Math.round((shown - 1) / (shown + queue.length) * 100)}%`;
      counter.textContent = item.retry ? "Ponavljanje onoga što nisi znao" : `${blocks[block].level ? blocks[block].level + ", " : ""}${shown} od ${shown + queue.length}`;
      ask(item);
    }
    function endBlock() {
      const level = blocks[block].level;
      if (!level) return finish(false);
      const mine = answers.filter((a) => a.block === block), good = mine.filter((a) => a.ok).length;
      const pass = good >= PLACEMENT_PASS * mine.length;
      if (pass) passed.push(level);
      block++;
      if (!pass || block >= blocks.length) return finish(false);
      stage.replaceChildren(h("h2", {}, `${level}: ${good} od ${mine.length}`),
        h("p", { class: "soft", style: "margin:.75rem 0 1.25rem" }, `Dovoljno za dalje. Slijedi ${blocks[block].level}, oko deset minuta. Možeš i stati, ovo što si uradio ostaje.`),
        h("div", { class: "row" }, h("button", { class: "btn", onclick: () => { since = Date.now(); begin(); } }, `Nastavi na ${blocks[block].level}`),
          h("button", { class: "btn plain", onclick: () => finish(false) }, "Dosta je")));
      stage.querySelector("button").focus();
    }

    function ask(item) {
      const { q } = item;
      const parts = [];
      if (q.text?.kind === "reading") parts.push(h("div", { class: "text", tabindex: "0", role: "region", "aria-label": `Tekst: ${q.text.title}` }, q.text.text));
      if (q.text?.kind === "listening") parts.push(player(q.text));
      if (q.type === "say") return saying(q);
      if (q.hint) parts.push(h("p", { class: "hint" }, q.hint));
      if (q.type === "order") parts.push(h("p", { class: "hint" }, "Složi rečenicu na engleskom:"));
      parts.push(h("p", { class: "prompt", id: "prompt" }, ...withGap(q.q)));

      const done = (given, el) => answer(item, given, el);
      let nearUsed = false;
      if (q.type === "mc") {
        const list = shuffle([q.answer, ...q.wrong]);
        const buttons = list.map((o, i) => h("button", { class: "opt", onclick: () => done(o, buttons) }, h("span", { class: "k", "aria-hidden": "true" }, String(i + 1)), h("span", {}, o)));
        document.onkeydown = (e) => { if (e.target.tagName !== "INPUT" && buttons[e.key - 1] && !buttons[0].disabled) buttons[e.key - 1].click(); };
        parts.push(h("div", { class: "options", role: "group", "aria-labelledby": "prompt" }, buttons));
      } else if (q.type === "type") {
        document.onkeydown = null;
        const note = h("p", { class: "hint", role: "status" });
        const input = h("input", { class: "field", type: "text", "aria-labelledby": "prompt", autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", enterkeyhint: "done", lang: "en" });
        const form = h("form", { class: "options", onsubmit: (e) => {
          e.preventDefault();
          if (!input.value.trim() || input.disabled) return;
          if (q.word && !nearUsed && nearMiss(q.word.en, input.value)) {
            nearUsed = true;
            note.textContent = "Skoro. Provjeri pravopis pa probaj još jednom.";
            return;
          }
          input.disabled = true;
          done(input.value, []);
        } }, input, note, h("button", { class: "btn" }, "Provjeri"));
        parts.push(form);
        setTimeout(() => input.focus({ preventScroll: true }));
      } else {
        parts.push(ordering(q, done));
      }
      const skip = h("button", { class: "btn link", onclick: () => done("", []) }, "Ne znam");
      stage.replaceChildren(...parts.map(spaced), spaced(skip));
      if (q.type !== "type") window.scrollTo({ top: 0 });
    }

    function answer({ q, retry }, given, buttons) {
      const ok = grade(q, given);
      clock(q.text ? 150 : 90);
      stage.querySelectorAll("button, input").forEach((b) => { b.disabled = true; });
      if (!retry) answers.push({ q, ok, given, block });
      if (!ok && spec.kind === "words" && !retry) queue.push({ q, retry: true });
      if (spec.quiet) return next();
      for (const b of buttons) {
        const text = b.lastChild.textContent;
        if (text === q.answer) b.classList.add("right");
        else if (text === given) b.classList.add("wrong");
      }
      const go = h("button", { class: "btn", onclick: next }, "Dalje");
      stage.lastChild.remove();
      stage.append(h("div", { class: `feedback ${ok ? "" : "bad"}`, role: "status", style: "margin-top:1rem" },
        h("b", {}, ok ? "Tačno." : given ? "Netačno. " : "Zapamti: "), " ",
        ok ? "" : h("span", { lang: "en" }, h("b", {}, rightAnswers(q)[0])), ok ? q.why ?? "" : q.why ? h("div", { class: "small", style: "margin-top:.25rem" }, q.why) : ""),
        h("div", { class: "row", style: "margin-top:1rem" }, go, q.word && speech.canHear ? h("button", { class: "btn plain", onclick: () => speech.speak([{ who: "A", say: q.word.ex }], 0.85) }, "Poslušaj rečenicu") : ""));
      go.focus({ preventScroll: true });
      go.scrollIntoView({ block: "nearest" });
    }

    function ordering(q, done) {
      const words = q.answer.replace(/[?.!]$/, "").split(" "), end = q.answer.slice(-1);
      const target = h("div", { class: "chips out", "aria-label": "Tvoja rečenica" }), pool = h("div", { class: "chips", "aria-label": "Preostale riječi" });
      const check = h("button", { class: "btn", disabled: true, onclick: () => done([...target.children].map((c) => c.textContent).join(" "), []) }, "Provjeri");
      const move = (e) => {
        const c = e.currentTarget;
        (c.parentNode === pool ? target : pool).append(c);
        check.disabled = pool.children.length > 0;
      };
      let mixed = shuffle(words);
      if (mixed.join() === words.join()) mixed = mixed.reverse();
      pool.append(...mixed.map((w) => h("button", { class: "opt", lang: "en", onclick: move }, w)));
      document.onkeydown = null;
      return h("div", { class: "options" }, target, pool, h("p", { class: "small soft" }, `Završava se znakom ${end}`), h("div", {}, check));
    }

    function player(text) {
      const level = text.comp.slice(0, 2).toUpperCase();
      const note = h("span", { class: "small soft", role: "status" });
      const play = h("button", { class: "btn plain", onclick: async () => {
        note.textContent = "Svira…";
        const ok = await speech.speak(text.script, RATE[level]);
        note.textContent = ok ? "Možeš pustiti ponovo." : "";
      } }, "Pusti snimak");
      const mute = h("button", { class: "btn link", onclick: () => {
        queue = queue.filter((x) => x.q.text?.kind !== "listening");
        next();
      } }, "Nemam zvuk, preskoči slušanje");
      return h("div", { class: "row" }, play, note, mute);
    }

    function saying(q) {
      let tries = 0, best = 0, bestText = "";
      const note = h("p", { class: "hint", role: "status" }, "Pročitaj naglas, normalnim tempom.");
      const save = () => { clock(); answers.push({ q, ok: best >= 0.8, given: bestText, block }); next(); };
      const go = h("button", { class: "btn plain", hidden: true, onclick: save }, "Dalje");
      const rec = h("button", { class: "btn", onclick: async () => {
        speech.hush();
        rec.disabled = true;
        note.textContent = "Slušam…";
        try {
          const heard = await speech.listen();
          const s = sayScore(q.q, heard);
          tries++;
          if (s >= best) [best, bestText] = [s, heard];
          note.textContent = !heard ? "Nisam ništa čuo. Probaj bliže mikrofonu." : s >= 0.8 ? `Razumljivo. Čuo sam: ${heard}` : `Čuo sam: ${heard}. Uporedi i probaj ponovo.`;
          go.hidden = false;
          rec.disabled = best >= 0.8 || tries >= SAY_TRIES;
          rec.textContent = "Probaj ponovo";
        } catch (e) {
          rec.disabled = false;
          note.textContent = e.message === "not-allowed" ? "Preglednik nema dozvolu za mikrofon. Uključi je u podešavanjima stranice." : "Prepoznavanje govora nije uspjelo. Provjeri internet pa probaj ponovo.";
        }
      } }, "Snimi i provjeri");
      document.onkeydown = null;
      stage.replaceChildren(...[h("p", { class: "prompt", lang: "en" }, q.q), note,
        h("div", { class: "row" }, speech.canSpeak ? rec : h("p", {}, "Ovaj preglednik ne prepoznaje govor. Otvori sajt u Chromeu ili vježbaj izgovor sa agentom."),
          speech.canHear ? h("button", { class: "btn plain", onclick: () => speech.speak([{ who: "A", say: q.q }], 0.85) }, "Poslušaj uzor") : "", go)].map(spaced));
    }
    begin();
  });
}

const spaced = (el) => { el.style.marginTop = "1rem"; return el; };
function withGap(text) {
  const bits = String(text).split("___");
  return bits.flatMap((b, i) => (i ? [h("span", { class: "sr" }, "praznina"), h("span", { "aria-hidden": "true", style: "border-bottom:3px solid var(--blaze);padding:0 1.4em;margin:0 .1em" }), b] : [b]));
}
export function scoreLine(answers) {
  const good = answers.filter((a) => a.ok).length;
  return { good, total: answers.length, text: `${good} od ${many(answers.length, "pitanja", "pitanja", "pitanja")}` };
}
