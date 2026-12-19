/* ⏭️ Next in line (2026-12-19, spec dmnext §4 fe) — the component over EVERY served-shape fixture.
 *
 * Ajay 2026-12-19, "for 2 Yes": the names ranked just below the 🏎️ Dual Momentum top 80, a separate fold, closed by
 * default, a FACT list. The fixtures are found by import.meta.glob, so the main session's live fixture
 * (`dm_next_in_line_live_*.json`) joins this file with no edit here.
 *
 * Positive: headline visible with the fold CLOSED; every served line, the limits and the sessions note printed verbatim
 * once; rows in served order with the four served texts; link href = served href; a no-href row is plain text.
 * NEGATIVES: absent (not empty-looking) for null / undefined / array / wrong kind / no headline / no lines / no rows /
 * rows not an array / every row invalid; junk rows dropped; no NaN / undefined / null / Infinity / [object Object] /
 * "bounce" in the HTML; a throwing localStorage still renders; source guard on the component and the lib.
 */
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import DualMomentumNextInLine from './DualMomentumNextInLine';
import { parseDmNext } from '../lib/dmNextInLine';

const MODS = import.meta.glob('./__fixtures__/dm_next_in_line_*.json', { eager: true }) as Record<string, any>;
const FIXTURES: Array<[string, any]> = Object.entries(MODS).map(([k, m]) => [k, m?.default ?? m]);
const HAND: any = FIXTURES.find(([k]) => k.endsWith('dm_next_in_line_2026_12_19.json'))![1];

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const mount = (block: unknown) =>
  render(<MemoryRouter><DualMomentumNextInLine block={block} /></MemoryRouter>);
const isValid = (r: any) => r && typeof r === 'object' && !Array.isArray(r)
  && ['symbol', 'rank_text', 'return_12m_text', 'sessions_text'].every((k) => typeof r[k] === 'string' && r[k].trim());
const count = (hay: string, needle: string) => hay.split(needle).length - 1;
/** In-memory store (the GrowthArrivalsStrip.test precedent): this runner has no usable window.localStorage. */
const memStore = (init: Record<string, string> = {}) => {
  const m = new Map(Object.entries(init));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(), key: () => null, length: 0, _m: m,
  };
};
const JUNK = ['NaN', 'undefined', 'null', 'Infinity', '[object Object]', 'bounce'];

/** The §4 `be` SOURCE GUARD figures — none may be typed in the component or the lib. */
const BANNED = ['14 in 100', '41%', '35%', '1.44', '3.90', '1.26', '1,972', '3,944', '6,427', '99.77', '0.21%',
  '49 of 80', '2022-07-08', '2017-01-03', '81–160'];

