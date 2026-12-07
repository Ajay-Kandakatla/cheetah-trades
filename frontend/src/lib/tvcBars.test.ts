/* ⇄ TV-style chart — the bars lib (tvchart rev 2 §3.4, fe-lib, 2026-12-06). Ajay 2026-12-06: "I want you to hook up our
 * massive data in to trader view." NEGATIVES: junk payloads, bars whose t OR x does not rise, a one-bar corrected
 * close that must NOT reset, a held forming bar never compared, ticks that would invent a bar across a session edge or a
 * daily bar on a day that has not printed.
 * 2026-12-07 (tvdefault rev 2 §3.3, fe-lib) — Ajay 2026-12-07: "Can you default trading view on the top not the button on
 * the chart itself the house button but on the top. Also make it available on all Gajjals tabs and hide the gajjals
 * audited tab.. Not using it". The eight top-switch / fall-back words pinned; NEGATIVES: `allTitle` gone, no banned word. */
import { describe, expect, it } from 'vitest';
import {
  TVC_BARS_PATH, TVC_DEFAULT_TF, TVC_MAX_BARS, TVC_MAX_INFLIGHT, TVC_STAMP, TVC_TFS, TVC_WORDS,
  parseTvc, tvcApplyTick, tvcBarRange, tvcDaySeps, tvcDisplayTime, tvcInitialRange, tvcKeepRange, tvcMergeLive,
  tvcMergePage, tvcPath, tvcQueue, tvcReadout, tvcShadeRuns, tvcTickOf, tvcTradeDate, type TvcBar, tvcPosToX
} from './tvcBars';

const EST = 5 * 3600;
/** A bar at an ET wall time in December (EST): x = the wall clock as-if-UTC, t = the real epoch. */
const at = (d: string, hm: string): number => Date.parse(`${d}T${hm}:00Z`) / 1000;
const bar = (d: string, hm: string, c: number, s: TvcBar['s'] = null, extra: Partial<TvcBar> = {}): TvcBar => {
  const x = at(d, hm);
  return { t: x + EST, x, o: c, h: c + 0.05, l: c - 0.05, c, v: 1000, s, ...extra };
};
const cols = (bars: TvcBar[]) => ({
  t: bars.map((b) => b.t), x: bars.map((b) => b.x), o: bars.map((b) => b.o), h: bars.map((b) => b.h),
  l: bars.map((b) => b.l), c: bars.map((b) => b.c), v: bars.map((b) => b.v), s: bars.map((b) => b.s),
});
const SAMPLE = [bar('2026-12-04', '19:55', 1.67, 'ah'), bar('2026-12-04', '20:00', 1.68, 'on'), bar('2026-12-07', '04:00', 1.7, 'pre')];
const payload = (over: Record<string, unknown> = {}) => ({
  state: 'ok', symbol: 'ABTS', tf: '5m', bar_sec: 300,
  frames: TVC_TFS.map((k) => ({ key: k, label: k })),
  bars: cols(SAMPLE), has_more: true, forming: true, view_bars: 3, right_gap_bars: 12, roll_hour: 20,
  tick_until: at('2026-12-07', '09:30'),
  session_words: { on: '🌙 overnight', pre: 'pre-market', ah: 'after-hours' },
  splits: [{ date: '2026-12-07', from: 22, to: 1, adjusted: true, text: '🔀 1-for-22 split on 2026-12-07 — …' }],
  basis: '2026-12-07:22:1', notes: [{ kind: 'split', text: '…' }],
  as_of_et: '22:57:16', refresh_sec: 60, source: 'Massive aggregates · …', text: null, ...over,
});

