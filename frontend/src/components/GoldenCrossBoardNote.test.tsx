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
  reclaim: { label: 'Reclaiming 200 MA', default_on: false, prior_sessions: 4, hidden_text: 'not reclaiming the 200 MA',
             unknown_text: 'not enough history for the 200 MA reclaim (shown)' },
  hidden_fmt: '{hidden} of {total} drawn hidden', show_all_text: 'show all',
  as_of: '2026-12-18', built_at: '2026-12-20T21:00:00-05:00', ...over,
});
type Part = Pick<GcPartition<unknown>,
  'total' | 'hidden' | 'hiddenMacd' | 'hiddenReclaim' | 'hiddenAngle' | 'macdUnknown' | 'reclaimUnknown' | 'angleUnknown'>;
const part = (over: Partial<Part> = {}): Part =>
  ({ total: 7, hidden: 0, hiddenMacd: 0, hiddenReclaim: 0, hiddenAngle: 0, macdUnknown: 0, reclaimUnknown: 0,
     angleUnknown: 0, ...over });

const mount = (over: Partial<Parameters<typeof GoldenCrossBoardNote>[0]> = {}) => {
  const props = {
    board: board(), macdOnly: false, onMacdOnly: vi.fn(), reclaimOnly: false, onReclaimOnly: vi.fn(),
    minAngle: 0, onMinAngle: vi.fn(), onShowAll: vi.fn(), part: part(), ...over,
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
      reclaim: { label: '§Q', default_on: false, prior_sessions: 4, hidden_text: '§R', unknown_text: '§S' },
      hidden_fmt: '§H {hidden}/{total}', show_all_text: '§P',
    });
    const strip = (s: string) => s
      .replace(/§[A-Z]/g, '').replace(/[37]/g, '').replace(/[°·ⓘ/]/g, '');
    const cases = [
      { macdOnly: true, minAngle: 7, part: part({ total: 7, hidden: 3, hiddenMacd: 3, hiddenAngle: 7,
                                                   macdUnknown: 3, angleUnknown: 7 }) },
      { macdOnly: false, minAngle: 0, part: part({ total: 7, hidden: 3, macdUnknown: 3, angleUnknown: 7 }) },
      { macdOnly: true, reclaimOnly: true, minAngle: 7,
        part: part({ total: 7, hidden: 3, hiddenMacd: 3, hiddenReclaim: 7, hiddenAngle: 3, macdUnknown: 3,
                     reclaimUnknown: 7, angleUnknown: 7 }) },
    ];
    for (const c of cases) {
      const { container, unmount } = mount({ board: sentinel, ...c });
      const txt = container.textContent || '';
      expect(txt).toContain('§A');
      expect(txt).toContain('§Q');
      if ('reclaimOnly' in c && c.reclaimOnly) {
        for (const s of ['§R', '§S']) expect(txt).toContain(s);
      } else {
        for (const s of ['§R', '§S']) expect(txt).not.toContain(s);
      }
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
  /* 📈 Reclaiming 200 MA (Ajay 2026-12-21: "In the golder cross just give am filter that says reclaiming 200 MA").
   * Spec gc_reclaim rev 2 §3.4 / §4.2 N1-N9. */
  it('N1 the reclaim box: served label, between the MACD box and the slider, unticked by default; clicks call onReclaimOnly', () => {
    const { getByTestId, props, unmount } = mount();
    const box = getByTestId('cm-gc-reclaim') as HTMLInputElement;
    expect(box.type).toBe('checkbox');
    expect(box.closest('label')?.textContent).toBe('Reclaiming 200 MA');
    expect(box.checked).toBe(false);
    const all = Array.from(getByTestId('cm-gc-controls').querySelectorAll('input')).map((i) => i.getAttribute('data-testid'));
    expect(all).toEqual(['cm-gc-macd', 'cm-gc-reclaim', 'cm-gc-angle']);
    fireEvent.click(box);
    expect(props.onReclaimOnly).toHaveBeenCalledWith(true);
    expect(props.onMacdOnly).not.toHaveBeenCalled();
    unmount();
    const t = mount({ reclaimOnly: true });
    const box2 = t.getByTestId('cm-gc-reclaim') as HTMLInputElement;
    expect(box2.checked).toBe(true);
    fireEvent.click(box2);
    expect(t.props.onReclaimOnly).toHaveBeenCalledWith(false);
  });

  it('N2 NEG no served reclaim label → no reclaim box; the other two controls still drawn', () => {
    for (const reclaim of [undefined, {}, { label: '  ' }, { label: 5 as unknown as string }]) {
      const { queryByTestId, getByTestId, unmount } = mount({ board: board({ reclaim }) });
      expect(queryByTestId('cm-gc-reclaim')).toBeNull();
      expect(queryByTestId('cm-gc-macd')).not.toBeNull();
      expect(queryByTestId('cm-gc-angle')).not.toBeNull();
      expect(getByTestId('cm-gc-controls').children.length).toBe(2);
      unmount();
    }
  });

  it('N2b only the reclaim label served → the controls row still drawn with the one box', () => {
    const { getByTestId, queryByTestId } = mount({ board: board({ macd: {}, angle: {} }) });
    expect(getByTestId('cm-gc-controls').children.length).toBe(1);
    expect(queryByTestId('cm-gc-reclaim')).not.toBeNull();
  });

  it('N3 reclaim only, 0 hidden → the row exists with its clause', () => {
    const { getByTestId } = mount({ reclaimOnly: true });
    expect(getByTestId('cm-gc-hidden').textContent).toBe('0 of 7 drawn hidden · 0 not reclaiming the 200 MA · show all');
  });

  it('N4 all three on → the clauses in order MACD · reclaim · angle', () => {
    const { getByTestId } = mount({
      macdOnly: true, reclaimOnly: true, minAngle: 20,
      part: part({ hidden: 4, hiddenMacd: 2, hiddenReclaim: 1, hiddenAngle: 1 }),
    });
    expect(getByTestId('cm-gc-hidden').textContent).toBe(
      '4 of 7 drawn hidden · 2 MACD at or below zero · 1 not reclaiming the 200 MA · 1 angle under 20° · show all');
  });

  it('N5 the unknown clause only while ticked and > 0, after the MACD unknown and before the angle unknown', () => {
    const a = mount({ macdOnly: true, reclaimOnly: true, minAngle: 10,
      part: part({ macdUnknown: 2, reclaimUnknown: 3, angleUnknown: 4 }) });
    expect(a.getByTestId('cm-gc-hidden').textContent).toBe(
      '0 of 7 drawn hidden · 0 MACD at or below zero · 0 not reclaiming the 200 MA · 0 angle under 10° · show all'
      + ' · 2 not enough history for MACD (shown) · 3 not enough history for the 200 MA reclaim (shown) · 4 no angle read (shown)');
    a.unmount();
    const b = mount({ reclaimOnly: true, part: part({ reclaimUnknown: 0 }) });
    expect(b.getByTestId('cm-gc-hidden').textContent).not.toContain('200 MA reclaim');
    b.unmount();
    const c = mount({ macdOnly: true, reclaimOnly: false, part: part({ reclaimUnknown: 4, hiddenReclaim: 2 }) });
    const line = c.getByTestId('cm-gc-hidden').textContent || '';
    expect(line).toBe('0 of 7 drawn hidden · 0 MACD at or below zero · show all');
    expect(line).not.toMatch(/reclaim/i);
  });

  it('N5b NEG reclaim unticked and every other filter off → no count row at all', () => {
    const { queryByTestId } = mount({ part: part({ reclaimUnknown: 4 }) });
    expect(queryByTestId('cm-gc-hidden')).toBeNull();
  });

  it('N8 warming / error: the header only, no reclaim control', () => {
    for (const b of [{ state: 'warming', header: 'w' }, { state: 'error', header: 'e', reclaim: { label: 'R' } }]) {
      const { queryByTestId, unmount } = mount({ board: b as CmGoldenCrossBoard, reclaimOnly: true });
      expect(queryByTestId('cm-gc-reclaim')).toBeNull();
      expect(queryByTestId('cm-gc-controls')).toBeNull();
      expect(queryByTestId('cm-gc-hidden')).toBeNull();
      unmount();
    }
  });

  it('N9 the controls sit in the house .cm-controls row: the class, the three children in order, the CSS rule, no inline spacing', async () => {
    const { getByTestId } = mount();
    const row = getByTestId('cm-gc-controls');
    expect(row.classList.contains('cm-controls')).toBe(true);
    const kids = Array.from(row.children);
    expect(kids.length).toBe(3);
    expect(kids.map((k) => k.querySelector('input')?.getAttribute('data-testid')))
      .toEqual(['cm-gc-macd', 'cm-gc-reclaim', 'cm-gc-angle']);
    const css = await readSrc('src/styles.css');
    const rule = /\n\.cm-controls\s*\{([^}]*)\}/.exec(css);
    expect(rule).not.toBeNull();
    expect(rule![1]).toMatch(/display:\s*flex/);
    expect(rule![1]).toMatch(/flex-wrap:\s*wrap/);
    expect(rule![1]).toMatch(/\bgap:/);
    const src = await readSrc('src/components/GoldenCrossBoardNote.tsx');
    expect(src).toContain('className="cm-controls" data-testid="cm-gc-controls"');
    expect(src).not.toMatch(/import\s+['"][^'"]+\.css['"]/);
    const styles = [...src.matchAll(/style=\{\{([^}]*)\}\}/g)].map((m) => m[1]);
    for (const st of styles) expect(st).not.toMatch(/gap|margin/i);
  });
});

/* Read a repo file from the frontend root (the GajjalaBoard.legend.test precedent: node fs through a dynamic import). */
async function readSrc(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
