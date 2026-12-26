/* 📐 SEPA Short Term — the page tightened, not the rules (2026-12-25). Negative cases marked N.
 * His ask: "Only issue is 500+ is a big number that its qualifying hoping the list is more tighter with new criteria
 * now". Per section: Buy-ready and Ready open; the market-blocked rows as one closed list of one-line rows; "Needs a
 * deal check" (his answer 4, unchanged); every other row in a closed fold by reason, counted (Common Watch spec
 * §1.10: tested on served fields and cap codes only). The headline counts open rows against folded ones. Each pattern
 * row has a "chart" toggle; the rule chart (./SstRuleChart, another package's file) is mocked here and must never load
 * on page load. fetch is stubbed with the WP-4 build's own replies (the frozen fixture). */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { SepaShortTerm } from './SepaShortTerm';
import {
  FOLD_ORDER, MARKET_LINE, SST_DEALS_PATH, SST_PATH, SST_RULES_PATH, headlineCounts, headlineText, sectionPage,
  staleMaxOf, sstHome, type SstRegime, type SstReply, type SstRow, type SstRules, type SstSection,
} from '../lib/sepaShortTerm';

const chartSpy = vi.hoisted(() => vi.fn());
vi.mock('./SstRuleChart', () => ({
  SstRuleChart: (p: { rule: string; symbol: string }) => {
    chartSpy(p);
    return <div data-testid="mock-chart">{p.rule}|{p.symbol}</div>;
  },
}));

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RULES = FX.rules as unknown as SstRules;
const OK: SstRegime = { state: 'not_correction', banner: null };
const CORR: SstRegime = { state: 'correction', banner: 'x' };
const base = (o: Partial<SstRow> = {}): SstRow => ({ symbol: 'ZZZ', rule: 'SST-5W', state: 'watch', caps: [], cross: null, ...o });
const caps = (...codes: string[]) => codes.map((code) => ({ code, text: code }));
const withPools = (r: unknown) => {
  const o = clone(r) as any;
  o.sections = [...o.sections, ...clone(FX.correction.sections).filter((s: any) => ['4', '5'].includes(s.section))];
  return o;
};

let reply: any;
let fetchSpy: ReturnType<typeof vi.fn>;
beforeEach(() => {
  reply = withPools(FX.not_correction);
  chartSpy.mockClear();
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { get length() { return m.size; }, clear: () => m.clear(), getItem: (k: string) => m.get(k) ?? null,
    key: (i: number) => Array.from(m.keys())[i] ?? null, removeItem: (k: string) => { m.delete(k); }, setItem: (k: string, v: string) => { m.set(k, String(v)); } });
  fetchSpy = vi.fn(async (u: string) => {
    const path = String(u).split('?')[0];
    const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => body, text: async () => '' } as unknown as Response);
    if (path.endsWith(SST_RULES_PATH)) return ok(FX.rules);
    if (path.endsWith(SST_DEALS_PATH)) return ok(FX.deals);
    if (path.endsWith(SST_PATH)) return ok(clone(reply));
    return ok(null);
  });
  vi.stubGlobal('fetch', fetchSpy);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0)); });

let loc = '';
function Probe() { const l = useLocation(); loc = l.pathname; return null; }
async function mount() {
  render(
    <MemoryRouter initialEntries={['/sepa?view=short_term']}>
      <Probe />
      <Routes>
        <Route path="/sepa" element={<SepaShortTerm />} />
        <Route path="/sepa/:symbol" element={<div data-testid="detail" />} />
      </Routes>
    </MemoryRouter>,
  );
  await flush();
  await screen.findByTestId('sst-section-1');
}
async function openAll() {
  for (const b of screen.queryAllByTestId(/^sst-fold-toggle-/)) if (b.getAttribute('aria-expanded') !== 'true') fireEvent.click(b);
  await flush();
}

