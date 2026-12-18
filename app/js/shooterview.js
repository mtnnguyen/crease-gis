// The net as the shooter saw it at release: goalie shadow, open net and the shot's target.
// Net-plane (y, z) in feet maps to screen (X, Y) = (-y, -z), so the shooter's left is on the left.

import { fmt } from './data.js';

const NS = 'http://www.w3.org/2000/svg';

function el(name, attrs, parent) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

function pathOf(polys) {
  let d = '';
  for (const poly of polys) {
    for (const ring of poly) {
      for (let i = 0; i < ring.length; i += 2) d += `${i ? 'L' : 'M'}${-ring[i]},${-ring[i + 1]}`;
      d += 'Z';
    }
  }
  return d;
}

function defs(svg) {
  const d = el('defs', {}, svg);
  const mesh = el('pattern', { id: 'sv-mesh', width: 0.35, height: 0.35, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, d);
  el('path', { d: 'M0,0 L0.35,0 M0,0 L0,0.35', class: 'sv-mesh-line' }, mesh);
  const clip = el('clipPath', { id: 'sv-net' }, d);
  el('rect', { x: -3, y: -4, width: 6, height: 4 }, clip);
}

export function renderShooterView(svg, caption, shot, sil) {
  svg.replaceChildren();
  defs(svg);
  el('rect', { x: -7.5, y: 0, width: 15, height: 1, class: 'sv-ice' }, svg);
  el('line', { x1: -7.5, y1: 0, x2: 7.5, y2: 0, class: 'sv-iceline' }, svg);
  el('rect', { x: -3, y: -4, width: 6, height: 4, fill: 'url(#sv-mesh)', class: 'sv-mouth' }, svg);

  if (!sil) {
    caption.textContent = 'No silhouette for this shot.';
    return;
  }
  el('path', { d: pathOf(sil.open), class: 'sv-open', 'fill-rule': 'evenodd' }, svg);
  el('path', { d: pathOf(sil.body), class: 'sv-body-out', 'fill-rule': 'nonzero' }, svg);
  el('path', { d: pathOf(sil.body), class: 'sv-body', 'clip-path': 'url(#sv-net)' }, svg);
  if (sil.ghost) el('path', { d: pathOf(sil.ghost), class: 'sv-ghost' }, svg);

  el('line', { x1: -3, y1: -2, x2: 3, y2: -2, class: 'sv-split' }, svg);
  el('line', { x1: 0, y1: -4, x2: 0, y2: 0, class: 'sv-split' }, svg);
  el('path', { d: 'M-3,0 L-3,-4 L3,-4 L3,0', class: 'sv-frame' }, svg);

  // zone labels: near side is the shooter's side
  const nearX = shot.side === 'right' ? 1.5 : -1.5;
  const zones = [['near_high', nearX, -3], ['near_low', nearX, -1], ['far_high', -nearX, -3], ['far_low', -nearX, -1]];
  for (const [key, x, y] of zones) {
    if (!Number.isFinite(shot[key])) continue;
    const t = el('text', { x, y: y + 0.12, class: 'sv-zone' }, svg);
    t.textContent = `${Math.round(shot[key])}%`;
  }

  if (Number.isFinite(shot.goal_y) && Number.isFinite(shot.goal_z)) {
    const x = Math.max(-7.2, Math.min(7.2, -shot.goal_y));
    const y = Math.max(-7.1, Math.min(0.5, -shot.goal_z));
    const g = el('g', { class: 'sv-target', transform: `translate(${x},${y})` }, svg);
    el('circle', { r: 0.24 }, g);
    el('path', { d: 'M-0.13,-0.13 L0.13,0.13 M-0.13,0.13 L0.13,-0.13' }, g);
  }

  const parts = [`${fmt('exposed', shot.exposed)} of the net open.`];
  if (shot.on_net === false) parts.push('Shot missed the net.');
  else if (shot.target_exposed === true) parts.push('Shot aimed at open net.');
  else if (shot.target_exposed === false) parts.push('Shot aimed at him.');
  if (Number.isFinite(shot.five_hole)) parts.push(`Five-hole ${Math.round(shot.five_hole)}% open.`);
  if (sil.ghost) parts.push('Dashed: same stance on the angle line at his usual depth.');
  caption.textContent = parts.join(' ');
}
