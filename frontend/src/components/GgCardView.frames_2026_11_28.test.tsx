import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import fade from './__fixtures__/gajjala_board_horizontal_fade_2026_11_27.json';
import whlrFrames from './__fixtures__/gajjala_card_frames_WHLR_2026_11_27.json';
import fofoFrames from './__fixtures__/gajjala_card_frames_FOFO_2026_11_27.json';
import { GGC_PATH, GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { GGC_FRAMES_WORDS, GGW_FRAMES_WORDS, GGW_FRAME_DEFAULT } from '../lib/ggwFrames';
import type { GgTile } from '../lib/gajjala';

/* 🚩 GgCardView — the card ⤢ on the cards' own frames choice (2026-11-28, spec gg5m rev 2 §3.6 / §4 WP cards). Ajay
 * 2026-11-28: "I want 5 mins only charts here too like Watch.." · "Make the same checkboxs in expand for other times but
 * default view should be exact same as Watch list pretty much in all Gajjalas". The REAL GgwStretch / Frame / PatternChart /
 * GgwFramesMenu over a routed fetch stub; the bus is hand-driven. Frames = CLONES of the 2026-11-15 Watch fixture's OMH
 * frames relabelled 15m / 5m / 1m, plus the REAL 11-27 answers verbatim (WHLR — a 15-minute ➖ Fade card with an A+, and
 * FOFO — a 5-minute 🧠 card). NEGATIVES: no `fx` → today's three frames and no menu; a tick never re-GETs; the lone box and
 * a box drawn beyond the choice call nothing; Esc closes the menu before the view. */

const busHandlers = new Map<string, Set<(e: any) => void>>();
vi.mock('../lib/eventBus', () => ({
  subscribe: (type: string, fn: (e: any) => void) => {
    let s = busHandlers.get(type);
    if (!s) { s = new Set(); busHandlers.set(type, s); }
    s.add(fn);
    return () => { busHandlers.get(type)?.delete(fn); };
  },
}));
const emit = (payload: unknown) => act(async () => {
  for (const fn of busHandlers.get('gajjala.update') || []) fn({ type: 'gajjala.update', ts: 0, payload });
});
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { GgCardView } from './GgCardView';
import { useGgcFrames } from '../hooks/useGgwFrames';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
/* the Watch fixture's session 2026-11-13: 04:00 ET = 09:00 UTC; its OMH frames end at 10:30 */
const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
const at = (min: number, sec = 0) => START + min * 60 + sec;
const SRC_TF: Record<string, string> = { '15m': '3m', '5m': '5m', '1m': '1m' };
const SRC_MIN: Record<string, number> = { '15m': 3, '5m': 5, '1m': 1 };
const LABEL: Record<string, string> = { '15m': '15-min', '5m': '5-min', '1m': '1-min' };
function frame(sym: string, tf: string) {
  const f = clone((watchFixture as any).rows[0].frames.find((x: any) => x.tf === SRC_TF[tf]));
  f.tf = tf;
  f.label = LABEL[tf];
  f.tile.symbol = sym;
  f.tile.href = '';
  f.axis.start_epoch = START;
  f.axis.frame_min = SRC_MIN[tf];
  f.ema_tail = null;
  f.as_of_et = '10:30';
  f.stale = false;
  f.empty_text = null;
  return f;
}
const payload = (sym: string, mut: (p: any) => void = () => {}) => {
  const p: any = {
    state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => frame(sym, tf)),
  };
  mut(p);
  return p;
};
const card = (sym: string, tf: unknown = '5m'): GgTile =>
  ({ symbol: sym, name: null, href: `/sepa/${sym}?tab=supply&tf=5m_today`, bars: [], lines: [], bands: [], stats: [],
     why: '', tf, gajjala: { plan_text: 'served plan' },
     markers: [{ date: '2026-11-13 07:30', kind: 'buy', label: 'A+' }] } as unknown as GgTile);
const whlrCard = (): GgTile => clone((fade as any).tiles.find((t: any) => t.symbol === 'WHLR'));

type Answer = { ok: boolean; body: any } | Promise<{ ok: boolean; body: any }>;
let answer: (sym: string) => Answer = (sym) => ({ ok: true, body: payload(sym) });
const fetchMock = vi.fn(async (url: string) => {
  const sym = decodeURIComponent(String(url).split(GGC_PATH + '/')[1] || '');
  const a = await answer(sym);
  return { ok: a.ok, status: a.ok ? 200 : 500, json: async () => a.body };
});

