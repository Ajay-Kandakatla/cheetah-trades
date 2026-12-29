/* SPY / QQQ in the header: the pure core (2026-12-28, header spec rev 2 §4 FL). Every bar and print is SYNTHETIC. The known
 * answers come from a plain loop written here, not from the code under test. */
import { describe, expect, it } from 'vitest';
import { emaStep } from './ema';
import { readEmaFrame } from './indexEmaRead';
import {
  acceptTick, buildRow, linkState, mergeSeed, parseSeed, parseTick, phaseAt, stripState,
  type HeaderRow, type LinkState, type Quotes, type Seed, type SeedRow, type SessionRow, type Tick,
} from './indexHeader';
import src from './indexHeader.ts?raw';

/* ── a synthetic world: sessions 2037-12-21 / 22 / 23, winter time (ET = UTC − 5) ───────────────────────────────── */
const ms = (date: string, hhmmss: string) => Date.parse(`${date}T${hhmmss}-05:00`);
const dayBefore = (d: string) => new Date(Date.parse(`${d}T12:00:00Z`) - 86_400_000).toISOString().slice(0, 10);
const session = (date: string, prev: string, close = '16:00:00', ext = '20:00:00'): SessionRow => ({
  date, prev, overnight_open_ms: ms(dayBefore(date), '20:00:00'), overnight_close_ms: ms(date, '04:00:00'),
  open_ms: ms(date, '09:30:00'), close_ms: ms(date, close), ext_close_ms: ms(date, ext),
});
const DAY = '2037-12-22';
const SESSIONS = [session('2037-12-21', '2037-12-18'), session(DAY, '2037-12-21'), session('2037-12-23', DAY)];
const DATES = ['2037-12-14', '2037-12-15', '2037-12-16', '2037-12-17', '2037-12-18', '2037-12-21'];
const at = (hhmmss: string, date = DAY) => ms(date, hhmmss);

const cents = (v: number) => Math.round(v * 100) / 100;
const CLOSES = Array.from({ length: 120 }, (_, i) => cents(500 + 0.35 * i + ((7 * i) % 11) * 0.6 - ((5 * i) % 13) * 0.4));
/** The independent loop: seeded with the first close, blank until `n` closes. */
function loop(closes: number[], n: number): (number | null)[] {
  let e = closes[0];
  return closes.map((c, i) => {
    if (i > 0) e = (2 * c + (n - 1) * e) / (n + 1);
    return i < n - 1 ? null : e;
  });
}
const r6 = (v: number) => Number(v.toFixed(6));
function row(closes = CLOSES, dates = DATES, over: Partial<SeedRow> = {}): SeedRow {
  const n = closes.length;
  return {
    ok: true, reason: null, as_of: dates[dates.length - 1], close: closes[n - 1],
    prev_as_of: dates[dates.length - 2], prev_close: closes[n - 2], bars: n, dates, closes: closes.slice(-6),
    curves: [9, 21, 50].filter((p) => n >= p).map((p) => {
      const v = loop(closes, p);
      return { tone: `ema${p}`, values: v.slice(-6).map((x) => (x === null ? null : Number(x.toFixed(4)))), last: r6(v[n - 1] as number) };
    }),
    ...over,
  };
}
const seedOf = (r: SeedRow = row(), over: Partial<Seed> = {}): Seed => ({
  server_ms: at('10:00:00'), stale_print_sec: 180, prev_close_tol_pct: 1, calendar_reason: null,
  sessions: SESSIONS, rows: { SPY: r, QQQ: row() }, ...over,
});
const CLOSE = CLOSES[119];
const tick = (price: number, tradeTs: number | null, over: Partial<Tick> = {}): Tick =>
  ({ symbol: 'SPY', price, source: 'massive_ws', tradeTs, cls: 'regular', prevClose: CLOSE, ...over });
const NONE: Quotes = { last: null, reg: null };
const feed = (ticks: Tick[], sessions = SESSIONS) => ticks.reduce((q, t) => acceptTick(q, t, sessions), NONE);
const build = (ticks: Tick[], now: number, seed = seedOf(), link: LinkState = 'open'): HeaderRow =>
  buildRow('SPY', seed, feed(ticks, seed.sessions), link, now);
