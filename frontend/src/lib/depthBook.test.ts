/* depthBook — 📖 IBKR order book parsers, heat store and ladder helpers (2026-11-29, spec l2book rev 2 §3.11, WP fe-book).
 * Ajay: "Let's do IBKR with API please". 🔴 outside Gajjala; DISPLAY ONLY, UNMEASURED, READ-ONLY.
 * NEGATIVES: junk / missing symbol → null; NaN levels dropped; string numbers refused; non-string venues dropped; junk
 * step_s → the store step; empty fresh → the SAME array; only the 4,001st column pushes one out; empty store → null. */
import { describe, expect, it } from 'vitest';
import type { GgwRow } from './gajjalaWatch';
import type { GgwLiveSym } from './ggwLive';
import {
  DEPTH_COLS_MAX, DEPTH_HB_EVENT, DEPTH_RETRY_DELAYS_MS, DEPTH_STORE_STEP_S, depthBarPct, depthBookPath,
  depthHistoryPath, depthHistorySince, depthLastMark, depthLastPrice, depthPriceText, depthSizeText, depthStreamPath,
  DEPTH_UI, depthReleasePath, depthLevelsText, depthThinText, DEPTH_THIN_LEVELS, depthSourceText, depthStaleText, depthSubscribePath, depthUpsertCols, parseDepthBook, parseDepthHistory, parseDepthSubscribe, type DepthCol,
} from './depthBook';

function fullBook(over: Record<string, unknown> = {}) {
  return {
    symbol: 'AAPL', state: 'ok', text: null, provider: 'fake', fake: true, banner: 'FAKE FEED', rev: 'ab:3', seq: 41,
    as_of_et: '10:31:02 ET', stale_as_of_et: null, num_rows: 20,
    bids: [
      { price: 100.0, size: 300, cum: 300, venues: [{ mm: 'NSDQ', size: 200 }, { mm: 'ARCA', size: 100 }] },
      { price: 99.99, size: 500, cum: 800, venues: [] },
    ],
    asks: [
      { price: 100.01, size: 200, cum: 200, venues: [{ mm: 'NSDQ', size: 200 }] },
      { price: 100.02, size: 900, cum: 1100, venues: [] },
    ],
    best_bid: 100.0, best_ask: 100.01, mid: 100.005, spread: 0.01, spread_pct: 0.01, crossed: false,
    agg: {
      levels: 10, bid_total: 800, ask_total: 1100, imbalance_pct: -15.8,
      largest_bid: [{ price: 99.99, size: 500 }], largest_ask: [{ price: 100.02, size: 900 }],
      added_bid: 100, pulled_bid: 0, added_ask: null, pulled_ask: null, note: 'served pulled note',
    },
    col_seq: 120, venues_seen: ['ARCA', 'NSDQ'], venues_note: null, sanity_note: 'served sanity note',
    ib_text: null, honesty: 'served honesty', coverage: 'served coverage',
    ...over,
  };
}
const col = (t: number, dt = 15): DepthCol => ({ t, dt, bp: [99.99, 100], bs: [5, 3], ap: [100.01], as: [2] });

describe('paths and constants', () => {
  it('encodes the symbol; history adds since / step only when finite', () => {
    expect(depthSubscribePath('BRK.B')).toBe('/orderflow/depth/BRK.B/subscribe');
    expect(depthBookPath('A/B')).toBe('/orderflow/depth/A%2FB/book');
    expect(depthStreamPath('AAPL')).toBe('/orderflow/depth/AAPL/stream');
    expect(depthHistoryPath('AAPL', 100, 15)).toBe('/orderflow/depth/AAPL/history?since=100&step=15');
    expect(depthHistoryPath('AAPL', null, 15)).toBe('/orderflow/depth/AAPL/history?step=15');
    expect(depthHistoryPath('AAPL', NaN, Infinity)).toBe('/orderflow/depth/AAPL/history');
  });
  it('C3: five retries, 68 s in all; the heartbeat name', () => {
    expect([...DEPTH_RETRY_DELAYS_MS]).toEqual([3000, 5000, 10000, 20000, 30000]);
    expect(DEPTH_RETRY_DELAYS_MS.reduce((a, b) => a + b, 0)).toBe(68000);
    expect(DEPTH_HB_EVENT).toBe('hb');
  });
});

