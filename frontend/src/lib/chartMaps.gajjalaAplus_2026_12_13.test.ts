import { describe, expect, it } from 'vitest';
import {
  CM_TABS, GAJJALA_OWN_PARAMS, GAJJALA_TABS, GG_APLUS_TAB, GG_FAMILY_TABS, GG_WIDE_TABS, TAB_META, isBoardTab, isGgFamilyTab,
  isGgWideTab, isTvcTab, parseTab, tabSearch,
} from './chartMaps';
import { BURST_EXEMPT } from './momentumBurst';
import { GG_DEFAULT_SUB, GG_PAST_APLUS_SUB, GG_SUBS, parseGgSub } from './gajjala';

/* 🅰️ 2026-12-13 (spec ptag §3.3 / §4.3 WP fe-page) — Ajay: "Can you add an A+ page in Gajjalas like SI.." · asked which
 * list, "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..". The tab: its slot
 * right after 👀 Watch, not a universe board, in the Gajjala family and the wide pages, its label and blurb, its ⚡ exemption,
 * its own border rule. NEGATIVES: GAJJALA_TABS stays the three; the 🚩 sub list and parseGgSub are untouched (the 🚩 tab can
 * never show the page by URL); other tabs' params are untouched. UNMEASURED. */

describe('🅰️ the tab', () => {
  it('in CM_TABS once, right after gajjala_watch, right before replays; parseTab knows it', () => {
    expect(CM_TABS.filter((t) => t === 'gajjala_aplus')).toHaveLength(1);
    const i = CM_TABS.indexOf('gajjala_aplus');
    expect(CM_TABS[i - 1]).toBe('gajjala_watch');
    expect(CM_TABS[i + 1]).toBe('replays');
    expect(GG_APLUS_TAB).toBe('gajjala_aplus');
    expect(parseTab('gajjala_aplus')).toBe('gajjala_aplus');
  });

  it('not a universe board; in the Gajjala family and the wide pages; the TV chart allowed', () => {
    expect(isBoardTab('gajjala_aplus')).toBe(false);
    expect(GG_FAMILY_TABS).toContain('gajjala_aplus');
    expect(GG_WIDE_TABS).toContain('gajjala_aplus');
    expect(isGgFamilyTab('gajjala_aplus')).toBe(true);
    expect(isGgWideTab('gajjala_aplus')).toBe(true);
    expect(isTvcTab('gajjala_aplus')).toBe(true);
  });

  it('TAB_META: the 🅰️ label and a blurb quoting him, ending UNMEASURED, with no digit but his dates', () => {
    const m = TAB_META.gajjala_aplus;
    expect(m.label).toBe('\u{1F170}️ Past A+');   // RE-PINNED 2026-12-15: renamed (Ajay "yes")
    expect(m.blurb).toContain('"Can you add an A+ page in Gajjalas like SI.."');
    expect(m.blurb).toContain('"Next to Gajjala\'s watch gajjala A+ and need to sort it by activity again on previous day.."');
    expect(m.blurb.trim().endsWith('UNMEASURED.')).toBe(true);
    expect(m.blurb.replace(/2026-12-13/g, '').replace(/\u{1F170}|\u{1F6A9}|\u{1F4C5}|️/gu, '')).not.toMatch(/\d/);
    expect(m.blurb.toLowerCase()).not.toContain('bounce');
  });

  it('BURST_EXEMPT carries the reason (his ask quoted)', () => {
    expect(BURST_EXEMPT.gajjala_aplus).toContain('"sort it by activity again on previous day"');
  });
});

describe('🅰️ tabSearch — its own border rule', () => {
  const q = (s: string) => new URLSearchParams(s);
  it('crossing INTO gajjala_aplus drops sub / tf / sort; out of it too', () => {
    const into = q(tabSearch(q('tab=gajjala&sub=high_si&tf=15m&sort=change&u=x'), 'gajjala_aplus'));
    expect(into.get('tab')).toBe('gajjala_aplus');
    for (const k of GAJJALA_OWN_PARAMS) expect(into.has(k)).toBe(false);
    expect(into.get('u')).toBe('x');
    const out = q(tabSearch(q('tab=gajjala_aplus&tf=15m&sort=x'), 'zones'));
    for (const k of GAJJALA_OWN_PARAMS) expect(out.has(k)).toBe(false);
    const toWatch = q(tabSearch(q('tab=gajjala_aplus&tf=15m'), 'gajjala_watch'));
    expect(toWatch.has('tf')).toBe(false);
  });

  it('NEGATIVE: a click on the tab it is already on keeps them', () => {
    const same = q(tabSearch(q('tab=gajjala_aplus&tf=15m&sort=x'), 'gajjala_aplus'));
    expect(same.get('tf')).toBe('15m');
    expect(same.get('sort')).toBe('x');
  });

  it('NEGATIVE: two tabs outside the Gajjala border keep tf (the rule is scoped to its own tab)', () => {
    const z = q(tabSearch(q('tab=zones&tf=15m'), 'deep_demand'));
    expect(z.get('tf')).toBe('15m');
  });
});

describe('🅰️ NEGATIVE — the 🚩 lists stay as they were', () => {
  it('GAJJALA_TABS is still exactly the three', () => {
    expect(GAJJALA_TABS).toEqual(['gajjala', 'gajjala_audited', 'gajjala_1m']);
  });

  it('the 🚩 sub strip has no past_aplus; parseGgSub("past_aplus") → the default sub', () => {
    expect(GG_PAST_APLUS_SUB).toBe('past_aplus');
    expect(GG_SUBS.map((s) => s.key)).not.toContain('past_aplus');
    expect(parseGgSub('past_aplus')).toBe(GG_DEFAULT_SUB);
    expect(parseGgSub('PAST_APLUS')).toBe(GG_DEFAULT_SUB);
    expect(parseGgSub('high_si')).toBe('high_si');
  });
});
