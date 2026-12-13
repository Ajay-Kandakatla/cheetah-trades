/* 🇸🇪 Qullamaggie — the pure formatters (2026-12-13, qulla spec §3.8, WP-4). Ajay 2026-12-13: "I need his setup with
 * scanners and watch list and find stocks like he does and find other pages where his strategies are mentioned".
 * 🔴 outside GG; display only. NEGATIVES: a missing / NaN / Infinity value prints "—", never "NaN" / "null" /
 * "undefined" / "Infinity"; the list header reads its floors from the served thresholds (no typed number); an unknown
 * rule `ok` is "?", never ✓. F7: the two tab-scoped MA tones are not the grid grey; the tab is not a board tab. */
import { describe, expect, it } from 'vitest';
import {
  QL_PATH, QL_SECTIONS, QL_SECTION_LABEL, QL_TAG_MEANING, qlClockEt, qlDollars, qlEpHeader, qlInt, qlListHeader,
  qlOkGlyph, qlP5Header, qlPct, qlPrice, qlRuleKeys, qlRulesMet, qlSectionCounts, qlTagLabel, qlTimes,
  type QlList, type QlPayload,
} from './qullamaggie';
import { CM_TABS, TAB_META, isBoardTab, toneColor } from './chartMaps';

const BAD = [null, undefined, NaN, Infinity, -Infinity, 'x', {}];
const GRID_GREY = 'var(--text-muted, #94a3b8)';

describe('🇸🇪 formatters', () => {
  it('qlPct / qlPrice / qlDollars / qlTimes / qlInt on good values', () => {
    expect(qlPct(12.345)).toBe('12.35%');
    expect(qlPct(12.345, true, 1)).toBe('+12.3%');
    expect(qlPct(-3, true)).toBe('-3.00%');
    expect(qlPrice(12.3)).toBe('12.30');
    expect(qlPrice(0.81234)).toBe('0.8123');
    expect(qlDollars(10_000_000)).toBe('$10.0M');
    expect(qlDollars(80_000_000)).toBe('$80.0M');
    expect(qlDollars(250_000_000)).toBe('$250M');
    expect(qlDollars(2_000_000_000)).toBe('$2.0B');
    expect(qlDollars(1_500_000)).toBe('$1.5M');
    expect(qlDollars(40_000)).toBe('$40.0K');
    expect(qlTimes(1.234)).toBe('1.23×');
    expect(qlInt(5665)).toBe('5,665');
  });
  it('NEGATIVE: missing / non-finite → "—" everywhere, never NaN / null / undefined / Infinity', () => {
    for (const v of BAD) {
      for (const out of [qlPct(v), qlPrice(v), qlDollars(v), qlTimes(v), qlInt(v)]) {
        expect(out).toBe('—');
      }
    }
    expect(qlRulesMet(null, undefined)).toBe('rules met —/—');
    expect(qlRulesMet(NaN, 5)).not.toMatch(/NaN|null|undefined|Infinity/);
  });
  it('qlRulesMet = "rules met n/total" from the served numbers (HIS CALL #17); no ★', () => {
    expect(qlRulesMet(4, 5)).toBe('rules met 4/5');
    expect(qlRulesMet(3, 6)).toBe('rules met 3/6');   // the total is served, never typed
    expect(qlRulesMet(5, 5)).not.toContain('★');
  });
  it('qlTagLabel: the tag + its meaning; an unknown tag is itself; NEGATIVE empty → ""', () => {
    expect(qlTagLabel('STATED')).toBe(`STATED — ${QL_TAG_MEANING.STATED}`);
    expect(qlTagLabel('VENDOR')).toContain('not his');
    expect(qlTagLabel('INFERRED')).toContain('ours');
    expect(qlTagLabel('NEWTAG')).toBe('NEWTAG');
    expect(qlTagLabel(null)).toBe('');
    expect(qlTagLabel('')).toBe('');
  });
  it('qlClockEt reads HH:MM off an ET stamp; NEGATIVE unreadable → null', () => {
    expect(qlClockEt('2026-12-14T09:20:05-05:00')).toBe('09:20 ET');
    expect(qlClockEt('2026-12-14')).toBeNull();
    expect(qlClockEt(null)).toBeNull();
  });
  it('qlOkGlyph: true ✓, false ✗, anything else ? (an unknown never reads met)', () => {
    expect(qlOkGlyph(true)).toBe('✓');
    expect(qlOkGlyph(false)).toBe('✗');
    for (const v of [null, undefined, 1, 'true']) expect(qlOkGlyph(v)).toBe('?');
  });
  it('qlRuleKeys: the served RULE_KEYS order; else the row key order; NEGATIVE junk → []', () => {
    expect(qlRuleKeys({ RULE_KEYS: ['base', 'leg'] }, { leg: {}, base: {} })).toEqual(['base', 'leg']);
    expect(qlRuleKeys({}, { leg: {}, base: {} })).toEqual(['leg', 'base']);
    expect(qlRuleKeys(null, null)).toEqual([]);
  });
});

