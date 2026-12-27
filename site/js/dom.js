// Mali pomoćnik za pravljenje elemenata. Tekst ide uvijek kao tekst, nikad kao HTML.
export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  fill(el, props, kids);
  return el;
}
export function svg(tag, props = {}, ...kids) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  fill(el, props, kids);
  return el;
}
function fill(el, props, kids) {
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(3).filter((x) => x != null && x !== false && x !== ""));
}
const MONTHS = ["januar", "februar", "mart", "april", "maj", "juni", "juli", "august", "septembar", "oktobar", "novembar", "decembar"];
const DAYS = ["ned", "pon", "uto", "sri", "čet", "pet", "sub"];
const at = (iso) => new Date(`${iso.slice(0, 10)}T12:00:00Z`);
export const dayName = (iso) => DAYS[at(iso).getUTCDay()];
export const shortDate = (iso) => `${at(iso).getUTCDate()}.${at(iso).getUTCMonth() + 1}.`;
export const monthYear = (iso) => `${MONTHS[at(iso).getUTCMonth()]} ${at(iso).getUTCFullYear()}.`;
export function many(n, one, few, lots) {
  const t = n % 10, h2 = n % 100;
  return `${n} ${t === 1 && h2 !== 11 ? one : t >= 2 && t <= 4 && (h2 < 12 || h2 > 14) ? few : lots}`;
}
