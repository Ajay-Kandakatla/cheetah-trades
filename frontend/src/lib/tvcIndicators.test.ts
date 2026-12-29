/* ⇄ TV-style chart — the indicators lib (tvchart rev 2 §3.4, fe-lib, 2026-12-06). Ajay 2026-12-06: "I will add the
 * indicators manually." NEGATIVES: non-finite inputs never throw, 🌙 bars never counted in VWAP, a null value never
 * reaches the engine as `value: null`, edits that break a rule are ignored, a small box draws no RSI / MACD pane.
 * 2026-12-07 (tvdefault rev 2 §3.2 / §4.1, fe-lib, [relayed]) — Ajay 2026-12-07: "Can you default trading view on the top
 * not the button on the chart itself the house button but on the top. Also make it available on all Gajjals tabs and hide
 * the gajjals audited tab.. Not using it". The start set becomes 9 EMA + 21 EMA + VWAP + volume, built by tvcNewInd;
 * NEGATIVES: a stored [] / volume-only list is kept, no second VWAP / volume on top of it, copies never alias it. */
import { describe, expect, it } from 'vitest';
import { EMA_BASE, EMA_FAST, EMA_SLOW, emaSeries } from './ema';
import { EMA_BOLD } from './chartMaps';
import { VOL_PANE_FRAC, VOL_UP } from './volumePane';
import { GGRC_VWAP_COLOR } from './ggRunChart';
import type { TvcBar } from './tvcBars';
import {
  TVC_IND_KINDS, TVC_IND_MAX, TVC_IND_START, TVC_LEN_MAX, TVC_LEN_MIN, TVC_SUB2_FRAC, TVC_SUB_FRAC, TVC_SUB_MIN_BOX_PX,
  tvcBb, tvcCleanInds, tvcEditInd, tvcEma, tvcIndLabel, tvcLinePoints, tvcMacd, tvcNewInd, tvcSeedEma50, tvcPaneLayout, tvcRsi, tvcSma,
  tvcVwap, type TvcInd,
} from './tvcIndicators';

const close = (a: number | null, b: number, dp = 8) => { expect(a).not.toBeNull(); expect(a as number).toBeCloseTo(b, dp); };