type Fx = { stretch: string[]; volAvg: boolean; toggleStretch: ReturnType<typeof vi.fn>; toggleVolAvg: ReturnType<typeof vi.fn> };
const mkFx = (over: Partial<Fx> = {}): Fx =>
  ({ stretch: [GGW_FRAME_DEFAULT], volAvg: false, toggleStretch: vi.fn(), toggleVolAvg: vi.fn(), ...over });
const view = (sym: string, o: { fx?: Fx; c?: GgTile; seq?: number; onClose?: () => void; onStep?: ((d: -1 | 1) => void) | null } = {}) => (
  <MemoryRouter>
    <GgCardView card={o.c ?? card(sym)} at={sym} variant="gajjala" boardSeq={o.seq ?? 1} onClose={o.onClose ?? (() => {})}
                onStep={o.onStep ?? null} fx={o.fx} />
  </MemoryRouter>
);
const framesIn = () => [...document.querySelectorAll('.ggw-stretch .ggw-frame')].map((f) => f.getAttribute('data-tf'));
const svgFrames = () => [...document.querySelectorAll('.ggw-stretch .ggw-frame')].filter((f) => f.querySelector('svg'))
  .map((f) => f.getAttribute('data-tf'));
const btn = () => screen.getByTestId('ggc-sframes-btn');
const box = (tf: string) => screen.getByTestId(`ggc-sframes-${tf}`) as HTMLInputElement;
const openMenu = async () => {
  /* the held options land one commit after the frames */
  await waitFor(() => expect(screen.queryByTestId('ggc-sframes-btn')).not.toBeNull());
  act(() => { fireEvent.click(btn()); });
};

beforeEach(() => {
  busHandlers.clear();
  fetchMock.mockClear();
  answer = (sym) => ({ ok: true, body: payload(sym) });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class {});
});
afterEach(() => {
  vi.unstubAllGlobals();
  document.body.style.overflow = '';
});

