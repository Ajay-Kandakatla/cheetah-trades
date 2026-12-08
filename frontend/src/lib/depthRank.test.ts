/* 🧱 depthRank — the Order Flow tab's parser / formatters (2026-12-07, orderflow-tab spec rev 2 §3.3 / §3.5, WP-C).
 * Ajay: "give me the top list of 5 based on most monstrous order book". 🔴 outside Gajjala; UNMEASURED; display only.
 * NEGATIVES: junk never throws; NaN / string numbers are dropped, never coerced; a row without its age is dropped; the
 * untouched cell never shows $ without its % from mid; the poll never exceeds the lease half (CARD_LIVE_MS). */
import { beforeAll, describe, expect, it } from 'vitest';
import { CARD_LIVE_MS } from './cardLive';
import {
  DEPTH_RANK_PATH, OF_HOW_TRADERS, OF_NOTE_KEYS, OF_UI, anyOutsideRth, fmtAge, fmtSignedPct, fmtUsd, ofFocusHref,
  parseDepthRank, parseDepthRankRow, passLine, rankPollMs, splitTop, wallText,
} from './depthRank';

function rankRow(sym: string, over: Record<string, unknown> = {}) {
  return {
    symbol: sym, rank: 1, pass_id: 3, session: 'rth', sampled_et: '10:00:00 ET', age_s: 42, dwell_s: 30, n_s: 30,
    yours: false, book_usd: 1_250_000, bid_usd: 700_000, ask_usd: 550_000, bid_sh: 70_000, ask_sh: 55_000,
    imbalance_pct: 12.5,
    wall: { side: 'bid', price: 9.95, untouched_sh: 20_000, untouched_usd: 199_000, peak_sh: 25_000, dist_pct: -0.5 },
    wall_now: { side: 'bid', price: 9.95, sh: 22_000, usd: 218_900, held_s: 30 },
    added_bid: 1000, pulled_bid: 800, added_ask: 500, pulled_ask: 400, spread_pct: 0.1, mid: 10,
    venues_seen: ['NSDQ', 'IEX'], sane: true, ...over,
  };
}

function rankPayload(over: Record<string, unknown> = {}) {
  return {
    rev: 'r1', rank_rev: 'abc123def456', fake: false, banner: null, state: 'ok', text: null, as_of_et: '10:01:00 ET',
    by: 'wall_untouched',
    by_options: [{ key: 'wall_untouched', label: 'Untouched $' }, { key: 'book_usd', label: 'Book $' },
      { key: 'imbalance', label: 'Imbalance' }],
    top_n: 5, dwell_s: 30, poll_ms: 30_000, pass_id: 3, pass_done_et: '10:00:30 ET', last_pass_s: 186,
    slots: { max: 3, sampler: 2, books_open: ['AAPL'] }, universe_n: 9, sampled_n: 9,
    rows: ['A1', 'A2', 'A3', 'A4', 'A5'].map((s, i) => rankRow(s, { rank: i + 1 })),
    rest: ['B1', 'B2', 'B3', 'B4'].map((s, i) => rankRow(s, { rank: 6 + i, age_s: 200 + i })),
    not_ranked: [{ symbol: 'ZZ', state: 'no_book', text: 'no book yet' }],
    notes: { unmeasured: 'N-UNMEASURED', gg: 'N-GG', depth: 'N-DEPTH', bait: 'N-BAIT', venue: 'N-VENUE', price: 'N-PRICE',
      nulls: 'N-NULLS', honesty: 'N-HONESTY', coverage: 'N-COVERAGE', pulled: 'N-PULLED' },
    ...over,
  };
}