describe('math', () => {
  const xs = Array.from({ length: 40 }, (_, i) => 10 + Math.sin(i / 3) * 2 + i * 0.1);
  it('tvcEma equals the house emaSeries', () => {
    expect(tvcEma(xs, 9)).toEqual(emaSeries(xs, 9));
    expect(tvcEma(xs, 21)).toEqual(emaSeries(xs, 21));
  });
  it('tvcSma: plain rolling mean, null before len', () => {
    expect(tvcSma([1, 2, 3, 4, 5], 3)).toEqual([null, null, 2, 3, 4]);
  });
  it('tvcBb: mid = SMA, bands = ± mult × the POPULATION standard deviation', () => {
    const b = tvcBb([1, 2, 3, 4, 5], 3, 2);
    expect(b.mid).toEqual([null, null, 2, 3, 4]);
    const sd = Math.sqrt(2 / 3);
    close(b.upper[2], 2 + 2 * sd);
    close(b.lower[4], 4 - 2 * sd);
    expect(b.upper[1]).toBeNull();
  });
  it("tvcRsi: Wilder's method, 14 — the StockCharts RSI example closes", () => {
    /* Expected values computed independently with Wilder's smoothing (first average = simple mean of the first 14
     * changes) in Python 3 — see the fe-lib report; rounded to 2 dp. */
    const c = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00,
      46.03, 46.41, 46.22, 45.64, 46.21, 46.25, 45.71, 46.45, 45.78, 45.35, 44.03, 44.18, 44.22, 44.57, 43.42, 42.66, 43.13];
    const want = [70.46, 66.25, 66.48, 69.35, 66.29, 57.92, 62.88, 63.21, 56.01, 62.34, 54.67, 50.39, 40.02, 41.49, 41.9, 45.5,
      37.32, 33.09, 37.79];
    const r = tvcRsi(c, 14);
    expect(r.slice(0, 14).every((v) => v === null)).toBe(true);
    want.forEach((w, k) => close(r[14 + k], w, 2));
  });
  it('tvcRsi: a flat series → null for the first len, then 100 (no loss → 100, as written)', () => {
    const r = tvcRsi(new Array(20).fill(5), 14);
    expect(r.slice(0, 14).every((v) => v === null)).toBe(true);
    expect(r.slice(14).every((v) => v === 100)).toBe(true);
  });
  it('tvcMacd 12/26/9: null until bar 26, signal until bar 34', () => {
    const m = tvcMacd(xs, 12, 26, 9);
    expect(m.macd.findIndex((v) => v != null)).toBe(25);
    expect(m.signal.findIndex((v) => v != null)).toBe(33);
    expect(m.hist.findIndex((v) => v != null)).toBe(33);
    close(m.macd[25], 1.1862734039);
    close(m.signal[33], 0.8561900665);
    close(m.macd[39], 0.5639178189);
    close(m.signal[39], 0.5057423724);
    close(m.hist[39], 0.5639178189 - 0.5057423724);
  });
  it('NEGATIVE: a NaN close → null at that point and no throw; len larger than the series → all null', () => {
    const v = [1, 2, NaN, 4, 5, 6, Infinity, 8];
    expect(() => tvcEma(v, 3)).not.toThrow();
    const e = tvcEma(v, 3);
    expect(e[2]).toBeNull();
    expect(e[6]).toBeNull();
    expect(e[7]).not.toBeNull();
    expect(tvcSma(v, 2)[2]).toBeNull();
    expect(tvcSma(v, 2)[3]).toBeNull();
    expect(tvcSma(v, 2)[5]).toBe(5.5);
    expect(tvcRsi(v, 3)[2]).toBeNull();
    expect(() => tvcMacd(v, 2, 3, 2)).not.toThrow();
    expect(() => tvcBb(v, 3, 2)).not.toThrow();
    for (const f of [tvcEma(xs, 500), tvcSma(xs, 500), tvcRsi(xs, 500), tvcMacd(xs, 100, 200, 9).macd, tvcBb(xs, 500, 2).upper]) {
      expect(f.every((x) => x === null)).toBe(true);
    }
    expect(tvcEma(xs, 0).every((x) => x === null)).toBe(true);
  });
});

