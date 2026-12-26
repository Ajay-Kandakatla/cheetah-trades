/* 📐 SEPA Short Term — each ticker opens the SEPA detail page (2026-12-24). Negative cases marked N.
 * His ask: "for short term tab can you add SEPA detail navigation for the tickers please". The strict 8/8 list opens
 * `/sepa/:symbol` (pages/Sepa.tsx `openSymbol` → navigate(url, { state: { from, label } }); SepaCandidateCard's symbol
 * <Link>). This view reuses that route and that state shape; no new detail page. fetch is stubbed with the WP-4
 * build's own replies (the frozen fixture). */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { SepaShortTerm } from './SepaShortTerm';
import { resolveBack } from '../lib/navSource';
import {
  SST_DEALS_PATH, SST_DETAIL_BACK, SST_PATH, SST_RULES_PATH, SST_VIEW, SST_VIEW_PARAM, VIEW_WORDS, sepaViewOf,
  sstDetailHref, sstDetailLabel,
} from '../lib/sepaShortTerm';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const withPools = () => {
  const o = clone(FX.not_correction) as any;
  o.sections = [...o.sections, ...clone(FX.correction.sections).filter((s: any) => ['4', '5'].includes(s.section))];
  return o;
};

beforeEach(() => {
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { get length() { return m.size; }, clear: () => m.clear(), getItem: (k: string) => m.get(k) ?? null,
    key: (i: number) => Array.from(m.keys())[i] ?? null, removeItem: (k: string) => { m.delete(k); }, setItem: (k: string, v: string) => { m.set(k, String(v)); } });
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const path = String(u).split('?')[0];
    const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => body, text: async () => '' } as unknown as Response);
    if (path.endsWith(SST_RULES_PATH)) return ok(FX.rules);
    if (path.endsWith(SST_DEALS_PATH)) return ok(FX.deals);
    if (path.endsWith(SST_PATH)) return ok(withPools());
    return ok(null);
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });

let loc = '';
let locState: unknown = null;
function Probe() { const l = useLocation(); loc = l.pathname + l.search; locState = l.state; return null; }
/** Stands in for pages/SepaCandidate.tsx: the symbol it got and the back button it would draw (its own resolver). */
function Detail() {
  const { symbol = '' } = useParams<{ symbol: string }>();
  const l = useLocation();
  const back = resolveBack(l.state as any, new URLSearchParams(l.search).get('from'), null);
  return <div data-testid="detail">{symbol}|{back ? `${back.path}|${back.label}` : 'none'}</div>;
}
async function mount() {
  render(
    <MemoryRouter initialEntries={[`/sepa?${SST_VIEW_PARAM}=${SST_VIEW}`]}>
      <Probe />
      <Routes>
        <Route path="/sepa" element={<SepaShortTerm />} />
        <Route path="/sepa/:symbol" element={<Detail />} />
      </Routes>
    </MemoryRouter>,
  );
  await flush();
  await screen.findByTestId('sst-row-SST-MO-CUZ');
}
/** 2026-12-26: the way back rides in the URL too, so a link opened in a new tab returns here. */
const SRC = '?from=sepa-short-term&from_q=view%3Dshort_term';
const link = (row: HTMLElement) => within(row).getByTestId('sst-detail-link');

