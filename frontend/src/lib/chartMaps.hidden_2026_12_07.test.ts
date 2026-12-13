/* 🙈 + ⇄ 2026-12-07 (spec tvdefault rev 2 §3.9 / §4.4, fe-page). Ajay 2026-12-07: "Can you default trading view on the top
 * not the button on the chart itself the house button but on the top. Also make it available on all Gajjals tabs and hide
 * the gajjals audited tab.. Not using it"
 * HIDDEN_CM_TABS / isHiddenTab: the 🧪 Audited tab leaves the strip, NOT retired, still routable by ?tab=.
 * isTvcTab: the tabs whose cards may draw the TV-style chart — every Gajjala page that is not retired.
 * NEGATIVES throughout. */
import { describe, expect, it } from 'vitest';
import {
  CM_TABS, GAJJALA_TABS, HIDDEN_CM_TABS, RETIRED_CM_TABS, TAB_META,
  isHiddenTab, isRetiredTab, isTvcTab, type CmTab,
} from './chartMaps';

describe('🙈 HIDDEN_CM_TABS / isHiddenTab', () => {
  it('exactly the 🧪 Audited tab', () => {
    expect(HIDDEN_CM_TABS).toEqual(['gajjala_audited']);
    expect(isHiddenTab('gajjala_audited')).toBe(true);
    expect(CM_TABS.filter(isHiddenTab)).toEqual(['gajjala_audited']);
  });
  it('NEGATIVE: 🚩, 👀, the retired 1-min page and 🥇 Luk are not hidden', () => {
    for (const t of ['gajjala', 'gajjala_watch', 'gajjala_1m', 'luk'] as CmTab[]) expect(isHiddenTab(t)).toBe(false);
  });
  it('NEGATIVE: still routable — CM_TABS and GAJJALA_TABS keep gajjala_audited at the same index, its label unchanged', () => {
    expect(CM_TABS.indexOf('gajjala_audited')).toBe(20);   // RE-PINNED 2026-12-13: + 🇸🇪 qullamaggie (qulla spec §3.8): +1 for the 🇸🇪 tab inserted ahead of it; 19 before · RE-PINNED 2026-12-10: +1 for the 🇯🇵 bnf_dip tab inserted ahead of it (bnftab spec §4.3); 18 before; 17 before 2026-12-09 (main 44bddb48); +1 for the 🪫 oversold tab inserted ahead of it
    expect(CM_TABS.indexOf('gajjala_audited')).toBe(CM_TABS.indexOf('gajjala') + 1);
    expect(GAJJALA_TABS).toEqual(['gajjala', 'gajjala_audited', 'gajjala_1m']);
    expect(TAB_META.gajjala_audited.label).toBe('\u{1F9EA} Gajjala · Audited');
  });
  it('NEGATIVE: hidden is not retired — RETIRED_CM_TABS is still exactly the 1-min page', () => {
    expect(RETIRED_CM_TABS).toEqual(['gajjala_1m']);
    expect(isRetiredTab('gajjala_audited')).toBe(false);
    expect(HIDDEN_CM_TABS.some((t) => RETIRED_CM_TABS.includes(t))).toBe(false);
  });
});

describe('⇄ isTvcTab', () => {
  it('true for 🚩 Gajjala\'s, 🧪 Audited (hidden, still routable) and 👀 Watch', () => {
    for (const t of ['gajjala', 'gajjala_audited', 'gajjala_watch']) expect(isTvcTab(t)).toBe(true);
  });
  it('NEGATIVE: false for the retired 1-min page, 🥇 Luk, 🎬 Replays and empty values', () => {
    for (const t of ['gajjala_1m', 'luk', 'replays', null, undefined, '']) expect(isTvcTab(t)).toBe(false);
  });
  it('NEGATIVE: false for every other CM_TABS entry, and junk strings', () => {
    const on = new Set(['gajjala', 'gajjala_audited', 'gajjala_watch']);
    for (const t of CM_TABS) expect(isTvcTab(t)).toBe(on.has(t));
    expect(CM_TABS.filter((t) => isTvcTab(t)).sort()).toEqual([...on].sort());
    for (const t of ['GAJJALA', 'gajjala ', 'gajjala_watch_x', 'not_a_tab']) expect(isTvcTab(t)).toBe(false);
  });
});
