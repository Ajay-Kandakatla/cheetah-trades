/* SepaFilterBar — the 🆕 New Stage 2 chip (Ajay 2026-12-18). Pins: the chip
 * sits in the 📈 Trend & Stage group; a click sends `newStage2Only: true`
 * (and back to false); the "N filters on" badge counts it. Negatives: chip off
 * leaves the count where it was (undefined too — an older persisted object);
 * the bar mounts no second ℹ️ Rules pill for this chip (that pill lives in the
 * line under the bar). */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';

vi.mock('./RulesInfo', () => ({
  RulesInfo: ({ section }: { section: string }) => <span data-testid="rules-info-pill">{section}</span>,
}));

import { SepaFilterBar, type SepaFilters } from './SepaFilterBar';

const OPEN: SepaFilters = {
  rating: 'ALL', setup: 'ALL', decision: 'ALL', rsMin: 0, search: '', showAll: false,
  dmEligibleOnly: false, type: 'all', pioneerOnly: false, stage: 'ALL', moatMin: 0,
  hideDistributing: false, volX15Only: false, hideEarningsSoon: false, whalesAccumOnly: false,
  hedgeFundTopBuyer: false, potusFamilyOnly: false, usGovOnly: false, insiderClusterBuy: false,
  momentumLeaderOnly: false, bounceDemandOnly: false, weekly21SmaPass: false, atrPctMax: 0, adxMin: 0,
  sortBy: 'score',
};

function mount(filters: SepaFilters, onChange = vi.fn()) {
  render(<SepaFilterBar filters={filters} onChange={onChange} total={10} shown={5} />);
  return onChange;
}

/** The "N filters on" badge number, or 0 when the bar shows none. */
function badgeCount(): number {
  const m = (document.body.textContent || '').match(/(\d+)\s+filters?\s+on/);
  return m ? Number(m[1]) : 0;
}

describe('SepaFilterBar — 🆕 New Stage 2 chip', () => {
  afterEach(() => { vi.restoreAllMocks(); });

  it('renders inside the 📈 Trend & Stage group, after the stage chips', () => {
    mount(OPEN);
    const chip = screen.getByTestId('chip-new-stage2');
    expect(chip.textContent).toBe('🆕 New Stage 2');
    const group = chip.closest('.sepa-filterbar__cat-group')!;
    expect(group.querySelector('.sepa-filterbar__cat-label')!.textContent).toContain('Trend & Stage');
    const buttons = Array.from(group.querySelectorAll('button'));
    expect(buttons[buttons.length - 1]).toBe(chip);
    expect(buttons.some((b) => b.textContent === 'S2 Advance')).toBe(true);
  });

  it('a click calls onChange with newStage2Only true; on → off flips it back', () => {
    const onChange = mount(OPEN);
    fireEvent.click(screen.getByTestId('chip-new-stage2'));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toEqual({ ...OPEN, newStage2Only: true });
  });

  it('chip on: the chip is active and the badge counts it (one more than off)', () => {
    mount({ ...OPEN, newStage2Only: false });
    const off = badgeCount();
    document.body.innerHTML = '';
    const onChange = mount({ ...OPEN, newStage2Only: true });
    expect(screen.getByTestId('chip-new-stage2').className).toContain('is-active');
    expect(badgeCount()).toBe(off + 1);
    fireEvent.click(screen.getByTestId('chip-new-stage2'));
    expect(onChange.mock.calls[0][0].newStage2Only).toBe(false);
  });

  it('chip off or undefined leaves the badge count unchanged (negative)', () => {
    mount({ ...OPEN, newStage2Only: false });
    const off = badgeCount();
    document.body.innerHTML = '';
    mount(OPEN);
    expect(badgeCount()).toBe(off);
    expect(screen.getByTestId('chip-new-stage2').className).not.toContain('is-active');
  });

  it('the bar mounts no ℹ️ Rules pill for this chip (negative)', () => {
    mount({ ...OPEN, newStage2Only: true });
    const pills = screen.queryAllByTestId('rules-info-pill').map((p) => p.textContent);
    expect(pills).not.toContain('sepa_new_stage2');
    const group = screen.getByTestId('chip-new-stage2').closest('.sepa-filterbar__cat-group')!;
    expect(group.querySelector('[data-testid="rules-info-pill"]')).toBeNull();
  });

  it('the chip tooltip carries no typed rule number (negative)', () => {
    mount(OPEN);
    const title = screen.getByTestId('chip-new-stage2').getAttribute('title') || '';
    expect(title).toBe('Only names that are Stage 2 now and turned Stage 2 recently — from Stage 1, 3 or 4 — after a stretch out of Stage 2. Not a buy gate, not an alert. Turn it on: the line under the bar gives the two numbers and the full rule.');
    // the only digits are the stage names — no window, no sessions-out number
    expect(title.replace(/Stage 1, 3 or 4|Stage \d/g, '')).not.toMatch(/\d/);
    expect(title).not.toMatch(/session/i);
  });
});