const texts = (r: HeaderRow) => r.ema.map((e) => e.text);
const COMPLETED = ['541.00', '538.84', '533.79'];
const AT_550 = ['542.80', '539.86', '534.42'];
const AT_540 = ['540.80', '538.95', '534.03'];

/* ── the math ────────────────────────────────────────────────────────────────────────────────────────────────────── */
describe('known answers (spec §3.1)', () => {
  it.each([
    [9, 540.996325, 542.79706, 540.79706, 544.237648],
    [21, 538.844435, 539.858577, 538.949487, 540.780525],
    [50, 533.788497, 534.424243, 534.032086, 535.035057],
  ])('EMA %i: anchor, at 550, at 540, and the WRONG twice-compounded value', (n, anchor, p550, p540, wrong) => {
    const e = loop(CLOSES, n)[119] as number;
    expect(e).toBeCloseTo(anchor, 6);
    expect(emaStep(r6(e), 550, n)).toBeCloseTo(p550, 5);
    expect(emaStep(r6(e), 540, n)).toBeCloseTo(p540, 5);
    expect(emaStep(emaStep(r6(e), 550, n), 550, n)).toBeCloseTo(wrong, 5);
  });

  it('the header prints them, with "now", beside the untouched completed set', () => {
    const r = build([tick(550, at('10:00:00'))], at('10:00:05'));
    expect(texts(r)).toEqual(AT_550);
    expect([r.basis, r.note, r.state]).toEqual(['now', null, 'live']);
    expect(r.completed!.asOf).toBe('2037-12-21');
    expect(r.completed!.frame.rows.map((x) => x.value)).toEqual(COMPLETED.map(Number));
    expect(r.developing!.frame).toMatchObject({ asOf: DAY, close: 550 });
  });

  it('1,000 equal ticks == one; 550 then 540 == 540 alone', () => {
    const one = build([tick(550, at('10:00:00'))], at('10:00:05'));
    expect(build(Array.from({ length: 1000 }, () => tick(550, at('10:00:00'))), at('10:00:05'))).toEqual(one);
    expect(build(Array.from({ length: 1000 }, (_, i) => tick(550, at('10:00:00') + i)), at('10:00:05')).ema).toEqual(one.ema);
    const alone = build([tick(540, at('10:00:02'))], at('10:00:05'));
    expect(build([tick(550, at('10:00:00')), tick(540, at('10:00:02'))], at('10:00:05'))).toEqual(alone);
    expect(texts(alone)).toEqual(AT_540);
  });

  it('building twice from the same quotes gives the same row: nothing is carried', () => {
    const q = feed([tick(550, at('10:00:00'))]);
    const s = seedOf();
    expect(buildRow('SPY', s, q, 'open', at('10:00:05'))).toEqual(buildRow('SPY', s, q, 'open', at('10:00:05')));
  });

  it('steps from the served `last`, not from the shorter drawn value', () => {
    const r = row();
    r.curves[0] = { tone: 'ema9', values: [1, 1, 1, 1, 1, 540.99], last: 540.996325 };
    expect(texts(build([tick(550, at('10:00:00'))], at('10:00:05'), seedOf(r)))[0]).toBe('542.80');
  });
});

