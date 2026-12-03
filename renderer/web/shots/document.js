// A real-looking document on a desk: a log entry, a letter, a telegram, a
// police report. The text is the actual text (from the script), set in the
// face that kind of document would have used. The camera reads down it with
// the narrator; the key phrase gets a red marker stroke on its cue word, and
// an optional stamp lands with a small jolt.
import * as THREE from 'three';
import { PALETTE, FONTS, paperCanvas, tex, wrap, dust, darkSurface, keyLight, makeCamera, handheld,
  range, easeInOut, expoOut, clamp01, lerp, hashStr } from '../lib.js';
import { stage, stampTexture, litPlane } from './common.js';

const PW = 1240, PH = 1754;           // A4 at ~150 dpi
const WORLD_W = 3.0, WORLD_H = WORLD_W * PH / PW;

const STYLES = {
  log:      { tone: '#e4dcc4', head: `700 46px ${FONTS.mono}`, body: `400 40px ${FONTS.mono}`, lh: 1.6, upper: false },
  report:   { tone: '#e9e4d6', head: `700 46px ${FONTS.mono}`, body: `400 38px ${FONTS.mono}`, lh: 1.6, upper: false },
  telegram: { tone: '#e8d9a8', head: `700 44px ${FONTS.mono}`, body: `700 42px ${FONTS.mono}`, lh: 1.55, upper: true },
  letter:   { tone: '#ebe1c9', head: `italic 400 58px ${FONTS.serif}`, body: `italic 400 52px ${FONTS.serif}`, lh: 1.42, upper: false },
  note:     { tone: '#efe6cf', head: `400 56px ${FONTS.serif}`, body: `400 50px ${FONTS.serif}`, lh: 1.45, upper: false },
};

