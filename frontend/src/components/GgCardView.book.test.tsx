/* 📖 2026-11-29 (spec l2book §3.13, WP fe-wire) — Ajay: "Do we have any live order book to render something like this",
 * then "Let's do IBKR with API please".
 * 🔴 OUTSIDE Gajjala's playbook (GG reads volume bars, not the book). DISPLAY ONLY · UNMEASURED · READ-ONLY: nothing rings,
 * gates, sorts or sizes on depth, and no order route is ever called.
 * GgCardView's opt-in `book` (the board's owner flag passed DOWN — this view never reads /auth/me, F31). The REAL
 * GgwStretch / Frame / PatternChart / DepthBookSlot over a routed fetch stub; useDepthBookSlot is wrapped only to RECORD
 * its `enabled` flag and every slotOf(sym, last) call.
 * NEGATIVES: no `book` (and `book={false}`) → no 📖 button, useDepthBookSlot(false), and exactly today's ONE fetch (the
 * card frames GET) — nothing to any depth route; a row that is not live hands the slot the stored close, never a quote. */
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import type { GgTile } from '../lib/gajjala';

const busHandlers = new Map<string, Set<(e: any) => void>>();
vi.mock('../lib/eventBus', () => ({
  subscribe: (type: string, fn: (e: any) => void) => {
    let s = busHandlers.get(type);
    if (!s) { s = new Set(); busHandlers.set(type, s); }
    s.add(fn);
    return () => { busHandlers.get(type)?.delete(fn); };
  },
}));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

const enabledSeen: boolean[] = [];
const slotCalls: Array<[string, number | null]> = [];
vi.mock('./DepthBookSlot', async (orig) => {
  const actual: any = await orig();
  return {
    ...actual,
    useDepthBookSlot: (enabled: boolean) => {
      enabledSeen.push(enabled);
      const r = actual.useDepthBookSlot(enabled);
      return { ...r, slotOf: (sym: string, last: number | null) => { slotCalls.push([sym, last]); return r.slotOf(sym, last); } };
    },
  };
});

import { GgCardView } from './GgCardView';

const emit = (payload: unknown) => act(async () => {
  for (const fn of busHandlers.get('gajjala.update') || []) fn({ type: 'gajjala.update', ts: 0, payload });
});
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
/* the Watch fixture's session 2026-11-13: 04:00 ET = 09:00 UTC; its OMH frames end at 10:30 */
const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
const at = (min: number, sec = 0) => START + min * 60 + sec;
const SRC_TF: Record<string, string> = { '15m': '3m', '5m': '5m', '1m': '1m' };
const SRC_MIN: Record<string, number> = { '15m': 3, '5m': 5, '1m': 1 };
const LABEL: Record<string, string> = { '15m': '15-min', '5m': '5-min', '1m': '1-min' };
function frame(sym: string, tf: string) {
  const f = clone((watchFixture as any).rows[0].frames.find((x: any) => x.tf === SRC_TF[tf]));
  f.tf = tf; f.label = LABEL[tf]; f.tile.symbol = sym; f.tile.href = '';
  f.axis.start_epoch = START; f.axis.frame_min = SRC_MIN[tf];
  f.ema_tail = null; f.as_of_et = '10:30'; f.stale = false; f.empty_text = null;
  return f;
}
const payload = (sym: string, isToday = true) => ({
  state: 'ok', symbol: sym, session: '2026-11-13', is_today: isToday, in_window: true, as_of_et: '10:30', stale: false,
  text: null, frames: GGC_STRETCH_ORDER.map((tf) => frame(sym, tf)),
});
const card = (sym: string): GgTile =>
  ({ symbol: sym, name: null, href: `/sepa/${sym}?tab=supply&tf=5m_today`, bars: [], lines: [], bands: [], stats: [],
     why: '', tf: '5m', gajjala: { plan_text: 'served plan' }, markers: [] } as unknown as GgTile);

