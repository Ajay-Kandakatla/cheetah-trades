/**
 * ⏰ GgTimeWindow — the 2026-11-24 glow + the 2026-12-09 ET clock strip.
 * Ajay 2026-11-24, verbatim: "can you add a reminder of that somwhere for me like radiating when we enter those timings".
 * Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
 * clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".
 *
 * The strip no longer hides outside a window: ET clock + NOW / ⏳ / NEXT tags built from SERVED pieces, a fixed-width
 * countdown, every sentence in the ⓘ fold. Nothing renders without a served block of the right kind; a failed refetch
 * keeps the previous block and the existing 30 s tick retries (reject / non-ok / unparseable only — never on a parsed
 * wrong-shape body). [C3 refix] a parsed block of another ET date (server clock behind at midnight) shows as stale
 * AND re-GETs on the same beat until the served date matches. The fixture is a HAND copy of the served shape with SENTINEL words (NEXTW / INW / ENDSW, L1 / L2 /
 * QL, SHORT1 / SHORT2 / REST1 / QNOTE, CLOCK2 / RESTCLOCK / CAVEAT / COST) so a typed word cannot pass. Fake timers fake
 * setTimeout too (the 1 s tick is aligned with one setTimeout): no waitFor / findBy here — flush() + act.
 * 📱 rules are CSS source guards (jsdom has no layout).
 */
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgTimeWindow } from './GgTimeWindow';
import { activeWindow, etMinutes, hhmmMinutes, type GgTimeWindow as Win, type GgTimeWindows } from '../lib/ggTimeWindows';
import { CLOCK_TICK_MS, TICK_MS } from '../hooks/useGgTimeWindows';
import { resetGgFold } from '../lib/ggFold';

vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const W1_TEXT = 'W1 SERVED TEXT — test words';
const W2_TEXT = 'W2 SERVED TEXT — test words';
const SRC = 'SOURCE LINE — test words';
const FOLD_SENTINELS = [W1_TEXT, W2_TEXT, SRC, 'CLOCK2', 'RESTCLOCK', 'CAVEAT', 'COST'];
const WORDS = { next: 'NEXTW', in: 'INW', ends_in: 'ENDSW' };
const CD_RE = /^\d\d[dhm] \d\d[hms]$/;
const WORDING_RE = /win rate|winners win|win %|ideal|always-on/i;

const at = (day: string, hhmm: string, off = '-05:00') => `${day}T${hhmm}:00${off}`;
function windowsFor(day: string, off = '-05:00'): Win[] {
  return [
    { key: 'burst_window', start: '09:30', end: '10:30', label: 'L1', text: W1_TEXT, pct: 1, clock_pct: 1, multiple: 1,
      short_text: 'SHORT1', clock_text: null, start_at: at(day, '09:30', off), end_at: at(day, '10:30', off), quiet_text: 'QNOTE',
      rest: { start: '09:45', end: '10:30', short_text: 'REST1', clock_text: 'RESTCLOCK', start_at: at(day, '09:45', off) } },
    { key: 'second_wave', start: '15:00', end: '17:00', label: 'L2', text: W2_TEXT, pct: 1, clock_pct: 1, multiple: 1,
      short_text: 'SHORT2', clock_text: 'CLOCK2', start_at: at(day, '15:00', off), end_at: at(day, '17:00', off), quiet_text: null,
      rest: null },
  ];
}
const quietFor = (day: string, off = '-05:00') => ({
  key: 'no_trade_open', start: '09:30', end: '09:45', label: 'QL', pct: 1, clock_pct: 1, multiple: 1,
  start_at: at(day, '09:30', off), end_at: at(day, '09:45', off),
});
function makeBlock(day = '2026-11-24', nextDay = '2026-11-25'): GgTimeWindows {
  return {
    kind: 'gajjala_time_windows', date: day, closed: false, closed_reason: null, half_day: false, state: 'ok',
    windows: windowsFor(day), note: null, source_text: SRC, fault_text: null,
    quiet: quietFor(day),
    next: { date: nextDay, half_day: false, windows: windowsFor(nextDay), quiet: quietFor(nextDay) },
    day_text: null, caveat_text: 'CAVEAT', cost_text: 'COST', words: { ...WORDS },
  };
}
const BLOCK = makeBlock();
/** The 2026-11-24 shape — what the live api serves until the deploy. */
const OLD: GgTimeWindows = {
  kind: 'gajjala_time_windows', date: '2026-11-24', closed: false, closed_reason: null, half_day: false, state: 'ok',
  windows: [
    { key: 'burst_window', start: '09:30', end: '10:30', label: 'L1', text: W1_TEXT },
    { key: 'second_wave', start: '15:00', end: '17:00', label: 'L2', text: W2_TEXT },
  ],
  note: null, source_text: SRC, fault_text: null,
};
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

