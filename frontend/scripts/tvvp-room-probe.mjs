#!/usr/bin/env node
/* 📊 Room for the volume profile on the 👀 Watch TV chart — the real-browser probe (2026-12-10, spec tvvp2 rev 2 §4 WP-B).
 *
 * Ajay 2026-12-10: "also can you add back volume profile to watch list please"
 *
 * jsdom draws no canvas, so no Vitest can say where the candles END on the TV chart. This script can. Two modes:
 *
 *   --engine   the REAL lightweight-charts engine + the lib's own three functions (tvcVpFirstGap / tvcVpLiveGap /
 *              tvcVpPassGap), frames by real requestAnimationFrame. Needs no inputs. Scenarios:
 *              E1 room + resize lock (806 → 261, 261 → 806) · NEGATIVE lock off (806 → 261 → ≤ 3 candles)
 *              E2 three bar lists before one frame, the wait held · NEGATIVE two lists, no wait (block covered)
 *              E3 his zoom (61 bars across) kept through 1200 → 928 · NEGATIVE lock off (zoom not kept)
 *              E4 floor table: pane 148–284 px × 232 / 240 / 288 bars (asserted only above the floor)
 *   (default)  the REAL Tile (House | TV 📊 on | TV 📊 off) in fitted grid cells, the app's CSS, the saved payloads,
 *              DPR 2. Phases: P1 first paint · P2 the 825 cell resized in place to 490 px and back (no new bar list)
 *              · P3 the TV tile unmounted and remounted (cache-warm). Pixels are read from the pane canvas.
 *
 * Usage:
 *   node scripts/tvvp-room-probe.mjs --engine
 *   node scripts/tvvp-room-probe.mjs --board <watch.json> --bars5 <tvc_5m.json> --bars1 <tvc_1m.json> --symbol <SYM>
 *        [--src <frontend/src of another tree>] [--baseline <result.json of a --src run>]
 *   CHROME=<path> overrides the binary. TVVP_PROBE_EXPECT=noroom flips the first Tile assert (mutation check: on the
 *   built tree it must exit 1). Inputs are never committed; every output goes to the OS temp dir, never the repo.
 *
 * Tile asserts (exit 1 on any):
 *   📊 on, every cell, 5m and 1m, P1 / each P2 resize / P3:
 *     last candle x ≤ block left x + 1 px;
 *     |last candle x − expected x| ≤ max(3 px, 1.5 bar widths), expected x = paneW × (1 − (gap + 0.5) / (c0 + gap)) − 1,
 *       gap = tvcVpFirstGap(served, true, tvcInitialRange(n, viewBars, 0)) from the lib;
 *     profile pixels > 0 right of the last candle.
 *   NEGATIVE 📊 off: profile pixels = 0; last candle x > block left x + 2 px where the lib geometry says so, else
 *     "skipped". NEGATIVE --baseline: every House tile and every TV 📊-off tile deep-equal.
 * Probe-only thresholds (MINE, probe only — not a rule anywhere): a candle pixel is within channel distance 8 of GGRC_UP
 * / GGRC_DOWN (a run ≥ 1 device px — spec §4 WP-B amended 2026-12-11 from 3 px, which misses flat bars, see entry.tsx); a profile pixel is green- or red-dominant (G − R ≥ 10 and G − B ≥ 6, or
 * R − G ≥ 10 and R − B ≥ 6). Display only, 🔴 outside Gajjala's playbook, UNMEASURED. */
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { isDeepStrictEqual } from 'node:util';
import { build } from 'esbuild';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..');
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const EXPECT = process.env.TVVP_PROBE_EXPECT === 'noroom' ? 'noroom' : 'room';

function argOf(name) {
  const i = process.argv.indexOf(name);
  return i >= 0 && i + 1 < process.argv.length ? process.argv[i + 1] : null;
}
const ENGINE = process.argv.includes('--engine');
const SRC = resolve(argOf('--src') || join(ROOT, 'src'));
const OUT = mkdtempSync(join(tmpdir(), 'tvvp-room-probe-'));

