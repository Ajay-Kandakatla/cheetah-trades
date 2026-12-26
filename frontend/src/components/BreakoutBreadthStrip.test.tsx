/* Breakout Breadth strip — which session the count is for (2026-12-26). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { BreakoutBreadthStrip } from './BreakoutBreadthStrip';

const h = vi.hoisted(() => ({ data: null as unknown }));
vi.mock('../hooks/useBreakoutBreadth', () => ({ useBreakoutBreadth: () => h.data }));

const NOTE = "Volume is the whole day's shares, pre-market and after-hours included. It is not regular-hours volume.";
const base = {
  ok: true, today: { date_et: '2026-12-24', n_breakouts: 1 }, avg10: 19.9,
  read: { state: 'MIXED', icon: '\u{1F7E1}', label: 'Mixed tape', guidance: 'g' },
  coverage: { state: 'current', session: '2026-12-24', expected_session: '2026-12-24',
    words: 'Count is for the 2026-12-24 session.' },
  volume_note: NOTE,
};

describe('BreakoutBreadthStrip', () => {
  beforeEach(() => { h.data = base; });
  afterEach(() => { vi.useRealTimers(); });

  it.each([
    ['2026-12-24T17:15:00-05:00', '2026-12-24', '1 today vs 20 avg'],
    ['2026-12-26T12:00:00-05:00', '2026-12-24', '1 in the last session vs 20 avg'],
    ['2026-12-28T18:00:00-05:00', '2026-12-28', '1 in the last counted session vs 20 avg'],
  ])('at %s with last close %s the count reads "%s"', (now, expected, line) => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(now) });
    h.data = { ...base, coverage: { ...base.coverage, expected_session: expected } };
    const { container } = render(<BreakoutBreadthStrip />);
    expect(container.textContent).toContain(line);
  });

  it('names the session the count is for', () => {
    render(<BreakoutBreadthStrip />);
    expect(screen.getByTestId('breadth-session').textContent).toBe('2026-12-24 session');
  });

  it('prints the served words when a closed session has no count', () => {
    const words = 'Count is for the 2026-12-24 session. Not up to date: 2026-12-28 has closed and has no count yet.';
    h.data = { ...base, coverage: { state: 'stale', session: '2026-12-24', words } };
    render(<BreakoutBreadthStrip />);
    expect(screen.getByTestId('breadth-session').textContent).toBe(words);
  });

  it('prints the served words when some prices could not be read', () => {
    const words = 'Count is for the 2026-12-24 session. Prices could not be read for 12 flagged names, so it can be low.';
    h.data = { ...base, coverage: { state: 'partial', session: '2026-12-24', words } };
    render(<BreakoutBreadthStrip />);
    expect(screen.getByTestId('breadth-session').textContent).toBe(words);
  });

  it('serves the volume note inside the info panel', () => {
    const { container } = render(<BreakoutBreadthStrip />);
    expect(document.body.textContent).not.toContain(NOTE);
    fireEvent.click(container.querySelector('button')!);
    expect(document.body.textContent).toContain(NOTE);
  });

  it('an older payload draws no session and no note', () => {
    const { coverage: _c, volume_note: _v, ...old } = base;
    h.data = old;
    const { container } = render(<BreakoutBreadthStrip />);
    expect(screen.queryByTestId('breadth-session')).toBeNull();
    expect(container.textContent).toContain('Mixed tape');
  });

  it('stays hidden when only old rows exist', () => {
    h.data = { ok: false, reason: 'no rollups yet', ignored_old_rows: 154 };
    const { container } = render(<BreakoutBreadthStrip />);
    expect(container.innerHTML).toBe('');
  });
});
