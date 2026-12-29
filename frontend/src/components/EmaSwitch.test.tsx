/* EmaSwitch — the three switches for a board of small charts (2026-12-28, spec all-charts rev 2 §3.2). NEGATIVES: no number,
 * no note, no verdict word; a tap moves one line of its own scope only and stays after a reload. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { EmaSwitch } from './EmaSwitch';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import { emaOverlayStore } from '../lib/emaOverlay';

const memStore = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } };
};
beforeEach(() => { vi.stubGlobal('localStorage', memStore()); emaOverlayStore.resetForTests(); });
afterEach(() => { vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const Board = () => <EmaSwitch ctl={useEmaOverlay('sepa_card')} label="EMA lines on every card" />;
const chips = () => screen.getAllByRole('button');
const pressed = () => chips().map((c) => c.getAttribute('aria-pressed'));

describe('EmaSwitch', () => {
  it('a new browser: one named group, three real buttons, all on', () => {
    render(<Board />);
    expect(screen.getByRole('group', { name: 'EMA lines on every card' })).toBeTruthy();
    expect(chips().map((c) => c.textContent)).toEqual(['EMA 9', 'EMA 21', 'EMA 50']);
    expect(chips().every((c) => c.getAttribute('type') === 'button' && c.className === 'ema-chip')).toBe(true);
    expect(pressed()).toEqual(['true', 'true', 'true']);
  });
  it('a tap switches that line; NEGATIVE: it stays off after a reload and moves no other kind of chart', () => {
    const first = render(<Board />);
    fireEvent.click(chips()[2]);
    expect(pressed()).toEqual(['true', 'true', 'false']);
    expect(chips()[2].getAttribute('data-state')).toBe('off');
    first.unmount();
    emaOverlayStore.resetForTests();
    render(<Board />);
    expect(pressed()).toEqual(['true', 'true', 'false']);
    expect([...emaOverlayStore.get('gg')]).toEqual([9, 21, 50]);
  });
  it('NEGATIVE: no price, no note, and no word about direction', () => {
    const { container } = render(<Board />);
    expect(container.textContent).toBe('EMA 9EMA 21EMA 50');
    expect(container.querySelector('.ema-note')).toBeNull();
    expect(container.innerHTML).not.toMatch(/slope|rising|falling|cluster|compress|squeeze|bull|bear|strong|weak|trend/i);
  });
});
