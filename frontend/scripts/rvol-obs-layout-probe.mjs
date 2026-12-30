#!/usr/bin/env node
/* Relative-volume columns — the real-browser layout check (spec_rvol A3, 2026-12-30; pattern: bonde-layout-probe.mjs).
 *
 * jsdom lays nothing out. This renders the snapshots written by RvolObs.layout.test.tsx (RVOL_LAYOUT_SNAPSHOT=<prefix>)
 * with the app's own stylesheets inside `.app > main.main > .cm-page`, in headless Chrome, at each width, dark and light,
 * with every fold open:
 *   P1 the page is not wider than the screen
 *   P2 each table sits in its own box, the box fits the page, and a wider table scrolls inside it to its last column
 *   P3 the crossed line and the notes stay inside the screen (long lists wrap)
 *   P4 every text of our cells and headers is inside its own cell; no two header texts overlap
 *   P5 no text of ours under 12px
 *   P6 contrast of our text against the painted background is 4.5:1 or more
 *   P7 every crossed name is a link the Tab key reaches
 *
 * Usage: node scripts/rvol-obs-layout-probe.mjs <snap.html> [<snap2.html> …]
 * Env: CHROME=<binary>; RVOL_PROBE_EXTRA_CSS='<rules>' appended after the app's sheets (mutation checks).
 * Exit 1 on any FAIL, 2 on a harness error. No network. */
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const WIDTHS = [375, 430, 768, 1280];
const THEMES = ['dark', 'light'];
const MIN_FONT = 12;
const MIN_CONTRAST = 4.5;
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const snaps = process.argv.slice(2);
if (!snaps.length) {
  console.error('usage: node scripts/rvol-obs-layout-probe.mjs <snap.html> [<snap2.html> …]');
  process.exit(2);
}

/* main.tsx's sheets in its own order, then the sheets the drawn components import themselves. */
const importsOf = (file, re) => [...readFileSync(join(ROOT, 'src', file), 'utf8').matchAll(re)].map((m) => m[1]);
const sheets = [...importsOf('main.tsx', /^import\s+'\.\/([^']+\.css)';/gm)];
for (const c of ['AnalystTargetChip', 'BnfDipTab', 'OversoldTab', 'ExplosiveGrowth', 'RvolObsCells']) {
  for (const s of importsOf(`components/${c}.tsx`, /^import\s+'\.\.\/([^']+\.css)';/gm)) if (!sheets.includes(s)) sheets.push(s);
}
if (!sheets.includes('styles/rvolObs.css')) { console.error('styles/rvolObs.css is not imported'); process.exit(2); }
const css = sheets.map((s) => `/* ${s} */\n${readFileSync(join(ROOT, 'src', s), 'utf8')}`).join('\n');
const extra = process.env.RVOL_PROBE_EXTRA_CSS || '';