describe('source, not-live time and the release path (2026-12-29, spec shared-expand rev 2 §3.9)', () => {
  it('stale_as_of_et is parsed; the sentence prints only when no live stamp stands beside it', () => {
    const b = parseDepthBook(fullBook({ state: 'halted', as_of_et: null, stale_as_of_et: '10:31:02 ET' }))!;
    expect(b.stale_as_of_et).toBe('10:31:02 ET');
    expect(depthStaleText(b)).toBe('Last book 10:31:02 ET, not live');
    expect(depthStaleText({ as_of_et: '10:31:05 ET', stale_as_of_et: '10:31:02 ET' })).toBeNull();
  });
  it('NEGATIVE: a junk or missing stamp → null, no sentence', () => {
    for (const s of [undefined, null, '', 'junk', '10:31', '2026-12-29 10:31:02 ET', 5]) {
      const b = parseDepthBook(fullBook({ as_of_et: null, stale_as_of_et: s }))!;
      expect(b.stale_as_of_et).toBeNull();
      expect(depthStaleText(b)).toBeNull();
    }
    expect(depthStaleText(null)).toBeNull();
  });
  it('the source is named for the real IBKR feed only; NEGATIVE: fake, unknown, missing', () => {
    expect(depthSourceText({ provider: 'ibkr', fake: false })).toBe('Source: IBKR depth');
    for (const b of [{ provider: 'ibkr', fake: true }, { provider: 'fake', fake: true }, { provider: 'IBKR?', fake: false }, { provider: null, fake: false }, null]) {
      expect(depthSourceText(b)).toBeNull();
    }
  });
  it('the release path encodes the symbol', () => {
    expect(depthReleasePath('A/B')).toBe('/orderflow/depth/A%2FB/release');
  });
});

