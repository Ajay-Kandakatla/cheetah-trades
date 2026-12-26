import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { ChartMaps } from './ChartMaps';
import { CM_TABS, TAB_META } from '../lib/chartMaps';
import { BAND_STRUCTURE_NA_TEXT } from '../lib/bandStructure';
import HB_FIXTURE from '../components/__fixtures__/high_beta_board_2026_10_14.json';
import HB_ACTION_FIXTURE from '../components/__fixtures__/high_beta_price_action_on_2026_12_26.json';
import { _resetRulesInfoCache } from '../hooks/useRulesInfo';
import { ENTERABLE_ON_PARAM } from '../lib/enterable';

/* ChartMaps — the /chart-maps study board.
 *
 * Fetch is stubbed with payloads copied from the REAL endpoint (verified
 * 2026-08-15 against GET /chart-maps on the live API), so this doubles as a
 * contract test: if backend/chart_maps/board.py renames a field, this fails
 * rather than the page silently rendering blank tiles.
 *
 * Locks the two things that would quietly mislead if they broke — the winners
 * tab always showing its stop-first losses next to the wins, and the demand
 * tab reporting that it is still scanning rather than "nothing matched".
 */

const VCP_TILE = {
  symbol: 'AVGO',
  name: 'Broadcom Inc.',
  href: '/sepa/AVGO?tab=setup',
  bars: Array.from({ length: 30 }, (_, i) => ({
    t: `2026-02-${String(i + 1).padStart(2, '0')}`,
    o: 380 + i, h: 385 + i, l: 375 + i, c: 382 + i, v: 3e7,
  })),
  bands: [{ kind: 'base', lo: 360.45, hi: 481.57, label: 'base 50d' }],
  lines: [
    { price: 396.81, label: 'PIVOT', tone: 'buy' },
    { price: 370.32, label: 'STOP', tone: 'stop' },
  ],
  markers: [],
  stats: [{ k: 'Tightness', v: '85' }, { k: 'Contractions', v: '4' }],
  why: 'tightens 23%→7% · volume drying up · 4 contractions',
  theme: 'ai_semis',
  badges: [{ text: 'Setup ready', tone: 'warn' }],
};

const VCP_BOARD = {
  tab: 'vcp', count: 1, matched: 265, scanned: 2974,
  tiles: [VCP_TILE],
  disclaimer: 'Study board. Past pattern outcomes are a measured sample of what happened, not a forecast.',
};

const WINNERS_BOARD = {
  tab: 'winners', count: 1,
  tiles: [{
    ...VCP_TILE,
    symbol: 'HASI', name: null, href: '/sepa/HASI?tab=breakout',
    bands: [], theme: null, pattern: 'triple_bottom',
    lines: [
      { price: 396.81, label: 'BREAKOUT', tone: 'buy' },
      { price: 405.0, label: 'TARGET', tone: 'target' },
      { price: 370.32, label: 'STOP', tone: 'stop' },
    ],
    markers: [{ date: '2026-02-05', label: 'confirmed', kind: 'confirm' }],
    why: 'Triple Bottom — hit target in 5 bars',
    badges: [{ text: 'Target hit', tone: 'good' }],
  }],
  excluded_already_past_target: 8,
  patterns: ['cup_with_handle', 'double_bottom', 'triple_bottom'],
  record: {
    overall: { wins: 57, losses: 52, n: 109, win_pct: 52.3 },
    by_pattern: [
      { pattern: 'cup_with_handle', label: 'Cup With Handle', wins: 17, losses: 32, n: 49, win_pct: 34.7 },
      { pattern: 'double_bottom', label: 'Double Bottom', wins: 28, losses: 13, n: 41, win_pct: 68.3 },
      { pattern: 'inverse_head_shoulders', label: 'Inverse Head Shoulders', wins: 0, losses: 3, n: 3, win_pct: 0.0 },
    ],
    caveat: 'Wins are target-before-stop within 21 bars. Stop brackets differ ~2x between patterns, so these win rates are NOT comparable across patterns.',
  },
  disclaimer: 'Study board.',
};

const WARMING_BOARD = {
  tab: 'zones', count: 0, tiles: [], warming: true,
  universe_key: 'sp1500_plus', note: 'scanning for demand-zone pullbacks…',
};

function stubFetch(byTab: Record<string, unknown>) {
  return vi.fn(async (url: string) => {
    const tab = new URL(url, 'http://x').searchParams.get('tab') || 'vcp';
    return { ok: true, status: 200, json: async () => byTab[tab] ?? { tab, count: 0, tiles: [] } } as Response;
  });
}

/* Most tests read the VCP payload, so they pin ?tab=vcp — a bare /chart-maps
 * opens on Back in Demand since the 2026-09-06 most-used reorder (tested below). */
const draw = (entry = '/chart-maps?tab=vcp') => render(<MemoryRouter initialEntries={[entry]}><ChartMaps /></MemoryRouter>);

/* usageTracker is fire-and-forget (sendBeacon); mocked so the tab-open counts
 * the strip's order is re-cut from can be asserted. */
const TRACK = vi.hoisted(() => ({ trackFeature: vi.fn() }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: TRACK.trackFeature }));

/* Access features (backend/access/store.py): `catalysts` is its own grant, so
 * the Catalysts tab is offered only to users who hold it. Mutable per test. */
const FEATS = vi.hoisted(() => ({ loaded: true, set: new Set(['chart-maps', 'catalysts']) }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: FEATS.loaded, features: FEATS.set, catalog: [], email: null }),
}));

beforeEach(() => {
  vi.stubGlobal('fetch', stubFetch({ vcp: VCP_BOARD, winners: WINNERS_BOARD, zones: WARMING_BOARD }));
  FEATS.loaded = true;
  FEATS.set = new Set(['chart-maps', 'catalysts']);
  TRACK.trackFeature.mockClear();
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('ChartMaps', () => {
  it('renders the VCP tab tiles as links', async () => {
    draw();
    expect(await screen.findByText('AVGO')).toBeInTheDocument();
    // Pinned on ?tab=vcp since the 2026-09-06 reorder, so the link also
    // carries the return query (from_q) — the SEPA hand-off itself is unchanged.
    expect(screen.getByRole('link', { name: /AVGO — open SEPA detail/ }).getAttribute('href'))
      .toMatch(/^\/sepa\/AVGO\?tab=setup&from=chart-maps(&|$)/);
    expect(screen.getByText(/tightens 23%/)).toBeInTheDocument();
  });

  it('offers all three tabs', () => {
    draw();
    [/Strong VCP/, /Back in Demand/, /Past Winners/].forEach((label) => {
      expect(screen.getByRole('tab', { name: label })).toBeInTheDocument();
    });
    // Most-used first (2026-09-06): the demand boards open the strip, in the
    // module's own order — a reorder of CM_TABS is what the strip renders.
    const tabs = screen.getAllByRole('tab');
    CM_TABS.slice(0, 3).forEach((t, i) => expect(tabs[i]).toHaveTextContent(TAB_META[t].label));
    expect(tabs[0]).toHaveTextContent('Back in Demand');
  });

  it('a bare /chart-maps opens on Back in Demand — the most-used tab (2026-09-06)', async () => {
    draw('/chart-maps');
    expect(screen.getByRole('tab', { name: 'Back in Demand' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: 'Strong VCP' })).toHaveAttribute('aria-selected', 'false');
    // Its stub is the warming payload, so the scanning panel is the proof the
    // demand board (not VCP's tiles) is what loaded.
    expect(await screen.findByRole('status')).toBeInTheDocument();
    expect(screen.getByText(/Scanning|Loading the/)).toBeInTheDocument();
    expect(screen.queryByText('AVGO')).not.toBeInTheDocument();
  });

  it('counts every tab open under chart-maps:tab:<tab> so the order can be re-cut from use', async () => {
    draw('/chart-maps?tab=zones');
    expect(TRACK.trackFeature).toHaveBeenCalledWith('chart-maps:tab:zones');
    fireEvent.click(screen.getByRole('tab', { name: 'Strong VCP' }));
    await waitFor(() => expect(TRACK.trackFeature).toHaveBeenCalledWith('chart-maps:tab:vcp'));
    // Once per open, not once per render.
    expect(TRACK.trackFeature.mock.calls.filter((c) => c[0] === 'chart-maps:tab:zones')).toHaveLength(1);
  });

  it('counts the retired ?tab=supply bookmark as ICT, never as supply (NEGATIVE)', () => {
    draw('/chart-maps?tab=supply');
    expect(TRACK.trackFeature).toHaveBeenCalledWith('chart-maps:tab:ict');
    expect(TRACK.trackFeature).not.toHaveBeenCalledWith('chart-maps:tab:supply');
  });

  it('the Window dropdown offers 2, 3 and 5 years and asks the API for that many bars (2026-09-06)', async () => {
    // Ajay: "make sure we have this in all the chart map calculations and
    // dropdown time frames." 5 years = board.BARS_MAX (1260 bars).
    draw();
    await screen.findByText('AVGO');
    const win = screen.getByRole('combobox', { name: /Window/ }) as HTMLSelectElement;
    const options = Array.from(win.options).map((o) => `${o.value}:${o.textContent}`);
    expect(options).toEqual([':Default', '130:6 months', '180:9 months', '252:1 year', '504:2 years', '756:3 years', '1260:5 years']);
    fireEvent.change(win, { target: { value: '756' } });
    await waitFor(() => {
      const urls = (fetch as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
      expect(urls.some((u) => u.includes('tab=vcp') && u.includes('days=756'))).toBe(true);
    });
  });

  it('Deep Demand is cards only — the zone-edge text list no longer opens it (2026-09-06)', async () => {
    // Ajay: "change the deep demand to be like In Demand with charts and
    // cards". Until then ZoneEdgeBoard mode="breaking" (~200 text rows) sat
    // above this tab's cards and fetched /supply-demand/zone-edge.
    // 2026-09-16: the served empty-state note is about ARRIVALS at the next
    // level down (2nd or 3rd), not about "a second band".
    vi.stubGlobal('fetch', stubFetch({ deep_demand: { tab: 'deep_demand', count: 0, tiles: [], note: 'scanning for deeper demand-level arrivals' } }));
    draw('/chart-maps?tab=deep_demand');
    expect(await screen.findByText(/scanning for deeper demand-level arrivals/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Zone edge')).not.toBeInTheDocument();
    expect(screen.queryByText(/Breaking resistance/)).not.toBeInTheDocument();
    const urls = (fetch as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes('zone-edge'))).toBe(false);
    expect(urls.some((u) => u.includes('tab=deep_demand'))).toBe(true);
  });

  it('the 🚀 Breaking tab draws the last zone-edge pass as cards under its stamp', async () => {
    const tile = {
      ...VCP_BOARD.tiles[0], symbol: 'BWA', name: 'BorgWarner Inc.', href: '/sepa/BWA?tab=supply',
      title: 'BWA — 🚀 broke $65.32–66.32',
      why: '$68 · broke +1.8% today its last supply band $65.32–66.32 · 2 supply above · since 09:31',
      badges: [{ text: '🚀 broke +1.8% today', tone: 'good' }, { text: '2 supply above', tone: 'warn' }],
      stats: [{ k: 'Ceiling', v: '65.32–66.32' }, { k: 'Room', v: '+16.7% -> 78.82' }],
    };
    vi.stubGlobal('fetch', stubFetch({ breaking: {
      tab: 'breaking', count: 1, matched: 1, tiles: [tile], hidden_low_room: 0, min_room: 5,
      pass_as_of: '2026-09-04T15:59:03-04:00', pass_date: '2026-09-04', in_session: false,
      reason: 'last pass 2026-09-04; no pass yet today',
    } }));
    draw('/chart-maps?tab=breaking');
    expect(screen.getByRole('tab', { name: '🚀 Breaking' })).toHaveAttribute('aria-selected', 'true');
    expect(await screen.findByText('BWA')).toBeInTheDocument();
    expect(screen.getByTestId('breaking-pass')).toHaveTextContent('last pass 2026-09-04; no pass yet today (15:59 ET)');
    expect(screen.getByText(/broke \+1\.8% today its last supply band/)).toBeInTheDocument();
    expect(screen.getByText('🚀 broke +1.8% today')).toBeInTheDocument();
    expect(TRACK.trackFeature).toHaveBeenCalledWith('chart-maps:tab:breaking');
    // NEGATIVE: the tab is a board — the zone-edge list endpoint is never asked.
    const urls = (fetch as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes('tab=breaking'))).toBe(true);
    expect(urls.some((u) => u.includes('zone-edge'))).toBe(false);
  });

  it('says which tape the now lines came from outside regular hours, on any tab (2026-09-08)', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: { ...VCP_BOARD, tape_session: 'premarket' } }));
    draw('/chart-maps?tab=vcp');
    expect(await screen.findByTestId('session-note')).toHaveTextContent(/pre-market prints/);
    expect(screen.queryByTestId('breaking-pass')).toBeNull();
  });

  it('NEGATIVE: no session note in regular hours or when the board carries no clock', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: { ...VCP_BOARD, tape_session: 'rth' } }));
    draw('/chart-maps?tab=vcp');
    expect(await screen.findByText(VCP_BOARD.tiles[0].symbol)).toBeInTheDocument();
    expect(screen.queryByTestId('session-note')).toBeNull();
  });

  it('the 🚀 Breaking tab prints the last-lid-break study under the pass line (2026-09-07)', async () => {
    vi.stubGlobal('fetch', stubFetch({ breaking: {
      tab: 'breaking', count: 0, matched: 0, tiles: [], hidden_low_room: 0, min_room: 5,
      pass_as_of: '2026-09-04T15:59:03-04:00', pass_date: '2026-09-04', in_session: false,
      reason: 'last pass 2026-09-04; no pass yet today',
      lid_break: { as_of: '2026-09-07', events: 6393, names: 2138, hit_52w_21_pct: 57.5, hit_52w_21_n: 3967,
        placebo_any_21_pct: 24.0, placebo_up_21_pct: 26.4, failed_21_pct: 75.2,
        persistence: { split_date: '2026-03-16', names: 179, top_q_second_half_pct: 71.6, bottom_q_second_half_pct: 59.5, gap_pts: 12.1, rank_corr: 0.161 } },
    } }));
    draw('/chart-maps?tab=breaking');
    const line = await screen.findByTestId('lid-break-study');
    expect(line).toHaveTextContent('Last-lid breaks (study 2026-09-07): 6393 breaks of the last lid across 2138 names');
    expect(line).toHaveTextContent('58% reached the prior 52-week high within 21 sessions (n=3967) vs 24% from any day / 26% from any up-day');
    expect(line).toHaveTextContent('75% closed back under the lid within 21');
    expect(line).toHaveTextContent('frame’s high stands in for the all-time high');
  });

  it('the study line is absent until the study has run (NEGATIVE)', async () => {
    vi.stubGlobal('fetch', stubFetch({ breaking: {
      tab: 'breaking', count: 0, matched: 0, tiles: [], hidden_low_room: 0, min_room: 5,
      pass_as_of: '2026-09-04T15:59:03-04:00', pass_date: '2026-09-04', in_session: false, reason: 'x', lid_break: null,
    } }));
    draw('/chart-maps?tab=breaking');
    expect(await screen.findByTestId('breaking-pass')).toBeInTheDocument();
    expect(screen.queryByTestId('lid-break-study')).toBeNull();
  });

  it('reports how many matched out of how many were scanned', async () => {
    draw();
    expect(await screen.findByText(/265 matches/)).toBeInTheDocument();
    expect(screen.getByText(/2974 names scanned/)).toBeInTheDocument();
  });

  it('switches to the winners tab and shows the wins AND the stop-outs', async () => {
    draw();
    fireEvent.click(screen.getByRole('tab', { name: /Past Winners/ }));

    expect(await screen.findByText(/57 hit target/)).toBeInTheDocument();
    expect(screen.getByText(/52 stopped out/)).toBeInTheDocument();
    expect(screen.getByText(/109 resolved setups/)).toBeInTheDocument();
    // the excluded-late count is surfaced, not silently dropped
    expect(screen.getByText(/8 more were already past target/)).toBeInTheDocument();
  });

  it('carries the cross-pattern caveat and flags thin samples', async () => {
    draw();
    fireEvent.click(screen.getByRole('tab', { name: /Past Winners/ }));

    expect(await screen.findByText(/NOT\s+comparable across patterns/)).toBeInTheDocument();
    // inverse H&S has n=3 — below the 20-observation floor
    expect(screen.getByText('small n')).toBeInTheDocument();
    // cup-with-handle (n=49) and double bottom (n=41) are not flagged
    expect(screen.getAllByText('small n')).toHaveLength(1);
  });

  it('shows each pattern record with its losses, never wins alone', async () => {
    draw();
    fireEvent.click(screen.getByRole('tab', { name: /Past Winners/ }));
    expect(await screen.findByText(/17 hit target · 32 stopped out · 34.7% of 49/))
      .toBeInTheDocument();
  });

  it('says it is still scanning rather than "nothing matched" while warming', async () => {
    // The static sentence became a live panel (Ajay 2026-08-17: "its hard to
    // tell if its scanning or now"), and it must show even before the first
    // progress poll lands — the board's own `warming` flag drives it, so a
    // silent gap here is the exact regression to guard against.
    draw();
    fireEvent.click(screen.getByRole('tab', { name: 'Back in Demand' }));

    expect(await screen.findByRole('status')).toBeInTheDocument();
    expect(screen.getByText(/Scanning|Loading the/)).toBeInTheDocument();
    expect(screen.queryByText(/Nothing matched/i)).not.toBeInTheDocument();
  });

  it('requests the right tab and universe from the API', async () => {
    draw();
    await screen.findByText('AVGO');
    fireEvent.click(screen.getByRole('tab', { name: 'Back in Demand' }));

    await waitFor(() => {
      const urls = (globalThis.fetch as any).mock.calls.map((c: any[]) => String(c[0]));
      expect(urls.some((u: string) => u.includes('tab=zones') && u.includes('universe=full'))).toBe(true);
    });
  });

  it('surfaces a failed load instead of showing an empty board', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 503 } as Response)));
    draw();
    expect(await screen.findByText(/Couldn't load the board/)).toBeInTheDocument();
  });

  it('says nothing matched when the board is genuinely empty', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: { tab: 'vcp', count: 0, tiles: [] } }));
    draw();
    expect(await screen.findByText(/Nothing matched on this tab/)).toBeInTheDocument();
  });
});

