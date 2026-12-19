import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import {
  CARD_CHARTS_LS_KEY, CARD_CHART_H, CARD_CHART_VIEW_W, CHARTS_PAST_SCAN_TITLE, ERROR_NOTE, SEPA_CARD_CHARTS_FEATURE_ID,
  STAGE_TURN_MARKER_KIND, cardChartMarks, cardChartTile, emptyNote, loadChartsOn, saveChartsOn, shortHistoryNote,
  validServedTile, type ServedCardTile,
} from './sepaCardChart';
import { pivotTiming } from './pivotTiming';
import { PATTERN_CHART_VIEW_W } from '../components/PatternChart';
import type { SepaCandidate } from '../hooks/useSepa';
import DM_TILE from '../components/__fixtures__/cardChart.dmTile.json';

/* 📈 1-year chart on every /sepa card (Ajay 2026-12-18: "Can you just put the charts on this please from 1 year like
 * duam momentum tab"). The pure side: the served tile's guard (with the index-aligned drop of a bad bar), the card's
 * own PIVOT / STOP / 🆕 marks, the DM default filter, the wording and the toggle. The fixture is ONE real 🏎️ tile
 * (SLS, 2026-12-18) cut to the endpoint's TILE_KEYS. */

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const tileJson = () => clone(DM_TILE) as any;
const served = (): ServedCardTile => validServedTile(tileJson())!;

const WEN_TURN = {
  from_stage: 1, entered_date: '2026-12-09', sessions_ago: 7, back_in_sessions_ago: 7,
  back_in_date: '2026-12-09', as_of: '2026-12-18', path: [1], from_volume_only: false, stage2_sessions: 8,
};

/** The real WEN scan row's fields the marks read (scan_slim 2026-12-18 23:21 ET). */
const WEN = (over: Record<string, unknown> = {}): SepaCandidate => ({
  symbol: 'WEN', last_close: 9.47,
  stage: { stage: 2, label: 'Advancing', dist_200_pct: 25.81 },
  stage_turn: WEN_TURN,
  entry_setup: { type: 'VCP', pivot: 6.7, stop: 6.14 },
  entry_exit: { entry: { status: 'missed_extended', trigger: 6.7, zone_lo: 6.7, zone_hi: 6.87, current: 9.47, distance_pct: 41.34 } },
  vcp: { pivot_buy_price: 6.7, suggested_stop: 6.14 },
  setup_ready: true, is_buyable: false,
  ...over,
} as unknown as SepaCandidate);

/** VRNS: the one setup row whose stop sits above its pivot. */
const VRNS = (): SepaCandidate => ({
  symbol: 'VRNS', last_close: 49.87,
  stage: { stage: 2, label: 'Advancing', dist_200_pct: 27.06 },
  stage_turn: null,
  entry_setup: { type: 'VCP', pivot: 49.1, stop: 49.19 },
  entry_exit: { entry: { status: 'actionable', trigger: 49.1, zone_lo: 49.1, zone_hi: 50.33, current: 49.87 } },
  vcp: { pivot_buy_price: 49.1, suggested_stop: 49.19 },
  setup_ready: true,
} as unknown as SepaCandidate);

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; },
    clear: () => m.clear(),
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    removeItem: (k: string) => { m.delete(k); },
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
  };
}
const throwing = (): Storage => ({
  length: 0, clear() {}, key: () => null, removeItem() {},
  getItem() { throw new Error('blocked'); },
  setItem() { throw new Error('blocked'); },
});

beforeEach(() => { vi.stubGlobal('localStorage', memStorage()); });
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('constants', () => {
  it('8. CARD_CHART_VIEW_W is PatternChart\'s viewBox width; the ids and words are the spec\'s', () => {
    expect(CARD_CHART_VIEW_W).toBe(PATTERN_CHART_VIEW_W);
    expect(CARD_CHART_H).toBe(190);
    expect(SEPA_CARD_CHARTS_FEATURE_ID).toBe('sepa-card-charts-2026-12-18');
    expect(CARD_CHARTS_LS_KEY).toBe('sepa_card_charts');
    expect(STAGE_TURN_MARKER_KIND).toBe('stage_turn');
    expect(CHARTS_PAST_SCAN_TITLE).toBe('Charts show today\'s prices — off while a past scan is open');
  });
});

