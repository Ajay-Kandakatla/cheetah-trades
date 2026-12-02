/* 📐 PatternChart — "stretch to fit" while 📊 is on (2026-11-29). Ajay picked it on HIS CALL #8 (D5): while 📊 is on and
 * the tile carries a valid served profile, the price scale widens to the profile's whole range (lowest row lo .. highest
 * row hi), like TradingView, so every row and the POC are on the chart; tall runners draw shorter candles (accepted).
 * The REAL PatternChart over the real 2026-11-23 Watch fixture's ZONE 5-min tile.
 * NEGATIVES: 📊 off (the real useGgwVpTile under a provider with on: false), no profile, no provider (the 🚩 card path)
 * → byte-identical markup to today; junk (NaN edge, inverted row, empty rows, no volume) and a profile INSIDE the candle
 * range → the candle / line / axis ys identical to today. POSITIVE: a profile wider than the candles → every row drawn
 * unclipped inside the plot, the POC line drawn, no ▲ / ▼, shorter candles — on the tile height and the ⤢ height. */
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import type { CmTile } from '../lib/chartMaps';
import { parseGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';
import { volumePaneLayout } from '../lib/volumePane';
import { GgwVpCtx } from '../hooks/useGgwVProfile';
import { useGgwVpTile } from '../hooks/useGgwVProfile';
import { PatternChart } from './PatternChart';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const ROW = (fixture as any).rows[0];
const BASE: CmTile = clone(ROW.frames.find((f: any) => f.tf === '5m').tile);
const SYM: string = ROW.symbol;
const LO = Math.min(...BASE.bars.map((b: any) => b.l as number));
const HI = Math.max(...BASE.bars.map((b: any) => b.h as number));
const S = HI - LO;
const PAD_Y = 10;   // PatternChart's own PAD_Y (not exported; the amdRaids / ctx_vwap tests read it the same way)

/** A served block of n equal rows from a to b, every row traded, POC row 3/4 up. */
function prof(a: number, b: number, n = 40): GgwVProfile {
  const step = (b - a) / n;
  const rows = Array.from({ length: n }, (_, i) => [a + i * step, i < n - 1 ? a + (i + 1) * step : b,
    1000 + ((i * 37) % 11) * 300, 900 + ((i * 53) % 7) * 250]);
  const pi = Math.floor((n * 3) / 4);
  rows[pi][2] = 20_000;
  const mid = (i: number) => a + (i + 0.5) * step;
  return parseGgwVProfile({
    rows, poc_i: pi, val_i: pi - 8, vah_i: Math.min(pi + 6, n - 1), poc: mid(pi), val: mid(pi - 8),
    vah: mid(Math.min(pi + 6, n - 1)), lo: a, hi: b, buy: 1, sell: 1, bars: 900, from_et: '2026-11-19 09:30',
    to_et: '2026-11-20 10:30', prev_session: '2026-11-19', prev_missing: false, px_dp: 2, method: 'bar_direction_1m',
    as_of: '10:31', stale: false, title: 'SERVED TITLE', row_text: '{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}',
    poc_text: 'SERVED POC', off_text: { above: '▲ {pct}% ABOVE', below: '▼ {pct}% BELOW' },
  })!;
}
/** A runner's profile: 60% of the candle range under the lowest low to 15% over the highest high. */
const WIDE = prof(LO - 0.6 * S, HI + 0.15 * S);
const INSIDE = prof(LO + 0.2 * S, HI - 0.2 * S);
const WIDE_LO = WIDE.rows[0].lo;
const WIDE_HI = WIDE.rows[WIDE.rows.length - 1].hi;

const chart = (tile: CmTile, height?: number) => render(
  <MemoryRouter><PatternChart tile={tile} chartOnly emaStyle="bold" height={height} /></MemoryRouter>,
);
const withVp = (vp: unknown) => ({ ...clone(BASE), vprofile: vp }) as CmTile;
const norm = (html: string) => html.replace(/pc-gge-[^-"#)]+-/g, 'pc-gge-ID-');
const outside = (el: Element) => !el.closest('.ggw-vp');
const candles = (svg: Element) => Array.from(svg.querySelectorAll('g'))
  .filter((g) => outside(g) && g.children.length === 2 && g.children[0].tagName.toLowerCase() === 'line'
    && g.children[1].tagName.toLowerCase() === 'rect');
const candleYs = (svg: Element) => candles(svg).map((g) => [g.children[0].getAttribute('y1'),
  g.children[0].getAttribute('y2'), g.children[1].getAttribute('y'), g.children[1].getAttribute('height')].join(','));
const ys = (svg: Element) => ({
  c: candleYs(svg),
  l: Array.from(svg.querySelectorAll('line')).filter(outside).map((l) => `${l.getAttribute('y1')},${l.getAttribute('y2')}`),
  t: Array.from(svg.querySelectorAll('text')).filter(outside).map((t) => `${t.getAttribute('y')}:${t.textContent}`),
});
const wickSum = (svg: Element) => candles(svg).reduce((s, g) =>
  s + Number(g.children[0].getAttribute('y2')) - Number(g.children[0].getAttribute('y1')), 0);
const hasVol = BASE.bars.some((b: any) => Number.isFinite(b.v) && b.v > 0);

/** The 📊 Frame path: the real useGgwVpTile on the tile, under the board's provider (or none). */
function Via({ tile }: { tile: CmTile & { symbol: string } }) {
  const t = useGgwVpTile(tile);
  return <PatternChart tile={t} chartOnly emaStyle="bold" />;
}
const viaBoard = (on: boolean | null) => {
  const t = clone(BASE) as CmTile & { symbol: string };
  t.symbol = SYM;
  const inner = <Via tile={t} />;
  return render(<MemoryRouter>{on == null ? inner
    : <GgwVpCtx.Provider value={{ on, by: { [SYM]: WIDE } }}>{inner}</GgwVpCtx.Provider>}</MemoryRouter>);
};

afterEach(() => cleanup());

describe('📐 stretch to fit while 📊 is on (his pick 2026-11-29)', () => {
  it('the fixture really is a runner case: the profile reaches past the candles on both sides', () => {
    expect(WIDE_LO).toBeLessThan(LO);
    expect(WIDE_HI).toBeGreaterThan(HI);
  });

  it('NEGATIVE 📊 off (provider on: false) → byte-identical markup to the bare tile; on → the candles move', () => {
    const bare = chart(clone(BASE)).container;
    const a = norm(bare.innerHTML);
    const aSvg = bare.querySelector('svg')!;
    const A = ys(aSvg);
    cleanup();
    expect(norm(viaBoard(false).container.innerHTML)).toBe(a);
    cleanup();
    const onSvg = viaBoard(true).container.querySelector('svg')!;
    expect(onSvg.querySelector('[data-testid="ggw-vp"]')).not.toBeNull();
    expect(ys(onSvg).c).not.toEqual(A.c);
  });

  it('NEGATIVE no provider (the 🚩 card / GgCardView path, no context) → byte-identical to the bare tile', () => {
    const a = norm(chart(clone(BASE)).container.innerHTML);
    cleanup();
    expect(norm(viaBoard(null).container.innerHTML)).toBe(a);
  });

  it('NEGATIVE no profile (field absent / null / undefined) → byte-identical markup', () => {
    const a = norm(chart(clone(BASE)).container.innerHTML);
    for (const v of [null, undefined]) {
      cleanup();
      expect(norm(chart(withVp(v)).container.innerHTML)).toBe(a);
    }
  });

  it('NEGATIVE junk (NaN edge, inverted row, empty rows, no volume) → the candle / line / axis ys identical to today', () => {
    const A = ys(chart(clone(BASE)).container.querySelector('svg')!);
    const w = clone(WIDE);
    const junk: Array<[string, unknown]> = [
      ['NaN edge', { ...w, rows: w.rows.map((r, i) => (i === 0 ? { ...r, lo: NaN } : r)) }],
      ['inverted row', { ...w, rows: w.rows.map((r, i) => (i === 5 ? { ...r, lo: r.hi + 1, hi: r.lo } : r)) }],
      ['empty rows', { ...w, rows: [] }],
      ['no volume', { ...w, rows: w.rows.map((r) => ({ ...r, buy: 0, sell: 0 })) }],
      ['not an object', 'junk'],
    ];
    for (const [name, vp] of junk) {
      cleanup();
      expect(ys(chart(withVp(vp)).container.querySelector('svg')!), name).toEqual(A);
    }
  });

  it('NEGATIVE a profile INSIDE the candle range → the domain is unchanged (candle / line / axis ys identical)', () => {
    const A = ys(chart(clone(BASE)).container.querySelector('svg')!);
    cleanup();
    const svg = chart(withVp(INSIDE)).container.querySelector('svg')!;
    expect(svg.querySelector('[data-testid="ggw-vp"]')).not.toBeNull();
    expect(ys(svg)).toEqual(A);
  });

  for (const [name, height] of [['tile (default height)', undefined], ['⤢ expanded (taller)', 480]] as const) {
    it(`${name}: a profile wider than the candles → the domain holds min(row.lo) and max(row.hi); every row drawn unclipped, the POC line, no ▲ / ▼, shorter candles`, () => {
      const base = chart(clone(BASE), height).container.querySelector('svg')!;
      const baseWicks = wickSum(base);
      const baseYs = ys(base);
      cleanup();
      const svg = chart(withVp(WIDE), height).container.querySelector('svg')!;
      const rows = Array.from(svg.querySelectorAll('.ggw-vp g[data-vp-row]'));
      expect(rows).toHaveLength(WIDE.rows.length);
      expect(svg.querySelector('[data-vp-off]')).toBeNull();
      expect(svg.querySelector('line[data-vp-poc-line]')).not.toBeNull();
      // equal-step rows draw equal heights — none clipped at the top or bottom of the plot
      const hs = rows.map((g) => Number(g.querySelector('rect[data-vp-side="sell"]')!.getAttribute('height')));
      for (const h of hs) expect(h).toBeCloseTo(hs[0], 6);
      // the candles' own mapping (y = A + B·price, read off two wicks) puts the profile's ends inside the price pane
      const cs = candles(svg);
      const i = BASE.bars.findIndex((b: any) => b.h === HI);
      const j = BASE.bars.findIndex((b: any) => b.l === LO);
      const yHi = Number(cs[i].children[0].getAttribute('y1'));
      const yLo = Number(cs[j].children[0].getAttribute('y2'));
      const B = (yHi - yLo) / (HI - LO);
      const at = (px: number) => yLo + B * (px - LO);
      const priceH = volumePaneLayout(height ?? 190, PAD_Y, hasVol).priceH;
      expect(at(WIDE_HI)).toBeGreaterThanOrEqual(PAD_Y - 1e-6);
      expect(at(WIDE_LO)).toBeLessThanOrEqual(priceH - PAD_Y + 1e-6);
      // tall runner → shorter candles; the axis ticks moved with them (one mapping)
      expect(wickSum(svg)).toBeLessThan(baseWicks);
      expect(ys(svg).t).not.toEqual(baseYs.t);
    });
  }
});
