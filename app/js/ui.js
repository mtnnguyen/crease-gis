import {
  CARD_GROUPS, MAP_ORDER, METRICS, badness, describeArea, fmt, has, loadShots, loadSilhouettes, loadTrack,
  mean, median, ramp, scaler, sideLabel, values, worseThan,
} from './data.js';
import { createIceMap } from './icemap.js';
import { renderShooterView } from './shooterview.js';

const $ = (id) => document.getElementById(id);

const state = {
  shots: [], meta: {}, sil: {}, metric: 'exposed', selected: null, list: [],
  filters: { side: 'all', dist: 'all', onNet: false, worst: false },
};
let iceMap;
let replay = null;
let pendingTrack = null;
let colour = () => '#c9d1da';

function sessionLine() {
  const { goalie, session_date: d, n_shots: n } = state.meta;
  const date = d ? new Date(`${d}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
  $('session-line').textContent = `Goalie ${goalie ?? ''}, practice on ${date}. ${n} shots from the slot off a pass from below the goal line.`;
}

function boxScore() {
  const S = state.shots;
  const n = S.length;
  const cols = [['Shots', String(n), `${n} shots with a detected release, of ${state.meta.n_sequences ?? n} sequences`]];
  if (has(S, 'btp')) {
    const k = S.filter((s) => s.btp > 0).length;
    cols.push(['Set before the release', `${k} of ${n}`, 'Beat-the-Pass margin above zero: set before the puck left the stick']);
  } else if (has(S, 'set_time')) {
    const k = S.filter((s) => s.set_time > 0).length;
    cols.push(['Set before the release', `${k} of ${n}`, 'Hips under 3 ft/s at the moment of release']);
  }
  if (has(S, 'exposed')) cols.push(['Net open at release', fmt('exposed', mean(values(S, 'exposed'))), 'Average share of the net the shooter could see']);
  if (has(S, 'gap')) {
    const in2 = Math.round((mean(values(S, 'gap')) / 100) * 3456);
    cols.push(['Net given away, avg', `${in2} in²`, 'Extra net the shooter could see compared with him exactly on the angle line at his usual depth, same stance. The whole net is 3,456 in².']);
  }
  if (has(S, 'btp')) cols.push(['Beat the pass, median', fmt('btp', median(values(S, 'btp'))), METRICS.btp.help]);
  if (has(S, 'reaction')) cols.push(['Time to spare, median (all shots)', fmt('reaction', median(values(S, 'reaction'))), METRICS.reaction.help]);
  const head = $('boxscore').tHead.rows[0];
  const body = $('boxscore').tBodies[0].rows[0];
  head.replaceChildren();
  body.replaceChildren();
  for (const [label, value, title] of cols) {
    const th = document.createElement('th');
    th.scope = 'col';
    th.textContent = label;
    head.appendChild(th);
    const td = document.createElement('td');
    td.textContent = value;
    td.title = title;
    td.dataset.label = label;
    body.appendChild(td);
  }
}

function worstArea() {
  const S = state.shots;
  const box = $('worst-area');
  // Lead with the pass: where it beats him, and how often he is set there vs elsewhere.
  const usePass = has(S, 'btp') && S.some((s) => s.cl_btp === 'h');
  const key = usePass ? 'btp' : (has(S, 'gap') && S.some((s) => s.cl_gap) ? 'gap' : 'exposed');
  const hot = S.filter((s) => s[`cl_${key}`] === 'h');
  const areas = describeArea(hot);
  if (!areas.length) { box.hidden = true; return; }
  if (usePass) {
    const rest = S.filter((s) => s.cl_btp !== 'h');
    const setCount = (g) => g.filter((s) => s.btp > 0).length;
    box.textContent = `The pass beats him most on shots from ${areas.join(', and from ')}. He was set before the release on ${setCount(hot)} of ${hot.length} of those, against ${setCount(rest)} of ${rest.length} everywhere else.`;
  } else {
    const lead = key === 'gap' ? 'He gives away the most net on shots from' : 'He leaves the most net open on shots from';
    const there = fmt(key, mean(values(hot, key)));
    const overall = fmt(key, mean(values(S, key)));
    box.textContent = `${lead} ${areas.join(', and from ')}. Those shots average ${there}, against ${overall} for the session.`;
  }
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'link-btn';
  btn.textContent = 'Show on map';
  btn.addEventListener('click', () => {
    state.metric = key;
    $('metric-select').value = key;
    resetFilters();
    refresh();
    const worst = [...hot].sort((a, b) => badness(key, b[key]) - badness(key, a[key]))[0];
    if (worst) select(worst.id);
    $('map-title').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  box.append(' ', btn);
  box.hidden = false;
}

function resetFilters() {
  Object.assign(state.filters, { side: 'all', dist: 'all', onNet: false, worst: false });
  $('f-side').querySelectorAll('button').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.v === 'all')));
  $('f-dist').value = 'all';
  $('f-onnet').checked = false;
  $('f-worst').setAttribute('aria-pressed', 'false');
}

function filtered() {
  const { side, dist, onNet, worst } = state.filters;
  const [lo, hi] = dist === 'all' ? [-Infinity, Infinity] : dist.split('-').map(Number);
  let list = state.shots.filter((s) => (side === 'all' || s.side === side)
    && (!Number.isFinite(s.dist) || (s.dist >= lo && s.dist < hi))
    && (!onNet || s.on_net === true));
  const k = state.metric;
  list.sort((a, b) => {
    const x = badness(k, a[k]);
    const y = badness(k, b[k]);
    if (!Number.isFinite(x)) return 1;
    if (!Number.isFinite(y)) return -1;
    return y - x;
  });
  if (worst) list = list.filter((s) => Number.isFinite(badness(k, s[k]))).slice(0, 10);
  return list;
}

function describeForTip(s) {
  const k = state.metric;
  return `${sideLabel(s.side).toLowerCase()}, ${Math.round(s.dist)} ft. ${METRICS[k].label} ${fmt(k, s[k])}`;
}

function legend() {
  const k = state.metric;
  const m = METRICS[k];
  const b = values(state.shots, k).sort((x, y) => x - y);
  const q = (p) => b[Math.round((b.length - 1) * p)];
  const ends = m.worse === -1 ? [q(0.95), q(0.05)] : [q(0.05), q(0.95)];
  const counts = { h: 0, c: 0 };
  for (const s of state.shots) if (s[`cl_${k}`]) counts[s[`cl_${k}`]] += 1;
  const stops = [0, 0.25, 0.5, 0.75, 1].map((t) => `${ramp(t)} ${t * 100}%`).join(',');
  const L = $('legend');
  L.innerHTML = `
    <div class="scale">
      <span class="scale-end">Better<br><b>${fmt(k, ends[0])}</b></span>
      <span class="scale-bar" style="background:linear-gradient(to right,${stops})"></span>
      <span class="scale-end">Worse<br><b>${fmt(k, ends[1])}</b></span>
    </div>
    <ul class="shapes">
      <li><svg viewBox="-2 -2 4 4" aria-hidden="true"><path d="M0,-1.5 L1.5,0 L0,1.5 L-1.5,0Z" class="k-hot"/></svg>Hot spot area, ${counts.h} shots</li>
      <li><svg viewBox="-2 -2 4 4" aria-hidden="true"><rect x="-1.05" y="-1.05" width="2.1" height="2.1" class="k-cold"/></svg>Cold spot area, ${counts.c} shots</li>
      <li><svg viewBox="-2 -2 4 4" aria-hidden="true"><circle r="1.05" class="k-ns"/></svg>Neither</li>
    </ul>
    <p class="method">${m.label} at each release point. Hot and cold spots: clusters of worse or better reps than chance would give (${state.meta.hotspot_method ?? 'Getis-Ord Gi*'}).</p>`;
}

function table(list) {
  const k = state.metric;
  $('reps-metric').textContent = METRICS[k].label;
  const body = $('reps').tBodies[0];
  body.replaceChildren();
  for (const s of list) {
    const tr = document.createElement('tr');
    tr.tabIndex = 0;
    tr.dataset.id = s.id;
    tr.setAttribute('aria-selected', String(s.id === state.selected));
    const cl = s[`cl_${k}`];
    const shape = cl === 'h' ? '<path d="M0,-1.6 L1.6,0 L0,1.6 L-1.6,0Z"/>' : cl === 'c' ? '<rect x="-1.15" y="-1.15" width="2.3" height="2.3"/>' : '<circle r="1.15"/>';
    const where = cl === 'h' ? 'in a hot spot area' : cl === 'c' ? 'in a cold spot area' : '';
    tr.innerHTML = `<td>${s.seq}</td><td>${s.side === 'left' ? 'Left' : 'Right'}</td>
      <td class="num">${Number.isFinite(s.dist) ? Math.round(s.dist) : '—'}</td>
      <td class="num">${Number.isFinite(s.angle) ? `${Math.round(s.angle)}°` : '—'}</td>
      <td class="num">${fmt(k, s[k])}<svg class="chip" viewBox="-2 -2 4 4" role="img" aria-label="${where || 'no cluster'}"><g fill="${colour(s)}">${shape}</g></svg></td>`;
    tr.addEventListener('click', () => select(s.id, { reveal: true }));
    tr.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(s.id, { reveal: true }); }
    });
    body.appendChild(tr);
  }
  $('reps-empty').hidden = list.length > 0;
}

function refresh() {
  const k = state.metric;
  const scale = scaler(state.shots, k);
  colour = (s) => ramp(scale(s[k]));
  state.list = filtered();
  iceMap.update({
    shots: state.shots, metric: k, colorOf: colour, visible: new Set(state.list.map((s) => s.id)),
    selected: state.selected, describe: describeForTip,
  });
  legend();
  table(state.list);
}

function facts(s) {
  const dl = $('shot-facts');
  dl.replaceChildren();
  const items = [
    ['Side', s.goalie_side ? `${sideLabel(s.side)}, ${s.goalie_side} side` : sideLabel(s.side)],
    ['Distance', Number.isFinite(s.dist) ? `${Math.round(s.dist)} ft` : '—'],
    ['Angle', Number.isFinite(s.angle) ? `${Math.round(s.angle)}°` : '—'],
    ['Speed', Number.isFinite(s.speed) ? `${Math.round(s.speed * 0.6818)} mph` : '—'],
    ['Result', s.on_net === true ? 'On net' : s.on_net === false ? 'Missed' : '—'],
  ];
  if (s.saving_part) items.push(['Closest part', s.saving_part.replace('_', ' ')]);
  for (const [k, v] of items) {
    const div = document.createElement('div');
    div.innerHTML = '<dt></dt><dd></dd>';
    div.firstChild.textContent = k;
    div.lastChild.textContent = v;
    dl.appendChild(div);
  }
}

// Physical measure shown next to each part of the positioning gap.
function aux(k, s) {
  const f = (v) => Math.abs(v).toFixed(1);
  if (k === 'gap_angle' && Number.isFinite(s.centering)) return `${f(s.centering)} ft off, ${s.centering > 0 ? 'short' : 'far'} side`;
  if (k === 'gap_square' && Number.isFinite(s.squareness)) return `${Math.round(s.squareness)}° off`;
  if (k === 'gap_depth' && Number.isFinite(s.depth_err)) return `${f(s.depth_err)} ft ${s.depth_err > 0 ? 'out from' : 'deeper than'} usual`;
  return '';
}

function metricRow(k, s) {
  const m = METRICS[k];
  const tr = document.createElement('tr');
  if (m.sub) tr.className = 'sub';
  const w = worseThan(state.shots, k, s[k]);
  const rank = Number.isFinite(w)
    ? `<span class="rank" role="img" aria-label="Worse than ${Math.round(w * 100)}% of his reps"><span class="rank-dot" style="left:${(w * 100).toFixed(1)}%;background:${ramp(w)}"></span></span>`
    : '';
  const note = k === 'btp' && s.not_set && s.not_set !== 'set' ? `<span class="note">${s.not_set}</span>` : '';
  const extra = aux(k, s);
  tr.innerHTML = `<th scope="row"><span class="mlabel">${m.label}</span><button type="button" class="info" data-help="${k}" aria-label="What is ${m.label}?">?</button>${extra ? `<span class="aux">${extra}</span>` : ''}</th>
    <td class="num">${fmt(k, s[k])}${note}</td><td class="rankcol">${rank}</td>`;
  return tr;
}

function metricRows(s) {
  const table = $('metrics');
  table.querySelectorAll('tbody').forEach((b) => b.remove());
  const S = state.shots;
  const hide = new Set();
  if (has(S, 'gap_angle')) ['squareness', 'centering', 'depth'].forEach((k) => hide.add(k));
  if (has(S, 'btp')) hide.add('set_time');
  for (const [title, keys] of CARD_GROUPS) {
    const shown = keys.filter((k) => has(S, k) && !hide.has(k));
    if (!shown.length) continue;
    const body = table.createTBody();
    body.insertAdjacentHTML('beforeend', `<tr class="group"><th scope="rowgroup" colspan="3">${title}</th></tr>`);
    for (const k of shown) body.appendChild(metricRow(k, s));
    if (title === 'Timing' && s.beat_max !== undefined) {
      const tr = document.createElement('tr');
      tr.innerHTML = `<th scope="row"><span class="mlabel">Reachable at full effort</span><button type="button" class="info" data-help="beat_max" aria-label="What is reachable at full effort?">?</button></th>
        <td class="num">${s.beat_max ? 'No' : 'Yes'}</td><td></td>`;
      body.appendChild(tr);
    }
  }
}

const stacked = window.matchMedia('(max-width: 1180px)');

async function select(id, { reveal = false } = {}) {
  const s = state.shots.find((d) => d.id === id);
  if (!s) return;
  if (reveal && stacked.matches) $('shot-title').scrollIntoView({ block: 'start' });
  state.selected = id;
  history.replaceState(null, '', `#${id.split('_').pop()}`);
  $('shot-title').textContent = `Shot ${s.seq}`;
  facts(s);
  metricRows(s);
  renderShooterView($('shooterview'), $('sv-caption'), s, state.sil[id]);
  refresh();
  const row = $('reps').querySelector(`tr[data-id="${id}"]`);
  if (row) row.scrollIntoView({ block: 'nearest' });
  const slow = setTimeout(() => replay?.loading('Loading shot'), 150);
  try {
    const track = await loadTrack(id);
    if (state.selected !== id) return;
    iceMap.setTrack(track);
    if (replay) replay.load(track); else pendingTrack = track;
  } catch (err) {
    replay?.loading('Could not load the replay for this shot.');
  } finally {
    clearTimeout(slow);
  }
}

function stepShot(dir) {
  const list = state.list.length ? state.list : state.shots;
  const i = list.findIndex((s) => s.id === state.selected);
  const next = list[(i + dir + list.length) % list.length];
  if (next) select(next.id);
}

function helpText(key) {
  if (key === 'beat_max') return 'Could his fastest push of the session have reached the shot line before the puck? No means the shot was out of reach.';
  return METRICS[key]?.help ?? '';
}

function wireTips() {
  const tip = $('tip');
  let owner = null;
  const show = (btn) => {
    owner = btn;
    tip.textContent = helpText(btn.dataset.help);
    tip.hidden = false;
    const r = btn.getBoundingClientRect();
    const w = tip.offsetWidth;
    tip.style.left = `${Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2))}px`;
    tip.style.top = `${r.bottom + window.scrollY + 6}px`;
    btn.setAttribute('aria-describedby', 'tip');
  };
  const hide = () => {
    if (owner) owner.removeAttribute('aria-describedby');
    owner = null;
    tip.hidden = true;
  };
  const metrics = $('metrics');
  metrics.addEventListener('mouseover', (e) => { const b = e.target.closest('.info'); if (b) show(b); });
  metrics.addEventListener('mouseout', (e) => { if (e.target.closest('.info')) hide(); });
  metrics.addEventListener('focusin', (e) => { const b = e.target.closest('.info'); if (b) show(b); });
  metrics.addEventListener('focusout', hide);
  metrics.addEventListener('click', (e) => {
    const b = e.target.closest('.info');
    if (!b) return;
    if (owner === b && !tip.hidden) hide(); else show(b);
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hide(); });
}

function wireControls() {
  const sel = $('metric-select');
  for (const k of MAP_ORDER) {
    if (!has(state.shots, k)) continue;
    const o = document.createElement('option');
    o.value = k;
    o.textContent = METRICS[k].label;
    sel.appendChild(o);
  }
  sel.value = state.metric;
  sel.addEventListener('change', () => {
    state.metric = sel.value;
    refresh();
    const s = state.shots.find((d) => d.id === state.selected);
    if (s) metricRows(s);
  });
  $('f-side').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    state.filters.side = b.dataset.v;
    $('f-side').querySelectorAll('button').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
    refresh();
  });
  $('f-dist').addEventListener('change', (e) => { state.filters.dist = e.target.value; refresh(); });
  $('f-onnet').addEventListener('change', (e) => { state.filters.onNet = e.target.checked; refresh(); });
  $('f-worst').addEventListener('click', (e) => {
    state.filters.worst = !state.filters.worst;
    e.currentTarget.setAttribute('aria-pressed', String(state.filters.worst));
    refresh();
  });
  $('prev-shot').addEventListener('click', () => stepShot(-1));
  $('next-shot').addEventListener('click', () => stepShot(1));

  document.addEventListener('keydown', (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const t = e.target;
    if (t.matches('input, select, textarea')) return;
    if (t.matches('button, a, tr[tabindex]') && (e.key === ' ' || e.key === 'Enter')) return;
    if (e.key === ' ') { e.preventDefault(); replay?.toggle(); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); replay?.step(e.shiftKey ? 5 : 1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); replay?.step(e.shiftKey ? -5 : -1); }
    else if (e.key === 'j') stepShot(1);
    else if (e.key === 'k') stepShot(-1);
  });
}