describe('cardChartTile — positives', () => {
  it('1. keeps the demand band, the first lid, the 🔑 lines and the three curves; appends PIVOT 6.70 / STOP 6.14', () => {
    const t = cardChartTile(served(), WEN());
    expect(t.bands.map((b) => b.kind)).toEqual(['demand', 'supply']);
    expect(t.bands[1].label).toBe('first lid');
    expect(t.lines.filter((l) => l.tone === 'key').map((l) => l.label)).toEqual(['🔑 PWH 16.20', '🔑 PWL 10.10']);
    expect((t.curves || []).map((c) => c.tone)).toEqual(['ema9', 'sma20', 'sma200']);
    expect(t.lines.slice(-2)).toEqual([
      { price: 6.7, label: 'PIVOT 6.70', tone: 'buy' },
      { price: 6.14, label: 'STOP 6.14', tone: 'stop' },
    ]);
    expect(t.bars).toHaveLength(252);
    expect((t as any).vol_avg.period).toBe(50);
    expect(t.symbol).toBe('SLS');
  });

  it('2. a 🆕 row carries the turn marker at its entered date', () => {
    expect(cardChartMarks(WEN()).markers).toEqual([
      { date: '2026-12-09', kind: 'stage_turn', label: '🆕 S1→S2 · Dec 9' },
    ]);
    const t = cardChartTile(served(), WEN());
    expect(t.markers).toContainEqual({ date: '2026-12-09', kind: 'stage_turn', label: '🆕 S1→S2 · Dec 9' });
  });

  it('9. a bad bar is dropped with the same index of every curve and of vol_avg', () => {
    const raw = tileJson();
    raw.bars[100].c = null;
    const before = clone(raw);
    const t = validServedTile(raw)!;
    expect(t.bars).toHaveLength(251);
    expect(t.bars[100].t).toBe(before.bars[101].t);
    expect(t.curves).toHaveLength(3);
    for (let k = 0; k < 3; k += 1) {
      expect(t.curves![k].values).toHaveLength(251);
      expect(t.curves![k].values[100]).toBe(before.curves[k].values[101]);
      expect(t.curves![k].values[99]).toBe(before.curves[k].values[99]);
    }
    expect(t.vol_avg!.values).toHaveLength(251);
    expect(t.vol_avg!.values[100]).toBe(before.vol_avg.values[101]);
    expect(raw).toEqual(before);
  });
});