/* ── ticks ───────────────────────────────────────────────────────────────────────────────────────────────────────── */
describe('acceptTick', () => {
  const held = feed([tick(550, at('10:00:00'))]);

  it('NEGATIVE: an older trade time is ignored; the same time with a new price is taken', () => {
    expect(acceptTick(held, tick(540, at('09:59:59')), SESSIONS)).toBe(held);
    const q = acceptTick(held, tick(540, at('10:00:00')), SESSIONS);
    expect([q.last!.price, q.reg!.price]).toEqual([540, 540]);
  });
  it('a full repeat returns the same object', () => {
    expect(acceptTick(held, tick(550, at('10:00:00')), SESSIONS)).toBe(held);
  });
  it('NEGATIVE: no trade time, no class, average price: ignored', () => {
    for (const t of [tick(1, null), tick(1, at('10:00:01'), { cls: null }), tick(1, at('10:00:01'), { cls: 'other' })]) {
      expect(acceptTick(held, t, SESSIONS)).toBe(held);
    }
  });
  it('NEGATIVE: Form T at 09:31 moves neither the averages nor the price shown', () => {
    expect(acceptTick(NONE, tick(600, at('09:31:00'), { cls: 'extended' }), SESSIONS)).toBe(NONE);
  });
  it.each([
    ['pre-market', '08:00:00', 'extended'], ['overnight', '02:00:00', 'extended'], ['after hours', '17:00:00', 'extended'],
    ['a cross one second after the close', '16:00:01', 'regular'], ['unknown conditions', '11:00:00', 'unknown'],
    ['a pre-market print labelled regular', '09:29:59', 'regular'],
  ] as const)('NEGATIVE: %s is shown and never moves the averages', (_n, t, cls) => {
    const q = acceptTick(NONE, tick(600, at(t), { cls }), SESSIONS);
    expect([q.last?.price, q.reg]).toEqual([600, null]);
    expect(buildRow('SPY', seedOf(), q, 'open', at(t) + 1000).developing).toBeNull();
  });
  it('NEGATIVE: an unknown print after a regular one changes the price, not the EMAs', () => {
    const r = build([tick(550, at('10:00:00')), tick(600, at('10:00:03'), { cls: 'unknown' })], at('10:00:05'));
    expect([r.price, texts(r)]).toEqual(['600.00', AT_550]);
  });
  it('NEGATIVE: yesterday\'s last regular print does not start today\'s EMAs', () => {
    const r = build([tick(550, at('15:59:00', '2037-12-21'))], at('09:30:05'));
    expect([r.developing, r.note]).toEqual([null, "Today's EMAs wait for the first regular trade"]);
  });
});

describe('parseTick', () => {
  const frame = { symbol: 'spy', price: 550, source: 'massive_ws', ts: 1, trade_ts: at('10:00:00'), print: { class: 'regular', prev_close: 540 } };
  it('reads the two keys', () => {
    expect(parseTick(frame)).toEqual(tick(550, at('10:00:00'), { prevClose: 540 }));
  });
  it('NEGATIVE: a frame of the old API, a zero price, a wrong class, garbage', () => {
    expect(parseTick({ symbol: 'SPY', price: 550, prev_close: 540, ts: 1 })).toMatchObject({ tradeTs: null, cls: null, prevClose: null });
    expect(parseTick({ ...frame, price: 0 })).toBeNull();
    expect(parseTick({ ...frame, print: { class: 'odd', prev_close: 0 } })).toMatchObject({ cls: null, prevClose: null });
    expect(parseTick({ ...frame, print: null, trade_ts: null })).toMatchObject({ tradeTs: null, cls: null });
    for (const x of [null, undefined, 'x', 7, {}]) expect(parseTick(x)).toBeNull();
  });
});

/* ── sessions ────────────────────────────────────────────────────────────────────────────────────────────────────── */
describe('phaseAt', () => {
  it('every window is [start, end)', () => {
    const k = (t: string, d = DAY) => phaseAt(at(t, d), SESSIONS).kind;
    expect(['03:59:59', '04:00:00', '09:29:59', '09:30:00', '15:59:59', '16:00:00', '19:59:59'].map((t) => k(t)))
      .toEqual(['overnight', 'pre', 'pre', 'regular', 'regular', 'after', 'after']);
    expect(phaseAt(at('20:00:00'), SESSIONS)).toEqual({ kind: 'overnight', session: SESSIONS[2] });
  });

  const HALF = [session('2037-11-25', '2037-11-24'), session('2037-11-27', '2037-11-25', '13:00:00', '17:00:00'), session('2037-11-30', '2037-11-27')];
  const halfDates = ['2037-11-18', '2037-11-19', '2037-11-20', '2037-11-23', '2037-11-24', '2037-11-25'];
  const half = seedOf(row(CLOSES, halfDates), { sessions: HALF });

  it('the early close of 2037-11-27: 12:59 is regular, 13:00 is not', () => {
    const t = (x: string) => ms('2037-11-27', x);
    expect([phaseAt(t('12:59:59'), HALF).kind, phaseAt(t('13:00:00'), HALF).kind, phaseAt(t('17:00:00'), HALF).kind]).toEqual(['regular', 'after', 'none']);
    expect(texts(build([tick(550, t('12:59:00'))], t('12:59:30'), half))).toEqual(AT_550);
    const r = build([tick(550, t('12:59:00')), tick(600, t('13:00:00'))], t('13:00:01'), half);
    expect([r.price, texts(r), r.developing, r.note]).toEqual(['600.00', COMPLETED, null, 'Waiting for the stored 11-27 close']);
    expect(feed([tick(600, t('13:00:00'))], HALF).reg).toBeNull();
  });
  it('NEGATIVE: the holiday and the weekend have no phase, and no developing value', () => {
    for (const now of [ms('2037-11-26', '11:00:00'), ms('2037-11-28', '11:00:00'), ms('2037-11-29', '19:59:59')]) {
      expect(phaseAt(now, HALF)).toEqual({ kind: 'none', session: null });
      const r = build([tick(550, now)], now + 1000, half);
      expect([r.state, r.developing]).toEqual(['closed', null]);
    }
    expect(phaseAt(ms('2037-11-29', '20:00:00'), HALF).kind).toBe('overnight');
  });
});

