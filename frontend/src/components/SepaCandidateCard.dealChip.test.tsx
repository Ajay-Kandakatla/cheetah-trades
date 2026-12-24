/* 📐 SepaCandidateCard — the strict cards' cash-deal warning chip (spec sepa_short_term v2.1 §3, his answer 2026-12-24:
 * "keep them visible in strict 8/8 with a warning. Never silently rewrite the original template"). A warning only: the
 * card's own content is unchanged and the chip never calls onSelect. Negative cases marked N. Harness: newsChip. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SepaCandidateCard } from './SepaCandidateCard';

class NoopEventSource { close() {} addEventListener() {} removeEventListener() {} onmessage: unknown = null; onerror: unknown = null; }

beforeEach(() => {
  vi.stubGlobal('EventSource', NoopEventSource);
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => null, text: async () => '' } as unknown as Response)));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const ROW = { symbol: 'BRZE', name: 'Braze', score: 72, rating: 'B', last_close: 46.69, trend: { passed: 8, checks: {} },
  stage: { stage: 2, label: 'Stage 2', dist_200_pct: 10 } };
const PENDING = { chip: '⚠ Pending cash deal', status: 'confirmed_cash', url: 'https://www.sec.gov/Archives/edgar/data/1676238/000095010326015850/dp254600_8k.htm' };
const SUSPECT = { chip: 'Deal form on file, terms not confirmed', status: 'suspect', url: null };

function mount(dealChip?: typeof PENDING | typeof SUSPECT, onSelect = vi.fn()) {
  const r = render(<MemoryRouter><SepaCandidateCard row={ROW as any} dealChip={dealChip as any} onSelect={onSelect} /></MemoryRouter>);
  return { onSelect, container: r.container };
}

describe('⚠ cash-deal chip on the strict card', () => {
  it('a pending cash deal shows the served words on the symbol line, linked to the SEC filing', () => {
    mount(PENDING);
    const chip = screen.getByTestId('sst-deal-chip');
    expect(chip.textContent).toBe('⚠ Pending cash deal');
    expect(chip.getAttribute('data-status')).toBe('confirmed_cash');
    expect(chip.closest('.sepa-card__sym-line')).toBeTruthy();
    expect(chip.querySelector('a')!.getAttribute('href')).toBe(PENDING.url);
  });
  it('a suspect reads "Deal form on file, terms not confirmed", with no link', () => {
    mount(SUSPECT);
    const chip = screen.getByTestId('sst-deal-chip');
    expect(chip.textContent).toBe('Deal form on file, terms not confirmed');
    expect(chip.querySelector('a')).toBeNull();
  });
  it('N: no deal → no chip', () => {
    mount();
    expect(screen.queryByTestId('sst-deal-chip')).toBeNull();
  });
  it('N: the chip changes nothing else on the card', () => {
    const a = mount().container.textContent ?? '';
    cleanup();
    const b = (mount(PENDING).container.textContent ?? '').replace('⚠ Pending cash deal', '');
    expect(b).toBe(a);
  });
  it('N: a tap on the chip never opens the card', () => {
    const { onSelect } = mount(SUSPECT);
    fireEvent.click(screen.getByTestId('sst-deal-chip'));
    expect(onSelect).not.toHaveBeenCalled();
  });
});