// ── 0DTE tab (Ajay 2026-08-24) ───────────────────────────────────────────────
// Payload copied from the REAL endpoint (GET /chart-maps?tab=zero_dte on the
// live API, 2026-08-24 after the close), so this doubles as a contract test on
// the two fields no other tab has: `session` and `with_contract`.
const ZERO_DTE_BOARD = {
  tab: 'zero_dte',
  count: 2,
  matched: 13,
  expiry: '2026-08-24',
  with_chain: 13,
  with_contract: 3,
  session: {
    state: 'post',
    actionable: false,
    label: "After the close on expiry day — these contracts have settled. Strikes still listed are pennies with wide spreads; this is the day's record, not a live board.",
  },
  disclaimer: '0DTE is same-day-expiry options. Every threshold here is a house value with NO measured edge behind it — there is no intraday option history to backtest against.',
  tiles: [
    {
      symbol: 'QQQ',
      name: 'Invesco QQQ Trust',
      href: '/sepa/QQQ?tab=options',
      bars: Array.from({ length: 30 }, (_, i) => ({
        t: `2026-08-${String(i + 1).padStart(2, '0')}`,
        o: 700 + i, h: 705 + i, l: 698 + i, c: 703 + i, v: 4e7,
      })),
      bands: [{ kind: 'neutral', lo: 706, hi: 713, label: 'gamma walls' }],
      lines: [{ price: 706.5, label: 'now', tone: 'now' },
              { price: 707, label: 'put 707', tone: 'neutral' }],
      markers: [],
      stats: [
        { k: 'Expected move', v: '±0.45%' },
        { k: 'Call', v: '—' },
        { k: 'Put', v: '707 · 0.38x' },
        { k: 'Theta/day', v: '611% of premium' },
        { k: 'Spread', v: '10%' },
      ],
      why: "needs 0.38x today's expected move to double · dealers AMPLIFY · expected ±0.45% · theta 611%/day",
      badges: [{ text: 'Amplifying', tone: 'good' },
               { text: 'Theta > 2x premium', tone: 'warn' }],
    },
    {
      symbol: 'AAPL',
      name: 'Apple Inc.',
      href: '/sepa/AAPL?tab=options',
      bars: Array.from({ length: 30 }, (_, i) => ({
        t: `2026-08-${String(i + 1).padStart(2, '0')}`,
        o: 310 + i, h: 312 + i, l: 308 + i, c: 311 + i, v: 5e7,
      })),
      bands: [],
      lines: [{ price: 310.7, label: 'now', tone: 'now' }],
      markers: [],
      stats: [
        { k: 'Expected move', v: '±0.76%' },
        { k: 'Call', v: '—' },
        { k: 'Put', v: '—' },
        { k: 'Theta/day', v: '—' },
        { k: 'Spread', v: '—' },
      ],
      why: 'nothing clears the spread and delta floors · dealers AMPLIFY · expected ±0.76%',
      badges: [{ text: 'Nothing tradeable', tone: 'muted' }],
    },
  ],
};

describe('ChartMaps — the 0DTE tab', () => {
  const openTab = async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: VCP_BOARD, zero_dte: ZERO_DTE_BOARD }));
    draw();
    fireEvent.click(await screen.findByRole('tab', { name: /0DTE Options/i }));
  };

  it('tells the reader the board is NOT live before showing a single tile', async () => {
    // After the close the chain has settled. A thin board is correct then, but
    // without this banner it reads as broken.
    await openTab();
    expect(await screen.findByText('Not live')).toBeInTheDocument();
    expect(screen.getByText(/these contracts have settled/i)).toBeInTheDocument();
  });

  it('states how few names actually carry a tradeable contract', async () => {
    // The gap between with_chain and with_contract is where the cost floors
    // bite — the honest headline, not a footnote.
    await openTab();
    expect(await screen.findByText(/3 of 13 names have a contract/i)).toBeInTheDocument();
    expect(screen.getByText(/expiry 2026-08-24/i)).toBeInTheDocument();
  });

  it('renders the cost stats, including theta as a share of premium', async () => {
    await openTab();
    expect(await screen.findByText('707 · 0.38x')).toBeInTheDocument();
    expect(screen.getByText('611% of premium')).toBeInTheDocument();
    expect(screen.getByText('±0.45%')).toBeInTheDocument();
  });

  it('deep-links each tile to a SEPA tab that actually exists', async () => {
    // Shipped once pointing at ?tab=zero_dte, which SepaCandidate does not
    // define — every click silently fell back to the chart tab.
    await openTab();
    const link = await screen.findByRole('link', { name: /QQQ — open SEPA detail/ });
    const url = new URL(link.getAttribute('href')!, 'http://x');
    expect(url.pathname).toBe('/sepa/QQQ');
    expect(url.searchParams.get('tab')).toBe('options');
  });

  it('shows a name with nothing tradeable rather than hiding it', async () => {
    // Absence is information: AAPL has a chain and nothing worth buying on it.
    await openTab();
    expect(await screen.findByText('AAPL')).toBeInTheDocument();
    expect(screen.getByText('Nothing tradeable')).toBeInTheDocument();
    expect(screen.getByText(/nothing clears the spread and delta floors/i)).toBeInTheDocument();
  });

  it('keeps the no-measured-edge disclaimer on screen', async () => {
    await openTab();
    expect(await screen.findByText(/NO measured edge/i)).toBeInTheDocument();
  });

  it('offers no sort or liquidity control — there is nothing to sort by', async () => {
    // It reads live option chains, not the equity scan. A control that did
    // nothing would be worse than none.
    await openTab();
    await screen.findByText('Not live');
    expect(screen.queryByLabelText(/Sort/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Liquidity/i)).not.toBeInTheDocument();
  });
});

describe('background auto-refresh', () => {
  // Why: 2026-08-25 — a tab left open since ~10:57 kept showing that reload's
  // board while fresh scans landed server-side; there was NO code path that
  // ever refetched an idle tab. The interval is the fix; the hidden-tab guard
  // keeps a backgrounded browser from burning the API for nobody.
  it('refetches the board on the slow clock while the tab is visible', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      draw();
      expect(await screen.findByText('AVGO')).toBeInTheDocument();
      const before = (fetch as ReturnType<typeof vi.fn>).mock.calls.length;
      await vi.advanceTimersByTimeAsync(5 * 60_000 + 100);
      const after = (fetch as ReturnType<typeof vi.fn>).mock.calls.length;
      expect(after).toBeGreaterThan(before);
    } finally {
      vi.useRealTimers();
    }
  });

  it('does NOT refetch while the tab is hidden', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const spy = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
    try {
      draw();
      expect(await screen.findByText('AVGO')).toBeInTheDocument();
      const before = (fetch as ReturnType<typeof vi.fn>).mock.calls.length;
      await vi.advanceTimersByTimeAsync(5 * 60_000 + 100);
      const after = (fetch as ReturnType<typeof vi.fn>).mock.calls.length;
      expect(after).toBe(before);
    } finally {
      spy.mockRestore();
      vi.useRealTimers();
    }
  });
});

describe('tile links carry the tab back (2026-08-25)', () => {
  it('a tile clicked from a non-default tab returns to THAT tab', async () => {
    // Render the page on ?tab=vcp with an explicit extra param and check the
    // tile href carries from_q — the durable half of the round trip (the
    // state half is covered by navSource.test.ts resolveBack precedence).
    render(
      <MemoryRouter initialEntries={['/chart-maps?tab=vcp&sort=rs']}>
        <ChartMaps />
      </MemoryRouter>,
    );
    const link = await screen.findByRole('link', { name: /AVGO — open SEPA detail/ });
    const href = link.getAttribute('href') || '';
    const q = new URLSearchParams(href.split('?')[1]);
    expect(q.get('from')).toBe('chart-maps');
    expect(q.get('from_q')).toBe('tab=vcp&sort=rs');
  });
});

/* ── reaching vs already reached (Ajay 2026-08-31) ─────────────────────────── */
describe('the phase toggle', () => {
  it('shows on the two demand boards and nowhere else', async () => {
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByRole('tab', { name: /Approaching/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Already reached/ })).toBeInTheDocument();

    render(<MemoryRouter initialEntries={['/chart-maps?tab=vcp']}><ChartMaps /></MemoryRouter>);
    // VCP has one moment only — no toggle.
    expect(screen.getAllByRole('tab', { name: /Approaching/ })).toHaveLength(1); // only the zones render above
  });

  it('sends phase=approaching to the board and writes it to the URL', async () => {
    const fetchSpy = vi.mocked(fetch as any);
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones&phase=approaching']}><ChartMaps /></MemoryRouter>);
    await screen.findAllByRole('tab', { name: /Approaching/ });
    const urls = fetchSpy.mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) => u.includes('tab=zones') && u.includes('phase=approaching')))
      .toBe(true);
  });

  it('the default sends no phase param at all', async () => {
    const fetchSpy = vi.mocked(fetch as any);
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    await screen.findAllByRole('tab', { name: /Already reached/ });
    const urls = fetchSpy.mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) => u.includes('tab=zones') && !u.includes('phase='))).toBe(true);
  });
});

/* ── approaching: zone vs order block (Ajay 2026-08-31) ────────────────────── */
describe('the approach-target switch', () => {
  it('appears on both phases of zones, and sends target=order_block', async () => {
    const fetchSpy = vi.mocked(fetch as any);
    render(<MemoryRouter
      initialEntries={['/chart-maps?tab=zones&phase=approaching&target=order_block']}>
      <ChartMaps /></MemoryRouter>);
    expect(await screen.findByRole('tab', { name: 'Order block' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Demand zone' })).toBeInTheDocument();
    const urls = fetchSpy.mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) =>
      u.includes('phase=approaching') && u.includes('target=order_block'))).toBe(true);
  });

  it('reached + Order block = IN the block, and still sends the target', async () => {
    // Superseded same day: "hit the 'In the orderblock' to see all the
    // stocks" — the switch now lives on BOTH phases.
    const fetchSpy = vi.mocked(fetch as any);
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones&target=order_block']}>
      <ChartMaps /></MemoryRouter>);
    expect(await screen.findByRole('tab', { name: 'Order block' })).toBeInTheDocument();
    const urls = fetchSpy.mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) =>
      u.includes('tab=zones') && u.includes('target=order_block')
      && !u.includes('phase='))).toBe(true);
  });

  it('lens tabs get the three-state phase toggle, default All', async () => {
    const fetchSpy = vi.mocked(fetch as any);
    render(<MemoryRouter initialEntries={['/chart-maps?tab=undervalue']}>
      <ChartMaps /></MemoryRouter>);
    expect(await screen.findByRole('tab', { name: 'All' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Already reached/ })).toBeInTheDocument();
    // default All sends NO phase param — the historical board byte for byte
    const urls = fetchSpy.mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) =>
      u.includes('tab=undervalue') && !u.includes('phase='))).toBe(true);
  });

  // 2026-09-16: the level a Deep Demand name is listed at is its ARRIVAL band
  // (the 2nd or the 3rd, after the crossed-level walk), so there is still
  // nothing for an "Order block" target to mean here.
  it('is absent on deep_demand even while approaching — its ARRIVAL band IS the level', async () => {
    render(<MemoryRouter initialEntries={['/chart-maps?tab=deep_demand&phase=approaching']}>
      <ChartMaps /></MemoryRouter>);
    await screen.findAllByRole('tab', { name: /Approaching/ });
    expect(screen.queryByRole('tab', { name: 'Order block' })).toBeNull();
  });

  it('explains names hidden by the 7% already-bounced gate (Ajay 2026-09-03)', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: VCP_BOARD, winners: WINNERS_BOARD,
      zones: { ...WARMING_BOARD, warming: false, count: 0, tiles: [], matched: 2, dropped_bounced: 2, bounce_done_pct: 7 },
    }));
    draw();
    fireEvent.click(screen.getByRole('tab', { name: 'Back in Demand' }));
    await waitFor(() => expect(screen.getByText(/2 names hidden — already/)).toBeInTheDocument());
    expect(screen.getByText(/bounced 7%\+ off the demand zone/)).toBeInTheDocument();
  });
});

