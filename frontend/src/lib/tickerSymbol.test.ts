/* The symbol check behind every new ticker link (2026-12-26, ticker links spec §3.1). */
import { describe, expect, it } from 'vitest';
import { isTickerSymbol } from './tickerSymbol';

describe('isTickerSymbol', () => {
  it.each(['F', 'NVDA', 'BRK.B', 'BRK-B', 'QQQ', 'SPY', 'IWM', 'S0', 'GOOGL'])('%s opens', (s) => {
    expect(isTickerSymbol(s)).toBe(true);
  });
  it.each([
    '', ' ', 'nvda', ' NVDA', 'NVDA ', '^VIX', '$SPX', 'SPX', 'NDX', 'VIX', 'RUT', 'DJI', 'O:SPY251219C00500000', 'ES=F', 'QQQ·50',
    'IWM·QQQ', 'tiers', 'A/B', '—', '2026', '.B', '-A', '//evil.example', 'https://evil.example', '../admin', 'A?B', 'A#B', 'A%2FB',
    'AAAAAAAAAAA', 'NVDA\n',
  ])('NEGATIVE: %j stays text', (s) => { expect(isTickerSymbol(s)).toBe(false); });
  it.each([null, undefined, 7, {}, ['NVDA']])('NEGATIVE: %j is not a string', (s) => { expect(isTickerSymbol(s)).toBe(false); });
});