describe('🇸🇪 headers read the served floors (F4 — no typed number)', () => {
  const list: QlList = {
    key: 'g6', ranked: 5665, candidates: 114, count: 31, rows: [],
    filtered: { price: 3, unknown: 1, dollar_vol: 60, adr: 19 },
  };
  it('the list header: count, ranked, each filtered count, each floor from thresholds', () => {
    const h = qlListHeader(list, { PRICE_MIN: 1, DVOL_MIN: 10_000_000, ADR_MIN_PCT: 5 });
    expect(h).toBe('31 listed of 5,665 ranked · filtered: 3 under $1.00 · 1 unknown · 60 under $10.0M $vol · 19 under 5% ADR');
  });
  it('a different served floor changes the header (his later flip to $20M / 6% is one constant)', () => {
    const h = qlListHeader(list, { PRICE_MIN: 1, DVOL_MIN: 20_000_000, ADR_MIN_PCT: 6 });
    expect(h).toContain('under $20.0M $vol');
    expect(h).toContain('under 6% ADR');
    expect(h).not.toContain('$10.0M');
  });
  it('NEGATIVE: no served floors → words, never a guessed number; missing counts → "—"', () => {
    const h = qlListHeader({ key: 'g1', rows: [] }, null);
    expect(h).toContain('the price floor');
    expect(h).toContain('the $-volume floor');
    expect(h).toContain('the ADR floor');
    expect(h).not.toMatch(/NaN|null|undefined|Infinity|\$1\.00|\d+%/);
  });
  it('the EP header counts every filter (type included) and the served gap floor', () => {
    const h = qlEpHeader({ count: 2, all_gappers: 9, rows: [], filtered: { no_print: 4, type: 2, price: 1, no_bars: 0 } },
      { PRICE_MIN: 1, EP_GAP_MIN_PCT: 10 });
    expect(h).toBe('2 listed of 9 gapping 10%+ · filtered: 4 no premarket print today · 2 not a US common stock or ADR · 1 under $1.00 · 0 no daily bars');
  });
  it('the 5-day header reads the base floors', () => {
    const h = qlP5Header({ rows: [], filtered: { price: 1, unknown: 2, shares: 3, dollar_vol: 4, adr: 5 } },
      { BASE_PRICE_MIN: 1, BASE_SHARES_MIN: 40_000, BASE_DVOL_MIN: 1_500_000, BASE_ADR_MIN: 2.2 });
    expect(h).toBe('filtered: 1 under $1.00 · 2 unknown · 3 under 40,000 shares · 4 under $1.5M $vol · 5 under 2.2% ADR');
  });
});

describe('🇸🇪 the switch', () => {
  it('seven sections in order, default first = watch; labels', () => {
    expect([...QL_SECTIONS]).toEqual(['watch', 'g1', 'g3', 'g6', 'ep', 'p5_up', 'p5_down']);
    expect(QL_SECTIONS.map((k) => QL_SECTION_LABEL[k])).toEqual(['Watchlist', '1M', '3M', '6M', 'EP', '5d ↑', '5d ↓']);
    expect(QL_PATH).toBe('/chart-maps/qullamaggie');
  });
  it('qlSectionCounts: served counts; NEGATIVE absent blocks → null (never 0)', () => {
    const p: QlPayload = {
      status: 'ready',
      watchlist: { count: 4, rows: [] },
      lists: [{ key: 'g1', count: 7, rows: [] }, { key: 'g6', count: 51, rows: [] }],
      ep: null,
      p5: { gainers: { count: 50, rows: [] }, losers: null },
    };
    expect(qlSectionCounts(p)).toEqual({ watch: 4, g1: 7, g3: null, g6: 51, ep: null, p5_up: 50, p5_down: null });
  });
});

describe('🇸🇪 F7 registry + tones', () => {
  it('toneColor sma10 / sma50 are their own colours, never the grid grey; sma20 unchanged', () => {
    expect(toneColor('sma10')).not.toBe(GRID_GREY);
    expect(toneColor('sma50')).not.toBe(GRID_GREY);
    expect(toneColor('sma10')).not.toBe(toneColor('sma50'));
    expect(toneColor('sma10')).not.toBe(toneColor('sma20'));
    expect(toneColor('sma20')).toBe('var(--cm-mint, #6ee7b7)');
  });
  it('NEGATIVE: qullamaggie is not a board tab; it sits once, right after bnf_dip, gajjala right after it', () => {
    expect(isBoardTab('qullamaggie')).toBe(false);
    expect(CM_TABS.filter((t) => t === 'qullamaggie')).toHaveLength(1);
    expect(CM_TABS.indexOf('qullamaggie')).toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(CM_TABS.indexOf('gajjala')).toBe(CM_TABS.indexOf('qullamaggie') + 1);
  });
  it('TAB_META: the 🇸🇪 label; the blurb quotes both his asks; NEGATIVE no rule number, no banned word, no ★', () => {
    expect(TAB_META.qullamaggie.label).toBe('\u{1F1F8}\u{1F1EA} Qullamaggie');
    const b = TAB_META.qullamaggie.blurb;
    expect(b).toContain('"Once done can you implement Quallmaggies strategy please"');
    expect(b).toContain('"I need his setup with scanners and watch list and find stocks like he does and find other pages where his strategies are mentioned"');
    expect(b).toContain('Outside Gajjala’s playbook');
    expect(b).toContain('Display only');
    expect(b).not.toMatch(new RegExp('b' + 'ounce', 'i'));
    expect(b).not.toContain('★');
    expect(b.replace(/2026-12-13/g, '')).not.toMatch(/\d/);
  });
});
