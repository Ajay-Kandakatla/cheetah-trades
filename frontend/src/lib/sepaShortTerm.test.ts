/* 📐 SEPA Short Term — pure helpers (spec sepa_short_term v2.1 §1.2, §2, §3, §7 WP-5). Negative cases marked N.
 * The fixture is the WP-4 build's own reply on the frozen bars of backend/tests/fixtures/sst_2026_12_24, trimmed. */
import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest';
import FX from '../components/__fixtures__/sst_2026_12_24.json';
import {
  BT_ANY, BT_EITHER, SST_FILTERS_KEY, STATE_WORDS, UNMEASURED_WORD, btChips, btGroups, btPassedOptions, buyLimits,
  factLines, isPoolSection, loadSwitches, movedLine, oursLine, parseDeals, parseRules, parseShortTerm, rowLines,
  saveSwitches, sectionGroups, sepaViewOf, setupLinks, switchLabel, switchQuery, templateText, unmeasuredParams,
  type SstReply, type SstRow, type SstSection,
} from './sepaShortTerm';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const COR = () => parseShortTerm(clone(FX.correction)).reply as SstReply;
const OK = () => {
  const r = clone(FX.not_correction) as unknown as SstReply;
  r.sections = [...r.sections, ...clone(FX.correction.sections).filter((s) => ['4', '5'].includes(s.section)) as unknown as SstSection[]];
  return r;
};
const RULES = parseRules(clone(FX.rules))!;
const sec = (r: SstReply, n: string) => r.sections.find((s) => s.section === n)!;

describe('parseShortTerm', () => {
  it('a served ready reply parses with its five sections', () => {
    const p = parseShortTerm(clone(FX.correction));
    expect(p.phase).toBe('ready');
    expect(p.reply!.sections.map((s) => s.section)).toEqual(['1', '2', '3', '4', '5']);
  });
  it('warming is its own phase, with the served header', () => {
    const p = parseShortTerm({ state: 'warming', header: 'H', reason: null, sections: null });
    expect(p.phase).toBe('warming');
    expect(p.header).toBe('H');
  });
  it('N: state error, a missing section list, a broken section or a non-object is an error — never an empty list', () => {
    expect(parseShortTerm({ state: 'error', reason: 'boom', sections: null }).phase).toBe('error');
    expect(parseShortTerm({ state: 'error', reason: 'boom' }).reason).toBe('boom');
    expect(parseShortTerm({ state: 'ready', regime: {}, sections: null }).phase).toBe('error');
    expect(parseShortTerm({ state: 'ready', regime: {}, sections: [{ legal_states: ['pool'] }] }).phase).toBe('error');
    expect(parseShortTerm(null).phase).toBe('error');
    expect(parseShortTerm([]).phase).toBe('error');
    expect(parseShortTerm('x').reply).toBeNull();
  });
});

describe('the view switch', () => {
  it('only ?view=short_term opens the research view; anything else is the strict default', () => {
    expect(sepaViewOf('short_term')).toBe('short_term');
    for (const v of [null, undefined, '', 'strict', 'SHORT_TERM', 'short-term']) expect(sepaViewOf(v as string)).toBe('strict');
  });
});

describe('correction cap (belt and braces)', () => {
  it('in a correction sections 1–3 show their rows and nothing above Watch', () => {
    const r = COR();
    for (const s of r.sections.filter((x) => !isPoolSection(x))) {
      const g = sectionGroups(s, r.regime);
      expect(g.find((x) => x.state === 'buy_ready')!.rows).toEqual([]);
      expect(g.find((x) => x.state === 'ready')!.rows).toEqual([]);
      expect(g.reduce((n, x) => n + x.rows.length, 0)).toBeGreaterThan(0);
    }
  });
  it('N: a Ready or Buy-ready row arriving under a correction is drawn in Watch, never above', () => {
    const r = OK();
    const s1 = sec(r, '1');
    expect(s1.ready.length).toBeGreaterThan(0);
    const fake = { ...s1, buy_ready: [{ ...s1.ready[0], state: 'buy_ready' as const }] };
    const g = sectionGroups(fake, { state: 'correction', banner: 'x' });
    expect(g.find((x) => x.state === 'ready')!.rows.length).toBe(0);
    expect(g.find((x) => x.state === 'buy_ready')!.rows.length).toBe(0);
    expect(g.find((x) => x.state === 'watch')!.rows.length).toBe(s1.watch.length + s1.ready.length + 1);
  });
  it('N: unknown market caps nothing (unknown is never a fail)', () => {
    const r = OK();
    const g = sectionGroups(sec(r, '1'), { state: 'unknown', banner: 'market state unknown' });
    expect(g.find((x) => x.state === 'ready')!.rows.length).toBe(sec(r, '1').ready.length);
  });
  it('the market-only row says so, served', () => {
    const exel = sec(COR(), '1').watch.find((x) => x.symbol === 'EXEL')!;
    expect(exel.market_only_block).toBe(true);
    expect(exel.reasons).toContain('only the market blocks this');
  });
  it('pool sections only ever give pool', () => {
    for (const n of ['4', '5']) {
      const g = sectionGroups(sec(COR(), n), COR().regime);
      expect(g.map((x) => x.state)).toEqual(['pool']);
    }
  });
});

