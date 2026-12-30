/* ⓘ ExpandGuide (2026-12-29, spec shared-expand rev 2 §3.8, §6.2 B). The words must be TRUE: green / red is a candle
 * estimate, MACD is read by the Golden Cross filter, best bid / ask is never depth. NEGATIVES: closed at first; Escape
 * closes the guide alone; an armed tool's Escape leaves it open; no served title → no numbers. */
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GGRC_Z } from '../lib/ggRunChart';
import {
  EXPAND_GUIDE_BUTTON, EXPAND_GUIDE_HOUSE_TAIL, EXPAND_GUIDE_LINES, expandGuideLines, expandProfileLines,
} from '../lib/expandGuide';
import { ExpandGuide } from './ExpandGuide';

const btn = () => screen.getByTestId('expand-guide-btn');
const panel = () => screen.queryByTestId('expand-guide');
const esc = (at: Element | Document = document.body) => fireEvent.keyDown(at, { key: 'Escape' });
const cleanups: (() => void)[] = [];
const listen = (t: Window | Document, fn: (e: Event) => void, capture = false) => {
  t.addEventListener('keydown', fn, capture);
  cleanups.push(() => t.removeEventListener('keydown', fn, capture));
};
afterEach(() => { cleanups.splice(0).forEach((f) => f()); vi.unstubAllGlobals(); });

