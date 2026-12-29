import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { EmaFourReads } from './EmaFourReads';
import { emaCompressionLine, emaNum, emaOrderLine, emaPct, emaShortLine, parseEmaReads, type EmaRead } from '../lib/emaFourReads';

/* The four EMA 9 / 21 / 50 reads (2026-12-28). SYNTHETIC figures only. The page prints the server's figures and the
 * server's words: it computes nothing and decides nothing. NEGATIVES: a word is never re-derived from a rounded figure;
 * an unknown fact prints "unknown", never 0; no verdict word; nothing is drawn for a payload that is not a read. */

const ema = (span: number, more: Record<string, unknown> = {}) => ({
  span, value: 100 - span / 10, diff: span / 10, pct: 1.2345, side: 'above', then: 99, chg_pct: 0.6543, slope: 'rising', ...more,
});
const READ = {
  state: 'ok', reason: null, basis: 'daily', basis_text: 'daily completed bars', as_of: '2026-12-23', bars: 480, lookback: 5,
  close: 100, emas: [ema(9), ema(21), ema(50, { side: 'below', diff: -2.5, pct: -2.4390243, slope: 'falling', chg_pct: -0.31 })],
  order: { text: '9 > 21 > 50', strict: true, spans: [9, 21, 50] },
  compression: { pct: 4.1234, prev_pct: 4.3, back_pct: 5.0111, vs_prev: 'narrowing', vs_back: 'narrowing' },
};
const WEEK = { ...READ, basis: 'weekly', basis_text: 'weekly completed weeks', as_of: '2026-12-18', bars: 96,
  order: { text: '9 = 21 > 50', strict: false, spans: [9, 21, 50] } };
const UNKNOWN = { state: 'unknown', reason: 'a split cliff', basis: 'weekly', basis_text: 'weekly completed weeks', as_of: null,
  bars: 0, lookback: 5, close: null, emas: [], order: null, compression: null };
const mount = (reads: unknown) => render(<EmaFourReads reads={parseEmaReads(reads)} id="t" label="AAA" />);
afterEach(cleanup);