let isToday = true;
const fetchMock = vi.fn(async (url: string) => {
  const sym = decodeURIComponent(String(url).split(GGC_PATH + '/')[1] || '');
  return { ok: true, status: 200, json: async () => payload(sym, isToday) };
});
const view = (sym: string, book?: boolean) => (
  <MemoryRouter>
    <GgCardView card={card(sym)} at={sym} variant="gajjala" boardSeq={1} onClose={() => {}} onStep={null}
                {...(book === undefined ? {} : { book })} />
  </MemoryRouter>
);
const svgFrames = () => [...document.querySelectorAll('.ggw-stretch .ggw-frame')].filter((f) => f.querySelector('svg'));
const depthCalls = () => fetchMock.mock.calls.filter((c) => String(c[0]).includes('/orderflow/depth'));
/** OMH's last stored 1-min close (the smallest frame) — what depthLastPrice reads when nothing is live. */
const storedClose = (): number => {
  const f = (watchFixture as any).rows[0].frames.find((x: any) => x.tf === '1m');
  return f.tile.bars[f.tile.bars.length - 1].c;
};

beforeEach(() => {
  busHandlers.clear();
  fetchMock.mockClear();
  enabledSeen.length = 0;
  slotCalls.length = 0;
  isToday = true;
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.body.style.overflow = ''; });

describe('GgCardView book — opt-in', () => {
  it('NEGATIVE: no book prop → no 📖 button, useDepthBookSlot(false), exactly ONE fetch (the frames GET), none to depth', async () => {
    render(view('PFAI'));
    await waitFor(() => expect(svgFrames().length).toBeGreaterThan(0));
    expect(document.querySelector('.depth-btn')).toBeNull();
    expect(screen.queryByTestId('depth-btn-PFAI')).toBeNull();
    expect(enabledSeen.length).toBeGreaterThan(0);
    expect(enabledSeen.every((e) => e === false)).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain(`${GGC_PATH}/PFAI`);
    expect(depthCalls()).toHaveLength(0);
  });
  it('NEGATIVE: book={false} → the same: no button, no depth request', async () => {
    render(view('PFAI', false));
    await waitFor(() => expect(svgFrames().length).toBeGreaterThan(0));
    expect(screen.queryByTestId('depth-btn-PFAI')).toBeNull();
    expect(enabledSeen.every((e) => e === false)).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
  it('book → the 📖 Book button in the ⤢ head; still no depth request until it is clicked', async () => {
    render(view('PFAI', true));
    await waitFor(() => expect(screen.queryByTestId('depth-btn-PFAI')).not.toBeNull());
    const b = screen.getByTestId('depth-btn-PFAI');
    expect(b.closest('.ggw-actions')).not.toBeNull();
    expect(b.closest('[data-testid="ggw-stretch"]')).not.toBeNull();
    expect(enabledSeen.every((e) => e === true)).toBe(true);
    expect(depthCalls()).toHaveLength(0);
  });
});

describe("GgCardView book — the slot's last price", () => {
  const qt = (price: number, asOf: number) => ({ price, as_of_epoch: asOf, vs: null, size: 700 });
  const quotes = (q: Record<string, unknown>) => ({ kind: 'quotes', variant: 'gajjala', quotes: q });

  it('a live row → slotOf gets the newest live close (the last quote folded), not the stored close', async () => {
    render(view('PFAI', true));
    await waitFor(() => expect(svgFrames().length).toBeGreaterThan(0));
    await emit(quotes({ PFAI: qt(4.1, at(391, 5)) }));
    await emit(quotes({ PFAI: qt(4.37, at(391, 25)) }));
    await waitFor(() => expect(slotCalls[slotCalls.length - 1]).toEqual(['PFAI', 4.37]));
    expect(4.37).not.toBe(storedClose());
  });
  it('NEGATIVE: a row that is not live (not today) → the stored close; a quote batch does not move it', async () => {
    isToday = false;
    render(view('PFAI', true));
    await waitFor(() => expect(svgFrames().length).toBeGreaterThan(0));
    await waitFor(() => expect(slotCalls[slotCalls.length - 1]).toEqual(['PFAI', storedClose()]));
    await emit(quotes({ PFAI: qt(4.37, at(391, 25)) }));
    expect(slotCalls[slotCalls.length - 1]).toEqual(['PFAI', storedClose()]);
  });
});
