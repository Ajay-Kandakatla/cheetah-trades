/* 🌙 👀 Gajjala's Watch at night — the REAL board over the hand-built §3.3 board (2026-12-06, SPEC overnight §3.4 / §4.3,
 * WP fe-watch-night). Ajay: "Over night trading is enabled in US from tonight.. So Massive must be providing current date
 * too for us.." · "I am talking about Gajjala's watch list" · "fix those bugs..".
 * At night the board serves refresh_sec 0 and `night.refresh_sec` 60 → one full GET every 60 s while visible (the
 * return GET after 60 s hidden too); the served 🌙 stamp after the pass line and the served ⓘ line render. [C1] a board
 * opened at Sun 19:30 (refresh_sec 0, next_window_sec 30600, night_opens_sec 1800, no `night`) → NO GET for 1799 s, ONE
 * at 1800 s; that answer carries the night block → then one per 60 s.
 * NEGATIVES: `night_opens_sec` absent → exactly ONE re-GET at next_window_sec (today's behaviour); larger than
 * next_window_sec → the GET fires at next_window_sec; in window (refresh_sec 60) a served night_opens_sec is ignored; no
 * `night` block → no stamp, no ⓘ line; a hidden page → no GET; NO POST …/live at night and no forming candle; the pass
 * wording printed as served; a row without `night` → no chip; a scale chip shows no %; chip text as served (no client
 * arithmetic). fetch is a routed stub; the bus is mocked. Every word is a stand-in for a served one. */
import { act, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GGW_LIVE_PATH, GGW_PATH, GGW_TAB } from '../lib/gajjalaWatch';
import {
  ggwNightBoardAt, ggwNightBoardBeforeOpen, NIGHT_BLOCK, NIGHT_CHIP_OK, NIGHT_CHIP_SCALE, NIGHT_INFO_TEXT, NIGHT_PASS_TEXT,
} from './__fixtures__/ggw_night_handbuilt_2026_12_06';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));

import GajjalaWatchBoard from './GajjalaWatchBoard';

