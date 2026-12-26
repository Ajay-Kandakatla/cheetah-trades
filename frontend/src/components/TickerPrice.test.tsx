import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render } from '@testing-library/react';

/* TickerPrice (BUG 1, 2026-12-06): never prints $0.00; an extended print
   carries its session tag. */

const h = vi.hoisted(() => ({ q: null as any }));
vi.mock('../hooks/useWatchlist', () => ({ useQuote: () => h.q }));

import { TickerPrice } from './TickerPrice';

beforeEach(() => { h.q = null; });

describe('TickerPrice', () => {
  it('shows the price, day % and the 🌙 overnight tag for an Overnight print', () => {
    h.q = { ticker: 'MU', ok: true, last_price: 716.3, day_pct: -1.483,
            as_of: '2026-12-07T03:41:12+00:00', _extended: true, _ext_type: 'Overnight' };
    const { container } = render(<TickerPrice ticker="MU" />);
    expect(container.textContent).toContain('$716.30');
    expect(container.textContent).toContain('1.48%');
    const tag = container.querySelector('.ticker-price__ext');
    expect(tag?.textContent).toBe('🌙 overnight');
    expect(container.querySelector('.ticker-price')?.getAttribute('title'))
      .toBe('As of 2026-12-07T03:41:12+00:00');
  });

  it('a regular quote has no session tag', () => {
    h.q = { ticker: 'MU', ok: true, last_price: 716.3, day_pct: 1, _extended: false };
    const { container } = render(<TickerPrice ticker="MU" />);
    expect(container.textContent).toContain('$716.30');
    expect(container.querySelector('.ticker-price__ext')).toBeNull();
  });

  it('compact shows the price only — no tag, no day %', () => {
    h.q = { ticker: 'MU', ok: true, last_price: 716.3, day_pct: 1, _extended: true, _ext_type: 'Overnight' };
    const { container } = render(<TickerPrice ticker="MU" compact />);
    expect(container.textContent).toBe('$716.30');
    expect(container.querySelector('.ticker-price__ext')).toBeNull();
  });

  it.each([
    ['last_price 0', { ok: true, last_price: 0, day_pct: -100 }],
    ['negative', { ok: true, last_price: -3 }],
    ['NaN', { ok: true, last_price: Number.NaN }],
    ['missing price', { ok: true }],
    ['ok:false miss', { ok: false, last_price: 12 }],
  ])('NEGATIVE %s renders nothing (no "$0.00")', (_l, q) => {
    h.q = { ticker: 'MU', ...q };
    const { container } = render(<TickerPrice ticker="MU" />);
    expect(container.innerHTML).toBe('');
    expect(container.textContent).not.toContain('$0.00');
  });

  // 2026-12-25 (/watchlist 500 on a NaN day change): an unknown day change is
  // null, and null shows the price alone — never "0.00%".
  it.each([['null', null], ['missing', undefined]])(
    'NEGATIVE %s day change shows the price with no %%', (_l, day_pct) => {
      h.q = { ticker: 'RCAT', ok: true, last_price: 2.51, day_pct };
      const { container } = render(<TickerPrice ticker="RCAT" />);
      expect(container.textContent).toBe('$2.51');
      expect(container.querySelector('.ticker-price__day')).toBeNull();
    });

  it('a real flat day still shows 0.00%', () => {
    h.q = { ticker: 'RCAT', ok: true, last_price: 2.51, day_pct: 0 };
    const { container } = render(<TickerPrice ticker="RCAT" />);
    expect(container.textContent).toContain('0.00%');
  });

  it('NEGATIVE no quote yet renders nothing', () => {
    const { container } = render(<TickerPrice ticker="MU" />);
    expect(container.innerHTML).toBe('');
  });
});