describe('⏭️ DualMomentumNextInLine — every fixture', () => {
  beforeEach(() => { vi.stubGlobal('localStorage', memStore()); });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

  it('finds the hand-written fixture (and any live one) by glob', () => {
    expect(FIXTURES.length).toBeGreaterThanOrEqual(1);
    expect(HAND.rows).toHaveLength(7);
  });

  describe.each(FIXTURES)('%s', (_name, fx) => {
    it('headline visible, fold CLOSED by default; lines, limits and sessions note verbatim once', () => {
      const { container } = mount(fx);
      const root = screen.getByTestId('cm-dm-next');
      expect(root.tagName).toBe('DETAILS');
      expect((root as HTMLDetailsElement).open).toBe(false);
      expect(root.querySelector('summary')!.textContent).toContain(fx.headline);
      const html = container.innerHTML;
      expect(count(container.textContent || '', fx.headline)).toBe(1);

      const lis = within(screen.getByTestId('cm-dm-next-lines')).getAllByRole('listitem', { hidden: true });
      expect(lis.map((l) => l.textContent)).toEqual(fx.lines);
      for (const l of fx.lines) expect(count(container.textContent || '', l)).toBe(1);
      expect(screen.getByTestId('cm-dm-next-limits').textContent).toBe(fx.limits);
      expect(count(container.textContent || '', fx.limits)).toBe(1);
      expect(screen.getByTestId('cm-dm-next-sessions-note').textContent).toBe(fx.sessions_note);
      expect(count(container.textContent || '', fx.sessions_note)).toBe(1);
      expect(html.length).toBeGreaterThan(0);
    });

    it('table: head from served columns; rows in served order with the four served texts; links = served href', () => {
      mount(fx);
      const table = screen.getByTestId('cm-dm-next-table');
      expect(table.className).toBe('cm-dm-next-table');
      expect(table.className).not.toContain('hs-table');
      const ths = Array.from(table.querySelectorAll('thead th')).map((t) => t.textContent);
      expect(ths).toEqual(fx.columns.map((c: any) => c.label));
      const served = fx.rows.filter(isValid);
      const trs = Array.from(table.querySelectorAll('tbody tr'));
      expect(trs.map((t) => t.getAttribute('data-testid'))).toEqual(served.map((r: any) => `cm-dm-next-row-${r.symbol}`));
      served.forEach((r: any, i: number) => {
        const tds = Array.from(trs[i].querySelectorAll('td'));
        expect(tds).toHaveLength(4);
        expect(tds[0].textContent).toBe(r.rank_text);
        expect(tds[2].textContent).toBe(r.return_12m_text);
        expect(tds[3].textContent).toBe(r.sessions_text);
        const a = tds[1].querySelector('a');
        if (typeof r.href === 'string' && r.href) {
          expect(a).not.toBeNull();
          expect(a!.getAttribute('href')).toBe(r.href);
          expect(a!.textContent).toBe(r.symbol);
        } else {
          expect(a).toBeNull();
          expect(tds[1].textContent!.startsWith(r.symbol)).toBe(true);
        }
      });
    });

    it('NEGATIVE: no NaN / undefined / null / Infinity / [object Object] / bounce in the HTML', () => {
      const { container } = mount(fx);
      for (const j of JUNK) expect(container.innerHTML).not.toContain(j);
    });
  });

  it('the hand fixture: a "0" row, a "—" row, an "N+" row and a no-href row all render as served', () => {
    mount(HAND);
    expect(screen.getByTestId('cm-dm-next-row-ZQXB').querySelectorAll('td')[3].textContent).toBe('0');
    expect(screen.getByTestId('cm-dm-next-row-ZQXC').querySelectorAll('td')[3].textContent).toBe('—');
    expect(screen.getByTestId('cm-dm-next-row-ZQXC').querySelectorAll('td')[2].textContent).toBe('—');
    expect(screen.getByTestId('cm-dm-next-row-ZQXD').querySelectorAll('td')[3].textContent).toBe('252+');
    const plain = screen.getByTestId('cm-dm-next-row-ZQXE').querySelectorAll('td')[1];
    expect(plain.querySelector('a')).toBeNull();
    expect(plain.textContent).toBe('ZQXE');
  });

  it('served order is kept, never re-sorted (a shuffled block renders shuffled)', () => {
    const b = clone(HAND);
    b.rows = [b.rows[3], b.rows[0], b.rows[6], b.rows[1]];
    mount(b);
    const ids = Array.from(document.querySelectorAll('[data-testid^="cm-dm-next-row-"]')).map((e) => e.getAttribute('data-testid'));
    expect(ids).toEqual(['cm-dm-next-row-ZQXD', 'cm-dm-next-row-ZQXA', 'cm-dm-next-row-ZQXG', 'cm-dm-next-row-ZQXB']);
  });

  it('fold: a click opens it and stores cm.study.open.dm-next-in-line', () => {
    const store = memStore();
    vi.stubGlobal('localStorage', store);
    mount(HAND);
    const root = screen.getByTestId('cm-dm-next') as HTMLDetailsElement;
    expect(root.open).toBe(false);
    expect(store._m.has('cm.study.open.dm-next-in-line')).toBe(false);
    root.open = true;
    fireEvent(root, new Event('toggle'));
    expect(store._m.get('cm.study.open.dm-next-in-line')).toBe('1');
    expect(screen.getByTestId('cm-dm-next').querySelector('.cm-study-more')!.textContent).toBe('less');
  });

  it('NEGATIVE: a throwing localStorage still renders the fold, closed', () => {
    vi.stubGlobal('localStorage', {
      getItem: () => { throw new Error('blocked'); },
      setItem: () => { throw new Error('blocked'); },
    });
    mount(HAND);
    const root = screen.getByTestId('cm-dm-next') as HTMLDetailsElement;
    expect(root.open).toBe(false);
    root.open = true;
    expect(() => fireEvent(root, new Event('toggle'))).not.toThrow();
    expect(screen.getByTestId('cm-dm-next-table')).toBeTruthy();
  });

  describe('NEGATIVE: absent, not empty-looking', () => {
    const cases: Array<[string, () => unknown]> = [
      ['null', () => null],
      ['undefined', () => undefined],
      ['an array', () => [clone(HAND)]],
      ['a string', () => 'dm_next_in_line'],
      ['wrong kind', () => ({ ...clone(HAND), kind: 'dm_next' })],
      ['no kind', () => { const b = clone(HAND); delete b.kind; return b; }],
      ['no headline', () => { const b = clone(HAND); delete b.headline; return b; }],
      ['blank headline', () => ({ ...clone(HAND), headline: '   ' })],
      ['lines: []', () => ({ ...clone(HAND), lines: [] })],
      ['lines all blank / non-string', () => ({ ...clone(HAND), lines: ['', 3, null] })],
      ['lines not an array', () => ({ ...clone(HAND), lines: 'one line' })],
      ['rows: []', () => ({ ...clone(HAND), rows: [] })],
      ['rows not an array', () => ({ ...clone(HAND), rows: { ZQXA: HAND.rows[0] } })],
      ['every row invalid', () => ({ ...clone(HAND), rows: [null, 7, { symbol: 'X' }, { ...HAND.rows[0], rank_text: '' }] })],
    ];
    it.each(cases)('%s → nothing rendered', (_n, make) => {
      const block = make();
      expect(parseDmNext(block)).toBeNull();
      const { container } = mount(block);
      expect(screen.queryByTestId('cm-dm-next')).toBeNull();
      expect(container.innerHTML).toBe('');
    });
  });

  it('NEGATIVE junk: invalid rows are dropped, the rest render in served order', () => {
    const b = clone(HAND);
    b.rows = [
      b.rows[0],
      null,
      { ...b.rows[1], symbol: '' },
      { ...b.rows[2], sessions_text: 5 },
      'ZQXQ',
      { ...b.rows[3], return_12m_text: undefined },
      b.rows[4],
      [b.rows[5]],
      b.rows[6],
    ];
    const { container } = mount(b);
    const ids = Array.from(container.querySelectorAll('tbody tr')).map((e) => e.getAttribute('data-testid'));
    expect(ids).toEqual(['cm-dm-next-row-ZQXA', 'cm-dm-next-row-ZQXE', 'cm-dm-next-row-ZQXG']);
    for (const j of JUNK) expect(container.innerHTML).not.toContain(j);
  });

  it('NEGATIVE junk: a row with a junk href / name renders plain text, no "undefined" or "null"', () => {
    const b = clone(HAND);
    b.rows = [{ ...b.rows[0], href: 42, name: null }, { ...b.rows[1], href: '', name: { x: 1 } }];
    const { container } = mount(b);
    expect(container.querySelectorAll('tbody a')).toHaveLength(0);
    expect(container.querySelectorAll('tbody tr')).toHaveLength(2);
    for (const j of JUNK) expect(container.innerHTML).not.toContain(j);
  });

  it('NEGATIVE: missing limits / sessions note → those paragraphs are absent, the rest renders', () => {
    const b = clone(HAND);
    delete b.limits;
    b.sessions_note = null;
    mount(b);
    expect(screen.getByTestId('cm-dm-next')).toBeTruthy();
    expect(screen.queryByTestId('cm-dm-next-limits')).toBeNull();
    expect(screen.queryByTestId('cm-dm-next-sessions-note')).toBeNull();
  });
});

/* tsc-safe source read (the BnfDipTab.test / OversoldTab.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('⏭️ SOURCE GUARD — the component and the lib compose nothing', () => {
  it.each([
    ['component', 'src/components/DualMomentumNextInLine.tsx'],
    ['lib', 'src/lib/dmNextInLine.ts'],
  ])('%s: no .sort(, no toFixed, no Math., no banned figure, no hs-table', async (_n, rel) => {
    const src = await readSource(rel);
    expect(src.length).toBeGreaterThan(100);
    expect(src).not.toContain('.sort(');
    expect(src).not.toContain('toFixed');
    expect(src).not.toContain('Math.');
    expect(src).not.toContain('toLocaleString');
    expect(src).not.toContain('hs-table');
    for (const f of BANNED) expect(src, f).not.toContain(f);
  });
  it('the component uses the house StudyNote fold, id dm-next-in-line, closed by default', async () => {
    const src = await readSource('src/components/DualMomentumNextInLine.tsx');
    expect(src).toContain('<StudyNote id="dm-next-in-line"');
    expect(src).toContain('defaultOpen={false}');
    expect(src).toContain("import '../styles/dmNextInLine.css';");
  });
});
