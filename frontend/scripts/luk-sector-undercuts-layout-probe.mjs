#!/usr/bin/env node
/* 🥇 Luk · ⤵️ Undercut subtab: the real-browser check (2026-12-30, undercut tab spec U3). Copied from the strip's probe.
 *
 * jsdom lays nothing out, so this renders snapshots of the REAL component (written by LukSectorUndercuts.test.tsx under
 * LUK_SECTOR_UC_SNAPSHOT=<file>: both lists with everything open, a wide case with the longest words, and each short state)
 * with the app's stylesheets in headless Chrome, one same-origin iframe per width, light and dark.
 *
 * Asserts, per width:
 *   - the page is not wider than the viewport, and no text or control leaves the subtab sideways;
 *   - the row list needs no sideways scroll at these widths, and from 1024 px the header stands over its own columns;
 *   - no two pieces of text overlap, and no control is covered;
 *   - all text ≥ 12 px;
 *   - at ≤ 640 px every ticker, link, button and fold line is at least 40 px high, and every ticker and button 40 px wide.
 *
 * Usage: node scripts/luk-sector-undercuts-layout-probe.mjs <snapshot.json>
 * Exits 1 on any failure. CHROME=<path> overrides the binary. LSU_PROBE_EXTRA_CSS='<rules>' appends CSS after the app's:
 * the mutations `.lsu-row *{white-space:nowrap!important}`, `.lsu-chip{font-size:11px!important}` and
 * `.lsu-btn{min-height:0!important}` must each FAIL. LSU_PROBE_SHOTS=<dir> also writes one PNG per case. WebKit is NOT checked. */
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const WIDTHS = [1440, 1024, 768, 430, 375];
const PHONE_MAX = 640;                                          // = the subtab's own phone rule (lukSectorUndercuts.css)
const HEIGHT = 30000;                                           // tall enough to lay the open strip out with no scroll
const THEMES = ['dark', 'light'];
const CASES = ['ok', 'wide', 'lagging', 'warming', 'unavailable', 'off', 'failed'];
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

const snapPath = process.argv[2];
if (!snapPath) {
  console.error('usage: node scripts/luk-sector-undercuts-layout-probe.mjs <snapshot.json>');
  process.exit(2);
}
const snap = JSON.parse(readFileSync(snapPath, 'utf8'));
const absent = CASES.filter((n) => !snap[n]);
if (absent.length) {
  console.error(`the snapshot lacks: ${absent.join(', ')}`);
  process.exit(1);
}

/* The component's own sheets first: a rule that only wins by coming last would win here and lose in the app. */
const main = readFileSync(join(ROOT, 'src/main.tsx'), 'utf8');
const appSheets = [...main.matchAll(/^import\s+'(\.\/[^']+\.css)';/gm)].map((m) => m[1]);
if (!appSheets.length) {
  console.error('no stylesheet imports found in src/main.tsx');
  process.exit(2);
}
const sheets = ['./styles/symbolLink.css', './styles/expandButton.css', './styles/lukSectorUndercuts.css', ...appSheets];
const css = sheets.map((s) => `/* ${s} */\n${readFileSync(join(ROOT, 'src', s), 'utf8')}`).join('\n');
const extra = process.env.LSU_PROBE_EXTRA_CSS || '';

const cases = WIDTHS.flatMap((width) => CASES.flatMap((name) => THEMES.map((theme) => ({ width, name, theme }))));
const page = (c) => `<!doctype html><html lang="en" data-theme="${c.theme}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><style>${css}\n${extra}</style></head>
<body><main class="main"><div class="luk-board">${snap[c.name]}</div></main></body></html>`;
const attr = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;');

