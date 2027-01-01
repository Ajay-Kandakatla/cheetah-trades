import { describe, expect, it } from 'vitest';
import { atFullLabel, parseAtMap, type AtState } from './analystTargets';
import type { OuterChip } from './cardLadder';

/* 🔭 The badge payload is shaped, never computed (2026-12-27, spec §3.5 / §3.6). NEGATIVES: malformed payloads and
 * blocks, a tone the server must never send, and a source guard: no math on a served number, no banned word. */

const block = (over: Record<string, unknown> = {}) => ({
  state: 'ok', tone: 'muted', text: '🔭 Analyst: Bullish · PT $16.68 · 69.3% below', compact: '🔭 Analyst: Bullish · 69.3% below',
  title: 'Price: 12-24 close', band: 'below_60_80', discount_pct: 69.3,
  as_of: { price: '2026-12-24', copy: '2026-12-25', single_firm_action: '2026-10-05', rating: '2026-12' }, ...over,
});

async function src(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  return (mod?.default || mod).readFileSync(`${(globalThis as any).process.cwd()}/src/${rel}`, 'utf8');
}
const FILES = ['lib/analystTargets.ts', 'hooks/useAnalystTargets.ts', 'components/AnalystTargetChip.tsx', 'styles/analystTargetChip.css'];

describe('parseAtMap', () => {
  it('hands every served value through unchanged, keyed by uppercase ticker', () => {
    expect(parseAtMap({ items: { onds: block() }, n: 1, max_symbols: 200, price_basis: 'stored_close' })).toEqual({ ONDS: block() });
  });

  it('keeps every served state, no_data included', () => {
    for (const state of ['ok', 'unverified', 'scale_unverified', 'quarantined', 'fetch_failed', 'no_target', 'no_copy', 'no_price', 'no_data'] satisfies AtState[]) {
      expect(parseAtMap({ items: { A: block({ state }) } }).A.state).toBe(state);
    }
  });

  it('NEGATIVE: missing band, number and dates read null, never 0 or today', () => {
    const b = parseAtMap({ items: { A: block({ band: null, discount_pct: null, as_of: undefined }) } }).A;
    expect(b.band).toBeNull();
    expect(b.discount_pct).toBeNull();
    expect(b.as_of).toEqual({ price: null, copy: null, single_firm_action: null, rating: null });
    expect(parseAtMap({ items: { A: block({ discount_pct: NaN }) } }).A.discount_pct).toBeNull();
    expect(parseAtMap({ items: { A: block({ discount_pct: '69.3' }) } }).A.discount_pct).toBeNull();
  });

  it('NEGATIVE: a payload with only the old as_of.action reads null; the old key is not copied over', () => {
    const { as_of } = parseAtMap({ items: { A: block({ as_of: { price: '2026-12-24', copy: '2026-12-25', action: '2026-10-05', rating: '2026-12' } }) } }).A;
    expect(as_of).toEqual({ price: '2026-12-24', copy: '2026-12-25', single_firm_action: null, rating: '2026-12' });
    expect(as_of).not.toHaveProperty('action');
  });

  it('NEGATIVE: a good or unknown tone reads muted; only warn is warn', () => {
    for (const tone of ['good', 'green', undefined, 3]) expect(parseAtMap({ items: { A: block({ tone }) } }).A.tone).toBe('muted');
    expect(parseAtMap({ items: { A: block({ tone: 'warn' }) } }).A.tone).toBe('warn');
  });

  it('NEGATIVE: a malformed payload → {}', () => {
    for (const j of [null, undefined, 'x', 3, [], {}, { items: null }, { items: [] }, { items: 'x' }]) expect(parseAtMap(j)).toEqual({});
  });

  it('NEGATIVE: a malformed block is dropped alone, its neighbour stays', () => {
    const bad = [null, [], 'x', block({ text: '' }), block({ text: 5 }), block({ compact: ' ' }), block({ compact: undefined }),
      block({ title: null }), block({ state: undefined })];
    for (const b of bad) expect(Object.keys(parseAtMap({ items: { BAD: b, ONDS: block() } }))).toEqual(['ONDS']);
  });
});

describe('atFullLabel', () => {
  const b = (title: string) => parseAtMap({ items: { A: block({ title }) } }).A;
  it('puts the full served text first, once', () => {
    expect(atFullLabel(b('Price: 12-24 close'))).toBe('🔭 Analyst: Bullish · PT $16.68 · 69.3% below\nPrice: 12-24 close');
    const lead = '🔭 Analyst: Bullish · PT $16.68 · 69.3% below. Price: 12-24 close';
    expect(atFullLabel(b(lead))).toBe(lead);
    expect(atFullLabel(b(''))).toBe('🔭 Analyst: Bullish · PT $16.68 · 69.3% below');
  });
});

describe('source guards', () => {
  it("OuterChip carries 'analyst'", () => {
    const c: OuterChip = 'analyst';
    expect(c).toBe('analyst');
  });

  it('NEGATIVE: no math on a served number, no POST, no refresh route, no banned word in the badge files', async () => {
    for (const f of FILES) {
      const t = await src(f);
      const code = t.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|\s)\/\/[^\n]*/g, '$1');
      expect(code, f).not.toMatch(/toFixed|Math\.(round|floor|ceil)|parseFloat/);
      expect(code, f).not.toMatch(/(discount_pct|price|mean|ratio)\s*[-+*/]\s*[\w(]/);
      expect(code, f).not.toMatch(/POST|\/sepa\/analyst\/|AnalystPulseModal|setInterval/);
      expect(t, f).not.toMatch(/intrinsic|fair value|undervalued|\bcheap\b|bargain|\bA\+|bounce|will reach|\blikely\b|hit rate/i);
    }
  });

  it('NEGATIVE: the chip CSS wraps and never cuts', async () => {
    const css = (await src('styles/analystTargetChip.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    expect(css).toMatch(/white-space: normal; overflow-wrap: normal/);
    expect(css).toMatch(/\.at-chip--cell \{ display: block; max-width: 11rem;\s+margin-top: 2px; \}/);
    expect(css).not.toMatch(/ellipsis|nowrap|overflow: hidden/);
  });
});