/* ── the 5% room floor (Ajay 2026-09-05) ─────────────────────────────────────
 * "I need the same logic in Demand and deep demand zone. So that there are
 * stocks that have more room atleast >5%". Server-side floor (min_room), the
 * two demand boards only; the page sends it, offers the one alternative (any
 * room), reports how many tiles it hid, and the tile's own "room" stat renders
 * through the shared tile component like every other stat. */
const ROOM_TILE = {
  ...VCP_TILE,
  symbol: 'EOSE', name: 'Eos Energy', href: '/sepa/EOSE?tab=supply',
  bands: [{ kind: 'demand', lo: 14.6, hi: 14.95 }],
  lines: [], badges: [],
  stats: [{ k: 'CMF', v: '+0.18' }, { k: 'room', v: '+12.4% -> 84.10' }],
  why: 'back inside a tested band',
};
const ROOM_BOARD = {
  tab: 'zones', count: 1, matched: 3, scanned: 1746, tiles: [ROOM_TILE],
  min_room: 5, hidden_low_room: 2, disclaimer: 'Study board.',
};

describe('the room floor (Ajay 2026-09-05)', () => {
  const urlsOf = () => vi.mocked(fetch as any).mock.calls.map((c: any[]) => String(c[0]));

  it('offers Room ≥ 5% / Any room on zones and deep_demand, and nowhere else', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: VCP_BOARD, zones: ROOM_BOARD, deep_demand: { ...ROOM_BOARD, tab: 'deep_demand' } }));
    const a = render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    const ctl = await screen.findByRole('tablist', { name: 'Room floor' });
    expect(within(ctl).getByRole('tab', { name: /Room ≥ 5%/ })).toHaveAttribute('aria-selected', 'true');
    expect(within(ctl).getByRole('tab', { name: /any room/i })).toHaveAttribute('aria-selected', 'false');
    a.unmount();

    const b = render(<MemoryRouter initialEntries={['/chart-maps?tab=deep_demand']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByRole('tablist', { name: 'Room floor' })).toBeInTheDocument();
    b.unmount();

    // NEGATIVE: VCP has no room read and no control.
    render(<MemoryRouter initialEntries={['/chart-maps?tab=vcp']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByText('AVGO')).toBeInTheDocument();
    expect(screen.queryByRole('tablist', { name: 'Room floor' })).toBeNull();
    expect(urlsOf().some((u: string) => u.includes('tab=vcp') && u.includes('min_room'))).toBe(false);
  });

  it('sends min_room=5 by default on the two boards, min_room=0 for ?room=any', async () => {
    vi.stubGlobal('fetch', stubFetch({ zones: ROOM_BOARD, deep_demand: { ...ROOM_BOARD, tab: 'deep_demand' } }));
    const a = render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    await screen.findByRole('tablist', { name: 'Room floor' });
    expect(urlsOf().some((u: string) => u.includes('tab=zones') && u.includes('min_room=5'))).toBe(true);
    a.unmount();

    const b = render(<MemoryRouter initialEntries={['/chart-maps?tab=deep_demand&room=any']}><ChartMaps /></MemoryRouter>);
    const ctl = await screen.findByRole('tablist', { name: 'Room floor' });
    expect(within(ctl).getByRole('tab', { name: /any room/i })).toHaveAttribute('aria-selected', 'true');
    expect(urlsOf().some((u: string) => u.includes('tab=deep_demand') && u.includes('min_room=0'))).toBe(true);
    b.unmount();
  });

  it('clicking Any room refetches with min_room=0; clicking back sends 5 again', async () => {
    vi.stubGlobal('fetch', stubFetch({ zones: ROOM_BOARD }));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    const ctl = await screen.findByRole('tablist', { name: 'Room floor' });
    fireEvent.click(within(ctl).getByRole('tab', { name: /any room/i }));
    await waitFor(() => expect(urlsOf().some((u: string) => u.includes('tab=zones') && u.includes('min_room=0'))).toBe(true));
    const before = urlsOf().length;
    fireEvent.click(within(ctl).getByRole('tab', { name: /Room ≥ 5%/ }));
    await waitFor(() => expect(urlsOf().length).toBeGreaterThan(before));
    expect(urlsOf()[urlsOf().length - 1]).toContain('min_room=5');
  });

  it('says how many tiles the floor hid and renders the tile "room" stat through the shared tile', async () => {
    vi.stubGlobal('fetch', stubFetch({ zones: ROOM_BOARD }));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByText('EOSE')).toBeInTheDocument();
    expect(screen.getByText(/2 hidden: room < 5%/)).toBeInTheDocument();
    expect(screen.getByText('+12.4% -> 84.10')).toBeInTheDocument();
  });

  it('NEGATIVE: no hidden line when the server hid nothing or predates the floor', async () => {
    vi.stubGlobal('fetch', stubFetch({ zones: { ...ROOM_BOARD, hidden_low_room: 0 } }));
    const a = render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByText('EOSE')).toBeInTheDocument();
    expect(screen.queryByText(/hidden: room </)).toBeNull();
    a.unmount();
    const { hidden_low_room: _h, min_room: _m, ...legacy } = ROOM_BOARD;
    void _h; void _m;
    vi.stubGlobal('fetch', stubFetch({ zones: legacy }));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByText('EOSE')).toBeInTheDocument();
    expect(screen.queryByText(/hidden: room </)).toBeNull();
  });
});

/* ── ICT tab (Ajay 2026-09-03, late) ────────────────────────────────────────
 * "create a new chart maps tab for ICT Strategy, replace supply tab with this
 * new tab." Payload shape is the backend/chart_maps/board.py ict_tiles
 * envelope contract (tiles + as_of + counts + params + source); the tile is
 * the ONE tile shape every tab shares, with the ICT bands / lines / markers. */
const ICT_TILE = {
  symbol: 'NTAP',
  name: 'NetApp',
  href: '/sepa/NTAP?tab=supply',
  bars: Array.from({ length: 30 }, (_, i) => ({
    t: `2026-08-${String(i + 1).padStart(2, '0')}`,
    o: 160 + i * 0.3, h: 163 + i * 0.3, l: 158 + i * 0.3, c: 161 + i * 0.3, v: 2e6,
  })),
  bands: [
    { kind: 'base', lo: 161.0, hi: 163.5, label: 'accumulation' },
    { kind: 'demand', lo: 162.2, hi: 162.9, label: 'FVG' },
    { kind: 'neutral', lo: 163.8, hi: 164.4, label: 'IFVG' },
    { kind: 'demand', lo: 163.8, hi: 164.4, label: 'entry' },
  ],
  lines: [
    { price: 160.4, label: 'STOP', tone: 'stop' },
    { price: 171.2, label: 'TARGET', tone: 'target' },
    { price: 161.0, label: 'key low', tone: 'neutral' },
  ],
  markers: [
    { date: '2026-08-27', label: 'MANIP', kind: 'sweep', price: 160.6 },
    { date: '2026-08-28', label: 'MSS', kind: 'bos', price: 163.9 },
    { date: '2026-08-29', label: 'IFVG', kind: 'buy', price: 164.0 },
  ],
  stats: [
    { k: 'State', v: 'entry' }, { k: 'Grade', v: '100' }, { k: 'R:R', v: '2.1' },
    { k: 'Bias', v: 'bullish' }, { k: 'Micro tf', v: '60m' }, { k: 'Tapped', v: 'swing_low 161.00' },
  ],
  why: 'swept the daily swing low 161.00 without displacing · 60m push back left a new FVG and closed past the last swing (MSS) · IFVG 163.80–164.40',
  badges: [{ text: 'MSS ✓', tone: 'good' }, { text: 'no displacement ✓', tone: 'good' },
           { text: 'stacked consolidations', tone: 'warn' }],
};

const ICT_BOARD = {
  tab: 'ict', count: 1, tiles: [ICT_TILE],
  as_of: '2026-09-03T15:45:00-04:00',
  counts: { macro_n: 1124, tapped_n: 37, micro_n: 37 },
  // the exact shape ict/engine.py params() sends: a LIST, with the two values
  // the video states flagged so the page never files them as owner rules
  params: [
    { key: 'FRACTAL_WINDOW', value: 1, from_video: true, note: 'video' },
    { key: 'STACK_MIN', value: 2, from_video: true, note: 'video' },
    { key: 'ATR_PERIOD', value: 14, from_video: false, note: 'owner rule — not from the video' },
    { key: 'CONSOL_MIN_BARS', value: 5, from_video: false, note: 'owner rule — not from the video' },
    { key: 'CONSOL_MAX_ATR', value: 1.5, from_video: false, note: 'owner rule — not from the video' },
    { key: 'DISPLACE_MAX_ATR', value: 0.0, from_video: false, note: 'owner rule — not from the video' },
    { key: 'DISPLACE_MIN_ATR', value: 1.0, from_video: false, note: 'owner rule — not from the video' },
    { key: 'CONFIRM_MAX_BARS', value: 3, from_video: false, note: 'owner rule — not from the video' },
    { key: 'N_SWINGS', value: 5, from_video: false, note: 'owner rule — not from the video' },
    { key: 'TAP_LOOKBACK', value: 2, from_video: false, note: 'owner rule — not from the video' },
    { key: 'TAP_TOL_PCT', value: 0.25, from_video: false, note: 'owner rule — not from the video' },
    { key: 'ENTRY_TOL_PCT', value: 0.5, from_video: false, note: 'owner rule — not from the video' },
    { key: 'STOP_BUFFER_ATR', value: 0.2, from_video: false, note: 'owner rule — not from the video' },
    { key: 'MICRO_MAX', value: 40, from_video: false, note: 'owner rule — not from the video' },
    { key: 'BUDGET_SEC', value: 120, from_video: false, note: 'owner rule — not from the video' },
  ],
  source: { video: 'https://www.youtube.com/watch?v=Q7Ryv1M7CvI', timestamps: ['02:39', '03:57', '05:30'] },
  note: null,
  disclaimer: 'Study board. Not advice.',
};

