/* 📐 SEPA Short Term — earlier failed breakouts on the row, and the view at 430 px (2026-12-24 evening).
 * History: his answer "retain earlier failed breakouts separately from fresh setups". A row may carry
 * `prior_breakouts`; it prints as ONE short folded line under the row and never changes the row's state.
 * Phone: Ajay reads the app at 430 px. jsdom has no layout, so these are DOM guards on the rendered view (the house
 * phone pattern): every grid item has min-width 0 + max-width 100% + overflow-wrap anywhere, every flex row wraps,
 * nothing is nowrap or fixed-width, a long list scrolls inside itself. Each matcher bites a planted bad node.
 * Negative cases marked N. fetch is stubbed with the WP-4 build's own replies (the frozen fixture). */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { SepaShortTerm } from './SepaShortTerm';
import { PRIOR_NOTE, SST_DEALS_PATH, SST_PATH, SST_RULES_PATH } from '../lib/sepaShortTerm';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const PHONE = 430;
const PRIOR = [
  { rule: 'SST-CH-LOW', pivot: 31.6, stop: 28.4622, window_end: '2026-12-01', first_cross: '2026-12-02', outcome: 'crossed_and_lost', failed_on: '2026-12-07' },
  { rule: 'SST-CH-MID', pivot: 31.73, stop: 28.94, window_end: '2026-12-02', first_cross: '2026-12-03', outcome: 'crossed_and_lost', failed_on: '2026-12-07' },
  { rule: 'SST-CH-MID', pivot: 32.48, stop: 29.54, window_end: '2026-12-03', first_cross: '2026-12-23', outcome: 'crossed_and_lost', failed_on: '2026-12-24' },
];
const LONG_WORD = 'X'.repeat(400);

/** not_correction + the pool sections; CXW's cheat row carries the history (its computed 2026-12-24 list, which the
 * regenerated fixture now serves itself: the plant below must equal it). */
function replyWithHistory(extra?: (o: any) => void) {
  const o = clone(FX.not_correction) as any;
  o.sections = [...o.sections, ...clone(FX.correction.sections).filter((s: any) => ['4', '5'].includes(s.section))];
  const s3 = o.sections.find((s: any) => s.section === '3');
  const cxw = s3.watch.find((r: any) => r.symbol === 'CXW');
  expect(cxw.rule).toBe('SST-CH-MID');
  expect(cxw.prior_breakouts).toEqual(PRIOR);
  cxw.prior_breakouts = clone(PRIOR);
  extra?.(o);
  return o;
}

let reply: any;
beforeEach(() => {
  reply = replyWithHistory();
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { get length() { return m.size; }, clear: () => m.clear(), getItem: (k: string) => m.get(k) ?? null,
    key: (i: number) => Array.from(m.keys())[i] ?? null, removeItem: (k: string) => { m.delete(k); }, setItem: (k: string, v: string) => { m.set(k, String(v)); } });
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const path = String(u).split('?')[0];
    const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => body, text: async () => '' } as unknown as Response);
    if (path.endsWith(SST_RULES_PATH)) return ok(FX.rules);
    if (path.endsWith(SST_DEALS_PATH)) return ok(FX.deals);
    if (path.endsWith(SST_PATH)) return ok(clone(reply));
    return ok(null);
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
async function mount() {
  render(<MemoryRouter initialEntries={['/sepa?view=short_term']}><SepaShortTerm /></MemoryRouter>);
  await flush();
  await screen.findByTestId('sst-section-3');
  // 2026-12-25 [his ask "hoping the list is more tighter"]: Watch rows sit in closed folds; open every one.
  for (const b of screen.queryAllByTestId(/^sst-fold-toggle-/)) fireEvent.click(b);
  await flush();
  await screen.findByTestId('sst-row-SST-CH-MID-CXW');
}

describe('earlier failed breakouts on the row', () => {
  it('one short history line, folded; opening it lists each break in words', async () => {
    await mount();
    const row = screen.getByTestId('sst-row-SST-CH-MID-CXW');
    const h = within(row).getByTestId('sst-prior') as HTMLDetailsElement;
    expect(h.tagName).toBe('DETAILS');
    expect(h.open).toBe(false);
    expect(h.querySelector('summary')!.textContent).toBe('History: 3 earlier breakouts failed · last 2026-12-23');
    expect(h.textContent).toContain('$31.60 · broke 2026-12-02 · closed back under 2026-12-07 · SST-CH-LOW');
    expect(h.textContent).toContain(PRIOR_NOTE);
  });
  it('N: the history never changes the row: still Watch, no Ready line, no buy limits', async () => {
    await mount();
    const row = screen.getByTestId('sst-row-SST-CH-MID-CXW');
    expect(row.getAttribute('data-state')).toBe('watch');
    expect(within(row).queryByTestId('sst-ready-line')).toBeNull();
    expect(within(row).queryByTestId('sst-limits')).toBeNull();
    expect(row.parentElement!.closest('[data-testid="sst-fold-3-failed"]')).toBeTruthy();
  });
  it('N: a row with no history has no history line', async () => {
    await mount();
    expect(within(screen.getByTestId('sst-row-SST-MO-CUZ')).queryByTestId('sst-prior')).toBeNull();
    const withHistory = reply.sections.flatMap((s: any) => ['buy_ready', 'ready', 'watch', 'forming', 'pool'].flatMap((k) => s[k] ?? []))
      .filter((r: any) => (r.prior_breakouts ?? []).length > 0).length;
    expect(withHistory).toBeGreaterThan(1);
    expect(screen.getAllByTestId('sst-prior')).toHaveLength(withHistory);
  });
  it('N: a Ready row with history stays Ready; the history adds no limit and no reason', async () => {
    reply = replyWithHistory((o) => { o.sections[0].ready[0].prior_breakouts = clone(PRIOR.slice(0, 1)); });
    await mount();
    const id = `sst-row-${reply.sections[0].ready[0].rule}-${reply.sections[0].ready[0].symbol}`;
    const row = screen.getByTestId(id);
    expect(row.getAttribute('data-state')).toBe('ready');
    const reasons = within(row).queryByTestId('sst-reasons');
    expect(reasons?.textContent ?? '').not.toMatch(/History|broke 2026-12-02/);
    expect(within(row).getByTestId('sst-prior').textContent).toMatch(/^History: 1 earlier breakout failed/);
  });
});

