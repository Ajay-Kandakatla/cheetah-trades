/* 📐 SEPA Short Term — the switch and the view (spec sepa_short_term v2.1 §1–§3, §7 WP-5). Negative cases marked N.
 * fetch is stubbed; the replies are the WP-4 build's own (components/__fixtures__/sst_2026_12_24.json, trimmed). */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/sst_2026_12_24.json';
import { SepaShortTerm, SepaViewGate } from './SepaShortTerm';
import { SST_DEALS_PATH, SST_FILTERS_KEY, SST_PATH, SST_RULES_PATH } from '../lib/sepaShortTerm';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const withPools = (r: typeof FX.not_correction) => {
  const o = clone(r) as any;
  o.sections = [...o.sections, ...clone(FX.correction.sections).filter((s: any) => ['4', '5'].includes(s.section))];
  return o;
};
const memStorage = (): Storage => {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), getItem: (k) => (m.has(k) ? m.get(k)! : null),
    key: (i) => Array.from(m.keys())[i] ?? null, removeItem: (k) => { m.delete(k); }, setItem: (k, v) => { m.set(k, String(v)); },
  };
};

let reply: unknown = FX.correction;
let status = 200;
let fetchSpy: ReturnType<typeof vi.fn>;
const calls = (path: string) => fetchSpy.mock.calls.map((c) => String(c[0])).filter((u) => u.split('?')[0].endsWith(path));
const viewCalls = () => calls(SST_PATH);

