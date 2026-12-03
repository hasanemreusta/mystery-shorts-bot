#!/usr/bin/env node
// Drives the three.js page in a headless Chromium (system Edge/Chrome, no
// browser download) one frame at a time and pipes the JPEGs into ffmpeg with
// the finished sound mix. Frame-exact: the page never runs on a wall clock.
//
//   node renderer/render.mjs                  full video -> output/final_short.mp4
//   node renderer/render.mjs --stills         one PNG per scene -> output/stills/
//   node renderer/render.mjs --stills --at 0.3,0.8   (fractions into each scene)
//   node renderer/render.mjs --from 10 --to 16 --out output/clip.mp4
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn, execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const FPS = 30;
const args = process.argv.slice(2);
const flag = (k) => args.includes(k);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };

const BROWSERS = [
  process.env.CHROME_PATH,
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].filter(Boolean);

function ffmpegPath() {
  if (process.env.FFMPEG) return process.env.FFMPEG;
  try { execFileSync('ffmpeg', ['-version'], { stdio: 'ignore' }); return 'ffmpeg'; } catch { /* fall through */ }
  return execFileSync('python', ['-c', 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())']).toString().trim();
}

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp' };

function serve() {
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(new URL(req.url, 'http://x').pathname);
    const file = path.resolve(ROOT, '.' + url);
    const allowed = [path.join(ROOT, 'renderer'), path.join(ROOT, 'assets')];
    if (!allowed.some((a) => file.startsWith(a + path.sep)) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      res.writeHead(404); res.end(); return;
    }
    res.writeHead(200, { 'content-type': TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream' });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

function loadJob() {
  const data = JSON.parse(fs.readFileSync(path.join(ROOT, 'scripts/current_data.json'), 'utf8'));
  const timeline = JSON.parse(fs.readFileSync(path.join(ROOT, 'assets/timeline.json'), 'utf8'));
  const photos = {};
  for (const s of data.scenes) {
    for (const ext of ['jpg', 'jpeg', 'png', 'webp']) {
      if (fs.existsSync(path.join(ROOT, `assets/photo_${s.scene_id}.${ext}`))) { photos[s.scene_id] = `/assets/photo_${s.scene_id}.${ext}`; break; }
    }
  }
  return { data, timeline, photos, caseLabel: data.case_label || null };
}

async function main() {
  const exe = BROWSERS.find((p) => fs.existsSync(p));
  if (!exe) throw new Error('No Chromium-based browser found; set CHROME_PATH');
  const job = loadJob();
  const server = await serve();
  const port = server.address().port;

  const browser = await chromium.launch({
    executablePath: exe, headless: true,
    args: ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader',
      '--disable-background-timer-throttling', '--disable-renderer-backgrounding'],
  });
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.goto(`http://127.0.0.1:${port}/renderer/web/index.html`);
  await page.waitForFunction(() => window.__ready === true, null, { timeout: 30000 }).catch(() => {
    throw new Error('page failed to load:\n' + errors.join('\n'));
  });
  const gpu = await page.evaluate(() => {
    const gl = document.createElement('canvas').getContext('webgl2');
    const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
    return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'unknown';
  });
  console.log(`browser: ${path.basename(exe)} | GL: ${gpu}`);
  try {
    const info = await page.evaluate((j) => window.setup(j), job);
    console.log(`setup ok: ${info.scenes} scenes, ${info.total.toFixed(2)}s`);
  } catch (e) {
    throw new Error('setup failed: ' + e.message + '\n' + errors.join('\n'));
  }

  const grab = async (t) => Buffer.from((await page.evaluate((tt) => window.renderFrame(tt), t)).split(',')[1], 'base64');

  if (flag('--stills')) {
    const dir = path.join(ROOT, 'output/stills');
    fs.mkdirSync(dir, { recursive: true });
    const fracs = opt('--at', '0.35,0.85').split(',').map(Number);
    for (const sc of job.timeline.scenes) {
      for (const f of fracs) {
        const t = sc.start + (sc.end - sc.start) * f;
        const file = path.join(dir, `scene${sc.scene_id}_${Math.round(f * 100)}.jpg`);
        fs.writeFileSync(file, await grab(t));
        console.log('  ' + path.relative(ROOT, file));
      }
    }
  } else {
    const from = Number(opt('--from', 0));
    const to = Math.min(Number(opt('--to', job.timeline.total)), job.timeline.total);
    const outFile = path.resolve(ROOT, opt('--out', 'output/final_short.mp4'));
    fs.mkdirSync(path.dirname(outFile), { recursive: true });
    const mix = path.join(ROOT, 'assets/mix.wav');
    const hasAudio = fs.existsSync(mix);
    const ff = spawn(ffmpegPath(), [
      '-hide_banner', '-loglevel', 'error', '-y',
      '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
      ...(hasAudio ? ['-ss', String(from), '-t', String(to - from), '-i', mix] : []),
      '-map', '0:v', ...(hasAudio ? ['-map', '1:a', '-c:a', 'aac', '-b:a', '192k'] : []),
      '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
      '-r', String(FPS), '-movflags', '+faststart', outFile,
    ], { stdio: ['pipe', 'inherit', 'inherit'] });
    const done = new Promise((res, rej) => ff.on('close', (c) => (c === 0 ? res() : rej(new Error('ffmpeg exited ' + c)))));
    const n = Math.round((to - from) * FPS);
    const t0 = Date.now();
    for (let i = 0; i < n; i++) {
      const buf = await grab(from + i / FPS);
      if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
      if (i % 60 === 0 || i === n - 1) {
        const el = (Date.now() - t0) / 1000;
        process.stdout.write(`\r  frame ${i + 1}/${n}  ${(((i + 1) / el) || 0).toFixed(1)} fps  eta ${Math.round((n - i - 1) / ((i + 1) / el))}s   `);
      }
    }
    ff.stdin.end();
    await done;
    console.log(`\nwrote ${path.relative(ROOT, outFile)}${hasAudio ? '' : ' (NO AUDIO: assets/mix.wav missing)'}`);
  }
  if (errors.length) console.log('page errors:\n' + errors.join('\n'));
  await browser.close();
  server.close();
}

main().catch((e) => { console.error('!! render failed:', e.message); process.exit(1); });