// ── 430 px ─────────────────────────────────────────────────────────────────────────────────────────────────────
const px = (v: string) => (/^\d+(\.\d+)?px$/.test(v) ? parseFloat(v) : null);
/** Problems of one element at 430 px, from its inline style (the view styles inline). */
function problems(el: HTMLElement): string[] {
  const s = el.style;
  const bad: string[] = [];
  const name = el.getAttribute('data-testid') || el.tagName;
  if (s.whiteSpace === 'nowrap') bad.push(`${name}: nowrap`);
  for (const k of ['width', 'minWidth', 'flexBasis'] as const) {
    const v = px(s[k]);
    if (v != null && v > 0) bad.push(`${name}: fixed ${k} ${s[k]}`);
  }
  if (s.display === 'flex' && s.flexWrap !== 'wrap') bad.push(`${name}: flex row does not wrap`);
  const parent = el.parentElement;
  if (parent && parent.style.display === 'grid') {
    if (s.minWidth !== '0px' && s.minWidth !== '0') bad.push(`${name}: grid item without min-width 0`);
    if (s.maxWidth !== '100%') bad.push(`${name}: grid item without max-width 100%`);
    if (s.overflowWrap !== 'anywhere') bad.push(`${name}: grid item does not wrap a long word`);
  }
  if (el.tagName === 'TABLE' && !(el.parentElement && ['auto', 'scroll'].includes(el.parentElement.style.overflowX))) {
    bad.push(`${name}: table without its own scroll`);
  }
  return bad;
}
const all = (root: Element) => [root, ...Array.from(root.querySelectorAll('*'))].filter((x): x is HTMLElement => x instanceof HTMLElement);

describe('the view at 430 px (DOM guards)', () => {
  beforeEach(() => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: PHONE });
    window.dispatchEvent(new Event('resize'));
  });
  it('every box fits: grid items shrink and wrap, flex rows wrap, nothing nowrap or fixed-width — every fold open', async () => {
    reply = replyWithHistory((o) => {
      const r = o.sections[0].ready[0];
      r.reasons = [...(r.reasons ?? []), LONG_WORD];
      r.prior_breakouts = [{ ...PRIOR[0], rule: LONG_WORD }];
    });
    await mount();
    fireEvent.click(screen.getByTestId('sst-rules-toggle'));
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    await flush();
    for (const b of screen.getAllByRole('button')) if (/details ▾|▸/.test(b.textContent ?? '')) fireEvent.click(b);
    for (const d of Array.from(document.querySelectorAll('details'))) (d as HTMLDetailsElement).open = true;
    await flush();
    const view = screen.getByTestId('sst-view');
    expect(view.style.maxWidth).toBe('100%');
    expect(view.style.minWidth).toMatch(/^0(px)?$/);
    const bad = all(view).flatMap(problems);
    expect(bad).toEqual([]);
    expect(all(view).filter((e) => e.parentElement?.style.display === 'grid').length).toBeGreaterThan(10);
  });
  it('a long list scrolls inside its own box', async () => {
    await mount();
    const row = screen.getByTestId('sst-row-SST-MO-CUZ');
    fireEvent.click(within(row).getByRole('button', { name: /details/ }));
    const ul = row.querySelector('ul.mono') as HTMLElement;
    expect(ul.style.overflow).toBe('auto');
    expect(ul.style.maxHeight).not.toBe('');
  });
  it('N: each matcher bites a planted bad node', () => {
    const grid = document.createElement('div');
    grid.style.display = 'grid';
    const item = document.createElement('div');
    grid.appendChild(item);
    expect(problems(item)).toEqual(expect.arrayContaining([expect.stringMatching(/without min-width 0/), expect.stringMatching(/does not wrap/)]));
    const flex = document.createElement('div');
    flex.style.display = 'flex';
    expect(problems(flex)).toEqual([expect.stringMatching(/does not wrap/)]);
    const wide = document.createElement('div');
    wide.style.width = '640px';
    wide.style.whiteSpace = 'nowrap';
    expect(problems(wide)).toEqual(expect.arrayContaining([expect.stringMatching(/nowrap/), expect.stringMatching(/fixed width 640px/)]));
    const t = document.createElement('table');
    document.createElement('div').appendChild(t);
    expect(problems(t)).toEqual([expect.stringMatching(/table without its own scroll/)]);
    const ok = document.createElement('div');
    ok.style.width = '100%';
    expect(problems(ok)).toEqual([]);
  });
});
