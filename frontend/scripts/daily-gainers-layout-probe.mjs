#!/usr/bin/env node
/* Daily Gainers · previous session: the real-browser layout check (2026-12-29; the pattern of bonde-layout-probe.mjs).
 *
 * Renders the snapshots written by src/components/DailyGainers.layout.test.tsx with the app's own stylesheets (main.tsx's, then
 * every sheet the Watch List's components import, in import order) in headless Chrome, at 1440, 768 and 375 px, dark and light,
 * for four states: closed, open, one row expanded, and that row on Daily with every fold open. The phone snapshots (drawn with
 * the phone chart sizes) are used at 375. Inside `.dg`:
 *   C1  the page is no wider than the viewport, and nothing in the section sticks out of it
 *   C2  no two pieces of text overlap (chart drawings left out)
 *   C3  at 375 every button and link is at least 40 x 40 px
 *   C4  no text under 12 px (chart drawings left out: they are the Watch's own, scaled with the chart)
 *   C5  the state is the one it claims, and the section's text is painted
 *
 * Usage: DG_LAYOUT_SNAPSHOT=/tmp/dg npx vitest run src/components/DailyGainers.layout.test.tsx
 *        node scripts/daily-gainers-layout-probe.mjs /tmp/dg
 * Env: CHROME=<binary>; DG_PROBE_EXTRA_CSS='<rules>' (mutation checks); DG_PROBE_PAGES=<dir> also writes each page as HTML.
 * Exit 1 on any FAIL, 2 on a harness error. docs/common_watch/daily_gainers_2026_12_29.md */
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const STATES = ['closed', 'open', 'expanded', 'all-open'];
const prefix = process.argv[2];
if (!prefix) { console.error('usage: node scripts/daily-gainers-layout-probe.mjs <snapshot prefix>'); process.exit(2); }

