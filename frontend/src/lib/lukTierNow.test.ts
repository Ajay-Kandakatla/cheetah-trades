/* The rules of the current price beside a Luk tier row (2026-12-30). Synthetic prices and times; no clock is read. */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/luk_tier_now_2026_12_30.json';
import { parseTierBoxes, type LtbRow } from './lukTierBoxes';
import {
  countsLine, mergeNow, parseNow, takeFrame, viewOf, type Held, type NowBlock, type NowLink, type NowName, type NowState, type NowView,
} from './lukTierNow';

const DAY = '2026-12-30';
const ms = (t: string, d = DAY) => Date.parse(`${d}T${t}-05:00`);
const OPEN: NowLink = { state: 'open', conn: 1 };
const ROW = {
  symbol: 'AAA', tier: 'lead', close: 100, ema50: 80, ema150: 70, vs50_pct: 25, vs150_pct: 42.9, boundary: null, as_of: '2026-12-29',
  lists: [], sector: 'Technology', industry: null, theme: null, prior_tier: null, prior_as_of: null, direction: null,
  split_checked: true, reason: null, reason_text: null, reads: null,
} as LtbRow;
const name = (more: Partial<NowName> = {}): NowName => ({
  stored: null, stored_why: null, read_ms: ms('10:06:00'), cached: null, vwap: null, vwap_why: null, plan: null, split_today: false,
  asof_ms: ms('10:06:00'), listed: true, ...more,
});
const block = (more: Partial<NowBlock> = {}): NowBlock => ({
  state: 'ok', fault_text: null, server_ms: ms('10:06:00'), session: DAY, open_ms: ms('09:30:00'), first_bar_ms: ms('09:35:30'),
  close_ms: ms('16:00:00'), next_session_ms: ms('04:00:00', '2026-12-31'), stream_sec: 180, stored_sec: 900, reask_sec: 300,
  near_pct: null, names: {}, ...more,
});
const held = (price: number, since: number, at: number, conn = 1, seenTs = at): Held => ({
  seen: { price, ts: seenTs, conn }, print: { price, at_ms: at, since_ms: since, src: 'stream', conn },
});
const bar = (price: number, t: string, d = DAY) => ({ price, at_ms: ms(t, d) });
const see = (n: NowName | undefined, now: number, h?: Held, b = block(), link = OPEN, row = ROW) => viewOf(row, n, h, b, link, now);
const allText = (v: NowView) => [v.price_text, v.ext_text, v.vwap_text, v.sides_head, ...v.sides.map((s) => s.text), v.plan_text, v.note].join(' | ');
const frame = (price: unknown, t: number, more: object = {}) => ({ symbol: 'AAA', price, ts: t / 1000, source: 'massive_ws', ...more });

