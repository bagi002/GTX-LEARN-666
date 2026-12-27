import { svg, h, shortDate } from "./dom.js";

// Staza: put od nule do B2 kao planinski greben. Nivo na kojem se radi zauzima najviše mjesta,
// jer je tamo pomak najvažniji. Oznaka je planinarska markacija.
const HEIGHT = [0.1, 0.34, 0.55, 0.76, 0.95];

export function trail(state) {
  const box = h("figure", { class: "trail" });
  const draw = () => {
    const w = Math.max(320, Math.round(box.clientWidth || 360)), H = w < 560 ? 230 : 270, base = H - 34, top = 52;
    const { points, pace } = state;
    const cur = Math.min(3, Math.floor(points / 100));
    const pad = 26, room = w - pad * 2, wide = 0.52, slim = (1 - wide) / 3;
    const edge = [0];
    for (let i = 0; i < 4; i++) edge.push(edge[i] + (i === cur ? wide : slim));
    const X = (p) => { const i = Math.min(3, Math.floor(p / 100)); return pad + room * (edge[i] + (edge[i + 1] - edge[i]) * (p / 100 - i)); };
    const ridge = (p) => {
      const i = Math.min(3, Math.floor(p / 100)), t = p / 100 - i, s = t * t * (3 - 2 * t);
      return HEIGHT[i] + (HEIGHT[i + 1] - HEIGHT[i]) * s + 0.035 * Math.sin(p / 100 * Math.PI * 4) * (t * (1 - t) * 4);
    };
    const Y = (p) => base - (base - top) * ridge(p);
    const line = (a, b) => {
      const d = [];
      for (let p = a; p < b; p += 2) d.push(`${X(p).toFixed(1)},${Y(p).toFixed(1)}`);
      d.push(`${X(b).toFixed(1)},${Y(b).toFixed(1)}`);
      return "M" + d.join("L");
    };
    const hill = (dy, amp, k) => {
      let d = `M0,${H}`;
      for (let x = 0; x <= w; x += 8) d += `L${x},${(dy + amp * Math.sin(x / w * k) + amp * 0.5 * Math.sin(x / w * k * 2.3 + 1) - x / w * 50).toFixed(1)}`;
      return d + `L${w},${H}Z`;
    };
    const due = state.pace.code === "waiting" || !state.pace.expected_minutes ? null : Math.min(400, pace.expected_points);
    const s = svg("svg", { viewBox: `0 0 ${w} ${H}`, role: "img", "aria-label":
      `Na stazi od 0 do 400 poena sada si na ${Math.round(points)}.` + (due != null ? ` Po dogovoru bi bio na ${Math.round(due)}.` : "") });
    s.append(svg("path", { class: "h1", d: hill(120, 16, 9) }), svg("path", { class: "h2", d: hill(168, 12, 13) }),
      svg("path", { class: "h3", d: `${line(0, 400)}L${w},${Y(400) + 10}L${w},${H}L0,${H}L0,${Y(0) + 4}Z` }),
      svg("path", { class: "path", d: line(points, 400) }));
    if (points > 0.5) s.append(svg("path", { class: "walked", d: line(0, points) }));
    state.levels_meta.forEach((l, i) => {
      const p = (i + 1) * 100, x = X(p), y = Y(p), last = i === 3;
      s.append(svg("line", { class: "post", x1: x, x2: x, y1: y, y2: y - 22 }),
        svg("path", { class: "cap", d: `M${x},${y - 22}h${last ? -26 : 26}v-16h${last ? 26 : -26}z` }),
        svg("text", { x: x + (last ? -13 : 13), y: y - 25.5, "text-anchor": "middle", style: "fill:var(--bg);font-size:12.5px" }, l.id));
    });
    if (due != null && Math.abs(X(due) - X(points)) > 16) {
      const x = X(due), y = Y(due);
      s.append(svg("circle", { class: "due", cx: x, cy: y, r: 6 }),
        svg("text", { class: "name", x, y: y + 24, "text-anchor": "middle" }, "po dogovoru"));
    }
    const mx = X(points), my = Y(points), label = points < 0.5 ? "Ovdje počinješ" : `Ti, ${Math.round(points)} poena`;
    const anchor = mx < 90 ? "start" : mx > w - 90 ? "end" : "middle";
    s.append(svg("circle", { class: "me", cx: mx, cy: my, r: 13 }), svg("circle", { class: "me-hole", cx: mx, cy: my, r: 5.5 }),
      svg("text", { x: anchor === "start" ? Math.max(12, mx - 13) : mx, y: my - 24, "text-anchor": anchor }, label));
    box.replaceChildren(s);
  };
  let last = 0;
  new ResizeObserver(() => { if (box.clientWidth !== last) { last = box.clientWidth; draw(); } }).observe(box);
  return box;
}

