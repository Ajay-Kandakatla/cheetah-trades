import { describe, it, expect, vi } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

/* /watchlist page (2026-12-25): GET /watchlist 500'd on a NaN day change, which
   is now served as null. The card must render with the change blank, not 0%. */

const h = vi.hoisted(() => ({ rows: [] as any[], quote: null as any }));
vi.mock('../hooks/useWatchlist', () => ({
  useWatchlist: () => ({ rows: h.rows, loading: false, add: vi.fn(), remove: vi.fn(), refresh: vi.fn() }),
  useQuote: () => h.quote,
}));
vi.mock('../components/TickerLink', () => ({ TickerLink: ({ ticker }: any) => <span>{ticker}</span> }));

import WatchlistPage from './Watchlist';

const row = {
  _id: '1', ticker: 'RCAT', added_at: 1, added_via: 'manual', primary_ticker: null, status: 'ready',
  research: { name: 'Red Cat', last_price: null, market_cap: null, day_change_pct: null, score: null },
  last_refreshed_at: 1,
};
const show = () => render(<MemoryRouter><WatchlistPage /></MemoryRouter>)
  .container.querySelector('.wl-card')?.textContent ?? '';

describe('Watchlist page — null day change', () => {
  it('no live quote: the card renders with no price and no %', () => {
    h.rows = [row]; h.quote = null;
    const text = show();
    expect(text).toContain('RCAT');
    expect(text).toContain('Red Cat');
    expect(text).not.toMatch(/[%$]|NaN/);
  });

  it('a live quote with a null day change: price only, never 0%', () => {
    h.rows = [row]; h.quote = { ticker: 'RCAT', ok: true, last_price: 2.51, day_pct: null };
    const text = show();
    expect(text).toContain('$2.51');
    expect(text).not.toMatch(/%|NaN/);
  });

  it('NEGATIVE a known day change is still shown', () => {
    h.rows = [row]; h.quote = { ticker: 'RCAT', ok: true, last_price: 2.51, day_pct: 4.58 };
    expect(show()).toContain('4.58%');
  });
});
