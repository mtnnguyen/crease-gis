// Expected cost per pass: net he is expected to give away against how wide the pass is.
// Data comes from app/data/expected_cost.json, written by creasegis.expected_cost.

const NS = 'http://www.w3.org/2000/svg';
const M = { l: 52, r: 18, t: 18, b: 44 };

function el(name, attrs = {}, parent) {
  const n = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.append(n);
  return n;
}

// Shots in the json are [id, pass width ft, set 0/1, expected in², late cost in², actual in²].
export function createCostChart(svg, data) {
  const narrow = svg.getBoundingClientRect().width < 560;
  const W = narrow ? 420 : 640;
  const H = narrow ? 300 : 330;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.style.aspectRatio = `${W} / ${H}`;
  const c = data.curve;
  const xMax = Math.ceil(c[c.length - 1][0] / 5) * 5;
  const yMax = Math.max(120, Math.ceil(Math.max(...c.map((r) => r[3])) / 20) * 20);
  const x = (ft) => M.l + (ft / xMax) * (W - M.l - M.r);
  const y = (v) => H - M.b - (Math.max(0, Math.min(v, yMax)) / yMax) * (H - M.t - M.b);
  const pts = (rows) => rows.map(([a, b]) => `${x(a).toFixed(1)},${y(b).toFixed(1)}`).join(' ');

  const g = el('g', { class: 'xr-axes' }, svg);
  for (let v = 0; v <= yMax; v += 20) {
    el('line', { x1: M.l, x2: W - M.r, y1: y(v), y2: y(v), class: 'xr-grid' }, g);
    el('text', { x: M.l - 8, y: y(v), class: 'xr-tick', 'text-anchor': 'end', 'dominant-baseline': 'middle' }, g).textContent = v;
  }
  for (let ft = 0; ft <= xMax; ft += 5) {
    el('text', { x: x(ft), y: H - M.b + 16, class: 'xr-tick', 'text-anchor': 'middle' }, g).textContent = ft;
  }
  el('text', { x: (M.l + W - M.r) / 2, y: H - 6, class: 'xr-label', 'text-anchor': 'middle' }, g)
    .textContent = 'How far across the pass travels (ft)';
  el('text', { x: 14, y: (M.t + H - M.b) / 2, class: 'xr-label', 'text-anchor': 'middle', transform: `rotate(-90 14 ${(M.t + H - M.b) / 2})` }, g)
    .textContent = 'Net given away (sq in)';

  // what he gives away even when set, then what not being set adds on top
  const base = data.gap_set[0];
  const x0 = c[0][0];
  const x1 = c[c.length - 1][0];
  el('polygon', { points: pts([[x0, 0], [x1, 0], [x1, base], [x0, base]]), class: 'xc-base' }, svg);
  el('polygon', { points: pts([...c.map((r) => [r[0], r[1]]), [x1, base], [x0, base]]), class: 'xc-late' }, svg);
  el('polygon', { points: pts([...c.map((r) => [r[0], r[2]]), ...[...c].reverse().map((r) => [r[0], r[3]])]), class: 'xr-band' }, svg);
  el('polyline', { points: pts(c.map((r) => [r[0], r[1]])), class: 'xr-curve' }, svg);

  // label the two areas where each is tallest enough to read
  const at = (ft) => c.reduce((best, r) => (Math.abs(r[0] - ft) < Math.abs(best[0] - ft) ? r : best));
  const mid = at(xMax * 0.45);
  el('text', { x: x(mid[0]), y: y((base + mid[1]) / 2), class: 'xc-area-label', 'text-anchor': 'middle', 'dominant-baseline': 'middle' }, svg)
    .textContent = 'Added by not being set';
  el('text', { x: x(xMax * 0.45), y: y(base / 2), class: 'xc-area-label', 'text-anchor': 'middle', 'dominant-baseline': 'middle' }, svg)
    .textContent = 'Given away even when set';

  // actual average for each third of passes, by width
  const layer = el('g', { class: 'xc-actual' }, svg);
  for (const t of data.thirds) {
    el('circle', { cx: x(t.width), cy: y(t.actual), r: 5.5, class: 'xc-avg' }, layer);
    el('text', { x: x(t.width), y: y(t.actual) - 11, class: 'xc-avg-label', 'text-anchor': 'middle' }, layer)
      .textContent = `${Math.round(t.actual)}`;
  }

  // the selected shot: a guide at its pass width with its expected cost
  const guide = el('g', { class: 'xc-guide' }, svg);
  return {
    setSelected(id, label) {
      guide.replaceChildren();
      const s = data.shots.find((r) => r[0] === id);
      if (!s) return;
      const [, ft, , xg] = s;
      el('line', { x1: x(ft), x2: x(ft), y1: M.t, y2: H - M.b, class: 'xc-guide-line' }, guide);
      el('circle', { cx: x(ft), cy: y(xg), r: 5, class: 'xc-guide-dot' }, guide);
      const right = x(ft) < W * 0.6;
      el('text', { x: x(ft) + (right ? 8 : -8), y: M.t + 12, class: 'xc-guide-label', 'text-anchor': right ? 'start' : 'end' }, guide)
        .textContent = `${label}: ${ft.toFixed(1)} ft`;
    },
  };
}