async function startReplay() {
  const stage = $('stage');
  try {
    const { createReplay } = await import('./replay3d.js');
    replay = createReplay({
      stage,
      play: $('play'),
      speeds: [...document.querySelectorAll('.speed button')],
      views: [...stage.querySelectorAll('.views button')],
      scrub: $('scrub'),
      marks: $('marks'),
      setband: $('setband'),
      clock: $('clock'),
      phase: $('phase'),
      msg: $('stage-msg'),
      ghostKey: $('ghost-key'),
      setSpeed: state.meta.set_speed_fps ?? 3,
    });
    if (pendingTrack) replay.load(pendingTrack);
  } catch (err) {
    $('stage-msg').textContent = 'The 3D replay needs WebGL and a network connection. The map, shooter view and numbers still work.';
    $('replay').classList.add('is-off');
  }
}

async function main() {
  try {
    const [data, sil] = await Promise.all([loadShots(), loadSilhouettes()]);
    state.meta = data.meta;
    state.shots = data.shots;
    state.sil = sil;
  } catch (err) {
    $('session-line').textContent = 'Could not load the shot data. Regenerate app/data with creasegis.export_app.';
    return;
  }
  $('set-speed').textContent = state.meta.set_speed_fps ?? 3;
  state.metric = MAP_ORDER.find((k) => has(state.shots, k)) ?? 'exposed';
  iceMap = createIceMap($('icemap'), $('map-tip'), (id) => select(id, { reveal: true }));
  sessionLine();
  boxScore();
  worstArea();
  wireControls();
  wireTips();
  refresh();
  startReplay();
  const fromHash = location.hash.slice(1);
  const start = state.shots.find((s) => s.id.endsWith(`_${fromHash}`)) ?? state.list[0];
  if (start) select(start.id);
}

main();
