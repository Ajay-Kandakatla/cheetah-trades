/* 📊 Room for the profile — the REAL Tile in fitted grid cells (2026-12-10, spec tvvp2 rev 2 §4 WP-B step 2). Bundled by
 * scripts/tvvp-room-probe.mjs (esbuild, `@src` = the frontend/src under test); run in headless Chrome at DPR 2.
 *
 * Ajay 2026-12-10: "also can you add back volume profile to watch list please"
 *
 * Port of the planner's scratch probe (entry2): the real Tile (House | TV 📊 on | TV 📊 off), the app's CSS, a stubbed
 * fetch for /chart-maps/tvc/bars/ that answers at once with the saved payload, `refresh_sec` rewritten to 86400 (no poll
 * lands during the run). NOT ported: its `#gap` stub (a served gap of its own) and its 0.3 literal — the block width is
 * GGW_VP_WIDTH_FRAC, imported. The row copy has every frames[].tile.lines emptied: the served entry / stop lines use the
 * candles' own hexes (lib/chartMaps.ts toneColor) and would read as candles.
 * Inputs: window.__TVVP_IN (written by the script, never committed); the frame from the hash (`tf=5m` / `tf=1m`). */
import { createRoot, type Root } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import '@src/styles/tokens.css';
import '@src/styles.css';
import '@src/styles/gajjalaWatch.css';
import '@src/styles/ggwFrames.css';
import { Tile } from '@src/components/GajjalaWatchTile';
import { GgwVpRefreshFoot } from '@src/components/GgwVpRefresh';
import { GgwVpCtx } from '@src/hooks/useGgwVProfile';
import { TvcScopeContext, TVC_IND_KEY, TVC_TF_KEY } from '@src/lib/tvcStore';
import { GGW_FIT_ROW_MIN_PX, parseGgw } from '@src/lib/gajjalaWatch';
import { GGW_DENSE_MIN_COL_PX } from '@src/lib/ggwFrames';
import { GGW_VP_WIDTH_FRAC } from '@src/lib/ggwVProfile';
import { TVC_IND_START, tvcCleanInds, tvcPaneLayout } from '@src/lib/tvcIndicators';
import { parseTvc, tvcInitialRange } from '@src/lib/tvcBars';
import { GGRC_DOWN, GGRC_UP } from '@src/lib/ggRunChart';
/* A namespace import: a "before" tree (--src at 94ffc6e9) has no tvcVpFirstGap and must still build. */
import * as VP from '@src/lib/tvcVProfile';

type In = { symbol: string; board: unknown; bars5: Record<string, unknown>; bars1: Record<string, unknown> };
const IN = (window as unknown as { __TVVP_IN: In }).__TVVP_IN;
const SYM = IN.symbol;
const TF: '5m' | '1m' = /tf=1m/.test(location.hash) ? '1m' : '5m';
const SRC_BARS = TF === '1m' ? IN.bars1 : IN.bars5;
const firstGap = (VP as unknown as { tvcVpFirstGap?: (s: number, r: boolean, z: { from: number; to: number } | null) => number }).tvcVpFirstGap;

/* Probe-only thresholds (MINE, probe only). */
const CANDLE_DIST = 8;          // channel distance to GGRC_UP / GGRC_DOWN
/* Device px, vertical run. Spec §4 WP-B (amended 2026-12-11) says ≥ 1 device px; its first ≥ 3 px, measured 2026-12-10, misses BNAI's flat after-hours bars (high =
 * low on 10 of the last 20 5m bars draw 1–2 device px tall) and fails 4 📊-on tiles by 8–18 px. The candle hexes stay the
 * discriminator (served lines and overlays are off). */
const CANDLE_RUN = 1;
const CLEAR_PX = 3;             // a profile pixel sits ≥ this many px right of the last candle

/* The indicator set: the default list with its overlay lines taken off (EMA 9 / EMA 21 / VWAP), the volume row kept — the
 * price region is the default one (tvcPaneLayout reads RSI / MACD only). The overlays are drawn OVER the candles and end at
 * the last bar: on BNAI's flat after-hours bars they hide the last candles, and EMA 9's yellow passes the red-dominant test. */
const PROBE_INDS = TVC_IND_START.filter((i) => i.kind === 'vol').map((i) => ({ ...i }));
try {
  window.localStorage.setItem(TVC_TF_KEY, JSON.stringify(TF));
  window.localStorage.setItem(TVC_IND_KEY, JSON.stringify(PROBE_INDS));
} catch { /* file:// without storage: the defaults */ }

