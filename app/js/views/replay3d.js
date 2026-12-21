// 3D replay of one rep: goalie skeleton, puck, net and crease, with transport controls.
// Rink (x, y, z) in feet maps to three.js (x, z, -y): three's y axis is up.

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { createGoalie } from './goalie.js';
import { createSkater } from './skater.js';

const GOAL_X = 89;
const NAVY = 0x1f3050;
const RED = 0xe4002b;
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

const v3 = (x, y, z) => new THREE.Vector3(x, z, -y);

const MAX_PUCK_GAP_S = 0.07;   // join tracked puck positions only when no more than 2 frames apart

// Way his chest faces: perpendicular to the shoulder line, pointing out of the net.
function facing(J) {
  const [lx, ly] = J[6];
  const [rx, ry] = J[7];
  let nx = -(ry - ly);
  let ny = rx - lx;
  if (nx > 0) { nx = -nx; ny = -ny; }
  const len = Math.hypot(nx, ny) || 1;
  return [nx / len, ny / len];
}

function drawIce(ctx, s) {
  // canvas covers rink x 40..100, y -42.5..42.5
  const X = (x) => (x - 40) * s;
  const Y = (y) => (42.5 - y) * s;
  ctx.fillStyle = '#e4eaf0';
  ctx.fillRect(0, 0, 60 * s, 85 * s);
  ctx.beginPath();
  ctx.moveTo(X(40), Y(42.5));
  ctx.lineTo(X(72), Y(42.5));
  ctx.arc(X(72), Y(14.5), 28 * s, -Math.PI / 2, 0);
  ctx.lineTo(X(100), Y(-14.5));
  ctx.arc(X(72), Y(-14.5), 28 * s, 0, Math.PI / 2);
  ctx.lineTo(X(40), Y(-42.5));
  ctx.closePath();
  ctx.fillStyle = '#fbfcfd';
  ctx.fill();

  ctx.strokeStyle = '#c8102e';
  ctx.lineWidth = 0.17 * s;
  ctx.beginPath();
  ctx.moveTo(X(GOAL_X), Y(36.75));
  ctx.lineTo(X(GOAL_X), Y(-36.75));
  ctx.stroke();
  for (const cy of [22, -22]) {
    ctx.beginPath();
    ctx.arc(X(69), Y(cy), 15 * s, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(X(69), Y(cy), 1 * s, 0, Math.PI * 2);
    ctx.fillStyle = '#c8102e';
    ctx.fill();
  }
  ctx.beginPath();
  ctx.moveTo(X(GOAL_X), Y(4));
  ctx.lineTo(X(84.5), Y(4));
  ctx.arc(X(GOAL_X), Y(0), 6 * s, Math.PI + Math.atan2(4, 4.5), Math.PI - Math.atan2(4, 4.5), true);
  ctx.lineTo(X(GOAL_X), Y(-4));
  ctx.closePath();
  ctx.fillStyle = '#a9cbe8';
  ctx.fill();
  ctx.lineWidth = 0.1 * s;
  ctx.stroke();
}

function buildRink(scene, renderer) {
  const s = 24;
  const canvas = document.createElement('canvas');
  canvas.width = 60 * s;
  canvas.height = 85 * s;
  drawIce(canvas.getContext('2d'), s);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  const ice = new THREE.Mesh(new THREE.PlaneGeometry(60, 85), new THREE.MeshBasicMaterial({ map: tex }));
  ice.rotation.x = -Math.PI / 2;
  ice.position.set(70, 0, 0);
  scene.add(ice);

  // boards: a low wall along the end-zone outline
  const pts = [];
  const push = (x, y) => pts.push([x, y]);
  push(40, 42.5);
  for (let a = 90; a >= 0; a -= 6) push(72 + 28 * Math.cos((a * Math.PI) / 180), 14.5 + 28 * Math.sin((a * Math.PI) / 180));
  for (let a = 0; a >= -90; a -= 6) push(72 + 28 * Math.cos((a * Math.PI) / 180), -14.5 + 28 * Math.sin((a * Math.PI) / 180));
  push(40, -42.5);
  const pos = [];
  for (let i = 0; i < pts.length - 1; i += 1) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    const q = [v3(x0, y0, 0), v3(x1, y1, 0), v3(x1, y1, 3.5), v3(x0, y0, 3.5)];
    for (const k of [0, 1, 2, 0, 2, 3]) pos.push(q[k].x, q[k].y, q[k].z);
  }
  const wallGeo = new THREE.BufferGeometry();
  wallGeo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  wallGeo.computeVertexNormals();
  scene.add(new THREE.Mesh(wallGeo, new THREE.MeshBasicMaterial({ color: 0xe3e9ef, side: THREE.DoubleSide })));
  const rail = new THREE.BufferGeometry().setFromPoints(pts.map(([x, y]) => v3(x, y, 3.5)));
  scene.add(new THREE.Line(rail, new THREE.LineBasicMaterial({ color: 0x9aa8b8 })));
}