describe('tvcVwap — the house rule on these bars [C14]', () => {
  /* Expected values generated ONCE with the house call (gajjala_watch/vwap.py:95):
   *   cd backend && PYTHONPATH=. .venv/bin/python <scratchpad>/tvchart/fe-lib/vwap_fixture.py
   * = daytrading.indicators.vwap_session(rows.assign(session=TAG), session=TAG) on the non-🌙 rows of ROWS below, as
   * 1-MINUTE bars indexed by START (naive UTC). Output:
   * [null, 2.03, 2.0419992503, 2.0667959806, 2.1389086384, 2.1643181637, 2.1638705211, 2.1625871805, 2.1625304353,
   *  null, null, null, 2.3466666667, 2.3746787149, 2.3277293101, 2.3210726977] */
  const ROWS: [string, number, number, number, number, number, TvcBar['s']][] = [
    ['2026-12-03 03:58', 2.00, 2.02, 1.98, 2.01, 1500.0, 'on'],
    ['2026-12-03 04:00', 2.01, 2.05, 2.00, 2.04, 1200.5, 'pre'],
    ['2026-12-03 04:01', 2.04, 2.08, 2.03, 2.07, 800.25, 'pre'],
    ['2026-12-03 09:29', 2.07, 2.10, 2.06, 2.09, 3000.0, 'pre'],
    ['2026-12-03 09:30', 2.09, 2.20, 2.08, 2.18, 25000.0, null],
    ['2026-12-03 09:31', 2.18, 2.25, 2.15, 2.22, 18000.75, null],
    ['2026-12-03 15:59', 2.22, 2.24, 2.12, 2.13, 40000.0, null],
    ['2026-12-03 16:00', 2.13, 2.16, 2.11, 2.15, 5000.0, 'ah'],
    ['2026-12-03 19:59', 2.15, 2.17, 2.14, 2.16, 900.0, 'ah'],
    ['2026-12-03 20:00', 2.16, 2.30, 2.16, 2.28, 7000.0, 'on'],
    ['2026-12-03 23:15', 2.28, 2.31, 2.25, 2.26, 650.0, 'on'],
    ['2026-12-04 04:00', 2.26, 2.27, 2.25, 2.26, 0.0, 'pre'],
    ['2026-12-04 04:01', 2.26, 2.40, 2.26, 2.38, 2200.0, 'pre'],
    ['2026-12-04 09:30', 2.38, 2.50, 2.30, 2.33, 31000.0, null],
    ['2026-12-04 09:31', 2.33, 2.36, 2.21, 2.24, 27000.5, null],
    ['2026-12-04 16:00', 2.24, 2.26, 2.20, 2.21, 4100.0, 'ah'],
  ];
  const HOUSE = [null, 2.03, 2.0419992503, 2.0667959806, 2.1389086384, 2.1643181637, 2.1638705211, 2.1625871805, 2.1625304353,
    null, null, null, 2.3466666667, 2.3746787149, 2.3277293101, 2.3210726977];
  const bars: TvcBar[] = ROWS.map(([when, o, h, l, c, v, s]) => {
    const x = Date.parse(`${when.replace(' ', 'T')}:00Z`) / 1000;
    return { t: x + 5 * 3600, x, o, h, l, c, v, s };
  });
  it('parity with the house vwap_session on a two-date pre / regular / after-hours 1-minute fixture', () => {
    const got = tvcVwap(bars, '1m');
    HOUSE.forEach((w, i) => {
      if (w === null) expect(got[i]).toBeNull();
      else close(got[i], w, 8);
    });
  });
  it('NEGATIVE: 🌙 bars null and not counted; zero volume → null; 1D → all null; a NaN close → null, no throw', () => {
    const got = tvcVwap(bars, '1m');
    expect(got[0]).toBeNull();
    expect(got[9]).toBeNull();
    expect(got[11]).toBeNull();                      // the day's first bar has no volume
    const noOn = tvcVwap(bars.filter((b) => b.s !== 'on'), '1m');
    expect(noOn.filter((x) => x != null)).toEqual(got.filter((x) => x != null));
    expect(tvcVwap(bars, '1D').every((x) => x === null)).toBe(true);
    const bad = bars.map((b, i) => (i === 4 ? { ...b, c: NaN } : b));
    expect(() => tvcVwap(bad, '1m')).not.toThrow();
    expect(tvcVwap(bad, '1m')[4]).toBeNull();
  });
  it('the label says where it is from', () => {
    expect(tvcIndLabel({ id: 'vwap-1', kind: 'vwap', on: true, color: GGRC_VWAP_COLOR })).toBe('VWAP (from these bars)');
  });
});

describe('tvcLinePoints [C5]', () => {
  it('a null / NaN / Infinity value → { time } with NO value key; ragged arrays → the shorter length; never a throw', () => {
    const pts = tvcLinePoints([1, 2, 3, 4, 5], [1.5, null, NaN, Infinity]);
    expect(pts).toHaveLength(4);
    expect(pts[0]).toEqual({ time: 1, value: 1.5 });
    for (const p of pts.slice(1)) {
      expect('value' in p).toBe(false);
    }
    expect(tvcLinePoints([1, 2], [1, 2, 3])).toHaveLength(2);
    expect(() => tvcLinePoints([], [])).not.toThrow();
    expect(JSON.stringify(tvcLinePoints([1, 2], [null, 3]))).not.toContain('null');
  });
  it('an EMA 50 on 30 bars → only whitespace points', () => {
    const v = Array.from({ length: 30 }, (_, i) => i + 1);
    const pts = tvcLinePoints(v, tvcEma(v, 50));
    expect(pts).toHaveLength(30);
    expect(pts.every((p) => !('value' in p))).toBe(true);
  });
});