describe('state with a regular price', () => {
  it('stored 5-minute close: dated at 900 s, stale 1 ms over', () => {
    const n = name({ stored: bar(181.2, '10:05:00') });
    const at = see(n, ms('10:20:00'));
    expect([at.state, at.price_text]).toEqual(['dated', '5-minute close at 10:05 ET: $181.20']);
    const over = see(n, ms('10:20:00') + 1);
    expect([over.state, over.price_text]).toEqual(['stale', 'Stale, 15 min old · 5-minute close at 10:05 ET: $181.20 · no newer 5-minute close as of 10:06 ET']);
  });

  it('cached trade: dated at 180 s, stale 1 ms over', () => {
    const n = name({ cached: bar(181.2, '10:05:00') });
    expect(see(n, ms('10:08:00'))).toMatchObject({ state: 'dated', price_text: 'Last cached trade at 10:05 ET: $181.20' });
    expect(see(n, ms('10:08:00') + 1)).toMatchObject({ state: 'stale', price_text: 'Stale, 3 min old · last cached trade at 10:05 ET: $181.20' });
  });

  it('stream: fresh at 180 s from the EARLIER frame; then unchanged while frames are heard; then stale', () => {
    const since = ms('10:05:00');
    const h = held(181.2, since, since + 60_000);
    expect(see(name(), since + 180_000, h)).toMatchObject({ state: 'fresh', price_text: 'Now $181.20 at 10:05 ET · live stream' });
    expect(see(name(), since + 180_001, h)).toMatchObject({ state: 'unchanged', price_text: 'No price change seen since 10:06 ET: $181.20 · live stream' });
    expect(see(name(), since + 240_000, h).state).toBe('unchanged');
    expect(see(name(), since + 240_001, h)).toMatchObject({ state: 'stale', price_text: 'Stale, 4 min old · last live price at 10:05 ET: $181.20' });
  });

  it('cached trade the stream still repeats: "no price change seen" since that trade; stale 1 ms after the last frame ages out', () => {
    const n = name({ cached: bar(10, '09:59:00') });
    let h: Held | undefined;
    for (let t = ms('10:00:00'); t <= ms('10:10:00'); t += 15_000) h = takeFrame(h, frame(10, t), 1);
    expect(h?.print).toBeNull();
    expect(see(n, ms('10:02:00'), h).state).toBe('dated');
    expect(see(n, ms('10:10:00'), h)).toMatchObject({ state: 'unchanged', price_text: 'No price change seen since 09:59 ET: $10.00 · live stream' });
    expect(see(n, ms('10:13:00'), h).state).toBe('unchanged');
    expect(see(n, ms('10:13:00') + 1, h)).toMatchObject({ state: 'stale', price_text: 'Stale, 14 min old · last cached trade at 09:59 ET: $10.00' });
  });

  it('NEGATIVE cached trade: a previous connection, a cut stream, another price or a stored close is not "no price change"', () => {
    const now = ms('10:10:00');
    const n = name({ cached: bar(10, '09:59:00') });
    const heard = (price: number, conn = 1): Held => ({ seen: { price, ts: now, conn }, print: null });
    const old = { state: 'stale', price_text: 'Stale, 11 min old · last cached trade at 09:59 ET: $10.00' };
    expect(see(n, now, heard(10)).state).toBe('unchanged');
    expect(see(n, now, heard(10), block(), { state: 'open', conn: 2 })).toMatchObject(old);
    expect(see(n, now, heard(10), block(), { state: 'reconnecting', conn: 1 })).toMatchObject(old);
    expect(see(n, now, heard(10.01))).toMatchObject(old);
    expect(see(n, now)).toMatchObject(old);
    expect(see(name({ stored: bar(10, '09:45:00') }), now, heard(10)).state).toBe('stale');
  });

  it('after the close: over when the price is of the last 15 minutes, else stale with the reason and no minutes', () => {
    const late = block({ server_ms: ms('16:06:00') });
    const n = (t: string) => name({ stored: bar(50, t), read_ms: ms('16:05:00'), asof_ms: ms('16:06:00') });
    expect(see(n('16:00:00'), ms('16:00:00'), undefined, late).state).toBe('dated');
    expect(see(n('15:45:00'), ms('17:00:00'), undefined, late)).toMatchObject({ state: 'ended', price_text: 'Session over · 5-minute close at 15:45 ET: $50.00' });
    expect(see(n('15:40:00'), ms('17:00:00'), undefined, late)).toMatchObject({
      state: 'stale', price_text: 'Session over · 5-minute close at 15:40 ET: $50.00 · no newer 5-minute close as of 16:05 ET' });
    expect(see(name({ cached: bar(50, '15:59:00') }), ms('17:00:00'), undefined, late).price_text).toBe('Session over · last cached trade at 15:59 ET: $50.00');
    expect(see(name(), ms('17:00:00'), held(50, ms('15:59:00'), ms('15:59:05')), late)).toMatchObject({
      state: 'ended', price_text: 'Session over · last live price at 15:59 ET: $50.00' });
  });
});

