// An inscription carved into stone (or inked on paper): the glyphs are cut
// into a height map so a low raking light actually finds them, the way
// someone reading a worn monument with a torch would. Each glyph is painted
// red when the narrator names it (or in sequence, or never).
import * as THREE from 'three';
import { PALETTE, FONTS, stoneCanvases, paperCanvas, canvas, tex, darkSurface, dust, makeCamera, handheld,
  range, easeInOut, smooth, lerp, hashStr } from '../lib.js';
import { stage, basicPlane, LiveText } from './common.js';
import { norm } from '../lib.js';

const CW = 2048, CH = 1100;
const SW = 4.4, SH = SW * CH / CW;

export default async function cipherShot(v, { info, scene: sc }) {
  const seed = hashStr(v.glyphs + sc.scene_id);
  const isPaper = v.surface === 'paper';
  const row1 = [...(v.glyphs || '')];
  const row2 = [...(v.sub || '')];
  const font = isPaper ? `400 200px ${FONTS.mono}` : `400 250px ${FONTS.serif}`;

  let color, bump;
  if (isPaper) { color = paperCanvas(CW, CH, seed); bump = canvas(CW, CH); const b = bump.getContext('2d'); b.fillStyle = '#888'; b.fillRect(0, 0, CW, CH); }
  else ({ color, bump } = stoneCanvases(CW, CH, seed));
  const cc = color.getContext('2d'), bc = bump.getContext('2d');

  // place glyphs; spaces keep their gap
  const layout = (chars, y, size) => {
    cc.font = font.replace(/\d+px/, size + 'px');
    const advance = chars.map((ch) => (ch === ' ' ? size * 0.38 : cc.measureText(ch).width + size * 0.12));
    const total = advance.reduce((a, b) => a + b, 0);
    let x = (CW - total) / 2;
    return chars.map((ch, i) => { const g = { ch, x: x + advance[i] / 2, y, size }; x += advance[i]; return g; })
      .filter((g) => g.ch !== ' ');
  };
  let size1 = 250;
  cc.font = font;
  while (row1.length && layout(row1, 0, size1).length && (cc.measureText(row1.join('')).width * 1.25 > CW * 0.9) && size1 > 90) size1 -= 10;
  const glyphs = [
    ...layout(row1, row2.length ? CH * 0.42 : CH * 0.52, size1),
    ...layout(row2, CH * 0.76, Math.round(size1 * 0.62)),
  ];

  for (const g of glyphs) {
    const f = font.replace(/\d+px/, g.size + 'px');
    cc.font = bc.font = f; cc.textAlign = bc.textAlign = 'center'; cc.textBaseline = bc.textBaseline = 'middle';
    if (isPaper) {
      cc.fillStyle = 'rgba(25,22,18,0.9)'; cc.fillText(g.ch, g.x, g.y);
    } else {
      // carved: shadowed upper wall, lit lower lip, darker floor
      cc.fillStyle = 'rgba(235,228,210,0.35)'; cc.fillText(g.ch, g.x + 3, g.y + 4);
      cc.fillStyle = 'rgba(28,26,20,0.82)'; cc.fillText(g.ch, g.x, g.y);
      bc.filter = 'blur(5px)'; bc.fillStyle = '#000'; bc.fillText(g.ch, g.x, g.y); bc.filter = 'none';
    }
  }

  const scene = stage({ fogNear: 8, fogFar: 30, ambient: 0.06 });
  const ground = darkSurface(40, 40, seed, '#0f110d');
  ground.rotation.x = -Math.PI / 2; ground.position.y = -SH / 2 - 0.6;
  scene.add(ground);

  const faceMat = new THREE.MeshStandardMaterial({ map: tex(color), bumpMap: tex(bump, { srgb: false }), bumpScale: isPaper ? 0 : 9, roughness: 0.95 });
  const sideMat = new THREE.MeshStandardMaterial({ color: 0x5a564c, roughness: 1 });
  const slab = new THREE.Mesh(new THREE.BoxGeometry(SW, SH, isPaper ? 0.01 : 0.45),
    [sideMat, sideMat, sideMat, sideMat, faceMat, sideMat]);
  slab.castShadow = slab.receiveShadow = true;
  scene.add(slab);
  const faceZ = isPaper ? 0.006 : 0.226;

  // red paint per glyph
  const paints = glyphs.map((g) => {
    const c = canvas(320, 360), x = c.getContext('2d');
    x.font = font.replace(/\d+px/, Math.round(g.size * 1.0) + 'px');
    x.textAlign = 'center'; x.textBaseline = 'middle';
    x.shadowColor = 'rgba(220,30,40,0.9)'; x.shadowBlur = 24;
    x.fillStyle = PALETTE.red; x.fillText(g.ch, 160, 180);
    // 1 canvas px == 1 slab-texture px, so the paint sits exactly in the cut
    const m = basicPlane(tex(c), 320 / CW * SW, 320 / 360, { opacity: 0 });
    m.position.set((g.x / CW - 0.5) * SW, -(g.y / CH - 0.5) * SH, faceZ + 0.004);
    scene.add(m);
    return m;
  });

  // when does each glyph light?
  const mode = v.light || 'cue';
  const times = glyphs.map((g, i) => {
    if (mode === 'none') return Infinity;
    const seq = info.voiceStart + (info.voiceEnd - info.voiceStart) * (0.1 + 0.75 * (i / Math.max(1, glyphs.length - 1)));
    if (mode === 'sequence') return seq;
    // nth spoken occurrence of this glyph's name
    const n = glyphs.slice(0, i + 1).filter((o) => norm(o.ch) === norm(g.ch)).length;
    const hit = info.words.filter((w) => w.norm === norm(g.ch))[n - 1];
    return hit ? hit.start : seq;
  });

  // torch: a narrow warm spot raking in from the left at a low angle
  const torch = new THREE.SpotLight(PALETTE.warm, 70, 0, 0.32, 0.7, 1.4);
  torch.castShadow = true; torch.shadow.mapSize.set(2048, 2048); torch.shadow.bias = -0.0005;
  scene.add(torch, torch.target);
  const moon = new THREE.DirectionalLight(0x9fb0c8, 0.25); moon.position.set(3, 5, 4); scene.add(moon);
  const motes = dust(420, [8, 5, 6], seed); motes.position.z = 2; scene.add(motes);

  let caption = null;
  if (v.caption) {
    caption = new LiveText(1400, 120, (ctx, txt) => {
      ctx.font = `700 46px ${FONTS.mono}`; ctx.fillStyle = PALETTE.bone; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.letterSpacing = '6px'; ctx.fillText(txt, 700, 60);
    });
    caption.set(v.caption.toUpperCase());
    const cp = basicPlane(caption.texture, 3.2, 1400 / 120, { opacity: 0.0 });
    cp.position.set(0, SH / 2 + 0.55, faceZ);
    scene.add(cp);
    caption.mesh = cp;
  }

  const camera = makeCamera(32);
  const first = glyphs[0], last = glyphs[glyphs.length - 1];
  const gx = (g) => (g.x / CW - 0.5) * SW;
  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      const d = info.dur;
      const p = easeInOut(range(t, 0, d * 0.78));
      // close and oblique along the row, then square up and pull back
      const x = lerp(gx(first) - 0.2, 0, p);
      const z = lerp(4.3, 15.5, smooth(range(t, d * 0.3, d * 0.95)));
      camera.position.set(x - lerp(1.0, 0, p), lerp(0.35, 0.15, p), z);
      camera.lookAt(lerp(gx(first) + 0.4, 0, p), 0, 0);
      handheld(camera, t, 1.2, seed % 23);

      const sweep = smooth(range(t, 0, d * 0.9));
      torch.position.set(lerp(-5.5, -3.0, sweep), lerp(2.2, 1.4, sweep), 3.2);
      torch.target.position.set(lerp(gx(first) - 0.6, gx(last) + 0.6, sweep), 0, 0);

      paints.forEach((m, i) => { m.material.opacity = 0.95 * smooth(range(t, times[i], times[i] + 0.18)); });
      if (caption) caption.mesh.material.opacity = 0.85 * smooth(range(t, d * 0.55, d * 0.7));
    },
  };
}
