// 3D replay of one rep: goalie skeleton, puck, net and crease, with transport controls.
// Rink (x, y, z) in feet maps to three.js (x, z, -y): three's y axis is up.

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { createGoalieGear } from './goalie.js';
import { createSkater } from './skater.js';

const GOAL_X = 89;
const NAVY = 0x1f3050;
const RED = 0xe4002b;
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

const v3 = (x, y, z) => new THREE.Vector3(x, z, -y);

// [joint a, joint b, radius ft]; -1 = head centre, -2 = point on the ice under joint a
const BONES = [
  [5, -1, 0.16], [5, 6, 0.24], [5, 7, 0.24], [6, 8, 0.25], [8, 10, 0.22], [7, 9, 0.25], [9, 11, 0.22],
  [5, 12, 0.5], [12, 13, 0.3], [12, 14, 0.3], [6, 13, 0.14], [7, 14, 0.14],
  [13, 15, 0.34], [15, 17, 0.24], [14, 16, 0.34], [16, 18, 0.24], [17, -2, 0.2], [18, -2, 0.2],
];
const JOINT_R = { 6: 0.3, 7: 0.3, 8: 0.25, 9: 0.25, 10: 0.2, 11: 0.2, 12: 0.5, 13: 0.32, 14: 0.32, 15: 0.3, 16: 0.3, 17: 0.22, 18: 0.22 };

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
  const camera = new THREE.PerspectiveCamera(38, 16 / 9, 0.1, 400);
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

  const bodyMat = new THREE.MeshStandardMaterial({ color: NAVY, roughness: 0.6 });
  const cyl = new THREE.CylinderGeometry(1, 1, 1, 14);
  const sph = new THREE.SphereGeometry(1, 18, 12);
  const body = new THREE.Group();
  const boneMeshes = BONES.map(() => {
    const m = new THREE.Mesh(cyl, bodyMat);
    body.add(m);
    return m;
  });
  const jointMeshes = Object.keys(JOINT_R).map((j) => {
    const m = new THREE.Mesh(sph, bodyMat);
    m.scale.setScalar(JOINT_R[j]);
    m.userData.j = Number(j);
    body.add(m);
    return m;
  });
  const head = new THREE.Mesh(sph, new THREE.MeshStandardMaterial({ color: 0x34496b, roughness: 0.5 }));
  head.scale.setScalar(0.3);
  body.add(head);
  scene.add(body);
  const gear = createGoalieGear(scene);
  const skater = createSkater(scene);

  // ideal position at release (same stance moved onto the angle line at his usual depth)
  const ghostMat = new THREE.MeshStandardMaterial({ color: 0x1f5f9e, transparent: true, opacity: 0.28, depthWrite: false });
  const ghost = new THREE.Group();
  const ghostBones = BONES.map(() => {
    const m = new THREE.Mesh(cyl, ghostMat);
    ghost.add(m);
    return m;
  });
  const ghostHead = new THREE.Mesh(sph, ghostMat);
  ghostHead.scale.setScalar(0.42);
  ghost.add(ghostHead);
  ghost.visible = false;
  scene.add(ghost);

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

  function resize() {
    const w = stage.clientWidth;
    const h = stage.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    dirty = true;
  }
  new ResizeObserver(resize).observe(stage);

  function joint(i, f, k) {
    const a = track.j[i];
    const b = track.j[Math.min(i + 1, n - 1)];
    const x = a[k * 3] + (b[k * 3] - a[k * 3]) * f;
    const y = a[k * 3 + 1] + (b[k * 3 + 1] - a[k * 3 + 1]) * f;
    const z = a[k * 3 + 2] + (b[k * 3 + 2] - a[k * 3 + 2]) * f;
    return [x, y, z];
  }

  function pose() {
    const i = Math.min(Math.floor(pos), n - 1);
    const f = pos - i;
    const J = [];
    for (let k = 0; k < 19; k += 1) J.push(joint(i, f, k));
    const V = J.map(([x, y, z]) => v3(x, y, z));
    const hc = [0, 3, 4].reduce((acc, k) => acc.add(V[k]), new THREE.Vector3()).divideScalar(3);
    head.position.copy(hc);
    BONES.forEach(([a, b, r], idx) => {
      const pb = b === -1 ? hc : b === -2 ? new THREE.Vector3(V[a].x, 0, V[a].z) : V[b];
      cylinderBetween(boneMeshes[idx], V[a], pb, r);
    });
    for (const m of jointMeshes) m.position.copy(V[m.userData.j]);

    // puck: interpolate between tracked frames, hide while occluded
    const p0 = track.p[i];
    const p1 = track.p[Math.min(i + 1, n - 1)];
    let p = null;
    if (p0 && p1) p = p0.map((c, k) => c + (p1[k] - c) * f);
    else if (p0 && f < 0.5) p = p0;
    else if (p1 && f >= 0.5) p = p1;
    puck.visible = !!p;
    if (p) {
      puck.position.copy(v3(p[0], p[1], Math.max(p[2], 0.04)));
      lastPuck = p;
    }
    const seg = [];
    for (let k = 1; k <= i; k += 1) {
      const a = track.p[k - 1];
      const b = track.p[k];
      if (a && b) seg.push(...v3(a[0], a[1], 0.03).toArray(), ...v3(b[0], b[1], 0.03).toArray());
    }
    trailGeo.setAttribute('position', new THREE.Float32BufferAttribute(seg, 3));

    // angle line (puck to centre of the net) and chest line (where his shoulders face)
    const puckNow = p || lastPuck;
    angleLine.visible = !!puckNow;
    if (puckNow) setLine(angleLine, v3(puckNow[0], puckNow[1], 0.04), v3(GOAL_X, 0, 0.04));
    const [lx, ly] = J[6];
    const [rx, ry] = J[7];
    let nx = -(ry - ly);
    let ny = rx - lx;
    if (nx > 0) { nx = -nx; ny = -ny; }
    const len = Math.hypot(nx, ny) || 1;
    const hip = J[12];
    chestLine.geometry.setFromPoints([v3(hip[0], hip[1], 0.05), v3(hip[0] + (nx / len) * 7, hip[1] + (ny / len) * 7, 0.05)]);
    gear.update(V, v3(nx / len, ny / len, 0));

    const t = timeAt(pos);
    skater.group.visible = view !== 'shooter';
    const blade = skater.update(pos, t);
    // while he carries it the puck is often hidden from the cameras: keep it on his blade
    if (!p && blade && pos > track.rec && pos < track.rel) {
      puck.position.set(blade.x, 0.04, blade.z);
      puck.visible = true;
    }
    shotLine.visible = t >= 0;
    target.visible = t >= 0;
    ghost.visible = !!track.ghost && t >= -0.02;
    updateReadout(t, i);
  }

  function placeGhost(flat) {
    const V = [];
    for (let k = 0; k < 19; k += 1) V.push(v3(flat[k * 3], flat[k * 3 + 1], flat[k * 3 + 2]));
    const hc = [0, 3, 4].reduce((acc, k) => acc.add(V[k]), new THREE.Vector3()).divideScalar(3);
    ghostHead.position.copy(hc);
    BONES.forEach(([a, b, r], idx) => {
      const pb = b === -1 ? hc : b === -2 ? new THREE.Vector3(V[a].x, 0, V[a].z) : V[b];
      cylinderBetween(ghostBones[idx], V[a], pb, r);
    });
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
    else if (i < track.goal) label = 'Shot';
    else label = 'Puck at the net';
    phase.textContent = label;
    phase.dataset.state = label === 'Release' ? 'release' : '';
    if (document.activeElement !== scrub) scrub.value = pos;
    scrub.setAttribute('aria-valuetext', `${s} seconds from release, ${label}`);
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
      n = tr.t.length;
      pause();
      scrub.max = n - 1;
      scrub.step = 'any';
      lastPuck = null;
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
  };
}
