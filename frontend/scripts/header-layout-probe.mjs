#!/usr/bin/env node
/* The page header with SPY / QQQ in it: the real-browser check (2026-12-28, header spec rev 2 §3.8; intraday line and both panels 2026-12-29).
 *
 * Ajay 2026-12-28: "Compact desktop and mobile, avoid crowding hamburger". jsdom lays nothing out, so this renders
 * snapshots of the REAL NavBar (written by NavBar.headerIndex_2026_12_28.test.tsx under HEADER_LAYOUT_SNAPSHOT=<file>:
 * synthetic four-digit prices, the longest words) with all of the app's stylesheets in headless Chrome, one same-origin
 * iframe per width (a true viewport; the ≤ 720 px widths get the phone layout, as NavBar's own query does), light and dark.
 *
 * Asserts, per width:
 *   - BOTH panels, in every case but `no seed`: exactly two, SPY then QQQ, each with a price and three EMA numbers inside the
 *     viewport; "Market in correction" once in text and attributes; no IV badge;
 *   - the page is not wider than the viewport, and neither is anything in the header;
 *   - every control is inside the viewport and nothing is drawn over its centre;
 *   - no quote cell is clipped, and no two cells on a line overlap;
 *   - phone: numbers ≥ 11.5 px, all text ≥ 10.5 px, rows ≥ 28 px high; desktop: all text ≥ 9.6 px;
 *   - desktop: the cluster takes at most two rows. The row count and the strip's height are printed;
 *   - the open ⓘ detail stays inside the viewport and nothing in it is cut sideways.
 *
 * Usage: node scripts/header-layout-probe.mjs <snapshot.json>
 * Exits 1 on any failure. CHROME=<path> overrides the binary; HEADER_PROBE_EXTRA_CSS='<rules>' appends CSS after the app's
 * (mutation checks: `.cm-nav--mobile{flex-wrap:wrap}` and `.hix{font-size:8px!important}` must FAIL);
 * in the snapshot file, the QQQ tile taken out of one desktop case must FAIL, and so must "first bar 9:35" put back after
 * "Unavailable" in `first bar live` (a third row; on phones the line leaves its row).
 * HEADER_PROBE_SHOTS=<dir> also writes one PNG per width and theme. WebKit is NOT checked: no WebKit engine on this Mac. */
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const WIDTHS = [1440, 1280, 1200, 1199, 1024, 430, 400, 375];   // 1200 = the 1-minute part's edge (headerIndex.css)
const PHONE_MAX = 720;                                          // = NavBar.tsx useIsMobile
const THEMES = ['dark', 'light'];
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

const snapPath = process.argv[2];
if (!snapPath) {
  console.error('usage: node scripts/header-layout-probe.mjs <snapshot.json>');
  process.exit(2);
}
const snap = JSON.parse(readFileSync(snapPath, 'utf8'));
/* The longest intraday lines, 9:30 to 9:35:30 among them. A snapshot without one of them proves nothing about it. */
const LINE_CASES = ['one reclaimed', 'vwap held', 'approx', 'repairing', 'first bar live', 'first bar held', 'first bar approx', 'first bar filling',
  'no averages reclaimed', 'stale reclaimed', 'repairing filling', 'due beside live', 'due beside held', 'intraday failed', 'intraday pending'];
const absent = ['desktop', 'phone'].flatMap((l) => LINE_CASES.filter((n) => !snap[l]?.[n]).map((n) => `${l} "${n}"`));
if (absent.length) {
  console.error(`the snapshot lacks: ${absent.join(', ')}`);
  process.exit(1);
}

/* headerIndex.css first: the component's own import is bundled before main.tsx's sheets, so a rule that only wins by
 * coming last would win here and lose in the app. */
