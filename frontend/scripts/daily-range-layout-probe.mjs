#!/usr/bin/env node
/* ATR9 / ADR9 beside the charts: the real-browser check (2026-12-30, spec atr9-adr9 §4 WP-4).
 *
 * jsdom lays nothing out, so this renders snapshots of the REAL Watch tile (TV and House), Common Watch chart and SEPA card
 * (written by DailyRange.layout.test.tsx under DAILY_RANGE_LAYOUT_SNAPSHOT=<file>) with the app's stylesheets in headless
 * Chrome, one same-origin iframe per case (a true viewport), light and dark. The Watch tiles stand in the board's
 * own grid at the lowest row height the app allows.
 *
 * Asserts, per case:
 *   - the page is not wider than the viewport;
 *   - no word of the line is cut: not by the viewport, not by any box that clips it (sideways or below);
 *   - no two parts of the line overlap, nor the TV readout's own two lines above it;
 *   - text ≥ 10.5 px; on a phone every ATR9 / ADR9 button ≥ 40 x 40 px;
 *   - at most two lines, one when it is unavailable;
 *   - on the SEPA card it covers 0 px of the chart; without a served block there is no line at all;
 *   - a SEPA card is exactly as tall with the line as without it (loading, evicted, no block); switched off, nothing is kept free;
 *   - the fold, once opened: its words are not cut sideways, and what does not fit can be scrolled to;
 *   - switched off, no value is printed.
 *
 * Usage: node scripts/daily-range-layout-probe.mjs <snapshot.json>
 * Exits 1 on any failure. CHROME=<path> overrides the binary; DR_PROBE_EXTRA_CSS='<rules>' appends CSS after the app's
 * (mutation checks that must FAIL: `.dr-part{letter-spacing:3px}`,
 * `.dr-toggle{min-height:0!important}`). DR_PROBE_SHOTS=<dir> writes one PNG per case. */
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
/* the page as the app lays it out, and each piece alone in a box of a given width (ruling 2026-12-30: 343 / 360 / 470) */
const SPOTS = [{ width: 375 }, { width: 768 }, { width: 1440 }, { width: 375, box: 343 }, { width: 1440, box: 360 }, { width: 1440, box: 470 }];
const PHONE_MAX = 640;                                          // = the break in dailyRange.css
const THEMES = ['dark', 'light'];
const MAX_LINES = { unavailable: 1, 'store down': 1 };          // every other state: two
const ROW_H = Number(/GGW_FIT_ROW_MIN_PX = (\d+)/.exec(readFileSync(join(ROOT, 'src/lib/gajjalaWatch.ts'), 'utf8'))[1]);
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

const snapPath = process.argv[2];
if (!snapPath) {
  console.error('usage: node scripts/daily-range-layout-probe.mjs <snapshot.json>');
  process.exit(2);
}
const snap = JSON.parse(readFileSync(snapPath, 'utf8'));
const SURFACES = ['tv', 'house', 'common watch', 'sepa card'];
const STATES = ['values', 'late', 'unavailable', 'notes', 'store down', 'off', 'no block'];
const absent = SURFACES.flatMap((s) => STATES.filter((n) => !snap[s]?.[n]).map((n) => `${s} "${n}"`));
if (absent.length) {
  console.error(`the snapshot lacks: ${absent.join(', ')}`);
  process.exit(1);
}

/* The components' own sheets first: they are bundled before main.tsx's, so a rule that only wins by coming last would win
 * here and lose in the app. */
