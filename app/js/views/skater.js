// The shooter. Only the goalie and the puck were tracked, so the shooter is drawn.
// What comes from the data: where he takes the pass (the puck reaches his blade),
// how fast he moves while he has the puck (the puck's path from the catch to the
// release) and where he releases it. Everything else is drawn to fit those
// points: he skates into the spot the pass arrives at with a few strides, glides
// as he turns his shoulders to the net, carries the puck on his blade at the
// measured speed, shoots, and drifts on with his momentum after the release.
// The path he skates in on before the catch is not known; it is made up so that
// he arrives at the catch moving the way the carry shows.
//
// Mechanics follow standard coaching of the wrist shot: sideways stance with
// the front shoulder to the net, puck drawn back beside the back foot, trunk
// turned away from the net, then the weight moves from the back leg to the
// front as the stick sweeps through and follows toward the target, and the back
// skate comes off the ice. One-timers (released within 0.1 s of the catch) get
// a wind-up before the puck arrives. Skating strides push each skate out to the
// side and back, then lift it and bring it back under the hip, with the
// shoulders turning against the legs.
//
// He shoots left (the most common hand in the NHL). Local frame: w is the way
// his chest faces, u is to his right, z is up. While he shoots, u points from
// the release point to the target; while he skates, w points the way he moves.
// Units are feet and seconds, as in the rest of the replay.

import * as THREE from 'three';

const v3 = (x, y, z) => new THREE.Vector3(x, z, -y);

// Feet are [u, w, lift, toe]: right (front) skate first, then left (back).
// toe turns the skate outward (0 is straight ahead along w).
const STANCE = [[1.35, 0.05, 0, 0.35], [-1.4, -0.2, 0, 0.35]];
const BACK_UP = [[1.4, 0.1, 0, 0.35], [-1.6, -0.35, 0.22, 0.5]];

// Key poses. pelvis/chest/hand/blade are [u, w, z]; twist turns the shoulders
// away from the net (radians); blade is the point on the blade the puck sits on.
const POSES = {
  ready: { pelvis: [0, -0.1, 2.6], chest: [0.05, 0.85, 3.95], twist: 0.15, hand: [-0.3, 1.25, 3.1], blade: [-0.6, 2.9, 0], feet: STANCE },
  load: { pelvis: [-0.45, -0.1, 2.5], chest: [-0.6, 0.75, 3.85], twist: 0.6, hand: [-0.85, 1.2, 3.25], blade: [-2.4, 2.1, 0], feet: STANCE },
  release: { pelvis: [0.45, -0.05, 2.55], chest: [0.65, 0.95, 3.85], twist: -0.2, hand: [0.35, 1.35, 3.0], blade: [1.3, 2.75, 0], feet: STANCE },
  follow: { pelvis: [0.6, 0, 2.75], chest: [0.85, 0.75, 4.15], twist: -0.55, hand: [1.05, 1.2, 3.8], blade: [3.0, 2.0, 1.9], feet: BACK_UP },
  windup: { pelvis: [-0.4, -0.1, 2.65], chest: [-0.5, 0.6, 4.2], twist: 0.95, hand: [-1.3, 0.8, 4.4], blade: [-3.2, 0.6, 3.8], feet: STANCE },
  strike: { pelvis: [0.4, -0.05, 2.5], chest: [0.6, 0.95, 3.8], twist: -0.1, hand: [0.2, 1.35, 3.0], blade: [1.0, 2.8, 0], feet: STANCE },
  sweep: { pelvis: [0.6, 0, 2.75], chest: [0.95, 0.7, 4.25], twist: -0.7, hand: [1.15, 1.0, 4.4], blade: [3.3, 1.4, 3.1], feet: BACK_UP },
  // stick back on the ice, weight settled on both skates as he glides on
  recover: { pelvis: [0.35, 0, 2.7], chest: [0.5, 0.75, 4.0], twist: -0.25, hand: [0.4, 1.3, 3.15], blade: [1.0, 2.9, 0], feet: [[1.1, 0.1, 0, 0.3], [-1.1, -0.1, 0, 0.3]] },
};
const THIGH = 1.55;
const SHIN = 1.6;
const UPPER_ARM = 1.05;
const FOREARM = 1.0;

