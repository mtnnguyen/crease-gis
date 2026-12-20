// The shooter. Only the goalie and the puck are tracked, so the shooter is drawn
// from the puck: he waits where the pass arrives, carries the puck on his blade
// until the release, then follows through toward the target.
//
// Mechanics follow standard coaching of the wrist shot: sideways stance with
// the front shoulder to the net, puck drawn back beside the back foot, trunk
// turned away from the net, then the weight moves from the back leg to the
// front as the stick sweeps through and follows toward the target. One-timers
// (released within 0.1 s of the catch) get a wind-up before the puck arrives.
//
// He shoots left (the most common hand in the NHL). Local frame: u points from
// the release point to the target, w is the way his chest faces, z is up.
// Units are feet, as in the rest of the replay.

import * as THREE from 'three';

const v3 = (x, y, z) => new THREE.Vector3(x, z, -y);

// Key poses. pelvis/chest/hand/blade are [u, w, z]; twist turns the shoulders
// away from the net (radians); blade is the point on the blade the puck sits on.
const POSES = {
  ready: { pelvis: [0, -0.1, 2.6], chest: [0.05, 0.85, 3.95], twist: 0.15, hand: [-0.3, 1.25, 3.1], blade: [-0.6, 2.9, 0] },
  load: { pelvis: [-0.45, -0.1, 2.5], chest: [-0.6, 0.75, 3.85], twist: 0.6, hand: [-0.85, 1.2, 3.25], blade: [-2.4, 2.1, 0] },
  release: { pelvis: [0.45, -0.05, 2.55], chest: [0.65, 0.95, 3.85], twist: -0.2, hand: [0.35, 1.35, 3.0], blade: [1.3, 2.75, 0] },
  follow: { pelvis: [0.6, 0, 2.75], chest: [0.85, 0.75, 4.15], twist: -0.55, hand: [1.05, 1.2, 3.8], blade: [3.0, 2.0, 1.9] },
  windup: { pelvis: [-0.4, -0.1, 2.65], chest: [-0.5, 0.6, 4.2], twist: 0.95, hand: [-1.3, 0.8, 4.4], blade: [-3.2, 0.6, 3.8] },
  strike: { pelvis: [0.4, -0.05, 2.5], chest: [0.6, 0.95, 3.8], twist: -0.1, hand: [0.2, 1.35, 3.0], blade: [1.0, 2.8, 0] },
  sweep: { pelvis: [0.6, 0, 2.75], chest: [0.95, 0.7, 4.25], twist: -0.7, hand: [1.15, 1.0, 4.4], blade: [3.3, 1.4, 3.1] },
};
const FRONT_FOOT = [1.35, 0.05];
const BACK_FOOT = [-1.4, -0.2];
const THIGH = 1.55;
const SHIN = 1.6;
const UPPER_ARM = 1.05;
const FOREARM = 1.0;

const ease = (k) => k * k * (3 - 2 * k);
const lerp = (a, b, k) => a + (b - a) * k;
const lerp3 = (a, b, k) => a.map((x, i) => lerp(x, b[i], k));

function blend(keys, t) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i += 1) {
    const [t1, p1] = keys[i];
    const [t0, p0] = keys[i - 1];
    if (t <= t1) {
      const k = ease((t - t0) / ((t1 - t0) || 1));
      return {
        pelvis: lerp3(p0.pelvis, p1.pelvis, k), chest: lerp3(p0.chest, p1.chest, k),
        twist: lerp(p0.twist, p1.twist, k), hand: lerp3(p0.hand, p1.hand, k), blade: lerp3(p0.blade, p1.blade, k),
      };
    }
  }
  return keys[keys.length - 1][1];
}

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

  let f = new THREE.Vector2(1, 0);   // u axis on the ice (rink x, y)
  let n = new THREE.Vector2(0, 1);   // w axis
  let keys = [];
  let origin = [];                   // per frame [x, y] in rink feet
  let track = null;

  const toRink = (o, [u, w, z]) => v3(o[0] + u * f.x + w * n.x, o[1] + u * f.y + w * n.y, z);
  const dirRink = (u, w, z = 0) => v3(u * f.x + w * n.x, u * f.y + w * n.y, z).normalize();

  function load(tr) {
    track = tr;
    const nF = tr.t.length;
    const [r, g] = tr.line;
    f = new THREE.Vector2(g[0] - r[0], g[1] - r[1]).normalize();
    n = new THREE.Vector2(-f.y, f.x);
    const tRec = tr.t[tr.rec];
    const oneTimer = tr.t[tr.rel] - tRec <= 0.1;
    keys = oneTimer
      ? [[tRec - 0.6, POSES.ready], [Math.min(tRec - 0.12, -0.2), POSES.windup], [0, POSES.strike], [0.3, POSES.sweep]]
      : [[tRec, POSES.ready], [Math.max(tRec + 0.05, -0.16), POSES.load], [0, POSES.release], [0.3, POSES.follow]];

    // puck on every frame, holding the nearest tracked position through gaps
    const puck = tr.p.map((p) => p);
    for (let i = 1; i < nF; i += 1) if (!puck[i]) puck[i] = puck[i - 1];
    for (let i = nF - 2; i >= 0; i -= 1) if (!puck[i]) puck[i] = puck[i + 1];
    const at = (i, pose) => {
      const p = i === tr.rel ? r : (puck[i] ?? r);   // release: the fitted release point
      const b = pose.blade;
      return [p[0] - b[0] * f.x - b[1] * n.x, p[1] - b[0] * f.y - b[1] * n.y];
    };
    // He waits where the pass arrives with the blade on the puck, glides to the
    // spot he shoots from, and has the blade on the puck again at the release.
    // The puck is often hidden behind him while he carries it, so the path
    // between those two moments is eased, not read frame by frame.
    const oRec = oneTimer ? at(tr.rel, POSES.strike) : at(tr.rec, POSES.ready);
    const oRel = oneTimer ? oRec : at(tr.rel, POSES.release);
    const tRel = tr.t[tr.rel];
    origin = tr.t.map((t, i) => {
      if (i <= tr.rec) return oRec;
      if (i >= tr.rel) return oRel;
      const k = ease((t - tRec) / ((tRel - tRec) || 1));
      return [lerp(oRec[0], oRel[0], k), lerp(oRec[1], oRel[1], k)];
    });
    group.visible = true;
  }

  function update(pos, t) {
    if (!track) return null;
    const i = Math.min(Math.round(pos), origin.length - 1);
    const o = origin[i];
    const P = blend(keys, t);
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
    const ankR = L([...FRONT_FOOT, 0.3]);
    const ankL = L([...BACK_FOOT, 0.3]);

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
      const toe = dirRink(0.35, 1);
      const foot = a.clone().setY(0.12).addScaledVector(toe, 0.25);
      boots[k].position.copy(foot);
      boots[k].scale.set(0.42, 0.32, 1.05);
      boots[k].lookAt(foot.clone().add(toe));
      runners[k].position.copy(foot).setY(0.03);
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

  return { group, load, update };
}