// Jedna serija kroz vrijeme, sa nišanom i tabelom ispod.
export function pointsChart(history) {
  const box = h("div", { class: "chart", tabindex: "0", role: "group", "aria-label": "Poeni po danima. Strelicama lijevo i desno biraš dan." });
  const draw = () => {
    const w = Math.max(300, box.clientWidth || 340), H = 200, l = 34, r = 40, t = 14, b = 26;
    const vals = history.map((d) => d.points), hi = Math.max(10, ...vals);
    const step = [5, 10, 20, 25, 50, 100].find((s) => hi / s <= 4) ?? 100, top = Math.ceil(hi / step) * step;
    const X = (i) => l + (w - l - r) * (history.length === 1 ? 1 : i / (history.length - 1)), Y = (v) => H - b - (H - b - t) * (v / top);
    const s = svg("svg", { viewBox: `0 0 ${w} ${H}`, "aria-hidden": "true" });
    for (let v = 0; v <= top; v += step) {
      s.append(svg("line", { class: "grid", x1: l, x2: w - r, y1: Y(v), y2: Y(v) }), svg("text", { x: l - 8, y: Y(v) + 4, "text-anchor": "end" }, String(v)));
    }
    const pts = history.map((d, i) => `${X(i).toFixed(1)},${Y(d.points).toFixed(1)}`).join("L"), n = history.length - 1;
    s.append(svg("path", { class: "area", d: `M${pts}L${X(n)},${Y(0)}L${X(0)},${Y(0)}Z` }), svg("path", { class: "line", d: `M${pts}` }),
      svg("text", { x: X(0), y: H - 6 }, shortDate(history[0].date)), svg("text", { x: X(n), y: H - 6, "text-anchor": "end" }, shortDate(history[n].date)),
      svg("text", { class: "end", x: X(n) + 9, y: Y(vals[n]) + 5 }, String(Math.round(vals[n]))));
    const hair = svg("line", { class: "hair", y1: t, y2: H - b, visibility: "hidden" }), dot = svg("circle", { class: "dot", r: 5, cx: X(n), cy: Y(vals[n]) });
    s.append(hair, dot);
    const tip = h("div", { class: "tip", hidden: true });
    let at = n;
    const show = (i) => {
      at = Math.max(0, Math.min(n, i));
      hair.setAttribute("x1", X(at)); hair.setAttribute("x2", X(at)); hair.setAttribute("visibility", "visible");
      dot.setAttribute("cx", X(at)); dot.setAttribute("cy", Y(vals[at]));
      tip.replaceChildren(h("b", {}, `${vals[at].toFixed(1).replace(".", ",")} poena`), shortDate(history[at].date));
      tip.hidden = false;
      tip.style.left = `${Math.max(0, Math.min(w - tip.offsetWidth, X(at) - tip.offsetWidth / 2))}px`;
    };
    const hide = () => { tip.hidden = true; hair.setAttribute("visibility", "hidden"); dot.setAttribute("cx", X(n)); dot.setAttribute("cy", Y(vals[n])); at = n; };
    box.onpointermove = box.onpointerdown = (e) => show(Math.round((e.clientX - box.getBoundingClientRect().left - l) / (w - l - r) * n));
    box.onpointerleave = box.onblur = hide;
    box.onfocus = () => show(at);
    box.onkeydown = (e) => { if (e.key === "ArrowLeft") show(at - 1); else if (e.key === "ArrowRight") show(at + 1); else return; e.preventDefault(); };
    box.replaceChildren(s, tip);
  };
  let last = 0;
  new ResizeObserver(() => { if (box.clientWidth !== last) { last = box.clientWidth; draw(); } }).observe(box);
  return box;
}
