/* OrderFlowTab — 🧱 the Order Flow tab (2026-12-07, orderflow-tab spec rev 2 §3.4 / §3.5, WP-C rank-fe).
 * Ajay: "give me the top list of 5 based on most monstrous order book". 🔴 outside Gajjala; UNMEASURED; display only.
 * Rows: exactly 5 from a 9-name payload, the rest folded with their ages; the untouched cell always carries its % from
 * mid. FAKE banner only when fake. Notes inside the ⓘ fold, never on the landing (the served bait line joins the head
 * only when a shown row was sampled outside RTH). A row tap → the 👀 Watch focus deep link.
 * NEGATIVES: non-owner → nothing and no POST; empty Watch → no POST and a sentence, never an empty table; no $ alone. */
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { API } from '../lib/apiBase';
import { DEPTH_RANK_PATH, OF_HOW_TRADERS, OF_UI } from '../lib/depthRank';

const me = vi.hoisted(() => ({ user: null as unknown, loading: false }));
const ggw = vi.hoisted(() => ({ phase: 'ok' as string, symbols: [] as string[] }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => me }));
vi.mock('../lib/ggWatchList', () => ({
  useGgwList: () => ({ phase: ggw.phase, symbols: ggw.symbols, full: false, full_text: null, labels: null, busy: null, msg: null }),
}));

import OrderFlowTab from './OrderFlowTab';

function row(sym: string, over: Record<string, unknown> = {}) {
  return {
    symbol: sym, rank: 1, pass_id: 3, session: 'rth', sampled_et: '10:00:00 ET', age_s: 42, dwell_s: 30, n_s: 30,
    yours: false, book_usd: 1_250_000, bid_usd: 700_000, ask_usd: 550_000, bid_sh: 70_000, ask_sh: 55_000,
    imbalance_pct: 12.5,
    wall: { side: 'bid', price: 9.95, untouched_sh: 20_000, untouched_usd: 199_000, peak_sh: 25_000, dist_pct: -0.5 },
    wall_now: null, added_bid: null, pulled_bid: null, added_ask: null, pulled_ask: null, spread_pct: 0.1, mid: 10,
    venues_seen: [], sane: true, ...over,
  };
}
function payload(over: Record<string, unknown> = {}) {
  return {
    rev: 'r1', rank_rev: 'x', fake: false, banner: null, state: 'ok', text: null, as_of_et: '10:01:00 ET', by: 'k1',
    by_options: [{ key: 'k1', label: 'Untouched $' }, { key: 'k2', label: 'Book $' }, { key: 'k3', label: 'Imbalance' }],
    top_n: 5, dwell_s: 30, poll_ms: 30_000, pass_id: 3, pass_done_et: '10:00:30 ET', last_pass_s: 186,
    slots: { max: 3, sampler: 2, books_open: ['AAPL'] }, universe_n: 9, sampled_n: 9,
    rows: ['A1', 'A2', 'A3', 'A4', 'A5'].map((s, i) => row(s, { rank: i + 1, yours: s === 'A2' })),
    rest: ['B1', 'B2', 'B3', 'B4'].map((s, i) => row(s, { rank: 6 + i, age_s: 200 + i })),
    not_ranked: [{ symbol: 'ZZ', state: 'no_book', text: 'no book yet' }],
    notes: { unmeasured: 'N-UNMEASURED', gg: 'N-GG', depth: 'N-DEPTH', bait: 'N-BAIT', venue: 'N-VENUE', price: 'N-PRICE',
      nulls: 'N-NULLS', honesty: 'N-HONESTY', coverage: 'N-COVERAGE', pulled: 'N-PULLED' },
    ...over,
  };
}

let body: unknown;
let fetchMock: ReturnType<typeof vi.fn>;
const posts = () => fetchMock.mock.calls.filter((c) => String(c[0]) === `${API}${DEPTH_RANK_PATH}`);
const flush = async () => { await act(async () => { for (let i = 0; i < 8; i += 1) await Promise.resolve(); }); };

function Where() {
  const loc = useLocation();
  return <p data-testid="where">{loc.pathname + loc.search}</p>;
}
async function mount() {
  const out = render(
    <MemoryRouter initialEntries={['/chart-maps?tab=order_flow']}>
      <Routes><Route path="/chart-maps" element={<><OrderFlowTab /><Where /></>} /></Routes>
    </MemoryRouter>,
  );
  await flush();
  return out;
}

beforeEach(() => {
  me.user = { email: 'x', is_primary_admin: true };
  me.loading = false;
  ggw.phase = 'ok';
  ggw.symbols = ['A1', 'A2', 'A3', 'A4', 'A5', 'B1', 'B2', 'B3', 'B4'];
  body = payload();
  fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => body }) as Response);
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { vi.unstubAllGlobals(); });

