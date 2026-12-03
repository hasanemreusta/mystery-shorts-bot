// A number made physical: N small figures standing under one light. On the
// cue they go out one at a time, leaving a red ring where each one stood,
// while the counter above ticks down. "Ten people aboard. None found."
import * as THREE from 'three';
import { PALETTE, FONTS, darkSurface, keyLight, dust, makeCamera, handheld, range, easeInOut, smooth, lerp, hashStr, rng } from '../lib.js';
import { stage, basicPlane, LiveText } from './common.js';

export default async function countShot(v, { info, scene: sc }) {
  const seed = hashStr('count' + sc.scene_id);
  const r = rng(seed);
  const n = Math.max(1, Math.min(60, Number(v.n) || 10));
  const to = Math.max(0, Math.min(n, Number(v.to ?? 0)));
  const scene = stage({ fogNear: 8, fogFar: 24, ambient: 0.08 });

  const floor = darkSurface(40, 40, seed, '#121110');
  floor.rotation.x = -Math.PI / 2; scene.add(floor);

  const cols = Math.ceil(Math.sqrt(n * 0.7));
  const rows = Math.ceil(n / cols);
  const gap = 0.62;
  const bodyGeo = new THREE.CapsuleGeometry(0.13, 0.42, 6, 16);
  const headGeo = new THREE.SphereGeometry(0.105, 24, 16);
  const ringGeo = new THREE.RingGeometry(0.15, 0.175, 48);
  const figures = [];
  for (let i = 0; i < n; i++) {
    const cx = i % cols, cz = Math.floor(i / cols);
    const rowCount = cz === rows - 1 ? n - cz * cols : cols;
    const x = (cx - (rowCount - 1) / 2) * gap + (r() - 0.5) * 0.08;
    const z = (cz - (rows - 1) / 2) * gap * 1.1 + (r() - 0.5) * 0.08;
    const mat = new THREE.MeshStandardMaterial({ color: 0xd9d1bf, roughness: 0.75, transparent: true });
    const g = new THREE.Group();
    const body = new THREE.Mesh(bodyGeo, mat); body.position.y = 0.34; body.castShadow = true;
    const head = new THREE.Mesh(headGeo, mat); head.position.y = 0.72; head.castShadow = true;
    g.add(body, head);
    g.position.set(x, 0, z);
    g.rotation.y = (r() - 0.5) * 0.5;
    const s = 0.92 + r() * 0.16; g.scale.setScalar(s);
    scene.add(g);
    const ring = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({ color: PALETTE.redHex, transparent: true, opacity: 0, toneMapped: false, depthWrite: false }));
    ring.rotation.x = -Math.PI / 2; ring.position.set(x, 0.005, z);
    scene.add(ring);
    figures.push({ g, mat, ring, order: r() });
  }
  // vanish in a shuffled order
  const leaving = [...figures].sort((a, b) => a.order - b.order).slice(0, n - to);

  keyLight(scene, { pos: [0.6, 7, 1.2], target: [0, 0, 0], intensity: 75, angle: 0.42 });
  const motes = dust(380, [6, 6, 6], seed); motes.position.y = 2; scene.add(motes);

  const counter = new LiveText(1200, 520, (ctx, num) => {
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.font = `400 300px ${FONTS.serif}`; ctx.fillStyle = num === to && to !== n ? PALETTE.red : PALETTE.bone;
    ctx.fillText(String(num), 600, 200);
    ctx.font = `700 54px ${FONTS.mono}`; ctx.fillStyle = PALETTE.bone; ctx.globalAlpha = 0.85; ctx.letterSpacing = '6px';
    ctx.fillText((v.label || '').toUpperCase(), 600, 440);
  });
  const camera = makeCamera(32);
  scene.add(camera);
  const cm = basicPlane(counter.texture, 1.8, 1200 / 520, { depthTest: false });
  cm.renderOrder = 10;
  cm.position.set(0, 1.05, -6.5);
  camera.add(cm);

  const goT = info.cue(v.cue, 0.4);
  // the last one must be gone before the cut, not on it
  const goEnd = Math.max(goT + 0.6, Math.min(info.voiceEnd - 0.5, goT + 0.28 * leaving.length + 0.6));
  const span = Math.max(3, cols * gap);
  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      let gone = 0;
      leaving.forEach((f, i) => {
        const t0 = lerp(goT, goEnd, leaving.length > 1 ? i / (leaving.length - 1) : 0);
        const k = smooth(range(t, t0, t0 + 0.4));
        if (k >= 0.5) gone++;
        f.mat.opacity = 1 - k;
        f.g.position.y = -0.25 * k;
        f.g.visible = k < 0.999;
        f.ring.material.opacity = 0.85 * smooth(range(t, t0 + 0.15, t0 + 0.5));
      });
      counter.set(n - gone);

      const p = easeInOut(range(t, 0, info.dur));
      const h = span * lerp(2.1, 1.65, p);
      camera.position.set(lerp(-0.5, 0.4, p), h, h * 0.78);
      camera.lookAt(0, 0, -0.35);
      handheld(camera, t, 0.9, seed % 29);
    },
  };
}
