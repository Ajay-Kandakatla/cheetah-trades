/* SectorMembersModal — the member popover behind a Hot sectors chip.
 *
 * Ajay 2026-09-09: "click on the sector category and see the related stocks
 * list in a pop over to see which ones are gaining traction".
 *
 * What these pin, in order of how much a break would cost him:
 *   1. the sample-vs-full-membership line is ON SCREEN, not in a tooltip;
 *   2. the traction flag comes from the payload — a name the backend did not
 *      flag never wears the marker;
 *   3. a group nothing could be priced in says so instead of rendering as an
 *      empty sector;
 *   4. Escape closes and focus goes back to the chip that opened it.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import HotSectors from './HotSectors';
import { _resetRotationMembersCache } from '../hooks/useRotationMembers';

/* The strip leads with TODAY and ranks by the WEEK (2026-09-10) — `rel_5d` is
 * the number the panel quotes back as "the chip's". */
const HOT = {
  as_of: '2026-09-09', benchmark: 'RSP', ranked_by: 'rel_5d',
  in: [{ group: 'Technology · large caps', sector: 'Technology', tier: 'large',
         index: 'S&P 500', n: 25, rel_1d: 0.9, rel_5d: 5.7, rel_21d: -2.4,
         rel_window: -8.17 }],
  out: [{ group: 'Real Estate · small caps', sector: 'Real Estate', tier: 'small',
          n: 25, rel_1d: -1.4, rel_5d: -7.44, rel_21d: -2.39, rel_window: -2.39 }],
  themes_in: [{ group: 'robotics', n: 19, rel_1d: 0.6, rel_5d: 4.2, rel_21d: 4.2,
                rel_63d: 7.7, pct_positive: 60 }],
};

/* THE ENDPOINT'S OWN PAYLOAD, key for key (backend/rotation/api.py). The
 * earlier fixture spoke a vocabulary the server never sends, so it agreed with
 * the component's invented reader and the suite stayed green while every live
 * popover rendered zero rows. */
const MEMBERS = {
  grain: 'cohort', group: 'Technology · large caps', sector: 'Technology', tier: 'large',
  benchmark: 'RSP', as_of: '2026-09-09', source: 'scan',
  n_full: 348, priced: 342, unpriced: 6, unpriced_symbols: ['DEAD1', 'DEAD2'],
  n_measured: 24, n_population: 25, sampled: true, median_21d_full: -1.2,
  traction: {
    field: 'traction', units: 'percentage points per session',
    formula: '21-session rel vs RSP, confirmed by the last 5 sessions',
    sort: 'gaining desc, traction desc, vs_group_21 desc, symbol asc',
  },
  zone: { as_of: '2026-09-09' }, at_demand: 180, zone_unmarked: 168,
  median_1d_full: 0.6, up_today: 201,
  gaining: 2, n: 3, shown: 3,
  rows: [
    { symbol: 'NVDA', name: 'NVIDIA Corporation', rel_1d: 0.9, rel_5d: 3.1, rel_21d: 12.4, rel_63d: 22.0,
      vs_group_21: 13.6, traction: 0.42, gaining: true, at_demand: false },
    { symbol: 'AVGO', name: 'Broadcom Inc.', rel_1d: -0.4, rel_5d: 1.0, rel_21d: 4.0, rel_63d: -3.0,
      vs_group_21: 5.2, traction: 0.11, gaining: true, at_demand: true,
      zone_role: 'demand', zone_depth_pct: 1.4, zone_off_floor_pct: 4.2 },
    { symbol: 'INTC', rel_1d: -1.1, rel_5d: -2.0, rel_21d: -9.5, rel_63d: -14.0,
      vs_group_21: -8.3, traction: -0.27, gaining: false, at_demand: false },
  ],
};

function stub(members: unknown, ok = true) {
  vi.stubGlobal('fetch', vi.fn((url: string) =>
    Promise.resolve(String(url).includes('/rotation/members')
      ? { ok, status: ok ? 200 : 503, json: () => Promise.resolve(members) }
      : { ok: true, status: 200, json: () => Promise.resolve(HOT) }) as any));
}

/* The ~35-chip board is FOLDED on arrival (Ajay 2026-09-12: "this whole thing
 * is super messay"). Every chip assertion below therefore opens it first —
 * which is itself the contract: the chips are all still there, they are just
 * no longer the first thing on the page. */
const draw = async () => {
  const r = render(<MemoryRouter><HotSectors /></MemoryRouter>);
  fireEvent.click(await screen.findByRole('button', { name: /full board/ }));
  return r;
};

async function openTech() {
  const chip = await screen.findByRole('button', { name: /Technology · large caps/ });
  fireEvent.click(chip);
  return chip as HTMLButtonElement;
}

