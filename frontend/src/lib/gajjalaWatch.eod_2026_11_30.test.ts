/* 🌆 👀 Watch — end-of-session seats baked into the 🤖 rows, the lib (2026-11-30, spec onwatch §3.5 / §4 WP-C).
 * Ajay 2026-11-30: "Don't add it as a separate tab but bake them in to watch list.. Its just a criteraia..". The server
 * serves the seats under `row.auto` with `why: "eod"` (inside 🤖), their served `reason_text` / `title`, an `info.eod_text`
 * ⓘ line and an `eod` head. Here: the marker, the parser (keys set ONLY when served — the 11-17 auto fixture byte-equal),
 * the head + its fault line, the live order 👤/🎯/🤖 → ✅ → 🌆 → ⛔🩳🔒 [C9], his pick (a 🌆 row never joins). NEGATIVES:
 * junk why / blank words → no marker / null; no 🌆 row → the 11-25 live list exactly; no b-word / admin email in the block. */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/gajjala_watch_board_2026_11_15.json';
import autoFixture from '../components/__fixtures__/gajjala_watch_board_auto_2026_11_17.json';
import goldSissr from './__fixtures__/ggwSiSsr.golden.json';
import libSrc from './gajjalaWatch.ts?raw';
import {
  GGW_EOD_WHY, GGW_RULES_WHY, GGW_SISSR_WHY, ggwEodWarn, ggwIsEodRow, ggwIsRulesRow, ggwIsSissrRow, ggwJoinable,
  ggwLiveSymbols, parseEodHead, parseGgw,
  type GgwBoard,
} from './gajjalaWatch';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;
const gb = (raw: any) => parseGgw(raw) as GgwBoard;
const APLUS = { tag: '🎯', text: 'served-aplus', title: null, items: [] };
const AUTO = (why: unknown, o: Record<string, unknown> = {}) => ({ tag: '🤖', text: `served-auto-${String(why)}`, why, ...o });
const EOD = (sym: string) => AUTO('eod', { reason_text: `served-reason-${sym}`, title: `served-title-${sym}` });
const ORG = (group: string) => ({ group, when: { text: `served-when-${group}` }, setup: null, ran: null, past_winner: null });
function rowRaw(sym: string, group: string, o: Record<string, unknown> = {}): any {
  const base = clone(RAW.rows[2]);
  base.symbol = sym;
  return { ...base, auto: null, aplus: null, added_at: null, org: ORG(group), ...o };
}
/** interleaved on purpose: S1 E1 R1 H1 E2 AU1 AP1 */
function mixedRaw(): any {
  const b = clone(RAW);
  b.rows = [
    rowRaw('S1', 'sissr', { auto: AUTO('sissr') }), rowRaw('E1', 'auto', { auto: EOD('E1') }),
    rowRaw('R1', 'rules', { auto: AUTO('rules') }), rowRaw('H1', 'yours'), rowRaw('E2', 'auto', { auto: EOD('E2') }),
    rowRaw('AU1', 'auto', { auto: AUTO('potential') }), rowRaw('AP1', 'aplus', { auto: AUTO('aplus'), aplus: APLUS }),
  ];
  return b;
}

describe('🌆 the served marker', () => {
  it('GGW_EOD_WHY is the served "eod"; only the 🌆 rows read true', () => {
    expect(GGW_EOD_WHY).toBe('eod');
    expect([GGW_RULES_WHY, GGW_SISSR_WHY]).not.toContain(GGW_EOD_WHY);
    const b = gb(mixedRaw());
    expect(b.rows.filter(ggwIsEodRow).map((r) => r.symbol)).toEqual(['E1', 'E2']);
    for (const r of b.rows.filter(ggwIsEodRow)) { expect(ggwIsRulesRow(r)).toBe(false); expect(ggwIsSissrRow(r)).toBe(false); }
  });
  it('NEGATIVE: junk why ("EOD", " eod", "eod ", 3, null, absent) and his row (auto null) → NOT 🌆', () => {
    for (const junk of ['EOD', ' eod', 'eod ', 3, null, undefined]) {
      const raw = mixedRaw();
      const auto: any = { tag: '🤖', text: 'served-auto-junk', reason_text: 'served-reason' };
      if (junk !== undefined) auto.why = junk;
      raw.rows[1] = rowRaw('E1', 'auto', { auto });
      expect(ggwIsEodRow(gb(raw).rows[1]), String(junk)).toBe(false);
    }
    expect(ggwIsEodRow({ auto: null })).toBe(false);
    expect(ggwIsEodRow({})).toBe(false);
  });
});

