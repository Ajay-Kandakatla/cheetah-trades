/* EmaPairLine: two numbers as text, for a chart that keeps its own lines (2026-12-28, spec ema-overlay addendum 2 §3.3). */
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { EmaPairLine } from './EmaPairLine';
import type { EmaPair } from '../lib/emaNumbers';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const P: EmaPair = { frame: 'Weekly', ema9: 66.961, ema21: 63.04, asOf: '103 completed weeks through 12-24', why: null };
const text = (pair: EmaPair, drawn?: boolean) => {
  cleanup();
  render(<EmaPairLine pair={pair} symbol="EXEL" drawn={drawn} />);
  return screen.getByTestId('cw-ema-pair-EXEL').textContent;
};
afterEach(cleanup);

describe('the words', () => {
  it('frame, both numbers, as-of, and that no line is drawn', () => {
    expect(text(P)).toBe('Weekly EMA 9 66.96 · Weekly EMA 21 63.04 · 103 completed weeks through 12-24 · number only, no line');
  });
  it('one missing: the reason stands beside it', () => {
    expect(text({ frame: 'Monthly', ema9: 157.1, ema21: null, asOf: '13 completed months through 11-30', why: 'needs 21 unbroken completed months, 13 on file' }))
      .toBe('Monthly EMA 9 157.10 · Monthly EMA 21 unavailable: needs 21 unbroken completed months, 13 on file · 13 completed months through 11-30 · number only, no line');
  });
  it('NEGATIVE: both missing: no as-of, no "number only", and no "NaN" from a broken value', () => {
    expect(text({ ...P, ema9: null, ema21: NaN, why: 'not served' })).toBe('Weekly EMA 9 unavailable · Weekly EMA 21 unavailable: not served');
  });
  it('a chart that draws the two lines itself never says "no line"', () => {
    expect(text(P, true)).toBe('Weekly EMA 9 66.96 · Weekly EMA 21 63.04 · 103 completed weeks through 12-24');
  });
});

describe('the look', () => {
  it('plain text: no control, swatch, drawing or inline style, and an id the closed notes do not hide', () => {
    text(P);
    const p = screen.getByTestId('cw-ema-pair-EXEL');
    expect([p.tagName, p.className, p.children.length, p.getAttribute('style')]).toEqual(['P', 'cw-ema-pair', 0, null]);
    expect(p.dataset.testid).not.toMatch(/-(legend|role)$/);
  });
  it('wraps on a phone: no fixed width, no nowrap; the digits line up', async () => {
    const mod: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const css: string = (mod?.default || mod).readFileSync(`${(globalThis as Any).process?.cwd?.() || '.'}/src/styles/commonWatch.css`, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    const rules = [...css.matchAll(/([^{}]*\.cw-ema-pair[^{}]*)\{([^{}]*)\}/g)].map((m) => m[2]).join(' ');
    expect(rules).toContain('font-variant-numeric: tabular-nums');
    expect(rules).not.toMatch(/nowrap|width|display|overflow/);
    expect(css).toMatch(/\.cw-board \{[^}]*overflow-wrap: anywhere/);
  });
});
