import {
  CARD_GROUPS, MAP_ORDER, METRICS, badness, describeArea, fmt, has, loadCost, loadExpected, loadEyes, loadInTime, loadBench, loadOwnBest, loadPractice, loadShots, loadShotsNeeded, loadSilhouettes, loadTrack,
  mean, ramp, scaler, sideLabel, worseThan,
} from './core/data.js';
import { openFindings, safeArea, showMap, showShot, theatre, wireLayout } from './layout.js';
import { createCostChart } from './views/cost.js';
import { createExpectedChart } from './views/expected.js';
import { createInTimeChart } from './views/intime.js';
import { createPracticeChart } from './views/practice.js';
import { createShotsNeededChart } from './views/shotsneeded.js';
import { createIceMap } from './views/icemap.js';
import { renderShooterView } from './views/shooterview.js';

const $ = (id) => document.getElementById(id);

const state = {
  shots: [], meta: {}, sil: {}, metric: 'exposed', selected: null, list: [],
  filters: { side: 'all', dist: 'all', onNet: false, worst: false },
};
let iceMap;
let xrChart = null;
let xcChart = null;
let costShots = null;
let itChart = null;
let itShots = null;
let replay = null;
let own = null;            // his best on a similar pass: summary and rows by shot id
let compareOn = false;     // draw that rep in the replay
let pendingTrack = null;
let colour = () => '#c9d1da';