// ── the one home of a row (lib) ────────────────────────────────────────────────────────────────────────────────
describe('sstHome — each row has one home, by served fields and codes only', () => {
  it('each fold of the spec table, in its order', () => {
    expect(sstHome(base({ needs_deal_check: true, caps: caps('F1_not_checked', 'F1_tripwire') }), OK, 5)).toBe('needs_deal_check');
    for (const c of ['F1', 'F1_contested', 'F1_suspect', 'F1_tripwire', 'F1_stock', 'F1_mixed', 'F1_completed']) {
      expect(sstHome(base({ caps: caps(c, 'F2') }), OK, 5)).toBe('deal');
    }
    expect(sstHome(base({ state_uncapped: 'ready', market_only_block: true, caps: caps('REGIME') }), CORR, 5)).toBe('market');
    for (const st of ['stop_broken', 'crossed_and_lost', 'touched']) expect(sstHome(base({ cross: { state: st } }), OK, 5)).toBe('failed');
    expect(sstHome(base({ cross: { state: 'crossed', lost_since_on: '2026-12-10' } }), OK, 5)).toBe('failed');
    expect(sstHome(base({ cross: { state: 'not_crossed', holds_failed_breakout: { first_cross: 'x' } } }), OK, 5)).toBe('failed');
    expect(sstHome(base({ caps: caps('F2', 'F6_stop') }), OK, 5)).toBe('extended');
    for (const c of ['F6_stop', 'F6_no_stop', 'F6_spread']) expect(sstHome(base({ caps: caps(c) }), OK, 5)).toBe('wide_risk');
    expect(sstHome(base({ cross: { state: 'crossed', sessions_ago: 6 } }), OK, 5)).toBe('stale');
    expect(sstHome(base({ state: 'forming' }), OK, 5)).toBe('forming');
    expect(sstHome(base({ caps: caps('F4') }), OK, 5)).toBe('forming');
    expect(sstHome(base({ caps: caps('split') }), OK, 5)).toBe('forming');
    expect(sstHome(base({ state: 'ready' }), OK, 5)).toBe('ready');
    expect(sstHome(base({ state: 'buy_ready', cross: { state: 'crossed', sessions_ago: 2 } }), OK, 5)).toBe('buy_ready');
    expect(FOLD_ORDER).toEqual(['deal', 'failed', 'extended', 'wide_risk', 'stale', 'forming', 'other']);
  });
  it('N: a folded row is never Ready — a served Ready row carrying a fold code or a failed cross folds', () => {
    const ready = (o: Partial<SstRow>) => base({ state: 'ready', ...o });
    expect(sstHome(ready({ caps: caps('F2') }), OK, 5)).toBe('extended');
    expect(sstHome(ready({ caps: caps('F6_no_stop') }), OK, 5)).toBe('wide_risk');
    expect(sstHome(ready({ caps: caps('F1') }), OK, 5)).toBe('deal');
    expect(sstHome(ready({ cross: { state: 'touched' } }), OK, 5)).toBe('failed');
    expect(sstHome(ready({ caps: caps('F4') }), OK, 5)).toBe('forming');
    expect(sstHome(ready({ caps: caps('F1_not_checked') }), OK, 5)).toBe('other');
    expect(sstHome(base({ state: 'buy_ready', caps: caps('split') }), OK, 5)).toBe('forming');
    // a split alone only stops Buy-ready (spec §5.3): a Ready row keeps its place.
    expect(sstHome(ready({ caps: caps('split') }), OK, 5)).toBe('ready');
  });
  it('N: a market-blocked row is never Buy-ready or Ready, even if it arrives so', () => {
    expect(sstHome(base({ state: 'buy_ready', market_only_block: true }), OK, 5)).toBe('market');
    expect(sstHome(base({ state: 'ready', state_uncapped: 'ready' }), CORR, 5)).toBe('market');
    expect(sstHome(base({ state: 'watch', state_uncapped: 'buy_ready' }), OK, 5)).toBe('market');
    // the deal gate comes first: a deal never sits in the market-blocked list
    expect(sstHome(base({ market_only_block: true, caps: caps('F1_mixed', 'REGIME') }), CORR, 5)).toBe('deal');
    expect(sstHome(base({ market_only_block: true, needs_deal_check: true }), CORR, 5)).toBe('needs_deal_check');
  });
  it('N: a row lacking reason codes goes to Other, never Ready', () => {
    expect(sstHome(base({ caps: undefined, cross: undefined }), OK, 5)).toBe('other');
    expect(sstHome(base({ caps: [], cross: { state: 'not_crossed' } }), OK, 5)).toBe('other');
    expect(sstHome(base({ state: 'ready' }), CORR, 5)).toBe('other');
    expect(sstHome(base({ state: 'ready', caps: caps('REGIME') }), OK, 5)).toBe('other');
    expect(sstHome(base({ state: 'bogus' as any }), OK, 5)).toBe('other');
    expect(sstHome(base({ market_only_block: false, state_uncapped: 'watch' }), CORR, 5)).toBe('other');
  });
  it('stale reads the rule’s own served number; none served → nothing is Stale', () => {
    expect(staleMaxOf('SST-5W', RULES)).toBe(5);
    const own = clone(RULES) as any;
    own.rules.find((r: any) => r.id === 'SST-5W').params.recent_breakout_max_sessions = { value: 9, label: 'HOUSE' };
    expect(staleMaxOf('SST-5W@2', own)).toBe(9);
    expect(staleMaxOf('SST-MO', own)).toBe(5);
    expect(staleMaxOf('SST-5W', null)).toBeNull();
    const at = (n: number) => base({ cross: { state: 'crossed', sessions_ago: n } });
    expect(sstHome(at(5), OK, 5)).toBe('other');
    expect(sstHome(at(6), OK, null)).toBe('other');
    expect(sstHome(at(6), OK, 9)).toBe('other');
  });
});

