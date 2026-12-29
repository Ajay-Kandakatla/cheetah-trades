import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import LukBoard from './LukBoard';
import { LukTrackRecord } from './LukTrackRecord';
import { _resetGgLiteCache } from './GgEntryTape';
import { _resetGrowthTagsCache } from '../hooks/useGrowthTags';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import { VOYA } from '../lib/__fixtures__/cardLadder.tiles';
import type { LukTrackRecord as LukTr, LukTrRow } from '../lib/luk';
import type { GgTrCell } from '../lib/gajjala';

/* 🥇 ↓ Luk shorts — the board, the card and the 🏁 side chips (2026-12-22, luk shorts spec §3.8 / WP G-frontend).
 * Ajay, verbatim: "Luk has a new video now can you check if he has any new fórmulas or updates and update our tab please
 * i think he is also shorting stocks now not just bullish"; his answers: "Build the short section, display only? [yes]",
 * "When does a short count as closed on 🏁? … [close above the 9]", "Allow ETFs on the short side, like SOXS, GLD and
 * SLV? … [yes]".
 * Hand fixtures in the §3.7 short-tile / §3.6 short-block shapes (the backend packages land in parallel). What is pinned:
 * the served words print verbatim (side pill, setup label, plan lines, every new chip incl. inverse_text, the cover /
 * empty counts sentence); data-side / .luk-card-short; the 🩳 chip mounts on a short card; the two served side chips set
 * ?side= and the 🏁 GET carries it.
 * NEGATIVES: no 🚀 / 🧨 / 🎯 on a short card while the long card beside it has them; no BUY / Buy on a short card; the room
 * POST carries no short symbol; side never rides a GET off the 🏁 sub; no `sides` → no chip row; a null n → the label
 * alone; a short block (views null) draws no Tape head, no toggle and fires no entry-tape request while the long block
 * beside it does; no pooled chip, no Side column; useCardLive( once and the four house chips still mounted in
 * LukBoard.tsx; at 430 px the pills and chips wrap. */

vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));

const clone = (x: any) => JSON.parse(JSON.stringify(x));
const SUBS = [
  { key: 'pullback_reversal', emoji: '↩️', label: 'Pullback reversal', n: 1 },
  { key: 'shorts', emoji: '↓', label: 'Shorts', n: 2 },
  { key: 'track_record', emoji: '🏁', label: 'Track record', n: 1 },
];
const LAST = VOYA.bars[VOYA.bars.length - 1];
const SHORT_CHIPS = {
  tier_text: 'Lag — under the 50 and the 150 EMA', adr_text: '6.1% ADR', cap_text: '$2.4B',
  px_vol_text: '$100M–$500M a day — his middle band', window_text: 'inside his first 60 minutes',
  gap_text: 'gap up 3.2% — he prefers a gap up for shorts (1:27:54)',
  ext_text: '10.4× its daily range above the weekly 9 EMA — the 10× mark is from ONE gold trade (0:09:18)',
  fb9_text: 'failed breakout 12-15, now into the falling 9 EMA — his Oct 5 short (2:00:58) · the breakout test is ours',
  parabolic_text: 'after a parabolic run — a failed rally here is what he calls a fake-out / UTAD (0:27:46) · his eye, not computed',
  rally_text: 'rallied into the daily 9 EMA at 09:55 ET',
  vehicle_text: 'his vehicle: SOXS — the inverse ETF he buys instead of shorting this chart (2:18:31, 2:21:05)',
};
const SHORT_TILE = (symbol: string, extra: Record<string, unknown> = {}) => ({
  symbol, href: `/sepa/${symbol}`, setup: 'pullback_short', state: 'aplus',
  state_label: 'A+ short — broke down on the latest candle', frame_text: '5-minute candle',
  side: 'short', side_text: '↓ short', setup_label: '↘️ Pullback short',
  trigger_text: 'trigger 12.40 · broke down on the 5-minute candle closing 10:05 ET',
  stop_text: 'stop 12.90 (+4.0% above) · R $0.50', listed_why: null, criteria: [],
  chips: { ...SHORT_CHIPS },
  bars: VOYA.bars, curves: [],
  lines: [{ price: LAST.c, label: `SHORT < ${LAST.c}`, tone: 'buy', text: String(LAST.c) },
          { price: LAST.h * 1.02, label: `STOP ${(LAST.h * 1.02).toFixed(2)}`, tone: 'stop', text: (LAST.h * 1.02).toFixed(2) }],
  markers: [{ date: LAST.t, kind: 'sell', label: 'short' }],
  trigger: 12.4, stop: 12.9, tf: '5m', live_level: null, not_rung_text: null, ema_blink: null,
  ended: false, ended_why: null, ended_text: null, trade_text: null, live_fold: null,
  read_at_text: 'read 10:06 ET', ...extra,
});
const INVERSE = 'inverse ETF of SOXX — he BUYS this to be short SOXX (2:21:05); a short on THIS chart is a bet that SOXX rises · carded by your answer of 2026-12-22';
const SOXS = SHORT_TILE('SOXS', { setup: 'parabolic_short', setup_label: '🎢 Parabolic short', bars: [], lines: [], markers: [],
  state: 'listed', state_label: 'listed — not an A+', chips: { tier_text: 'Mediocre — between the 50 and the 150 EMA', inverse_text: INVERSE } });
