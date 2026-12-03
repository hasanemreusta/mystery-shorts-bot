// Frame-exact renderer. The page never animates on its own: Node calls
// window.setup(job) once, then window.renderFrame(t) for every frame and gets
// a JPEG back. Each scene of the script is one "shot" module (see ./shots/),
// built from structured parameters the content agent wrote, never from an
// image prompt.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { W, H, FONTS, PALETTE, clamp01, norm } from './lib.js';
import { Subtitles } from './subs.js';
import { SHOTS } from './shots/index.js';

const FinalShader = {
  uniforms: {
    tDiffuse: { value: null }, time: { value: 0 }, fade: { value: 0 }, flash: { value: 0 },
    grain: { value: 0.05 }, shake: { value: new THREE.Vector2() },
  },
  vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float time, fade, flash, grain; uniform vec2 shake;
    varying vec2 vUv;
    float hash(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
    void main(){
      vec2 uv = vUv + shake;
      vec2 d = uv - 0.5;
      float r2 = dot(d, d);
      float ca = 0.006 * r2;                       // lens fringing toward the edges only
      vec3 col;
      col.r = texture2D(tDiffuse, uv + d * ca).r;
      col.g = texture2D(tDiffuse, uv).g;
      col.b = texture2D(tDiffuse, uv - d * ca).b;
      float l = dot(col, vec3(0.299, 0.587, 0.114));
      col = mix(vec3(l), col, 0.86);               // a little desaturation
      col += (1.0 - l) * vec3(-0.006, 0.004, 0.014); // cool shadows
      col *= mix(vec3(1.0), vec3(1.04, 1.0, 0.93), l); // warm highlights
      float v = smoothstep(0.95, 0.25, length(d * vec2(1.0, 0.78)));
      col *= mix(0.42, 1.0, v);                    // vignette
      float n = hash(floor(uv * vec2(1080.0, 1920.0) / 1.5) + fract(time * 7.13) * 91.7) - 0.5;
      col += n * grain * (1.15 - l);               // grain, heavier in the shadows
      col = mix(col, vec3(1.0, 0.97, 0.92), flash);
      col *= 1.0 - fade;
      gl_FragColor = vec4(col, 1.0);
    }`,
};

let renderer, composer, renderPass, finalPass, out, octx, shots = [], job, subs, glCanvas;

async function loadImage(url) {
  return new Promise((res, rej) => {
    const im = new Image();
    im.onload = () => res(im); im.onerror = () => rej(new Error('image failed: ' + url));
    im.src = url;
  });
}

window.setup = async function setup(j) {
  job = j;
  await Promise.all([
    document.fonts.load(`400 100px ${FONTS.serif}`),
    document.fonts.load(`700 100px ${FONTS.sans}`),
    document.fonts.load(`600 100px ${FONTS.sans}`),
    document.fonts.load(`400 100px ${FONTS.mono}`),
    document.fonts.load(`700 100px ${FONTS.mono}`),
  ]);

  glCanvas = document.createElement('canvas');
  glCanvas.width = W; glCanvas.height = H;
  renderer = new THREE.WebGLRenderer({ canvas: glCanvas, antialias: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(1);
  renderer.setSize(W, H, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.9;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  composer = new EffectComposer(renderer);
  composer.setPixelRatio(1);
  composer.setSize(W, H);
  renderPass = new RenderPass(new THREE.Scene(), new THREE.PerspectiveCamera());
  composer.addPass(renderPass);
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(W / 2, H / 2), 0.22, 0.5, 0.96));
  composer.addPass(new OutputPass());
  finalPass = new ShaderPass(FinalShader);
  composer.addPass(finalPass);

  out = document.createElement('canvas');
  out.width = W; out.height = H;
  octx = out.getContext('2d');
  document.body.appendChild(out);

  // shared resources shots may ask for
  const needs = new Set(job.data.scenes.map((s) => s.visual?.shot));
  const shared = { photos: {} };
  if (needs.has('location')) {
    shared.land = await (await fetch('/renderer/node_modules/world-atlas/land-110m.json')).json();
  }
  for (const [sid, url] of Object.entries(job.photos || {})) {
    shared.photos[sid] = await loadImage(url);
  }

  const tlById = Object.fromEntries(job.timeline.scenes.map((s) => [s.scene_id, s]));
  shots = [];
  for (const scene of job.data.scenes) {
    const tl = tlById[scene.scene_id];
    const v = scene.visual || { shot: 'question', text: scene.narration };
    const make = SHOTS[v.shot];
    if (!make) throw new Error(`scene ${scene.scene_id}: unknown shot "${v.shot}"`);
    const info = makeInfo(tl);
    const shot = await make(v, { scene, info, shared, renderer, job });
    shots.push({ scene, tl, info, shot, v });
  }
  subs = new Subtitles(job.timeline, shots);
  // compile everything up front so the first frame of each shot isn't a hitch
  for (const s of shots) renderer.compile(s.shot.scene, s.shot.camera);
  return { scenes: shots.length, total: job.timeline.total };
};

// Word-cue helpers, in scene-local seconds.
function makeInfo(tl) {
  const words = tl.words.map((w) => ({ ...w, start: w.start - tl.start, end: w.end - tl.start, norm: norm(w.text) }));
  const dur = tl.end - tl.start;
  return {
    dur, words,
    voiceStart: tl.voice_start - tl.start,
    voiceEnd: tl.voice_end - tl.start,
    // local time the n-th occurrence of `word` starts being spoken
    cue(word, fallbackFrac = 0.5, n = 1) {
      if (word != null) {
        const target = norm(word);
        const multi = target && String(word).trim().split(/\s+/).length > 1;
        let seen = 0;
        for (let i = 0; i < words.length; i++) {
          const hit = multi
            ? words.slice(i, i + String(word).trim().split(/\s+/).length).map((w) => w.norm).join('') === target
            : words[i].norm === target;
          if (hit && ++seen === n) return words[i].start;
        }
      }
      return this.voiceStart + (this.voiceEnd - this.voiceStart) * fallbackFrac;
    },
  };
}


window.renderFrame = function renderFrame(t) {
  let idx = shots.findIndex((s) => t >= s.tl.start && t < s.tl.end);
  if (idx < 0) idx = t < 0 ? 0 : shots.length - 1;
  const cur = shots[idx];
  const local = t - cur.tl.start;
  const fx = cur.shot.update(local, t) || {};

  renderPass.scene = cur.shot.scene;
  renderPass.camera = cur.shot.camera;
  const u = finalPass.uniforms;
  u.time.value = t;
  // cuts: a fast dip up from black on every scene but the hook, which must
  // land on frame one; the end of the video fades down.
  const fadeIn = idx === 0 ? 0 : 1 - clamp01(local / 0.18);
  const fadeOut = clamp01((t - (job.timeline.total - 0.9)) / 0.9);
  u.fade.value = Math.max(fadeIn * 0.85, fadeOut, fx.fade || 0);
  u.flash.value = (cur.v.transition === 'flash' ? Math.max(0, 1 - local / 0.12) * 0.85 : 0) + (fx.flash || 0);
  u.shake.value.set(fx.shakeX || 0, fx.shakeY || 0);
  composer.render();

  octx.drawImage(glCanvas, 0, 0);
  drawHeader(octx, t, fadeOut);
  subs.draw(octx, t, idx, local);
  return out.toDataURL('image/jpeg', 0.93);
};

function drawHeader(ctx, t, fadeOut) {
  if (!job.caseLabel) return;
  ctx.save();
  // seat the label on a soft top shade so it never collides with the frame
  const g = ctx.createLinearGradient(0, 0, 0, 320);
  g.addColorStop(0, 'rgba(0,0,0,0.55)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, 320);
  ctx.globalAlpha = 0.72 * (1 - fadeOut);
  ctx.font = `700 34px ${FONTS.mono}`;
  ctx.fillStyle = PALETTE.bone;
  ctx.textBaseline = 'top';
  ctx.fillText(job.caseLabel, 72, 150);
  ctx.fillStyle = PALETTE.red;
  ctx.fillRect(72, 196, 54, 4);
  ctx.restore();
}

window.__ready = true;
