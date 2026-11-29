/* 📖 2026-11-29 (spec l2book §3.13, WP fe-wire) — Ajay: "Do we have any live order book to render something like this",
 * then "Let's do IBKR with API please".
 * 🔴 OUTSIDE Gajjala's playbook (GG reads volume bars, not the book). DISPLAY ONLY · UNMEASURED · READ-ONLY: nothing rings,
 * gates, sorts or sizes on depth, and no order route is ever called.
 * The opt-in `book` slot on Tile / GgwStretch, honoured ONLY in the ⤢ view: the button after the frames menu; open → the
 * chart window gains `ggw-charts--book`, the panel is its LAST child (after ▶ Rules), and every Frame's chart gets
 * `depthHeat` built from that frame's OWN served `start_epoch` and `frame_min * 60`.
 * NEGATIVES: a board tile given a slot renders exactly as without it; a frame whose axis lacks `start_epoch` or
 * `frame_min` passes no `depthHeat`; a closed book passes no heat and adds no class; a tile with no frames hosts the panel
 * in `ggw-book-host`; without `book` GgwStretch's markup is byte-identical. */
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import { GgwStretch, Tile, type GgwBookSlot } from './GajjalaWatchTile';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import type { DepthBookSlot } from './DepthBookSlot';
import type { DepthCol } from '../lib/depthBook';
import type { DepthHeatCol } from '../lib/depthHeat';

/* Every PatternChart the tile mounts is the REAL one; its props are recorded so `depthHeat` can be read. */
const chartProps: Array<Record<string, unknown>> = [];
vi.mock('./PatternChart', async (orig) => {
  const actual: any = await orig();
  return {
    ...actual,
    PatternChart: (p: Record<string, unknown>) => {
      chartProps.push(p);
      const Real = actual.PatternChart;
      return <Real {...p} />;
    },
  };
});

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const START = 1764406800;   // a 04:00 ET epoch the server would serve
const FRAME_MIN: Record<string, number> = { '1m': 1, '5m': 5, '15m': 15 };

/** OMH's served row, frames 1m / 5m / 15m (the fixture's 3m relabelled); `axisKeys` adds the served live keys. */
function row(axisKeys: (tf: string) => { start_epoch?: number; frame_min?: number } = (tf) => ({ start_epoch: START, frame_min: FRAME_MIN[tf] })): GgwRow {
  const raw = clone(fixture) as any;
  const r = raw.rows[0];
  for (const f of r.frames) if (f.tf === '3m') { f.tf = '15m'; f.label = '15-min'; }
  for (const f of r.frames) Object.assign(f.axis, axisKeys(f.tf));
  raw.rows = [r];
  return (parseGgw(raw) as GgwBoard).rows[0];
}
const S = (fixture as any).rows[0].symbol as string;
const pendingRow = (): GgwRow =>
  ({ ...row(), state: 'pending', text: 'stub served pending words', frames: [], rang: [], from_session: null, as_of_et: null, stale: false });

const COLS = [{ t: START + 15, dt: 15, bp: [1.0], bs: [100], ap: [1.01], as: [200] }];
const slot = (open: boolean, heat: GgwBookSlot['heat'] | null = { cols: COLS }): GgwBookSlot => ({
  button: <button type="button" className="ggw-btn depth-btn" data-testid={`depth-btn-${S}`}>📖 Book</button>,
  panel: <aside className="depth-panel" data-testid={`depth-panel-${S}`} />,
  open,
  ...(heat ? { heat } : {}),
});
const runSlot = (open: boolean) => ({
  button: <button type="button" data-testid="run-b">▶</button>, panel: <aside data-testid="run-p" />, open,
});
const menu: ReactNode = <span data-testid="frames-menu">▾</span>;

const stretch = (r: GgwRow, x: Partial<{ book: GgwBookSlot; run: ReturnType<typeof runSlot> }> = {}) => render(
  <MemoryRouter>
    <GgwStretch row={r} phone={false} removeLabel="Remove" onClose={() => {}} onStep={null} framesMenu={menu} {...x} />
  </MemoryRouter>,
);
const boardTile = (r: GgwRow, x: Partial<{ book: GgwBookSlot }> = {}) => render(
  <MemoryRouter>
    <Tile row={r} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false} onRemove={() => {}}
          onStretch={() => {}} framesMenu={menu} {...x} />
  </MemoryRouter>,
);
const heats = () => chartProps.map((p) => p.depthHeat as { cols: unknown; startEpoch: number; slotSec: number } | undefined);

beforeEach(() => { chartProps.length = 0; });
afterEach(() => { cleanup(); vi.restoreAllMocks(); document.body.style.overflow = ''; });

