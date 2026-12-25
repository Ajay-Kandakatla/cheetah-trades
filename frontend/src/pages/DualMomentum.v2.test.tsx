/* Dual Momentum page, v2 behind the backend's DM_V2_ON (spec 2026-12-24 §5.1, WP-C).
 *
 * FLAG OFF: the DOM of the page for a v1 payload (no `served_version`) is byte-identical to the DOM captured from the
 * UNTOUCHED page before any WP-C edit (__fixtures__/dm_v1_dom_golden_2026_12_24.json: top picks, the ⓘ text, the full
 * universe with a null `beats_spy` row, and the no-pick card).
 * V2 (fixtures dumped from the real engine through the real page route, backend test_dm_surfaces_v2_2026_12_24.py):
 * the corrected ⓘ text (SPY is not the bill hurdle), SPY and the bill over the same dates, the order note, the engine's
 * status per row, the research section when the market is not risk-on, and Needs a deal check. NEGATIVES: a v1
 * payload never shows a v2 word; a v2 research payload never shows the v1 "defensive" sentence or a pick; a needs-a-
 * deal-check name is never in the picks table; the status text is the engine's codes, never recomputed.
 */
import { cleanup, render, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DualMomentumPage, dmStatusText } from './DualMomentum';
import PAGE_V1 from './__fixtures__/dm_page_v1_2026_12_24.json';
import GOLDEN from './__fixtures__/dm_v1_dom_golden_2026_12_24.json';
import V2_ON from './__fixtures__/dm_page_v2_risk_on_2026_12_24.json';
import V2_RESEARCH from './__fixtures__/dm_page_v2_research_2026_12_24.json';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const serve = (payload: unknown) =>
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => clone(payload) })));
const mount = () => render(<MemoryRouter><DualMomentumPage /></MemoryRouter>);
const V2_WORDS = ['Treasury bill', 'Needs a deal check', 'Research only', 'Order: old blend', 'Status'];

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('flag off: the v1 DOM is the untouched capture', () => {
  it('top picks, the ⓘ text and the full universe (null beats_spy row included)', async () => {
    serve(PAGE_V1);
    const a = mount();
    await waitFor(() => a.getByText('AAA'));
    expect(a.container.innerHTML).toBe(GOLDEN.page);
    a.getByLabelText('What is Dual Momentum?').click();
    await waitFor(() => a.getByRole('dialog'));
    expect(document.body.innerHTML).toBe(GOLDEN.page_info);
    a.getByLabelText('What is Dual Momentum?').click();
    await waitFor(() => { if (a.queryByRole('dialog')) throw new Error('open'); });
    a.getByText('Show full universe').click();
    await waitFor(() => a.getByText('EEE'));
    expect(a.container.innerHTML).toBe(GOLDEN.page_all);
    for (const w of V2_WORDS) expect(a.container.textContent).not.toContain(w);
  });

  it('the no-pick card', async () => {
    serve({ ...clone(PAGE_V1), picks: [], regime: { spy_return_12m: -3.2, risk_on: false, label: 'DEFENSIVE — x' } });
    const c = mount();
    await waitFor(() => c.getByText('No picks'));
    expect(c.container.innerHTML).toBe(GOLDEN.page_empty);
  });

  it('NEGATIVE: a v1 payload that says served_version "v1" is still the v1 DOM', async () => {
    serve({ ...clone(PAGE_V1), served_version: 'v1' });
    const a = mount();
    await waitFor(() => a.getByText('AAA'));
    expect(a.container.innerHTML).toBe(GOLDEN.page);
  });
});

