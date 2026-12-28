/* 🔬 Research Watch List: the shape guards and request helpers (2026-12-28, spec §5 R4). Tickers are made up.
 * Negatives: a block that is missing or does not add up is unknown, never met; an answer without its groups is unreadable,
 * never empty; an answer that cannot be read is never taken as saved. */
import { describe, expect, it } from 'vitest';
import {
  RW_NO_ANSWER, RW_OWN_PARAMS, RW_TURNED_AWAY, rwAnswer, rwCut, rwLink, rwNow, rwNowMark, rwPayload, rwQuery, rwRow,
} from './researchWatch';

const part = (key: string, state: string) => ({ key, label: key, state, text: `${key} words`, as_of: '2026-12-24', why: null });
const met = (over: object = {}) => ({ state: 'met', text: 'Meets the cohort rules now', weak_base: false, days_text: 'close of 2026-12-24',
  parts: ['price', 'adr', 'sales', 'etf'].map((k) => part(k, 'pass')), ...over });
const LIMITS = { reason_max: 5, note_max: 9, label_max: 4 };

describe('the "now" label', () => {
  it('keeps a served state that its parts bear out', () => {
    expect(rwNow(met())).toMatchObject({ state: 'met', text: 'Meets the cohort rules now', weak_base: false });
    expect(rwNow(met({ state: 'fail', text: 'Not qualified now: price', parts: [part('price', 'fail')] })).state).toBe('fail');
    expect(rwNow(met({ state: 'unknown', text: 'Cannot tell now: ADR', parts: [part('adr', 'unknown')] })).text).toBe('Cannot tell now: ADR');
  });

  it('NEG: a met that does not add up is unknown, and never prints the served words of a pass', () => {
    const odd = [met({ parts: [] }), met({ parts: null }), met({ text: null }), met({ state: 'pass' }), met({ state: true }), null, 'met', {},
      ...['price', 'adr', 'sales', 'etf'].flatMap((k) => ['unknown', 'fail', 'ok', undefined].map((s) =>
        met({ parts: ['price', 'adr', 'sales', 'etf'].map((x) => (x === k ? { ...part(x, 'pass'), state: s } : part(x, 'pass'))) })))];
    for (const v of odd) {
      const n = rwNow(v);
      expect(n.state).toBe('unknown');
      expect(n.text).toBe('unknown');
      expect(rwNowMark(n)).toBe('?');
    }
    expect(rwNow(met({ state: 'fail', text: 'Not qualified now' })).state).toBe('unknown');      // no part fails
  });

  it('a weak base is kept as true, false or not known, also when the rest cannot be read', () => {
    expect(rwNow(met({ weak_base: 'false' })).weak_base).toBeNull();
    expect(rwNow(met({ text: null, weak_base: true }))).toMatchObject({ state: 'unknown', weak_base: true, text: 'unknown · weak revenue base' });
  });
});

describe('one pin', () => {
  it('NEG: no ticker or no group is no row; every missing block is unknown', () => {
    for (const v of [null, [], {}, { symbol: 'ZZAA' }, { group: 'g' }, { symbol: ' ', group: 'g' }]) expect(rwRow(v)).toBeNull();
    const r = rwRow({ symbol: 'ZZAA', group: 'g', pin: 7, listing: [], now: 'x', strict: { group: 'pass', text: 'fine' }, facts: null })!;
    expect(r.listing.state).toBe('unknown');
    expect(r.strict).toEqual({ group: 'unknown', text: 'unknown' });
    expect(r.pin).toMatchObject({ status: null, reason: null, review_text: 'review unknown', flags: [] });
    expect(r.chart.text).toBe('chart context unknown');
    expect(r.facts.price).toEqual({});
  });

  it('NEG: the facts of another ticker are not shown under this one', () => {
    const r = rwRow({ symbol: 'ZZAA', group: 'g', facts: { symbol: 'ZZBB', price: { value: 3 } } })!;
    expect(r.facts.symbol).toBe('ZZAA');
    expect(r.facts.price).toEqual({});
  });

  it('only a served null review reads "not reviewed yet"', () => {
    const say = (pin: object) => rwRow({ symbol: 'ZZAA', group: 'g', pin })!.pin.review_text;
    expect(say({ review: null })).toBe('not reviewed yet');
    expect(say({})).toBe('review unknown');
    expect(say({ review: { day: '2026-12-27' } })).toBe('reviewed 2026-12-27');
  });
});

