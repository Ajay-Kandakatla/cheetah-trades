/**
 * ⏰ ggTimeWindows lib — the 2026-12-09 clock-strip reads + the 2026-12-13 NOW lead (nowRead, rangeText and the piece
 * builders); pure, no DOM.
 * Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
 * clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".
 * Ajay 2026-12-13, verbatim: "I need to know which winder we are in.. I don't understand 33% vs 9.5".
 * Sentinel words (NEXTW / INW / ENDSW / NOWW / NONEW, L1 / L2 / QL, SHORT1 / SHORT2 / REST1 / QNOTE …) so a typed word
 * cannot pass: every missing served field drops its piece and nothing typed replaces it. Unknown is not "no window":
 * nowRead is null on a stale date, a fault, an unserved closed flag, no windows, or any served window it cannot read.
 * vitest pins no timezone: localClock is always called with an explicit zone here.
 */
import { describe, expect, it } from 'vitest';
import {
  GG_CLOCK_TZ, GG_CLOCK_TZ_LABEL, GG_RANGE_SEP, GG_TIME_WINDOWS_KIND, GG_TW_FOLD_KEY, activeWindow, asTimeWindows, etClock,
  fmtCountdown, foldLines, localClock, nextPieces, nextWindow, nonePieces, nowPieces, nowRead, quietActive, quietNowPieces,
  quietPieces, rangeText, sharePiece, weekdayET,
  type GgTimeWindow, type GgTimeWindows,
} from './ggTimeWindows';

const WORDS = { next: 'NEXTW', in: 'INW', ends_in: 'ENDSW', now: 'NOWW', none: 'NONEW' };
const TYPED_WORD = /\bnow\b|no window|\bnext\b|ends in/i;
const CD_RE = /^\d\d[dhm] \d\d[hms]$/;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

function wins(day: string, off = '-05:00'): GgTimeWindow[] {
  return [
    { key: 'burst_window', start: '09:30', end: '10:30', label: 'L1', text: 'T1', short_text: 'SHORT1', clock_text: null,
      start_at: `${day}T09:30:00${off}`, end_at: `${day}T10:30:00${off}`, quiet_text: 'QNOTE',
      rest: { start: '09:45', end: '10:30', short_text: 'REST1', clock_text: 'RESTCLOCK', start_at: `${day}T09:45:00${off}` } },
    { key: 'second_wave', start: '15:00', end: '17:00', label: 'L2', text: 'T2', short_text: 'SHORT2', clock_text: 'CLOCK2',
      start_at: `${day}T15:00:00${off}`, end_at: `${day}T17:00:00${off}`, quiet_text: null, rest: null },
  ];
}
function block(day = '2026-12-09', nextDay = '2026-12-10', offToday = '-05:00', offNext = '-05:00'): GgTimeWindows {
  return {
    kind: GG_TIME_WINDOWS_KIND, date: day, closed: false, closed_reason: null, half_day: false, state: 'ok',
    windows: wins(day, offToday), note: null, source_text: 'SRC', fault_text: null,
    quiet: { key: 'no_trade_open', start: '09:30', end: '09:45', label: 'QL',
      start_at: `${day}T09:30:00${offToday}`, end_at: `${day}T09:45:00${offToday}` },
    next: { date: nextDay, half_day: false, windows: wins(nextDay, offNext), quiet: null },
    day_text: null, caveat_text: 'CAVEAT', cost_text: 'COST', words: { ...WORDS },
  };
}
/** EST instants: ET "hh:mm[:ss]" on `day`. */
const est = (hms: string, day = '2026-12-09') => new Date(Date.parse(`${day}T${hms.length === 5 ? `${hms}:00` : hms}-05:00`));
/** EDT instants (UTC−4): ET "hh:mm" on `day`. */
const edt = (hm: string, day: string) => new Date(Date.parse(`${day}T${hm}:00-04:00`));
const txt = (ps: { text: string; cd?: string }[]) => ps.map((p) => (p.cd ? `${p.text} ${p.cd}` : p.text));

