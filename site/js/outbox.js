// Rezultati čekaju ovdje, u ovom pregledniku, dok ih repo ne potvrdi.
const KEY = "gtx.outbox";

export function pending() {
  try { return JSON.parse(localStorage.getItem(KEY)) ?? []; } catch { return []; }
}
const write = (rows) => { try { localStorage.setItem(KEY, JSON.stringify(rows)); return true; } catch { return false; } };
export const add = (event) => write([...pending(), { event }]);
export const drop = (id) => write(pending().filter((r) => r.event.id !== id));
export const markSent = (ids) => write(pending().map((r) => (ids.includes(r.event.id) ? { ...r, sentAt: Date.now() } : r)));
export function settle(confirmedIds) {
  const known = new Set(confirmedIds);
  write(pending().filter((r) => !known.has(r.event.id)));
}
