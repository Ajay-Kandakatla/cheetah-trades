/* Oversold tab × the relative-volume block (spec_rvol A3, 2026-12-30). Four columns right after `$ vol 50d`; the twelve
 * original headers keep their aria-sort; order, chips and sorts stay as they are. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import OversoldTab from './OversoldTab';
import { allBlock, clone, oversoldPayload } from './__fixtures__/rvolObsBoards';

const BANNED = new RegExp(['b' + 'ounc', 'fake', 'rebound', 'poised', 'predict', 'expected to', 'likely to', 'institutional'].join('|'), 'i');

async function mount(body: unknown) {
  const f = vi.fn(async (_u: RequestInfo | URL, _i?: RequestInit) => ({ ok: true, status: 200, json: async () => clone(body) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=oversold']}><OversoldTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.os-board[data-state="ready"]')).not.toBeNull());
  return { ...r, f };
}
const heads = (c: HTMLElement) => [...c.querySelectorAll('th')].map((t) => t.textContent);
const order = (c: HTMLElement) => [...c.querySelectorAll('tbody tr')].map((t) => t.getAttribute('data-testid')!.slice(7));
const block = () => allBlock('oversold');
afterEach(() => { cleanup(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('Oversold — relative volume', () => {
  it('no key or junk → the markup of the plain tab, byte for byte', async () => {
    const plain = (await mount(oversoldPayload())).container.innerHTML;
    expect(plain).not.toContain('rvo-');
    for (const v of [null, 7, { status: 'ready', reads: null }]) {
      cleanup();
      expect((await mount(oversoldPayload(v))).container.innerHTML).toBe(plain);
    }
  });

  it('the four columns sit between "$ vol 50d" and "Stage"; the twelve keep aria-sort', async () => {
    const before = heads((await mount(oversoldPayload())).container);
    cleanup();
    const { container } = await mount(oversoldPayload(block()));
    const at = before.indexOf('Stage');
    expect(before[at - 1]).toBe('$ vol 50d');
    expect(heads(container)).toEqual([...before.slice(0, at), ...Object.values(block().columns), ...before.slice(at)]);
    expect(container.querySelectorAll('th[aria-sort]')).toHaveLength(12);
    for (const th of container.querySelectorAll('th.rvo-h')) expect(th.querySelector('button')).toBeNull();
    for (const tr of container.querySelectorAll('tbody tr')) {
      expect(tr.children).toHaveLength(16);
      expect(tr.children[at].getAttribute('data-testid')).toMatch(/^rvo-vol-/);
    }
  });

  it('the served order and every header sort are the same with and without the block', async () => {
    const run = async (rvol?: unknown) => {
      const r = await mount(oversoldPayload(rvol));
      const out = [order(r.container)];
      for (const k of ['rsi14', 'avg_dollar_vol', 'symbol', 'stage']) {
        fireEvent.click(r.getByTestId(`os-th-${k}`)); out.push(order(r.container));
        fireEvent.click(r.getByTestId(`os-th-${k}`)); out.push(order(r.container));
      }
      cleanup();
      return out;
    };
    expect(await run(block())).toEqual(await run());
  });

  it('a chip that hides a name takes it out of the crossed line', async () => {
    const r = await mount(oversoldPayload(block()));
    const names = () => [...r.getByTestId('rvo-crossed-all').querySelectorAll('a')].map((a) => a.textContent);
    expect(names()).toEqual(['AAA', 'BBB', 'CCC']);
    fireEvent.click(r.getByTestId('os-chip-liq-liquid'));
    expect(names()).toEqual(['AAA', 'CCC']);
  });

  it('NEGATIVES: a fault is one line, no column; one GET; "not final" only beside a mark; no banned word', async () => {
    const e = await mount(oversoldPayload({ status: 'error', text: 'Served fault.' }));
    expect(e.getByTestId('rvo-fault').textContent).toBe('Served fault.');
    expect(heads(e.container)).toHaveLength(12);
    cleanup();
    const b = block();
    b.reads.AAA.mark_text = null;
    b.crossed[0].groups.shift();
    const r = await mount(oversoldPayload(b));
    expect(r.getByTestId('rvo-vol-AAA').textContent).toBe('1.10× → 2.35× +1.25');
    expect(r.getByTestId('rvo-vol-AAA').getAttribute('title')).toContain('not final');
    expect(r.getByTestId('rvo-vol-CCC').textContent).toContain('not final');
    expect(r.f).toHaveBeenCalledTimes(1);
    expect(r.container.textContent).not.toMatch(BANNED);
    expect(r.container.textContent).not.toMatch(/NaN|undefined|null/);
    expect(r.container.querySelector('a a')).toBeNull();
    expect(r.getByTestId('os-fold').lastElementChild).toBe(r.getByTestId('rvo-fold'));
  });
});