describe('constants', () => {
  it('the zone, its label, the kind and the fold key', () => {
    expect(GG_CLOCK_TZ).toBe('America/New_York');
    expect(GG_CLOCK_TZ_LABEL).toBe('ET');
    expect(GG_TIME_WINDOWS_KIND).toBe('gajjala_time_windows');
    expect(GG_TW_FOLD_KEY).toBe('time_windows');
    expect(GG_RANGE_SEP).toBe('–');
  });
});

describe('etClock / localClock / weekdayET', () => {
  it('etClock in EST, in EDT and at ET midnight (24-hour, two digits)', () => {
    expect(etClock(new Date(Date.UTC(2026, 11, 9, 6, 20, 5)))).toBe('01:20:05');
    expect(etClock(new Date(Date.UTC(2026, 6, 1, 13, 30, 9)))).toBe('09:30:09');
    expect(etClock(new Date(Date.UTC(2026, 11, 9, 5, 0, 0)))).toBe('00:00:00');
    expect(etClock(new Date(Date.UTC(2026, 6, 1, 4, 0, 0)))).toBe('00:00:00');
  });
  it('localClock: a value in Chicago, null in New York (same HH:MM as ET)', () => {
    const now = new Date(Date.UTC(2026, 11, 9, 6, 20, 5));
    const v = localClock(now, 'America/Chicago');
    expect(v).not.toBeNull();
    expect(v).toMatch(/^00:20\b/);
    expect(localClock(now, 'America/New_York')).toBeNull();
  });
  it('weekdayET reads the ET weekday (a UTC-Tuesday 03:00 is Monday evening in ET)', () => {
    expect(weekdayET(Date.parse('2026-12-14T09:30:00-05:00'))).toBe('Mon');
    expect(weekdayET(Date.UTC(2026, 11, 15, 3, 0))).toBe('Mon');
  });
});

describe('[C5] fmtCountdown — always seven characters, two digits per field', () => {
  const CASES: [number, string | null][] = [
    [0, '00m 00s'], [500, '00m 01s'], [59_000, '00m 59s'], [60_000, '01m 00s'], [3_599_000, '59m 59s'],
    [3_600_000, '01h 00m'], [86_399_000, '23h 59m'], [86_400_000, '01d 00h'], [4 * 86_400_000, '04d 00h'],
    [-5_000, '00m 00s'], [NaN, '00m 00s'], [Infinity, '00m 00s'],
    [Date.parse('2026-12-14T09:30:00-05:00') - Date.parse('2026-12-11T17:30:00-05:00'), '02d 16h'],
  ];
  it.each(CASES)('%s ms → %s', (ms, want) => {
    const s = fmtCountdown(ms);
    expect(s).toHaveLength(7);
    expect(s).toMatch(CD_RE);
    expect(s).toBe(want);
  });
});

describe('asTimeWindows', () => {
  it('ok and fault blocks pass', () => {
    expect(asTimeWindows(block())?.date).toBe('2026-12-09');
    const f = { kind: GG_TIME_WINDOWS_KIND, date: '2026-12-09', closed: false, state: 'fault', windows: [], source_text: null,
      fault_text: 'FAULTW' };
    expect(asTimeWindows(f)?.state).toBe('fault');
  });
  it('NEGATIVE: wrong kind, no kind, no date, fault without text, ok without windows, junk', () => {
    expect(asTimeWindows({ ...block(), kind: 'other' })).toBeNull();
    const { kind: _k, ...noKind } = block();
    expect(asTimeWindows(noKind)).toBeNull();
    expect(asTimeWindows({ ...block(), date: undefined })).toBeNull();
    expect(asTimeWindows({ kind: GG_TIME_WINDOWS_KIND, date: '2026-12-09', state: 'fault', fault_text: '  ' })).toBeNull();
    expect(asTimeWindows({ kind: GG_TIME_WINDOWS_KIND, date: '2026-12-09', state: 'fault' })).toBeNull();
    expect(asTimeWindows({ kind: GG_TIME_WINDOWS_KIND, date: '2026-12-09', state: 'ok' })).toBeNull();
    expect(asTimeWindows({})).toBeNull();
    expect(asTimeWindows(null)).toBeNull();
    expect(asTimeWindows('x')).toBeNull();
  });
});