const LONG_TILE = {
  symbol: 'AAA', href: '/sepa/AAA', setup: 'pullback_reversal', state: 'aplus', state_label: 'A+ — every rule met',
  trigger_text: 'trigger 12.40', stop_text: 'stop 11.98 (−3.4%) · R $0.42', criteria: [],
  chips: { tier_text: 'Lead — above the 50 and the 150 EMA', px_vol_text: 'over $500M a day — his top band' }, bars5: [],
  live_level: null, read_at_text: 'read 10:06 ET',
};
const COVER = 'last pass: 18 read of 18 names passing a daily short test · 0 at or over 10× the weekly 9 EMA · daily facts on file for 412 of 455 names (8 new a pass) — a name is judged only once its facts are in';
const BASE = {
  tab: 'luk', title: "🥇 Luk's", honesty: 'He sells no product — no paid subscription or service (his X bio) — and trades both directions.',
  session: { badge: 'regular session', refresh_sec: 0 }, subs: SUBS,
};
const SHORTS_BOARD = {
  ...BASE, sub: 'shorts', tiles: [SHORT_TILE('SSS'), SOXS],
  counts_text: `1 A+ short · 0 broke down earlier · 0 forming · 1 listed · 0 stopped — recorded in shadow, never sent · ${COVER}`,
  counts_legend: [{ key: 'late', text: 'a name whose daily facts arrive after its breakdown shows as broke down earlier, never A+' }],
  order_note: 'A+ first, then broke down earlier, forming, listed, stopped — the newest breakdown first within a state',
  ended: { n: 0, emoji: '🏁', head_text: 'ended', tiles: [] },
};
const MIXED_BOARD = { ...BASE, sub: 'pullback_reversal', tiles: [LONG_TILE, SHORT_TILE('SSS')] };
const EMPTY_SHORTS = { ...SHORTS_BOARD, tiles: [], counts_text: `no short card — ${COVER}`, order_note: SHORTS_BOARD.order_note };

const cell = (state: string, text: string): GgTrCell => ({ state, text, sub_text: null, provisional: false });
const HEADS = [{ key: 'symbol', label: 'Ticker' }, { key: 'setup', label: 'Setup' }, { key: 'plan', label: 'Trigger · stop · R' },
  { key: 'fill', label: 'Fill' }, { key: 'exit', label: 'Exit · R · sessions' }];
const ID_L = '2026-12-19|AAA|pullback_reversal|aplus';
const ID_S = '2026-12-19|SSS|pullback_short|aplus';
const trRow = (id: string, symbol: string, setup_label: string, extra: Partial<LukTrRow>): LukTrRow => ({
  id, key: id.replace(/\|/g, '-'), date: id.slice(0, 10), symbol, setup: id.split('|')[2], setup_label, kind: 'aplus',
  line: 'shadow', kind_text: '🥇 A+ — recorded in shadow', at_et: '10:06', at_text: '10:06 ET', rang: 'rth', rang_text: 'rth',
  thin_text: null, href: null, note: null, loss_text: null, broker_text: null, trader_text: null, dup_of: null, dup_text: null,
  same: null as unknown as GgTrCell, next: null as unknown as GgTrCell, ...extra,
} as LukTrRow);
const SIDES = (n_long: number | null, n_short: number | null) => [
  { key: 'long', label: '↑ Long', n: n_long }, { key: 'short', label: '↓ Short', n: n_short }];
