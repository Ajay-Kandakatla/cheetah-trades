import { describe, expect, it } from 'vitest';
import FX from '../components/__fixtures__/luk_sector_undercuts_2026_12_30.json';
import {
  LUK_UC_SUBS, lukUcScope, lukUcSlot, parseSectorUndercuts, sectorUndercutsUrl, ucLegs, ucNames, ucNoSteps, ucPts, ucSortText, ucSorted,
} from './lukSectorUndercuts';

/* ⤵️ Undercut subtab, the reader (2026-12-30). SYNTHETIC names. NEGATIVES: junk is null, a missing number is never 0, an
 * unknown state is dropped, an address that is not ours is not ours. */
type Any = any;                                                  // eslint-disable-line @typescript-eslint/no-explicit-any
const ok = (): Any => JSON.parse(JSON.stringify(FX.ok_long));
const parsed = (x: unknown = ok()) => parseSectorUndercuts(x)!;

describe('the two addresses', () => {
  it('each names its list; every other sub, and an inherited object key, is not this tab', () => {
    expect(LUK_UC_SUBS).toEqual({ undercut: 'long', undercut_lagging: 'lagging' });
    expect(lukUcScope('undercut')).toBe('long');
    expect(lukUcScope('undercut_lagging')).toBe('lagging');
    for (const s of ['constructor', 'toString', 'shorts', 'undercuts', '', null, undefined]) expect(lukUcScope(s)).toBeNull();
  });
  it('the link stands after the shorts sub, last when that sub is not served', () => {
    const k = (...ks: string[]) => ks.map((key) => ({ key }));
    expect(lukUcSlot(k('a', 'shorts', 'b'))).toBe(2);
    expect(lukUcSlot(k('a', 'b'))).toBe(2);
  });
  it('the request carries the list, full and focus only', () => {
    expect(sectorUndercutsUrl({ scope: 'long', full: false, focus: null })).toBe('/chart-maps/sector-undercuts?scope=long');
    expect(sectorUndercutsUrl({ scope: 'lagging', full: true, focus: 'BRK.B' })).toBe('/chart-maps/sector-undercuts?scope=lagging&full=1&focus=BRK.B');
  });
});

describe('parse', () => {
  it('reads the frozen payload whole', () => {
    const d = parsed();
    expect(d.groups.map((g) => [g.key, g.state, g.rows.length + g.stale.length])).toEqual([
      ['confirmed', 'confirmed', 2], ['forming', 'forming', 1], ['forming_earlier', 'forming', 0], ['undercut', 'undercut', 0],
      ['approaching', 'approaching', 0], ['failed', 'failed', 2], ['stale', 'stale', 1]]);
    expect(d.left_out).toMatchObject({ lagging: ['Technology · 2 names', 'Industrials · 1 name'], link_sub: 'undercut_lagging' });
    expect(d.groups[0].rows[1]).toMatchObject({ level: null, level_why: 'no undercut of a level on daily closes in the last 5 sessions' });
    expect(parsed(FX.warming)).toMatchObject({ state: 'warming', groups: [], left_out: null, refresh_sec: 30 });
    expect(parsed(FX.unavailable)).toMatchObject({ state: 'unavailable', refresh_sec: 300 });
    expect(parsed({ state: 'off', title: 'Undercut by sector' })).toMatchObject({ state: 'off', scope: null, groups: [] });
  });
  it('NEGATIVE: junk is null', () => {
    for (const x of [null, undefined, 7, 'ok', [], {}, { state: 'live' }, { state: null }]) expect(parseSectorUndercuts(x)).toBeNull();
  });
  it('NEGATIVE: an unknown state, a row with no ticker and a foreign link are dropped; missing keys become null or empty', () => {
    const b = ok();
    b.groups[0].rows.push({ level: {} }, null);
    b.groups.push({ key: 'x', state: 'buy_now', rows: [] });
    b.left_out.link_sub = 'premarket';
    b.groups[1].rows = [{ symbol: 'ZZZZ' }];
    const d = parsed(b);
    expect(d.groups).toHaveLength(7);
    expect(d.groups[0].rows).toHaveLength(2);
    expect(d.left_out!.link_sub).toBeNull();
    expect(d.groups[1].rows[0]).toMatchObject({ symbol: 'ZZZZ', aplus: [], level: null, last: null, rs: [], room: null, risk_text: null });
  });
  it('NEGATIVE: a number served as text, or not finite, is not known', () => {
    const b = ok();
    b.groups[1].rows[0].rs = [{ n: 5, vs_qqq: '3', vs_sector: Infinity }, { n: null, vs_qqq: 1 }];
    expect(parsed(b).groups[1].rows[0].rs).toEqual([{ n: 5, vs_qqq: null, vs_sector: null }]);
  });
  it('takes a 1-minute step as the parent strip serves it, or as a line', () => {
    const b = ok();
    b.groups[1].rows[0].today_steps = [{ stage: 'breach', label: 'undercut', bar_et: '09:58', lag_text: 'seen 3 min after the bar' }, 'a line', {}, 4];
    expect(parsed(b).groups[1].rows[0].today_steps).toEqual(['undercut 09:58 · seen 3 min after the bar', 'a line']);
  });
});