describe('EmaFourReads', () => {
  it('prints the four reads with their figures, on labelled daily completed bars', () => {
    mount({ daily: READ, weekly: WEEK });
    const d = screen.getByTestId('t-daily');
    expect(d).toHaveTextContent('daily completed bars · as of 2026-12-23 · 480 bars · close $100.00');
    expect(screen.getByTestId('t-daily-ema-9')).toHaveTextContent('9$99.10above · +0.90 · +1.23%rising · +0.65%');
    expect(screen.getByTestId('t-daily-ema-50')).toHaveTextContent('below · -2.50 · -2.44%falling · -0.31%');
    expect(d).toHaveTextContent('Slope (5 sessions)');
    expect(screen.getByTestId('t-daily-order')).toHaveTextContent('Order 9 > 21 > 50');
    expect(screen.getByTestId('t-daily-compression')).toHaveTextContent('Compression 4.12% of the close · 1 back 4.30%: narrowing · 5 back 5.01%: narrowing');
  });

  it('the weekly read is its own block with its own label, date and unit', () => {
    mount({ daily: READ, weekly: WEEK });
    const w = screen.getByTestId('t-weekly');
    expect(w).toHaveTextContent('weekly completed weeks · as of 2026-12-18 · 96 bars');
    expect(w).toHaveTextContent('Slope (5 weeks)');
    expect(screen.getByTestId('t-weekly-order')).toHaveTextContent('9 = 21 > 50 (equal values joined by =)');
    expect(screen.getByTestId('t-daily')).not.toHaveTextContent('weekly');
  });

  it('closed by default with one short line, and named for a screen reader', () => {
    mount({ daily: READ, weekly: WEEK });
    const box = screen.getByTestId('t') as HTMLDetailsElement;
    expect(box.open).toBe(false);
    const sum = box.querySelector('summary')!;
    expect(sum.getAttribute('aria-label')).toBe('EMA 9, 21 and 50 reads for AAA');
    expect(sum).toHaveTextContent('9 / 21 / 50 9 > 21 > 50 · width 4.12% narrowing');
  });

  it('NEGATIVE: unknown says unknown with its reason, never a zero', () => {
    mount({ daily: { ...UNKNOWN, basis: 'daily', basis_text: 'daily completed bars' }, weekly: UNKNOWN });
    expect(screen.getByTestId('t-daily-unknown')).toHaveTextContent('Unknown: a split cliff');
    expect(screen.getByTestId('t-weekly-unknown')).toBeInTheDocument();
    expect(screen.getByTestId('t').querySelector('summary')).toHaveTextContent('unknown: a split cliff');
    expect(screen.queryByTestId('t-daily-order')).toBeNull();
    expect(screen.getByTestId('t').textContent).not.toMatch(/\$0\.00|NaN|undefined/);
  });

  it('NEGATIVE: a fact with no figure prints unknown beside the facts that are known', () => {
    const short = { ...READ, emas: [ema(9, { then: null, chg_pct: null, slope: 'unknown' }), ema(21, { value: null, diff: null, pct: null, side: 'unknown', chg_pct: null, slope: 'unknown' })],
      order: null, compression: { pct: 2, prev_pct: null, back_pct: null, vs_prev: 'unknown', vs_back: 'unknown' } };
    mount({ daily: short, weekly: null });
    expect(screen.getByTestId('t-daily-ema-9')).toHaveTextContent('above · +0.90 · +1.23%unknown');
    expect(screen.getByTestId('t-daily-ema-21')).toHaveTextContent('21unknownunknownunknown');
    expect(screen.getByTestId('t-daily-order')).toHaveTextContent('Order unknown');
    expect(screen.getByTestId('t-daily-compression')).toHaveTextContent('2.00% of the close · 1 back unknown · 5 back unknown');
    expect(screen.queryByTestId('t-weekly')).toBeNull();
  });

  it('NEGATIVE: the word is the served one even when the figure rounds the other way; a tiny figure keeps its digits', () => {
    const odd = { ...READ, emas: [ema(9, { pct: 0.0000001, diff: 0.0000001, side: 'above', chg_pct: -0.0000004, slope: 'falling' })],
      compression: { pct: 4.1249, prev_pct: 4.1251, back_pct: 4.1249, vs_prev: 'narrowing', vs_back: 'same' } };
    mount({ daily: odd, weekly: null });
    const row = screen.getByTestId('t-daily-ema-9');
    expect(row).toHaveTextContent('above · +1.0e-7 · +1.0e-7%');
    expect(row).toHaveTextContent('falling · -4.0e-7%');
    expect(row.textContent).not.toMatch(/[+-]0\.00/);
    expect(screen.getByTestId('t-daily-compression')).toHaveTextContent('1 back 4.13%: narrowing · 5 back 4.12%: same');
  });

  it('NEGATIVE: nothing is drawn for a payload that is not a read, and no verdict word is ever printed', () => {
    for (const bad of [null, undefined, {}, { daily: { state: 'ok' } }, { daily: 'x', weekly: 7 }, []]) {
      const { container } = mount(bad);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
    mount({ daily: READ, weekly: WEEK });
    expect(screen.getByTestId('t').textContent).not.toMatch(/bull|bear|buy|sell|signal|strong|weak|breakout|squeeze/i);
    expect(screen.getByTestId('t')).toHaveTextContent('A narrower or wider gap is a measurement, not a direction.');
  });
});

describe('emaFourReads lib', () => {
  it('formats without inventing a zero', () => {
    expect(emaNum(1.005)).toBe('1.00');
    expect(emaNum(0)).toBe('0.00');
    expect(emaNum(0.0004, true)).toBe('+0.00040');
    expect(emaNum(-0.0004, true)).toBe('-0.00040');
    expect(emaNum(null)).toBe('unknown');
    expect(emaPct(-12.345)).toBe('-12.35%');
  });
  it('lines for a read with missing parts', () => {
    const r = parseEmaReads({ daily: READ })!.daily as EmaRead;
    expect(emaOrderLine({ ...r, order: null })).toBe('unknown');
    expect(emaCompressionLine({ ...r, compression: null })).toBe('unknown');
    expect(emaShortLine(null)).toBe('reads not served');
    expect(emaShortLine({ ...r, order: null, compression: null })).toBe('order unknown · width unknown');
  });
});
