// Shot map: offensive zone seen from behind the shooters, net at the top.
// Rink (x, y) in feet maps to screen (X, Y) = (-y, -x), so the shooter's left is on the left.

const NS = 'http://www.w3.org/2000/svg';
const GOAL_X = 89;
const HOT = '#d4510f';
const COLD = '#1f5f9e';
const MID_HIP = 12;

function el(name, attrs = {}, parent) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

const P = (x, y) => `${(-y).toFixed(2)},${(-x).toFixed(2)}`;

function drawRink(g) {
  // End boards: 28 ft corner radius, rink 85 ft wide, end boards at x = 100.
  const boards = `M${P(40, 42.5)} L${P(72, 42.5)} A28 28 0 0 1 ${P(100, 14.5)} L${P(100, -14.5)} A28 28 0 0 1 ${P(72, -42.5)} L${P(40, -42.5)}`;
  el('path', { d: `${boards} Z`, class: 'ice' }, g);

  const rings = el('g', { class: 'dist-rings' }, g);
  for (const r of [20, 30, 40]) {
    const a0 = (-80 * Math.PI) / 180;
    const a1 = (80 * Math.PI) / 180;
    const p0 = P(GOAL_X - r * Math.cos(a0), r * Math.sin(a0));
    const p1 = P(GOAL_X - r * Math.cos(a1), r * Math.sin(a1));
    el('path', { d: `M${p0} A${r} ${r} 0 0 1 ${p1}` }, rings);
    const lx = GOAL_X - r * Math.cos(0.42);
    const ly = r * Math.sin(0.42);
    const t = el('text', { x: (-ly).toFixed(2), y: (-lx + 1.6).toFixed(2), class: 'ring-label' }, rings);
    t.textContent = `${r} ft`;
  }

  const red = el('g', { class: 'red-line' }, g);
  el('line', { x1: -36.75, y1: -GOAL_X, x2: 36.75, y2: -GOAL_X }, red);
  for (const cy of [22, -22]) {
    el('circle', { cx: -cy, cy: -69, r: 15 }, red);
    const dx = Math.sqrt(15 ** 2 - 2.79 ** 2);
    for (const hx of [-2.79, 2.79]) {
      el('line', { x1: -cy - dx, y1: -69 + hx, x2: -cy - dx - 2, y2: -69 + hx }, red);
      el('line', { x1: -cy + dx, y1: -69 + hx, x2: -cy + dx + 2, y2: -69 + hx }, red);
    }
    el('circle', { cx: -cy, cy: -69, r: 1, class: 'dot-mark' }, g);
  }

  el('path', { d: `M${P(GOAL_X, 4)} L${P(84.5, 4)} A6 6 0 0 0 ${P(84.5, -4)} L${P(GOAL_X, -4)} Z`, class: 'crease' }, g);
  el('path', { d: `M${P(GOAL_X, 3)} L${P(91.3, 3)} Q${P(92.3, 3)} ${P(92.3, 2)} L${P(92.3, -2)} Q${P(92.3, -3)} ${P(91.3, -3)} L${P(GOAL_X, -3)}`, class: 'net' }, g);

  const lab = el('g', { class: 'side-label' }, g);
  el('text', { x: -38.5, y: -49.5, 'text-anchor': 'start' }, lab).textContent = "Shooter's left";
  el('text', { x: 38.5, y: -49.5, 'text-anchor': 'end' }, lab).textContent = "Shooter's right";
}

function marker(cluster, x, y, parent) {
  if (cluster === 'h') {
    const s = 1.5;
    return el('path', { d: `M${x},${y - s} L${x + s},${y} L${x},${y + s} L${x - s},${y} Z` }, parent);
  }
  if (cluster === 'c') return el('rect', { x: x - 1.05, y: y - 1.05, width: 2.1, height: 2.1 }, parent);
  return el('circle', { cx: x, cy: y, r: 1.05 }, parent);
}

