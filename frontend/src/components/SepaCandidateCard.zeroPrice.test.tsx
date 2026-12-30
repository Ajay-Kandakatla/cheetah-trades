/* SepaCandidateCard — a pre-open snapshot with a price of 0 draws no live line (2026-12-30: it read "$0.00 ▼ 100.00%"). The
 * stored close stays. Harness: SepaCandidateCard.newsChip. */
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { SepaCandidateCard } from './SepaCandidateCard';

vi.mock('../lib/marketSession', async (orig) => ({ ...(await orig<typeof import('../lib/marketSession')>()), getMarketSession: () => 'pre' }));

class NoopEventSource { close() {} addEventListener() {} removeEventListener() {} onmessage: unknown = null; onerror: unknown = null; }
const ROW = { symbol: 'AAA', name: 'Made up', score: 72, rating: 'B', last_close: 70,
  trend: { passed: 8, checks: {} }, stage: { stage: 2, label: 'Stage 2', dist_200_pct: 10 } };

beforeEach(() => {
  vi.stubGlobal('EventSource', NoopEventSource);
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => null, text: async () => '' }) as unknown as Response));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const mount = (livePrice: unknown) => render(
  <MemoryRouter><SepaCandidateCard row={ROW as any} livePrice={livePrice as any} onSelect={() => {}} /></MemoryRouter>).container;

it('NEGATIVE: every price 0 → the stored close alone, no live line, no 100.00%', () => {
  const c = mount({ price: 0, change_pct: -100, volume: 0, last_trade_price: 0, prev_day_close: 70 });
  expect([...c.querySelectorAll('.sepa-card__price-num')].map((e) => e.textContent)).toEqual(['$70.00']);
  expect(c.querySelector('.sepa-card__price--live')).toBeNull();
  expect(c.textContent).not.toContain('100.00%');
});

it('a real pre-market trade still shows, against the prior close', () => {
  const live = mount({ price: 0, change_pct: -100, volume: 0, last_trade_price: 73.5, prev_day_close: 70 }).querySelector('.sepa-card__price--live')!;
  expect(live.textContent).toContain('$73.50');
  expect(live.textContent).toContain('▲ 5.00%');
});
