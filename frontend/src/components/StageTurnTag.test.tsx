/* 🆕 StageTurnTag (2026-12-18) — the detail opens on TAP (phone-readable),
 * the tap never reaches the card underneath, and a malformed or non-Stage-2
 * row renders nothing. */
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { StageTurnTag } from './StageTurnTag';
import { stageTurnDetail, type StageTurn } from '../lib/stageTurn';

const TURN: StageTurn = {
  from_stage: 1, entered_date: '2026-12-15', sessions_ago: 3,
  back_in_sessions_ago: 3, back_in_date: '2026-12-15', as_of: '2026-12-18',
  path: [1], from_volume_only: false, stage2_sessions: 4,
};

describe('StageTurnTag', () => {
  it('renders the label', () => {
    render(<StageTurnTag stage={2} turn={TURN} />);
    expect(screen.getByTestId('stage-turn-tag')).toHaveTextContent('🆕 S1→S2 · Dec 15');
  });

  it('a click opens the detail, a second click closes it; aria-expanded follows [C1]', () => {
    render(<StageTurnTag stage={2} turn={TURN} />);
    const tag = screen.getByTestId('stage-turn-tag');
    expect(screen.queryByTestId('stage-turn-detail')).toBeNull();
    expect(tag).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(tag);
    expect(screen.getByTestId('stage-turn-detail')).toHaveTextContent(stageTurnDetail(TURN));
    expect(tag).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(tag);
    expect(screen.queryByTestId('stage-turn-detail')).toBeNull();
    expect(tag).toHaveAttribute('aria-expanded', 'false');
  });

  it('Enter and Space toggle the same way; other keys do not', () => {
    render(<StageTurnTag stage={2} turn={TURN} />);
    const tag = screen.getByTestId('stage-turn-tag');
    fireEvent.keyDown(tag, { key: 'Enter' });
    expect(screen.getByTestId('stage-turn-detail')).toBeInTheDocument();
    fireEvent.keyDown(tag, { key: ' ' });
    expect(screen.queryByTestId('stage-turn-detail')).toBeNull();
    fireEvent.keyDown(tag, { key: 'a' });
    expect(screen.queryByTestId('stage-turn-detail')).toBeNull();
  });

  it('NEG: a tap on the tag or the detail never reaches the parent (the card would navigate)', () => {
    const parent = vi.fn();
    const keyParent = vi.fn();
    render(
      <div onClick={parent} onKeyDown={keyParent}>
        <StageTurnTag stage={2} turn={TURN} />
      </div>,
    );
    fireEvent.click(screen.getByTestId('stage-turn-tag'));
    fireEvent.click(screen.getByTestId('stage-turn-detail'));
    fireEvent.keyDown(screen.getByTestId('stage-turn-tag'), { key: 'Enter' });
    expect(parent).not.toHaveBeenCalled();
    expect(keyParent).not.toHaveBeenCalled();
  });

  it('the title only repeats the tap detail', () => {
    render(<StageTurnTag stage={2} turn={TURN} />);
    expect(screen.getByTestId('stage-turn-tag')).toHaveAttribute('title', stageTurnDetail(TURN));
  });

  it('NEG: nothing for turn null / malformed / stage 3 / stage undefined / stage null', () => {
    const cases: Array<[number | null | undefined, unknown]> = [
      [2, null], [2, undefined], [2, { ...TURN, path: [2] }], [2, { ...TURN, from_stage: 2 }],
      [3, TURN], [undefined, TURN], [null, TURN],
    ];
    for (const [stage, turn] of cases) {
      const { container, unmount } = render(<StageTurnTag stage={stage} turn={turn} />);
      expect(container.innerHTML).toBe('');
      unmount();
    }
  });

  it('NEG: no detail node before the first tap', () => {
    render(<StageTurnTag stage={2} turn={TURN} />);
    expect(screen.queryByTestId('stage-turn-detail')).toBeNull();
  });
});
