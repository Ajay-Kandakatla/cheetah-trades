import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import type { ReactElement } from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AnalystTargetChip } from './AnalystTargetChip';
import { _resetAnalystTargetsCache } from '../hooks/useAnalystTargets';

/* 🔭 AnalystTargetChip prints served strings only (2026-12-27, spec §3.6). Served text per state is the §3.1 chip table.
 * NEGATIVES: loading, failed, malformed and {} leave NOTHING, `lead` included. */

const T = 'Price: 12-24 close. Our copy: 12-25. Latest analyst action: 10-05.';
const b = (state: string, tone: string, text: string, compact: string) => ({ state, tone, text, compact, title: T, band: null, discount_pct: null, as_of: {} });
const ITEMS: Record<string, any> = {
  ONDS: b('ok', 'muted', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below', '🔭 Analyst: Bullish · 69.3% below'),
  UNV: b('unverified', 'warn', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below · ⚠ split unverified +1', '🔭 Analyst: Bullish · 69.3% below? ⚠'),
  SCALE: b('scale_unverified', 'warn', '🔭 Analyst: Bullish · PT $220.45 · price scale unverified', '🔭 Analyst: Bullish · scale ? ⚠'),
  OLD: b('ok', 'warn', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below · ⚠ old copy', '🔭 Analyst: Bullish · 69.3% below ⚠'),
  UNR: b('ok', 'muted', '🔭 rating ? · PT $9.00 · 74.0% below', '🔭 rating ? · 74.0% below'),
  SNDK: b('quarantined', 'warn', '🔭 Analyst: Bullish · PT $220.45 · split, basis unknown', '🔭 Analyst: Bullish · basis ? ⚠'),
  FAIL: b('fetch_failed', 'warn', '🔭 Analyst: Bullish · target copy failed 12-12', '🔭 Analyst: Bullish · copy failed'),
  NOPT: b('no_target', 'muted', '🔭 Analyst: Bullish · no target', '🔭 Analyst: Bullish · no target'),
  NOCP: b('no_copy', 'muted', '🔭 Analyst: Bullish · target not copied', '🔭 Analyst: Bullish · not copied'),
  NOPX: b('no_price', 'muted', '🔭 Analyst: Bullish · PT $9.00 · no price', '🔭 Analyst: Bullish · no price'),
  NONE: b('no_data', 'muted', '🔭 Analyst: no data on file', '🔭 Analyst: no data on file'),
};

const serve = (body: unknown = { items: ITEMS }, ok = true) => {
  const f = vi.fn(async () => ({ ok, status: ok ? 200 : 503, json: async () => body }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  return f;
};
const wrap = (el: ReactElement) => render(<MemoryRouter>{el}</MemoryRouter>);
async function settle() {
  await act(async () => { await vi.advanceTimersByTimeAsync(100); });
  await act(async () => { await Promise.resolve(); await Promise.resolve(); });
}

describe('AnalystTargetChip', () => {
  beforeEach(() => { vi.useFakeTimers(); _resetAnalystTargetsCache(); });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  it.each(Object.keys(ITEMS))('%s: prints the served text, and the served short form when compact', async (sym) => {
    serve();
    wrap(<><AnalystTargetChip symbol={sym} /><AnalystTargetChip symbol={sym} compact /></>);
    await settle();
    const [full, short] = screen.getAllByTestId('at-chip');
    expect(full.textContent).toBe(ITEMS[sym].text);
    expect(full.getAttribute('title')).toBe(T);
    expect(short.textContent).toBe(ITEMS[sym].compact);
    for (const el of [full, short]) {
      expect(el.getAttribute('data-at-state')).toBe(ITEMS[sym].state);
      expect(el.className).toBe(`cm-badge at-chip at-chip--${ITEMS[sym].tone}`);
    }
  });

  it('compact: the hover and the screen-reader label both start with the full text', async () => {
    serve();
    wrap(<AnalystTargetChip symbol="UNV" compact />);
    await settle();
    const el = screen.getByRole('note', { name: /^🔭 Analyst: Bullish · PT \$16\.68 · 69\.3% below · ⚠ split unverified \+1/ });
    expect(el.getAttribute('title')!.startsWith(ITEMS.UNV.text)).toBe(true);
    expect(el.getAttribute('aria-label')).toBe(el.getAttribute('title'));
    expect(el.getAttribute('title')).toContain(T);
  });

  it('carries the class it is given', async () => {
    serve();
    wrap(<AnalystTargetChip symbol="ONDS" className="at-chip--cell" compact />);
    await settle();
    expect(screen.getByTestId('at-chip').className).toBe('at-chip--cell at-chip at-chip--muted');
  });

  it('lead puts one space before the chip; without it none', async () => {
    serve();
    const a = wrap(<AnalystTargetChip symbol="ONDS" lead />);
    const c = wrap(<AnalystTargetChip symbol="ONDS" />);
    await settle();
    expect(a.container.textContent).toBe(` ${ITEMS.ONDS.text}`);
    expect(c.container.textContent).toBe(ITEMS.ONDS.text);
  });

  it('link: opens the Analysis tab, is focusable, is named by the full text, and keeps the click from the row', async () => {
    serve();
    const row = vi.fn();
    wrap(<div onClick={row}><AnalystTargetChip symbol="onds" compact link /></div>);
    await settle();
    const a = screen.getByRole('link', { name: /^🔭 Analyst: Bullish · PT \$16\.68/ });
    expect(a.getAttribute('href')).toBe('/sepa/ONDS?tab=analysis');
    a.focus();
    expect(document.activeElement).toBe(a);
    fireEvent.click(a);
    fireEvent.click(screen.getByTestId('at-chip'));
    expect(row).not.toHaveBeenCalled();
    expect(screen.queryAllByRole('button')).toHaveLength(0);
  });

  it('NEGATIVE: without link there is no anchor and the click reaches the row; no Router needed', async () => {
    serve();
    const row = vi.fn();
    render(<div onClick={row}><AnalystTargetChip symbol="ONDS" /></div>);
    await settle();
    expect(screen.queryByRole('link')).toBeNull();
    fireEvent.click(screen.getByTestId('at-chip'));
    expect(row).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: loading leaves nothing, not even the lead space', () => {
    serve();
    const { container } = wrap(<AnalystTargetChip symbol="ONDS" lead link compact />);
    expect(container.innerHTML).toBe('');
  });

  it.each<[string, unknown, boolean]>([
    ['HTTP 503', { items: ITEMS }, false], ['{}', {}, true], ['a list', [], true], ['null', null, true],
    ['a malformed block', { items: { ONDS: { state: 'ok', text: '', compact: 'x', title: '' } } }, true],
    ['the name missing', { items: {} }, true],
  ])('NEGATIVE: %s → an empty container', async (_n, body, ok) => {
    const f = serve(body, ok);
    const { container } = wrap(<><AnalystTargetChip symbol="ONDS" lead /><AnalystTargetChip symbol="ONDS" lead compact link /></>);
    await settle();
    expect(f).toHaveBeenCalledTimes(1);
    expect(container.innerHTML).toBe('');
  });
});
