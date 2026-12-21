// The shooter. Only the goalie and the puck were tracked, so the shooter is drawn.
// What comes from the data: where he takes the pass (the puck reaches his blade),
// how fast he moves while he has the puck (the puck's path from the catch to the
// release), where he releases it, how long he holds it and how high the shot
// goes. Everything else is drawn to fit those points: he skates into the spot
// the pass arrives at with a few strides, glides as he turns his shoulders to
// the net, carries the puck at the measured speed, shoots, and drifts on with
// his momentum after the release. The path he skates in on before the catch is
// not known; it is made up so that he arrives at the catch moving the way the
// carry shows.
//
// The shot he takes follows how long he had the puck:
// - one-timer (released within 0.1 s of the catch): a short slap-shot swing.
//   The stick is wound up before the pass arrives, comes down onto the ice just
//   behind the puck so the shaft bends, and follows through high.
// - snap shot (released within 0.4 s): a short pull of the puck toward him, the
//   stick pressed into the ice to bend it, a quick release and a short finish.
// - wrist shot (held longer): the puck is dragged back beside the back skate
//   with the shoulders turned away from the net, then swept forward as the
//   weight moves from the back leg to the front, with the shaft bending and the
//   back skate coming off the ice as he follows through at the target.
// In every shot the hands lead the blade, the shaft is bent most just before
// the release and kicks straight as the puck leaves, and the blade finishes
// pointing where the shot went: low for a shot along the ice, up at the
// shoulder for one under the bar.
//
// He shoots left on every rep. The data doesn't say which way the shooter
// shoots and the puck's path doesn't show it, so the hand is drawn: left is
// the most common in the NHL. Local frame: w is the way
// his chest faces, u is to his right, z is up. While he shoots, u points from
// the release point to the target; while he skates, w points the way he moves.
// Units are feet and seconds, as in the rest of the replay.

import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

const v3 = (x, y, z) => new THREE.Vector3(x, z, -y);
const UP = new THREE.Vector3(0, 1, 0);

// Feet are [u, w, lift, toe]: right (front) skate first, then left (back).
// toe turns the skate outward (0 is straight ahead along w).
const STANCE = [[1.45, 0.1, 0, 0.3], [-1.45, -0.25, 0, 0.45]];
const WIDE = [[1.7, 0.15, 0, 0.3], [-1.65, -0.3, 0, 0.5]];
const BACK_UP = [[1.55, 0.2, 0, 0.3], [-1.5, -0.75, 0.45, 0.7]];