describe('the close and the roll', () => {
  const NEXT = [...DATES.slice(1), DAY];
  const rolled = row([...CLOSES, 551], NEXT);

  it('at close_ms on the clock the developing values go, watched tab == fresh tab', () => {
    const watched = [tick(545, at('10:00:00')), tick(550, at('15:59:59'))];
    expect(build(watched, at('15:59:59')).basis).toBe('now');
    const r = build(watched, at('16:00:00'));
    expect(r).toEqual(build([tick(550, at('15:59:59'))], at('16:00:00')));
    expect([texts(r), r.basis, r.developing, r.note]).toEqual([COMPLETED, '12-21', null, 'Waiting for the stored 12-22 close']);
  });
  it('a newer date moves the completed values once; the same seed again changes nothing', () => {
    const s1 = mergeSeed(seedOf(), seedOf(rolled));
    const now = at('18:00:00');
    const r = build([tick(550, at('15:59:59'))], now, s1);
    expect([r.basis, r.note]).toEqual(['12-22', null]);
    expect(texts(r)).toEqual([9, 21, 50].map((n) => (loop([...CLOSES, 551], n)[120] as number).toFixed(2)));
    expect(build([tick(550, at('15:59:59'))], now, mergeSeed(s1, seedOf(rolled)))).toEqual(r);
  });
  it('NEGATIVE: the clock past midnight with the same seed keeps the same anchor', () => {
    for (const now of [at('00:00:01', '2037-12-23'), at('08:00:00', '2037-12-23')]) {
      const r = build([tick(550, at('15:59:59'))], now);
      expect([texts(r), r.basis, r.note]).toEqual([COMPLETED, '12-21', 'Waiting for the stored 12-22 close']);
    }
  });
  it('NEGATIVE: an older date is ignored; the same date with corrected numbers is taken', () => {
    const held = seedOf(rolled);
    expect(mergeSeed(held, seedOf(row())).rows.SPY).toBe(rolled);
    const fixed = row([...CLOSES, 552], NEXT);
    expect(mergeSeed(held, seedOf(fixed)).rows.SPY).toBe(fixed);
  });
  it('NEGATIVE: a failed row never replaces a good one; the served clocks are always the newest', () => {
    const bad = parseSeed({ ...seedOf(), rows: {} })!;
    const m = mergeSeed(seedOf(), { ...bad, server_ms: 5, sessions: [] });
    expect([m.rows.SPY.ok, m.server_ms, m.sessions]).toEqual([true, 5, []]);
    expect(mergeSeed(bad, seedOf()).rows.SPY.ok).toBe(true);
  });
  it('NEGATIVE: the store one session behind → no developing value in the next session', () => {
    const now = at('10:00:05', '2037-12-23');
    const r = build([tick(550, at('10:00:00', '2037-12-23'))], now);
    expect([r.developing, r.basis, r.note]).toEqual([null, '12-21', "Today's EMAs unavailable: stored history stops at 12-21"]);
    expect(r.change).toBeNull();                                                    // the 12-22 close is not in the seed
  });
});

