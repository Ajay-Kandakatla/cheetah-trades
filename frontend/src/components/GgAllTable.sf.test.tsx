/* 🎓 📋 All-strategies rows carry the Stock Fessor tag (2026-12-13, stockfessor spec rev 5 §3.8, WP-7) — Q9 "Everywhere".
 * The chip sits in the ticker cell right after the 📌/🎪 GgTraderChip (gg-sf-all-{SYM}-{setup}). Hand-made rows shaped like
 * all_table.block (the GgAllTable.test.tsx shape). NEGATIVES: no key / junk → no chip and the same DOM; the chip only ADDS
 * its span; a tag never moves a row (served order kept); no sort / rank / filter code in the table reads sf_; no "bounce". */
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgAllTable } from './GgAllTable';
import { _resetGgLiteCache } from './GgEntryTape';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const HEADS = [
  { key: 'rank', label: 'served #' }, { key: 'symbol', label: 'served Ticker' }, { key: 'spark', label: 'served Tape' },
  { key: 'category', label: 'served Category' }, { key: 'price', label: 'served Price' },
];
const T0 = Date.UTC(2026, 11, 11, 14, 35);
const spark = (sym: string, setup: string) => ({
  id: `${sym}|${setup}`, ticker: sym, tf: 'served tf', lite: true,
  bars: [0, 1, 2].map((i) => ({ t: T0 + i * 300_000, c: 1 + i / 10, s: 'rth' })),
  n_bars: 3, rules: [], title: `served spark ${sym}`, tone: 'up' as const, note: null, aria: `served aria ${sym}`,
  as_of: '2026-12-11T10:00:00-05:00',
});
const row = (rank: number, sym: string, setup: string, over: Record<string, unknown> = {}) => ({
  rank, tier: 0, tier_key: 't0', tier_label: 'served tier', symbol: sym, setup,
  category_text: `served category ${sym}`, state: 'forming', state_word: 'served word',
  href: `/chart-maps?tab=gajjala&sub=${setup}&focus=${sym}`, card_href: null,
  price: 1.23, price_text: `served px ${sym}`, change_text: null, volume_text: null, rvol_text: null, float_text: null,
  plan_text: null, dist_text: null, entry_plan: false, in_watch: true, vol_dried: null,
  broker_text: null, trader_text: 'served trader', promo_text: 'served promo', new_mark: null,
  spark: spark(sym, setup), ...over,
});
const block = (rows: any[]) => ({
  title: 'served title', heads: HEADS, order_text: 'served order line', watch: null,
  rows, n: rows.length, more_n: null, more_text: null, faults_n: 0, fault_text: null,
  empty_text: null, honesty: 'served honesty', tape_head: 'served tape head',
});
const ROWS = (tag: Record<string, unknown> = {}) => [
  row(1, 'YSXT', 'reversal_squeeze', tag), row(2, 'AXG', 'bull_flag'), row(3, 'LAES', 'reversal_squeeze'),
];
const mount = (b: any) => render(
  <MemoryRouter><GgAllTable block={b} search="?tab=gajjala" back="/chart-maps?tab=gajjala" /></MemoryRouter>).container;
const order = (c: HTMLElement) => [...c.querySelectorAll('tbody tr')]
  .map((tr) => tr.getAttribute('data-testid')).filter((x) => x && x.startsWith('gg-all-row-'));

class FakeIO { observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } }
beforeEach(() => {
  _resetGgLiteCache();
  vi.stubGlobal('IntersectionObserver', FakeIO);
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({}) })));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('🎓 📋 row chip', () => {
  it('the served text + title, right after the 📌/🎪 chips in the ticker cell', () => {
    mount(block(ROWS({ sf_text: 'served-sf', sf_title: 'served-sf-title' })));
    const chip = screen.getByTestId('gg-sf-all-YSXT-reversal_squeeze');
    expect(chip.textContent).toBe('served-sf');
    expect(chip.getAttribute('title')).toBe('served-sf-title');
    expect(screen.getByTestId('gg-promo-all-YSXT-reversal_squeeze').nextElementSibling).toBe(chip);
    expect(chip.closest('td')!.classList.contains('gg-all-sym')).toBe(true);
    expect(screen.queryByTestId('gg-sf-all-AXG-bull_flag')).toBeNull();
    expect(screen.queryByTestId('gg-sf-all-LAES-reversal_squeeze')).toBeNull();
  });
  it('NEGATIVE: a tag never moves a row — the served order is kept', () => {
    const a = order(mount(block(ROWS())));
    cleanup();
    const b = order(mount(block(ROWS({ sf_text: 'served-sf' }))));
    expect(b).toEqual(a);
    expect(a.length).toBe(3);
  });
  it('NEGATIVE: no key / null / "" / number / object → no chip, byte-identical DOM', () => {
    const base = mount(block(ROWS())).innerHTML;
    cleanup();
    expect(base).not.toContain('gg-sf');
    for (const v of [null, '', ' ', 12, { x: 1 }]) {
      const html = mount(block(ROWS({ sf_text: v, sf_title: 'served-sf-title' }))).innerHTML;
      cleanup();
      expect(html).toBe(base);
    }
  });
  it('the chip only ADDS its span: removing it gives back the untagged DOM', () => {
    const base = mount(block(ROWS())).innerHTML;
    cleanup();
    const c = mount(block(ROWS({ sf_text: 'served-sf' })));
    c.querySelector('[data-testid="gg-sf-all-YSXT-reversal_squeeze"]')!.remove();
    expect(c.innerHTML).toBe(base);
  });
  it('NEGATIVE: the table source reads sf_ nowhere (no sort / rank / filter key) and never says "bounce"', async () => {
    const src = await readSource('src/components/GgAllTable.tsx');
    expect(src).not.toMatch(/sf_(text|title)/);
    expect(src.toLowerCase()).not.toContain('bounce');
    expect((src.match(/<GgSfChip /g) ?? []).length).toBe(1);
  });
});