describe('nextWindow', () => {
  it('today: the next window whose start_at is ahead', () => {
    expect(nextWindow(block(), est('08:00'))?.w.key).toBe('burst_window');
    const n = nextWindow(block(), est('12:00'));
    expect(n?.w.key).toBe('second_wave');
    expect(n?.otherDay).toBe(false);
    expect(n?.at).toBe(Date.parse('2026-12-09T15:00:00-05:00'));
  });
  it('after the last window: the served next session, otherDay', () => {
    const n = nextWindow(block(), est('17:30'));
    expect(n?.w.start_at).toBe('2026-12-10T09:30:00-05:00');
    expect(n?.otherDay).toBe(true);
  });
  it('a closed day excludes today\'s windows (next session only)', () => {
    const n = nextWindow({ ...block(), closed: true }, est('08:00'));
    expect(n?.w.start_at).toBe('2026-12-10T09:30:00-05:00');
  });
  it('a stale block (yesterday): only its served next session counts', () => {
    const b = block('2026-12-08', '2026-12-09');
    expect(nextWindow(b, est('12:00'))?.w.start_at).toBe('2026-12-09T15:00:00-05:00');
    expect(nextWindow(b, est('17:30'))).toBeNull();
  });
  it('across the 2027-03 DST change: a pure epoch compare (Fri 17:30 EST → Mon 09:30 EDT = 2d 15h)', () => {
    const b = block('2027-03-12', '2027-03-15', '-05:00', '-04:00');
    const now = est('17:30', '2027-03-12');
    const n = nextWindow(b, now)!;
    expect(n.at).toBe(Date.parse('2027-03-15T09:30:00-04:00'));
    expect(fmtCountdown(n.at - now.getTime())).toBe('02d 15h');
    expect(weekdayET(n.at)).toBe('Mon');
  });
  it('NEGATIVE: garbage / missing start_at is skipped; a fault or null block → null', () => {
    const b = block();
    b.windows[1].start_at = 'garbage';
    expect(nextWindow(b, est('12:00'))?.w.start_at).toBe('2026-12-10T09:30:00-05:00');
    b.next = null;
    expect(nextWindow(b, est('12:00'))).toBeNull();
    expect(nextWindow({ ...block(), state: 'fault' }, est('08:00'))).toBeNull();
    expect(nextWindow(null, est('08:00'))).toBeNull();
  });
});

describe('quietActive', () => {
  it('inside the served no-trade span only', () => {
    expect(quietActive(block(), est('09:30'))?.label).toBe('QL');
    expect(quietActive(block(), est('09:44:59'))?.label).toBe('QL');
    expect(quietActive(block(), est('09:45'))).toBeNull();
    expect(quietActive(block(), est('09:29'))).toBeNull();
  });
  it('NEGATIVE: closed day, stale date, fault, no quiet', () => {
    expect(quietActive({ ...block(), closed: true }, est('09:35'))).toBeNull();
    expect(quietActive(block('2026-12-08'), est('09:35'))).toBeNull();
    expect(quietActive({ ...block(), state: 'fault' }, est('09:35'))).toBeNull();
    expect(quietActive({ ...block(), quiet: null }, est('09:35'))).toBeNull();
  });
});