const main = readFileSync(join(ROOT, 'src/main.tsx'), 'utf8');
const sheets = [...['tvc', 'tvcMount', 'gajjala', 'gajjalaWatch', 'ggwFrames', 'emaLegend', 'commonWatch', 'sepaCardChart', 'dailyRange']
  .map((n) => `./styles/${n}.css`), ...[...main.matchAll(/^import\s+'(\.\/[^']+\.css)';/gm)].map((m) => m[1])];
const css = sheets.map((s) => `/* ${s} */\n${readFileSync(join(ROOT, 'src', s), 'utf8')}`).join('\n');
const extra = process.env.DR_PROBE_EXTRA_CSS || '';
const fonts = (readFileSync(join(ROOT, 'index.html'), 'utf8').match(/<link[^>]*fonts\.googleapis\.com\/css2[^>]*>/s) || [''])[0];

/* three across at 1440: the most that keeps a tile at GGW_DENSE_MIN_COL_PX, whatever pick is asked; two on a tablet */
const grid = (html, w) => `<div class="ggw-grid ggw-grid--cols${w > 1260 ? 3 : 2} ggw-grid--fit ggw-grid--all" style="--ggw-row-h:${ROW_H}px">${html.repeat(4)}</div>`;
const PLACE = {
  tv: grid, house: grid,
  'common watch': (html) => `<div class="cw-grid"><article class="cw-card">${html}</article></div>`,
  'sepa card': (html, w, style = '') => `<div style="max-width:620px"><article class="sepa-card" style="${style}">${html}<div class="probe-next">next</div></article></div>`,
};
const cases = SPOTS.flatMap(({ width, box }) => SURFACES.flatMap((surface) => STATES.flatMap((name) => THEMES.map((theme) => {
  const one = snap[surface][name];
  const html = !box ? PLACE[surface](one, width) : `<div style="width:${box}px">${surface === 'tv' || surface === 'house'
    ? `<div class="ggw-grid ggw-grid--cols1 ggw-grid--fit" style="--ggw-row-h:${ROW_H}px">${one}</div>` : surface === 'sepa card' ? PLACE[surface](one, width, 'padding:0;border:0') : one}</div>`;
  return { width, box, surface, name, theme, html };
}))));
const page = (c) => `<!doctype html><html lang="en" data-theme="${c.theme}"${c.name === 'off' ? ' data-daily-range="off"' : ''}><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">${fonts}
<style>${css}\n${extra}</style></head><body><main style="padding:8px">${c.html}</main></body></html>`;
const attr = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;');

/* Runs inside the PARENT page, once per iframe. */
function probe(frame, c) {
  const out = { fails: [] };
  const fail = (m) => { if (!out.fails.includes(m)) out.fails.push(m); };
  try {
    const doc = frame.contentDocument;
    const win = frame.contentWindow;
    const vw = win.innerWidth;
    out.page = doc.documentElement.scrollWidth;
    if (out.page > vw) fail(`page ${out.page} wider than viewport ${vw}`);
    const boxes = [...doc.querySelectorAll('.dr-readout, .dr-line')];
    out.lines = 0;
    out.type = 99;
    const printed = boxes.flatMap((b) => [...b.querySelectorAll('.dr-row .dr-part')]);
    if (c.name === 'no block') { if (boxes.length) fail('a line without a served block'); }
    else if (c.name === 'off') { if (printed.length) fail(`${printed.length} parts are printed while it is off`); }
    else if (!printed.length) fail('nothing is printed');
    const range = doc.createRange();
    const rects = (e) => { range.selectNodeContents(e); return [...range.getClientRects()].filter((r) => r.width > 0.5); };
    const says = (e) => e.textContent.trim().slice(0, 26);
    /* the words of `e` against the viewport and every box that clips them; a box that scrolls down only cuts sideways */
    const whole = (e, r, where) => {
      out.type = Math.min(out.type, parseFloat(win.getComputedStyle(e).fontSize));
      for (const x of r) {
        if (x.left < -0.5 || x.right > vw + 0.5) fail(`${where} "${says(e)}" leaves the viewport`);
        for (let p = e, scrolls = false; p && p !== doc.body; p = p.parentElement) {
          const s = win.getComputedStyle(p);
          if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
          const q = p.getBoundingClientRect();
          if (x.left < q.left - 0.75 || x.right > q.right + 0.75) fail(`${where} "${says(e)}" is cut sideways by .${p.className}`);
          if (s.overflowY === 'auto' && p.scrollHeight > p.clientHeight + 1) scrolls = true;
          if (!scrolls && (x.top < q.top - 0.75 || x.bottom > q.bottom + 0.75)) fail(`${where} "${says(e)}" is cut above or below by .${p.className}`);
        }
      }
    };
    const apart = (cells) => cells.forEach((a, i) => cells.slice(i + 1).forEach((z) => {
      if (a.e === z.e) return;
      const w = Math.min(a.x.right, z.x.right) - Math.max(a.x.left, z.x.left);
      const h = Math.min(a.x.bottom, z.x.bottom) - Math.max(a.x.top, z.x.top);
      if (w > 0.75 && h > 3) fail(`"${says(a.e)}" is over "${says(z.e)}"`);
    }));
    for (const b of boxes) {
      const cells = [...b.querySelectorAll('.dr-row .dr-part, .dr-row .dr-i')].map((e) => ({ e, r: rects(e) }));
      const tops = [];
      for (const { e, r } of cells) {
        if (!r.length) { fail(`"${says(e)}" has no size`); continue; }
        whole(e, r, 'line');
        for (const x of r) if (!tops.some((t) => Math.abs(t - x.bottom) < 6)) tops.push(x.bottom);
      }
      const above = b.classList.contains('dr-readout') ? [...b.parentElement.querySelectorAll('.tvc-readout-1, .tvc-readout-2')] : [];
      apart([...above.map((e) => ({ e, r: rects(e) })), ...cells].flatMap(({ e, r }) => r.map((x) => ({ e, x }))));
      out.lines = Math.max(out.lines, tops.length);
      if (tops.length > c.maxLines) fail(`it takes ${tops.length} lines, over ${c.maxLines}`);
      const more = b.querySelector('details');
      if (more) {
        more.open = true;
        const box = b.querySelector('.dr-fold');
        const end = [...box.querySelectorAll('p')].pop();
        for (const e of box.querySelectorAll('p')) whole(e, rects(e), 'fold');
        end.scrollIntoView({ block: 'nearest' });
        if (doc.documentElement.scrollWidth > vw) fail(`the open fold makes the page ${doc.documentElement.scrollWidth} wide`);
        for (let p = box; p && p !== doc.body; p = p.parentElement) {
          const s = win.getComputedStyle(p);
          const q = p.getBoundingClientRect();
          if (s.overflowY !== 'visible' && s.overflowY !== 'auto' && box.getBoundingClientRect().bottom > q.bottom + 0.75) fail(`the open fold runs out of .${p.className}`);
        }
        if (c.phone) for (const t of box.querySelectorAll('.dr-toggle')) { const r = t.getBoundingClientRect(); if (r.width < 40 || r.height < 40) fail(`a button is ${Math.round(r.width)} x ${Math.round(r.height)}`); }
        more.open = false;
      }
    }
    if (out.type < 10.5) fail(`text is ${out.type} px`);
    const sepa = doc.querySelector('.sepa-card-chart')?.getBoundingClientRect();
    if (sepa) for (const b of boxes) { const q = b.getBoundingClientRect(); const over = Math.min(q.bottom, sepa.bottom) - Math.max(q.top, sepa.top); if (over > 0.01) fail(`the line covers ${over.toFixed(1)} px of the SEPA chart`); }
    const next = doc.querySelector('.probe-next');
    if (sepa && next) {
      const under = () => next.getBoundingClientRect().top - doc.querySelector('.sepa-card-chart').getBoundingClientRect().bottom;
      out.under = under();
      for (const b of boxes) b.remove();
      if (Math.abs(under() - out.under) > 0.1) fail(`the card is ${(out.under - under()).toFixed(1)} px taller with the line`);
    }
    const tile = doc.querySelector('.ggw-tile');
    out.tile = tile ? Math.round(tile.getBoundingClientRect().width) : null;
    if (c.phone) {
      for (const t of doc.querySelectorAll('.dr-line > .dr-toggle')) {
        const r = t.getBoundingClientRect();
        if (r.width < 40 || r.height < 40) fail(`a button is ${Math.round(r.width)} x ${Math.round(r.height)}`);
      }
    }
  } catch (e) {
    fail(`probe threw: ${e && e.message}`);
  }
  return out;
}

const dir = mkdtempSync(join(tmpdir(), 'daily-range-probe-'));
const flags = ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--virtual-time-budget=20000'];
const parentPage = join(dir, 'probe.html');
const info = cases.map(({ width, name }) => ({ name, phone: width <= PHONE_MAX, maxLines: MAX_LINES[name] ?? 2 }));
writeFileSync(parentPage, `<!doctype html><html><head><meta charset="utf-8"><script>
${probe.toString()}
window.__info = ${JSON.stringify(info)};
window.__res = {};
window.__done = async (f, i) => {
  try { await f.contentDocument.fonts.ready; } catch (e) { /* measured with the fallback font */ }
  window.__res[i] = probe(f, window.__info[i]);
  document.getElementById('out').textContent = JSON.stringify(window.__res);
};
</script></head><body><pre id="out">{}</pre>
${cases.map((c, i) => `<iframe width="${c.width}" height="1000" style="border:0;display:block" srcdoc="${attr(page(c))}" onload="window.__done(this, ${i})"></iframe>`).join('\n')}
</body></html>`, 'utf8');
let dom;
try {
  dom = execFileSync(CHROME, [...flags, '--window-size=1600,1000', '--dump-dom', `file://${parentPage}`],
    { encoding: 'utf8', timeout: 540000, maxBuffer: 1024 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'] });
} catch (e) {
  console.error(`headless Chrome failed: ${e.message}`);
  process.exit(2);
}
const m = /<pre id="out">([\s\S]*?)<\/pre>/.exec(dom);
const unesc = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&');
const res = m ? JSON.parse(unesc(m[1])) : {};

/* the room under the SEPA chart: one height in every state while the line is on, less by the line when it is off */
cases.forEach((c, i) => {
  if (c.surface !== 'sepa card' || !res[i]) return;
  const same = cases.findIndex((x) => x.surface === c.surface && x.name === 'no block' && x.width === c.width && x.box === c.box && x.theme === c.theme);
  const d = (res[same]?.under ?? NaN) - res[i].under;
  if (c.name === 'off' ? !(d > 12) : !(Math.abs(d) <= 0.1)) res[i].fails.push(`${res[i].under} px under the chart, ${res[same]?.under} without a block`);
});

console.log('| viewport | box | surface | state | theme | page | tile px | lines | least type px | result |');
console.log('|---|---|---|---|---|---|---|---|---|---|');
let bad = 0;
cases.forEach((c, i) => {
  const r = res[i] || { fails: ['no result'] };
  if (r.fails.length) bad += 1;
  console.log(`| ${c.width} | ${c.box ?? 'page'} | ${c.surface} | ${c.name} | ${c.theme} | ${[r.page, r.tile, r.lines, r.type === 99 ? null : r.type].map((v) => v ?? '–').join(' | ')} | ${r.fails.length ? 'FAIL' : 'PASS'} |`);
  for (const f of r.fails) console.log(`    ✗ ${f}`);
});
const shots = process.env.DR_PROBE_SHOTS;
if (shots) {
  for (const c of cases.filter((x) => x.theme === 'dark' && ['values', 'notes'].includes(x.name))) {
    const f = join(dir, 'shot.html');
    writeFileSync(f, `<!doctype html><body style="margin:0"><iframe width="${c.width}" height="560" style="border:0;display:block" srcdoc="${attr(page(c))}"></iframe>`, 'utf8');
    execFileSync(CHROME, [...flags, `--window-size=${Math.max(c.width, 500)},560`,
      `--screenshot=${join(shots, `dr_${c.width}_${c.box ?? 'page'}_${c.theme}_${c.surface}_${c.name}.png`.replace(/ /g, '_'))}`, `file://${f}`], { timeout: 60000, stdio: 'ignore' });
  }
}

if (bad) { console.error(`\n${bad} of ${cases.length} FAILED`); process.exit(1); }
console.log(`\nall ${cases.length} passed`);
