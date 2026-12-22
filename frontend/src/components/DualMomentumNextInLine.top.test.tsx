/* ⏭️ Next in line — ranks 1..80 above the band (Ajay 2026-12-22: "Why is Dual momentum showing ranks from 80?
 * Can you show me all from rank 1 here please?"). Served rows and served divider text, verbatim. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import DualMomentumNextInLine from './DualMomentumNextInLine';
import { parseDmNext } from '../lib/dmNextInLine';
import HAND from './__fixtures__/dm_next_in_line_2026_12_19.json';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const top = (n: number) => Array.from({ length: n }, (_, i) => ({
  symbol: `T${i + 1}`, name: `T${i + 1} Corp`, href: null, rank: i + 1, rank_text: `#${i + 1}`,
  return_12m: 10, return_12m_text: '+10.0%', sessions: null, sessions_text: 'on the list', on_list: true,
}));
const withTop = (n: number) => ({
  ...clone(HAND as any), top_rows: top(n),
  top_divider: `Ranks 1–80: the Dual Momentum list (${n} names)`,
  band_divider: 'Ranks 81–240: next in line (3 names)',
});
const mount = (b: unknown) => render(<MemoryRouter><DualMomentumNextInLine block={b} /></MemoryRouter>);
const open = () => { const s = document.querySelector('[data-testid="cm-dm-next"] summary, [data-testid="cm-dm-next"] button'); if (s) fireEvent.click(s); };
const bodyRows = () => Array.from(document.querySelectorAll('[data-testid="cm-dm-next-table"] tbody tr'))
  .map((tr) => tr.getAttribute('data-testid'));

afterEach(cleanup);

describe('⏭️ ranks 1..80 above the band', () => {
  it('top divider, ranks 1..80 in served order, band divider, then the band', () => {
    mount(withTop(80));
    open();
    const ids = bodyRows();
    expect(ids[0]).toBe('cm-dm-next-top-divider');
    expect(ids[1]).toBe('cm-dm-next-top-T1');
    expect(ids[80]).toBe('cm-dm-next-top-T80');
    expect(ids[81]).toBe('cm-dm-next-band-divider');
    expect(ids.slice(82).every((x) => x?.startsWith('cm-dm-next-row-'))).toBe(true);
    expect(screen.getByTestId('cm-dm-next-top-divider').textContent).toBe('Ranks 1–80: the Dual Momentum list (80 names)');
    expect(screen.getByTestId('cm-dm-next-top-T1').textContent).toContain('on the list');
    expect(screen.getByTestId('cm-dm-next-top-T1').className).toBe('cm-dm-next-onlist');
  });

  it('NEGATIVE: an old payload without top_rows renders exactly as before — no dividers', () => {
    mount(clone(HAND));
    open();
    expect(screen.queryByTestId('cm-dm-next-top-divider')).toBeNull();
    expect(screen.queryByTestId('cm-dm-next-band-divider')).toBeNull();
    expect(bodyRows().every((x) => x?.startsWith('cm-dm-next-row-'))).toBe(true);
  });

  it('NEGATIVE: invalid top rows are dropped; all invalid → no dividers', () => {
    const b = withTop(2);
    b.top_rows.push({ symbol: '', rank_text: '#3' } as any, null as any, 'x' as any);
    expect(parseDmNext(b)!.top_rows.map((r) => r.symbol)).toEqual(['T1', 'T2']);
    const bad = { ...withTop(0), top_rows: [{ symbol: 'X' }] };
    const p = parseDmNext(bad)!;
    expect(p.top_rows).toEqual([]);
    expect(p.top_divider).toBeNull();
    expect(p.band_divider).toBeNull();
  });

  it('NEGATIVE: top rows alone never make a block valid (no band rows → nothing)', () => {
    expect(parseDmNext({ ...withTop(80), rows: [] })).toBeNull();
  });
});