describe('state without a regular price, in its order', () => {
  it('unavailable block, then not listed, then not yet, then an old page, then the reason', () => {
    const early = name({ stored_why: 'read_early', read_ms: ms('08:00:00'), asof_ms: ms('08:01:00') });
    expect(see(early, ms('09:35:30') - 1)).toMatchObject({ state: 'not_yet', price_text: 'No regular-session 5-minute close yet', vwap_text: 'No RTH VWAP yet' });
    expect(see(early, ms('09:35:30'))).toMatchObject({ state: 'unavailable', price_text: 'Current price unavailable: this page last asked at 08:01 ET' });
    const nb = name({ stored_why: 'no_bar', vwap_why: 'no_bar' });
    expect(see(nb, ms('10:21:00'))).toMatchObject({ state: 'no_print', price_text: 'No regular-session print up to 10:06 ET' });
    expect(see(nb, ms('10:21:00') + 1)).toMatchObject({ state: 'unavailable', price_text: 'Current price unavailable: this page last asked at 10:06 ET' });
    expect(see(name({ stored_why: 'not_read', read_ms: null }), ms('10:07:00')).price_text).toBe("Current price unavailable: no read by Luk's pass for the 12-30 session");
    expect(see(name({ stored_why: 'unreadable' }), ms('10:07:00')).price_text).toBe('Current price unavailable: the stored read failed');
  });

  it('a no-print line carries why it is old', () => {
    const v = see(name({ stored_why: 'no_bar', read_ms: ms('09:40:00'), asof_ms: ms('10:20:00') }), ms('10:21:00'));
    expect(v.price_text).toBe('No regular-session print up to 09:40 ET · not read since 09:40 ET');
  });

  it('unavailable block: no calendar, the served fault, or the failed read', () => {
    const off = { state: 'unavailable' as const };
    expect(see(undefined, ms('10:07:00'), undefined, block({ ...off, session: null, open_ms: null })).price_text).toBe('Current price unavailable: no session calendar for this date');
    expect(see(undefined, ms('10:07:00'), undefined, block({ ...off, fault_text: 'no saved list' })).price_text).toBe('Current price unavailable: no saved list');
    expect(see(undefined, ms('10:07:00'), undefined, block(off))).toMatchObject({ state: 'unavailable', price_text: 'Current price unavailable: the stored read failed' });
  });

  it('every VWAP reason has words', () => {
    const say = (vwap_why: string, more: Partial<NowName> = {}) => see(name({ vwap_why, ...more }), ms('10:07:00')).vwap_text;
    expect(see(name({ vwap: { value: 180.9, at_ms: ms('10:05:00') } }), ms('10:07:00')).vwap_text).toBe('RTH VWAP $180.90 to 10:05 ET, from 5-minute bars');
    expect(say('no_bar')).toBe('RTH VWAP unavailable: no regular-session print up to 10:06 ET');
    expect(say('read_early', { read_ms: ms('04:06:18') })).toBe('RTH VWAP unavailable: not read since 04:06 ET');
    expect(say('not_read')).toBe("RTH VWAP unavailable: no read by Luk's pass for the 12-30 session");
    for (const why of ['no_open_bar', 'no_volume', 'unreadable', 'something else']) expect(say(why)).toMatch(/^RTH VWAP unavailable: \S.+/);
  });
});