describe('parseDepthBook', () => {
  it('a full payload round-trips, venues_seen, sanity_note and coverage included', () => {
    const b = parseDepthBook(fullBook())!;
    expect(b.symbol).toBe('AAPL');
    expect(b.banner).toBe('FAKE FEED');
    expect(b.fake).toBe(true);
    expect(b.bids).toHaveLength(2);
    expect(b.bids[0].venues).toEqual([{ mm: 'NSDQ', size: 200 }, { mm: 'ARCA', size: 100 }]);
    expect(b.asks.map((l) => l.price)).toEqual([100.01, 100.02]);
    expect(b.venues_seen).toEqual(['ARCA', 'NSDQ']);
    expect(b.sanity_note).toBe('served sanity note');
    expect(b.coverage).toBe('served coverage');
    expect(b.honesty).toBe('served honesty');
    expect(b.agg?.imbalance_pct).toBe(-15.8);
    expect(b.agg?.note).toBe('served pulled note');
    expect(b.col_seq).toBe(120);
  });
  it('2026-12-08 book lean (WP fe-lean): parseDepthBook carries the served book_lean', () => {
    const lean = Array.from({ length: 60 }, (_, i) => (i === 59 ? 0.7143 : null));
    const mark = Array.from({ length: 60 }, (_, i) => (i === 59 ? 'buy' : 'gap'));
    const b = parseDepthBook(fullBook({ book_lean: {
      label: 'served label', tag: 'UNMEASURED', step_s: 1, span_s: 60, lean, mark, whys: { gap: 'served gap words' },
      now: { t: 5, as_of_et: '10:31:02 ET', side: 'buy', lean: 0.7143, pct: 71, text: 'served text', detail: 'served detail', title: 'served title' },
      what: 'served what', honesty: 'served lean honesty',
    } }))!;
    expect(b.book_lean).not.toBeNull();
    expect(b.book_lean!.cells).toHaveLength(60);
    expect(b.book_lean!.cells[59]).toEqual({ lean: 0.7143, mark: 'buy' });
    expect(b.book_lean!.now.text).toBe('served text');
    expect(b.book_lean!.what).toBe('served what');
    expect(b.book_lean!.honesty).toBe('served lean honesty');
  });
  it('NEGATIVE (book lean): absent / null / junk book_lean → null, every other field as before', () => {
    const { book_lean: _drop, ...base } = parseDepthBook(fullBook())!;
    for (const junk of [undefined, null, 'x', 7, [], {}, { lean: [0.5], mark: ['buy', 'sell'], now: {} }, { lean: [0.5], mark: ['buy'] }]) {
      const b = parseDepthBook(fullBook(junk === undefined ? {} : { book_lean: junk }))!;
      expect(b.book_lean, JSON.stringify(junk)).toBeNull();
      const { book_lean: _x, ...rest } = b;
      expect(rest).toEqual(base);
    }
  });
  it('NEGATIVE: junk / a missing symbol / a missing state → null', () => {
    expect(parseDepthBook(null)).toBeNull();
    expect(parseDepthBook('x')).toBeNull();
    expect(parseDepthBook([])).toBeNull();
    expect(parseDepthBook({ state: 'ok' })).toBeNull();
    expect(parseDepthBook({ symbol: 'AAPL' })).toBeNull();
    expect(parseDepthBook({ symbol: 7, state: 'ok' })).toBeNull();
  });
  it('NEGATIVE: a level with a NaN price or size is dropped', () => {
    const b = parseDepthBook(fullBook({
      bids: [{ price: NaN, size: 1, cum: 1, venues: [] }, { price: 99, size: Infinity, cum: 1, venues: [] }, { price: 98, size: 1, cum: 1, venues: [] }],
    }))!;
    expect(b.bids.map((l) => l.price)).toEqual([98]);
  });
  it('NEGATIVE: string numbers are not accepted', () => {
    const b = parseDepthBook(fullBook({
      bids: [{ price: '100', size: 1, cum: 1, venues: [] }], best_bid: '100', spread: '0.01', col_seq: '5',
    }))!;
    expect(b.bids).toEqual([]);
    expect(b.best_bid).toBeNull();
    expect(b.spread).toBeNull();
    expect(b.col_seq).toBe(0);
  });
  it('NEGATIVE: a non-string in venues_seen is dropped', () => {
    expect(parseDepthBook(fullBook({ venues_seen: ['NSDQ', 3, null, '', 'ARCA'] }))!.venues_seen).toEqual(['NSDQ', 'ARCA']);
    expect(parseDepthBook(fullBook({ venues_seen: 'NSDQ' }))!.venues_seen).toEqual([]);
  });
  it('the service-down shape parses', () => {
    const b = parseDepthBook({
      symbol: 'AAPL', state: 'service_down', text: 'depth service not running', provider: null, fake: false, banner: null,
      rev: 'down', seq: null, as_of_et: null, stale_as_of_et: null, num_rows: null, bids: [], asks: [], best_bid: null,
      best_ask: null, mid: null, spread: null, spread_pct: null, crossed: null, agg: null, col_seq: null, venues_seen: [],
      venues_note: null, sanity_note: null, ib_text: null, honesty: 'h', coverage: 'c',
    })!;
    expect(b.state).toBe('service_down');
    expect(b.text).toBe('depth service not running');
    expect(b.bids).toEqual([]);
    expect(b.crossed).toBe(false);
    expect(b.agg).toBeNull();
    expect(b.col_seq).toBe(0);
  });
});

describe('parseDepthSubscribe', () => {
  it('book + notice + evicted', () => {
    const s = parseDepthSubscribe({ ok: true, symbol: 'TSLA', evicted: 'AAPL', notice: 'served notice', book: fullBook({ symbol: 'TSLA' }) })!;
    expect(s.book?.symbol).toBe('TSLA');
    expect(s.notice).toBe('served notice');
    expect(s.evicted).toBe('AAPL');
  });
  it('the api service-down answer (a bare book) parses as that book; NEGATIVE junk → null', () => {
    const s = parseDepthSubscribe({ symbol: 'AAPL', state: 'service_down', text: 'depth service not running' })!;
    expect(s.book?.state).toBe('service_down');
    expect(s.notice).toBeNull();
    expect(parseDepthSubscribe(null)).toBeNull();
    expect(parseDepthSubscribe([1])).toBeNull();
  });
});