describe('parseDepthRank — the served payload (spec §3.3)', () => {
  it('parses every top-level key and row', () => {
    const p = parseDepthRank(rankPayload())!;
    expect(p.state).toBe('ok');
    expect(p.by).toBe('wall_untouched');
    expect(p.by_options.map((o) => o.key)).toEqual(['wall_untouched', 'book_usd', 'imbalance']);
    expect(p.rows).toHaveLength(5);
    expect(p.rest).toHaveLength(4);
    expect(p.slots).toEqual({ max: 3, sampler: 2, books_open: ['AAPL'] });
    expect(p.not_ranked).toEqual([{ symbol: 'ZZ', state: 'no_book', text: 'no book yet' }]);
    expect(p.notes.bait).toBe('N-BAIT');
    expect(p.rows[0].wall).toEqual({ side: 'bid', price: 9.95, untouched_sh: 20_000, untouched_usd: 199_000,
      peak_sh: 25_000, dist_pct: -0.5 });
    expect(p.rows[0].venues_seen).toEqual(['NSDQ', 'IEX']);
  });

  it('the api service-down answer parses with empty lists (never a crash)', () => {
    const p = parseDepthRank({ state: 'service_down', text: 'depth service not reachable', rows: [], rest: [], not_ranked: [] })!;
    expect(p.state).toBe('service_down');
    expect(p.text).toBe('depth service not reachable');
    expect(p.rows).toEqual([]);
    expect(p.by_options).toEqual([]);
    expect(p.slots.books_open).toEqual([]);
  });

  it('NEGATIVE: junk never throws and returns null', () => {
    for (const j of [null, undefined, 0, 'x', [], {}, { state: 3 }, { state: '' }, { rows: [] }]) {
      expect(() => parseDepthRank(j)).not.toThrow();
      expect(parseDepthRank(j)).toBeNull();
    }
  });

  it('NEGATIVE: rows with NaN / string / missing book_usd or age_s, or no symbol, are DROPPED', () => {
    const p = parseDepthRank(rankPayload({
      rows: [rankRow('OK1'), rankRow('NAN', { book_usd: NaN }), rankRow('STR', { book_usd: '1000' }),
        rankRow('NOAGE', { age_s: undefined }), rankRow('AGESTR', { age_s: '5' }), rankRow('', {}),
        { book_usd: 5, age_s: 1 }, null, 'row', 7, rankRow('OK2')],
    }))!;
    expect(p.rows.map((r) => r.symbol)).toEqual(['OK1', 'OK2']);
  });

  it('NEGATIVE: a non-finite optional number becomes null, never a string or NaN', () => {
    const r = parseDepthRankRow(rankRow('X', { imbalance_pct: 'big', bid_usd: Infinity, mid: NaN }))!;
    expect(r.imbalance_pct).toBeNull();
    expect(r.bid_usd).toBeNull();
    expect(r.mid).toBeNull();
  });

  it('NEGATIVE: a wall missing dist_pct (or with a string price / a bad side) is null — never $ alone', () => {
    expect(parseDepthRankRow(rankRow('X', { wall: { side: 'bid', price: 1, untouched_sh: 1, untouched_usd: 1 } }))!.wall).toBeNull();
    expect(parseDepthRankRow(rankRow('X', { wall: { side: 'bid', price: '1', untouched_sh: 1, untouched_usd: 1, dist_pct: 1 } }))!.wall).toBeNull();
    expect(parseDepthRankRow(rankRow('X', { wall: { side: 'mid', price: 1, untouched_sh: 1, untouched_usd: 1, dist_pct: 1 } }))!.wall).toBeNull();
    expect(parseDepthRankRow(rankRow('X', { wall: { side: 'ask', price: 1, untouched_sh: 1, untouched_usd: NaN, dist_pct: 1 } }))!.wall).toBeNull();
  });

  it('NEGATIVE: malformed by_options / not_ranked entries are dropped', () => {
    const p = parseDepthRank(rankPayload({
      by_options: [{ key: 'book_usd', label: 'Book $' }, { key: '', label: 'x' }, { key: 'k' }, 'x', null],
      not_ranked: [{ symbol: 'OK', state: 's', text: null }, { state: 's' }, null, 5],
    }))!;
    expect(p.by_options).toEqual([{ key: 'book_usd', label: 'Book $' }]);
    expect(p.not_ranked.map((n) => n.symbol)).toEqual(['OK']);
  });
});

describe('formatters', () => {
  it('fmtUsd', () => {
    expect(fmtUsd(1_234_567_890)).toBe('$1.23B');
    expect(fmtUsd(1_250_000)).toBe('$1.3M');
    expect(fmtUsd(199_000)).toBe('$199.0K');
    expect(fmtUsd(950)).toBe('$950');
    expect(fmtUsd(NaN)).toBe('—');
    expect(fmtUsd(null)).toBe('—');
  });

  it('fmtAge', () => {
    expect(fmtAge(42)).toBe('42s');
    expect(fmtAge(185)).toBe('3m 05s');
    expect(fmtAge(3840)).toBe('1h 04m');
    expect(fmtAge(-1)).toBe('—');
    expect(fmtAge(NaN)).toBe('—');
  });

  it('fmtSignedPct is signed', () => {
    expect(fmtSignedPct(12.5)).toBe('+12.50%');
    expect(fmtSignedPct(-0.4)).toBe('-0.40%');
    expect(fmtSignedPct(0)).toBe('0.00%');
    expect(fmtSignedPct(undefined)).toBe('—');
  });

  it('wallText always carries side, price, shares, $ and % from mid together', () => {
    const w = parseDepthRankRow(rankRow('X'))!.wall;
    const t = wallText(w);
    expect(t).toBe('bid · 9.95 · 20,000 sh · $199.0K · -0.50% from mid');
  });

  it('NEGATIVE: no wall → "—", never a bare $', () => {
    expect(wallText(null)).toBe('—');
    expect(wallText(null)).not.toMatch(/\$/);
  });

  it('passLine uses served numbers only; no pass part before a pass closed', () => {
    const p = parseDepthRank(rankPayload())!;
    expect(passLine(p)).toBe('one pass ≈ 3.1 min · slots: 2 sampler / 1 yours');
    const q = parseDepthRank(rankPayload({ last_pass_s: null, slots: { max: 3, sampler: 3, books_open: [] } }))!;
    expect(passLine(q)).toBe('slots: 3 sampler / 0 yours');
  });
});