// Key poses. pelvis/chest/hand/blade are [u, w, z]; twist turns the shoulders
// away from the net (radians); hand is the top hand; blade is the point on the
// blade the puck sits on; flex is how far the shaft is bent (1 is about 4 in at
// the middle, the way an 85-flex stick bends on a hard shot).
const P = (pelvis, chest, twist, hand, blade, feet, flex = 0) => ({ pelvis, chest, twist, hand, blade, feet, flex });
const POSES = {
  // knees bent, chest over the puck, blade on the ice in front of him
  ready: P([0, -0.15, 2.45], [0.1, 0.8, 3.85], 0.1, [-0.15, 1.35, 3.0], [-0.3, 2.9, 0], STANCE),
  // wrist shot: puck dragged back beside the back skate, weight on the back leg
  drag: P([-0.55, -0.15, 2.35], [-0.55, 0.7, 3.75], 0.7, [-0.75, 1.3, 3.05], [-2.3, 2.3, 0], STANCE, 0.15),
  // hands come through ahead of the blade, shaft loading
  pull: P([0.05, -0.1, 2.35], [0.15, 0.95, 3.65], 0.3, [0.25, 1.4, 2.9], [-0.55, 2.75, 0], STANCE, 1),
  release: P([0.5, -0.05, 2.4], [0.75, 1.0, 3.7], -0.15, [0.6, 1.3, 2.95], [1.0, 2.8, 0.02], STANCE, 0.45),
  follow: P([0.7, 0.05, 2.5], [1.05, 0.95, 3.85], -0.55, [1.0, 1.1, 3.4], [3.1, 2.15, 0.9], BACK_UP, -0.15),
  // snap shot: a short pull toward him, then the stick pressed down
  cock: P([-0.25, -0.15, 2.4], [-0.15, 0.8, 3.8], 0.4, [-0.4, 1.3, 3.1], [-1.1, 2.55, 0], STANCE, 0.1),
  press: P([0.25, -0.1, 2.35], [0.4, 1.0, 3.65], 0.1, [0.45, 1.4, 2.85], [0.1, 2.75, 0], STANCE, 1),
  snapFollow: P([0.6, 0, 2.45], [0.9, 0.95, 3.8], -0.4, [0.95, 1.2, 3.25], [2.5, 2.4, 0.7], BACK_UP, -0.1),
  // one-timer: stick wound up behind him, then down through the puck
  windup: P([-0.45, -0.15, 2.5], [-0.55, 0.6, 4.0], 1.0, [-0.9, 1.05, 3.7], [-3.6, 1.0, 2.4], WIDE),
  strike: P([0.25, -0.1, 2.3], [0.45, 1.0, 3.6], 0.15, [0.55, 1.45, 2.85], [-0.25, 2.8, 0], WIDE, 1.2),
  slapRelease: P([0.55, -0.05, 2.35], [0.8, 1.0, 3.65], -0.1, [0.85, 1.35, 3.0], [1.05, 2.8, 0.02], WIDE, 0.5),
  sweep: P([0.75, 0.05, 2.5], [1.1, 0.8, 3.95], -0.7, [1.25, 0.95, 3.95], [3.3, 1.5, 2.2], BACK_UP, -0.2),
  // stick back on the ice, weight settled on both skates as he glides on
  recover: P([0.35, 0, 2.6], [0.5, 0.75, 3.95], -0.25, [0.35, 1.35, 3.05], [1.0, 2.9, 0], [[1.2, 0.1, 0, 0.3], [-1.2, -0.1, 0, 0.3]]),
};
const THIGH = 1.55;
const SHIN = 1.6;
const UPPER_ARM = 1.1;
const FOREARM = 1.05;
const GRIP = 0.4;        // bottom hand: this far down the shaft from the top hand

const ease = (k) => k * k * (3 - 2 * k);
const lerp = (a, b, k) => a + (b - a) * k;
const lerp3 = (a, b, k) => a.map((x, i) => lerp(x, b[i], k));

