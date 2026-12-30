/* ⤢ expandData (2026-12-29, spec shared-expand rev 2 §3.7 / §4.2, package E). The real 👀 board payload of 2026-11-23, and
 * NEGATIVES: a frame that cannot be placed exactly is words, "none are stored" is said only when every place was read, an api
 * from before `live=0` never gets the frames request and loses today's bar. */
import { describe, expect, it, vi } from 'vitest';
import board from '../components/__fixtures__/gajjala_watch_board_2026_11_23.json';
import {
  EXPAND_DAILY_VIEW_BARS, EXPAND_LOADING, EXPAND_MIN_TFS, EXPAND_RIGHT_GAP_BARS, EXPAND_ROLL_HOUR, EXPAND_WATCH_READ, EXPAND_WORDS,
  dailyTvc, expandAlertDailyPath, expandDailyPath, expandDataOf, expandFramesPath, expandMinuteWords, expandNeedsFrames, expandNone, expandWatchPath,
  parseExpandDaily, parseExpandFrames, parseExpandWatch, storedTvc, type ExpandDaily, type ExpandMinTf, type ExpandState,
} from './expandData';
import type { GgcPayload } from './gajjalaCardView';
import { parseGgw, type GgwBoard, type GgwFrame, type GgwRow } from './gajjalaWatch';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const ROWS = (parseGgw(clone(board)) as GgwBoard).rows;
const ZONE = ROWS.find((r) => r.symbol === 'ZONE')!;
const frame = (tf: string): GgwFrame => clone(ZONE.frames.find((f) => f.tf === tf)!);
/** A backend source file (the specifier is built at run time: the project has no node types). */
const be = async (p: string): Promise<string> => {
  const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  return fs.readFileSync(`${(globalThis as any).process.cwd()}/../backend/${p}`, 'utf8');
};

const DAYS = ['2026-12-23', '2026-12-24', '2026-12-28', '2026-12-29'];
const tile = (days: string[] = DAYS) => ({
  symbol: 'MU', bars: days.map((t, i) => ({ t, o: 10 + i, h: 11 + i, l: 9 + i, c: 10.5 + i, v: 1000 })),
  bands: [{ kind: 'demand', lo: 8, hi: 9 }], lines: [{ price: 12, label: 'PWH', tone: 'key' }], curves: [], markers: [],
});
const cards = (o: Record<string, unknown> = {}) => ({ bars: 252, tiles: { MU: tile() }, missing: [], failed: [], live: false, ...o });
const TODAY = '2026-12-29';

describe('the three reads', () => {
  it('each carries its stored switch; the 👀 read always names the stock (never the bare board)', () => {
    expect(expandDailyPath('MU')).toBe('/chart-maps/card-charts?symbols=MU&live=0');
    expect(expandWatchPath('BRK.B')).toBe('/chart-maps/gajjala-watch?symbols=BRK.B');
    expect(expandFramesPath('MU')).toBe('/chart-maps/gajjala/frames/MU?stored=1');
    expect(EXPAND_WATCH_READ).toBe(true);
  });

  it('2026-12-30, an alert chart: the same daily read plus `rvol=1`, and `live=0` still last (no price feed)', () => {
    expect(expandAlertDailyPath('BRK.B')).toBe('/chart-maps/card-charts?symbols=BRK.B&rvol=1&live=0');
    expect(expandAlertDailyPath('MU').replace('&rvol=1', '')).toBe(expandDailyPath('MU'));
  });

  it('the typed numbers are the backend\'s own', async () => {
    expect(await be('chart_maps/gajjala_watch/constants.py')).toMatch(new RegExp(`RUNCHART_RIGHT_GAP_BARS = ${EXPAND_RIGHT_GAP_BARS}\\b`));
    expect(await be('overnight/session.py')).toMatch(new RegExp(`SESSION_OPEN_ET = dtime\\(${EXPAND_ROLL_HOUR}, 0\\)`));
    expect(await be('chart_maps/tvc_bars.py')).toMatch(new RegExp(`"1D": \\("bars", ${EXPAND_DAILY_VIEW_BARS}\\)`));
  });
});