function polyline(points) {
  // points: array of [x, y] or null; nulls split the line
  let d = '';
  let pen = false;
  for (const p of points) {
    if (!p) { pen = false; continue; }
    d += `${pen ? 'L' : 'M'}${P(p[0], p[1])} `;
    pen = true;
  }
  return d.trim();
}

export function createIceMap(svg, tip, onSelect) {
  svg.setAttribute('viewBox', '-40 -100.6 80 52.6');
  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  el('g', { class: 'rink' }, svg);
  drawRink(svg.lastChild);
  const halos = el('g', { class: 'halos' }, svg);
  const trail = el('g', { class: 'trail' }, svg);
  const dots = el('g', { class: 'dots' }, svg);
  const sel = el('g', { class: 'selected' }, svg);
  let current = null;
  svg.addEventListener('pointerleave', () => { tip.hidden = true; });

  function showTip(evt, shot) {
    if (!current) return;
    tip.textContent = '';
    const b = document.createElement('strong');
    b.textContent = `Shot ${shot.seq}`;
    tip.append(b, `: ${current.describe(shot)}`);
    tip.hidden = false;
    const box = svg.parentElement.getBoundingClientRect();
    const x = evt.clientX - box.left;
    const y = evt.clientY - box.top;
    tip.style.left = `${Math.min(x + 12, box.width - tip.offsetWidth - 4)}px`;
    tip.style.top = `${Math.max(y - tip.offsetHeight - 10, 4)}px`;
  }

  function update(state) {
    current = state;
    tip.hidden = true;
    const { shots, metric, colorOf, visible, selected } = state;
    halos.replaceChildren();
    dots.replaceChildren();
    const hotG = el('g', { fill: HOT }, halos);
    const coldG = el('g', { fill: COLD }, halos);
    const ordered = [...shots].sort((a, b) => visible.has(a.id) - visible.has(b.id));
    for (const s of ordered) {
      if (!Number.isFinite(s.rx)) continue;
      const x = -s.ry;
      const y = -s.rx;
      const cl = s[`cl_${metric}`] || '';
      if (cl && visible.has(s.id)) el('circle', { cx: x, cy: y, r: 3.4 }, cl === 'h' ? hotG : coldG);
      if (!visible.has(s.id)) {
        el('circle', { cx: x, cy: y, r: 0.5, class: 'dot-out' }, dots);
        continue;
      }
      const m = marker(cl, x, y, dots);
      m.setAttribute('fill', colorOf(s));
      m.setAttribute('class', `dot${cl ? ` dot-${cl}` : ''}`);
      m.addEventListener('click', () => onSelect(s.id));
      m.addEventListener('pointermove', (e) => showTip(e, s));
      m.addEventListener('pointerleave', () => { tip.hidden = true; });
    }
    sel.replaceChildren();
    const s = shots.find((d) => d.id === selected);
    if (s && Number.isFinite(s.rx)) el('circle', { cx: -s.ry, cy: -s.rx, r: 2.3, class: 'sel-ring' }, sel);
  }

  function setTrack(track) {
    trail.replaceChildren();
    if (!track) return;
    const { p, j, rec, rel, line } = track;
    el('path', { d: polyline(p.slice(0, rec + 1)), class: 'trail-pass' }, trail);
    el('path', { d: polyline(p.slice(rec, rel + 1)), class: 'trail-carry' }, trail);
    el('path', { d: `M${P(line[0][0], line[0][1])} L${P(line[1][0], line[1][1])}`, class: 'trail-shot' }, trail);
    const hips = j.slice(0, rel + 1).map((f) => [f[MID_HIP * 3], f[MID_HIP * 3 + 1]]);
    el('path', { d: polyline(hips), class: 'trail-goalie' }, trail);
    const h = hips[hips.length - 1];
    el('circle', { cx: -h[1], cy: -h[0], r: 0.6, class: 'goalie-dot' }, trail);
  }

  return { update, setTrack };
}
