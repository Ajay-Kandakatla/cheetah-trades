/** SEPA Short Term — the "Needs a deal check" fold [his answer 4, 2026-12-24: "unknown deal status belongs in Needs a
 * Deal Check, never top card"]. fetch is stubbed with the build's own reply on the frozen MOD / CART bars with NO deal
 * on file (fixture key `needs_deal_check`): CART SST-5W and MOD SST-PP were Ready on geometry; nobody checked them, so
 * they are Watch rows flagged `needs_deal_check`, drawn on the page face in their own fold. CART SST-MO is Watch on its
 * own geometry (stop already hit) and stays in Watch. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { SepaShortTerm } from './SepaShortTerm';
import {
  NEEDS_DEAL_CHECK_LINE, NEEDS_DEAL_CHECK_TITLE, SST_DEALS_PATH, SST_PATH, SST_RULES_PATH, needsDealCheck, sectionGroups,
  type SstSection,
} from '../lib/sepaShortTerm';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
let reply: any;
beforeEach(() => {
  reply = clone(FX.needs_deal_check);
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
  await screen.findByTestId('sst-row-SST-5W-CART');
}
const sec = (o: any, id: string): SstSection => o.sections.find((s: any) => s.section === id);

describe('the served reply (the build on the frozen bars)', () => {
  it('flags the two geometry-Ready rows and leaves the geometry-Watch row alone', () => {
    const r = FX.needs_deal_check as any;
    expect(r.needs_deal_check_n).toBe(2);
    const rows = r.sections.flatMap((s: any) => [...s.buy_ready, ...s.ready, ...s.watch]);
    const flag = Object.fromEntries(rows.map((x: any) => [`${x.rule}|${x.symbol}`, x.needs_deal_check]));
    expect(flag).toEqual({ 'SST-5W|CART': true, 'SST-MO|CART': false, 'SST-PP|MOD': true });
    expect(r.sections.every((s: any) => s.ready.length === 0 && s.buy_ready.length === 0)).toBe(true);
  });
});

describe('needsDealCheck / sectionGroups', () => {
  it('splits the flagged rows out of Watch into the fold', () => {
    const s1 = sec(FX.needs_deal_check, '1');
    expect(needsDealCheck(s1).map((r) => r.symbol + r.rule)).toEqual(['CARTSST-5W']);
    const g = sectionGroups(s1, (FX.needs_deal_check as any).regime);
    expect(g.find((x) => x.state === 'watch')!.rows.map((r) => r.rule)).toEqual(['SST-MO']);
  });
  it('N: a flagged row that arrives in Ready is drawn in the fold, never in Ready', () => {
    const o = clone(FX.needs_deal_check) as any;
    const s2 = sec(o, '2');
    s2.ready = [{ ...s2.watch[0], state: 'ready' }];
    s2.watch = [];
    expect(sectionGroups(s2, o.regime).find((x) => x.state === 'ready')!.rows).toEqual([]);
    expect(needsDealCheck(s2).map((r) => r.symbol)).toEqual(['MOD']);
  });
  it('N: no flag, no fold; a pool section never has one', () => {
    const o = clone(FX.not_correction) as any;
    for (const s of o.sections) expect(needsDealCheck(s)).toEqual([]);
    for (const s of clone(FX.correction.sections) as any[]) if (s.section === '5') expect(needsDealCheck(s)).toEqual([]);
    const s1 = o.sections[0];
    expect(sectionGroups(s1, o.regime).find((x) => x.state === 'watch')!.rows).toHaveLength(s1.watch.length);
  });
  it('N: in a correction the flagged rows still leave Watch for the fold', () => {
    const o = clone(FX.needs_deal_check) as any;
    const s1 = sec(o, '1');
    const g = sectionGroups(s1, { state: 'correction', banner: null });
    expect(g.find((x) => x.state === 'watch')!.rows.map((r) => r.rule)).toEqual(['SST-MO']);
  });
});

describe('the fold on the page', () => {
  it('is on the page face: titled, counted, its rows Watch with "deal not checked", no Ready line, no limits', async () => {
    await mount();
    for (const [id, rule, sym] of [['1', 'SST-5W', 'CART'], ['2', 'SST-PP', 'MOD']]) {
      const fold = screen.getByTestId(`sst-group-${id}-needs_deal_check`);
      expect(fold.tagName).toBe('DIV');
      expect(fold.closest('details')).toBeNull();
      expect(fold.textContent).toContain(`${NEEDS_DEAL_CHECK_TITLE} (1)`);
      expect(fold.textContent).toContain(NEEDS_DEAL_CHECK_LINE);
      const row = within(fold).getByTestId(`sst-row-${rule}-${sym}`);
      expect(row.getAttribute('data-state')).toBe('watch');
      expect(within(row).queryByTestId('sst-ready-line')).toBeNull();
      expect(within(row).queryByTestId('sst-limits')).toBeNull();
      expect(row.textContent).toContain('deal not checked');
    }
  });
  it('N: a flagged row is drawn once, never in a fold or the Ready group', async () => {
    await mount();
    // 2026-12-25: there is no open Watch group any more; CART SST-MO (stop already hit) sits in the closed Failed fold.
    for (const b of screen.queryAllByTestId(/^sst-fold-toggle-/)) fireEvent.click(b);
    await flush();
    expect(screen.getAllByTestId('sst-row-SST-5W-CART')).toHaveLength(1);
    expect(within(screen.getByTestId('sst-folds-1')).queryByTestId('sst-row-SST-5W-CART')).toBeNull();
    expect(within(screen.getByTestId('sst-fold-1-failed')).getByTestId('sst-row-SST-MO-CART')).toBeTruthy();
    expect(within(screen.getByTestId('sst-group-2-ready')).queryByTestId('sst-row-SST-PP-MOD')).toBeNull();
  });
  it('N: a section with nothing flagged draws no fold', async () => {
    await mount();
    expect(screen.queryByTestId('sst-group-3-needs_deal_check')).toBeNull();
  });
  it('the fold fits 430 px: its boxes shrink and wrap', async () => {
    reply.sections[0].watch[0].reasons = [...reply.sections[0].watch[0].reasons, 'X'.repeat(400)];
    await mount();
    const fold = screen.getByTestId('sst-group-1-needs_deal_check');
    expect(fold.style.minWidth).toMatch(/^0(px)?$/);
    expect(fold.style.maxWidth).toBe('100%');
    expect(fold.style.overflowWrap).toBe('anywhere');
    for (const el of [fold, ...Array.from(fold.querySelectorAll('*'))] as HTMLElement[]) {
      expect(el.style.whiteSpace).not.toBe('nowrap');
      if (el.parentElement?.style.display === 'grid') expect(el.style.overflowWrap).toBe('anywhere');
    }
  });
});