describe('row words', () => {
  it('a Ready row: buy only above the pivot, the two buy limits labelled UNMEASURED, spread not checked', () => {
    const cuz = sec(OK(), '1').ready.find((x) => x.symbol === 'CUZ')!;
    const l = buyLimits(cuz);
    expect(l[0]).toBe(`Buy only above $${(cuz.buy_above as number).toFixed(2)}`);
    expect(l.find((x) => x.startsWith('No higher than'))).toContain(UNMEASURED_WORD);
    expect(l.find((x) => x.startsWith('Skip if the spread is over'))).toContain(UNMEASURED_WORD);
    expect(l).toContain('Spread: not checked');
    expect(l.join(' ')).not.toMatch(/Buy-ready/);
  });
  it('N: Watch, Forming and pool rows get no buy limits (a >10% stop row stays limit-free in Watch)', () => {
    const cboe = sec(OK(), '1').watch.find((x) => x.symbol === 'CBOE')!;
    expect(cboe.reasons!.some((t) => /stop .* away, over/.test(t))).toBe(true);
    expect(buyLimits(cboe)).toEqual([]);
    for (const r of [...sec(OK(), '2').forming, ...sec(OK(), '4').pool, ...sec(OK(), '5').pool]) expect(buyLimits(r)).toEqual([]);
  });
  it('the fixed row: close + date, pivot, stop, risk, distance, extension in R, RS, template, stage', () => {
    const r = sec(OK(), '3').watch.find((x) => x.symbol === 'MPC')!;
    const v = Object.fromEntries(rowLines(r).map((x) => [x.key, x.value]));
    expect(v.close).toBe(`$${(r.close as number).toFixed(2)} · ${r.close_date}`);
    expect(v.tpl).toBe('7/8, fails price_above_ma50');
    expect(v.ext_r).toMatch(/R$/);
    expect(v.dist).toMatch(/^[−+]?\d+\.\d%$/);
  });
  it('N: an unknown RS or template prints unknown, never 0', () => {
    const row = { symbol: 'X', rule: 'SST-PP', state: 'watch', rs: null, template: { passed: null, of: null, fails: [], reason: 'not_in_latest_scan' }, facts: {} } as unknown as SstRow;
    const v = Object.fromEntries(rowLines(row).map((x) => [x.key, x.value]));
    expect(v.rs).toBe('unknown');
    expect(templateText(row)).toBe('unknown (not_in_latest_scan)');
  });
  it('Ready rows are never worded Buy-ready', () => {
    expect(STATE_WORDS.ready).not.toMatch(/Buy-ready/);
    expect(STATE_WORDS.ready).toMatch(/trigger not hit/i);
  });
});

describe('setup links from a pool row', () => {
  it('a Broken Trend name points at its own row in sections 1–3, or says no setup yet', () => {
    const r = COR();
    const bt = sec(r, '5').pool;
    const cxw = setupLinks(bt.find((x) => x.symbol === 'CXW')!, r, RULES);
    expect(cxw.map((x) => x.rule)).toEqual(['SST-CH-LOW']);
    expect(cxw[0].state).toBe('watch');
    expect(cxw[0].anchor).toBe('sst-SST-CH-LOW-CXW');
    expect(setupLinks(bt.find((x) => x.symbol === 'ONDS')!, r, RULES)).toEqual([]);
  });
  it('N: pool rules (screens, Broken Trend) are never offered as a setup', () => {
    const r = COR();
    for (const row of [...sec(r, '4').pool, ...sec(r, '5').pool]) {
      for (const k of setupLinks(row, r, RULES)) expect(k.rule).not.toMatch(/^SST-(S1M|S5M|S5W|BT)$/);
    }
  });
});

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; },
    clear: () => m.clear(),
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    removeItem: (k: string) => { m.delete(k); },
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
  };
}

describe('switches', () => {
  beforeEach(() => { vi.stubGlobal('localStorage', memStorage()); });
  afterEach(() => { vi.unstubAllGlobals(); });
  it('remembered under sepa_short_term_filters_v1; only booleans survive', () => {
    saveSwitches({ F1: false, F3: true });
    expect(JSON.parse(localStorage.getItem(SST_FILTERS_KEY)!)).toEqual({ F1: false, F3: true });
    expect(loadSwitches()).toEqual({ F1: false, F3: true });
    localStorage.setItem(SST_FILTERS_KEY, JSON.stringify({ F1: 'no', F9: true, F2: true }));
    expect(loadSwitches()).toEqual({ F2: true });
    localStorage.setItem(SST_FILTERS_KEY, '{broken');
    expect(loadSwitches()).toEqual({});
  });
  it('the query carries only what was set; unset falls back to the server defaults', () => {
    expect(switchQuery({})).toBe('');
    expect(switchQuery({ F1: false, S5W_NEW_ONLY: true })).toBe('?F1=false&S5W_NEW_ONLY=true');
  });
  it('switch labels use the served rule titles', () => {
    expect(switchLabel('F3', RULES)).toBe('Hide · RS 70 or more');
    expect(switchLabel('F1', null)).toBe('Hide · SST-F1');
  });
  it('moves to Watch are counted apart', () => {
    expect(movedLine(sec(COR(), '1'))).toMatch(/^Moved to Watch: .*market \d+/);
    expect(movedLine({ ...sec(COR(), '3'), moved_to_watch: { F1: 0, F2: 0 } })).toBeNull();
  });
});

