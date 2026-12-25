/* Antonacci tab — the pure helpers (spec antonacci 2026-12-24 §3, §12, WP-J). The fixture is WP-I's own build_reply on
 * the backend test world (backend/tests/test_antonacci_build.py), dumped once. Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import FX from '../components/__fixtures__/antonacci_2026_12_24.json';
import {
  ANT_DASH, ANT_SERIES, ANTONACCI_CAVEAT_FALLBACK, ANTONACCI_SUBTITLE, ANT_PARSE_ERROR, ENTRY_MARK, EXIT_CHANNEL_TAG, EXIT_MARK,
  antChartTile, antLegend, cardTitleRest, chartHeaderLine, houseMarketLine, parseAntonacci, spyBillLine,
  type AntChart,
} from './antonacci';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const good = () => clone(FX.good) as any;
const etf = (): AntChart => clone(FX.good.charts.XBI) as any;
const stock = (): AntChart => clone(FX.good.charts.CART) as any;

describe('parseAntonacci', () => {
  it('a served board parses as ready', () => {
    const p = parseAntonacci(good());
    expect(p.phase).toBe('ready');
    expect(p.reply?.cards.map((c) => c.symbol)).toEqual(['CART']);
  });
  it('off is its own phase', () => {
    expect(parseAntonacci(FX.off).phase).toBe('off');
  });
  it('N: a served error is an error with its reason, never an empty board', () => {
    const p = parseAntonacci({ state: 'error', reason: 'price store not readable: x' });
    expect(p).toEqual({ phase: 'error', reply: null, reason: 'price store not readable: x' });
  });
  it.each([
    ['null', null],
    ['a list', []],
    ['unknown state', { ...FX.good, state: 'warming' }],
    ['cards missing', { ...FX.good, cards: undefined }],
    ['folds missing a list', { ...FX.good, folds: { blocked_by_market: [] } }],
    ['universe rows missing', { ...FX.good, universe: {} }],
    ['reads missing', { ...FX.good, reads: undefined }],
    ['a card with no face', { ...FX.good, cards: [{ ...FX.good.cards[0], face: undefined }] }],
    ['a card with no deal words', { ...FX.good, cards: [{ ...FX.good.cards[0], deal: { ok: true } }] }],
  ])('N: %s is a parse error, not an empty board', (_n, raw) => {
    const p = parseAntonacci(clone(raw));
    expect(p.phase).toBe('error');
    expect(p.reply).toBeNull();
    expect(p.reason).toBe(ANT_PARSE_ERROR);
  });
});

describe('words', () => {
  it('the subtitle is the task\'s, verbatim', () => {
    expect(ANTONACCI_SUBTITLE).toBe('Pounce stock-selection adaptation — not Antonacci\'s original ETF strategy');
  });
  it('the fallback caveat carries the same paper numbers as the served one (7.7% vs 10.0%, p25)', () => {
    for (const s of [ANTONACCI_CAVEAT_FALLBACK, FX.good.info.caveat]) {
      expect(s).toMatch(/7\.7%/);
      expect(s).toMatch(/10\.0%/);
      expect(s).toMatch(/p25/);
    }
  });
  it('both market reads by name', () => {
    expect(spyBillLine(FX.good.reads.spy_vs_bill)).toBe('SPY vs bill: risk-on');
    expect(houseMarketLine(FX.good.reads.house_market)).toBe('House market state: no correction');
    expect(houseMarketLine({ state: 'correction' })).toBe('House market state: correction');
  });
  it('N: an unknown SPY read never reads as risk-on; an unread house state never reads as clear', () => {
    expect(spyBillLine({ state: 'unknown', reason: 'Treasury-bill rate not loaded' })).toBe('SPY vs bill not known (Treasury-bill rate not loaded)');
    expect(spyBillLine({ state: 'unknown', text: 'SPY vs bill: risk-on' })).not.toMatch(/risk-on/);
    expect(spyBillLine(null)).toBe('SPY vs bill not known');
    expect(houseMarketLine({ state: 'unknown', reason: 'house market state not read yet' })).toBe('House market state: house market state not read yet');
    expect(houseMarketLine(undefined)).not.toMatch(/no correction/);
  });
  it('card line 1 built from the fields reads as the served face line 1', () => {
    const c = FX.good.cards[0] as any;
    expect(c.symbol + cardTitleRest(c)).toBe(c.face[0]);
  });
  it('the chart header: status, first confirmed date, stop, distance to stop, 12-1', () => {
    expect(chartHeaderLine(etf())).toBe('ACTIVE · in trend since 2026-11-30 · stop 148.79 (5.3% below close) · 12-1 +25.6%');
    expect(chartHeaderLine(stock())).toBe('Ready · SST stop 55.59 (1.6% below close) · 12-1 +27.4% · channel in trend since 2026-10-09'
      + ' · channel stop 56.00 (channel, display only)');
  });
  it('N: an inactive ETF prints no stop and no trend date', () => {
    const c = etf();
    c.header = { ...c.header, status: 'inactive', first_confirmed: null };
    expect(chartHeaderLine(c)).toBe('INACTIVE · inactive · 12-1 +25.6%');
  });
});

describe('antChartTile: only this rule\'s lines, from the served series', () => {
  it('ETF: 252 closed daily bars with volume, the six served lines, entry and exit markers', () => {
    const ch = etf();
    const t = antChartTile(ch)!;
    expect(t.bars).toHaveLength(252);
    expect(t.bars.every((b) => b.v > 0)).toBe(true);
    expect(t.bars[t.bars.length - 1]).toMatchObject({ t: '2026-12-24', c: 157.14 });
    expect((t.curves || []).map((c) => c.label)).toEqual(['EMA20', 'KC up', 'KC lo', 'DC20 hi', 'DC40 lo', 'stop']);
    const e20 = t.curves!.find((c) => c.label === 'EMA20')!;
    expect(e20.values[251]).toBe(ch.bars[251].ema20);
    expect(t.markers.filter((m) => m.kind === 'buy').length).toBe(ch.markers.filter((m) => m.kind === 'entry').length);
    expect(t.markers.filter((m) => m.kind === 'sell').length).toBe(ch.markers.filter((m) => m.kind === 'exit').length);
    expect(t.markers.find((m) => m.kind === 'buy')!.label).toBe(ENTRY_MARK);
    expect(t.markers.find((m) => m.kind === 'sell')!.label).toBe(EXIT_MARK);
    expect(t.lines).toEqual([]);
    expect(t.bands).toEqual([]);
  });
  it('N: no generic moving average ever: no 9 / 21 / 50 / 150 / 200 tone or label', () => {
    for (const ch of [etf(), stock()]) {
      const t = antChartTile(ch)!;
      for (const c of t.curves || []) {
        expect(c.label).not.toMatch(/\b(9|21|50|150|200)\b/);
        expect(['ema9', 'ema21', 'sma20', 'sma200', 'ema50', 'ema150']).not.toContain(c.tone);
      }
    }
  });
  it('N: a line the server does not list is not drawn, even when its series is present', () => {
    const ch = etf();
    ch.lines = ch.lines.filter((k) => k !== 'donchian_dn40');
    expect(antChartTile(ch)!.curves!.map((c) => c.label)).not.toContain('DC40 lo');
  });
  it('N: an unknown served key draws nothing', () => {
    const ch = etf();
    ch.lines = [...ch.lines, 'sma200'];
    (ch.bars[0] as any).sma200 = 100;
    expect(antChartTile(ch)!.curves).toHaveLength(6);
  });
  it('the ratcheting stop is drawn only on bars in trend (a gap elsewhere, never joined)', () => {
    const ch = etf();
    const stop = antChartTile(ch)!.curves!.find((c) => c.label === 'stop')!;
    ch.bars.forEach((b, i) => {
      if (!b.in_trend) expect(stop.values[i]).toBeNull();
    });
    expect(ch.bars.some((b) => !b.in_trend)).toBe(true);
    expect(stop.values.some((v) => v != null)).toBe(true);
  });
  it('N: a stop value served on a bar out of trend is still not drawn', () => {
    const ch = etf();
    const i = ch.bars.findIndex((b) => !b.in_trend);
    ch.bars[i].stop = 123.45;
    expect(antChartTile(ch)!.curves!.find((c) => c.label === 'stop')!.values[i]).toBeNull();
  });
  it('stock (refix 12-25): the channel stop and its exits are drawn, display only; SST pivot and stop are the levels', () => {
    const ch = stock();
    const t = antChartTile(ch)!;
    expect(t.curves!.map((c) => c.label)).toEqual(['EMA20', 'KC up', 'KC lo', 'DC20 hi', 'DC40 lo', 'ch stop']);
    const cs = t.curves!.find((c) => c.label === 'ch stop')!;
    expect(cs.tone).toBe(ANT_SERIES.channel_stop.tone);
    expect(cs.tone).not.toBe('stop');                    // never the trade stop's red
    expect(cs.step).toBe(true);
    ch.bars.forEach((b, i) => expect(cs.values[i]).toBe(b.in_trend ? b.channel_stop ?? null : null));
    const exits = ch.markers.filter((m) => m.kind === 'exit');
    expect(exits.length).toBe(4);
    const sells = t.markers.filter((m) => m.kind === 'sell');
    expect(sells.map((m) => m.date)).toEqual(exits.map((m) => m.date));
    expect(sells.every((m) => m.label === `${EXIT_MARK} ${EXIT_CHANNEL_TAG}`)).toBe(true);
    expect(t.lines).toEqual([
      { price: 58.34, label: 'PIVOT 58.34', tone: 'buy' },
      { price: 55.59, label: 'SST STOP 55.59', tone: 'stop' },
    ]);
  });
  it('N: a stock chart that still carries a bare `stop` series draws no red stop curve (the trade stop is SST\'s level)', () => {
    const ch = stock();
    ch.bars = ch.bars.map((b) => ({ ...b, stop: 50, in_trend: true }));
    ch.lines = [...ch.lines, 'stop'];
    const t = antChartTile(ch)!;
    expect(t.curves!.some((c) => c.tone === 'stop')).toBe(false);
  });
  it('N: an exit with no served `display` keeps the bare ▼ (only the served words add the tag)', () => {
    const ch = stock();
    ch.markers = ch.markers.map((m) => { const { display, ...rest } = m as any; return rest; });
    expect(antChartTile(ch)!.markers.filter((m) => m.kind === 'sell').every((m) => m.label === EXIT_MARK)).toBe(true);
  });
  it('curve looks (refix 12-25): Keltner band shaded to the served lower edge, Donchian 20 dashed, stop stepped', () => {
    const ch = etf();
    const t = antChartTile(ch)!;
    const by = Object.fromEntries(t.curves!.map((c) => [c.label, c]));
    expect(by['KC up'].fillTo).toEqual(ch.bars.map((b) => b.keltner_lo ?? null));
    expect(by['DC20 hi'].dash).toBe(ANT_DASH);
    expect(by.stop.step).toBe(true);
    for (const l of ['EMA20', 'KC lo', 'DC40 lo']) {
      expect(by[l].fillTo).toBeUndefined();
      expect(by[l].dash).toBeUndefined();
      expect(by[l].step).toBeUndefined();
    }
    expect(by['KC up'].step).toBeUndefined();
    expect(by['DC20 hi'].fillTo).toBeUndefined();
  });
  it('N: no shade when the server does not list the lower Keltner edge', () => {
    const ch = etf();
    ch.lines = ch.lines.filter((k) => k !== 'keltner_lo');
    expect(antChartTile(ch)!.curves!.find((c) => c.label === 'KC up')!.fillTo).toBeUndefined();
  });
  it('N: a bar with a missing price is dropped with its curve values (nothing shifts)', () => {
    const ch = etf();
    ch.bars[100].h = null;
    const t = antChartTile(ch)!;
    expect(t.bars).toHaveLength(251);
    const e20 = t.curves!.find((c) => c.label === 'EMA20')!;
    expect(e20.values).toHaveLength(251);
    expect(e20.values[100]).toBe(ch.bars[101].ema20);
  });
  it('N: no bars, junk, or a marker off the chart draw nothing / are dropped', () => {
    expect(antChartTile(null)).toBeNull();
    expect(antChartTile({ ...etf(), bars: [] })).toBeNull();
    expect(antChartTile({ ...etf(), bars: [{ d: 'x', o: null, h: 1, l: 1, c: 1, v: 1 }] } as any)).toBeNull();
    const ch = etf();
    ch.markers = [{ kind: 'entry', date: '1999-01-04' }];
    expect(antChartTile(ch)!.markers).toEqual([]);
  });
  it('never mutates the served chart', () => {
    const ch = etf();
    const before = JSON.stringify(ch);
    antChartTile(ch);
    antLegend(ch);
    expect(JSON.stringify(ch)).toBe(before);
  });
});

describe('antLegend', () => {
  it('one entry per drawn line in the served words; the lower Keltner edge is display only, not the stop', () => {
    const l = antLegend(etf());
    expect(l.map((x) => x.key)).toEqual(['ema20', 'keltner_up', 'keltner_lo', 'donchian_up', 'donchian_dn40', 'stop', 'markers', 'frame']);
    expect(l.find((x) => x.key === 'keltner_lo')!.text).toMatch(/display only, NOT the stop/);
    expect(l.find((x) => x.key === 'frame')!.text).toMatch(/closed daily bars/);
  });
  it('N: the Keltner lower edge never shares the stop colour', () => {
    expect(ANT_SERIES.keltner_lo.swatch).not.toBe(ANT_SERIES.stop.swatch);
    expect(ANT_SERIES.keltner_lo.tone).not.toBe(ANT_SERIES.stop.tone);
  });
  it('stock: the channel stop says display only, SST\'s structural stop has its own entry, the exits say channel', () => {
    const leg = antLegend(stock());
    expect(leg.find((x) => x.key === 'stop')).toBeUndefined();
    expect(leg.find((x) => x.key === 'channel_stop')!.text).toMatch(/channel, display only: NOT the trade stop/);
    expect(leg.find((x) => x.key === 'sst_stop')!.text).toMatch(/SEPA Short Term structural stop: the trade stop/);
    expect(leg.find((x) => x.key === 'markers')!.text).toMatch(/channel stop \(channel, display only\)/);
  });
  it('N: an ETF legend has no SST stop entry and no channel-stop entry', () => {
    const leg = antLegend(etf());
    expect(leg.map((x) => x.key)).not.toContain('sst_stop');
    expect(leg.map((x) => x.key)).not.toContain('channel_stop');
  });
});
