import { describe, expect, it } from 'vitest';
import FX from '../components/__fixtures__/luk_sector_undercuts_2026_12_30.json';
import {
  LUK_UC_SUBS, lukUcScope, lukUcSlot, parseSectorUndercuts, sectorUndercutsUrl, ucHeld, ucHeldButton, ucHeldHead, ucLegs, ucNames, ucNoSteps, ucPts, ucSortText, ucSorted,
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

describe('the Mediocre check and the tier against its rank', () => {
  it('reads what is served: the held rows, their counts, the note and the sector lines', () => {
    const b = ok();
    const r = b.groups[1].rows[0];
    Object.assign(b, { tier_note: 'Tier and current rank disagree in 1 of 11 sectors.' });
    Object.assign(b.sectors[0], { source_text: 'Hot Sectors: 1 of 11', rank_tier_text: 'by rank: 5d Lagging', differs: true, differs_text: 'tier and current rank disagree: x', differs_rank_text: '5d rank 10 of 11' });
    Object.assign(b.groups[1], { rows: [{ ...r, gate: { pass: true, text: 'passes the Mediocre check' } }], held_n: 3, held_more_n: 2,
      held_rows: [{ ...r, symbol: 'HHHH', gate: { pass: false, text: 'does not pass: own tier Lagging' } }] });
    const d = parsed(b);
    expect(d.tier_note).toBe('Tier and current rank disagree in 1 of 11 sectors.');
    expect(d.sectors[0]).toMatchObject({ source_text: 'Hot Sectors: 1 of 11', rank_tier_text: 'by rank: 5d Lagging', differs: true, differs_rank_text: '5d rank 10 of 11' });
    expect(d.groups[1]).toMatchObject({ held_n: 3, held_more_n: 2 });
    expect(d.groups[1].rows[0].gate).toEqual({ pass: true, text: 'passes the Mediocre check' });
    expect(d.groups[1].held_rows.map((x) => [x.symbol, x.gate])).toEqual([['HHHH', { pass: false, text: 'does not pass: own tier Lagging' }]]);
  });
  it('NEGATIVE: an API without the keys holds nobody back and flags nothing', () => {
    const b = ok();
    delete b.tier_note;
    for (const s of b.sectors) for (const k of ['source_text', 'rank_tier_text', 'differs', 'differs_text', 'differs_rank_text']) delete s[k];
    for (const g of b.groups) { for (const k of ['held_n', 'held_more_n', 'held_rows']) delete g[k]; for (const r of g.rows) delete r.gate; }
    const d = parsed(b);
    expect(d.tier_note).toBeNull();
    expect(d.sectors[0]).toMatchObject({ source_text: null, rank_tier_text: null, differs: null, differs_text: null, differs_rank_text: null });
    for (const g of d.groups) expect(g).toMatchObject({ held_n: 0, held_more_n: 0, held_rows: [] });
    expect(d.groups[1].rows[0].gate).toBeNull();
    expect(ucHeld(d)).toBe(0);
  });
  it('NEGATIVE: only a served true passes and only a served false fails; anything else is not known and never keeps the word "passes"', () => {
    const b = ok();
    const r = b.groups[1].rows[0];
    const asked = ['yes', 1, 'false', 0, undefined].map((pass) => ({ ...r, gate: { pass, text: 'passes the Mediocre check' } }));
    b.groups[1].rows = [...asked, { ...r, gate: { pass: null, text: 'Mediocre check not known: return over QQQ not known' } }, { ...r, gate: 'pass' }];
    const got = parsed(b).groups[1].rows.map((x) => x.gate);
    expect(got.slice(0, 5)).toEqual(Array(5).fill({ pass: null, text: 'Mediocre check not known' }));
    expect(got[5]).toEqual({ pass: null, text: 'Mediocre check not known: return over QQQ not known' });
    expect(got[6]).toBeNull();
    b.sectors[0].differs = 'true';
    expect(parsed(b).sectors[0].differs).toBeNull();
  });
  it('NEGATIVE: held rows with no count are still counted, and a stale group holds none', () => {
    const b = ok();
    const r = b.groups[1].rows[0];
    for (const g of b.groups) { delete g.held_n; g.held_rows = []; }
    b.groups[1].held_rows = [{ ...r, symbol: 'HHHH' }, { nope: 1 }];
    b.groups[6].held_rows = [{ ...r, symbol: 'SSSS' }];
    const d = parsed(b);
    expect(d.groups[1].held_n).toBe(1);
    expect(d.groups[6].held_rows).toEqual([]);
    expect(ucHeld(d)).toBe(1);
  });
  it('the words count, one or many', () => {
    expect([ucHeldButton(458, false), ucHeldButton(458, true), ucHeldButton(1, false)]).toEqual([
      'Show 458 Mediocre names that do not pass', 'Hide 458 Mediocre names that do not pass', 'Show 1 Mediocre name that does not pass']);
    const g = (held_n: number) => ({ ...parsed().groups[1], held_n });
    expect([ucHeldHead(g(173), false), ucHeldHead(g(173), true), ucHeldHead(g(0), false), ucHeldHead(g(0), true)]).toEqual([
      ' · 173 hidden', ' · 173 that do not pass, below', '', '']);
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