describe('[C2] sharePiece', () => {
  const w1 = () => block().windows[0];
  it('before / at / after rest.start_at', () => {
    expect(sharePiece(w1(), est('09:44:59'))).toBe('SHORT1');
    expect(sharePiece(w1(), est('09:45'))).toBe('REST1');
    expect(sharePiece(w1(), est('10:00'))).toBe('REST1');
  });
  it('no rest → the window share; blank texts → null', () => {
    expect(sharePiece(block().windows[1], est('16:00'))).toBe('SHORT2');
    expect(sharePiece({ ...w1(), rest: null }, est('10:00'))).toBe('SHORT1');
    expect(sharePiece({ ...w1(), rest: { ...w1().rest!, start_at: 'garbage' } }, est('10:00'))).toBe('SHORT1');
    expect(sharePiece({ ...w1(), short_text: '  ' }, est('09:35'))).toBeNull();
    expect(sharePiece({ ...w1(), rest: { ...w1().rest!, short_text: '' } }, est('10:00'))).toBeNull();
    expect(sharePiece(null, est('10:00'))).toBeNull();
  });
});

describe('nowRead — where now sits on today\'s served block', () => {
  it('none · quiet · window across the open day (end exclusive)', () => {
    const CASES: [string, string][] = [
      ['08:18', 'none'], ['09:30', 'quiet'], ['09:44:59', 'quiet'], ['09:45', 'window'], ['10:29:59', 'window'],
      ['10:30', 'none'], ['12:00', 'none'], ['15:00', 'window'], ['16:59:59', 'window'], ['17:00', 'none'], ['23:59', 'none'],
    ];
    for (const [t, kind] of CASES) expect(nowRead(block(), est(t))?.kind, t).toBe(kind);
    const q = nowRead(block(), est('09:35'))!;
    expect(q.w?.key).toBe('burst_window');
    expect(q.q?.label).toBe('QL');
    const w = nowRead(block(), est('15:30'))!;
    expect(w.w?.key).toBe('second_wave');
    expect(w.q).toBeNull();
    const n = nowRead(block(), est('12:00'))!;
    expect(n.w).toBeNull();
    expect(n.q).toBeNull();
  });
  it('NEGATIVE: a closed day at 09:35 → none, never window / quiet', () => {
    expect(nowRead({ ...block(), closed: true }, est('09:35'))?.kind).toBe('none');
    expect(nowRead({ ...block(), closed: true }, est('15:30'))?.kind).toBe('none');
  });
  it('NEGATIVE: stale date, fault, null block, an unserved closed flag → null (unknown is not "no window")', () => {
    expect(nowRead(block('2026-12-08'), est('09:35'))).toBeNull();
    expect(nowRead(block('2026-12-08'), est('12:00'))).toBeNull();
    expect(nowRead(block('2026-12-10'), est('12:00'))).toBeNull();
    expect(nowRead({ ...block(), state: 'fault' }, est('12:00'))).toBeNull();
    expect(nowRead({ ...block(), state: 'fault' }, est('09:50'))).toBeNull();
    expect(nowRead(null, est('12:00'))).toBeNull();
    expect(nowRead(undefined, est('12:00'))).toBeNull();
    const { closed: _c, ...noClosed } = block();
    expect(nowRead(noClosed as GgTimeWindows, est('12:00'))).toBeNull();
    expect(nowRead({ ...block(), closed: 'false' as unknown as boolean }, est('12:00'))).toBeNull();
  });
  it('NEGATIVE: a half-day block (W1 only) at 15:30 → none; quiet: null at 09:35 → window', () => {
    const half = block();
    half.half_day = true;
    half.windows = [half.windows[0]];
    expect(nowRead(half, est('15:30'))?.kind).toBe('none');
    expect(nowRead({ ...block(), quiet: null }, est('09:35'))?.kind).toBe('window');
  });
  it('[C4] NEGATIVE: any served window the shape check cannot read → null, never none; a readable window still reads', () => {
    const bad = { ...block(), windows: [{ key: 'x', start: '9:30', end: '10:30', label: 'L1', text: 'x' }] as GgTimeWindow[] };
    expect(nowRead(bad, est('09:45'))).toBeNull();
    expect(nowRead(bad, est('12:00'))).toBeNull();
    expect(nowRead({ ...block(), windows: [] }, est('12:00'))).toBeNull();
    expect(nowRead({ ...block(), windows: undefined as unknown as GgTimeWindow[] }, est('12:00'))).toBeNull();
    const blankW2 = block();
    blankW2.windows[1].text = '  ';
    expect(nowRead(blankW2, est('12:00'))).toBeNull();
    expect(nowRead(blankW2, est('09:45'))?.kind).toBe('window');
    expect(nowRead(blankW2, est('09:45'))?.w?.key).toBe('burst_window');
    expect(nowRead({ ...blankW2, closed: true }, est('12:00'))).toBeNull();
    expect(nowRead({ ...blankW2, closed: true }, est('09:45'))).toBeNull();
    const nullW2 = block();
    (nullW2.windows as unknown[])[1] = null;
    expect(nowRead(nullW2, est('12:00'))).toBeNull();
    const noEnd = block();
    noEnd.windows[1].end = '';
    expect(nowRead(noEnd, est('12:00'))).toBeNull();
  });
  it('activeWindow on malformed inputs is unchanged by the lifted shape check', () => {
    const b = { ...block(), windows: [{ key: 'x', start: '9:30', end: '10:30', label: '', text: 'x' },
      { key: 'y', start: '09:30', end: '10:30', label: '', text: '  ' }, null] as unknown as GgTimeWindow[] };
    expect(activeWindow(b, est('09:45'))).toBeNull();
    expect(activeWindow(block(), est('09:45'))?.key).toBe('burst_window');
    expect(activeWindow(block(), est('10:30'))).toBeNull();
  });
  it('DST: an EDT block reads quiet / window; ends-in is a pure epoch compare', () => {
    const b = block('2027-03-15', '2027-03-16', '-04:00', '-04:00');
    expect(nowRead(b, edt('09:35', '2027-03-15'))?.kind).toBe('quiet');
    const r = nowRead(b, edt('10:00', '2027-03-15'))!;
    expect(r.kind).toBe('window');
    expect(txt(nowPieces(r.w!, WORDS, edt('10:00', '2027-03-15')))[1]).toBe('ENDSW 30m 00s');
  });
  it('DST: the closed Sunday 2027-03-14 at 03:30 EDT → none, NEXT Mon 09:30 EDT in 01d 06h', () => {
    const b = { ...block('2027-03-14', '2027-03-15', '-04:00', '-04:00'), closed: true };
    const now = edt('03:30', '2027-03-14');
    expect(nowRead(b, now)?.kind).toBe('none');
    expect(txt(nextPieces(nextWindow(b, now)!, WORDS, now)).slice(0, 2)).toEqual(['NEXTW L1 Mon 09:30–10:30 ET', 'INW 01d 06h']);
  });
  it('DST: Fri 2027-03-12 17:30 EST → none, NEXT Mon in 02d 15h', () => {
    const b = block('2027-03-12', '2027-03-15', '-05:00', '-04:00');
    const now = est('17:30', '2027-03-12');
    expect(nowRead(b, now)?.kind).toBe('none');
    expect(txt(nextPieces(nextWindow(b, now)!, WORDS, now)).slice(0, 2)).toEqual(['NEXTW L1 Mon 09:30–10:30 ET', 'INW 02d 15h']);
  });
});

