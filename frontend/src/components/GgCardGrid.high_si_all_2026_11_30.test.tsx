import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GGC_ALL_LABEL, GGC_ALL_TITLE } from '../lib/gajjalaCardView';
import { GGW_LAYOUTS } from '../lib/gajjalaWatch';
import type { GgCardWatch } from '../hooks/useGgCardWatch';

/* 🩳 2026-11-30 (spec sisort §3.2 / §4 WP fe-all, test 3) — Ajay, verbatim: "Can you show all cards on SI tab please by
 * deafult no filter view for # of cards..". GgCardGridFrame with a hand-built `cw` (the GgCardGrid.test.tsx stubCw
 * pattern): the All button before the per-screen pick only when the hook offers it on a desktop, pressed while lit; in All
 * no per-screen pick is lit and there is no pager (a ticker tap would hide a card); the grid says data-layout="all".
 * NEGATIVE: a cw WITHOUT the new optional fields draws the head, pager and grid exactly as before. Display only. */

vi.mock('./GgWatchButton', () => ({ GgWatchButton: ({ symbol }: any) => <span data-testid={`ggwatch-${symbol}`} /> }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { GgCardGridFrame, GgcAllPick } from './GgCardGrid';

/** The GgCardGrid.test.tsx stub, WITHOUT the 2026-11-30 optional fields (an older caller). */
function stubCw(over: Partial<GgCardWatch> = {}): GgCardWatch {
  return {
    on: true, allowed: true, toggle: () => {}, active: true, phone: false, layout: 2, setLayout: vi.fn(),
    page: 0, pages: 2, paged: true, goPage: vi.fn(), pick: null, usePick: false, togglePick: vi.fn(),
    shown: (s: string) => s === 'AAA' || s === 'BBB', rowOf: () => ({ symbol: 'x' } as any), liveOf: () => undefined,
    grid: GGW_LAYOUTS[2], fit: false, rowH: null,
    boardRef: { current: null }, headRef: { current: null }, gridRef: { current: null },
    ...over,
  };
}
const allCw = (over: Partial<GgCardWatch> = {}) => stubCw({
  all: true, allOffered: true, setAll: vi.fn(), layout: 9, grid: GGW_LAYOUTS[9], pages: 1, paged: false,
  shown: () => true, ...over,
});
const SYMS = ['AAA', 'BBB', 'CCC'];
const frameOf = (cw: GgCardWatch, symbols = SYMS) => render(
  <MemoryRouter>
    <GgCardGridFrame cw={cw} loading={false} symbols={symbols}><div className="gg-card" data-testid="child" /></GgCardGridFrame>
  </MemoryRouter>);
const pressed = () => [1, 2, 4, 9].filter((l) => screen.getByTestId(`ggc-layout-${l}`).getAttribute('aria-pressed') === 'true');

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('🩳 GgcAllPick', () => {
  it('the label, title, classes, aria-pressed and the click', () => {
    const fn = vi.fn();
    const r = render(<GgcAllPick on onPick={fn} />);
    const b = screen.getByTestId('ggc-layout-all');
    expect(b.textContent).toBe(GGC_ALL_LABEL);
    expect(b.getAttribute('title')).toBe(GGC_ALL_TITLE);
    expect(b.getAttribute('type')).toBe('button');
    expect(b.className).toBe('ggw-btn ggw-layout-btn gg-cardwatch-all is-on');
    expect(b.getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(b);
    expect(fn).toHaveBeenCalledTimes(1);
    r.rerender(<GgcAllPick on={false} onPick={fn} />);
    expect(screen.getByTestId('ggc-layout-all').className).toBe('ggw-btn ggw-layout-btn gg-cardwatch-all');
    expect(screen.getByTestId('ggc-layout-all').getAttribute('aria-pressed')).toBe('false');
  });
});

describe('🩳 GgCardGridFrame in All', () => {
  it('All lit → the All button pressed BEFORE the pick, no pick lit, no pager, data-layout="all", 3 columns', () => {
    const cw = allCw();
    const r = frameOf(cw);
    const head = r.container.querySelector('.gg-cardwatch-head')!;
    const all = screen.getByTestId('ggc-layout-all');
    expect(all.getAttribute('aria-pressed')).toBe('true');
    expect(head.contains(all)).toBe(true);
    expect(all.nextElementSibling?.getAttribute('data-testid')).toBe('ggc-layout');
    expect(pressed()).toEqual([]);
    expect(screen.queryByTestId('ggc-pager')).toBeNull();
    expect(r.container.querySelector('[data-testid^="ggc-pager"]')).toBeNull();
    const grid = screen.getByTestId('gg-cardgrid');
    expect(grid.getAttribute('data-layout')).toBe('all');
    expect(grid.className).toBe('ggw-grid ggw-grid--cols3 gg-cardgrid');
    fireEvent.click(screen.getByTestId('ggc-layout-4'));
    expect(cw.setLayout).toHaveBeenCalledWith(4);
  });

  it('offered but a pick lit (4) → All not pressed, the 4 pressed, the pager back, data-layout="4"', () => {
    const cw = allCw({ all: false, layout: 4, grid: GGW_LAYOUTS[4], pages: 2, paged: true });
    frameOf(cw);
    const all = screen.getByTestId('ggc-layout-all');
    expect(all.getAttribute('aria-pressed')).toBe('false');
    expect(pressed()).toEqual([4]);
    expect(screen.getByTestId('ggc-pager')).toBeTruthy();
    expect(screen.getByTestId('gg-cardgrid').getAttribute('data-layout')).toBe('4');
    fireEvent.click(all);
    expect(cw.setAll).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: the phone in All → no All button, no pick, no pager', () => {
    frameOf(allCw({ phone: true }));
    expect(screen.queryByTestId('ggc-layout-all')).toBeNull();
    expect(screen.queryByTestId('ggc-layout')).toBeNull();
    expect(screen.queryByTestId('ggc-pager')).toBeNull();
  });

  it('NEGATIVE: allOffered false → no All button even with all set', () => {
    frameOf(stubCw({ allOffered: false, all: false, setAll: vi.fn() }));
    expect(screen.queryByTestId('ggc-layout-all')).toBeNull();
    expect(screen.getByTestId('ggc-pager')).toBeTruthy();
  });

  it('NEGATIVE: a stub WITHOUT the optional fields → no All, the pick and pager exactly as GgCardGrid.test.tsx expects', () => {
    const cw = stubCw();
    const r = frameOf(cw);
    expect(screen.queryByTestId('ggc-layout-all')).toBeNull();
    expect(r.container.querySelector('.gg-cardwatch-all')).toBeNull();
    for (const l of [1, 2, 4, 9]) expect(screen.getByTestId(`ggc-layout-${l}`)).toBeTruthy();
    expect(pressed()).toEqual([2]);
    expect(screen.getByTestId('ggc-pager')).toBeTruthy();
    expect(screen.getByTestId('ggc-pager-at').textContent).toBe('1 / 2');
    for (const s of SYMS) expect(screen.getByTestId(`ggc-pager-${s}`)).toBeTruthy();
    const grid = screen.getByTestId('gg-cardgrid');
    expect(grid.getAttribute('data-layout')).toBe('2');
    expect(grid.className).toBe('ggw-grid ggw-grid--cols2 gg-cardgrid');
    expect((r.container.querySelector('.gg-cardwatch-head') as HTMLElement).firstElementChild?.getAttribute('data-testid'))
      .toBe('ggc-layout');
  });

  it('NEGATIVE: not active → exactly today\'s div.cm-grid, no All', () => {
    const r = frameOf(allCw({ active: false }));
    expect((r.container.firstElementChild as HTMLElement).outerHTML)
      .toBe('<div class="cm-grid"><div class="gg-card" data-testid="child"></div></div>');
  });
});