beforeEach(() => {
  reply = FX.correction;
  status = 200;
  vi.stubGlobal('localStorage', memStorage());
  fetchSpy = vi.fn(async (u: string) => {
    const path = String(u).split('?')[0];
    const ok = (body: unknown, st = 200) => ({ ok: st < 400, status: st, json: async () => body, text: async () => '' } as unknown as Response);
    if (path.endsWith(SST_RULES_PATH)) return ok(FX.rules);
    if (path.endsWith(SST_DEALS_PATH)) return ok(FX.deals);
    if (path.endsWith(SST_PATH)) return ok(typeof reply === 'function' ? (reply as (u: string) => unknown)(u) : clone(reply), status);
    return ok(null);
  });
  vi.stubGlobal('fetch', fetchSpy);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

let loc = '';
function Probe() { const l = useLocation(); loc = l.pathname + l.search; return null; }
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
/** 2026-12-25 [his ask "hoping the list is more tighter"]: Watch rows now sit in closed folds; open them all. */
async function openFolds() {
  for (const b of screen.queryAllByTestId(/^sst-fold-toggle-/)) if (b.getAttribute('aria-expanded') !== 'true') fireEvent.click(b);
  await flush();
}

function mountGate(entry = '/sepa') {
  render(
    <MemoryRouter initialEntries={[entry]}>
      <Probe />
      <SepaViewGate strict={<div data-testid="strict-page">STRICT</div>} />
    </MemoryRouter>,
  );
}
function mountView() {
  render(<MemoryRouter initialEntries={['/sepa?view=short_term']}><SepaShortTerm /></MemoryRouter>);
}

describe('the switch on /sepa', () => {
  it('N: unused, the strict page renders exactly as given and the research view never loads', async () => {
    mountGate();
    await flush();
    expect(screen.getByTestId('strict-page').textContent).toBe('STRICT');
    expect(screen.queryByTestId('sst-view')).toBeNull();
    expect(viewCalls().length).toBe(0);
    expect(calls(SST_RULES_PATH).length).toBe(0);
    expect(screen.getByTestId('sepa-view-strict').getAttribute('aria-pressed')).toBe('true');
  });
  it('switching opens /sepa?view=short_term, and back drops the parameter', async () => {
    mountGate('/sepa#x');
    fireEvent.click(screen.getByTestId('sepa-view-short_term'));
    await flush();
    expect(loc).toBe('/sepa?view=short_term');
    expect(screen.queryByTestId('strict-page')).toBeNull();
    expect(screen.getByTestId('sst-view')).toBeTruthy();
    fireEvent.click(screen.getByTestId('sepa-view-strict'));
    await flush();
    expect(loc).toBe('/sepa');
    expect(screen.getByTestId('strict-page')).toBeTruthy();
  });
  it('N: an unknown view value is the strict default', async () => {
    mountGate('/sepa?view=nonsense');
    await flush();
    expect(screen.getByTestId('strict-page')).toBeTruthy();
    expect(viewCalls().length).toBe(0);
  });
});

describe('the view — market in correction', () => {
  it('banner up, sections 1–3 still listed, nothing above Watch, the market-only row says so', async () => {
    mountView();
    await flush();
    const banner = await screen.findByTestId('sst-banner');
    expect(banner.textContent).toContain('Market in correction. Watch only. The live setup scans sit out.');
    expect(banner.textContent).toMatch(/3 row\(s\) kept at Watch by the market alone/);
    await openFolds();
    for (const n of ['1', '2', '3']) {
      const s = screen.getByTestId(`sst-section-${n}`);
      expect(within(s).getAllByText(/^(Watch|Forming)$/).length).toBeGreaterThan(0);
      expect(s.querySelectorAll('[data-state="ready"], [data-state="buy_ready"]').length).toBe(0);
      expect(within(screen.getByTestId(`sst-group-${n}-ready`)).queryAllByTestId(/^sst-row-/).length).toBe(0);
      expect(within(screen.getByTestId(`sst-group-${n}-buy_ready`)).queryAllByTestId(/^sst-row-/).length).toBe(0);
    }
    // 2026-12-25: the row only the market holds is a line of the closed market-blocked list, never a full row.
    expect(within(screen.getByTestId('sst-folds-1')).getAllByTestId(/^sst-row-/).length).toBeGreaterThan(0);
    expect(screen.queryByTestId('sst-row-SST-5W-EXEL')).toBeNull();
    expect(screen.getByTestId('sst-fold-1-market').textContent).toContain('only the market holds these');
    const exel = screen.getByTestId('sst-mkt-SST-5W-EXEL');
    expect(exel.getAttribute('data-state')).toBe('watch');
    expect(exel.textContent).not.toMatch(/state_uncapped|Buy only above/);
    expect(within(exel).queryByTestId('sst-ready-line')).toBeNull();
    expect(screen.queryByTestId('sst-ready-line')).toBeNull();
    expect(screen.queryByTestId('sst-limits')).toBeNull();
  });
  it('N: a Ready row that slips through under a correction banner is still drawn at Watch', async () => {
    const r = clone(FX.correction) as any;
    const okS1 = clone(FX.not_correction.sections[0]) as any;
    r.sections[0].ready = okS1.ready;
    reply = r;
    mountView();
    await flush();
    await screen.findByTestId('sst-banner');
    await openFolds();
    expect(document.querySelectorAll('[data-state="ready"], [data-state="buy_ready"]').length).toBe(0);
    expect(screen.queryByTestId('sst-ready-line')).toBeNull();
    expect(screen.queryByTestId('sst-limits')).toBeNull();
    // 2026-12-25: technically Ready (served uncapped) under a correction = the market-blocked list, drawn at Watch.
    expect(screen.queryByTestId('sst-row-SST-MO-CUZ')).toBeNull();
    expect(screen.getByTestId('sst-mkt-SST-MO-CUZ').getAttribute('data-state')).toBe('watch');
    expect(within(screen.getByTestId('sst-group-1-buy_ready')).queryAllByTestId(/^sst-row-/).length).toBe(0);
  });
});

describe('the view — no correction', () => {
  beforeEach(() => { reply = withPools(FX.not_correction); });
  it('Ready rows print "Trigger not hit", buy only above $X and the limits, never the words Buy-ready', async () => {
    mountView();
    await flush();
    const cuz = await screen.findByTestId('sst-row-SST-MO-CUZ');
    expect(cuz.getAttribute('data-state')).toBe('ready');
    expect(within(cuz).getByTestId('sst-ready-line').textContent).toBe('Trigger not hit');
    expect(cuz.textContent).toMatch(/Buy only above \$\d+\.\d\d/);
    expect(cuz.textContent).toMatch(/No higher than \$\d+\.\d\d \(UNMEASURED cap in R\)/);
    expect(cuz.textContent).toMatch(/Skip if the spread is over \$\d+\.\d\d \(UNMEASURED\)/);
    expect(cuz.textContent).toContain('Spread: not checked');
    expect(cuz.textContent).not.toMatch(/Buy-ready/);
    expect(screen.queryByTestId('sst-banner')).toBeNull();
  });
  it('N: a stop over 10% away sits in Watch with its reason and no buy limits', async () => {
    mountView();
    await flush();
    await screen.findByTestId('sst-row-SST-MO-CUZ');
    await openFolds();
    const cboe = await screen.findByTestId('sst-row-SST-MO-CBOE');
    expect(cboe.getAttribute('data-state')).toBe('watch');
    expect(cboe.textContent).toMatch(/stop 12\.2% away, over 10%/);
    expect(within(cboe).queryByTestId('sst-limits')).toBeNull();
  });
  it('N: no order, alert, watchlist or trade control; the only ticker-page links are the symbols (to their SEPA detail)', async () => {
    mountView();
    await flush();
    await screen.findByTestId('sst-row-SST-MO-CUZ');
    fireEvent.click(screen.getByTestId('sst-bt-toggle'));
    const view = screen.getByTestId('sst-view');
    for (const b of Array.from(view.querySelectorAll('button'))) {
      expect(b.textContent ?? '').not.toMatch(/order|alert|buy|sell|trade|watchlist|☆|★/i);
    }
    for (const a of Array.from(view.querySelectorAll('a'))) {
      const href = a.getAttribute('href') ?? '';
      // 2026-12-24 (his ask): a symbol opens the strict list's SEPA detail page, `/sepa/<SYMBOL>`; nothing else does.
      if (href.startsWith('/sepa/')) {
        expect(a.getAttribute('data-testid')).toBe('sst-detail-link');
        // 2026-12-26: plus where he came from, so a new tab's back button returns to this view; no other query.
        expect(href).toBe(`/sepa/${encodeURIComponent(a.textContent ?? '')}?from=sepa-short-term&from_q=view%3Dshort_term`);
        expect(href).not.toMatch(/\/sepa\/candidate|#/);
        continue;
      }
      expect(href.startsWith('#') || /^https:\/\/(www|data)\.sec\.gov\//.test(href)).toBe(true);
    }
    expect(view.textContent).not.toMatch(/b[o]unce/i);
  });
  it('the served count line and the rules refs show per section', async () => {
    mountView();
    await flush();
    expect((await screen.findByTestId('sst-count-1')).textContent).toBe(FX.not_correction.sections[0].count_line);
  });
  it('section 4 pool rows point at their own pattern row, or say no setup yet', async () => {
    mountView();
    await flush();
    const s4 = await screen.findByTestId('sst-section-4');
    const repl = within(s4).getByTestId('sst-row-SST-S5M-REPL');
    expect(repl.getAttribute('data-state')).toBe('pool');
    expect(within(repl).getByRole('link', { name: /Power Play/ }).getAttribute('href')).toBe('#sst-SST-PP-REPL');
    expect(within(repl).queryByTestId('sst-limits')).toBeNull();
    expect(repl.textContent).toContain('possible split');
    const lind = within(s4).getByTestId('sst-row-SST-S5M-LIND');
    expect(within(lind).getByTestId('sst-no-setup').textContent).toBe('no setup yet');
  });
});

describe('the view — switches', () => {
  it('flipping a switch re-asks with it, remembers it, and never rebuilds anything else', async () => {
    mountView();
    await flush();
    await screen.findByTestId('sst-banner');
    expect(viewCalls()[0]).not.toContain('F1=');
    reply = (u: string) => (u.includes('F1=false') ? withPools(FX.f1_off as any) : clone(FX.correction));
    fireEvent.click(screen.getByTestId('sst-switch-F1'));
    await flush();
    expect(viewCalls().at(-1)).toContain('F1=false');
    expect(JSON.parse(localStorage.getItem(SST_FILTERS_KEY)!)).toEqual({ F1: false });
    await screen.findByTestId('sst-fold-toggle-1-deal');
    await openFolds();
    const brze = await screen.findByTestId('sst-row-SST-5W-BRZE');
    expect(brze.getAttribute('data-state')).toBe('watch');
    expect(brze.textContent).toContain('cash deal pending');
    expect(within(brze).getByRole('link', { name: 'SEC filing' }).getAttribute('href')).toMatch(/^https:\/\/www\.sec\.gov\//);
    const sgry = screen.getByTestId('sst-row-SST-5W-SGRY');
    expect(sgry.getAttribute('data-state')).toBe('watch');
    expect(sgry.textContent).not.toMatch(/pinned/i);
  });
  it('N: with F1 off no cash-deal name is Ready or Buy-ready', async () => {
    reply = withPools(FX.f1_off as any);
    mountView();
    await flush();
    await screen.findByTestId('sst-section-1');
    await openFolds();
    expect(within(screen.getByTestId('sst-fold-1-deal')).getByTestId('sst-row-SST-5W-BRZE')).toBeTruthy();
    for (const el of Array.from(document.querySelectorAll('[data-state="ready"], [data-state="buy_ready"]'))) {
      expect(el.textContent).not.toMatch(/cash deal/);
    }
  });
  it('the switch labels are the served rule titles; risk and the market have no switch', async () => {
    mountView();
    await flush();
    await screen.findByTestId('sst-banner');
    expect(screen.getByTestId('sst-switch-F3').parentElement!.textContent).toBe('Hide · RS 70 or more');
    expect(screen.queryByTestId('sst-switch-F6')).toBeNull();
    expect(screen.queryByTestId('sst-switch-REGIME')).toBeNull();
    expect(screen.getByText(/have no switch/)).toBeTruthy();
  });
});

describe('the view — load states', () => {
  it('N: an HTTP failure is an error with a retry, never an empty list', async () => {
    status = 500;
    mountView();
    await flush();
    const err = await screen.findByTestId('sst-error');
    expect(err.textContent).toMatch(/error, not an empty list/);
    expect(screen.queryByTestId('sst-section-1')).toBeNull();
    status = 200;
    fireEvent.click(within(err).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(await screen.findByTestId('sst-section-1')).toBeTruthy();
  });
  it('N: a served error state and an unparseable reply are errors too', async () => {
    reply = { state: 'error', reason: 'no SEPA scan on file', sections: null, header: 'H' };
    mountView();
    await flush();
    expect((await screen.findByTestId('sst-error')).textContent).toContain('no SEPA scan on file');
    cleanup();
    reply = { state: 'ready', sections: 'nope' };
    mountView();
    await flush();
    expect(await screen.findByTestId('sst-error')).toBeTruthy();
  });
  it('warming re-asks until the list is built', async () => {
    let n = 0;
    reply = () => (++n < 2 ? { state: 'warming', header: 'Research. Unmeasured. Not the strict 8/8 list.', sections: null } : clone(FX.correction));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mountView();
    await flush();
    expect(screen.getByTestId('sst-warming')).toBeTruthy();
    await act(async () => { vi.advanceTimersByTime(5000); });
    await flush();
    expect(await screen.findByTestId('sst-section-1')).toBeTruthy();
    expect(n).toBe(2);
  });
  it('N: market state unknown caps nothing and says so', async () => {
    const r = withPools(FX.not_correction) as any;
    r.regime = { state: 'unknown', banner: 'market state unknown', market_only_n: 0 };
    reply = r;
    mountView();
    await flush();
    expect((await screen.findByTestId('sst-banner')).textContent).toContain('market state unknown');
    expect(screen.getByTestId('sst-row-SST-MO-CUZ').getAttribute('data-state')).toBe('ready');
  });
  it('the served header is the fixed line under the title', async () => {
    mountView();
    await flush();
    expect((await screen.findByTestId('sst-header')).textContent).toBe('Research. Unmeasured. Not the strict 8/8 list.');
  });
});