describe('rangeText', () => {
  it('"<start>–<end> ET" printed as served', () => {
    expect(rangeText(block().windows[0])).toBe('09:30–10:30 ET');
    expect(rangeText({ start: '9:30', end: '10:30' })).toBe('9:30–10:30 ET');
  });
  it('NEGATIVE: blank end → "<start> ET"; blank / missing / non-string start → null; null → null', () => {
    expect(rangeText({ start: '09:30', end: '  ' })).toBe('09:30 ET');
    expect(rangeText({ start: '09:30' })).toBe('09:30 ET');
    expect(rangeText({ start: ' ', end: '10:30' })).toBeNull();
    expect(rangeText({ end: '10:30' })).toBeNull();
    expect(rangeText({ start: 930, end: '10:30' })).toBeNull();
    expect(rangeText(null)).toBeNull();
    expect(rangeText(undefined)).toBeNull();
  });
});

describe('pieces', () => {
  const w1 = () => block().windows[0];
  it('nowPieces: head (now word · label · range) · ends-in countdown · share — in that order', () => {
    expect(nowPieces(w1(), WORDS, est('09:35'))).toEqual([
      { kind: 'head', text: 'NOWW L1 09:30–10:30 ET' }, { kind: 'cd', text: 'ENDSW', cd: '55m 00s' }, { kind: 'share', text: 'SHORT1' }]);
    expect(txt(nowPieces(w1(), WORDS, est('09:50')))).toEqual(['NOWW L1 09:30–10:30 ET', 'ENDSW 40m 00s', 'REST1']);
  });
  it('quietNowPieces: the now word · label only (no range, no countdown, no share)', () => {
    expect(quietNowPieces(w1(), WORDS)).toEqual([{ kind: 'head', text: 'NOWW L1' }]);
  });
  it('nonePieces: the now word · the none word', () => {
    expect(nonePieces(WORDS)).toEqual([{ kind: 'head', text: 'NOWW NONEW' }]);
  });
  it('NEGATIVE: each missing served word drops its part and nothing typed replaces it', () => {
    expect(nowPieces(w1(), {}, est('09:35'))).toEqual([{ kind: 'head', text: 'L1 09:30–10:30 ET' }, { kind: 'share', text: 'SHORT1' }]);
    expect(nowPieces(w1(), null, est('09:35')).map((p) => p.kind)).toEqual(['head', 'share']);
    expect(quietNowPieces(w1(), {})).toEqual([{ kind: 'head', text: 'L1' }]);
    expect(nonePieces({})).toEqual([]);
    expect(nonePieces(null)).toEqual([]);
    expect(nonePieces({ now: 'NOWW' })).toEqual([]);
    expect(nonePieces({ now: 'NOWW', none: '  ' })).toEqual([]);
    expect(nonePieces({ none: 'NONEW' })).toEqual([{ kind: 'head', text: 'NONEW' }]);
    expect(nonePieces({ now: ' ', none: 'NONEW' })).toEqual([{ kind: 'head', text: 'NONEW' }]);
    for (const ps of [nowPieces(w1(), {}, est('09:35')), quietNowPieces(w1(), {}), nonePieces({ none: 'NONEW' })]) {
      for (const p of ps) expect(p.text).not.toMatch(TYPED_WORD);
    }
  });
  it('NEGATIVE: blank label → no head; blank end → "<start> ET"; garbage end_at → no cd; null short_text → no share', () => {
    expect(nowPieces({ ...w1(), label: ' ' }, WORDS, est('09:35')).map((p) => p.kind)).toEqual(['cd', 'share']);
    expect(quietNowPieces({ ...w1(), label: '' }, WORDS)).toEqual([]);
    expect(nowPieces({ ...w1(), end: '' }, WORDS, est('09:35'))[0].text).toBe('NOWW L1 09:30 ET');
    expect(nowPieces({ ...w1(), end_at: 'garbage' }, WORDS, est('09:35')).map((p) => p.kind)).toEqual(['head', 'share']);
    expect(nowPieces({ ...w1(), end_at: null }, WORDS, est('09:35')).map((p) => p.kind)).toEqual(['head', 'share']);
    expect(nowPieces({ ...w1(), short_text: null, rest: null }, WORDS, est('09:35')).map((p) => p.kind)).toEqual(['head', 'cd']);
  });
  it('[C3] quietPieces: the served quiet_text alone (kind quiet, no countdown)', () => {
    const b = block();
    expect(quietPieces(b.windows[0], b.quiet!, WORDS, est('09:35'))).toEqual([{ kind: 'quiet', text: 'QNOTE' }]);
  });
  it('[C3] NEGATIVE quietPieces: no served quiet_text → today\'s chip (label · ends-in); no words → label; neither → []', () => {
    const b = block();
    for (const qt of [null, '', '  ', undefined]) {
      expect(quietPieces({ ...b.windows[0], quiet_text: qt }, b.quiet!, WORDS, est('09:35'))).toEqual([
        { kind: 'head', text: 'QL' }, { kind: 'cd', text: 'ENDSW', cd: '10m 00s' }]);
    }
    expect(quietPieces({ ...b.windows[0], quiet_text: null }, b.quiet!, {}, est('09:35'))).toEqual([{ kind: 'head', text: 'QL' }]);
    expect(quietPieces({ ...b.windows[0], quiet_text: ' ' }, { ...b.quiet!, label: ' ' }, WORDS, est('09:35'))).toEqual([]);
  });
  it('nextPieces: head (next word · label · weekday only on another day · range) · cd · share · quiet', () => {
    const b = block();
    const now = est('08:18');
    expect(txt(nextPieces(nextWindow(b, now)!, WORDS, now)))
      .toEqual(['NEXTW L1 09:30–10:30 ET', 'INW 01h 12m', 'SHORT1', 'QNOTE']);
    const later = est('17:30');
    expect(nextPieces(nextWindow(b, later)!, WORDS, later)[0].text).toBe('NEXTW L1 Thu 09:30–10:30 ET');
    const noon = est('12:00');
    expect(txt(nextPieces(nextWindow(b, noon)!, WORDS, noon))).toEqual(['NEXTW L2 15:00–17:00 ET', 'INW 03h 00m', 'SHORT2']);
  });
  it('nextPieces NEGATIVE: no words → no "next" word, no cd; blank label → no head', () => {
    const b = block();
    const now = est('12:00');
    expect(nextPieces(nextWindow(b, now)!, {}, now)).toEqual([
      { kind: 'head', text: 'L2 15:00–17:00 ET' }, { kind: 'share', text: 'SHORT2' }]);
    const nx = nextWindow(b, now)!;
    expect(nextPieces({ ...nx, w: { ...nx.w, label: '' } }, WORDS, now).map((p) => p.kind)).toEqual(['cd', 'share']);
  });
  it('[C7] nextPieces: blank start → no head (cd + share stay); a served "9:30" start prints as served; blank end → "<start> ET"', () => {
    const now = est('12:00');
    const nx = nextWindow(block(), now)!;
    expect(nextPieces({ ...nx, w: { ...nx.w, start: ' ' } }, WORDS, now).map((p) => p.kind)).toEqual(['cd', 'share']);
    expect(nextPieces({ ...nx, w: { ...nx.w, start: '9:30', end: '10:30' } }, WORDS, now)[0].text).toBe('NEXTW L2 9:30–10:30 ET');
    expect(nextPieces({ ...nx, w: { ...nx.w, end: '' } }, WORDS, now)[0].text).toBe('NEXTW L2 15:00 ET');
  });
});