const LONG_TR: LukTr = {
  title: "🏁 Track record — every 🥇 A+ recorded here since 2026-11-01, graded by Luk's trade math · UNMEASURED",
  side: 'long', side_param: 'side', sides: SIDES(4, 2), side_note: null,
  spans: [{ key: '5d', label: '5 sessions' }, 'all'], span: '5d', heads: HEADS,
  views: { param: 'view', default: 'all', items: [], kinds: ['aplus'], empty_text: '', tape_head: 'Tape', tape_toggle: '📈',
           tape_toggle_title: 'the full tape' } as any,
  days: [{ date: '2026-12-19', label: 'Fri 12-19', rows: [trRow(ID_L, 'AAA', '↩️ Pullback reversal', {
    plan_text: 'trigger 12.40 · stop 11.98 (−3.4%) · R $0.42', fill: cell('filled', 'filled 12.41 at 10:07'),
    exit: cell('open', 'open · +0.8R after 2 sessions') })] }],
};
const SHORT_NOTE = 'Shorts are recorded in shadow and never sent. A short closes at its stop (the high of day) or on the first daily close above the 9 EMA — your call of 2026-12-22. Long and short rows are never pooled. UNMEASURED.';
const SHORT_TR: LukTr = {
  title: '🏁 Track record ↓ shorts — every 🥇 short A+ recorded in shadow, graded by the mirror of Luk\'s trade math · UNMEASURED',
  side: 'short', side_param: 'side', sides: SIDES(4, 2), side_note: SHORT_NOTE,
  spans: [{ key: '5d', label: '5 sessions' }, 'all'], span: '5d', heads: HEADS, views: null,
  counts_text: '2 short A+ recorded · 1 filled · 1 stopped · 0 closed above the 9 EMA · 0 open',
  days: [{ date: '2026-12-19', label: 'Fri 12-19', rows: [trRow(ID_S, 'SSS', '↘️ Pullback short', {
    plan_text: 'trigger 10.00 · stop 10.40 (+4.0%) · R $0.40', fill: cell('filled', 'shorted 9.98 at 10:07'),
    exit: cell('loss', 'stopped 11:02 · −1.05R · R = 4.0% of price') })] }],
};
const TR_BOARD = (track: LukTr) => ({ ...BASE, sub: 'track_record', tiles: [], track_record: track });