describe('ChartMaps — the ICT tab (2026-09-03)', () => {
  const openIct = (query = '?tab=ict', boards: Record<string, unknown> = {}) => {
    vi.stubGlobal('fetch', stubFetch({ vcp: VCP_BOARD, ict: ICT_BOARD, ...boards }));
    return render(<MemoryRouter initialEntries={[`/chart-maps${query}`]}><ChartMaps /></MemoryRouter>);
  };

  it('offers ICT where Into Supply used to be, and Into Supply is gone', () => {
    openIct();
    const tabs = screen.getAllByRole('tab').map((t) => t.textContent);
    expect(tabs).toContain('ICT');
    expect(tabs).not.toContain('Into Supply');
    // 2026-09-06 most-used reorder: ICT (a study board, no edge measured)
    // sits behind the SEPA slices, right after S3 Topping.
    const topping = tabs.findIndex((t) => /S3 Topping/.test(t ?? ''));
    expect(topping).toBeGreaterThan(-1);
    expect(tabs[topping + 1]).toBe('ICT');
    expect(tabs.indexOf('ICT')).toBeGreaterThan(tabs.indexOf('Back in Demand'));
  });

  it('renders the engine tiles through the shared tile component', async () => {
    openIct();
    expect(await screen.findByText('NTAP')).toBeInTheDocument();
    expect(screen.getByText(/without displacing/)).toBeInTheDocument();
    expect(screen.getByText('MSS ✓')).toBeInTheDocument();
    expect(screen.getByText('no displacement ✓')).toBeInTheDocument();
    expect(screen.getByText('stacked consolidations')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /NTAP — open SEPA detail/ }))
      .toHaveAttribute('href', expect.stringContaining('/sepa/NTAP?tab=supply'));
  });

  it('shows the Bias and Micro controls on this tab only', async () => {
    openIct();
    await screen.findByText('NTAP');
    expect(screen.getByLabelText('ICT bias')).toBeInTheDocument();
    expect(screen.getByLabelText('ICT micro timeframe')).toBeInTheDocument();
    expect(screen.getByLabelText('ICT bias')).toHaveValue('all');
    expect(screen.getByLabelText('ICT micro timeframe')).toHaveValue('60m');
    fireEvent.click(screen.getByRole('tab', { name: 'Strong VCP' }));
    await screen.findByText('AVGO');
    expect(screen.queryByLabelText('ICT bias')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('ICT micro timeframe')).not.toBeInTheDocument();
  });

  it('the default request carries neither bias nor micro', async () => {
    openIct();
    await screen.findByText('NTAP');
    const urls = (globalThis.fetch as any).mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) => u.includes('tab=ict') && !u.includes('bias=') && !u.includes('micro='))).toBe(true);
  });

  it('reads bias and micro from the URL and sends them to the board', async () => {
    openIct('?tab=ict&bias=bullish&micro=15m');
    await screen.findByText('NTAP');
    expect(screen.getByLabelText('ICT bias')).toHaveValue('bullish');
    expect(screen.getByLabelText('ICT micro timeframe')).toHaveValue('15m');
    const urls = (globalThis.fetch as any).mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) => u.includes('tab=ict') && u.includes('bias=bullish') && u.includes('micro=15m'))).toBe(true);
  });

  it('changing the bias refetches with the new side; switching back to All drops it', async () => {
    openIct();
    await screen.findByText('NTAP');
    fireEvent.change(screen.getByLabelText('ICT bias'), { target: { value: 'bearish' } });
    await waitFor(() => {
      const urls = (globalThis.fetch as any).mock.calls.map((c: any[]) => String(c[0]));
      expect(urls.some((u: string) => u.includes('tab=ict') && u.includes('bias=bearish'))).toBe(true);
    });
    const before = (globalThis.fetch as any).mock.calls.length;
    fireEvent.change(screen.getByLabelText('ICT bias'), { target: { value: 'all' } });
    await waitFor(() => {
      const urls = (globalThis.fetch as any).mock.calls.slice(before).map((c: any[]) => String(c[0]));
      expect(urls.length).toBeGreaterThan(0);
      expect(urls.every((u: string) => !u.includes('bias='))).toBe(true);
    });
  });

  it('an unknown bias or micro on the URL falls back to the defaults, never a broken request', async () => {
    openIct('?tab=ict&bias=long&micro=5m');
    await screen.findByText('NTAP');
    expect(screen.getByLabelText('ICT bias')).toHaveValue('all');
    expect(screen.getByLabelText('ICT micro timeframe')).toHaveValue('60m');
    const urls = (globalThis.fetch as any).mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.every((u: string) => !u.includes('bias=long') && !u.includes('micro=5m'))).toBe(true);
  });

  it('under the board: legend, dormant-loop counts, owner constants from the payload, and the source', async () => {
    openIct();
    await screen.findByText('NTAP');
    const foot = await screen.findByTestId('ict-foot');
    expect(foot).toHaveTextContent('Legend');
    expect(foot).toHaveTextContent(/MANIP/);
    expect(foot).toHaveTextContent(/MSS/);
    expect(foot).toHaveTextContent(/IFVG/);
    // the dormant loop is the design: most names never reach the 60m clock
    expect(foot).toHaveTextContent(/1124 names on the daily pass/);
    expect(foot).toHaveTextContent(/37 tapped a level/);
    expect(foot).toHaveTextContent(/37 ran the 60m loop/);
    // owner constants come from the payload, labelled, and say they are his
    const owner = screen.getByTestId('ict-owner-params');
    expect(owner).toHaveTextContent(/not from the video/);
    expect(owner).toHaveTextContent(/tap tolerance \(% of level\) = 0\.25/);
    expect(owner).toHaveTextContent(/stop buffer under the wick \(× micro ATR\) = 0\.2/);
    expect(owner).toHaveTextContent(/consolidation: min bars = 5/);
    // …and the two values the video states sit on their own line, never
    // under the "not from the video" header
    const video = screen.getByTestId('ict-video-params');
    expect(video).toHaveTextContent(/From the video/);
    expect(video).toHaveTextContent(/3-candle fractal\) = 1/);
    expect(video).toHaveTextContent(/stacked consolidations: min count = 2/);
    expect(video).not.toHaveTextContent(/not from the video/);
    expect(owner).not.toHaveTextContent(/fractal/);
    // source line links the name to the video and lists the timestamps
    const links = screen.getAllByRole('link', { name: 'Jesse Rogers' });
    expect(links.length).toBeGreaterThanOrEqual(1);
    for (const a of links) {
      expect(a).toHaveAttribute('href', 'https://www.youtube.com/watch?v=Q7Ryv1M7CvI');
      expect(a).toHaveAttribute('target', '_blank');
    }
    expect(foot).toHaveTextContent(/02:39 · 03:57 · 05:30/);
    expect(foot).toHaveTextContent(/Not advice/);
  });

  it('the tab blurb FOLDS to its first sentence, the rest behind the ▸ (2026-09-20)', () => {
    // Ajay, on the Bonde tab: "Collapse all of this info". The verdict sentence
    // stays in view; the 5,000 characters after it open on click.
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => { /* never resolves */ })));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=bonde']}><ChartMaps /></MemoryRouter>);
    const fold = screen.getByTestId('cm-blurb');
    expect(fold.tagName).toBe('DETAILS');
    expect(fold).not.toHaveAttribute('open');
    const head = fold.querySelector('summary');
    expect(head).toHaveTextContent(/THIS BOARD\u2019S OWN THESIS IS INVERTED \u2014 read this before the rules\./);
    expect(head).not.toHaveTextContent(/SINCE 2026-09-20 THIS TAB IS A PICK LIST/);
    expect(head).toHaveTextContent(/why/);
    // The rest is still in the page (findable, screen-readable), just folded.
    expect(fold.querySelector('.cm-blurb-rest')).toHaveTextContent(/SINCE 2026-09-20 THIS TAB IS A PICK LIST/);
    fireEvent.click(head as HTMLElement);
    expect(fold).toHaveAttribute('open');
  });

  it('NEGATIVE — a one-sentence blurb renders plain, with no empty fold', () => {
    // No live tab has a one-sentence blurb (every one carries its caveats), so
    // the case is set up on the support tab and restored after.
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => { /* never resolves */ })));
    const saved = TAB_META.support.blurb;
    (TAB_META.support as { blurb: string }).blurb = 'Any ticker, on demand.';
    try {
      render(<MemoryRouter initialEntries={['/chart-maps?tab=support']}><ChartMaps /></MemoryRouter>);
      const el = screen.getByTestId('cm-blurb');
      expect(el.tagName).not.toBe('DETAILS');
      expect(el).toHaveTextContent(/Any ticker, on demand\./);
      expect(el.querySelector('summary')).toBeNull();
    } finally {
      (TAB_META.support as { blurb: string }).blurb = saved;
    }
  });

  it('the blurb links the source name even before the board lands', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => { /* never resolves */ })));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=ict']}><ChartMaps /></MemoryRouter>);
    const a = screen.getByRole('link', { name: 'Jesse Rogers' });
    expect(a).toHaveAttribute('href', 'https://www.youtube.com/watch?v=Q7Ryv1M7CvI');
    expect(screen.getByText(/fails to close through it/)).toBeInTheDocument();
  });

  it('an old ?tab=supply bookmark opens the ICT tab', async () => {
    openIct('?tab=supply');
    expect(await screen.findByText('NTAP')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'ICT' })).toHaveAttribute('aria-selected', 'true');
    const urls = (globalThis.fetch as any).mock.calls.map((c: any[]) => String(c[0]));
    expect(urls.some((u: string) => u.includes('tab=ict'))).toBe(true);
    expect(urls.every((u: string) => !u.includes('tab=supply'))).toBe(true);
  });

  it('while the engine warms it says so, in its own words, and never "nothing matched"', async () => {
    openIct('?tab=ict', { ict: { tab: 'ict', count: 0, tiles: [], warming: true, note: 'scanning…' } });
    const status = await screen.findByRole('status');
    expect(status).toHaveTextContent(/Scanning the ICT universe/);
    expect(status).toHaveTextContent(/60m loop only for the names that tapped/);
    expect(screen.queryByText(/Nothing matched/i)).not.toBeInTheDocument();
    // the owner-constant block waits for a real board — nothing to list yet
    expect(screen.queryByTestId('ict-foot')).not.toBeInTheDocument();
  });

  it('a genuinely empty ICT board says so and still lists the owner settings', async () => {
    openIct('?tab=ict', { ict: { ...ICT_BOARD, count: 0, tiles: [], note: 'no name tapped a daily level today' } });
    expect(await screen.findByText(/no name tapped a daily level today/)).toBeInTheDocument();
    expect(screen.getByTestId('ict-foot')).toHaveTextContent(/not from the video/);
  });

  it('a flat {key: value} params map (the spec wording) still lists, all as owner settings', async () => {
    openIct('?tab=ict', { ict: { ...ICT_BOARD, params: { tap_tol_pct: 0.25, consol_min_bars: 5 } } });
    await screen.findByText('NTAP');
    const foot = screen.getByTestId('ict-foot');
    expect(foot).toHaveTextContent(/tap tolerance \(% of level\) = 0\.25/);
    expect(foot).toHaveTextContent(/consolidation: min bars = 5/);
    expect(screen.queryByTestId('ict-video-params')).not.toBeInTheDocument();
  });

  it('a payload without params or source degrades to the legend and the fallback source link', async () => {
    openIct('?tab=ict', { ict: { tab: 'ict', count: 1, tiles: [ICT_TILE] } });
    await screen.findByText('NTAP');
    const foot = screen.getByTestId('ict-foot');
    expect(foot).toHaveTextContent('Legend');
    expect(foot).not.toHaveTextContent(/Owner settings/);
    expect(foot).not.toHaveTextContent(/Dormant loop/);
    expect(screen.getAllByRole('link', { name: 'Jesse Rogers' }).length).toBeGreaterThanOrEqual(1);
  });

  it('source timestamps sent as {at, rule} objects print as stamps, never [object Object]', async () => {
    openIct('?tab=ict', { ict: { ...ICT_BOARD, source: {
      video: 'https://www.youtube.com/watch?v=Q7Ryv1M7CvI',
      timestamps: [{ at: '02:39', rule: 'lack of displacement' }, { at: '03:57' }, null],
    } } });
    await screen.findByText('NTAP');
    const foot = screen.getByTestId('ict-foot');
    expect(foot).toHaveTextContent(/02:39 · 03:57/);
    expect(foot).not.toHaveTextContent(/object/i);
  });

  it('the previous tab\'s payload never feeds the ICT footer while the board reloads', async () => {
    // Switching VCP → ICT keeps the VCP tiles on screen until the ICT board
    // lands (page design). The footer must wait for an ICT payload too.
    let release: (v: unknown) => void = () => {};
    const vcpResp = { ok: true, status: 200, json: async () => VCP_BOARD };
    vi.stubGlobal('fetch', vi.fn((url: string) => String(url).includes('tab=ict')
      ? new Promise((res) => { release = res; })
      : Promise.resolve(vcpResp)));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=vcp']}><ChartMaps /></MemoryRouter>);
    await screen.findByText('AVGO');
    fireEvent.click(screen.getByRole('tab', { name: 'ICT' }));
    expect(screen.getByRole('tab', { name: 'ICT' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByTestId('ict-foot')).not.toBeInTheDocument();
    release({ ok: true, status: 200, json: async () => ICT_BOARD });
    expect(await screen.findByTestId('ict-foot')).toHaveTextContent(/Legend/);
  });
});


/* ── the Catalysts tab (Ajay 2026-09-05: "move catalyst tab in to Chart maps") ─ */
vi.mock('../pages/Catalysts', () => ({
  CatalystsBoard: ({ embedded }: { embedded?: boolean }) => (
    <div data-testid="catalysts-board">{embedded ? 'embedded' : 'standalone'}</div>
  ),
  CatalystsPage: () => null,
}));

describe('the Catalysts tab', () => {
  it('mounts the Catalysts board EMBEDDED and never asks /chart-maps for it', async () => {
    const fetchSpy = vi.mocked(fetch as any);
    render(<MemoryRouter initialEntries={['/chart-maps?tab=catalysts']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByTestId('catalysts-board')).toHaveTextContent('embedded');
    expect(screen.getByRole('tab', { name: /Catalysts/ })).toHaveAttribute('aria-selected', 'true');
    // The blurb is the tab's own copy, drawn above the board.
    expect(screen.getByText(/moved here from its own page/i)).toBeInTheDocument();
    // NEGATIVE: it is not a board tab — no /chart-maps fetch, no tile-grid
    // states. `/chart-maps` answers an unknown tab with the VCP board, which
    // would draw AVGO tiles under the Catalysts heading.
    await new Promise((r) => setTimeout(r, 30));
    const urls = fetchSpy.mock.calls.map((c: any[]) => String(c[0]));
    // Board fetches only (`/chart-maps?<qs>`); the page-level GET
    // /chart-maps/ema-blink (tab dots, 2026-11-15) is not a board fetch.
    expect(urls.some((u: string) => u.includes('/chart-maps?'))).toBe(false);
    expect(screen.queryByText('AVGO')).not.toBeInTheDocument();
    expect(screen.queryByText(/Nothing matched on this tab/)).not.toBeInTheDocument();
  });

  it('clicking the tab from VCP switches the URL param and mounts the board', async () => {
    draw();
    await screen.findByText('AVGO');
    fireEvent.click(screen.getByRole('tab', { name: /Catalysts/ }));
    expect(await screen.findByTestId('catalysts-board')).toBeInTheDocument();
    expect(screen.queryByText('AVGO')).not.toBeInTheDocument();
  });

  it('is NOT offered to a user without the `catalysts` feature, and ?tab=catalysts falls back to the first tab (negative)', async () => {
    FEATS.set = new Set(['chart-maps']);
    render(<MemoryRouter initialEntries={['/chart-maps?tab=catalysts']}><ChartMaps /></MemoryRouter>);
    expect(screen.queryByRole('tab', { name: /Catalysts/ })).not.toBeInTheDocument();
    expect(screen.queryByTestId('catalysts-board')).not.toBeInTheDocument();
    // The first tab's board — Back in Demand since the 2026-09-06 reorder
    // (its stub is the warming payload, so the scanning panel is the proof).
    expect(await screen.findByRole('status')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Back in Demand' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: 'Strong VCP' })).toHaveAttribute('aria-selected', 'false');
    expect(screen.queryByText('AVGO')).not.toBeInTheDocument();
    // Every other tab is still there — only the gated one is missing.
    [/Back in Demand/, /Past Winners/, /ICT/].forEach((label) => {
      expect(screen.getByRole('tab', { name: label })).toBeInTheDocument();
    });
  });

  it('is offered while the features fetch is still in flight (permissive, like the nav)', () => {
    FEATS.loaded = false;
    FEATS.set = new Set();
    draw();
    expect(screen.getByRole('tab', { name: /Catalysts/ })).toBeInTheDocument();
  });
});


describe('ChartMaps — the Quick Bounce tab (Ajay 2026-09-06)', () => {
  const QB_BOARD = {
    tab: 'quick_bounce', count: 1, sort: 'theme', sorts: [], min_tier: 'ok', tiers: [],
    tiles: [{ symbol: 'KLAC', name: 'KLA Corp', title: 'KLAC — quick bounce 67% (4/6)', why: 'buy $164.6-169.81 · stop $163.78',
              href: '/sepa/KLAC?tab=supply', bars: [], bands: [], lines: [], markers: [], stats: [{ k: 'Quick', v: '4/6 (67%)' }],
              badges: [{ text: '◉ in the demand band', tone: 'good' }] }],
    study: { as_of: '2026-09-06', studied: 1700, events: 9000, quick_rate_pct: 27.4, placebo_rate_pct: 14.9, edge_pts: 12.5,
             first_day_rate_pct: 14.5, qualifying: 120,
             persistence: { top_q_second_half_pct: 44.9, bottom_q_second_half_pct: 39.1, gap_pts: 5.8, rank_corr: 0.107 } },
    qualifying: 120, no_band: 100, no_print: 3, hidden_low_room: 2, min_room: 5,
  };
  it('prints the study read and the away count under the board', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: VCP_BOARD, quick_bounce: QB_BOARD }));
    draw();
    fireEvent.click(await screen.findByRole('tab', { name: /Quick Reversal/i }));
    const strip = await screen.findByTestId('quick-bounce-study');
    expect(strip.textContent).toMatch(/Study \(2026-09-06\): 1700 names · 9000 band visits · quick 27% vs 15% on any day \(\+13 pts\)/);
    expect(strip.textContent).toMatch(/carries over weakly/);
    expect((await screen.findByTestId('quick-bounce-away')).textContent).toMatch(/120 names qualify historically; 100 sit away/);
    expect(await screen.findByTestId('hidden-low-room')).toBeInTheDocument();
  });
});


