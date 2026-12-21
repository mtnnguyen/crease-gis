// Loading, metric definitions and the small amount of stats the page needs.

const cache = new Map();

async function getJSON(path) {
  if (!cache.has(path)) {
    cache.set(path, fetch(path).then((r) => {
      if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
      return r.json();
    }));
  }
  return cache.get(path);
}

export const loadShots = () => getJSON('data/shots.json');
export const loadSilhouettes = () => getJSON('data/silhouettes.json');
export const loadTrack = (id) => getJSON(`data/tracks/${id}.json`);
export const loadExpected = () => getJSON('data/expected_ready.json');
export const loadCost = () => getJSON('data/expected_cost.json');
export const loadInTime = () => getJSON('data/in_time.json');
export const loadEyes = () => getJSON('data/eyes_and_slide.json');
export const loadPractice = () => getJSON('data/practice.json');
export const loadOwnBest = () => getJSON('data/own_best.json');
export const loadShotsNeeded = () => getJSON('data/shots_needed.json');
export const loadBench = () => getJSON('data/benchmarks.json');

// worse: +1 if a higher value is worse for the goalie, -1 if lower is worse,
// 0 if neither (depth), 'abs' if distance from zero is worse.
export const METRICS = {
  exposed: {
    label: 'Net open', plain: 'Net the shooter could see', unit: '%', worse: 1, dp: 1, map: true,
    help: "Share of the net mouth the shooter could see at release, after the goalie's body, pads, blocker and glove take their part.",
  },
  ghost: {
    label: 'Net open if ideal', unit: '%', worse: 1, dp: 1,
    help: 'Net the shooter would have seen if he had been exactly on the angle line at his usual depth, in the same stance.',
  },
  xgoal: {
    label: 'Scoring chance', unit: '%', worse: 1, dp: 0,
    help: "How many of 100 shots, spread the way this drill's shooters actually shoot, would hit the net he left open at release. It's before he reacts, so it's a chance, not a goal.",
  },
  xgoal_ideal: {
    label: 'Scoring chance if ideal', unit: '%', worse: 1, dp: 0,
    help: 'The same chance with him in the ideal spot, in the same stance.',
  },
  gap: {
    label: 'Positioning gap', plain: 'Net given away by his position', unit: '%', worse: 1, dp: 1, signed: true, map: true,
    help: 'How much more net he gave away than if he had been exactly on the angle line at his usual depth. Negative means his spot covered more than that.',
  },
  gap_angle: {
    label: 'from angle', unit: '%', worse: 1, dp: 1, signed: true, sub: true,
    help: 'Part of the gap from being off the line between the puck and the centre of the net.',
  },
  gap_square: {
    label: 'from square', unit: '%', worse: 1, dp: 1, signed: true, sub: true,
    help: 'Part of the gap from his chest not facing the puck.',
  },
  gap_depth: {
    label: 'from depth', unit: '%', worse: 1, dp: 1, signed: true, sub: true,
    help: 'Part of the gap from playing too deep or too far out for this shot.',
  },
  btp: {
    label: 'Beat the pass', plain: 'Ready before the shot', unit: 's', worse: -1, dp: 2, signed: true, map: true,
    help: 'How long he was set before the release. Positive: set with time to spare. Negative: still moving when the puck left the stick.',
  },
  threat: {
    label: 'Shot threat', plain: 'How dangerous the shot was', unit: '', worse: 1, dp: 0, map: true,
    help: 'How hard the play made this shot for him, scored against the other shots in this practice: how quickly the puck reached him, how far he had to move to his spot, and how much the pass changed the angle, weighted equally. Higher is harder.',
  },
  readiness: {
    label: 'Readiness', plain: 'Readiness score', unit: '', worse: -1, dp: 0, map: true,
    help: 'How set he was at release, scored against his own reps: still, set early, square, centred, usual depth and stance. 50 is his typical rep.',
  },
  xready: {
    label: 'Expected ready', unit: '%', worse: 0, dp: 0,
    help: 'How often he is set in time on a pass this wide, from a model fitted on his other shots. Low means a hard pass to beat.',
  },
  set_time: {
    label: 'Set before release', unit: 's', worse: -1, dp: 2,
    help: 'How long his hips had been still (under 3 ft/s) when the puck left the stick. 0 means he was still moving.',
  },
  squareness: {
    label: 'Off square', unit: '°', worse: 1, dp: 0,
    help: 'Angle between the way his chest faced and the puck. 0° is square.',
  },
  centering: {
    label: 'Off angle', unit: 'ft', worse: 'abs', dp: 1, signed: true,
    help: "Hips off the line from the puck to the centre of the net. Positive: cheating to the short side. Negative: to the far side.",
  },
  depth: {
    label: 'Depth', unit: 'ft', worse: 0, dp: 1,
    help: 'How far his hips were out from the goal line at release.',
  },
  reaction: {
    label: 'Time to spare', plain: 'Time he had to react', unit: 's', worse: -1, dp: 2, signed: true, map: true,
    help: 'Puck travel time minus the time his closest body part needed to reach the shot line. Negative: the puck got there first.',
  },
  exposed_arrival: {
    label: 'Net open at arrival', unit: '%', worse: 1, dp: 1,
    help: 'Net open from the release point at the moment the puck reached the goal line. Lower than at release means he closed it in time.',
  },
};

