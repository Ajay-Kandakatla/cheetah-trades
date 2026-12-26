/* 👀 Common Watch: parser, clock rule and words (2026-12-26, common_watch build contract §2, §8). */
import { describe, expect, it } from 'vitest';
import stateNow from '../../../backend/tests/fixtures/common_watch/state_now.json?raw';
import fixture from '../test/fixtures/common_watch.json';
import {
  CW_CARDS_MAX, CW_STATUS_WORDS, CW_WORDS, CW_OWN_PARAMS, CW_VIEW_PARAM, CW_SUB_PARAM, cwAsOf, cwAutoOpen, cwBlockOf, cwCounts, cwDay, cwExpiredKeys, cwFocusId, cwPx, cwSlot, cwSources, cwStateNow, cwTabText, cwWhen,
  parseCommonWatch, type CwData,
} from './commonWatch';
import { GGW_FOCUS_PARAM } from './gajjalaWatch';
import { NEW_FEATURES } from './newFeatures';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const raw = (): Any => JSON.parse(JSON.stringify(fixture.on));
const on = (edit: (r: Any) => void = () => {}): CwData => { const r = raw(); edit(r); return parseCommonWatch(r)!; };
const src = (d: CwData, key: string) => cwSources(d).find((s) => s.key === key)!;
const at = (iso: string) => Date.parse(iso);

describe('parseCommonWatch', () => {
  it('reads the served answer: two blocks, seven sources, in order', () => {
    const d = on();
    expect(d.blocks.map((b) => b.title)).toEqual(['Intraday', 'Swing']);
    expect(cwSources(d).map((s) => s.key)).toEqual(['gajjala', 'luk', 'stockfessor', 'minervini', 'bnf', 'antonacci', 'patterns']);
    expect(d.poll_ms).toBe(5000);
  });
  it.each([
    ['off', { state: 'off' }], ['owner only', { state: 'owner_only', reason: 'x', title: 'y' }], ['error', { state: 'error' }],
    ['{}', {}], ['null', null], ['a list', []], ['words', 'on'], ['on without blocks', { ...raw(), blocks: [] }],
    ['on without a head', { ...raw(), head: null }], ['on without a clock', { ...raw(), server_now: 'soon' }],
    ['on with blocks of junk', { ...raw(), blocks: [{ key: 'a', title: 'A', sources: [{}, null] }] }],
  ])('NEGATIVE: %s is not an answer', (_n, v) => { expect(parseCommonWatch(v)).toBeNull(); });
  it('NEGATIVE: a row with an unknown state or no symbol is dropped; an unknown status reads error', () => {
    const d = on((r) => {
      r.blocks[0].sources[0].cards[0].state = 'aplus';
      r.blocks[0].sources[0].cards[1].symbol = '';
      r.blocks[0].sources[1].status = 'fine';
    });
    expect(src(d, 'gajjala').cards).toEqual([]);
    expect(src(d, 'luk').status).toBe('error');
  });
  it('at most five cards, whatever is sent; the total keeps the truth', () => {
    const d = on((r) => {
      const s = r.blocks[0].sources[0];
      s.cards = Array.from({ length: 8 }, (_, i) => ({ ...s.cards[1], symbol: `N${i}`, setup_key: `k${i}` }));
      s.list_total = 8;
    });
    expect(CW_CARDS_MAX).toBe(5);
    expect(src(d, 'gajjala').cards.map((r) => r.symbol)).toEqual(['N0', 'N1', 'N2', 'N3', 'N4']);
    expect(src(d, 'gajjala').list_total).toBe(8);
  });
  it('NEGATIVE: "A+" on a row that is not confirmed, or in history, is never printed', () => {
    const d = on((r) => {
      Object.assign(r.blocks[0].sources[0].cards[1], { state: 'observed', state_label: 'A+' });
      r.blocks[0].sources[0].history = { title: 'History · Thursday 12-24', total: 1, rows: [{ symbol: 'ZZZZ', state_label: 'A+ triggered' }] };
    });
    expect(src(d, 'gajjala').cards[1].state_label).toBe('observed');
    expect(src(d, 'gajjala').history!.rows[0].label).toBe('session ended');
    expect(src(d, 'gajjala').cards[0].state_label).toBe('A+');
  });
  it('NEGATIVE: a link out of the app is dropped', () => {
    const d = on((r) => { r.gg_watch.to = 'https://example.test/'; r.blocks[0].sources[0].tab.to = '//example.test'; });
    expect(d.gg_watch).toBeNull();
    expect(src(d, 'gajjala').tab).toBeNull();
  });
  it('the also badges carry the side', () => {
    const d = on((r) => {
      r.blocks[0].sources[0].cards[0].also = [{ source: 'luk', name: 'Luk (shadow)', side: 'short' }];
      r.blocks[0].sources[0].cards[0].also_setups = [{ setup: 'bull_flag', setup_words: 'Bull Flag', side: 'long' }];
    });
    expect(src(d, 'gajjala').cards[0].also).toEqual(['Luk (shadow) ↓']);
    expect(src(d, 'gajjala').cards[0].also_setups).toEqual(['Bull Flag ↑']);
  });
});