describe('storedTvc: a stored minute frame', () => {
  it('real payload, every row and frame: bars 1:1, START-stamped, t − x is the ET offset (18,000 s) on every bar', () => {
    let n = 0;
    for (const r of ROWS) {
      for (const f of r.frames) {
        if (!f.tile.bars.length) continue;
        const s = storedTvc(f, r.symbol, r.as_of_et);
        expect(s.words, `${r.symbol} ${f.tf}`).toBeNull();
        expect(s.p.bars).toHaveLength(f.tile.bars.length);
        for (const b of s.p.bars) { expect(b.t - b.x).toBe(18000); n += 1; }
      }
    }
    expect(n).toBe(2100);
    const p = storedTvc(frame('5m'), 'ZONE', '11:00').p;
    expect(new Date(p.bars[0].x * 1000).toISOString()).toBe('2026-11-20T04:00:00.000Z');          // labelled 04:05, its close
    expect(p).toMatchObject({
      state: 'ok', tf: '5m', bar_sec: 300, refresh_sec: 0, has_more: false, forming: false, tick_until: null, basis: null,
      right_gap_bars: 12, roll_hour: 20, source: 'Stored bars', as_of_et: '11:00', view_bars: 84,
    });
    expect(p.frames.map((x) => x.key)).toEqual(['1m', '5m', '15m', '1D']);
    expect(p.bars[0].s).toBe('pre');
  });

  it('the server\'s 9 / 21 / VWAP and the overlay\'s 50 with its `last`; a line it did not send is named, never made up', () => {
    const f = frame('5m');
    const bare = storedTvc(f, 'ZONE');
    expect(bare.served!.ema9).toEqual(f.tile.curves!.find((c) => c.tone === 'ema9')!.values);
    expect(bare.served!.ema50).toBeUndefined();
    expect(bare.p.notes.map((x) => x.text)).toEqual([EXPAND_WORDS.minuteNote, 'EMA 50 is not stored for this frame.']);
    f.tile.ema_overlay = [{ tone: 'ema50', label: '50 EMA', values: f.tile.bars.map(() => 33.33), last: 33.3333 }];
    const full = storedTvc(f, 'ZONE');
    expect(full.served!.ema50!.every((v) => v === 33.33)).toBe(true);
    expect(full.last).toEqual({ ema50: 33.3333 });
    expect(full.p.notes).toHaveLength(1);
    f.tile.ema_overlay[0].values.pop();                                                             // no longer 1:1
    expect(storedTvc(f, 'ZONE').served!.ema50).toBeUndefined();
    f.tile.curves = []; f.tile.ema_overlay = [];
    expect(storedTvc(f, 'ZONE').served).toEqual({});                                                // {}, never null
  });

  it.each<[string, (f: GgwFrame) => void]>([
    ['no axis', (f) => { f.axis = null; }],
    ['no start_epoch', (f) => { f.axis!.start_epoch = null; }],
    ['no frame_min', (f) => { f.axis!.frame_min = null; }],
    ['ragged lengths', (f) => { f.axis!.x.pop(); }],
    ['a bad price', (f) => { f.tile.bars[3].c = null as unknown as number; }],
    ['a bad label', (f) => { f.tile.bars[3].t = 'soon'; }],
    ['a label that is not its slot', (f) => { f.axis!.x[3] += 1; }],
    ['time not rising', (f) => { f.axis!.x[3] = f.axis!.x[2]; f.tile.bars[3].t = f.tile.bars[2].t; }],
  ])('NEGATIVE %s → words, no bar', (_n, spoil) => {
    const f = frame('5m');
    spoil(f);
    const retry = vi.fn();
    const s = storedTvc(f, 'ZONE', null, retry);
    expect(s).toMatchObject({ words: EXPAND_WORDS.unread, retry, served: {} });
    expect(s.p.bars).toEqual([]);
    expect(s.p.frames).toHaveLength(4);                                                             // he can still switch frame
  });
});

