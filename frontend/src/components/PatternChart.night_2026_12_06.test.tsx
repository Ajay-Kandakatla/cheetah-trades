/* 🌙 2026-12-06 (SPEC overnight §3.4, WP fe-watch-night) — PatternChart draws the served overnight band. Ajay: "Over night
 * trading is enabled in US from tonight.. So Massive must be providing current date too for us.." · "I am talking about
 * Gajjala's watch list". The served shade of kind "night" → a rect with data-shade="night", PC_NIGHT_FILL /
 * PC_NIGHT_OPACITY; night bars keep the extended-hours dim; the 9 / 21 curves (served with trailing nulls) draw no point
 * in the night slots; the hover over a night bar reads "· 🌙 overnight". NEGATIVES: `pre` / `ah` rects keep var(--ink)
 * at 0.06; a chart with no night shade draws no tinted rect; ah / pre hover words unchanged. Every number below is the
 * hand-built fixture's (never a measured payload). */
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart, PC_NIGHT_FILL, PC_NIGHT_OPACITY } from './PatternChart';
import { ONE_MIN_EXT_OPACITY, type CmAxis, type CmTile } from '../lib/chartMaps';
import { ggwNightBoardAt } from './__fixtures__/ggw_night_handbuilt_2026_12_06';

afterEach(() => cleanup());

const frameOf = (sym: string, tf: string) => {
  const r = ggwNightBoardAt().rows.find((x: any) => x.symbol === sym);
  const f = r.frames.find((x: any) => x.tf === tf);
  return { tile: f.tile as CmTile, axis: f.axis as CmAxis };
};
const draw = (sym: string, tf: string, props: Record<string, unknown> = {}) => {
  const { tile, axis } = frameOf(sym, tf);
  return render(<MemoryRouter><PatternChart tile={tile} axis={axis} chartOnly {...props} /></MemoryRouter>);
};
const readTip = (svg: SVGSVGElement) => {
  const g = svg.querySelector('g[pointer-events="none"]');
  if (!g) return null;
  const box = Array.from(g.querySelectorAll('g > rect')).find((r) => r.getAttribute('rx') === '4');
  return box ? Array.from(box.parentElement!.querySelectorAll('text')).map((t) => t.textContent || '') : null;
};
const sweep = (svg: SVGSVGElement): string[] => {
  (svg as any).getBoundingClientRect = () => ({ left: 0, top: 0, width: 620, height: 190, right: 620, bottom: 190, x: 0, y: 0 });
  const firsts = new Set<string>();
  for (let x = 0; x < 620; x += 1) {
    fireEvent.mouseMove(svg, { clientX: x, clientY: 60 });
    const tip = readTip(svg);
    if (tip) firsts.add(tip[0]);
  }
  return Array.from(firsts);
};

describe('🌙 the night band', () => {
  it('the look values', () => {
    expect(PC_NIGHT_FILL).toBe('var(--accent-night, #6f7bd9)');
    expect(PC_NIGHT_OPACITY).toBe(0.13);
  });
  for (const tf of ['1m', '5m', '15m']) {
    it(`${tf}: ONE night rect, tinted; pre / ah rects keep var(--ink) at 0.06`, () => {
      const { container } = draw('JEM', tf);
      const rects = Array.from(container.querySelectorAll('rect.pc-ext'));
      const night = rects.filter((r) => r.getAttribute('data-shade') === 'night');
      expect(night).toHaveLength(1);
      expect(night[0].getAttribute('fill')).toBe(PC_NIGHT_FILL);
      expect(night[0].getAttribute('opacity')).toBe(String(PC_NIGHT_OPACITY));
      const others = rects.filter((r) => r.getAttribute('data-shade') !== 'night');
      expect(others.map((r) => r.getAttribute('data-shade')).sort()).toEqual(['ah', 'pre']);
      for (const r of others) {
        expect(r.getAttribute('fill')!.startsWith('var(--ink')).toBe(true);
        expect(r.getAttribute('opacity')).toBe('0.06');
      }
      // the band sits right of the ah band (Friday 20:00 → night, no hole)
      const ah = others.find((r) => r.getAttribute('data-shade') === 'ah')!;
      expect(Number(night[0].getAttribute('x'))).toBeGreaterThan(Number(ah.getAttribute('x')));
    });
  }
  it('NEGATIVE: a chart with no night shade (ABTS, not merged) draws no tinted rect', () => {
    const { container } = draw('ABTS', '5m');
    const rects = Array.from(container.querySelectorAll('rect.pc-ext'));
    expect(rects.length).toBe(2);
    expect(container.querySelector('rect.pc-ext[data-shade="night"]')).toBeNull();
    expect(container.innerHTML).not.toContain('accent-night');
    for (const r of rects) expect(r.getAttribute('opacity')).toBe('0.06');
  });
});

describe('🌙 night bars and curves', () => {
  it('the night candles keep the extended-hours dim (1-min look), like ah / pre', () => {
    const { container } = draw('JEM', '1m', { candleLook: '1m' });
    const groups = Array.from(container.querySelectorAll('g.pc-candle-1m'));
    expect(groups).toHaveLength(7);
    const ops = groups.map((g) => Number(g.getAttribute('opacity')));
    for (const o of ops) expect(o).toBeCloseTo(ONE_MIN_EXT_OPACITY, 9);   // 4 ah + 3 night, one dim
  });
  it('a curve with trailing nulls draws no point in the night slots', () => {
    const { tile } = frameOf('JEM', '5m');
    const nonNull = tile.curves![0].values.filter((v) => v != null).length;
    expect(nonNull).toBe(tile.bars.length - 3);
    const { container } = draw('JEM', '5m', { emaStyle: 'bold' });
    const pts = Array.from(container.querySelectorAll('polyline.pc-ema-bold-ema9'))
      .flatMap((p) => p.getAttribute('points')!.trim().split(/\s+/));
    expect(pts).toHaveLength(nonNull);
    // the last drawn point sits LEFT of the night band
    const band = container.querySelector('rect.pc-ext[data-shade="night"]')!;
    const lastX = Math.max(...pts.map((p) => Number(p.split(',')[0])));
    expect(lastX).toBeLessThan(Number(band.getAttribute('x')));
  });
});

describe('🌙 hover', () => {
  it('a night bar reads "· 🌙 overnight"; the ah bars keep "· AH"', () => {
    const { container } = draw('JEM', '5m');
    const firsts = sweep(container.querySelector('svg')!);
    expect(firsts.some((l) => l.startsWith('2026-12-06 ') && l.endsWith(' · 🌙 overnight'))).toBe(true);
    expect(firsts.some((l) => l.startsWith('2026-12-04 ') && l.endsWith(' · AH'))).toBe(true);
    expect(firsts.filter((l) => l.startsWith('2026-12-04 ')).every((l) => !l.includes('🌙'))).toBe(true);
  });
  it('NEGATIVE: a chart without night bars never says overnight', () => {
    const { container } = draw('ABTS', '5m');
    expect(sweep(container.querySelector('svg')!).some((l) => l.includes('🌙'))).toBe(false);
  });
});
