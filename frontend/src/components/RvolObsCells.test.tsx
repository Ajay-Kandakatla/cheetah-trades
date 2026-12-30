/* RvolObsCells — the four cells, the crossed line, the notes and the fold lines (spec_rvol §3.7, 2026-12-30). */
import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { RvolCells, RvolCrossedLine, RvolFoldLines, RvolHeadCells, RvolNote } from './RvolObsCells';
import { rvolBlock } from '../lib/rvolObs';
import { allBlock, bnfBlock } from './__fixtures__/rvolObsBoards';

afterEach(cleanup);
const block = () => rvolBlock(bnfBlock())!;
const cells = (symbol: string, raw: unknown = bnfBlock()) => render(
  <table><tbody><tr><RvolCells block={rvolBlock(raw)!} symbol={symbol} /></tr></tbody></table>);
/** What the eye reads: without the screen-reader copy. */
const seen = (el: Element) => {
  const c = el.cloneNode(true) as Element;
  c.querySelectorAll('.sr-only').forEach((x) => x.remove());
  return c.textContent;
};
const row = (c: HTMLElement) => [...c.querySelectorAll('td')].map(seen);

describe('RvolCells', () => {
  it('prints the four cells of the spec table', () => {
    expect(row(cells('AAA').container)).toEqual(['1.10× → 2.35× +1.25 · crossed 2× · as of 16:30, not final', '$15M',
      'volume on a down day, closed near the high', '7 of 20']);
    cleanup();
    expect(row(cells('BBB').container)).toEqual(['1.42× → 3.10× +1.68 · crossed 2×', '$3.2M',
      'volume on a down day, closed near the low', '20 of 20']);
    cleanup();
    expect(row(cells('DDD').container)).toEqual(['unavailable → 2.40× · 2× or more · as of 16:30, not final', '$90K',
      'unavailable', 'unavailable']);
    cleanup();
    expect(row(cells('EEE').container)).toEqual(['unavailable · bar saved 12-29 10:26', '—', 'unavailable', '3 of 20']);
  });

  it('the served hover is on the cell; an unavailable cell carries it for a screen reader too', () => {
    const e = cells('EEE').getByTestId('rvo-vol-EEE');
    expect(e.getAttribute('title')).toContain('saved at 10:26 ET, before the close');
    expect(e.querySelector('.sr-only')!.textContent).toContain('before the close');
    cleanup();
    expect(cells('AAA').getByTestId('rvo-vol-AAA').querySelector('.sr-only')).toBeNull();
  });

  it('amber on unavailable and not final only; no good / bad tone anywhere', () => {
    const { container } = cells('AAA');
    expect([...container.querySelectorAll('.rvo-warn')].map((x) => x.textContent)).toEqual(['as of 16:30, not final']);
    cleanup();
    expect(cells('BBB').container.querySelectorAll('.rvo-warn')).toHaveLength(0);
    cleanup();
    for (const s of ['AAA', 'BBB', 'CCC', 'DDD', 'EEE']) {
      const classes = [...cells(s).container.querySelectorAll('[class]')].map((x) => x.getAttribute('class')).join(' ');
      expect(classes).not.toMatch(/good|bad|pos|neg|hit|err/);
      cleanup();
    }
  });

  it('NEGATIVE: a name with no read is unavailable, never a zero or a hole', () => {
    const cs = row(cells('NONE').container);
    expect(cs).toEqual(['unavailable', '—', 'unavailable', 'unavailable']);
    cleanup();
    const raw = bnfBlock();
    raw.reads.AAA = { state: 'ok', rvol: null, prior_rvol: null, dollar_turnover: null, minute_text: null, context_text: null };
    expect(cells('AAA', raw).container.textContent).not.toMatch(/\b0\b|NaN|null|undefined/);
  });
});

describe('RvolHeadCells / lines', () => {
  it('four served headers, no sort', () => {
    const { container } = render(<table><thead><tr><RvolHeadCells block={block()} /></tr></thead></table>);
    expect([...container.querySelectorAll('th')].map((t) => t.textContent)).toEqual(
      ['Rel. volume 12-28 → 12-29', '$ traded 12-29', 'Volume context', 'Same-time base']);
    expect(container.querySelector('button, [aria-sort]')).toBeNull();
  });

  it('the crossed line: the served lead, each group, every name a keyboard-reachable ticker link', () => {
    const { container } = render(<MemoryRouter><RvolCrossedLine block={rvolBlock(allBlock('growth'))!}
      shown={['AAA', 'CCC']} fromLabel="x" /></MemoryRouter>);
    expect(container.textContent).toBe('Crossed 2× on the 12-29 close, not final — down day, closed near the high: AAA'
      + ' · up day, closed near the high: CCC');
    const links = [...container.querySelectorAll('a')];
    expect(links.map((a) => a.getAttribute('href')!.split('?')[0])).toEqual(['/sepa/AAA', '/sepa/CCC']);
    for (const a of links) { expect(a.getAttribute('tabindex')).not.toBe('-1'); expect(a.querySelector('a')).toBeNull(); }
  });

  it('NEGATIVE: no crossed name shown → no line', () => {
    const { container } = render(<MemoryRouter><RvolCrossedLine block={block()} section="signal" shown={['ZZZ']} fromLabel="x" /></MemoryRouter>);
    expect(container.innerHTML).toBe('');
  });

  it('the notes, the fault alone, the fold lines', () => {
    const r = render(<RvolNote block={block()} fault={null} />);
    expect(r.getByTestId('rvo-settle').textContent).toBe(bnfBlock().settle_text);
    expect(r.getByTestId('rvo-intraday').textContent).toBe(bnfBlock().intraday.text);
    cleanup();
    const f = render(<RvolNote block={null} fault="Served fault." />);
    expect(f.container.querySelectorAll('p')).toHaveLength(1);
    expect(f.getByTestId('rvo-fault').textContent).toBe('Served fault.');
    cleanup();
    const settled = { ...bnfBlock(), settle_text: null };
    expect(render(<RvolNote block={rvolBlock(settled)} fault={null} />).queryByTestId('rvo-settle')).toBeNull();
    cleanup();
    expect([...render(<RvolFoldLines block={block()} />).container.querySelectorAll('p')].map((p) => p.textContent)).toEqual(bnfBlock().lines);
    cleanup();
    expect(render(<RvolNote block={null} fault={null} />).container.innerHTML).toBe('');
  });
});

describe('the sources', () => {
  it('type no level, no session count, no banned word, no fetch', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    for (const f of ['src/lib/rvolObs.ts', 'src/components/RvolObsCells.tsx']) {
      const src: string = fs.readFileSync(`${root}/${f}`, 'utf8');
      const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/className="[^"]*"/g, '');
      expect(code).not.toMatch(/(?<![\w.])(2\.0|20|21|40|60|0\.6)(?![\w])/);
      expect(code).not.toMatch(/\bfetch\(|setInterval|setTimeout|>=|<=/);
      expect(src).not.toMatch(new RegExp(['b' + 'ounc', 'rebound', 'poised', 'predict', 'institution', '\\bfake\\b'].join('|'), 'i'));
    }
  });
});