beforeEach(() => { _resetRotationMembersCache(); });
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('Hot sectors chips open a member popover', () => {
  it('every strip row is a keyboard-reachable button, not a dead span', async () => {
    stub(MEMBERS);
    await draw();
    await screen.findByRole('button', { name: /Technology · large caps/ });
    expect(screen.getByRole('button', { name: /Real Estate · small caps/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /robotics/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Technology · large caps/ }))
      .toHaveAttribute('aria-haspopup', 'dialog');
  });

  it('names the group and how many members it covers', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/342 of 348 members covered/)).toBeInTheDocument();
    expect(within(dialog).getByText(/2 gaining traction/)).toBeInTheDocument();
  });

  it('states the sample-vs-full-membership caveat IN THE BODY', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    const warn = within(dialog).getByText(/not expected to reconcile/);
    expect(warn.textContent).toBe(
      "The chip's +5.7% is the median of a 25-name sample of this group; "
      + 'this table is all 348 members — two different sets, so the two are '
      + 'not expected to reconcile.',
    );
    // ON SCREEN, not hidden in a title attribute.
    expect(warn.tagName).toBe('P');
  });

  it('labels the sort with the backend definition of traction', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    expect(await screen.findByText(
      /Sorted by traction, strongest first — 21-session rel vs RSP, confirmed by the last 5 sessions/,
    )).toBeInTheDocument();
  });

  it('ranks by the backend score and links every ticker to its page', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    const rows = within(dialog).getAllByRole('row').slice(1);   // drop the header
    expect(rows.map((r) => within(r).getByRole('link').textContent)).toEqual(['NVDA', 'AVGO', 'INTC']);
    expect(within(dialog).getByRole('link', { name: 'NVDA' }).getAttribute('href'))
      .toMatch(/^\/sepa\/NVDA/);
  });

  it('leads with TODAY, then the 5/21/63 legs and the vs-group column', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    const row = within(dialog).getByRole('link', { name: 'NVDA' }).closest('tr')!;
    expect(Array.from(row.querySelectorAll('td')).map((c) => c.textContent))
      .toEqual(['+0.9%', '+3.1%', '+12.4%', '+22.0%', '+13.6', '']);
  });

  it('prints the company name under each ticker (2026-09-10)', async () => {
    // Ajay: "Cna you add company name too next to these tickers".
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    const nvda = within(dialog).getByRole('link', { name: 'NVDA' }).closest('th')!;
    expect(nvda.textContent).toContain('NVIDIA Corporation');
    expect(within(dialog).getByRole('link', { name: 'AVGO' }).closest('th')!.textContent)
      .toContain('Broadcom Inc.');
  });

  it('NEGATIVE: a name the cache has never seen still renders its row', async () => {
    // ~1% of the universe has no cached name. That must cost the second line
    // and nothing else -- never a blank row, and never a provider call from
    // inside the rotation build to go and find one.
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    const intc = within(dialog).getByRole('link', { name: 'INTC' }).closest('tr')!;
    expect(intc).toBeInTheDocument();
    expect(Array.from(intc.querySelectorAll('td')).map((c) => c.textContent))
      .toEqual(['-1.1%', '-2.0%', '-9.5%', '-14.0%', '-8.3', '']);
    expect(intc.querySelector('.hsm-coname')).toBeNull();
  });

  it('prints the group\u2019s SAME-DAY move and its breadth (2026-09-10)', async () => {
    // Ajay: "Can you also check for same day sector too please?" -- the group
    // number, not just the per-name column. Breadth rides with it: a median
    // says nothing about whether one name is carrying the sector.
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    // 2026-09-16: the panel is served from the post-close snapshot, so the
    // label names that session rather than calling it today.
    expect(dialog.textContent).toMatch(/last close 2026-09-09 \+0\.6%/);
    expect(dialog.textContent).toMatch(/201 of 342 up/);
  });

  it('marks the ones the BACKEND flagged, and only those (NEGATIVE)', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    const flagged = within(dialog).getAllByLabelText('gaining traction');
    expect(flagged).toHaveLength(2);
    const intc = within(dialog).getByRole('link', { name: 'INTC' }).closest('tr')!;
    expect(intc.className).not.toMatch(/traction/);
    expect(within(intc).queryByLabelText('gaining traction')).toBeNull();
  });

  it('marks a name standing at a demand band with the shared 🪃 read', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    const dialog = await screen.findByRole('dialog');
    const avgo = within(dialog).getByRole('link', { name: 'AVGO' }).closest('tr')!;
    // ◧, never 🪃. The tracker marks members with in_demand_read only ("the
    // print is inside an eligible band"); it does not run bounce_read, so a
    // reversal marker here would claim a read the backend never computes.
    expect(avgo.textContent).toMatch(/◧/);
    expect(avgo.textContent).not.toMatch(/🪃/);
    const nvda = within(dialog).getByRole('link', { name: 'NVDA' }).closest('tr')!;
    expect(nvda.textContent).not.toMatch(/🪃/);
  });

  it('counts what it dropped rather than hiding it', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    expect(await screen.findByText(/6 dropped \(dead or stale series\)/)).toBeInTheDocument();
    expect(screen.getByText(/dropped: DEAD1, DEAD2/)).toBeInTheDocument();
  });

  it('NEGATIVE: a group nothing could be priced says so, never reads as empty', async () => {
    stub({ ...MEMBERS, priced: 0, rows: [], n: 0, shown: 0 });
    await draw();
    await openTech();
    expect(await screen.findByText(/None of this group’s 348 members could be priced/))
      .toBeInTheDocument();
    expect(screen.getByText(/data gap, not an empty sector/)).toBeInTheDocument();
  });

  it('NEGATIVE: a failed member read never touches the number on the chip', async () => {
    stub({ error: 'boom' }, false);
    await draw();
    await openTech();
    expect(await screen.findByText(/Member read failed/)).toBeInTheDocument();
    expect(screen.getByText(/median on the strip is\s+unaffected/)).toBeInTheDocument();
    // The strip itself is untouched.
    expect(screen.getByRole('button', { name: /Technology · large caps \+0\.9% · 5d \+5\.7%/ }))
      .toBeInTheDocument();
  });

  it('Escape closes it and focus goes back to the chip that opened it', async () => {
    stub(MEMBERS);
    await draw();
    const chip = await openTech();
    await screen.findByRole('dialog');
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(document.activeElement).toBe(chip);
  });

  it('the ✕ button closes it too', async () => {
    stub(MEMBERS);
    await draw();
    await openTech();
    fireEvent.click(await screen.findByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('a theme chip drills its own roster', async () => {
    stub({ ...MEMBERS, grain: 'theme', group: 'robotics', n_full: 19, priced: 19, sampled: false, n_population: 19,
           n_dropped: 0, dropped_symbols: [] });
    await draw();
    fireEvent.click(await screen.findByRole('button', { name: /robotics \+0\.6% · 5d \+4\.2%/ }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/19 of 19 members covered/)).toBeInTheDocument();
    // 2026-12-28: the panel also asks once for the EMA 9 / 21 / 50 reads; this pin is about the MEMBERS request.
    const url = String((globalThis.fetch as any).mock.calls.map((c: unknown[]) => String(c[0])).filter((u: string) => u.includes('/rotation/members')).at(-1));
    expect(url).toMatch(/kind=theme/);
    expect(url).toMatch(/group=robotics/);
  });
});

/* 2026-12-28: the four EMA 9 / 21 / 50 reads ride in the drilldown, beside the return windows. */
describe('the drilldown asks ONCE for the EMA reads of all its members', () => {
  const READ = { state: 'ok', reason: null, basis: 'daily', basis_text: 'daily completed bars', as_of: '2026-12-23', bars: 300, lookback: 5,
    close: 100, emas: [{ span: 9, value: 99, diff: 1, pct: 1.01, side: 'above', then: 98, chg_pct: 1.02, slope: 'rising' }],
    order: { text: '9 > 21 > 50', strict: true }, compression: { pct: 3, prev_pct: 3.2, back_pct: 4, vs_prev: 'narrowing', vs_back: 'narrowing' } };
  const syms = MEMBERS.rows.map((m) => m.symbol);
  const reads = { state: 'ok', as_of: '2026-12-23', basis_text: 'daily completed bars', asked: syms.length, read: syms.length, not_read: [],
    split_list_read: true, etf: null, etf_note: 'no sector ETF mapped', fault_text: null,
    reads: Object.fromEntries(syms.map((s) => [s, { daily: READ, weekly: null }])) };
  const stubAll = (ema: unknown) => vi.stubGlobal('fetch', vi.fn((url: string) => {
    const u = String(url);
    const body = u.includes('/rotation/ema-reads') ? ema : u.includes('/rotation/members') ? MEMBERS : HOT;
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) }) as any;
  }));
  const open = async () => {
    await draw();
    fireEvent.click(await screen.findByRole('button', { name: /Technology · large caps/ }));
    return screen.findByRole('dialog');
  };

  it('one request with every member; the table and its windows are unchanged', async () => {
    stubAll(reads);
    const dialog = await open();
    await within(dialog).findByTestId('hot-ema-reads');
    const calls = (globalThis.fetch as any).mock.calls.map((c: unknown[]) => String(c[0])).filter((u: string) => u.includes('/rotation/ema-reads'));
    expect(calls).toHaveLength(1);
    expect(new URL(calls[0]).searchParams.get('symbols')).toBe(syms.join(','));
    expect(within(dialog).getByTestId(`hser-${syms[0]}-daily-order`)).toHaveTextContent('9 > 21 > 50');
    const heads = Array.from(dialog.querySelectorAll('.hsm-scroll thead th')).map((t) => t.textContent);
    for (const h of ['5d', '21d', '63d', 'vs group']) expect(heads).toContain(h);
    expect(dialog.querySelectorAll('.hsm-scroll tr')).toHaveLength(syms.length + 1);
  });

  it('NEGATIVE: off draws nothing and the panel is exactly as before', async () => {
    stubAll({ state: 'off' });
    const dialog = await open();
    await within(dialog).findAllByRole('row');
    await waitFor(() => expect((globalThis.fetch as any).mock.calls.some((c: unknown[]) => String(c[0]).includes('/rotation/ema-reads'))).toBe(true));
    expect(within(dialog).queryByTestId('hot-ema-reads')).toBeNull();
    expect(dialog.textContent).not.toMatch(/EMA 9 \/ 21 \/ 50/);
  });
});