describe('the indicator list', () => {
  it('kinds: many = ema, sma, bb; one each of vwap, rsi, macd, vol', () => {
    expect(TVC_IND_KINDS.filter((k) => k.many).map((k) => k.kind)).toEqual(['ema', 'sma', 'bb']);
  });
  it('[relayed] TVC_IND_START = what tvcNewInd builds for ema, ema, ema, vwap, vol — 9 / 21 / 50 EMA, VWAP, volume, all on', () => {
    let have: TvcInd[] = [];
    for (const k of ['ema', 'ema', 'ema', 'vwap', 'vol'] as const) have = [...have, tvcNewInd(k, have)!];
    expect(TVC_IND_START).toEqual(have);
    expect(TVC_IND_START).toEqual([
      { id: 'ema-1', kind: 'ema', on: true, color: EMA_BOLD.ema9.color, len: EMA_FAST },
      { id: 'ema-2', kind: 'ema', on: true, color: EMA_BOLD.ema21.color, len: EMA_SLOW },
      { id: 'ema-3', kind: 'ema', on: true, color: EMA_BOLD.ema50.color, len: EMA_BASE },
      { id: 'vwap-1', kind: 'vwap', on: true, color: GGRC_VWAP_COLOR },
      { id: 'vol-1', kind: 'vol', on: true, color: VOL_UP },
    ]);
  });
  it('NEGATIVE [relayed]: no second VWAP / volume on the start set; a fourth EMA is ema-4 on the ladder', () => {
    expect(tvcNewInd('vwap', TVC_IND_START)).toBeNull();
    expect(tvcNewInd('vol', TVC_IND_START)).toBeNull();
    expect(tvcNewInd('ema', TVC_IND_START)).toMatchObject({ id: 'ema-4', len: 200 });
  });
  it('NEGATIVE [relayed]: a stored [] stays []; a stored volume-only list is kept as is; junk → copies that never alias the start set', () => {
    expect(tvcCleanInds([])).toEqual([]);
    const volOnly = [{ id: 'vol-1', kind: 'vol', on: true, color: VOL_UP }];
    expect(tvcCleanInds(JSON.parse(JSON.stringify(volOnly)))).toEqual(volOnly);
    const got = tvcCleanInds(null);
    expect(got).toEqual(TVC_IND_START);
    got[0].len = 3;
    got.push({ id: 'x', kind: 'sma', on: true, color: VOL_UP });
    expect(TVC_IND_START[0].len).toBe(EMA_FAST);
    expect(TVC_IND_START).toHaveLength(5);
    expect(TVC_SUB_MIN_BOX_PX).toBe(140);   // 2026-12-15: his "all of them in a small view"
  });
  it('1st EMA 9 yellow, 2nd 21 purple (read from EMA_BOLD), then 50, then 200; SMA 20; BB 20/2; RSI 14; MACD 12/26/9', () => {
    let have: TvcInd[] = [];
    const add = (k: TvcInd['kind']) => { const i = tvcNewInd(k, have)!; have = [...have, i]; return i; };
    expect(add('ema')).toMatchObject({ len: EMA_FAST, color: EMA_BOLD.ema9.color, on: true });
    expect(add('ema')).toMatchObject({ len: EMA_SLOW, color: EMA_BOLD.ema21.color });
    expect(add('ema')).toMatchObject({ len: 50, color: EMA_BOLD.ema50.color });   // 2026-12-28: the 9 / 21 / 50 trio
    const fourth = add('ema');
    expect(fourth.len).toBe(200);
    expect(Object.values(EMA_BOLD).map((e) => e.color)).not.toContain(fourth.color);
    expect(add('sma').len).toBe(20);
    expect(add('sma').len).toBe(50);
    expect(add('bb')).toMatchObject({ len: 20, mult: 2 });
    expect(add('rsi').len).toBe(14);
    expect(add('macd')).toMatchObject({ fast: 12, slow: 26, signal: 9 });
    expect(add('vwap').color).toBe(GGRC_VWAP_COLOR);
    expect(new Set(have.map((i) => i.id)).size).toBe(have.length);
  });
  it('NEGATIVE: a second VWAP / RSI / MACD / volume → null; at TVC_IND_MAX → null', () => {
    const one = ['vwap', 'rsi', 'macd', 'vol'] as const;
    for (const k of one) {
      const first = tvcNewInd(k, [])!;
      expect(tvcNewInd(k, [first])).toBeNull();
    }
    let have: TvcInd[] = [];
    while (have.length < TVC_IND_MAX) have = [...have, tvcNewInd('ema', have)!];
    expect(tvcNewInd('sma', have)).toBeNull();
  });
  it('tvcEditInd NEGATIVE: length 0 / 501 clamped, 2.5 / NaN ignored; colour "red" / "#12" ignored; fast ≥ slow ignored', () => {
    const e = tvcNewInd('ema', [])!;
    const L = [e];
    expect(tvcEditInd(L, e.id, { len: 0 })[0].len).toBe(TVC_LEN_MIN);
    expect(tvcEditInd(L, e.id, { len: 501 })[0].len).toBe(TVC_LEN_MAX);
    expect(tvcEditInd(L, e.id, { len: 2.5 })[0].len).toBe(EMA_FAST);
    expect(tvcEditInd(L, e.id, { len: NaN })[0].len).toBe(EMA_FAST);
    expect(tvcEditInd(L, e.id, { len: 34 })[0].len).toBe(34);
    expect(tvcEditInd(L, e.id, { color: 'red' })[0].color).toBe(e.color);
    expect(tvcEditInd(L, e.id, { color: '#12' })[0].color).toBe(e.color);
    expect(tvcEditInd(L, e.id, { color: '#AbCdEf' })[0].color).toBe('#AbCdEf');
    expect(tvcEditInd(L, e.id, { id: 'other', kind: 'rsi' } as Partial<TvcInd>)[0]).toMatchObject({ id: e.id, kind: 'ema' });
    const m = tvcNewInd('macd', [])!;
    expect(tvcEditInd([m], m.id, { fast: 26 })[0]).toMatchObject({ fast: 12, slow: 26 });
    expect(tvcEditInd([m], m.id, { slow: 5 })[0]).toMatchObject({ fast: 12, slow: 26 });
    expect(tvcEditInd([m], m.id, { fast: 8, slow: 17, signal: 9 })[0]).toMatchObject({ fast: 8, slow: 17, signal: 9 });
    const b = tvcNewInd('bb', [])!;
    expect(tvcEditInd([b], b.id, { mult: 0 })[0].mult).toBe(0.1);
    expect(tvcEditInd([b], b.id, { mult: 50 })[0].mult).toBe(10);
    expect(tvcEditInd([b], b.id, { mult: NaN })[0].mult).toBe(2);
    expect(tvcEditInd(L, 'nope', { len: 30 })).toEqual(L);
  });
  it('tvcCleanInds: junk JSON → TVC_IND_START; bad items dropped; a stored list round-trips', () => {
    for (const j of [null, undefined, 'x', 3, {}, { a: 1 }]) expect(tvcCleanInds(j)).toEqual(TVC_IND_START);
    const list = [tvcNewInd('ema', [])!];
    list.push(tvcNewInd('rsi', list)!);
    expect(tvcCleanInds(JSON.parse(JSON.stringify(list)))).toEqual(list);
    const junk = tvcCleanInds([{ kind: 'nope', id: 'a' }, { kind: 'ema' }, null, { id: 'r1', kind: 'rsi', len: 9999, color: 'x' },
      { id: 'r2', kind: 'rsi' }, { id: 'm', kind: 'macd', fast: 30, slow: 10 }]);
    expect(junk.map((i) => i.id)).toEqual(['r1', 'm']);
    expect(junk[0]).toMatchObject({ len: TVC_LEN_MAX, on: true });
    expect(junk[1]).toMatchObject({ fast: 12, slow: 26 });
    expect(tvcCleanInds([])).toEqual([]);
  });
});