/** EST (UTC−5) dates only: ET "hh:mm[:ss[.mmm]]" on `day` → the UTC instant. */
const et = (hms: string, day = '2026-11-24') => {
  const [h, m, s = '0'] = hms.split(':');
  const [y, mo, d] = day.split('-').map(Number);
  return new Date(Date.UTC(y, mo - 1, d, Number(h) + 5, Number(m), 0) + Math.round(Number(s) * 1000));
};

let fetchMock: ReturnType<typeof vi.fn>;
function serve(body: unknown, ok = true) {
  fetchMock = vi.fn(() => Promise.resolve({ ok, json: () => Promise.resolve(clone(body)) }));
  vi.stubGlobal('fetch', fetchMock);
}
async function flush() {
  await act(async () => { for (let i = 0; i < 5; i++) await Promise.resolve(); });
}
async function advance(ms: number) {
  await act(async () => { vi.advanceTimersByTime(ms); });
  await flush();
}
async function mountAt(hms: string, body: unknown = BLOCK, props: { enabled?: boolean } = {}, day?: string) {
  vi.setSystemTime(et(hms, day));
  serve(body);
  const r = render(<GgTimeWindow {...props} />);
  await flush();
  return r;
}
const pieces = (testid: string) => {
  const tag = screen.getByTestId(testid);
  return Array.from(tag.querySelectorAll('[data-testid="gg-tw-piece"]')).map((n) => n.textContent);
};
const rowText = () => (document.querySelector('.gg-tw-row') as HTMLElement).textContent || '';
const clockText = () => screen.getByTestId('gg-clock-et').textContent;
function expectRowClean() {
  const row = rowText();
  for (const s of FOLD_SENTINELS) expect(row).not.toContain(s);
  for (const n of Array.from(document.querySelectorAll('[data-testid="gg-tw-cd"]'))) expect(n.textContent).toMatch(CD_RE);
}

function memStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; },
  };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  vi.stubGlobal('localStorage', memStorage());
  resetGgFold();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('GgTimeWindow — the clock strip states (served pieces only)', () => {
  it('08:18 → NEXT to the Burst window: head · countdown · share · the ⏳ note; no glow', async () => {
    await mountAt('08:18');
    const el = screen.getByTestId('gg-time-window');
    expect(el).toHaveAttribute('data-state', 'next');
    expect(el).toHaveAttribute('data-window', 'burst_window');
    expect(el).not.toHaveClass('gg-tw-glow');
    expect(el).not.toHaveClass('gg-tw-on');
    expect(pieces('gg-clock-next')).toEqual(['NEXTW L1 09:30 ET', 'INW 01h 12m', 'SHORT1', 'QNOTE']);
    expect(clockText()).toBe('08:18:00 ET');
    expectRowClean();
  });

  it('12:00 → NEXT to the Second wave; no ⏳ piece on W2', async () => {
    await mountAt('12:00');
    expect(pieces('gg-clock-next')).toEqual(['NEXTW L2 15:00 ET', 'INW 03h 00m', 'SHORT2']);
    expectRowClean();
  });

  it('09:35 → NOW Burst window + the ⏳ GG no-trade tag; glowing; one GET', async () => {
    await mountAt('09:35');
    const el = screen.getByTestId('gg-time-window');
    expect(el).toHaveAttribute('data-state', 'now');
    expect(el).toHaveAttribute('data-window', 'burst_window');
    expect(el).toHaveClass('gg-tw-glow');
    expect(el).toHaveClass('gg-tw-on');
    expect(el).toHaveAttribute('data-motion', 'glow');
    expect(pieces('gg-clock-now')).toEqual(['L1', 'SHORT1', 'ENDSW 55m 00s']);
    expect(pieces('gg-clock-quiet')).toEqual(['QL', 'ENDSW 10m 00s']);
    const q = screen.getByTestId('gg-clock-quiet');
    expect(q.className).not.toMatch(/glow/);
    expect(q.querySelector('[data-piece="share"]')).toBeNull();
    expect(screen.queryByTestId('gg-clock-next')).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/chart-maps\/gajjala\/time-windows$/);
    expectRowClean();
  });

  it('[C2] 09:50 → the NOW tag prints the REST share, never the whole-hour share; no ⏳ tag', async () => {
    await mountAt('09:50');
    expect(pieces('gg-clock-now')).toEqual(['L1', 'REST1', 'ENDSW 40m 00s']);
    expect(rowText()).not.toContain('SHORT1');
    expect(screen.queryByTestId('gg-clock-quiet')).toBeNull();
    expectRowClean();
  });

  it('[C2] the tick swaps SHORT1 → REST1 between 09:44:59 and 09:45:00 with no GET', async () => {
    await mountAt('09:44:59');
    expect(pieces('gg-clock-now')).toEqual(['L1', 'SHORT1', 'ENDSW 45m 01s']);
    expect(screen.getByTestId('gg-clock-quiet')).toBeInTheDocument();
    await advance(CLOCK_TICK_MS);
    expect(pieces('gg-clock-now')).toEqual(['L1', 'REST1', 'ENDSW 45m 00s']);
    expect(screen.queryByTestId('gg-clock-quiet')).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('[C2] NEGATIVE: rest null (off the slot grid) and rest.start_at garbage → SHORT1 at 09:50', async () => {
    const off = clone(BLOCK);
    off.windows[0].rest = null;
    const r = await mountAt('09:50', off);
    expect(pieces('gg-clock-now')).toEqual(['L1', 'SHORT1', 'ENDSW 40m 00s']);
    r.unmount();
    const bad = clone(BLOCK);
    bad.windows[0].rest!.start_at = 'garbage';
    await mountAt('09:50', bad);
    expect(pieces('gg-clock-now')).toEqual(['L1', 'SHORT1', 'ENDSW 40m 00s']);
  });

  it('[C1] 15:30 → NOW Second wave: label · share · countdown', async () => {
    await mountAt('15:30');
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-window', 'second_wave');
    expect(pieces('gg-clock-now')).toEqual(['L2', 'SHORT2', 'ENDSW 01h 30m']);
    expect(screen.queryByTestId('gg-clock-quiet')).toBeNull();
    expectRowClean();
  });

  it('17:30 → NEXT is the served next session (its weekday in the head)', async () => {
    await mountAt('17:30');
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'next');
    expect(pieces('gg-clock-next')).toEqual(['NEXTW L1 Wed 09:30 ET', 'INW 16h 00m', 'SHORT1', 'QNOTE']);
    expectRowClean();
  });

  it('Friday 17:30 with a Monday next → "INW 02d 16h" and Mon in the head', async () => {
    await mountAt('17:30', makeBlock('2026-12-11', '2026-12-14'), {}, '2026-12-11');
    const p = pieces('gg-clock-next');
    expect(p[0]).toBe('NEXTW L1 Mon 09:30 ET');
    expect(p[1]).toBe('INW 02d 16h');
    expectRowClean();
  });

  it('closed day inside the W1 clock span: the served day marker, no NOW tag, no glow, next = the next session', async () => {
    await mountAt('09:45', { ...clone(BLOCK), closed: true, closed_reason: 'weekend', day_text: 'DAYTXT' });
    const el = screen.getByTestId('gg-time-window');
    expect(screen.getByTestId('gg-clock-day')).toHaveTextContent('DAYTXT');
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    expect(screen.queryByTestId('gg-clock-quiet')).toBeNull();
    expect(el).not.toHaveClass('gg-tw-glow');
    expect(el).not.toHaveClass('gg-tw-static');
    expect(el).not.toHaveAttribute('data-motion');
    expect(pieces('gg-clock-next')[0]).toBe('NEXTW L1 Wed 09:30 ET');
  });

  it('NEGATIVE half-day block at 15:30: no NOW tag; the visible row never carries L2', async () => {
    const half = clone(BLOCK);
    half.half_day = true;
    half.windows = [half.windows[0]];
    half.day_text = 'HALFTXT';
    await mountAt('15:30', half);
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    expect(screen.getByTestId('gg-clock-day')).toHaveTextContent('HALFTXT');
    expect(rowText()).not.toContain('L2');
  });

  it('a fault block: the served fault text, the clock, no ⓘ', async () => {
    await mountAt('09:45', { ...clone(BLOCK), state: 'fault', windows: [], source_text: null, fault_text: 'FAULTW',
      caveat_text: null, cost_text: null, quiet: null, next: null });
    const el = screen.getByTestId('gg-time-window');
    expect(el).toHaveAttribute('data-state', 'fault');
    expect(screen.getByTestId('gg-clock-fault')).toHaveTextContent('FAULTW');
    expect(clockText()).toBe('09:45:00 ET');
    expect(screen.queryByTestId('gg-clock-fold-toggle')).toBeNull();
    expect(screen.queryByTestId('gg-clock-fold')).toBeNull();
    expect(el).not.toHaveClass('gg-tw-glow');
  });

  it('a block for another ET date (stale): clock, no day marker, no NOW, no glow; NEXT only from a start_at ahead', async () => {
    const stale = { ...makeBlock('2026-11-23', '2026-11-24'), day_text: 'DAYTXT' };
    const r = await mountAt('09:45', stale);
    const el = screen.getByTestId('gg-time-window');
    expect(clockText()).toBe('09:45:00 ET');
    expect(screen.queryByTestId('gg-clock-day')).toBeNull();
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    expect(el).not.toHaveClass('gg-tw-glow');
    expect(pieces('gg-clock-next')[0]).toBe('NEXTW L2 15:00 ET');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await advance(TICK_MS);                          // [C3 refix] a stale date re-GETs on the 30 s beat
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await advance(TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    r.unmount();
    await mountAt('09:45', { ...stale, next: null });
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'idle');
    expect(screen.queryByTestId('gg-clock-next')).toBeNull();
  });
});