describe('sectionPage / headline on the build’s own replies', () => {
  const sec = (o: any, id: string): SstSection => o.sections.find((s: any) => s.section === id);
  it('correction: nothing open, one market-blocked row, the rest by reason', () => {
    const r = FX.correction as unknown as SstReply;
    const p1 = sectionPage(sec(r, '1'), r.regime, RULES);
    expect(p1.ready).toEqual([]);
    expect(p1.buy_ready).toEqual([]);
    expect(p1.market.map((x) => x.symbol)).toEqual(['EXEL']);
    expect(p1.folds.map((f) => [f.key, f.rows.map((x) => `${x.rule}|${x.symbol}`)])).toEqual([
      ['failed', ['SST-MO|CBOE', 'SST-5W|WTRG', 'SST-MO|WTRG']]]);
    const p2 = sectionPage(sec(r, '2'), r.regime, RULES);
    expect(p2.folds.map((f) => [f.key, f.rows.map((x) => x.symbol)])).toEqual([
      ['failed', ['VRDN']], ['wide_risk', ['REPL', 'SMMT']], ['forming', ['BRBR', 'ULCC']]]);
    const c = headlineCounts(r, RULES);
    expect(c).toEqual({ buy_ready: 0, ready: 0, market: 1, needs_deal_check: 0, by_reason: 12, folded: 13 });
    expect(headlineText(c)).toBe('Rows: 0 Buy-ready · 0 Ready · 13 folded (1 market-blocked · 12 by reason)');
  });
  it('no correction: the three Ready rows open, 13 folded; the deal-check fold is counted apart', () => {
    const r = FX.not_correction as unknown as SstReply;
    expect(headlineText(headlineCounts(r, RULES))).toBe('Rows: 0 Buy-ready · 3 Ready · 13 folded (13 by reason)');
    expect(sectionPage(sec(r, '1'), r.regime, RULES).ready.map((x) => x.symbol)).toEqual(['EXEL', 'CUZ', 'FAST']);
    const n = FX.needs_deal_check as unknown as SstReply;
    expect(headlineText(headlineCounts(n, RULES))).toBe('Rows: 0 Buy-ready · 0 Ready · 2 need a deal check · 1 folded (1 by reason)');
  });
  it('N: zero-count folds are not listed; a pool section has no page', () => {
    for (const k of ['correction', 'not_correction', 'f1_off', 'needs_deal_check'] as const) {
      const r = FX[k] as unknown as SstReply;
      for (const s of r.sections) for (const f of sectionPage(s, r.regime, RULES).folds) expect(f.rows.length).toBeGreaterThan(0);
    }
    const pool = (FX.correction.sections as any[]).find((s) => s.section === '5');
    expect(sectionPage(pool, CORR, RULES)).toEqual({ buy_ready: [], ready: [], market: [], needs_deal_check: [], folds: [], folded_n: 0 });
  });
  it('every shown row of sections 1–3 has exactly one home (nothing lost, nothing twice)', () => {
    for (const k of ['correction', 'not_correction', 'f1_off', 'needs_deal_check'] as const) {
      const r = FX[k] as unknown as SstReply;
      for (const s of r.sections) {
        if (s.legal_states.every((x) => x === 'pool')) continue;
        const p = sectionPage(s, r.regime, RULES);
        const placed = [...p.buy_ready, ...p.ready, ...p.market, ...p.needs_deal_check, ...p.folds.flatMap((f) => f.rows)];
        const served = [...s.buy_ready, ...s.ready, ...s.watch, ...s.forming];
        expect(placed.length).toBe(served.length);
        expect(new Set(placed.map((x) => `${x.rule}|${x.symbol}`)).size).toBe(served.length);
      }
    }
  });
});