const ease = (k) => k * k * (3 - 2 * k);
const lerp = (a, b, k) => a + (b - a) * k;
const lerp3 = (a, b, k) => a.map((x, i) => lerp(x, b[i], k));

function mix(a, b, k) {
  return {
    pelvis: lerp3(a.pelvis, b.pelvis, k), chest: lerp3(a.chest, b.chest, k), twist: lerp(a.twist, b.twist, k),
    hand: lerp3(a.hand, b.hand, k), blade: lerp3(a.blade, b.blade, k),
    feet: [lerp3(a.feet[0], b.feet[0], k), lerp3(a.feet[1], b.feet[1], k)],
  };
}

function blend(keys, t) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i += 1) {
    const [t1, p1] = keys[i];
    const [t0, p0] = keys[i - 1];
    if (t <= t1) return mix(p0, p1, ease((t - t0) / ((t1 - t0) || 1)));
  }
  return keys[keys.length - 1][1];
}

// Skating pose, chest facing the way he moves. phase counts strides (the right
// skate pushes in the first half of each, the left in the second); effort 0 is
// a glide on both skates with the stick on the ice.
function skatePose(phase, effort) {
  const feet = [0, 1].map((k) => {
    const side = k === 0 ? 1 : -1;
    const f = (((phase + k * 0.5) % 1) + 1) % 1;
    const push = f < 0.5;
    const ext = push ? ease(f / 0.5) : 1 - ease((f - 0.5) / 0.5);
    const lift = push ? 0 : 0.32 * Math.sin(Math.PI * (f - 0.5) / 0.5);
    const e = ext * effort;
    return [side * (0.5 + 1.1 * e), 0.2 - 0.9 * e, lift * effort, side * (0.15 + 0.35 * e)];
  });
  const sway = Math.sin(2 * Math.PI * phase) * effort;      // + while the right skate pushes
  const bob = Math.abs(Math.cos(2 * Math.PI * phase)) * effort;
  return {
    pelvis: [-0.22 * sway, 0.05, 2.5 - 0.06 * bob],
    chest: [-0.1 * sway, 1.05 + 0.1 * effort, 3.75],
    twist: 0.12 * sway,
    hand: [0.25 + 0.2 * sway, 1.4, 3.05],
    blade: [-1.0 + 0.35 * sway, 3.1, 0],
    feet,
  };
}

const ICE_STEP = 1 / 120;
const MAX_CARRY = 25;   // ft/s, about as fast as a skater moves with the puck

function onIce(x, y) {
  if (x < 42 || x > 84 || Math.abs(y) > 40) return false;
  if (x > 72 && Math.abs(y) > 14.5) return Math.hypot(x - 72, Math.abs(y) - 14.5) < 26;
  return true;
}

const smooth = (k) => ease(Math.min(1, Math.max(0, k)));

// Two-bone IK: the middle joint for a limb from a to c, bending toward pole.
function bend(a, c, l1, l2, pole) {
  const d = new THREE.Vector3().subVectors(c, a);
  const len = Math.min(d.length(), l1 + l2 - 1e-3);
  const dir = d.clone().normalize();
  const x = (l1 * l1 - l2 * l2 + len * len) / (2 * len);
  const h = Math.sqrt(Math.max(0, l1 * l1 - x * x));
  const side = pole.clone().addScaledVector(dir, -pole.dot(dir)).normalize();
  return a.clone().addScaledVector(dir, x).addScaledVector(side, h);
}

function segment(mesh, a, b, r) {
  const dir = new THREE.Vector3().subVectors(b, a);
  const len = dir.length();
  mesh.position.copy(a).addScaledVector(dir, 0.5);
  mesh.scale.set(r, Math.max(len, 1e-3), r);
  if (len > 1e-6) mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.divideScalar(len));
}

const basis = new THREE.Matrix4();
function orient(mesh, a, b, facing, sx, sz) {
  const y = new THREE.Vector3().subVectors(b, a);
  const len = y.length();
  y.normalize();
  const z = facing.clone().addScaledVector(y, -facing.dot(y)).normalize();
  const x = new THREE.Vector3().crossVectors(y, z);
  basis.makeBasis(x, y, z);
  mesh.quaternion.setFromRotationMatrix(basis);
  mesh.position.copy(a).addScaledVector(y, len / 2);
  mesh.scale.set(sx, len, sz);
}

