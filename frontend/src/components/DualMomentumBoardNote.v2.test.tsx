/* 🏎️ Chart Maps Dual Momentum board note + ⏭️ Next in line, v2 behind the backend's DM_V2_ON (spec 2026-12-24 §5.1).
 *
 * FLAG OFF: both components render a v1 board (no `served_version`) byte-identically to the DOM captured from the
 * UNTOUCHED files (pages/__fixtures__/dm_v1_dom_golden_2026_12_24.json; the board is the backend's served v1 board).
 * V2: the served research header (role="status"), the needs-a-deal-check line and the order note, verbatim; Next in
 * line on the old ranking prints its served headline and a dash per Sessions cell.
 * NEGATIVES: a v1 board never prints the v2 lines, even when it carries their keys; a v2 board with blank lines prints
 * none of them.
 */
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import DualMomentumBoardNote from './DualMomentumBoardNote';
import DualMomentumNextInLine from './DualMomentumNextInLine';
import BOARD_V1 from './__fixtures__/dm_board_v1_2026_12_24.json';
import BOARD_V2 from './__fixtures__/dm_board_v2_research_2026_12_24.json';
import GOLDEN from '../pages/__fixtures__/dm_v1_dom_golden_2026_12_24.json';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const SORTS = [{ key: 'default', label: 'r' }, { key: 'nearest_demand', label: 'n' }];
const note = (board: unknown) => render(
  <MemoryRouter>
    <DualMomentumBoardNote board={board as never} sorts={SORTS as never} sort="default" onSort={() => {}}
                           onToggleFilter={() => {}} />
  </MemoryRouter>);
const OLD = 'measured on the old ranking';

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('flag off: the untouched DOM', () => {
  it('board note', () => {
    expect(note(clone(BOARD_V1)).container.innerHTML).toBe(GOLDEN.board);
  });
  it('next in line', () => {
    const n = render(<MemoryRouter><DualMomentumNextInLine block={clone((BOARD_V1 as any).next_in_line)} /></MemoryRouter>);
    expect(n.container.innerHTML).toBe(GOLDEN.next);
  });
  it('NEGATIVE: a v1 board carrying v2 keys still prints none of them', () => {
    const b = { ...clone(BOARD_V1), research_header: 'Research only: market defensive', needs_deal_check_line: 'x',
      order_note: 'y' };
    expect(note(b).container.innerHTML).toBe(GOLDEN.board);
  });
});

describe('v2', () => {
  it('prints the served research header, order note and needs-a-deal-check line verbatim', () => {
    note(clone(BOARD_V2));
    const h = screen.getByTestId('cm-dm-research-header');
    expect(h.textContent).toBe(BOARD_V2.research_header);
    expect(h.getAttribute('role')).toBe('status');
    expect(screen.getByTestId('cm-dm-order-note').textContent).toBe(BOARD_V2.order_note);
    expect(screen.getByTestId('cm-dm-ndc-line').textContent).toBe(BOARD_V2.needs_deal_check_line);
    expect(screen.getByTestId('cm-dm-regime').textContent).toBe(BOARD_V2.regime_line);
  });
  it('NEGATIVE: blank v2 lines print nothing', () => {
    note({ ...clone(BOARD_V2), research_header: ' ', needs_deal_check_line: null, order_note: '' });
    expect(screen.queryByTestId('cm-dm-research-header')).toBeNull();
    expect(screen.queryByTestId('cm-dm-ndc-line')).toBeNull();
    expect(screen.queryByTestId('cm-dm-order-note')).toBeNull();
  });
  it('next in line on the old ranking: the served headline and a dash per Sessions cell', () => {
    const v1 = clone((BOARD_V1 as any).next_in_line);
    const blk = { ...v1, headline: `${v1.headline} · ${OLD}`, ranking_note: OLD,
      sessions_note: 'Sessions here: — counted on the old ranking.',
      rows: v1.rows.map((r: any) => ({ ...r, sessions: null, sessions_text: '—' })) };
    render(<MemoryRouter><DualMomentumNextInLine block={blk} /></MemoryRouter>);
    const root = screen.getByTestId('cm-dm-next');
    expect(root.querySelector('summary')!.textContent).toContain(OLD);
    expect(screen.getByTestId('cm-dm-next-sessions-note').textContent).toBe(blk.sessions_note);
    const r0 = screen.getByTestId(`cm-dm-next-row-${blk.rows[0].symbol}`);
    expect(r0.querySelectorAll('td')[3].textContent).toBe('—');
  });
});