const main = readFileSync(join(ROOT, 'src/main.tsx'), 'utf8');
const sheets = ['./styles/headerIndex.css', ...[...main.matchAll(/^import\s+'(\.\/[^']+\.css)';/gm)].map((m) => m[1])];
if (sheets.length < 2) {
  console.error('no stylesheet imports found in src/main.tsx');
  process.exit(2);
}
const css = sheets.map((s) => `/* ${s} */\n${readFileSync(join(ROOT, 'src', s), 'utf8')}`).join('\n');
const extra = process.env.HEADER_PROBE_EXTRA_CSS || '';
const fonts = (readFileSync(join(ROOT, 'index.html'), 'utf8').match(/<link[^>]*fonts\.googleapis\.com\/css2[^>]*>/s) || [''])[0];

const cases = WIDTHS.flatMap((width) => Object.entries(snap[width <= PHONE_MAX ? 'phone' : 'desktop'])
  .flatMap(([name, html]) => THEMES.map((theme) => ({ width, name, theme, html }))));
const page = (c) => `<!doctype html><html lang="en" data-theme="${c.theme}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">${fonts}
<style>${css}\n${extra}</style></head><body>${c.html}<main class="main"><p style="height:900px">page</p></main></body></html>`;
const attr = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;');

/* Runs inside the PARENT page, once per iframe. */
function probe(frame, phone, name) {
  const out = { fails: [] };
  const fail = (m) => { out.fails.push(m); };
  try {
    const doc = frame.contentDocument;
    const win = frame.contentWindow;
    const R = (e) => e.getBoundingClientRect();
    const vw = win.innerWidth;
    const says = (e) => (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 28);
    out.font = doc.fonts.check('12px Inter') ? 'Inter' : 'fallback';
    out.page = doc.documentElement.scrollWidth;
    if (out.page > vw) fail(`page ${out.page} wider than viewport ${vw}`);
    const nav = doc.querySelector('header.cm-nav');
    const hix = doc.querySelector('.hix');
    if (!nav || !hix) { fail('missing the header or the quotes'); return out; }
    for (const [n, e] of [['header', nav], ['quotes', hix]]) {
      if (R(e).right > vw + 1 || R(e).left < -1) fail(`${n} runs ${Math.round(R(e).left)}..${Math.round(R(e).right)} in ${vw}`);
    }

    if (name !== 'no seed') {
      const panels = [...hix.querySelectorAll('.hix-tile, .hix-row')];
      const syms = panels.map((e) => e.querySelector('.hix-sym')?.textContent);
      if (syms.join() !== 'SPY,QQQ') fail(`panels: ${syms.join() || 'none'}, not SPY and QQQ`);
      panels.forEach((e, i) => {
        const nums = [...e.querySelectorAll('.hix-px, .hix-num')].filter((n) => /^\d+\.\d{2}$/.test(n.textContent.trim()));
        const seen = nums.filter((n) => { const r = R(n); return r.width > 0 && r.height > 0 && r.left >= -0.5 && r.right <= vw + 0.5 && r.top >= 0 && r.bottom <= win.innerHeight; });
        if (e.querySelectorAll('.hix-px').length !== 1 || seen.length !== 4) fail(`${syms[i]}: ${seen.length} of a price and three EMAs inside the viewport`);
      });
    }
    const said = [...doc.body.querySelectorAll('*')].flatMap((e) => [
      ...[...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.nodeValue), ...[...e.attributes].map((a) => a.value),
    ]).join('\n').match(/market in correction/gi) || [];
    if (said.length !== 1) fail(`"Market in correction" ${said.length} times`);
    if (doc.querySelector('[class*="iv-badge"]')) fail('an IV badge is in the header');

    const sheet = doc.querySelector('.info-button__pop');
    if (sheet) {
      out.strip = Math.round(R(sheet).width);
      if (R(sheet).left < 0 || R(sheet).right > vw || R(sheet).bottom > win.innerHeight) fail(`the detail runs ${Math.round(R(sheet).left)}..${Math.round(R(sheet).right)}, bottom ${Math.round(R(sheet).bottom)}`);
      if (sheet.scrollWidth > sheet.clientWidth) fail(`the detail is ${sheet.scrollWidth} wide in ${sheet.clientWidth}`);
      return out;
    }

    const chips = doc.querySelector('.cm-nav__mobile-chips');              // a scroll strip by design: its chips may be cut
    const controls = [...doc.querySelectorAll('.cm-nav a, .cm-nav button, .hix a, .hix button')].filter((e) => !chips?.contains(e));
    out.controls = controls.length;
    for (const e of controls) {
      const r = R(e);
      if (r.width < 1 || r.left < -0.5 || r.right > vw + 0.5) { fail(`"${says(e)}" is outside: ${Math.round(r.left)}..${Math.round(r.right)}`); continue; }
      const top = doc.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (!top || !(e.contains(top) || top.contains(e))) fail(`"${says(e)}" is covered by ${top ? top.className || top.tagName : 'nothing'}`);
    }

    const shown = (e) => win.getComputedStyle(e).display !== 'none' && (e.textContent || '').trim() !== '';
    const lines = phone ? hix.querySelectorAll('.hix-grid, .hix-l3') : hix.querySelectorAll('.hix-l1, .hix-l2, .hix-l3');
    const range = doc.createRange();
    for (const ln of lines) {
      const cells = [...ln.children].filter(shown).map((e) => { range.selectNodeContents(e); return { e, t: range.getBoundingClientRect(), b: R(e) }; });
      const box = R(ln.closest('.hix-tile, .hix-row, .hix-grid'));
      cells.forEach((c, i) => {
        if (c.t.left < c.b.left - 0.75 || c.t.right > c.b.right + 0.75) fail(`"${says(c.e)}" is ${(c.t.width).toFixed(1)} wide in a ${(c.b.width).toFixed(1)} cell`);
        if (c.t.right > box.right + 0.75) fail(`"${says(c.e)}" leaves its row`);
        const n = cells[i + 1];
        if (n && c.t.right > n.t.left + 0.25) fail(`"${says(c.e)}" overlaps "${says(n.e)}"`);
      });
    }

    const walk = doc.createTreeWalker(hix, win.NodeFilter.SHOW_TEXT);
    let least = 99;
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      const s = t.nodeValue.trim();
      const p = t.parentElement;
      if (!s || !p.getClientRects().length) continue;
      const px = parseFloat(win.getComputedStyle(p).fontSize);
      least = Math.min(least, px);
      const min = !phone ? 9.6 : p.closest('.hix-row') ? 11.5 : 10.5;
      if (px < min - 0.01) fail(`"${s.slice(0, 20)}" is ${px} px, under ${min}`);
    }
    out.type = least;
    if (phone) {
      out.strip = Math.round(R(hix).height);
      for (const r of hix.querySelectorAll('.hix-row')) if (R(r).height < 28) fail(`row ${R(r).height} px high`);
      out.rows = 1;
      out.bar = Math.round(R(nav).height);
      const kids = [...nav.children].map(R);
      if (kids.some((k) => k.top >= kids[0].bottom)) fail('the phone bar broke into two lines');
    } else {
      const kids = [...doc.querySelector('.cm-nav__meta').children].map(R).filter((r) => r.width > 0).sort((a, b) => a.top - b.top);
      let bottom = -1;
      out.rows = 0;
      for (const k of kids) { if (k.top >= bottom - 1) { out.rows += 1; bottom = k.bottom; } else bottom = Math.max(bottom, k.bottom); }
      out.strip = Math.round(R(hix).width);
      out.bar = Math.round(R(nav).height);
      if (out.rows > 2) fail(`the cluster takes ${out.rows} rows`);
    }
  } catch (e) {
    fail(`probe threw: ${e && e.message}`);
  }
  return out;
}