describe('constants + path', () => {
  it('the path, frames and stamp are as specified', () => {
    expect(TVC_BARS_PATH).toBe('/chart-maps/tvc/bars');
    expect(TVC_STAMP).toBe('end');
    expect([...TVC_TFS]).toEqual(['1m', '5m', '15m', '1h', '1D']);
    expect(TVC_DEFAULT_TF).toBe('5m');
    expect(tvcPath('BRK.B', '5m')).toBe('/chart-maps/tvc/bars/BRK.B?tf=5m');
    expect(tvcPath('MU', '1h', 1796414400)).toBe('/chart-maps/tvc/bars/MU?tf=1h&before=1796414400');
  });
  it('NEGATIVE: a junk `before` is left off (the live window)', () => {
    for (const b of [null, undefined, 0, -5, NaN, Infinity]) expect(tvcPath('MU', '5m', b as number)).toBe('/chart-maps/tvc/bars/MU?tf=5m');
  });
  it('the words the spec fixes verbatim', () => {
    expect(TVC_WORDS.stampEnd).toBe('bar time = close · ET');
    expect(TVC_WORDS.subHidden).toBe('not drawn at this size — open ⤢');
    expect(TVC_WORDS.fault).toBe('The TV-style chart could not be drawn.');
    expect(TVC_WORDS.forming).toBe('forming');
    expect(TVC_WORDS.stampTitle).toContain('the 5-minute bar marked 09:35 covers 09:30–09:35');
  });
  it('2026-12-07: the eight top-switch / fall-back words, exact', () => {
    expect(TVC_WORDS.topLabel).toBe('Chart');
    expect(TVC_WORDS.topTv).toBe('TV');
    expect(TVC_WORDS.topHouse).toBe('House');
    expect(TVC_WORDS.topTvTitle).toBe('TradingView-style chart on our own Massive bars, on every card and in ⤢ — a card\'s served '
      + 'entry / trigger and stop lines are drawn on it. Remembered in this browser.');
    expect(TVC_WORDS.topHouseTitle).toBe('The House chart on every card and in ⤢ — its lines, zone marks and frame chips. '
      + 'Remembered in this browser.');
    expect(TVC_WORDS.topStretchOnly).toBe('Small cards keep the House chart — this pick shows in ⤢ only.');
    expect(TVC_WORDS.houseCard).toBe('House chart');
    expect(TVC_WORDS.houseCardTitle).toBe('Show the House chart on this card. Tap TV at the top to try the TV-style chart again.');
  });
  it('NEGATIVE 2026-12-07: allTitle is gone; no word says bounce, edge, "TradingView chart" or "Gajjala trigger"; stamp stays end', () => {
    expect('allTitle' in TVC_WORDS).toBe(false);
    for (const v of Object.values(TVC_WORDS)) expect(v).not.toMatch(/bounc|\bedge\b|TradingView chart|Gajjala trigger/i);
    expect(TVC_STAMP).toBe('end');
  });
});

describe('parseTvc', () => {
  it('the §3.2 payload round-trips', () => {
    const p = parseTvc(payload())!;
    expect(p.state).toBe('ok');
    expect(p.bars).toEqual(SAMPLE);
    expect(p.frames.map((f) => f.key)).toEqual([...TVC_TFS]);
    expect(p.basis).toBe('2026-12-07:22:1');
    expect(p.tick_until).toBe(at('2026-12-07', '09:30'));
    expect(p.splits[0]).toMatchObject({ date: '2026-12-07', from: 22, to: 1, adjusted: true });
    expect(p.notes).toEqual([{ kind: 'split', text: '…' }]);
    expect(p.roll_hour).toBe(20);
    expect(p.refresh_sec).toBe(60);
    expect(p.retry_sec).toBeNull();
  });
  it('NEGATIVE: junk, an unknown state, an unknown tf → null', () => {
    for (const j of [null, undefined, 'ok', 3, [], {}, { state: 'nope', tf: '5m' }, payload({ tf: '3m' }), payload({ tf: 5 }),
      payload({ bar_sec: 0 }), payload({ roll_hour: 'x' })]) {
      expect(parseTvc(j)).toBeNull();
    }
  });
  it('NEGATIVE: owner_only and busy parse with no bars (owner_only carries state + text only)', () => {
    const o = parseTvc({ state: 'owner_only', text: "The TV-style chart is the owner's only." })!;
    expect(o.state).toBe('owner_only');
    expect(o.bars).toEqual([]);
    expect(o.text).toBe("The TV-style chart is the owner's only.");
    const b = parseTvc({ state: 'busy', symbol: 'MU', tf: '1m', text: 'busy', retry_sec: 3 })!;
    expect(b.bars).toEqual([]);
    expect(b.retry_sec).toBe(3);
    expect(b.tf).toBe('1m');
  });
  it('NEGATIVE: NaN / null / 0 / negative prices are dropped; a bad v → 0; an unknown s → null', () => {
    const c = cols([bar('2026-12-07', '09:30', 1), bar('2026-12-07', '09:35', 1), bar('2026-12-07', '09:40', 1),
      bar('2026-12-07', '09:45', 1), bar('2026-12-07', '09:50', 1), bar('2026-12-07', '09:55', 1)]);
    (c.o as unknown[])[1] = NaN;
    (c.h as unknown[])[2] = null;
    (c.l as unknown[])[3] = 0;
    (c.c as unknown[])[4] = -1;
    (c.v as unknown[])[5] = NaN;
    (c.s as unknown[])[5] = 'regular';
    const p = parseTvc(payload({ bars: c }))!;
    expect(p.bars.map((b) => b.x)).toEqual([at('2026-12-07', '09:30'), at('2026-12-07', '09:55')]);
    expect(p.bars[1].v).toBe(0);
    expect(p.bars[1].s).toBeNull();
  });
  it('NEGATIVE: a t that goes backwards, and an x that does not rise while t does [C5], are dropped', () => {
    const a = bar('2026-12-07', '09:30', 1), b = bar('2026-12-07', '09:35', 1), c = bar('2026-12-07', '09:40', 1);
    const back = { ...b, t: a.t - 60 };
    const flatX = { ...c, x: b.x };
    const p = parseTvc(payload({ bars: cols([a, b, back, flatX]) }))!;
    expect(p.bars).toEqual([a, b]);
  });
  it('NEGATIVE: ragged column lengths — a bar missing a cell is dropped, never a throw', () => {
    const c = cols([bar('2026-12-07', '09:30', 1), bar('2026-12-07', '09:35', 1), bar('2026-12-07', '09:40', 1)]);
    c.c = c.c.slice(0, 2);
    c.v = c.v.slice(0, 1);
    c.s = [];
    const p = parseTvc(payload({ bars: c }))!;
    expect(p.bars).toHaveLength(2);
    expect(p.bars[1].v).toBe(0);
  });
  it('basis null / "" / a key are kept apart; a number → null; tick_until junk → null', () => {
    expect(parseTvc(payload({ basis: null }))!.basis).toBeNull();
    expect(parseTvc(payload({ basis: '' }))!.basis).toBe('');
    expect(parseTvc(payload({ basis: '2026-12-07:22:1' }))!.basis).toBe('2026-12-07:22:1');
    expect(parseTvc(payload({ basis: 5 }))!.basis).toBeNull();
    for (const j of ['x', null, NaN, {}, Infinity]) expect(parseTvc(payload({ tick_until: j }))!.tick_until).toBeNull();
  });
});