describe('which print, and where it sits', () => {
  it('the latest time wins; a tie goes stream, cache, 5-minute close', () => {
    const n = name({ stored: bar(3, '10:05:00'), cached: bar(2, '10:05:00') });
    expect(see(n, ms('10:06:00'), held(1, ms('10:04:50'), ms('10:05:00'))).price_text).toContain('$1.00');
    expect(see(n, ms('10:06:00')).price_text).toBe('Last cached trade at 10:05 ET: $2.00');
    expect(see({ ...n, stored: bar(3, '10:05:01') }, ms('10:06:00')).price_text).toContain('5-minute close');
  });

  it('a pair that straddles the open or the close is dropped, and so is another date', () => {
    const at = (a: string, b: string, now: string) => see(name({ stored_why: 'no_bar' }), ms(now), held(5, ms(a), ms(b)), block({ first_bar_ms: ms('09:30:00') }));
    expect(at('09:29:59', '09:30:00', '10:06:00')).toMatchObject({ state: 'no_print', ext_text: null });
    expect(at('09:30:00', '09:30:05', '09:31:00').state).toBe('fresh');
    expect(at('15:59:59', '16:00:01', '16:01:00')).toMatchObject({ ext_text: null });
    expect(at('16:00:00', '16:00:05', '16:01:00').ext_text).toBeNull();
    expect(at('16:00:01', '16:00:05', '16:01:00').ext_text).toBe('After hours 12-30: $5.00 at 16:00 ET · live stream');
    const other = see(name({ cached: bar(5, '10:05:00', '2026-12-29'), stored_why: 'no_bar' }), ms('10:07:00'));
    expect([other.state, other.ext_text, other.sides]).toEqual(['no_print', null, []]);
  });

  it('pre-market shows on its own line only while there is no regular price', () => {
    const pre = name({ cached: bar(180.1, '08:12:00'), stored_why: 'no_bar' });
    const v = see(pre, ms('10:07:00'));
    expect([v.state, v.ext_text, v.sides_head]).toEqual(['no_print', 'Pre-market 12-30: $180.10 at 08:12 ET · last cached trade', 'At 08:12 ET, pre-market:']);
    expect(see({ ...pre, stored: bar(181, '10:05:00') }, ms('10:07:00')).ext_text).toBeNull();
  });

  it('after hours never replaces the session line; dates appear once the day has passed (Saturday, holiday, half day)', () => {
    const run = (day: string, close: string, now: number) => see(
      name({ stored: bar(181, close, day), cached: bar(182.1, '17:32:00', day), read_ms: ms('18:00:00', day), asof_ms: ms('18:00:00', day) }), now, undefined,
      block({ session: day, open_ms: ms('09:30:00', day), first_bar_ms: ms('09:35:30', day), close_ms: ms(close, day), server_ms: ms('18:00:00', day) }));
    const same = run(DAY, '16:00:00', ms('17:40:00'));
    expect([same.state, same.price_text, same.ext_text]).toEqual(
      ['ended', 'Session over · 5-minute close at 16:00 ET: $181.00', 'After hours 12-30: $182.10 at 17:32 ET · last cached trade']);
    expect(same.sides_head).toBe('At 16:00 ET:');
    const holiday = run('2026-12-31', '16:00:00', ms('12:00:00', '2027-01-01'));
    expect([holiday.state, holiday.price_text]).toEqual(['ended', 'Session over · 5-minute close at 12-31 16:00 ET: $181.00']);
    const saturday = run('2026-12-18', '16:00:00', ms('12:00:00', '2026-12-19'));
    expect(saturday.price_text).toBe('Session over · 5-minute close at 12-18 16:00 ET: $181.00');
    const half = run('2026-12-24', '13:00:00', ms('09:00:00', '2026-12-25'));
    expect([half.state, half.price_text, half.ext_text]).toEqual(
      ['ended', 'Session over · 5-minute close at 12-24 13:00 ET: $181.00', 'After hours 12-24: $182.10 at 17:32 ET · last cached trade']);
  });
});

