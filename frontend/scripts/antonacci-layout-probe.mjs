#!/usr/bin/env node
/* The Antonacci tab in a real browser (spec antonacci-dash rev 2 §10, 2026-12-29).
 *
 * Ajay 2026-12-29: "Its hard to comprehend what to read and what to expect... no color which is good which is bad." jsdom
 * lays nothing out, so this draws the HTML written by AntonacciTab.layoutSnapshot.test.tsx (the real components on made-up
 * replies) with the app's own stylesheets in headless Chrome: one same-origin iframe per case, a true viewport, dark and
 * light. No server and no live api.
 *
 * Fails (exit 1) when, at any width or theme:
 *   - the page, an element or a text runs past the right edge of the view or of its own card, row or cell, outside a box that scrolls sideways by design;
 *   - the Top 10 table scrolls sideways at 1100 or 1280, or is not drawn there;
 *   - a text outside EXEMPT is under 12 px, or under 4.5:1 after tints and opacity are blended;
 *   - a Top 10 toggle or sort button is under 40 x 40 px in the card layout;
 *   - at 375 the status cards end below 667 px (page part only: the app header is not drawn, so the number is printed);
 *   - an EXEMPT selector hits nothing in any case, or a new `ant-` class with text sits inside an exempt part.
 *
 * Usage: node scripts/antonacci-layout-probe.mjs <snapshot.json>
 *   ANT_PROBE_LABEL=before   leaves the three antonacci sheets out and only takes pictures (default: after)
 *   ANT_PROBE_SHOTS=<dir>    full-height PNGs: 375, 768, 1280 x dark, light x SHOT_CASES
 *   ANT_PROBE_EXTRA_CSS='<rules>'   appended after the app's CSS. Each of these must FAIL:
 *       .ant-status{grid-template-columns:repeat(3,400px)!important}   .ant-pill{font-size:9px!important}   .ant-pill{color:var(--ant-tone)!important}
 *   CHROME=<path>            overrides the binary. WebKit is NOT checked: no WebKit engine on this Mac. */
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const WIDTHS = [375, 430, 768, 1099, 1100, 1280];
const THEMES = ['dark', 'light'];
const SHOT_WIDTHS = [375, 768, 1280];
const SHOT_CASES = ['live_shape', 'open', 'qualified', 'building', 'splits_not_read', 'none_left', 'error', 'loading', 'saved_reply'];
const OWN_SHEETS = ['./styles/antonacci.css', './styles/antonacciPage.css', './styles/antonacciLists.css'];
/* Parts this work does not touch. Exempt from the size and contrast checks only, never from overflow. */
const EXEMPT = ['.ant-view figure', '[data-testid^="ant-tabs-"]', '[data-testid^="ant-drawer-"]', '[data-testid^="ant-timing-"]',
  '[data-testid^="ant-fund-chart-"], [data-testid^="ant-stock-chart-"]', '[data-testid="ant-also"]', '[data-testid="ant-universe"]', 'svg'];
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const LABEL = process.env.ANT_PROBE_LABEL || 'after';
const BEFORE = LABEL === 'before';

const snapPath = process.argv[2];
if (!snapPath || !['before', 'after'].includes(LABEL)) {
  console.error('usage: [ANT_PROBE_LABEL=before|after] node scripts/antonacci-layout-probe.mjs <snapshot.json>');
  process.exit(2);
}
const snap = JSON.parse(readFileSync(snapPath, 'utf8')).widths || {};
const absent = WIDTHS.flatMap((w) => ['live_shape', 'open', 'qualified', 'timing', 'building'].filter((n) => !snap[w]?.[n]).map((n) => `${w} "${n}"`));
if (absent.length) {
  console.error(`the snapshot lacks: ${absent.join(', ')}`);
  process.exit(1);
}

/* The tab's own sheets FIRST: a component's import is bundled before main.tsx's, so a rule that only wins by coming last
 * would win here and lose in the app. */