type Call = { url: string; method: string };
let boards: Array<() => any> = [];
let calls: Call[] = [];
/** Answer i of the board GET = boards[min(i, last)]. */
function stubFetch(seq: Array<() => any>) {
  boards = seq;
  calls = [];
  let n = 0;
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method || 'GET').toUpperCase();
    calls.push({ url, method });
    if (method === 'POST' && url.endsWith(GGW_LIVE_PATH)) {
      return { ok: true, json: async () => ({ state: 'ok', stream: { on: true, word: null, state: 'live' }, tab: GGW_TAB, symbols: [] }) } as unknown as Response;
    }
    if (method === 'GET' && url.endsWith(GGW_PATH)) {
      const b = boards[Math.min(n, boards.length - 1)]();
      n += 1;
      return { ok: true, json: async () => b } as unknown as Response;
    }
    return { ok: false, status: 404, json: async () => ({}) } as unknown as Response;
  }));
}
const fullGets = () => calls.filter((c) => c.method === 'GET' && c.url.endsWith(GGW_PATH));
const livePosts = () => calls.filter((c) => c.method === 'POST' && c.url.includes(GGW_LIVE_PATH));
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
const advance = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const setHidden = (h: boolean) => Object.defineProperty(document, 'hidden', { configurable: true, get: () => h });
const fireVis = () => act(async () => { document.dispatchEvent(new Event('visibilitychange')); await vi.advanceTimersByTimeAsync(0); });
async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch&per=9']}><GajjalaWatchBoard /></MemoryRouter>);
  await flush();
  await flush();
  return r;
}
const NIGHT_MS = NIGHT_BLOCK.refresh_sec * 1000;

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('EventSource', class {});
  setHidden(false);
});
afterEach(() => { setHidden(false); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('🌙 at night (Sun 22:30)', () => {
  it('one full GET every night.refresh_sec (60 s) while visible', async () => {
    stubFetch([ggwNightBoardAt]);
    await mount();
    expect(fullGets()).toHaveLength(1);
    await advance(NIGHT_MS - 500);
    expect(fullGets()).toHaveLength(1);
    await advance(1000);
    expect(fullGets()).toHaveLength(2);
    await advance(NIGHT_MS);
    expect(fullGets()).toHaveLength(3);
    await advance(NIGHT_MS * 5);
    expect(fullGets()).toHaveLength(8);
  });
  it('the served 🌙 stamp after the pass line and the served ⓘ line render', async () => {
    stubFetch([ggwNightBoardAt]);
    const { getByTestId, container } = await mount();
    const pass = getByTestId('ggw-pass');
    const stamp = getByTestId('ggw-night-pass');
    expect(pass.textContent).toBe(NIGHT_PASS_TEXT);               // the pass wording unchanged (served)
    expect(pass.nextElementSibling).toBe(stamp);
    expect(stamp.textContent).toBe(NIGHT_BLOCK.text);
    expect(stamp.getAttribute('title')).toBe(NIGHT_BLOCK.title);
    expect(stamp.getAttribute('data-state')).toBe('ok');
    const info = getByTestId('ggw-info-night');
    expect(info.textContent).toBe(NIGHT_INFO_TEXT);
    expect(info.closest('details.ggw-info')).not.toBeNull();       // ⓘ only, never on the landing
    expect(container.querySelectorAll('[data-testid="ggw-info-night"]')).toHaveLength(1);
  });
  it('chips: JEM as served, ABTS 🔀 with no %, MU none', async () => {
    stubFetch([ggwNightBoardAt]);
    const { container } = await mount();
    const jem = container.querySelectorAll('[data-testid="ggw-night-JEM"]');
    expect(jem).toHaveLength(1);
    expect(jem[0].textContent).toBe(NIGHT_CHIP_OK.text);
    const abts = container.querySelector('[data-testid="ggw-night-ABTS"]')!;
    expect(abts.textContent).toBe(NIGHT_CHIP_SCALE.text);
    expect(abts.textContent).not.toContain('%');
    expect(container.querySelector('[data-testid="ggw-night-MU"]')).toBeNull();
  });
  it('NEGATIVE: no client arithmetic — the served chip text is printed even when the served numbers disagree', async () => {
    stubFetch([() => { const b = ggwNightBoardAt(); b.rows[0].night.price = 99; b.rows[0].night.pct = -1; return b; }]);
    const { container } = await mount();
    expect(container.querySelector('[data-testid="ggw-night-JEM"]')!.textContent).toBe(NIGHT_CHIP_OK.text);
  });
  it('the merged night band is drawn on JEM\'s tile only', async () => {
    stubFetch([ggwNightBoardAt]);
    const { container } = await mount();
    const jem = container.querySelector('[data-testid="ggw-tile-JEM"]')!;
    expect(jem.querySelector('rect.pc-ext[data-shade="night"]')).not.toBeNull();
    const mu = container.querySelector('[data-testid="ggw-tile-MU"]')!;
    expect(mu.querySelector('rect.pc-ext[data-shade="night"]')).toBeNull();
  });
  it('NEGATIVE: NO POST …/live at night (liveOn stays on refresh_sec) and no forming candle', async () => {
    stubFetch([ggwNightBoardAt]);
    const { container } = await mount();
    await advance(NIGHT_MS * 3 + 500);
    expect(fullGets()).toHaveLength(4);
    expect(livePosts()).toHaveLength(0);
    expect(container.querySelector('[data-live-bar], .pc-live, .pc-now')).toBeNull();
  });
  it('NEGATIVE: a hidden page → no GET (the tick re-arms); visible again → the chain resumes', async () => {
    stubFetch([ggwNightBoardAt]);
    await mount();
    setHidden(true);
    await advance(NIGHT_MS * 4);
    expect(fullGets()).toHaveLength(1);
    setHidden(false);
    await advance(NIGHT_MS);
    expect(fullGets()).toHaveLength(2);
  });
  it('the return GET fires after 60 s hidden (cadence = night.refresh_sec)', async () => {
    stubFetch([ggwNightBoardAt]);
    await mount();
    setHidden(true);
    await fireVis();
    await advance(NIGHT_MS + 10_000);
    expect(fullGets()).toHaveLength(1);
    setHidden(false);
    await fireVis();
    expect(fullGets()).toHaveLength(2);                             // ONE at once
  });
  it('NEGATIVE: back after 30 s hidden → no return GET (younger than one night cadence)', async () => {
    stubFetch([ggwNightBoardAt]);
    await mount();
    setHidden(true);
    await fireVis();
    await advance(30_000);
    setHidden(false);
    await fireVis();
    expect(fullGets()).toHaveLength(1);
  });
});

describe('🌙 [C1] a board opened before the night opens (Sun 19:30)', () => {
  it('NO GET for 1799 s, ONE at 1800 s; that answer is the night board → then one full GET per 60 s', async () => {
    stubFetch([ggwNightBoardBeforeOpen, ggwNightBoardAt]);
    const { container } = await mount();
    expect(fullGets()).toHaveLength(1);
    expect(container.querySelector('[data-testid="ggw-night-pass"]')).toBeNull();
    await advance(1_799_000);
    expect(fullGets()).toHaveLength(1);
    await advance(1_000);
    expect(fullGets()).toHaveLength(2);
    expect(container.querySelector('[data-testid="ggw-night-pass"]')).not.toBeNull();
    await advance(NIGHT_MS - 500);
    expect(fullGets()).toHaveLength(2);
    await advance(1_000);
    expect(fullGets()).toHaveLength(3);
    await advance(NIGHT_MS);
    expect(fullGets()).toHaveLength(4);
    expect(livePosts()).toHaveLength(0);
  });
  it('NEGATIVE: night_opens_sec absent → exactly ONE re-GET at next_window_sec (today\'s behaviour)', async () => {
    const noKey = () => { const b = ggwNightBoardBeforeOpen(); delete b.night_opens_sec; return b; };
    stubFetch([noKey, () => ({ ...noKey(), next_window_sec: null })]);
    await mount();
    await advance(1_800_000);
    expect(fullGets()).toHaveLength(1);                            // nothing at the night open
    await advance(30_600_000 - 1_800_000 - 1_000);
    expect(fullGets()).toHaveLength(1);
    await advance(2_000);
    expect(fullGets()).toHaveLength(2);                            // ONE at next_window_sec
    await advance(6 * 3600_000);
    expect(fullGets()).toHaveLength(2);
  });
  it('NEGATIVE: night_opens_sec larger than next_window_sec → the GET fires at next_window_sec', async () => {
    const b = () => ({ ...ggwNightBoardBeforeOpen(), next_window_sec: 1_200, night_opens_sec: 30_600 });
    stubFetch([b, () => ({ ...b(), next_window_sec: null, night_opens_sec: null })]);
    await mount();
    await advance(1_199_000);
    expect(fullGets()).toHaveLength(1);
    await advance(2_000);
    expect(fullGets()).toHaveLength(2);
    await advance(30_600_000);
    expect(fullGets()).toHaveLength(2);                            // nothing armed off the larger key
  });
  it('NEGATIVE: in window (refresh_sec 60) a served night_opens_sec is ignored — the minute chain runs', async () => {
    const b = () => ({ ...ggwNightBoardBeforeOpen(), in_window: true, refresh_sec: 60, next_window_sec: null, night_opens_sec: 5 });
    stubFetch([b]);
    await mount();
    await advance(10_000);
    expect(fullGets()).toHaveLength(1);                            // not at 5 s
    await advance(51_000);
    expect(fullGets()).toHaveLength(2);                            // at 60 s
  });
  it('NEGATIVE: junk night_opens_sec (0 / negative / a string) → the GET waits for next_window_sec', async () => {
    for (const junk of [0, -1800, '1800']) {
      const b = () => ({ ...ggwNightBoardBeforeOpen(), night_opens_sec: junk });
      stubFetch([b, () => ({ ...b(), next_window_sec: null })]);
      const r = await mount();
      await advance(1_801_000);
      expect(fullGets(), String(junk)).toHaveLength(1);
      await advance(30_600_000 - 1_801_000 + 1_000);
      expect(fullGets(), String(junk)).toHaveLength(2);
      r.unmount();
    }
  });
});

describe('🌙 NEGATIVE: no night block → exactly the old behaviour', () => {
  const day = () => {
    const b = ggwNightBoardAt();
    delete b.night;
    delete b.info.night_text;
    for (const r of b.rows) delete r.night;
    return b;
  };
  it('ONE GET at next_window_sec, no stamp, no ⓘ line, no chip', async () => {
    stubFetch([day, () => ({ ...day(), next_window_sec: null })]);
    const { container } = await mount();
    expect(container.querySelector('[data-testid="ggw-night-pass"]')).toBeNull();
    expect(container.querySelector('[data-testid="ggw-info-night"]')).toBeNull();
    expect(container.querySelector('[data-testid^="ggw-night-"]')).toBeNull();
    await advance(19_800_000 - 1_000);
    expect(fullGets()).toHaveLength(1);
    await advance(2_000);
    expect(fullGets()).toHaveLength(2);
    await advance(6 * 3600_000);
    expect(fullGets()).toHaveLength(2);
  });
  it('a junk night block (refresh_sec 0) → no stamp and no 60 s chain', async () => {
    stubFetch([() => { const b = ggwNightBoardAt(); b.night.refresh_sec = 0; b.next_window_sec = null; return b; }]);
    const { container } = await mount();
    expect(container.querySelector('[data-testid="ggw-night-pass"]')).toBeNull();
    await advance(NIGHT_MS * 5);
    expect(fullGets()).toHaveLength(1);
  });
});