describe('sides', () => {
  const plan = { setup: 'pullback_reversal', trigger: 14.33, stop: 14.17, at_ms: ms('09:37:00'), stopped: false };

  it('above, below and at are judged on printed cents', () => {
    const v = see(name({ stored: bar(14.3349, '10:05:00'), vwap: { value: 14.36, at_ms: ms('10:05:00') }, plan }), ms('10:07:00'), undefined, block(), OPEN, { ...ROW, ema50: 11.23, ema150: 14.3251 });
    expect(v.sides.map((s) => [s.key, s.side, s.text])).toEqual([
      ['ema50', 'above', 'above the 50 EMA (12-29) +27.6%'], ['ema150', 'at', 'at the 150 EMA (12-29)'],
      ['vwap', 'below', 'below the RTH VWAP of 10:05 ET −0.2%'], ['trigger', 'at', 'at the trigger'], ['stop', 'above', 'above the stop +1.1%'],
    ]);
    expect(v.plan_text).toBe("Luk's stored pullback levels, 12-30 09:37 ET: trigger $14.33 · stop $14.17");
    expect(see(name({ plan: { ...plan, stopped: true } }), ms('10:07:00')).plan_text).toBe("Luk's stored pullback levels, 12-30 09:37 ET: trigger $14.33 · stop $14.17 · stopped out, by Luk's own read");
  });

  it('NEGATIVE: no daily average for a name without a tier or split today; a missing stop is unavailable, not zero', () => {
    const n = name({ stored: bar(100, '10:05:00'), vwap: { value: 99, at_ms: ms('10:05:00') } });
    const keys = (v: NowView) => v.sides.map((s) => s.key);
    expect(keys(see(n, ms('10:07:00'), undefined, block(), OPEN, { ...ROW, tier: null }))).toEqual(['vwap']);
    const split = see({ ...n, split_today: true }, ms('10:07:00'));
    expect([keys(split), split.note]).toEqual([['vwap'], 'Split today: the daily averages are not compared']);
    const noStop = see({ ...n, plan: { ...plan, stop: null } }, ms('10:07:00'));
    expect(noStop.plan_text).toMatch(/· stop unavailable$/);
    expect(keys(noStop)).not.toContain('stop');
  });

  it('NEGATIVE: "near" is never true and never printed while no percent is served; with one it is a prefix', () => {
    for (const price of [80, 80.01, 79.99, 81, 100]) {
      const v = see(name({ stored: bar(price, '10:05:00') }), ms('10:07:00'));
      expect(v.sides.some((s) => s.near)).toBe(false);
      expect(allText(v)).not.toMatch(/near/);
    }
    const v = see(name({ stored: bar(81, '10:05:00') }), ms('10:07:00'), undefined, block({ near_pct: 2 }));
    expect(v.sides.map((s) => [s.near, s.text])).toEqual([[true, 'near, above the 50 EMA (12-29) +1.3%'], [false, 'above the 150 EMA (12-29) +15.7%']]);
  });

  it('the price time heads the sides in every state but fresh, and the VWAP names its own', () => {
    const vwap = { value: 90, at_ms: ms('10:05:00') };
    const t = ms('10:08:00');
    const h = held(100, t, t + 5000);
    const heads: Partial<Record<NowState, string | null>> = {};
    const put = (v: NowView) => { heads[v.state] = v.sides_head; expect(v.sides.find((s) => s.key === 'vwap')?.text).toBe('above the RTH VWAP of 10:05 ET +11.1%'); };
    put(see(name({ vwap }), ms('10:09:00'), h));
    put(see(name({ vwap }), ms('10:12:00'), { ...h, seen: { ...h.seen, ts: ms('10:11:50') } }));
    put(see(name({ vwap, stored: bar(100, '10:05:00') }), ms('10:09:00')));
    put(see(name({ vwap }), ms('10:30:00'), h));
    expect(heads).toEqual({ fresh: null, unchanged: 'At 10:08 ET:', dated: 'At 10:05 ET:', stale: 'At 10:08 ET:' });
    put(see(name({ vwap, stored: bar(100, '15:55:00') }), ms('17:00:00')));
    expect(heads.ended).toBe('At 15:55 ET:');
    /* no regular price: the extended one heads them, and no VWAP is compared with it */
    const without: [NowState, NowName | undefined, NowBlock][] = [
      ['no_print', name({ stored_why: 'no_bar', cached: bar(100, '08:12:00') }), block()],
      ['not_read', name({ stored_why: 'read_early', cached: bar(100, '08:12:00') }), block()],
      ['unavailable', name({ stored_why: 'unreadable', cached: bar(100, '08:12:00') }), block()],
      ['not_yet', name({ stored_why: 'read_early', cached: bar(100, '08:12:00') }), block({ first_bar_ms: ms('10:08:00') })],
    ];
    for (const [state, n, b] of without) {
      const v = see({ ...(n as NowName), vwap }, ms('10:07:00'), undefined, b);
      expect([v.state, v.sides_head, v.sides.map((s) => s.key)]).toEqual([state, 'At 08:12 ET, pre-market:', ['ema50', 'ema150']]);
    }
  });
});

