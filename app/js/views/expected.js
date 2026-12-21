// Expected ready chart: chance he is set before the shot against how wide the pass is.
// Data comes from app/data/expected_ready.json, written by creasegis.expected_ready.

const NS = 'http://www.w3.org/2000/svg';
const M = { l: 48, r: 18, t: 34, b: 44 };
const STRIP = 22;   // height of the dot strips above and below the plot

function el(name, attrs = {}, parent) {
  const n = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.append(n);
  return n;
}

// Fixed jitter per shot, so dots don't move between loads.
function jitter(id) {
  let h = 2166136261;
  for (const c of id) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return ((h >>> 0) % 1000) / 1000;
}

export function createExpectedChart(svg, tip, data, { label, onPick }) {
  // A narrower drawing on phones, so the text stays readable when the chart is scaled down.
  const narrow = svg.getBoundingClientRect().width < 560;
  const W = narrow ? 420 : 640;
  const H = narrow ? 320 : 360;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.style.aspectRatio = `${W} / ${H}`;
  const xMax = Math.ceil(Math.max(...data.shots.map((s) => s[1])) / 5) * 5;
  const top = M.t + STRIP;
  const bottom = H - M.b - STRIP;
  const x = (ft) => M.l + (ft / xMax) * (W - M.l - M.r);
  const y = (p) => bottom - (p / 100) * (bottom - top);

  // grid and axes
  const g = el('g', { class: 'xr-axes' }, svg);
  for (const p of [0, 25, 50, 75, 100]) {
    el('line', { x1: M.l, x2: W - M.r, y1: y(p), y2: y(p), class: p === 50 ? 'xr-grid xr-mid' : 'xr-grid' }, g);
    el('text', { x: M.l - 8, y: y(p), class: 'xr-tick', 'text-anchor': 'end', 'dominant-baseline': 'middle' }, g).textContent = `${p}%`;
  }
  for (let ft = 0; ft <= xMax; ft += 5) {
    el('text', { x: x(ft), y: H - M.b + 16, class: 'xr-tick', 'text-anchor': 'middle' }, g).textContent = ft;
  }
  el('text', { x: (M.l + W - M.r) / 2, y: H - 6, class: 'xr-label', 'text-anchor': 'middle' }, g)
    .textContent = 'How far across the pass travels (ft)';
  el('text', { x: M.l, y: M.t - 14, class: 'xr-strip-label' }, g).textContent = 'Set in time';
  el('text', { x: M.l + 2, y: bottom + STRIP / 2 + 2, class: 'xr-strip-label', 'dominant-baseline': 'middle' }, g).textContent = 'Not set in time';

  // 90% interval and expected curve
  const c = data.curve;
  const band = c.map(([ft, , lo]) => `${x(ft).toFixed(1)},${y(lo).toFixed(1)}`)
    .concat([...c].reverse().map(([ft, , , hi]) => `${x(ft).toFixed(1)},${y(hi).toFixed(1)}`));
  el('polygon', { points: band.join(' '), class: 'xr-band' }, svg);
  el('polyline', { points: c.map(([ft, p]) => `${x(ft).toFixed(1)},${y(p).toFixed(1)}`).join(' '), class: 'xr-curve' }, svg);

  // label the curve where it is easy to read
  const last = c[c.length - 1];
  el('text', { x: x(last[0]) - 6, y: y(last[1]) + 22, class: 'xr-curve-label', 'text-anchor': 'end' }, svg)
    .textContent = `Expected: ${Math.round(last[1])}% at ${Math.round(last[0])} ft`;
  const first = c[0];
  el('text', { x: x(first[0]) + 4, y: y(first[1]) + 18, class: 'xr-curve-label' }, svg)
    .textContent = `${Math.round(first[1])}% on the shortest pass`;

  // one dot per shot
  const dots = new Map();
  const dotLayer = el('g', { class: 'xr-dots' }, svg);
  for (const [id, ft, set, xr] of data.shots) {
    const j = jitter(id);
    const cy = set ? M.t + 4 + j * (STRIP - 8) : H - M.b - STRIP + 4 + j * (STRIP - 8);
    const d = el('circle', { cx: x(ft), cy, r: 5, class: set ? 'xr-dot set' : 'xr-dot late', tabindex: 0, role: 'button' }, dotLayer);
    const text = `${label(id)}: pass ${ft.toFixed(1)} ft across, ${set ? 'set in time' : 'not set in time'}. Expected ${Math.round(xr)}%.`;
    d.setAttribute('aria-label', text);
    const show = () => {
      tip.textContent = text;
      tip.hidden = false;
      const box = svg.getBoundingClientRect();
      const px = (x(ft) / W) * box.width;
      const py = (cy / H) * box.height;
      tip.style.left = `${Math.max(4, Math.min(px + 12, box.width - tip.offsetWidth - 4))}px`;
      tip.style.top = `${set ? py + 14 : Math.max(py - tip.offsetHeight - 10, 4)}px`;
    };
    d.addEventListener('pointerenter', show);
    d.addEventListener('focus', show);
    d.addEventListener('pointerleave', () => { tip.hidden = true; });
    d.addEventListener('blur', () => { tip.hidden = true; });
    d.addEventListener('click', () => onPick(id));
    d.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick(id); } });
    dots.set(id, d);
  }

  return {
    setSelected(id) {
      for (const [k, d] of dots) d.classList.toggle('on', k === id);
      const d = dots.get(id);
      if (d) dotLayer.append(d);   // draw on top
    },
  };
}
