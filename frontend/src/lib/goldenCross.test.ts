import { describe, it, expect } from 'vitest';
import {
  GC_ANGLE_MAX, GC_ANGLE_MIN, GC_ANGLE_PARAM, GC_MACD_DEFAULT_ON, GC_MACD_OFF, GC_MACD_ON, GC_MACD_PARAM, GC_TAB,
  fillGc, gcAngleParam, gcMacdParam, parseGcAngle, parseGcMacd, partitionGoldenCross,
  type CmGoldenCrossRead,
} from './goldenCross';

/* 📈 Golden Cross lib (Ajay 2026-12-20: "Show all, I pick" · "May be worth
 * showing MAC D to be over the zero line? to find the right uptrends?").
 * Spec §3.4 / §4 fe-lib. Negatives marked NEG. */

type Tile = { sym: string; golden_cross?: CmGoldenCrossRead | null | unknown };
const rd = (t: Tile) => t.golden_cross as CmGoldenCrossRead | null | undefined;
const tile = (sym: string, state: unknown, angle: unknown, extra: Record<string, unknown> = {}): Tile =>
  ({ sym, golden_cross: { macd: { line: 1, state }, angle_deg: angle, ...extra } as CmGoldenCrossRead });
const syms = (rows: Tile[]) => rows.map((t) => t.sym);
const OFF = { macdOnly: false, minAngle: 0 };

describe('constants', () => {
  it('keys, tokens and the one default', () => {
    expect(GC_TAB).toBe('golden_cross');
    expect(GC_MACD_PARAM).toBe('gc_macd');
    expect(GC_ANGLE_PARAM).toBe('gc_angle');
    expect(GC_MACD_ON).toBe('on');
    expect(GC_MACD_OFF).toBe('off');
    expect(GC_MACD_DEFAULT_ON).toBe(true);
    expect([GC_ANGLE_MIN, GC_ANGLE_MAX]).toEqual([0, 90]);
  });
});

describe('parseGcMacd / gcMacdParam', () => {
  it('absent → the default (ON, his uptrend test)', () => {
    expect(parseGcMacd(null)).toBe(true);
    expect(parseGcMacd(undefined)).toBe(true);
    expect(parseGcMacd(null)).toBe(GC_MACD_DEFAULT_ON);
  });
  it("'on' → ON, 'off' → OFF", () => {
    expect(parseGcMacd('on')).toBe(true);
    expect(parseGcMacd('off')).toBe(false);
  });
  it.each(['ON', '1', 'all', '', 'true', ' on'])('NEG %j → the default', (raw) => {
    expect(parseGcMacd(raw)).toBe(GC_MACD_DEFAULT_ON);
    expect(parseGcMacd(raw, true)).toBe(true);
  });
  it('writers: the default writes nothing, the other state its own word', () => {
    expect(gcMacdParam(true)).toBeNull();
    expect(gcMacdParam(false)).toBe('off');
  });
  it('the one-constant flip: default ON → OFF writes "off"', () => {
    expect(parseGcMacd(null, true)).toBe(true);
    expect(parseGcMacd('off', true)).toBe(false);
    expect(gcMacdParam(true, true)).toBeNull();
    expect(gcMacdParam(false, true)).toBe('off');
  });
  it('round trip under either default', () => {
    for (const def of [false, true]) {
      for (const on of [false, true]) expect(parseGcMacd(gcMacdParam(on, def), def)).toBe(on);
    }
  });
});

describe('parseGcAngle / gcAngleParam', () => {
  it('absent → 0; whole degrees; clamped', () => {
    expect(parseGcAngle(null)).toBe(0);
    expect(parseGcAngle(undefined)).toBe(0);
    expect(parseGcAngle('20')).toBe(20);
    expect(parseGcAngle('20.7')).toBe(20);
    expect(parseGcAngle('400')).toBe(90);
    expect(parseGcAngle('90')).toBe(90);
  });
  it.each(['abc', '-5', 'NaN', '', '  ', 'Infinity', '-Infinity', '20deg'])('NEG %j → 0', (raw) => {
    expect(parseGcAngle(raw)).toBe(0);
  });
  it('writers: 0 / under / junk → null; otherwise the whole number, clamped', () => {
    expect(gcAngleParam(0)).toBeNull();
    expect(gcAngleParam(-3)).toBeNull();
    expect(gcAngleParam(Number.NaN)).toBeNull();
    expect(gcAngleParam(0.6)).toBeNull();
    expect(gcAngleParam(20)).toBe('20');
    expect(gcAngleParam(20.9)).toBe('20');
    expect(gcAngleParam(400)).toBe('90');
    expect(parseGcAngle(gcAngleParam(35))).toBe(35);
  });
});