describe('cardChartMarks / cardChartTile — negatives', () => {
  it('11. no entry_setup (exit.entry only, even with a vcp pivot): no PIVOT / STOP line', () => {
    const row = WEN({ entry_setup: null, entry_exit: { exit: { entry: 9.47 } } });
    expect(cardChartMarks(row).lines).toEqual([]);
    expect(cardChartTile(served(), row).lines.some((l) => /PIVOT|STOP/.test(l.label))).toBe(false);
  });

  it('12. pivot present, stop null / NaN / 0: PIVOT only', () => {
    for (const stop of [null, NaN, 0]) {
      const row = WEN({ entry_setup: { type: 'VCP', pivot: 6.7, stop }, vcp: null });
      expect(cardChartMarks(row).lines).toEqual([{ price: 6.7, label: 'PIVOT 6.70', tone: 'buy' }]);
    }
  });

  it('13. no stage_turn, a malformed turn, or a row the 🆕 tag would not show on: no marker', () => {
    expect(cardChartMarks(WEN({ stage_turn: null })).markers).toEqual([]);
    expect(cardChartMarks(WEN({ stage_turn: undefined })).markers).toEqual([]);
    expect(cardChartMarks(WEN({ stage_turn: { ...WEN_TURN, from_stage: 2 } })).markers).toEqual([]);
    expect(cardChartMarks(WEN({ stage_turn: { ...WEN_TURN, entered_date: '12/09/2026' } })).markers).toEqual([]);
    expect(cardChartMarks(WEN({ stage_turn: { ...WEN_TURN, path: [] } })).markers).toEqual([]);
    expect(cardChartMarks(WEN({ stage: { stage: 3, label: 'Topping', dist_200_pct: 1 } })).markers).toEqual([]);
    expect(cardChartMarks(WEN({ stage: null })).markers).toEqual([]);
  });

  it('14. extended WEN and stop-above-pivot VRNS: both lines drawn with exactly pivotTiming\'s numbers', () => {
    const wen = WEN();
    const pw = pivotTiming(wen);
    expect(pw.state).toBe('EXTENDED');
    expect(cardChartMarks(wen).lines).toEqual([
      { price: pw.pivot, label: 'PIVOT 6.70', tone: 'buy' },
      { price: pw.stop, label: 'STOP 6.14', tone: 'stop' },
    ]);
    const vr = VRNS();
    const pv = pivotTiming(vr);
    expect(pv.stop! > pv.pivot!).toBe(true);
    expect(cardChartMarks(vr).lines).toEqual([
      { price: 49.1, label: 'PIVOT 49.10', tone: 'buy' },
      { price: 49.19, label: 'STOP 49.19', tone: 'stop' },
    ]);
  });

  it('15. a served now line and a served buy-tone line are dropped by the default filter; the card\'s own survive', () => {
    const raw = tileJson();
    raw.lines.push({ price: 11, label: 'BUY 11.00', tone: 'buy' });
    const t = cardChartTile(validServedTile(raw)!, WEN());
    expect(t.lines.some((l) => l.tone === 'now')).toBe(false);
    expect(t.lines.some((l) => l.label === 'BUY 11.00')).toBe(false);
    expect(t.lines.filter((l) => l.tone === 'buy' || l.tone === 'stop').map((l) => l.label))
      .toEqual(['PIVOT 6.70', 'STOP 6.14']);
  });

  it('16. cardChartTile does not mutate its input', () => {
    const s = served();
    const before = clone(s);
    const row = WEN();
    const rowBefore = clone(row);
    cardChartTile(s, row);
    cardChartTile(s, row);
    expect(s).toEqual(before);
    expect(row).toEqual(rowBefore);
  });

  it('17. validServedTile: junk is null; a misaligned curve / vol_avg goes whole on a drop, passes untouched without', () => {
    expect(validServedTile(null)).toBeNull();
    expect(validServedTile('SLS')).toBeNull();
    expect(validServedTile([])).toBeNull();
    expect(validServedTile({ symbol: 'X' })).toBeNull();
    expect(validServedTile({ symbol: 'X', bars: [] })).toBeNull();
    expect(validServedTile({ symbol: 'X', bars: 'nope' })).toBeNull();
    expect(validServedTile({
      symbol: 'X',
      bars: [{ t: '2026-12-18', o: NaN, h: 1, l: 1, c: 1, v: 1 }, { t: 5, o: 1, h: 1, l: 1, c: 1, v: 1 },
        { t: '2026-12-17', o: 1, h: Infinity, l: 1, c: 1, v: 1 }, null],
    })).toBeNull();

    // A bar dropped + a curve one value short + a short vol_avg: that curve is removed, vol_avg is null.
    const raw = tileJson();
    raw.bars[5].o = 'x';
    raw.curves[1].values = raw.curves[1].values.slice(1);
    raw.vol_avg.values = raw.vol_avg.values.slice(2);
    const t = validServedTile(raw)!;
    expect(t.bars).toHaveLength(251);
    expect(t.curves!.map((c) => c.tone)).toEqual(['ema9', 'sma200']);
    expect(t.vol_avg).toBeNull();

    // No bad bar: every array passes at its own length, even a misaligned one.
    const raw2 = tileJson();
    raw2.curves[1].values = raw2.curves[1].values.slice(1);
    const t2 = validServedTile(raw2)!;
    expect(t2.bars).toHaveLength(252);
    expect(t2.curves!.map((c) => c.values.length)).toEqual([252, 251, 252]);
    expect(t2.vol_avg!.values).toHaveLength(252);
    expect(t2.bands).toHaveLength(2);
    expect(t2.lines).toHaveLength(3);

    // Missing arrays become [].
    const t3 = validServedTile({ symbol: 'X', bars: [{ t: '2026-12-18', o: 1, h: 2, l: 0.5, c: 1.5, v: 10 }] })!;
    expect(t3).toEqual({
      symbol: 'X', bars: [{ t: '2026-12-18', o: 1, h: 2, l: 0.5, c: 1.5, v: 10 }],
      bands: [], lines: [], curves: [], markers: [], vol_avg: null,
    });
  });
});

describe('wording', () => {
  it('short history, empty, error', () => {
    expect(shortHistoryNote(90, 252)).toBe('90 sessions of history — under 1 year.');
    expect(shortHistoryNote(252, 252)).toBeNull();
    expect(shortHistoryNote(260, 252)).toBeNull();
    expect(shortHistoryNote(NaN, 252)).toBeNull();
    expect(emptyNote('WEN')).toBe('No price history for WEN yet — no chart.');
    expect(ERROR_NOTE).toBe('Chart did not load — retrying.');
  });
});

describe('📈 Charts toggle storage', () => {
  it('7. loadChartsOn / saveChartsOn round trip', () => {
    saveChartsOn(false);
    expect(window.localStorage.getItem(CARD_CHARTS_LS_KEY)).toBe('off');
    expect(loadChartsOn()).toBe(false);
    saveChartsOn(true);
    expect(window.localStorage.getItem(CARD_CHARTS_LS_KEY)).toBe('on');
    expect(loadChartsOn()).toBe(true);
  });

  it('29. unset, garbage and a throwing localStorage are all true; only \'off\' is false', () => {
    expect(loadChartsOn()).toBe(true);
    window.localStorage.setItem(CARD_CHARTS_LS_KEY, 'garbage');
    expect(loadChartsOn()).toBe(true);
    window.localStorage.setItem(CARD_CHARTS_LS_KEY, 'OFF');
    expect(loadChartsOn()).toBe(true);
    window.localStorage.setItem(CARD_CHARTS_LS_KEY, 'off');
    expect(loadChartsOn()).toBe(false);
    vi.stubGlobal('localStorage', throwing());
    expect(loadChartsOn()).toBe(true);
    expect(() => saveChartsOn(false)).not.toThrow();
  });
});