describe('🚩 ⤢ with fx — the 5-min default', () => {
  it('fx on defaults, a 5m card → exactly the 5m frame, the button "5-min ▾", 0 average lines, 1 GET', async () => {
    render(view('PFAI', { fx: mkFx() }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    expect(framesIn()).toEqual(['5m']);
    await waitFor(() => expect(screen.queryByTestId('ggc-sframes-btn')).not.toBeNull());
    expect(btn().textContent).toBe('5-min ▾');
    expect(btn().getAttribute('title')).toBe(GGW_FRAMES_WORDS.stretchTitle);
    expect(document.querySelectorAll('.ggw-stretch path.pc-vol-sma')).toHaveLength(0);
    expect(document.querySelectorAll('.ggw-stretch .ggw-cap')).toHaveLength(1);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('tick 15-min → toggleStretch([1m, 5m, 15m], 15m); stretch [5m, 15m] → 15m then 5m, the 15-min caption back', async () => {
    const fx = mkFx();
    const r = render(view('PFAI', { fx }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    await openMenu();
    act(() => { fireEvent.click(box('15m')); });
    expect(fx.toggleStretch).toHaveBeenCalledTimes(1);
    expect(fx.toggleStretch).toHaveBeenCalledWith(['1m', '5m', '15m'], '15m');
    r.rerender(view('PFAI', { fx: { ...fx, stretch: ['5m', '15m'] } }));
    await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m']));
    expect(screen.getByTestId('ggw-frame-PFAI-15m').querySelector('.ggw-cap-label')?.textContent).toMatch(/^15-min/);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: the lone box is disabled with the lastOn words; a click calls nothing', async () => {
    const fx = mkFx();
    render(view('PFAI', { fx }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    await openMenu();
    expect(box('5m').disabled).toBe(true);
    expect(box('5m').getAttribute('title')).toBe(GGW_FRAMES_WORDS.lastOn);
    act(() => { fireEvent.click(box('5m')); });
    expect(fx.toggleStretch).not.toHaveBeenCalled();
  });

  it('"Average volume line" → toggleVolAvg; volAvg true → path.pc-vol-sma drawn', async () => {
    const fx = mkFx();
    const r = render(view('PFAI', { fx }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    await openMenu();
    act(() => { fireEvent.click(screen.getByTestId('ggc-sframes-volavg')); });
    expect(fx.toggleVolAvg).toHaveBeenCalledTimes(1);
    r.rerender(view('PFAI', { fx: { ...fx, volAvg: true } }));
    await waitFor(() => expect(document.querySelectorAll('.ggw-stretch path.pc-vol-sma').length).toBeGreaterThan(0));
  });

  it('Esc with the menu open closes the menu only (NEGATIVE: onClose not called); a second Esc closes ⤢', async () => {
    const onClose = vi.fn();
    render(view('PFAI', { fx: mkFx(), onClose }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    await openMenu();
    expect(screen.getByTestId('ggc-sframes-menu')).toBeTruthy();
    act(() => { fireEvent.keyDown(document, { key: 'Escape' }); });
    expect(screen.queryByTestId('ggc-sframes-menu')).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
    act(() => { fireEvent.keyDown(document, { key: 'Escape' }); });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: no fx → three frames, no ggc-sframes (today\'s view), whatever the card\'s tf', async () => {
    for (const tf of ['5m', '15m', null]) {
      const r = render(view('PFAI', { c: card('PFAI', tf) }));
      await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m', '1m']));
      expect(screen.queryByTestId('ggc-sframes')).toBeNull();
      r.unmount();
    }
  });

  it('NEGATIVE: a tick never re-GETs; ◀ ▶ (a new `at`, its GET pending) keeps the menu mounted', async () => {
    const fx = mkFx();
    const r = render(view('PFAI', { fx }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    await openMenu();
    act(() => { fireEvent.click(box('1m')); });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    answer = () => new Promise(() => {});
    r.rerender(view('BKYI', { fx }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(screen.getByTestId('ggc-sframes')).toBeTruthy();
    await waitFor(() => expect(screen.queryByTestId('ggc-sframes-btn')).not.toBeNull());
    expect(btn().textContent).toBe('5-min ▾');
  });
});

describe('🚩 ⤢ live — a hidden frame keeps folding', () => {
  const qt = (price: number, asOf: number) => ({ price, as_of_epoch: asOf, vs: null, size: 700 });
  const quotes = (q: Record<string, unknown>) => ({ kind: 'quotes', variant: 'gajjala', quotes: q });
  const three = async () => {
    await emit(quotes({ PFAI: qt(4.1, at(391, 5)) }));
    await emit(quotes({ PFAI: qt(4.3, at(391, 25)) }));
    await emit(quotes({ PFAI: qt(4.0, at(391, 45)) }));
  };

  it('three batches with 15-min hidden, then 15-min on → its chart equals a view that had every frame on all along', async () => {
    const fx = mkFx();
    const r = render(view('PFAI', { fx }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    await three();
    r.rerender(view('PFAI', { fx: { ...fx, stretch: ['5m', '15m'] } }));
    await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m']));
    const late = screen.getByTestId('ggw-frame-PFAI-15m').querySelector('.ggw-chartbox')!.innerHTML;
    r.unmount();
    busHandlers.clear();

    const ref = render(view('PFAI', { fx: mkFx({ stretch: ['5m', '15m'] }) }));
    await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m']));
    const before = screen.getByTestId('ggw-frame-PFAI-15m').querySelector('.ggw-chartbox')!.innerHTML;
    await three();
    const allAlong = screen.getByTestId('ggw-frame-PFAI-15m').querySelector('.ggw-chartbox')!.innerHTML;
    expect(allAlong).not.toBe(before);
    expect(late).toBe(allAlong);
    ref.unmount();
  });
});

describe('🚩 ⤢ never-blank [C3]', () => {
  it('5m served empty + 15m / 1m with bars, stretch [5m] → all three; 15m and 1m ticked + disabled with everyOn', async () => {
    answer = (sym) => ({ ok: true, body: payload(sym, (p) => {
      p.frames[1].tile.bars = []; p.frames[1].tile.curves = []; p.frames[1].axis = null;
      p.frames[1].empty_text = 'served words: no 5-minute bars stored';
    }) });
    const fx = mkFx();
    render(view('PFAI', { fx }));
    await waitFor(() => expect(framesIn()).toEqual(['15m', '5m', '1m']));
    expect(screen.getByTestId('ggw-frame-empty-PFAI-5m').textContent).toBe('served words: no 5-minute bars stored');
    await openMenu();
    for (const tf of ['15m', '5m', '1m']) expect(box(tf).checked, tf).toBe(true);
    for (const tf of ['15m', '1m']) {
      expect(box(tf).disabled, tf).toBe(true);
      expect(box(tf).getAttribute('title'), tf).toBe(GGC_FRAMES_WORDS.everyOn);
      expect(box(tf).getAttribute('data-extra'), tf).toBe('1');
    }
    expect(box('5m').getAttribute('data-extra')).toBeNull();
    act(() => { fireEvent.click(box('15m')); });
    act(() => { fireEvent.click(box('1m')); });
    expect(fx.toggleStretch).toHaveBeenCalledTimes(0);
  });
});

describe('🚩 ⤢ REAL 11-27 payloads, verbatim', () => {
  it('[C1] WHLR (the fade board card + its frames): 15-min over 5-min, the A+ on the 15-min, button "5-min · 15-min ▾"', async () => {
    answer = () => ({ ok: true, body: clone(whlrFrames) });
    render(view('WHLR', { fx: mkFx(), c: whlrCard() }));
    await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m']));
    const texts = (tf: string) => [...screen.getByTestId(`ggw-frame-WHLR-${tf}`).querySelectorAll('text')].map((t) => t.textContent);
    expect(texts('15m')).toContain('A+');
    expect(texts('5m')).not.toContain('A+');
    await waitFor(() => expect(screen.queryByTestId('ggc-sframes-btn')).not.toBeNull());
    expect(btn().textContent).toBe('5-min · 15-min ▾');
    await openMenu();
    expect(box('15m').checked).toBe(true);
    /* 11-28 D1: the own box is clickable — a tick INTO the stored choice, never an untick */
    expect(box('15m').disabled).toBe(false);
    expect(box('15m').getAttribute('title')).toBe(GGC_FRAMES_WORDS.ownOn);
    expect(box('15m').getAttribute('data-extra')).toBe('1');
    expect(box('5m').getAttribute('title')).toBe(GGW_FRAMES_WORDS.lastOn);
    expect(box('1m').checked).toBe(false);
    expect(box('1m').disabled).toBe(false);
  });

  it('[D1] a click on the WHLR own 15-min box → toggleStretch(served, "15m") once (a tick into the choice)', async () => {
    answer = () => ({ ok: true, body: clone(whlrFrames) });
    const fx = mkFx();
    render(view('WHLR', { fx, c: whlrCard() }));
    await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m']));
    await openMenu();
    act(() => { fireEvent.click(box('15m')); });
    expect(fx.toggleStretch).toHaveBeenCalledTimes(1);
    expect(fx.toggleStretch).toHaveBeenCalledWith(['1m', '5m', '15m'], '15m');
    /* NEGATIVE: the lone 5-min box still calls nothing */
    act(() => { fireEvent.click(box('5m')); });
    expect(fx.toggleStretch).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: the same payload with a card copy whose tf is "5m" → one svg, no A+', async () => {
    answer = () => ({ ok: true, body: clone(whlrFrames) });
    const c = whlrCard();
    (c as any).tf = '5m';
    render(view('WHLR', { fx: mkFx(), c }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    await waitFor(() => expect(screen.queryByTestId('ggc-sframes-btn')).not.toBeNull());
    expect(btn().textContent).toBe('5-min ▾');
  });

  it('FOFO (a 5m card): one svg, the VWAP curve and the dashed daily-zone bands, no average line; 15-min on → two svgs', async () => {
    answer = () => ({ ok: true, body: clone(fofoFrames) });
    const fx = mkFx();
    const r = render(view('FOFO', { fx }));
    await waitFor(() => expect(svgFrames()).toEqual(['5m']));
    const f5 = screen.getByTestId('ggw-frame-FOFO-5m');
    expect(f5.querySelector('polyline.pc-vwap')).not.toBeNull();
    const ctxKinds = (fofoFrames as any).frames[1].tile.bands.filter((b: any) => b.ctx).map((b: any) => b.kind);
    expect(ctxKinds.length).toBeGreaterThan(0);
    expect(f5.querySelector(`[data-band-kind="${ctxKinds[0]}"]`)).not.toBeNull();
    expect(document.querySelectorAll('.ggw-stretch path.pc-vol-sma')).toHaveLength(0);
    r.rerender(view('FOFO', { fx: { ...fx, stretch: ['5m', '15m'] } }));
    await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m']));
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

/* 2026-11-28 D1 — the verifier's stuck-box trap (scratchpad verify2/probe/trap.probe.test.tsx) as a NEGATIVE that now
 * passes: on a card READ ON 5-MIN, tick 15-min then untick 5-min used to leave both boxes ticked + disabled (the own-frame
 * rule drew the 5-min back) so 5-min alone was unreachable. A 5m-read card now behaves exactly like a Watch tile. Real
 * useGgcFrames, in-memory storage. */
describe('🚩 [D1] no stuck box in ⤢ — the real hook', () => {
  function mem() {
    const m = new Map<string, string>();
    return { m, st: { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
      removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: () => null, length: 0 } };
  }
  function Host(p: { c: GgTile; sym: string }) {
    const fc = useGgcFrames();
    return <MemoryRouter><GgCardView card={p.c} at={p.sym} variant="gajjala" boardSeq={1} onClose={() => {}} onStep={null} fx={fc} /></MemoryRouter>;
  }
  const state = () => ['1m', '5m', '15m'].map((t) => `${t}:${box(t).checked ? 'on' : 'off'}${box(t).disabled ? '/dis' : ''}`).join(' ');
  const click = (tf: string) => act(() => { fireEvent.click(box(tf)); });

  it('NEGATIVE trap sequence on a 5m card: every step draws exactly the ticked frames, no box is stuck', async () => {
    const { m, st } = mem();
    vi.stubGlobal('localStorage', st);
    render(<Host c={card('PFAI')} sym="PFAI" />);
    await waitFor(() => expect(framesIn()).toEqual(['5m']));
    await openMenu();
    expect(state()).toBe('1m:off 5m:on/dis 15m:off');
    click('15m');
    expect(m.get('ggc.stretchFrames')).toBe('5m,15m');
    expect(framesIn()).toEqual(['15m', '5m']);
    expect(state()).toBe('1m:off 5m:on 15m:on');
    click('5m');
    expect(m.get('ggc.stretchFrames')).toBe('15m');
    expect(framesIn()).toEqual(['15m']);
    expect(btn().textContent).toBe('15-min ▾');
    expect(state()).toBe('1m:off 5m:off 15m:on/dis');
    click('5m');
    expect(m.get('ggc.stretchFrames')).toBe('5m,15m');
    expect(framesIn()).toEqual(['15m', '5m']);
    click('15m');
    expect(m.get('ggc.stretchFrames')).toBe('5m');
    expect(framesIn()).toEqual(['5m']);
    expect(state()).toBe('1m:off 5m:on/dis 15m:off');
    click('1m');
    click('5m');
    expect(m.get('ggc.stretchFrames')).toBe('1m');
    expect(framesIn()).toEqual(['1m']);
    expect(state()).toBe('1m:on/dis 5m:off 15m:off');
    expect(document.querySelectorAll('[data-extra]')).toHaveLength(0);
  });

  it('a 15m-read card (real WHLR) keeps its 15-min on 5-min alone; the own box ticks INTO the choice, then 15-min alone is reachable', async () => {
    const { m, st } = mem();
    vi.stubGlobal('localStorage', st);
    answer = () => ({ ok: true, body: clone(whlrFrames) });
    render(<Host c={whlrCard()} sym="WHLR" />);
    await waitFor(() => expect(svgFrames()).toEqual(['15m', '5m']));
    await openMenu();
    expect(state()).toBe('1m:off 5m:on/dis 15m:on');
    expect(box('15m').getAttribute('data-extra')).toBe('1');
    click('15m');
    expect(m.get('ggc.stretchFrames')).toBe('5m,15m');
    expect(framesIn()).toEqual(['15m', '5m']);
    expect(box('15m').hasAttribute('data-extra')).toBe(false);
    click('5m');
    expect(m.get('ggc.stretchFrames')).toBe('15m');
    expect(framesIn()).toEqual(['15m']);
    expect(state()).toBe('1m:off 5m:off 15m:on/dis');
  });
});
