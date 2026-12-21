// Can he get there in time: spare time at the release for every rep, by how the rep ended.
// Data comes from app/data/in_time.json, written by creasegis.in_time.

const NS = 'http://www.w3.org/2000/svg';
const M = { l: 18, r: 18, t: 30, b: 44 };

function el(name, attrs = {}, parent) {
  const n = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.append(n);
  return n;
}

function jitter(id) {
  let h = 2166136261;
  for (const c of id) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return ((h >>> 0) % 1000) / 1000;
}

export const ROWS = [
  { key: 'set', label: 'Set at the release', cls: 'set' },
  { key: 'still moving', label: 'Late: still sliding', cls: 'late' },
  { key: 'off angle', label: 'Late: stopped off the line', cls: 'off' },
];

const rowOf = (s) => (s[4] ? 0 : s[10] === 'still moving' ? 1 : 2);

// Shots in the json are [id, puck clock, best clock, usual clock, set 0/1, group,
// chance in reach, chance out of reach, distance ft, pass width ft, late reason].
export function createInTimeChart(svg, tip, data, { label, onPick }) {
  const narrow = svg.getBoundingClientRect().width < 560;
  const W = narrow ? 420 : 640;
  const H = narrow ? 330 : 320;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.style.aspectRatio = `${W} / ${H}`;
  const spare = (s) => s[1] - s[3];
  const spareBest = (s) => s[1] - s[2];
  const xMin = Math.floor(Math.min(...data.shots.map(spare)) * 4) / 4;
  const xMax = Math.ceil(Math.max(...data.shots.map(spareBest)) * 2) / 2;
  const x = (v) => M.l + ((v - xMin) / (xMax - xMin)) * (W - M.l - M.r);
  const rowH = (H - M.t - M.b) / ROWS.length;
  const rowTop = (i) => M.t + i * rowH;

  const g = el('g', { class: 'xr-axes' }, svg);
  for (let v = Math.ceil(xMin * 2) / 2; v <= xMax + 1e-9; v += 0.5) {
    el('line', { x1: x(v), x2: x(v), y1: M.t, y2: H - M.b, class: v === 0 ? 'it-zero' : 'xr-grid' }, g);
    el('text', { x: x(v), y: H - M.b + 16, class: 'xr-tick', 'text-anchor': 'middle' }, g).textContent = v === 0 ? '0' : v.toFixed(1);
  }
  el('text', { x: (M.l + W - M.r) / 2, y: H - 6, class: 'xr-label', 'text-anchor': 'middle' }, g)
    .textContent = 'Spare time at the release at his usual pace (s)';
  el('text', { x: x(0) - 6, y: M.t - 10, class: 'it-zero-label', 'text-anchor': 'end' }, g).textContent = 'Too late';
  el('text', { x: x(0) + 6, y: M.t - 10, class: 'it-zero-label' }, g).textContent = 'Time to spare';
  ROWS.forEach((r, i) => {
    if (i) el('line', { x1: M.l, x2: W - M.r, y1: rowTop(i), y2: rowTop(i), class: 'xr-grid' }, g);
    const n = data.shots.filter((s) => rowOf(s) === i).length;
    el('text', { x: W - M.r, y: rowTop(i) + 14, class: 'xr-strip-label', 'text-anchor': 'end' }, g).textContent = `${r.label} (${n})`;
  });

  const dots = new Map();
  const reach = el('g', {}, svg);
  const layer = el('g', { class: 'xr-dots' }, svg);
  for (const s of data.shots) {
    const [id, puck, best, usual] = s;
    const i = rowOf(s);
    const cy = rowTop(i) + 24 + jitter(id) * (rowH - 34);
    el('line', { x1: x(spare(s)), x2: x(spareBest(s)), y1: cy, y2: cy, class: 'it-reach' }, reach);
    const d = el('circle', { cx: x(spare(s)), cy, r: 5, class: `xr-dot ${ROWS[i].cls}`, tabindex: 0, role: 'button' }, layer);
    const left = puck - usual;
    const text = `${label(id)}: the play gave him ${puck.toFixed(2)} s; at his usual pace he needed ${usual.toFixed(2)} s, at his best ${best.toFixed(2)} s. `
      + (left >= 0 ? `${left.toFixed(2)} s to spare.` : `${(-left).toFixed(2)} s short at his usual pace.`);
    d.setAttribute('aria-label', text);
    const show = () => {
      tip.textContent = text;
      tip.hidden = false;
      const box = svg.getBoundingClientRect();
      const px = (x(spare(s)) / W) * box.width;
      const py = (cy / H) * box.height;
      tip.style.left = `${Math.max(4, Math.min(px + 12, box.width - tip.offsetWidth - 4))}px`;
      tip.style.top = `${Math.max(py - tip.offsetHeight - 10, 4)}px`;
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
      if (d) layer.append(d);
    },
  };
}