// ── the page ───────────────────────────────────────────────────────────────────────────────────────────────────
describe('the page', () => {
  it('Ready open, every fold closed by default with its count, the headline says open vs folded', async () => {
    await mount();
    expect(screen.getByTestId('sst-headline').textContent).toBe('Rows: 0 Buy-ready · 3 Ready · 13 folded (13 by reason)');
    expect(within(screen.getByTestId('sst-group-1-ready')).getAllByTestId(/^sst-row-/)).toHaveLength(3);
    const t = screen.getByTestId('sst-fold-toggle-1-failed');
    expect(t.getAttribute('aria-expanded')).toBe('false');
    expect(t.textContent).toBe('▸ Failed (4)');
    expect(screen.queryByTestId('sst-fold-1-failed')).toBeNull();
    expect(screen.queryByTestId('sst-row-SST-MO-CBOE')).toBeNull();
    expect(screen.getByTestId('sst-folds-1').textContent).toContain('Folded (4):');
    fireEvent.click(t);
    await flush();
    const fold = screen.getByTestId('sst-fold-1-failed');
    expect(within(fold).getAllByTestId(/^sst-row-/).map((e) => e.getAttribute('data-testid'))).toEqual([
      'sst-row-SST-MO-CBOE', 'sst-row-SST-5W-WTRG', 'sst-row-SST-MO-WTRG', 'sst-row-SST-MO-GILD']);
    fireEvent.click(t);
    await flush();
    expect(screen.queryByTestId('sst-fold-1-failed')).toBeNull();
  });
  it('N: a folded row never appears in Ready — a served Ready row with a fold code is drawn at Watch in its fold', async () => {
    reply.sections[0].ready[1] = { ...reply.sections[0].ready[1], caps: [{ code: 'F2', text: 'extended 4.0%' }] };
    await mount();
    const ready = screen.getByTestId('sst-group-1-ready');
    expect(within(ready).queryByTestId('sst-row-SST-MO-CUZ')).toBeNull();
    expect(within(ready).getAllByTestId(/^sst-row-/)).toHaveLength(2);
    await openAll();
    const cuz = within(screen.getByTestId('sst-fold-1-extended')).getByTestId('sst-row-SST-MO-CUZ');
    expect(cuz.getAttribute('data-state')).toBe('watch');
    expect(within(cuz).queryByTestId('sst-limits')).toBeNull();
    expect(within(cuz).queryByTestId('sst-ready-line')).toBeNull();
    for (const f of screen.getAllByTestId(/^sst-fold-\d-(?!market)/)) {
      expect(f.querySelectorAll('[data-state="ready"], [data-state="buy_ready"]').length).toBe(0);
    }
  });
  it('the market-blocked list: closed, one line per ticker (link, rule, pivot, stop), no limits, no Ready words', async () => {
    reply = clone(FX.correction);
    await mount();
    const box = screen.getByTestId('sst-fold-1-market');
    const t = screen.getByTestId('sst-fold-toggle-1-market');
    expect(t.getAttribute('aria-expanded')).toBe('false');
    expect(t.textContent).toBe(`▸ Market-blocked (1) · ${MARKET_LINE}`);
    expect(within(box).queryByTestId(/^sst-mkt-/)).toBeNull();
    fireEvent.click(t);
    await flush();
    const line = within(box).getByTestId('sst-mkt-SST-5W-EXEL');
    const exel = (FX.correction.sections[0].watch as any[]).find((r) => r.symbol === 'EXEL');
    expect(line.textContent).toContain(`Pivot $${exel.pivot.toFixed(2)}`);
    expect(line.textContent).toContain(`Stop $${exel.stop.toFixed(2)}`);
    expect(line.textContent).not.toMatch(/Buy only above|Buy-ready|Trigger not hit|shares|armed/);
    expect(within(line).queryByTestId('sst-limits')).toBeNull();
    const a = within(line).getByTestId('sst-detail-link');
    expect(a.getAttribute('href')).toBe('/sepa/EXEL?from=sepa-short-term&from_q=view%3Dshort_term');
    fireEvent.click(a);
    expect(loc).toBe('/sepa/EXEL');
  });
  it('N: a market-blocked row never shows in Buy-ready, even when it arrives there', async () => {
    const r = withPools(FX.not_correction);
    const exel = r.sections[0].ready.shift();
    r.sections[0].buy_ready = [{ ...exel, state: 'buy_ready', market_only_block: true }];
    reply = r;
    await mount();
    expect(within(screen.getByTestId('sst-group-1-buy_ready')).queryAllByTestId(/^sst-row-/)).toHaveLength(0);
    expect(screen.queryByTestId('sst-row-SST-5W-EXEL')).toBeNull();
    await openAll();
    expect(screen.getByTestId('sst-mkt-SST-5W-EXEL').getAttribute('data-state')).toBe('watch');
    expect(document.querySelectorAll('[data-state="buy_ready"]').length).toBe(0);
  });
  it('N: zero-count folds render nothing', async () => {
    await mount();
    expect(screen.queryByTestId('sst-fold-1-market')).toBeNull();
    expect(screen.queryByTestId('sst-fold-toggle-1-deal')).toBeNull();
    expect(screen.queryByTestId('sst-fold-toggle-1-stale')).toBeNull();
    expect(screen.queryByTestId('sst-fold-toggle-1-other')).toBeNull();
    for (const b of screen.getAllByTestId(/^sst-fold-toggle-/)) expect(b.textContent).not.toMatch(/\(0\)/);
    cleanup();
    reply = clone(FX.needs_deal_check);
    await mount();
    expect(screen.queryByTestId('sst-folds-3')).toBeNull();
    expect(screen.queryByTestId('sst-folds-2')).toBeNull();
  });
  it('N: a row lacking reason codes goes to the Other fold, never Ready', async () => {
    reply.sections[1].ready = [{ ...reply.sections[1].watch[1], state: 'ready', caps: [], cross: null, reasons: [] }];
    reply.regime = { state: 'correction', banner: 'Market in correction.', market_only_n: 0 };
    await mount();
    const vrdn = reply.sections[1].ready[0];
    expect(within(screen.getByTestId('sst-group-2-ready')).queryAllByTestId(/^sst-row-/)).toHaveLength(0);
    fireEvent.click(screen.getByTestId('sst-fold-toggle-2-other'));
    await flush();
    const row = within(screen.getByTestId('sst-fold-2-other')).getByTestId(`sst-row-${vrdn.rule}-${vrdn.symbol}`);
    expect(row.getAttribute('data-state')).toBe('watch');
  });
  it('a row past the rule’s own recent-breakout number folds as Stale', async () => {
    const r = withPools(FX.not_correction);
    const g = r.sections[2].watch.find((x: any) => x.symbol === 'GILD');
    g.cross = { ...g.cross, sessions_ago: 6, lost_since_on: null };
    reply = r;
    await mount();
    fireEvent.click(screen.getByTestId('sst-fold-toggle-3-stale'));
    await flush();
    expect(within(screen.getByTestId('sst-fold-3-stale')).getByTestId('sst-row-SST-CH-LOW-GILD')).toBeTruthy();
  });
  it('folded tickers still open their SEPA detail', async () => {
    await mount();
    await openAll();
    const a = within(screen.getByTestId('sst-row-SST-PP-REPL')).getByTestId('sst-detail-link');
    expect(a.getAttribute('href')).toBe('/sepa/REPL?from=sepa-short-term&from_q=view%3Dshort_term');
    fireEvent.click(a);
    expect(loc).toBe('/sepa/REPL');
  });
});