describe('stamp, range, readout', () => {
  const b = bar('2026-12-07', '09:30', 1.28, null, { o: 1.23, h: 1.3, l: 1.2, v: 12300 });
  const P = { tf: '5m' as const, bar_sec: 300, session_words: { on: '🌙 overnight', pre: 'pre-market', ah: 'after-hours' } };
  it("END stamp → the 09:30–09:35 bar is displayed at 09:35; 'start' at 09:30; 1D never shifted", () => {
    expect(tvcDisplayTime(b, 300, '5m')).toBe(at('2026-12-07', '09:35'));
    expect(tvcDisplayTime(b, 300, '5m', 'end')).toBe(at('2026-12-07', '09:35'));
    expect(tvcDisplayTime(b, 300, '5m', 'start')).toBe(at('2026-12-07', '09:30'));
    const d = { ...b, x: at('2026-12-07', '00:00') };
    expect(tvcDisplayTime(d, 86400, '1D', 'end')).toBe(d.x);
  });
  it('the range "09:30–09:35 ET" prints under BOTH stamps (it reads x, not the display time)', () => {
    expect(tvcBarRange(b, 300, '5m')).toBe('09:30–09:35');
    const r = tvcReadout(b, P, false);
    expect(r.startsWith('09:30–09:35 ET · O 1.23 H 1.30 L 1.20 C 1.28 · V ')).toBe(true);
    expect(tvcBarRange({ ...b, x: at('2026-12-07', '00:00') }, 86400, '1D')).toBe('Mon 12-07');
  });
  it('the 🌙 word is the served one; "forming" only when asked (the last bar while forming)', () => {
    const on = bar('2026-12-06', '21:00', 1, 'on');
    expect(tvcReadout(on, P, true)).toContain('🌙 overnight · forming');
    expect(tvcReadout(on, P, false)).not.toContain('forming');
    expect(tvcReadout(on, { ...P, session_words: { on: 'NIGHT' } }, false)).toContain('NIGHT');
    expect(tvcReadout(null, P, true)).toBe('');
  });
});