/* Runs in the parent page, once per width and theme. */
function probe(frame, width, theme, MIN_FONT_, MIN_CONTRAST_) {
  const out = { width, theme, fails: [], minFont: null, minContrast: null, page: 0, tables: 0, scrolls: 0, crossedLines: 0 };
  const fail = (m) => { if (out.fails.length < 20) out.fails.push(m); };
  const doc = frame.contentDocument;
  const win = frame.contentWindow;
  const R = (e) => e.getBoundingClientRect();
  const cut = (s) => s.replace(/\s+/g, ' ').trim().slice(0, 48);
  for (const d of doc.querySelectorAll('details')) d.open = true;
  void doc.body.offsetHeight;
  const rng = doc.createRange();
  const texts = (el) => {
    const w = doc.createTreeWalker(el, 4);
    const a = [];
    for (let t = w.nextNode(); t; t = w.nextNode()) if (t.textContent.trim() && !t.parentElement.closest('.sr-only')) a.push(t);
    return a;
  };
  const rects = (t) => { rng.selectNodeContents(t); return [...rng.getClientRects()].filter((r) => r.width > 0 && r.height > 0); };
  const rgba = (c) => { const m = /rgba?\(([^)]+)\)/.exec(c); if (!m) return null; const p = m[1].split(/[\s,/]+/).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const bgOf = (el) => { for (let e = el; e; e = e.parentElement) { const c = rgba(win.getComputedStyle(e).backgroundColor); if (c && c[3] >= 1) return c; } return [255, 255, 255, 1]; };
  const lum = (c) => { const f = (v) => { const x = v / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };

  out.page = doc.documentElement.scrollWidth;
  if (out.page > win.innerWidth) fail(`P1 page ${out.page} wider than ${win.innerWidth}`);
  const bodyW = doc.body.scrollWidth;
  if (bodyW > win.innerWidth) fail(`P1 body ${bodyW} wider than ${win.innerWidth}`);

  for (const table of doc.querySelectorAll('table')) {
    out.tables += 1;
    const box = table.parentElement;
    const b = R(box);
    if (b.left < -1 || b.right > win.innerWidth + 1) fail(`P2 table box [${Math.round(b.left)}, ${Math.round(b.right)}] leaves the ${win.innerWidth}px screen`);
    if (box.scrollWidth > box.clientWidth + 1) {
      out.scrolls += 1;
      if (!/auto|scroll/.test(win.getComputedStyle(box).overflowX)) fail('P2 a wide table does not scroll in its box');
      box.scrollLeft = box.scrollWidth;
      const last = R(table.querySelector('thead th:last-child'));
      if (last.right > R(box).right + 1) fail('P2 the last column cannot be reached');
      box.scrollLeft = 0;
    }
    const heads = [...table.querySelectorAll('thead th')].map((h) => texts(h).flatMap(rects));
    heads.forEach((a, i) => heads.slice(i + 1).forEach((c) => {
      if (a.some((x) => c.some((y) => Math.min(x.right, y.right) - Math.max(x.left, y.left) > 0.5
        && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 0.5))) fail(`P4 header ${i + 1} overlaps another`);
    }));
  }
  if (!out.tables) fail('no table in the snapshot');

  const ours = [...doc.querySelectorAll('.rvo-cell, .rvo-h, .rvo-line, .rvo-fold-line')];
  if (!ours.length) fail('none of our elements in the snapshot');
  for (const el of ours) {
    const inCell = el.matches('.rvo-cell, .rvo-h');
    const c = R(el);
    for (const t of texts(el)) {
      const cs = win.getComputedStyle(t.parentElement);
      const px = parseFloat(cs.fontSize);
      out.minFont = out.minFont === null ? px : Math.min(out.minFont, px);
      if (px < MIN_FONT_) fail(`P5 ${px}px "${cut(t.textContent)}"`);
      const fg = lum(rgba(cs.color));
      const bg = lum(bgOf(t.parentElement));
      const ratio = (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05);
      out.minContrast = out.minContrast === null ? ratio : Math.min(out.minContrast, ratio);
      if (ratio < MIN_CONTRAST_) fail(`P6 ${ratio.toFixed(2)}:1 "${cut(t.textContent)}"`);
      for (const r of rects(t)) {
        if (inCell && (r.left < c.left - 1 || r.right > c.right + 1 || r.top < c.top - 1 || r.bottom > c.bottom + 1)) fail(`P4 "${cut(t.textContent)}" leaves its cell`);
        if (!inCell && (r.left < -1 || r.right > win.innerWidth + 1)) fail(`P3 "${cut(t.textContent)}" leaves the screen`);
      }
    }
  }
  for (const line of doc.querySelectorAll('.rvo-crossed')) {
    out.crossedLines += 1;
    const links = [...line.querySelectorAll('a')];
    if (!links.length) fail('P7 a crossed line without links');
    for (const a of links) if (a.tabIndex < 0 || !a.getAttribute('href')) fail(`P7 ${a.textContent} is not reachable with Tab`);
  }
  if (!out.crossedLines) fail('no crossed line in the snapshot');
  return out;
}

const attr = (s) => JSON.stringify(s).replace(/<\//g, '<\\/');
let failed = 0;
for (const snapPath of snaps) {
  const child = (theme) => `<!doctype html><html lang="en" data-theme="${theme}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><style>${css}\n${extra}</style></head><body>
<div class="app"><main class="main"><div class="cm-page">${readFileSync(snapPath, 'utf8')}</div></main></div></body></html>`;
  const page = `<!doctype html><html><head><meta charset="utf-8"><script>
${probe.toString()}
const CHILD = ${attr(Object.fromEntries(THEMES.map((t) => [t, child(t)])))};
const RUNS = ${JSON.stringify(THEMES.flatMap((t) => WIDTHS.map((w) => [t, w])))};
const res = [];
function next() {
  if (res.length === RUNS.length) {
    document.getElementById('out').textContent = JSON.stringify(res);
    document.getElementById('state').textContent = 'DONE';
    return;
  }
  const [theme, w] = RUNS[res.length];
  const f = document.createElement('iframe');
  f.width = String(w); f.height = '1000'; f.style.border = '0'; f.style.display = 'block';
  f.onload = () => {
    try { res.push(probe(f, w, theme, ${MIN_FONT}, ${MIN_CONTRAST})); } catch (e) { res.push({ width: w, theme, err: String(e && e.message), fails: [] }); }
    f.remove();
    setTimeout(next, 0);
  };
  f.srcdoc = CHILD[theme];
  document.body.appendChild(f);
}
window.addEventListener('load', next);
</script></head><body><pre id="state">RUNNING</pre><pre id="out">[]</pre></body></html>`;
  const file = join(mkdtempSync(join(tmpdir(), 'rvol-probe-')), 'probe.html');
  writeFileSync(file, page, 'utf8');
  let dom;
  try {
    dom = execFileSync(CHROME, ['--headless=new', '--disable-gpu', '--hide-scrollbars=false', '--window-size=1600,1000',
      '--virtual-time-budget=120000', '--dump-dom', `file://${file}`],
    { encoding: 'utf8', timeout: 180000, maxBuffer: 256 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'] });
  } catch (e) {
    console.error(`headless Chrome failed on ${snapPath}: ${e.message}`);
    process.exit(2);
  }
  const m = /<pre id="out">([\s\S]*?)<\/pre>/.exec(dom);
  if (!dom.includes('<pre id="state">DONE</pre>') || !m) { console.error(`${snapPath}: the probe did not finish`); process.exit(2); }
  const res = JSON.parse(m[1].replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&'));
  console.log(`\n### ${basename(snapPath)}`);
  console.log('| theme | width | page | tables / scrolling | crossed lines | smallest text | lowest contrast | result |');
  console.log('|---|---|---|---|---|---|---|---|');
  for (const r of res) {
    if (r.err) { console.error(`probe threw: ${r.err}`); process.exit(2); }
    if (r.fails.length) failed += 1;
    console.log(`| ${r.theme} | ${r.width} | ${r.page} | ${r.tables} / ${r.scrolls} | ${r.crossedLines} | ${r.minFont}px | ${r.minContrast?.toFixed(2)} | ${r.fails.length ? 'FAIL' : 'PASS'} |`);
    for (const f of r.fails) console.log(`    x ${f}`);
  }
}
if (failed) { console.error(`\n${failed} run(s) FAILED`); process.exit(1); }
console.log('\nall widths and themes passed');