describe('OrderFlowTab — rows', () => {
  it('exactly 5 rows from a 9-name payload; the other 4 sit in the fold, each with its age', async () => {
    await mount();
    const top = screen.getByTestId('of-rows');
    expect(within(top).getAllByTestId('of-row')).toHaveLength(5);
    expect(within(top).getAllByTestId('of-sym').map((e) => e.textContent)).toEqual(['A1', 'A2', 'A3', 'A4', 'A5']);
    const rest = screen.getByTestId('of-rest');
    expect(rest.tagName).toBe('DETAILS');
    const restRows = within(rest).getAllByTestId('of-row');
    expect(restRows).toHaveLength(4);
    expect(within(rest).getAllByTestId('of-age').map((e) => e.textContent)).toEqual(['3m 20s', '3m 21s', '3m 22s', '3m 23s']);
  });

  it('the untouched cell always carries its % from mid beside the $; book $, signed imbalance and age render', async () => {
    await mount();
    const top = screen.getByTestId('of-rows');
    for (const cell of within(top).getAllByTestId('of-wall')) {
      expect(cell.textContent).toMatch(/\$199\.0K/);
      expect(cell.textContent).toMatch(/-0\.50% from mid/);
    }
    expect(top.textContent).toContain('$1.3M');
    expect(top.textContent).toContain('+12.50%');
    expect(within(top).getAllByTestId('of-age')[0].textContent).toBe('42s');
  });

  it('NEGATIVE: a wall without its % from mid never shows its $ alone', async () => {
    body = payload({ rows: [row('W1', { wall: { side: 'bid', price: 9.95, untouched_sh: 1, untouched_usd: 199_000 } })], rest: [] });
    await mount();
    const cell = screen.getByTestId('of-wall');
    expect(cell.textContent).toBe('—');
    expect(cell.textContent).not.toMatch(/\$/);
  });

  it('the 📖 yours tag only on a row whose book is yours', async () => {
    await mount();
    const tags = within(screen.getByTestId('of-rows')).getAllByTestId('of-yours');
    expect(tags).toHaveLength(1);
    expect(tags[0].closest('[data-testid="of-row"]')!.textContent).toContain('A2');
  });

  it('not-ranked names are greyed in their own fold, with the served words', async () => {
    await mount();
    const nr = screen.getByTestId('of-notranked');
    expect(nr.textContent).toContain('ZZ — no book yet');
    expect(nr.querySelector('.of-grey')).not.toBeNull();
  });

  it('head: UNMEASURED chip, the served pass/slots line, the order selector from by_options', async () => {
    await mount();
    expect(screen.getByTestId('of-unmeasured').textContent).toBe('UNMEASURED');
    expect(screen.getByTestId('of-pass').textContent).toBe('one pass ≈ 3.1 min · slots: 2 sampler / 1 yours');
    const sel = screen.getByTestId('of-by') as HTMLSelectElement;
    expect(Array.from(sel.options).map((o) => o.textContent)).toEqual(['Untouched $', 'Book $', 'Imbalance']);
    expect(sel.value).toBe('k1');
  });

  it('picking an order POSTs that key', async () => {
    await mount();
    fireEvent.change(screen.getByTestId('of-by'), { target: { value: 'k3' } });
    await flush();
    const last = posts()[posts().length - 1];
    expect(JSON.parse(String((last[1] as RequestInit).body))).toEqual({ symbols: ggw.symbols, by: 'k3' });
  });
});

describe('OrderFlowTab — universe (his Q4: the 👀 Watch names only)', () => {
  it('NEGATIVE: posts exactly his served Watch names and never reads the Watch board (its seat rows are not the universe)', async () => {
    await mount();
    expect(posts().length).toBeGreaterThan(0);
    for (const c of posts()) expect(JSON.parse(String((c[1] as RequestInit).body)).symbols).toEqual(ggw.symbols);
    const urls = fetchMock.mock.calls.map((c) => String(c[0]));
    expect(urls.filter((u) => u.includes('/chart-maps/gajjala-watch'))).toEqual([]);
    expect(urls.every((u) => u === `${API}${DEPTH_RANK_PATH}`)).toBe(true);
  });
});