async function bundle(entry) {
  await build({
    entryPoints: [join(HERE, 'tvvp_room_probe', entry)],
    bundle: true, format: 'iife', outdir: OUT, entryNames: 'bundle', target: 'es2020',
    alias: { '@src': SRC }, nodePaths: [join(ROOT, 'node_modules')], absWorkingDir: ROOT,
    jsx: 'automatic', logLevel: 'error',
    loader: { '.png': 'dataurl', '.svg': 'dataurl', '.woff': 'dataurl', '.woff2': 'dataurl' },
    define: {
      'import.meta.env': JSON.stringify({ MODE: 'production', DEV: false, PROD: true, SSR: false, BASE_URL: '/' }),
      'process.env.NODE_ENV': '"production"',
    },
  });
}

/* Headless Chrome driven over the DevTools socket, in REAL time. Not --virtual-time-budget: under virtual time a
 * requestAnimationFrame stops coming after the first frames when nothing else is painted (measured 2026-12-10: two rAF,
 * then none), and the engine draws — and applies a queued range — only in its rAF. The page writes its result into
 * #tvvp-out; this polls it every 500 ms until the end mark or `limitMs`. */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function runChrome(page, w, h, limitMs) {
  const prof = mkdtempSync(join(tmpdir(), 'tvvp-room-prof-'));
  const ch = spawn(CHROME, [
    '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', `--user-data-dir=${prof}`,
    '--force-device-scale-factor=2', '--hide-scrollbars', `--window-size=${w},${h}`, '--remote-debugging-port=0',
    'about:blank',
  ], { stdio: ['ignore', 'ignore', 'pipe'] });
  let text = '';
  try {
    const wsUrl = await new Promise((res, rej) => {
      let buf = '';
      const t = setTimeout(() => rej(new Error('no DevTools line from Chrome in 30 s')), 30000);
      ch.stderr.on('data', (d) => {
        buf += d;
        const m = /DevTools listening on (ws:\/\/\S+)/.exec(buf);
        if (m) { clearTimeout(t); res(m[1]); }
      });
      ch.on('exit', (c) => { clearTimeout(t); rej(new Error(`Chrome exited (${c})`)); });
    });
    const port = new URL(wsUrl).port;
    let pg = null;
    for (let i = 0; i < 20 && !pg; i++) {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      pg = list.find((t) => t.type === 'page') || null;
      if (!pg) await sleep(250);
    }
    if (!pg) throw new Error('no page target');
    const ws = new WebSocket(pg.webSocketDebuggerUrl);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error('DevTools socket failed')); });
    let id = 0;
    const pending = new Map();
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    };
    const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
    await send('Page.navigate', { url: `file://${page}` });
    const t0 = Date.now();
    while (Date.now() - t0 < limitMs) {
      await sleep(500);
      const r = await send('Runtime.evaluate', { expression: "(document.getElementById('tvvp-out') || {}).textContent || ''", returnByValue: true });
      text = (r.result && r.result.result && r.result.result.value) || '';
      if (text.includes('@@E@@')) break;
    }
    ws.close();
  } catch (e) {
    console.error(`headless Chrome failed: ${e.message}`);
    ch.kill('SIGKILL');
    process.exit(2);
  }
  ch.kill('SIGKILL');
  const m = /@@R@@([\s\S]*?)@@E@@/.exec(text);
  if (!m) {
    console.error(`no probe result in the page within ${limitMs / 1000} s${text ? `: ${text.slice(0, 300)}` : ''}`);
    process.exit(2);
  }
  return JSON.parse(m[1]);
}

const fails = [];
const fail = (m) => { fails.push(m); };
const f1 = (v) => (v == null || !Number.isFinite(v) ? '—' : (Math.round(v * 10) / 10).toFixed(1));

