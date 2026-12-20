// Goalie equipment drawn over the tracked skeleton: leg pads, chest protector,
// blocker, catching glove, mask and stick. Sizes follow the equipment used by
// the net-open analysis (src/creasegis/viewshed.py: 11 in pads, a chest
// protector about 1.5 ft wide), so what you see matches what was measured.
// He catches with his left hand (see data/derived/shot_report_columns.md).

import * as THREE from 'three';

// joint indices in the tracked skeleton
const NECK = 5; const L_SH = 6; const R_SH = 7; const L_EL = 8; const R_EL = 9; const L_WR = 10; const R_WR = 11;
const MID_HIP = 12; const L_HIP = 13; const R_HIP = 14; const L_KNEE = 15; const R_KNEE = 16; const L_ANK = 17; const R_ANK = 18;

const UP = new THREE.Vector3(0, 1, 0);
const basis = new THREE.Matrix4();

// Place a unit box so its y axis runs along yDir and its z axis faces zHint.
function orient(mesh, center, yDir, zHint, sx, sy, sz) {
  const y = yDir.clone().normalize();
  let z = zHint.clone().addScaledVector(y, -zHint.dot(y));
  if (z.lengthSq() < 1e-6) z = new THREE.Vector3(1, 0, 0).addScaledVector(y, -y.x);
  z.normalize();
  const x = new THREE.Vector3().crossVectors(y, z);
  basis.makeBasis(x, y, z);
  mesh.quaternion.setFromRotationMatrix(basis);
  mesh.position.copy(center);
  mesh.scale.set(sx, sy, sz);
}