function sessionLine() {
  const { goalie, session_date: d, n_shots: n } = state.meta;
  const date = d ? new Date(`${d}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '';
  $('session-line').textContent = `Goalie ${goalie ?? ''}, practice on ${date}. ${n} shots, all off a pass from behind the net.`;
}

// Net in square inches, said the way a coach would: against a blocker face (8 x 15 in).
function blockers(in2) {
  const b = in2 / 120;
  if (b < 0.4) return 'less than half a blocker face';
  if (b < 0.75) return 'about half a blocker face';
  if (b < 1.25) return 'about a blocker face';
  return `about ${(Math.round(b * 2) / 2).toString()} blocker faces`;
}

const pct = (k, n) => (n ? Math.round((k / n) * 100) : 0);

// How each rep ended: set and on the line, stopped but off the line, or still moving.
// "Set" always means stopped and on the angle line, so the middle case is never called set.
function outcome(s) {
  if (s.not_set) return s.not_set === 'set' ? 'set' : s.not_set === 'off angle' ? 'off' : 'late';
  if (Number.isFinite(s.btp)) return s.btp > 0 ? 'set' : 'late';
  return null;
}
const OUTCOME = {
  set: ['Set in time, on the angle', 'var(--good)'],
  off: ['Stopped in time, but off the angle', 'var(--warn)'],
  late: ['Still sliding when the shot came', 'var(--bad)'],
};

function bars(rows, max = 100) {
  return `<div class="bars">${rows.map(([label, value, text, colour]) => `
    <div class="bar-row"><span class="bar-label">${label}</span>
      <span class="bar-track"><span class="bar-fill" style="width:${Math.max(2, (value / max) * 100).toFixed(1)}%;background:${colour}"></span></span>
      <span class="bar-value">${text}</span></div>`).join('')}</div>`;
}

// The short form of a takeaway, shown as a small tile beside the replay.
function tile(stat, label) {
  return `<button type="button" class="tile" aria-expanded="false"><span class="tile-stat">${stat}</span><span class="tile-label">${label}</span></button>`;
}

function takeaways() {
  const S = state.shots;
  const n = S.length;
  const cards = [];

  // 1. How often he beat the pass.
  const kinds = S.map(outcome);
  if (kinds.some(Boolean)) {
    const count = (k) => kinds.filter((x) => x === k).length;
    const order = ['set', 'off', 'late'].filter((k) => count(k));
    const cells = [...S].map((s, i) => ({ s, k: kinds[i] })).filter((d) => d.k)
      .sort((a, b) => order.indexOf(a.k) - order.indexOf(b.k));
    const waffle = cells.map(({ s, k }) => `<button type="button" class="cell" style="background:${OUTCOME[k][1]}" data-id="${s.id}" aria-label="Shot ${s.seq}: ${OUTCOME[k][0].toLowerCase()}"></button>`).join('');
    cards.push(`<article class="takeaway">
      ${tile(`${count('set')}<small>/${n}</small>`, 'beat the pass')}
      <div class="takeaway-body">
      <h2>He beat the pass on ${count('set')} of ${n} shots</h2>
      <div class="waffle" role="group" aria-label="One square per shot">${waffle}</div>
      <ul class="key-list">${order.map((k) => `<li><span class="swatch" style="background:${OUTCOME[k][1]}"></span>${OUTCOME[k][0]}<b>${count(k)}</b></li>`).join('')}</ul>
      </div>
    </article>`);
  }

  // 2. Where the pass beats him.
  const hot = S.filter((s) => s.cl_btp === 'h');
  const areas = describeArea(hot);
  if (has(S, 'btp') && areas.length) {
    const rest = S.filter((s) => s.cl_btp !== 'h');
    const setN = (g) => g.filter((s) => outcome(s) === 'set').length;
    const a = setN(hot);
    const b = setN(rest);
    const sides = [...new Set(hot.map((x) => x.side))];
    const headline = areas.length > 1 ? 'The pass beats him most in two spots'
      : `The pass beats him most from the ${sideLabel(sides[0]).toLowerCase()}`;
    cards.push(`<article class="takeaway">
      ${tile(`${a}<small>/${hot.length}</small>`, `in time from his ${areas.length > 1 ? 'two trouble spots' : 'trouble spot'}`)}
      <div class="takeaway-body">
      <h2>${headline}</h2>
      <p>Shots from ${areas.join(', and from ')}.</p>
      ${bars([
        ['From there', pct(a, hot.length), `${a} of ${hot.length} in time`, 'var(--bad)'],
        ['Everywhere else', pct(b, rest.length), `${b} of ${rest.length} in time`, 'var(--good)'],
      ])}
      <button type="button" class="link-btn" id="show-hot">Show these on the rink</button>
      </div>
    </article>`);
  }

  // 3. What being late costs, in net given away against the ideal spot.
  const key = has(S, 'gap') ? 'gap' : 'exposed';
  if (has(S, key) && kinds.some((k) => k === 'late')) {
    const toUnits = key === 'gap' ? (v) => (v / 100) * 3456 : (v) => v;
    const avg = (k) => toUnits(mean(S.filter((s, i) => kinds[i] === k).map((s) => s[key]).filter(Number.isFinite)));
    const setV = Math.max(0, avg('set'));
    const lateV = Math.max(0, avg('late'));
    const unit = key === 'gap' ? ' sq in' : '%';
    const max = Math.max(setV, lateV) * 1.1 || 1;
    cards.push(`<article class="takeaway">
      ${tile(`${Math.round(lateV)}${key === 'gap' ? '' : '<small>%</small>'}`, key === 'gap' ? `sq in given away still sliding, ${Math.round(setV)} when set` : `of the net open still sliding, ${Math.round(setV)}% when set`)}
      <div class="takeaway-body">
      <h2>${lateV > setV ? 'Being late costs him net' : 'Being late did not cost him net'}</h2>
      <p>${key === 'gap'
        ? 'Extra net the shooter could see, compared with him standing in the ideal spot. A blocker face (8 by 15 in) is 120 sq in.'
        : 'Average share of the net the shooter could see when the puck left the stick.'}</p>
      ${bars([
        ['Set in time', setV, `${Math.round(setV)}${unit}`, 'var(--good)'],
        ['Still sliding', lateV, `${Math.round(lateV)}${unit}`, 'var(--bad)'],
      ], max)}
      </div>
    </article>`);
  }

  const box = $('takeaways');
  box.innerHTML = cards.join('');
  box.querySelectorAll('.cell').forEach((c) => c.addEventListener('click', () => select(c.dataset.id, { reveal: true })));
  const btn = $('show-hot');
  if (btn) {
    btn.addEventListener('click', () => {
      state.metric = 'btp';
      $('metric-select').value = 'btp';
      resetFilters();
      refresh();
      const worst = [...hot].sort((x, y) => badness('btp', y.btp) - badness('btp', x.btp))[0];
      if (worst) select(worst.id);
      showMap();
    });
  }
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
  return `${sideLabel(s.side).toLowerCase()}, ${Math.round(s.dist)} ft out. ${METRICS[k].label}: ${fmt(k, s[k])}`;
}

function legend() {
  const k = state.metric;
  const m = METRICS[k];
  const hot = state.shots.filter((s) => s[`cl_${k}`] === 'h').length;
  const stops = [0, 0.25, 0.5, 0.75, 1].map((t) => `${ramp(t)} ${t * 100}%`).join(',');
  $('legend').innerHTML = `
    <div class="scale">
      <span class="scale-end">Better than his usual</span>
      <span class="scale-bar" style="background:linear-gradient(to right,${stops})"></span>
      <span class="scale-end">Worse</span>
    </div>
    ${hot ? `<p class="legend-note"><span class="halo-key"></span>Shaded patches are trouble spots: shots there went worse than chance would explain (${hot} shots).</p>` : ''}
    <p class="legend-note">Each dot is one shot, placed where it was taken from. Colour shows ${m.plain ? m.plain.toLowerCase() : m.label.toLowerCase()}.</p>`;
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
    const shape = '<circle r="1.3"/>';
    const where = cl === 'h' ? 'in a trouble spot' : '';
    tr.innerHTML = `<td>${s.seq}</td><td>${s.side === 'left' ? 'Left' : 'Right'}</td>
      <td class="num">${Number.isFinite(s.dist) ? Math.round(s.dist) : '—'}</td>
      <td class="num">${Number.isFinite(s.angle) ? `${Math.round(s.angle)}°` : '—'}</td>
      <td class="num">${fmt(k, s[k])}<svg class="chip" viewBox="-2 -2 4 4" role="img" aria-label="${where || 'not in a trouble spot'}"><g fill="${colour(s)}">${shape}</g></svg></td>`;
    tr.addEventListener('click', () => select(s.id, { reveal: true }));
    tr.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(s.id, { reveal: true }); }
    });
    body.appendChild(tr);
  }
  $('reps-empty').hidden = list.length > 0;
  $('reps-count').textContent = `(${list.length})`;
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
  const bits = [];
  bits.push(`From the ${sideLabel(s.side).toLowerCase()}`);
  if (Number.isFinite(s.dist)) bits.push(`${Math.round(s.dist)} ft out`);
  if (Number.isFinite(s.speed)) bits.push(`${Math.round(s.speed * 0.6818)} mph`);
  let line = `${bits.join(', ')}.`;
  if (s.on_net === true) line += s.saving_part ? ` On net, closest to his ${s.saving_part.replace('_', ' ')}.` : ' On net.';
  else if (s.on_net === false) line += ' Missed the net.';
  $('shot-line').textContent = line;
}


function verdicts(s) {
  // Was he ready?
  const k = outcome(s);
  const call = $('ready-call');
  const track = $('ready-track');
  call.dataset.tone = k ?? '';
  if (k === 'set') {
    call.textContent = 'Yes';
    $('ready-note').textContent = Number.isFinite(s.btp) ? `Set ${s.btp.toFixed(2)} s before the shot.` : 'Set before the shot.';
  } else if (k === 'off') {
    call.textContent = 'Stopped, wrong spot';
    $('ready-note').textContent = 'He stopped moving in time, but not on the line between the puck and the net.';
  } else if (k === 'late') {
    call.textContent = 'No';
    $('ready-note').textContent = Number.isFinite(s.btp) ? `Still sliding ${Math.abs(s.btp).toFixed(2)} s after the puck left the stick.` : 'Still sliding when the shot came.';
  } else {
    call.textContent = '—';
    $('ready-note').textContent = '';
  }
  // expected ready: how often he beats a pass this wide (model fitted on his other shots)
  const ex = $('ready-expect');
  if (Number.isFinite(s.xready) && k) {
    const xr = Math.round(s.xready);
    let judge = '';
    if (k === 'set' && xr < 50) judge = ' A hard one, and he beat it.';
    else if (k !== 'set' && xr >= 75) judge = ' He usually beats this one, so it is worth a look on video.';
    ex.innerHTML = `<span class="expect-bar"><span style="width:${xr}%"></span></span>On passes this wide he is set in time about <b>${xr}%</b> of the time.${judge}`;
    ex.hidden = false;
  } else ex.hidden = true;

  // timeline: -0.5 s (late) .. +1 s (early), shot at the zero mark
  const lo = -0.5;
  const hi = 1;
  const x = (v) => ((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * 100;
  if (Number.isFinite(s.btp)) {
    const a = x(Math.min(0, s.btp));
    const b = x(Math.max(0, s.btp));
    track.innerHTML = `<span class="rt-zero" style="left:${x(0)}%"></span>
      <span class="rt-fill" style="left:${a}%;width:${b - a}%;background:${{ set: 'var(--good)', off: 'var(--warn)', late: 'var(--bad)' }[k] ?? 'var(--muted)'}"></span>
      <span class="rt-end rt-late">Late</span><span class="rt-shot" style="left:${x(0)}%">Shot</span><span class="rt-end rt-early">Early</span>`;
    track.hidden = false;
  } else track.hidden = true;

  // Net open
  $('net-call').textContent = Number.isFinite(s.exposed) ? `${Math.round(s.exposed)}% open` : '—';
  const ng = $('net-goal');
  if (Number.isFinite(s.xgoal)) {
    const now = Math.round(s.xgoal);
    const ideal = Number.isFinite(s.xgoal_ideal) ? Math.round(s.xgoal_ideal) : null;
    ng.innerHTML = `About <b>${now} in 100</b> shots like this would find open net${ideal !== null ? `, against ${ideal} in 100 from the ideal spot` : ''}.`;
    ng.hidden = false;
  } else ng.hidden = true;

  // Right spot: how far off the angle line, short side right, far side left
  const g = $('spot-gauge');
  g.replaceChildren();
  const c = s.centering;
  const spot = $('spot-call');
  if (Number.isFinite(c)) {
    const off = Math.abs(c);
    spot.textContent = off < 0.25 ? 'On the line' : `${off.toFixed(1)} ft off`;
    spot.dataset.tone = off < 0.25 ? 'set' : off < 0.6 ? 'off' : 'late';
    const X = (v) => 110 + Math.max(-2, Math.min(2, v)) * 48;
    g.innerHTML = `<line class="sg-track" x1="14" y1="30" x2="206" y2="30"/>
      <rect class="sg-ok" x="${X(-0.25)}" y="24" width="${X(0.25) - X(-0.25)}" height="12" rx="2"/>
      <line class="sg-line" x1="110" y1="16" x2="110" y2="44"/>
      <circle class="sg-dot" cx="${X(c)}" cy="30" r="7"/>
      <text class="sg-lab" x="14" y="60">Far post</text><text class="sg-lab" x="110" y="60" text-anchor="middle">On the line</text><text class="sg-lab" x="206" y="60" text-anchor="end">Near post</text>`;
    g.setAttribute('aria-label', spot.textContent);
    const notes = [];
    if (off >= 0.25) notes.push(`Off the line toward the ${c > 0 ? 'near' : 'far'} post${c < 0 ? ', so he slid past it and left the short side open' : ''}.`);
    if (Number.isFinite(s.depth_err) && Math.abs(s.depth_err) >= 0.3) notes.push(`${Math.abs(s.depth_err).toFixed(1)} ft ${s.depth_err > 0 ? 'further out than' : 'deeper than'} his usual depth.`);
    if (Number.isFinite(s.gap) && s.gap > 0.5) notes.push(`That gave away ${blockers((s.gap / 100) * 3456)} of net (${Math.round((s.gap / 100) * 3456)} sq in).`);
    $('spot-note').textContent = notes.join(' ') || 'Right where he should be for this shot.';
  } else {
    spot.textContent = '—';
    $('spot-note').textContent = '';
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

// The expected ready model: which passes are hard, and how much to trust that.
async function modelSection() {
  let d;
  try {
    d = await loadExpected();
  } catch (err) {
    return;   // no model output yet: leave the section hidden
  }
  const seq = new Map(state.shots.map((s) => [s.id, s.seq]));
  $('model').hidden = false;   // shown first so the chart can measure its width
  xrChart = createExpectedChart($('xr-chart'), $('xr-tip'), d, {
    label: (id) => `Shot ${seq.get(id) ?? id.split('_').pop()}`,
    onPick: (id) => {
      select(id);
      showShot();
    },
  });
  const cut = Math.round((1 - d.odds_per_ft) * 100);
  const [lo, hi] = d.odds_per_ft_90.map((v) => Math.round((1 - v) * 100)).sort((a, b) => a - b);
  const { model: m, base, tested } = d.fit;
  $('model-facts').innerHTML = `
    <div class="fact">
      <p class="fact-big">${Math.round(d.at_ft['5'])}% <small>on a 5 ft pass</small><br>${Math.round(d.at_ft['20'])}% <small>on a 20 ft pass</small></p>
      <p>His expected chance of being set before the shot. He was set on ${d.n_set} of ${d.n} shots overall.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${cut}% <small>lower odds per extra foot</small></p>
      <p>Each foot the pass travels across cuts his odds of being set by about ${cut}% (90% interval ${lo}% to ${hi}%).</p>
    </div>
    <div class="fact">
      <p class="fact-big">${Math.round(m.auc * 100)}% <small>vs ${Math.round(base.auc * 100)}% for guessing</small></p>
      <p>Shown a rep he made and one he missed, on shots it hadn't seen, the model gives the made one the higher chance ${Math.round(m.auc * 100)}% of the time (AUC ${m.auc.toFixed(2)}, Brier ${m.brier.toFixed(3)} vs ${base.brier.toFixed(3)}). Good for spotting hard passes, not for calling single reps.</p>
    </div>
    <p class="fact-fine">Bayesian logistic regression, each shot scored by a fit on the other ${d.n - 1}. Time to shoot and shot side were tested and left out because they made held-out predictions worse (AUC ${tested.auc.toFixed(2)}). One goalie and one practice, so this is his own baseline. <a href="https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/expected_ready.md">How the model works</a></p>`;
  if (state.selected) xrChart.setSelected(state.selected);
}

// Expected cost per pass: the net a pass that wide should cost him, against what it did.
const shotLabel = (id) => {
  const s = state.shots.find((r) => r.id === id);
  return `Shot ${s ? s.seq : id.split('_').pop()}`;
};
const in2 = (v) => `${Math.round(v)} sq in`;

function costThisShot(id) {
  const box = $('cost-shot');
  const s = costShots?.get(id);
  if (!box || !s) return;
  const [, ft, set, xg, late, actual] = s;
  const diff = actual - xg;
  const call = Math.abs(diff) < 25 ? 'about what the pass would lead you to expect'
    : diff > 0 ? `${in2(diff)} more than expected` : `${in2(-diff)} less than expected`;
  box.innerHTML = `
    <p class="fact-big">${in2(xg)} <small>expected, fitted without this shot</small><br>${in2(actual)} <small>given away</small></p>
    <p>${shotLabel(id)}: the pass went ${ft.toFixed(1)} ft across and he was ${set ? 'set in time' : 'not set in time'}. ${in2(late)} of the expected cost comes from the chance he isn't set on a pass that wide. He gave away ${call}.</p>`;
}

// Open the findings at one section: on the sheet on a wide screen, in the page otherwise.
function showFinding(id) {
  const sec = $(id);
  if (!sec) return;
  if (theatre.matches) {
    openFindings(true);
    const body = $('findings-body');
    body.scrollTo({ top: sec.offsetTop - body.offsetTop });
  } else {
    sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

// The research question in one card, put first: how much harder a wide pass makes the shot.
function difficultyCard(d) {
  const a5 = d.at_ft['5'].late[0];
  const a20 = d.at_ft['20'].late[0];
  const max = Math.max(a5, a20) * 1.1 || 1;
  const sq = (v) => `${Math.round(v)} sq in`;
  $('takeaways').insertAdjacentHTML('afterbegin', `<article class="takeaway">
      ${tile(`${Math.round(a20)}`, `sq in expected on a 20 ft pass, ${Math.round(a5)} on a 5 ft pass`)}
      <div class="takeaway-body">
      <h2>A wide pass makes the shot harder</h2>
      <p>The further the pass travels across, the less often he is set before the shot, and the more net the shooter sees when he isn't. Put together, this is the net we'd expect a pass to cost him through being late.</p>
      ${bars([
        ['5 ft pass', a5, sq(a5), 'var(--good)'],
        ['20 ft pass', a20, sq(a20), 'var(--bad)'],
      ], max)}
      <button type="button" class="link-btn" id="show-cost">See how it's worked out</button>
      </div>
    </article>`);
  $('show-cost').addEventListener('click', () => showFinding('cost'));
}

async function costSection() {
  let d;
  try {
    d = await loadCost();
  } catch (err) {
    return;   // no model output yet: leave the section hidden
  }
  costShots = new Map(d.shots.map((r) => [r[0], r]));
  $('cost').hidden = false;   // shown first so the chart can measure its width
  difficultyCard(d);
  xcChart = createCostChart($('xc-chart'), d);
  const a5 = d.at_ft['5'];
  const a20 = d.at_ft['20'];
  const [c, clo, chi] = d.cost_not_set;
  $('cost-facts').innerHTML = `
    <div class="fact">
      <p class="fact-big">${in2(a5.late[0])} <small>on a 5 ft pass</small><br>${in2(a20.late[0])} <small>on a 20 ft pass</small></p>
      <p>Expected net the pass costs him through not being set in time (90% intervals ${Math.round(a5.late[1])} to ${Math.round(a5.late[2])} and ${Math.round(a20.late[1])} to ${Math.round(a20.late[2])}). On the average pass in this practice it's ${in2(d.mean_late[0])} of the ${in2(mean(d.shots.map((r) => r[5])))} he gave away.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${in2(c)} <small>more when not set</small></p>
      <p>He gives away ${in2(d.gap_not_set[0])} on average when he isn't set in time and ${in2(d.gap_set[0])} when he is (90% interval for the difference ${Math.round(clo)} to ${Math.round(chi)} sq in). The whole net is ${d.net_in2.toLocaleString('en')} sq in.</p>
    </div>
    <div class="fact" id="cost-shot"></div>
    <p class="fact-fine">Good as a rating of how hard a pass is and as an average over many passes. It can't call a single rep: on shots it hadn't seen, its error (${d.fit.rmse} sq in) is no better than using his average gap (${d.fit.rmse_base} sq in), because most of the rep-to-rep spread isn't about timing. <a href="https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/expected_cost.md">How it works</a></p>`;

  const worst = [...d.shots].sort((p, q) => (q[5] - q[3]) - (p[5] - p[3])).slice(0, 5);
  $('cost-reps').innerHTML = `
    <h3 class="cost-reps-title">Gave away the most net beyond what the pass explains</h3>
    <ol class="cost-list">${worst.map(([id, ft, set, xg, , actual]) => `
      <li><button type="button" data-id="${id}">
        <span class="cl-shot">${shotLabel(id)}</span>
        <span class="cl-detail">${ft.toFixed(1)} ft pass, ${set ? 'set' : 'not set'}</span>
        <span class="cl-num">${in2(actual)} <small>vs ${in2(xg)} expected</small></span>
      </button></li>`).join('')}
    </ol>`;
  $('cost-reps').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-id]');
    if (!b) return;
    select(b.dataset.id);
    showShot();
  });
  if (state.selected) {
    xcChart.setSelected(state.selected, shotLabel(state.selected));
    costThisShot(state.selected);
  }
}