describe('foldLines', () => {
  it('served order: per window text · clock · rest clock; then caveat · cost · source', () => {
    expect(foldLines(block())).toEqual([
      { kind: 'text', text: 'T1' }, { kind: 'clock', text: 'RESTCLOCK' }, { kind: 'text', text: 'T2' },
      { kind: 'clock', text: 'CLOCK2' }, { kind: 'caveat', text: 'CAVEAT' }, { kind: 'cost', text: 'COST' },
      { kind: 'src', text: 'SRC' }]);
  });
  it('NEGATIVE: blank / missing lines skipped; the old payload → texts + source only; null → []', () => {
    const b = clone(block());
    b.windows[1].clock_text = '  ';
    b.caveat_text = '';
    b.cost_text = null;
    expect(foldLines(b).map((l) => l.text)).toEqual(['T1', 'RESTCLOCK', 'T2', 'SRC']);
    const old = { kind: GG_TIME_WINDOWS_KIND, date: '2026-12-09', closed: false, state: 'ok', source_text: 'SRC',
      windows: [{ key: 'a', start: '09:30', end: '10:30', label: 'L1', text: 'T1' }] } as GgTimeWindows;
    expect(foldLines(old)).toEqual([{ kind: 'text', text: 'T1' }, { kind: 'src', text: 'SRC' }]);
    expect(foldLines(null)).toEqual([]);
  });
});