describe('two answers', () => {
  const at = (server: string, names: Record<string, NowName>, more: Partial<NowBlock> = {}) => block({ server_ms: ms(server), names, ...more });
  const asof = (t: string, more: Partial<NowName>) => name({ asof_ms: ms(t), ...more });

  it('the later price wins, the newer answer decides the rest', () => {
    const a = at('10:06:00', { AAA: asof('10:06:00', { stored: bar(1, '10:05:00'), cached: bar(5, '10:05:30') }) });
    const b = at('10:11:00', { AAA: asof('10:11:00', { stored: bar(2, '10:10:00'), cached: bar(4, '10:02:00'), read_ms: ms('10:11:00') }) });
    const m = mergeNow(a, b);
    expect(m.names.AAA).toMatchObject({ stored: bar(2, '10:10:00'), cached: bar(5, '10:05:30'), read_ms: ms('10:11:00'), asof_ms: ms('10:11:00'), listed: true });
    expect(mergeNow(b, a)).toEqual(m);                                                   // whichever landed last
  });

  it('a name missing from the newer answer keeps its facts, ages, and is not listed', () => {
    const m = mergeNow(at('10:06:00', { AAA: asof('10:06:00', { stored: bar(1, '10:05:00') }) }), at('10:11:00', {}));
    expect(m.names.AAA).toMatchObject({ stored: bar(1, '10:05:00'), asof_ms: ms('10:06:00'), listed: false });
    expect(see(m.names.AAA, ms('10:25:00'), undefined, m).price_text).toBe('Stale, 20 min old · 5-minute close at 10:05 ET: $1.00 · not on the newest saved Luk list');
    expect(mergeNow(m, at('10:16:00', { AAA: asof('10:16:00', {}) })).names.AAA.listed).toBe(true);
  });

  it('a newer session replaces everything; NEGATIVE: an older one, or an unavailable answer, replaces nothing', () => {
    const a = at('10:06:00', { AAA: name() });
    const next = at('10:11:00', { BBB: name() }, { session: '2026-12-31' });
    expect(mergeNow(a, next)).toBe(next);
    expect(mergeNow(next, a)).toBe(next);
    const bad = at('10:12:00', {}, { state: 'unavailable', session: null });
    expect(mergeNow(a, bad)).toBe(a);
    expect(mergeNow(bad, a)).toBe(a);
    expect(mergeNow(null, bad)).toBe(bad);
  });
});

describe('stream frames', () => {
  const t0 = ms('10:00:00');

  it('two frames with a price change = a print dated by the earlier frame', () => {
    const a = takeFrame(undefined, frame(10, t0), 1);
    expect(a).toEqual({ seen: { price: 10, ts: t0, conn: 1 }, print: null });
    const b = takeFrame(a, frame(11, t0 + 15_000), 1);
    expect(b?.print).toEqual({ price: 11, at_ms: t0 + 15_000, since_ms: t0, src: 'stream', conn: 1 });
    expect(see(name(), t0 + 20_000, b)).toMatchObject({ state: 'fresh', price_text: 'Now $11.00 at 10:00 ET · live stream' });
  });

  it('NEGATIVE stale: one price re-published every 15 s for 10 minutes is never "Now" again', () => {
    let h = takeFrame(takeFrame(undefined, frame(10, t0), 1), frame(11, t0 + 15_000), 1) as Held;
    const print = h.print;
    let flat: Held | undefined;
    for (let s = 30; s <= 600; s += 15) {
      h = takeFrame(h, frame(11, t0 + s * 1000), 1) as Held;
      flat = takeFrame(flat, frame(11, t0 + s * 1000), 1);
      expect(h.print).toBe(print);
      if (s > 180) expect(see(name(), t0 + s * 1000, h).price_text).toBe('No price change seen since 10:00 ET: $11.00 · live stream');
      expect(flat?.print).toBeNull();                                                    // never seen to change: never shown
    }
    expect(see(name(), t0 + 780_000, h).state).toBe('unchanged');
    expect(see(name(), t0 + 780_001, h)).toMatchObject({ state: 'stale', price_text: 'Stale, 13 min old · last live price at 10:00 ET: $11.00' });
  });

  it('NEGATIVE disconnect: a stream price is stale at once; a stored close is judged by its own age only', () => {
    const h = held(11, t0, t0 + 5000);
    for (const state of ['reconnecting', 'offline', 'connecting'] as const) {
      expect(see(name(), t0 + 10_000, h, block(), { state, conn: 1 })).toMatchObject({
        state: 'stale', price_text: 'Stale, live stream disconnected · last live price at 10:00 ET: $11.00' });
      expect(see(name({ stored: bar(12, '10:05:00') }), ms('10:07:00'), undefined, block(), { state, conn: 1 }).state).toBe('dated');
    }
  });

  it('NEGATIVE 90-second reconnect: nothing from before this connection is fresh, whatever its age or new time', () => {
    const back = t0 + 90_000;
    const two: NowLink = { state: 'open', conn: 2 };
    let h: Held | undefined = held(11, t0, t0);
    const old = 'Stale, from before the stream reconnected · last live price at 10:00 ET: $11.00';
    expect(see(name(), back, h, block(), two)).toMatchObject({ state: 'stale', price_text: old });
    const same = takeFrame(h, frame(11, back + 1000), 2);
    expect(see(name(), back + 1000, same, block(), two).price_text).toBe(old);
    expect(see(name(), back + 16_000, takeFrame(same, frame(11, back + 16_000), 2), block(), two).price_text).toBe(old);
    h = takeFrame(h, frame(12, back + 1000), 2);
    expect(see(name(), back + 1000, h, block(), two).price_text).toBe(old);
    h = takeFrame(h, frame(12.5, back + 6000), 2);
    expect(see(name(), back + 6000, h, block(), two)).toMatchObject({ state: 'fresh', price_text: 'Now $12.50 at 10:01 ET · live stream' });
    const cached = name({ cached: bar(11, '10:00:00') });
    for (const s of [0, 10, 90, 91, 170, 181]) expect(allText(see(cached, t0 + s * 1000, undefined, block(), two))).not.toMatch(/\bNow\b/);
  });

  it('NEGATIVE junk: nothing is invented and nothing throws', () => {
    const h = held(11, t0, t0 + 5000);
    const bad: unknown[] = [null, 1, 'x', [], {}, frame(0, t0 + 9000), frame(-1, t0 + 9000), frame(NaN, t0 + 9000), frame('12', t0 + 9000),
      frame(12, 0), frame(12, NaN), frame(12, t0 + 9000, { source: 'finnhub_rest' }), frame(12, t0 + 9000, { source: undefined }),
      frame(12, t0 + 4999), frame(11, t0 + 5000)];
    for (const p of bad) {
      expect(takeFrame(h, p, 1)).toBe(h);
      if (p !== bad[13] && p !== bad[14]) expect(takeFrame(undefined, p, 1)).toBeUndefined();
    }
  });
});