describe('poll, split, sessions, deep link', () => {
  it('rankPollMs = served poll_ms, capped at CARD_LIVE_MS (half the lease)', () => {
    expect(rankPollMs(parseDepthRank(rankPayload({ poll_ms: 10_000 })))).toBe(10_000);
    expect(rankPollMs(parseDepthRank(rankPayload({ poll_ms: 300_000 })))).toBe(CARD_LIVE_MS);
  });

  it('NEGATIVE: junk / missing / non-positive poll_ms → CARD_LIVE_MS', () => {
    for (const v of [null, 0, -5, 'x', NaN]) expect(rankPollMs(parseDepthRank(rankPayload({ poll_ms: v })))).toBe(CARD_LIVE_MS);
    expect(rankPollMs(null)).toBe(CARD_LIVE_MS);
  });

  it('splitTop keeps served top_n rows; overflow leads the fold', () => {
    const p = parseDepthRank(rankPayload({ top_n: 3 }))!;
    const s = splitTop(p);
    expect(s.top.map((r) => r.symbol)).toEqual(['A1', 'A2', 'A3']);
    expect(s.rest.map((r) => r.symbol)).toEqual(['A4', 'A5', 'B1', 'B2', 'B3', 'B4']);
  });

  it('anyOutsideRth reads the served row sessions', () => {
    expect(anyOutsideRth(parseDepthRank(rankPayload())!)).toBe(false);
    expect(anyOutsideRth(parseDepthRank(rankPayload({ rest: [rankRow('P', { session: 'pre' })] }))!)).toBe(true);
  });

  it('ofFocusHref → the 👀 Watch focus deep link', () => {
    expect(ofFocusHref('BRK.B')).toBe('/chart-maps?tab=gajjala_watch&focus=BRK.B');
    expect(ofFocusHref('A&B')).toBe('/chart-maps?tab=gajjala_watch&focus=A%26B');
  });

  it('the path and the note order', () => {
    expect(DEPTH_RANK_PATH).toBe('/orderflow/depth/rank');
    expect(OF_NOTE_KEYS).toEqual(['unmeasured', 'gg', 'depth', 'bait', 'venue', 'price', 'nulls', 'honesty', 'coverage', 'pulled']);
    expect(OF_HOW_TRADERS).toHaveLength(6);
  });
});

/* tsc-safe source read (the GajjalaBoard.legend.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/src/${rel}`, 'utf8');
}

describe('NEGATIVE: source rules', () => {
  const REL = ['lib/depthRank.ts', 'hooks/useDepthRank.ts', 'components/OrderFlowTab.tsx', 'styles/orderFlow.css'];
  let files: (readonly [string, string])[] = [];
  beforeAll(async () => { files = await Promise.all(REL.map(async (rel) => [rel, await readSource(rel)] as const)); });

  it('reads every tab file (no vacuous pass)', () => {
    expect(files).toHaveLength(REL.length);
    for (const [, src] of files) expect(src.length).toBeGreaterThan(100);
  });

  it('no "bounce" anywhere on the tab (reversal, never bounce)', () => {
    for (const [rel, src] of files) expect(src.toLowerCase().includes('bounce'), rel).toBe(false);
    for (const t of [...OF_HOW_TRADERS, ...Object.values(OF_UI).filter((v) => typeof v === 'string')]) {
      expect(String(t).toLowerCase()).not.toContain('bounce');
    }
  });

  it('no email literal in any tab file', () => {
    for (const [rel, src] of files) expect(/@[a-z0-9-]+\.(com|dev|net|org)/i.test(src), rel).toBe(false);
  });

  it('no literal default order key in the FE (the served `by` or his pick only)', () => {
    for (const [rel, src] of files) {
      expect(/['"](wall_untouched|book_usd|imbalance)['"]/.test(src), rel).toBe(false);
    }
  });

  it('no FE file name of the tab contains alert / sort / push / notif (guard G8)', () => {
    for (const [rel] of files) expect(/alert|sort|push|notif/i.test(rel), rel).toBe(false);
  });
});