describe('tvcMergeLive [C13, P2]', () => {
  const held = [bar('2026-12-07', '09:30', 1), bar('2026-12-07', '09:35', 1.1), bar('2026-12-07', '09:40', 1.2), bar('2026-12-07', '09:45', 1.3)];
  it('equal overlap → spliced, history kept, added = the new bars', () => {
    const fresh = [held[2], { ...held[3], c: 1.31 }, bar('2026-12-07', '09:50', 1.4)];
    const m = tvcMergeLive(held, fresh);
    expect(m.reset).toBe(false);
    expect(m.why).toBeNull();
    expect(m.bars.map((b) => b.x)).toEqual([...held.map((b) => b.x), at('2026-12-07', '09:50')]);
    expect(m.bars[3].c).toBe(1.31);
    expect(m.added).toBe(1);
  });
  it('split day: every overlapping close ×22 → reset, why basis, history dropped', () => {
    const fresh = held.slice(1).map((b) => ({ ...b, o: b.o * 22, h: b.h * 22, l: b.l * 22, c: b.c * 22 }));
    const m = tvcMergeLive(held, fresh);
    expect(m.reset).toBe(true);
    expect(m.why).toBe('basis');
    expect(m.bars).toEqual(fresh);
  });
  it('no overlap → reset, why gap (a hole is never spliced across)', () => {
    const fresh = [bar('2026-12-08', '04:00', 1.5, 'pre')];
    const m = tvcMergeLive(held, fresh);
    expect(m).toMatchObject({ reset: true, why: 'gap', bars: fresh, added: 1 });
  });
  it('NEGATIVE: ONE corrected bar among many → spliced, NO reset, the fresh bar wins', () => {
    const fresh = [held[0], { ...held[1], c: 1.15 }, held[2], held[3]];
    const m = tvcMergeLive(held, fresh);
    expect(m.reset).toBe(false);
    expect(m.bars[1].c).toBe(1.15);
    expect(m.bars).toHaveLength(4);
  });
  it("NEGATIVE: the only overlap is held's last (forming) bar with a different close → spliced, NO reset", () => {
    const one = [bar('2026-12-07', '09:30', 1)];
    const m = tvcMergeLive(one, [{ ...one[0], c: 2 }]);
    expect(m.reset).toBe(false);
    expect(m.why).toBeNull();
    expect(m.bars[0].c).toBe(2);
    const m2 = tvcMergeLive(held, [{ ...held[3], c: 9 }, bar('2026-12-07', '09:50', 9)]);
    expect(m2.reset).toBe(false);
    expect(m2.bars).toHaveLength(5);
  });
  it('NEGATIVE: an empty fresh → held unchanged', () => {
    const m = tvcMergeLive(held, []);
    expect(m).toMatchObject({ bars: held, reset: false, why: null, added: 0 });
  });
  it('the cap keeps the newest TVC_MAX_BARS', () => {
    const many: TvcBar[] = Array.from({ length: TVC_MAX_BARS + 5 }, (_, i) => ({ t: 1e9 + i * 60, x: 1e9 - EST + i * 60, o: 1, h: 1, l: 1, c: 1, v: 1, s: null }));
    const lastB = many[many.length - 1];
    const fresh = [lastB, { ...lastB, t: lastB.t + 60, x: lastB.x + 60 }];
    const m = tvcMergeLive(many, fresh);
    expect(m.bars).toHaveLength(TVC_MAX_BARS);
    expect(m.bars[m.bars.length - 1].t).toBe(lastB.t + 60);
  });
  it('inputs are never mutated', () => {
    const h = held.map((b) => ({ ...b }));
    const snap = JSON.stringify(h);
    tvcMergeLive(h, [{ ...h[3], c: 5 }, bar('2026-12-07', '09:50', 5)]);
    expect(JSON.stringify(h)).toBe(snap);
  });
});

describe('tvcMergePage', () => {
  const held = [bar('2026-12-07', '09:40', 1.2), bar('2026-12-07', '09:45', 1.3)];
  const older = [bar('2026-12-07', '09:30', 1), bar('2026-12-07', '09:35', 1.1)];
  it('the boundary bar equal → page without it + held; added = bars prepended', () => {
    const m = tvcMergePage(held, [...older, held[0]]);
    expect(m.rejected).toBe(false);
    expect(m.bars).toEqual([...older, ...held]);
    expect(m.added).toBe(2);
  });
  it('a page with no boundary bar is accepted', () => {
    expect(tvcMergePage(held, older).bars).toEqual([...older, ...held]);
  });
  it('NEGATIVE: a boundary bar that differs → rejected, held untouched', () => {
    const m = tvcMergePage(held, [...older, { ...held[0], c: 26.4 }]);
    expect(m).toMatchObject({ rejected: true, added: 0, bars: held });
  });
  it('NEGATIVE: an empty page → added 0', () => {
    expect(tvcMergePage(held, [])).toMatchObject({ added: 0, rejected: false, bars: held });
  });
});