let fetches = 0;
(window as unknown as { fetch: typeof fetch }).fetch = async (url: RequestInfo | URL) => {
  const u = String(url);
  if (u.includes('/chart-maps/tvc/bars/')) {
    fetches += 1;
    const src = u.includes('tf=1m') ? IN.bars1 : IN.bars5;
    const body: Record<string, unknown> = { ...src, refresh_sec: 86400 };
    const before = /[?&]before=(\d+)/.exec(u);
    if (before) {                                  // a scroll-back page: nothing older is held
      const b = src.bars as Record<string, unknown[]>;
      body.bars = Object.fromEntries(Object.keys(b).map((k) => [k, []]));
      body.has_more = false;
    }
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }
  return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
};

const payload = parseGgw(IN.board as never)!;
const found = payload.rows.find((r) => r.symbol === SYM);
if (!found) throw new Error(`symbol ${SYM} not on the board`);
const row = structuredClone(found);
for (const f of row.frames as unknown as { tile?: { lines?: unknown[] } }[]) if (f.tile && Array.isArray(f.tile.lines)) f.tile.lines = [];
const vp = (row as unknown as { vprofile: unknown }).vprofile as never;

const tv = parseTvc(SRC_BARS);
const N = tv ? tv.bars.length : 0;
const VIEW = tv ? tv.view_bars : 0;
const SERVED = tv ? tv.right_gap_bars : NaN;
const ZERO = tvcInitialRange(N, VIEW, 0);
const C0 = ZERO ? ZERO.to - ZERO.from + 1 : NaN;
const GAP = firstGap ? firstGap(SERVED, true, ZERO) : null;
const inds = tvcCleanInds(PROBE_INDS);
const HAS_RSI = inds.some((i) => i.on && i.kind === 'rsi');
const HAS_MACD = inds.some((i) => i.on && i.kind === 'macd');

type Kind = 'house' | 'tv_on' | 'tv_off';
const CELLS: [number, number][] = TF === '5m'
  ? [[825, 545], [615, 360], [615, 268], [490, 225], [490, GGW_FIT_ROW_MIN_PX], [GGW_DENSE_MIN_COL_PX, GGW_FIT_ROW_MIN_PX]]
  : [[825, 545], [GGW_DENSE_MIN_COL_PX, GGW_FIT_ROW_MIN_PX]];
const KINDS: Kind[] = TF === '5m' ? ['house', 'tv_on', 'tv_off'] : ['tv_on', 'tv_off'];
const P2_W = 490;

const css = document.createElement('style');
css.textContent = 'body{margin:0;background:#06080c;color:#e1e4e8;font-family:-apple-system,BlinkMacSystemFont,sans-serif} .cell{position:absolute}';
document.head.appendChild(css);
document.documentElement.setAttribute('data-theme', 'dark');

function OneTile({ kind }: { kind: Kind }) {
  const tile = (
    <GgwVpCtx.Provider value={{ on: kind !== 'tv_off', by: { [SYM]: vp } } as never}>
      <Tile row={row} phone={false} fit removeLabel={null} focused={false} busy={false} compact frames={[TF]} one
            volAvg={false} onStretch={() => {}}
            foot={<GgwVpRefreshFoot sym={SYM} prof={vp} state={null} onRefresh={() => {}} />} />
    </GgwVpCtx.Provider>
  );
  return (
    <MemoryRouter>
      {kind === 'house' ? tile : <TvcScopeContext.Provider value={{ on: true, watch: true, owner: true }}>{tile}</TvcScopeContext.Provider>}
    </MemoryRouter>
  );
}

type Cell = { el: HTMLDivElement; root: Root; kind: Kind; w: number; h: number };
const cells: Cell[] = [];
let y = 0;
for (const [w, h] of CELLS) {
  let x = 0;
  for (const kind of KINDS) {
    const el = document.createElement('div');
    el.className = 'cell ggw-grid ggw-grid--cols1 ggw-grid--fit';
    el.style.cssText = `left:${x}px;top:${y}px;width:${w}px;--ggw-row-h:${h}px;`;
    document.body.appendChild(el);
    const root = createRoot(el);
    root.render(<OneTile kind={kind} />);
    cells.push({ el, root, kind, w, h });
    x += 825 + 16;
  }
  y += h + 16;
}

const r1 = (v: number) => Math.round(v * 10) / 10;
const bb = (e: Element | null, ox = 0, oy = 0) => {
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return [r1(r.left - ox), r1(r.top - oy), r1(r.width), r1(r.height)];
};
const hex = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const UP = hex(GGRC_UP), DOWN = hex(GGRC_DOWN);
function bgOf(el: Element): string {
  for (let e: Element | null = el; e; e = e.parentElement) {
    const c = getComputedStyle(e).backgroundColor;
    const m = /rgba?\(([^)]+)\)/.exec(c);
    if (m) {
      const p = m[1].split(',').map((s) => parseFloat(s));
      if (p.length < 4 || p[3] > 0) return c;
    }
  }
  return getComputedStyle(document.body).backgroundColor;
}