function mix(a, b, k) {
  return {
    pelvis: lerp3(a.pelvis, b.pelvis, k), chest: lerp3(a.chest, b.chest, k), twist: lerp(a.twist, b.twist, k),
    hand: lerp3(a.hand, b.hand, k), blade: lerp3(a.blade, b.blade, k), flex: lerp(a.flex, b.flex, k),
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

// The follow-through ends with the blade pointing where the shot went: about
// knee high for a shot along the ice, at the shoulder for one under the bar.
function finish(pose, goalZ, scale = 1) {
  const h = Math.min(2.8, Math.max(0.25, 0.35 + 0.55 * goalZ)) * scale;
  const blade = [pose.blade[0], pose.blade[1], Math.max(h, pose.blade[2] * 0.5)];
  const hand = [pose.hand[0], pose.hand[1], pose.hand[2] + 0.25 * (h - pose.blade[2])];
  return { ...pose, blade, hand };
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
    return [side * (0.55 + 1.1 * e), 0.15 - 0.9 * e, lift * effort, side * (0.15 + 0.35 * e)];
  });
  const sway = Math.sin(2 * Math.PI * phase) * effort;      // + while the right skate pushes
  const bob = Math.abs(Math.cos(2 * Math.PI * phase)) * effort;
  return {
    pelvis: [-0.22 * sway, 0, 2.5 - 0.08 * bob],
    chest: [-0.1 * sway, 1.0 + 0.15 * effort, 3.8 - 0.1 * effort],
    twist: 0.12 * sway,
    hand: [0.3 + 0.2 * sway, 1.45, 3.05],
    blade: [-0.9 + 0.35 * sway, 3.1, 0],
    flex: 0,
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

// Unit cylinder (or any piece built along y from -0.5 to 0.5) stretched between two points.
function segment(mesh, a, b, r, rz = r) {
  const dir = new THREE.Vector3().subVectors(b, a);
  const len = dir.length();
  mesh.position.copy(a).addScaledVector(dir, 0.5);
  mesh.scale.set(r, Math.max(len, 1e-3), rz);
  if (len > 1e-6) mesh.quaternion.setFromUnitVectors(UP, dir.divideScalar(len));
}

// Turn obj so its local y runs from a toward b and its local z faces `facing`.
const basis = new THREE.Matrix4();
function orient(obj, origin, yDir, facing) {
  const y = yDir.clone().normalize();
  const z = facing.clone().addScaledVector(y, -facing.dot(y));
  if (z.lengthSq() < 1e-6) z.set(1, 0, 0);
  z.normalize();
  const x = new THREE.Vector3().crossVectors(y, z);
  basis.makeBasis(x, y, z);
  obj.quaternion.setFromRotationMatrix(basis);
  obj.position.copy(origin);
}

// Jersey over shoulder pads: hem at y = 0, collar at y = 1, wide and square at the shoulders.
function jerseyGeometry() {
  const prof = [[0, -0.02], [0.8, -0.02], [0.84, 0.1], [0.8, 0.35], [0.86, 0.6], [0.98, 0.8], [1.0, 0.88], [0.82, 0.98], [0.42, 1.03], [0, 1.04]];
  return new THREE.LatheGeometry(prof.map(([r, y]) => new THREE.Vector2(r, y)), 28);
}

function band(y0, y1, r) {
  return new THREE.LatheGeometry([new THREE.Vector2(r, y0), new THREE.Vector2(r, y1)], 28);
}

// Number on the back of the jersey.
function numberTexture(text) {
  const c = document.createElement('canvas');
  c.width = 128; c.height = 128;
  const x = c.getContext('2d');
  x.font = 'bold 92px system-ui, sans-serif';
  x.textAlign = 'center';
  x.textBaseline = 'middle';
  x.lineWidth = 10;
  x.strokeStyle = '#1b1f27';
  x.strokeText(text, 64, 70);
  x.fillStyle = '#f4f4f4';
  x.fillText(text, 64, 70);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function createSkater(scene) {
  const mat = (color, roughness = 0.6) => new THREE.MeshStandardMaterial({ color, roughness });
  const C = {
    jersey: mat(0xc8202f, 0.75),
    white: mat(0xf4f4f4, 0.7),
    black: mat(0x1b1f27, 0.6),
    pants: mat(0x1b1f27, 0.55),
    glove: mat(0x23262d, 0.5),
    palm: mat(0x8a6a4a, 0.8),
    helmet: mat(0x1b1f27, 0.3),
    skin: mat(0xd9a989, 0.7),
    boot: mat(0x16181d, 0.4),
    holder: mat(0xeceff3, 0.4),
    steel: new THREE.MeshStandardMaterial({ color: 0xc9d1da, roughness: 0.25, metalness: 0.8 }),
    stick: mat(0x2b2b2b, 0.4),
    stickTrim: mat(0xc8202f, 0.4),
    tape: mat(0xf2f2f2, 0.85),
  };
  const cyl = new THREE.CylinderGeometry(1, 1, 1, 16);
  const taper = new THREE.CylinderGeometry(0.8, 1, 1, 16);   // narrow end at the top (+y)
  const sph = new THREE.SphereGeometry(1, 18, 12);
  const box = new THREE.BoxGeometry(1, 1, 1);
  const group = new THREE.Group();
  const add = (parent, geo, m, x = 0, y = 0, z = 0) => {
    const mesh = new THREE.Mesh(geo, m);
    mesh.position.set(x, y, z);
    parent.add(mesh);
    return mesh;
  };
  const part = (geo, m) => add(group, geo, m);

  // ---- torso: red jersey over shoulder pads, white and black stripes at the hem, number on the back
  const torso = new THREE.Group();
  group.add(torso);
  add(torso, jerseyGeometry(), C.jersey);
  add(torso, band(0.1, 0.17, 0.835), C.white);
  add(torso, band(0.17, 0.21, 0.83), C.black);
  add(torso, band(0.21, 0.28, 0.82), C.white);
  const collar = add(torso, new THREE.TorusGeometry(0.34, 0.06, 8, 24), C.white, 0, 1.0, 0.03);
  collar.rotation.x = Math.PI / 2;
  const num = add(torso, new THREE.PlaneGeometry(0.9, 0.9), new THREE.MeshStandardMaterial({ map: numberTexture('19'), transparent: true, roughness: 0.8 }), 0, 0.6, -0.875);
  num.rotation.y = Math.PI;

  const yoke = [part(sph, C.jersey), part(sph, C.jersey)];            // shoulder caps
  const upper = [part(taper, C.jersey), part(taper, C.jersey)];      // loose sleeves
  const elbowPads = [part(sph, C.jersey), part(sph, C.jersey)];
  const fore = [part(taper, C.jersey), part(taper, C.jersey)];
  const sleeveBands = [[part(cyl, C.white), part(cyl, C.black)], [part(cyl, C.white), part(cyl, C.black)]];

  // ---- gloves: padded cuff, back-of-hand roll and fingers, held around the shaft
  function buildGlove() {
    const g = new THREE.Group();
    add(g, new RoundedBoxGeometry(0.36, 0.36, 0.38, 3, 0.09), C.glove, 0, -0.18, 0);              // cuff
    add(g, new RoundedBoxGeometry(0.38, 0.06, 0.4, 2, 0.02), C.stickTrim, 0, -0.03, 0);            // cuff trim
    add(g, new RoundedBoxGeometry(0.3, 0.3, 0.33, 3, 0.1), C.glove, 0, 0.14, 0.02);                // back of hand
    add(g, new RoundedBoxGeometry(0.28, 0.2, 0.3, 3, 0.09), C.glove, 0, 0.32, 0.06);               // fingers
    add(g, new RoundedBoxGeometry(0.22, 0.18, 0.08, 2, 0.03), C.palm, 0, 0.2, -0.15);              // palm
    group.add(g);
    return g;
  }
  const gloves = [buildGlove(), buildGlove()];

  // ---- hockey pants (breezers), socks over the shin guards, skates
  const shell = part(new RoundedBoxGeometry(1, 1, 1, 4, 0.3), C.pants);
  const belt = part(cyl, C.black);
  const breezers = [part(new THREE.CylinderGeometry(0.85, 1, 1, 16), C.pants), part(new THREE.CylinderGeometry(0.85, 1, 1, 16), C.pants)];
  const thighs = [part(cyl, C.jersey), part(cyl, C.jersey)];
  const socks = [part(new THREE.CylinderGeometry(1, 0.72, 1, 16), C.jersey), part(new THREE.CylinderGeometry(1, 0.72, 1, 16), C.jersey)];
  const sockBands = [[part(cyl, C.white), part(cyl, C.black), part(cyl, C.white)], [part(cyl, C.white), part(cyl, C.black), part(cyl, C.white)]];
  const knees = [part(sph, C.jersey), part(sph, C.jersey)];
  // skate origin: bottom of the steel, toe toward +z
  function buildSkate() {
    const g = new THREE.Group();
    add(g, new RoundedBoxGeometry(0.34, 0.4, 0.95, 3, 0.11), C.boot, 0, 0.42, 0.04);       // boot
    add(g, new RoundedBoxGeometry(0.3, 0.32, 0.22, 3, 0.08), C.boot, 0, 0.62, -0.28);      // ankle
    const tendon = add(g, new RoundedBoxGeometry(0.16, 0.26, 0.06, 2, 0.03), C.boot, 0, 0.8, -0.4);
    tendon.rotation.x = -0.35;
    add(g, new RoundedBoxGeometry(0.36, 0.05, 0.96, 2, 0.02), C.white, 0, 0.24, 0.04);     // outsole edge
    add(g, new RoundedBoxGeometry(0.16, 0.16, 0.98, 2, 0.05), C.holder, 0, 0.14, 0.04);   // holder
    add(g, new RoundedBoxGeometry(0.03, 0.07, 1.06, 1, 0.01), C.steel, 0, 0.035, 0.04);   // steel
    group.add(g);
    return g;
  }
  const skates = [buildSkate(), buildSkate()];

  // ---- head: helmet with ear guards and a half visor over the face
  const head = new THREE.Group();
  group.add(head);
  const face = add(head, sph, C.skin, 0, -0.08, 0.06);
  face.scale.set(0.27, 0.34, 0.3);
  const brow = add(head, new RoundedBoxGeometry(0.5, 0.06, 0.06, 2, 0.02), C.helmet, 0, 0.04, 0.37);
  for (const s of [-1, 1]) add(head, sph, C.black, s * 0.09, -0.04, 0.33).scale.set(0.035, 0.025, 0.02);
  const lid = add(head, new THREE.SphereGeometry(1, 20, 14, 0, Math.PI * 2, 0, Math.PI * 0.58), C.helmet, 0, 0.0, -0.02);
  lid.scale.set(0.37, 0.4, 0.42);
  for (const s of [-1, 1]) {
    const ear = add(head, new RoundedBoxGeometry(0.1, 0.26, 0.24, 2, 0.04), C.helmet, s * 0.33, -0.12, -0.02);
    ear.rotation.z = s * 0.1;
  }
  const visor = add(head, new THREE.SphereGeometry(1, 18, 10, Math.PI * 0.2, Math.PI * 0.6, Math.PI * 0.4, Math.PI * 0.2),
    new THREE.MeshStandardMaterial({ color: 0xbfd8ee, roughness: 0.05, transparent: true, opacity: 0.55 }), 0, 0, 0.0);
  visor.scale.set(0.39, 0.42, 0.43);
  visor.rotation.y = -Math.PI / 2;
  const chin = add(head, new THREE.TorusGeometry(0.2, 0.025, 6, 16, Math.PI), C.black, 0, -0.18, 0.05);
  chin.rotation.set(Math.PI / 2, 0, Math.PI);
  const neck = part(cyl, C.skin);

  // ---- stick: shaft in pieces so it can bend, knob and blade taped, curved blade
  const SHAFT_N = 8;
  const shaft = [];
  for (let k = 0; k < SHAFT_N; k += 1) shaft.push(part(box, k === 2 ? C.stickTrim : C.stick));
  const knob = part(box, C.tape);
  const BLADE_N = 4;
  const blade = [];
  const bladeTape = [];
  for (let k = 0; k < BLADE_N; k += 1) {
    blade.push(part(box, C.stick));
    bladeTape.push(part(box, C.tape));
  }
  group.traverse((o) => { if (o.isMesh) o.frustumCulled = false; });
  scene.add(group);

  // soft contact shadow on the ice
  const sc = document.createElement('canvas');
  sc.width = sc.height = 64;
  const sx = sc.getContext('2d');
  const grad = sx.createRadialGradient(32, 32, 0, 32, 32, 32);
  grad.addColorStop(0, 'rgba(20,30,50,0.3)');
  grad.addColorStop(1, 'rgba(20,30,50,0)');
  sx.fillStyle = grad;
  sx.fillRect(0, 0, 64, 64);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(sc), transparent: true, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.renderOrder = 1;
  group.add(shadow);

  let f = new THREE.Vector2(1, 0);   // u axis on the ice (rink x, y), this frame
  let n = new THREE.Vector2(0, 1);   // w axis, this frame
  let keys = [];
  let motion = null;                 // sampled every ICE_STEP s: where he is, which way he faces, how he skates
  let track = null;
  let carries = true;                // blade on the puck from the catch to the release
  let kind = 'wrist';

  const toRink = (o, [u, w, z]) => v3(o[0] + u * f.x + w * n.x, o[1] + u * f.y + w * n.y, z);
  const dirRink = (u, w, z = 0) => v3(u * f.x + w * n.x, u * f.y + w * n.y, z).normalize();

  function shotKeys(tRec, tRel, goalZ) {
    const held = tRel - tRec;
    if (held <= 0.1) {
      kind = 'one-timer';
      return [[tRec - 0.75, POSES.ready], [Math.min(tRec - 0.15, -0.22), POSES.windup], [-0.035, POSES.strike],
        [0, POSES.slapRelease], [0.22, finish(POSES.sweep, goalZ, 1.15)], [0.5, finish(POSES.sweep, goalZ, 1.05)], [1.15, POSES.recover]];
    }
    if (held <= 0.4) {
      kind = 'snap';
      return [[tRec, POSES.ready], [Math.max(tRec + 0.06, -0.2), POSES.cock], [-0.05, POSES.press], [0, POSES.release],
        [0.16, finish(POSES.snapFollow, goalZ, 0.9)], [0.45, finish(POSES.snapFollow, goalZ, 0.85)], [1.05, POSES.recover]];
    }
    kind = 'wrist';
    return [[tRec, POSES.ready], [Math.max(tRec + 0.12, -0.75), POSES.ready], [-0.28, POSES.drag], [-0.08, POSES.pull], [0, POSES.release],
      [0.2, finish(POSES.follow, goalZ)], [0.5, finish(POSES.follow, goalZ, 0.95)], [1.1, POSES.recover]];
  }

  function load(tr) {
    track = tr;
    const nF = tr.t.length;
    const [r, g] = tr.line;
    const fs = new THREE.Vector2(g[0] - r[0], g[1] - r[1]).normalize();   // shooting frame
    const ns = new THREE.Vector2(-fs.y, fs.x);
    const tRec = tr.t[tr.rec];
    const tRel = tr.t[tr.rel];
    const oneTimer = tRel - tRec <= 0.1;
    keys = shotKeys(tRec, tRel, g[2]);
    const atRelease = oneTimer ? POSES.slapRelease : POSES.release;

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
    let oRec = oneTimer ? at(tr.rel, atRelease) : at(tr.rec, POSES.ready);
    const oRel = oneTimer ? oRec : at(tr.rel, atRelease);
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
    const turn0 = oneTimer ? tRec - 1.05 : tRec - 0.45;
    const turn1 = oneTimer ? tRec - 0.75 : tRec - 0.05;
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

  // A point on the shaft: s = 0 at the heel, 1 at the end of the knob. The
  // shaft bends as a bow: the middle pushed `bow` away from the straight line.
  const shaftAt = (heel, end, bow, s) => heel.clone().lerp(end, s).addScaledVector(bow, 4 * s * (1 - s));

  function update(pos, t) {
    if (!track) return null;
    const m = sample(t);
    const o = m.o;
    f = new THREE.Vector2(Math.cos(m.heading), Math.sin(m.heading));
    n = new THREE.Vector2(-f.y, f.x);
    let Q = m.w >= 1 ? blend(keys, t) : mix(skatePose(m.phase, m.effort), blend(keys, t), m.w);
    const L = (p) => toRink(o, p);

    // bent over the puck while he shoots: chest forward and down over the front knee
    Q = { ...Q, chest: [Q.chest[0], Q.chest[1] + 0.15 * m.w, Q.chest[2] - 0.12 * m.w] };
    const c = Math.cos(Q.twist);
    const s = Math.sin(Q.twist);
    const chest = L(Q.chest);
    const pelvis = L(Q.pelvis);
    const facing = dirRink(-s, c);
    const SH = 0.82;
    const shR = L([Q.chest[0] + SH * c, Q.chest[1] + SH * s, Q.chest[2] + 0.05]);
    const shL = L([Q.chest[0] - SH * c, Q.chest[1] - SH * s, Q.chest[2] + 0.05]);
    const hc = Math.cos(Q.twist * 0.4);
    const hs = Math.sin(Q.twist * 0.4);
    const hipR = L([Q.pelvis[0] + 0.42 * hc, Q.pelvis[1] + 0.42 * hs, Q.pelvis[2]]);
    const hipL = L([Q.pelvis[0] - 0.42 * hc, Q.pelvis[1] - 0.42 * hs, Q.pelvis[2]]);
    const hipFacing = dirRink(-hs, hc);
    const ankR = L([Q.feet[0][0], Q.feet[0][1], 0.45 + Q.feet[0][2]]);
    const ankL = L([Q.feet[1][0], Q.feet[1][1], 0.45 + Q.feet[1][2]]);

    // torso from the hips to the base of the neck, square to the shoulders
    const neckBase = shR.clone().lerp(shL, 0.5);
    const spine = new THREE.Vector3().subVectors(neckBase, pelvis);
    const spineUp = spine.clone().normalize();
    orient(torso, pelvis.clone().addScaledVector(spineUp, 0.15), spine, facing);
    torso.scale.set(0.78, spine.length() - 0.05, 0.5);
    [shR, shL].forEach((sh, k) => {
      yoke[k].position.copy(sh).addScaledVector(spineUp, -0.05);
      yoke[k].scale.set(0.27, 0.24, 0.29);
    });

    // pants: a wide shell round the hips, legs of the pants down to above the knee
    orient(shell, pelvis.clone().addScaledVector(spineUp, -0.05), spineUp.clone().lerp(UP, 0.5), hipFacing);
    shell.scale.set(1.2, 0.85, 0.78);
    orient(belt, pelvis.clone().addScaledVector(spineUp, 0.38), spineUp, hipFacing);
    belt.scale.set(0.6, 0.08, 0.4);

    // legs bend forward, the way the hips face
    const legPole = hipFacing.clone().add(new THREE.Vector3(0, 0.2, 0));
    [[hipR, ankR], [hipL, ankL]].forEach(([h, a], k) => {
      const knee = bend(h, a, THIGH, SHIN, legPole);
      segment(breezers[k], h.clone().lerp(knee, -0.05), h.clone().lerp(knee, 0.72), 0.36);
      segment(thighs[k], h.clone().lerp(knee, 0.6), knee, 0.22);
      knees[k].position.copy(knee); knees[k].scale.setScalar(0.25);
      segment(socks[k], knee, a, 0.25);
      const bands = [[0.28, 0.36], [0.36, 0.4], [0.4, 0.48]];
      bands.forEach(([b0, b1], j) => segment(sockBands[k][j], knee.clone().lerp(a, b0), knee.clone().lerp(a, b1), 0.25 - 0.07 * b0 + 0.008));
      const toe = dirRink(Q.feet[k][3] * (k === 0 ? 1 : -1), 1);
      const lift = Q.feet[k][2];
      const base = a.clone().setY(lift).addScaledVector(toe, 0.05);
      // the back skate tips onto its toe as it comes off the ice
      const pitch = Math.min(0.7, lift * 1.5);
      const skUp = UP.clone().applyAxisAngle(new THREE.Vector3().crossVectors(UP, toe).normalize(), -pitch);
      orient(skates[k], base, skUp, toe);
    });

    // stick: puck point on the blade, heel behind it, shaft up through both hands
    const contact = L(Q.blade).setY(Math.max(L(Q.blade).y, 0.045));
    const top = L(Q.hand);
    const toeDir = new THREE.Vector3().subVectors(contact, pelvis).setY(0).normalize();
    const heel = contact.clone().addScaledVector(toeDir, -0.5);
    heel.y = Math.max(heel.y, 0.06);
    const shaftDir = new THREE.Vector3().subVectors(top, heel).normalize();
    const end = top.clone().addScaledVector(shaftDir, 0.3);
    // the shaft bows toward the target while it loads, and kicks back past straight after
    const target = dirRink(1, 0);
    const bow = target.clone().addScaledVector(shaftDir, -target.dot(shaftDir)).normalize().multiplyScalar(0.33 * Q.flex);
    for (let k = 0; k < SHAFT_N; k += 1) {
      const a = shaftAt(heel, end, bow, k / SHAFT_N);
      const b = shaftAt(heel, end, bow, (k + 1) / SHAFT_N);
      orient(shaft[k], a.clone().lerp(b, 0.5), new THREE.Vector3().subVectors(b, a), target);
      shaft[k].scale.set(0.075, a.distanceTo(b) + 0.01, 0.1);
    }
    const knobA = shaftAt(heel, end, bow, 0.93);
    orient(knob, knobA.clone().lerp(end, 0.5), new THREE.Vector3().subVectors(end, knobA), target);
    knob.scale.set(0.09, knobA.distanceTo(end) + 0.02, 0.115);
    // blade: from the heel out along toeDir, curving toward the target at the toe
    let p0 = heel.clone().setY(Math.max(contact.y - 0.045, 0) + 0.12);
    for (let k = 0; k < BLADE_N; k += 1) {
      const dir = toeDir.clone().applyAxisAngle(UP, -0.12 * k);
      const across = new THREE.Vector3().crossVectors(dir, UP);
      const p1 = p0.clone().addScaledVector(dir, 1.0 / BLADE_N);
      basis.makeBasis(dir, UP, across);
      blade[k].quaternion.setFromRotationMatrix(basis);
      blade[k].position.copy(p0).lerp(p1, 0.5);
      blade[k].scale.set(1.0 / BLADE_N + 0.02, 0.25, 0.05);
      bladeTape[k].quaternion.copy(blade[k].quaternion);
      bladeTape[k].position.copy(blade[k].position);
      bladeTape[k].scale.set(1.0 / BLADE_N + 0.01, 0.2, 0.06);
      p0 = p1;
    }

    // arms: top hand (right) at the knob, bottom hand (left) further down the shaft
    const bottom = shaftAt(heel, end, bow, 1 - GRIP - 0.06);
    const topHand = shaftAt(heel, end, bow, 0.9);
    const across = [c, s];
    const rightOut = dirRink(across[0], across[1], -0.9);
    const leftOut = dirRink(-across[0] * 0.6, -across[1] * 0.6 - 0.3, -0.9);
    [[shR, topHand, rightOut], [shL, bottom, leftOut]].forEach(([sh, hand, pole], k) => {
      const elbow = bend(sh, hand, UPPER_ARM, FOREARM, pole);
      segment(upper[k], sh, elbow, 0.2);
      elbowPads[k].position.copy(elbow); elbowPads[k].scale.setScalar(0.19);
      const wrist = elbow.clone().lerp(hand, 0.78);
      segment(fore[k], elbow, wrist, 0.18);
      sleeveBands[k].forEach((b, j) => segment(b, elbow.clone().lerp(hand, 0.22 + 0.1 * j), elbow.clone().lerp(hand, 0.3 + 0.1 * j), 0.182 + 0.004 * j));
      // glove closed round the shaft, fingers wrapping over it, cuff toward the elbow
      const foreDir = new THREE.Vector3().subVectors(hand, elbow).normalize();
      orient(gloves[k], hand.clone().addScaledVector(foreDir, -0.12), foreDir, facing);
    });

    // head up, eyes on the net while he shoots
    const look = facing.clone().lerp(v3(89 - (o[0]), -o[1], 0).setY(0).normalize(), 0.75 * m.w).normalize();
    const headPos = neckBase.clone().addScaledVector(spineUp, 0.3).addScaledVector(facing, 0.12).add(new THREE.Vector3(0, 0.38, 0));
    segment(neck, neckBase, headPos, 0.14);
    orient(head, headPos, UP.clone().lerp(spineUp, 0.25), look);
    head.scale.setScalar(1.0);

    const feetMid = ankR.clone().lerp(ankL, 0.5).setY(0.015);
    shadow.position.copy(feetMid);
    shadow.scale.set(Math.max(ankR.distanceTo(ankL), 1) + 1.8, 2.6, 1);
    shadow.rotation.z = Math.atan2(f.y, f.x);
    return contact;
  }

  return { group, load, update, carries: () => carries, kind: () => kind };
}