describe('trade dates, shading, day lines', () => {
  it('Sun 21:00 → trade date Monday; 19:55 stays its own date', () => {
    expect(tvcTradeDate(at('2026-12-06', '21:00'), 20)).toBe('2026-12-07');
    expect(tvcTradeDate(at('2026-12-04', '19:55'), 20)).toBe('2026-12-04');
    expect(tvcTradeDate(at('2026-12-07', '04:00'), 20)).toBe('2026-12-07');
  });
  it('runs for on / pre / ah by index; an overnight gap gives a day line and no invented bar', () => {
    const bars = [bar('2026-12-04', '15:55', 1), bar('2026-12-04', '16:00', 1, 'ah'), bar('2026-12-04', '19:55', 1, 'ah'),
      bar('2026-12-07', '04:00', 1, 'pre'), bar('2026-12-07', '04:05', 1, 'pre')];
    expect(tvcShadeRuns(bars)).toEqual([{ from: 1, to: 2, kind: 'ah' }, { from: 3, to: 4, kind: 'pre' }]);
    expect(tvcDaySeps(bars, 20)).toEqual([{ at: 3, label: 'Mon 12-07' }]);
    expect(bars).toHaveLength(5);
  });
  it('🌙 bars after 20:00 open the next trade date; the label carries no 🌙', () => {
    const bars = [bar('2026-12-04', '19:55', 1, 'ah'), bar('2026-12-06', '20:00', 1, 'on'), bar('2026-12-06', '20:05', 1, 'on')];
    expect(tvcShadeRuns(bars)).toEqual([{ from: 0, to: 0, kind: 'ah' }, { from: 1, to: 2, kind: 'on' }]);
    const seps = tvcDaySeps(bars, 20);
    expect(seps).toEqual([{ at: 1, label: 'Mon 12-07' }]);
    expect(seps[0].label).not.toContain('🌙');
  });
  /* refix 2026-12-07: the trade date after the 20:00 roll is the NEXT MARKET DAY, never a Saturday / Sunday / holiday. */
  it('NEGATIVE: Fri 20:00 → Monday 12-07, never Saturday 12-05', () => {
    expect(tvcTradeDate(at('2026-12-04', '20:00'), 20)).toBe('2026-12-07');
    expect(tvcTradeDate(at('2026-12-04', '23:55'), 20)).toBe('2026-12-07');
    expect(tvcTradeDate(at('2026-12-04', '20:00'), 20)).not.toBe('2026-12-05');
  });
  it('NEGATIVE: Sun 20:30 → Monday; Thu 21:00 → Friday; Fri 19:59 → Friday', () => {
    expect(tvcTradeDate(at('2026-12-06', '20:30'), 20)).toBe('2026-12-07');
    expect(tvcTradeDate(at('2026-12-03', '21:00'), 20)).toBe('2026-12-04');
    expect(tvcTradeDate(at('2026-12-04', '19:59'), 20)).toBe('2026-12-04');
  });
  it('NEGATIVE: a house holiday is skipped (Wed 11-25 20:30 → Fri 11-27; Thu 12-24 20:00 → Mon 12-28)', () => {
    expect(tvcTradeDate(at('2026-11-25', '20:30'), 20)).toBe('2026-11-27');
    expect(tvcTradeDate(at('2026-12-24', '20:00'), 20)).toBe('2026-12-28');
    expect(tvcTradeDate(at('2026-11-25', '19:55'), 20)).toBe('2026-11-25');
  });
  it('NEGATIVE: Fri 20:00 🌙 bars and the Mon 04:00 pre bar share one trade date → no extra day line between them', () => {
    const bars = [bar('2026-12-04', '19:55', 1, 'ah'), bar('2026-12-04', '20:00', 1, 'on'), bar('2026-12-07', '04:00', 1, 'pre')];
    expect(tvcDaySeps(bars, 20)).toEqual([{ at: 1, label: 'Mon 12-07' }]);
  });
  it('NEGATIVE: no s at all (1D) → no runs', () => {
    expect(tvcShadeRuns([bar('2026-12-04', '00:00', 1), bar('2026-12-07', '00:00', 1)])).toEqual([]);
  });
});

describe('ranges', () => {
  it('the first view + the right gap; keep after a prepend', () => {
    expect(tvcInitialRange(300, 180, 12)).toEqual({ from: 119.5, to: 311 });
    expect(tvcInitialRange(0, 180, 12)).toBeNull();
    expect(tvcKeepRange({ from: 10, to: 50 }, 40)).toEqual({ from: 50, to: 90 });
    expect(tvcKeepRange(null, 40)).toBeNull();
  });
});

describe('tvcTickOf', () => {
  it('the c of the newest live bar across frames, stamped last_epoch', () => {
    const live = { last_epoch: 1000, by: { '1m': [{ c: 1.1, as_of: 5 }, { c: 1.2, as_of: 9 }], '5m': [{ c: 1.3, as_of: 7 }] } };
    expect(tvcTickOf(live)).toEqual({ price: 1.2, epoch: 1000 });
  });
  it('NEGATIVE: no live, no bars, a NaN close → null', () => {
    expect(tvcTickOf(null)).toBeNull();
    expect(tvcTickOf(undefined)).toBeNull();
    expect(tvcTickOf({ last_epoch: 1, by: {} })).toBeNull();
    expect(tvcTickOf({ last_epoch: 1, by: { '1m': [{ c: NaN, as_of: 3 }] } })).toBeNull();
    expect(tvcTickOf({ last_epoch: NaN, by: { '1m': [{ c: 1, as_of: 3 }] } })).toBeNull();
  });
});