/** The pane canvases (the largest, in DOM order) composited over the tile's own background, as on screen. */
function paneBitmap(el: HTMLElement) {
  const box = el.querySelector('.tvc-canvas');
  if (!box) return null;
  const all = Array.from(box.querySelectorAll('canvas')) as HTMLCanvasElement[];
  if (!all.length) return null;
  const max = Math.max(...all.map((c) => c.width * c.height));
  const group = all.filter((c) => c.width * c.height === max);
  const rect = group[0].getBoundingClientRect();
  const off = document.createElement('canvas');
  off.width = group[0].width;
  off.height = group[0].height;
  const ctx = off.getContext('2d')!;
  ctx.fillStyle = bgOf(group[0]);
  ctx.fillRect(0, 0, off.width, off.height);
  for (const c of group) ctx.drawImage(c, 0, 0);
  return { box: box as HTMLElement, rect, off, data: ctx.getImageData(0, 0, off.width, off.height).data, dpr: off.width / rect.width };
}

type Out = Record<string, unknown> & { kind: Kind; tf: string; cell: number[]; phase: string };
function measure(c: Cell, phase: string): Out {
  const t: Out = { kind: c.kind, tf: TF, cell: [c.el.offsetWidth, c.h], phase };
  if (c.kind === 'house') {
    const g = c.el.querySelector('.ggw-vp');
    const rects = Array.from(c.el.querySelectorAll('.ggw-vp [data-vp-side="buy"]')).map((r) => r.getBoundingClientRect().height).sort((a, b) => a - b);
    const va = c.el.querySelector('[data-vp-va-line]');
    Object.assign(t, {
      tile: bb(c.el.querySelector('.ggw-tile')), svg: bb(c.el.querySelector('svg.cm-svg')), vp: bb(g),
      rowH: rects.length ? Math.round(rects[rects.length >> 1] * 100) / 100 : null, rows: rects.length,
      vpW: va ? Math.round(va.getBoundingClientRect().width) : null,
    });
    return t;
  }
  const pb = paneBitmap(c.el);
  t.msg = (c.el.querySelector('.tvc-msg') as HTMLElement | null)?.innerText ?? null;
  t.dbg = { toolbar: bb(c.el.querySelector('.tvc-toolbar')), notice: (c.el.querySelector('.tvc-notice') as HTMLElement | null)?.innerText ?? null,
    stage: bb(c.el.querySelector('.tvc-stage')), tile: bb(c.el.querySelector('.ggw-tile')), head: bb(c.el.querySelector('.ggw-tile-head')),
    foot: bb(c.el.querySelector('.ggw-vp-foot, .ggw-vpr')), chip: !!c.el.querySelector('[data-testid="tvc-notes-chip"]') };
  if (!pb) { Object.assign(t, { pane: null, lastX: null, green: 0, red: 0 }); return t; }
  const { rect, off, data, dpr } = pb;
  const W = off.width, H = off.height;
  const paneW = rect.width, paneH = rect.height;
  const lay = tvcPaneLayout(HAS_RSI, HAS_MACD, pb.box.clientHeight);
  const regionH = paneH * (1 - lay.price.bottom);
  const rows = Math.min(H, Math.round(regionH * dpr));
  const near = (i: number, k: number[]) => Math.max(Math.abs(data[i] - k[0]), Math.abs(data[i + 1] - k[1]), Math.abs(data[i + 2] - k[2])) <= CANDLE_DIST;
  let lastCol = -1, firstCol = -1;
  for (let x = 0; x < W; x++) {
    let run = 0, best = 0;
    for (let yy = 0; yy < rows; yy++) {
      const i = (yy * W + x) * 4;
      if (near(i, UP) || near(i, DOWN)) { run += 1; if (run > best) best = run; } else run = 0;
    }
    if (best >= CANDLE_RUN) { if (firstCol < 0) firstCol = x; lastCol = x; }
  }
  const lastX = lastCol >= 0 ? (lastCol + 1) / dpr : null;
  const blockLeft = paneW * (1 - GGW_VP_WIDTH_FRAC);
  const blockW = paneW * GGW_VP_WIDTH_FRAC;
  let green = 0, red = 0;
  if (lastX !== null) {
    const x0 = Math.ceil(Math.max(blockLeft, lastX + CLEAR_PX) * dpr);
    for (let yy = 0; yy < rows; yy++) {
      for (let x = x0; x < W; x++) {
        const i = (yy * W + x) * 4;
        const R = data[i], G = data[i + 1], B = data[i + 2];
        if (G - R >= 10 && G - B >= 6) green += 1;
        else if (R - G >= 10 && R - B >= 6) red += 1;
      }
    }
  }
  const across = C0 + (GAP ?? NaN);
  Object.assign(t, {
    pane: [r1(paneW), r1(paneH)], regionH: r1(regionH), dpr,
    lastX: lastX === null ? null : r1(lastX), firstX: firstCol >= 0 ? r1(firstCol / dpr) : null,
    blockLeft: r1(blockLeft), behindPct: lastX === null ? null : r1(Math.max(0, (lastX - blockLeft) / blockW) * 100),
    green, red, readout: bb(c.el.querySelector('.tvc-readout'), rect.left, rect.top),
    n: N, roomLib: !!firstGap, gap: GAP,
    expectedX: GAP === null ? null : r1(paneW * (1 - (GAP + 0.5) / across) - 1),
    barW: GAP === null ? null : paneW / across,
    offGuardX: r1(paneW * (1 - (SERVED + 0.5) / (C0 + SERVED)) - 1),
  });
  (t as Record<string, unknown>).__bitmap = off;
  return t;
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const tvCells = () => cells.filter((c) => c.kind !== 'house');
async function settle() {
  await sleep(1200);
  for (let k = 0; k < 10; k++) {
    if (tvCells().every((c) => { const b = paneBitmap(c.el); return !!b && c.el.querySelector('.tvc-canvas canvas'); })) break;
    await sleep(500);
  }
  await sleep(800);
}

function stitch(list: Out[]): string | null {
  const bms = list.map((t) => (t as Record<string, unknown>).__bitmap as HTMLCanvasElement | undefined).filter(Boolean) as HTMLCanvasElement[];
  if (!bms.length) return null;
  const pad = 24;
  const w = Math.max(...bms.map((b) => b.width));
  const h = bms.reduce((s, b) => s + b.height + pad, 0);
  const cv = document.createElement('canvas');
  cv.width = w; cv.height = h;
  const ctx = cv.getContext('2d')!;
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, w, h);
  let yy = 0;
  list.forEach((t) => {
    const b = (t as Record<string, unknown>).__bitmap as HTMLCanvasElement | undefined;
    if (!b) return;
    ctx.fillStyle = '#e1e4e8'; ctx.font = '16px sans-serif';
    ctx.fillText(`${t.tf} ${t.phase} ${t.cell.join('x')} ${t.kind} · last x ${t.lastX} · block left ${t.blockLeft} · behind ${t.behindPct}%`, 4, yy + 17);
    yy += pad;
    ctx.drawImage(b, 0, yy);
    const dpr = (t.dpr as number) || 2;
    ctx.fillStyle = '#ffffff'; ctx.fillRect(Math.round((t.blockLeft as number) * dpr), yy, 2, 14);
    if (t.lastX != null) { ctx.fillStyle = '#facc15'; ctx.fillRect(Math.round((t.lastX as number) * dpr) - 1, yy, 2, 14); }
    yy += b.height;
  });
  return cv.toDataURL('image/png');
}

