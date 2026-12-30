/* 📊 The volume profile's legend on the shared ⤢ (2026-12-29, spec shared-expand). Ajay 2026-12-29 (relayed): "Volume profile
 * up/down volume must be explicitly bar-estimated, not actual aggressor or institutional flow; show source, lookback window
 * and timeframe". Every value comes off the served block; NEGATIVES: what the block does not carry reads "not served". */
import { describe, expect, it } from 'vitest';
import { EXPAND_NOT_SERVED, expandProfileLegend } from './expandGuide';
import { parseGgwVProfile } from './ggwVProfile';

const readBackend = async (p: string): Promise<string> => {
  const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));      // built at run time: the project has no node types
  return fs.readFileSync(`${(globalThis as any).process.cwd()}/../backend/${p}`, 'utf8');
};

const RAW = {
  rows: [[5, 5.5, 900, 300], [5.5, 6, 200, 600]], poc_i: 0, val_i: 0, vah_i: 1, poc: 5.25, val: 5.25, vah: 5.75, lo: 5, hi: 6,
  buy: 1100, sell: 900, delta: 200, bars: 1432, from_et: '2026-12-28 09:30', to_et: '2026-12-29 10:59', prev_session: '2026-12-28',
  prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '11:00', stale: false, title: 'T',
};
const legend = (o: Record<string, unknown> = {}) => {
  const l = expandProfileLegend(parseGgwVProfile({ ...RAW, ...o })!);
  return { what: l.what, ...Object.fromEntries(l.facts.map((f) => [f.key, f.text])) } as Record<string, string>;
};

describe('expandProfileLegend', () => {
  it('says estimated, from which bars, and what it is not', () => {
    expect(legend().what).toBe('📊 Green / red is up / down volume ESTIMATED from 1-minute bar direction: not aggressor-side trades, not institutional flow.');
  });
  it('prints the block\'s own window, bar size and count, and stamp', () => {
    const l = legend();
    expect(l.window).toBe('Window: 2026-12-28 09:30 to 2026-12-29 10:59 ET');
    expect(l.bars).toBe('Bars behind it: 1-minute (1,432 bars)');
    expect(l.as_of).toBe('As of 11:00');
  });
  it('the block names no price feed, so the source line says so and names none', () => {
    expect(legend().source).toBe("Source: the app's stored profile, price feed not served");
    expect(Object.values(legend()).join(' ')).not.toMatch(/massive|polygon|alpaca|ibkr|yahoo/i);
  });
  it('a missing previous session and a profile that stopped refreshing are said', () => {
    expect(legend({ prev_missing: true }).window).toContain('(today only, no bars stored for the previous session)');
    expect(legend({ stale: true }).as_of).toBe('⚠️ Not refreshed since 11:00');
  });
  it.each([
    ['from_et', { from_et: null }, 'window', 'Window: not served'],
    ['to_et', { to_et: '' }, 'window', 'Window: not served'],
    ['as_of', { as_of: null }, 'as_of', 'As of: not served'],
    ['method', { method: null }, 'bars', 'Bars behind it: not served (1,432 bars)'],
    ['a method this page does not know', { method: 'ticks' }, 'bars', 'Bars behind it: not served (1,432 bars)'],
    ['a prototype name as method', { method: 'constructor' }, 'bars', 'Bars behind it: not served (1,432 bars)'],
  ])('NEGATIVE %s missing → "not served", never a made-up value', (_n, o, key, want) => {
    expect(EXPAND_NOT_SERVED).toBe('not served');
    expect(legend(o)[key]).toBe(want);
  });
  it('NEGATIVE: an unknown method never claims 1-minute, and still says estimated', () => {
    expect(legend({ method: 'ticks' }).what).toContain('ESTIMATED from bar direction');
    expect(JSON.stringify(legend({ method: 'ticks' }))).not.toContain('1-minute');
  });
  it('the method key is the backend\'s own', async () => {
    expect(await readBackend('chart_maps/gajjala_watch/vprofile.py')).toContain(`METHOD = "${RAW.method}"`);
  });
});