describe('the chart toggle', () => {
  it('N: nothing chart-related loads on page load, even with every fold open', async () => {
    reply = clone(FX.correction);
    await mount();
    await openAll();
    expect(chartSpy).not.toHaveBeenCalled();
    expect(screen.queryByTestId('mock-chart')).toBeNull();
    for (const c of fetchSpy.mock.calls) expect([SST_PATH, SST_RULES_PATH, SST_DEALS_PATH].some((p) => String(c[0]).split('?')[0].endsWith(p))).toBe(true);
    expect(screen.getAllByTestId('sst-chart-toggle').length).toBeGreaterThan(5);
  });
  it('a tap mounts the rule chart for that row (rule, symbol); a second tap unmounts it', async () => {
    await mount();
    const cuz = screen.getByTestId('sst-row-SST-MO-CUZ');
    const t = within(cuz).getByTestId('sst-chart-toggle');
    expect(t.textContent).toBe('chart');
    fireEvent.click(t);
    expect((await within(cuz).findByTestId('mock-chart')).textContent).toBe('SST-MO|CUZ');
    expect(chartSpy).toHaveBeenLastCalledWith({ rule: 'SST-MO', symbol: 'CUZ' });
    expect(screen.getAllByTestId('mock-chart')).toHaveLength(1);
    fireEvent.click(t);
    await flush();
    expect(within(cuz).queryByTestId('mock-chart')).toBeNull();
  });
  it('the market-blocked line has it too', async () => {
    reply = clone(FX.correction);
    await mount();
    fireEvent.click(screen.getByTestId('sst-fold-toggle-1-market'));
    await flush();
    const line = screen.getByTestId('sst-mkt-SST-5W-EXEL');
    fireEvent.click(within(line).getByTestId('sst-chart-toggle'));
    expect((await within(line).findByTestId('mock-chart')).textContent).toBe('SST-5W|EXEL');
  });
  // Refix 2026-12-25: the pool charts (S1M / S5M / S5W: 50/150/200, S5W bands) and the Broken Trend chart (35 ours /
  // 50 / 150 / 200) are his line picks, so every pool row and every Broken Trend row gets the same toggle.
  it('every pool row (section 4) has a toggle; a tap mounts that row\'s own rule chart', async () => {
    reply = clone(FX.correction);
    await mount();
    const s4 = screen.getByTestId('sst-section-4');
    const rows = within(s4).getAllByTestId(/^sst-row-/);
    expect(rows.length).toBe((FX.correction.sections as any[]).find((x) => x.section === '4').pool.length);
    for (const r of rows) expect(within(r).getAllByTestId('sst-chart-toggle')).toHaveLength(1);
    const repl = screen.getByTestId('sst-row-SST-S5M-REPL');
    expect(within(repl).queryByTestId('mock-chart')).toBeNull();
    fireEvent.click(within(repl).getByTestId('sst-chart-toggle'));
    expect((await within(repl).findByTestId('mock-chart')).textContent).toBe('SST-S5M|REPL');
    expect(chartSpy).toHaveBeenLastCalledWith({ rule: 'SST-S5M', symbol: 'REPL' });
    expect(screen.getAllByTestId('mock-chart')).toHaveLength(1);
    fireEvent.click(within(repl).getByTestId('sst-chart-toggle'));
    await flush();
    expect(within(repl).queryByTestId('mock-chart')).toBeNull();
  });
  it('every Broken Trend row has a toggle; a tap mounts the SST-BT chart for that symbol', async () => {
    reply = clone(FX.correction);
    await mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    await flush();
    const rows = screen.getAllByTestId(/^sst-bt-row-/);
    expect(rows.length).toBeGreaterThan(0);
    for (const r of rows) expect(within(r).getAllByTestId('sst-chart-toggle')).toHaveLength(1);
    const first = rows[0];
    const sym = first.getAttribute('data-testid')!.replace('sst-bt-row-', '');
    fireEvent.click(within(first).getByTestId('sst-chart-toggle'));
    expect((await within(first).findByTestId('mock-chart')).textContent).toBe(`SST-BT|${sym}`);
    expect(chartSpy).toHaveBeenLastCalledWith({ rule: 'SST-BT', symbol: sym });
  });
  it('N: pool and Broken Trend rows load no chart until tapped, even opened', async () => {
    reply = clone(FX.correction);
    await mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    await openAll();
    expect(within(screen.getByTestId('sst-section-4')).getAllByTestId('sst-chart-toggle').length).toBeGreaterThan(0);
    expect(within(screen.getByTestId('sst-section-5')).getAllByTestId('sst-chart-toggle').length).toBeGreaterThan(0);
    expect(chartSpy).not.toHaveBeenCalled();
    expect(screen.queryByTestId('mock-chart')).toBeNull();
    expect(screen.queryByTestId('sst-chart')).toBeNull();
  });
  it('N: a pool-row chart never asks for another row\'s rule (each toggle is its own row\'s)', async () => {
    reply = clone(FX.correction);
    await mount();
    fireEvent.click(within(screen.getByTestId('sst-row-SST-S1M-VRDN')).getByTestId('sst-chart-toggle'));
    await flush();
    expect(chartSpy).toHaveBeenCalled();
    for (const c of chartSpy.mock.calls) expect(c[0]).toEqual({ rule: 'SST-S1M', symbol: 'VRDN' });
    expect(screen.getAllByTestId('mock-chart')).toHaveLength(1);
  });
});

