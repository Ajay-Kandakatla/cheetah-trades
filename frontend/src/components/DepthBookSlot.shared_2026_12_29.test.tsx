/* 📖 the book in the shared ⤢ (2026-12-29, spec shared-expand rev 2 §3.9, §6.2 B), as SHIPPED: DEPTH_RELEASE_ON is off.
 * Every unavailable state prints its served words (read from backend/orderflow/depth.py), no price, no NBBO; a withheld
 * book says when it was last live; the source is named only for the real IBKR feed. NEGATIVES: no request to the release
 * route ever; the subscribe body is today's; with one argument a 404 still removes the slot (Gajjala unchanged). */
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { resetGgFold } from '../lib/ggFold';
import { DEPTH_RELEASE_ON, DEPTH_UI, parseDepthBook } from '../lib/depthBook';
import type { DepthPhase } from '../hooks/useDepthBook';
import { DepthBookPanel, useDepthBookSlot } from './DepthBookSlot';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const STATES = ['waiting', 'connecting', 'not_connected', 'upstream_down', 'no_subscription', 'ib_limit', 'unknown_symbol', 'halted',
  'pacing', 'client_id', 'competing', 'evicted', 'not_subscribed', 'service_down', 'error'];
const words: Record<string, string> = {};
beforeAll(async () => {
  const py = await readSource('../backend/orderflow/depth.py');
  const names = Object.fromEntries([...py.matchAll(/^(STATE_\w+) = "(\w+)"$/gm)].map((m) => [m[1], m[2]]));
  const block = /^WORDS: Dict\[str, str\] = \{\n([\s\S]*?)^\}/m.exec(py)![1];
  for (const m of block.matchAll(/^ {4}(STATE_\w+): "([^"]+)",$/gm)) words[names[m[1]]] = m[2];
  words.evicted = /return f"(depth limit reached [^"]+)"/.exec(py)![1].replace('{n}', '3');
});

/** The answer book_payload serves when the book is not live: no level, no agg, no venue — and, here, a best bid / ask
 *  that must never be printed. */
const withheld = (state: string, over: Record<string, unknown> = {}) => ({
  symbol: 'AAPL', state, text: words[state], provider: 'ibkr', fake: false, banner: null, seq: 3, as_of_et: null,
  stale_as_of_et: '10:31:02 ET', bids: [], asks: [], best_bid: 111.11, best_ask: 222.22, mid: 166.665, spread: 111.11,
  spread_pct: 1, crossed: false, agg: null, book_lean: null, col_seq: 0, venues_seen: [], venues_note: null,
  sanity_note: null, ib_text: null, honesty: 'served honesty', coverage: 'served coverage', ...over,
});
const live = (over: Record<string, unknown> = {}) => withheld('ok', {
  text: null, as_of_et: '10:31:05 ET', stale_as_of_et: null, best_bid: 100, best_ask: 100.02, mid: 100.01, spread: 0.02,
  bids: [{ price: 100, size: 300, cum: 300, venues: [] }], asks: [{ price: 100.02, size: 200, cum: 200, venues: [] }],
  venues_seen: ['NSDQ'], ...over,
});

const panel = (raw: Record<string, unknown> | null, phase: DepthPhase = 'live') => render(
  <DepthBookPanel sym="AAPL" book={raw ? parseDepthBook(raw) : null} notice={null} phase={phase} last={null} heatOn
                  onHeat={() => {}} onClose={() => {}} />,
);

