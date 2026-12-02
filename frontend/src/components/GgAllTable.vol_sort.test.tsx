/* 📊 📋 All strategies — the served THIRD order (2026-12-02). Ajay: "I need the top list by volume here" + "Highest volume
 * traded from open is what I want to be on top". The FE lays rows out by the picked option's served `rank_key` (allow-
 * listed) — it never sorts by volume itself. NEGATIVES: an unknown rank_key → GG's order; a row missing vol_rank → GG's
 * order; no "since 09:30" line when the server sends none; a stored pick still wins over the served default. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GG_ALL_SORT_KEY, GgAllTable } from './GgAllTable';
import { resetGgwList } from '../lib/ggWatchList';

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const HEADS = [{ key: 'rank', label: '#' }, { key: 'symbol', label: 'Ticker' }, { key: 'volume', label: 'Volume' }];
const row = (rank: number, vol: number | null, sym: string, rth: string | null = `${sym} since 09:30`) => ({
  rank, near_rank: rank, vol_rank: vol, tier: 1, symbol: sym, setup: 'kiss_fly', in_watch: true,
  volume_text: `v ${sym}`, rth_volume_text: rth,
});
const opts = (volKey: string) => [
  { key: 'vol', label: 'Highest volume from the open', rank_key: volKey, text: 'served vol line' },
  { key: 'gg', label: "Gajjala's order", rank_key: 'rank', text: 'served gg line' },
  { key: 'near', label: 'Nearest trigger → 9 EMA', rank_key: 'near_rank', text: 'served near line' },
];
const block = (rows: any[], volKey = 'vol_rank') => ({
  title: 't', heads: HEADS, order_text: 'served gg line', watch: { text: 'served divider' }, rows,
  sorts: { default: 'vol', options: opts(volKey), near_text: 'served near line', vol_text: 'served vol line' },
});
const mount = (b: any) => render(<MemoryRouter><GgAllTable block={b} search="" back="/" /></MemoryRouter>);
const order = (c: HTMLElement) => [...c.querySelectorAll('tbody tr')].map((tr) => tr.getAttribute('data-testid'))
  .filter((x) => x && x.startsWith('gg-all-row-')).map((x) => x!.replace('gg-all-row-', '').replace('-kiss_fly', ''));
const ranks = (c: HTMLElement) => [...c.querySelectorAll('td.gg-all-rank')].map((td) => td.textContent);
const ROWS = () => [row(1, 3, 'AAA'), row(2, 1, 'BBB'), row(3, 2, 'CCC')];

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  resetGgwList();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ state: 'owner_only', reason: 'r', title: 't' }) })));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('📊 volume-from-open sort', () => {
  it('the served default lays rows out by vol_rank, shows its rank, its line and the since-09:30 words', () => {
    const { container } = mount(block(ROWS()));
    expect(order(container)).toEqual(['BBB', 'CCC', 'AAA']);
    expect(ranks(container)).toEqual(['1', '2', '3']);
    expect(screen.getByTestId('gg-all-order').textContent).toBe('served vol line');
    expect(screen.getByTestId('gg-all-sort-vol').getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByTestId('gg-all-rthvol-BBB-kiss_fly').textContent).toBe('BBB since 09:30');
    expect(screen.queryByTestId('gg-all-divider')).toBeNull();
    fireEvent.click(screen.getByTestId('gg-all-sort-gg'));
    expect(order(container)).toEqual(['AAA', 'BBB', 'CCC']);
    expect(screen.getByTestId('gg-all-order').textContent).toBe('served gg line');
    expect(window.localStorage.getItem(GG_ALL_SORT_KEY)).toBe('gg');
  });
  it('NEGATIVE: a stored pick still wins over the served default', () => {
    window.localStorage.setItem(GG_ALL_SORT_KEY, 'gg');
    const { container } = mount(block(ROWS()));
    expect(order(container)).toEqual(['AAA', 'BBB', 'CCC']);
  });
  it('NEGATIVE: an unknown served rank_key lays out GG’s order', () => {
    const { container } = mount(block(ROWS(), 'symbol'));
    expect(order(container)).toEqual(['AAA', 'BBB', 'CCC']);
    expect(screen.getByTestId('gg-all-order').textContent).toBe('served gg line');
  });
  it('NEGATIVE: one row without a vol_rank → GG’s order; no since-09:30 line when none is served', () => {
    const rows = [row(1, 2, 'AAA'), row(2, null, 'BBB', null), row(3, 1, 'CCC')];
    const { container } = mount(block(rows));
    expect(order(container)).toEqual(['AAA', 'BBB', 'CCC']);
    expect(screen.queryByTestId('gg-all-rthvol-BBB-kiss_fly')).toBeNull();
  });
});
