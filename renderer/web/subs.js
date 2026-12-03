// Subtitles, drawn straight onto the output frame from edge-tts's own word
// timings. Deliberately quiet: condensed sans, sentence case, no outline
// stroke, no bouncing. Words not yet spoken sit dimmed so the eye reads ahead
// a little; the emphasised phrase (the **...** one) is the only red text.
import { W, H, FONTS, PALETTE, clamp01 } from './lib.js';

const SIZE = 76;
const Y = Math.round(H * 0.655);
const MAX_W = W * 0.84;
const MAX_WORDS = 4;
const GAP = 20;

export class Subtitles {
  constructor(timeline, shots) {
    this.ctx = document.createElement('canvas').getContext('2d');
    this.ctx.font = this.font = `700 ${SIZE}px ${FONTS.sans}`;
    this.chunks = [];
    timeline.scenes.forEach((sc, i) => {
      const shot = shots[i];
      // a shot that typesets the words itself (e.g. the closing question)
      // switches subtitles off from that moment on
      const hideFrom = shot.shot.hideSubtitlesFrom != null ? sc.start + shot.shot.hideSubtitlesFrom : Infinity;
      let cur = [], width = 0;
      const flush = () => { if (cur.length) this.chunks.push({ words: cur, scene: i }); cur = []; width = 0; };
      for (const w of sc.words) {
        if (w.start >= hideFrom) break;
        const ww = this.ctx.measureText(w.text).width;
        if (cur.length && (cur.length >= MAX_WORDS || width + GAP + ww > MAX_W)) flush();
        cur.push(w); width += (cur.length > 1 ? GAP : 0) + ww;
        if (/[.?!;:,]$/.test(w.text) || /[.?!]["”']?$/.test(w.text)) flush();
      }
      flush();
    });
    this.chunks.forEach((c, k) => {
      c.start = c.words[0].start - 0.06;
      const next = this.chunks[k + 1];
      const natural = c.words[c.words.length - 1].end + 0.35;
      c.end = next && next.scene === c.scene ? Math.min(next.words[0].start - 0.06, natural + 1) : natural;
    });
  }

  draw(ctx, t) {
    const c = this.chunks.find((ch) => t >= ch.start && t < ch.end);
    if (!c) return;
    ctx.save();
    ctx.font = this.font;
    ctx.textBaseline = 'alphabetic';
    const widths = c.words.map((w) => ctx.measureText(w.text).width);
    const total = widths.reduce((a, b) => a + b, 0) + GAP * (c.words.length - 1);
    let x = (W - total) / 2;
    const appear = clamp01((t - c.start) / 0.12);

    // soft dark bed so text reads over any frame without a hard box
    // an elliptical falloff (circle gradient squashed vertically) - no edges
    const rx = total / 2 + 140, cy = Y - SIZE * 0.32;
    ctx.save();
    ctx.translate(W / 2, cy); ctx.scale(1, (SIZE * 1.5) / rx);
    const g = ctx.createRadialGradient(0, 0, 0, 0, 0, rx);
    g.addColorStop(0, 'rgba(0,0,0,0.5)'); g.addColorStop(0.6, 'rgba(0,0,0,0.3)'); g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.globalAlpha = appear;
    ctx.fillStyle = g;
    ctx.fillRect(-rx, -rx, rx * 2, rx * 2);
    ctx.restore();

    c.words.forEach((w, i) => {
      const spoken = t >= w.start;
      const active = spoken && t < w.end + 0.05;
      let a = spoken ? 1 : 0.38;
      ctx.globalAlpha = a * appear;
      ctx.shadowColor = 'rgba(0,0,0,0.85)';
      ctx.shadowBlur = 16;
      ctx.shadowOffsetY = 3;
      ctx.fillStyle = w.emph ? PALETTE.red : PALETTE.bone;
      const lift = active ? -3 * (1 - clamp01((t - w.start) / 0.15)) : 0;
      ctx.fillText(w.text, x, Y + (1 - appear) * 10 + lift);
      if (active && !w.emph) {
        ctx.shadowBlur = 0;
        ctx.globalAlpha = appear * 0.9;
        ctx.fillStyle = PALETTE.red;
        ctx.fillRect(x, Y + 14, widths[i] * clamp01((t - w.start) / Math.max(0.08, w.end - w.start)), 5);
      }
      x += widths[i] + GAP;
    });
    ctx.restore();
  }
}