const main = readFileSync(join(ROOT, 'src/main.tsx'), 'utf8');
const appSheets = [...main.matchAll(/^import\s+'(\.\/[^']+\.css)';/gm)].map((m) => m[1]);
if (!appSheets.length) {
  console.error('no stylesheet imports found in src/main.tsx');
  process.exit(2);
}
/* The sheets the page's other components import themselves (the EMA chips, the ticker links): read off the import graph. */
const treeSheets = [];
const walked = new Set();
const walkImports = (file) => {
  if (walked.has(file)) return;
  walked.add(file);
  for (const m of readFileSync(file, 'utf8').matchAll(/^(?:import|export)\s+(?!type\b)(?:[^'";]*?\sfrom\s+)?'(\.[^']+)';/gm)) {
    const to = join(dirname(file), m[1]);
    if (to.endsWith('.css')) { treeSheets.push(`./${relative(join(ROOT, 'src'), to)}`); continue; }
    const hit = ['.tsx', '.ts', '/index.ts', ''].map((x) => to + x).find((x) => /\.tsx?$/.test(x) && existsSync(x));
    if (hit) walkImports(hit);
  }
};
walkImports(join(ROOT, 'src/components/SepaShortTerm.tsx'));
const has = (s) => existsSync(join(ROOT, 'src', s));
const lacking = BEFORE ? [] : OWN_SHEETS.filter((s) => !has(s));
const sheets = [...(BEFORE ? [] : OWN_SHEETS.filter(has)), ...new Set(treeSheets.filter((s) => !OWN_SHEETS.includes(s) && !appSheets.includes(s))), ...appSheets];
const css = sheets.map((s) => `/* ${s} */\n${readFileSync(join(ROOT, 'src', s), 'utf8')}`).join('\n');
const extra = process.env.ANT_PROBE_EXTRA_CSS || '';
const fonts = (readFileSync(join(ROOT, 'index.html'), 'utf8').match(/<link[^>]*fonts\.googleapis\.com\/css2[^>]*>/s) || [''])[0];
const page = (c) => `<!doctype html><html lang="en" data-theme="${c.theme}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">${fonts}
<style>${css}\n${extra}</style></head><body><div class="app"><main class="main">${c.html}</main></div></body></html>`;
const attr = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;');

/* Runs inside the PARENT page, once per iframe. */
function probe(frame, width, name, exempt, before) {
  const out = { fails: [], exempt: exempt.map(() => ({ n: 0, least: null })) };
  const seen = new Set();
  const fail = (m) => { if (!seen.has(m)) { seen.add(m); out.fails.push(m); } };
  try {
    const doc = frame.contentDocument;
    const win = frame.contentWindow;
    const R = (e) => e.getBoundingClientRect();
    out.font = doc.fonts.check('12px Inter') ? 'Inter' : 'fallback';
    out.height = Math.ceil(Math.max(doc.documentElement.scrollHeight, doc.body.scrollHeight));
    const view = doc.querySelector('.ant-view');
    if (!view) { fail('no .ant-view'); return out; }
    if (before) return out;

    const says = (e) => `${e.closest('[data-testid]')?.getAttribute('data-testid') || e.tagName.toLowerCase()} "${(e.textContent || '').trim().slice(0, 28)}"`;
    const vw = win.innerWidth;
    out.page = doc.documentElement.scrollWidth;
    if (out.page > vw) fail(`page ${out.page} wider than viewport ${vw}`);
    if (R(view).right > vw + 1) fail(`the view ends at ${Math.round(R(view).right)} in ${vw}`);

    /* Overflow. A box that scrolls sideways hides what is in it by design; everything else must end inside its own box. */
    const scrolls = new Map();
    const inScroller = (e) => {
      if (!e || e === view) return false;
      if (!scrolls.has(e)) scrolls.set(e, /auto|scroll/.test(win.getComputedStyle(e).overflowX) || inScroller(e.parentElement));
      return scrolls.get(e);
    };
    const BOX = '.ant-status-card, .ant-tile, .cm-tile, article, li, .ant-status, .ant-pill, details, section';
    const past = (r, e) => {
      if (r.width < 0.5 || r.height < 0.5) return;
      const box = e.closest(BOX) || view;
      for (const b of box === view ? [view] : [box, view]) {
        const edge = R(b).right;
        if (r.right > edge + 1) { fail(`${says(e)} ends at ${Math.round(r.right)}, past ${b === view ? 'the view' : says(b)} at ${Math.round(edge)}`); return; }
      }
    };
    for (const e of view.querySelectorAll('*')) {
      if (e.closest('svg') && e.tagName.toLowerCase() !== 'svg') continue;
      if (!inScroller(e.parentElement)) past(R(e), e.parentElement || view);
    }

    const table = doc.querySelector('[data-testid="ant-top10-table"]');
    const stack = doc.querySelector('[data-testid="ant-top10-stack"]');
    if (width >= 1100 && stack) fail('the Top 10 is cards, not a table');
    if (table && width >= 1100) {
      const box = table.parentElement;
      out.table = `${Math.max(box.scrollWidth, Math.ceil(R(table).width))}/${box.clientWidth}`;
      if (box.scrollWidth > box.clientWidth + 1 || R(table).width > box.clientWidth + 1) fail(`the Top 10 table scrolls sideways: ${out.table}`);
    }
    if (stack) {
      for (const b of doc.querySelectorAll('[data-testid^="ant-top10-toggle-"], [data-testid^="ant-top10-sort-"]')) {
        const r = R(b);
        if (r.width < 39.5 || r.height < 39.5) fail(`${b.getAttribute('data-testid')} is ${Math.round(r.width)} x ${Math.round(r.height)}, under 40 x 40`);
      }
    }
    const status = doc.querySelector('.ant-status');
    if (status) {
      out.status = Math.round(R(status).bottom);
      if (width === 375 && out.status > 667) fail(`the status cards end at ${out.status}, below 667`);
    } else if (doc.querySelector('[data-testid="ant-reads"]')) fail('no status cards');

    /* Type size and contrast of every drawn text. */
    const rgba = (v) => {
      const m = /^rgba?\(([^)]+)\)$/.exec(v);
      if (m) { const p = m[1].split(/[\s,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; }
      const s = /^color\(srgb ([^)]+)\)$/.exec(v);
      if (s) { const p = s[1].split(/[\s/]+/).filter(Boolean).map(Number); return [p[0] * 255, p[1] * 255, p[2] * 255, p.length > 3 ? p[3] : 1]; }
      return null;
    };
    const over = (t, b) => {
      const a = t[3] + b[3] * (1 - t[3]);
      return a ? [0, 1, 2].map((i) => (t[i] * t[3] + b[i] * b[3] * (1 - t[3])) / a).concat(a) : [0, 0, 0, 0];
    };
    const lum = (c) => [0, 1, 2].map((i) => { const x = c[i] / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }).reduce((a, x, i) => a + x * [0.2126, 0.7152, 0.0722][i], 0);
    const contrast = (el) => {
      let fg = rgba(win.getComputedStyle(el).color);
      let bg = [0, 0, 0, 0];
      if (!fg) return null;
      for (let e = el; e; e = e.parentElement) {
        const cs = win.getComputedStyle(e);
        const own = rgba(cs.backgroundColor);
        if (!own) return null;
        fg = over(fg, own); bg = over(bg, own);
        const o = Number(cs.opacity);
        fg = [fg[0], fg[1], fg[2], fg[3] * o]; bg = [bg[0], bg[1], bg[2], bg[3] * o];
      }
      const [a, b] = [lum(over(fg, [255, 255, 255, 1])), lum(over(bg, [255, 255, 255, 1]))];
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    };
    const newClass = (e, stop) => { for (let x = e; x && x !== stop.parentElement; x = x.parentElement) if (/(^|\s)ant-/.test(x.getAttribute('class') || '')) return x; return null; };
    const range = doc.createRange();
    const walk = doc.createTreeWalker(view, win.NodeFilter.SHOW_TEXT);
    out.type = 99; out.contrast = 99;
    const read = new Map();
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      const p = t.parentElement;
      if (!t.nodeValue.trim() || !p.getClientRects().length) continue;
      range.selectNodeContents(t);
      const r = range.getBoundingClientRect();
      if (r.width < 0.5 || r.height < 0.5) continue;
      if (!p.closest('svg') && !inScroller(p)) past(r, p);
      const px = parseFloat(win.getComputedStyle(p).fontSize);
      const hits = exempt.map((s) => p.closest(s));
      if (hits.some(Boolean)) {
        hits.forEach((h, i) => {
          if (!h) return;
          const x = out.exempt[i];
          x.n += 1;
          x.least = x.least == null ? px : Math.min(x.least, px);
          const c = newClass(p, h);
          if (c) fail(`.${c.getAttribute('class')} with text sits in the exempt part ${exempt[i]}`);
        });
        continue;
      }
      out.type = Math.min(out.type, px);
      if (px < 11.99) fail(`${says(p)} is ${px.toFixed(1)} px, under 12`);
      if (!read.has(p)) read.set(p, contrast(p));
      const k = read.get(p);
      if (k == null) { fail(`${says(p)}: its colour cannot be read`); continue; }
      out.contrast = Math.min(out.contrast, k);
      if (k < 4.5) fail(`${says(p)} is ${k.toFixed(2)}:1, under 4.5`);
    }
  } catch (e) {
    fail(`probe threw: ${e && e.message}`);
  }
  return out;
}

const dir = mkdtempSync(join(tmpdir(), 'antonacci-probe-'));
process.on('exit', () => rmSync(dir, { recursive: true, force: true }));
const flags = ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--virtual-time-budget=20000', `--user-data-dir=${join(dir, 'profile')}`];
const chrome = (args, what) => {
  try {
    return execFileSync(CHROME, [...flags, ...args], { encoding: 'utf8', timeout: 240000, maxBuffer: 1024 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'] });
  } catch (e) {
    console.error(`headless Chrome failed (${what}): ${e.message}`);
    process.exit(2);
  }
};
const unesc = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&amp;/g, '&');

/* One Chrome page per width and theme: all of them at once is too much HTML for one. */
const cases = [];
for (const width of BEFORE ? SHOT_WIDTHS : WIDTHS) {
  for (const theme of THEMES) {
    const batch = Object.entries(snap[width]).filter(([name]) => !BEFORE || SHOT_CASES.includes(name)).map(([name, html]) => ({ width, name, theme, html }));
    const f = join(dir, 'probe.html');
    writeFileSync(f, `<!doctype html><html><head><meta charset="utf-8"><script>
${probe.toString()}
window.__res = {};
window.__done = async (f, i, name) => {
  try { await f.contentDocument.fonts.ready; } catch (e) { /* measured with the fallback, and it says so */ }
  window.__res[i] = probe(f, ${width}, name, ${JSON.stringify(EXEMPT)}, ${BEFORE});
  document.getElementById('out').textContent = JSON.stringify(window.__res);
};
</script></head><body><pre id="out">{}</pre>
${batch.map((c, i) => `<iframe width="${width}" height="900" style="border:0;display:block" srcdoc="${attr(page(c))}" onload="window.__done(this, ${i}, '${c.name}')"></iframe>`).join('\n')}
</body></html>`, 'utf8');
    const m = /<pre id="out">([\s\S]*?)<\/pre>/.exec(chrome(['--window-size=1600,1000', '--dump-dom', `file://${f}`], `${width} ${theme}`));
    const res = m ? JSON.parse(unesc(m[1])) : {};
    batch.forEach((c, i) => cases.push({ ...c, res: res[i] || { fails: ['no result'], exempt: [] } }));
  }
}

const shots = process.env.ANT_PROBE_SHOTS;
let taken = 0;
if (shots) {
  mkdirSync(shots, { recursive: true });
  const STRIP = 44;
  for (const c of cases.filter((x) => SHOT_WIDTHS.includes(x.width) && SHOT_CASES.includes(x.name))) {
    const words = c.name === 'saved_reply' ? 'SAVED REPLY · not live · do not publish' : `FIXTURE DATA · made-up names and prices · ${LABEL} · ${c.width}px · ${c.theme}`;
    const high = c.res.height || 900;
    const f = join(dir, 'shot.html');
    // Chrome's own window stops at 500 px, so a phone is an iframe on a grey page.
    writeFileSync(f, `<!doctype html><meta charset="utf-8"><body style="margin:0;background:#8a8a8a">
<div style="box-sizing:border-box;width:${c.width}px;height:${STRIP}px;padding:4px 8px;font:700 12px/18px -apple-system,sans-serif;background:#ffd400;color:#000">${words}</div>
<iframe width="${c.width}" height="${high}" style="border:0;display:block" srcdoc="${attr(page(c))}"></iframe>`, 'utf8');
    const scale = (high + STRIP) * 2 <= 16000 ? 2 : 1;               // a picture taller than 16384 px comes back cut
    chrome([`--window-size=${Math.max(c.width, 500)},${high + STRIP}`, `--force-device-scale-factor=${scale}`,
      `--screenshot=${join(shots, `antonacci_${LABEL}_${c.name}_${c.width}_${c.theme}.png`)}`, `file://${f}`], `shot ${c.name} ${c.width} ${c.theme}`);
    taken += 1;
  }
  console.log(`${taken} pictures in ${shots}`);
}
console.log(`stylesheets: ${sheets.join(', ')}`);
if (BEFORE) {
  const broken = cases.filter((c) => c.res.fails.length);
  for (const c of broken) console.error(`✗ ${c.width} ${c.name} ${c.theme}: ${c.res.fails.join('; ')}`);
  console.log('label "before": pictures only, nothing checked');
  process.exit(broken.length ? 1 : 0);
}

let bad = 0;
const say = (m) => { bad += 1; console.log(`✗ ${m}`); };
for (const s of lacking) say(`no such stylesheet yet: src/${s.slice(2)}`);
console.log('| viewport | case | theme | font | page | height | status ends | Top 10 table | least type px | least contrast | result |');
console.log('|---|---|---|---|---|---|---|---|---|---|---|');
const fix = (v, d) => (typeof v === 'number' && v < 99 ? v.toFixed(d) : '–');
let failed = 0;
for (const c of cases) {
  const r = c.res;
  if (r.fails.length) failed += 1;
  console.log(`| ${c.width} | ${c.name} | ${c.theme} | ${[r.font, r.page, r.height, r.status, r.table].map((v) => v ?? '–').join(' | ')} | ${fix(r.type, 1)} | ${fix(r.contrast, 2)} | ${r.fails.length ? 'FAIL' : 'PASS'} |`);
  for (const f of r.fails.slice(0, 12)) console.log(`    ✗ ${f}`);
  if (r.fails.length > 12) console.log(`    … and ${r.fails.length - 12} more`);
}
if (!cases.some((c) => c.width >= 1100 && c.res.table)) say('no Top 10 table was drawn at 1100 or 1280: that check proved nothing');
console.log('\nexempt from the size and contrast checks (parts this work does not touch):');
EXEMPT.forEach((s, i) => {
  const hits = cases.map((c) => c.res.exempt?.[i]).filter((x) => x?.n);
  const n = hits.reduce((a, x) => a + x.n, 0);
  console.log(`  ${s}: ${n} texts, smallest ${n ? `${Math.min(...hits.map((x) => x.least)).toFixed(1)} px` : '–'}`);
  if (!n) say(`the exemption ${s} hits nothing: take it out`);
});
if (failed || bad) { console.error(`\n${failed} of ${cases.length} cases FAILED, ${bad} other problems`); process.exit(1); }
console.log(`\nall ${cases.length} passed`);