// Can he get there in time: the time the play gives him against the time he needs.
const secs = (v) => `${v.toFixed(2)} s`;

function inTimeThisShot(id) {
  const box = $('it-shot');
  const s = itShots?.get(id);
  if (!box || !s) return;
  const [, puck, best, usual, set, , , , dist, ft, why] = s;
  const left = puck - usual;
  const ended = set ? 'He was set in time.' : why === 'still moving' ? 'He was still sliding at the shot.' : 'He stopped, but off the angle line.';
  const call = left >= 0 ? `${secs(left)} to spare at his usual pace` : best <= puck ? `${secs(-left)} short at his usual pace, in reach only at his best` : 'out of reach even at his best';
  box.innerHTML = `
    <p class="fact-big">${secs(puck)} <small>the play gave him</small><br>${secs(usual)} <small>he needed at his usual pace</small></p>
    <p>${shotLabel(id)}: a ${ft.toFixed(1)} ft pass that left his spot ${dist.toFixed(1)} ft away. At his best he needed ${secs(best)}, so this was ${call}. ${ended}</p>`;
}

async function inTimeSection() {
  let d;
  try {
    d = await loadInTime();
  } catch (err) {
    return;   // no output yet: leave the section hidden
  }
  itShots = new Map(d.shots.map((r) => [r[0], r]));
  $('intime').hidden = false;
  itChart = createInTimeChart($('it-chart'), $('it-tip'), d, {
    label: shotLabel,
    onPick: (id) => {
      select(id);
      showShot();
    },
  });
  const inReach = d.counts['in reach'];
  const best = d.counts['only at his best'];
  const out = d.counts['out of reach'][0];
  const pct = (v) => `${Math.round(v * 100)}%`;
  $('intime-facts').innerHTML = `
    <div class="fact">
      <p class="fact-big">${inReach[0]} of ${d.n} <small>in reach at his usual pace</small></p>
      <p>${out === 0 ? 'No pass was out of reach for his best push.' : `${out} were out of reach even at his best.`} ${best[0]} needed better than his usual (90% interval ${best[1]} to ${best[2]}). At his best he could have been set before the shooter had the puck on ${d.catch_at_best === 1 ? 'every pass' : `${pct(d.catch_at_best)} of passes`}.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${secs(d.spare['still moving'])} <small>spare when still sliding</small><br>${secs(d.spare['off angle'])} <small>when he stopped off the line</small></p>
      <p>Median spare time on his ${d.n_late} late reps. The ${d.late_reason['still moving']} sliding reps were tight. The ${d.late_reason['off angle']} off-the-line reps had the time: he got there and stopped in the wrong spot. Wide passes don't come faster, they need more travel, so his spare time drops from ${secs(d.spare.short)} to ${secs(d.spare.wide)}.</p>
    </div>
    <div class="fact" id="it-shot"></div>
    <p class="fact-fine">His usual clock is a little quick: on reps he made, the real move took ${secs(d.calibration_s)} longer. Slowed by that much, all ${d.late_reason['off angle']} off-the-line reps are still in reach and ${d.slowed_in_reach['still moving']} of ${d.late_reason['still moving']} sliding ones. It says whether the time was there, not whether he'll use it: as a predictor of being set it ranks reps worse than pass width (AUC ${d.auc.margin.toFixed(2)} vs ${d.auc.width.toFixed(2)}). One goalie, one practice. <a href="https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/in_time.md">How it works</a></p>`;
  if (state.selected) {
    itChart.setSelected(state.selected);
    inTimeThisShot(state.selected);
  }
}