function cylinderBetween(mesh, a, b, r) {
  const dir = new THREE.Vector3().subVectors(b, a);
  const len = dir.length();
  mesh.position.copy(a).addScaledVector(dir, 0.5);
  mesh.scale.set(r, Math.max(len, 1e-3), r);
  if (len > 1e-6) mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.divideScalar(len));
}

function buildNet(scene) {
  const pipe = new THREE.MeshStandardMaterial({ color: RED, roughness: 0.45 });
  const cyl = new THREE.CylinderGeometry(1, 1, 1, 16);
  const frame = [
    [v3(GOAL_X, 3, 0), v3(GOAL_X, 3, 4)], [v3(GOAL_X, -3, 0), v3(GOAL_X, -3, 4)], [v3(GOAL_X, 3, 4), v3(GOAL_X, -3, 4)],
  ];
  for (const [a, b] of frame) {
    const m = new THREE.Mesh(cyl, pipe);
    cylinderBetween(m, a, b, 0.1);
    scene.add(m);
  }
  const base = new THREE.CatmullRomCurve3([
    v3(GOAL_X, 3, 0.05), v3(91.4, 2.95, 0.05), v3(92.3, 1.8, 0.05), v3(92.3, -1.8, 0.05), v3(91.4, -2.95, 0.05), v3(GOAL_X, -3, 0.05),
  ]);
  scene.add(new THREE.Mesh(new THREE.TubeGeometry(base, 40, 0.06, 8), new THREE.MeshStandardMaterial({ color: 0xdde3ea })));

  // netting as a light shell: top shelf, back slope and sides
  const FL0 = v3(GOAL_X, 3, 0); const FL1 = v3(GOAL_X, 3, 4); const TL = v3(90.4, 2.9, 3.6); const BL = v3(92.3, 2.4, 0);
  const FR0 = v3(GOAL_X, -3, 0); const FR1 = v3(GOAL_X, -3, 4); const TR = v3(90.4, -2.9, 3.6); const BR = v3(92.3, -2.4, 0);
  const quads = [[FL1, FR1, TR, TL], [TL, TR, BR, BL], [FL0, FL1, TL, BL], [FR0, FR1, TR, BR]];
  const pos = [];
  for (const q of quads) for (const k of [0, 1, 2, 0, 2, 3]) pos.push(q[k].x, q[k].y, q[k].z);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  scene.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({
    color: 0xffffff, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false,
  })));
  scene.add(new THREE.LineSegments(new THREE.EdgesGeometry(g), new THREE.LineBasicMaterial({ color: 0xb4bfcc })));
}

function dashedLine(color, dash = 0.6, gap = 0.4) {
  const geo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]);
  const line = new THREE.Line(geo, new THREE.LineDashedMaterial({ color, dashSize: dash, gapSize: gap }));
  line.frustumCulled = false;
  return line;
}

function setLine(line, a, b) {
  line.geometry.setFromPoints([a, b]);
  line.computeLineDistances();
}

