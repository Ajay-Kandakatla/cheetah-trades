import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { PatternChart } from './PatternChart';
import type { CmTile } from '../lib/chartMaps';

/* Touch triangles on an intraday frame (2026-12-29). A marker joins its candle
 * by the bar's own stamp, so a date-only marker finds no 5-minute bar and draws
 * nothing. That is why the server now stamps touches with the bar's time; the
 * chart itself did not change. */

const bar = (t: string, i: number) => ({ t, o: 10, h: 10.4, l: 9.6, c: 10 + (i % 2 ? 0.1 : -0.1), v: 1000 });
const intraday = Array.from({ length: 12 }, (_, i) => bar(`2026-01-05 10:${String(i * 5).padStart(2, '0')}`, i));
const daily = Array.from({ length: 12 }, (_, i) => bar(`2026-01-${String(i + 1).padStart(2, '0')}`, i));

const touches = (bars: CmTile['bars'], date: string) => {
  const tile = { symbol: 'TST', href: '/sepa/TST', bars, bands: [], lines: [], stats: [], why: '',
                 markers: [{ date, kind: 'touch_d' }] } as unknown as CmTile;
  const { container } = render(<MemoryRouter><PatternChart tile={tile} /></MemoryRouter>);
  return container.querySelectorAll('.pc-touch-d').length;
};

describe('PatternChart — touch markers join by the bar stamp', () => {
  it('a stamped touch draws on its 5-minute bar', () => {
    expect(touches(intraday, '2026-01-05 10:05')).toBe(1);
  });

  it('NEGATIVE: a date-only touch draws nothing on intraday bars', () => {
    expect(touches(intraday, '2026-01-05')).toBe(0);
  });

  it('NEGATIVE: a stamp no bar carries draws nothing', () => {
    expect(touches(intraday, '2026-01-05 10:07')).toBe(0);
  });

  it('a date-only touch still draws on daily bars', () => {
    expect(touches(daily, '2026-01-05')).toBe(1);
  });
});