describe('tvcApplyTick [C3]', () => {
  const last = bar('2026-12-07', '10:00', 1.5, null, { o: 1.45, h: 1.55, l: 1.4, v: 777 });
  const bars = [bar('2026-12-07', '09:55', 1.45), last];
  const until = at('2026-12-07', '16:00');
  it('inside the bucket → close moved, high / low widened, volume untouched', () => {
    const up = tvcApplyTick(bars, { price: 1.6, epoch: last.t + 120 }, 300, '5m', until)!;
    expect(up).toMatchObject({ t: last.t, x: last.x, c: 1.6, h: 1.6, l: 1.4, v: 777, o: 1.45 });
    const dn = tvcApplyTick(bars, { price: 1.3, epoch: last.t + 10 }, 300, '5m', until)!;
    expect(dn).toMatchObject({ c: 1.3, l: 1.3, h: 1.55 });
  });
  it('the next bucket before tickUntil → a new bar in that bucket', () => {
    const nb = tvcApplyTick(bars, { price: 1.7, epoch: last.t + 301 }, 300, '5m', until)!;
    expect(nb).toEqual({ t: last.t + 300, x: last.x + 300, o: 1.7, h: 1.7, l: 1.7, c: 1.7, v: 0, s: null });
  });
  it("three buckets later, still before tickUntil → the bar lands in the TICK's bucket (k = 3)", () => {
    const nb = tvcApplyTick(bars, { price: 1.7, epoch: last.t + 3 * 300 + 5 }, 300, '5m', until)!;
    expect(nb.t).toBe(last.t + 900);
    expect(nb.x).toBe(last.x + 900);
  });
  it('NEGATIVE: 1D, last bar Friday, a Monday 04:30 tick → null (no Saturday candle); same day → the close moves', () => {
    const fri = { ...bar('2026-12-04', '00:00', 2), t: at('2026-12-04', '00:00') + EST };
    const mon = at('2026-12-07', '04:30') + EST;
    expect(tvcApplyTick([fri], { price: 2.2, epoch: mon }, 86400, '1D', null)).toBeNull();
    const same = tvcApplyTick([fri], { price: 2.2, epoch: at('2026-12-04', '15:00') + EST }, 86400, '1D', null)!;
    expect(same).toMatchObject({ t: fri.t, c: 2.2, h: 2.2 });
  });
  it('NEGATIVE: 5m, last bar Fri 19:55 ah, tickUntil Fri 20:00, a Monday 04:00:03 tick → null', () => {
    const f = bar('2026-12-04', '19:55', 1.67, 'ah');
    expect(tvcApplyTick([f], { price: 1.7, epoch: at('2026-12-07', '04:00') + EST + 3 }, 300, '5m', at('2026-12-04', '20:00'))).toBeNull();
  });
  it('NEGATIVE: 5m, last bar 09:25 pre, tickUntil 09:30, a 09:30:02 tick → null (the session changes)', () => {
    const p = bar('2026-12-07', '09:25', 1.2, 'pre');
    expect(tvcApplyTick([p], { price: 1.3, epoch: at('2026-12-07', '09:30') + EST + 2 }, 300, '5m', at('2026-12-07', '09:30'))).toBeNull();
  });
  /* refix 2026-12-07: a new bar is invented only when its whole bucket ends by tickUntil (its session is then provably the last bar's). */
  it('NEGATIVE: 1h, last bar 08:00 pre, tickUntil 09:30, a 09:05 print → null (the 09:00 bucket straddles 09:30)', () => {
    const p = bar('2026-12-07', '08:00', 1.2, 'pre');
    expect(tvcApplyTick([p], { price: 1.3, epoch: at('2026-12-07', '09:05') + EST }, 3600, '1h', at('2026-12-07', '09:30'))).toBeNull();
  });
  it('1h, last bar 05:00 pre, a 06:10 print, tickUntil 09:30 → a new 06:00 pre bar (the bucket ends 07:00 ≤ 09:30)', () => {
    const p = bar('2026-12-07', '05:00', 1.2, 'pre');
    const nb = tvcApplyTick([p], { price: 1.3, epoch: at('2026-12-07', '06:10') + EST }, 3600, '1h', at('2026-12-07', '09:30'))!;
    expect(nb).toMatchObject({ x: at('2026-12-07', '06:00'), t: at('2026-12-07', '06:00') + EST, s: 'pre', c: 1.3 });
  });
  /* doc refix 2026-12-07 (tv_style_chart_2026_12_06.md "Live tick"): every doc example pinned. */
  it('1h, last bar 10:00 regular, tickUntil 16:00, an 11:02 print → a new 11:00 regular bar (1h CAN open a bar in-session)', () => {
    const r = bar('2026-12-07', '10:00', 1.2, null);
    expect(tvcApplyTick([r], { price: 1.3, epoch: at('2026-12-07', '11:02') + EST }, 3600, '1h', at('2026-12-07', '16:00')))
      .toEqual({ t: at('2026-12-07', '11:00') + EST, x: at('2026-12-07', '11:00'), o: 1.3, h: 1.3, l: 1.3, c: 1.3, v: 0, s: null });
  });
  it('NEGATIVE: 1h edge buckets are never invented — 16:00, 13:00 half day, 20:00, 04:00', () => {
    const r15 = bar('2026-12-07', '15:00', 1.2, null);
    expect(tvcApplyTick([r15], { price: 1.3, epoch: at('2026-12-07', '16:05') + EST }, 3600, '1h', at('2026-12-07', '16:00'))).toBeNull();
    const r12 = bar('2026-11-27', '12:00', 1.2, null);
    expect(tvcApplyTick([r12], { price: 1.3, epoch: at('2026-11-27', '13:10') + EST }, 3600, '1h', at('2026-11-27', '13:00'))).toBeNull();
    const a19 = bar('2026-12-07', '19:00', 1.2, 'ah');
    expect(tvcApplyTick([a19], { price: 1.3, epoch: at('2026-12-07', '20:05') + EST }, 3600, '1h', at('2026-12-07', '20:00'))).toBeNull();
    const o03 = bar('2026-12-07', '03:00', 1.2, 'on');
    expect(tvcApplyTick([o03], { price: 1.3, epoch: at('2026-12-07', '04:05') + EST }, 3600, '1h', at('2026-12-07', '04:00'))).toBeNull();
  });
  it('NEGATIVE: 1D, a print on the next ET date → null even with a tickUntil (1D never makes a bar)', () => {
    const d = { ...bar('2026-12-07', '00:00', 2), t: at('2026-12-07', '00:00') + EST };
    expect(tvcApplyTick([d], { price: 2.1, epoch: at('2026-12-08', '10:00') + EST }, 86400, '1D', at('2026-12-09', '00:00'))).toBeNull();
  });
  it('NEGATIVE: 1h, a print INSIDE the forming 08:00 pre bar still moves it (k = 0 unchanged)', () => {
    const p = bar('2026-12-07', '08:00', 1.2, 'pre');
    expect(tvcApplyTick([p], { price: 1.4, epoch: at('2026-12-07', '08:40') + EST }, 3600, '1h', at('2026-12-07', '09:30')))
      .toMatchObject({ x: p.x, c: 1.4, h: 1.4, s: 'pre' });
  });
  it('5m, last bar 09:20 pre, tickUntil 09:30: a 09:25:30 print → a new 09:25 pre bar; the last bucket ending AT the edge counts', () => {
    const p = bar('2026-12-07', '09:20', 1.2, 'pre');
    const nb = tvcApplyTick([p], { price: 1.25, epoch: at('2026-12-07', '09:25') + EST + 30 }, 300, '5m', at('2026-12-07', '09:30'))!;
    expect(nb).toMatchObject({ x: at('2026-12-07', '09:25'), s: 'pre', v: 0 });
  });
  it('NEGATIVE: 15m, last bar 15:30 regular, tickUntil 16:00, a 16:01 print → null (the after-hours bucket)', () => {
    const r = bar('2026-12-07', '15:30', 1.2, null);
    expect(tvcApplyTick([r], { price: 1.3, epoch: at('2026-12-07', '16:01') + EST }, 900, '15m', at('2026-12-07', '16:00'))).toBeNull();
    expect(tvcApplyTick([r], { price: 1.3, epoch: at('2026-12-07', '15:46') + EST }, 900, '15m', at('2026-12-07', '16:00')))
      .toMatchObject({ x: at('2026-12-07', '15:45'), s: null });
  });
  it('NEGATIVE: tickUntil null → never a new bar; an older tick, a NaN / 0 price, no tick, no bars → null', () => {
    expect(tvcApplyTick(bars, { price: 1.7, epoch: last.t + 301 }, 300, '5m', null)).toBeNull();
    expect(tvcApplyTick(bars, { price: 1.7, epoch: last.t - 1 }, 300, '5m', until)).toBeNull();
    expect(tvcApplyTick(bars, { price: NaN, epoch: last.t + 1 }, 300, '5m', until)).toBeNull();
    expect(tvcApplyTick(bars, { price: 0, epoch: last.t + 1 }, 300, '5m', until)).toBeNull();
    expect(tvcApplyTick(bars, null, 300, '5m', until)).toBeNull();
    expect(tvcApplyTick([], { price: 1, epoch: 1 }, 300, '5m', until)).toBeNull();
  });
  it('inputs are never mutated', () => {
    const b2 = bars.map((b) => ({ ...b }));
    const snap = JSON.stringify(b2);
    tvcApplyTick(b2, { price: 9, epoch: last.t + 5 }, 300, '5m', until);
    tvcApplyTick(b2, { price: 9, epoch: last.t + 305 }, 300, '5m', until);
    expect(JSON.stringify(b2)).toBe(snap);
  });
});