describe('the daily tile', () => {
  it('closed bars at UTC midnight, the browser\'s own averages, and a note that says which close is last', () => {
    const d = parseExpandDaily(cards(), 'MU', TODAY)!;
    expect(d.stored).toBe(true);
    const s = dailyTvc(d.tile!, 'MU');
    expect(s.p.bars.map((b) => b.t)).toEqual(DAYS.map((x) => Date.parse(`${x}T00:00:00Z`) / 1000));
    expect(s.p).toMatchObject({ tf: '1D', bar_sec: 86400, view_bars: 126, as_of_et: 'Daily closes through 12-29', refresh_sec: 0 });
    expect(s.p.notes.map((n) => n.text)).toEqual(['Daily closes through 12-29.']);
    expect(s.served).toBeNull();
  });

  it('NEGATIVE an older api (no `"live": false`): a bar dated today is dropped, and only that', () => {
    const { live: _l, ...old } = cards();
    const d = parseExpandDaily(old, 'MU', TODAY)!;
    expect(d.stored).toBe(false);
    expect(d.tile!.bars.map((b) => b.t)).toEqual(DAYS.slice(0, 3));
    for (const live of [true, 'false', 0, null]) expect(parseExpandDaily({ ...old, live }, 'MU', TODAY)!.stored).toBe(false);
    expect(parseExpandDaily({ ...old, tiles: { MU: tile([TODAY]) } }, 'MU', TODAY)).toEqual({ stored: false, tile: null, none: true });
  });

  it('NEGATIVE missing → none; failed, junk → never "none"', () => {
    expect(parseExpandDaily(cards({ tiles: {}, missing: ['MU'] }), 'MU', TODAY)).toEqual({ stored: true, tile: null, none: true });
    expect(parseExpandDaily(cards({ tiles: {}, failed: ['MU'] }), 'MU', TODAY)).toEqual({ stored: true, tile: null, none: false });
    expect(parseExpandDaily(cards({ tiles: { MU: 7 } }), 'MU', TODAY)!.none).toBe(false);
    for (const junk of [null, 'x', [], 3]) expect(parseExpandDaily(junk, 'MU', TODAY)).toBeNull();
    const t = tile(); t.bars[1].t = '2026-12-23';
    expect(dailyTvc(t as never, 'MU').words).toBe(EXPAND_WORDS.unread);
  });
});

describe('the other two answers', () => {
  it('the 👀 row; not on that board → null; owner_only / error / junk → cannot be used', () => {
    expect(parseExpandWatch(board, 'ZONE')!.symbol).toBe('ZONE');
    expect(parseExpandWatch(board, 'MU')).toBeNull();
    for (const j of [{ state: 'owner_only' }, { state: 'error' }, null, 'x', { state: 'ok' }]) expect(parseExpandWatch(j, 'MU')).toBeUndefined();
  });

  it('the frames count only with `"stored": true`', () => {
    const ok = { state: 'ok', symbol: 'MU', session: '2026-12-29', is_today: true, frames: [], stored: true };
    expect(parseExpandFrames(ok)!.symbol).toBe('MU');
    for (const j of [{ ...ok, stored: undefined }, { ...ok, stored: 'true' }, { state: 'error', stored: true }, null]) expect(parseExpandFrames(j)).toBeNull();
  });
});

/* ── what one stock can show ── */
const okDaily = (o: Partial<ExpandDaily> = {}): ExpandState['daily'] => ({ at: 'ok', v: { stored: true, tile: tile() as never, none: false, ...o } });
const failed = { at: 'failed' } as const;
const onWatch = (tfs: string[] = ['1m', '5m', '15m'], o: Partial<GgwRow> = {}): ExpandState['watch'] => (
  { at: 'ok', v: { ...clone(ZONE), frames: clone(ZONE).frames.filter((f) => tfs.includes(f.tf)), ...o } });