const dir = mkdtempSync(join(tmpdir(), 'header-probe-'));
const flags = ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--virtual-time-budget=20000'];
const parentPage = join(dir, 'probe.html');
writeFileSync(parentPage, `<!doctype html><html><head><meta charset="utf-8"><script>
${probe.toString()}
window.__res = {};
window.__done = async (f, i, phone, name) => {
  try { await f.contentDocument.fonts.ready; } catch (e) { /* measured with the fallback, and it says so */ }
  window.__res[i] = probe(f, phone, name);
  document.getElementById('out').textContent = JSON.stringify(window.__res);
};
</script></head><body><pre id="out">{}</pre>
${cases.map((c, i) => `<iframe width="${c.width}" height="700" style="border:0;display:block" srcdoc="${attr(page(c))}" onload="window.__done(this, ${i}, ${c.width <= PHONE_MAX}, '${c.name}')"></iframe>`).join('\n')}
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

const shots = process.env.HEADER_PROBE_SHOTS;
if (shots) {
  // Chrome's own window stops at 500 px, so each width is an iframe here too.
  for (const c of cases.filter((x) => ['longest live', 'today', 'detail'].includes(x.name))) {
    const f = join(dir, 'shot.html');
    writeFileSync(f, `<!doctype html><body style="margin:0"><iframe width="${c.width}" height="${c.name === 'detail' ? 700 : 220}" style="border:0;display:block" srcdoc="${attr(page(c))}"></iframe>`, 'utf8');
    execFileSync(CHROME, [...flags, `--window-size=${Math.max(c.width, 500)},${c.name === 'detail' ? 700 : 220}`, '--force-device-scale-factor=2',
      `--screenshot=${join(shots, `header_${c.width}_${c.theme}_${c.name.replace(/ /g, '_')}.png`)}`, `file://${f}`], { timeout: 60000, stdio: 'ignore' });
  }
}

console.log(`stylesheets: ${sheets.join(', ')}`);
console.log('| viewport | case | theme | font | page | controls | cluster rows | header px | quotes px (desktop wide, phone high) | least type px | result |');
console.log('|---|---|---|---|---|---|---|---|---|---|---|');
let bad = 0;
cases.forEach((c, i) => {
  const r = res[i] || { fails: ['no result'] };
  if (r.fails.length) bad += 1;
  console.log(`| ${c.width} | ${c.name} | ${c.theme} | ${[r.font, r.page, r.controls, r.rows, r.bar, r.strip, r.type].map((v) => v ?? '–').join(' | ')} | ${r.fails.length ? 'FAIL' : 'PASS'} |`);
  for (const f of r.fails) console.log(`    ✗ ${f}`);
});
if (bad) { console.error(`\n${bad} of ${cases.length} FAILED`); process.exit(1); }
console.log(`\nall ${cases.length} passed`);
