// The goalie, drawn in full gear over the tracked skeleton: mask and cage,
// jersey with shoulder caps, pants, leg pads, skates, blocker, catching glove
// and stick. Every piece hangs off the tracked joints, so the gear moves with
// him and sits where the tracking says he is.
//
// Sizes follow regulation goalie equipment and the net-open analysis
// (src/creasegis/viewshed.py): pads 11 in wide, blocker 8 x 15 in, a catching
// glove about 14 in across, chest protector about 1.5 ft wide. He catches with
// his left hand (see data/derived/shot_report_columns.md).
//
// Units are feet. Rink (x, y, z) maps to three.js (x, z, -y), so y is up here.

import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

// joint indices in the tracked skeleton
const NOSE = 0; const L_EAR = 3; const R_EAR = 4; const NECK = 5;
const L_SH = 6; const R_SH = 7; const L_EL = 8; const R_EL = 9; const L_WR = 10; const R_WR = 11;
const MID_HIP = 12; const L_HIP = 13; const R_HIP = 14; const L_KNEE = 15; const R_KNEE = 16; const L_ANK = 17; const R_ANK = 18;

const UP = new THREE.Vector3(0, 1, 0);
const basis = new THREE.Matrix4();
const tmp = new THREE.Vector3();

const PAD_W = 11 / 12;        // regulation pad width
const PAD_RISE = 0.5;         // thigh rise above the knee
const PAD_BELOW_ANKLE = 0.45; // pad runs past the ankle to cover the skate toe

// The tracked ankles and knees often sit at or under the ice (ankles have a
// median height of 2.4 in over the practice, and a fifth of frames are below
// zero), but in skates the ankle joint is about 5 in off the ice and a knee
// down in the butterfly still has the knee stack under it. The gear is hung
// from joints held at these heights, then each pad and skate is lifted if any
// of it would still go through the ice.
const ANKLE_H = 0.42;         // blade bottom to ankle joint
const KNEE_MIN = 0.3;         // knee joint with the knee stack on the ice
const PLANT = 0.2;            // a skate within this of the ice is standing on it
const box = new THREE.Box3();

function lowestPoint(obj) {
  obj.updateMatrixWorld(true);
  return box.setFromObject(obj).min.y;
}

function smoothstep(a, b, x) {
  const k = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return k * k * (3 - 2 * k);
}

// Turn `obj` so its local y runs along yDir and its local z faces zHint (made
// perpendicular to y). Local x is then y cross z.
function orient(obj, origin, yDir, zHint) {
  const y = tmp.copy(yDir).normalize().clone();
  const z = zHint.clone().addScaledVector(y, -zHint.dot(y));
  if (z.lengthSq() < 1e-6) z.set(1, 0, 0).addScaledVector(y, -y.x);
  z.normalize();
  const x = new THREE.Vector3().crossVectors(y, z);
  basis.makeBasis(x, y, z);
  obj.quaternion.setFromRotationMatrix(basis);
  obj.position.copy(origin);
}

// Unit cylinder stretched between two points.
function between(mesh, a, b, r) {
  const dir = new THREE.Vector3().subVectors(b, a);
  const len = dir.length();
  mesh.position.copy(a).addScaledVector(dir, 0.5);
  mesh.scale.set(r, Math.max(len, 1e-3), r);
  if (len > 1e-6) mesh.quaternion.setFromUnitVectors(UP, dir.divideScalar(len));
}

// Chest protector under the jersey: wide at the shoulders, narrower at the waist.
function torsoGeometry() {
  const prof = [[0, 0], [0.7, 0.0], [0.76, 0.12], [0.74, 0.35], [0.82, 0.62], [0.92, 0.84], [0.86, 0.96], [0.55, 1.03], [0, 1.05]];
  return new THREE.LatheGeometry(prof.map(([r, y]) => new THREE.Vector2(r, y)), 32);
}

// A ring around the torso at height y0..y1 (jersey stripe), a little proud of the surface.
function stripeGeometry(y0, y1, r0, r1) {
  return new THREE.LatheGeometry([new THREE.Vector2(r0 + 0.012, y0), new THREE.Vector2(r1 + 0.012, y1)], 32, 0, Math.PI * 2);
}

