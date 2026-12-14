/* 🎓 🅰️ rows carry the Stock Fessor tag (2026-12-13, stockfessor spec rev 5 §3.8, WP-7) — Q9 "Everywhere". The chip sits
 * right after the 🅿️ span (gg-sf-pa-{SYM}); a row without a served sf_text draws today's DOM. NEGATIVES: no key / junk →
 * no chip; the 12-13 🅰️ fixture renders the same DOM with junk keys; the chip only ADDS its span; no "bounce". */
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_past_aplus_2026_12_13.json';

vi.mock('./GgWatchButton', () => ({
  GgWatchButton: ({ symbol }: any) => <button type="button" data-testid={`ggw-card-btn-${symbol}`}>w</button>,
}));

import { GgPastAplusState } from './GgPastAplus';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const renderIn = (el: JSX.Element) => render(<MemoryRouter>{el}</MemoryRouter>);
afterEach(() => cleanup());

const block = (quiet: any[]): any => ({ quiet_summary: 'Q served', quiet_open: true, quiet });
const ROW = (o: Record<string, unknown> = {}) => ({ symbol: 'AXG', href: '/sepa/AXG', text: 'AXG words', ptag_text: 'AXG p words', ...o });
const following = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);

describe('🎓 🅰️ row chip', () => {
  it('the served text + title, right after the 🅿️ span and before ➕ Watch', () => {
    renderIn(<GgPastAplusState block={block([ROW({ sf_text: 'served-sf', sf_title: 'served-sf-title' })])} />);
    const chip = screen.getByTestId('gg-sf-pa-AXG');
    expect(chip.textContent).toBe('served-sf');
    expect(chip.getAttribute('title')).toBe('served-sf-title');
    expect(screen.getByTestId('gg-pa-ptag-AXG').nextElementSibling).toBe(chip);
    expect(chip.nextElementSibling).toBe(screen.getByTestId('ggw-card-btn-AXG'));
  });
  it('no 🅿️ span → the chip still follows the row text', () => {
    renderIn(<GgPastAplusState block={block([ROW({ ptag_text: null, sf_text: 'served-sf' })])} />);
    const chip = screen.getByTestId('gg-sf-pa-AXG');
    expect(following(screen.getByTestId('gg-pa-text-AXG'), chip)).toBe(true);
    expect(screen.queryByTestId('gg-pa-ptag-AXG')).toBeNull();
  });
  it('NEGATIVE: no / null / "" / number / object sf_text → no chip, no empty span, same DOM as no key', () => {
    const base = renderIn(<GgPastAplusState block={block([ROW()])} />).container.innerHTML;
    cleanup();
    expect(base).not.toContain('gg-sf');
    for (const v of [null, '', '  ', 9, { t: 'x' }]) {
      const html = renderIn(<GgPastAplusState block={block([ROW({ sf_text: v, sf_title: 'served-sf-title' })])} />).container.innerHTML;
      cleanup();
      expect(html).toBe(base);
    }
  });
  it('the chip only ADDS its own span: removing it gives back the untagged DOM', () => {
    const base = renderIn(<GgPastAplusState block={block([ROW()])} />).container.innerHTML;
    cleanup();
    const { container } = renderIn(<GgPastAplusState block={block([ROW({ sf_text: 'served-sf' })])} />);
    container.querySelector('[data-testid="gg-sf-pa-AXG"]')!.remove();
    expect(container.innerHTML).toBe(base);
  });
});

describe('🎓 NEGATIVE: the existing 🅰️ fixture (12-13) renders the same DOM', () => {
  it('no served key → no chip; junk keys on every row → byte-identical DOM', () => {
    const pa = clone((fixture as any).past_aplus);
    expect(pa.quiet.length).toBeGreaterThan(0);
    const base = renderIn(<GgPastAplusState block={pa} />).container.innerHTML;
    cleanup();
    expect(base).not.toContain('gg-sf');
    const junk = clone(pa);
    junk.quiet = junk.quiet.map((r: any) => ({ ...r, sf_text: null, sf_title: 'x' }));
    expect(renderIn(<GgPastAplusState block={junk} />).container.innerHTML).toBe(base);
  });
  it('a tagged fixture row shows its chip; every other byte unchanged', () => {
    const pa = clone((fixture as any).past_aplus);
    const base = renderIn(<GgPastAplusState block={pa} />).container.innerHTML;
    cleanup();
    const sym = pa.quiet[0].symbol;
    pa.quiet[0] = { ...pa.quiet[0], sf_text: 'served-sf' };
    const { container } = renderIn(<GgPastAplusState block={pa} />);
    const chip = container.querySelector(`[data-testid="gg-sf-pa-${sym}"]`)!;
    expect(chip.textContent).toBe('served-sf');
    chip.remove();
    expect(container.innerHTML).toBe(base);
  });
  it('NEGATIVE: the page source never says "bounce" and reads sf_ only through GgSfChip', async () => {
    const src = await readSource('src/components/GgPastAplus.tsx');
    expect(src.toLowerCase()).not.toContain('bounce');
    expect(src).not.toMatch(/\.sf_(text|title)/);
  });
});
