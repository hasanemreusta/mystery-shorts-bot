// Shared helpers for every shot: deterministic randomness, easing, procedural
// textures (paper, stone, card stock) and text-to-texture. Nothing here reads
// the wall clock: every frame is a pure function of t, so renders are
// reproducible and frame-exact.
import * as THREE from 'three';

export const W = 1080, H = 1920;

export const PALETTE = {
  ink: 0x0a0b0d,
  paper: '#e7dfcb',
  paperDark: '#cfc4a8',
  inkText: '#1d1a16',
  red: '#c41e2e',
  redHex: 0xc41e2e,
  bone: '#efe8d8',
  dim: '#8d8676',
  warm: 0xffd2a1,
  cool: 0x6f86a8,
};

export const FONTS = {
  serif: '"Baskerville Old Face", Georgia, serif',
  sans: 'Bahnschrift, "Segoe UI", sans-serif',
  mono: '"Courier New", Courier, monospace',
};

// ---- randomness / noise --------------------------------------------------
export function rng(seed = 1) {
  let s = (seed >>> 0) || 1;
  return () => {
    s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
}
export function hashStr(str) {
  let h = 2166136261;
  for (const c of String(str)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
// cheap smooth 1D value noise, used for handheld camera drift
export function noise1(x, seed = 0) {
  const i = Math.floor(x), f = x - i;
  const h = (n) => { const s = Math.sin((n + seed * 131.7) * 127.1) * 43758.5453; return s - Math.floor(s); };
  const u = f * f * (3 - 2 * f);
  return h(i) * (1 - u) + h(i + 1) * u - 0.5;
}

// ---- easing --------------------------------------------------------------
export const clamp01 = (x) => Math.max(0, Math.min(1, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
export const easeOut = (x) => 1 - Math.pow(1 - clamp01(x), 3);
export const easeInOut = (x) => { x = clamp01(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
export const expoOut = (x) => (x >= 1 ? 1 : 1 - Math.pow(2, -10 * clamp01(x)));
export const range = (t, a, b) => clamp01((t - a) / Math.max(1e-6, b - a));
// a quick overshoot "landing" for things that are placed down
export const settle = (x) => { x = clamp01(x); return 1 + 2.2 * Math.pow(x - 1, 3) + 1.2 * Math.pow(x - 1, 2) * 0; };

// ---- canvas helpers ------------------------------------------------------
export function canvas(w, h) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  return c;
}
export function tex(c, { srgb = true, aniso = 8 } = {}) {
  const t = new THREE.CanvasTexture(c);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = aniso;
  t.needsUpdate = true;
  return t;
}

function speckle(ctx, w, h, r, n, colors, alpha = [0.02, 0.08], size = [0.5, 1.6]) {
  for (let i = 0; i < n; i++) {
    ctx.globalAlpha = lerp(alpha[0], alpha[1], r());
    ctx.fillStyle = colors[Math.floor(r() * colors.length)];
    const s = lerp(size[0], size[1], r());
    ctx.fillRect(r() * w, r() * h, s, s);
  }
  ctx.globalAlpha = 1;
}

// Aged paper: fibres, foxing, a faint coffee ring, edge darkening.
export function paperCanvas(w, h, seed = 7, { tone = PALETTE.paper, stains = true } = {}) {
  const c = canvas(w, h), ctx = c.getContext('2d'), r = rng(seed);
  ctx.fillStyle = tone; ctx.fillRect(0, 0, w, h);
  speckle(ctx, w, h, r, w * h / 30, ['#000', '#5a4a30', '#fff'], [0.015, 0.06]);
  ctx.strokeStyle = '#6b5a3c';
  for (let i = 0; i < w * h / 900; i++) {           // fibres
    ctx.globalAlpha = 0.03 + r() * 0.05; ctx.lineWidth = 0.6;
    const x = r() * w, y = r() * h, a = r() * Math.PI, l = 4 + r() * 14;
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l); ctx.stroke();
  }
  if (stains) {
    for (let i = 0; i < 9; i++) {                    // foxing spots
      const x = r() * w, y = r() * h, rad = 6 + r() * 40;
      const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
      g.addColorStop(0, 'rgba(120,84,40,0.16)'); g.addColorStop(1, 'rgba(120,84,40,0)');
      ctx.globalAlpha = 1; ctx.fillStyle = g; ctx.fillRect(x - rad, y - rad, rad * 2, rad * 2);
    }
    if (r() > 0.35) {                                // coffee ring
      const x = w * (0.55 + r() * 0.3), y = h * (0.6 + r() * 0.3), rad = w * 0.12;
      ctx.globalAlpha = 0.10; ctx.strokeStyle = '#7a5428'; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.arc(x, y, rad, 0.3, Math.PI * 1.85); ctx.stroke();
      ctx.globalAlpha = 0.05; ctx.lineWidth = 14; ctx.beginPath(); ctx.arc(x, y, rad - 6, 0, Math.PI * 2); ctx.stroke();
    }
  }
  const g = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.3, w / 2, h / 2, Math.max(w, h) * 0.75);
  g.addColorStop(0, 'rgba(60,40,10,0)'); g.addColorStop(1, 'rgba(60,40,10,0.35)');
  ctx.globalAlpha = 1; ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
  return c;
}

// Weathered stone, plus a matching height map for bump lighting.
export function stoneCanvases(w, h, seed = 11) {
  const color = canvas(w, h), bump = canvas(w, h);
  const cc = color.getContext('2d'), bc = bump.getContext('2d'), r = rng(seed);
  cc.fillStyle = '#7d7768'; cc.fillRect(0, 0, w, h);
  bc.fillStyle = '#808080'; bc.fillRect(0, 0, w, h);
  for (let i = 0; i < 1400; i++) {                    // mottling blobs
    const x = r() * w, y = r() * h, rad = 4 + r() * 60;
    const v = Math.floor(90 + r() * 70);
    const g = cc.createRadialGradient(x, y, 0, x, y, rad);
    g.addColorStop(0, `rgba(${v},${v - 4},${v - 14},0.18)`); g.addColorStop(1, 'rgba(0,0,0,0)');
    cc.fillStyle = g; cc.fillRect(x - rad, y - rad, rad * 2, rad * 2);
    const gb = bc.createRadialGradient(x, y, 0, x, y, rad);
    const b = Math.floor(100 + r() * 60);
    gb.addColorStop(0, `rgba(${b},${b},${b},0.25)`); gb.addColorStop(1, 'rgba(0,0,0,0)');
    bc.fillStyle = gb; bc.fillRect(x - rad, y - rad, rad * 2, rad * 2);
  }
  speckle(cc, w, h, r, w * h / 12, ['#2a2822', '#bdb6a2', '#4a463c'], [0.05, 0.22], [0.6, 2.2]);
  speckle(bc, w, h, r, w * h / 14, ['#000', '#fff'], [0.05, 0.25], [0.6, 2]);
  for (let i = 0; i < 7; i++) {                       // hairline cracks
    let x = r() * w, y = r() * h;
    cc.strokeStyle = 'rgba(30,28,22,0.22)'; bc.strokeStyle = 'rgba(0,0,0,0.5)';
    cc.lineWidth = bc.lineWidth = 0.6 + r() * 0.8;
    cc.beginPath(); bc.beginPath(); cc.moveTo(x, y); bc.moveTo(x, y);
    for (let k = 0; k < 14; k++) {
      x += (r() - 0.5) * 18; y += (r() - 0.3) * 16;
      cc.lineTo(x, y); bc.lineTo(x, y);
    }
    cc.stroke(); bc.stroke();
  }
  // lichen
  for (let i = 0; i < 60; i++) {
    const x = r() * w, y = r() < 0.6 ? h * (0.75 + r() * 0.25) : r() * h, rad = 6 + r() * 34;
    const g = cc.createRadialGradient(x, y, 0, x, y, rad);
    g.addColorStop(0, 'rgba(95,104,62,0.22)'); g.addColorStop(1, 'rgba(95,104,62,0)');
    cc.fillStyle = g; cc.fillRect(x - rad, y - rad, rad * 2, rad * 2);
  }
  return { color, bump };
}

// Wrap text into lines that fit maxWidth at the context's current font.
export function wrap(ctx, text, maxWidth) {
  const out = [];
  for (const para of String(text).split('\n')) {
    let line = '';
    for (const word of para.split(/\s+/).filter(Boolean)) {
      const test = line ? line + ' ' + word : word;
      if (ctx.measureText(test).width > maxWidth && line) { out.push(line); line = word; }
      else line = test;
    }
    out.push(line);
  }
  return out;
}

// A transparent texture with typeset text; returns {texture, aspect, canvas}.
export function textTexture(text, {
  font = FONTS.serif, size = 120, weight = '400', color = PALETTE.bone, width = 1600,
  align = 'center', lineHeight = 1.12, pad = 24, letterSpacing = 0, shadow = null,
} = {}) {
  const probe = canvas(8, 8).getContext('2d');
  probe.font = `${weight} ${size}px ${font}`;
  if (letterSpacing) probe.letterSpacing = `${letterSpacing}px`;
  const lines = wrap(probe, text, width - pad * 2);
  const h = Math.ceil(lines.length * size * lineHeight + pad * 2);
  const c = canvas(width, h), ctx = c.getContext('2d');
  ctx.font = probe.font;
  if (letterSpacing) ctx.letterSpacing = `${letterSpacing}px`;
  ctx.fillStyle = color; ctx.textBaseline = 'middle'; ctx.textAlign = align;
  if (shadow) { ctx.shadowColor = shadow.color; ctx.shadowBlur = shadow.blur; }
  const x = align === 'center' ? width / 2 : align === 'right' ? width - pad : pad;
  lines.forEach((l, i) => ctx.fillText(l, x, pad + size * lineHeight * (i + 0.5)));
  return { texture: tex(c), aspect: width / h, canvas: c, lines };
}

// A flat plane showing a texture, sized by world width.
export function texturedPlane(texture, worldWidth, aspect, { transparent = true, lit = false, opacity = 1 } = {}) {
  const geo = new THREE.PlaneGeometry(worldWidth, worldWidth / aspect);
  const mat = lit
    ? new THREE.MeshStandardMaterial({ map: texture, transparent, opacity, roughness: 0.9 })
    : new THREE.MeshBasicMaterial({ map: texture, transparent, opacity, depthWrite: !transparent, toneMapped: false });
  return new THREE.Mesh(geo, mat);
}

// ---- shared set dressing -------------------------------------------------
// Dust motes drifting through the key light: tiny, slow, deterministic.
export function dust(count = 500, box = [8, 12, 6], seed = 3) {
  const r = rng(seed);
  const pos = new Float32Array(count * 3), base = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    base[i * 3] = (r() - 0.5) * box[0];
    base[i * 3 + 1] = (r() - 0.5) * box[1];
    base[i * 3 + 2] = (r() - 0.5) * box[2];
  }
  pos.set(base);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const sprite = canvas(64, 64), sc = sprite.getContext('2d');
  const g = sc.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, 'rgba(255,240,220,1)'); g.addColorStop(1, 'rgba(255,240,220,0)');
  sc.fillStyle = g; sc.fillRect(0, 0, 64, 64);
  const mat = new THREE.PointsMaterial({
    size: 0.035, map: tex(sprite), transparent: true, opacity: 0.55,
    depthWrite: false, blending: THREE.AdditiveBlending,
  });
  const pts = new THREE.Points(geo, mat);
  pts.userData.update = (t) => {
    for (let i = 0; i < count; i++) {
      pos[i * 3] = base[i * 3] + Math.sin(t * 0.21 + i) * 0.12;
      pos[i * 3 + 1] = base[i * 3 + 1] + ((t * 0.04 + i * 0.37) % 1) * 0.6 - 0.3;
      pos[i * 3 + 2] = base[i * 3 + 2] + Math.cos(t * 0.17 + i * 1.3) * 0.1;
    }
    geo.attributes.position.needsUpdate = true;
  };
  return pts;
}

// Dark table / backdrop that catches the key light.
export function darkSurface(w = 30, h = 30, seed = 5, tone = '#16130f') {
  const c = canvas(1024, 1024), ctx = c.getContext('2d'), r = rng(seed);
  ctx.fillStyle = tone; ctx.fillRect(0, 0, 1024, 1024);
  for (let i = 0; i < 260; i++) {        // wood-ish long grain
    ctx.strokeStyle = `rgba(${r() > 0.5 ? '255,230,200' : '0,0,0'},${0.015 + r() * 0.03})`;
    ctx.lineWidth = 1 + r() * 3;
    const y = r() * 1024;
    ctx.beginPath(); ctx.moveTo(0, y);
    for (let x = 0; x <= 1024; x += 64) ctx.lineTo(x, y + Math.sin(x * 0.01 + i) * 6);
    ctx.stroke();
  }
  speckle(ctx, 1024, 1024, r, 40000, ['#000', '#3a3128'], [0.05, 0.2]);
  const t = tex(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(3, 3);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h),
    new THREE.MeshStandardMaterial({ map: t, roughness: 0.78, metalness: 0 }));
  m.receiveShadow = true;
  return m;
}

// Key "practical" light: a warm spot with soft shadows.
export function keyLight(scene, { pos = [2.5, 6, 4], target = [0, 0, 0], intensity = 60, angle = 0.55, color = PALETTE.warm } = {}) {
  const l = new THREE.SpotLight(color, intensity, 0, angle, 0.65, 1.6);
  l.position.set(...pos); l.target.position.set(...target);
  l.castShadow = true; l.shadow.mapSize.set(2048, 2048); l.shadow.bias = -0.0004; l.shadow.radius = 6;
  scene.add(l, l.target);
  return l;
}

// Handheld drift: a few unrelated low-frequency noise layers, small amplitude.
export function handheld(camera, t, amount = 1, seed = 0) {
  camera.position.x += noise1(t * 0.35, seed + 1) * 0.035 * amount;
  camera.position.y += noise1(t * 0.31, seed + 2) * 0.03 * amount;
  camera.rotation.z += noise1(t * 0.27, seed + 3) * 0.006 * amount;
}

export function makeCamera(fov = 32) {
  return new THREE.PerspectiveCamera(fov, W / H, 0.05, 200);
}

export function norm(s) { return String(s).toLowerCase().replace(/[^0-9a-z]/g, ''); }