let fetchMock: ReturnType<typeof vi.fn>;
const urls = () => fetchMock.mock.calls.map((c) => String((c as unknown[])[0]));
/* 2026-12-28: the 🥇 tier boxes make one read of their own (/chart-maps/luk/tier-boxes); it is not a board GET. */
const lukGets = () => urls().filter((u) => u.includes('/chart-maps/luk') && !u.includes('entry-tape') && !u.includes('/scan') && !u.includes('/tier-boxes'));
const roomPosts = () => fetchMock.mock.calls.filter((c: any[]) => String(c[0]).includes('/supply-demand/bounce-room'));
function stub(boardFor: (url: string) => any) {
  fetchMock = vi.fn(async (url: string) => {
    const u = String(url);
    if (u.includes('/chart-maps/luk/entry-tape')) return new Promise(() => {});
    if (u.includes('/chart-maps/luk')) return { ok: true, status: 200, json: async () => clone(boardFor(u)) };
    if (u.includes('/growth/tags')) return { ok: true, status: 200, json: async () => ({ tags: { AAA: { sales: 120, eps: 50 }, SSS: { sales: 90, eps: 40 } } }) };
    if (u.includes('/short-interest/map')) return { ok: true, status: 200, json: async () => ({ items: {
      AAA: { chip: '🩳 SI 14%', title: 'FINRA', status: 'fresh', rows: [] }, SSS: { chip: '🩳 SI 22%', title: 'FINRA', status: 'fresh', rows: [] } } }) };
    if (u.includes('/supply-demand/bounce-room')) return { ok: true, status: 200, json: async () => ({ rows: {
      AAA: { explosive: { score: null, grade: null, intact: true, session_low: true, components: [],
        room: { state: 'ROOM', room_pct: 30, atr_days: 3, band: null, at_highs: false }, measured: { status: 'no_signal', mdl: 5.1 } } } }, pending: 0 }) };
    return { ok: true, status: 200, json: async () => ({}) };
  });
  vi.stubGlobal('fetch', fetchMock);
}
function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.search}</output>;
}
async function mount(path: string) {
  const r = render(<MemoryRouter initialEntries={[path]}><LukBoard /><Where /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.luk-board[data-state="loaded"]')).not.toBeNull());
  return r;
}
const where = () => new URLSearchParams(screen.getByTestId('where').textContent || '');

beforeEach(() => { _resetGrowthTagsCache(); _resetBounceRoomCache(); _resetShortInterestCache(); _resetGgLiteCache(); });
afterEach(() => {
  vi.unstubAllGlobals(); vi.restoreAllMocks();
  _resetGrowthTagsCache(); _resetBounceRoomCache(); _resetShortInterestCache(); _resetGgLiteCache();
});

describe('🥇 ↓ the shorts sub — served words, verbatim', () => {
  it('a short card prints the served side pill, setup label, state, plan lines and every chip; data-side / .luk-card-short', async () => {
    stub(() => SHORTS_BOARD);
    await mount('/chart-maps?tab=luk&sub=shorts');
    const card = screen.getByTestId('luk-tile-SSS');
    expect(card.getAttribute('data-side')).toBe('short');
    expect(card.className).toMatch(/\bluk-card-short\b/);
    expect(screen.getByTestId('luk-side-SSS').textContent).toBe('↓ short');
    expect(screen.getByTestId('luk-setup-SSS').textContent).toBe('↘️ Pullback short');
    expect(screen.getByTestId('luk-state-SSS').textContent).toBe('A+ short — broke down on the latest candle');
    expect(screen.getByTestId('luk-trigger-SSS').textContent).toBe(SHORTS_BOARD.tiles[0].trigger_text);
    expect(screen.getByTestId('luk-stop-SSS').textContent).toBe(SHORTS_BOARD.tiles[0].stop_text);
    for (const [k, v] of Object.entries(SHORT_CHIPS)) expect(screen.getByTestId(`luk-chip-SSS-${k}`).textContent, k).toBe(v);
    expect(screen.getByTestId('luk-counts').textContent).toBe(SHORTS_BOARD.counts_text);
    expect(screen.getByTestId('luk-order-note').textContent).toBe(SHORTS_BOARD.order_note);
    expect(screen.getByTestId('luk-legend-late').textContent).toBe(SHORTS_BOARD.counts_legend[0].text);
    // the chart draws the served sell marker label and the served SHORT line label
    expect(card.querySelector('svg')).not.toBeNull();
    expect(card.textContent).toContain(`SHORT < ${LAST.c}`);
  });

  it('the SOXS card prints the served inverse_text chip (his answer 6) and its own setup label', async () => {
    stub(() => SHORTS_BOARD);
    await mount('/chart-maps?tab=luk&sub=shorts');
    expect(screen.getByTestId('luk-chip-SOXS-inverse_text').textContent).toBe(INVERSE);
    expect(screen.getByTestId('luk-setup-SOXS').textContent).toBe('🎢 Parabolic short');
    expect(screen.getByTestId('luk-tile-SOXS').getAttribute('data-side')).toBe('short');
  });

  it('zero tiles: the served counts sentence (what was read) prints; no grid, no room POST', async () => {
    stub(() => EMPTY_SHORTS);
    await mount('/chart-maps?tab=luk&sub=shorts');
    expect(screen.getByTestId('luk-counts').textContent).toBe(`no short card — ${COVER}`);
    expect(screen.queryByTestId('luk-grid')).toBeNull();
    expect(screen.queryByTestId('luk-order-note')).toBeNull();
    expect(roomPosts()).toHaveLength(0);
  });

  it('NEGATIVE: no BUY / Buy text anywhere on a short card (the chart included)', async () => {
    stub(() => SHORTS_BOARD);
    await mount('/chart-maps?tab=luk&sub=shorts');
    for (const sym of ['SSS', 'SOXS']) expect(screen.getByTestId(`luk-tile-${sym}`).textContent, sym).not.toMatch(/\bbuy\b/i);
  });

  it('NEGATIVE: no b-word, no "edge", no NaN / undefined / null on the shorts sub', async () => {
    stub(() => SHORTS_BOARD);
    const { container } = await mount('/chart-maps?tab=luk&sub=shorts');
    const txt = container.textContent || '';
    expect(txt).not.toMatch(new RegExp('b' + 'ounce', 'i'));
    expect(txt).not.toMatch(/\bedge\b/i);
    expect(txt).not.toMatch(/NaN|undefined|\bnull\b|\bNone\b|\[object Object\]/);
  });
});

describe('🥇 ↓ the house chips on a short card', () => {
  it('a short card mounts ONLY 🩳; NEGATIVE: no 🚀 / 🧨 / 🎯 on it while the long card beside it has them', async () => {
    stub(() => MIXED_BOARD);
    await mount('/chart-maps?tab=luk&sub=pullback_reversal');
    const aaa = screen.getByTestId('luk-house-chips-AAA');
    await waitFor(() => expect(aaa.textContent).toContain('🚀 +120%'));
    await waitFor(() => expect(aaa.textContent).toContain('🩳 SI 14%'));
    await waitFor(() => expect(aaa.querySelector('.cm-badge-explosive')).not.toBeNull());
    const sss = screen.getByTestId('luk-house-chips-SSS');
    await waitFor(() => expect(sss.textContent).toContain('🩳 SI 22%'));
    const card = screen.getByTestId('luk-tile-SSS');
    expect(card.textContent).not.toContain('🚀');
    expect(card.querySelector('.cm-badge-explosive')).toBeNull();
    expect(card.querySelector('.cm-badge-enterable, [data-testid^="enterable"]')).toBeNull();
    expect((card.textContent || '').split('🩳 SI 22%').length - 1).toBe(1);
    // the long card is not a short card
    expect(screen.getByTestId('luk-tile-AAA').getAttribute('data-side')).toBeNull();
    expect(screen.getByTestId('luk-tile-AAA').className).not.toMatch(/luk-card-short/);
    expect(screen.queryByTestId('luk-side-AAA')).toBeNull();
    expect(screen.getByTestId('luk-chip-AAA-px_vol_text').textContent).toBe(LONG_TILE.chips.px_vol_text);
  });

  it('NEGATIVE: the room POST carries no short symbol; a sub of short cards only posts nothing', async () => {
    stub(() => MIXED_BOARD);
    let r = await mount('/chart-maps?tab=luk&sub=pullback_reversal');
    await waitFor(() => expect(roomPosts()).toHaveLength(1));
    expect(JSON.parse(roomPosts()[0][1].body).symbols).toEqual(['AAA']);
    r.unmount();
    _resetBounceRoomCache();
    stub(() => SHORTS_BOARD);
    r = await mount('/chart-maps?tab=luk&sub=shorts');
    await waitFor(() => expect(screen.getByTestId('luk-house-chips-SSS').textContent).toContain('🩳 SI 22%'));
    expect(roomPosts()).toHaveLength(0);
    r.unmount();
  });
});

describe('🥇 ↓ the 🏁 side chips', () => {
  it('the served side chips print with their counts; a click sets ?side= and the 🏁 GET carries it', async () => {
    stub((u) => TR_BOARD(new URL(u, 'http://x').searchParams.get('side') === 'short' ? SHORT_TR : LONG_TR));
    await mount('/chart-maps?tab=luk&sub=track_record&span=5d');
    expect(lukGets()[0]).toMatch(/\/chart-maps\/luk\?sub=track_record&span=5d$/);
    expect(screen.getByTestId('luk-tr-side-long').textContent).toBe('↑ Long · 4');
    expect(screen.getByTestId('luk-tr-side-short').textContent).toBe('↓ Short · 2');
    expect(screen.getByTestId('luk-tr-side-long').getAttribute('aria-current')).toBe('true');
    expect(screen.getByTestId('luk-tr-side-short').getAttribute('aria-current')).toBeNull();
    expect(screen.queryByTestId('luk-tr-side-note')).toBeNull();
    fireEvent.click(screen.getByTestId('luk-tr-side-short'));
    expect(where().get('side')).toBe('short');
    expect(where().get('span')).toBe('5d');
    await waitFor(() => expect(screen.getByTestId('luk-tr-title').textContent).toBe(SHORT_TR.title));
    expect(lukGets().some((u) => /\/chart-maps\/luk\?sub=track_record&span=5d&side=short$/.test(u))).toBe(true);
    expect(screen.getByTestId('luk-tr-side-note').textContent).toBe(SHORT_NOTE);
    expect(screen.getByTestId('luk-tr-side-short').getAttribute('aria-current')).toBe('true');
    // the span chip keeps the side
    expect(new URL(screen.getByTestId('luk-tr-span-all').getAttribute('href')!, 'http://x').searchParams.get('side')).toBe('short');
  });

  it('NEGATIVE: side is never sent off the 🏁 sub (a card sub, a scan sub, no sub)', async () => {
    stub(() => SHORTS_BOARD);
    for (const path of ['/chart-maps?tab=luk&sub=shorts&side=short', '/chart-maps?tab=luk&sub=pullback_reversal&side=short',
      '/chart-maps?tab=luk&side=short']) {
      const r = await mount(path);
      r.unmount();
    }
    expect(lukGets()).toHaveLength(3);
    for (const u of lukGets()) expect(new URL(u, 'http://x').searchParams.has('side'), u).toBe(false);
  });
});

describe('LukTrackRecord — the side block', () => {
  beforeEach(() => {
    fetchMock = vi.fn(() => new Promise(() => {}));
    vi.stubGlobal('fetch', fetchMock);
  });
  const mountTr = (blocks: LukTr[], path = '/chart-maps?tab=luk&sub=track_record&span=5d') =>
    render(<MemoryRouter initialEntries={[path]}>{blocks.map((b, i) => <div key={i} data-testid={`blk-${i}`}><LukTrackRecord track={b} /></div>)}<Where /></MemoryRouter>);

  it('NEGATIVE (C4): the short block (views null) draws no Tape head, no toggle, no entry-tape request — the long block beside it does', async () => {
    mountTr([LONG_TR, SHORT_TR]);
    const long = screen.getByTestId('blk-0');
    const short = screen.getByTestId('blk-1');
    expect(Array.from(long.querySelectorAll('th')).map((t) => t.textContent)).toContain('Tape');
    expect(Array.from(short.querySelectorAll('th')).map((t) => t.textContent)).toEqual(HEADS.map((h) => h.label));
    expect(long.querySelector('[data-testid^="luk-tr-open-"]')).not.toBeNull();
    expect(short.querySelector('[data-testid^="luk-tr-open-"]')).toBeNull();
    expect(short.querySelector('.ptt__mini-cell')).toBeNull();
    await waitFor(() => expect(urls().some((u) => u.includes(`/chart-maps/luk/entry-tape?id=${encodeURIComponent(ID_L)}`))).toBe(true));
    for (const u of urls()) expect(u).not.toContain(encodeURIComponent(ID_S));
    // the short row's served cells print verbatim
    expect(short.textContent).toContain('shorted 9.98 at 10:07');
    expect(short.textContent).toContain('stopped 11:02 · −1.05R · R = 4.0% of price');
  });

  it('NEGATIVE (C8): no pooled "All" chip and no Side column — two served chips only', () => {
    mountTr([SHORT_TR]);
    const chips = screen.getByTestId('luk-tr-sides').querySelectorAll('a');
    expect(Array.from(chips).map((a) => a.getAttribute('data-testid'))).toEqual(['luk-tr-side-long', 'luk-tr-side-short']);
    expect(screen.getByTestId('luk-tr-sides').textContent).not.toMatch(/\ball\b/i);
    expect(Array.from(document.querySelectorAll('th')).map((t) => t.textContent)).not.toContain('Side');
  });

  it('NEGATIVE: no `sides` served → no chip row and no side note (an older block)', () => {
    const older = { ...LONG_TR } as LukTr;
    delete older.sides; delete older.side; delete older.side_param; delete older.side_note;
    mountTr([older]);
    expect(screen.queryByTestId('luk-tr-sides')).toBeNull();
    expect(screen.queryByTestId('luk-tr-side-note')).toBeNull();
    expect(screen.getByTestId('luk-tr-title').textContent).toBe(LONG_TR.title);
  });

  it('NEGATIVE: a side whose n is null (its rows could not be read) prints its label with no count', () => {
    mountTr([{ ...LONG_TR, sides: SIDES(4, null) }]);
    expect(screen.getByTestId('luk-tr-side-short').textContent).toBe('↓ Short');
    expect(screen.getByTestId('luk-tr-side-long').textContent).toBe('↑ Long · 4');
  });

  it('the chips sit above the span chips; a chip keeps the other params', () => {
    mountTr([LONG_TR], '/chart-maps?tab=luk&sub=track_record&span=5d&cat=win');
    const sec = screen.getByTestId('luk-tr');
    const ids = Array.from(sec.querySelectorAll('[data-testid]')).map((e) => e.getAttribute('data-testid'))
      .filter((t) => ['luk-tr-title', 'luk-tr-sides', 'luk-tr-spans'].includes(t!));
    expect(ids).toEqual(['luk-tr-title', 'luk-tr-sides', 'luk-tr-spans']);
    fireEvent.click(screen.getByTestId('luk-tr-side-short'));
    expect(where().get('side')).toBe('short');
    expect(where().get('cat')).toBe('win');
    expect(where().get('span')).toBe('5d');
  });
});

/* tsc-safe source read (no node types in the app tsconfig). */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('LukBoard.tsx — the pinned shape (P3, the realtime contract)', () => {
  it('useCardLive( appears exactly once; the four house chips are still mounted for the long cards', async () => {
    const src = await readSource('src/components/LukBoard.tsx');
    expect((src.match(/useCardLive\(/g) || []).length).toBe(1);
    for (const chip of ['<GrowthChip', '<ShortInterestChip', '<ExplosiveChip', '<EnterableChip']) expect(src, chip).toContain(chip);
  });
});

describe('📱 430 px — the short pills and the side chips wrap, never widen the page', () => {
  it('the chip-wrap selector list carries .luk-pills .luk-side on its one line; .luk-sides wraps; .luk-side has min-width 0', async () => {
    const css = await readSource('src/styles/luk.css');
    const m = css.match(/\n([^{}\n]*\.luk-chip-row \.cm-badge[^{}\n]*)\{([^}]*)\}/);
    expect(m).not.toBeNull();
    expect(m![1]).toContain('.luk-pills .luk-side');
    expect(m![2]).toMatch(/white-space:\s*normal/);
    expect(m![2]).toMatch(/overflow-wrap:\s*anywhere/);
    const rule = (sel: RegExp) => css.match(new RegExp(`(^|\\n)\\s*${sel.source}\\s*\\{([^}]*)\\}`))?.[2] ?? null;
    expect(rule(/\.luk-sides/)).toMatch(/flex-wrap:\s*wrap/);
    expect(rule(/\.luk-sides/)).toMatch(/min-width:\s*0\b/);
    expect(rule(/\.luk-side/)).toMatch(/min-width:\s*0\b/);
    expect(rule(/\.luk-card-short/)).not.toBeNull();
  });
  it('NEGATIVE: the short card and the side chip row carry no inline width / nowrap / overflow attribute', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 430 });
    stub(() => SHORTS_BOARD);
    const r = await mount('/chart-maps?tab=luk&sub=shorts');
    const card = screen.getByTestId('luk-tile-SOXS');
    expect(within(card).getByTestId('luk-chips-SOXS').className).toMatch(/\bluk-chip-row\b/);
    for (const el of [card, ...Array.from(card.querySelectorAll('.luk-side, .luk-chip'))]) {
      const style = el.getAttribute('style') || '';
      expect(style).not.toMatch(/width|nowrap|overflow/);
    }
    r.unmount();
    vi.unstubAllGlobals();
    fetchMock = vi.fn(() => new Promise(() => {}));
    vi.stubGlobal('fetch', fetchMock);
    render(<MemoryRouter><LukTrackRecord track={SHORT_TR} /></MemoryRouter>);
    const row = screen.getByTestId('luk-tr-sides');
    expect(row.className).toMatch(/\bluk-chip-row\b/);
    expect(row.className).toMatch(/\bluk-sides\b/);
    expect(row.getAttribute('style')).toBeNull();
  });
});