const cardFrames = (tfs: string[], o: Partial<GgcPayload> = {}): ExpandState['frames'] => ({
  at: 'ok', v: {
    state: 'ok', symbol: 'ZONE', session: '2026-11-20', is_today: true, in_window: true, as_of_et: '10:30', stale: false, text: null,
    frames: (['15m', '5m', '1m'] as const).map((tf) => { const f = frame(tf); if (!tfs.includes(tf)) f.tile.bars = []; return f; }), ...o,
  },
});
const st = (o: Partial<ExpandState>): ExpandState => ({ ...EXPAND_LOADING, ...o });
const NONE_ON_WATCH: ExpandState['watch'] = { at: 'ok', v: null };
const words = (s: ExpandState) => EXPAND_MIN_TFS.map((tf) => expandDataOf(s, 'ZONE', () => {}).byTf[tf].stored.words);

describe('expandNeedsFrames', () => {
  it('only with an empty minute frame AND an api that echoed `"live": false`', () => {
    expect(expandNeedsFrames({ daily: okDaily(), watch: NONE_ON_WATCH })).toBe(true);
    expect(expandNeedsFrames({ daily: okDaily(), watch: onWatch(['1m']) })).toBe(true);
    expect(expandNeedsFrames({ daily: okDaily(), watch: failed })).toBe(true);
    expect(expandNeedsFrames({ daily: okDaily(), watch: onWatch() })).toBe(false);
    expect(expandNeedsFrames({ daily: okDaily({ stored: false }), watch: NONE_ON_WATCH })).toBe(false);
    expect(expandNeedsFrames({ daily: failed, watch: NONE_ON_WATCH })).toBe(false);
    expect(expandNeedsFrames({ daily: { at: 'loading' }, watch: NONE_ON_WATCH })).toBe(false);
  });
});

describe('2026-12-30: the served ATR9 / ADR9 and relative-volume blocks', () => {
  const block = { status: 'ready', reads: {} };
  const of = (body: unknown) => {
    const v = parseExpandDaily(body, 'MU', TODAY)!;
    return { v, d: expandDataOf(st({ daily: { at: 'ok', v }, watch: NONE_ON_WATCH }), 'MU', () => {}) };
  };
  it('handed through as served, null included', () => {
    const { v, d } = of(cards({ rvol: block, tiles: { MU: { ...tile(), daily_range: null } } }));
    expect(v.rvol).toBe(block); expect(d.rvol).toBe(block);
    expect(d.dailyRange).toBeNull();
  });
  it('NEGATIVE: an older api sends neither → neither key; still reading or failed → neither key', () => {
    const { v, d } = of(cards());
    expect(v).not.toHaveProperty('rvol');
    for (const x of [d, expandDataOf(EXPAND_LOADING, 'MU', () => {}), expandDataOf(st({ daily: { at: 'failed' } }), 'MU', () => {})]) {
      expect(x).not.toHaveProperty('rvol'); expect(x).not.toHaveProperty('dailyRange');
    }
  });
});

