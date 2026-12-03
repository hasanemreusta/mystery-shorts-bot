// Dated events standing along a line on the floor; the camera travels down
// it and arrives at each marker as the narrator reaches it.
import * as THREE from 'three';
import { PALETTE, FONTS, canvas, tex, darkSurface, dust, makeCamera, handheld, range, easeInOut, smooth, lerp, hashStr, wrap } from '../lib.js';
import { stage, basicPlane } from './common.js';

const SPACING = 4.2;

function marker(ev) {
  const c = canvas(1000, 520), ctx = c.getContext('2d');
  ctx.font = `700 92px ${FONTS.mono}`; ctx.fillStyle = PALETTE.red; ctx.textBaseline = 'top';
  ctx.fillText(String(ev.date || ''), 20, 20);
  ctx.font = `400 74px ${FONTS.serif}`; ctx.fillStyle = PALETTE.bone;
  wrap(ctx, ev.label || '', 960).slice(0, 4).forEach((l, i) => ctx.fillText(l, 20, 150 + i * 84));
  return tex(c);
}

export default async function timelineShot(v, { info, scene: sc }) {
  const seed = hashStr('tl' + sc.scene_id);
  const events = (v.events || []).slice(0, 5);
  const scene = stage({ fogNear: 4, fogFar: 16, ambient: 0.12 });
  const floor = darkSurface(16, 60, seed); floor.rotation.x = -Math.PI / 2; floor.position.z = -20; scene.add(floor);

  const lineLen = SPACING * (events.length + 1);
  const line = new THREE.Mesh(new THREE.PlaneGeometry(0.03, lineLen), new THREE.MeshBasicMaterial({ color: PALETTE.redHex, toneMapped: false }));
  line.rotation.x = -Math.PI / 2; line.position.set(-0.55, 0.005, -lineLen / 2 + 2); scene.add(line);

  const items = events.map((ev, i) => {
    const z = -i * SPACING;
    const tick = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.02, 24), new THREE.MeshBasicMaterial({ color: PALETTE.redHex, toneMapped: false }));
    tick.position.set(-0.55, 0.01, z); scene.add(tick);
    const card = basicPlane(marker(ev), 1.7, 1000 / 520, { opacity: 0 });
    card.position.set(0.4, 0.75, z); scene.add(card);
    const t = info.cue(ev.cue, 0.1 + 0.8 * (i / Math.max(1, events.length)));
    return { card, z, t };
  });

  const lamp = new THREE.PointLight(PALETTE.warm, 6, 10, 1.6); scene.add(lamp);
  const motes = dust(500, [6, 5, 30], seed); motes.position.z = -10; scene.add(motes);
  const camera = makeCamera(34);
  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      let z = items.length ? items[0].z + 6 : 6;
      items.forEach((it, i) => {
        const k = easeInOut(range(t, it.t - 0.6, it.t + 0.2));
        if (i > 0) z = lerp(z, it.z + 6, k);
        it.card.material.opacity = smooth(range(t, it.t - 0.3, it.t + 0.1)) * (1 - smooth(range(t, (items[i + 1]?.t ?? 1e9) - 0.2, (items[i + 1]?.t ?? 1e9) + 0.3)));
      });
      camera.position.set(-0.2, 1.5, z - 0.15 * t);
      camera.lookAt(0.1, 0.6, z - 6 - 0.15 * t);
      lamp.position.set(0.5, 2.2, z - 3);
      handheld(camera, t, 1, seed % 37);
    },
  };
}
