/* MoneyFlowLeaderboard — a pre-open snapshot with a price of 0 keeps the row's own served change (2026-12-30: "-100.00%"). */
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { MoneyFlowLeaderboard } from './MoneyFlowLeaderboard';

const live = vi.hoisted(() => ({ prices: {} as Record<string, unknown> }));
vi.mock('../hooks/useLivePrices', () => ({ useLivePrices: () => live.prices }));
vi.mock('../lib/marketSession', async (orig) => ({ ...(await orig<typeof import('../lib/marketSession')>()), getMarketSession: () => 'pre' }));

const FLOW = {
  market: { state: 'pre', label: 'Pre-market' }, cached: true, cache_age_sec: 3, as_of: '2026-12-30T08:00:00-05:00',
  totals: { n_up: 1, n_down: 1, n_flat: 0, n_total: 2, total_dollar_volume: 2e9 },
  leaders: { top_inflow: [{ ticker: 'AAA', change_pct: 2.5, dollar_volume: 5e6 }], top_outflow: [{ ticker: 'BBB', change_pct: -1.25, dollar_volume: 4e6 }] },
};
const pcts = () => [...render(<MemoryRouter><MoneyFlowLeaderboard flow={FLOW as any} /></MemoryRouter>).container
  .querySelectorAll('.mfl__pct')].map((e) => e.textContent);
const zero = { price: 0, change_pct: -100, volume: 0, last_trade_price: 0, prev_day_close: 10 };
afterEach(cleanup);

it('NEGATIVE: zero prices → both columns print the served change, never -100.00%', () => {
  live.prices = { AAA: zero, BBB: zero };
  expect(pcts()).toEqual(['+2.50%', '-1.25%']);
});

it('a real pre-market trade still overrides it', () => {
  live.prices = { AAA: { ...zero, last_trade_price: 11 }, BBB: { ...zero, last_trade_price: 9.5 } };
  expect(pcts()).toEqual(['+10.00%', '-5.00%']);
});