describe('C4 parseDepthHistory', () => {
  it('the served step_s comes back as step; columns t ascending', () => {
    const h = parseDepthHistory({ step_s: 30, cols: [col(300, 30), col(270, 30)] });
    expect(h.step).toBe(30);
    expect(h.cols.map((c) => c.t)).toEqual([270, 300]);
  });
  it('NEGATIVE: a junk or missing step_s → DEPTH_STORE_STEP_S; malformed columns dropped', () => {
    expect(parseDepthHistory({ cols: [] }).step).toBe(DEPTH_STORE_STEP_S);
    expect(parseDepthHistory({ step_s: '15' }).step).toBe(DEPTH_STORE_STEP_S);
    expect(parseDepthHistory({ step_s: 0 }).step).toBe(DEPTH_STORE_STEP_S);
    expect(parseDepthHistory(null)).toEqual({ step: DEPTH_STORE_STEP_S, cols: [] });
    const h = parseDepthHistory({
      step_s: 15,
      cols: [
        col(15), { t: 'x', dt: 15, bp: [], bs: [], ap: [], as: [] }, { t: 30, dt: 0, bp: [], bs: [], ap: [], as: [] },
        { t: 45, dt: 15, bp: [1, 2], bs: [1], ap: [], as: [] }, { t: 60, dt: 15, bp: [NaN], bs: [1], ap: [], as: [] },
        { t: 75, dt: 15, bp: [], bs: [], ap: [], as: null }, 7,
      ],
    });
    expect(h.cols.map((c) => c.t)).toEqual([15]);
  });
});

describe('C4 depthUpsertCols / depthHistorySince', () => {
  it('a fresh column with a stored t REPLACES it; a newer t is appended; t ascending whatever the order', () => {
    const store = [col(0), col(15), col(30)];
    const partial = { ...col(30), bs: [9, 9] };
    const out = depthUpsertCols(store, [col(60), partial, col(45)]);
    expect(out.map((c) => c.t)).toEqual([0, 15, 30, 45, 60]);
    expect(out[2]).toBe(partial);
    expect(store.map((c) => c.t)).toEqual([0, 15, 30]);
  });
  it('NEGATIVE: an empty fresh returns the SAME array object', () => {
    const store = [col(0)];
    expect(depthUpsertCols(store, [])).toBe(store);
  });
  it('the cap drops the OLDEST', () => {
    const out = depthUpsertCols([col(0), col(15), col(30)], [col(45)], 3);
    expect(out.map((c) => c.t)).toEqual([15, 30, 45]);
  });
  it('the critic\'s case: 3,840 columns (04:00-20:00 at 15 s) ALL survive, the 04:00 column included', () => {
    const start = 1764406800;                             // a 04:00 ET epoch
    const day = Array.from({ length: 3840 }, (_, i) => col(start + i * 15));
    const out = depthUpsertCols([], day);
    expect(out).toHaveLength(3840);
    expect(out[0].t).toBe(start);
    expect(DEPTH_COLS_MAX).toBe(4000);
  });
  it('NEGATIVE: only the 4,001st pushes one out', () => {
    const four = Array.from({ length: 4000 }, (_, i) => col(i * 15));
    const kept = depthUpsertCols([], four);
    expect(kept).toHaveLength(4000);
    expect(kept[0].t).toBe(0);
    const pushed = depthUpsertCols(kept, [col(4000 * 15)]);
    expect(pushed).toHaveLength(4000);
    expect(pushed[0].t).toBe(15);
  });
  it('depthHistorySince = last.t - 1; NEGATIVE empty → null', () => {
    expect(depthHistorySince([col(0), col(15)])).toBe(14);
    expect(depthHistorySince([])).toBeNull();
  });
});

describe('ladder helpers', () => {
  it('depthBarPct: 0..100; NEGATIVE zero or junk max → 0', () => {
    expect(depthBarPct(50, 200)).toBe(25);
    expect(depthBarPct(500, 200)).toBe(100);
    expect(depthBarPct(5, 0)).toBe(0);
    expect(depthBarPct(5, NaN)).toBe(0);
    expect(depthBarPct(NaN, 10)).toBe(0);
    expect(depthBarPct(-5, 10)).toBe(0);
  });
  it('depthPriceText: 2 dp at 1.00 and above, 4 dp below; depthSizeText separators', () => {
    expect(depthPriceText(1)).toBe('1.00');
    expect(depthPriceText(123.456)).toBe('123.46');
    expect(depthPriceText(0.98765)).toBe('0.9877');
    expect(depthPriceText(NaN)).toBe('—');
    expect(depthSizeText(1234567.4)).toBe('1,234,567');
    expect(depthSizeText(NaN)).toBe('—');
  });
  it('depthLastMark: ask side, bid side, inside the spread; NEGATIVE null last → null', () => {
    const b = parseDepthBook(fullBook())!;
    expect(depthLastMark(b, 100.02, 12)).toEqual({ where: 'ask', index: 1 });
    expect(depthLastMark(b, 100.01, 12)).toEqual({ where: 'ask', index: 0 });
    expect(depthLastMark(b, 99.99, 12)).toEqual({ where: 'bid', index: 1 });
    expect(depthLastMark(b, 100.005, 12)).toEqual({ where: 'mid', index: 0 });
    expect(depthLastMark(b, null, 12)).toBeNull();
    expect(depthLastMark(b, NaN, 12)).toBeNull();
    expect(depthLastMark(b, 150, 12)).toBeNull();                 // beyond the drawn rows
    expect(depthLastMark(b, 100.02, 1)).toBeNull();               // the 2nd ask is not drawn
  });
});

