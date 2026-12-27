// Glas iz preglednika: čitanje naglas i prepoznavanje izgovora. Ništa se ne snima niti šalje u repo.
const synth = globalThis.speechSynthesis;
const Recognition = globalThis.SpeechRecognition ?? globalThis.webkitSpeechRecognition;
export const canHear = Boolean(synth && globalThis.SpeechSynthesisUtterance);
export const canSpeak = Boolean(Recognition);
let run = 0;

function voices() {
  const all = synth.getVoices().filter((v) => v.lang.toLowerCase().replace("_", "-").startsWith("en"));
  const rank = (v) => (/natural|google|premium|enhanced|siri/i.test(v.name) ? 0 : 1) + (/en-(gb|us)/i.test(v.lang.replace("_", "-")) ? 0 : 2);
  return all.sort((a, b) => rank(a) - rank(b));
}
if (canHear) synth.getVoices();

export function hush() { run++; if (canHear) synth.cancel(); }

// Vraća true ako je tekst stvarno pročitan do kraja.
export async function speak(lines, rate = 1) {
  hush();
  const mine = run, list = voices(), who = [...new Set(lines.map((l) => l.who))];
  for (const l of lines) {
    if (mine !== run) return false;
    const u = new SpeechSynthesisUtterance(l.say), i = who.indexOf(l.who);
    const voice = list[i % Math.max(1, list.length)];
    if (voice) u.voice = voice;
    u.lang = voice?.lang ?? "en-GB";
    u.rate = rate;
    if (list.length < 2) u.pitch = i ? 0.75 : 1.1;
    const ok = await new Promise((done) => { u.onend = () => done(true); u.onerror = () => done(false); synth.speak(u); });
    if (!ok) return false;
  }
  return mine === run;
}

export function listen() {
  return new Promise((resolve, reject) => {
    const r = new Recognition();
    let heard = "";
    r.lang = "en-GB"; r.interimResults = false; r.maxAlternatives = 1;
    r.onresult = (e) => { heard = [...e.results].map((x) => x[0].transcript).join(" "); };
    r.onerror = (e) => reject(new Error(e.error));
    r.onend = () => resolve(heard);
    r.start();
  });
}
