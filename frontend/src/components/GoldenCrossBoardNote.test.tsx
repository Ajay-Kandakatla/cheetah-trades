import { describe, it, expect, vi } from 'vitest';
import { fireEvent, render } from '@testing-library/react';
import GoldenCrossBoardNote from './GoldenCrossBoardNote';
import type { CmGoldenCrossBoard, GcPartition } from '../lib/goldenCross';

/* 📈 Golden Cross note (Ajay 2026-12-20: "Show all, I pick" · "May be worth
 * showing MAC D to be over the zero line? to find the right uptrends?").
 * Spec §3.5 / §4 fe-lib. The note prints SERVED words only; the fixtures below
 * stand in for the served block — they are test data, not FE copy. */

const HEADER = '4 fresh 50-over-200 crosses · closes through 2026-12-18';
const INFO = ['line one', 'line two', 'line three', 'line four', 'line five', 'line six'];
const board = (over: Partial<CmGoldenCrossBoard> = {}): CmGoldenCrossBoard => ({
  state: 'ready', header: HEADER, info: INFO,
  macd: { label: 'MACD above zero', default_on: false, hidden_text: 'MACD at or below zero',
          unknown_text: 'not enough history for MACD (shown)', fast: 12, slow: 26, signal: 9 },
  angle: { label: 'min angle', min_deg: 0, max_deg: 90, default_deg: 0, hidden_fmt: 'angle under {deg}°',
           unknown_text: 'no angle read (shown)', all_text: 'all' },
  hidden_fmt: '{hidden} of {total} drawn hidden', show_all_text: 'show all',
  as_of: '2026-12-18', built_at: '2026-12-20T21:00:00-05:00', ...over,
});
type Part = Pick<GcPartition<unknown>, 'total' | 'hidden' | 'hiddenMacd' | 'hiddenAngle' | 'macdUnknown' | 'angleUnknown'>;
const part = (over: Partial<Part> = {}): Part =>
  ({ total: 7, hidden: 0, hiddenMacd: 0, hiddenAngle: 0, macdUnknown: 0, angleUnknown: 0, ...over });

const mount = (over: Partial<Parameters<typeof GoldenCrossBoardNote>[0]> = {}) => {
  const props = {
    board: board(), macdOnly: false, onMacdOnly: vi.fn(), minAngle: 0, onMinAngle: vi.fn(),
    onShowAll: vi.fn(), part: part(), ...over,
  };
  return { ...render(<GoldenCrossBoardNote {...props} />), props };
};