export function createReplay(ui) {
  const { stage, play, speeds, scrub, marks, setband, clock, phase, views, msg } = ui;
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  stage.prepend(renderer.domElement);
  renderer.domElement.setAttribute('aria-label', '3D replay of the selected shot');
  renderer.domElement.setAttribute('role', 'img');

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1a3558);
  const FOV = 38;
  const camera = new THREE.PerspectiveCamera(FOV, 16 / 9, 0.1, 400);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = !reducedMotion;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 3;
  controls.maxDistance = 80;
  scene.add(new THREE.HemisphereLight(0xffffff, 0xc7d0db, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(40, 60, 30);
  scene.add(sun);
  buildRink(scene, renderer);
  buildNet(scene);

  const goalie = createGoalie(scene);
  const skater = createSkater(scene);

  // ideal position at release (same stance moved onto the angle line at his usual depth)
  const ghost = createGoalie(scene, { ghost: true });
  ghost.visible = false;

  // his best rep on a similar pass, see-through in amber, started at the same moment of the pass
  const rival = createGoalie(scene, { ghost: true, color: 0xe07f1f, opacity: 0.45 });
  rival.visible = false;
  let cmp = null;          // { tr, setAt } or null

  const puck = new THREE.Mesh(new THREE.CylinderGeometry(0.125, 0.125, 0.083, 24), new THREE.MeshStandardMaterial({ color: 0x111111 }));
  scene.add(puck);
  const trailGeo = new THREE.BufferGeometry();
  const trail = new THREE.LineSegments(trailGeo, new THREE.LineBasicMaterial({ color: 0x6b7a8f }));
  trail.frustumCulled = false;
  scene.add(trail);
  const shotLine = dashedLine(RED, 0.5, 0.3);
  scene.add(shotLine);
  const angleLine = dashedLine(0x7d8a9b, 0.7, 0.5);
  const chestLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
    new THREE.LineBasicMaterial({ color: NAVY }));
  chestLine.frustumCulled = false;
  scene.add(angleLine, chestLine);
  const releaseRing = new THREE.Mesh(new THREE.RingGeometry(0.7, 0.95, 40), new THREE.MeshBasicMaterial({ color: RED, side: THREE.DoubleSide }));
  releaseRing.rotation.x = -Math.PI / 2;
  const target = new THREE.Mesh(new THREE.RingGeometry(0.13, 0.22, 32), new THREE.MeshBasicMaterial({ color: RED, side: THREE.DoubleSide }));
  target.rotation.y = -Math.PI / 2;
  scene.add(releaseRing, target);
  // brief ring where the puck meets the goalie or the frame
  const impactMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, side: THREE.DoubleSide, depthTest: false });
  const impact = new THREE.Mesh(new THREE.RingGeometry(0.16, 0.24, 32), impactMat);
  impact.renderOrder = 3;
  impact.visible = false;
  scene.add(impact);

  let track = null;
  let n = 0;
  let pos = 0;             // fractional frame index
  let playing = false;
  let speed = 1;
  let fromStart = true;
  let dirty = true;
  let tween = null;
  let view = 'behind';
  let lastPuck = null;
  let puckKeys = [];     // tracked puck positions plus the rebuilt contact point, by time

  function resize() {
    const w = stage.clientWidth;
    const h = stage.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // centre the play in the part of the stage the panels leave open, and
    // widen the lens so that part gets the framing the presets were made for
    const inset = ui.safeArea?.();
    if (inset) {
      const open = Math.max(h - inset.top - inset.bottom, h * 0.5);
      camera.fov = 2 * THREE.MathUtils.radToDeg(Math.atan(Math.tan(THREE.MathUtils.degToRad(FOV / 2)) * (h / open)));
      camera.setViewOffset(w, h, (inset.right - inset.left) / 2, (inset.bottom - inset.top) / 2, w, h);
    } else {
      camera.fov = FOV;
      camera.clearViewOffset();
    }
    camera.updateProjectionMatrix();
    dirty = true;
  }
  new ResizeObserver(resize).observe(stage);
  document.addEventListener('layoutchange', resize);

  // Smooth curve through the tracked frames (Catmull-Rom): it passes through
  // every tracked position, without the corners straight lines leave at 30 Hz.
  function joint(i, f, k, tr = track) {
    const m1 = tr.t.length - 1;
    const a = tr.j[Math.max(i - 1, 0)];
    const b = tr.j[i];
    const c = tr.j[Math.min(i + 1, m1)];
    const d = tr.j[Math.min(i + 2, m1)];
    const f2 = f * f;
    const f3 = f2 * f;
    const out = [0, 0, 0];
    for (let m = 0; m < 3; m += 1) {
      const p0 = a[k * 3 + m]; const p1 = b[k * 3 + m]; const p2 = c[k * 3 + m]; const p3 = d[k * 3 + m];
      out[m] = 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f2 + (-p0 + 3 * p1 - 3 * p2 + p3) * f3);
    }
    return out;
  }

  // Puck at time t: straight between neighbouring positions, hidden across longer gaps.
  function puckAt(t) {
    const keys = puckKeys;
    if (!keys.length || t < keys[0].t - 0.017 || t > keys[keys.length - 1].t + 0.017) return null;
    let lo = 0;
    let hi = keys.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (keys[mid].t <= t) lo = mid; else hi = mid;
    }
    const a = keys[lo];
    const b = keys[hi];
    if (t <= a.t) return a.p;
    if (t >= b.t) return b.p;
    if (b.t - a.t <= MAX_PUCK_GAP_S) {
      const k = (t - a.t) / (b.t - a.t);
      return a.p.map((c, m) => c + (b.p[m] - c) * k);
    }
    if (t - a.t < 0.017) return a.p;
    if (b.t - t < 0.017) return b.p;
    return null;
  }

  // Goalie at fractional frame p. Returns his joints in rink feet.
  function poseGoalie(p) {
    const i = Math.min(Math.floor(p), n - 1);
    const f = p - i;
    const J = [];
    for (let k = 0; k < 19; k += 1) J.push(joint(i, f, k));
    const V = J.map(([x, y, z]) => v3(x, y, z));
    const [nx, ny] = facing(J);
    goalie.update(V, v3(nx, ny, 0), stickAim(timeAt(p), p));
    return J;
  }

  function pose() {
    const i = Math.min(Math.floor(pos), n - 1);
    const t = timeAt(pos);

    // puck: straight between tracked positions (and the contact point), hidden while occluded
    const p = puckAt(t);
    puck.visible = !!p;
    if (p) {
      puck.position.copy(v3(p[0], p[1], Math.max(p[2], 0.04)));
      lastPuck = p;
    }
    // A shot puck flies flat, spinning on its own axis. Off the gear it
    // wobbles and tumbles end over end, slowing as it loses energy.
    puck.rotation.set(0, 0, 0);
    if (contact && t > contact.t && puck.position.y > 0.08) {
      const dt = t - contact.t;
      const turn = contact.tumble * (1 - Math.exp(-dt / 0.35)) * 0.35;
      puck.rotateOnWorldAxis(contact.axis, turn * 2 * Math.PI);
    }
    const seg = [];
    for (let k = 1; k < puckKeys.length && puckKeys[k].t <= t; k += 1) {
      const a = puckKeys[k - 1];
      const b = puckKeys[k];
      if (b.t - a.t <= MAX_PUCK_GAP_S) seg.push(...v3(a.p[0], a.p[1], 0.03).toArray(), ...v3(b.p[0], b.p[1], 0.03).toArray());
    }
    trailGeo.setAttribute('position', new THREE.Float32BufferAttribute(seg, 3));

    const hit = contact;
    const since = hit ? t - hit.t : -1;
    impact.visible = since >= 0 && since < 0.25;
    if (impact.visible) {
      impact.position.copy(v3(...hit.at));
      impact.lookAt(camera.position);
      impact.scale.setScalar(1 + since * 8);
      impactMat.opacity = 0.9 * (1 - since / 0.25);
    }

    // angle line (puck to centre of the net) and chest line (where his shoulders face)
    const puckNow = p || lastPuck;
    angleLine.visible = !!puckNow;
    if (puckNow) setLine(angleLine, v3(puckNow[0], puckNow[1], 0.04), v3(GOAL_X, 0, 0.04));
    const J = poseGoalie(pos);
    const [nx, ny] = facing(J);
    const hip = J[12];
    chestLine.geometry.setFromPoints([v3(hip[0], hip[1], 0.05), v3(hip[0] + nx * 7, hip[1] + ny * 7, 0.05)]);
    recoil(t);

    skater.group.visible = view !== 'shooter';
    const blade = skater.update(pos, t);
    // while he carries it the puck is often hidden from the cameras: keep it on his blade
    if (!p && blade && skater.carries() && pos > track.rec && pos < track.rel) {
      puck.position.set(blade.x, 0.04, blade.z);
      puck.visible = true;
    }
    shotLine.visible = t >= 0;
    target.visible = t >= 0;
    ghost.visible = !!track.ghost && t >= -0.02;
    poseRival(t);
    updateReadout(t, i);
  }

  // The comparison rep at the same time after the pass as this one. Before
  // its clip starts or after it ends, it holds its first or last frame.
  function poseRival(t) {
    rival.visible = !!cmp;
    if (!cmp) return;
    const tr = cmp.tr;
    const m = tr.t.length;
    const tc = t - track.t[track.pass ?? 0] + tr.t[tr.pass ?? 0];
    let i = 0;
    while (i < m - 2 && tr.t[i + 1] <= tc) i += 1;
    const f = Math.min(1, Math.max(0, (tc - tr.t[i]) / ((tr.t[i + 1] - tr.t[i]) || 1)));
    const J = [];
    for (let k = 0; k < 19; k += 1) J.push(joint(i, f, k, tr));
    const [nx, ny] = facing(J);
    rival.update(J.map(([x, y, z]) => v3(x, y, z)), v3(nx, ny, 0));
  }

  // fractional frame index of this clip at time t
  function indexAt(t) {
    let i = 0;
    while (i < n - 2 && track.t[i + 1] <= t) i += 1;
    return i + Math.min(1, Math.max(0, (t - track.t[i]) / ((track.t[i + 1] - track.t[i]) || 1)));
  }

  // Low saves near his feet: draw the (untracked) stick blade through the
  // contact point, easing in and out over a quarter second either side.
  const STICK_REACH = 2.5;
  function stickAim(t, p = pos) {
    const hit = track.hit;
    if (!hit || hit.by !== 'goalie' || hit.at[2] > 0.5) return null;
    const k = 1 - Math.min(1, Math.abs(t - hit.t) / 0.25);
    if (k <= 0) return null;
    const at = v3(...hit.at);
    const i = Math.min(Math.floor(p), n - 1);
    const fr = track.j[i];
    const feet = v3((fr[17 * 3] + fr[18 * 3]) / 2, (fr[17 * 3 + 1] + fr[18 * 3 + 1]) / 2, 0);
    if (feet.distanceTo(at.clone().setY(0)) > STICK_REACH) return null;
    return { at, weight: k * k * (3 - 2 * k) };
  }

  // Where the puck meets the drawn gear. The tracking gives the point where the
  // puck's path turned (src/creasegis/contact.py); that point can sit a few
  // inches inside the drawn pad, blocker or glove, because the gear is drawn
  // to regulation size around tracked joints and both tracks carry some error.
  // Then the puck would fly into the gear before it turns. Here the incoming
  // path is followed until the puck's edge first touches the drawn gear at
  // the moment of the save, and the turn is moved there: the puck stops at the
  // surface, and the tracked positions after it are shifted by the same amount,
  // fading back to the tracked path over REJOIN_S. The same goes when the path
  // turned up to MAX_REACH short of the gear (it would bounce off thin air).
  // When the incoming path misses the drawn gear, or the two disagree by
  // more, nothing is moved and the replay shows the tracked turn as it is.
  const PUCK_R = 0.125;
  const MAX_MOVE = 1.5;          // ft the turn may move back to the gear's face
  const MAX_REACH = 0.5;         // ft it may move on when it turned short of the gear
  const REJOIN_S = 0.2;
  const raycaster = new THREE.Raycaster();
  let contact = null;            // { t, at, by, axis, tumble, parts, push }

  function surfaceContact(tr) {
    const hit = tr.hit;
    contact = hit ? { ...hit, axis: new THREE.Vector3(1, 0, 0), tumble: 0, parts: [], push: null } : null;
    if (!hit || hit.by !== 'goalie') return;
    const before = puckKeys.filter((k) => k.t < hit.t - 0.005);
    const from = before.reverse().find((k) => hit.t - k.t >= 0.09) ?? before[0];
    if (!from) return;
    const A = v3(...from.p);
    const H = v3(...hit.at);
    const dir = new THREE.Vector3().subVectors(H, A);
    const span = dir.length();
    if (span < 0.3) return;
    dir.divideScalar(span);
    // goalie as drawn at the tracked moment of the save
    let p = 0;
    while (p < n - 1 && tr.t[p + 1] <= hit.t) p += 1;
    p += Math.min(1, Math.max(0, (hit.t - tr.t[p]) / ((tr.t[p + 1] ?? tr.t[p]) - tr.t[p] || 1)));
    poseGoalie(p);
    goalie.group.updateMatrixWorld(true);
    // rays from the puck's centre and from four points round its edge
    const side = new THREE.Vector3().crossVectors(dir, new THREE.Vector3(0, 1, 0)).normalize();
    const up = new THREE.Vector3().crossVectors(side, dir).normalize();
    let best = null;
    for (const [a, b] of [[0, 0], [1, 0], [-1, 0], [0, 0.33], [0, -0.33]]) {
      const o = A.clone().addScaledVector(side, a * PUCK_R).addScaledVector(up, b * PUCK_R);
      raycaster.set(o, dir);
      raycaster.far = span + MAX_MOVE;
      const first = raycaster.intersectObject(goalie.group, true).find((x) => x.object.isMesh);
      if (first && (!best || first.distance < best.distance)) best = first;
    }
    if (!best) return;
    const d = best.distance - 0.02;
    const moved = d - span;
    if (moved > MAX_REACH || -moved > MAX_MOVE) return;   // too far apart to call it the same touch
    const at = A.clone().addScaledVector(dir, d);
    const t = from.t + (hit.t - from.t) * (d / span);
    const shift = new THREE.Vector3().subVectors(at, H);
    const rink = (v) => [v.x, -v.z, Math.max(v.y, 0.04)];
    // incoming positions past the surface go; outgoing ones start from the new point
    const lo = Math.min(t, hit.t - 0.005);
    const hi = Math.max(t, hit.t + 0.005);
    puckKeys = puckKeys.filter((k) => !(k.t > lo && k.t < hi));
    for (const k of puckKeys) {
      if (k.t <= t) continue;
      const w = 1 - Math.min(1, (k.t - t) / REJOIN_S);
      if (w <= 0) continue;
      const e = w * w * (3 - 2 * w);
      k.p = [k.p[0] + shift.x * e, k.p[1] - shift.z * e, Math.max(k.p[2] + shift.y * e, 0.04)];
    }
    puckKeys.push({ t, p: rink(at) });
    puckKeys.sort((x, y) => x.t - y.t);
    // the piece of gear it struck gives a little with the puck
    let part = best.object;
    while (part.parent && part.parent !== goalie.group) part = part.parent;
    const parts = part.name ? goalie.group.children.filter((c) => c.name === part.name) : [];
    const speed = span / Math.max(hit.t - from.t, 1e-3);
    contact = {
      ...contact, t, at: rink(at), parts, part: part.name,
      push: dir.clone().setY(dir.y * 0.3).normalize().multiplyScalar(Math.min(0.14, speed * 0.0016)),
      axis: side.clone(), tumble: 6,
    };
  }

  // Gear struck by the puck moves back an inch or two and returns.
  function recoil(t) {
    if (!contact || !contact.push) return;
    const dt = t - contact.t;
    if (dt <= 0 || dt > 0.3) return;
    const k = dt < 0.03 ? dt / 0.03 : Math.exp(-(dt - 0.03) / 0.05);
    for (const part of contact.parts) part.position.addScaledVector(contact.push, k);
  }

  function placeGhost(flat) {
    const J = [];
    for (let k = 0; k < 19; k += 1) J.push([flat[k * 3], flat[k * 3 + 1], flat[k * 3 + 2]]);
    const [nx, ny] = facing(J);
    ghost.update(J.map(([x, y, z]) => v3(x, y, z)), v3(nx, ny, 0));
  }

  // his knee-to-ankle length over the clip, so the pads keep one size
  function shinLength(tr) {
    const L = [];
    for (const fr of tr.j) {
      for (const [k, a] of [[15, 17], [16, 18]]) {
        L.push(Math.hypot(fr[k * 3] - fr[a * 3], fr[k * 3 + 1] - fr[a * 3 + 1], fr[k * 3 + 2] - fr[a * 3 + 2]));
      }
    }
    L.sort((x, y) => x - y);
    return L[Math.floor(L.length / 2)];
  }

  function timeAt(p) {
    const i = Math.min(Math.floor(p), n - 1);
    const f = p - i;
    return track.t[i] + ((track.t[Math.min(i + 1, n - 1)] - track.t[i]) * f);
  }

  function updateReadout(t, i) {
    const s = Math.abs(t) < 0.005 ? '0.00' : `${t < 0 ? '−' : '+'}${Math.abs(t).toFixed(2)}`;
    clock.value = `${s} s`;
    let label;
    if (i < track.rec) label = 'Pass';
    else if (i < track.rel) label = 'Shooter has it';
    else if (i === track.rel && Math.abs(t) < 0.02) label = 'Release';
    else if (contact && t >= contact.t) label = hitLabel(contact);
    else if (i < track.goal) label = 'Shot';
    else label = 'Puck at the net';
    phase.textContent = label;
    phase.dataset.state = label === 'Release' ? 'release' : '';
    if (document.activeElement !== scrub) scrub.value = pos;
    scrub.setAttribute('aria-valuetext', `${s} seconds from release, ${label}`);
  }

  function hitLabel(hit) {
    if (hit.by === 'goalie') return 'Off the goalie';
    return hit.at[2] > 3.6 ? 'Off the crossbar' : 'Off the post';
  }

  function presets() {
    const [r, g] = track.line;
    const dx = GOAL_X - r[0];
    const dy = -r[1];
    const d = Math.hypot(dx, dy) || 1;
    const side = r[1] < 0 ? 1 : -1;
    return {
      // on the shooter's line of sight to the net, brought in to 16 ft so the goalie fills the frame
      shooter: { pos: v3(GOAL_X - (dx / d) * Math.min(d, 16), -(dy / d) * Math.min(d, 16), 4.2), target: v3(GOAL_X, 0, 1.7) },
      above: { pos: v3(68, 0, 30), target: v3(81.5, 0, 0) },
      side: { pos: v3(84.5, side * 25, 5), target: v3(85.5, 0, 2) },
      // over the shooter's shoulder, like a broadcast or game camera
      behind: { pos: v3(r[0] - (dx / d) * 24, r[1] - (dy / d) * 24 + side * 7, 12), target: v3(GOAL_X - 5, 0, 1.5) },
      shot: g,
    };
  }

  function setView(name, animate = true) {
    view = name;
    dirty = true;
    views.forEach((b) => b.setAttribute('aria-checked', String(b.dataset.view === name)));
    if (!track) return;
    const p = presets()[name];
    if (!animate || reducedMotion) {
      camera.position.copy(p.pos);
      controls.target.copy(p.target);
      tween = null;
      controls.update();
      dirty = true;
      return;
    }
    tween = { t0: performance.now(), fromPos: camera.position.clone(), fromTarget: controls.target.clone(), ...p };
  }

  function drawMarks() {
    marks.replaceChildren();
    const items = [
      ['Release', track.rel, 'mark-release'],
      ['Net', track.goal, 'mark-net'],
      ['Catch', track.rec, 'mark-catch'],
    ];
    if (track.pass > 0) items.push(['Pass', track.pass, 'mark-pass']);
    if (cmp && Number.isFinite(cmp.setAt)) {
      const at = track.t[track.pass ?? 0] + cmp.setAt;
      if (at >= track.t[0] && at <= track.t[n - 1]) items.push([cmp.label ?? 'Best set', indexAt(at), 'mark-best']);
    }
    for (const [label, idx, cls] of items) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = `mark ${cls}`;
      b.style.left = `${(idx / (n - 1)) * 100}%`;
      b.innerHTML = `<span>${label}</span>`;
      b.setAttribute('aria-label', `Jump to ${label.toLowerCase()}`);
      b.addEventListener('click', () => { pause(); seek(idx); });
      marks.appendChild(b);
    }
    requestAnimationFrame(() => {
      // labels in priority order; drop any that would overlap one already shown
      const shown = [];
      for (const span of marks.querySelectorAll('span')) {
        const r = span.getBoundingClientRect();
        if (shown.some((o) => r.left < o.right + 6 && r.right > o.left - 6)) span.classList.add('hidden-label');
        else shown.push(r);
      }
    });

    // set band: hip speed under the threshold = set
    const thr = ui.setSpeed;
    const stops = [];
    let prev = null;
    track.hs.forEach((h, k) => {
      const state = h >= thr ? 'm' : 's';
      if (state !== prev) {
        const at = (k / (n - 1)) * 100;
        if (prev) stops.push(`var(--band-${prev}) ${at}%`);
        stops.push(`var(--band-${state}) ${at}%`);
        prev = state;
      }
    });
    stops.push(`var(--band-${prev}) 100%`);
    setband.style.background = `linear-gradient(to right, ${stops.join(', ')})`;
  }

  function seek(p) {
    pos = Math.max(0, Math.min(n - 1, p));
    fromStart = false;
    dirty = true;
  }

  function setPlaying(on) {
    playing = on;
    play.setAttribute('aria-label', on ? 'Pause' : 'Play');
    play.classList.toggle('is-playing', on);
  }

  function pause() { setPlaying(false); }

  function toggle() {
    if (!track) return;
    if (playing) { pause(); return; }
    if (fromStart || pos >= n - 1.01) pos = 0;
    fromStart = false;
    setPlaying(true);
  }

  function setSpeed(s) {
    speed = s;
    speeds.forEach((b) => b.setAttribute('aria-checked', String(Number(b.dataset.speed) === s)));
  }

  let last = performance.now();
  renderer.setAnimationLoop((now) => {
    const dt = Math.min((now - last) / 1000, 0.1);
    last = now;
    if (!track) return;
    if (playing) {
      const tNext = timeAt(pos) + dt * speed;
      let i = Math.floor(pos);
      while (i < n - 1 && track.t[i + 1] <= tNext) i += 1;
      if (i >= n - 1) {
        pos = n - 1;
        pause();
      } else {
        pos = i + (tNext - track.t[i]) / (track.t[i + 1] - track.t[i]);
      }
      dirty = true;
    }
    if (tween) {
      const k = Math.min(1, (now - tween.t0) / 650);
      const e = k < 0.5 ? 4 * k * k * k : 1 - ((-2 * k + 2) ** 3) / 2;
      camera.position.lerpVectors(tween.fromPos, tween.pos, e);
      controls.target.lerpVectors(tween.fromTarget, tween.target, e);
      if (k === 1) tween = null;
      dirty = true;
    }
    if (controls.update()) dirty = true;
    if (dirty) {
      pose();
      renderer.render(scene, camera);
      dirty = false;
    }
  });

  play.addEventListener('click', toggle);
  speeds.forEach((b) => b.addEventListener('click', () => setSpeed(Number(b.dataset.speed))));
  views.forEach((b) => b.addEventListener('click', () => setView(b.dataset.view)));
  scrub.addEventListener('input', () => { pause(); seek(Number(scrub.value)); });
  controls.addEventListener('change', () => { dirty = true; });

  return {
    load(tr) {
      track = tr;
      cmp = null;
      n = tr.t.length;
      pause();
      scrub.max = n - 1;
      scrub.step = 'any';
      lastPuck = null;
      puckKeys = [];
      tr.p.forEach((p, k) => { if (p) puckKeys.push({ t: tr.t[k], p }); });
      if (tr.hit) {
        puckKeys.push({ t: tr.hit.t, p: tr.hit.at });
        puckKeys.sort((a, b) => a.t - b.t);
      }
      const shin = shinLength(tr);
      goalie.fit(shin);
      ghost.fit(shin);
      surfaceContact(tr);
      const [r, g] = tr.line;
      releaseRing.position.copy(v3(r[0], r[1], 0.03));
      target.position.copy(v3(GOAL_X - 0.02, g[1], g[2]));
      setLine(shotLine, v3(r[0], r[1], Math.max(r[2], 0.05)), v3(g[0], g[1], g[2]));
      if (tr.ghost) placeGhost(tr.ghost);
      skater.load(tr);
      ui.ghostKey.hidden = !tr.ghost;
      drawMarks();
      pos = tr.rel;
      fromStart = true;
      setView(view, false);
      msg.hidden = true;
      dirty = true;
    },
    toggle,
    step(frames) { pause(); seek(Math.round(pos) + frames); },
    setSpeed,
    setView,
    loading(text) { msg.textContent = text; msg.hidden = false; },
    // Show another rep beside this one (null to clear). setAt: seconds from
    // the pass to when that rep was set, marked on the timeline.
    compare(tr, { setAt = null, label = null } = {}) {
      cmp = tr ? { tr, setAt, label } : null;
      if (tr) rival.fit(shinLength(tr));
      if (track) drawMarks();
      dirty = true;
    },
  };
}