describe('tvcSeedEma50: one 50 EMA for a list he already saved (2026-12-28)', () => {
  const ema = (len: number, over: Partial<TvcInd> = {}): TvcInd => ({ id: `e${len}`, kind: 'ema', on: true, color: '#123456', len, ...over });
  const vwap = tvcNewInd('vwap', [])!, vol = tvcNewInd('vol', [])!;
  it('goes right after his last EMA, in the trio\'s orange; his own items are the same objects', () => {
    const list = [vwap, ema(9), ema(21), vol];
    const got = tvcSeedEma50(list, false);
    expect(got.map((i) => `${i.kind}${i.len ?? ''}`)).toEqual(['vwap', 'ema9', 'ema21', 'ema50', 'vol']);
    expect(got[3]).toMatchObject({ on: true, color: EMA_BOLD.ema50.color });
    for (const i of list) expect(got).toContain(i);
    expect(new Set(got.map((i) => i.id)).size).toBe(5);
    expect(list).toHaveLength(4);
  });
  it('one EMA on is enough, and the new one is a 50 whatever its place on the ladder', () => {
    expect(tvcSeedEma50([ema(9, { on: false }), ema(21)], false).map((i) => i.len)).toEqual([9, 21, 50]);
    expect(tvcSeedEma50([ema(13)], false)[1]).toMatchObject({ len: EMA_BASE, color: EMA_BOLD.ema50.color });
    expect(tvcSeedEma50([ema(9), ema(21), ema(34), ema(100)], false)[4]).toMatchObject({ len: EMA_BASE, color: EMA_BOLD.ema50.color });
  });
  it('NEGATIVE: marked, empty, no EMA, every EMA off, a 50 already (off too) or a full list → the same object', () => {
    const full = Array.from({ length: TVC_IND_MAX }, (_, i) => ema(60 + i));
    for (const l of [[], [vwap, vol], [ema(9, { on: false }), ema(21, { on: false }), vwap, vol], [ema(9), ema(50)], [ema(9), ema(50, { on: false })], full]) {
      expect(tvcSeedEma50(l, false)).toBe(l);
    }
    const plain = [ema(9)];
    expect(tvcSeedEma50(plain, true)).toBe(plain);
  });
});