describe('depthLastPrice', () => {
  const frame = (tf: string, frame_min: number | null, closes: number[]) => ({
    tf, axis: frame_min == null ? null : { frame_min },
    tile: { bars: closes.map((c, i) => ({ t: `2026-11-29 10:${String(i).padStart(2, '0')}`, o: c, h: c, l: c, c, v: 1 })) },
  });
  const row = (frames: unknown[]) => ({ symbol: 'AAPL', frames } as unknown as GgwRow);
  it('the newest live close wins', () => {
    const live = { last_epoch: 9, by: { '5m': [{ bucket: 1, o: 1, h: 1, l: 1, c: 12.5, v: 1, as_of: 5 }],
      '1m': [{ bucket: 2, o: 1, h: 1, l: 1, c: 12.75, v: 1, as_of: 9 }] } } as GgwLiveSym;
    expect(depthLastPrice(row([frame('1m', 1, [10, 11])]), live)).toBe(12.75);
  });
  it('else the last stored close of the smallest frame', () => {
    expect(depthLastPrice(row([frame('5m', 5, [20, 21]), frame('1m', 1, [30, 31]), frame('15m', null, [40])]))).toBe(31);
    expect(depthLastPrice(row([frame('15m', null, [40]), frame('5m', null, [20])]))).toBe(20);
    expect(depthLastPrice(row([frame('1m', 1, [30])]), { last_epoch: 0, by: {} })).toBe(30);
  });
  it('NEGATIVE: no bars → null', () => {
    expect(depthLastPrice(row([]))).toBeNull();
    expect(depthLastPrice(row([frame('1m', 1, [])]))).toBeNull();
    expect(depthLastPrice(row([frame('1m', 1, [NaN])]))).toBeNull();
  });
});

describe('source hygiene', () => {
  it('NEGATIVE: no fe-book file holds an admin-mail literal, the word "edge" or the b-word', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    const files = [
      'src/lib/depthBook.ts', 'src/hooks/useDepthBook.ts', 'src/components/DepthLadder.tsx',
      'src/components/DepthBookSlot.tsx', 'src/styles/depthBook.css',
      'src/lib/depthLean.ts', 'src/components/DepthLean.tsx',   // 2026-12-08 book lean (WP fe-lean)
    ];
    for (const f of files) {
      const src: string = fs.readFileSync(`${root}/${f}`, 'utf8');
      expect(src, f).not.toMatch(/@gmail\.com/);
      expect(src, f).not.toMatch(/\bedge\b/i);
      expect(src, f).not.toMatch(/\bbounce/i);
      expect(src, f).not.toMatch(/\/auth\/me/);
    }
  });
});

describe('2026-12-30: levels received', () => {
  const l = (n: number) => Array.from({ length: n }, (_, i) => ({ price: 10 + i, size: 1, cum: 1, venues: [] }));
  it('counts both sides; thin at DEPTH_THIN_LEVELS or less on either', () => {
    expect(depthLevelsText({ bids: l(3), asks: l(2) })).toBe('3 bid · 2 ask levels');
    expect(depthThinText({ bids: l(DEPTH_THIN_LEVELS), asks: l(9) })).toBe(DEPTH_UI.thin);
    expect(depthThinText({ bids: l(9), asks: l(DEPTH_THIN_LEVELS) })).toBe(DEPTH_UI.thin);
  });
  it('NEGATIVE: two a side is not thin; no book / an empty book → null for both', () => {
    expect(depthThinText({ bids: l(2), asks: l(2) })).toBeNull();
    for (const b of [null, { bids: [], asks: [] }]) { expect(depthLevelsText(b)).toBeNull(); expect(depthThinText(b)).toBeNull(); }
  });
});