describe('NEGATIVE: what is never said', () => {
  it('"Now" is said of a live stream print only', () => {
    const n = (more: Partial<NowName>) => name({ vwap: { value: 9, at_ms: ms('10:05:00') }, ...more });
    const h = held(11, ms('10:05:00'), ms('10:05:10'));
    const pre = held(11, ms('08:05:00'), ms('08:05:10'));
    const after = held(11, ms('17:05:00'), ms('17:05:10'));
    const times = ['08:05:20', '09:31:00', '10:05:00', '10:05:20', '10:07:00', '10:30:00', '16:00:01', '17:05:20'].map((t) => ms(t));
    for (const now of times) {
      for (const [m, x] of [[{ cached: bar(1, '10:05:00') }, undefined], [{ stored: bar(1, '10:05:00') }, undefined], [{ cached: bar(1, '08:05:00') }, undefined],
        [{ cached: bar(1, '17:05:00') }, undefined], [{ stored_why: 'no_bar' }, undefined], [{ stored_why: 'read_early' }, undefined], [{}, pre], [{}, after]] as const) {
        expect(allText(see(n(m), now, x))).not.toMatch(/\bnow\b/i);
      }
      const v = see(n({}), now, h);
      expect(/\bnow\b/i.test(allText(v))).toBe(v.state === 'fresh');
    }
  });

  it('MSTR and BB shapes: "Not read since", never "no print"', () => {
    for (const [read, said] of [['04:06:18', '04:06'], ['09:26:07', '09:26']]) {
      const v = see(name({ stored_why: 'read_early', vwap_why: 'read_early', read_ms: ms(read) }), ms('10:07:00'));
      expect([v.state, v.price_text]).toEqual(['not_read', `Not read since ${said} ET`]);
      expect(allText(v)).not.toMatch(/no regular-session print/i);
    }
  });

  it('an old close says who stopped: the pass, or this page', () => {
    const n = name({ stored: bar(5, '10:05:00') });
    expect(see({ ...n, asof_ms: ms('10:30:00') }, ms('10:31:00')).price_text).toMatch(/· not read since 10:06 ET$/);
    expect(see(n, ms('10:31:00')).price_text).toMatch(/· this page last asked at 10:06 ET$/);
  });

  it('01:00 on a market day is the prior session, over and dated; 08:00 is "yet"', () => {
    const over = see(name({ stored: bar(5, '16:00:00'), asof_ms: ms('01:00:00', '2026-12-31') }), ms('01:00:00', '2026-12-31'));
    expect(over.price_text).toBe('Session over · 5-minute close at 12-30 16:00 ET: $5.00');
    for (const stored_why of ['read_early', 'not_read', 'no_bar']) {
      const v = see(name({ stored_why, vwap_why: stored_why, read_ms: ms('07:56:00'), asof_ms: ms('08:00:00') }), ms('08:00:00'));
      expect([v.state, v.price_text, v.vwap_text]).toEqual(['not_yet', 'No regular-session 5-minute close yet', 'No RTH VWAP yet']);
    }
  });

  it('a name outside the block is not a claim about Luk\'s pass', () => {
    const v = see(undefined, ms('10:07:00'));
    expect([v.state, v.price_text]).toEqual(['unavailable', 'Current price unavailable: not on the newest saved Luk list']);
    expect(allText(v)).not.toMatch(/pass|read/);
    expect(see(name({ listed: false, stored_why: 'not_read' }), ms('10:07:00')).price_text).toBe(v.price_text);
  });
});

