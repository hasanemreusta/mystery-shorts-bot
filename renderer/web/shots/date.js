// The year, set big in a serif, its digits rolling into place like a
// mechanical counter, over a faint wall of neighbouring years. Place and
// detail lines type in underneath along a red rule.
import * as THREE from 'three';
import { PALETTE, FONTS, canvas, tex, dust, makeCamera, handheld, range, easeInOut, expoOut, smooth, lerp, hashStr, rng, clamp01 } from '../lib.js';
import { stage, basicPlane, LiveText } from './common.js';

const DIGIT_PX = 360;

function digitStrip() {
  const cw = 260, ch = DIGIT_PX * 1.15;
  const c = canvas(cw, ch * 11), ctx = c.getContext('2d');
  ctx.font = `400 ${DIGIT_PX}px ${FONTS.serif}`; ctx.fillStyle = PALETTE.bone;
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  for (let i = 0; i <= 10; i++) ctx.fillText(String(i % 10), cw / 2, ch * (i + 0.5));
  return { c, cw, ch };
}

export default async function dateShot(v, { info, scene: sc }) {
  const seed = hashStr('date' + sc.scene_id);
  const r = rng(seed);
  const year = String(v.year || '');
  const scene = stage({ fogNear: 5, fogFar: 18, ambient: 0.2 });

  // wall of neighbouring years, barely there
  const base = parseInt(year.replace(/\D/g, ''), 10) || 1900;
  const wc = canvas(2048, 3072), wx = wc.getContext('2d');
  wx.font = `400 64px ${FONTS.mono}`; wx.fillStyle = PALETTE.bone;
  for (let row = 0; row < 40; row++) for (let col = 0; col < 8; col++) {
    wx.globalAlpha = 0.05 + r() * 0.12;
    wx.fillText(String(base - 160 + row * 8 + col), col * 256 + 20, row * 76 + 70);
  }
  const wall = basicPlane(tex(wc), 14, 2048 / 3072, { opacity: 0.55 });
  wall.position.z = -6;
  scene.add(wall);

  // odometer digits
  const strip = digitStrip();
  const stripTex = tex(strip.c);
  const charW = 0.62, charH = charW * strip.ch / strip.cw;
  const chars = [...year];
  const group = new THREE.Group();
  const cols = [];
  const measure = canvas(8, 8).getContext('2d'); measure.font = `400 ${DIGIT_PX}px ${FONTS.serif}`;
  const widths = chars.map((ch) => (/\d/.test(ch) ? charW * 0.78 : Math.max(0.3, measure.measureText(ch).width / strip.cw * charW)));
  const totalW = widths.reduce((a, b) => a + b, 0);
  let x = -totalW / 2;
  chars.forEach((ch, i) => {
    let mesh;
    if (/\d/.test(ch)) {
      const t = stripTex.clone(); t.needsUpdate = true;
      t.repeat.set(1, 1 / 11);
      mesh = basicPlane(t, charW, strip.cw / strip.ch);
      const target = parseInt(ch, 10);
      const spins = 1 + (i % 3);
      cols.push({ t, target, spins, i });
    } else {
      const c = canvas(strip.cw, strip.ch), cx = c.getContext('2d');
      cx.font = `400 ${DIGIT_PX}px ${FONTS.serif}`; cx.fillStyle = PALETTE.bone; cx.textAlign = 'center'; cx.textBaseline = 'middle';
      cx.fillText(ch, strip.cw / 2, strip.ch / 2);
      mesh = basicPlane(tex(c), charW, strip.cw / strip.ch);
    }
    mesh.position.x = x + widths[i] / 2;
    x += widths[i];
    group.add(mesh);
  });
  group.position.y = 0.9;
  scene.add(group);

  // red rule + place/detail
  const rule = new THREE.Mesh(new THREE.PlaneGeometry(1, 0.025), new THREE.MeshBasicMaterial({ color: PALETTE.redHex, toneMapped: false }));
  rule.geometry.translate(0.5, 0, 0);
  rule.position.set(-totalW / 2, 0.9 - charH * 0.5, 0);
  scene.add(rule);

  const place = new LiveText(1600, 140, (ctx, n) => {
    ctx.font = `700 60px ${FONTS.mono}`; ctx.fillStyle = PALETTE.bone; ctx.textBaseline = 'middle';
    ctx.letterSpacing = '8px';
    ctx.fillText((v.place || '').toUpperCase().slice(0, n), 10, 70);
  });
  const placeMesh = basicPlane(place.texture, 2.3, 1600 / 140);
  placeMesh.position.set(-totalW / 2 + 1.15, 0.9 - charH * 0.5 - 0.3, 0);
  scene.add(placeMesh);

  let detailMesh = null;
  if (v.detail) {
    const d = new LiveText(1600, 260, (ctx) => {
      ctx.font = `italic 400 64px ${FONTS.serif}`; ctx.fillStyle = PALETTE.bone; ctx.globalAlpha = 0.8; ctx.textBaseline = 'top';
      const words = v.detail.split(' '); let line = '', y = 10;
      for (const w of words) { const tst = line ? line + ' ' + w : w; if (ctx.measureText(tst).width > 1560 && line) { ctx.fillText(line, 10, y); y += 80; line = w; } else line = tst; }
      ctx.fillText(line, 10, y);
    });
    d.set('x');
    detailMesh = basicPlane(d.texture, 2.3, 1600 / 260, { opacity: 0 });
    detailMesh.position.set(-totalW / 2 + 1.15, 0.9 - charH * 0.5 - 0.6, 0);
    scene.add(detailMesh);
  }

  const light = new THREE.SpotLight(PALETTE.warm, 120, 0, 0.5, 0.8, 1.5);
  light.position.set(-2, 5, 5); scene.add(light);
  const motes = dust(500, [7, 8, 6], seed); scene.add(motes);

  const camera = makeCamera(32);
  const placeT = info.cue(v.place_cue, 0.25);
  const settleEnd = Math.min(1.3, info.dur * 0.35);
  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      for (const c of cols) {
        const k = expoOut(range(t, 0.05 * c.i, settleEnd + 0.12 * c.i));
        const val = ((c.target + 10 * c.spins) * k) % 10;
        c.t.offset.y = 1 - (val + 1) / 11;
      }
      rule.scale.x = Math.max(0.0001, totalW * expoOut(range(t, settleEnd * 0.6, settleEnd + 0.5)));
      const chars = Math.floor((v.place || '').length * clamp01((t - placeT) / 0.7));
      place.set(chars);
      if (detailMesh) detailMesh.material.opacity = 0.9 * smooth(range(t, placeT + 0.8, placeT + 1.4));
      wall.position.y = t * 0.05;

      const p = easeInOut(range(t, 0, info.dur));
      camera.position.set(lerp(-0.6, 0.4, p), lerp(0.2, 0.5, p), lerp(9.5, 7.6, p));
      camera.lookAt(0, 0.35, 0);
      handheld(camera, t, 1, seed % 13);
    },
  };
}