describe('430 px', () => {
  it('every fold, line and chart box wraps: flex rows wrap, grid items shrink, nothing nowrap or fixed-width', async () => {
    reply = clone(FX.correction);
    reply.sections[0].watch[0].rule = 'X'.repeat(300);
    await mount();
    await openAll();
    for (const b of screen.getAllByTestId('sst-chart-toggle')) fireEvent.click(b);
    await flush();
    const view = screen.getByTestId('sst-view');
    const els = [view, ...Array.from(view.querySelectorAll('*'))].filter((x): x is HTMLElement => x instanceof HTMLElement);
    const bad: string[] = [];
    for (const el of els) {
      const s = el.style;
      const name = el.getAttribute('data-testid') || el.tagName;
      if (s.whiteSpace === 'nowrap') bad.push(`${name}: nowrap`);
      if (/^\d+px$/.test(s.width) || /^[1-9]\d*px$/.test(s.minWidth)) bad.push(`${name}: fixed width`);
      if (s.display === 'flex' && s.flexWrap !== 'wrap') bad.push(`${name}: flex row does not wrap`);
      if (el.parentElement?.style.display === 'grid' && (s.maxWidth !== '100%' || s.overflowWrap !== 'anywhere' || !/^0(px)?$/.test(s.minWidth))) {
        bad.push(`${name}: grid item does not shrink`);
      }
    }
    expect(bad).toEqual([]);
    expect(screen.getAllByTestId('mock-chart').length).toBeGreaterThan(5);
    for (const f of screen.getAllByTestId(/^sst-fold-\d-|^sst-folds-\d|^sst-chart$/)) {
      expect(f.style.maxWidth).toBe('100%');
      expect(f.style.overflowWrap).toBe('anywhere');
    }
  });
});