/* ─────────────────────────────── --engine ─────────────────────────────── */
async function engineMode() {
  const page = join(OUT, 'engine.html');
  writeFileSync(page, `<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<script src="bundle.js"></script></body></html>`, 'utf8');
  const res = await runChrome(page, 1400, 900, 240000);
  if (res.error) { console.error(`engine page threw: ${res.error}`); process.exit(2); }
  if (res.missedFrames) fail(`${res.missedFrames} frame wait(s) ended by the 1 s timer, not a real frame`);
  console.log(`lightweight-charts engine, frac ${res.frac}, served gap ${res.served} (probe input)`);
  const line = (s) => `${s.label}: pane ${s.paneW} · block left ${f1(s.blockLeft)} · last x ${f1(s.lastX)} · gap ${f1(s.gapPct)}% · across ${f1(s.across)} · in view ${s.inView}${s.gap != null ? ` · gap bars ${s.gap}` : ''}`;
  const last = (sc) => sc.steps[sc.steps.length - 1];
  const inBand = (p) => p != null && p >= 30 && p <= 31.5;
  for (const sc of res.scenarios) {
    let ok = true; let why = '';
    const L = last(sc);
    if (sc.error) { ok = false; why = sc.error; }
    else if (sc.key === 'E1') { ok = L.inView === sc.n && inBand(L.gapPct); why = 'all candles in view, gap 30–31.5%'; }
    else if (sc.key === 'E1neg') { ok = L.inView != null && L.inView <= 3; why = 'NEGATIVE lock off: ≤ 3 candles in view'; }
    else if (sc.key === 'E2') { ok = L.lastX != null && L.lastX <= L.blockLeft + 1; why = 'last candle x ≤ block left + 1'; }
    else if (sc.key === 'E2neg') { ok = L.lastX != null && L.lastX > L.blockLeft + 50; why = 'NEGATIVE no wait: last candle x > block left + 50'; }
    else if (sc.key === 'E3') { ok = sc.steps.slice(1).every((s) => s.across != null && Math.abs(s.across - 61) < 0.05); why = 'still 61 bars across'; }
    else if (sc.key === 'E3neg') { ok = L.across != null && Math.abs(L.across - 61) >= 1; why = 'NEGATIVE lock off: zoom not kept'; }
    else if (sc.key === 'E4') {
      if (!sc.asserted) { why = `not asserted: pane ${sc.steps[0].paneW} < floor ${f1(sc.need)} px`; }
      else { ok = sc.steps.every((s) => s.inView === sc.n && inBand(s.gapPct)); why = `pane ≥ floor ${f1(sc.need)}: gap 30–31.5%, all ${sc.n} in view`; }
    }
    console.log(`${ok ? 'PASS' : 'FAIL'} ${sc.name} — ${why}`);
    for (const s of sc.steps || []) console.log(`     ${line(s)}`);
    if (!ok) fail(`${sc.name}: ${why}`);
  }
  console.log('\n| E4 floor | bars | pane px | floor px | first view gap% / in view | list 2 | list 3 | asserted |');
  console.log('|---|---|---|---|---|---|---|---|');
  for (const sc of res.scenarios.filter((s) => s.key === 'E4')) {
    const c = (s) => `${f1(s.gapPct)}% / ${s.inView}`;
    console.log(`| ${sc.chartW} | ${sc.n} | ${sc.steps[0].paneW} | ${f1(sc.need)} | ${c(sc.steps[0])} | ${c(sc.steps[1])} | ${c(sc.steps[2])} | ${sc.asserted ? 'yes' : 'no'} |`);
  }
  writeFileSync(join(OUT, 'engine.json'), JSON.stringify(res, null, 1));
  console.log(`\njson: ${join(OUT, 'engine.json')}`);
}

/* ─────────────────────────────── Tile run ─────────────────────────────── */
const KEEP_TV = ['pane', 'regionH', 'lastX', 'firstX', 'blockLeft', 'behindPct', 'green', 'red', 'readout', 'msg'];
const KEEP_HOUSE = ['tile', 'svg', 'vp', 'rowH', 'rows', 'vpW'];
const keyOf = (t) => `${t.tf}|${t.kind}|${t.cell.join('x')}|${t.phase}`;