describe('the panel', () => {
  it('closed at first; the button opens all seven lines above ⤢ on <body>; the button closes it; nothing is asked', () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const { container } = render(<ExpandGuide />);
    expect(btn().textContent).toBe(EXPAND_GUIDE_BUTTON);
    expect(btn().getAttribute('aria-expanded')).toBe('false');
    expect(panel()).toBeNull();
    fireEvent.click(btn());
    expect(btn().getAttribute('aria-expanded')).toBe('true');
    expect(btn().getAttribute('aria-controls')).toBe(panel()!.id);
    expect(panel()!.parentElement).toBe(document.body);
    expect(container.contains(panel())).toBe(false);
    expect(panel()!.style.zIndex).toBe(String(GGRC_Z));
    expect(EXPAND_GUIDE_LINES).toHaveLength(7);
    for (const l of EXPAND_GUIDE_LINES) expect(screen.getByTestId(`expand-guide-${l.key}`).textContent).toBe(`${l.head} ${l.text}`);
    fireEvent.click(btn());
    expect(panel()).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('Escape closes the guide alone: neither ⤢ (document) nor the page (window) hears it; the next Escape goes through', () => {
    const onDoc = vi.fn(); const onWin = vi.fn();
    listen(document, onDoc); listen(window, onWin);
    render(<ExpandGuide />);
    fireEvent.click(btn());
    esc();
    expect(panel()).toBeNull();
    expect(onDoc).not.toHaveBeenCalled();
    expect(onWin).not.toHaveBeenCalled();
    esc();
    expect(onDoc).toHaveBeenCalledTimes(1);
    expect(onWin).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: an armed tool that took the same Escape keeps the guide open', () => {
    listen(document, (e) => { e.stopPropagation(); e.preventDefault(); }, true);
    render(<ExpandGuide />);
    fireEvent.click(btn());
    esc();
    expect(panel()).not.toBeNull();
  });

  it('NEGATIVE: another key does not close it; arrows typed inside never step ⤢', () => {
    const onDoc = vi.fn();
    listen(document, onDoc);
    render(<ExpandGuide />);
    fireEvent.click(btn());
    fireEvent.keyDown(panel()!, { key: 'ArrowLeft' });
    expect(panel()).not.toBeNull();
    expect(onDoc).not.toHaveBeenCalled();
  });

  it('a press outside closes it; NEGATIVE: a press or click inside does not, and never reaches the card around it', () => {
    const card = vi.fn();
    render(<div onClick={card}><ExpandGuide /></div>);
    fireEvent.click(btn());
    card.mockClear();
    fireEvent.pointerDown(panel()!);
    fireEvent.click(panel()!);
    expect(panel()).not.toBeNull();
    expect(card).not.toHaveBeenCalled();
    act(() => { document.body.dispatchEvent(new Event('pointerdown', { bubbles: true })); });
    expect(panel()).toBeNull();
  });

  it('focus inside goes back to the button on Escape', () => {
    render(<ExpandGuide />);
    fireEvent.click(btn());
    panel()!.focus();
    esc();
    expect(document.activeElement).toBe(btn());
  });

  it('unmounting while open removes the panel and its key listener', () => {
    const onDoc = vi.fn();
    listen(document, onDoc);
    const r = render(<ExpandGuide />);
    fireEvent.click(btn());
    r.unmount();
    expect(panel()).toBeNull();
    esc();
    expect(onDoc).toHaveBeenCalledTimes(1);
  });

  it("the drawn profile's served title sits under line 5, one line each; NEGATIVE: absent, empty or junk → no block", () => {
    const r = render(<ExpandGuide profileTitle={'served window\n\n served method '} />);
    fireEvent.click(btn());
    const box = screen.getByTestId('expand-guide-served');
    expect(Array.from(box.querySelectorAll('p')).map((p) => p.textContent)).toEqual(['served window', 'served method']);
    expect(screen.getByTestId('expand-guide-estimate').parentElement!.contains(box)).toBe(true);
    for (const t of [null, undefined, '', ' \n ', 5 as unknown as string]) {
      r.rerender(<ExpandGuide profileTitle={t} />);
      expect(screen.queryByTestId('expand-guide-served')).toBeNull();
    }
    expect(expandProfileLines({})).toEqual([]);
  });
});

describe('the words', () => {
  const line = (k: string, house = false) => { const l = expandGuideLines(house).find((x) => x.key === k)!; return `${l.head} ${l.text}`; };
  const all = EXPAND_GUIDE_LINES.map((l) => `${l.head} ${l.text}`).join('\n');

  it('green / red: an estimate from 1-minute bars, not real orders, not who traded', () => {
    expect(line('estimate')).toMatch(/estimate/);
    expect(line('estimate')).toContain('1-minute bar');
    expect(line('estimate')).toContain('not real buy and sell orders');
    expect(line('estimate')).toContain('does not show who traded or whether they were institutions');
  });
  it('EMA slope, stacked and compressed; MACD line, signal, bars and lag; volume at price, not time', () => {
    for (const w of ['Slope:', 'Stacked:', 'Compressed:', 'turn late']) expect(line('ema')).toContain(w);
    for (const w of ['EMA 12 minus EMA 26', 'Signal: 9-bar EMA', 'line minus signal', 'lags']) expect(line('macd')).toContain(w);
    expect(line('profile')).toContain('at each price, not when');
  });
  it('NEGATIVE: MACD never claims that nothing reads it — the Golden Cross filter is named', () => {
    expect(line('macd')).toContain('The Golden Cross tab has its own MACD filter');
    expect(all).not.toMatch(/no rule reads/i);
  });
  it('MACD: true on a chart that has it on already (opened from an alert) and on one that does not', () => {
    expect(line('macd')).toContain('If it is not on the chart, add it under ƒ Indicators.');
    expect(line('macd')).not.toMatch(/lags\. Add it/);
  });
  it('the book line never offers best bid / ask as depth', () => {
    expect(line('book')).toContain('Best bid and ask are never shown as depth.');
  });
  it('House chart: the MACD line says where the TV switch is; NEGATIVE: no other line changes, and TV has no such sentence', () => {
    expect(line('macd', true).endsWith(EXPAND_GUIDE_HOUSE_TAIL)).toBe(true);
    expect(line('macd')).not.toContain(EXPAND_GUIDE_HOUSE_TAIL);
    for (const l of EXPAND_GUIDE_LINES) if (l.key !== 'macd') expect(line(l.key, true)).toBe(line(l.key));
    render(<ExpandGuide house />);
    fireEvent.click(btn());
    expect(screen.getByTestId('expand-guide-macd').textContent).toContain(EXPAND_GUIDE_HOUSE_TAIL);
  });
  it('NEGATIVE: no typed percent, no email, no "bounce", no "edge", no advice', () => {
    expect(all).not.toMatch(/%|@|bounc|\bedges?\b|should (buy|sell)/i);
  });
});
