/* 🌙 newsOvernight helpers (2026-12-20, spec §3.5 / P4). Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import {
  NO_BADGE_UNMEASURED, NO_OWNER_ONLY, NO_PATH, NO_SESSION_PARAM, NO_STATE_WORDS, NO_VIEW, NO_VIEW_LABEL,
  noBadge, noCount, noEtTime, noFilterLine, noFmtPct, noFmtScore, noHeadlines, noLabelTone, noObj, noReaction, noRows,
  noSafeUrl, noSessionParams, noText,
} from './newsOvernight';

const JUNK: unknown[] = [null, undefined, NaN, {}, [], true, '12'];

describe('constants', () => {
  it('view key, label, path, param, owner flag', () => {
    expect(NO_VIEW).toBe('overnight');
    expect(NO_VIEW_LABEL).toBe('\u{1F319} Overnight news');
    expect(NO_PATH).toBe('/chart-maps/news/overnight');
    expect(NO_SESSION_PARAM).toBe('session');
    expect(NO_OWNER_ONLY).toBe(true);
    expect(NO_STATE_WORDS).toEqual({ pending: 'pending', no_bars: 'no bars' });
  });
});

describe('noText / noCount / noObj', () => {
  it('noText: a non-empty string or a finite number', () => {
    expect(noText('NVDA')).toBe('NVDA');
    expect(noText(3)).toBe('3');
    expect(noText(0)).toBe('0');
    expect(noText('12')).toBe('12');
  });
  it('N: noText of null / undefined / NaN / {} / [] / true / blank / Infinity → ""', () => {
    for (const v of [null, undefined, NaN, {}, [], true, false, '', '   ', Infinity]) expect(noText(v)).toBe('');
  });
  it('noCount: finite non-negative integers only', () => {
    expect(noCount(0)).toBe(0);
    expect(noCount(12)).toBe(12);
  });
  it('N: noCount of junk, a numeric string, a negative, a fraction → 0', () => {
    for (const v of [...JUNK, -1, 1.5, Infinity]) expect(noCount(v)).toBe(0);
  });
  it('noObj: a plain object, else {}', () => {
    expect(noObj({ a: 1 })).toEqual({ a: 1 });
    for (const v of [null, undefined, NaN, [], [1], true, 'x', 3]) expect(noObj(v)).toEqual({});
  });
});

describe('noRows / noHeadlines', () => {
  it('keeps plain objects in SERVED order (Z before A stays Z before A)', () => {
    const rows = noRows([{ symbol: 'Z' }, { symbol: 'A' }]);
    expect(rows.map((r) => r.symbol)).toEqual(['Z', 'A']);
    expect(noHeadlines([{ title: 'b' }, { title: 'a' }]).map((h) => h.title)).toEqual(['b', 'a']);
  });
  it('N: drops non-objects; not an array → []', () => {
    expect(noRows([null, 3, 'x', [], { symbol: 'A' }, true])).toEqual([{ symbol: 'A' }]);
    for (const v of JUNK) expect(noRows(v)).toEqual([]);
    for (const v of JUNK) expect(noHeadlines(v)).toEqual([]);
  });
});

describe('noFmtScore / noFmtPct', () => {
  it('signs and two decimals', () => {
    expect(noFmtScore(1)).toBe('+1.00');
    expect(noFmtScore(-0.5)).toBe('\u22120.50');
    expect(noFmtScore(0)).toBe('0.00');
    expect(noFmtScore(-0)).toBe('0.00');
    expect(noFmtPct(1.27)).toBe('+1.27%');
    expect(noFmtPct(-0.4)).toBe('\u22120.40%');
    expect(noFmtPct(0.001)).toBe('0.00%');
  });
  it('N: null / undefined / NaN / {} / [] / true / a numeric string → ""', () => {
    for (const v of JUNK) {
      expect(noFmtScore(v)).toBe('');
      expect(noFmtPct(v)).toBe('');
    }
    expect(noFmtPct(Infinity)).toBe('');
  });
});

describe('noReaction', () => {
  it('final → both served percents', () => {
    expect(noReaction({ reaction_state: 'final', gap_pct: 1.27, oc_pct: -0.4 }))
      .toEqual({ gap: '+1.27%', oc: '\u22120.40%', final: true });
  });
  it('final with no gap (no prior bar) → gap empty, oc printed; N: no NaN', () => {
    expect(noReaction({ reaction_state: 'final', gap_pct: null, oc_pct: 2 }))
      .toEqual({ gap: '', oc: '+2.00%', final: true });
  });
  it('pending and no_bars → the state word in both cells, even when percents are served', () => {
    expect(noReaction({ reaction_state: 'pending', gap_pct: 1, oc_pct: 1 }))
      .toEqual({ gap: 'pending', oc: 'pending', final: false });
    expect(noReaction({ reaction_state: 'no_bars' })).toEqual({ gap: 'no bars', oc: 'no bars', final: false });
  });
  it('N: an unknown / missing / object state (or toString) → pending', () => {
    for (const s of [undefined, null, 'FINAL', 'toString', {}, [], 3]) {
      expect(noReaction({ reaction_state: s })).toEqual({ gap: 'pending', oc: 'pending', final: false });
    }
    expect(noReaction(null as never)).toEqual({ gap: 'pending', oc: 'pending', final: false });
  });
});

describe('noEtTime', () => {
  it('UTC ISO → ET weekday + 12-hour time', () => {
    expect(noEtTime('2026-12-18T21:05:00Z')).toBe('Fri 4:05 PM ET');
    expect(noEtTime('2026-12-21T14:30:00Z')).toBe('Mon 9:30 AM ET');
    expect(noEtTime('2026-07-01T13:30:00Z')).toBe('Wed 9:30 AM ET');            // EDT, not a fixed offset
  });
  it('N: junk, a bare number, a date with no time, an unparseable ISO → ""', () => {
    for (const v of [...JUNK, 1766091900, '2026', '2026-12-18', '2026-13-45T99:99:00Z', 'Fri 4:05 PM']) {
      expect(noEtTime(v)).toBe('');
    }
  });
});

describe('noSafeUrl', () => {
  it('http(s) only', () => {
    expect(noSafeUrl('https://example.com/a?b=1')).toBe('https://example.com/a?b=1');
    expect(noSafeUrl('http://example.com')).toBe('http://example.com');
  });
  it('N: javascript:, data:, relative, protocol-relative, junk → null', () => {
    for (const v of ['javascript:alert(1)', 'JAVASCRIPT:alert(1)', 'data:text/html,x', '/chart-maps?tab=x',
      '//evil.example', 'ftp://x', 'https://', ...JUNK]) {
      expect(noSafeUrl(v)).toBeNull();
    }
  });
});

describe('noBadge / noLabelTone', () => {
  it('served badge, else UNMEASURED', () => {
    expect(noBadge({ badge: 'TOO SMALL' })).toBe('TOO SMALL');
    expect(noBadge(null)).toBe(NO_BADGE_UNMEASURED);
    for (const b of [null, undefined, NaN, {}, [], true, '']) expect(noBadge({ badge: b })).toBe('UNMEASURED');
  });
  it('label tone', () => {
    expect(noLabelTone('YES')).toBe('yes');
    expect(noLabelTone('NO')).toBe('no');
    expect(noLabelTone('UNKNOWN')).toBe('unknown');
    for (const v of [...JUNK, 'maybe', 'yess']) expect(noLabelTone(v)).toBe('unknown');
  });
});

describe('noFilterLine', () => {
  it('the four parts in chain order', () => {
    expect(noFilterLine({ fetched: 550, multi_ticker: 315, solicitation: 12, mover: 5, not_attributed: 28, dup: 1,
      eligible: 152 }))
      .toBe('Left out: law-firm notices 12 · price-move recaps 5 · not naming the company 28 · repeats 1');
  });
  it('a zero part is skipped', () => {
    expect(noFilterLine({ solicitation: 0, mover: 5, not_attributed: 0, dup: 1 }))
      .toBe('Left out: price-move recaps 5 · repeats 1');
  });
  it('N: {}, null, [], a string, all zeros, junk counts → ""', () => {
    for (const v of [{}, null, undefined, [], 'solicitation 12', 7, true]) expect(noFilterLine(v)).toBe('');
    expect(noFilterLine({ solicitation: 0, mover: 0, not_attributed: 0, dup: 0 })).toBe('');
    expect(noFilterLine({ solicitation: '12', mover: NaN, not_attributed: {}, dup: -1 })).toBe('');
  });
});

describe('noSessionParams', () => {
  it('sets / deletes session; N: never mutates its input', () => {
    const prev = new URLSearchParams('tab=news&view=overnight');
    const a = noSessionParams(prev, '2026-12-18');
    expect(a.get('session')).toBe('2026-12-18');
    expect(a.get('view')).toBe('overnight');
    const b = noSessionParams(a, null);
    expect(b.has('session')).toBe(false);
    expect(noSessionParams(a, '  ').has('session')).toBe(false);
    expect(prev.toString()).toBe('tab=news&view=overnight');
    expect(a.get('session')).toBe('2026-12-18');
  });
});