(async () => {
  const pre = document.createElement('pre');
  pre.id = 'tvvp-out';
  pre.style.cssText = 'position:absolute;left:0;top:-9999px';
  document.body.appendChild(pre);
  try {
    const tiles: Out[] = [];
    await settle();
    const p1 = cells.map((c) => measure(c, 'P1'));
    tiles.push(...p1);
    const png = stitch(p1.filter((t) => t.kind !== 'house'));

    /* P2 [C1]: the 825 cells resized in place, no new bar list. */
    const wide = cells.filter((c) => c.w === 825);
    for (const w of [P2_W, 825]) {
      for (const c of wide) c.el.style.width = `${w}px`;
      await sleep(1500);
      tiles.push(...wide.map((c) => measure(c, `P2 ${w}`)));
    }

    /* P3 [C2]: the TV 825 tiles unmounted and remounted — held bars at once, then the stub's answer. */
    const f0 = fetches;
    for (const c of wide.filter((x) => x.kind !== 'house')) {
      c.root.unmount();
      c.root = createRoot(c.el);
      c.root.render(<OneTile kind={c.kind} />);
    }
    await settle();
    tiles.push(...wide.filter((c) => c.kind !== 'house').map((c) => measure(c, 'P3')));
    const p3fetch = fetches - f0;

    for (const t of tiles) delete (t as Record<string, unknown>).__bitmap;
    pre.textContent = '@@R@@' + JSON.stringify({
      tf: TF, sym: SYM, dpr: window.devicePixelRatio, n: N, viewBars: VIEW, served: SERVED, frac: GGW_VP_WIDTH_FRAC,
      roomLib: !!firstGap, fetches, p3fetch, tiles, png,
    }) + '@@E@@';
  } catch (e) {
    pre.textContent = '@@R@@' + JSON.stringify({ error: String((e as Error)?.stack || e) }) + '@@E@@';
  }
})();