describe('expandDataOf', () => {
  it('no stored minute bar anywhere: Daily with zones and key lines; 1 / 5 / 15 and the profile in words', () => {
    const d = expandDataOf(st({ daily: okDaily(), watch: NONE_ON_WATCH, frames: cardFrames([]) }), 'MU', () => {});
    expect(d.byTf['1D'].stored.p.bars).toHaveLength(4);
    expect(d.daily).toEqual({ bands: tile().bands, lines: tile().lines });
    expect(d.byTf['5m'].stored.words).toBe('No 5-minute bars are stored for MU. This view does not ask the price feed for them.');
    expect(d.byTf['5m'].stored.retry).toBeNull();
    expect(d.byTf['5m'].stored.served).toEqual({});
    expect(d.profile).toBeNull();
    expect(d.noProfile).toBe('No volume profile: it is built from 1-minute bars, and none are stored for MU.');
    expect(d.frames).toEqual([]);
    expect(d.today).toEqual([]);
  });

  it('a name on the 👀 board: every frame from its tile, the head stamped with those bars', () => {
    const d = expandDataOf(st({ daily: okDaily(), watch: onWatch() }), 'ZONE', () => {});
    for (const tf of EXPAND_MIN_TFS) expect(d.byTf[tf].stored.p.state).toBe('ok');
    expect(d.byTf['5m'].head).toEqual({ from_session: null, as_of_et: '11:00', stale: false });
    expect(d.byTf['1D'].head.as_of_et).toBeNull();
    expect(d.today.map((f) => f.tf)).toEqual(['1m', '5m', '15m']);
    expect(d.noProfile).toBe('No volume profile is stored for ZONE.');                             // its 1-minute bars ARE stored
  });

  it('the 🚩 read fills the empty frames only', () => {
    const d = expandDataOf(st({ daily: okDaily(), watch: onWatch(['1m']), frames: cardFrames(['5m', '1m']) }), 'ZONE', () => {});
    expect(d.byTf['1m'].head.as_of_et).toBe('11:00');
    expect(d.byTf['5m'].head.as_of_et).toBe('10:30');
    expect(d.byTf['15m'].stored.words).toBe(expandNone('15m', 'ZONE'));
  });

  it('the 👀 read failed → the 🚩 frames still draw, and an empty frame is "could not be read", never "none"', () => {
    const retry = vi.fn();
    const d = expandDataOf(st({ daily: okDaily(), watch: failed, frames: cardFrames(['5m']) }), 'ZONE', retry);
    expect(d.byTf['5m'].stored.p.state).toBe('ok');
    expect(d.byTf['1m'].stored).toMatchObject({ words: EXPAND_WORDS.unread, retry });
    expect(d.noProfile).toBe(EXPAND_WORDS.unread);
  });

  it('NEGATIVE store down (503) / frames failed / older api / still reading: none of them says "none are stored"', () => {
    expect(words(st({ daily: failed, watch: NONE_ON_WATCH }))).toEqual(Array(3).fill(EXPAND_WORDS.unread));
    expect(words(st({ daily: okDaily(), watch: NONE_ON_WATCH, frames: failed }))).toEqual(Array(3).fill(EXPAND_WORDS.unread));
    expect(words(st({ daily: okDaily({ stored: false }), watch: NONE_ON_WATCH }))).toEqual(Array(3).fill(EXPAND_WORDS.oldApi));
    expect(words(st({ daily: okDaily(), watch: NONE_ON_WATCH }))).toEqual([null, null, null]);
    expect(words(EXPAND_LOADING)).toEqual([null, null, null]);
    expect(expandMinuteWords(st({ daily: okDaily({ stored: false }), watch: NONE_ON_WATCH }), '5m', 'MU').again).toBe(false);   // a retry would cost a read
    expect(expandDataOf(st({ daily: failed }), 'MU', () => {}).byTf['1D'].stored.words).toBe(EXPAND_WORDS.unread);
    expect(expandDataOf(st({ daily: okDaily({ tile: null, none: true }) }), 'MU', () => {}).byTf['1D'].stored.words).toBe(expandNone('1D', 'MU'));
  });

  it('NEGATIVE bars of an earlier session: named in the head, no price for the book, no entry / stop lines', () => {
    const w = onWatch(undefined, { from_session: '2026-11-19' });
    if (w.at === 'ok') w.v!.frames.forEach((f) => { f.tile.lines = [{ price: 5, label: 'TRIGGER', tone: 'buy' }]; });
    const d = expandDataOf(st({ daily: okDaily(), watch: w }), 'ZONE', () => {});
    expect(d.byTf['5m' as ExpandMinTf].head.from_session).toBe('2026-11-19');
    expect(d.today).toEqual([]);
    expect(d.frames.every((f) => f.tile.lines.length === 0)).toBe(true);
  });
});
