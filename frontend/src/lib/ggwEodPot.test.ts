/* 🌙 2026-12-02 (SPEC eodpot REV 2 §3.5, WP fe-lib) — the EOD-potentials parser and its helpers. Ajay: "Can you add a
 * tag or make the potentials to watch list EOD automatically.. Use this space". NEGATIVES: junk / no state → null; an
 * item without symbol / text dropped; a non-finite number → null; a level-free item parses; absent / empty / unreadable
 * → nothing visible; the module types no word, no b-word, no admin email, no fetch. */
import { describe, expect, it } from 'vitest';
import libSrc from './ggwEodPot.ts?raw';
import {
  ggwEodPotShown, ggwEodPotVisible, ggwEodPotWarn, parseGgwEodPot, parseGgwEodPotTag, type GgwEodPot,
} from './ggwEodPot';

const ARMED = {
  symbol: 'LVWR', setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', kind: 'armed', live: true,
  trigger: 2.09, stop: 2.02, at_et: '17:31', text: 'served-armed-text', url: '/chart-maps?x=LVWR',
};
const BUILDING = {
  symbol: 'BGLC', setup: 'bull_flag', emoji: '🚩', label: 'Bull flag', kind: 'building', live: true,
  trigger: null, stop: null, at_et: '19:02', text: 'served-building-text', url: null,
};
const BLOCK = {
  state: 'ok', base: '2026-12-02', lead: 'served-lead', title: 'served-title · 2', n: 2, items: [ARMED, BUILDING],
  skipped_text: 'served-skipped',
};
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

describe('🌙 parseGgwEodPot', () => {
  it('an ok block parses to the served values, in served order', () => {
    const b = parseGgwEodPot(clone(BLOCK))!;
    expect(b).toEqual({ ...BLOCK, text: null });
    expect(b.items.map((i) => i.symbol)).toEqual(['LVWR', 'BGLC']);
  });
  it('NEGATIVE: junk / no state → null', () => {
    for (const junk of [null, undefined, 3, 'ok', [], [BLOCK], {}, { state: '' }, { state: '  ' }, { state: 3 },
      { items: [ARMED] }]) {
      expect(parseGgwEodPot(junk), JSON.stringify(junk)).toBeNull();
    }
  });
  it('NEGATIVE: items without a symbol or a text are dropped; junk items dropped; items not an array → []', () => {
    const raw = clone(BLOCK) as any;
    raw.items = [{ ...ARMED, symbol: '' }, { ...ARMED, text: '  ' }, { ...ARMED, symbol: undefined }, null, 3, 'LVWR',
      [ARMED], { ...BUILDING, text: 7 }, ARMED];
    expect(parseGgwEodPot(raw)!.items.map((i) => i.symbol)).toEqual(['LVWR']);
    raw.items = 'junk';
    expect(parseGgwEodPot(raw)!.items).toEqual([]);
    delete raw.items;
    expect(parseGgwEodPot(raw)!.items).toEqual([]);
  });
  it('NEGATIVE: a non-finite / non-number trigger, stop or n → null', () => {
    for (const junk of [Number.NaN, Infinity, -Infinity, '2.09', null, true]) {
      const raw = clone(BLOCK) as any;
      raw.items = [{ ...ARMED, trigger: junk, stop: junk }];
      raw.n = junk;
      const b = parseGgwEodPot(raw)!;
      expect(b.items[0].trigger, String(junk)).toBeNull();
      expect(b.items[0].stop, String(junk)).toBeNull();
      expect(b.n, String(junk)).toBeNull();
    }
  });
  it('a level-free item (trigger / stop null) parses with its served text', () => {
    const b = parseGgwEodPot(clone(BLOCK))!;
    expect(b.items[1]).toEqual(BUILDING);
  });
  it('live is only a served true; NEGATIVE "true" / 1 / absent → false', () => {
    for (const junk of ['true', 1, null, undefined]) {
      const raw = clone(BLOCK) as any;
      raw.items = [{ ...ARMED, live: junk }];
      expect(parseGgwEodPot(raw)!.items[0].live, String(junk)).toBe(false);
    }
    const raw = clone(BLOCK) as any;
    raw.items = [{ ...ARMED, live: false }];
    expect(parseGgwEodPot(raw)!.items[0].live).toBe(false);
  });
  it('unreadable keeps its served text', () => {
    expect(parseGgwEodPot({ state: 'unreadable', text: 'served-fault' })).toEqual({
      state: 'unreadable', base: null, lead: null, title: null, n: null, items: [], text: 'served-fault',
      skipped_text: null,
    });
  });
  it('NEGATIVE: blank / junk words → null', () => {
    const raw = clone(BLOCK) as any;
    for (const k of ['base', 'lead', 'title', 'skipped_text']) raw[k] = '  ';
    raw.items = [{ ...ARMED, setup: 3, emoji: '', label: [], kind: {}, at_et: ' ', url: 9 }];
    const b = parseGgwEodPot(raw)!;
    expect([b.base, b.lead, b.title, b.skipped_text]).toEqual([null, null, null, null]);
    const i = b.items[0];
    expect([i.setup, i.emoji, i.label, i.kind, i.at_et, i.url]).toEqual([null, null, null, null, null, null]);
  });
});