export const MAP_ORDER = ['btp', 'gap', 'exposed', 'threat', 'readiness', 'reaction'];
export const CARD_GROUPS = [
  ['Position at release', ['exposed', 'ghost', 'xgoal', 'xgoal_ideal', 'gap', 'gap_angle', 'gap_depth', 'squareness', 'centering', 'depth']],
  ['Timing', ['btp', 'xready', 'set_time', 'readiness', 'reaction', 'exposed_arrival']],
  ['The shot', ['threat']],
];

export const has = (shots, key) => shots.some((s) => Number.isFinite(s[key]));

export function fmt(key, v, withUnit = true) {
  const m = METRICS[key];
  if (!Number.isFinite(v)) return '—';
  let s = Math.abs(v).toFixed(m.dp);
  if (v < 0 && Number(s) !== 0) s = `−${s}`;
  else if (m.signed && Number(s) !== 0) s = `+${s}`;
  if (!withUnit || !m.unit) return s;
  return m.unit === '%' || m.unit === '°' ? `${s}${m.unit}` : `${s} ${m.unit}`;
}

// Higher = worse for the goalie, so colour and ranking read the same way for every metric.
export function badness(key, v) {
  const w = METRICS[key].worse;
  if (!Number.isFinite(v) || w === 0) return NaN;
  return w === 'abs' ? Math.abs(v) : w * v;
}

export function quantile(sorted, q) {
  if (!sorted.length) return NaN;
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

export const values = (shots, key) => shots.map((s) => s[key]).filter(Number.isFinite);
export const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN);
export const median = (a) => quantile([...a].sort((x, y) => x - y), 0.5);

// Share of his other reps this one is worse than (0 = his best, 1 = his worst).
export function worseThan(shots, key, v) {
  const b = badness(key, v);
  if (!Number.isFinite(b)) return NaN;
  const all = shots.map((s) => badness(key, s[key])).filter(Number.isFinite);
  if (all.length < 2) return NaN;
  const below = all.filter((x) => x < b).length;
  const ties = all.filter((x) => x === b).length - 1;
  return (below + ties / 2) / (all.length - 1);
}

const STOPS = [[37, 116, 201], [128, 176, 222], [226, 231, 237], [243, 164, 118], [222, 84, 30]];

// t in [0, 1]: 0 = best (blue), 0.5 = his typical rep, 1 = worst (orange).
export function ramp(t) {
  if (!Number.isFinite(t)) return '#c9d1da';
  const x = Math.min(1, Math.max(0, t)) * (STOPS.length - 1);
  const i = Math.min(STOPS.length - 2, Math.floor(x));
  const f = x - i;
  const c = STOPS[i].map((a, k) => Math.round(a + (STOPS[i + 1][k] - a) * f));
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}

// Map a metric value onto ramp() using the session's 5th, 50th and 95th percentiles.
export function scaler(shots, key) {
  const b = shots.map((s) => badness(key, s[key])).filter(Number.isFinite).sort((x, y) => x - y);
  const lo = quantile(b, 0.05);
  const mid = quantile(b, 0.5);
  const hi = quantile(b, 0.95);
  return (v) => {
    const x = badness(key, v);
    if (!Number.isFinite(x)) return NaN;
    return x <= mid ? 0.5 * (x - lo) / ((mid - lo) || 1) : 0.5 + 0.5 * (x - mid) / ((hi - mid) || 1);
  };
}

export const sideLabel = (side) => (side === 'left' ? "Shooter's left" : side === 'right' ? "Shooter's right" : '—');

function angleWord(deg) {
  if (deg < 20) return 'in the middle';
  if (deg < 45) return 'at a mid angle';
  return 'at a sharp angle';
}

// Plain-language description of where a set of shots came from, split by side.
export function describeArea(shots) {
  const groups = ['right', 'left']
    .map((side) => shots.filter((s) => s.side === side))
    .filter((g) => g.length >= 3)
    .sort((a, b) => b.length - a.length);
  return groups.map((g) => {
    const dist = Math.round(mean(g.map((s) => s.dist)));
    return `the ${sideLabel(g[0].side).toLowerCase()} ${angleWord(mean(g.map((s) => s.angle)))}, about ${dist} ft out (${g.length} shots)`;
  });
}