describe('the answer', () => {
  it('NEG: another shape, or a ready answer without its groups, is unreadable and not empty', () => {
    for (const v of [null, [], {}, { status: 'warming', groups: [] }, { status: 'ready' }, { status: 'ready', groups: null }]) expect(rwPayload(v)).toBeNull();
    expect(rwPayload({ status: 'ready', groups: [] })!.groups).toEqual([]);
    expect(rwPayload({ status: 'error', reason: 'r' })!.reason).toBe('r');
  });

  it('saving is on only for an exact true; a missing limit stays missing', () => {
    for (const on of [undefined, null, 'true', 1]) expect(rwPayload({ status: 'ready', groups: [], writes: { on } })!.writes.on).toBe(false);
    const p = rwPayload({ status: 'ready', groups: [], writes: { on: true }, limits: { reason_max: '9' } })!;
    expect(p.writes.on).toBe(true);
    expect(p.limits).toEqual({ reason_max: null, note_max: null, label_max: null });
  });

  it('a list says when one of its rows could not be read', () => {
    const p = rwPayload({ status: 'ready', groups: [], list: { group: 'g', status: 'active', page: { number: 1, pages: 1, total: 2 }, rows: [{ symbol: 'ZZAA', group: 'g' }, 4] } })!;
    expect(p.list).toMatchObject({ unreadable: true, page: { number: 1, pages: 1, total: 2, from: null } });
    expect(p.list!.rows.map((r) => r.symbol)).toEqual(['ZZAA']);
    expect(rwPayload({ status: 'ready', groups: [], list: { group: 'g' } })!.list).toBeNull();
  });
});

describe('requests', () => {
  it('a query carries only what has a value', () => {
    expect(rwQuery({})).toBe('');
    expect(rwQuery({ group: undefined, status: null, page: undefined, symbol: ' ' })).toBe('');
    expect(rwQuery({ group: 'a_b', status: 'archived', page: 2, symbol: ' zzaa ' })).toBe('?group=a_b&status=archived&page=2&symbol=zzaa');
  });

  it('a link needs a ticker and is cut to the served limits, by whole characters', () => {
    expect(RW_OWN_PARAMS).toEqual(['rw_add', 'rw_group', 'rw_reason']);
    const q = (s: string) => new URLSearchParams(s);
    expect(rwLink(q('rw_group=g&rw_reason=r'), LIMITS)).toBeNull();
    expect(rwLink(q('rw_add=%20'), LIMITS)).toBeNull();
    expect(rwLink(q('rw_add=ZZAABB&rw_group=sensors&rw_reason=abcdefgh'), LIMITS)).toEqual({ symbol: 'ZZAA', group: 'sens', reason: 'abcde' });
    expect(rwCut('😀😀😀', 2)).toBe('😀😀');
    expect(rwCut('abc', null)).toBe('abc');
  });

  it('an act is done only for a state that says it saved', () => {
    for (const s of ['added', 'repinned', 'archived', 'reviewed', 'saved']) expect(rwAnswer({ state: s, text: 't' }).done).toBe(true);
    for (const s of ['already', 'already_archived', 'absent', 'is_archived', 'full', 'off', 'error', 'bad_reason', 'whatever']) {
      expect(rwAnswer({ state: s, text: 't' }).done).toBe(false);
    }
    expect(rwAnswer({ state: 'full' }).text).toContain('full');
  });

  it('NEG: an unreadable answer is never "saved"', () => {
    for (const v of [null, [], {}, { state: 3 }, 'added']) expect(rwAnswer(v)).toBe(RW_NO_ANSWER);
    expect(RW_NO_ANSWER).toMatchObject({ done: false, reread: true });
    expect(RW_TURNED_AWAY).toMatchObject({ done: false, reread: false });
  });
});
