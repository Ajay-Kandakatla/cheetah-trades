/* BNF dip tab × the relative-volume block (spec_rvol A3, 2026-12-30). Ajay: "independent universe including watches and
 * recent recovered separately" · "keep rules unchanged". Each section shows its own reads and its own crossed line, at the
 * end of its table; rows, order and the trade columns stay. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import BnfDipTab from './BnfDipTab';
import { bnfBlock, bnfPayload, clone } from './__fixtures__/rvolObsBoards';

const BANNED = new RegExp(['b' + 'ounc', 'fake', 'rebound', 'poised', 'predict', 'expected to', 'likely to', 'institutional'].join('|'), 'i');

async function mount(body: unknown) {
  const f = vi.fn(async (_u: RequestInfo | URL, _i?: RequestInit) => ({ ok: true, status: 200, json: async () => clone(body) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=bnf_dip']}><BnfDipTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.bd-board[data-state="ready"]')).not.toBeNull());
  return { ...r, f };
}
const heads = (c: HTMLElement, key: string) => [...c.querySelectorAll(`[data-testid="bd-table-${key}"] th`)].map((t) => t.textContent);
const symbols = (c: HTMLElement) => [...c.querySelectorAll('tbody tr')].map((t) => t.getAttribute('data-testid'));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

const OURS = Object.values(bnfBlock().columns);

describe('BNF dip — relative volume', () => {
  it('no key, null, junk → the markup of the plain tab, byte for byte', async () => {
    const plain = (await mount(bnfPayload())).container.innerHTML;
    expect(plain).not.toContain('rvo-');
    for (const v of [null, 'x', {}, { status: 'warming' }, { status: 'ready' }]) {
      cleanup();
      expect((await mount(bnfPayload(v))).container.innerHTML).toBe(plain);
    }
  });

  it('the four columns end each table; the trade columns keep their order; rows and order unchanged', async () => {
    const a = await mount(bnfPayload());
    const before = { s: heads(a.container, 'signal'), w: heads(a.container, 'watch'), r: heads(a.container, 'recovered'), rows: symbols(a.container) };
    cleanup();
    const { container } = await mount(bnfPayload(bnfBlock()));
    expect(heads(container, 'signal')).toEqual([...before.s, ...OURS]);
    expect(heads(container, 'watch')).toEqual([...before.w, ...OURS]);
    expect(heads(container, 'recovered')).toEqual([...before.r, ...OURS]);
    expect(symbols(container)).toEqual(before.rows);
    for (const tr of container.querySelectorAll('tbody tr')) {
      expect(tr.children.length).toBe(tr.closest('table')!.querySelectorAll('th').length);
    }
  });

  it('signal, watch and recovered each show their own reads and their own crossed line', async () => {
    const r = await mount(bnfPayload(bnfBlock()));
    const sec = (k: string) => r.getByTestId(`bd-section-${k}`);
    const want: Record<string, [string, string]> = { signal: ['AAA', '2.35×'], watch: ['BBB', '3.10×'], recovered: ['CCC', '2.00×'] };
    for (const [k, [sym, num]] of Object.entries(want)) {
      expect(within(sec(k)).getByTestId(`rvo-vol-${sym}`).textContent).toContain(num);
      const line = within(sec(k)).getByTestId(`rvo-crossed-${k}`);
      expect([...line.querySelectorAll('a')].map((a) => a.textContent)).toEqual([sym]);
      expect(sec(k).querySelectorAll('[data-testid^="rvo-crossed-"]')).toHaveLength(1);
    }
    expect(r.getByTestId('rvo-crossed-watch').textContent).toContain('down day, closed near the low: BBB');
  });

  it('a partial bar reads "bar saved 12-29 10:26" and is in no crossed line; Vol × is untouched', async () => {
    const r = await mount(bnfPayload(bnfBlock()));
    expect(r.getByTestId('rvo-vol-EEE').textContent).toContain('unavailable · bar saved 12-29 10:26');
    expect(r.getByTestId('bd-volx-EEE').textContent).toBe('0.31×');
    for (const k of ['signal', 'watch', 'recovered']) expect(r.getByTestId(`rvo-crossed-${k}`).textContent).not.toContain('EEE');
  });

  it('the notes stand above the sections; the method lines are inside the closed fold', async () => {
    const r = await mount(bnfPayload(bnfBlock()));
    expect(r.getAllByTestId('rvo-settle')).toHaveLength(1);
    expect(r.getAllByTestId('rvo-intraday')).toHaveLength(1);
    expect(r.getByTestId('bd-fold').lastElementChild).toBe(r.getByTestId('rvo-fold'));
    expect((r.getByTestId('bd-note') as HTMLDetailsElement).open).toBe(false);
  });

  it('NEGATIVES: a fault is one line and no column; one GET, no POST; no control, no banned word, no hole', async () => {
    const e = await mount(bnfPayload({ status: 'error', v: 1, board: 'bnf_dip', text: 'Relative volume could not be read.' }));
    expect(e.container.querySelectorAll('[class*="rvo-"]')).toHaveLength(1);
    expect(e.getByTestId('rvo-fault').textContent).toBe('Relative volume could not be read.');
    expect(symbols(e.container)).toHaveLength(5);
    cleanup();
    const b = bnfBlock();
    delete b.reads.BBB;
    const r = await mount(bnfPayload(b));
    expect(r.f).toHaveBeenCalledTimes(1);
    expect(r.f.mock.calls[0][1]?.method).toBeUndefined();
    expect(r.getByTestId('rvo-vol-BBB').textContent).toBe('unavailable');
    expect(r.container.textContent).not.toMatch(BANNED);
    expect(r.container.textContent).not.toMatch(/NaN|undefined|null/);
    for (const x of r.container.querySelectorAll('button, a')) expect(x.textContent).not.toMatch(/enter|buy|trade/i);
    expect(r.container.querySelector('a a')).toBeNull();
  });
});
