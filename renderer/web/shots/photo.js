// A real archival photograph, as a physical print on the desk: border,
// tape, a typed caption card, a torch sweeping across it. The image itself is
// never generated - it comes from Wikimedia Commons via fetch_real_media.py.
import * as THREE from 'three';
import { PALETTE, FONTS, canvas, tex, paperCanvas, darkSurface, keyLight, dust, makeCamera, handheld,
  range, easeInOut, lerp, hashStr, rng } from '../lib.js';
import { stage } from './common.js';

export default async function photoShot(v, { info, scene: sc, shared }) {
  const img = shared.photos[sc.scene_id];
  if (!img) throw new Error(`scene ${sc.scene_id}: shot "photo" but no assets/photo_${sc.scene_id}.* was fetched`);
  const seed = hashStr('photo' + sc.scene_id);
  const r = rng(seed);

  const maxSide = 1600;
  const k = maxSide / Math.max(img.width, img.height);
  const iw = Math.round(img.width * k), ih = Math.round(img.height * k);
  const border = Math.round(Math.max(iw, ih) * 0.045);
  const c = paperCanvas(iw + border * 2, ih + border * 2.6, seed, { tone: '#e8e2d2', stains: false });
  const ctx = c.getContext('2d');
  ctx.filter = v.color ? 'contrast(1.05) saturate(0.85)' : 'grayscale(0.55) sepia(0.22) contrast(1.08)';
  ctx.drawImage(img, border, border, iw, ih);
  ctx.filter = 'none';
  const g = ctx.createRadialGradient(border + iw / 2, border + ih / 2, Math.min(iw, ih) * 0.3, border + iw / 2, border + ih / 2, Math.max(iw, ih) * 0.7);
  g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, 'rgba(30,20,5,0.28)');
  ctx.fillStyle = g; ctx.fillRect(border, border, iw, ih);

  const aspect = c.width / c.height;
  const PWW = aspect >= 1 ? 3.6 : 2.6, PHH = PWW / aspect;

  const scene = stage({ fogNear: 6, fogFar: 22 });
  const table = darkSurface(30, 30, seed);
  table.rotation.x = -Math.PI / 2; table.position.y = -0.02;
  scene.add(table);

  const print = new THREE.Mesh(new THREE.PlaneGeometry(PWW, PHH),
    new THREE.MeshStandardMaterial({ map: tex(c), roughness: 0.55, metalness: 0.0 }));
  print.rotation.x = -Math.PI / 2; print.rotation.z = (r() - 0.5) * 0.06;
  print.castShadow = print.receiveShadow = true;
  scene.add(print);

  // two strips of tape
  const tapeC = canvas(256, 80), tc = tapeC.getContext('2d');
  tc.fillStyle = 'rgba(225,215,180,0.55)'; tc.fillRect(0, 0, 256, 80);
  for (let i = 0; i < 300; i++) { tc.fillStyle = `rgba(255,255,255,${r() * 0.15})`; tc.fillRect(r() * 256, r() * 80, 2, 2); }
  const tapeMat = new THREE.MeshStandardMaterial({ map: tex(tapeC), transparent: true, roughness: 0.4, depthWrite: false });
  for (const [sx, rot] of [[-1, 0.7], [1, -0.65]]) {
    const tape = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.19), tapeMat);
    tape.rotation.x = -Math.PI / 2; tape.rotation.z = rot + (r() - 0.5) * 0.2;
    tape.position.set(sx * PWW / 2 * 0.93, 0.006, -PHH / 2 * 0.93);
    scene.add(tape);
  }

  // typed caption card
  let card = null;
  if (v.caption || v.year) {
    const cc = paperCanvas(1100, 260, seed + 1, { tone: '#ddd3bb', stains: false });
    const x = cc.getContext('2d');
    x.fillStyle = PALETTE.inkText; x.font = `700 54px ${FONTS.mono}`; x.textBaseline = 'middle';
    x.fillText((v.caption || '').toUpperCase().slice(0, 34), 50, 100);
    x.font = `400 40px ${FONTS.mono}`; x.globalAlpha = 0.7;
    x.fillText([v.year, 'ARCHIVE PHOTOGRAPH'].filter(Boolean).join('  ·  '), 50, 180);
    card = new THREE.Mesh(new THREE.PlaneGeometry(2.2, 0.52), new THREE.MeshStandardMaterial({ map: tex(cc), roughness: 0.9 }));
    card.rotation.x = -Math.PI / 2; card.rotation.z = 0.05;
    card.position.set(0.35, 0.008, PHH / 2 + 0.22);
    card.castShadow = true;
    scene.add(card);
  }

  const key = keyLight(scene, { pos: [-2, 6, 1.5], target: [0, 0, 0], intensity: 50, angle: 0.5 });
  scene.add(new THREE.HemisphereLight(0x9aa6b8, 0x0a0806, 0.25));
  const motes = dust(400, [6, 4, 7], seed); motes.position.y = 1.6; scene.add(motes);

  const camera = makeCamera(30);
  const focus = v.focus || [0.5, 0.45];
  const fx = (focus[0] - 0.5) * PWW, fz = (focus[1] - 0.5) * PHH;
  const startH = Math.max(PWW / 0.32, PHH / 0.55) * 0.62;
  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      const p = easeInOut(range(t, 0, info.dur));
      const look = new THREE.Vector3(lerp(0, fx, p), 0, lerp(card ? 0.25 : 0, fz, p));
      const h = lerp(startH, startH * 0.48, p);
      camera.position.set(look.x - 0.1, h, look.z + h * lerp(0.18, 0.32, p));
      camera.lookAt(look);
      handheld(camera, t, 1, seed % 19);
      const s = range(t, 0, info.dur);
      key.position.set(lerp(-2.6, 1.8, s), 6, lerp(1.8, -0.5, s));
    },
  };
}
