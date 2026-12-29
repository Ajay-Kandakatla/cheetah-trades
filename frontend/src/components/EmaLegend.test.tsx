/* EmaLegend — names, values, switches and plain notes (2026-12-28, spec ema-overlay rev 2 §4 A). jsdom has no layout, so
 * the phone rules are read from the stylesheet. NEGATIVES: no value while off or short; no word about direction. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { EmaLegend } from './EmaLegend';
import { EMA_TRIO } from '../lib/emaTrio';
import type { EmaState } from '../lib/emaOverlay';

const st = (period: 9 | 21 | 50, state: EmaState['state'], last: number | null, have = 60): EmaState => ({ period, state, have, last });
const DRAWN = [st(9, 'drawn', 612.4), st(21, 'drawn', 0.4567), st(50, 'drawn', 11.02)];
const chips = () => screen.getAllByRole('button');

describe('EmaLegend', () => {
  it('each chip = frame + line + last value, in the line\'s colour, inside one named group', () => {
    render(<EmaLegend rows={[{ frame: 'Daily', states: DRAWN, served: false }]} onToggle={() => {}} tail="closed sessions" testId="ema-legend-QQQ" />);
    expect(screen.getByRole('group', { name: 'EMA lines' })).toBe(screen.getByTestId('ema-legend-QQQ'));
    expect(chips().map((c) => c.textContent)).toEqual(['Daily EMA 9 612.40', 'Daily EMA 21 0.457', 'Daily EMA 50 11.02']);
    expect(chips().map((c) => c.getAttribute('data-tone'))).toEqual(EMA_TRIO.map((s) => s.tone));
    expect(new Set(chips().map((c) => (c.querySelector('.ema-sw') as HTMLElement).style.color)).size).toBe(3);
    expect(chips()[2].title).toBe("EMA 50: exponential average of this chart's own closes. A drawing, not a signal.");
    expect(screen.getByText('closed sessions')).toBeTruthy();
    expect(document.querySelector('.ema-note')).toBeNull();
  });
  it('a line that starts mid-chart says when in the hover title only; NEGATIVE: the chip text is unchanged', () => {
    render(<EmaLegend rows={[{ frame: '5-min', states: [DRAWN[0], DRAWN[1], { ...DRAWN[2], from: '11:05' }], served: true }]} onToggle={() => {}} />);
    expect(chips()[2].title).toBe("EMA 50: exponential average of this chart's own closes. A drawing, not a signal. Starts 11:05.");
    expect(chips()[2].textContent).toBe('5-min EMA 50 11.02');
    expect(chips()[0].title).not.toContain('Starts');
    expect(document.querySelector('.ema-note')).toBeNull();
  });
  it('one row of chips per frame, never merged', () => {
    render(<EmaLegend rows={[{ frame: '5-min', states: DRAWN, served: true }, { frame: 'Daily', states: DRAWN, served: true }]} onToggle={() => {}} />);
    expect(chips()).toHaveLength(6);
    expect(chips()[2].textContent).toBe('5-min EMA 50 11.02');
    expect(chips()[5].textContent).toBe('Daily EMA 50 11.02');
  });
  it('off / short print no value; aria-pressed says on or off; the notes are the plain sentences', () => {
    render(<EmaLegend rows={[{ frame: '5-min', served: true, states: [st(9, 'scale', 8.12), st(21, 'off', null), st(50, 'short', null)] }]} onToggle={() => {}} />);
    expect(chips().map((c) => [c.textContent, c.getAttribute('aria-pressed'), c.getAttribute('data-state')])).toEqual([
      ['5-min EMA 9 8.12', 'true', 'scale'], ['5-min EMA 21', 'false', 'off'], ['5-min EMA 50', 'true', 'short'],
    ]);
    expect([...document.querySelectorAll('.ema-note')].map((n) => n.textContent)).toEqual([
      "5-min EMA 9 (8.12) is outside this chart's price range", '5-min EMA 50: not enough history stored for this chart',
    ]);
  });
  it('a tap reports its period; Enter / Space come with a real, focusable <button type="button">', () => {
    const onToggle = vi.fn();
    render(<EmaLegend rows={[{ frame: 'Daily', states: DRAWN, served: false }]} onToggle={onToggle} />);
    for (const c of chips()) {
      expect(c.tagName).toBe('BUTTON');
      expect(c.getAttribute('type')).toBe('button');
      c.focus();
      expect(document.activeElement).toBe(c);
      fireEvent.click(c);
    }
    expect(onToggle.mock.calls).toEqual([[9], [21], [50]]);
  });
  it('NEGATIVE: no rows → nothing; no word about slope, order or strength anywhere', () => {
    const { container, rerender } = render(<EmaLegend rows={[]} onToggle={() => {}} />);
    expect(container.firstChild).toBeNull();
    rerender(<EmaLegend rows={[{ frame: 'Daily', states: [st(9, 'drawn', 1), st(21, 'scale', 2), st(50, 'short', null, 34)], served: false }]} onToggle={() => {}} />);
    expect(within(container).getByText('Daily EMA 50: needs 50 bars, this chart has 34')).toBeTruthy();
    expect(container.innerHTML).not.toMatch(/slope|rising|falling|cluster|compress|squeeze|align|bull|bear|strong|weak|trend/i);
  });
});

describe('emaLegend.css', () => {
  const css = async (): Promise<string> => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));   // eslint-disable-line @typescript-eslint/no-explicit-any
    const cwd = (globalThis as any).process.cwd();   // eslint-disable-line @typescript-eslint/no-explicit-any
    return (mod.default || mod).readFileSync(`${cwd}/src/styles/emaLegend.css`, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
  };
  const rule = (text: string, sel: string) => text.match(new RegExp(`(?:^|[}{])\\s*${sel.replace(/[.-]/g, '\\$&')} \\{([^}]*)\\}`))?.[1] ?? '';
  it('wraps; at 640 px a chip is 40 × 40 and an overlaid legend leaves the candles', async () => {
    const all = await css();
    const at = all.indexOf('@media (max-width: 640px)');
    const wide = all.slice(0, at); const phone = all.slice(at);
    expect(rule(wide, '.ema-legend')).toMatch(/flex-wrap: wrap/);
    expect(rule(wide, '.ema-legend')).toMatch(/min-width: 0/);
    expect(rule(phone, '.ema-chip')).toMatch(/min-width: 40px/);
    expect(rule(phone, '.ema-chip')).toMatch(/min-height: 40px/);
    expect(rule(wide, '.ema-legend--over')).toMatch(/position: absolute/);
    expect(rule(wide, '.ema-legend--over')).toMatch(/pointer-events: none/);
    expect(rule(phone, '.ema-legend--over')).toMatch(/position: static/);
    expect(rule(wide, '.ema-chip:focus-visible')).toMatch(/outline: 2px/);
  });
  it('NEGATIVE: no line colour is typed in it', async () => {
    const all = await css();
    for (const s of EMA_TRIO) expect(all.toLowerCase()).not.toContain(s.color.toLowerCase());
  });
});