describe('v2', () => {
  it('risk-on: SPY and the bill over the same dates, the order note, the engine status, the deal-check list', async () => {
    serve(V2_ON);
    const a = mount();
    await waitFor(() => a.getAllByText('ZAA'));
    expect(a.getByTestId('dm-v2-spy').textContent).toContain(`SPY · ${V2_ON.gate_label}`);
    expect(a.getByTestId('dm-v2-bill').textContent).toContain('Treasury bill');
    expect(a.getByTestId('dm-v2-order-note').textContent).toBe(V2_ON.order_note);
    expect(a.getByTestId('dm-status-ZAA').textContent).toBe('eligible');
    const ndc = a.getByTestId('dm-v2-needs-deal-check');
    expect(within(ndc).getAllByText('ZCC').length).toBeGreaterThan(0);
    expect(ndc.textContent).toContain(`Needs a deal check (${V2_ON.needs_deal_check_count})`);
    // NEGATIVE: the deal-check name is not in the picks table, and v1's "abs" flag is never drawn
    const picksTable = a.container.querySelector('.dm-results > .dm-table-wrap table') as HTMLElement;
    expect(within(picksTable).queryByText('ZCC')).toBeNull();
    expect(a.container.querySelector('[title="12m return positive"]')).toBeNull();
    expect(a.container.querySelector('[title="Above the Treasury bill over the same dates"]')).not.toBeNull();
    expect(a.queryByTestId('dm-v2-research')).toBeNull();
  });

  it('the corrected ⓘ text: SPY is a benchmark, the bill is the hurdle', async () => {
    serve(V2_ON);
    const a = mount();
    await waitFor(() => a.getAllByText('ZAA'));
    a.getByLabelText('What is Dual Momentum?').click();
    const dlg = await waitFor(() => a.getByRole('dialog'));
    expect(dlg.textContent).toContain('beat the Treasury bill over the same dates');
    expect(dlg.textContent).toContain('It is not a gate');
    expect(dlg.textContent).not.toContain('We approximate the risk-free');
  });

  it('market not known: research names under the served header, never picks, no v1 defensive sentence', async () => {
    serve(V2_RESEARCH);
    const a = mount();
    await waitFor(() => a.getByTestId('dm-v2-research'));
    const r = a.getByTestId('dm-v2-research');
    expect(r.textContent).toContain(V2_RESEARCH.research_header as string);
    expect(within(r).getAllByText('ZAA').length).toBeGreaterThan(0);
    expect(a.getByTestId('dm-v2-no-picks').textContent).toContain(V2_RESEARCH.research_header as string);
    expect(a.container.textContent).not.toContain('SPY 12m return is negative');
    expect(within(r).getAllByText('—').length).toBeGreaterThan(0);          // unranked
  });

  it('NEGATIVE: no house session (Dot R2, 2026-12-25) shows NOT KNOWN, never the green risk-on banner, no picks', async () => {
    const label = 'NOT KNOWN — the last market session could not be read, so stale prices cannot be ruled out';
    serve({ ...clone(V2_RESEARCH), picks: [], research: [], needs_deal_check: [], needs_deal_check_count: 0,
      research_header: 'Research only: market state not known',
      regime: { ...clone(V2_RESEARCH).regime, state: 'unknown', risk_on: false, reason: 'session_not_read', label } });
    const a = mount();
    await waitFor(() => a.getByText(label));
    const banner = a.container.querySelector('.dm-regime') as HTMLElement;
    expect(banner.className).not.toContain('dm-regime--on');
    expect(a.getByTestId('dm-v2-no-picks').textContent).toContain('market state not known');
    expect(a.queryByTestId('dm-v2-research')).toBeNull();
    expect(a.container.textContent).not.toContain('RISK-ON');
    expect(a.container.textContent).not.toContain('defensive regime');
  });

  it('NEGATIVE: the full universe shows the engine reasons, blocked names included', async () => {
    serve(V2_ON);
    const a = mount();
    await waitFor(() => a.getAllByText('ZAA'));
    a.getByText('Show full universe').click();
    await waitFor(() => a.getAllByText('ZTW'));
    expect(a.getByTestId('dm-status-ZTW').textContent).toBe('blocked: tripwire');
    expect(a.getByTestId('dm-status-XLK').textContent).toBe('blocked: etf');
    expect(a.getByTestId('dm-status-MOD').textContent).toBe('blocked: deal');
    expect(a.getByTestId('dm-status-ZCC').textContent).toBe('needs a deal check');
  });

  it('dmStatusText prints the served codes and never invents a status', () => {
    expect(dmStatusText({ status: 'unknown', reasons: ['bill_not_loaded'] })).toBe('not known: bill_not_loaded');
    expect(dmStatusText({ status: 'eligible', reasons: [] })).toBe('eligible');
    expect(dmStatusText({})).toBe('—');
    expect(dmStatusText({ status: 'odd', reasons: ['x'] })).toBe('odd: x');
  });
});