describe('OrderFlowTab — banner, notes, sessions', () => {
  it('the FAKE banner only when the feed is fake (served words)', async () => {
    body = payload({ fake: true, banner: 'FAKE FEED — test data' });
    await mount();
    expect(screen.getByTestId('of-fake').textContent).toBe('FAKE FEED — test data');
  });

  it('NEGATIVE: no FAKE banner on a real feed', async () => {
    await mount();
    expect(screen.queryByTestId('of-fake')).toBeNull();
    expect(document.body.textContent).not.toContain(OF_UI.fakeFallback);
  });

  it('every served note and the §3.4 lines sit INSIDE the ⓘ fold', async () => {
    await mount();
    const fold = screen.getByTestId('of-fold');
    expect(fold.tagName).toBe('DETAILS');
    expect(fold.hasAttribute('open')).toBe(false);
    for (const n of ['N-UNMEASURED', 'N-GG', 'N-DEPTH', 'N-BAIT', 'N-VENUE', 'N-PRICE', 'N-NULLS', 'N-HONESTY', 'N-COVERAGE', 'N-PULLED']) {
      expect(fold.textContent).toContain(n);
    }
    for (const t of OF_HOW_TRADERS) expect(fold.textContent).toContain(t);
  });

  it('NEGATIVE: in RTH no note is on the landing (outside the fold)', async () => {
    await mount();
    const fold = screen.getByTestId('of-fold');
    const outside = screen.getByTestId('of-tab').textContent!.replace(fold.textContent!, '');
    for (const n of ['N-UNMEASURED', 'N-GG', 'N-DEPTH', 'N-BAIT', 'N-VENUE', 'N-PRICE', 'N-NULLS', 'N-HONESTY', 'N-COVERAGE', 'N-PULLED']) {
      expect(outside).not.toContain(n);
    }
    expect(screen.queryByTestId('of-bait')).toBeNull();
  });

  it('a row sampled outside RTH puts the served bait note in the head (spec §3.2 default) and labels its age', async () => {
    body = payload({ rows: [row('P1', { session: 'pre' })], rest: [] });
    await mount();
    expect(screen.getByTestId('of-bait').textContent).toBe('N-BAIT');
    expect(screen.getByTestId('of-age').textContent).toBe('42s · pre');
  });
});

describe('OrderFlowTab — states', () => {
  it('before the first pass: the served text, never an empty table', async () => {
    body = payload({ rows: [], rest: [], text: 'first pass ≈ 3 min', last_pass_s: null });
    await mount();
    expect(screen.queryByTestId('of-rows')).toBeNull();
    expect(screen.getByTestId('of-norows').textContent).toBe('first pass ≈ 3 min');
  });

  it('service down: the served words, no table', async () => {
    body = { state: 'service_down', text: 'depth service not reachable', rows: [], rest: [], not_ranked: [] };
    await mount();
    expect(screen.queryByTestId('of-rows')).toBeNull();
    expect(screen.getByTestId('of-norows').textContent).toBe('depth service not reachable');
  });

  it('paused with rows still shown: the served state text sits above them', async () => {
    body = payload({ state: 'no_slot', text: 'paused — all 3 depth slots hold your \u{1F4D6} books; this tab never takes one' });
    await mount();
    expect(screen.getByTestId('of-state').textContent).toContain('paused');
    expect(within(screen.getByTestId('of-rows')).getAllByTestId('of-row')).toHaveLength(5);
  });

  it('NEGATIVE: an empty Watch → no POST and a sentence, never an empty table', async () => {
    ggw.symbols = [];
    await mount();
    expect(posts()).toHaveLength(0);
    expect(screen.getByTestId('of-empty-watch').textContent).toBe(OF_UI.emptyWatch);
    expect(screen.queryByTestId('of-rows')).toBeNull();
  });

  it('NEGATIVE: a loaded non-owner sees nothing and sends nothing', async () => {
    me.user = { email: 'x', is_primary_admin: false };
    await mount();
    expect(screen.queryByTestId('of-tab')).toBeNull();
    expect(posts()).toHaveLength(0);
  });

  it('NEGATIVE: a loading user sends nothing', async () => {
    me.user = null;
    me.loading = true;
    await mount();
    expect(posts()).toHaveLength(0);
  });
});

describe('OrderFlowTab — row tap', () => {
  it('a row tap → the 👀 Watch focus deep link', async () => {
    await mount();
    fireEvent.click(within(screen.getByTestId('of-rows')).getAllByTestId('of-row')[2].querySelector('.of-wall')!);
    expect(screen.getByTestId('where').textContent).toBe('/chart-maps?tab=gajjala_watch&focus=A3');
  });

  it('the symbol is a link to the same deep link', async () => {
    await mount();
    const a = within(screen.getByTestId('of-rows')).getAllByTestId('of-sym')[0] as HTMLAnchorElement;
    expect(a.getAttribute('href')).toBe('/chart-maps?tab=gajjala_watch&focus=A1');
  });

  it('NEGATIVE: no "bounce" on the rendered tab', async () => {
    await mount();
    expect(screen.getByTestId('of-tab').textContent!.toLowerCase()).not.toContain('bounce');
  });
});
