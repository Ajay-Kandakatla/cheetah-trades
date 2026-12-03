/* 🌙 👀 Watch — the EOD-potentials keys in parseGgw (2026-12-02, SPEC eodpot REV 2 §3.4 / §3.5 / §4 WP fe-lib).
 * Ajay 2026-12-02: "Can you add a tag or make the potentials to watch list EOD automatically.. Use this space".
 * Three optional keys only — `row.eodpot`, `board.eodpot`, `info.eodpot_text` — each present ONLY when served.
 * NEGATIVES: an older payload (no key) parses deep-equal to today's parse with no new key anywhere; a junk row tag → no
 * key; [C8] ggwJoinable / ggwLiveSymbols equal with and without `row.eodpot` for a 👤, 🎯, 🤖, 🌆, ✅ and ⛔🩳🔒 row; the
 * lib exports no GGW_EODPOT_WHY and no ggwIsEodPotRow. */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/gajjala_watch_board_2026_11_15.json';
import autoFixture from '../components/__fixtures__/gajjala_watch_board_auto_2026_11_17.json';
import goldSissr from './__fixtures__/ggwSiSsr.golden.json';
import * as lib from './gajjalaWatch';
import { ggwJoinable, ggwLiveSymbols, parseGgw, type GgwBoard } from './gajjalaWatch';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;
const gb = (raw: any) => parseGgw(raw) as GgwBoard;
/* the fixtures of gajjalaWatch.eod_2026_11_30.test.ts, re-used */
const APLUS = { tag: '🎯', text: 'served-aplus', title: null, items: [] };
const AUTO = (why: unknown, o: Record<string, unknown> = {}) => ({ tag: '🤖', text: `served-auto-${String(why)}`, why, ...o });
const EOD = (sym: string) => AUTO('eod', { reason_text: `served-reason-${sym}`, title: `served-title-${sym}` });
const ORG = (group: string) => ({ group, when: { text: `served-when-${group}` }, setup: null, ran: null, past_winner: null });
function rowRaw(sym: string, group: string, o: Record<string, unknown> = {}): any {
  const base = clone(RAW.rows[2]);
  base.symbol = sym;
  return { ...base, auto: null, aplus: null, added_at: null, org: ORG(group), ...o };
}
/** 👤 H1 · 🎯 AP1 · 🤖 AU1 · 🌆 E1 / E2 · ✅ R1 · ⛔🩳🔒 S1 (interleaved) */
function mixedRaw(): any {
  const b = clone(RAW);
  b.rows = [
    rowRaw('S1', 'sissr', { auto: AUTO('sissr') }), rowRaw('E1', 'auto', { auto: EOD('E1') }),
    rowRaw('R1', 'rules', { auto: AUTO('rules') }), rowRaw('H1', 'yours'), rowRaw('E2', 'auto', { auto: EOD('E2') }),
    rowRaw('AU1', 'auto', { auto: AUTO('potential') }), rowRaw('AP1', 'aplus', { auto: AUTO('aplus'), aplus: APLUS }),
  ];
  return b;
}
const TAG = (sym: string, live = true) => ({ text: `served-chip-${sym}`, title: `served-hover-${sym}`, live });
const ITEM = (sym: string) => ({
  symbol: sym, setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', kind: 'armed', live: true, trigger: 2.09,
  stop: 2.02, at_et: '17:31', text: `served-card-${sym}`, url: `/chart-maps?x=${sym}`,
});
const BLOCK = (syms: string[]) => ({
  state: 'ok', base: '2026-12-02', lead: 'served-lead', title: `served-title · ${syms.length}`, n: syms.length,
  items: syms.map(ITEM), skipped_text: 'served-skipped',
});
/** the same payload with every 🌙 key served */
function withEodPot(raw: any, syms: string[]): any {
  const b = clone(raw);
  for (const r of b.rows) if (syms.includes(r.symbol)) r.eodpot = TAG(r.symbol);
  b.eodpot = BLOCK(syms);
  b.info = { ...(b.info ?? {}), eodpot_text: 'served-eodpot-rule' };
  return b;
}
const ALL = ['H1', 'AP1', 'AU1', 'E1', 'E2', 'R1', 'S1'];

describe('🌙 parseGgw — NEGATIVE: an older payload parses deep-equal to today, with no 🌙 key anywhere', () => {
  for (const [name, raw] of [['11-15 board', RAW], ['11-17 auto', autoFixture], ['⛔🩳🔒 golden', goldSissr],
    ['mixed rows', mixedRaw()]] as const) {
    it(name, () => {
      const b = gb(clone(raw));
      expect('eodpot' in b).toBe(false);
      expect(b.info == null || !('eodpot_text' in b.info)).toBe(true);
      for (const r of b.rows) expect('eodpot' in r, r.symbol).toBe(false);
      expect(b.rows.length).toBeGreaterThan(0);
      /* the 🌙 keys served → exactly today's parse plus those three keys */
      const syms = b.rows.map((r) => r.symbol);
      const n = gb(withEodPot(raw, syms));
      const strip = (x: GgwBoard): any => {
        const y: any = clone(x);
        delete y.eodpot;
        if (y.info) delete y.info.eodpot_text;
        for (const r of y.rows) delete r.eodpot;
        return y;
      };
      expect(strip(n)).toEqual(clone(b));
      expect(JSON.stringify(strip(n))).toBe(JSON.stringify(b));
    });
  }
});

