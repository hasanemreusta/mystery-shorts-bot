// Index cards dropped on the desk one by one: suspects, theories, people who
// tried and failed. Each can be struck through or circled in red on its cue.
import * as THREE from 'three';
import { PALETTE, FONTS, canvas, tex, paperCanvas, darkSurface, keyLight, dust, makeCamera, handheld,
  range, easeInOut, expoOut, smooth, lerp, hashStr, rng, wrap } from '../lib.js';
import { stage, circleTexture } from './common.js';

const CW = 1100, CH = 640;
const WW = 2.6, WH = WW * CH / CW;

function cardCanvas(item, seed) {
  const c = paperCanvas(CW, CH, seed, { tone: '#ece6d6', stains: false });
  const ctx = c.getContext('2d');
  // the ruling a real index card has
  ctx.fillStyle = 'rgba(200,40,50,0.55)'; ctx.fillRect(0, 128, CW, 3);
  ctx.fillStyle = 'rgba(70,110,170,0.35)';
  for (let y = 200; y < CH; y += 66) ctx.fillRect(0, y, CW, 2);
  ctx.fillStyle = PALETTE.inkText; ctx.textBaseline = 'alphabetic';
  ctx.font = `700 70px ${FONTS.mono}`;
  ctx.fillText(item.name.toUpperCase().slice(0, 24), 56, 104);
  const nameW = Math.min(CW - 112, ctx.measureText(item.name.toUpperCase().slice(0, 24)).width);
  if (item.note) {
    ctx.font = `italic 400 52px ${FONTS.serif}`;
    wrap(ctx, item.note, CW - 112).slice(0, 5).forEach((l, i) => ctx.fillText(l, 60, 186 + i * 66));
  }
  return { c, nameW };
}

export default async function listShot(v, { info, scene: sc }) {
  const seed = hashStr('list' + sc.scene_id);
  const r = rng(seed);
  const items = (v.items || []).slice(0, 5);
  const scene = stage({ fogNear: 6, fogFar: 22 });
  const table = darkSurface(30, 30, seed);
  table.rotation.x = -Math.PI / 2; table.position.y = -0.02; scene.add(table);
  const circ = circleTexture(seed);

  const cards = items.map((item, i) => {
    const { c, nameW } = cardCanvas(item, seed + i);
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(WW, WH), new THREE.MeshStandardMaterial({ map: tex(c), roughness: 0.9 }));
    mesh.rotation.x = -Math.PI / 2;
    const g = new THREE.Group(); g.add(mesh);
    const z = (i - (items.length - 1) / 2) * WH * 0.82;
    g.position.set((r() - 0.5) * 0.35, 0.004 * i, z);
    g.rotation.y = (r() - 0.5) * 0.14;
    mesh.castShadow = mesh.receiveShadow = true;
    scene.add(g);

    let mark = null;
    const nameX0 = -WW / 2 + 56 / CW * WW, nameZ = -WH / 2 + 82 / CH * WH;
    if (item.mark === 'strike') {
      const w = nameW / CW * WW + 0.08;
      const geo = new THREE.PlaneGeometry(w, 0.045); geo.translate(w / 2, 0, 0);
      mark = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: PALETTE.redHex, toneMapped: false }));
      mark.rotation.x = -Math.PI / 2; mark.rotation.z = 0.03;
      mark.position.set(nameX0 - 0.04, 0.006, nameZ);
      mark.scale.x = 0.0001;
      g.add(mark);
    } else if (item.mark === 'circle') {
      mark = new THREE.Mesh(new THREE.PlaneGeometry(nameW / CW * WW + 0.5, 0.42),
        new THREE.MeshBasicMaterial({ map: circ, transparent: true, opacity: 0, toneMapped: false, depthWrite: false }));
      mark.rotation.x = -Math.PI / 2;
      mark.position.set(nameX0 + nameW / CW * WW / 2, 0.006, nameZ);
      g.add(mark);
    }
    const fallback = 0.08 + 0.8 * (i / Math.max(1, items.length));
    const appear = i === 0 ? 0 : Math.max(0, info.cue(item.cue, fallback) - 0.35);
    const markT = info.cue(item.mark_cue || item.cue, fallback + 0.12) + (item.mark_cue ? 0 : 0.5);
    return { g, mark, kind: item.mark, appear, markT, z, baseRot: g.rotation.y };
  });

  keyLight(scene, { pos: [-2.2, 6.5, 0.5], target: [0, 0, 0], intensity: 52, angle: 0.62 });
  const motes = dust(380, [6, 4, 8], seed); motes.position.y = 1.6; scene.add(motes);

  const camera = makeCamera(30);
  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      let focusZ = cards.length ? cards[0].z : 0;
      cards.forEach((c, i) => {
        const k = range(t, c.appear, c.appear + 0.3);
        c.g.visible = i === 0 || k > 0;
        c.g.position.y = 0.004 * i + (1 - expoOut(k)) * 0.8 * (i === 0 ? 0 : 1);
        c.g.rotation.y = c.baseRot + (1 - expoOut(k)) * 0.25;
        if (k > 0) focusZ = lerp(focusZ, c.z, easeInOut(k));
        if (c.mark) {
          const m = range(t, c.markT, c.markT + 0.4);
          if (c.kind === 'strike') c.mark.scale.x = Math.max(0.0001, expoOut(m));
          else c.mark.material.opacity = smooth(m);
        }
      });
      const p = range(t, 0, info.dur);
      const h = lerp(8.4, 7.4, easeInOut(p));
      const look = new THREE.Vector3(0, 0, focusZ * 0.7);
      camera.position.set(0.25, h, look.z + h * 0.4);
      camera.lookAt(look);
      handheld(camera, t, 1, seed % 31);
    },
  };
}
