/* Which menu entry is "here" when two entries share a path (2026-12-31). */
import { describe, expect, it } from 'vitest';
import { isViewEntry, navItemActive } from './navActive';
import { buildIndex, searchNav } from './navSearch';

const DT = '/day-trading';
const IP = '/day-trading?view=intraday-patterns';
const CM = '/chart-maps';
const LM = '/chart-maps?tab=luk_modified';
const MENU = [CM, '/sepa', LM, IP, DT].map((to) => ({ to }));
const on = (url: string) => {
  const [pathname, q] = url.split('?');
  return MENU.map((m) => m.to).filter((to) => navItemActive(to, { pathname, search: q ? `?${q}` : '' }, MENU));
};

describe('navItemActive', () => {
  it('the view entry and the generic one are never both active', () => {
    expect(on(IP)).toEqual([IP]);
    expect(on(DT)).toEqual([DT]);
    expect(on(LM)).toEqual([LM]);
    expect(on(CM)).toEqual([CM]);
  });
  it('other views keep the generic entry; extra params do not matter', () => {
    expect(on('/day-trading?view=other')).toEqual([DT]);
    expect(on('/chart-maps?tab=zones')).toEqual([CM]);
    expect(on(`${LM}&focus=AAA1`)).toEqual([LM]);
  });
  it('a page below the path still lights the generic entry', () => { expect(on('/sepa/AAA1')).toEqual(['/sepa']); });
  it('NEGATIVE: a user without the view entry keeps the generic one lit on that view', () => {
    expect(navItemActive(DT, { pathname: DT, search: '?view=intraday-patterns' }, [{ to: DT }])).toBe(true);
  });
  it('NEGATIVE: the same query on another path is nothing', () => { expect(on('/morning?tab=luk_modified')).toEqual([]); });
  it('isViewEntry', () => { expect([isViewEntry(LM), isViewEntry(CM)]).toEqual([true, false]); });
});

describe('the search palette', () => {
  const index = buildIndex({
    primary: [{ to: CM, label: 'Chart Maps', feature: 'chart-maps' }], misc: [{ to: DT, label: 'Day Trading', feature: 'day-trading' }],
    scanners: [{ to: LM, label: 'LUK-MODIFIED', feature: 'chart-maps' }, { to: IP, label: 'Intraday Patterns', feature: 'day-trading' }], profile: [], admin: [],
  });
  it('finds both new entries by name, once', () => {
    expect(searchNav(index, 'luk modified')[0].to).toBe(LM);
    expect(searchNav(index, 'intraday patterns')[0].to).toBe(IP);
    for (const to of [LM, IP]) expect(index.filter((e) => e.to === to)).toHaveLength(1);
  });
  it("NEGATIVE: they do not carry the page's own search words", () => {
    expect(searchNav(index, 'deep demand', 50).map((e) => e.to)).not.toContain(LM);
    expect(index.find((e) => e.to === '/chart-maps?tab=zones')!.group).toBe('Primary');
  });
});