describe('🌆 the parser — keys set ONLY when served', () => {
  it('reason_text / title kept verbatim when served', () => {
    const e = gb(mixedRaw()).rows[1].auto!;
    expect(e.reason_text).toBe('served-reason-E1');
    expect(e.title).toBe('served-title-E1');
    expect(e.why).toBe('eod');
  });
  it('NEGATIVE: blank / junk → null (the key kept); absent → no key', () => {
    for (const junk of ['', '  ', 3, [], {}, null]) {
      const raw = mixedRaw();
      raw.rows[1].auto.reason_text = junk;
      raw.rows[1].auto.title = junk;
      const a = gb(raw).rows[1].auto!;
      expect(a.reason_text, JSON.stringify(junk)).toBeNull();
      expect(a.title, JSON.stringify(junk)).toBeNull();
    }
    const a = gb(mixedRaw()).rows[5].auto!;
    expect('reason_text' in a).toBe(false);
    expect('title' in a).toBe(false);
  });
  it('NEGATIVE: the 11-17 auto fixture parses byte-equal — no reason_text / title / eod / eod_text key anywhere', () => {
    const b = parseGgw(clone(autoFixture)) as GgwBoard;
    const OLD = ['tag', 'sources', 'source_words', 'text', 'volume_text', 'volume_source', 'added_et', 'added_text',
      'leaving_text', 'remove_title', 'why'];
    const autos = b.rows.map((r) => r.auto).filter((a) => a != null);
    expect(autos.length).toBeGreaterThan(0);
    for (const a of autos) for (const k of Object.keys(a!)) expect(OLD, k).toContain(k);
    expect('eod' in b).toBe(false);
    expect(b.info && 'eod_text' in b.info).toBe(false);
    /* the same payload with junk-free 🌆 keys added parses to exactly the old rows plus those keys */
    const raw = clone(autoFixture) as any;
    raw.info.eod_text = 'served-eod-rule';
    raw.eod = { state: 'ok', n: 0 };
    const n = parseGgw(raw) as GgwBoard;
    expect(JSON.stringify(n.rows)).toBe(JSON.stringify(b.rows));
    expect(n.info?.eod_text).toBe('served-eod-rule');
  });
});

describe('🌆 the head and its fault line', () => {
  it('parseEodHead: served state / n / text; junk → null; negative / NaN n → null', () => {
    expect(parseEodHead({ state: 'ok', n: 9, text: null })).toEqual({ state: 'ok', n: 9, text: null });
    expect(parseEodHead({ state: 'unreadable', n: 0, text: 'served-fault' }))
      .toEqual({ state: 'unreadable', n: 0, text: 'served-fault' });
    for (const junk of [null, 3, 'ok', [], {}, { state: '' }, { state: 3 }]) expect(parseEodHead(junk)).toBeNull();
    expect(parseEodHead({ state: 'ok', n: -1 })!.n).toBeNull();
    expect(parseEodHead({ state: 'ok', n: Number.NaN })!.n).toBeNull();
    const raw = mixedRaw();
    raw.eod = 'junk';
    expect(gb(raw).eod).toBeNull();
    delete raw.eod;
    expect('eod' in gb(raw)).toBe(false);
  });
  it('ggwEodWarn: the served text ONLY on state "unreadable"', () => {
    expect(ggwEodWarn({ eod: { state: 'unreadable', n: 0, text: 'served-fault' } })).toBe('served-fault');
    expect(ggwEodWarn({ eod: { state: 'ok', n: 3, text: 'served-fault' } })).toBeNull();
    expect(ggwEodWarn({ eod: { state: 'off', n: null, text: 'served-fault' } })).toBeNull();
    expect(ggwEodWarn({ eod: { state: 'unreadable', n: 0, text: null } })).toBeNull();
    expect(ggwEodWarn({ eod: null })).toBeNull();
    expect(ggwEodWarn({})).toBeNull();
    expect(ggwEodWarn(null)).toBeNull();
  });
});