// Coach follow-ups: does his head lead his push, and where do shots go when he's late?
async function eyesSection() {
  let d;
  try {
    d = await loadEyes();
  } catch (err) {
    return;   // no output yet: leave the section hidden
  }
  const [lk, ln] = d.short_late;
  const [sk, sn] = d.short_set;
  $('eyes-facts').innerHTML = `
    <h3>His eyes beat the pass</h3>
    <div class="fact">
      <p class="fact-big">${d.head_on_s.toFixed(2)} s <small>his head is on the shooter</small><br>${d.puck_arrives_s.toFixed(2)} s <small>the puck gets there</small></p>
      <p>Typical times from the start of the pass. His head points at the shooter about half a second before the puck arrives, on ${d.head_first_n} of ${d.n} reps. At that moment the puck is still about ${d.puck_off_deg}° away from the shooter, so he's reading where the pass is going, not following the puck.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${d.head_before_push_s.toFixed(2)} s <small>head turns before the push</small></p>
      <p>His head starts to turn before his hips push on ${d.head_before_push_n} of the ${d.push_n} reps where he pushed, and reaches the shooter about ${d.head_before_shoulders_s.toFixed(2)} s ahead of his shoulders. At the shot it's typically within ${d.head_off_release_deg}° of the shooter.</p>
    </div>
    <div class="fact">
      <p class="fact-big">No link <small>to being set in time</small></p>
      <p>He was set in time on ${d.set_rate_head_first}% of reps when his head turned first and ${d.set_rate_push_first}% when his push did, but that gap goes away once you allow for how much time he had and how far the pass moved across (p = ${d.p_head_first.toFixed(2)}). His read is already early. When he's late, the read isn't the slow part.</p>
    </div>`;
  $('slide-facts').innerHTML = `
    <h3>When he's late, the short side opens</h3>
    <div class="fact">
      <p class="fact-big">${d.sliding_to_short_n} of ${d.sliding_n} <small>slides head for the short-side post</small></p>
      <p>When his hips are still drifting sideways at the shot (${d.sliding_n} of ${d.n} reps: any drift of 1 ft/s or more, a much looser test than "still sliding", which takes 3 ft/s), he's almost always moving toward the post on the shooter's side. Measured from his hips, most of those shots (${d.behind_n} of ${d.sliding_n}) still crossed on the side he was moving away from.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${pct(lk, ln)}% <small>short side when he's late</small><br>${pct(sk, sn)}% <small>when he's set</small></p>
      <p>Being late didn't send more shots back against the slide. Measured from the middle of the net, late reps went to the short side more often, to the net he hadn't covered yet: ${lk} of ${ln} late reps against ${sk} of ${sn} set reps (p = ${d.p_short.toFixed(2)}).</p>
    </div>
    <p class="fact-fine">Read this one as a lean, not a rule. Counting only shots on net it's ${d.short_late_on_net[0]} of ${d.short_late_on_net[1]} against ${d.short_set_on_net[0]} of ${d.short_set_on_net[1]} (p = ${d.p_short_on_net.toFixed(2)}). On late reps his hips are also further off the puck line, which opens the short side by itself, and once that's allowed for the difference isn't clear (p = ${d.p_short_adjusted.toFixed(2)}). These are practice shooters, who may not be reading him at all. <a href="https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/eyes_and_slide.md">How it was measured</a></p>`;
  $('eyes').hidden = false;
}