describe('GgTimeWindow — the ticks', () => {
  it('[C8] the 1 s tick starts on the second boundary; 2 min of ticks → still one GET', async () => {
    await mountAt('12:00:00.400');
    expect(clockText()).toBe('12:00:00 ET');
    await advance(599);
    expect(clockText()).toBe('12:00:00 ET');
    await advance(1);
    expect(clockText()).toBe('12:00:01 ET');
    await advance(5 * CLOCK_TICK_MS);
    expect(clockText()).toBe('12:00:06 ET');
    await advance(4 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('the tick flips NEXT → NOW at 15:00:00 and NOW → NEXT at 17:00:00, no extra GET', async () => {
    await mountAt('14:59:59');
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'next');
    expect(pieces('gg-clock-next')[1]).toBe('INW 00m 01s');
    await advance(CLOCK_TICK_MS);
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'now');
    expect(screen.getByTestId('gg-time-window')).toHaveClass('gg-tw-glow');
    await act(async () => { vi.setSystemTime(et('16:59:59')); });
    await advance(CLOCK_TICK_MS);
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'next');
    expect(screen.getByTestId('gg-time-window')).not.toHaveClass('gg-tw-glow');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('the ET date rollover re-reads the route once (the server answers the new date)', async () => {
    await mountAt('23:59');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const fresh = makeBlock('2026-11-25', '2026-11-26');
    fetchMock.mockImplementation(() => Promise.resolve({ ok: true, json: () => Promise.resolve(clone(fresh)) }));
    await advance(2 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await advance(4 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('[C3 refix] the server clock BEHIND at the roll (answers yesterday): re-GET per TICK_MS until the date matches; then NOW + glow at 09:35', async () => {
    await mountAt('23:59:40');                       // BLOCK is dated 2026-11-24 — the server keeps answering it
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await advance(TICK_MS);                          // 00:00:10 ET 11-25 → the roll GET parses YESTERDAY's block
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await advance(TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(3);      // not stuck at 2 until the next midnight
    await act(async () => { vi.setSystemTime(et('09:35', '2026-11-25')); });
    await advance(TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(4);
    const el = screen.getByTestId('gg-time-window');
    expect(el).not.toHaveAttribute('data-state', 'now');   // still yesterday's block: stale, never a NOW read from it
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    expect(el).not.toHaveClass('gg-tw-glow');
    const fresh = makeBlock('2026-11-25', '2026-11-26');
    fetchMock.mockImplementation(() => Promise.resolve({ ok: true, json: () => Promise.resolve(clone(fresh)) }));
    await advance(TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(5);
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'now');
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-window', 'burst_window');
    expect(screen.getByTestId('gg-time-window')).toHaveClass('gg-tw-glow');
    expect(pieces('gg-clock-now')[0]).toBe('L1');
    expect(screen.queryByTestId('gg-clock-next')).toBeNull();
    await advance(4 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(5);      // the matching date stops the GETs
  });

  it('[C3 refix] NEGATIVE: the browser clock BEHIND (block dated tomorrow) also re-GETs; a same-date block → one GET', async () => {
    const r = await mountAt('12:00', makeBlock('2026-11-25', '2026-11-26'));
    await advance(TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await advance(TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    r.unmount();
    await mountAt('12:00');
    await advance(4 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe('GgTimeWindow — [C3] failed GETs retry on the existing 30 s tick', () => {
  it('first GET rejects, the second resolves: nothing, then the strip after ONE TICK_MS; exactly two GETs', async () => {
    vi.setSystemTime(et('12:00'));
    fetchMock = vi.fn()
      .mockImplementationOnce(() => Promise.reject(new Error('down')))
      .mockImplementation(() => Promise.resolve({ ok: true, json: () => Promise.resolve(clone(BLOCK)) }));
    vi.stubGlobal('fetch', fetchMock);
    render(<GgTimeWindow />);
    await flush();
    expect(screen.queryByTestId('gg-time-window')).toBeNull();
    await advance(TICK_MS);
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'next');
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await advance(4 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  const FAILS: [string, () => Promise<unknown>][] = [
    ['a rejected fetch', () => Promise.reject(new Error('down'))],
    ['ok: false (a 502)', () => Promise.resolve({ ok: false, status: 502, json: () => Promise.resolve(clone(BLOCK)) })],
    ['a body whose json() rejects', () => Promise.resolve({ ok: true, json: () => Promise.reject(new SyntaxError('x')) })],
  ];
  it.each(FAILS)('a FAILED REFETCH (%s) keeps the previous block; one GET per TICK_MS; the new block stops the GETs',
    async (_n, fail) => {
      await mountAt('23:59');
      fetchMock.mockImplementation(fail);
      await advance(2 * TICK_MS);                    // 00:00:00 ET → the roll GET fails
      expect(fetchMock).toHaveBeenCalledTimes(2);
      const el = screen.getByTestId('gg-time-window');
      expect(['next', 'idle']).toContain(el.getAttribute('data-state'));
      expect(screen.queryByTestId('gg-clock-now')).toBeNull();
      expect(el).not.toHaveClass('gg-tw-glow');
      const before = clockText();
      await advance(CLOCK_TICK_MS);
      expect(clockText()).not.toBe(before);
      await advance(TICK_MS - CLOCK_TICK_MS);
      expect(fetchMock).toHaveBeenCalledTimes(3);
      await advance(TICK_MS);
      expect(fetchMock).toHaveBeenCalledTimes(4);
      expect(screen.getByTestId('gg-time-window')).toBeInTheDocument();
      const fresh = { ...makeBlock('2026-11-25', '2026-11-26'), day_text: 'NEWDAY' };
      fetchMock.mockImplementation(() => Promise.resolve({ ok: true, json: () => Promise.resolve(clone(fresh)) }));
      await advance(TICK_MS);
      expect(fetchMock).toHaveBeenCalledTimes(5);
      expect(screen.getByTestId('gg-clock-day')).toHaveTextContent('NEWDAY');
      await advance(4 * TICK_MS);
      expect(fetchMock).toHaveBeenCalledTimes(5);
    });

  it('NEGATIVE: an ok block → exactly ONE GET over 2 min', async () => {
    await mountAt('12:00');
    await advance(4 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it.each([
    ['{}', {}],
    ['a board-shaped body', { kind: 'gajjala_board', state: 'ok', date: '2026-11-24', rows: [], subs: [] }],
    ['a wrong kind', { ...clone(BLOCK), kind: 'something_else' }],
  ])('NEGATIVE: a parsed wrong-shape body (%s) → nothing AND no retry (one GET over 2 min)', async (_n, body) => {
    await mountAt('12:00', body);
    expect(screen.queryByTestId('gg-time-window')).toBeNull();
    await advance(4 * TICK_MS);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId('gg-time-window')).toBeNull();
  });
});

describe('GgTimeWindow — the ⓘ fold', () => {
  it('closed by default; a click shows every sentence in served order and remembers gg-fold:time_windows', async () => {
    await mountAt('12:00');
    const body = screen.getByTestId('gg-clock-fold');
    expect(body).toHaveAttribute('hidden');
    const toggle = screen.getByTestId('gg-clock-fold-toggle');
    expect(toggle).toHaveAttribute('aria-controls', 'gg-clock-fold');
    await act(async () => { fireEvent.click(toggle); });
    expect(screen.getByTestId('gg-clock-fold')).not.toHaveAttribute('hidden');
    expect(Array.from(body.children).map((n) => n.textContent))
      .toEqual([W1_TEXT, 'RESTCLOCK', W2_TEXT, 'CLOCK2', 'CAVEAT', 'COST', SRC]);
    expect(screen.getByTestId('gg-clock-caveat')).toHaveTextContent('CAVEAT');
    expect(screen.getByTestId('gg-clock-cost')).toHaveTextContent('COST');
    expect(screen.getAllByTestId('gg-clock-clocktxt').map((n) => n.textContent)).toEqual(['RESTCLOCK', 'CLOCK2']);
    expect(localStorage.getItem('gg-fold:time_windows')).toBe('1');
    expect(screen.getByTestId('gg-time-window')).toHaveClass('gg-tw-open');
    expectRowClean();
  });

  it('NEGATIVE: the rendered strip (row AND open fold) never says win rate / ideal / always-on, in any state', async () => {
    for (const t of ['08:18', '09:35', '09:50', '12:00', '15:30', '17:30']) {
      const r = await mountAt(t);
      if (screen.getByTestId('gg-clock-fold').hasAttribute('hidden')) {
        await act(async () => { fireEvent.click(screen.getByTestId('gg-clock-fold-toggle')); });
      }
      expect(screen.getByTestId('gg-time-window').textContent).not.toMatch(WORDING_RE);
      r.unmount();
    }
  });
});

describe('GgTimeWindow — reduced motion', () => {
  it('prefers-reduced-motion → static highlight, no glow class; the clock still ticks', async () => {
    vi.stubGlobal('matchMedia', vi.fn((q: string) => ({ matches: q.includes('reduce'), media: q })));
    await mountAt('09:35');
    const el = screen.getByTestId('gg-time-window');
    expect(el).toHaveClass('gg-tw-static');
    expect(el).not.toHaveClass('gg-tw-glow');
    expect(el).toHaveAttribute('data-motion', 'reduce');
    await advance(CLOCK_TICK_MS);
    expect(clockText()).toBe('09:35:01 ET');
  });

  it('NEGATIVE: motion allowed → glow class', async () => {
    vi.stubGlobal('matchMedia', vi.fn((q: string) => ({ matches: false, media: q })));
    await mountAt('09:35');
    expect(screen.getByTestId('gg-time-window')).toHaveClass('gg-tw-glow');
  });
});

describe('GgTimeWindow — NEGATIVES: nothing renders on a first load without a served block', () => {
  it.each([
    ['an HTTP error', () => Promise.resolve({ ok: false, status: 500, json: () => Promise.resolve(clone(BLOCK)) })],
    ['a rejected GET', () => Promise.reject(new Error('down'))],
    ['a wrong-kind body', () => Promise.resolve({ ok: true, json: () => Promise.resolve({ ...clone(BLOCK), kind: 'x' }) })],
    ['{}', () => Promise.resolve({ ok: true, json: () => Promise.resolve({}) })],
    ['a board-shaped body', () => Promise.resolve({ ok: true, json: () => Promise.resolve({ rows: [], state: 'ok' }) })],
  ])('%s', async (_n, impl) => {
    vi.setSystemTime(et('09:35'));
    fetchMock = vi.fn(impl);
    vi.stubGlobal('fetch', fetchMock);
    render(<GgTimeWindow />);
    await flush();
    expect(screen.queryByTestId('gg-time-window')).toBeNull();
  });

  it('enabled=false never fetches', async () => {
    await mountAt('09:35', BLOCK, { enabled: false });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByTestId('gg-time-window')).toBeNull();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('NEGATIVE: with a rejected GET only ONE timer is registered (no 1 s interval, no timeout)', async () => {
    vi.setSystemTime(et('09:35:00.400'));
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('down'))));
    render(<GgTimeWindow />);
    await flush();
    expect(vi.getTimerCount()).toBe(1);
  });

  it('NEGATIVE: a fault block without its fault_text is not a block', async () => {
    await mountAt('09:35', { ...clone(BLOCK), state: 'fault', windows: [], fault_text: '  ' });
    expect(screen.queryByTestId('gg-time-window')).toBeNull();
  });
});

describe('GgTimeWindow — NEGATIVES: old payload, missing words, garbage instants', () => {
  it('old payload inside W1: the NOW tag is the single piece L1, no countdown, no throw', async () => {
    await mountAt('09:35', OLD);
    expect(pieces('gg-clock-now')).toEqual(['L1']);
    expect(screen.queryByTestId('gg-tw-cd')).toBeNull();
    expect(screen.queryByTestId('gg-clock-quiet')).toBeNull();
    expect(screen.getByTestId('gg-time-window')).toHaveClass('gg-tw-glow');
  });

  it('old payload outside a window: clock only, no NEXT tag', async () => {
    await mountAt('12:00', OLD);
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'idle');
    expect(screen.queryByTestId('gg-clock-next')).toBeNull();
    expect(clockText()).toBe('12:00:00 ET');
  });

  it('words: {} → no countdown piece and no typed word', async () => {
    const r = await mountAt('09:35', { ...clone(BLOCK), words: {} });
    expect(pieces('gg-clock-now')).toEqual(['L1', 'SHORT1']);
    expect(pieces('gg-clock-quiet')).toEqual(['QL']);
    expect(screen.queryByTestId('gg-tw-cd')).toBeNull();
    r.unmount();
    await mountAt('12:00', { ...clone(BLOCK), words: {} });
    expect(pieces('gg-clock-next')).toEqual(['L2 15:00 ET', 'SHORT2']);
    expect(rowText()).not.toMatch(/\bnext\b|\bends in\b|\bin\b/i);
  });

  it('start_at garbage is skipped by the NEXT pick', async () => {
    const b = clone(BLOCK);
    b.windows[1].start_at = 'garbage';
    await mountAt('12:00', b);
    expect(pieces('gg-clock-next')[0]).toBe('NEXTW L1 Wed 09:30 ET');
  });
});

describe('ggTimeWindows lib (kept from 2026-11-24)', () => {
  it('etMinutes reads the ET clock (EST and EDT)', () => {
    expect(etMinutes(et('09:45'))).toBe(hhmmMinutes('09:45'));
    expect(etMinutes(new Date(Date.UTC(2026, 6, 1, 13, 30)))).toBe(hhmmMinutes('09:30'));   // EDT: UTC−4
  });
  it('NEGATIVE: malformed served windows never match', () => {
    const b = { ...clone(OLD), windows: [{ key: 'x', start: '9:30', end: '10:30', label: '', text: 'x' },
      { key: 'y', start: '09:30', end: '10:30', label: '', text: '  ' }] };
    expect(activeWindow(b, et('09:45'))).toBeNull();
    expect(activeWindow(null, et('09:45'))).toBeNull();
    expect(activeWindow(clone(OLD), et('09:45'))?.key).toBe('burst_window');
  });
});

describe('source guards — the FE types no digit, window or served word', () => {
  const strip = (src: string) => src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '').replace(/\s\/\/ .*$/gm, '');
  const SERVED = [/Burst window/i, /Second wave/i, /Not advice/i, /UNMEASURED/, /bounce/i, /ajaykandakatla/i,
    /\d{2}:\d{2}/, /33\.8|22\.7|20\.8|39\.0|38\.1|15\.0/, /\d+(\.\d+)?\s*%/, /win rate|ideal|always-on/i,
    /of winners|of clock|no-trade|ends in/i];
  const hits = (src: string) => SERVED.filter((r) => r.test(strip(src))).map(String);

  it('GgTimeWindow.tsx contains no digit at all (comments aside) and no position: sticky / now_at', async () => {
    const src = await readSource('src/components/GgTimeWindow.tsx');
    expect(strip(src)).not.toMatch(/\d/);
    expect(hits(src)).toEqual([]);
    expect(src).not.toMatch(/now_at|sticky/);
  });
  it('the lib and the hook type no window, number or served word', async () => {
    for (const f of ['src/lib/ggTimeWindows.ts', 'src/hooks/useGgTimeWindows.ts']) {
      expect(hits(await readSource(f))).toEqual([]);
    }
  });
  it('the hook: exactly one TICK_MS interval, one CLOCK_TICK_MS interval, TICK_MS = 30_000, no now_at', async () => {
    const src = strip(await readSource('src/hooks/useGgTimeWindows.ts'));
    expect(src.match(/setInterval\([\s\S]*?,\s*\bTICK_MS\)/g)?.length).toBe(1);
    expect(src.match(/\bTICK_MS\)/g)?.length).toBe(1);
    expect(src.match(/setInterval\(/g)?.length).toBe(2);
    expect(src.match(/setInterval\(\(\) => setNow\(new Date\(\)\), CLOCK_TICK_MS\)/g)?.length).toBe(1);
    expect(src).toMatch(/export const TICK_MS = 30_000;/);
    expect(src).not.toMatch(/now_at/);
  });
  it('NEGATIVE: the guards catch typed text', () => {
    expect(hits("<span>⏰ Burst window 09:30 — 33.8% · Not advice</span>").length).toBeGreaterThanOrEqual(4);
    expect(hits("const s = '33.8%';").length).toBeGreaterThanOrEqual(1);
    expect(hits("const w = 'ends in';")).toEqual([String(/of winners|of clock|no-trade|ends in/i)]);
    expect(strip('<b>3</b>')).toMatch(/\d/);
  });
  it('mounted on the 🚩 board for GG5 + 🧪 audited only', async () => {
    const src = await readSource('src/components/GajjalaBoard.tsx');
    expect(src).toContain("<GgTimeWindow enabled={vkey === 'gajjala' || vkey === 'gajjala_audited'} />");
    expect(src.match(/<GgTimeWindow\b/g)?.length).toBe(1);
  });
});

describe('gajjala_time_window.css — glow, reduced motion, no-wrap pieces, fixed countdown, 📱 (source guards)', () => {
  const rule = (src: string, sel: string): string | null => {
    const esc = sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const m = src.match(new RegExp(`(^|\\n)\\s*${esc}\\s*\\{([^}]*)\\}`));
    return m ? m[2] : null;
  };
  const has = (decl: string | null, prop: string, val: string) =>
    !!decl && new RegExp(`(^|;|\\s)${prop}\\s*:\\s*${val.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*(;|$)`).test(decl);
  const phoneBlock = (src: string): string => {
    const m = src.match(/@media \(max-width: 640px\)\s*\{([\s\S]*?)\n\}/);
    return m ? m[1] : '';
  };
  const phoneOk = (src: string) => {
    const box = rule(src, '.gg-tw'), text = rule(src, '.gg-tw-text'), s = rule(src, '.gg-tw-src');
    return has(box, 'min-width', '0') && has(box, 'max-width', '100%')
      && [text, s].every((d) => has(d, 'min-width', '0') && has(d, 'white-space', 'normal') && has(d, 'overflow-wrap', 'anywhere'));
  };
  const motionOk = (src: string) => /\.gg-tw-glow\s*\{[^}]*animation:\s*gg-tw-radiate/.test(src)
    && /@keyframes gg-tw-radiate/.test(src)
    && /@media \(prefers-reduced-motion: reduce\)\s*\{\s*\.gg-tw-glow\s*\{[^}]*animation:\s*none/.test(src);
  const pieceOk = (src: string) => {
    const phone = rule(phoneBlock(src), '.gg-tw-piece');
    return has(rule(src, '.gg-tw-piece'), 'white-space', 'nowrap')
      && has(phone, 'white-space', 'normal') && has(phone, 'overflow-wrap', 'anywhere');
  };
  const cdOk = (src: string) => {
    const cd = rule(src, '.gg-tw-cd');
    return has(cd, 'display', 'inline-block') && !!cd && /(^|;|\s)min-width\s*:\s*[\d.]+ch\s*(;|$)/.test(cd)
      && has(cd, 'font-variant-numeric', 'tabular-nums') && has(rule(src, '.gg-tw-clock'), 'font-variant-numeric', 'tabular-nums');
  };

  it('the shipped CSS: wrap rules, reduced motion, no-wrap pieces (wrap ≤ 640 px), fixed countdown box, no sticky', async () => {
    const src = await readSource('src/styles/gajjala_time_window.css');
    expect(phoneOk(src)).toBe(true);
    expect(motionOk(src)).toBe(true);
    expect(pieceOk(src)).toBe(true);
    expect(cdOk(src)).toBe(true);
    expect(src).not.toMatch(/position\s*:\s*sticky/);
  });
  it('NEGATIVE: a CSS without the wrap / piece / countdown rules or the reduced-motion block fails', () => {
    const PRE = '.gg-tw { display: flex; }\n.gg-tw-text { font-weight: 600; }\n.gg-tw-src { font-size: 1px; }\n'
      + '.gg-tw-glow { animation: gg-tw-radiate 2s infinite; }\n@keyframes gg-tw-radiate { 0% { opacity: 1; } }\n'
      + '.gg-tw-piece { white-space: normal; }\n.gg-tw-cd { display: inline; }\n';
    expect(phoneOk(PRE)).toBe(false);
    expect(motionOk(PRE)).toBe(false);
    expect(pieceOk(PRE)).toBe(false);
    expect(cdOk(PRE)).toBe(false);
    expect(pieceOk('.gg-tw-piece { white-space: nowrap; }\n')).toBe(false);
  });
});
