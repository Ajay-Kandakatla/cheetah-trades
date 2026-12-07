import { describe, it, expect } from 'vitest';
import { quotePrice, quoteExtTag } from './quoteExt';

/* tsc-safe source read (the GajjalaBoard.legend.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

/* BUG 1 frontend (2026-12-06, "fix those bugs.."): the ★ quote surfaces never
   print $0.00 and tag an extended print by its own session. */

describe('quotePrice — finite and > 0, else null', () => {
  it('passes a real price through (tonight\'s MU last trade)', () => {
    expect(quotePrice({ ok: true, last_price: 716.3 })).toBe(716.3);
  });
  it('passes a sub-cent price through (never rounds to 0)', () => {
    expect(quotePrice({ ok: true, last_price: 0.0042 })).toBe(0.0042);
  });
  it('a quote without an ok field still reads its price', () => {
    expect(quotePrice({ last_price: 12.34 })).toBe(12.34);
  });
  it.each([
    ['zero', { ok: true, last_price: 0 }],
    ['negative zero', { ok: true, last_price: -0 }],
    ['negative', { ok: true, last_price: -1 }],
    ['NaN', { ok: true, last_price: Number.NaN }],
    ['Infinity', { ok: true, last_price: Number.POSITIVE_INFINITY }],
    ['null price', { ok: true, last_price: null }],
    ['undefined price', { ok: true }],
    ['ok:false miss with a price', { ok: false, last_price: 12.34 }],
    ['a string price', { ok: true, last_price: '12.34' as unknown as number }],
  ])('NEGATIVE %s → null', (_label, q) => {
    expect(quotePrice(q)).toBeNull();
  });
  it('NEGATIVE null / undefined quote → null', () => {
    expect(quotePrice(null)).toBeNull();
    expect(quotePrice(undefined)).toBeNull();
  });
});

describe('quoteExtTag — the print\'s own session', () => {
  it('Overnight → 🌙 overnight', () => {
    expect(quoteExtTag({ _extended: true, _ext_type: 'Overnight' })).toBe('🌙 overnight');
  });
  it('PostMarket → after hours', () => {
    expect(quoteExtTag({ _extended: true, _ext_type: 'PostMarket' })).toBe('after hours');
  });
  it('PreMarket → pre-market', () => {
    expect(quoteExtTag({ _extended: true, _ext_type: 'PreMarket' })).toBe('pre-market');
  });
  it('a legacy word saying overnight → 🌙 overnight', () => {
    expect(quoteExtTag({ _extended: true, _ext_type: 'blue_ocean_overnight' })).toBe('🌙 overnight');
  });
  it('an unknown legacy word → after hours (not overnight)', () => {
    expect(quoteExtTag({ _extended: true, _ext_type: 'extended' })).toBe('after hours');
    expect(quoteExtTag({ _extended: true, _ext_type: null })).toBe('after hours');
  });
  it('NEGATIVE an Object.prototype key is not a session word', () => {
    expect(quoteExtTag({ _extended: true, _ext_type: 'toString' })).toBe('after hours');
  });
  it('NEGATIVE _extended false → null even with a session word', () => {
    expect(quoteExtTag({ _extended: false, _ext_type: 'Overnight' })).toBeNull();
  });
  it('NEGATIVE _extended missing / null quote → null', () => {
    expect(quoteExtTag({ _ext_type: 'Overnight' })).toBeNull();
    expect(quoteExtTag(null)).toBeNull();
    expect(quoteExtTag(undefined)).toBeNull();
  });
});

describe('SepaCandidateCard source pin', () => {
  it('no "via StockTwits" / "Blue Ocean" on the live overlay (the source is Massive now)', async () => {
    const src = await readSource('src/components/SepaCandidateCard.tsx');
    expect(src).not.toContain('via StockTwits');
    expect(src).not.toContain('Blue Ocean');
  });
  it('the live tag reads quoteExtTag and the overlay requires quotePrice', async () => {
    const src = await readSource('src/components/SepaCandidateCard.tsx');
    expect(src).toContain('quoteExtTag(liveQuote)');
    expect(src).toContain('quotePrice(liveQuote) != null');
    expect(src).toContain('Extended-hours print (');
    expect(src).toContain('SEPA pillars still use the close.');
  });
});