describe('⤢ view with a book slot', () => {
  it('the 📖 button sits right after the frames menu in the action group', () => {
    stretch(row(), { book: slot(false) });
    const btn = screen.getByTestId(`depth-btn-${S}`);
    expect(btn.previousElementSibling).toBe(screen.getByTestId('frames-menu'));
    expect(btn.parentElement!.className).toBe('ggw-actions');
  });
  it('open → ggw-charts--book on the window, the panel its LAST child after ▶ Rules; each chart gets its own depthHeat', () => {
    stretch(row(), { book: slot(true), run: runSlot(true) });
    const win = screen.getByTestId('ggw-stretch-charts');
    expect(win.className.split(' ')).toEqual(expect.arrayContaining(['ggw-charts--stretch', 'ggw-charts--run', 'ggw-charts--book']));
    expect(win.lastElementChild).toBe(screen.getByTestId(`depth-panel-${S}`));
    expect(win.lastElementChild!.previousElementSibling).toBe(screen.getByTestId('run-p'));
    const got = chartProps.map((p) => ({ min: p.barMin, h: p.depthHeat as any }));
    expect(got).toHaveLength(3);
    for (const g of got) {
      expect(g.h).toBeTruthy();
      expect(g.h.cols).toBe(COLS);
      expect(g.h.startEpoch).toBe(START);
      expect(g.h.slotSec).toBe((g.min as number) * 60);
    }
    expect(got.map((g) => g.h.slotSec).sort((a, b) => a - b)).toEqual([60, 300, 900]);
  });
  it('NEGATIVE: closed → the button only; no ggw-charts--book, no panel, no depthHeat on any chart', () => {
    stretch(row(), { book: slot(false) });
    expect(screen.getByTestId('ggw-stretch-charts').className.split(' ')).not.toContain('ggw-charts--book');
    expect(screen.queryByTestId(`depth-panel-${S}`)).toBeNull();
    expect(heats().every((h) => h === undefined)).toBe(true);
  });
  it('NEGATIVE: open with no heat → the panel, but no depthHeat passed', () => {
    stretch(row(), { book: slot(true, null) });
    expect(screen.getByTestId(`depth-panel-${S}`)).toBeTruthy();
    expect(chartProps.every((p) => !('depthHeat' in p))).toBe(true);
  });
  it('NEGATIVE: a frame whose axis lacks start_epoch or frame_min passes no depthHeat (the key is absent)', () => {
    stretch(row((tf) => (tf === '1m' ? { frame_min: 1 } : tf === '5m' ? { start_epoch: START } : { start_epoch: START, frame_min: 15 })),
      { book: slot(true) });
    const byMin = new Map(chartProps.map((p) => [p.barMin as number, p]));
    expect('depthHeat' in byMin.get(1)!).toBe(false);
    expect('depthHeat' in byMin.get(5)!).toBe(false);
    expect((byMin.get(15)!.depthHeat as any).slotSec).toBe(900);
  });
  it('NEGATIVE: a tile with no frames hosts the open panel in ggw-dark ggw-book-host, after the run host', () => {
    const { container } = stretch(pendingRow(), { book: slot(true), run: runSlot(true) });
    const host = container.ownerDocument.querySelector('.ggw-book-host') as HTMLElement;
    expect(host).toBeTruthy();
    expect(host.className).toBe('ggw-dark ggw-book-host');
    expect(host.firstElementChild).toBe(screen.getByTestId(`depth-panel-${S}`));
    expect((host.previousElementSibling as HTMLElement).className).toBe('ggw-dark ggw-run-host');
  });
});

describe('opt-in: no book → today exactly', () => {
  it('NEGATIVE: a board tile given a book slot (open) renders byte-identical to one without', () => {
    const a = boardTile(row(), { book: slot(true) });
    const withBook = a.container.innerHTML;
    const heatWith = heats();
    a.unmount();
    chartProps.length = 0;
    const b = boardTile(row());
    expect(withBook).toBe(b.container.innerHTML);
    expect(heatWith.every((h) => h === undefined)).toBe(true);
    expect(b.container.querySelector('.depth-btn')).toBeNull();
  });
  it('NEGATIVE: GgwStretch without book is byte-identical to book={undefined}, and carries no book markup', () => {
    const html = () => screen.getByTestId('ggw-stretch').outerHTML;
    const a = stretch(row());
    const today = html();
    a.unmount();
    const b = stretch(row(), { book: undefined });
    expect(html()).toBe(today);
    expect(today).not.toContain('ggw-charts--book');
    expect(today).not.toContain('ggw-book-host');
    expect(today).not.toContain('depth-');
    b.unmount();
  });
});

describe('the assignability pin (compile time — tsc fails if the twins drift)', () => {
  it('a DepthBookSlot is a GgwBookSlot, a DepthCol is a DepthHeatCol, and GgwBookSlot heat cols are DepthHeatCols', () => {
    const fromSlot = (x: DepthBookSlot): GgwBookSlot => x;
    const fromCol = (x: DepthCol): DepthHeatCol => x;
    const fromHeat = (x: NonNullable<GgwBookSlot['heat']>['cols'][number]): DepthHeatCol => x;
    const s: DepthBookSlot = { button: null, panel: null, open: true, heat: { cols: COLS } };
    expect(fromSlot(s).heat!.cols).toBe(COLS);
    expect(fromCol(COLS[0])).toBe(COLS[0]);
    expect(fromHeat(COLS[0])).toBe(COLS[0]);
  });
});