export function createGoalie(scene, { ghost = false, color = 0x1f5f9e, opacity = 0.3 } = {}) {
  // The ghost is drawn in two passes so only its outer surface shows: a
  // depth-only pass, then one see-through colour pass on top of it.
  const ghostMat = new THREE.MeshStandardMaterial({ color, transparent: true, opacity, depthWrite: false });
  const ghostDepth = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, colorWrite: false });
  const mat = (color, roughness = 0.55, metalness = 0) => (ghost ? ghostMat
    : new THREE.MeshStandardMaterial({ color, roughness, metalness }));
  const C = {
    jersey: mat(0x1f3050, 0.7),
    stripe: mat(0xf3f5f8, 0.6),
    red: mat(0xc8202f, 0.5),
    pad: mat(0xf4f6f9, 0.42),
    padShade: mat(0xdfe4eb, 0.5),
    navy: mat(0x1f3050, 0.5),
    boot: mat(0x16181d, 0.45),
    steel: mat(0xc9d1da, 0.25, 0.8),
    holder: mat(0xe9edf2, 0.4),
    mask: mat(0xf6f7f9, 0.3),
    face: mat(0x20242b, 0.8),
    pocket: mat(0xc7ced8, 0.7),
    stick: mat(0x2a2620, 0.55),
    tape: mat(0xf1f1ee, 0.8),
  };
  const group = new THREE.Group();
  const add = (parent, geo, m, x = 0, y = 0, z = 0) => {
    const mesh = new THREE.Mesh(geo, m);
    mesh.position.set(x, y, z);
    parent.add(mesh);
    return mesh;
  };
  const sph = new THREE.SphereGeometry(1, 20, 14);
  const cyl = new THREE.CylinderGeometry(1, 1, 1, 18);

  // ---- body under the gear: thighs (pants), upper arms and forearms (sleeves)
  const limbs = {};
  for (const k of ['lThigh', 'rThigh', 'lUpper', 'rUpper', 'lFore', 'rFore']) {
    limbs[k] = add(group, cyl, k.endsWith('Thigh') ? C.navy : C.jersey);
    limbs[k].name = k;
  }
  const elbows = [add(group, sph, C.jersey), add(group, sph, C.jersey)];
  const knees = [add(group, sph, C.navy), add(group, sph, C.navy)];
  const sleeveStripes = [add(group, cyl, C.stripe), add(group, cyl, C.stripe)];

  // ---- torso: jersey over the chest protector, with a white chest stripe
  const torso = new THREE.Group();
  torso.name = 'torso';
  group.add(torso);
  add(torso, torsoGeometry(), C.jersey);
  add(torso, stripeGeometry(0.46, 0.56, 0.765, 0.8), C.stripe);
  add(torso, stripeGeometry(0.565, 0.6, 0.8, 0.815), C.red);
  const collar = add(torso, new THREE.TorusGeometry(0.32, 0.05, 8, 24), C.stripe, 0, 1.0, 0);
  collar.rotation.x = Math.PI / 2;
  const shoulderCaps = [add(group, sph, C.jersey), add(group, sph, C.jersey)];
  const pants = add(group, sph, C.navy);

  // ---- leg pads, built along +y from the bottom (y = 0) with the face toward +z
  function buildPad(sign) {        // sign: +1 left pad (inside is -x), -1 right pad
    const g = new THREE.Group();
    g.name = sign > 0 ? 'leftPad' : 'rightPad';
    g.userData.len = 0;
    g.userData.build = (len) => {
      g.clear();
      g.userData.len = len;
      const w = PAD_W;
      add(g, new RoundedBoxGeometry(w, len, 0.42, 4, 0.12), C.pad, 0, len / 2, 0);
      // vertical rolls on the face
      for (const x of [-0.29, 0, 0.29]) {
        const roll = add(g, new THREE.CapsuleGeometry(0.075, len - 0.55, 4, 10), x === 0 ? C.padShade : C.pad, x, len / 2 + 0.05, 0.19);
        roll.scale.z = 0.8;
      }
      // knee stack around the knee, navy with a red band
      const kneeY = len - PAD_RISE;
      add(g, new RoundedBoxGeometry(w + 0.04, 0.42, 0.14, 3, 0.05), C.navy, 0, kneeY, 0.2);
      add(g, new RoundedBoxGeometry(w + 0.05, 0.09, 0.16, 2, 0.03), C.red, 0, kneeY + 0.12, 0.2);
      // thigh rise trim and the boot break near the bottom
      add(g, new RoundedBoxGeometry(w * 0.95, 0.1, 0.3, 2, 0.04), C.navy, 0, len - 0.08, 0.08);
      add(g, new RoundedBoxGeometry(w * 0.95, 0.07, 0.44, 2, 0.03), C.padShade, 0, 0.62, 0.02);
      // toe bridge over the skate
      const toe = add(g, new RoundedBoxGeometry(w * 0.86, 0.36, 0.3, 3, 0.1), C.pad, 0, 0.18, 0.14);
      toe.rotation.x = 0.35;
      // knee landing block on the inside, and the calf wing behind
      add(g, new RoundedBoxGeometry(0.3, 0.5, 0.32, 3, 0.1), C.padShade, -sign * 0.33, kneeY - 0.15, -0.27);
      add(g, new RoundedBoxGeometry(0.18, len * 0.45, 0.32, 3, 0.07), C.pad, sign * 0.4, len * 0.4, -0.28);
    };
    group.add(g);
    return g;
  }
  const pads = [buildPad(1), buildPad(-1)];

  // ---- skates: origin at the bottom of the blade, toe toward +z
  function buildSkate() {
    const g = new THREE.Group();
    add(g, new RoundedBoxGeometry(0.34, 0.42, 0.88, 3, 0.11), C.boot, 0, 0.42, 0.02);
    add(g, new RoundedBoxGeometry(0.36, 0.08, 0.3, 2, 0.03), C.boot, 0, 0.66, -0.25);
    add(g, new RoundedBoxGeometry(0.2, 0.17, 0.92, 2, 0.05), C.holder, 0, 0.14, 0.04);
    add(g, new THREE.BoxGeometry(0.03, 0.08, 1.0), C.steel, 0, 0.04, 0.04);
    group.add(g);
    return g;
  }
  const skates = [buildSkate(), buildSkate()];

  // ---- blocker on the right hand: board on the back of the glove, face toward +z
  const blocker = new THREE.Group();
  blocker.name = 'blocker';
  // The wrist keypoint sits inside the glove; the board is strapped over the
  // back of the hand, a couple of inches out in front of it.
  add(blocker, new RoundedBoxGeometry(0.3, 0.42, 0.34, 3, 0.1), C.navy, 0.05, 0.12, 0.0);   // glove
  add(blocker, new RoundedBoxGeometry(8 / 12, 15 / 12, 0.13, 3, 0.05), C.pad, -0.1, 0.38, 0.2); // board
  add(blocker, new RoundedBoxGeometry(8 / 12 + 0.01, 0.12, 0.14, 2, 0.04), C.red, -0.1, 0.84, 0.2);
  add(blocker, new RoundedBoxGeometry(0.5, 0.75, 0.02, 2, 0.01), C.padShade, -0.1, 0.34, 0.27);
  add(blocker, new THREE.CylinderGeometry(0.19, 0.2, 0.3, 16), C.navy, 0.03, -0.12, -0.05);   // cuff
  group.add(blocker);

  // ---- catching glove on the left hand: pocket facing +z, fingers up (+y), thumb toward -x
  const glove = new THREE.Group();
  glove.name = 'glove';
  // the hand sits in the back of the mitt, so the pocket is out in front of the wrist
  const mitt = add(glove, sph, C.pad, 0.05, 0.42, 0.1);
  mitt.scale.set(0.45, 0.55, 0.2);
  const fingers = add(glove, sph, C.pad, 0.12, 0.8, 0.08);
  fingers.scale.set(0.36, 0.25, 0.18);
  const thumb = add(glove, sph, C.pad, -0.32, 0.6, 0.1);
  thumb.scale.set(0.16, 0.33, 0.16);
  thumb.rotation.z = 0.5;
  const pocket = add(glove, sph, C.pocket, -0.03, 0.55, 0.26);
  pocket.scale.set(0.27, 0.31, 0.06);
  const web = add(glove, new RoundedBoxGeometry(0.14, 0.34, 0.05, 2, 0.02), C.navy, -0.16, 0.78, 0.23);
  web.rotation.z = 0.35;
  add(glove, new RoundedBoxGeometry(0.2, 0.62, 0.16, 3, 0.06), C.pad, 0.38, 0.12, -0.02);    // cheater along the cuff
  add(glove, new THREE.CylinderGeometry(0.2, 0.21, 0.36, 16), C.red, 0.03, -0.05, -0.04);    // cuff
  group.add(glove);

  // ---- mask: shell, chin, cage over a dark face opening
  const head = new THREE.Group();
  head.name = 'mask';
  const shell = add(head, sph, C.mask, 0, 0.03, -0.03);
  shell.scale.set(0.38, 0.42, 0.42);
  const chin = add(head, sph, C.mask, 0, -0.2, 0.12);
  chin.scale.set(0.27, 0.22, 0.28);
  const crest = add(head, sph, C.navy, 0, 0.09, -0.04);
  crest.scale.set(0.12, 0.38, 0.4);
  const backplate = add(head, new RoundedBoxGeometry(0.42, 0.34, 0.08, 2, 0.04), C.navy, 0, -0.04, -0.38);
  backplate.rotation.x = 0.15;
  const opening = add(head, new THREE.SphereGeometry(0.385, 18, 10, Math.PI * 0.27, Math.PI * 0.46, Math.PI * 0.36, Math.PI * 0.27), C.face);
  opening.rotation.y = 0;
  if (!ghost) {
    const cageGeo = new THREE.SphereGeometry(0.4, 9, 7, Math.PI * 0.27, Math.PI * 0.46, Math.PI * 0.36, Math.PI * 0.27);
    const cage = new THREE.LineSegments(new THREE.WireframeGeometry(cageGeo), new THREE.LineBasicMaterial({ color: 0x9aa3ae }));
    head.add(cage);
  }
  group.add(head);

  // ---- stick: shaft, paddle and blade (unit pieces placed every frame)
  const stick = [];
  const shaft = add(group, new THREE.BoxGeometry(1, 1, 1), C.stick);
  const paddle = add(group, new THREE.BoxGeometry(1, 1, 1), C.stick);
  const blade = add(group, new THREE.BoxGeometry(1, 1, 1), C.stick);
  const bladeTape = add(group, new THREE.BoxGeometry(1, 1, 1), C.tape);
  const knob = add(group, new THREE.BoxGeometry(1, 1, 1), C.tape);
  stick.push(shaft, paddle, blade, bladeTape, knob);
  stick.forEach((m) => { m.name = 'stick'; });
  skates.forEach((m) => { m.name = 'skate'; });
  shoulderCaps.forEach((m) => { m.name = 'shoulder'; });
  pants.name = 'pants';

  // ---- soft contact shadow on the ice
  let shadow = null;
  if (!ghost) {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const x = c.getContext('2d');
    const grad = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, 'rgba(20,30,50,0.32)');
    grad.addColorStop(1, 'rgba(20,30,50,0)');
    x.fillStyle = grad;
    x.fillRect(0, 0, 64, 64);
    shadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({
      map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false,
    }));
    shadow.rotation.x = -Math.PI / 2;
    shadow.renderOrder = 1;
    scene.add(shadow);
  }

  function finish() {
    group.traverse((o) => { if (o.isMesh) o.frustumCulled = false; });
    if (!ghost) return;
    const meshes = [];
    group.traverse((o) => { if (o.isMesh && !o.userData.skin) meshes.push(o); });
    for (const m of meshes) {
      if (m.children.some((c) => c.userData.skin)) continue;
      m.material = ghostDepth;
      m.renderOrder = 4;
      const skin = new THREE.Mesh(m.geometry, ghostMat);
      skin.userData.skin = true;
      skin.renderOrder = 5;
      skin.frustumCulled = false;
      m.add(skin);
    }
  }
  scene.add(group);

  // Fix the pad length to his own leg: thigh rise + median knee-to-ankle + toe.
  function fit(shinLength) {
    const len = PAD_RISE + shinLength + PAD_BELOW_ANKLE;
    for (const p of pads) if (Math.abs(p.userData.len - len) > 0.01) p.userData.build(len);
    finish();
  }
  fit(1.4);

  // stickAim: optional { at, weight }. The stick is not tracked, so on a low shot
  // that the tracking shows him stopping near the ice, the blade is drawn
  // through the point where the puck turned.
  function update(tracked, forward, stickAim = null) {
    const V = tracked.slice();
    for (const k of [L_KNEE, R_KNEE]) if (V[k].y < KNEE_MIN) V[k] = V[k].clone().setY(KNEE_MIN);
    for (const a of [L_ANK, R_ANK]) if (V[a].y < ANKLE_H) V[a] = V[a].clone().setY(ANKLE_H);
    const side = new THREE.Vector3().crossVectors(UP, forward).normalize();   // toward his left
    const torsoDir = new THREE.Vector3().subVectors(V[NECK], V[MID_HIP]);
    const torsoLen = torsoDir.length();
    const torsoUp = torsoDir.clone().normalize();

    // torso: hips to neck, as wide as his shoulders plus padding
    const shoulderW = V[L_SH].distanceTo(V[R_SH]);
    orient(torso, V[MID_HIP].clone().addScaledVector(torsoUp, -0.1), torsoDir, forward);
    torso.scale.set((shoulderW / 2 + 0.2) / 0.92, torsoLen + 0.1, 0.55 / 0.92);
    [L_SH, R_SH].forEach((j, i) => {
      const out = new THREE.Vector3().subVectors(V[j], V[NECK]).normalize();
      shoulderCaps[i].position.copy(V[j]).addScaledVector(out, 0.05).addScaledVector(torsoUp, 0.06);
      shoulderCaps[i].scale.set(0.33, 0.27, 0.33);
    });
    const hipW = V[L_HIP].distanceTo(V[R_HIP]);
    orient(pants, V[MID_HIP].clone().addScaledVector(torsoUp, -0.05), torsoDir, forward);
    pants.scale.set(hipW / 2 + 0.38, 0.52, 0.5);

    // limbs
    // padded arms and thighs, same thickness as the net-open analysis uses
    between(limbs.lThigh, V[L_HIP], V[L_KNEE], 0.36);
    between(limbs.rThigh, V[R_HIP], V[R_KNEE], 0.36);
    between(limbs.lUpper, V[L_SH], V[L_EL], 0.27);
    between(limbs.rUpper, V[R_SH], V[R_EL], 0.27);
    between(limbs.lFore, V[L_EL], V[L_WR], 0.25);
    between(limbs.rFore, V[R_EL], V[R_WR], 0.25);
    elbows[0].position.copy(V[L_EL]); elbows[0].scale.setScalar(0.27);
    elbows[1].position.copy(V[R_EL]); elbows[1].scale.setScalar(0.27);
    knees[0].position.copy(V[L_KNEE]); knees[0].scale.setScalar(0.36);
    knees[1].position.copy(V[R_KNEE]); knees[1].scale.setScalar(0.36);
    [[L_EL, L_WR], [R_EL, R_WR]].forEach(([e, w], i) => {
      const a = V[e].clone().lerp(V[w], 0.12);
      const b = V[e].clone().lerp(V[w], 0.3);
      between(sleeveStripes[i], a, b, 0.255);
    });

    // pads and skates. Each pad hangs from just above the knee along the shin,
    // its face turned toward where he is facing.
    [[L_KNEE, L_ANK], [R_KNEE, R_ANK]].forEach(([k, a], i) => {
      const shin = new THREE.Vector3().subVectors(V[a], V[k]).normalize();   // knee -> ankle
      const shinUp = shin.clone().negate();
      const face = forward.clone().addScaledVector(shin, -forward.dot(shin));
      if (face.lengthSq() < 1e-4) face.copy(forward);
      face.normalize();
      const len = pads[i].userData.len;
      const bottom = V[k].clone().addScaledVector(shin, len - PAD_RISE).addScaledVector(face, 0.16);
      orient(pads[i], bottom, shinUp, face);
      const padLow = lowestPoint(pads[i]);
      if (padLow < 0.01) pads[i].position.y += 0.01 - padLow;

      // Skate under the ankle, toe forward and turned out a little. Standing,
      // the blade stays flat on the ice however far his shin leans; as the
      // knee drops toward the butterfly the boot rolls over with the leg.
      const tilt = shinUp.angleTo(UP);
      const roll = smoothstep(0.6, 1.25, tilt);
      const skateUp = UP.clone().lerp(shinUp, roll).normalize();
      const toe = face.clone().applyAxisAngle(skateUp, i === 0 ? 0.25 : -0.25);
      toe.y *= 1 - roll;
      const base = V[a].clone().addScaledVector(skateUp, -ANKLE_H).addScaledVector(face, -0.12);
      orient(skates[i], base, skateUp, toe);
      const skateLow = lowestPoint(skates[i]);
      if (skateLow < 0 || (roll < 0.5 && skateLow < PLANT)) skates[i].position.y -= skateLow;
    });

    // Blocker on the right hand, glove on the left. Both face the shooter; their
    // long axis follows the forearm as seen from the front, tipped up the way a
    // goalie's wrist turns the gear upright.
    const rFore = new THREE.Vector3().subVectors(V[R_WR], V[R_EL]);
    const lFore = new THREE.Vector3().subVectors(V[L_WR], V[L_EL]);
    const handUp = (fore) => {
      const d = fore.clone().normalize();
      d.addScaledVector(forward, -d.dot(forward));
      return d.addScaledVector(UP, 0.8).normalize();
    };
    orient(blocker, V[R_WR], handUp(rFore), forward);
    orient(glove, V[L_WR], handUp(lFore), forward);

    // mask: centre of the nose and ears, upright along his torso
    const hc = [NOSE, L_EAR, R_EAR].reduce((acc, j) => acc.add(V[j]), new THREE.Vector3()).divideScalar(3);
    const headUp = torsoUp.clone().lerp(UP, 0.5);
    orient(head, hc, headUp, forward);

    // stick: blocker hand to a blade on the ice in front of his feet
    const grip = V[R_WR].clone().addScaledVector(rFore.clone().normalize(), 0.12);
    const feet = V[L_ANK].clone().add(V[R_ANK]).multiplyScalar(0.5).setY(0);
    const bladeDir = side.clone().addScaledVector(forward, 0.1).normalize();
    const want = feet.addScaledVector(forward, 1.0).addScaledVector(side, -0.45);
    if (stickAim && stickAim.weight > 0) {
      const aimHeel = stickAim.at.clone().setY(0).addScaledVector(bladeDir, -0.6);
      want.lerp(aimHeel, stickAim.weight);
    }
    const down = new THREE.Vector3().subVectors(want, grip);
    const reach = Math.min(down.length(), 3.3);
    down.normalize();
    const heel = grip.clone().addScaledVector(down, reach);
    const paddleLen = Math.min(2.15, reach - 0.25);
    const paddleTop = heel.clone().addScaledVector(down, -paddleLen);
    orient(paddle, heel.clone().lerp(paddleTop, 0.5), down, forward);
    paddle.scale.set(0.29, paddleLen, 0.07);
    const knobEnd = grip.clone().addScaledVector(down, -0.6);
    orient(shaft, paddleTop.clone().lerp(knobEnd, 0.5), down, forward);
    shaft.scale.set(0.1, paddleTop.distanceTo(knobEnd), 0.08);
    orient(knob, knobEnd, down, forward);
    knob.scale.set(0.11, 0.12, 0.09);
    const bladeMid = heel.clone().addScaledVector(bladeDir, 0.6);
    bladeMid.y = Math.max(heel.y, 0) + 0.15;
    orient(blade, bladeMid, UP, new THREE.Vector3().crossVectors(bladeDir, UP));   // local x along the blade
    blade.scale.set(1.3, 0.3, 0.07);
    bladeTape.position.copy(blade.position);
    bladeTape.quaternion.copy(blade.quaternion);
    bladeTape.scale.set(1.0, 0.31, 0.075);

    if (shadow) {
      const c = V[MID_HIP].clone().setY(0.02);
      shadow.position.copy(c);
      const spread = Math.max(V[L_ANK].distanceTo(V[R_ANK]), 1.2);
      shadow.scale.set(spread + 1.6, 2.6, 1);
      shadow.rotation.z = Math.atan2(-side.z, side.x);
    }
  }

  return {
    group,
    update,
    fit,
    set visible(v) { group.visible = v; if (shadow) shadow.visible = v; },
    get visible() { return group.visible; },
  };
}