// His numbers next to published research, only where they measure about the same thing.
async function benchSection() {
  let d;
  try {
    d = await loadBench();
  } catch (err) {
    return;   // no output yet: leave the section hidden
  }
  const nhl = d.nhl;
  const [wk, wn] = d.set_wide;
  const [sk, sn] = d.set_short;
  const link = (href, text) => `<a href="${href}">${text}</a>`;
  const a3z25 = link('https://allthreezones.substack.com/p/the-other-55', '2025 playoffs (All Three Zones)');
  const lukan = link('https://www.nhl.com/kraken/news/analytics-with-alison-dangerous-passes-327627898', 'the Passing Project');
  const noGoalie = link('https://www.nhl.com/kraken/news/seattle-kraken-analytics-with-alison-expected-goal-models-328756620', 'has no goalie position');
  $('bench-nhl').innerHTML = `
    <h3>His drill is an NHL danger pass</h3>
    <div class="fact">
      <p class="fact-big">${Math.min(nhl.nhl_behind_net_sh_2016, nhl.nhl_behind_net_sh_2025).toFixed(1)} to ${Math.max(nhl.nhl_behind_net_sh_2016, nhl.nhl_behind_net_sh_2025)}% <small>NHL shooting after a pass from behind the net, in two samples</small><br>${nhl.nhl_no_pass_sh}% <small>with no pass and no rebound</small></p>
      <p>Every pass in this drill comes from the corner, below or just above the goal line, to a shooter on the same side. NHL trackers rate that pass among the most dangerous: in the ${a3z25} it went in ${nhl.nhl_behind_net_sh_2025}% of the time at 5v5, against ${nhl.nhl_forecheck_sh_2025}% for all shots off the forecheck. In older tracking from ${lukan} it was ${nhl.nhl_behind_net_sh_2016}%, behind only cross-slot passes, and shots with no pass and no rebound went in ${nhl.nhl_no_pass_sh}% of the time. The samples differ, but all of them put it well above a shot with no pass. <span class="tag">Context</span></p>
    </div>
    <div class="fact">
      <p class="fact-big">${pct(wk, wn)}% <small>set on passes ${d.wide_ft} ft or more across</small><br>${pct(sk, sn)}% <small>on shorter ones</small></p>
      <p>Public NHL data ${noGoalie}, so those numbers can't say what the pass does to the goalie. His tracking can: the wider it goes, the less often he is set when the shot comes. That is one way the pass hurts a goalie. It doesn't prove it's why NHL shooters score on it.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${d.crosses_middle} of ${d.n} <small>passes cross the middle</small></p>
      <p>None of the passes cross the royal road, the line up the middle of the ice from the net, so royal road numbers (${nhl.nhl_royal_road_sh_2016}% to ${nhl.nhl_royal_road_sh_2025}% in the NHL) don't describe this drill. And with no goals or saves in the data, there's no shooting percentage for the drill to set beside theirs.</p>
    </div>`;
  const panchuk = link('https://doi.org/10.1080/17461391.2016.1156160', 'Panchuk, Vickers and Hopkins (2017)');
  const dunne = link('https://doi.org/10.3390/sports10060096', 'Dunne, Holmes and Lockwood (2022)');
  const bell = link('https://doi.org/10.1123/ijspp.3.1.80', 'Bell et al. (2008)');
  const lauk = link('https://doi.org/10.1007/s11332-026-01774-x', 'Laukkanen et al. (2026)');
  $('bench-goalie').innerHTML = `
    <h3>Him against published goalie studies</h3>
    <div class="fact">
      <p class="fact-big">${Math.round(d.shot_fps)} ft/s <small>his shooters' median shot</small><br>${Math.round(d.lab_shot_fps)}+ ft/s <small>varsity and pro shooters in a lab study</small></p>
      <p>In ${panchuk}, wrist shots from 10 m took 361 ms to reach university goalies, at least ${Math.round(d.lab_shot_fps)} ft/s on average. The shots he faced were as fast, so the drill's shots aren't soft. <span class="tag">Same measure</span></p>
    </div>
    <div class="fact">
      <p class="fact-big">${d.push_fps.toFixed(1)} ft/s <small>his push, start to set</small><br>${d.slide_fps[0]} to ${d.slide_fps[1]} ft/s <small>a butterfly slide</small></p>
      <p>The only published goalie sideways speed we found is a butterfly slide by one goalie on synthetic ice (${dunne}). He crosses upright, so it isn't the same move: read it for size, not as faster. We found no published T-push or shuffle speed. <span class="tag">For scale</span></p>
    </div>
    <div class="fact">
      <p class="fact-big">${d.moves} <small>reps where he moved a foot or more</small><br>${d.nhl_moves_game} <small>lateral moves in an NHL game</small></p>
      <p>From video of 24 NHL goalies (${bell}). The two counts aren't defined the same way. The point is only that this one practice holds a lot of crease-to-angle movement. <span class="tag">Context</span></p>
    </div>
    <p class="fact-fine">Not compared: eye-tracking studies of where goalies look before the shot (${lauk}) need eye trackers, and this data has head direction only. The butterfly drop speed in ${dunne} starts from a full stance, while he is already sunk at the release (hips ${d.hip_release_ft} ft up) and drops only another ${d.hip_drop_in} in.</p>`;
  $('bench-sources').innerHTML = `The NHL shooting percentages are hand-tracked by analysts and published online, not peer reviewed. Every number and its source: ${link('https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/published_numbers.csv', 'published_numbers.csv')}. ${link('https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/benchmarks.md', 'How each comparison was made')}`;
  $('bench').hidden = false;
}

