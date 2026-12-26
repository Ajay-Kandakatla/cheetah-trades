import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

/* WatchlistRail mobile behaviour (Ajay 2026-06-16). On phones the collapsed
   fixed edge tab sat ON TOP of dense page content (it clipped the breakouts
   verdict pills and walled off the far-right columns), so it's hidden there and
   opened from the NavBar's action bar via the railBus event instead. Desktop
   keeps its draggable edge tab. Viewport is faked through window.matchMedia. */

// 2026-12-06 BUG 1: rows + quote are switchable per test (default: no rows,
// no quote — the original mobile tests are unchanged).
const h = vi.hoisted(() => ({ rows: [] as any[], quote: undefined as any }));
vi.mock('../hooks/useWatchlist', () => ({
  useWatchlist: () => ({ rows: h.rows, add: vi.fn(), remove: vi.fn() }),
}));
vi.mock('../hooks/useLiveQuote', () => ({ useLiveQuote: () => h.quote }));
vi.mock('./TickerLink', () => ({
  TickerLink: ({ children }: any) => <span>{children}</span>,
}));

import { WatchlistRail } from './WatchlistRail';
import { openRail } from '../lib/railBus';

function setViewport(isMobile: boolean) {
  window.matchMedia = vi.fn().mockImplementation((q: string) => ({
    matches: isMobile, media: q, onchange: null,
    addEventListener: vi.fn(), removeEventListener: vi.fn(),
    addListener: vi.fn(), removeListener: vi.fn(), dispatchEvent: vi.fn(),
  }));
}

const renderRail = () => render(<MemoryRouter><WatchlistRail /></MemoryRouter>);

// jsdom here ships a localStorage object with no methods (the rail tolerates it
// via try/catch); install a working in-memory one so the open-state preference
// is honoured in tests.
const lsStore = new Map<string, string>();
beforeEach(() => {
  h.rows = [];
  h.quote = undefined;
  lsStore.clear();
  Object.defineProperty(window, 'localStorage', {
    configurable: true,
    value: {
      getItem: (k: string) => lsStore.get(k) ?? null,
      setItem: (k: string, v: string) => { lsStore.set(k, String(v)); },
      removeItem: (k: string) => { lsStore.delete(k); },
      clear: () => lsStore.clear(),
    },
  });
});
afterEach(() => {
  // @ts-expect-error — reset the matchMedia fake between tests
  delete window.matchMedia;
});

describe('WatchlistRail — mobile hide + event open', () => {
  it('does NOT render the collapsed edge tab on mobile (it overlapped the table)', () => {
    setViewport(true);
    renderRail();
    // collapsed by default on phones → no fixed edge tab to overlap content
    expect(screen.queryByRole('button', { name: 'Open watchlist' })).toBeNull();
    // and the drawer itself isn't mounted yet
    expect(screen.queryByPlaceholderText('+ add ticker')).toBeNull();
  });

  it('opens the drawer when the NavBar fires the railBus open event', () => {
    setViewport(true);
    renderRail();
    act(() => openRail('watchlist'));
    // drawer is now open: the add-ticker form + hide control are present
    expect(screen.getByPlaceholderText('+ add ticker')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Hide watchlist' })).toBeInTheDocument();
  });

  it('ignores an open event aimed at the other rail (portfolio)', () => {
    setViewport(true);
    renderRail();
    act(() => openRail('portfolio'));
    expect(screen.queryByPlaceholderText('+ add ticker')).toBeNull();
  });

  it('still shows the draggable edge tab on desktop when collapsed', () => {
    localStorage.setItem('wl_rail_open', '0');   // explicitly collapsed
    setViewport(false);
    renderRail();
    expect(screen.getByRole('button', { name: 'Open watchlist' })).toBeInTheDocument();
  });
});

/* BUG 1 (2026-12-06, "fix those bugs.."): overnight the quote path served
   last_price 0 and the rail printed "$0.00 ▼ 100%". A price that is not finite
   and > 0 shows "—" and no day %. */
describe('WatchlistRail Row — never prints $0.00', () => {
  const openDesktop = () => {
    localStorage.setItem('wl_rail_open', '1');
    setViewport(false);
    h.rows = [{ ticker: 'MU', research: { name: 'Micron' } }];
    return renderRail();
  };

  it('shows a real price and its day %', () => {
    h.quote = { symbol: 'MU', ok: true, last_price: 716.3, day_pct: -1.48 };
    const { container } = openDesktop();
    expect(container.textContent).toContain('$716.30');
    expect(container.textContent).toContain('1.48%');
  });

  // 2026-12-25: the API now serves research.day_change_pct null for an unknown
  // day change; the row must stay blank there, never "0.00%".
  it('NEGATIVE a null day change (row and quote) shows the price with no %', () => {
    h.quote = { symbol: 'RCAT', ok: true, last_price: 2.51, day_pct: null };
    localStorage.setItem('wl_rail_open', '1');
    setViewport(false);
    h.rows = [{ ticker: 'RCAT', research: { name: 'Red Cat', day_change_pct: null } }];
    const { container } = renderRail();
    expect(container.textContent).toContain('$2.51');
    expect(container.textContent).not.toMatch(/[▲▼%]/);
  });

  it.each([
    ['last_price 0', { symbol: 'MU', ok: true, last_price: 0, day_pct: -100 }],
    ['negative', { symbol: 'MU', ok: true, last_price: -2, day_pct: 3 }],
    ['NaN', { symbol: 'MU', ok: true, last_price: Number.NaN, day_pct: 3 }],
    ['null price', { symbol: 'MU', ok: false, last_price: null, day_pct: 3 }],
  ])('NEGATIVE %s → "—" and no % line', (_l, q) => {
    h.quote = q;
    const { container } = openDesktop();
    expect(container.textContent).toContain('MU');
    expect(container.textContent).toContain('—');
    expect(container.textContent).not.toContain('$0.00');
    expect(container.textContent).not.toMatch(/[▲▼]/);
    expect(container.textContent).not.toContain('%');
  });
});
