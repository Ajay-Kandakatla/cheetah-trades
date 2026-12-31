import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* 🥇 The Luk board hands its own `tier_now` down to the tier boxes (2026-12-30, tier freshness spec §3.6). The REAL hook and the
 * REAL rows under a routed fetch stub; SYNTHETIC names. NEGATIVES: a new board answer brings no extra request; a board without
 * the block draws the boxes as they are; the undercut subtab draws neither; an answer held up by a sleep is dropped. */
const bus = vi.hoisted(() => ({ handlers: [] as Array<(e: unknown) => void>, ready: null as number | null }));
vi.mock('../lib/eventBus', async (orig) => ({
  ...(await orig<typeof import('../lib/eventBus')>()),
  subscribe: (t: string, fn: (e: unknown) => void) => {
    if (t === 'quote.update') bus.handlers.push(fn);
    return () => { bus.handlers = bus.handlers.filter((h) => h !== fn); };
  },
  busReadyState: () => bus.ready,
  onBusOpen: () => () => undefined,
}));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('./LukStrip', () => ({ LukStrip: () => <div /> }));
vi.mock('./LukPlaybook', () => ({ LukPlaybook: () => <div /> }));
vi.mock('./LukUndercut', () => ({ LukUndercut: () => <div /> }));
vi.mock('./LukAlertsDraft', () => ({ LukAlertsDraft: () => <div /> }));
vi.mock('./LukSectorUndercuts', () => ({ LukSectorUndercuts: () => <div data-testid="m-uc" /> }));

import LukBoard from './LukBoard';

type Any = any;                                                  // eslint-disable-line @typescript-eslint/no-explicit-any
const ms = (hm: string) => Date.parse(`2026-12-30T${hm}:00-05:00`);
const block = (hm: string, price: number, at: string): Any => ({
  state: 'ok', fault_text: null, server_ms: ms(hm), session: '2026-12-30', open_ms: ms('09:30'), first_bar_ms: ms('09:35') + 30_000,
  close_ms: ms('16:00'), next_session_ms: Date.parse('2026-12-31T04:00:00-05:00'), stream_sec: 180, stored_sec: 900, reask_sec: 300, near_pct: null,
  names: { AAA: { stored: { price, at_ms: ms(at) }, stored_why: null, read_ms: ms(hm), cached: null, vwap: null, vwap_why: 'no_open_bar',
    plan: null, split_today: false } },
});
const BOXES = {
  state: 'ok', title: 'Luk tiers by sector', as_of: '2026-12-29', focus_n: 5, not_placed: [],
  boxes: [{ tier: 'lead', n: 1, sectors: [{ sector: 'Technology', etf: 'XLK', etf_tier: 'lead', etf_as_of: '2026-12-29', n: 1, names: [
    { symbol: 'AAA', tier: 'lead', close: 100, ema50: 90, ema150: 80, vs50_pct: 11.1, vs150_pct: 25, as_of: '2026-12-29', lists: ['leader'], split_checked: true },
  ] }] }],
};
let tierNow: (n: number) => Any;
let held: (n: number) => Promise<void> | undefined;              // a board GET that is still on its way
const fetchMock = vi.fn(async (u: RequestInfo | URL) => {
  const url = new URL(String(u), 'http://x');
  let body: Any = {};
  if (url.pathname.endsWith('/chart-maps/luk')) {
    const n = boards();
    const t = tierNow(n);
    body = { tab: 'luk', title: 'x', sub: 'playbook', subs: [{ key: 'playbook', label: 'Playbook' }], session: { refresh_sec: 0 }, pass: { next_read_sec: 60 }, tiles: [],
      ...(t === undefined ? {} : { tier_now: t }) };
    await held(n);
  }
  if (url.pathname.endsWith('/tier-boxes')) body = BOXES;
  return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) };
});
const asked = () => fetchMock.mock.calls.map((c) => new URL(String(c[0]), 'http://x'));
const boards = () => asked().filter((u) => u.pathname.endsWith('/chart-maps/luk')).length;
const boxGets = () => asked().filter((u) => u.pathname.endsWith('/tier-boxes')).length;
const mount = async (sub = 'playbook') => {
  render(<MemoryRouter initialEntries={[`/chart-maps?tab=luk&sub=${sub}`]}><LukBoard /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId('luk-board').getAttribute('data-state')).toBe('loaded'));
};
const push = (price: number) =>
  act(() => { bus.handlers.forEach((h) => h({ type: 'quote.update', ts: 1, payload: { symbol: 'AAA', price, ts: Date.now() / 1000, source: 'massive_ws' } })); });