// Change over the practice: did anything get worse as he went? Pass width held fixed.
async function practiceSection() {
  let d;
  try {
    d = await loadPractice();
  } catch (err) {
    return;   // no output yet: leave the section hidden
  }
  $('practice').hidden = false;   // shown first so the chart can measure its width
  createPracticeChart($('pt-chart'), d);
  const w = d.pass_width;
  const t = d.glove_thirds;
  const best = Math.min(...Object.values(w).map((r) => r[4]));
  $('practice-facts').innerHTML = `
    <div class="fact">
      <p class="fact-big">Nothing got worse</p>
      <p>Holding pass width fixed, over a 40-shot block he was set in time ${Math.round(w.set[0])} percentage points more often and gave away ${in2(-w.gap[0])} less net. His readiness score and the time it took him to get set didn't move clearly. The one measure that moved the way tired legs would is his push, about ${Math.abs(w.push[0]).toFixed(1)} ft/s softer, yet he got set sooner, not later. None of the five clears the bar once you allow for checking five at once (adjusted p ${best.toFixed(2)} or more).</p>
    </div>
    <div class="fact">
      <p class="fact-big">${Math.round(-w.readiness[5])} points <small>most his readiness could have dropped</small></p>
      <p>The most fatigue these shots still allow over a block (one-sided 95%): readiness down ${Math.round(-w.readiness[5])} points, ${w.set_clock[5].toFixed(2)} s slower to get set. There's no room at all for his set rate to fall or for more net given away.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${t.late.set}% <small>set in time, shots ${t.late.from} to ${t.late.to}</small></p>
      <p>Late in the glove-side block he was set on ${t.late.set}% of shots, up from ${t.early.set}%, and pushed softer (${t.late.push} vs ${t.early.push} ft/s). The shooters also shot from further out (${t.late.dist} vs ${t.early.dist} ft) and gave him more time (${t.late.time.toFixed(2)} vs ${t.early.time.toFixed(2)} s). With distance and time held fixed he still got set sooner and gave away less net late in that block, but it's one stretch of one practice.</p>
    </div>
    <p class="fact-fine">Each measure is fitted against shot order with shot side and pass width in the model, so the trend comes from inside each block. p-values come from shuffling shot order within each block. Warm-up and learning the drill look the same in this data. <a href="https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/practice_trend.md">How it works</a></p>`;
}


// His best rep on a similar pass. Row layout from own_best.py: id, best id,
// best set, any similar set, similar ids, similar set count, match (release ft,
// width ft, clock s), set from pass (this, best), then [this, best, usual] for
// head on shooter, push start, hardest push, hip speed at the shot, offset from
// the puck line (ft, + short side), net given away, beat-the-pass margin.
const OWN = { head: 11, push: 12, peak: 13, hips: 14, line: 15, gap: 16, btp: 17 };
const seqOf = (id) => state.shots.find((r) => r.id === id)?.seq ?? id.split('_').pop();

function lineText(ft) {
  if (!Number.isFinite(ft)) return '—';
  const inch = Math.round(Math.abs(ft) * 12);
  if (inch < 1) return 'on it';
  return ft < 0 ? `${inch} in past` : `${inch} in short`;
}

function readyText(v) {
  if (!Number.isFinite(v)) return '—';
  return v > 0 ? `${v.toFixed(2)} s early` : `${Math.abs(v).toFixed(2)} s late`;
}

function ownThisShot(id) {
  const card = $('v-best');
  const r = own?.rows.get(id);
  if (!r) { card.hidden = true; return; }
  card.hidden = false;
  const [, bestId, bestSet, , , simSet, dRel, dW, dT] = r;
  const bn = seqOf(bestId);
  const [gap, bGap, uGap] = r[OWN.gap];
  const s = state.shots.find((x) => x.id === id);
  const k = s ? outcome(s) : null;
  const call = $('best-call');
  // Lead with his usual on the same look: the best of five always looks good,
  // and against a best below zero the gap reads bigger than the rep was.
  const diff = gap - bGap;
  const overUsual = gap - uGap;
  if (diff <= 25 && k === 'set') {
    call.textContent = 'As good as his best';
    call.dataset.tone = 'set';
  } else if (diff <= 25) {
    call.textContent = 'Late, but no more net';
    call.dataset.tone = 'off';
  } else if (overUsual <= 25) {
    call.textContent = 'About his usual';
    call.dataset.tone = k === 'set' ? 'set' : 'off';
  } else {
    call.textContent = `+${Math.round(overUsual)} sq in vs his usual`;
    call.dataset.tone = overUsual > 120 ? 'late' : 'off';
  }
  const w = Math.abs(dW) < 0.5 ? 'about as wide' : `${Math.abs(dW).toFixed(1)} ft ${dW > 0 ? 'narrower' : 'wider'}`;
  const t = Math.abs(dT) < 0.05 ? 'about the same time to shoot' : `${Math.abs(dT).toFixed(2)} s ${dT > 0 ? 'less' : 'more'} time to shoot`;
  $('best-note').textContent = `Shot ${bn} is his best of the five most similar passes: shot from ${dRel.toFixed(1)} ft away, a pass ${w}, ${t}. ${bestSet
    ? `He was set in time on ${simSet} of the five.` : 'He was set in time on none of the five, so this is just the one that gave away the least net.'}`;
  $('best-col').textContent = `Shot ${bn}`;
  const rows = [
    ['Head on the shooter', OWN.head, (v) => `${v.toFixed(2)} s`, 'after the pass'],
    ['Push started', OWN.push, (v) => `${v.toFixed(2)} s`, 'after the pass'],
    ['Hardest push', OWN.peak, (v) => `${v.toFixed(1)} ft/s`],
    ['Hips at the shot', OWN.hips, (v) => `${v.toFixed(1)} ft/s`],
    ['Against the puck line', OWN.line, lineText],
    ['Ready', OWN.btp, readyText],
    ['Net given away', OWN.gap, (v) => in2(v)],
  ];
  const cell = (f, v) => (Number.isFinite(v) ? f(v) : '—');
  $('best-table').tBodies[0].innerHTML = rows.map(([label, j, f]) => {
    const [a, b, u] = r[j];
    // flag this shot where it is clearly worse than both his best and his usual
    let off = false;
    if (j === OWN.gap) off = a - Math.min(b, u) > 60;
    if (j === OWN.btp) off = a < 0 && b > 0;
    if (j === OWN.line) off = Math.abs(a) > Math.max(Math.abs(b), Math.abs(u)) + 0.25;
    if (j === OWN.push || j === OWN.head) off = a - Math.max(b, u) > 0.1;
    if (j === OWN.hips) off = a >= 3 && b < 3;
    return `<tr><th scope="row">${label}</th><td class="num${off ? ' vs-off' : ''}">${cell(f, a)}</td><td class="num vs-best">${cell(f, b)}</td><td class="num">${cell(f, u)}</td></tr>`;
  }).join('');
  $('best-show').textContent = compareOn ? `Hide shot ${bn} in the replay` : `Show shot ${bn} in the replay`;
  $('best-go').textContent = `Watch shot ${bn}`;
  $('best-go').dataset.id = bestId;
  $('best-key-text').textContent = `Shot ${bn}, his best on a similar pass, started at the same moment of the pass. Dashed mark: when he was set on it`;
}