async function tileMode() {
  const board = argOf('--board'), b5 = argOf('--bars5'), b1 = argOf('--bars1'), sym = argOf('--symbol');
  if (!board || !b5 || !b1 || !sym) {
    console.error('usage: node scripts/tvvp-room-probe.mjs --engine | --board <f> --bars5 <f> --bars1 <f> --symbol <SYM> [--src <dir>] [--baseline <json>]');
    process.exit(2);
  }
  const input = { symbol: sym.toUpperCase(), board: JSON.parse(readFileSync(board, 'utf8')),
    bars5: JSON.parse(readFileSync(b5, 'utf8')), bars1: JSON.parse(readFileSync(b1, 'utf8')) };
  writeFileSync(join(OUT, 'input.js'), `window.__TVVP_IN = ${JSON.stringify(input)};`, 'utf8');
  const runs = [];
  for (const tf of ['5m', '1m']) {
    const page = join(OUT, `tile_${tf}.html`);
    writeFileSync(page, `<!doctype html><html data-theme="dark"><head><meta charset="utf-8">
<link rel="stylesheet" href="bundle.css"></head><body><script src="input.js"></script>
<script>location.hash = 'tf=${tf}';</script><script src="bundle.js"></script></body></html>`, 'utf8');
    const r = await runChrome(page, 2600, 2100, 240000);
    if (r.error) { console.error(`tile page (${tf}) threw: ${r.error}`); process.exit(2); }
    if (r.png) { writeFileSync(join(OUT, `panes_${tf}.png`), Buffer.from(r.png.split(',')[1], 'base64')); delete r.png; }
    runs.push(r);
  }
  const tiles = runs.flatMap((r) => r.tiles);
  const meta = runs.map((r) => ({ tf: r.tf, n: r.n, viewBars: r.viewBars, served: r.served, frac: r.frac, dpr: r.dpr,
    roomLib: r.roomLib, fetches: r.fetches, p3fetch: r.p3fetch, src: SRC }));
  for (const m of meta) {
    console.log(`${m.tf}: n ${m.n} · view ${m.viewBars} · served gap ${m.served} · frac ${m.frac} · DPR ${m.dpr} · lib room functions ${m.roomLib ? 'yes' : 'NO (before tree)'} · bar GETs ${m.fetches} (P3 ${m.p3fetch})`);
  }

  console.log('\n| tf | phase | cell | chart | pane | price region | last candle x | block left | expected x | behind % | profile px g / r | legend h | result |');
  console.log('|---|---|---|---|---|---|---|---|---|---|---|---|---|');
  for (const t of tiles) {
    const why = [];
    if (t.kind === 'tv_on') {
      if (t.lastX == null) why.push('no candle found');
      else if (t.roomLib) {
        const clear = t.lastX <= t.blockLeft + 1;
        if (EXPECT === 'room' && !clear) why.push(`last candle x ${f1(t.lastX)} > block left ${f1(t.blockLeft)} + 1`);
        if (EXPECT === 'noroom' && clear) why.push(`[noroom] last candle x ${f1(t.lastX)} ≤ block left ${f1(t.blockLeft)} + 1`);
        const tol = Math.max(3, 1.5 * t.barW);
        if (!(Math.abs(t.lastX - t.expectedX) <= tol)) why.push(`last candle x ${f1(t.lastX)} vs expected ${f1(t.expectedX)} (tol ${f1(tol)})`);
      }
      if (!(t.green + t.red > 0)) why.push('no profile pixels right of the last candle');
    } else if (t.kind === 'tv_off') {
      if (t.green + t.red !== 0) why.push(`NEGATIVE: ${t.green + t.red} profile pixels with 📊 off`);
      if (t.lastX == null) why.push('no candle found');
      else if (t.offGuardX > t.blockLeft + 2) {
        if (!(t.lastX > t.blockLeft + 2)) why.push(`NEGATIVE: last candle x ${f1(t.lastX)} ≤ block left ${f1(t.blockLeft)} + 2 with 📊 off`);
      } else {
        t.skip = `skipped: served gap already as wide as the block (n = ${t.n})`;
      }
    }
    for (const w of why) fail(`${keyOf(t)}: ${w}`);
    const res = t.kind === 'house' ? '—' : why.length ? 'FAIL' : t.skip ? 'PASS (off check skipped)' : 'PASS';
    const pane = t.pane ? `${t.pane[0]}×${t.pane[1]}` : '—';
    console.log(`| ${t.tf} | ${t.phase} | ${t.cell.join('×')} | ${t.kind} | ${t.kind === 'house' ? `vp ${t.vp ? `${t.vp[2]}×${t.vp[3]}` : '—'} rows ${t.rows}` : pane} | ${f1(t.regionH)} | ${f1(t.lastX)} | ${f1(t.blockLeft)} | ${t.kind === 'tv_on' ? f1(t.expectedX) : '—'} | ${t.kind === 'house' ? '—' : f1(t.behindPct)} | ${t.kind === 'house' ? '—' : `${t.green} / ${t.red}`} | ${t.readout ? f1(t.readout[3]) : '—'} | ${res} |`);
    for (const w of why) console.log(`    ✗ ${w}`);
    if (t.skip) console.log(`    · ${t.skip}`);
  }

  const behind = (kind) => tiles.filter((t) => t.kind === kind && t.behindPct != null).map((t) => t.behindPct);
  const span = (a) => (a.length ? `${f1(Math.min(...a))}–${f1(Math.max(...a))}% (${a.length} tiles)` : '—');
  console.log(`\nblock width behind the candles %: 📊 off ${span(behind('tv_off'))} · 📊 on ${span(behind('tv_on'))}`);

  const basePath = argOf('--baseline');
  if (basePath) {
    const base = JSON.parse(readFileSync(basePath, 'utf8'));
    const pick = (t) => Object.fromEntries((t.kind === 'house' ? KEEP_HOUSE : KEEP_TV).map((k) => [k, t[k] ?? null]));
    const idx = new Map((base.tiles || []).filter((t) => t.kind !== 'tv_on').map((t) => [keyOf(t), pick(t)]));
    let same = 0;
    const mine = tiles.filter((t) => t.kind !== 'tv_on');
    for (const t of mine) {
      const k = keyOf(t);
      if (!idx.has(k)) { fail(`baseline: ${k} missing in ${basePath}`); continue; }
      if (!isDeepStrictEqual(idx.get(k), pick(t))) fail(`baseline: ${k} differs — before ${JSON.stringify(idx.get(k))} · now ${JSON.stringify(pick(t))}`);
      else same += 1;
      idx.delete(k);
    }
    for (const k of idx.keys()) fail(`baseline: ${k} only in ${basePath}`);
    console.log(`baseline: ${same} of ${mine.length} House / TV 📊-off tiles deep-equal (${basePath})`);
  }

  const out = join(OUT, 'result.json');
  writeFileSync(out, JSON.stringify({ meta, tiles }, null, 1));
  console.log(`json: ${out}`);
  console.log(`png: ${join(OUT, 'panes_5m.png')} · ${join(OUT, 'panes_1m.png')}`);
}

await bundle(ENGINE ? 'engine.ts' : 'entry.tsx');
if (ENGINE) await engineMode(); else await tileMode();
if (fails.length) {
  console.error(`\n${fails.length} assert(s) FAILED${EXPECT === 'noroom' ? ' (TVVP_PROBE_EXPECT=noroom)' : ''}`);
  for (const m of fails.slice(0, 40)) console.error(`  ✗ ${m}`);
  process.exit(1);
}
console.log(`\nall asserts passed${EXPECT === 'noroom' ? ' (TVVP_PROBE_EXPECT=noroom — the mutation check expected a FAIL)' : ''}`);
