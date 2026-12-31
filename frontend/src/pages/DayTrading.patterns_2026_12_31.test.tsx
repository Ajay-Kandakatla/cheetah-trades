/* The owner gate and the wide wrapper of ?view=intraday-patterns (2026-12-31). */
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { DayTrading } from './DayTrading';

let who: { user: unknown; loading: boolean };
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => who }));
vi.mock('../components/MarketwideIntradayPatterns', () => ({ MarketwideIntradayPatterns: () => <div data-testid="board" /> }));
const open = () => render(<MemoryRouter initialEntries={['/day-trading?view=intraday-patterns']}><DayTrading /></MemoryRouter>);

describe('Intraday Patterns view', () => {
  it('an admin gets the board, full width', () => {
    who = { user: { is_admin: true }, loading: false };
    open();
    expect(screen.getByTestId('board').parentElement!.className).toBe('cm-page cm-page--wide');
  });
  it('NEGATIVE: nobody else gets it, and an unknown visitor waits', () => {
    who = { user: { is_admin: false }, loading: false };
    const { unmount } = open();
    expect(screen.getByText('Owner-only screener.')).toBeTruthy();
    expect(screen.queryByTestId('board')).toBeNull();
    unmount();
    who = { user: null, loading: true };
    open();
    expect(screen.queryByTestId('board')).toBeNull();
  });
});