// Draw the best similar rep in the replay beside this one.
async function showCompare(id) {
  const r = own?.rows.get(id);
  $('best-key').hidden = !(compareOn && r);
  if (!replay) return;
  if (!compareOn || !r) { replay.compare(null); return; }
  try {
    const tr = await loadTrack(r[1]);
    if (state.selected !== id || !compareOn) return;
    replay.compare(tr, { setAt: r[10], label: `Shot ${seqOf(r[1])} set` });
  } catch (err) {
    replay.compare(null);
  }
}

async function ownSection() {
  let d;
  try {
    d = await loadOwnBest();
  } catch (err) {
    return;   // no output yet: leave the section and the card hidden
  }
  own = { ...d.summary, rows: new Map(d.shots.map((r) => [r[0], r])) };
  const S = own;
  const [cPush, pPush] = S.corr.push_start_s;
  const [cPeak, pPeak] = S.corr.peak_hip_speed_fps;
  const [cHead] = S.corr.head_on_shooter_s;
  const [cLine, pLine] = S.corr.angle_offset_short_ft;
  const [cDist] = S.corr.distance_to_spot_ft;
  const st = S.still;
  $('own-facts').innerHTML = `
    <h3>He has already done it</h3>
    <div class="fact">
      <p class="fact-big">${S.late_best_set} of ${S.n_late} <small>late reps have a set rep on a similar pass</small></p>
      <p>On every rep where he wasn't set in time, one of the five most similar passes in the same practice was one he beat. So the bar for each of those reps is one he has already cleared in the same drill.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${in2(S.late_extra_vs_usual_in2)} <small>more than his usual on the same look</small></p>
      <p>Median extra net his late reps gave away against the middle of their five similar passes (${in2(S.late_extra_vs_best_in2)} against the best of the five, which flatters the comparison). On the reps where he was set it was ${in2(S.set_extra_vs_usual_in2)}.</p>
    </div>
    <p class="fact-fine">Similar passes: same side of the net, then the closest five by shot spot, pass width and time from pass to shot, each scaled by its spread. Typical match: shot taken ${S.match.release_ft} ft away, pass ${S.match.width_ft} ft wider or narrower, ${S.match.clock_s.toFixed(2)} s more or less time. How often he was set on those five ranks his reps better than five random reps from the same side (AUC ${S.auc.toFixed(2)} vs ${S.auc_random.toFixed(2)}, p = ${S.auc_p.toFixed(3)}), so similar looks do play alike.</p>`;
  $('own-why').innerHTML = `
    <h3>What changes on his bad reps: the stop</h3>
    <div class="fact">
      <p class="fact-big">The stop <small>not the start or the push</small></p>
      <p>Each rep against his usual on the same look. Stopping further past the puck line than usual goes with giving away more net (Spearman ${Math.abs(cLine).toFixed(2)} between how far past and the extra net, adjusted p = ${pLine.toFixed(3)}): past the line toward the far post, the short side opens. Starting his push later than usual (${cPush.toFixed(2)}, p = ${pPush.toFixed(2)}), pushing softer (${cPeak.toFixed(2)}, p = ${pPeak.toFixed(2)}), getting his head round later (${cHead.toFixed(2)}) or starting further from his spot (${cDist.toFixed(2)}) show no clear link.</p>
    </div>
    <div class="fact">
      <p class="fact-big">+${st.push_start_s[0].toFixed(2)} s <small>later push on the ${st.push_start_s[2]} still-sliding reps</small></p>
      <p>The reps where he was still moving at the shot started their push a touch later than his usual on the same look and his hips were ${st.hip_speed_release_fps[0].toFixed(1)} ft/s faster at the shot. With ${st.push_start_s[2]} reps neither is clear (p = ${st.push_start_s[1].toFixed(2)} and ${st.hip_speed_release_fps[1].toFixed(2)}).</p>
    </div>
    <p class="fact-fine">Net given away is partly built from where he stops, so part of the link with the stop is expected. The useful part is the other side: on the same pass, his bad reps don't start later or push softer than his good ones. Holds with three or seven similar passes instead of five. One goalie, one practice. <a href="https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/own_best.md">How it works</a></p>`;

  const late = d.shots.filter((r) => r[OWN.btp][0] <= 0)
    .sort((p, q) => (q[OWN.gap][0] - q[OWN.gap][1]) - (p[OWN.gap][0] - p[OWN.gap][1])).slice(0, 6);
  $('own-reps').innerHTML = `
    <h3 class="cost-reps-title">Late reps furthest from his best on the same look</h3>
    <ol class="cost-list">${late.map((r) => `
      <li><button type="button" data-id="${r[0]}">
        <span class="cl-shot">${shotLabel(r[0])} against shot ${seqOf(r[1])}</span>
        <span class="cl-detail">${lineText(r[OWN.line][0])} the line vs ${lineText(r[OWN.line][1])}</span>
        <span class="cl-num">${in2(r[OWN.gap][0])} <small>vs ${in2(r[OWN.gap][1])}</small></span>
      </button></li>`).join('')}
    </ol>
    <p class="fact-fine">Net given away is measured against his ideal spot, so below zero means he covered more than that spot would have.</p>`;
  $('own-reps').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-id]');
    if (!b) return;
    compareOn = true;
    $('best-show').setAttribute('aria-pressed', 'true');
    select(b.dataset.id);
    showShot();
  });
  $('own').hidden = false;
  $('best-show').addEventListener('click', () => {
    compareOn = !compareOn;
    $('best-show').setAttribute('aria-pressed', String(compareOn));
    ownThisShot(state.selected);
    showCompare(state.selected);
  });
  $('best-go').addEventListener('click', (e) => select(e.currentTarget.dataset.id));
  if (state.selected) {
    ownThisShot(state.selected);
    showCompare(state.selected);
  }
}