const row = () => screen.getByTestId('ltn-price-AAA').textContent;
const advance = (n: number) => act(async () => { await vi.advanceTimersByTimeAsync(n); });

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(ms('10:06'));
  fetchMock.mockClear();
  held = () => undefined;
  Object.assign(bus, { handlers: [], ready: null });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('LukBoard hands its stored prices to the tier boxes', () => {
  it('the row prints the board block, and a new board answer updates it with no extra request', async () => {
    tierNow = (n) => (n === 1 ? block('10:06', 101, '10:05') : block('10:11', 102.5, '10:10'));
    await mount();
    expect(await screen.findByTestId('ltn-price-AAA')).toHaveTextContent('5-minute close at 10:05 ET: $101.00');
    expect([boards(), boxGets()]).toEqual([1, 1]);
    const others = asked().length - boards();
    await advance(61_000);
    await waitFor(() => expect(screen.getByTestId('ltn-price-AAA')).toHaveTextContent('5-minute close at 10:10 ET: $102.50'));
    expect([boards(), boxGets()]).toEqual([2, 1]);
    expect(asked().length - boards()).toBe(others);
    expect(asked().some((u) => u.searchParams.has('part'))).toBe(false);
    expect(screen.getByTestId('ltb-close-AAA').textContent).toBe('Close 12-29 $100.00');
  });

  it('NEGATIVE: a board without the block draws the boxes with no price line and no wall of unavailable', async () => {
    tierNow = () => undefined;
    await mount();
    expect(await screen.findByTestId('ltb-row-AAA')).toBeInTheDocument();
    expect(screen.queryByTestId('ltn-AAA')).toBeNull();
    expect(screen.queryByTestId('ltb-now-counts')).toBeNull();
    expect(screen.getByTestId('luk-tier-boxes').textContent).not.toMatch(/unavailable/i);
  });

  it('NEGATIVE: junk in the block breaks nothing', async () => {
    tierNow = () => ({ state: 'ok', names: 'junk' });
    await mount();
    expect(await screen.findByTestId('ltb-row-AAA')).toBeInTheDocument();
    expect(screen.queryByTestId('ltn-AAA')).toBeNull();
  });

  it('NEGATIVE: the undercut subtab asks for no tier boxes and prints no price line', async () => {
    tierNow = () => block('10:06', 101, '10:05');
    await mount('undercut');
    expect(screen.getByTestId('m-uc')).toBeInTheDocument();
    expect(boxGets()).toBe(0);
    expect(screen.queryByTestId('ltn-AAA')).toBeNull();
  });
});

describe('a board answer that was long on its way', () => {
  const never = () => new Promise<void>(() => undefined);

  it('NEGATIVE: asked 10:00, landed 10:40 is dropped; the row prints nothing of it, and the next board read brings the price', async () => {
    vi.setSystemTime(ms('10:00'));
    let land: () => void = () => undefined;
    held = (n) => (n === 1 ? new Promise<void>((r) => { land = r; }) : undefined);
    tierNow = (n) => (n === 1 ? block('10:00', 101, '09:55') : block('10:41', 103, '10:40'));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=luk&sub=playbook']}><LukBoard /></MemoryRouter>);
    await advance(0);
    vi.setSystemTime(ms('10:40'));
    land();
    expect(await screen.findByTestId('ltb-row-AAA')).toBeInTheDocument();
    expect(screen.getByTestId('luk-board').getAttribute('data-state')).toBe('loaded');
    expect(screen.queryByTestId('ltn-AAA')).toBeNull();
    expect(boards()).toBe(1);
    await advance(61_000);
    expect(row()).toBe('5-minute close at 10:40 ET: $103.00');
    expect([boards(), boxGets()]).toEqual([2, 1]);
  });

  it('NEGATIVE: a re-read asked 10:01, landed 10:40 does not set the clock back: a 10:40 live price is not "Now" at 11:16', async () => {
    vi.setSystemTime(ms('10:00'));
    bus.ready = 1;
    let land: () => void = () => undefined;
    held = (n) => (n === 1 ? undefined : n === 2 ? new Promise<void>((r) => { land = r; }) : never());
    tierNow = (n) => (n === 1 ? block('10:00', 101, '09:55') : block('10:01', 102, '09:55'));
    await mount();
    expect(await screen.findByTestId('ltn-price-AAA')).toHaveTextContent('5-minute close at 09:55 ET: $101.00');
    await advance(61_000);
    expect(boards()).toBe(2);
    vi.setSystemTime(ms('10:40'));
    land();
    await advance(0);
    push(110);
    push(111);
    await advance(1000);
    expect(row()).toBe('Now $111.00 at 10:40 ET · live stream');
    await advance(36 * 60_000);                                  // the row repaints every 30 s
    expect(row()).toBe('Stale, 35 min old · last live price at 10:40 ET: $111.00');
    expect(boxGets()).toBe(1);
    expect(asked().some((u) => u.searchParams.has('part'))).toBe(false);
  });

  it('a prompt answer still reads as before: the stored price, then "Now" on a live change', async () => {
    bus.ready = 1;
    tierNow = () => block('10:06', 101, '10:05');
    held = (n) => (n === 1 ? undefined : never());
    await mount();
    expect(await screen.findByTestId('ltn-price-AAA')).toHaveTextContent('5-minute close at 10:05 ET: $101.00');
    push(110);
    push(111);
    await advance(1000);
    expect(row()).toBe('Now $111.00 at 10:06 ET · live stream');
  });
});