export function createGoalieGear(scene) {
  const mat = (color, roughness = 0.55) => new THREE.MeshStandardMaterial({ color, roughness });
  const white = mat(0xf3f5f8, 0.45);
  const navy = mat(0x1f3050);
  const red = mat(0xc8202f);
  const cage = mat(0x7c838e, 0.3);
  const stickMat = mat(0x3a3328, 0.6);
  const box = new THREE.BoxGeometry(1, 1, 1);
  const rounded = new THREE.CylinderGeometry(1, 1, 1, 24);
  const group = new THREE.Group();
  const part = (geo, m) => { const x = new THREE.Mesh(geo, m); group.add(x); return x; };

  const pads = [part(box, white), part(box, white)];
  const padStripes = [part(box, navy), part(box, navy)];
  const kneeRolls = [part(box, red), part(box, red)];
  const chest = part(new THREE.SphereGeometry(1, 24, 16), navy);
  const chestStripe = part(box, white);
  const blocker = part(box, white);
  const blockerTrim = part(box, red);
  const glove = part(rounded, white);
  const pocket = part(rounded, mat(0xd5dbe3, 0.6));
  const cuff = part(rounded, white);
  const mask = part(new THREE.SphereGeometry(1, 20, 14), white);
  const grill = part(new THREE.SphereGeometry(1, 16, 10, Math.PI * 0.2, Math.PI * 0.6, Math.PI * 0.4, Math.PI * 0.3), cage);
  const shaft = part(box, stickMat);
  const paddle = part(box, stickMat);
  const stickBlade = part(box, stickMat);
  scene.add(group);

  function update(V, forward) {
    const side = new THREE.Vector3().crossVectors(UP, forward).normalize();   // toward his left

    // leg pads: from just above the knee to the ice under the ankle
    [[L_HIP, L_KNEE, L_ANK], [R_HIP, R_KNEE, R_ANK]].forEach(([h, k, a], i) => {
      const thighDir = new THREE.Vector3().subVectors(V[h], V[k]).normalize();
      const top = V[k].clone().addScaledVector(thighDir, 0.5);
      const bottom = V[a].clone().setY(0);
      const len = top.distanceTo(bottom);
      const dir = new THREE.Vector3().subVectors(top, bottom);
      const mid = top.clone().add(bottom).multiplyScalar(0.5).addScaledVector(forward, 0.12);
      orient(pads[i], mid, dir, forward, 0.92, len, 0.55);
      const stripeAt = top.clone().lerp(bottom, 0.42).addScaledVector(forward, 0.4);
      orient(padStripes[i], stripeAt, dir, forward, 0.93, 0.16, 0.05);
      orient(kneeRolls[i], top.clone().lerp(bottom, 0.06).addScaledVector(forward, 0.2), dir, forward, 0.95, 0.22, 0.6);
    });

    // chest protector: mid-hip to neck, as wide as his shoulders plus padding
    const torsoDir = new THREE.Vector3().subVectors(V[NECK], V[MID_HIP]);
    const width = V[L_SH].distanceTo(V[R_SH]) + 0.45;
    const torsoMid = V[MID_HIP].clone().lerp(V[NECK], 0.55).addScaledVector(forward, 0.1);
    orient(chest, torsoMid, torsoDir, forward, width / 2, torsoDir.length() * 0.62, 0.5);
    orient(chestStripe, V[MID_HIP].clone().lerp(V[NECK], 0.4).addScaledVector(forward, 0.55), torsoDir, forward, width * 0.8, 0.16, 0.05);

    // blocker on the right hand: a board along the outside of the forearm
    const rFore = new THREE.Vector3().subVectors(V[R_WR], V[R_EL]).normalize();
    const bMid = V[R_WR].clone().addScaledVector(rFore, 0.15).addScaledVector(side, -0.22);
    orient(blocker, bMid, rFore, forward, 0.7, 1.25, 0.16);
    orient(blockerTrim, bMid.clone().addScaledVector(forward, 0.09), rFore, forward, 0.72, 0.12, 0.02);

    // catching glove on the left hand: a round trapper facing the shooter
    const lFore = new THREE.Vector3().subVectors(V[L_WR], V[L_EL]).normalize();
    const gMid = V[L_WR].clone().addScaledVector(lFore, 0.3).addScaledVector(side, 0.1);
    glove.position.copy(gMid);
    glove.scale.set(0.48, 0.24, 0.52);
    glove.quaternion.setFromUnitVectors(UP, forward);
    pocket.position.copy(gMid).addScaledVector(forward, 0.15);
    pocket.scale.set(0.3, 0.02, 0.33);
    pocket.quaternion.copy(glove.quaternion);
    cuff.position.copy(V[L_WR]).addScaledVector(lFore, -0.1);
    cuff.scale.set(0.26, 0.4, 0.26);
    cuff.quaternion.setFromUnitVectors(UP, lFore);

    // mask with a cage on the front
    const head = [0, 3, 4].reduce((acc, k) => acc.add(V[k]), new THREE.Vector3()).divideScalar(3);
    mask.position.copy(head);
    mask.scale.set(0.42, 0.48, 0.44);
    grill.position.copy(head);
    grill.scale.set(0.45, 0.5, 0.47);
    grill.lookAt(head.clone().add(forward));

    // stick: held in the blocker hand, paddle down, blade flat on the ice in front of the pads
    const feet = V[L_ANK].clone().add(V[R_ANK]).multiplyScalar(0.5).setY(0).addScaledVector(forward, 1.0);
    const heel = feet.clone().addScaledVector(side, -0.35);
    const paddleTop = heel.clone().add(new THREE.Vector3(0, 1.6, 0)).addScaledVector(forward, -0.15);
    orient(paddle, heel.clone().lerp(paddleTop, 0.5), new THREE.Vector3().subVectors(paddleTop, heel), forward, 0.29, 1.65, 0.07);
    const grip = V[R_WR].clone();
    orient(shaft, paddleTop.clone().lerp(grip, 0.5), new THREE.Vector3().subVectors(grip, paddleTop), forward, 0.1, paddleTop.distanceTo(grip) + 0.3, 0.08);
    orient(stickBlade, heel.clone().addScaledVector(side, 0.6).setY(0.15), new THREE.Vector3(0, 1, 0), forward, 1.3, 0.3, 0.07);
  }

  return { group, update };
}