/* Runs inside the PARENT page, once per iframe. */
function probe(frame, phone, name) {
  const out = { fails: [] };
  const fail = (m) => { if (out.fails.length < 12) out.fails.push(m); };
  try {
    const doc = frame.contentDocument;
    const win = frame.contentWindow;
    const vw = win.innerWidth;
    const says = (e) => (e.textContent || '').trim().slice(0, 32);
    out.page = doc.documentElement.scrollWidth;
    if (out.page > vw) fail(`page ${out.page} wider than viewport ${vw}`);
    const board = doc.querySelector('.luk-board');
    const box = (doc.querySelector('.lsu') || board).getBoundingClientRect();
    if (box.right > vw + 0.5 || box.left < -0.5) fail(`the subtab runs ${Math.round(box.left)}..${Math.round(box.right)} in ${vw}`);
    out.high = Math.round(box.height);
    if (box.bottom > win.innerHeight) fail(`the subtab is ${out.high} px high, past the probe's own frame`);

    const hiddenText = (e) => { for (let x = e; x && x !== board; x = x.parentElement) if (win.getComputedStyle(x).clipPath !== 'none') return true; return false; };
    for (const s of doc.querySelectorAll('.lsu-scroll')) {
      if (s.scrollWidth > s.clientWidth + 1) fail(`the row list is ${s.scrollWidth} px wide in ${s.clientWidth}`);
      const head = [...s.querySelectorAll('.lsu-head > span')].filter((e) => e.getClientRects().length);
      if (head.length !== (vw >= 1024 ? 9 : 0)) fail(`the header shows ${head.length} columns`);
      const row = head.length ? s.querySelector('.lsu-row:not([data-aplus]) > .lsu-grid') : null;
      if (row && row.children.length === 9) {
        [...row.children].forEach((c, i) => {
          if (Math.abs(c.getBoundingClientRect().left - head[i].getBoundingClientRect().left) > 1) fail(`column ${i + 1} is not under its header`);
        });
        out.aligned = (out.aligned || 0) + 1;
      }
    }
    if (name === 'wide' && vw >= 1024 && !out.aligned) fail('no row was checked against the header');

    const range = doc.createRange();
    const walk = doc.createTreeWalker(board, win.NodeFilter.SHOW_TEXT);
    const bits = [];
    out.type = 99;
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      if (!t.nodeValue.trim()) continue;
      if (hiddenText(t.parentElement)) continue;                    // for screen readers only: it is never painted
      range.selectNodeContents(t);
      const rects = [...range.getClientRects()].filter((r) => r.width > 0.5 && r.height > 0.5);
      if (!rects.length) continue;
      const px = parseFloat(win.getComputedStyle(t.parentElement).fontSize);
      out.type = Math.min(out.type, px);
      if (px < 12) fail(`"${t.nodeValue.trim().slice(0, 24)}" is ${px} px`);
      for (const r of rects) {
        if (r.right > box.right + 0.5 || r.left < box.left - 0.5) fail(`"${t.nodeValue.trim().slice(0, 24)}" leaves the subtab: ${Math.round(r.left)}..${Math.round(r.right)}`);
        bits.push({ t, r });
      }
    }
    out.texts = bits.length;
    if (!bits.length) fail('no text drawn');
    bits.sort((a, b) => a.r.top - b.r.top);
    for (let i = 0; i < bits.length; i += 1) {
      for (let j = i + 1; j < bits.length && bits[j].r.top < bits[i].r.bottom; j += 1) {
        const a = bits[i]; const b = bits[j];
        if (a.t === b.t) continue;
        const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
        const h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
        if (w > 1 && h > 2) fail(`"${a.t.nodeValue.trim().slice(0, 24)}" overlaps "${b.t.nodeValue.trim().slice(0, 24)}"`);
      }
    }

    const taps = [...board.querySelectorAll('a, button, summary')].filter((e) => e.getClientRects().length);
    out.taps = taps.length;
    if (['ok', 'lagging', 'wide'].includes(name) && taps.length < 12) fail(`only ${taps.length} controls: the subtab is not open`);
    for (const e of taps) {
      const r = e.getBoundingClientRect();
      if (phone && r.height < 39.9) fail(`"${says(e)}" is ${r.height.toFixed(1)} px high`);
      if (phone && r.width < 39.9) fail(`"${says(e)}" is ${r.width.toFixed(1)} px wide`);
      const top = doc.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (!top || !(e.contains(top) || top.contains(e))) fail(`"${says(e)}" is covered`);
    }
  } catch (e) {
    fail(`probe threw: ${e && e.message}`);
  }
  return out;
}

const dir = mkdtempSync(join(tmpdir(), 'lsu-probe-'));
const flags = ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--virtual-time-budget=20000'];
const parentPage = join(dir, 'probe.html');
writeFileSync(parentPage, `<!doctype html><html><head><meta charset="utf-8"><script>
${probe.toString()}
window.__res = {};
window.__done = (f, i, phone, name) => {
  window.__res[i] = probe(f, phone, name);
  document.getElementById('out').textContent = JSON.stringify(window.__res);
};
</script></head><body><pre id="out">{}</pre>
${cases.map((c, i) => `<iframe width="${c.width}" height="${HEIGHT}" style="border:0;display:block" srcdoc="${attr(page(c))}" onload="window.__done(this, ${i}, ${c.width <= PHONE_MAX}, '${c.name}')"></iframe>`).join('\n')}
</body></html>`, 'utf8');
let dom;
try {
  dom = execFileSync(CHROME, [...flags, '--window-size=1600,1000', '--dump-dom', `file://${parentPage}`],
    { encoding: 'utf8', timeout: 180000, maxBuffer: 512 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'] });
} catch (e) {
  console.error(`headless Chrome failed: ${e.message}`);
  process.exit(2);
}
const m = /<pre id="out">([\s\S]*?)<\/pre>/.exec(dom);
const unesc = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&');
const res = m ? JSON.parse(unesc(m[1])) : {};

const shots = process.env.LSU_PROBE_SHOTS;
if (shots) {
  // Chrome's own window stops at 500 px, so each width is an iframe here too.
  cases.forEach((c, i) => {
    if (![1440, 768, 375].includes(c.width)) return;
    const high = Math.min(Math.max((res[i]?.high || 200) + 60, 160), 4000);
    const f = join(dir, 'shot.html');
    writeFileSync(f, `<!doctype html><body style="margin:0"><iframe width="${c.width}" height="${high}" style="border:0;display:block" srcdoc="${attr(page(c))}"></iframe>`, 'utf8');
    execFileSync(CHROME, [...flags, `--window-size=${Math.max(c.width, 500)},${high}`, `--screenshot=${join(shots, `lsu_${c.width}_${c.theme}_${c.name}.png`)}`, `file://${f}`],
      { timeout: 60000, stdio: 'ignore' });
  });
}

console.log(`stylesheets: ${sheets.join(', ')}`);
console.log('| viewport | case | theme | page | subtab high | texts | controls | least type px | result |');
console.log('|---|---|---|---|---|---|---|---|---|');
let bad = 0;
cases.forEach((c, i) => {
  const r = res[i] || { fails: ['no result'] };
  if (r.fails.length) bad += 1;
  console.log(`| ${c.width} | ${c.name} | ${c.theme} | ${[r.page, r.high, r.texts, r.taps, r.type].map((v) => v ?? '–').join(' | ')} | ${r.fails.length ? 'FAIL' : 'PASS'} |`);
  for (const f of r.fails) console.log(`    ✗ ${f}`);
});
if (bad) { console.error(`\n${bad} of ${cases.length} FAILED`); process.exit(1); }
console.log(`\nall ${cases.length} passed`);