/* The sheets, parsed and never listed: main.tsx's own, then a walk of the Watch List's imports. */
const main = readFileSync(join(SRC, 'main.tsx'), 'utf8');
const sheets = [...main.matchAll(/^import\s+'(\.\/[^']+\.css)';/gm)].map((m) => join(SRC, m[1]));
const seen = new Set();
(function walk(file) {
  if (seen.has(file)) return;
  seen.add(file);
  for (const m of readFileSync(file, 'utf8').matchAll(/^import\s+(?!type\b)(?:[^'";]*?\sfrom\s+)?'(\.[^']+)';/gm)) {
    const at = resolve(dirname(file), m[1]);
    if (at.endsWith('.css')) { if (!sheets.includes(at)) sheets.push(at); continue; }
    const next = [`${at}.tsx`, `${at}.ts`, join(at, 'index.ts')].find((x) => existsSync(x));
    if (next) walk(next);
  }
})(join(SRC, 'components/CommonWatchGate.tsx'));
if (!sheets.some((s) => s.endsWith('dailyGainers.css'))) { console.error('dailyGainers.css is not imported by the Watch List'); process.exit(2); }
const css = [...sheets.map((s) => readFileSync(s, 'utf8')), process.env.DG_PROBE_EXTRA_CSS || ''].join('\n');

/* Runs in the parent page, once per iframe. Plain data out. */
function probe(frame, state, width) {
  const doc = frame.contentDocument, win = frame.contentWindow, fails = [];
  const fail = (m) => { if (fails.length < 12) fails.push(m); };
  const R = (e) => e.getBoundingClientRect();
  const say = (s) => s.replace(/\s+/g, ' ').trim().slice(0, 44);
  const root = doc.querySelector('.dg');
  if (!root) return { fails: ['C5 no .dg section'] };
  const page = Math.max(doc.documentElement.scrollWidth, doc.body.scrollWidth);
  if (page > win.innerWidth) fail(`C1 page ${page} wider than ${win.innerWidth}`);
  const box = R(root);
  for (const e of root.querySelectorAll('*')) {
    if (e.closest('svg') && e.tagName.toLowerCase() !== 'svg') continue;
    const r = R(e);
    if (r.width && (r.right > box.right + 1 || r.left < box.left - 1)) fail(`C1 <${e.tagName.toLowerCase()} class="${e.getAttribute('class') || ''}"> [${Math.round(r.left)}, ${Math.round(r.right)}] outside [${Math.round(box.left)}, ${Math.round(box.right)}]`);
    if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth && win.getComputedStyle(e).overflowX !== 'visible') fail(`C1 "${say(e.textContent)}" is cut or scrolls`);
  }
  const texts = [], w = doc.createTreeWalker(root, 4), rng = doc.createRange();
  let min = Infinity;
  for (let t = w.nextNode(); t; t = w.nextNode()) {
    if (!t.textContent.trim() || t.parentElement.closest('svg, [hidden]')) continue;
    rng.selectNodeContents(t);
    const rs = [...rng.getClientRects()].filter((r) => r.width > 0 && r.height > 0);
    if (!rs.length) { fail(`C5 "${say(t.textContent)}" is not painted`); continue; }
    const px = parseFloat(win.getComputedStyle(t.parentElement).fontSize);
    min = Math.min(min, px);
    if (px < 12) fail(`C4 "${say(t.textContent)}" is ${px}px`);
    texts.push({ s: say(t.textContent), rs });
  }
  for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
    if (texts[i].rs.some((a) => texts[j].rs.some((b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 4))) fail(`C2 "${texts[i].s}" overlaps "${texts[j].s}"`);
  }
  let taps = 0;
  for (const e of root.querySelectorAll('button, a')) {
    const r = R(e);
    if (!r.width) continue;
    taps += 1;
    if (width <= 375 && (r.height < 39.5 || r.width < 39.5)) fail(`C3 "${say(e.textContent)}" is ${Math.round(r.width)} x ${Math.round(r.height)}`);
  }
  const has = (s) => !!root.querySelector(s);
  const want = { closed: [false, false], open: [true, false], expanded: [true, true], 'all-open': [true, true] }[state];
  if (has('.dg-body') !== want[0] || has('.dg-panel') !== want[1]) fail(`C5 the page is not "${state}"`);
  return { fails, page, texts: texts.length, taps, min, height: Math.round(box.height), scheme: win.getComputedStyle(doc.documentElement).colorScheme };
}

const runs = [];
for (const width of [1440, 768, 375]) for (const theme of ['dark', 'light']) for (const state of STATES) {
  const html = `<!doctype html><html data-theme="${theme}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>${css}</style></head><body><div class="app"><main class="main"><div class="cm-page">${readFileSync(`${prefix}-${width === 375 ? 'phone' : 'desk'}-${state}.html`, 'utf8')}</div></main></div></body></html>`;
  if (process.env.DG_PROBE_PAGES) writeFileSync(join(process.env.DG_PROBE_PAGES, `${width}-${theme}-${state}.html`), html, 'utf8');
  runs.push({ width, theme, state, html });
}
const parent = `<!doctype html><html><head><meta charset="utf-8"><script>
${probe.toString()}
const RUNS = ${JSON.stringify(runs).replace(/<\//g, '<\\/')};
const res = [];
function next() {
  const r = RUNS[res.length];
  if (!r) { document.getElementById('out').textContent = JSON.stringify(res); document.getElementById('state').textContent = 'DONE'; return; }
  const f = document.createElement('iframe');
  f.width = String(r.width); f.height = '1200'; f.style.border = '0'; f.style.display = 'block';
  f.onload = () => {
    try { res.push(probe(f, r.state, r.width)); } catch (e) { res.push({ err: String(e && e.message), fails: [] }); }
    f.remove(); setTimeout(next, 0);
  };
  f.srcdoc = r.html;
  document.body.appendChild(f);
}
window.addEventListener('load', next);
</script></head><body><pre id="state">RUNNING</pre><pre id="out">[]</pre></body></html>`;
const file = join(mkdtempSync(join(tmpdir(), 'dg-probe-')), 'probe.html');
writeFileSync(file, parent, 'utf8');
let dom;
try {
  dom = execFileSync(CHROME, ['--headless=new', '--disable-gpu', '--window-size=1600,1000', '--virtual-time-budget=600000', '--dump-dom', `file://${file}`],
    { encoding: 'utf8', timeout: 600000, maxBuffer: 1024 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'] });
} catch (e) { console.error(`headless Chrome failed: ${e.message}`); process.exit(2); }
const pre = (k) => new RegExp(`<pre id="${k}">([\\s\\S]*?)</pre>`).exec(dom)?.[1] ?? '';
const res = JSON.parse(pre('out').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&') || '[]');
if (pre('state') !== 'DONE' || res.length !== runs.length || res.some((r) => r.err)) {
  console.error(`harness: ${res.length} of ${runs.length} runs answered. ${res.find((r) => r.err)?.err ?? ''}`);
  process.exit(2);
}
let bad = 0;
runs.forEach((r, i) => {
  const o = res[i];
  if (o.scheme && o.scheme !== r.theme) o.fails.push(`C5 theme is ${o.scheme}`);
  if (o.fails.length) bad += 1;
  console.log(`${o.fails.length ? 'FAIL' : 'PASS'}  ${r.width} ${r.theme} ${r.state}: page ${o.page}, ${o.texts} texts, ${o.taps} controls, smallest text ${o.min}px, section ${o.height}px`);
  for (const f of o.fails) console.log(`      ${f}`);
});
console.log(bad ? `\n${bad} of ${runs.length} runs FAILED` : `\nall ${runs.length} runs passed`);
process.exit(bad ? 1 : 0);