/* 🎯 ENTERABLE (Ajay 2026-09-15: "I only wanna see the stocks that are
 * enterable. ... I do not want to see not enterable alerts or stocks in any of
 * the chart maps"). OFF by default on every tab since 2026-12-22 (Ajay: "By
 * default remove the enterable" → "Every Chart Maps tab"); ON is
 * `?show=enterable` (ENTERABLE_ON_PARAM) and nothing else.
 *
 * What is pinned here is not the verdict — that is built on the backend from
 * the enforcing constants and this page never grades — but the default (OFF,
 * every tile drawn, no `show` key), the only value that turns it ON, and,
 * once ON, the two things the filter can get wrong and never say so: that a
 * removed tile is COUNTED and reachable, and that a tile the backend has no
 * read for is kept. Every reason word below arrives in the payload; none is
 * typed by the page.
 */
describe('ChartMaps — the 🎯 enterable filter (2026-09-15)', () => {
  const tile = (symbol: string, enterable: unknown) => ({
    ...VCP_TILE, symbol, href: `/sepa/${symbol}?tab=setup`, enterable,
  });
  const READY = {
    kind: 'demand', verdict: 'READY', reasons: [], reason_text: [], reason_short: [],
    measured: { status: 'pending' },
  };
  const BLOCKED_PROX = {
    kind: 'demand', verdict: 'BLOCKED', reasons: ['proximity'],
    reason_text: ['The print sits more than 1.0% above the band top.'],
    reason_short: ['not at band'], measured: { status: 'pending' },
  };
  const WATCH_RECLAIM = {
    kind: 'demand', verdict: 'WATCH', reasons: ['reclaim'],
    reason_text: ['Reclaiming the band from below — 66% of those hit the floor stop.'],
    reason_short: ['reclaim from below'], measured: { status: 'pending' },
  };
  const DEMAND_BOARD = {
    tab: 'vcp', count: 4, enterable_kind: 'demand',
    tiles: [tile('AAA', READY), tile('BBB', BLOCKED_PROX), tile('CCC', WATCH_RECLAIM), tile('DDD', null)],
  };

  const ON = `/chart-maps?tab=vcp&show=${ENTERABLE_ON_PARAM}`;
  function Loc() {
    const l = useLocation();
    return <div data-testid="loc">{l.search}</div>;
  }
  const drawWithLoc = (entry: string) => render(
    <MemoryRouter initialEntries={[entry]}><Loc /><ChartMaps /></MemoryRouter>);
  const showKey = () => new URLSearchParams(screen.getByTestId('loc').textContent || '').get('show');

  it('is OFF by default: no ?show=, every tile drawn (BLOCKED too), the line says "showing all"', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    drawWithLoc('/chart-maps?tab=vcp');
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    for (const sym of ['AAA', 'CCC', 'DDD']) expect(screen.getByText(sym)).toBeInTheDocument();
    expect(screen.getByLabelText(/Enterable only/)).not.toBeChecked();
    expect(showKey()).toBeNull();
    const line = screen.getByText(/showing all/).closest('.cm-hidden-count') as HTMLElement;
    expect(within(line).getByRole('button', { name: /enterable only/ })).toBeInTheDocument();
    expect(screen.getByText(/Showing 4/)).toBeInTheDocument();
  });

  it('NEGATIVE: the default view hides nothing — no "N hidden" line, no "without a read" clause, served order kept', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    draw();
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    expect(screen.queryByText(/\d+ hidden/)).not.toBeInTheDocument();
    expect(screen.queryByText(/without a read/)).not.toBeInTheDocument();
    const syms = screen.getAllByText(/^(AAA|BBB|CCC|DDD)$/).map((n) => n.textContent);
    expect(syms).toEqual(['AAA', 'BBB', 'CCC', 'DDD']);
  });

  it('NEGATIVE: the board fetch never carries `show` — OFF, ON or a legacy value', async () => {
    for (const entry of ['/chart-maps?tab=vcp', ON, '/chart-maps?tab=vcp&show=all']) {
      const f = stubFetch({ vcp: DEMAND_BOARD });
      vi.stubGlobal('fetch', f);
      const { unmount } = draw(entry);
      await screen.findByText('AAA');
      const boardCalls = f.mock.calls.map((c) => String(c[0])).filter((u) => /\/chart-maps\b/.test(u));
      expect(boardCalls.length).toBeGreaterThan(0);
      for (const u of boardCalls) expect(new URL(u, 'http://x').searchParams.has('show')).toBe(false);
      unmount();
    }
  });

  it('ticking the box writes ?show=enterable and hides BLOCKED; unticking deletes `show` and brings it back', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    drawWithLoc('/chart-maps?tab=vcp');
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/Enterable only/));
    await waitFor(() => expect(screen.queryByText('BBB')).not.toBeInTheDocument());
    expect(showKey()).toBe(ENTERABLE_ON_PARAM);
    expect(screen.getByLabelText(/Enterable only/)).toBeChecked();
    expect((screen.getByText(/hidden/).closest('.cm-hidden-count') as HTMLElement).textContent)
      .toMatch(/1 hidden \(1 not at band\)/);
    fireEvent.click(screen.getByLabelText(/Enterable only/));
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    expect(showKey()).toBeNull();
    expect(screen.getByTestId('loc').textContent).not.toMatch(/show=/);
    expect(screen.getByLabelText(/Enterable only/)).not.toBeChecked();
  });

  it('NEGATIVE: a legacy ?show=all, and every value other than "enterable", reads OFF', async () => {
    for (const v of ['all', '1', 'on', 'true', 'ENTERABLE', 'enterable ', '']) {
      vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
      const { unmount } = draw(`/chart-maps?tab=vcp&show=${encodeURIComponent(v)}`);
      expect(await screen.findByText('BBB')).toBeInTheDocument();
      expect(screen.getByLabelText(/Enterable only/)).not.toBeChecked();
      expect(screen.queryByText(/\d+ hidden/)).not.toBeInTheDocument();
      unmount();
    }
  });

  it('?show=enterable: the BLOCKED tile is gone, counted by its SERVED reason, with a way back', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    draw(ON);
    expect(await screen.findByText('AAA')).toBeInTheDocument();
    expect(screen.getByText('CCC')).toBeInTheDocument();
    expect(screen.queryByText('BBB')).not.toBeInTheDocument();
    const line = screen.getByText(/hidden/).closest('.cm-hidden-count') as HTMLElement;
    expect(line.textContent).toMatch(/1 hidden \(1 not at band\)/);
    expect(within(line).getByRole('button', { name: /show all/ })).toBeInTheDocument();
    // The checkbox says the same thing the URL does.
    expect(screen.getByLabelText(/Enterable only/)).toBeChecked();
  });

  it('a tile with NO read is never hidden — it is shown last and counted separately', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    draw(ON);
    expect(await screen.findByText('DDD')).toBeInTheDocument();
    expect(screen.getByText(/without a read/).textContent).toMatch(/1 without a read \(shown last\)/);
    // Shown rows keep the served order, the unread one follows it.
    const syms = screen.getAllByText(/^(AAA|BBB|CCC|DDD)$/).map((n) => n.textContent);
    expect(syms).toEqual(['AAA', 'CCC', 'DDD']);
  });

  it('?show=all (legacy) draws the BLOCKED tile and the line offers the filter again', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    draw('/chart-maps?tab=vcp&show=all');
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    const line = screen.getByText(/showing all/).closest('.cm-hidden-count') as HTMLElement;
    expect(within(line).getByRole('button', { name: /enterable only/ })).toBeInTheDocument();
    expect(screen.getByLabelText(/Enterable only/)).not.toBeChecked();
    expect(screen.getByText(/Showing 4/)).toBeInTheDocument();
  });

  it('clicking "show all" restores the tile without a reload and deletes `show`', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    drawWithLoc(ON);
    expect(await screen.findByText('AAA')).toBeInTheDocument();
    const line = screen.getByText(/hidden/).closest('.cm-hidden-count') as HTMLElement;
    fireEvent.click(within(line).getByRole('button', { name: /show all/ }));
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    expect(showKey()).toBeNull();
  });

  it('clicking "enterable only" on the OFF line writes ?show=enterable and hides the BLOCKED tile', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    drawWithLoc('/chart-maps?tab=vcp');
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    const line = screen.getByText(/showing all/).closest('.cm-hidden-count') as HTMLElement;
    fireEvent.click(within(line).getByRole('button', { name: /enterable only/ }));
    await waitFor(() => expect(screen.queryByText('BBB')).not.toBeInTheDocument());
    expect(showKey()).toBe(ENTERABLE_ON_PARAM);
  });

  it('NEGATIVE: an n/a tab hides nothing, disables the box and says why', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: { ...DEMAND_BOARD, enterable_kind: 'n/a' },
    }));
    draw();
    // Every tile stays, BLOCKED read and all — the read does not apply here.
    expect(await screen.findByText('BBB')).toBeInTheDocument();
    expect(screen.getByLabelText(/Enterable only/)).toBeDisabled();
    expect(screen.getByText(/no demand read for this tab · filter off/)).toBeInTheDocument();
  });

  it('NEGATIVE: the 📁 holdings tab never hides a position', async () => {
    vi.stubGlobal('fetch', stubFetch({ holdings: { tab: 'holdings', count: 0, tiles: [] }, vcp: VCP_BOARD }));
    draw('/chart-maps?tab=holdings');
    // The holdings board owns its own fetch and renders no grid partition at
    // all — the point is that the page does not cut it on the way in.
    expect(await screen.findByRole('tab', { name: /My holdings/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByText(/hidden \(/)).not.toBeInTheDocument();
  });

  it('renders the SERVED study banner, and nothing at all when the payload has none', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: { ...DEMAND_BOARD, enterable_study: {
        headline: 'Entry-trigger study running — no trigger gates anything yet',
        body: 'The read is the two standing gates plus the measured floor.',
        limits: 'One market, one universe.',
      } },
    }));
    const { unmount } = draw();
    const banner = await screen.findByTestId('cm-enterable-study');
    expect(banner.textContent).toMatch(/Entry-trigger study running/);
    expect(banner.textContent).toMatch(/One market, one universe/);
    unmount();

    vi.stubGlobal('fetch', stubFetch({ vcp: DEMAND_BOARD }));
    draw();
    await waitFor(() => expect(screen.getByText('AAA')).toBeInTheDocument());
    expect(screen.queryByTestId('cm-enterable-study')).not.toBeInTheDocument();
  });

  it('NEGATIVE: a board with no reads at all hides nothing and still prints the line (filter ON)', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: { ...DEMAND_BOARD, tiles: [tile('AVGO', null)] } }));
    draw(ON);
    expect(await screen.findByText('AVGO')).toBeInTheDocument();
    const line = screen.getByText(/hidden/).closest('.cm-hidden-count') as HTMLElement;
    expect(line.textContent).toMatch(/^0 hidden/);
    expect(line.textContent).toMatch(/1 without a read/);
  });
});

/* 🪜 BAND STRUCTURE — the ceiling above the print and the floor under it
 * (Ajay 2026-09-16: "prioritize stock by the thinnest over head or Supply zone
 * where ever is applicable" + "the support bands are bigger and atleast another
 * one very close if its falls below the first support level. Something like
 * CRDO had at 149. It has another one right below it").
 *
 * What is pinned here is not the ordering — that is the shared fixture, sorted
 * by both suites — but the three things this PAGE can get wrong and never say
 * so: that the banner is SERVED (no figure typed into the JSX), that a board
 * with no band read keeps its served order AND shows the reason, and that a tab
 * with no band read at all says so rather than being quietly ranked.
 */
