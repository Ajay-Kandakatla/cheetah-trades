/* 📐 SEPA Short Term — section 5, Broken Trend Recovery (spec v2.1 §1.7, BT §2). Negative cases marked N.
 * The reply is the WP-4 build's own (components/__fixtures__/sst_2026_12_24.json). */
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { BrokenTrendSection } from './BrokenTrendSection';
import { BT_ANY, BT_EITHER, btChips, btGroups, parseRules, type SstReply, type SstSection } from '../lib/sepaShortTerm';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const REPLY = () => clone(FX.correction) as unknown as SstReply;
const RULES = parseRules(clone(FX.rules));
const bt = (r: SstReply) => r.sections.find((s) => s.section === '5') as SstSection;

afterEach(cleanup);

function mount(section?: SstSection, rules = RULES) {
  const r = REPLY();
  // A router since 2026-12-24: each ticker is a link to the SEPA detail page (his ask).
  render(<MemoryRouter><BrokenTrendSection section={section ?? bt(r)} reply={r} rules={rules} /></MemoryRouter>);
}

describe('Broken Trend section', () => {
  it('closed by default; the "not a setup" line and the ours label always show', () => {
    mount();
    expect(screen.getByTestId('sst-bt-toggle').getAttribute('aria-expanded')).toBe('false');
    expect(screen.queryByTestId('sst-bt-row-ONDS')).toBeNull();
    expect(screen.getByTestId('sst-bt-not-setup').textContent).toBe('A reclaim is not a setup. It needs a pivot and a stop.');
    expect(screen.getByTestId('sst-bt-ours').textContent).toBe('The 35-day average is our experimental metric, not a Minervini rule.');
  });
  it('N: the ours label never calls the fast average a Minervini rule, even with the rules missing', () => {
    mount(undefined, null);
    expect(screen.getByTestId('sst-bt-ours').textContent).toMatch(/our experimental metric, not a Minervini rule/);
  });
  it('opened: sections in BT order with the served words; ONDS in section 1, "Not a SEPA buy", RS 8 printed', () => {
    mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const s1 = screen.getByTestId('sst-bt-group-1');
    expect(s1.textContent).toContain('Reversal under a falling 200-day');
    expect(s1.textContent).toContain('Under a falling 200-day average. Not a SEPA buy.');
    const onds = within(s1).getByTestId('sst-bt-row-ONDS');
    expect(onds.textContent).toContain('RS 8');
    expect(onds.getAttribute('data-state')).toBe('pool');
    expect(screen.getByTestId('sst-bt-row-COMP').textContent).toContain('RS 68');
  });
  it('N: rows are pool only — no pivot, stop, buy limit, Ready or Buy-ready words in a closed row', () => {
    mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    for (const el of screen.getAllByTestId(/^sst-bt-row-/)) {
      expect(el.getAttribute('data-state')).toBe('pool');
      expect(el.textContent).not.toMatch(/Pivot|Stop \$|Buy only above|No higher than|Ready|Buy-ready|Trigger not hit/);
      // 2026-12-24: the one /sepa/ link is the ticker → its SEPA detail page (his ask); no other ticker-page link.
      const sepa = Array.from(el.querySelectorAll('a[href*="/sepa/"]'));
      expect(sepa.map((a) => a.getAttribute('href'))).toEqual([`/sepa/${el.getAttribute('data-testid')!.replace('sst-bt-row-', '')}`]);
    }
  });
  it('a row links to its own setup row in sections 1–3, or says no setup yet', () => {
    mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const cxw = screen.getByTestId('sst-bt-row-CXW');
    expect(within(cxw).getByRole('link', { name: /Mid cheat/ }).getAttribute('href')).toBe('#sst-SST-CH-MID-CXW');
    expect(cxw.textContent).toMatch(/Setup row: Mid cheat \(the classic cheat\) · Watch/);
    expect(within(screen.getByTestId('sst-bt-row-ONDS')).getByTestId('sst-no-setup').textContent).toBe('no setup yet');
  });
  it('details open the served facts; a null field prints unknown and its reason', () => {
    mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const cxw = screen.getByTestId('sst-bt-row-CXW');
    fireEvent.click(within(cxw).getByRole('button', { name: /details/ }));
    const facts = within(cxw).getByTestId('sst-bt-facts').textContent ?? '';
    expect(facts).toContain('volume · last_day: unknown (half_day)');
    expect(facts).toMatch(/reclaim · 35 · kind: SMA/);
    expect(facts).toContain('base · title: Base levels, not an entry');
  });
  it('chips re-sort the listed names; a name that is a skip at the chosen chips is counted, not listed', () => {
    const s = bt(REPLY());
    const c = btChips(s.pool);
    const onds = s.pool.find((r) => r.symbol === 'ONDS')!;
    const other = c.w.find((x) => x !== c.wOpen)!;
    for (const l of c.l) onds.by_chip![other][l] = 'no_recent_reclaim';
    mount(s);
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    expect(screen.getByTestId('sst-bt-row-ONDS')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: other }));
    expect(screen.queryByTestId('sst-bt-row-ONDS')).toBeNull();
    const want = btGroups(s.pool, other, c.lOpen, BT_EITHER, BT_ANY).notListed;
    expect(want).toBeGreaterThan(0);
    expect(screen.getByText(new RegExp(`Not listed at these chips: ${want}\\.`))).toBeTruthy();
  });
  it('the average control lists the served averages as SMA; template control filters by passed count', () => {
    mount();
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const avg = screen.getByTestId('sst-bt-avg') as HTMLSelectElement;
    expect(Array.from(avg.options).map((o) => o.textContent)).toEqual(['either', '35-day SMA', '50-day SMA']);
    const before = screen.getAllByTestId(/^sst-bt-row-/).length;
    const passed = screen.getByTestId('sst-bt-passed') as HTMLSelectElement;
    fireEvent.change(passed, { target: { value: passed.options[1].value } });
    expect(screen.queryAllByTestId(/^sst-bt-row-/).length).toBeLessThan(before);
    expect(screen.queryByTestId('sst-bt-row-ONDS')).toBeNull();
  });
});