describe('tvcPaneLayout [C10]', () => {
  const regions = (L: ReturnType<typeof tvcPaneLayout>) =>
    [L.price, L.vol, L.rsi, L.macd].filter((m): m is { top: number; bottom: number } => !!m).map((m) => [m.top, 1 - m.bottom] as const);
  it('no overlap for all four on/off combinations; fractions as specified', () => {
    for (const [r, m] of [[false, false], [true, false], [false, true], [true, true]] as const) {
      const L = tvcPaneLayout(r, m, 600);
      const rs = regions(L).sort((a, b) => a[0] - b[0]);
      for (let i = 0; i < rs.length; i++) {
        expect(rs[i][0]).toBeLessThan(rs[i][1]);
        if (i) expect(rs[i][0]).toBeGreaterThanOrEqual(rs[i - 1][1] - 1e-12);
      }
      expect(L.hidden).toBe(false);
      expect(!!L.rsi).toBe(r);
      expect(!!L.macd).toBe(m);
    }
    const none = tvcPaneLayout(false, false, 600);
    expect(none.vol).toEqual({ top: 1 - VOL_PANE_FRAC, bottom: 0 });
    expect(none.cuts).toEqual([]);
    const one = tvcPaneLayout(true, false, 600);
    expect(one.rsi).toEqual({ top: 1 - TVC_SUB_FRAC, bottom: 0 });
    expect(one.cuts).toEqual([1 - TVC_SUB_FRAC]);
    const two = tvcPaneLayout(true, true, 600);
    expect(two.macd).toEqual({ top: 1 - TVC_SUB2_FRAC, bottom: 0 });
    expect(two.cuts).toHaveLength(2);
  });
  it('NEGATIVE: a box under TVC_SUB_MIN_BOX_PX with RSI asked → no sub-panes and hidden; with none asked → not hidden', () => {
    const L = tvcPaneLayout(true, true, TVC_SUB_MIN_BOX_PX - 1);
    expect(L.rsi).toBeNull();
    expect(L.macd).toBeNull();
    expect(L.hidden).toBe(true);
    expect(L.cuts).toEqual([]);
    expect(tvcPaneLayout(false, false, TVC_SUB_MIN_BOX_PX - 1).hidden).toBe(false);
    expect(tvcPaneLayout(true, false, NaN).hidden).toBe(true);
    expect(tvcPaneLayout(true, false, TVC_SUB_MIN_BOX_PX).rsi).not.toBeNull();
  });
  it('source guard: tvcIndicators.ts does not name GGW_FIT_ROW_MIN_PX', async () => {
    expect((await import('./tvcIndicators.ts?raw')).default).not.toContain('GGW_FIT_ROW_MIN_PX');
  });
});