describe('deals → strict-card chip', () => {
  it('a chip per pending cash deal and per suspect; contested keeps its own words', () => {
    const m = parseDeals(clone(FX.deals));
    expect(m.get('BRZE')!.chip).toBe('⚠ Pending cash deal');
    expect(m.get('BRZE')!.url).toMatch(/^https:\/\/www\.sec\.gov\//);
    expect(m.get('LIND')!.chip).toBe('Deal form on file, terms not confirmed');
    expect(m.get('SGRY')!.chip).not.toMatch(/pinned/i);
  });
  it('N: a record without chip text, a bad payload or an error gives no chip', () => {
    expect(parseDeals({ deals: [{ symbol: 'ZZZ', status: 'terminated', chip: null }] }).size).toBe(0);
    expect(parseDeals(null).size).toBe(0);
    expect(parseDeals({ deals: 'x' }).size).toBe(0);
  });
});

describe('tap-open facts', () => {
  it('a null {value, reason} field prints unknown and its reason — never false or zero', () => {
    const lines = factLines({ volume: { last_day: { value: null, reason: 'half_day', as_of: '2026-12-24' } }, ok: { value: false, reason: null } });
    expect(lines).toContain('volume · last_day: unknown (half_day)');
    expect(lines).toContain('ok: no');
  });
});

describe('rules', () => {
  it('every UNMEASURED number is listed from the served rules', () => {
    const u = unmeasuredParams(RULES);
    expect(u.length).toBeGreaterThan(10);
    expect(u).toContainEqual(['SST-F2', 'ext_max_r']);
    expect(u).toContainEqual(['SST-F6', 'spread_max_r']);
    expect(u).toContainEqual(['SST-5W', 'total_range_max_pct']);
    expect(u).not.toContainEqual(['SST-F6', 'stop_max_pct']);
  });
  it('N: rules that do not parse are null', () => {
    expect(parseRules({ rules: [] })).toBeNull();
    expect(parseRules(null)).toBeNull();
  });
});

describe('Broken Trend helpers', () => {
  const bt = () => sec(COR(), '5').pool;
  it('chips come from the served by_chip keys; opening values from the row', () => {
    const c = btChips(bt());
    expect(c.w.length).toBeGreaterThan(1);
    expect(c.l.length).toBeGreaterThan(1);
    expect(c.w).toContain(c.wOpen);
    expect(c.l).toContain(c.lOpen);
  });
  it('at the opening chips each name sits in its served section, in BT order', () => {
    const c = btChips(bt());
    const g = btGroups(bt(), c.wOpen, c.lOpen, BT_EITHER, BT_ANY);
    const codes = g.groups.map((x) => x.code);
    expect(codes).toEqual(['1', '2', '3b', '4'].filter((x) => codes.includes(x)));
    expect(g.groups.find((x) => x.code === '1')!.rows.map((r) => r.symbol)).toEqual(['ONDS']);
    expect(g.groups.find((x) => x.code === '1')!.text).toBe('Under a falling 200-day average. Not a SEPA buy.');
    expect(g.notListed).toBe(0);
  });
  it('N: a name whose section at the chosen chips is a skip is counted, not listed', () => {
    const rows = clone(bt());
    const c = btChips(rows);
    rows[0].by_chip![c.wOpen!][c.lOpen!] = 'no_recent_reclaim';
    const g = btGroups(rows, c.wOpen, c.lOpen, BT_EITHER, BT_ANY);
    expect(g.notListed).toBe(1);
    expect(g.groups.flatMap((x) => x.rows).map((r) => r.symbol)).not.toContain(rows[0].symbol);
  });
  it('the passed-count control filters, and its options come from the rows', () => {
    const opts = btPassedOptions(bt());
    expect(opts.length).toBeGreaterThan(1);
    const top = opts[0].value;
    const c = btChips(bt());
    const g = btGroups(bt(), c.wOpen, c.lOpen, BT_EITHER, top);
    expect(g.filtered).toBeGreaterThan(0);
  });
  it('the fast average is labelled ours, its number read from the served rules', () => {
    expect(oursLine(RULES)).toBe('The 35-day average is our experimental metric, not a Minervini rule.');
    expect(oursLine(null)).toBe('The fast average is our experimental metric, not a Minervini rule.');
  });
});