describe('the prior-close check', () => {
  const r = (prevClose: number | null) => build([tick(550, at('10:00:00'), { prevClose })], at('10:00:05'));
  it('NEGATIVE: missing → wait, no mismatch text', () => {
    expect([r(null).developing, r(null).note]).toEqual([null, "Today's EMAs wait for the prior-close check"]);
  });
  it('0.99 % off passes; 1.01 % off does not, with both numbers', () => {
    expect(texts(r(CLOSE * 1.0099))).toEqual(AT_550);
    expect(texts(r(CLOSE * 0.9901))).toEqual(AT_550);
    const off = r(CLOSE * 1.0101);
    expect([off.developing, texts(off)]).toEqual([null, COMPLETED]);
    expect(off.note).toBe(`Today's EMAs unavailable: the quote's prior close ${(CLOSE * 1.0101).toFixed(2)} does not match the stored 12-21 close ${CLOSE.toFixed(2)}`);
  });
  it('a poller repeat of the same trade brings it; so does a newer print that is not eligible itself', () => {
    const bare = tick(550, at('10:00:00'), { prevClose: null });
    expect(texts(build([bare, tick(550, at('10:00:00'))], at('10:00:05')))).toEqual(AT_550);
    expect(texts(build([bare, tick(600, at('10:00:03'), { cls: 'unknown' })], at('10:00:05')))).toEqual(AT_550);
  });
});

/* ── states and wording ──────────────────────────────────────────────────────────────────────────────────────────── */
describe('states (spec §3.7)', () => {
  const T = at('14:02:00');
  const said = '550.00 · 12-22 14:02 ET · Massive';
  it.each<[string, Tick[], number, LinkState, string, string, string]>([
    ['no_quote', [], at('14:02:05'), 'open', '12-21', '12-21', 'No live quote yet'],
    ['no_quote', [], at('14:02:05'), 'offline', '12-21', '12-21', 'No live quote yet'],
    ['live', [tick(550, T)], T + 5000, 'open', '14:02', 'now', `Live quote ${said}`],
    ['offline', [tick(550, T)], T + 5000, 'offline', '14:02', 'at 14:02', `Disconnected. Reload the page. Last quote ${said}`],
    ['reconnecting', [tick(550, T)], T + 5000, 'reconnecting', '14:02', 'at 14:02', `Reconnecting. Last quote ${said}`],
    ['stale', [tick(550, T)], T + 181_000, 'open', '14:02', 'at 14:02', `No new trade for over 3 min. Last quote ${said}`],
    ['pre', [tick(550, at('08:00:00'), { cls: 'extended' })], at('08:00:05'), 'open', '08:00', '12-21', "Pre-market quote 550.00 · 12-22 08:00 ET · Massive · not in today's EMAs"],
    ['after', [tick(550, at('17:00:00'), { cls: 'extended' })], at('17:00:05'), 'open', '17:00', '12-21', "After-hours quote 550.00 · 12-22 17:00 ET · Massive · not in today's EMAs"],
    ['overnight', [tick(550, at('21:00:00'), { cls: 'extended' })], at('21:00:05'), 'open', '21:00', '12-21', "Overnight quote 550.00 · 12-22 21:00 ET · Massive · not in today's EMAs"],
  ])('%s', (state, ticks, now, link, time, basis, line) => {
    const r = build(ticks, now, seedOf(), link);
    expect([r.state, r.time, r.basis, r.quoteLine]).toEqual([state, time, basis, line]);
  });

  it('stale at 181 s, not at 180 s', () => {
    expect(build([tick(550, T)], T + 180_000)).toMatchObject({ state: 'live', basis: 'now' });
    expect(build([tick(550, T)], T + 181_000)).toMatchObject({ state: 'stale', basis: 'at 14:02' });
  });
  it('a live price of unknown conditions beside an older eligible print: "at", not "now"', () => {
    const r = build([tick(550, T), tick(551, T + 200_000, { cls: 'unknown' })], T + 201_000);
    expect([r.state, r.basis, texts(r)]).toEqual(['live', 'at 14:02', AT_550]);
  });
  it('NEGATIVE: a poller repeat with a new merge time still goes stale', () => {
    const f = (ts: number) => parseTick({ symbol: 'SPY', price: 550, source: 'massive_ws', ts, trade_ts: T, print: { class: 'regular', prev_close: CLOSE } })!;
    expect(build([f(1), f(2), f((T + 600_000) / 1000)], T + 600_000).state).toBe('stale');
  });
  it('closed: Saturday, and a time from another day prints its date', () => {
    const r = build([tick(550, at('15:59:00', '2037-12-23'))], ms('2037-12-26', '12:00:00'));
    expect([r.state, r.time, r.quoteLine]).toEqual(['closed', '12-23', 'Market closed. Last quote 550.00 · 12-23 15:59 ET · Massive']);
  });
  it('no read: nothing stored and no quote; with a quote the price still shows', () => {
    const none = parseSeed({ ...seedOf(), rows: {} })!;
    expect(build([], T, none)).toMatchObject({ state: 'no_read', price: null, time: '', basis: '', quoteLine: 'Index read unavailable', completed: null, note: null });
    const r = build([tick(550, T)], T + 5000, none);
    expect(r).toMatchObject({ state: 'live', price: '550.00', change: null, note: 'Index read unavailable' });
    expect(texts(r)).toEqual(['–', '–', '–']);
  });
  it('another source is named as served', () => {
    expect(build([tick(550, T, { source: 'feed_x' })], T + 1).quoteLine).toBe('Live quote 550.00 · 12-22 14:02 ET · feed_x');
  });
  it('linkState', () => {
    expect([linkState(null, false), linkState(0, false), linkState(1, false), linkState(0, true), linkState(2, true), linkState(2, false)])
      .toEqual(['connecting', 'connecting', 'open', 'reconnecting', 'offline', 'offline']);
  });
  it('stripState: one word when both agree, else per symbol', () => {
    const live = build([tick(550, T)], T + 1);
    const q = (r: HeaderRow): HeaderRow => ({ ...r, symbol: 'QQQ' });
    expect(stripState([live, q(live)])).toBe('Live quote');
    expect(stripState([live, q(build([tick(550, T)], T + 181_000))])).toBe('SPY live · QQQ stale');
    const off = build([tick(550, T)], T + 1, seedOf(), 'offline');
    expect(stripState([off, q(off)])).toBe('Offline, reload');
    expect(stripState([])).toBe('');
  });
});