// ── the review date where the cleared names are (review round 2026-12-25) ─────────────────────────────────────
describe('the served deal words (row_text) on every row that has them', () => {
  const REVIEWED = { status: 'no_deal_found', row_text: 'no deal found as of 12-25', evidence_url: null, check: 'clear_reviewed' };
  it('the market-blocked one-line list prints the review date of a cleared name', async () => {
    reply = clone(FX.correction);
    reply.sections[0].watch.find((r: any) => r.symbol === 'EXEL').deal = REVIEWED;
    await mount();
    fireEvent.click(screen.getByTestId('sst-fold-toggle-1-market'));
    await flush();
    const line = screen.getByTestId('sst-mkt-SST-5W-EXEL');
    expect(within(line).getByTestId('sst-deal-line').textContent).toBe('no deal found as of 12-25');
    expect(within(line).queryByRole('link', { name: 'SEC filing' })).toBeNull();
  });
  it('a row prints row_text with no evidence link too; the SEC link only when one is served', async () => {
    const ready = reply.sections[0].ready;
    ready.find((r: any) => r.symbol === 'EXEL').deal = REVIEWED;
    ready.find((r: any) => r.symbol === 'FAST').deal = { status: 'confirmed_cash', row_text: 'cash deal pending', evidence_url: 'https://www.sec.gov/x' };
    await mount();
    const exel = screen.getByTestId('sst-row-SST-5W-EXEL');
    expect(within(exel).getByTestId('sst-deal-line').textContent).toBe('no deal found as of 12-25');
    expect(within(exel).queryByRole('link', { name: 'SEC filing' })).toBeNull();
    const fast = within(screen.getByTestId('sst-row-SST-5W-FAST')).getByTestId('sst-deal-line');
    expect(fast.textContent).toBe('cash deal pending · SEC filing');
    expect(within(fast).getByRole('link', { name: 'SEC filing' }).getAttribute('href')).toBe('https://www.sec.gov/x');
  });
  it('N: no row_text → nothing printed, on a row and on a market-blocked line, even with an evidence link', async () => {
    const r: any = clone(FX.correction);
    r.sections[0].watch.find((x: any) => x.symbol === 'EXEL').deal = { status: 'not_checked', row_text: null, evidence_url: 'https://www.sec.gov/x' };
    reply = r;
    await mount();
    fireEvent.click(screen.getByTestId('sst-fold-toggle-1-market'));
    await flush();
    const line = screen.getByTestId('sst-mkt-SST-5W-EXEL');
    expect(within(line).queryByTestId('sst-deal-line')).toBeNull();
    expect(within(line).queryByRole('link', { name: 'SEC filing' })).toBeNull();
    cleanup();
    reply = withPools(FX.not_correction);
    for (const x of reply.sections[0].ready) x.deal = x.symbol === 'EXEL' ? { status: 'not_checked', row_text: '', evidence_url: 'https://www.sec.gov/x' } : null;
    await mount();
    for (const s of ['EXEL', 'FAST']) {
      const row = screen.getByTestId(`sst-row-SST-5W-${s}`);
      expect(within(row).queryByTestId('sst-deal-line')).toBeNull();
      expect(within(row).queryByRole('link', { name: 'SEC filing' })).toBeNull();
    }
  });
});