describe('🌆 the live order [C9]: 👤 / 🎯 / 🤖 → ✅ → 🌆 → ⛔🩳🔒', () => {
  it('interleaved rows post in that order (served order inside each group)', () => {
    expect(ggwLiveSymbols(gb(mixedRaw()))).toEqual(['H1', 'AU1', 'AP1', 'R1', 'E1', 'E2', 'S1']);
  });
  it('NEGATIVE: no 🌆 row → exactly the 11-25 list (rest → ✅ → ⛔🩳🔒) on the ⛔🩳🔒 golden and the 11-15 board', () => {
    const g = gb(clone(goldSissr as any));
    expect(g.rows.some(ggwIsEodRow)).toBe(false);
    const rest = g.rows.filter((r) => !ggwIsRulesRow(r) && !ggwIsSissrRow(r)).map((r) => r.symbol);
    expect(ggwLiveSymbols(g)).toEqual([...rest, ...g.rows.filter(ggwIsRulesRow).map((r) => r.symbol),
      ...g.rows.filter(ggwIsSissrRow).map((r) => r.symbol)]);
    expect(ggwLiveSymbols(g)).toEqual(['OMH', 'NVDA', 'AAA', 'MMM', 'ZZT', 'RON', 'AKAN', 'GMEX']);
    const old = gb(clone(RAW));
    expect(ggwLiveSymbols(old)).toEqual(old.rows.map((x) => x.symbol));
  });
  it('past the hub cap of 80: every 👤/🤖 and ✅ name first, then 🌆, then ⛔🩳🔒 — ✅ keeps its quotes', () => {
    const b = clone(RAW);
    const mk = (n: number, pre: string, group: string, auto: (s: string) => any) =>
      Array.from({ length: n }, (_x, i) => rowRaw(`${pre}${i}`, group, { auto: auto(`${pre}${i}`) }));
    const o = [...mk(5, 'H', 'yours', () => null), ...mk(13, 'A', 'auto', () => AUTO('potential'))];
    const r = mk(37, 'R', 'rules', () => AUTO('rules'));
    const e = mk(22, 'E', 'auto', EOD);
    const s = mk(10, 'S', 'sissr', () => AUTO('sissr'));
    b.rows = [...e.slice(0, 11), ...s.slice(0, 5), ...o.slice(0, 9), ...r.slice(0, 20), ...e.slice(11), ...o.slice(9),
      ...s.slice(5), ...r.slice(20)];
    const live = ggwLiveSymbols(gb(b));
    expect(live).toHaveLength(87);
    expect(live.slice(0, 18).every((x) => /^[HA]/.test(x))).toBe(true);
    expect(live.slice(18, 55).every((x) => x.startsWith('R'))).toBe(true);
    expect(live.slice(55, 77).every((x) => x.startsWith('E'))).toBe(true);
    expect(live.slice(77).every((x) => x.startsWith('S'))).toBe(true);
    expect(live.slice(0, 80).filter((x) => x.startsWith('R'))).toHaveLength(37);   // ✅ keeps every quote
    expect(live.slice(80).every((x) => x.startsWith('S'))).toBe(true);              // the refused tail is ⛔🩳🔒 first
  });
});

describe('🌆 his pick', () => {
  it('a 🌆 row never joins (ggwJoinable false); NEGATIVE control: his row joins', () => {
    const b = gb(mixedRaw());
    for (const s of ['E1', 'E2']) expect(ggwJoinable(b.rows.find((r) => r.symbol === s)!)).toBe(false);
    expect(ggwJoinable(b.rows.find((r) => r.symbol === 'H1')!)).toBe(true);
  });
});

describe('🌆 words', () => {
  it('NEGATIVE: the lib\'s 🌆 block types no b-word, no admin email, no sentence', () => {
    const a = libSrc.indexOf('// ── 🌆 end-of-session seats');
    const z = libSrc.indexOf('// ── end 🌆 ──');
    expect(a).toBeGreaterThan(0);
    expect(z).toBeGreaterThan(a);
    const block = libSrc.slice(a, z);
    expect(block).not.toMatch(/[Bb]ounce/);
    expect(block).not.toMatch(/@\w+\.\w+/);
    expect(block).not.toMatch(/[Bb]uy/);
    /* the only string literal in the code (outside comments) is the served marker */
    const code = block.split('\n').filter((l) => !/^\s*(\/\/|\/\*|\*)/.test(l)).join('\n');
    expect((code.match(/'[^']*'/g) ?? []).filter((x) => x !== "'eod'" && x !== "'unreadable'")).toEqual([]);
  });
});