describe('parseNow', () => {
  const raw = fixture.now as unknown as Record<string, unknown>;

  it('reads the served block', () => {
    const b = parseNow(raw) as NowBlock;
    expect(Object.keys(b.names)).toHaveLength(10);
    expect(b.names.CACH).toMatchObject({ asof_ms: b.server_ms, listed: true, plan: { trigger: 14.33, stop: 14.17 } });
  });

  it('NEGATIVE: junk, a missing window or a limit that is missing, zero or not a number is null, never a default', () => {
    for (const x of [null, undefined, 1, 'x', [], {}, { state: 'off' }, { state: 'ok' }]) expect(parseNow(x)).toBeNull();
    for (const k of ['server_ms', 'stream_sec', 'stored_sec', 'reask_sec']) {
      for (const v of [undefined, null, 0, -1, '180', NaN]) expect(parseNow({ ...raw, [k]: v })).toBeNull();
    }
    for (const k of ['session', 'open_ms', 'first_bar_ms', 'close_ms']) expect(parseNow({ ...raw, [k]: null })).toBeNull();
    expect(parseNow({ ...raw, state: 'unavailable', session: null, open_ms: null, close_ms: null, names: null })?.names).toEqual({});
  });

  it('NEGATIVE: a bad price, VWAP or plan is missing, never zero', () => {
    const zero = { price: 0, at_ms: 5 };
    const b = parseNow({ ...raw, names: { A: { stored: zero, cached: { price: 5 }, vwap: { value: NaN, at_ms: 5 }, plan: { setup: 'x', trigger: 0, stop: 0 } }, B: 7 } });
    expect(b?.names).toEqual({ A: { stored: null, stored_why: null, read_ms: null, cached: null, vwap: null, vwap_why: null, plan: null, split_today: null, asof_ms: raw.server_ms, listed: true } });
    const v = see(b?.names.A, ms('10:11:00'), undefined, b as NowBlock);
    expect(v.state).toBe('unavailable');
    expect(allText(v)).not.toMatch(/\$0/);
  });
});

describe('the fixture and the count line', () => {
  const data = parseTierBoxes(fixture);
  const b = parseNow(fixture.now) as NowBlock;
  const rows = [...(data?.boxes ?? []).flatMap((x) => x.sectors.flatMap((s) => s.names)), ...(data?.not_placed ?? [])];
  const views = rows.map((r) => viewOf(r, b.names[r.symbol], undefined, b, OPEN, b.server_ms));

  it('counts by state, zero parts left out', () => {
    expect(rows).toHaveLength(11);
    expect(countsLine(views)).toBe('Current prices: 5 dated · 1 stale · 1 no print · 2 not read · 2 unavailable');
    const of = (...s: NowState[]) => s.map((state) => ({ ...views[0], state }));
    expect(countsLine(of('unavailable', 'ended', 'not_yet', 'fresh', 'unchanged', 'fresh'))).toBe('Current prices: 2 live now · 1 no price change · 1 session over · 1 not yet · 1 unavailable');
    expect(countsLine([])).toBe('');
  });

  it('no banned word in anything a row can say', () => {
    for (const v of views) expect(allText(v)).not.toMatch(/entry|sell|target|A\+|bounce/i);
  });
});
