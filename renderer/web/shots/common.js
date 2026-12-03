import * as THREE from 'three';
import { PALETTE, canvas, tex, rng, FONTS } from '../lib.js';

// Every shot lives in the same dark room: near-black, a little fog, a cool rim
// from behind. The warm key light is added per shot where the subject is.
export function stage({ fogNear = 7, fogFar = 26, ambient = 0.10, rim = 0.55 } = {}) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(PALETTE.ink);
  scene.fog = new THREE.Fog(PALETTE.ink, fogNear, fogFar);
  scene.add(new THREE.AmbientLight(0x8c97a8, ambient));
  const r = new THREE.DirectionalLight(PALETTE.cool, rim);
  r.position.set(-5, 4, -7);
  scene.add(r);
  return scene;
}

// Red ink stamp with a worn, uneven impression.
export function stampTexture(text, seed = 9) {
  const w = 1000, h = 300, c = canvas(w, h), ctx = c.getContext('2d'), r = rng(seed);
  ctx.strokeStyle = ctx.fillStyle = PALETTE.red;
  ctx.lineWidth = 14; ctx.strokeRect(20, 20, w - 40, h - 40);
  ctx.lineWidth = 5; ctx.strokeRect(44, 44, w - 88, h - 88);
  ctx.font = `700 150px ${FONTS.mono}`;
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  let size = 150;
  while (ctx.measureText(text).width > w - 140 && size > 50) { size -= 6; ctx.font = `700 ${size}px ${FONTS.mono}`; }
  ctx.fillText(text, w / 2, h / 2 + 6);
  ctx.globalCompositeOperation = 'destination-out';
  for (let i = 0; i < 2600; i++) {
    ctx.globalAlpha = 0.2 + r() * 0.8;
    const s = 1 + r() * 5;
    ctx.fillRect(r() * w, r() * h, s, s);
  }
  for (let i = 0; i < 6; i++) {           // ink starvation streaks
    ctx.globalAlpha = 0.35;
    ctx.fillRect(0, r() * h, w, 2 + r() * 6);
  }
  return { texture: tex(c), aspect: w / h };
}

// Red marker / pencil circle drawn by hand (slightly irregular).
export function circleTexture(seed = 4) {
  const c = canvas(600, 360), ctx = c.getContext('2d'), r = rng(seed);
  ctx.strokeStyle = PALETTE.red; ctx.lineCap = 'round';
  for (let pass = 0; pass < 2; pass++) {
    ctx.lineWidth = 9 - pass * 3; ctx.globalAlpha = 0.9 - pass * 0.3;
    ctx.beginPath();
    for (let a = 0; a <= Math.PI * 2.15; a += 0.05) {
      const rx = 270 + Math.sin(a * 3 + pass) * 8 + (r() - 0.5) * 2;
      const ry = 150 + Math.cos(a * 2 + pass) * 7;
      const x = 300 + Math.cos(a - 0.4) * rx, y = 180 + Math.sin(a - 0.4) * ry;
      a === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
  return tex(c);
}

// Typeset onto a canvas we can redraw (used for counters / word reveals).
export class LiveText {
  constructor(width, height, draw) {
    this.canvas = canvas(width, height);
    this.ctx = this.canvas.getContext('2d');
    this.texture = tex(this.canvas);
    this.draw = draw;
    this.key = null;
  }
  set(key, ...args) {
    if (key === this.key) return;
    this.key = key;
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.draw(this.ctx, key, ...args);
    this.texture.needsUpdate = true;
  }
}

export function basicPlane(texture, width, aspect, opts = {}) {
  const m = new THREE.Mesh(
    new THREE.PlaneGeometry(width, width / aspect),
    new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false, toneMapped: false, ...opts }),
  );
  return m;
}

export function litPlane(texture, width, aspect, opts = {}) {
  const m = new THREE.Mesh(
    new THREE.PlaneGeometry(width, width / aspect),
    new THREE.MeshStandardMaterial({ map: texture, transparent: true, roughness: 0.85, depthWrite: false, ...opts }),
  );
  return m;
}