describe('ChartMaps — the 🪜 band-structure read (2026-09-16)', () => {
  const READ = {
    symbol: 'CRDO', kind: 'demand', applicable: true, score: null,
    stat: 'ceiling 3.4% wide, 0.5% up · floor 3.5% wide, 2nd band 6.4% under',
    ceiling: { state: 'ROOM', height_pct: 3.4, distance_pct: 0.52, walls_above: 2 },
    floor: { height_pct: 3.5, gap_pct: 6.37, second: { lo: 146.34, hi: 151.55 }, bands_below: 4 },
    measured: { status: 'pending' },
  };
  const NO_SECOND = {
    ...READ, symbol: 'AAA',
    stat: 'ceiling 3.4% wide, 0.5% up · floor 3.5% wide, no 2nd band',
    floor: { height_pct: 3.5, gap_pct: null, second: null, bands_below: 1 },
  };
  const NA_READ = {
    symbol: 'AAA', kind: 'n/a', applicable: false, ceiling: null, floor: null, score: null,
    na_text: 'no band read for this tab — its rows are not price-structure bands (pivot / highs / lid / event / options / value)',
    measured: { status: 'pending' },
  };
  const STUDY = {
    headline: 'MEASURED: pending — ordered by ceiling thickness, floor layering as the tiebreak, until the study lands',
    body: 'The replay behind this read is still running.',
    fallback_note: 'That is a DESCRIPTIVE ordering of what the bands look like, not a claim that a thin ceiling makes a name go up.',
    limits: 'Bands are BOARD geometry on CLOSED bars.',
    status: 'pending',
  };
  const board = (over: Record<string, unknown> = {}) => ({
    tab: 'vcp', count: 1, band_structure_kind: 'demand', band_structure_study: STUDY,
    tiles: [{ ...VCP_TILE, symbol: 'CRDO', band_structure: READ }],
    ...over,
  });

  it('renders the SERVED verdict banner and the served scope note, and types no figure of its own', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({ band_structure_scope: 'Ordered on the tiles this page is showing.' }),
    }));
    draw();
    const banner = await screen.findByTestId('cm-band-structure-study');
    expect(banner.textContent).toMatch(/MEASURED: pending/);
    expect(banner.textContent).toMatch(/DESCRIPTIVE ordering/);
    expect(banner.textContent).toMatch(/CLOSED bars/);
    expect(screen.getByTestId('cm-band-structure-scope').textContent)
      .toMatch(/Ordered on the tiles this page is showing/);
  });

  it('NEGATIVE: no served study, no banner — the page invents no verdict of its own', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: board({ band_structure_study: null }) }));
    draw();
    await waitFor(() => expect(screen.getByText('CRDO')).toBeInTheDocument());
    expect(screen.queryByTestId('cm-band-structure-study')).not.toBeInTheDocument();
    expect(screen.queryByTestId('cm-band-structure-scope')).not.toBeInTheDocument();
  });

  it('puts BOTH halves on the tile, in his words, straight off the wire', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: board() }));
    draw();
    expect(await screen.findByText(/ceiling 3\.4% wide, 0\.5% up/)).toBeInTheDocument();
    expect(screen.getByText(/floor 3\.5% wide, 2nd band 6\.4% under/)).toBeInTheDocument();
  });

  it('NEGATIVE: a name with no SECOND support band says so — it never renders a 0% gap', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({ tiles: [{ ...VCP_TILE, symbol: 'AAA', band_structure: NO_SECOND }] }),
    }));
    draw();
    expect(await screen.findByText(/no 2nd band/)).toBeInTheDocument();
    expect(screen.queryByText(/2nd band 0(\.\d+)?% under/)).not.toBeInTheDocument();
  });

  it('NEGATIVE: a board with no band read keeps its SERVED order and shows the reason', async () => {
    const why = 'No band read for these names — the board is showing its default order.';
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({
        sort_unavailable: why, band_structure_scope: null,
        tiles: [{ ...VCP_TILE, symbol: 'ZZZ', band_structure: null },
                { ...VCP_TILE, symbol: 'AAA', href: '/sepa/AAA', band_structure: null }],
      }),
    }));
    draw();
    expect(await screen.findByText(new RegExp(why.slice(0, 30)))).toBeInTheDocument();
    // The order the server sent is the order on screen — nothing was re-ranked.
    const shown = screen.getAllByText(/^(ZZZ|AAA)$/).map((el) => el.textContent);
    expect(shown).toEqual(['ZZZ', 'AAA']);
    expect(screen.queryByTestId('cm-band-structure-scope')).not.toBeInTheDocument();
  });

  /* THE BANNER IS GATED ON THE TAB'S KIND (2026-09-16). `board.py` attaches
   * `band_structure_study` to EVERY response, kind or no kind, so an ungated
   * render put "ordered by ceiling thickness, floor layering as the tiebreak"
   * and the whole three-group fallback note over Strong VCP, Past Winners, S3
   * Topping, Earnings Flow, 0DTE and Under Value — boards that carry no band
   * read and are not ordered by one. The served n/a sentence goes there
   * instead, on the page, exactly where the 🎯 n/a line lives. */
  it('NEGATIVE: an n/a tab renders NO 🪜 banner and NO fallback note — it shows the served n/a line instead', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({
        band_structure_kind: 'n/a', band_structure_scope: null,
        tiles: [{ ...VCP_TILE, symbol: 'AAA', band_structure: NA_READ }],
      }),
    }));
    draw();
    await waitFor(() => expect(screen.getByText('AAA')).toBeInTheDocument());
    expect(screen.queryByTestId('cm-band-structure-study')).not.toBeInTheDocument();
    expect(screen.queryByText(/DESCRIPTIVE ordering/)).not.toBeInTheDocument();
    expect(screen.queryByText(/MEASURED:/)).not.toBeInTheDocument();
    expect(screen.getByTestId('cm-band-structure-na').textContent)
      .toMatch(/no band read for this tab/);
  });

  it('an applicable tab still renders BOTH the banner and the fallback note, and no n/a line', async () => {
    vi.stubGlobal('fetch', stubFetch({ vcp: board({ band_structure_kind: 'demand' }) }));
    draw();
    const banner = await screen.findByTestId('cm-band-structure-study');
    expect(banner.textContent).toMatch(/MEASURED:/);
    expect(banner.textContent).toMatch(/DESCRIPTIVE ordering/);
    expect(screen.queryByTestId('cm-band-structure-na')).not.toBeInTheDocument();
  });

  it('an n/a tab whose tiles carry no served n/a text still SAYS so — the kind is served even when a sentence is not', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({
        band_structure_kind: 'n/a', band_structure_scope: null,
        tiles: [{ ...VCP_TILE, symbol: 'AAA', band_structure: { ...NA_READ, na_text: null } }],
      }),
    }));
    draw();
    await waitFor(() => expect(screen.getByText('AAA')).toBeInTheDocument());
    expect(screen.getByTestId('cm-band-structure-na').textContent).toContain(BAND_STRUCTURE_NA_TEXT);
    expect(screen.queryByTestId('cm-band-structure-study')).not.toBeInTheDocument();
  });

  /* THE ZERO-TILE n/a BOARD (2026-09-16). The sentence used to be taken off
   * the FIRST TILE, so an n/a tab that came back empty — 0DTE outside the
   * session — rendered NEITHER the banner (suppressed on purpose) NOR the n/a
   * line, and the page went silent about a tab it cannot rank. */
  it('NEGATIVE: an n/a tab with ZERO tiles still renders the n/a line and never the banner', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({ band_structure_kind: 'n/a', band_structure_scope: null, tiles: [] }),
    }));
    draw();
    const line = await screen.findByTestId('cm-band-structure-na');
    expect(line.textContent).toContain(BAND_STRUCTURE_NA_TEXT);
    expect(screen.queryByTestId('cm-band-structure-study')).not.toBeInTheDocument();
    expect(screen.queryByText(/DESCRIPTIVE ordering/)).not.toBeInTheDocument();
  });

  it('a payload-level n/a sentence WINS over the pinned fallback — the served words are the words', async () => {
    const served = 'no band read for this tab — 0DTE rows are option chains, not price bands';
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({
        band_structure_kind: 'n/a', band_structure_scope: null,
        band_structure_na_text: served, tiles: [],
      }),
    }));
    draw();
    const line = await screen.findByTestId('cm-band-structure-na');
    expect(line.textContent).toContain(served);
    expect(line.textContent).not.toContain('(pivot / highs / lid / event / options / value)');
  });

  it('NEGATIVE: an APPLICABLE tab with zero tiles shows NO n/a line — the kind decides, not the emptiness', async () => {
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({ band_structure_kind: 'demand', band_structure_scope: null, tiles: [] }),
    }));
    draw();
    await screen.findByTestId('cm-band-structure-study');
    expect(screen.queryByTestId('cm-band-structure-na')).not.toBeInTheDocument();
  });

  it("NEGATIVE: a tab with no band read at all shows no chip and says why, rather than being ranked", async () => {
    const why = "This tab's rows are not price-structure bands (pivot / highs / lid / event / options / value), so there is no ceiling or floor to rank — the board is showing its default order.";
    vi.stubGlobal('fetch', stubFetch({
      vcp: board({
        band_structure_kind: 'n/a', sort_unavailable: why, band_structure_scope: null,
        tiles: [{ ...VCP_TILE, symbol: 'AAA', band_structure: NA_READ }],
      }),
    }));
    draw();
    expect(await screen.findByText(new RegExp(why.slice(0, 40).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))).toBeInTheDocument();
    expect(screen.queryByText(/ceiling .* wide/)).not.toBeInTheDocument();
    expect(screen.queryByText(/floor .* wide/)).not.toBeInTheDocument();
  });
});

/* ── 🩹 the arrival-level filter (Ajay 2026-09-16) ────────────────────────────
 * "can you do level 4 and give me filters for that."
 *
 * Three chips, Deep Demand only, all on by default. What has to hold:
 *   - they appear on deep_demand and NOWHERE else (a leaked chip on a board
 *     with no arrival level is a control that means nothing);
 *   - the counts are the SERVED `level_counts` — the board's own numbers with
 *     the filter off — never recomputed from the tiles that survived it;
 *   - a level with zero names still renders, dimmed, so empty reads as empty
 *     rather than as a control that vanished;
 *   - toggling writes `levels` and REFETCHES (the param is in the fetch deps);
 *   - turning every chip off means ALL of them, never an empty board.
 *
 * Depth orders nothing (band_structure 2026-09-16: no_signal), so the copy is
 * held to saying so — and to the house word: "reversal", never "bounce".
 */
const LEVEL_TILE = {
  ...VCP_TILE,
  symbol: 'CRDO', name: 'Credo Technology Group', href: '/sepa/CRDO?tab=supply',
  bands: [{ kind: 'demand', lo: 132.76, hi: 138.0 }],
  lines: [], badges: [],
  stats: [{ k: 'Levels crossed', v: '2' }],
  why: 'crossed 2 demand levels, now in the 3rd band',
  levels_broken: 2,
};
const LEVEL_BOARD = {
  tab: 'deep_demand', count: 1, matched: 3, tiles: [LEVEL_TILE],
  min_room: 5, hidden_low_room: 0,
  levels: 'all', level_counts: { '2': 280, '3': 232, '4': 56 },
  hidden_by_level: 0, disclaimer: 'Study board.',
};

describe('the arrival-level filter (Ajay 2026-09-16)', () => {
  const urlsOf = () => vi.mocked(fetch as any).mock.calls.map((c: any[]) => String(c[0]));
  const deep = (entry = '/chart-maps?tab=deep_demand') =>
    render(<MemoryRouter initialEntries={[entry]}><ChartMaps /></MemoryRouter>);

  it('renders 2nd · 3rd · 4th with their SERVED counts, all on by default', async () => {
    vi.stubGlobal('fetch', stubFetch({ deep_demand: LEVEL_BOARD }));
    deep();
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    const chips = within(ctl).getAllByRole('tab');
    expect(chips.map((c) => c.textContent)).toEqual(['2nd · 280', '3rd · 232', '4th · 56']);
    // All three ON is the default, and it is the same board as no filter: the
    // param is written nowhere.
    for (const c of chips) expect(c).toHaveAttribute('aria-selected', 'true');
    expect(urlsOf().some((u: string) => u.includes('levels='))).toBe(false);
  });

  it('NEGATIVE: the chips exist on deep_demand and on no other tab', async () => {
    vi.stubGlobal('fetch', stubFetch({
      deep_demand: LEVEL_BOARD, vcp: VCP_BOARD,
      zones: { ...LEVEL_BOARD, tab: 'zones' },
      quick_bounce: { ...LEVEL_BOARD, tab: 'quick_bounce' },
    }));
    const a = deep();
    expect(await screen.findByRole('tablist', { name: 'Arrival level' })).toBeInTheDocument();
    a.unmount();

    // zones carries the same phase/room block and even a level_counts payload —
    // the chips must still be absent, because zones rows have no arrival level.
    const b = render(<MemoryRouter initialEntries={['/chart-maps?tab=zones']}><ChartMaps /></MemoryRouter>);
    await screen.findByRole('tablist', { name: 'Room floor' });
    expect(screen.queryByRole('tablist', { name: 'Arrival level' })).toBeNull();
    b.unmount();

    // Quick Reversal is room-gated too but has no phase block at all — the
    // chips must not appear there either, payload or no payload.
    const c = render(<MemoryRouter initialEntries={['/chart-maps?tab=quick_bounce']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByText('CRDO')).toBeInTheDocument();
    expect(screen.queryByRole('tablist', { name: 'Arrival level' })).toBeNull();
    c.unmount();

    render(<MemoryRouter initialEntries={['/chart-maps?tab=vcp']}><ChartMaps /></MemoryRouter>);
    expect(await screen.findByText('AVGO')).toBeInTheDocument();
    expect(screen.queryByRole('tablist', { name: 'Arrival level' })).toBeNull();
    expect(urlsOf().some((u: string) => !u.includes('tab=deep_demand') && u.includes('levels='))).toBe(false);
  });

  it('turning one off writes ?levels= and REFETCHES with it (the fetch deps carry it)', async () => {
    vi.stubGlobal('fetch', stubFetch({ deep_demand: LEVEL_BOARD }));
    deep();
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    const before = urlsOf().length;
    fireEvent.click(within(ctl).getByTestId('deep-level-2'));
    await waitFor(() => expect(urlsOf().length).toBeGreaterThan(before));
    expect(urlsOf()[urlsOf().length - 1]).toContain('levels=3%2C4');
    expect(within(ctl).getByTestId('deep-level-2')).toHaveAttribute('aria-selected', 'false');
    // And off again → back to the default, param CLEARED, board refetched.
    const mid = urlsOf().length;
    fireEvent.click(within(ctl).getByTestId('deep-level-2'));
    await waitFor(() => expect(urlsOf().length).toBeGreaterThan(mid));
    expect(urlsOf()[urlsOf().length - 1]).not.toContain('levels=');
  });

  it('reads the selection off the URL, so a shared link keeps it', async () => {
    vi.stubGlobal('fetch', stubFetch({
      deep_demand: { ...LEVEL_BOARD, levels: '4', hidden_by_level: 512 },
    }));
    deep('/chart-maps?tab=deep_demand&levels=4');
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    expect(within(ctl).getByTestId('deep-level-4')).toHaveAttribute('aria-selected', 'true');
    expect(within(ctl).getByTestId('deep-level-2')).toHaveAttribute('aria-selected', 'false');
    expect(within(ctl).getByTestId('deep-level-3')).toHaveAttribute('aria-selected', 'false');
    expect(urlsOf().some((u: string) => u.includes('levels=4'))).toBe(true);
    // The board says what the filter cost, from the SERVED count.
    expect(await screen.findByTestId('hidden-by-level')).toHaveTextContent(/512 hidden/);
    expect(screen.getByTestId('hidden-by-level')).toHaveTextContent(/showing 4/);
  });

  it('NEGATIVE: a garbage ?levels= is the WHOLE board, never an empty one', async () => {
    vi.stubGlobal('fetch', stubFetch({ deep_demand: LEVEL_BOARD }));
    deep('/chart-maps?tab=deep_demand&levels=9,nope');
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    for (const c of within(ctl).getAllByRole('tab')) {
      expect(c).toHaveAttribute('aria-selected', 'true');
    }
    expect(urlsOf().some((u: string) => u.includes('levels='))).toBe(false);
  });

  it('NEGATIVE: turning every chip off behaves as all on — the page never asks for nothing', async () => {
    vi.stubGlobal('fetch', stubFetch({ deep_demand: LEVEL_BOARD }));
    deep();
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    fireEvent.click(within(ctl).getByTestId('deep-level-2'));
    await waitFor(() => expect(urlsOf()[urlsOf().length - 1]).toContain('levels=3%2C4'));
    fireEvent.click(within(ctl).getByTestId('deep-level-3'));
    await waitFor(() => expect(urlsOf()[urlsOf().length - 1]).toContain('levels=4'));
    fireEvent.click(within(ctl).getByTestId('deep-level-4'));
    // Last one off = every level again: no param, every chip back on, and NOT
    // a single request for an empty selection.
    await waitFor(() => expect(urlsOf()[urlsOf().length - 1]).not.toContain('levels='));
    for (const c of within(ctl).getAllByRole('tab')) {
      expect(c).toHaveAttribute('aria-selected', 'true');
    }
    expect(urlsOf().some((u: string) => /levels=(&|$)/.test(u))).toBe(false);
  });

  it('a ZERO count still renders, dimmed — empty reads as empty, not as missing', async () => {
    vi.stubGlobal('fetch', stubFetch({
      deep_demand: { ...LEVEL_BOARD, level_counts: { '2': 280, '3': 232, '4': 0 } },
    }));
    deep();
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    const four = within(ctl).getByTestId('deep-level-4');
    expect(four).toBeInTheDocument();
    expect(four).toHaveTextContent('4th · 0');
    expect(four).toHaveAttribute('aria-disabled', 'true');
    // NEGATIVE: the populated ones are NOT dimmed.
    expect(within(ctl).getByTestId('deep-level-2')).not.toHaveAttribute('aria-disabled');
  });

  it('NEGATIVE: a MISSING level in level_counts is a zero, not a hidden chip', async () => {
    vi.stubGlobal('fetch', stubFetch({
      deep_demand: { ...LEVEL_BOARD, level_counts: { '2': 280 } },
    }));
    deep();
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    expect(within(ctl).getAllByRole('tab').length).toBe(3);
    expect(within(ctl).getByTestId('deep-level-3')).toHaveTextContent('3rd · 0');
    expect(within(ctl).getByTestId('deep-level-4')).toHaveAttribute('aria-disabled', 'true');
  });

  it('NEGATIVE: a legacy payload with NO level_counts renders bare, live chips', async () => {
    const { level_counts: _lc, levels: _lv, hidden_by_level: _hb, ...legacy } = LEVEL_BOARD;
    void _lc; void _lv; void _hb;
    vi.stubGlobal('fetch', stubFetch({ deep_demand: legacy }));
    deep();
    const ctl = await screen.findByRole('tablist', { name: 'Arrival level' });
    const chips = within(ctl).getAllByRole('tab');
    expect(chips.map((c) => c.textContent)).toEqual(['2nd', '3rd', '4th']);
    // No count is NOT a zero — none of them may be dimmed, or a board served
    // from an old cache would look like three empty levels.
    for (const c of chips) expect(c).not.toHaveAttribute('aria-disabled');
    expect(screen.queryByTestId('hidden-by-level')).toBeNull();
  });

  it('says what a level means and that depth orders nothing — and never says "bounce"', async () => {
    vi.stubGlobal('fetch', stubFetch({ deep_demand: LEVEL_BOARD }));
    deep();
    const hint = await screen.findByTestId('deep-levels-hint');
    expect(hint).toHaveTextContent(/2nd means one band already crossed/);
    expect(hint).toHaveTextContent(/four is\s+the deepest the served four-band window can express/);
    expect(hint).toHaveTextContent(/Depth is NOT a\s+measured edge/);
    expect(hint).toHaveTextContent(/never outranks a closer 2nd-level one/);
    // NEGATIVE (house rule): the user-facing word is "reversal".
    expect(hint.textContent || '').not.toMatch(/bounce/i);
    expect(TAB_META.deep_demand.blurb).not.toMatch(/bounce/i);
  });
});

/* ⌘-click on Chart Maps tabs (Ajay 2026-09-24): "add Command clicks to the
 * Tabs in chart maps so I can open new tabs.. Of that specific Section".
 * The tabs were <button>s — nothing to open. Each is now a real link whose
 * href is the section's own address; a plain click still switches in place. */
describe('ChartMaps — every tab is a link you can ⌘-click', () => {
  it('each tab carries the href of its own section', () => {
    draw('/chart-maps?tab=vcp');
    const t = screen.getByRole('tab', { name: 'Back in Demand' });
    expect(t.tagName).toBe('A');
    expect(t.getAttribute('href')).toBe('?tab=zones');
  });

  it('the href keeps this page’s setup, so the new tab opens the same way', () => {
    draw('/chart-maps?tab=support&symbol=NVDA&window=1y');
    const href = screen.getByRole('tab', { name: 'Strong VCP' }).getAttribute('href')!;
    const q = new URLSearchParams(href.replace(/^\?/, ''));
    expect(q.get('tab')).toBe('vcp');
    expect(q.get('symbol')).toBe('NVDA');
    expect(q.get('window')).toBe('1y');
  });

  it('a PLAIN click still switches in place — default prevented, tab selected', async () => {
    draw('/chart-maps?tab=zones');
    const vcp = screen.getByRole('tab', { name: 'Strong VCP' });
    const ev = new MouseEvent('click', { bubbles: true, cancelable: true, button: 0 });
    vcp.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(true);
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Strong VCP' }))
      .toHaveAttribute('aria-selected', 'true'));
  });

  it.each([
    ['⌘-click', { metaKey: true }],
    ['Ctrl-click', { ctrlKey: true }],
    ['⇧-click', { shiftKey: true }],
    ['middle-click', { button: 1 }],
  ])('NEGATIVE: a %s is left to the browser — default NOT prevented, this tab unchanged',
     (_label, over) => {
    draw('/chart-maps?tab=zones');
    const vcp = screen.getByRole('tab', { name: 'Strong VCP' });
    const ev = new MouseEvent('click', { bubbles: true, cancelable: true, button: 0, ...over });
    vcp.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(false);
    expect(screen.getByRole('tab', { name: 'Back in Demand' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: 'Strong VCP' })).toHaveAttribute('aria-selected', 'false');
  });

  it('NEGATIVE: a tab’s href never carries `pattern` from Past Winners', () => {
    draw('/chart-maps?tab=winners&pattern=cup_handle');
    expect(screen.getByRole('tab', { name: 'Strong VCP' }).getAttribute('href'))
      .not.toContain('pattern');
  });
});