describe('tvcQueue', () => {
  it('10 calls → never more than TVC_MAX_INFLIGHT running, FIFO', async () => {
    let running = 0, peak = 0;
    const order: number[] = [];
    const releases: Array<() => void> = [];
    const ps = Array.from({ length: 10 }, (_, i) => tvcQueue(() => new Promise<number>((res) => {
      running += 1; peak = Math.max(peak, running); order.push(i);
      releases.push(() => { running -= 1; res(i); });
    })));
    expect(running).toBe(TVC_MAX_INFLIGHT);
    while (releases.length) {
      releases.shift()!();
      await Promise.resolve(); await Promise.resolve(); await Promise.resolve();
    }
    expect(await Promise.all(ps)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
    expect(peak).toBe(TVC_MAX_INFLIGHT);
    expect(order).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
  });
  it('NEGATIVE: a rejection (or a sync throw) frees its slot', async () => {
    const fails = Array.from({ length: TVC_MAX_INFLIGHT }, (_, i) => tvcQueue(() => (i % 2 ? Promise.reject(new Error('x')) : (() => { throw new Error('y'); })())));
    const after = tvcQueue(() => Promise.resolve('ran'));
    for (const f of fails) await expect(f).rejects.toThrow();
    await expect(after).resolves.toBe('ran');
  });
});

describe('source guards', () => {
  it('no tradingview.com, no /tv/udf, no email literal, no "bounc"', async () => {
    const srcs = [(await import('./tvcBars.ts?raw')).default, (await import('./tvcIndicators.ts?raw')).default,
      (await import('./tvcDrawings.ts?raw')).default, (await import('./tvcStore.ts?raw')).default];
    for (const src of srcs as string[]) {
      expect(src).not.toMatch(/tradingview\.com/i);
      expect(src).not.toContain('/tv/udf');
      expect(src).not.toMatch(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}/);
      expect(src.toLowerCase()).not.toContain('bounc');
    }
  });
});