export function createSkater(scene) {
  const mat = (color, roughness = 0.6) => new THREE.MeshStandardMaterial({ color, roughness });
  const jersey = mat(0xc8202f);
  const stripe = mat(0xf4f4f4);
  const pants = mat(0x1b1f27, 0.7);
  const glove = mat(0x26292f, 0.5);
  const helmet = mat(0x1b1f27, 0.35);
  const skin = mat(0xe8eef4, 0.3);
  const stickMat = mat(0x2b2b2b, 0.4);
  const tapeMat = mat(0xf2f2f2, 0.8);
  const cyl = new THREE.CylinderGeometry(1, 1, 1, 14);
  const sph = new THREE.SphereGeometry(1, 18, 12);
  const group = new THREE.Group();
  const part = (geo, m) => { const x = new THREE.Mesh(geo, m); group.add(x); return x; };

  const taper = new THREE.CylinderGeometry(1, 0.78, 1, 20);
  const torso = part(taper, jersey);
  const hem = part(taper, stripe);
  const cuffs = [part(cyl, glove), part(cyl, glove)];
  const shoulders = [part(sph, jersey), part(sph, jersey)];
  const upper = [part(cyl, jersey), part(cyl, jersey)];
  const fore = [part(cyl, jersey), part(cyl, jersey)];
  const hands = [part(sph, glove), part(sph, glove)];
  const shell = part(sph, pants);
  const thighs = [part(cyl, pants), part(cyl, pants)];
  const shins = [part(cyl, jersey), part(cyl, jersey)];
  const knees = [part(sph, pants), part(sph, pants)];
  const boots = [part(new THREE.BoxGeometry(1, 1, 1), helmet), part(new THREE.BoxGeometry(1, 1, 1), helmet)];
  const runners = [part(new THREE.BoxGeometry(1, 1, 1), skin), part(new THREE.BoxGeometry(1, 1, 1), skin)];
  const neck = part(cyl, pants);
  const head = part(sph, helmet);
  const visor = part(new THREE.SphereGeometry(1, 18, 12, 0, Math.PI, Math.PI * 0.35, Math.PI * 0.3), new THREE.MeshStandardMaterial({ color: 0xbfd8ee, roughness: 0.1, transparent: true, opacity: 0.7 }));
  const shaft = part(cyl, stickMat);
  const blade = part(new THREE.BoxGeometry(1, 1, 1), stickMat);
  const tape = part(new THREE.BoxGeometry(1, 1, 1), tapeMat);
  scene.add(group);

  let f = new THREE.Vector2(1, 0);   // u axis on the ice (rink x, y), this frame
  let n = new THREE.Vector2(0, 1);   // w axis, this frame
  let keys = [];
  let motion = null;                 // sampled every ICE_STEP s: where he is, which way he faces, how he skates
  let track = null;
  let carries = true;                // blade on the puck from the catch to the release

  const toRink = (o, [u, w, z]) => v3(o[0] + u * f.x + w * n.x, o[1] + u * f.y + w * n.y, z);
  const dirRink = (u, w, z = 0) => v3(u * f.x + w * n.x, u * f.y + w * n.y, z).normalize();

  function load(tr) {
    track = tr;
    const nF = tr.t.length;
    const [r, g] = tr.line;
    const fs = new THREE.Vector2(g[0] - r[0], g[1] - r[1]).normalize();   // shooting frame
    const ns = new THREE.Vector2(-fs.y, fs.x);
    const tRec = tr.t[tr.rec];
    const tRel = tr.t[tr.rel];
    const oneTimer = tRel - tRec <= 0.1;
    keys = oneTimer
      ? [[tRec - 0.55, POSES.ready], [Math.min(tRec - 0.12, -0.2), POSES.windup], [0, POSES.strike], [0.3, POSES.sweep], [0.95, POSES.recover]]
      : [[tRec, POSES.ready], [Math.max(tRec + 0.05, -0.16), POSES.load], [0, POSES.release], [0.3, POSES.follow], [0.95, POSES.recover]];

    // puck on every frame, holding the nearest tracked position through gaps
    const puck = tr.p.map((p) => p);
    for (let i = 1; i < nF; i += 1) if (!puck[i]) puck[i] = puck[i - 1];
    for (let i = nF - 2; i >= 0; i -= 1) if (!puck[i]) puck[i] = puck[i + 1];
    const at = (i, pose) => {
      const p = i === tr.rel ? r : (puck[i] ?? r);   // release: the fitted release point
      const b = pose.blade;
      return [p[0] - b[0] * fs.x - b[1] * ns.x, p[1] - b[0] * fs.y - b[1] * ns.y];
    };

    // Tracked: the blade is on the puck at the catch and at the release. In
    // between he moves at the steady speed that takes him from one to the other
    // (the puck is often hidden behind him, so it isn't read frame by frame).
    let oRec = oneTimer ? at(tr.rel, POSES.strike) : at(tr.rec, POSES.ready);
    const oRel = oneTimer ? oRec : at(tr.rel, POSES.release);
    // On a couple of reps the puck covers ground no skater could between the
    // catch and the release (the catch frame is off). Then he moves no faster
    // than MAX_CARRY and the blade isn't on the puck at the catch.
    carries = true;
    const carry = Math.hypot(oRel[0] - oRec[0], oRel[1] - oRec[1]) / ((tRel - tRec) || 1);
    if (!oneTimer && carry > MAX_CARRY) {
      const k = MAX_CARRY / carry;
      oRec = [oRel[0] + (oRec[0] - oRel[0]) * k, oRel[1] + (oRec[1] - oRel[1]) * k];
      carries = false;
    }
    const toNet = new THREE.Vector2(88 - oRel[0], -oRel[1]).normalize();
    let vCarry = [0, 0];
    if (!oneTimer) vCarry = [(oRel[0] - oRec[0]) / (tRel - tRec), (oRel[1] - oRec[1]) / (tRel - tRec)];
    // a one-timer is taken gliding toward the net (drawn, not measured)
    const vArr = oneTimer ? [toNet.x * 3, toNet.y * 3] : vCarry;
    const tA = oneTimer ? tRel : tRec;
    const A = oneTimer ? oRel : oRec;
    const va = Math.min(Math.hypot(...vArr), 20);
    const thA = va > 0.5 ? Math.atan2(vArr[1], vArr[0]) : Math.atan2(toNet.y, toNet.x);

    // he turns from skating to his shooting stance over this window, gliding
    const turn0 = oneTimer ? tRec - 0.85 : tRec - 0.45;
    const turn1 = oneTimer ? tRec - 0.55 : tRec - 0.05;
    const glide = tA - turn0 + 0.05;

    // Drawn: the skate in before the catch, built backward from the catch so he
    // arrives at the measured spot, at the measured speed. Strides at a cruising
    // speed, then a glide that slows to the arrival speed. The curve comes in
    // from the boards side; if it would leave the ice, he skates in slower.
    const t0 = tr.t[0];
    const tEnd = tr.t[nF - 1];
    const steps = Math.ceil((tEnd - t0) / ICE_STEP) + 1;
    const approach = (vc, bendSign) => {
      const span = Math.max(tA - t0, 1e-3);
      const out = [];
      let x = A[0];
      let y = A[1];
      for (let tau = 0; tau <= span + ICE_STEP; tau += ICE_STEP) {
        const v = tau < glide ? va + (vc - va) * (tau / glide) : vc;
        const th = thA + bendSign * 0.55 * smooth(tau / Math.max(span, 0.8));
        out.push({ x, y, v, th, e: smooth((tau - glide) / 0.25) });
        x -= Math.cos(th) * v * ICE_STEP;
        y -= Math.sin(th) * v * ICE_STEP;
      }
      return out;
    };
    let path = null;
    for (let vc = Math.min(Math.max(va + 3, 6), 14); !path && vc > 1; vc *= 0.8) {
      const cands = [1, -1].map((sg) => approach(vc, sg)).filter((c) => c.every((q) => onIce(q.x, q.y)));
      cands.sort((p1, p2) => Math.abs(p2[p2.length - 1].y) - Math.abs(p1[p1.length - 1].y));
      path = cands[0] ?? null;
    }
    path = path ?? approach(0, 1);

    // Drawn: after the release he drifts on with the speed he shot with, slowing
    // on the ice, and stays well out of the crease.
    const vOut = vArr.map((c) => c * Math.min(1, 12 / (Math.hypot(...vArr) || 1)));
    const TAU = 0.9;
    let drift = TAU;
    const reach = Math.hypot(...vOut) * TAU;
    if (reach > 0) {
      for (let k = 0; k < 20; k += 1) {
        const ex = oRel[0] + vOut[0] * drift;
        const ey = oRel[1] + vOut[1] * drift;
        if (ex < 80 && Math.hypot(89 - ex, ey) > 12) break;
        drift *= 0.8;
      }
    }

    const shotHeading = Math.atan2(fs.y, fs.x);
    let phase = 0.3;
    motion = [];
    for (let k = 0; k < steps; k += 1) {
      const t = t0 + k * ICE_STEP;
      let o;
      let skateTh;
      let v;
      let effort;
      if (t <= tA) {
        const q = path[Math.min(path.length - 1, Math.max(0, Math.round((tA - t) / ICE_STEP)))];
        o = [q.x, q.y]; skateTh = q.th; v = q.v; effort = q.e;
      } else if (t <= tRel) {
        const kk = (t - tRec) / ((tRel - tRec) || 1);
        o = [lerp(oRec[0], oRel[0], kk), lerp(oRec[1], oRel[1], kk)]; skateTh = thA; v = va; effort = 0;
      } else {
        const d = drift * (1 - Math.exp(-(t - tRel) / TAU));
        o = [oRel[0] + vOut[0] * d, oRel[1] + vOut[1] * d]; skateTh = thA; v = 0; effort = 0;
      }
      phase += Math.min(1.5, 0.6 + 0.06 * v) * ICE_STEP;
      // skating frame: chest (w) along the way he moves, so u = that turned 90 degrees right
      const skateHeading = skateTh - Math.PI / 2;
      let dh = shotHeading - skateHeading;
      dh = Math.atan2(Math.sin(dh), Math.cos(dh));
      const w = smooth((t - turn0) / (turn1 - turn0));
      motion.push({ o, heading: skateHeading + dh * w, w, effort, phase });
    }
    group.visible = true;
  }

  function sample(t) {
    const x = Math.min(Math.max((t - track.t[0]) / ICE_STEP, 0), motion.length - 1);
    const i = Math.min(Math.floor(x), motion.length - 2);
    const a = motion[i];
    const b = motion[Math.max(i + 1, 0)] ?? a;
    const k = x - i;
    return {
      o: [lerp(a.o[0], b.o[0], k), lerp(a.o[1], b.o[1], k)],
      heading: lerp(a.heading, b.heading, k), w: lerp(a.w, b.w, k),
      effort: lerp(a.effort, b.effort, k), phase: lerp(a.phase, b.phase, k),
    };
  }

  function update(pos, t) {
    if (!track) return null;
    const m = sample(t);
    const o = m.o;
    f = new THREE.Vector2(Math.cos(m.heading), Math.sin(m.heading));
    n = new THREE.Vector2(-f.y, f.x);
    const P = m.w >= 1 ? blend(keys, t) : mix(skatePose(m.phase, m.effort), blend(keys, t), m.w);
    const L = (p) => toRink(o, p);

    const c = Math.cos(P.twist);
    const s = Math.sin(P.twist);
    const across = [c, s];                 // his right shoulder direction in (u, w)
    const chest = L(P.chest);
    const pelvis = L(P.pelvis);
    const facing = dirRink(-s, c);
    const shR = L([P.chest[0] + 0.78 * c, P.chest[1] + 0.78 * s, P.chest[2] + 0.15]);
    const shL = L([P.chest[0] - 0.78 * c, P.chest[1] - 0.78 * s, P.chest[2] + 0.15]);
    const hc = Math.cos(P.twist * 0.5);
    const hs = Math.sin(P.twist * 0.5);
    const hipR = L([P.pelvis[0] + 0.45 * hc, P.pelvis[1] + 0.45 * hs, P.pelvis[2]]);
    const hipL = L([P.pelvis[0] - 0.45 * hc, P.pelvis[1] - 0.45 * hs, P.pelvis[2]]);
    const ankR = L([P.feet[0][0], P.feet[0][1], 0.3 + P.feet[0][2]]);
    const ankL = L([P.feet[1][0], P.feet[1][1], 0.3 + P.feet[1][2]]);

    const neckBase = shR.clone().lerp(shL, 0.5);
    orient(torso, pelvis, neckBase, facing, 0.74, 0.48);
    orient(hem, pelvis.clone().lerp(neckBase, 0.1), pelvis.clone().lerp(neckBase, 0.2), facing, 0.66, 0.44);
    shoulders[0].position.copy(shR); shoulders[1].position.copy(shL);
    shoulders.forEach((m) => m.scale.setScalar(0.25));
    shell.position.copy(pelvis);
    shell.scale.set(0.7, 0.5, 0.6);

    // legs bend forward, the way the chest faces
    const legPole = dirRink(0, 1, 0.2);
    [[hipR, ankR], [hipL, ankL]].forEach(([h, a], k) => {
      const knee = bend(h, a, THIGH, SHIN, legPole);
      segment(thighs[k], h, knee, 0.3);
      segment(shins[k], knee, a, 0.2);
      knees[k].position.copy(knee); knees[k].scale.setScalar(0.23);
      const toe = dirRink(P.feet[k][3], 1);
      const foot = a.clone().setY(0.12 + P.feet[k][2]).addScaledVector(toe, 0.25);
      boots[k].position.copy(foot);
      boots[k].scale.set(0.42, 0.32, 1.05);
      boots[k].lookAt(foot.clone().add(toe));
      runners[k].position.copy(foot).setY(foot.y - 0.09);
      runners[k].scale.set(0.05, 0.06, 1.05);
      runners[k].lookAt(runners[k].position.clone().add(toe));
    });

    // stick: puck point on the blade, heel behind it, shaft up through both hands
    const contact = L(P.blade).setY(Math.max(L(P.blade).y, 0.04));
    const top = L(P.hand);
    const toeDir = new THREE.Vector3().subVectors(contact, pelvis).setY(0).normalize();
    const heel = contact.clone().addScaledVector(toeDir, -0.45);
    const shaftDir = new THREE.Vector3().subVectors(top, heel).normalize();
    const knob = top.clone().addScaledVector(shaftDir, 0.35);
    segment(shaft, heel.clone().addScaledVector(shaftDir, 0.12), knob, 0.06);
    const bladeMid = heel.clone().addScaledVector(toeDir, 0.5).setY(heel.y + 0.06);
    blade.position.copy(bladeMid);
    blade.scale.set(0.06, 0.25, 1.0);
    blade.lookAt(bladeMid.clone().add(toeDir));
    tape.position.copy(bladeMid).addScaledVector(facing, 0.04);
    tape.scale.set(0.02, 0.2, 0.55);
    tape.quaternion.copy(blade.quaternion);

    // arms: top hand (right) at the knob, bottom hand (left) a third of the way down
    const bottom = top.clone().lerp(heel, 0.3);
    const rightOut = dirRink(...across, -0.6);
    const leftOut = dirRink(-across[0], -across[1], -0.6);
    [[shR, top, rightOut], [shL, bottom, leftOut]].forEach(([sh, hand, pole], k) => {
      const elbow = bend(sh, hand, UPPER_ARM, FOREARM, pole);
      segment(upper[k], sh, elbow, 0.18);
      segment(fore[k], elbow, hand, 0.15);
      const wrist = elbow.clone().lerp(hand, 0.72);
      segment(cuffs[k], wrist, hand, 0.19);
      hands[k].position.copy(hand); hands[k].scale.setScalar(0.2);
    });

    const headPos = neckBase.clone().addScaledVector(facing, 0.25).add(new THREE.Vector3(0, 0.62, 0));
    segment(neck, neckBase, headPos, 0.16);
    head.position.copy(headPos); head.scale.set(0.4, 0.43, 0.45);
    visor.position.copy(headPos); visor.scale.setScalar(0.45);
    visor.lookAt(headPos.clone().add(facing));
    return contact;
  }

  return { group, load, update, carries: () => carries };
}
