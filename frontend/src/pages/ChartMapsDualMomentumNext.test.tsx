/* ⏭️ Next in line on the REAL Chart Maps page (2026-12-19, spec dmnext §4 fe).
 *
 * Ajay 2026-12-19, "for 2 Yes": a separate fold below the 🏎️ Dual Momentum list, closed by default.
 * Real ChartMaps, fetch stubbed with the tab fixture + the hand-written next-in-line block attached to
 * `dual_momentum_board.next_in_line`.
 *
 * Positive: the fold is present, closed, and FOLLOWS `.cm-grid` in document order; still present when the 🎯 box
 * (ticked, `?show=enterable`) leaves zero tiles; opening it makes NO request.
 * NEGATIVES: no `next_in_line` / null → absent; a warming payload → absent; another tab's payload carrying the block →
 * absent; `data.tab !== 'dual_momentum'` on the Dual Momentum URL → absent.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ChartMaps from './ChartMaps';
import { ENTERABLE_ON_PARAM } from '../lib/enterable';
import PAYLOAD from '../components/__fixtures__/dual_momentum_tab_2026_09_29.json';
import NEXT from '../components/__fixtures__/dm_next_in_line_2026_12_19.json';

type Board = Record<string, any> & { tiles: Array<Record<string, any>> };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const withNext = (next: unknown = clone(NEXT)): Board => {
  const b = clone(PAYLOAD) as Board;
  b.dual_momentum_board = { ...b.dual_momentum_board, next_in_line: next };
  return b;
};

function stub(make: (url: string) => Record<string, unknown>) {
  return vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    if (url.includes('/chart-maps?')) return { ok: true, json: async () => make(url) } as unknown as Response;
    return { ok: true, json: async () => ({}) } as unknown as Response;
  });
}
const allCalls = () => vi.mocked(fetch as never as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
const boardCalls = () => allCalls().filter((u) => u.includes('/chart-maps?'));
const page = (entry: string) => render(<MemoryRouter initialEntries={[entry]}><ChartMaps /></MemoryRouter>);
const tileIds = () => Array.from(document.querySelectorAll('.cm-grid .cm-tile-id b')).map((b) => b.textContent);
const follows = (a: Element, b: Element) =>
  Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
const memStore = () => {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(), key: () => null, length: 0,
  };
};

describe('⏭️ Next in line on the 🏎️ Dual Momentum tab', () => {
  beforeEach(() => { vi.restoreAllMocks(); vi.stubGlobal('localStorage', memStore()); });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('present, closed, and FOLLOWS .cm-grid (and the .cm-foot) in document order', async () => {
    vi.stubGlobal('fetch', stub(() => withNext()));
    page('/chart-maps?tab=dual_momentum');
    const fold = (await screen.findByTestId('cm-dm-next')) as HTMLDetailsElement;
    expect(fold.open).toBe(false);
    expect(fold.querySelector('summary')!.textContent).toContain((NEXT as any).headline);
    const grid = document.querySelector('.cm-grid')!;
    expect(grid).not.toBeNull();
    expect(follows(grid, fold)).toBe(true);
    expect(grid.contains(fold)).toBe(false);
    const foot = document.querySelector('.cm-foot');
    expect(foot).not.toBeNull();
    expect(follows(foot!, fold)).toBe(true);
    expect(screen.getAllByTestId('cm-dm-next')).toHaveLength(1);
  });

  it('still present when the 🎯 box (ticked, ?show=enterable) leaves zero tiles', async () => {
    vi.stubGlobal('fetch', stub(() => {
      const b = withNext();
      for (const t of b.tiles) {
        t.enterable = { ...t.enterable, verdict: 'BLOCKED', reasons: ['no_band'], reason_text: ['x'], reason_short: ['no band'] };
      }
      return b;
    }));
    page(`/chart-maps?tab=dual_momentum&show=${ENTERABLE_ON_PARAM}`);
    expect(await screen.findByTestId('cm-dm-next')).toBeTruthy();
    expect(tileIds()).toEqual([]);
    expect(document.querySelector('.cm-foot')).toBeNull();
    expect(follows(document.querySelector('.cm-grid')!, screen.getByTestId('cm-dm-next'))).toBe(true);
  });

  it('opening it makes NO request', async () => {
    vi.stubGlobal('fetch', stub(() => withNext()));
    page('/chart-maps?tab=dual_momentum');
    const fold = (await screen.findByTestId('cm-dm-next')) as HTMLDetailsElement;
    await waitFor(() => expect(boardCalls().length).toBeGreaterThan(0));
    const before = allCalls().length;
    const boards = boardCalls().length;
    fold.open = true;
    fireEvent(fold, new Event('toggle'));
    fireEvent.click(fold.querySelector('summary')!);
    await new Promise((r) => setTimeout(r, 30));
    expect(boardCalls()).toHaveLength(boards);
    expect(allCalls()).toHaveLength(before);
    expect(screen.getByTestId('cm-dm-next-table')).toBeTruthy();
  });

  it.each([
    ['no next_in_line key', () => { const b = clone(PAYLOAD) as Board; return b; }],
    ['next_in_line null', () => withNext(null)],
    ['next_in_line with no rows', () => withNext({ ...clone(NEXT), rows: [] })],
  ])('NEGATIVE: %s → absent', async (_n, make) => {
    vi.stubGlobal('fetch', stub(() => make()));
    page('/chart-maps?tab=dual_momentum');
    await waitFor(() => expect(tileIds().length).toBeGreaterThan(0));
    expect(screen.queryByTestId('cm-dm-next')).toBeNull();
  });

  it('NEGATIVE: a warming payload carrying the block → absent', async () => {
    vi.stubGlobal('fetch', stub(() => ({
      tab: 'dual_momentum', count: 0, tiles: [], warming: true, sort: 'default',
      sorts: (PAYLOAD as any).sorts, studies: (PAYLOAD as any).studies,
      dual_momentum_board: { state: 'warming', counts: null, header: '🏎️ served warming line', note: 'served note',
        measured: false, next_in_line: clone(NEXT) },
    })));
    page('/chart-maps?tab=dual_momentum');
    await waitFor(() => expect(screen.getByTestId('cm-dm-board').getAttribute('data-state')).toBe('warming'));
    expect(screen.queryByTestId('cm-dm-next')).toBeNull();
  });

  it("NEGATIVE: another tab's payload carrying the block → absent", async () => {
    vi.stubGlobal('fetch', stub(() => ({ ...withNext(), tab: 'vcp' })));
    page('/chart-maps?tab=vcp');
    await waitFor(() => expect(boardCalls().length).toBeGreaterThan(0));
    await waitFor(() => expect(tileIds().length).toBeGreaterThan(0));
    expect(screen.queryByTestId('cm-dm-next')).toBeNull();
  });

  it("NEGATIVE: data.tab !== 'dual_momentum' on the Dual Momentum URL → absent", async () => {
    vi.stubGlobal('fetch', stub(() => ({ ...withNext(), tab: 'ath' })));
    page('/chart-maps?tab=dual_momentum');
    await waitFor(() => expect(boardCalls().length).toBeGreaterThan(0));
    await waitFor(() => expect(tileIds().length).toBeGreaterThan(0));
    expect(screen.queryByTestId('cm-dm-next')).toBeNull();
  });
});