describe('the ticker → the SEPA detail page', () => {
  it('the href and the back state are the strict list’s own route and shape', () => {
    expect(sstDetailHref('CUZ')).toBe('/sepa/CUZ');
    expect(sstDetailHref('BRK.B')).toBe('/sepa/BRK.B');
    expect(sstDetailHref('A/B')).toBe('/sepa/A%2FB');
    expect(SST_DETAIL_BACK).toEqual({ from: '/sepa?view=short_term', label: VIEW_WORDS.short_term });
    expect(sepaViewOf(new URLSearchParams(SST_DETAIL_BACK.from.split('?')[1]).get(SST_VIEW_PARAM))).toBe('short_term');
  });

  it('clicking a pattern row’s symbol opens that symbol’s detail, and its back button returns to this view', async () => {
    await mount();
    fireEvent.click(link(screen.getByTestId('sst-row-SST-MO-CUZ')));
    expect(loc).toBe(`/sepa/CUZ${SRC}`);
    expect(locState).toEqual(SST_DETAIL_BACK);
    expect(screen.getByTestId('detail').textContent).toBe('CUZ|/sepa?view=short_term|SEPA Short Term');
  });

  it('N: it opens the RIGHT symbol — each row’s link carries its own symbol', async () => {
    await mount();
    const rows = screen.getAllByTestId(/^sst-row-/);
    expect(rows.length).toBeGreaterThan(5);
    for (const r of rows) {
      const sym = r.getAttribute('data-testid')!.split('-').at(-1)!;
      const a = link(r);
      expect(a.getAttribute('href')).toBe(`/sepa/${sym}${SRC}`);
      expect(a.textContent).toBe(sym);
    }
    // 2026-12-25: CBOE (a failed break) sits in a closed fold; opened, its own link still opens its own detail.
    for (const t of screen.queryAllByTestId(/^sst-fold-toggle-/)) fireEvent.click(t);
    await flush();
    for (const r of screen.getAllByTestId(/^sst-row-/)) {
      const sym = r.getAttribute('data-testid')!.split('-').at(-1)!;
      expect(link(r).getAttribute('href')).toBe(`/sepa/${sym}${SRC}`);
    }
    fireEvent.click(link(screen.getByTestId('sst-row-SST-MO-CBOE')));
    expect(loc).toBe(`/sepa/CBOE${SRC}`);
    expect(loc).not.toContain('/sepa/CUZ');
  });

  it('keyboard: the symbol is a real, named link that takes focus (Enter follows an anchor natively)', async () => {
    await mount();
    const a = link(screen.getByTestId('sst-row-SST-MO-CUZ'));
    expect(a.tagName).toBe('A');
    expect(screen.getAllByRole('link', { name: sstDetailLabel('CUZ') }).length).toBeGreaterThan(0);
    a.focus();
    expect(document.activeElement).toBe(a);
    expect(a.getAttribute('tabindex')).not.toBe('-1');
  });

  it('N: the rule title, the state badge, the tags and "details" never navigate', async () => {
    await mount();
    const cuz = screen.getByTestId('sst-row-SST-MO-CUZ');
    const before = loc;
    fireEvent.click(within(cuz).getByText('Completed months, tight', { exact: false }));
    fireEvent.click(within(cuz).getByText('Ready · trigger not hit'));
    fireEvent.click(within(cuz).getAllByText('Trigger not hit')[0]);
    fireEvent.click(within(cuz).getByRole('button', { name: /details/ }));
    expect(loc).toBe(before);
    expect(screen.queryByTestId('detail')).toBeNull();
    for (const el of Array.from(cuz.querySelectorAll('a[href^="/sepa/"]'))) {
      expect(el.getAttribute('data-testid')).toBe('sst-detail-link');
    }
  });

  it('N: a Cmd/Ctrl-click is left to the browser (new tab) and does not move this page', async () => {
    await mount();
    const a = link(screen.getByTestId('sst-row-SST-MO-CUZ'));
    // jsdom cannot open a tab: stop its default after the router has seen the click (bubble, on the document).
    const quiet = (e: Event) => e.preventDefault();
    document.addEventListener('click', quiet);
    fireEvent.click(a, { metaKey: true });
    fireEvent.click(a, { ctrlKey: true });
    document.removeEventListener('click', quiet);
    expect(loc).toBe('/sepa?view=short_term');
  });

  it('Broken Trend rows: the symbol opens its detail too', async () => {
    await mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const onds = screen.getByTestId('sst-bt-row-ONDS');
    expect(link(onds).getAttribute('href')).toBe(`/sepa/ONDS${SRC}`);
    fireEvent.click(link(onds));
    expect(loc).toBe(`/sepa/ONDS${SRC}`);
    expect(screen.getByTestId('detail').textContent).toBe('ONDS|/sepa?view=short_term|SEPA Short Term');
  });

  it('N: a Broken Trend row’s setup link stays an in-page anchor, never the detail page', async () => {
    await mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const cxw = screen.getByTestId('sst-bt-row-CXW');
    const setup = within(cxw).getByRole('link', { name: /Mid cheat/ });
    expect(setup.getAttribute('href')).toBe('#sst-SST-CH-MID-CXW');
    expect(setup.getAttribute('data-testid')).not.toBe('sst-detail-link');
  });

  it('a name that is not on the strict 8/8 list still links (ONDS: RS 8, under a falling 200-day)', async () => {
    await mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const onds = screen.getByTestId('sst-bt-row-ONDS');
    expect(onds.textContent).toContain('RS 8');
    expect(link(onds).getAttribute('href')).toBe(`/sepa/ONDS${SRC}`);
  });

  it('section 4 pool rows link their symbol too', async () => {
    await mount();
    const s4 = screen.getByTestId('sst-section-4');
    const repl = within(s4).getByTestId('sst-row-SST-S5M-REPL');
    expect(link(repl).getAttribute('href')).toBe(`/sepa/REPL${SRC}`);
  });

  it('430 px: the link wraps, never nowrap or fixed width', async () => {
    await mount();
    for (const a of screen.getAllByTestId('sst-detail-link')) {
      const st = (a as HTMLElement).style;
      expect(st.whiteSpace).not.toBe('nowrap');
      expect(st.width).toBe('');
      expect(st.overflowWrap).toBe('anywhere');
    }
  });
});
