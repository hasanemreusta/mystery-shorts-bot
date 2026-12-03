// The closer. Before the question: a kicker line over a slow, dark field.
// When the narrator reaches the question, it is typeset large, word by word,
// in time with the voice - subtitles step aside so it isn't said twice.
import * as THREE from 'three';
import { PALETTE, FONTS, canvas, tex, dust, makeCamera, handheld, range, easeInOut, smooth, lerp, hashStr, wrap } from '../lib.js';
import { stage, basicPlane, LiveText } from './common.js';
import { norm } from '../lib.js';

export default async function questionShot(v, { info, scene: sc }) {
  const seed = hashStr('q' + sc.scene_id);
  const scene = stage({ fogNear: 3, fogFar: 14, ambient: 0.1 });

  // a huge question mark, far back, catching a little light
  const qc = canvas(1200, 1600), qx = qc.getContext('2d');
  qx.font = `400 1500px ${FONTS.serif}`; qx.fillStyle = PALETTE.red; qx.textAlign = 'center'; qx.textBaseline = 'middle';
  qx.fillText('?', 600, 860);
  const qm = basicPlane(tex(qc), 5.5, 1200 / 1600, { opacity: 0.0 });
  qm.position.set(0.35, 0.3, -6); qm.rotation.z = 0.08; scene.add(qm);

  // which spoken words are the question?
  const qWords = (v.text || '').split(/\s+/).filter(Boolean);
  let qStartIdx = info.words.length - qWords.length;
  const firstNorm = norm(qWords[0] || '');
  for (let i = info.words.length - 1; i >= 0; i--) if (info.words[i].norm === firstNorm) { qStartIdx = i; break; }
  qStartIdx = Math.max(0, qStartIdx);
  const qStart = info.words[qStartIdx] ? info.words[qStartIdx].start : info.voiceStart;

  const text = new LiveText(1000, 1000, (ctx, n) => {
    ctx.font = `400 104px ${FONTS.serif}`; ctx.textBaseline = 'top';
    const lines = wrap(ctx, v.text || '', 940);
    const top = 500 - lines.length * 61;
    let k = 0;
    lines.forEach((l, li) => {
      let x = 500 - ctx.measureText(l).width / 2;
      for (const w of l.split(' ')) {
        ctx.fillStyle = PALETTE.bone;
        ctx.globalAlpha = k < n ? 1 : 0.14;
        ctx.fillText(w, x, top + li * 122);
        x += ctx.measureText(w + ' ').width;
        k++;
      }
    });
  });
  const tm = basicPlane(text.texture, 1.75, 1);
  tm.position.set(0, 0.1, 0); scene.add(tm);

  const kicker = new LiveText(1400, 160, (ctx, s) => {
    ctx.font = `700 76px ${FONTS.mono}`; ctx.fillStyle = PALETTE.bone; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.letterSpacing = '6px';
    let fs = 76; while (ctx.measureText(s).width > 1360 && fs > 40) { fs -= 4; ctx.font = `700 ${fs}px ${FONTS.mono}`; }
    ctx.fillText(s, 700, 80);
  });
  kicker.set((v.kicker || 'STILL UNSOLVED').toUpperCase());
  const km = basicPlane(kicker.texture, 1.55, 1400 / 160, { opacity: 0 });
  km.position.set(0, 0.2, 0.2); scene.add(km);

  const status = new LiveText(900, 120, (ctx) => {
    ctx.font = `700 48px ${FONTS.mono}`; ctx.fillStyle = PALETTE.red; ctx.textBaseline = 'middle'; ctx.textAlign = 'center'; ctx.letterSpacing = '6px';
    ctx.fillText('CASE STATUS: OPEN', 450, 60);
  });
  status.set(1);
  const sm = basicPlane(status.texture, 1.2, 900 / 120, { opacity: 0 });
  sm.position.set(0, -0.95, 0); scene.add(sm);

  const motes = dust(600, [6, 8, 8], seed); scene.add(motes);
  const light = new THREE.PointLight(PALETTE.warm, 10, 12); light.position.set(-2, 2, 3); scene.add(light);
  const camera = makeCamera(32);

  return {
    scene, camera,
    hideSubtitlesFrom: qStart - 0.05,
    update(t) {
      motes.userData.update(t);
      const spoken = info.words.slice(qStartIdx).filter((w) => t >= w.start).length;
      text.set(t < qStart ? -1 : spoken);
      tm.material.opacity = smooth(range(t, qStart - 0.15, qStart + 0.1));
      km.material.opacity = 0.9 * smooth(range(t, 0.1, 0.5)) * (1 - smooth(range(t, qStart - 0.3, qStart)));
      qm.material.opacity = 0.3 + 0.25 * smooth(range(t, qStart, info.dur));
      sm.material.opacity = smooth(range(t, info.voiceEnd - 0.2, info.voiceEnd + 0.4));
      const p = easeInOut(range(t, 0, info.dur));
      camera.position.set(lerp(0.3, -0.1, p), lerp(0.2, 0.3, p), lerp(7.2, 5.6, p));
      camera.lookAt(0, 0.2, 0);
      qm.rotation.y = -0.25 + 0.1 * p;
      handheld(camera, t, 0.8, seed % 41);
    },
  };
}
