/* 📊 PatternChart — the volume-profile layer read off the tile (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view".
 * The REAL PatternChart over the real 2026-11-23 Watch fixture's ZONE 5-min tile. NEGATIVES: the candle / wick / price
 * axis ys are identical with and without `tile.vprofile` (profile rows never move candles, D5); a tile without the field
 * renders byte-identical markup to one with `vprofile: null`. The layer stays within frac × plotW of the right edge at
 * viewW 620 and 1200. */
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import type { CmTile } from '../lib/chartMaps';
import { GGW_VP_WIDTH_FRAC, parseGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';
import { PatternChart } from './PatternChart';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const BASE: CmTile = clone((fixture as any).rows[0].frames.find((f: any) => f.tf === '5m').tile);
const lows = BASE.bars.map((b: any) => b.l as number);
const highs = BASE.bars.map((b: any) => b.h as number);
const LO = Math.min(...lows);
const HI = Math.max(...highs);
/** A 40-row profile from 30% of the candle range BELOW the candles to 10% above them (rows off both sides). */
function profFor(lo: number, hi: number, n = 40): GgwVProfile {
  const span = hi - lo;
  const a = lo - 0.3 * span;
  const b = hi + 0.1 * span;
  const step = (b - a) / n;
  const rows = Array.from({ length: n }, (_, i) => [a + i * step, i < n - 1 ? a + (i + 1) * step : b,
    1000 + ((i * 37) % 11) * 300, 900 + ((i * 53) % 7) * 250]);
  rows[25][2] = 20_000;
  const mid = (i: number) => a + (i + 0.5) * step;
  return parseGgwVProfile({
    rows, poc_i: 25, val_i: 15, vah_i: 32, poc: mid(25), val: mid(15), vah: mid(32), lo: a, hi: b, buy: 1, sell: 1,
    bars: 900, from_et: '2026-11-19 09:30', to_et: '2026-11-20 10:30', prev_session: '2026-11-19', prev_missing: false,
    px_dp: 2, method: 'bar_direction_1m', as_of: '10:31', stale: false, title: 'SERVED TITLE',
    row_text: '{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}', poc_text: 'SERVED POC',
    off_text: { above: '▲ {pct}% ABOVE', below: '▼ {pct}% BELOW' },
  })!;
}
const PROF = profFor(LO, HI);
const chart = (tile: CmTile, viewW?: number) => render(
  <MemoryRouter><PatternChart tile={tile} chartOnly emaStyle="bold" viewW={viewW} /></MemoryRouter>,
);
const withVp = (vp: unknown) => ({ ...clone(BASE), vprofile: vp }) as CmTile;
const outside = (el: Element) => !el.closest('.ggw-vp');
/** The per-render useId token in the glass gradient ids (pc-gge-r1-… / pc-gge-r3-…) is the only thing two renders of the
 *  same props differ in — normalised before comparing markup. */
const norm = (html: string) => html.replace(/pc-gge-[^-"#)]+-/g, 'pc-gge-ID-');
/** Candle groups: a wick `line` then a body `rect`. */
const candleYs = (svg: Element) => Array.from(svg.querySelectorAll('g'))
  .filter((g) => outside(g) && g.children.length === 2 && g.children[0].tagName.toLowerCase() === 'line'
    && g.children[1].tagName.toLowerCase() === 'rect')
  .map((g) => [g.children[0].getAttribute('y1'), g.children[0].getAttribute('y2'), g.children[1].getAttribute('y'),
    g.children[1].getAttribute('height')].join(','));
const linesYs = (svg: Element) => Array.from(svg.querySelectorAll('line')).filter(outside)
  .map((l) => `${l.getAttribute('y1')},${l.getAttribute('y2')}`);
const textYs = (svg: Element) => Array.from(svg.querySelectorAll('text')).filter(outside)
  .map((t) => `${t.getAttribute('y')}:${t.textContent}`);

afterEach(() => cleanup());

describe('📊 PatternChart reads tile.vprofile (no new prop)', () => {
  it('[data-testid="ggw-vp"] only with the field', () => {
    expect(chart(clone(BASE)).container.querySelector('[data-testid="ggw-vp"]')).toBeNull();
    cleanup();
    const { container } = chart(withVp(PROF));
    expect(container.querySelectorAll('[data-testid="ggw-vp"]')).toHaveLength(1);
    // PIN MOVED 2026-11-29 (his pick: stretch to fit) — the scale widens to the whole profile, so no ▲ / ▼ any more.
    expect(container.querySelector('text[data-vp-off]')).toBeNull();
    expect(container.querySelector('line[data-vp-poc-line]')).not.toBeNull();
  });
  it('NEGATIVE the candle rect / wick line ys, every other line and the price-axis texts are identical with and without the field', () => {
    const a = chart(clone(BASE)).container.querySelector('svg')!;
    const A = { c: candleYs(a), l: linesYs(a), t: textYs(a) };
    cleanup();
    // PIN MOVED 2026-11-29 (his pick: stretch to fit) — a profile WIDER than the candles now widens the scale
    // (PatternChart.vprofile_stretch_2026_11_29.test.tsx); identity holds for one INSIDE the candle range.
    const b = chart(withVp(profFor(LO + 0.4 * (HI - LO), HI - 0.2 * (HI - LO)))).container.querySelector('svg')!;
    const B = { c: candleYs(b), l: linesYs(b), t: textYs(b) };
    expect(A.c.length).toBe(BASE.bars.length);
    expect(B).toEqual(A);
    expect(b.getAttribute('viewBox')).toBe(a.getAttribute('viewBox'));
  });
  for (const viewW of [620, 1200]) {
    it(`viewW ${viewW}: the layer stays within frac × plotW of the right end of the plot`, () => {
      const { container } = chart(withVp(PROF), viewW);
      const poc = container.querySelector('line[data-vp-poc-line]')!;
      const plotW = Number(poc.getAttribute('x2'));
      expect(plotW).toBeGreaterThan(0);
      expect(plotW).toBeLessThanOrEqual(viewW);
      const rects = Array.from(container.querySelectorAll('.ggw-vp rect'));
      expect(rects.length).toBeGreaterThan(0);
      for (const r of rects) {
        const x = Number(r.getAttribute('x'));
        expect(x).toBeGreaterThanOrEqual(plotW - GGW_VP_WIDTH_FRAC * plotW - 1e-6);
        expect(x + Number(r.getAttribute('width'))).toBeLessThanOrEqual(plotW + 1e-6);
      }
    });
  }
  it('NEGATIVE a tile without the field renders byte-identical markup to one with vprofile null / undefined', () => {
    const a = norm(chart(clone(BASE)).container.innerHTML);
    cleanup();
    const b = norm(chart(withVp(null)).container.innerHTML);
    cleanup();
    const c = norm(chart(withVp(undefined)).container.innerHTML);
    expect(b).toBe(a);
    expect(c).toBe(a);
    expect(a).not.toContain('ggw-vp');
  });
  it('the layer sits UNDER the candles (drawn before them) and OVER nothing it hides: candles come later in the svg', () => {
    const svg = chart(withVp(PROF)).container.querySelector('svg')!;
    const all = Array.from(svg.querySelectorAll('*'));
    const vpAt = all.indexOf(svg.querySelector('.ggw-vp')!);
    const firstCandle = Array.from(svg.querySelectorAll('g')).find((g) => outside(g) && g.children.length === 2
      && g.children[0].tagName.toLowerCase() === 'line' && g.children[1].tagName.toLowerCase() === 'rect')!;
    expect(vpAt).toBeGreaterThanOrEqual(0);
    expect(all.indexOf(firstCandle)).toBeGreaterThan(vpAt);
    const vol = svg.querySelector('rect.pc-vol');
    if (vol) expect(all.indexOf(vol)).toBeGreaterThan(vpAt);
  });
});
