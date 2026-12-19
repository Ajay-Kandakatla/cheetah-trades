import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { SepaCandidateCard } from './SepaCandidateCard';

/* 🆕 New Stage 2 tag on the SEPA card (Ajay 2026-12-18) — C9: the tag shows
 * only when the page passes `stageTurnTag` (only /sepa does; Kell / Top
 * Confluence / Cross Junctions mount the card without it).
 *   1. prop on + Stage-2 row + valid turn → the tag is on the symbol line,
 *      right after the stage badge;
 *   2. NEG: the same row WITHOUT the prop renders no tag;
 *   3. NEG: prop on + stage_turn null → no tag;
 *   4. NEG: tapping the tag opens its detail and does NOT call onSelect
 *      (the card would navigate). Harness: SepaCandidateCard.moatAge.test. */

class NoopEventSource {
  close() {}
  addEventListener() {}
  removeEventListener() {}
  onmessage: unknown = null;
  onerror: unknown = null;
}

function stubFetch() {
  vi.stubGlobal('EventSource', NoopEventSource);
  vi.stubGlobal('fetch', vi.fn(async () =>
    ({ ok: true, json: async () => null, text: async () => '' }) as unknown as Response));
}

const TURN = {
  from_stage: 1, entered_date: '2026-12-15', sessions_ago: 3,
  back_in_sessions_ago: 3, back_in_date: '2026-12-15', as_of: '2026-12-18',
  path: [1], from_volume_only: false, stage2_sessions: 4,
};

const ROW = (over: Record<string, unknown> = {}) => ({
  symbol: 'KO', name: 'Coca-Cola', score: 72, rating: 'B', last_close: 70,
  trend: { passed: 8, checks: {} },
  stage: { stage: 2, label: 'Stage 2', dist_200_pct: 10 },
  stage_turn: TURN,
  ...over,
});

function mount(row: unknown, withProp: boolean, onSelect = vi.fn()) {
  stubFetch();
  render(
    <MemoryRouter>
      {withProp
        ? <SepaCandidateCard row={row as any} stageTurnTag onSelect={onSelect} />
        : <SepaCandidateCard row={row as any} onSelect={onSelect} />}
    </MemoryRouter>,
  );
  return onSelect;
}

describe('🆕 stage-turn tag on the SEPA card', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('with stageTurnTag: the tag is on the symbol line, right after the stage badge', () => {
    mount(ROW(), true);
    const tag = screen.getByTestId('stage-turn-tag');
    expect(tag.textContent).toBe('🆕 S1→S2 · Dec 15');
    const badge = document.querySelector('.sepa-stage')!;
    expect(badge).toBeTruthy();
    expect(badge.nextElementSibling).toBe(tag);
    expect(tag.closest('.sepa-card__sym-line')).toBeTruthy();
  });

  it('the SAME row without the prop (Kell / TopConfluence / CrossJunctions) renders no tag (negative)', () => {
    mount(ROW(), false);
    expect(screen.queryByTestId('stage-turn-tag')).toBeNull();
    expect(document.querySelector('.sepa-stage')).toBeTruthy();
  });

  it('with the prop and stage_turn null → no tag (negative)', () => {
    mount(ROW({ stage_turn: null }), true);
    expect(screen.queryByTestId('stage-turn-tag')).toBeNull();
  });

  it('with the prop and a Stage-3 row carrying a leftover turn → no tag (negative)', () => {
    mount(ROW({ stage: { stage: 3, label: 'Stage 3', dist_200_pct: 2 } }), true);
    expect(screen.queryByTestId('stage-turn-tag')).toBeNull();
  });

  it('tapping the tag opens its detail and does not call onSelect (negative: the card must not navigate)', () => {
    const onSelect = mount(ROW(), true);
    expect(screen.queryByTestId('stage-turn-detail')).toBeNull();
    fireEvent.click(screen.getByTestId('stage-turn-tag'));
    expect(onSelect).not.toHaveBeenCalled();
    expect(screen.getByTestId('stage-turn-detail').textContent).toContain('Turned Stage 2 on 2026-12-15, from Stage 1.');
    fireEvent.click(screen.getByTestId('stage-turn-detail'));
    expect(onSelect).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('stage-turn-tag'));
    expect(screen.queryByTestId('stage-turn-detail')).toBeNull();
    expect(onSelect).not.toHaveBeenCalled();
  });
});
