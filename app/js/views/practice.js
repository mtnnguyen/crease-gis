// Change over the practice: rolling averages by shot order, one line per block.
// Data comes from app/data/practice.json, written by creasegis.practice_trend.

const NS = 'http://www.w3.org/2000/svg';
const M = { l: 52, r: 18, t: 24, b: 40 };

function el(name, attrs = {}, parent) {
  const n = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.append(n);
  return n;
}

const PANELS = [
  { key: 'set', title: 'Set in time', scale: 100, lo: 0, hi: 100, step: 50, unit: '%' },
  { key: 'gap', title: 'Net given away (sq in)', scale: 1, lo: -100, hi: 200, step: 100, unit: '' },
  { key: 'time', title: 'Pass to shot (s)', scale: 1, lo: 1, hi: 2, step: 0.5, unit: '' },
];

export function createPracticeChart(svg, data) {
  const narrow = svg.getBoundingClientRect().width < 560;
  const W = narrow ? 420 : 640;
  const ph = narrow ? 78 : 86;     // panel height
  const gapH = 30;                 // room for each panel title
  const H = M.t + PANELS.length * (ph + gapH) + M.b;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.style.aspectRatio = `${W} / ${H}`;
  const x = (seq) => M.l + ((seq - 1) / 80) * (W - M.l - M.r);

  // the two blocks of the practice
  const top = M.t;
  const bottom = H - M.b;
  const [g0, g1] = data.blocks.glove;
  const [b0, b1] = data.blocks.blocker;
  el('rect', { x: x(b0 - 0.5), y: top, width: x(b1) - x(b0 - 0.5), height: bottom - top, class: 'pt-block' }, svg);
  const ax = el('g', { class: 'xr-axes' }, svg);
  for (const s of [1, 10, 20, 30, 41, 50, 60, 70, 81]) {
    el('text', { x: x(s), y: bottom + 16, class: 'xr-tick', 'text-anchor': 'middle' }, ax).textContent = s;
  }
  el('text', { x: (M.l + W - M.r) / 2, y: H - 4, class: 'xr-label', 'text-anchor': 'middle' }, ax)
    .textContent = 'Shot in the practice';

  el('text', { x: (x(g0) + x(g1)) / 2, y: top - 8, class: 'xr-strip-label', 'text-anchor': 'middle' }, svg).textContent = 'Glove side';
  el('text', { x: (x(b0) + x(b1)) / 2, y: top - 8, class: 'xr-strip-label', 'text-anchor': 'middle' }, svg).textContent = 'Blocker side';

  PANELS.forEach((p, i) => {
    const y0 = M.t + i * (ph + gapH) + gapH;
    const y = (v) => y0 + ph - ((Math.max(p.lo, Math.min(p.hi, v)) - p.lo) / (p.hi - p.lo)) * ph;
    const g = el('g', {}, svg);
    el('text', { x: M.l, y: y0 - 9, class: 'pt-panel-title' }, g).textContent = p.title;
    for (let v = p.lo; v <= p.hi + 1e-9; v += p.step) {
      el('line', { x1: M.l, x2: W - M.r, y1: y(v), y2: y(v), class: v === 0 && p.lo < 0 ? 'xr-grid pt-zero' : 'xr-grid' }, g);
      el('text', { x: M.l - 8, y: y(v), class: 'xr-tick', 'text-anchor': 'end', 'dominant-baseline': 'middle' }, g)
        .textContent = `${Number.isInteger(v) ? v : v.toFixed(1)}${p.unit}`;
    }
    for (const side of ['glove', 'blocker']) {
      const rows = data.rolling.filter((r) => r.side === side && Number.isFinite(r[p.key]));
      el('polyline', {
        points: rows.map((r) => `${x(r.seq).toFixed(1)},${y(r[p.key] * p.scale).toFixed(1)}`).join(' '),
        class: 'xr-curve pt-line',
      }, g);
    }
  });
}