describe('the clock: one rule in two languages (contract §2.4)', () => {
  const cases: Any[] = JSON.parse(stateNow);   // the file the Python test reads
  it('the shared fixture has its cases', () => { expect(cases.length).toBeGreaterThanOrEqual(8); });
  it.each(cases.map((c) => [c.name, c]))('%s', (_n, c) => {
    const row = { state: c.state, state_label: 'x', fresh_until: c.fresh_until, fold: null, is_top: true };
    const out = cwStateNow(row, at(c.now));
    expect(out.state).toBe(c.expect);
    if (c.expect === c.state) expect(out).toBe(row);
    else expect(out).toMatchObject({ state_label: 'missed: the window passed', fold: 'stale', is_top: false });
  });
  it('NEGATIVE: a clock nobody can read fails closed', () => {
    expect(cwStateNow({ state: 'confirmed', fresh_until: 'later' }, 0).state).toBe('missed');
    expect(cwStateNow({ state: 'armed', fresh_until: 'later' }, 0).state).toBe('missed');
  });
  it('330 s holds, 331 s does not, with no new answer', () => {
    const d = on();
    expect(cwAsOf(d, at('2026-12-28T11:05:30-05:00'))).toBe(d);
    const late = cwAsOf(d, at('2026-12-28T11:05:31-05:00'));
    expect(src(late, 'gajjala').cards[0]).toMatchObject({ state: 'missed', is_top: false });
    expect(src(late, 'luk')).toBe(src(d, 'luk'));
    expect(cwExpiredKeys(d, at('2026-12-28T11:05:31-05:00'))).toBe('gajjala:2026-12-28|AAAA|gajjala|long|kiss_fly');
  });
});

describe('the top slot', () => {
  it('a confirmed pick fills it; after its window it says so', () => {
    const d = on();
    expect(cwSlot(src(d, 'gajjala')).row!.symbol).toBe('AAAA');
    const late = cwAsOf(d, at('2026-12-28T11:06:00-05:00'));
    expect(cwSlot(src(late, 'gajjala'))).toEqual({ row: null, text: 'No qualified setup: the window passed' });
  });
  it('an empty slot carries its served reason', () => {
    expect(cwSlot(src(on(), 'luk'))).toEqual({ row: null, text: 'No qualified setup: 1 needs a deal check' });
  });
  it('NEGATIVE: a list-only source, an observed row, a wrong key or an unread source never fills it', () => {
    const slot = (edit: (s: Any) => void) => cwSlot(src(on((r) => edit(r.blocks[0].sources[0])), 'gajjala'));
    expect(slot((s) => { s.top.can_hold = false; }).row).toBeNull();
    expect(slot((s) => { s.cards[0].state = 'observed'; }).row).toBeNull();
    expect(slot((s) => { s.cards[0].is_top = false; }).row).toBeNull();
    expect(slot((s) => { s.top.setup_key = 'other'; }).row).toBeNull();
    const dead = slot((s) => { s.status = 'stale'; s.top.reason = 'read is stale'; });
    expect(dead).toEqual({ row: null, text: 'read is stale' });
  });
  it('NEGATIVE: an unread source never says "No qualified setup"', () => {
    for (const status of ['stale', 'no_data', 'building', 'not_running', 'error']) {
      const s = src(on((r) => { Object.assign(r.blocks[0].sources[0], { status, cards: [] }); r.blocks[0].sources[0].top = { can_hold: true }; }), 'gajjala');
      expect(cwSlot(s).text).not.toContain(CW_WORDS.none);
      expect(cwSlot(s).text).toBe(CW_STATUS_WORDS[s.status]);
    }
  });
});