describe('🌙 parseGgw — served keys → typed values', () => {
  it('board.eodpot, info.eodpot_text and the row chips', () => {
    const b = gb(withEodPot(mixedRaw(), ['H1', 'E1']));
    expect(b.eodpot?.state).toBe('ok');
    expect(b.eodpot?.items.map((i) => i.symbol)).toEqual(['H1', 'E1']);
    expect(b.eodpot?.n).toBe(2);
    expect(b.eodpot?.skipped_text).toBe('served-skipped');
    expect(b.info?.eodpot_text).toBe('served-eodpot-rule');
    expect(b.rows.find((r) => r.symbol === 'H1')!.eodpot).toEqual(TAG('H1'));
    expect(b.rows.find((r) => r.symbol === 'E1')!.eodpot).toEqual(TAG('E1'));
    for (const s of ['AP1', 'AU1', 'E2', 'R1', 'S1']) expect('eodpot' in b.rows.find((r) => r.symbol === s)!, s).toBe(false);
  });
  it('an unreadable block keeps its served text', () => {
    const raw = mixedRaw();
    raw.eodpot = { state: 'unreadable', text: 'served-fault' };
    expect(gb(raw).eodpot).toMatchObject({ state: 'unreadable', text: 'served-fault', items: [] });
  });
  it('NEGATIVE: a junk row tag → the key absent', () => {
    for (const junk of [null, 3, 'served-chip', [], {}, { text: '' }, { text: '  ' }, { title: 'x', live: true }]) {
      const raw = mixedRaw();
      raw.rows[3].eodpot = junk;
      const r = gb(raw).rows[3];
      expect(r.symbol).toBe('H1');
      expect('eodpot' in r, JSON.stringify(junk)).toBe(false);
    }
  });
  it('NEGATIVE: a junk board block → null (key kept); a blank rule → null (key kept)', () => {
    for (const junk of [null, 3, 'ok', [], {}, { state: '' }]) {
      const raw = mixedRaw();
      raw.eodpot = junk;
      raw.info.eodpot_text = '  ';
      const b = gb(raw);
      expect(b.eodpot, JSON.stringify(junk)).toBeNull();
      expect(b.info?.eodpot_text).toBeNull();
    }
  });
});

describe('🌙 [C8] a row carrying eodpot joins, groups and ticks exactly as without it', () => {
  it('ggwJoinable equal with and without row.eodpot for 👤 🎯 🤖 🌆 ✅ ⛔🩳🔒', () => {
    const a = gb(mixedRaw());
    const b = gb(withEodPot(mixedRaw(), ALL));
    expect(b.rows.every((r) => r.eodpot != null)).toBe(true);
    expect(b.rows.map(ggwJoinable)).toEqual(a.rows.map(ggwJoinable));
    /* the expected verdicts themselves (👤 / 🎯 join; 🤖 / 🌆 / ✅ / ⛔🩳🔒 do not) */
    const v = Object.fromEntries(b.rows.map((r) => [r.symbol, ggwJoinable(r)]));
    expect(v).toEqual({ H1: true, AP1: true, AU1: false, E1: false, E2: false, R1: false, S1: false });
  });
  it('ggwLiveSymbols equal with and without row.eodpot (and with a skip set)', () => {
    const a = gb(mixedRaw());
    const b = gb(withEodPot(mixedRaw(), ALL));
    expect(ggwLiveSymbols(b)).toEqual(ggwLiveSymbols(a));
    expect(ggwLiveSymbols(b)).toEqual(['H1', 'AU1', 'AP1', 'R1', 'E1', 'E2', 'S1']);
    const skip = new Set(['rules']);
    expect(ggwLiveSymbols(b, skip)).toEqual(ggwLiveSymbols(a, skip));
    const g = gb(clone(goldSissr as any));
    const gEp = gb(withEodPot(goldSissr, g.rows.map((r) => r.symbol)));
    expect(ggwLiveSymbols(gEp)).toEqual(ggwLiveSymbols(g));
  });
  it('NEGATIVE: the lib exports no GGW_EODPOT_WHY and no ggwIsEodPotRow', () => {
    expect('GGW_EODPOT_WHY' in lib).toBe(false);
    expect('ggwIsEodPotRow' in lib).toBe(false);
    expect(Object.keys(lib).filter((k) => /eodpot/i.test(k))).toEqual([]);
  });
});
