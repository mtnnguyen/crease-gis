// How many shots does it take? How sure each number is after n shots, out to 400.
// Data comes from app/data/shots_needed.json, written by creasegis.shots_needed.

const NS = 'http://www.w3.org/2000/svg';
const M = { l: 52, r: 18, t: 24, b: 40 };
const N_MAX = 400;

function el(name, attrs = {}, parent) {
  const n = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.append(n);
  return n;
}

// value of a [n, ...] series at shot count n, from the nearest row at or below it
function at(rows, n) {
  let best = rows[0];
  for (const r of rows) if (r[0] <= n) best = r;
  return best;
}

export function createShotsNeededChart(svg, data, onMove) {
  const narrow = svg.getBoundingClientRect().width < 560;
  const W = narrow ? 420 : 640;
  const ph = narrow ? 84 : 92;
  const gapH = 30;
  const panels = [
    { key: 'set', title: 'Set in time (%)', lo: 40, hi: 100, step: 20, kind: 'funnel' },
    { key: 'late_cost', title: narrow ? 'Extra net when not set (sq in)' : 'Extra net given away when he isn\'t set (sq in)', lo: -50, hi: 250, step: 100, kind: 'funnel' },
    { key: 'found', title: narrow ? 'Model finds wide-pass effect' : 'Model finds the wide-pass effect (% of fits)', lo: 0, hi: 100, step: 50, kind: 'found' },
  ];
  const H = M.t + panels.length * (ph + gapH) + M.b;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.style.aspectRatio = `${W} / ${H}`;
  const x = (n) => M.l + (n / N_MAX) * (W - M.l - M.r);
  const top = M.t;
  const bottom = H - M.b;

  const ax = el('g', { class: 'xr-axes' }, svg);
  for (let p = 1; p * data.practice <= N_MAX; p++) {
    el('line', { x1: x(p * data.practice), x2: x(p * data.practice), y1: top, y2: bottom, class: 'sn-practice' }, ax);
  }
  for (const n of [0, 100, 200, 300, 400]) {
    el('text', { x: x(n), y: bottom + 16, class: 'xr-tick', 'text-anchor': 'middle' }, ax).textContent = n;
  }
  el('text', { x: (M.l + W - M.r) / 2, y: H - 4, class: 'xr-label', 'text-anchor': 'middle' }, ax)
    .textContent = 'Shots (faint lines: each practice of 73)';
  el('text', { x: x(data.practice) + 5, y: top - 8, class: 'xr-strip-label' }, svg).textContent = 'This practice';
  el('line', { x1: x(data.practice), x2: x(data.practice), y1: top, y2: bottom, class: 'sn-now' }, svg);

  const titles = [];
  const labels = el('g', {});
  panels.forEach((p, i) => {
    const y0 = M.t + i * (ph + gapH) + gapH;
    const y = (v) => y0 + ph - ((Math.max(p.lo, Math.min(p.hi, v)) - p.lo) / (p.hi - p.lo)) * ph;
    p.y = y;
    const g = el('g', {}, svg);
    titles.push(el('text', { x: M.l, y: y0 - 9, class: 'pt-panel-title' }, labels));
    for (let v = p.lo; v <= p.hi + 1e-9; v += p.step) {
      el('line', { x1: M.l, x2: W - M.r, y1: y(v), y2: y(v), class: v === 0 && p.lo < 0 ? 'xr-grid pt-zero' : 'xr-grid' }, g);
      el('text', { x: M.l - 8, y: y(v), class: 'xr-tick', 'text-anchor': 'end', 'dominant-baseline': 'middle' }, g)
        .textContent = v;
    }
    if (p.kind === 'funnel') {
      const rows = data.funnel[p.key];
      const upper = rows.map((r) => `${x(r[0]).toFixed(1)},${y(r[2]).toFixed(1)}`);
      const lower = rows.slice().reverse().map((r) => `${x(r[0]).toFixed(1)},${y(r[1]).toFixed(1)}`);
      el('polygon', { points: [...upper, ...lower].join(' '), class: 'xr-band' }, g);
      const v = data.observed[p.key];
      el('line', { x1: x(rows[0][0]), x2: x(N_MAX), y1: y(v), y2: y(v), class: 'xr-curve pt-line' }, g);
    } else {
      for (const [k, cls] of [['same', ''], ['half', ' sn-half']]) {
        el('polyline', {
          points: data.found[k].map((r) => `${x(r[0]).toFixed(1)},${y(r[1]).toFixed(1)}`).join(' '),
          class: `xr-curve pt-line${cls}`,
        }, g);
      }
      el('line', { x1: M.l, x2: W - M.r, y1: y(90), y2: y(90), class: 'xr-grid xr-mid' }, g);
    }
  });

  const cursor = el('line', { y1: top, y2: bottom, class: 'sn-cursor' }, svg);
  svg.append(labels); // panel titles sit above the practice and cursor lines

  function setN(n) {
    n = Math.max(10, Math.min(N_MAX, Math.round(n)));
    cursor.setAttribute('x1', x(n));
    cursor.setAttribute('x2', x(n));
    const s = at(data.funnel.set, n);
    const c = at(data.funnel.late_cost, n);
    const f = at(data.found.same, n);
    const h = at(data.found.half, n);
    titles[0].textContent = `${panels[0].title}: ${Math.round(s[1])} to ${Math.round(s[2])}`;
    titles[1].textContent = `${panels[1].title}: ${Math.round(c[1])} to ${Math.round(c[2])}`;
    titles[2].textContent = narrow ? `${panels[2].title}: ${f[1]}%, ${h[1]}%` : `${panels[2].title}: ${f[1]}% like him, ${h[1]}% half as affected`;
    onMove?.(n);
    return n;
  }

  // drag or hover across the chart to move the cursor
  const toN = (evt) => {
    const box = svg.getBoundingClientRect();
    const px = ((evt.clientX - box.left) / box.width) * W;
    return ((px - M.l) / (W - M.l - M.r)) * N_MAX;
  };
  svg.addEventListener('pointermove', (evt) => setN(toN(evt)));
  svg.addEventListener('pointerdown', (evt) => setN(toN(evt)));
  setN(data.practice);
  return { setN };
}