/* 🎢 High Beta on the real page (Ajay 2026-10-14: "Can you create a new tab for
 * High Beta stocks" … "in the High Beta tab.I wanna able to sort my most
 * volatile stocks"). The fake server answers from the CAPTURED fixture
 * (high_beta_board_2026_10_14.json = real BOARD.board(tab='high_beta', limit=2)
 * returns over WP1's test doubles): the `vol` capture for sort=hb_vol, the
 * `all` capture for hb_all=1, else `default` — the server decides, the page
 * only asks. */
describe('ChartMaps — the 🎢 High Beta tab (2026-10-14)', () => {
  type HbRow = { symbol: string; red: boolean; thin: boolean; sigma_pct: number | null };
  type HbPayload = Record<string, unknown> & {
    tiles: Array<Record<string, unknown> & { symbol: string }>;
    rows: HbRow[];
    high_beta_board: Record<string, unknown> & { view: Record<string, unknown> };
  };
  const HF = HB_FIXTURE as unknown as { default: HbPayload; all: HbPayload; vol: HbPayload; warming: HbPayload };
  const hbQs = (url: string) => new URLSearchParams(url.slice(url.indexOf('?') + 1));
  const RULES = { sections: { high_beta: { title: 'R-high-beta', emoji: '\u{1F3A2}', picks: ['P-1'], stops: ['S-1'], alerts: ['A-1'], note: 'N' } } };

  function serveHb(url: string, live = false): HbPayload {
    const q = hbQs(url);
    if (q.get('tab') !== 'high_beta') return { tab: q.get('tab'), tiles: [], note: 'other tab' } as unknown as HbPayload;
    const pick = q.get('hb_all') === '1' ? HF.all : q.get('sort') === 'hb_vol' ? HF.vol : HF.default;
    const b = JSON.parse(JSON.stringify(pick)) as HbPayload;
    if (live) { b.high_beta_board.mode = 'live'; b.high_beta_board.refresh_sec = 30; }
    return b;
  }
  function hbStub(make: (url: string) => unknown) {
    return vi.fn(async (u: RequestInfo | URL) => {
      const url = String(u);
      if (url.includes('/chart-maps?')) return { ok: true, json: async () => make(url) } as unknown as Response;
      if (url.includes('/supply-demand/rules')) return { ok: true, json: async () => RULES } as unknown as Response;
      return { ok: true, json: async () => ({}) } as unknown as Response;
    });
  }
  const allCalls = () => vi.mocked(fetch as never as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
  const boardCalls = () => allCalls().filter((u) => u.includes('/chart-maps?'));
  const lastBoardCall = () => boardCalls()[boardCalls().length - 1];
  function Loc() {
    const l = useLocation();
    return <div data-testid="loc">{l.search}</div>;
  }
  const page = (entry: string) => render(<MemoryRouter initialEntries={[entry]}><ChartMaps /><Loc /></MemoryRouter>);
  const urlParam = (k: string) => new URLSearchParams(screen.getByTestId('loc').textContent || '').get(k);
  const tileOrder = () => Array.from(document.querySelectorAll('.cm-grid .cm-tile-id b')).map((b) => b.textContent);
  const rowOrder = () => Array.from(document.querySelectorAll('[data-testid^="cm-hb-row-"]'))
    .map((el) => (el.getAttribute('data-testid') || '').replace('cm-hb-row-', ''));
  const RED = HF.default.rows.map((r) => r.symbol);
  const CHARTS = HF.default.tiles.map((t) => t.symbol);

  beforeEach(() => {
    _resetRulesInfoCache();
    try { window.localStorage.clear(); } catch { /* no store in this runner */ }
  });

  it('?tab=high_beta asks for tab=high_beta; on the CAPTURED payload a table row for EVERY served name, charts only for the served tiles', async () => {
    vi.stubGlobal('fetch', hbStub((url) => serveHb(url)));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    expect(hbQs(boardCalls()[0]).get('tab')).toBe('high_beta');
    expect(RED.length).toBeGreaterThan(CHARTS.length);
    // the charts follow the served row order (an in-order subsequence of the
    // rows; a thin name is a row, never a chart — unless the capture asked for
    // min_tier=any, which the 2026-10-14 b recapture does: then the first N rows)
    const anyTier = (HF.default as Record<string, unknown>).min_tier === 'any';
    expect(CHARTS).toEqual(HF.default.rows.filter((r) => anyTier || !r.thin).map((r) => r.symbol).slice(0, CHARTS.length));
    await waitFor(() => expect(tileOrder()).toEqual(CHARTS));
    expect(screen.getByTestId('cm-hb-header').textContent).toBe(HF.default.high_beta_board.header);
    expect(screen.getByTestId('cm-hb-sort-hb_swing').getAttribute('aria-pressed')).toBe('true');
    expect(screen.queryByTestId('cm-drop10-board')).toBeNull();
    // the first request asks for neither the green names nor a box
    for (const k of ['hb', 'hb_mode', 'hb_all']) expect(hbQs(boardCalls()[0]).has(k), k).toBe(false);
  });

  it('the green switch writes ?hb_all=1, the request carries it, the served green rows follow the red ones', async () => {
    vi.stubGlobal('fetch', hbStub((url) => serveHb(url)));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    fireEvent.click(screen.getByTestId('cm-hb-green'));
    await waitFor(() => expect(urlParam('hb_all')).toBe('1'));
    await waitFor(() => expect(hbQs(lastBoardCall()).get('hb_all')).toBe('1'));
    await waitFor(() => expect(rowOrder()).toEqual(HF.all.rows.map((r) => r.symbol)));
    expect(HF.all.rows.length).toBeGreaterThan(RED.length);
    expect(screen.getByTestId('cm-hb-view').textContent).toBe(HF.all.high_beta_board.view_line);
    fireEvent.click(screen.getByTestId('cm-hb-green'));
    await waitFor(() => expect(urlParam('hb_all')).toBeNull());
    await waitFor(() => expect(rowOrder()).toEqual(RED));
  });

  it('the σ sort: ?sort=hb_vol rides, the served σ order is drawn largest first', async () => {
    vi.stubGlobal('fetch', hbStub((url) => serveHb(url)));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    fireEvent.click(screen.getByTestId('cm-hb-sort-hb_vol'));
    await waitFor(() => expect(urlParam('sort')).toBe('hb_vol'));
    await waitFor(() => expect(hbQs(lastBoardCall()).get('sort')).toBe('hb_vol'));
    await waitFor(() => expect(screen.getByTestId('cm-hb-sort-hb_vol').getAttribute('aria-pressed')).toBe('true'));
    const sig = rowOrder().map((s) => HF.vol.rows.find((r) => r.symbol === s)!.sigma_pct as number);
    expect(sig.length).toBe(HF.vol.rows.length);
    for (let i = 1; i < sig.length; i += 1) expect(sig[i - 1]).toBeGreaterThanOrEqual(sig[i]);
    fireEvent.click(screen.getByTestId('cm-hb-sort-hb_swing'));
    await waitFor(() => expect(urlParam('sort')).toBe('hb_swing'));
    await waitFor(() => expect(screen.getByTestId('cm-hb-sort-hb_swing').getAttribute('aria-pressed')).toBe('true'));
  });

  it('a box click writes ?hb=d5 and the request carries it; the mode switch writes hb_mode=all', async () => {
    vi.stubGlobal('fetch', hbStub((url) => {
      const b = serveHb(url);
      const q = hbQs(url);
      const f = (b.high_beta_board as { filters?: { items: Array<{ key: string; on: boolean }> } }).filters;
      const on = new Set((q.get('hb') || '').split(','));
      if (f) for (const i of f.items) i.on = on.has(i.key);
      return b;
    }));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    fireEvent.click(screen.getByTestId('cm-hb-filter-d5'));
    await waitFor(() => expect(urlParam('hb')).toBe('d5'));
    await waitFor(() => expect(hbQs(lastBoardCall()).get('hb')).toBe('d5'));
    await waitFor(() => expect(screen.getByTestId('cm-hb-filter-mode')).toBeInTheDocument());
    fireEvent.click(screen.getByTestId('cm-hb-filter-mode'));
    await waitFor(() => expect(urlParam('hb_mode')).toBe('all'));
    await waitFor(() => expect(hbQs(lastBoardCall()).get('hb_mode')).toBe('all'));
  });

  it('NEGATIVE: while the memo warms only the served warming line shows — the demand-scan counter is never polled', async () => {
    vi.stubGlobal('fetch', hbStub(() => JSON.parse(JSON.stringify(HF.warming))));
    page('/chart-maps?tab=high_beta');
    const h = HF.warming.high_beta_board as Record<string, string>;
    await waitFor(() => expect(screen.getByTestId('cm-hb-header').textContent).toBe(h.header));
    expect(screen.getByTestId('cm-hb-header').getAttribute('role')).toBe('status');
    await new Promise((r) => setTimeout(r, 50));
    expect(allCalls().some((u) => u.includes('/supply-demand/demand-reentry/progress'))).toBe(false);
    expect(screen.queryByTestId('cm-hb-table')).toBeNull();
    expect(tileOrder()).toEqual([]);
  });

  it('the ℹ️ Rules pill mounts for section "high_beta" on this tab', async () => {
    vi.stubGlobal('fetch', hbStub((url) => serveHb(url)));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(screen.getAllByTestId('rules-info-pill')).toHaveLength(1));
    fireEvent.click(screen.getByTestId('rules-info-pill'));
    await waitFor(() => expect(screen.getByTestId('rules-info-panel').textContent || '').toContain('R-high-beta'));
  });

  it('re-reads on the SERVED cadence only while the board is live', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.stubGlobal('fetch', hbStub((url) => serveHb(url, true)));
      page('/chart-maps?tab=high_beta');
      await waitFor(() => expect(rowOrder()).toEqual(RED));
      const before = boardCalls().length;
      await vi.advanceTimersByTimeAsync(31_000);
      expect(boardCalls().length).toBeGreaterThan(before);
    } finally {
      vi.useRealTimers();
    }
  });

  it('NEGATIVE: a closed (not live) board is not re-read on the 30 s clock', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      vi.stubGlobal('fetch', hbStub((url) => serveHb(url)));
      page('/chart-maps?tab=high_beta');
      await waitFor(() => expect(rowOrder()).toEqual(RED));
      const before = boardCalls().length;
      await vi.advanceTimersByTimeAsync(31_000);
      expect(boardCalls().length).toBe(before);
    } finally {
      vi.useRealTimers();
    }
  });

  it('NEGATIVE: another tab never renders the 🎢 note, and a stale ?hb never rides there', async () => {
    vi.stubGlobal('fetch', hbStub((url) => serveHb(url)));
    page('/chart-maps?tab=drop10&hb=b20&hb_all=1');
    await waitFor(() => expect(boardCalls().length).toBeGreaterThan(0));
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByTestId('cm-hb-board')).toBeNull();
    for (const k of ['hb', 'hb_mode', 'hb_all']) expect(hbQs(lastBoardCall()).has(k), k).toBe(false);
  });

  /* 2026-10-14 b — header sorts + the Price | Sales view (Ajay: "Can you add
   * sort function on the headers and also 5 day and 21 days columns to show
   * how they were reacting in price like hot sectors and also add sales tab
   * make it like hot sector"). The fake server answers sort=hb_ret_5d&hb_dir=asc
   * from the CAPTURED `ret5_asc`; the two variants the capture does not hold
   * (5 days opened desc, β × drop flipped asc) are the captured payloads with
   * only `sort_dir` / `sort_preset` (+ the 5-days row order reversed) changed —
   * this block pins the PAGE (URL, fetches), the server owns the order. */
  type HbSortPayload = HbPayload & { high_beta_board: HbPayload['high_beta_board'] & { sort?: string; sort_dir?: string; sort_preset?: string | null } };
  const HS = HB_FIXTURE as unknown as { default: HbSortPayload; ret5_asc: HbSortPayload };
  const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
  function serveSort(url: string): HbPayload {
    const q = hbQs(url);
    if (q.get('tab') !== 'high_beta') return serveHb(url);
    const sort = q.get('sort');
    const dir = q.get('hb_dir');
    if (sort === 'hb_ret_5d' && dir === 'asc') return clone(HS.ret5_asc);
    if (sort === 'hb_ret_5d') {
      const b = clone(HS.ret5_asc);
      b.high_beta_board.sort_dir = 'desc';
      b.rows = [...b.rows].reverse();
      b.tiles = [...b.tiles].reverse();
      return b;
    }
    if ((sort === 'hb_swing' || !sort) && dir === 'asc') {
      const b = clone(HS.default);
      b.high_beta_board.sort_dir = 'asc';
      b.high_beta_board.sort_preset = null;
      return b;
    }
    return serveHb(url);
  }
  const settle = () => new Promise((r) => setTimeout(r, 60));

  it('the recaptured fixture carries what this block reads (served column sorts, the ret5_asc variant, views)', () => {
    const t = HS.default.high_beta_board.table as { columns: Array<{ key: string; sort: string | null; first: string | null }>; sales_columns: Array<{ key: string }>; views: Array<{ key: string }> };
    const col = (k: string) => t.columns.find((c) => c.key === k)!;
    expect(col('ret_5d')).toMatchObject({ sort: 'hb_ret_5d', first: 'desc' });
    expect(col('swing')).toMatchObject({ sort: 'hb_swing', first: 'desc' });
    expect(t.sales_columns.map((c) => c.key)).toContain('sales_yoy');
    expect(t.views.map((v) => v.key)).toEqual(['price', 'sales']);
    expect(HS.ret5_asc.high_beta_board.sort_dir).toBe('asc');
    expect(HS.ret5_asc.high_beta_board.sort_preset).toBeNull();
    expect(HS.default.high_beta_board.sort_preset).toBe('hb_swing');
  });

  it('a header tap is ONE URL update and ONE board fetch; a second tap flips; the charts follow the served order', async () => {
    vi.stubGlobal('fetch', hbStub(serveSort));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    await settle();
    const n0 = boardCalls().length;
    // a new column opens in its served first direction: sort only, no hb_dir
    fireEvent.click(screen.getByTestId('cm-hb-sort-head-ret_5d'));
    await waitFor(() => expect(urlParam('sort')).toBe('hb_ret_5d'));
    expect(urlParam('hb_dir')).toBeNull();
    await waitFor(() => expect(boardCalls().length).toBe(n0 + 1));
    await settle();
    expect(boardCalls().length).toBe(n0 + 1);
    expect(hbQs(lastBoardCall()).get('sort')).toBe('hb_ret_5d');
    expect(hbQs(lastBoardCall()).has('hb_dir')).toBe(false);
    // the active column flips: sort AND hb_dir land in ONE update, ONE fetch
    const n1 = boardCalls().length;
    fireEvent.click(screen.getByTestId('cm-hb-sort-head-ret_5d'));
    await waitFor(() => expect(urlParam('hb_dir')).toBe('asc'));
    expect(urlParam('sort')).toBe('hb_ret_5d');
    await waitFor(() => expect(boardCalls().length).toBe(n1 + 1));
    await settle();
    expect(boardCalls().length).toBe(n1 + 1);
    const q = hbQs(lastBoardCall());
    expect([q.get('sort'), q.get('hb_dir')]).toEqual(['hb_ret_5d', 'asc']);
    // the served order is drawn as served — rows AND the chart cards
    await waitFor(() => expect(rowOrder()).toEqual(HS.ret5_asc.rows.map((r) => r.symbol)));
    await waitFor(() => expect(tileOrder()).toEqual(HS.ret5_asc.tiles.map((t) => t.symbol)));
    // NEGATIVE: no preset button is pressed on a header sort
    for (const k of ['hb_swing', 'hb_drop', 'hb_vol']) {
      expect(screen.getByTestId(`cm-hb-sort-${k}`).getAttribute('aria-pressed'), k).toBe('false');
    }
  });

  it('flipping β × drop then tapping it back to its first direction leaves NO sort and NO hb_dir (the default request)', async () => {
    vi.stubGlobal('fetch', hbStub(serveSort));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    fireEvent.click(screen.getByTestId('cm-hb-sort-head-swing'));
    await waitFor(() => expect(urlParam('hb_dir')).toBe('asc'));
    expect(urlParam('sort')).toBe('hb_swing');
    await waitFor(() => expect(hbQs(lastBoardCall()).get('hb_dir')).toBe('asc'));
    await waitFor(() => expect(screen.getByTestId('cm-hb-sort-hb_swing').getAttribute('aria-pressed')).toBe('false'));
    fireEvent.click(screen.getByTestId('cm-hb-sort-head-swing'));
    await waitFor(() => expect(urlParam('hb_dir')).toBeNull());
    expect(urlParam('sort')).toBeNull();
    await waitFor(() => expect(hbQs(lastBoardCall()).has('hb_dir')).toBe(false));
    const last = hbQs(lastBoardCall());
    expect(last.has('sort')).toBe(false);
    await waitFor(() => expect(screen.getByTestId('cm-hb-sort-hb_swing').getAttribute('aria-pressed')).toBe('true'));
  });

  it('a preset button clears ?hb_dir (that key in its own first direction)', async () => {
    vi.stubGlobal('fetch', hbStub(serveSort));
    page('/chart-maps?tab=high_beta&sort=hb_ret_5d&hb_dir=asc');
    await waitFor(() => expect(rowOrder()).toEqual(HS.ret5_asc.rows.map((r) => r.symbol)));
    expect(hbQs(boardCalls()[0]).get('hb_dir')).toBe('asc');
    fireEvent.click(screen.getByTestId('cm-hb-sort-hb_vol'));
    await waitFor(() => expect(urlParam('sort')).toBe('hb_vol'));
    expect(urlParam('hb_dir')).toBeNull();
    await waitFor(() => expect(hbQs(lastBoardCall()).get('sort')).toBe('hb_vol'));
    expect(hbQs(lastBoardCall()).has('hb_dir')).toBe(false);
  });

  it('the view toggle writes ?hb_view=sales and fires NO fetch; back to Price deletes it', async () => {
    vi.stubGlobal('fetch', hbStub(serveSort));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    await settle();
    const n0 = boardCalls().length;
    expect(screen.getByTestId('cm-hb-view-price').getAttribute('aria-pressed')).toBe('true');
    expect(screen.queryByTestId('cm-hb-col-sales_yoy')).toBeNull();
    fireEvent.click(screen.getByTestId('cm-hb-view-sales'));
    await waitFor(() => expect(urlParam('hb_view')).toBe('sales'));
    await waitFor(() => expect(screen.getByTestId('cm-hb-col-sales_yoy')).toBeInTheDocument());
    expect(screen.getByTestId('cm-hb-view-sales').getAttribute('aria-pressed')).toBe('true');
    expect(screen.queryByTestId('cm-hb-col-ret_5d')).toBeNull();
    await settle();
    // NEGATIVE: the switch is FE-only — no fetch, and hb_view never rides
    expect(boardCalls().length).toBe(n0);
    expect(boardCalls().some((u) => hbQs(u).has('hb_view'))).toBe(false);
    expect(rowOrder()).toEqual(RED);
    fireEvent.click(screen.getByTestId('cm-hb-view-price'));
    await waitFor(() => expect(urlParam('hb_view')).toBeNull());
    await waitFor(() => expect(screen.getByTestId('cm-hb-col-ret_5d')).toBeInTheDocument());
    await settle();
    expect(boardCalls().length).toBe(n0);
  });

  // 2026-12-26 — strong / weak price action, off by default on the server. The block is the backend's own, over invented rows.
  const withAction = (url: string) => {
    const b = serveSort(url);
    Object.assign(b.high_beta_board, { price_action: clone(HB_ACTION_FIXTURE) });
    return b;
  };
  const actionRows = () => Array.from(document.querySelectorAll('[data-testid^="cm-hb-action-row-"]'))
    .map((el) => (el.getAttribute('data-testid') || '').replace('cm-hb-action-row-', ''));

  it('strong / weak on: the two views switch by URL with NO fetch, replace the table and the charts, and Price comes back', async () => {
    vi.stubGlobal('fetch', hbStub(withAction));
    page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    await settle();
    const n0 = boardCalls().length;
    fireEvent.click(screen.getByTestId('cm-hb-view-strong'));
    await waitFor(() => expect(urlParam('hb_view')).toBe('strong'));
    await waitFor(() => expect(actionRows()).toEqual(['ZZUP', 'ZZUQ']));
    expect(rowOrder()).toEqual([]);
    expect(tileOrder()).toEqual([]);
    fireEvent.click(screen.getByTestId('cm-hb-view-weak'));
    await waitFor(() => expect(urlParam('hb_view')).toBe('weak'));
    await waitFor(() => expect(actionRows()).toEqual(['ZZDN']));
    fireEvent.click(screen.getByTestId('cm-hb-view-price'));
    await waitFor(() => expect(urlParam('hb_view')).toBeNull());
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    expect(tileOrder()).toEqual(CHARTS);
    await settle();
    expect(boardCalls().length).toBe(n0);
    expect(boardCalls().some((u) => hbQs(u).has('hb_view'))).toBe(false);
  });

  it('NEGATIVE: strong / weak off (no price_action key): ?hb_view=strong is the Price page with its charts and no extra button', async () => {
    vi.stubGlobal('fetch', hbStub(serveSort));
    page('/chart-maps?tab=high_beta&hb_view=strong');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    await waitFor(() => expect(tileOrder()).toEqual(CHARTS));
    expect(screen.getByTestId('cm-hb-view-price').getAttribute('aria-pressed')).toBe('true');
    expect(screen.queryByTestId('cm-hb-view-strong')).toBeNull();
    expect(screen.queryByTestId('cm-hb-view-weak')).toBeNull();
    expect(screen.queryByTestId('cm-hb-action')).toBeNull();
    expect(screen.getByTestId('cm-hb-header')).toBeInTheDocument();
  });

  it('an initial ?hb_view=sales renders the Sales heads (served labels), and the request carries no hb_view', async () => {
    vi.stubGlobal('fetch', hbStub(serveSort));
    page('/chart-maps?tab=high_beta&hb_view=sales');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    const sales = (HS.default.high_beta_board.table as { sales_columns: Array<{ key: string; label: string }> }).sales_columns;
    for (const c of sales) {
      expect(screen.getByTestId(`cm-hb-col-${c.key}`).textContent || '', c.key).toContain(c.label);
    }
    expect(screen.queryByTestId('cm-hb-col-ret_5d')).toBeNull();
    expect(screen.getByTestId('cm-hb-view-sales').getAttribute('aria-pressed')).toBe('true');
    expect(hbQs(boardCalls()[0]).has('hb_view')).toBe(false);
  });

  it('NEGATIVE: the generic "Sort the board" select is absent on 🎢 and present on zones', async () => {
    vi.stubGlobal('fetch', hbStub((url) => {
      const q = hbQs(url);
      if (q.get('tab') === 'high_beta') return serveSort(url);
      return { tab: q.get('tab'), tiles: [], note: 'other tab',
               sorts: [{ key: 'default', label: 'Default' }, { key: 'rs', label: 'RS' }], sort: 'default' };
    }));
    const a = page('/chart-maps?tab=high_beta');
    await waitFor(() => expect(rowOrder()).toEqual(RED));
    expect((HS.default as unknown as { sorts: unknown[] }).sorts.length).toBeGreaterThan(0);
    expect(screen.queryByLabelText('Sort the board')).toBeNull();
    a.unmount();
    page('/chart-maps?tab=zones');
    await waitFor(() => expect(screen.getByLabelText('Sort the board')).toBeInTheDocument());
  });

  it('NEGATIVE: a stale ?hb_dir / ?hb_view never ride to another tab', async () => {
    vi.stubGlobal('fetch', hbStub(serveSort));
    page('/chart-maps?tab=drop10&hb_dir=asc&hb_view=sales&sort=hb_ret_5d');
    await waitFor(() => expect(boardCalls().length).toBeGreaterThan(0));
    await settle();
    for (const u of boardCalls()) {
      expect(hbQs(u).has('hb_dir'), u).toBe(false);
      expect(hbQs(u).has('hb_view'), u).toBe(false);
    }
  });

  it('the tab strip carries 🎢 High Beta right after 🔻, and its href drops nothing it should keep', () => {
    page('/chart-maps?tab=drop10&universe=full');
    const tab = screen.getByRole('tab', { name: TAB_META.high_beta.label });
    const q = new URLSearchParams((tab.getAttribute('href') || '').replace(/^\?/, ''));
    expect(q.get('tab')).toBe('high_beta');
    expect(q.get('universe')).toBe('full');
    const labels = screen.getAllByRole('tab').map((t) => t.textContent || '');
    const i = labels.findIndex((l) => l.includes(TAB_META.drop10.label));
    expect(labels[i + 1]).toContain(TAB_META.high_beta.label);
  });
});
