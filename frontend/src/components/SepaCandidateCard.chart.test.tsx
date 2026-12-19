import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

/* 📈 1-year chart slot on the SEPA card (Ajay 2026-12-18).
 *   1. `chart` on: the slot is the element right after header.sepa-card__head
 *      and before the buy-verdict chip;
 *   4. NEG: prop absent → no slot and no /chart-maps/card-charts request;
 *   7. a click inside the slot calls onSelect exactly once; the bell still
 *      does not call it (negative).
 * The slot itself (fetch, states, drawing) is the fe-chart package; it is
 * mocked here. Harness: SepaCandidateCard.stageTurn.test. */

vi.mock('./SepaCardChartSlot', () => ({
  SepaCardChartSlot: ({ row }: { row: { symbol: string } }) => (
    <div className="sepa-card-chart" data-testid={`sepa-card-chart-${row.symbol}`}>
      <svg data-testid="mock-chart-svg" />
    </div>
  ),
}));

import { SepaCandidateCard } from './SepaCandidateCard';

class NoopEventSource {
  close() {}
  addEventListener() {}
  removeEventListener() {}
  onmessage: unknown = null;
  onerror: unknown = null;
}

function stubFetch() {
  const f = vi.fn(async () =>
    ({ ok: true, json: async () => null, text: async () => '' }) as unknown as Response);
  vi.stubGlobal('EventSource', NoopEventSource);
  vi.stubGlobal('fetch', f);
  return f;
}

const VERDICT = {
  status: 'pass', label: 'Buyable', icon: '✅', tone: 'good',
  both_pass: true, buyable_now: true, sales_pending: false,
  minervini: { passed: true, buyable_now: true, stage: 2, reason: 'ok', cite: 'p.79' },
  bonde: { passed: true },
};

const ROW = (over: Record<string, unknown> = {}) => ({
  symbol: 'KO', name: 'Coca-Cola', score: 72, rating: 'B', last_close: 70,
  trend: { passed: 8, checks: {} },
  stage: { stage: 2, label: 'Stage 2', dist_200_pct: 10 },
  buy_verdict: VERDICT,
  ...over,
});

function mount(row: unknown, chart: boolean | undefined, onSelect = vi.fn()) {
  const f = stubFetch();
  render(
    <MemoryRouter>
      {chart === undefined
        ? <SepaCandidateCard row={row as any} onSelect={onSelect} />
        : <SepaCandidateCard row={row as any} chart={chart} onSelect={onSelect} />}
    </MemoryRouter>,
  );
  return { onSelect, fetch: f };
}

function cardChartCalls(f: ReturnType<typeof vi.fn>): number {
  return f.mock.calls.filter(c => String(c[0]).includes('/chart-maps/card-charts')).length;
}

describe('📈 chart slot on the SEPA card', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('chart on: the slot sits right after the header and before the verdict chip', () => {
    mount(ROW(), true);
    const slot = screen.getByTestId('sepa-card-chart-KO');
    const head = document.querySelector('header.sepa-card__head')!;
    expect(head).toBeTruthy();
    expect(head.nextElementSibling).toBe(slot);
    const verdict = document.querySelector('.buy-verdict-chip')!;
    expect(verdict).toBeTruthy();
    expect(slot.compareDocumentPosition(verdict) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(slot.nextElementSibling!.contains(verdict)).toBe(true);
    expect(slot.closest('article.sepa-card')).toBeTruthy();
  });

  it('chart on, no verdict on the row: the slot still sits right after the header', () => {
    mount(ROW({ buy_verdict: null }), true);
    const head = document.querySelector('header.sepa-card__head')!;
    expect(head.nextElementSibling).toBe(screen.getByTestId('sepa-card-chart-KO'));
  });

  it('prop absent (Kell / TopConfluence / CrossJunctions): no slot and no card-charts request (negative)', () => {
    const { fetch } = mount(ROW(), undefined);
    expect(screen.queryByTestId('sepa-card-chart-KO')).toBeNull();
    expect(document.querySelector('.sepa-card-chart')).toBeNull();
    expect(cardChartCalls(fetch)).toBe(0);
    const head = document.querySelector('header.sepa-card__head')!;
    expect(head.nextElementSibling!.contains(document.querySelector('.buy-verdict-chip'))).toBe(true);
  });

  it('chart={false}: no slot and no card-charts request (negative)', () => {
    const { fetch } = mount(ROW(), false);
    expect(document.querySelector('.sepa-card-chart')).toBeNull();
    expect(cardChartCalls(fetch)).toBe(0);
  });

  it('a click inside the slot calls onSelect exactly once', () => {
    const { onSelect } = mount(ROW(), true);
    fireEvent.click(screen.getByTestId('mock-chart-svg'));
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it('the bell still does not call onSelect with the slot on (negative)', () => {
    const { onSelect } = mount(ROW(), true);
    const bell = document.querySelector('.sepa-card__bell') as HTMLElement;
    expect(bell).toBeTruthy();
    fireEvent.click(bell);
    expect(onSelect).not.toHaveBeenCalled();
  });
});
