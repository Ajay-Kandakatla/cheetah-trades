import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import {
  GGC_NO_FRAMES, GGC_STRETCH_ORDER, ggcRow, parseGgc, type GgcPayload,
} from '../lib/gajjalaCardView';
import type { GgTile } from '../lib/gajjala';
import { GGW_FRAMES_EVERY, GGW_FRAME_DEFAULT } from '../lib/ggwFrames';
import { GGW_LAYOUTS, type GgwRow } from '../lib/gajjalaWatch';
import type { GgCardWatch } from '../hooks/useGgCardWatch';

/* 🚩 GgCardGrid — the frames opt-in (2026-11-28, spec gg5m rev 2 §3.6 / §4 WP cards). Ajay 2026-11-28: "I want 5 mins only
 * charts here too like Watch..". The REAL Watch Tile / Frame / PatternChart and a hand-built `cw` (the GgCardGrid.test
 * harness). Frames = CLONES of the 2026-11-15 Watch fixture's OMH frames relabelled 15m / 5m / 1m (never edited).
 * NEGATIVES: no `frames` / `volAvg` → the 11-18 tile exactly; a card with no tf → the choice alone; `!cw.active` → the
 * .cm-grid div and no menu even when one is passed; never a `data-frames` attribute. */

vi.mock('./GgWatchButton', () => ({ GgWatchButton: ({ symbol }: any) => <span data-testid={`ggwatch-${symbol}`} /> }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./PromoOriginChip', () => ({ PromoOriginChip: () => <span /> }));
vi.mock('./SignalWatchButton', () => ({ SignalWatchButton: () => <span /> }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { GgCardGridFrame, GgCardTile } from './GgCardGrid';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SRC_TF: Record<string, string> = { '15m': '3m', '5m': '5m', '1m': '1m' };
const LABEL: Record<string, string> = { '15m': '15-min', '5m': '5-min', '1m': '1-min' };
function frame(sym: string, tf: string) {
  const f = clone((watchFixture as any).rows[0].frames.find((x: any) => x.tf === SRC_TF[tf]));
  f.tf = tf;
  f.label = LABEL[tf];
  f.tile.symbol = sym;
  f.as_of_et = '10:30';
  f.stale = false;
  f.empty_text = null;
  return f;
}
function rawPayload(sym: string, mut: (p: any) => void = () => {}) {
  const p: any = {
    state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames: GGC_STRETCH_ORDER.map((tf) => frame(sym, tf)),
  };
  mut(p);
  return p;
}
const card = (sym: string, tf: unknown = '5m'): GgTile => ({
  symbol: sym, name: null, href: `/sepa/${sym}?tab=supply&tf=5m_today`, bars: [{ t: '2026-11-13 10:30', o: 1, h: 1, l: 1, c: 1, v: 1 }],
  stats: [], why: '', tf, gajjala: { plan_text: 'served plan' }, lines: [], bands: [],
  markers: [{ date: '2026-11-13 07:30', kind: 'buy', label: 'A+' }],
} as unknown as GgTile);

type RowKind = 'ok' | 'empty5' | 'loading';
function stubCw(over: Partial<GgCardWatch> = {}, rowKind: RowKind = 'ok'): GgCardWatch {
  const rowOf = (c: GgTile): GgwRow => {
    if (rowKind === 'loading') return { symbol: c.symbol, state: 'loading', text: null, ...GGC_NO_FRAMES };
    const p = rawPayload(c.symbol, rowKind === 'empty5' ? (x) => {
      x.frames[1].tile.bars = []; x.frames[1].tile.curves = []; x.frames[1].axis = null;
      x.frames[1].empty_text = 'served words: no 5-minute bars stored';
    } : undefined);
    return ggcRow(c, parseGgc(p) as GgcPayload, undefined, { plan: false });
  };
  return {
    on: true, allowed: true, toggle: () => {}, active: true, phone: false, layout: 2, setLayout: vi.fn(),
    page: 0, pages: 2, paged: true, goPage: vi.fn(), pick: null, usePick: false, togglePick: vi.fn(),
    shown: (s: string) => s === 'AAA' || s === 'BBB', rowOf, liveOf: () => undefined,
    grid: GGW_LAYOUTS[2], fit: false, rowH: null,
    boardRef: { current: null }, headRef: { current: null }, gridRef: { current: null },
    ...over,
  };
}
const ROUTE = '/chart-maps?tab=gajjala&sub=bull_flag';
const tileOf = (c: GgTile, cw: GgCardWatch, p: { frames?: ReadonlyArray<string>; volAvg?: boolean } = {}) => render(
  <MemoryRouter initialEntries={[ROUTE]}>
    <GgCardTile card={c} cw={cw} onStretch={() => {}} {...p} />
  </MemoryRouter>);
const drawnTfs = (root: ParentNode) => [...root.querySelectorAll('[data-testid="ggw-stack-charts"] .ggw-frame')].map((f) => f.getAttribute('data-tf'));
const MENU = <span data-testid="stub-menu">menu</span>;
const SYMS = ['AAA', 'BBB', 'CCC'];
const frameOf = (cw: GgCardWatch, framesMenu?: JSX.Element) => render(
  <MemoryRouter>
    <GgCardGridFrame cw={cw} loading={false} symbols={SYMS} framesMenu={framesMenu}>
      <div className="gg-card" data-testid="child" />
    </GgCardGridFrame>
  </MemoryRouter>);

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('🚩 GgCardTile frames / volAvg', () => {
  it('frames [5m], volAvg false, a 5m card → ONE frame inside ggw-stack-charts, one caption, no average line', () => {
    const r = tileOf(card('AAA'), stubCw(), { frames: [GGW_FRAME_DEFAULT], volAvg: false });
    expect(drawnTfs(r.container)).toEqual(['5m']);
    expect(screen.getByTestId('ggw-frame-AAA-5m')).toBeTruthy();
    expect(screen.queryByTestId('ggw-frame-AAA-15m')).toBeNull();
    expect(screen.queryByTestId('ggw-frame-AAA-1m')).toBeNull();
    expect(r.container.querySelectorAll('.ggw-cap')).toHaveLength(1);
    expect(r.container.querySelectorAll('path.pc-vol-sma')).toHaveLength(0);
  });

  it('frames [5m, 15m] → 15 then 5 (GGC_STRETCH_ORDER), never the 1m', () => {
    const r = tileOf(card('AAA'), stubCw(), { frames: ['5m', '15m'], volAvg: false });
    expect(drawnTfs(r.container)).toEqual(['15m', '5m']);
  });

  it('[C1] a 15m card, frames [5m] → 15 then 5 (its own frame kept, its A+ on the 15m)', () => {
    const r = tileOf(card('AAA', '15m'), stubCw(), { frames: [GGW_FRAME_DEFAULT], volAvg: false });
    expect(drawnTfs(r.container)).toEqual(['15m', '5m']);
  });

  it('NEGATIVE [C1]: tf null / "" / a number → the 5m alone', () => {
    for (const tf of [null, '', 15]) {
      const r = tileOf(card('AAA', tf), stubCw(), { frames: [GGW_FRAME_DEFAULT], volAvg: false });
      expect(drawnTfs(r.container), String(tf)).toEqual(['5m']);
      r.unmount();
    }
  });

  it('volAvg true → the average line drawn on the 5m chart', () => {
    const r = tileOf(card('AAA'), stubCw(), { frames: [GGW_FRAME_DEFAULT], volAvg: true });
    expect(r.container.querySelectorAll('path.pc-vol-sma').length).toBeGreaterThan(0);
  });

  it('NEGATIVE: no frames / volAvg → HTML identical to frames [*] + volAvg true (the 11-18 three frames)', () => {
    const a = tileOf(card('AAA'), stubCw());
    const plain = a.container.innerHTML;
    expect(drawnTfs(a.container)).toEqual(['15m', '5m', '1m']);
    a.unmount();
    const b = tileOf(card('AAA'), stubCw(), { frames: [GGW_FRAMES_EVERY], volAvg: true });
    expect(b.container.innerHTML).toBe(plain);
  });

  it('never-blank: the 5m served empty + 15m / 1m with bars → every served frame; the 5m prints its served words', () => {
    const r = tileOf(card('AAA'), stubCw({}, 'empty5'), { frames: [GGW_FRAME_DEFAULT], volAvg: false });
    expect(drawnTfs(r.container)).toEqual(['15m', '5m', '1m']);
    expect(screen.getByTestId('ggw-frame-empty-AAA-5m').textContent).toBe('served words: no 5-minute bars stored');
  });

  it('NEGATIVE: a loading row draws no frame (as today)', () => {
    const r = tileOf(card('AAA'), stubCw({}, 'loading'), { frames: [GGW_FRAME_DEFAULT], volAvg: false });
    expect(r.container.querySelectorAll('.ggw-frame')).toHaveLength(0);
  });
});

describe('🚩 GgCardGridFrame framesMenu', () => {
  it('cw.active → the menu is the FIRST child of .gg-cardwatch-head, before the per-screen pick', () => {
    const r = frameOf(stubCw(), MENU);
    const head = r.container.querySelector('.gg-cardwatch-head')!;
    expect(head.firstElementChild?.getAttribute('data-testid')).toBe('stub-menu');
    expect(head.children[1]?.querySelector('[data-testid^="ggc-layout"]') ?? head.children[1]).toBeTruthy();
    expect(head.querySelector('[data-testid^="ggc-layout"]')).not.toBeNull();
  });

  it('phone → the menu yes, the pick no', () => {
    const r = frameOf(stubCw({ phone: true }), MENU);
    const head = r.container.querySelector('.gg-cardwatch-head')!;
    expect(head.firstElementChild?.getAttribute('data-testid')).toBe('stub-menu');
    expect(head.querySelector('[data-testid^="ggc-layout"]')).toBeNull();
  });

  it('NEGATIVE: !cw.active → the .cm-grid div only, no menu even when passed', () => {
    const r = frameOf(stubCw({ active: false, on: false }), MENU);
    expect((r.container.firstElementChild as HTMLElement).outerHTML)
      .toBe('<div class="cm-grid"><div class="gg-card" data-testid="child"></div></div>');
    expect(screen.queryByTestId('stub-menu')).toBeNull();
  });

  it('NEGATIVE: the prop absent → today\'s head (identical HTML to framesMenu undefined); never a data-frames attribute', () => {
    const a = frameOf(stubCw());
    const plain = a.container.innerHTML;
    a.unmount();
    const b = render(
      <MemoryRouter>
        <GgCardGridFrame cw={stubCw()} loading={false} symbols={SYMS}><div className="gg-card" data-testid="child" /></GgCardGridFrame>
      </MemoryRouter>);
    expect(b.container.innerHTML).toBe(plain);
    expect(b.container.querySelector('[data-frames]')).toBeNull();
    b.unmount();
    const c = frameOf(stubCw(), MENU);
    expect(c.container.querySelector('[data-frames]')).toBeNull();
  });
});