describe('notes not covered above', () => {
  it('calendar not covered', () => {
    const s = seedOf(row(), { sessions: [], calendar_reason: 'calendar_unknown' });
    const r = build([tick(550, at('10:00:00'))], at('10:00:05'), s);
    expect([r.developing, r.note]).toEqual([null, "Today's EMAs unavailable: no session calendar for this date"]);
  });
  it('a missing NEXT session does not stop a covered one', () => {
    const s = seedOf(row(), { sessions: SESSIONS.slice(0, 2), calendar_reason: 'calendar_unknown' });
    expect(texts(build([tick(550, at('10:00:00'))], at('10:00:05'), s))).toEqual(AT_550);
  });
  it('before the open', () => {
    for (const t of ['02:00:00', '09:29:59']) expect(build([], at(t)).note).toBe("Today's EMAs start at the 9:30 ET open");
  });
  it('in session: unknown conditions only, then no print at all', () => {
    expect(build([tick(550, at('10:00:00'), { cls: 'unknown' })], at('10:00:05')).note).toBe("Today's EMAs unavailable: trade conditions unknown");
    expect(build([], at('10:00:05')).note).toBe("Today's EMAs wait for the first regular trade");
  });
  it('too few bars: the unknown EMA is a dash in both sets, never 0', () => {
    const r = build([tick(550, at('10:00:00'))], at('10:00:05'), seedOf(row(CLOSES.slice(-31))));
    expect(r.note).toBe('EMA 50 needs 50 daily bars (31 here)');
    expect(texts(r)[2]).toBe('–');
    expect(r.developing!.frame.rows[2]).toMatchObject({ value: null, side: 'unknown' });
  });
});