beforeEach(() => { resetGgFold(); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('no data / stale / gateway down: words, never prices', () => {
  it('the served words were really read', () => {
    expect(Object.keys(words).sort()).toEqual([...STATES].sort());
    expect(words.not_connected).toContain('IB Gateway');
    expect(words.evicted).toBe('depth limit reached (3 symbols) — oldest dropped');
  });

  it.each(STATES)('%s prints its served words and the not-live time, NO price row and no NBBO', (state) => {
    const { container } = panel(withheld(state));
    expect(screen.getByTestId('depth-text').textContent).toBe(words[state]);
    expect(screen.getByTestId('depth-stale').textContent).toBe('Last book 10:31:02 ET, not live');
    expect(screen.getByTestId('depth-fold').contains(screen.getByTestId('depth-stale'))).toBe(false);
    expect(container.querySelector('.depth-row')).toBeNull();
    expect(screen.queryByTestId('depth-ladder')).toBeNull();
    expect(screen.queryByTestId('depth-asof')).toBeNull();
    expect(container.textContent).not.toMatch(/111\.11|222\.22|166\.6|NBBO/i);
  });

  it('NEGATIVE: never booked, junk stamp, or a live book → no "not live" line', () => {
    for (const s of [null, '', 'soon', '2026-12-29T10:31:02', 41462, '10:31 ET', { a: 1 }]) {
      const r = panel(withheld('not_connected', { stale_as_of_et: s }));
      expect(screen.queryByTestId('depth-stale'), String(s)).toBeNull();
      expect(r.container.textContent).not.toContain('not live');
      r.unmount();
    }
    panel(live({ stale_as_of_et: '10:31:02 ET' }));
    expect(screen.queryByTestId('depth-stale')).toBeNull();
    expect(screen.getByTestId('depth-asof').textContent).toBe('10:31:05 ET');
  });
});

describe('the source line', () => {
  it('the real IBKR feed: source, time, prices and sizes', () => {
    const { container } = panel(live());
    expect(screen.getByTestId('depth-source').textContent).toBe('Source: IBKR depth');
    expect(container.querySelectorAll('.depth-row')).toHaveLength(2);
    expect(container.textContent).toContain('100.02');
    expect(container.textContent).toContain('300');
  });
  it('NEGATIVE: the fake feed is never labelled IBKR and keeps its banner; unknown / missing provider prints no source', () => {
    for (const over of [{ provider: 'fake', fake: true, banner: 'FAKE FEED' }, { provider: 'ibkr', fake: true, banner: 'FAKE FEED' }]) {
      const r = panel(live(over));
      expect(screen.queryByTestId('depth-source')).toBeNull();
      expect(screen.getByTestId('depth-banner').textContent).toBe('FAKE FEED');
      expect(r.container.textContent).not.toContain(DEPTH_UI.sourceIbkr);
      r.unmount();
    }
    for (const provider of [null, 'nbbo', 7]) {
      const r = panel(live({ provider }));
      expect(screen.queryByTestId('depth-source')).toBeNull();
      r.unmount();
    }
  });
});

describe('2026-12-30: the levels received beside the source', () => {
  const lv = (n: number, base: number, dir: 1 | -1) => Array.from({ length: n }, (_, i) =>
    ({ price: +(base + dir * i * 0.01).toFixed(2), size: 100, cum: (i + 1) * 100, venues: [] }));
  it('3 bid · 2 ask levels right after the source, no amber line', () => {
    panel(live({ bids: lv(3, 100, -1), asks: lv(2, 100.02, 1) }));
    expect(screen.getByTestId('depth-levels').textContent).toBe('3 bid · 2 ask levels');
    expect(screen.getByTestId('depth-source').nextElementSibling).toBe(screen.getByTestId('depth-levels'));
    expect(screen.queryByTestId('depth-thin')).toBeNull();
  });
  it('counts what was received, not the rows the ladder draws', () => {
    panel(live({ bids: lv(30, 100, -1), asks: lv(25, 100.02, 1) }));
    expect(screen.getByTestId('depth-levels').textContent).toBe('30 bid · 25 ask levels');
  });
  it('one level (or none) on EITHER side → the amber line, outside the fold; never a "closed" claim', () => {
    for (const [b, a] of [[1, 1], [1, 5], [5, 1], [0, 4]]) {
      const r = panel(live({ bids: lv(b, 100, -1), asks: lv(a, 100.02, 1) }));
      const thin = screen.getByTestId('depth-thin');
      expect(thin.textContent).toBe('one level a side, not full depth');
      expect(thin.className).toBe('depth-warn');
      expect(screen.getByTestId('depth-fold').contains(thin)).toBe(false);
      expect(r.container.textContent).not.toMatch(/closed/i);
      r.unmount();
    }
  });
  it('NEGATIVE: no level at all → neither line (the served reason speaks)', () => {
    panel(withheld('not_connected'));
    expect(screen.queryByTestId('depth-levels')).toBeNull();
    expect(screen.queryByTestId('depth-thin')).toBeNull();
  });
});

class FakeES {
  static all: FakeES[] = [];
  closed = false; readyState = 0; onerror: null | (() => void) = null;
  constructor(public url: string) { FakeES.all.push(this); }
  addEventListener() {} removeEventListener() {}
  close() { this.closed = true; }
}

function Host({ sym, open = true, shared }: { sym: string; open?: boolean; shared: boolean }) {
  const { slotOf } = shared ? useDepthBookSlot(true, { release: true }) : useDepthBookSlot(true);
  const sl = open ? slotOf(sym, 100.01) : undefined;
  return <div data-testid="host">{sl?.button}{sl?.panel}</div>;
}

describe('the slot as shipped (the release route is not built)', () => {
  let status = 200;
  let fetchMock: ReturnType<typeof vi.fn>;
  const urls = () => fetchMock.mock.calls.map((c) => String(c[0]));
  const flush = () => act(async () => { for (let i = 0; i < 30; i += 1) await Promise.resolve(); });
  const tap = async (sym = 'AAPL') => { await act(async () => { fireEvent.click(screen.getByTestId(`depth-btn-${sym}`)); }); await flush(); };

  beforeEach(() => {
    vi.useFakeTimers();
    FakeES.all = []; status = 200;
    fetchMock = vi.fn(async (url: string) => ({
      ok: status === 200, status,
      json: async () => (String(url).includes('/history') ? { step_s: 15, cols: [] } : { ok: true, symbol: 'AAPL', evicted: null, notice: null, book: live() }),
    }));
    vi.stubGlobal('fetch', fetchMock);
    vi.stubGlobal('EventSource', FakeES);
  });

  it('DEPTH_RELEASE_ON is off', () => { expect(DEPTH_RELEASE_ON).toBe(false); });

  it('nothing is asked until 📖 is tapped', async () => {
    render(<Host sym="AAPL" shared />);
    await flush();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(FakeES.all).toHaveLength(0);
  });

  it.each([true, false])("NEGATIVE (shared %s): close, symbol change, view close, unmount → no release request; the subscribe body is today's", async (shared) => {
    const r = render(<Host sym="AAPL" shared={shared} />);
    await tap(); await tap();
    await tap(); r.rerender(<Host sym="MSFT" shared={shared} />); await flush();
    await tap('MSFT'); r.rerender(<Host sym="MSFT" open={false} shared={shared} />); await flush();
    r.rerender(<Host sym="MSFT" shared={shared} />); await flush();
    await tap('MSFT'); r.unmount(); await flush();
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
    expect(urls().filter((u) => u.includes('/release'))).toEqual([]);
    const subs = fetchMock.mock.calls.filter((c) => String(c[0]).includes('/subscribe'));
    expect(subs).toHaveLength(4);
    for (const s of subs) expect((s[1] as RequestInit).body).toBe('{"ref_price":100.01}');
    expect(fetchMock.mock.calls.every((c) => /\/(subscribe|history)/.test(String(c[0])))).toBe(true);
    expect(FakeES.all).toHaveLength(4);
    expect(FakeES.all.every((e) => e.closed)).toBe(true);
  });

  it('shared ⤢, a 404: owner only in words, no price, and nothing more is ever asked', async () => {
    status = 404;
    const { container } = render(<Host sym="AAPL" shared />);
    await tap();
    expect(screen.getByTestId('depth-link').textContent).toBe('The order book is shown to the account owner only.');
    expect(container.querySelector('.depth-row')).toBeNull();
    await tap(); expect(screen.queryByTestId('depth-panel-AAPL')).toBeNull();
    await tap();
    expect(screen.getByTestId('depth-link').textContent).toBe(DEPTH_UI.ownerOnly);
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
    expect(urls()).toHaveLength(1);
    expect(FakeES.all).toHaveLength(0);
  });

  it("NEGATIVE: Gajjala's ⤢ (one argument) on a 404 → the slot goes and prints nothing, as before", async () => {
    status = 404;
    render(<Host sym="AAPL" shared={false} />);
    await tap();
    expect(screen.getByTestId('host').innerHTML).toBe('');
    expect(urls()).toHaveLength(1);
  });
});