export default async function documentShot(v, { info, scene: sc }) {
  const style = STYLES[v.kind] || STYLES.report;
  const seed = hashStr(sc.scene_id + (v.heading || ''));
  const c = paperCanvas(PW, PH, seed, { tone: style.tone });
  const ctx = c.getContext('2d');
  const M = 130;
  let y = 170;
  ctx.fillStyle = PALETTE.inkText;
  ctx.textBaseline = 'alphabetic';

  if (v.kind === 'telegram') {
    ctx.font = `700 64px ${FONTS.sans}`;
    ctx.fillText('TELEGRAM', M, y); y += 34;
    ctx.fillRect(M, y, PW - 2 * M, 4); y += 80;
  }
  if (v.heading) {
    ctx.font = style.head;
    for (const l of wrap(ctx, style.upper ? v.heading.toUpperCase() : v.heading, PW - 2 * M)) { ctx.fillText(l, M, y); y += 62; }
    y += 10;
  }
  if (v.date) {
    ctx.font = `400 34px ${FONTS.mono}`;
    ctx.globalAlpha = 0.75; ctx.fillText(v.date, M, y); ctx.globalAlpha = 1; y += 40;
  }
  if (v.kind !== 'letter' && v.kind !== 'note') { ctx.globalAlpha = 0.5; ctx.fillRect(M, y, PW - 2 * M, 2); ctx.globalAlpha = 1; }
  y += 70;

  // body, tracking where the highlight and redactions fall
  ctx.font = style.body;
  const lh = parseInt(style.body.match(/(\d+)px/)[1], 10) * style.lh;
  const hl = (v.highlight || '').toLowerCase();
  const highlightRects = [];
  const redact = (v.redact || []).map((s) => s.toLowerCase());
  const lineYs = [];
  for (const para of v.lines || []) {
    const text = style.upper ? para.toUpperCase() : para;
    const lines = wrap(ctx, text, PW - 2 * M);
    let offset = 0;
    const hlAt = hl ? text.toLowerCase().indexOf(hl) : -1;
    for (const line of lines) {
      const start = text.indexOf(line, offset); offset = start + line.length;
      // ink weight varies a little, like a real ribbon / pen
      ctx.globalAlpha = 0.86 + ((hashStr(line) % 13) / 100);
      ctx.fillText(line, M, y);
      ctx.globalAlpha = 1;
      if (hlAt >= 0) {
        const a = Math.max(hlAt, start), b = Math.min(hlAt + hl.length, start + line.length);
        if (b > a) {
          const x0 = M + ctx.measureText(line.slice(0, a - start)).width;
          const x1 = M + ctx.measureText(line.slice(0, b - start)).width;
          highlightRects.push({ x0, x1, y });
        }
      }
      for (const r of redact) {
        const k = line.toLowerCase().indexOf(r);
        if (k >= 0) {
          const x0 = M + ctx.measureText(line.slice(0, k)).width;
          const x1 = M + ctx.measureText(line.slice(0, k + r.length)).width;
          ctx.fillStyle = '#0c0c0c'; ctx.fillRect(x0 - 4, y - lh * 0.62, x1 - x0 + 8, lh * 0.8);
          ctx.fillStyle = PALETTE.inkText;
        }
      }
      lineYs.push(y);
      y += lh;
    }
    y += lh * 0.35;
  }
  if (v.signature) {
    y += 30;
    ctx.font = `italic 400 64px ${FONTS.serif}`;
    ctx.fillText(v.signature, PW - M - ctx.measureText(v.signature).width, y);
  }

  const scene = stage({ fogNear: 6, fogFar: 22 });
  const table = darkSurface(30, 30, seed);
  table.rotation.x = -Math.PI / 2; table.position.y = -0.02;
  scene.add(table);

  const map = tex(c);
  const geo = new THREE.PlaneGeometry(WORLD_W, WORLD_H, 24, 32);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {                   // a page that's been handled
    const px = pos.getX(i), py = pos.getY(i);
    const curl = Math.pow(Math.max(0, (px / (WORLD_W / 2))), 4) * 0.05 + Math.pow(Math.max(0, -py / (WORLD_H / 2)), 3) * 0.04;
    const fold = Math.abs(py - WORLD_H * 0.08) < 0.03 ? -0.004 : 0;
    pos.setZ(i, curl + fold + Math.sin(px * 3.1 + py * 1.7) * 0.004);
  }
  geo.computeVertexNormals();
  const paper = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ map, roughness: 0.92 }));
  paper.rotation.x = -Math.PI / 2;
  paper.rotation.z = ((seed % 7) - 3) * 0.012;
  paper.castShadow = true; paper.receiveShadow = true;
  scene.add(paper);

  const toWorld = (px, py) => new THREE.Vector3((px / PW - 0.5) * WORLD_W, 0, (py / PH - 0.5) * WORLD_H)
    .applyAxisAngle(new THREE.Vector3(0, 1, 0), paper.rotation.z);

  // marker strokes, built left-anchored so they can be "drawn" by scaling x
  const markers = highlightRects.map((r) => {
    const w = (r.x1 - r.x0) / PW * WORLD_W + 0.03, h = lh * 0.55 / PH * WORLD_H;
    const g = new THREE.PlaneGeometry(w, h); g.translate(w / 2, 0, 0);
    const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({
      color: PALETTE.redHex, transparent: true, opacity: 0.45, roughness: 1, depthWrite: false,
    }));
    m.rotation.x = -Math.PI / 2; m.rotation.z = paper.rotation.z;
    m.position.copy(toWorld(r.x0 - 6, r.y - lh * 0.22)); m.position.y = 0.012;
    m.scale.x = 0.0001;
    scene.add(m);
    return m;
  });

  let stamp = null;
  if (v.stamp) {
    const s = stampTexture(v.stamp, seed);
    stamp = litPlane(s.texture, 1.7, s.aspect, { opacity: 0 });
    stamp.rotation.x = -Math.PI / 2; stamp.rotation.z = -0.16;
    stamp.position.copy(toWorld(PW * 0.6, highlightRects.length ? Math.max(380, highlightRects[0].y - lh * 2.6) : Math.min(PH * 0.86, y + 120))); stamp.position.y = 0.02;
    scene.add(stamp);
  }

  keyLight(scene, { pos: [-2.4, 6.5, -1.6], target: [0.2, 0, 0.4], intensity: 48, angle: 0.6 });
  const fill = new THREE.PointLight(PALETTE.warm, 0.8, 12); fill.position.set(2, 2.5, 3); scene.add(fill);
  const motes = dust(380, [6, 4, 7], seed); motes.position.y = 1.6; scene.add(motes);

  const camera = makeCamera(30);
  const hlT = info.cue(v.highlight_cue, 0.55);
  const stampT = info.cue(v.stamp_cue, 0.82);
  const topY = toWorld(PW / 2, 260);
  const focusY = highlightRects.length ? toWorld((highlightRects[0].x0 + highlightRects[0].x1) / 2, highlightRects[0].y)
    : toWorld(PW / 2, lineYs[Math.floor(lineYs.length / 2)] || PH / 2);

  return {
    scene, camera,
    update(t) {
      motes.userData.update(t);
      // read down the page, arriving at the marked phrase as it's spoken
      const p = easeInOut(range(t, 0, Math.max(1, hlT + 0.4)));
      const look = new THREE.Vector3().lerpVectors(topY, focusY, p);
      look.x = 0;
      const height = lerp(8.6, 7.2, p) - 0.25 * range(t, hlT, info.dur);
      camera.position.set(look.x, height, look.z + height * 0.42);
      camera.up.set(0, 1, 0);
      camera.lookAt(look);
      handheld(camera, t, 1, seed % 17);

      const mk = expoOut(range(t, hlT, hlT + 0.55));
      markers.forEach((m, i) => { m.scale.x = Math.max(0.0001, clamp01(mk * markers.length - i)); });

      const fx = {};
      if (stamp) {
        const k = range(t, stampT, stampT + 0.11);
        stamp.material.opacity = 0.92 * k;
        stamp.scale.setScalar(lerp(1.45, 1, expoOut(k)));
        const jolt = Math.max(0, 1 - (t - stampT) / 0.25) * (t >= stampT ? 1 : 0);
        fx.shakeX = Math.sin(t * 90) * 0.004 * jolt;
        fx.shakeY = Math.cos(t * 75) * 0.004 * jolt;
      }
      return fx;
    },
  };
}