describe('the subviews and their sections (layout L1-L4)', () => {
  const calm = (r: Any) => { r.blocks[0].sources[0].top = { can_hold: true, reason: 'x' }; };
  const opened = (a: ReturnType<typeof cwAutoOpen>) => Object.keys(a).filter((k) => a[k].open);
  it('the subview: Swing by name, anything else is the first one', () => {
    const d = on();
    expect(cwBlockOf(d, 'swing').key).toBe('swing');
    for (const k of [null, '', 'intraday', 'SWING', 'junk']) expect(cwBlockOf(d, k).key).toBe('intraday');
  });
  it('a pick in the other subview is said on its button; none, or the one on screen, is not', () => {
    const [day, swing] = on().blocks;
    expect([cwTabText(day, false), cwTabText(day, true), cwTabText(swing, false)]).toEqual(['Intraday · 1 pick', 'Intraday', 'Swing']);
    expect(cwTabText({ ...day, sources: [day.sources[0], day.sources[0]] }, false)).toBe('Intraday · 2 picks');
    const late = cwAsOf(on(), at('2026-12-28T11:06:00-05:00'));
    expect(cwTabText(late.blocks[0], false)).toBe('Intraday');           // its window passed: no pick any more
  });
  it('counts come from the served totals, not from the rows sent', () => {
    const d = on((r) => { r.blocks[0].sources[0].list_total = 27; r.blocks[0].sources[1].history = { title: 'History', total: 374, rows: [] }; });
    expect(cwCounts(src(d, 'gajjala'))).toBe('2 of 27 listed · 41 in folds');
    expect(cwCounts(src(d, 'luk'))).toBe('1 of 1 listed · history 374');
    expect(cwCounts(src(d, 'minervini'))).toBe('0 listed · 376 in folds');
    expect(cwCounts(src(d, 'patterns'))).toBe('20 in folds');            // stale: its list is not a zero
  });
  it('blocked cards are counted as blocked, never as listed; the fold total stays whole', () => {
    const drawn = (n: number, total: unknown) => on((r) => {
      const s = r.blocks[1].sources[0], row = s.folds[0].rows[0];
      s.cards = Array.from({ length: n }, (_, i) => ({ ...row, symbol: `B${i}`, setup_key: `b${i}` }));
      s.blocked_total = total;
    });
    expect(cwCounts(src(drawn(5, 27), 'minervini'))).toBe('0 ready · 5 of 27 blocked shown · 376 in folds');
    expect(src(drawn(5, 27), 'minervini').list_total).toBe(0);
    expect(cwCounts(src(drawn(0, 27), 'minervini'))).toBe('0 listed · 376 in folds');       // none drawn: nothing to claim
    for (const junk of [undefined, null, 'x', -3, 0]) expect(cwCounts(src(drawn(2, junk), 'minervini'))).toBe('2 of 2 listed · 376 in folds');
  });
  it('NEGATIVE: a source nobody read has no zeros', () => {
    for (const k of ['stockfessor', 'bnf', 'antonacci']) expect(cwCounts(src(on(), k))).toBeNull();
  });
  it('default: the section with a top pick; no pick, the first with cards; no cards, none', () => {
    expect(opened(cwAutoOpen({}, on()))).toEqual(['gajjala']);
    expect(opened(cwAutoOpen({}, on((r) => { calm(r); r.blocks[0].sources[0].cards = []; })))).toEqual(['luk']);
    expect(opened(cwAutoOpen({}, on((r) => { calm(r); for (const s of r.blocks[0].sources) s.cards = []; })))).toEqual([]);
  });
  it('decided once: the same object on the next answer, and cards arriving later open nothing', () => {
    const none = cwAutoOpen({}, on((r) => { calm(r); r.blocks[0].sources[0].cards = []; r.blocks[0].sources[1].cards = []; }));
    expect(cwAutoOpen(none, on(calm))).toBe(none);
    const a = cwAutoOpen({}, on());
    expect(cwAutoOpen(a, on())).toBe(a);
  });
  it('a NEW top pick opens its section; a pick that goes away closes nothing', () => {
    const luk = cwAutoOpen({}, on((r) => { calm(r); r.blocks[0].sources[0].cards = []; }));
    const both = cwAutoOpen(luk, on());
    expect(opened(both).sort()).toEqual(['gajjala', 'luk']);
    expect(cwAutoOpen(both, on(calm))).toBe(both);
  });
  it('on a poll a section above an open one stays closed; below it, in the other subview, or on page load it opens', () => {
    const luk = cwAutoOpen({}, on((r) => { calm(r); r.blocks[0].sources[0].cards = []; }));
    const screen = (block: string, ...open: string[]) => ({ block, isOpen: (k: string) => open.includes(k) });
    const kept = cwAutoOpen(luk, on(), screen('intraday', 'luk'));
    expect(opened(kept)).toEqual(['luk']);
    expect(cwAutoOpen(kept, on(), screen('intraday'))).toBe(kept);       // that pick was answered: it does not open later
    for (const now of [screen('intraday'), screen('intraday', 'gajjala'), screen('swing', 'luk'), undefined]) {
      expect(opened(cwAutoOpen(luk, on(), now)).sort()).toEqual(['gajjala', 'luk']);
    }
  });
  it('NEGATIVE: a new pick in a section the page had open does not close it', () => {
    const a = cwAutoOpen({}, on());
    const b = cwAutoOpen(a, on((r) => { const s = r.blocks[0].sources[0]; s.cards[0].setup_key = 'new'; s.top.setup_key = 'new'; }),
      { block: 'intraday', isOpen: () => true });
    expect(b.gajjala).toEqual({ open: true, pick: 'new' });
  });
  it('no pick: the default waits for every earlier list still building, then goes by the page\'s order', () => {
    const swing = (r: Any, ...ready: string[]) => {
      const card = { symbol: 'ZZZZ', state: 'observed' };
      for (const s of r.blocks[1].sources) Object.assign(s, ready.includes(s.key) ? { status: 'last_session', cards: [card] } : { status: 'building', cards: [] });
    };
    const load = cwAutoOpen({}, on((r) => swing(r)));
    const bnf = cwAutoOpen(load, on((r) => swing(r, 'bnf')));
    expect(bnf).toBe(load);
    const all = cwAutoOpen(bnf, on((r) => swing(r, 'minervini', 'bnf', 'antonacci', 'patterns')));
    expect([all.minervini.open, all.bnf.open, all.antonacci.open, all.patterns.open]).toEqual([true, false, false, false]);
    /* the earlier list ends with nothing (or fails): the next one with cards opens then */
    for (const end of [{ status: 'last_session', cards: [] }, { status: 'error', cards: [] }]) {
      const next = cwAutoOpen(bnf, on((r) => { swing(r, 'bnf'); Object.assign(r.blocks[1].sources[0], end); }));
      expect(next.bnf.open).toBe(true);
    }
  });
  it('a pick does not wait for an earlier list still building', () => {
    const a = cwAutoOpen({}, on((r) => {
      const [g, l] = r.blocks[0].sources;
      Object.assign(g, { status: 'building', cards: [] });
      Object.assign(l.cards[0], { is_top: true, state: 'armed' });
      l.top = { can_hold: true, setup_key: l.cards[0].setup_key };
    }));
    expect(opened(a)).toEqual(['luk']);
  });
  it('a list still building is decided when it arrives', () => {
    const a = cwAutoOpen({}, on());
    expect(a.antonacci).toBeUndefined();
    const b = cwAutoOpen(a, on((r) => { Object.assign(r.blocks[1].sources[2], { status: 'last_session', cards: [{ symbol: 'ZZZZ', state: 'observed' }] }); }));
    expect(b.antonacci.open).toBe(true);
  });
});