describe('partitionGoldenCross', () => {
  const tiles: Tile[] = [
    tile('A', 'above', 30),
    tile('B', 'not_above', 25),
    tile('C', 'unknown', 10),
    tile('D', 'above', 5),
    tile('E', 'not_above', 5),
  ];

  it('default (both off) returns the SAME array and hides nothing', () => {
    const p = partitionGoldenCross(tiles, rd, OFF);
    expect(p.rows).toBe(tiles);
    expect(p.hidden).toBe(0);
    expect(p.hiddenMacd).toBe(0);
    expect(p.hiddenAngle).toBe(0);
    expect(p.total).toBe(5);
  });

  it('MACD on hides only not_above, served order kept', () => {
    const p = partitionGoldenCross(tiles, rd, { macdOnly: true, minAngle: 0 });
    expect(syms(p.rows)).toEqual(['A', 'C', 'D']);
    expect(p.hiddenMacd).toBe(2);
    expect(p.hiddenAngle).toBe(0);
    expect(p.hidden).toBe(2);
    expect(p.rows).not.toBe(tiles);
  });

  it('NEG: unknown, missing macd block, junk state and no read are SHOWN, counted apart, never hidden', () => {
    const t: Tile[] = [
      tile('U', 'unknown', 30),
      { sym: 'M', golden_cross: { angle_deg: 30 } },
      { sym: 'MN', golden_cross: { macd: null, angle_deg: 30 } },
      tile('J', 'ABOVE', 30),
      tile('J2', 42, 30),
      { sym: 'N' },
      { sym: 'N2', golden_cross: null },
      { sym: 'N3', golden_cross: 'junk' },
      { sym: 'N4', golden_cross: [1, 2] },
      tile('X', 'not_above', 30),
    ];
    const p = partitionGoldenCross(t, rd, { macdOnly: true, minAngle: 0 });
    expect(syms(p.rows)).toEqual(['U', 'M', 'MN', 'J', 'J2', 'N', 'N2', 'N3', 'N4']);
    expect(p.hidden).toBe(1);
    expect(p.hiddenMacd).toBe(1);
    expect(p.macdUnknown).toBe(5);
    expect(p.noRead).toBe(4);
  });

  it('macdUnknown is counted with the filter off too', () => {
    const p = partitionGoldenCross([tile('U', 'unknown', 3), tile('A', 'above', 3)], rd, OFF);
    expect(p.macdUnknown).toBe(1);
    expect(p.hidden).toBe(0);
  });

  it('angle 20 hides finite angles under 20; NEG keeps exactly 20; keeps a null angle and counts it', () => {
    const t: Tile[] = [
      tile('LOW', 'above', 19.99),
      tile('EQ', 'above', 20),
      tile('HI', 'above', 45),
      tile('NUL', 'above', null),
      tile('STR', 'above', '25'),
      tile('NAN', 'above', Number.NaN),
      { sym: 'MISS', golden_cross: { macd: { state: 'above' } } },
    ];
    const p = partitionGoldenCross(t, rd, { macdOnly: false, minAngle: 20 });
    expect(syms(p.rows)).toEqual(['EQ', 'HI', 'NUL', 'STR', 'NAN', 'MISS']);
    expect(p.hiddenAngle).toBe(1);
    expect(p.angleUnknown).toBe(4);
    expect(p.hidden).toBe(1);
  });

  it('NEG: angleUnknown is not counted while the angle filter is off', () => {
    const p = partitionGoldenCross([tile('NUL', 'above', null)], rd, { macdOnly: true, minAngle: 0 });
    expect(p.angleUnknown).toBe(0);
  });

  it('a row failing both counts once — under MACD', () => {
    const p = partitionGoldenCross([tile('E', 'not_above', 5), tile('D', 'above', 5)], rd,
      { macdOnly: true, minAngle: 20 });
    expect(p.hiddenMacd).toBe(1);
    expect(p.hiddenAngle).toBe(1);
    expect(p.hidden).toBe(2);
    expect(p.rows).toEqual([]);
  });

  it('a MACD-unknown row still meets the angle filter; NEG: once hidden it is NOT counted as unknown', () => {
    const p = partitionGoldenCross([tile('U', 'unknown', 5)], rd, { macdOnly: true, minAngle: 20 });
    expect(p.rows).toEqual([]);
    expect(p.hiddenAngle).toBe(1);
    expect(p.macdUnknown).toBe(0);
  });

  it('NEG: macdUnknown counts only SHOWN rows (angle filter alone, MACD off)', () => {
    const t: Tile[] = [
      tile('UH', 'unknown', 5),
      tile('UK', 'unknown', 30),
      { sym: 'MH', golden_cross: { angle_deg: 5 } },
      { sym: 'MK', golden_cross: { angle_deg: 30 } },
    ];
    const p = partitionGoldenCross(t, rd, { macdOnly: false, minAngle: 20 });
    expect(syms(p.rows)).toEqual(['UK', 'MK']);
    expect(p.hiddenAngle).toBe(2);
    expect(p.macdUnknown).toBe(2);
    expect(p.macdUnknown).toBeLessThanOrEqual(p.rows.length);
  });

  it('negative angle: shown at 0, hidden at 1', () => {
    const t = [tile('NEGA', 'above', -3)];
    expect(syms(partitionGoldenCross(t, rd, { macdOnly: false, minAngle: 0 }).rows)).toEqual(['NEGA']);
    const p1 = partitionGoldenCross(t, rd, { macdOnly: false, minAngle: 1 });
    expect(p1.rows).toEqual([]);
    expect(p1.hiddenAngle).toBe(1);
  });

  it('rows.length + hidden === total and hidden === hiddenMacd + hiddenAngle, every combination', () => {
    const t: Tile[] = [...tiles, { sym: 'N' }, tile('NUL', 'not_above', null), tile('Z', 'above', null)];
    for (const macdOnly of [false, true]) {
      for (const minAngle of [0, 1, 6, 20, 26, 90]) {
        const p = partitionGoldenCross(t, rd, { macdOnly, minAngle });
        expect(p.rows.length + p.hidden).toBe(p.total);
        expect(p.hidden).toBe(p.hiddenMacd + p.hiddenAngle);
        expect(p.macdUnknown + p.noRead).toBeLessThanOrEqual(p.rows.length);
        expect(p.total).toBe(t.length);
        const order = syms(t);
        const idx = syms(p.rows).map((s) => order.indexOf(s));
        expect(idx).toEqual([...idx].sort((a, b) => a - b));
      }
    }
  });

  it("NEG: sma200_dir 'falling' never hides a row", () => {
    const t = [tile('F', 'above', 30, { sma200_dir: 'falling' }), tile('R', 'above', 30, { sma200_dir: 'rising' })];
    for (const opts of [OFF, { macdOnly: true, minAngle: 0 }, { macdOnly: true, minAngle: 20 }]) {
      const p = partitionGoldenCross(t, rd, opts);
      expect(syms(p.rows)).toEqual(['F', 'R']);
      expect(p.hidden).toBe(0);
    }
  });

  it('NEG: a junk minAngle reads as off', () => {
    const p = partitionGoldenCross(tiles, rd, { macdOnly: false, minAngle: Number.NaN });
    expect(p.rows).toBe(tiles);
  });

  it('empty list', () => {
    const p = partitionGoldenCross([] as Tile[], rd, { macdOnly: true, minAngle: 20 });
    expect(p).toMatchObject({ rows: [], total: 0, hidden: 0, noRead: 0 });
  });
});

describe('fillGc', () => {
  it('fills every occurrence of the named keys and nothing else', () => {
    expect(fillGc('{hidden} of {total} · {hidden}', { hidden: 3, total: 7 })).toBe('3 of 7 · 3');
    expect(fillGc('under {deg}°', { deg: 20 })).toBe('under 20°');
    expect(fillGc('{other}', { deg: 1 })).toBe('{other}');
  });
});