describe('change', () => {
  const pct = (p: number, b: number) => `${p > b ? '+' : '−'}${Math.abs(((p - b) / b) * 100).toFixed(2)}%`;
  it('against the close before the print\'s own session, with its date', () => {
    expect(build([tick(550, at('10:00:00'))], at('10:00:05')).change).toEqual({ text: pct(550, CLOSE), base: '12-21' });
    expect(build([tick(530, at('10:00:00'))], at('10:00:05')).change!.text).toBe(pct(530, CLOSE));
    expect(build([tick(CLOSE, at('10:00:00'))], at('10:00:05')).change!.text).toBe('0.00%');
  });
  it('an after-hours print keeps its base once the day\'s own close is stored', () => {
    const s = seedOf(row([...CLOSES, 551], [...DATES.slice(1), DAY]));
    expect(build([tick(550, at('17:00:00'), { cls: 'extended' })], at('18:00:00'), s).change).toEqual({ text: pct(550, CLOSE), base: '12-21' });
  });
});

describe('ariaLabel', () => {
  it('live, closed, no quote', () => {
    const T = at('14:02:00');
    expect(build([tick(550, T)], T + 1).ariaLabel).toBe('SPY live quote 550.00 at 14:02 ET. EMA 9 542.80, EMA 21 539.86, EMA 50 534.42, today so far. Open SPY.');
    expect(build([tick(550, T)], T + 181_000).ariaLabel).toContain('SPY last quote 550.00 at 14:02 ET, stale.');
    expect(build([], at('08:00:00')).ariaLabel).toBe(`SPY close ${CLOSE.toFixed(2)} on 12-21, no live quote yet. EMA 9 541.00, EMA 21 538.84, EMA 50 533.79, completed 12-21. Open SPY.`);
  });
});

/* ── one read, one engine ────────────────────────────────────────────────────────────────────────────────────────── */
describe('header == strip', () => {
  it('the completed frame is readEmaFrame on the same arrays, a flat average at the third decimal included', () => {
    const r = row();
    r.curves[1] = { tone: 'ema21', values: [538.841, 538.841, 538.841, 538.841, 538.842, 538.844], last: 538.844435 };
    const strip = readEmaFrame({ asOf: r.as_of, closes: r.closes, curves: r.curves, have: r.bars });
    const head = build([], at('08:00:00'), seedOf(r)).completed!.frame;
    expect(head).toEqual(strip);
    expect(head.rows[1]).toMatchObject({ vsPrev: 'flat', vsBack: 'flat' });
  });
  it('the source steps and reads through the shared engines only', () => {
    expect(src).toMatch(/emaStep\(/);
    expect(src).toMatch(/readEmaFrame\(/);
    expect(src).not.toMatch(/2 \/ \(|\bfetch\(|quote\.update|registerSymbolInterest|useLiveQuote\(|Date\.now|#[0-9A-F]{6}/);
  });
});

describe('parseSeed', () => {
  it('takes the served payload as it is', () => {
    expect(parseSeed(JSON.parse(JSON.stringify(seedOf())))).toEqual(seedOf());
  });
  it('NEGATIVE: not a payload → null', () => {
    for (const x of [null, [], 'x', {}, { ...seedOf(), server_ms: 'x' }, { ...seedOf(), sessions: null }, { ...seedOf(), rows: null }]) expect(parseSeed(x)).toBeNull();
  });
  it('NEGATIVE: a null close or a half-served row is that row\'s failure only', () => {
    const p = parseSeed({ ...seedOf(), rows: { SPY: { ...row(), closes: [1, 2, 3, 4, 5, null] }, QQQ: row() } })!;
    expect([p.rows.SPY.ok, p.rows.QQQ.ok]).toEqual([false, true]);
    expect(parseSeed({ ...seedOf(), rows: { SPY: { ok: false, reason: 'no_history' } } })!.rows.SPY).toMatchObject({ ok: false, reason: 'no_history' });
    expect(parseSeed({ ...seedOf(), sessions: [...SESSIONS, { date: 'x' }] })!.sessions).toEqual(SESSIONS);
  });
});