describe('🌙 parseGgwEodPotTag', () => {
  it('the served chip', () => {
    expect(parseGgwEodPotTag({ text: 'served-chip', title: 'served-hover', live: true }))
      .toEqual({ text: 'served-chip', title: 'served-hover', live: true });
    expect(parseGgwEodPotTag({ text: 'served-chip' })).toEqual({ text: 'served-chip', title: null, live: false });
  });
  it('NEGATIVE: no text / junk → null; live "true" → false', () => {
    for (const junk of [null, undefined, 3, 'served-chip', [], {}, { text: '' }, { text: '  ' }, { text: 3 },
      { title: 'served-hover', live: true }]) {
      expect(parseGgwEodPotTag(junk), JSON.stringify(junk)).toBeNull();
    }
    expect(parseGgwEodPotTag({ text: 'x', live: 'true' })!.live).toBe(false);
    expect(parseGgwEodPotTag({ text: 'x', title: '  ' })!.title).toBeNull();
  });
});

describe('🌙 ggwEodPotShown / ggwEodPotVisible / ggwEodPotWarn', () => {
  const ok = parseGgwEodPot(clone(BLOCK))!;
  const empty: GgwEodPot = { ...ok, items: [] };
  const bad = parseGgwEodPot({ state: 'unreadable', text: 'served-fault' })!;
  it('ok → its items in served order, visible', () => {
    expect(ggwEodPotShown(ok).map((i) => i.symbol)).toEqual(['LVWR', 'BGLC']);
    expect(ggwEodPotVisible(ok)).toBe(true);
  });
  it('NEGATIVE: absent / null / empty items / unreadable / another state → nothing shown, not visible', () => {
    for (const b of [undefined, null, empty, bad, { ...ok, state: 'off' }, { ...ok, state: 'OK' }]) {
      expect(ggwEodPotShown(b as any), JSON.stringify(b)).toEqual([]);
      expect(ggwEodPotVisible(b as any), JSON.stringify(b)).toBe(false);
    }
  });
  it('ggwEodPotWarn: the served text ONLY on state "unreadable"', () => {
    expect(ggwEodPotWarn({ eodpot: bad })).toBe('served-fault');
    expect(ggwEodPotWarn({ eodpot: { ...ok, text: 'served-fault' } })).toBeNull();
    expect(ggwEodPotWarn({ eodpot: { ...bad, text: null } })).toBeNull();
    expect(ggwEodPotWarn({ eodpot: null })).toBeNull();
    expect(ggwEodPotWarn({})).toBeNull();
    expect(ggwEodPotWarn(null)).toBeNull();
    expect(ggwEodPotWarn(undefined)).toBeNull();
  });
});

describe('🌙 words', () => {
  it('NEGATIVE: the module types no word (only the two served state keys), no b-word, no admin email, no fetch', () => {
    const code = libSrc.split('\n').filter((l) => !/^\s*(\/\/|\/\*|\*)/.test(l)).join('\n');
    expect((code.match(/'[^']*'/g) ?? []).filter((x) => !["'ok'", "'unreadable'", "'string'", "'number'", "'object'"]
      .includes(x))).toEqual([]);
    expect(code).not.toMatch(/"[^"]*"/);
    expect(code).not.toMatch(/`/);
    expect(libSrc).not.toMatch(/[Bb]ounce/);
    expect(libSrc).not.toMatch(/@\w+\.\w+/);
    expect(code).not.toMatch(/fetch|XMLHttpRequest|POST/);
    expect(code).not.toMatch(/from '\.\/gajjalaWatch'/);
  });
});
