/* lib/marketSession pickDisplayPrice (2026-12-30): a price that is 0, negative or not finite is a missing price in every
 * session. Before the open the snapshot carries a day close of 0, which printed "$0.00 ▼ 100.00%". */
import { describe, expect, it } from 'vitest';
import { pickDisplayPrice, type LivePrice, type MarketSession } from './marketSession';

const ALL: MarketSession[] = ['pre', 'live', 'after', 'closed'];
const lp = (o: Partial<Record<keyof LivePrice, unknown>>): LivePrice =>
  ({ price: 0, change_pct: null, volume: null, ...o }) as LivePrice;

describe('pickDisplayPrice', () => {
  it('a real pre-market trade shows, against the prior close, with a day close of 0', () => {
    const d = pickDisplayPrice(lp({ price: 0, change_pct: -100, last_trade_price: 10.5, prev_day_close: 10 }), 'pre')!;
    expect(d).toMatchObject({ price: 10.5, source: 'extended' });
    expect(d.change_pct).toBeCloseTo(5, 6);
  });

  it('NEGATIVE: a zero last trade before the open, with a prior close → null, never −100%', () => {
    expect(pickDisplayPrice(lp({ price: 0, change_pct: -100, last_trade_price: 0, prev_day_close: 10 }), 'pre')).toBeNull();
    expect(pickDisplayPrice(lp({ price: 0, change_pct: -100, prev_day_close: 10 }), 'pre')).toBeNull();
  });

  it('NEGATIVE: no usable price in any session → null', () => {
    for (const s of ALL) {
      expect(pickDisplayPrice(undefined, s)).toBeNull();
      for (const bad of [0, -1, NaN, Infinity, -Infinity, null, undefined, '10']) {
        expect(pickDisplayPrice(lp({ price: bad, change_pct: -100, last_trade_price: bad, prev_day_close: 10 }), s)).toBeNull();
      }
    }
  });

  it('a zero last trade falls back to the day close, as a missing one does', () => {
    const a = pickDisplayPrice(lp({ price: 11, last_trade_price: 0, prev_day_close: 10 }), 'after')!;
    expect(a).toEqual(pickDisplayPrice(lp({ price: 11, last_trade_price: null, prev_day_close: 10 }), 'after'));
    expect(a.price).toBe(11);
  });

  it('closed: a day close of 0 falls through to the last trade; without a prior close there is no change', () => {
    expect(pickDisplayPrice(lp({ price: 0, change_pct: -100, last_trade_price: 9, prev_day_close: 10 }), 'closed'))
      .toEqual({ price: 9, change_pct: -10, source: 'extended' });
    for (const prev of [0, null, NaN]) {
      expect(pickDisplayPrice(lp({ price: 0, last_trade_price: 9, prev_day_close: prev }), 'closed'))
        .toEqual({ price: 9, change_pct: null, source: 'extended' });
    }
  });

  it('usable prices read as before: the live and closed day change is the served one', () => {
    const p = lp({ price: 12, change_pct: 1.5, last_trade_price: 12.4, prev_day_close: 11.8 });
    expect(pickDisplayPrice(p, 'live')).toEqual({ price: 12, change_pct: 1.5, source: 'live' });
    expect(pickDisplayPrice(p, 'closed')).toEqual({ price: 12, change_pct: 1.5, source: 'close' });
    expect(pickDisplayPrice(p, 'after')!.price).toBe(12.4);
  });
});
