/* Explosive Growth × the relative-volume block (spec_rvol A3, 2026-12-30). Ajay: "include ALL current Explosive Growth board
 * stocks" · "test all 41 are represented including insufficient-history rows". 41 made-up names; no real list. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ExplosiveGrowth } from './ExplosiveGrowth';
import { GROWTH_SYMBOLS, clone, growthBlock, growthPayload } from './__fixtures__/rvolObsBoards';

const BANNED = new RegExp(['b' + 'ounc', 'rebound', 'poised', 'predict', 'expected to', 'likely to', 'institutional'].join('|'), 'i');

async function mount(body: unknown) {
  const f = vi.fn(async (u: RequestInfo | URL, _i?: RequestInit) => ({
    ok: true, status: 200, json: async () => clone(String(u).includes('/growth/board') ? body : {}),
  }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  const r = render(<MemoryRouter><ExplosiveGrowth /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('tbody tr')).not.toBeNull());
  return { ...r, f };
}
const order = (c: HTMLElement) => [...c.querySelectorAll('tbody tr')].map((t) => t.getAttribute('data-testid')!.slice(11));
const heads = (c: HTMLElement) => [...c.querySelectorAll('thead th')].map((t) => t.textContent);
afterEach(() => { cleanup(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('Explosive Growth — relative volume', () => {
  it('all 41 members are drawn with four cells each, the ones without enough history saying why', async () => {
    expect(new Set(GROWTH_SYMBOLS).size).toBe(41);
    const r = await mount(growthPayload(growthBlock()));
    expect(order(r.container).sort()).toEqual([...GROWTH_SYMBOLS].sort());
    for (const s of GROWTH_SYMBOLS) {
      const tr = r.getByTestId(`growth-row-${s}`);
      expect(tr.children).toHaveLength(22);
      expect(tr.querySelectorAll('td.rvo-cell')).toHaveLength(4);
      expect(tr.querySelector('.rvo-vol')!.textContent!.trim()).not.toBe('');
    }
    expect(r.getByTestId('rvo-vol-SHRT').textContent).toContain('18 of 21 bars');
    expect(r.getByTestId('rvo-vol-NOBR').textContent).toContain('0 of 21 bars');
    expect(r.getByTestId('rvo-vol-OLDB').textContent).toContain('last bar 12-04');
    expect(r.getByTestId('rvo-base-SHRT').textContent).toBe('11 of 20');
  });

  it('the four columns follow "$ vol/day"; the 18 keep their order', async () => {
    const before = heads((await mount(growthPayload())).container);
    cleanup();
    const after = heads((await mount(growthPayload(growthBlock()))).container);
    expect(before).toHaveLength(18);
    const at = before.findIndex((h) => h!.startsWith('$ vol/day')) + 1;
    expect(after).toEqual([...before.slice(0, at), ...Object.values(growthBlock().columns), ...before.slice(at)]);
  });

  it('every sort gives the same order with and without the block', async () => {
    const run = async (rvol?: unknown) => {
      const r = await mount(growthPayload(rvol));
      const out = [order(r.container)];
      const n = r.container.querySelectorAll('.eg-sort').length;
      for (let i = 0; i < n; i += 1) {
        for (let k = 0; k < 2; k += 1) {
          fireEvent.click(r.container.querySelectorAll('.eg-sort')[i]);
          out.push(order(r.container));
        }
      }
      cleanup();
      return out;
    };
    const plain = await run();
    expect(plain.length).toBeGreaterThan(20);
    expect(await run(growthBlock())).toEqual(plain);
  });

  it('no key or junk → the markup of the plain board, byte for byte; an empty table spans every column', async () => {
    const plain = (await mount(growthPayload())).container.innerHTML;
    expect(plain).not.toContain('rvo-');
    for (const v of [null, [], { status: 'ready' }]) {
      cleanup();
      expect((await mount(growthPayload(v))).container.innerHTML).toBe(plain);
    }
    cleanup();
    const e = await mount(growthPayload(growthBlock(), []));
    expect(e.container.querySelector('tbody td')!.getAttribute('colspan')).toBe('22');
    expect(e.container.querySelectorAll('thead th')).toHaveLength(22);
    expect(e.queryByTestId('rvo-crossed-all')).toBeNull();
  });

  it('a filter that hides a name takes it out of the crossed line; the fold is closed', async () => {
    const r = await mount(growthPayload(growthBlock()));
    const names = () => [...r.getByTestId('rvo-crossed-all').querySelectorAll('a')].map((a) => a.textContent);
    expect(names()).toEqual(['AAA', 'BBB', 'CCC']);
    fireEvent.click(r.getByLabelText(/at demand, floor intact/));
    expect(names()).toEqual(['AAA']);
    const note = r.getByTestId('growth-rvol-note') as HTMLDetailsElement;
    expect(note.open).toBe(false);
    expect(note.querySelectorAll('.rvo-fold-line')).toHaveLength(growthBlock().lines.length);
  });

  it('NEGATIVES: a fault is one line and 18 columns; one board GET, no POST to it; no banned word in our parts', async () => {
    const e = await mount(growthPayload({ status: 'error', text: 'Served fault.' }));
    expect(e.getByTestId('rvo-fault').textContent).toBe('Served fault.');
    expect(heads(e.container)).toHaveLength(18);
    expect(e.queryByTestId('growth-rvol-note')).toBeNull();
    cleanup();
    const r = await mount(growthPayload(growthBlock()));
    const board = r.f.mock.calls.filter((c) => String(c[0]).includes('/growth/'));
    expect(board.filter((c) => String(c[0]).includes('/growth/board'))).toHaveLength(1);
    expect(r.f.mock.calls.some((c) => /rvol/i.test(String(c[0])))).toBe(false);
    const ours = [...r.container.querySelectorAll('[class*="rvo-"]')];
    for (const x of ours) {
      expect(x.textContent).not.toMatch(BANNED);
      expect(x.textContent).not.toMatch(/NaN|undefined|null/);
      expect(x.querySelector('button')).toBeNull();
    }
    expect(r.container.querySelector('a a')).toBeNull();
  });
});