describe('words', () => {
  it('prices: two decimals, up to four under a dollar', () => {
    expect([4.2, 31, 0.31, 0.3, 0.3101, 0.312, null].map(cwPx)).toEqual(['4.20', '31.00', '0.31', '0.30', '0.3101', '0.312', '—']);
    /* half up on the printed number, like the server's sentence beside it (170.795 read "170.79" on the first real page) */
    expect([170.795, 1.005, 0.99996, 9.8571].map(cwPx)).toEqual(['170.80', '1.01', '1.00', '9.86']);
  });
  it('times are New York; a bare date never shifts', () => {
    expect(cwWhen('2026-12-24T20:01:01-05:00')).toBe('12-24 20:01 ET');
    expect(cwWhen('2026-12-25T01:01:01+00:00')).toBe('12-24 20:01 ET');
    expect(cwWhen('2026-12-24')).toBe('12-24');
    expect(cwDay('2026-12-24')).toBe('Thursday 12-24');
    expect([cwWhen('soon'), cwWhen(null), cwDay(null)]).toEqual([null, null, null]);
  });
  it('the seven status words are distinct', () => { expect(new Set(Object.values(CW_STATUS_WORDS)).size).toBe(7); });
  it('focus finds a card by ticker, either class separator', () => {
    const d = on((r) => { r.blocks[0].sources[0].cards[1].symbol = 'BRK.B'; });
    expect(cwFocusId(d, 'brk-b')).toBe('cw-gajjala-BRK.B');
    expect(cwFocusId(d, 'CCCC')).toBeNull();     // a fold row is not a card
  });
  it('NEGATIVE: a 🚩 tap never lands on another strategy\'s card for the same name', () => {
    const d = on((r) => {
      const card = r.blocks[0].sources[0].cards[1];
      r.blocks[1].sources[0].cards = [{ ...card, symbol: 'ZZZZ', setup_key: 'z' }, { ...card, setup_key: 'b' }];
    });
    expect(cwFocusId(d, 'ZZZZ')).toBeNull();
    expect(cwFocusId(d, 'DDDD')).toBeNull();                  // Luk's own card
    expect(cwFocusId(d, 'BBBB')).toBe('cw-gajjala-BBBB');     // on both: his
  });
  it('the params it owns: the two the gate reads and the subview', () => {
    expect(CW_OWN_PARAMS).toEqual([CW_VIEW_PARAM, GGW_FOCUS_PARAM, CW_SUB_PARAM]);
  });
});

describe('the ✨ entry', () => {
  it('sits right after the Antonacci Top 10, says display only, and claims nothing', () => {
    const ids = NEW_FEATURES.map((f) => f.id);
    const i = ids.indexOf('common-watch-2026-12-26');
    expect(ids[i - 1]).toBe('antonacci-top10-2026-12-25');
    const f = NEW_FEATURES[i];
    expect(f.route).toBe('/chart-maps?tab=gajjala_watch');
    expect(f.label).toContain('Display only, no proven edge');
    expect(f.label).not.toMatch(/bounc|@/i);
  });
});
