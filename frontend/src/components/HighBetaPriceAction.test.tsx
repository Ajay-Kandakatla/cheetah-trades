/* 🎢 High Beta strong / weak views (2026-12-26). The fixture is the server's own block over INVENTED rows, pinned equal by
 * backend/tests/test_high_beta_price_action.py. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import FX from './__fixtures__/high_beta_price_action_on_2026_12_26.json';
import HB_FIXTURE from './__fixtures__/high_beta_board_2026_10_14.json';
import HighBetaPriceAction from './HighBetaPriceAction';
import HighBetaBoardNote from './HighBetaBoardNote';
import { hbActionBlock, hbActionShown } from '../lib/highBeta';
import type { CmHighBetaBoard, CmHighBetaRow, HbActionView, HbPriceActionBlock, HbView } from '../lib/highBeta';

const block = FX as unknown as HbPriceActionBlock;
const draw = (b: HbPriceActionBlock, view: HbActionView) =>
  render(<MemoryRouter initialEntries={[`/chart-maps?tab=high_beta&hb_view=${view}`]}><HighBetaPriceAction block={b} view={view} /></MemoryRouter>);
const rowsShown = () => Array.from(document.querySelectorAll('[data-testid^="cm-hb-action-row-"]'))
  .map((el) => (el.getAttribute('data-testid') || '').replace('cm-hb-action-row-', ''));

describe('the strong / weak table', () => {
  it('prints the served label, order, note, dates and counts, in the served order', () => {
    draw(block, 'strong');
    expect(screen.getByRole('heading').textContent).toBe('Strong price action — watch only');
    expect(screen.getByTestId('cm-hb-action-order').textContent).toBe('strongest first');
    expect(screen.getByTestId('cm-hb-action-note').textContent)
      .toBe('Watch only. No validated entry or short edge. Borrow and intraday are not read.');
    expect(screen.getByTestId('cm-hb-action-dates').textContent).toContain('2026-12-24');
    expect(screen.getByTestId('cm-hb-action-coverage').textContent).toContain('5 High Beta names · 2 strong · 1 weak · 1 mixed · 1 unknown');
    expect(rowsShown()).toEqual(['ZZUP', 'ZZUQ']);
    expect(screen.queryByText('Borrow')).toBeNull();
  });

  it('weak: weakest first, the borrow cell says Not read', () => {
    draw(block, 'weak');
    expect(screen.getByRole('heading').textContent).toBe('Weak price action — watch only');
    expect(screen.getByTestId('cm-hb-action-order').textContent).toBe('weakest first');
    expect(rowsShown()).toEqual(['ZZDN']);
    expect(screen.getByTestId('cm-hb-action-borrow-ZZDN').textContent).toBe('Not read');
    expect(screen.getByTestId('cm-hb-action-intraday-ZZDN').textContent).toBe('Not read');
  });

  it('NEGATIVE: no entry, short or forecast wording in either view', () => {
    for (const v of ['strong', 'weak'] as const) {
      const { container, unmount } = draw(block, v);
      const t = (container.textContent || '').toLowerCase();
      expect(t, v).not.toMatch(/(short|long)\s+watch|before\s+short|break\W?down|re\W?test|b.unce|candidate|buy/);
      unmount();
    }
  });

  it('a ticker is a real link to its own page and carries this exact view back', () => {
    draw(block, 'weak');
    const a = screen.getByRole('link', { name: 'ZZDN' });
    const url = new URL(a.getAttribute('href') || '', 'https://x.test');
    expect(url.pathname).toBe('/sepa/ZZDN');
    expect(url.searchParams.get('from')).toBe('chart-maps');
    expect(url.searchParams.get('from_q')).toBe('tab=high_beta&hb_view=weak');
    expect(a.closest('button')).toBeNull();
  });

  it('NEGATIVE: an unavailable block lists no name even when rows ride along, and says which session was expected', () => {
    draw({ ...block, state: 'unavailable', reason: 'session_not_current', as_of_session: '2026-12-23', expected_session: '2026-12-24' }, 'strong');
    expect(screen.getByTestId('cm-hb-action-unavailable').textContent).toBe('Not shown: session not current (2026-12-24 expected).');
    expect(screen.getByTestId('cm-hb-action-dates').textContent).toContain('2026-12-23');
    expect(rowsShown()).toEqual([]);
    expect(screen.queryByTestId('cm-hb-action-coverage')).toBeNull();
  });

  it('NEGATIVE: a ready block with no match says so and draws no table', () => {
    draw({ ...block, weak: [], coverage: { ...block.coverage, weak: 0 } }, 'weak');
    expect(screen.getByTestId('cm-hb-action-empty').textContent).toBe('No name meets the weak rule.');
    expect(screen.queryByTestId('cm-hb-action-table')).toBeNull();
  });
});

describe('phone: the sticky symbol and the more-columns cue (the tab recipe)', () => {
  afterEach(() => vi.restoreAllMocks());
  it('the Symbol head and every symbol cell are hs-sym, number cells hs-num, inside the shared wrappers', () => {
    draw(block, 'strong');
    const table = screen.getByTestId('cm-hb-action-table');
    expect(table.className).toBe('hs-table cm-hb-table');
    expect(table.parentElement?.className).toBe('hs-scroll cm-hb-scroll');
    expect(table.parentElement?.parentElement?.className).toContain('hs-scrollwrap');
    const first = Array.from(table.querySelectorAll('tr')).map((tr) => tr.children[0].className);
    expect(first).toEqual(['hs-sym', 'hs-sym', 'hs-sym']);
    expect(screen.getByTestId('cm-hb-action-close-ZZUP').className).toBe('hs-num');
    // NEGATIVE: nothing off screen = no cue
    expect(screen.queryByTestId('cm-hb-action-more-cols')).toBeNull();
  });

  it('at 430 px the button counts and names the columns off to the right', () => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(430);
    vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockReturnValue(1300);
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(100);
    vi.spyOn(HTMLElement.prototype, 'offsetLeft', 'get').mockImplementation(function off(this: HTMLElement) {
      return 100 * Array.from(this.parentElement?.children ?? []).indexOf(this);
    });
    draw(block, 'weak');
    const b = screen.getByTestId('cm-hb-action-more-cols');
    expect(b.textContent).toBe('10 more columns →');
    expect(b.getAttribute('title')).toContain('Borrow');
    expect(screen.getByTestId('cm-hb-action-wrap').className).toContain('is-more-right');
    const by = vi.fn();
    (screen.getByTestId('cm-hb-action-table').parentElement as unknown as { scrollBy: unknown }).scrollBy = by;
    fireEvent.click(b);
    expect(by).toHaveBeenCalledWith({ left: 430 * 0.8, behavior: 'smooth' });
  });
});

describe('the board: off by default, and only the server decides', () => {
  const src = (HB_FIXTURE as unknown as { default: { high_beta_board: CmHighBetaBoard; rows: CmHighBetaRow[] } }).default;
  const html = (board: CmHighBetaBoard, view: HbView) => {
    const r = render(<MemoryRouter><HighBetaBoardNote board={board} rows={src.rows} sorts={[]} sort={null} onSort={() => {}}
                                                      view={view} onView={() => {}} onHeaderSort={() => {}} /></MemoryRouter>);
    const out = r.container.innerHTML;
    r.unmount();
    return out;
  };
  it('NEGATIVE: switch off (no key) — strong and weak draw exactly the Price page, with no extra button', () => {
    const price = html(src.high_beta_board, 'price');
    expect(price).toContain('cm-hb-table');
    expect(price).not.toContain('cm-hb-view-strong');
    expect(html(src.high_beta_board, 'strong')).toBe(price);
    expect(html(src.high_beta_board, 'weak')).toBe(price);
    for (const junk of [null, [], 'x', {}]) {
      expect(html({ ...src.high_beta_board, price_action: junk as never }, 'strong'), JSON.stringify(junk)).toBe(price);
    }
  });
  it('on: two served buttons; Price stays the same apart from them', () => {
    const on = { ...src.high_beta_board, price_action: block };
    const price = html(on, 'price');
    expect(price).toContain('cm-hb-view-strong');
    expect(price).toContain('cm-hb-view-weak');
    expect(price).toContain('data-testid="cm-hb-table"');
    const strong = html(on, 'strong');
    expect(strong).toContain('cm-hb-action-row-ZZUP');
    expect(strong).not.toContain('data-testid="cm-hb-table"');
  });
  it('a stale (refreshing) board with a ready block stays visible', () => {
    expect(html({ ...src.high_beta_board, stale: true, price_action: block }, 'weak')).toContain('cm-hb-action-row-ZZDN');
  });
  it('hbActionShown: only a served view', () => {
    const on = { ...src.high_beta_board, price_action: block };
    expect(hbActionShown(on, 'strong')).toBe('strong');
    expect(hbActionShown(on, 'price')).toBeNull();
    expect(hbActionShown(src.high_beta_board, 'strong')).toBeNull();
    expect(hbActionShown({ ...on, price_action: { ...block, views: [block.views[1]] } }, 'strong')).toBeNull();
    expect(hbActionBlock(null)).toBeNull();
  });
});