describe('GoldenCrossBoardNote', () => {
  it('ready: the served header verbatim, controls, closed ⓘ fold', () => {
    const { getByTestId } = mount();
    expect(getByTestId('cm-gc-header').textContent).toBe(HEADER);
    expect(getByTestId('cm-gc-header').getAttribute('role')).toBeNull();
    expect(getByTestId('cm-gc-board').getAttribute('data-state')).toBe('ready');
    expect(getByTestId('cm-gc-controls').textContent).toContain('MACD above zero');
    expect(getByTestId('cm-gc-controls').textContent).toContain('min angle');
    expect(getByTestId('cm-gc-angle-value').textContent).toBe('all');
  });

  it.each([
    ['null', null], ['undefined', undefined], ['array', [] as unknown], ['string', 'x' as unknown],
    ['header-less', { state: 'ready', info: INFO }], ['blank header', { state: 'ready', header: '   ' }],
    ['numeric header', { state: 'ready', header: 5 }],
  ])('NEG: %s block renders nothing', (_n, b) => {
    const { container } = mount({ board: b as CmGoldenCrossBoard });
    expect(container.innerHTML).toBe('');
  });

  it('warming: the header only, role="status", no controls', () => {
    const { getByTestId, queryByTestId } = mount({
      board: { state: 'warming', header: 'Reading the daily closes…' }, macdOnly: true, minAngle: 20,
    });
    expect(getByTestId('cm-gc-header').textContent).toBe('Reading the daily closes…');
    expect(getByTestId('cm-gc-header').getAttribute('role')).toBe('status');
    expect(queryByTestId('cm-gc-controls')).toBeNull();
    expect(queryByTestId('cm-gc-hidden')).toBeNull();
    expect(queryByTestId('cm-gc-info')).toBeNull();
  });

  it('error: the header only, no role', () => {
    const { getByTestId, queryByTestId } = mount({ board: { state: 'error', header: 'failed', info: INFO } });
    expect(getByTestId('cm-gc-header').getAttribute('role')).toBeNull();
    expect(queryByTestId('cm-gc-controls')).toBeNull();
    expect(queryByTestId('cm-gc-info')).toBeNull();
  });

  it('checkbox reflects macdOnly; a click from the default calls onMacdOnly(true)', () => {
    const { getByTestId, props } = mount();
    const box = getByTestId('cm-gc-macd') as HTMLInputElement;
    expect(box.checked).toBe(false);
    fireEvent.click(box);
    expect(props.onMacdOnly).toHaveBeenCalledWith(true);
  });

  it('checked state → a click calls onMacdOnly(false)', () => {
    const { getByTestId, props } = mount({ macdOnly: true });
    const box = getByTestId('cm-gc-macd') as HTMLInputElement;
    expect(box.checked).toBe(true);
    fireEvent.click(box);
    expect(props.onMacdOnly).toHaveBeenCalledWith(false);
  });

  it('slider reflects minAngle and its range; a change calls onMinAngle(n)', () => {
    const { getByTestId, props } = mount({ minAngle: 20 });
    const sl = getByTestId('cm-gc-angle') as HTMLInputElement;
    expect(sl.value).toBe('20');
    expect(sl.min).toBe('0');
    expect(sl.max).toBe('90');
    expect(sl.step).toBe('1');
    expect(getByTestId('cm-gc-angle-value').textContent).toBe('20°');
    fireEvent.change(sl, { target: { value: '35' } });
    expect(props.onMinAngle).toHaveBeenCalledWith(35);
  });

  it('NEG: both filters off → NO count row, even with unknowns', () => {
    const { queryByTestId } = mount({ part: part({ macdUnknown: 2, angleUnknown: 1 }) });
    expect(queryByTestId('cm-gc-hidden')).toBeNull();
    expect(queryByTestId('cm-gc-show-all')).toBeNull();
  });

  it('a filter on → the row is present even at 0 hidden, served hidden_fmt filled', () => {
    const { getByTestId } = mount({ macdOnly: true });
    expect(getByTestId('cm-gc-hidden').textContent).toBe(
      '0 of 7 drawn hidden · 0 MACD at or below zero · show all');
  });

  it('MACD + angle on, with hides', () => {
    const { getByTestId } = mount({
      macdOnly: true, minAngle: 20, part: part({ hidden: 3, hiddenMacd: 2, hiddenAngle: 1 }),
    });
    expect(getByTestId('cm-gc-hidden').textContent).toBe(
      '3 of 7 drawn hidden · 2 MACD at or below zero · 1 angle under 20° · show all');
  });

  it('angle only: no MACD clause', () => {
    const { getByTestId } = mount({ minAngle: 20, part: part({ hidden: 1, hiddenAngle: 1 }) });
    expect(getByTestId('cm-gc-hidden').textContent).toBe('1 of 7 drawn hidden · 1 angle under 20° · show all');
  });

  it('unknown clauses only when > 0; angle unknowns only while the angle filter is on', () => {
    const a = mount({ macdOnly: true, part: part({ macdUnknown: 2, angleUnknown: 4 }) });
    expect(a.getByTestId('cm-gc-hidden').textContent).toBe(
      '0 of 7 drawn hidden · 0 MACD at or below zero · show all · 2 not enough history for MACD (shown)');
    a.unmount();
    const b = mount({ minAngle: 10, part: part({ angleUnknown: 4 }) });
    expect(b.getByTestId('cm-gc-hidden').textContent).toBe(
      '0 of 7 drawn hidden · 0 angle under 10° · show all · 4 no angle read (shown)');
    b.unmount();
    const c = mount({ minAngle: 10, part: part() });
    expect(c.getByTestId('cm-gc-hidden').textContent).not.toContain('no angle read');
    expect(c.getByTestId('cm-gc-hidden').textContent).not.toContain('not enough history');
  });

  it('"show all" calls onShowAll', () => {
    const { getByTestId, props } = mount({ macdOnly: true });
    fireEvent.click(getByTestId('cm-gc-show-all'));
    expect(props.onShowAll).toHaveBeenCalledTimes(1);
  });

  it('ⓘ fold is closed by default and holds every info line', () => {
    const { getByTestId } = mount();
    const d = getByTestId('cm-gc-info') as HTMLDetailsElement;
    expect(d.open).toBe(false);
    expect(d.querySelector('summary')?.textContent).toBe('ⓘ');
    const lines = Array.from(d.querySelectorAll('p')).map((p) => p.textContent);
    expect(lines).toEqual(INFO);
  });

  it('NEG: junk info lines are dropped; no info → no fold', () => {
    const a = mount({ board: board({ info: ['ok', '', 5 as unknown as string, '  '] }) });
    expect(Array.from(a.getByTestId('cm-gc-info').querySelectorAll('p')).map((p) => p.textContent)).toEqual(['ok']);
    a.unmount();
    const b = mount({ board: board({ info: undefined }) });
    expect(b.queryByTestId('cm-gc-info')).toBeNull();
  });

  it('NEG: a filter on but no partition → no count row (nothing to count)', () => {
    const { queryByTestId } = mount({ macdOnly: true, part: null });
    expect(queryByTestId('cm-gc-hidden')).toBeNull();
  });

  it('NEG: a control whose label is not served is not drawn', () => {
    const { queryByTestId } = mount({ board: board({ macd: {}, angle: { label: 'min angle' } }) });
    expect(queryByTestId('cm-gc-macd')).toBeNull();
    expect(queryByTestId('cm-gc-angle')).not.toBeNull();
  });

  it('the FE types no word and no method number — every served string a sentinel', () => {
    const sentinel = board({
      header: '§A', info: ['§B', '§C', '§D', '§E', '§F', '§G'],
      macd: { label: '§I', default_on: false, hidden_text: '§J', unknown_text: '§K', fast: 12, slow: 26, signal: 9 },
      angle: { label: '§L', min_deg: 0, max_deg: 90, default_deg: 0, hidden_fmt: '§M {deg}',
               unknown_text: '§N', all_text: '§O' },
      hidden_fmt: '§H {hidden}/{total}', show_all_text: '§P',
    });
    const strip = (s: string) => s
      .replace(/§[A-Z]/g, '').replace(/[37]/g, '').replace(/[°·ⓘ/]/g, '');
    const cases = [
      { macdOnly: true, minAngle: 7, part: part({ total: 7, hidden: 3, hiddenMacd: 3, hiddenAngle: 7,
                                                   macdUnknown: 3, angleUnknown: 7 }) },
      { macdOnly: false, minAngle: 0, part: part({ total: 7, hidden: 3, macdUnknown: 3, angleUnknown: 7 }) },
    ];
    for (const c of cases) {
      const { container, unmount } = mount({ board: sentinel, ...c });
      const txt = container.textContent || '';
      expect(txt).toContain('§A');
      if (c.macdOnly) {
        for (const s of ['§B', '§G', '§H 3/7', '§I', '§J', '§K', '§L', '§M 7', '§N', '§P']) expect(txt).toContain(s);
        expect(txt).not.toContain('§O');
      } else {
        expect(txt).toContain('§O');
        expect(txt).not.toContain('§H');
      }
      expect(strip(txt)).not.toMatch(/[\p{L}\p{N}]/u);
      unmount();
    }
    const w = mount({ board: { state: 'warming', header: '§W' } });
    expect(strip(w.container.textContent || '')).not.toMatch(/[\p{L}\p{N}]/u);
  });
});