/* refix 2026-12-07 #2 — lightweight-charts 4.2.3 answers x = 0 for a half-bar logical, so the shades / day lines drew at
 * the pane's left edge (pounce REKR 5m). tvcPosToX asks the engine for WHOLE bars only and adds the fraction in spacings. */
describe('tvcPosToX (refix 2026-12-07)', () => {
  const xs = [100, 110, 120, 130];                       // bar j at 100 + 10 j, spacing 10
  const barX = (j: number) => (j >= 0 && j < xs.length ? xs[j] : null);
  it('a whole bar → the engine x of that bar; a half-bar edge → half a spacing off its nearest bar', () => {
    expect(tvcPosToX(2, 4, barX, 10)).toBe(120);
    expect(tvcPosToX(1.5, 4, barX, 10)).toBe(115);
    expect(tvcPosToX(2.25, 4, barX, 10)).toBe(122.5);
  });
  it('before bar 0 and past the last bar → extrapolated in spacings (the shade edges, the right gap)', () => {
    expect(tvcPosToX(-0.5, 4, barX, 10)).toBe(95);
    expect(tvcPosToX(3.5, 4, barX, 10)).toBe(135);
    expect(tvcPosToX(6, 4, barX, 10)).toBe(160);
  });
  it('only whole bars are ever asked of the engine', () => {
    const asked: number[] = [];
    tvcPosToX(113.5, 120, (j) => { asked.push(j); return 0; }, 5);
    tvcPosToX(-0.5, 120, (j) => { asked.push(j); return 0; }, 5);
    expect(asked.every(Number.isInteger)).toBe(true);
  });
  it('NEGATIVE — no bars, a non-finite position, an unknown bar x → null (not drawn, never x 0)', () => {
    expect(tvcPosToX(0, 0, barX, 10)).toBeNull();
    expect(tvcPosToX(Number.NaN, 4, barX, 10)).toBeNull();
    expect(tvcPosToX(Number.POSITIVE_INFINITY, 4, barX, 10)).toBeNull();
    expect(tvcPosToX(1.5, 4, () => null, 10)).toBeNull();
    expect(tvcPosToX(1, 4, () => Number.NaN, 10)).toBeNull();
  });
  it('NEGATIVE — a fraction with no spacing → null; a whole bar needs none', () => {
    expect(tvcPosToX(1.5, 4, barX, null)).toBeNull();
    expect(tvcPosToX(1.5, 4, barX, Number.NaN)).toBeNull();
    expect(tvcPosToX(1, 4, barX, null)).toBe(110);
  });
});