// How many shots does it take? How the numbers settle as reps are added.
async function shotsNeededSection() {
  let d;
  try {
    d = await loadShotsNeeded();
  } catch (err) {
    return;   // no output yet: leave the section hidden
  }
  $('shots').hidden = false;   // shown first so the chart can measure its width
  const N = d.needed;
  const practices = (n) => {
    const p = Math.round((2 * n) / d.practice) / 2;
    if (p <= 1) return 'one practice';
    const word = { 1.5: 'one and a half', 2: 'two', 2.5: 'two and a half', 3: 'three', 3.5: 'three and a half', 4: 'four', 4.5: 'four and a half', 5: 'five' }[p];
    return `${word ?? p} practices`;
  };
  const range = $('sn-range');
  const readout = (n) => {
    $('sn-readout').textContent = `${n} shots`;
    range.value = n;
  };
  const chart = createShotsNeededChart($('sn-chart'), d, readout);
  range.addEventListener('input', () => chart.setN(Number(range.value)));

  // the shot, in practice order, from which the model's interval stayed clear of "no effect"
  let since = null;
  for (let i = d.order.length - 1; i >= 0; i--) {
    if (d.order[i][6] == null || d.order[i][6] >= 1) break;
    since = d.order[i][0];
  }
  const after = d.order.filter((r) => r[0] >= (since ?? 0) + 5 && r[4] != null).map((r) => r[4]);
  const learn = d.learning;
  const nth = (n) => `${n}${[11, 12, 13].includes(n % 100) ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] ?? 'th')}`;
  const set = d.observed.set;
  const now = d.funnel.set.find((r) => r[0] === d.practice);
  $('shots-facts').innerHTML = `
    <div class="fact">
      <p class="fact-big">${N.set_pm10.any} shots <small>to pin any goalie's set rate within 10 points</small></p>
      <p>That's about one practice like this one. On his 73, the ${Math.round(set)}% he was set in time means somewhere from ${Math.round(now[1])}% to ${Math.round(now[2])}%. Halving that to 5 points takes four times the shots, ${N.set_pm5.any}. To tell a goalie who is set 65% of the time from one set 80% takes about ${N.tell_set_15.any} shots each, ${practices(N.tell_set_15.any)}.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${N.wide_found_same.him} shots <small>for the model to find the wide-pass effect 9 times in 10</small></p>
      <p>For a goalie who loses wide passes as much as he does. With 73 shots the chance of finding it was ${N.wide_found_same.share_now}%, and it was found. For a goalie half as affected it takes about ${N.wide_found_half.him}, ${practices(N.wide_found_half.him)}. Refitted after every shot in the order they were taken, the model had found it by the ${nth(since)} shot, and from the ${nth(since + 5)} on its estimate stayed between ${Math.min(...after).toFixed(2)} and ${Math.max(...after).toFixed(2)} per foot.</p>
    </div>
    <div class="fact">
      <p class="fact-big">${N.late_cost_pm30.him} shots <small>to know what being late costs within 30 sq in</small></p>
      <p>Only about one rep in three is late, so this one settles slowest. From this practice it's ${Math.round(d.observed.late_cost)} sq in, give or take ${Math.round(N.late_cost_pm30.now)}. Net given away per shot settles fastest: within 30 sq in after ${N.gap_pm30.him} shots, and ${N.tell_gap_60.any} shots each tell two goalies half a blocker face apart.</p>
    </div>
    <p class="fact-fine">Ranges come from redrawing his shots 2,000 times at each count; the model line from refitting it on simulated shots. Both treat shots as independent reps of the same drill. The model was still getting better when the shots ran out. Fitted on ${learn[0][0]} shots and tested on the rest, it already beats his plain set rate on ${Math.round(100 * learn[0][2])}% of splits, and its edge on held-out shots keeps growing slowly up to ${learn[learn.length - 1][0]} shots. <a href="https://github.com/mtnnguyen/crease-gis/blob/main/reports/methods/shots_needed.md">How it works</a></p>`;
}


async function select(id, { reveal = false } = {}) {
  const s = state.shots.find((d) => d.id === id);
  if (!s) return;
  if (reveal && !theatre.matches) $('shot-title').scrollIntoView({ block: 'start' });
  state.selected = id;
  history.replaceState(null, '', `#${id.split('_').pop()}`);
  $('shot-title').textContent = `Shot ${s.seq}`;
  facts(s);
  verdicts(s);
  metricRows(s);
  renderShooterView($('shooterview'), $('sv-caption'), s, state.sil[id]);
  xrChart?.setSelected(id);
  xcChart?.setSelected(id, shotLabel(id));
  costThisShot(id);
  itChart?.setSelected(id);
  inTimeThisShot(id);
  ownThisShot(id);
  refresh();
  const row = $('reps').querySelector(`tr[data-id="${id}"]`);
  if (row) row.scrollIntoView({ block: 'nearest' });
  const slow = setTimeout(() => replay?.loading('Loading shot'), 150);
  try {
    const track = await loadTrack(id);
    if (state.selected !== id) return;
    iceMap.setTrack(track);
    if (replay) replay.load(track); else pendingTrack = track;
    showCompare(id);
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
    o.textContent = METRICS[k].plain ?? METRICS[k].label;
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
    const { createReplay } = await import('./views/replay3d.js');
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
      safeArea,
    });
    if (pendingTrack) {
      replay.load(pendingTrack);
      if (state.selected) showCompare(state.selected);
    }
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
    $('session-line').textContent = 'The shot data did not load. Rebuild app/data with python -m creasegis.export_app.';
    return;
  }
  $('set-speed').textContent = state.meta.set_speed_fps ?? 3;
  state.metric = MAP_ORDER.find((k) => has(state.shots, k)) ?? 'exposed';
  iceMap = createIceMap($('icemap'), $('map-tip'), (id) => select(id, { reveal: true }));
  sessionLine();
  wireControls();
  takeaways();
  wireTips();
  wireLayout();
  refresh();
  startReplay();
  const fromHash = location.hash.slice(1);
  const start = state.shots.find((s) => s.id.endsWith(`_${fromHash}`)) ?? state.list[0];
  if (start) select(start.id);
  modelSection();
  costSection();
  inTimeSection();
  eyesSection();
  ownSection();
  practiceSection();
  shotsNeededSection();
  benchSection();
}

main();
