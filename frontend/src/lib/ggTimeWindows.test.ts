/**
 * ⏰ ggTimeWindows lib — the 2026-12-09 clock-strip reads (pure; no DOM).
 * Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
 * clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".
 * Sentinel words (NEXTW / INW / ENDSW, L1 / L2 / QL, SHORT1 / SHORT2 / REST1 / QNOTE …) so a typed word cannot pass.
 * vitest pins no timezone: localClock is always called with an explicit zone here.
 */
import { describe, expect, it } from 'vitest';
import {
  GG_CLOCK_TZ, GG_CLOCK_TZ_LABEL, GG_TIME_WINDOWS_KIND, GG_TW_FOLD_KEY, asTimeWindows, etClock, fmtCountdown, foldLines,
  localClock, nextPieces, nextWindow, nowPieces, quietActive, quietPieces, sharePiece, weekdayET,
  type GgTimeWindow, type GgTimeWindows,
} from './ggTimeWindows';

const WORDS = { next: 'NEXTW', in: 'INW', ends_in: 'ENDSW' };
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

describe('constants', () => {
  it('the zone, its label, the kind and the fold key', () => {
    expect(GG_CLOCK_TZ).toBe('America/New_York');
    expect(GG_CLOCK_TZ_LABEL).toBe('ET');
    expect(GG_TIME_WINDOWS_KIND).toBe('gajjala_time_windows');
    expect(GG_TW_FOLD_KEY).toBe('time_windows');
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

describe('pieces', () => {
  it('nowPieces: head · share · cd', () => {
    expect(nowPieces(block().windows[0], WORDS, est('09:35'))).toEqual([
      { kind: 'head', text: 'L1' }, { kind: 'share', text: 'SHORT1' }, { kind: 'cd', text: 'ENDSW', cd: '55m 00s' }]);
  });
  it('nowPieces NEGATIVE: no end_at, no words, blank label → those pieces dropped', () => {
    const w = { ...block().windows[0], end_at: null, short_text: null, rest: null };
    expect(nowPieces(w, WORDS, est('09:35'))).toEqual([{ kind: 'head', text: 'L1' }]);
    expect(nowPieces(block().windows[0], {}, est('09:35')).map((p) => p.kind)).toEqual(['head', 'share']);
    expect(nowPieces(block().windows[0], null, est('09:35')).map((p) => p.kind)).toEqual(['head', 'share']);
    expect(nowPieces({ ...block().windows[0], label: ' ' }, WORDS, est('09:35')).map((p) => p.kind)).toEqual(['share', 'cd']);
  });
  it('quietPieces: head · cd, never a share', () => {
    expect(quietPieces(block().quiet!, WORDS, est('09:35'))).toEqual([
      { kind: 'head', text: 'QL' }, { kind: 'cd', text: 'ENDSW', cd: '10m 00s' }]);
    expect(quietPieces(block().quiet!, { next: 'NEXTW' }, est('09:35'))).toEqual([{ kind: 'head', text: 'QL' }]);
  });
  it('nextPieces: head (weekday only on another day) · cd · share · quiet', () => {
    const b = block();
    const now = est('08:18');
    expect(nextPieces(nextWindow(b, now)!, WORDS, now).map((p) => (p.cd ? `${p.text} ${p.cd}` : p.text)))
      .toEqual(['NEXTW L1 09:30 ET', 'INW 01h 12m', 'SHORT1', 'QNOTE']);
    const later = est('17:30');
    expect(nextPieces(nextWindow(b, later)!, WORDS, later)[0].text).toBe('NEXTW L1 Thu 09:30 ET');
    const noon = est('12:00');
    expect(nextPieces(nextWindow(b, noon)!, WORDS, noon).map((p) => p.kind)).toEqual(['head', 'cd', 'share']);
  });
  it('nextPieces NEGATIVE: no words → no "next" word in the head and no cd piece; blank label → no head', () => {
    const b = block();
    const now = est('12:00');
    expect(nextPieces(nextWindow(b, now)!, {}, now)).toEqual([
      { kind: 'head', text: 'L2 15:00 ET' }, { kind: 'share', text: 'SHORT2' }]);
    const nx = nextWindow(b, now)!;
    expect(nextPieces({ ...nx, w: { ...nx.w, label: '' } }, WORDS, now).map((p) => p.kind)).toEqual(['cd', 'share']);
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