describe('words for numbers', () => {
  it('signs a number; a missing one is said, never 0', () => {
    expect([12.3, -1, 0, -0.04, null].map((v) => ucPts(v))).toEqual(['+12.3', '−1.0', '0.0', '0.0', 'not known']);
    expect([1, 0, null].map((v) => ucNames(v))).toEqual(['1 name', '0 names', 'count not known']);
  });
  it('no 1-minute step: not computed yet while the reader is off or silent; none once it ran', () => {
    expect(ucNoSteps(parsed())).toBe('not computed yet');
    expect(ucNoSteps(parsed({ ...ok(), today_text: null }))).toBe('not computed yet');
    expect(ucNoSteps(parsed({ ...ok(), today_text: '1-minute undercut read 10:11 ET' }))).toBe('none served for this name');
  });
});

describe('the order', () => {
  const mk = (symbol: string, tier: string, v: number | null) => {
    const r = ok().groups[1].rows[0];
    return { ...r, symbol, sector_tier_text: tier, rs: [{ n: 21, vs_qqq: v, vs_sector: null }] };
  };
  const rows = () => {
    const b = ok();
    b.groups[1].rows = [mk('DDDD', 'Leading', null), mk('CCCC', 'Leading', 1), mk('BBBB', 'Leading', 9), mk('AAAA', 'Mediocre', 50), mk('EEEE', 'Leading', 1)];
    return parsed(b).groups[1].rows;
  };
  const syms = (r: { symbol: string }[]) => r.map((x) => x.symbol).join(' ');
  it('keeps Leading before Mediocre whatever the numbers, a missing number last in its tier, ties as served, and drops nobody', () => {
    const served = rows();
    expect(ucSorted(served, '')).toBe(served);
    expect(syms(ucSorted(served, 21))).toBe('BBBB CCCC EEEE DDDD AAAA');
    expect(syms(ucSorted(served, 'symbol'))).toBe('BBBB CCCC DDDD EEEE AAAA');
    expect(syms(ucSorted(served, 63))).toBe('DDDD CCCC BBBB EEEE AAAA');
    expect(syms(served)).toBe('DDDD CCCC BBBB AAAA EEEE');
  });
  it('says its reason: the server\'s for its own order, ours for his pick', () => {
    const d = parsed();
    expect(ucLegs(d)).toEqual([5, 10, 21]);
    expect(ucSortText(d, '')).toBe(FX.ok_long.sort_text);
    expect(ucSortText(d, 10)).toMatch(/sector tier first, then points over QQQ in 10 sessions, most first, not known last\. Only the rows shown here/);
  });
});
