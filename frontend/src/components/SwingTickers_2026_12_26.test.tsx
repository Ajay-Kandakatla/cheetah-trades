/* The ticker opens its SEPA page on SEPA Short Term, Antonacci, BNF, Dual Momentum, Chart Patterns and High Beta
 * (2026-12-26). Ajay: "Whenever I see a ticker I need it to go to our details or ticker on SEPA please IN all these tabs."
 * Every place gets the same checks with the real navSource and a stand-in detail page: a plain click, the way back, a new
 * tab with only the address, Cmd / Ctrl / Shift / middle click left to the browser, a real focusable link for Enter, and
 * no click reaching the box around it. jsdom does not turn Enter into a click, so Enter is proven by what a browser needs:
 * an <a href> in the tab order whose keydown nobody cancels. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter, Route, Routes, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ANT from './__fixtures__/antonacci_2026_12_24.json';
import DMN from './__fixtures__/dm_next_in_line_2026_12_19.json';
import HB from './__fixtures__/high_beta_board_2026_10_14.json';
import { AntonacciCard, AntonacciChart } from './AntonacciCard';
import { AntonacciFunds } from './AntonacciFunds';
import { AntonacciIndustries } from './AntonacciIndustries';
import { AntonacciTop10 } from './AntonacciTop10';
import { AntonacciUniverse } from './AntonacciUniverse';
import BnfDipTab from './BnfDipTab';
import { SstSymbolLink } from './BrokenTrendSection';
import DualMomentumNextInLine from './DualMomentumNextInLine';
import HighBetaBoardNote from './HighBetaBoardNote';
import { PatternMatchCards } from './PatternMatchCards';
import { SstRuleChart } from './SstRuleChart';
import { PatternsBoard } from '../pages/PatternsPage';
import { ANTONACCI_TITLE, antFunds } from '../lib/antonacci';
import { resolveBack } from '../lib/navSource';

const V = vi.hoisted(() => {
  const m = { symbol: 'MTCH', pattern: 'double_bottom', status: 'confirmed', neckline: 10, pattern_low: 8, target: 12, stop: 7,
    last_close: 10.5, bars_since_confirm: 1, lows: [] };
  return {
    match: { symbol: 'MTCH', matches: [m], no_match: false, sepa: { rs_rank: 70, stage: 2 } },
    odd: { symbol: '^VIX', matches: [{ ...m, symbol: '^VIX' }], no_match: false, sepa: { rs_rank: 60, stage: 2 } },
  };
});
vi.mock('../hooks/usePatternVerdicts', () => ({
  usePatternVerdicts: () => ({ verdicts: new Map<string, unknown>([['MTCH', V.match], ['^VIX', V.odd]]), generatedAt: 1789000000 }),
}));

const clone = <T,>(x: T): any => JSON.parse(JSON.stringify(x));
const G = ANT.good as any;
const fundRow = (symbol: string, group: string, name: string) => ({
  symbol, group, group_name: name, scope: 'narrow', trend_since: '2026-11-30', trend_since_on_or_before: false,
  mom_12_1: 0.5, spy_12_1: 0.045, stop: 48.79, dist_to_stop_pct: 20.5, mapped_label: null, holdings: 'unverified',
});
const FUNDS = { as_of: '2026-12-24', reason: null, text: 'Funds only.', rows: [fundRow('BUG', 'cyber', 'Cybersecurity'), fundRow('HACK', 'cyber', 'Cybersecurity')],
  stale: [{ symbol: 'KRE', state: 'stale', reason: 'last bar is old' }], not_in_cache: ['XYZ', '^VIX'] };
const TOP = { rows: [{ rank: 1, symbol: 'ZZTA', group: 'Biotech', fund: 'XBI', group_note: 'our label', close: 50, buy_above: 53, stop: 49, risk_pct: 7,
  to_go_pct: 5, setup: 'Five-week base', setup_state: 'ready', status: 'ready', deal_text: 'deal not checked', split_text: 'split history not proven' }] };
const BNF = { status: 'ready', tab: 'bnf_dip', headline: 'x', thresholds: {}, sections: [], counts: {}, lines: {}, rows: [],
  unread: [{ symbol: 'SHO', state: 'short', reason: '30 sessions' }, { symbol: 'O:SPY', state: 'short', reason: 'an option' }] };
const SST_CHART = { v: 1, state: 'ready', chart: { v: 1, strategy: 'sst', symbol: 'CXW', rule: 'SST-CH-MID', title: 'Mid cheat', frame: 'D', frame_text: 'Daily', as_of: '2026-12-24',
  bars: ['2026-12-22', '2026-12-23', '2026-12-24'].map((t) => ({ t, t1: t, o: 30, h: 31, l: 29, c: 30, v: 1e6 })),
  lines: [], volume_avg: null, boxes: [], levels: [], marks: [], bar_labels: [], facts: [], notes: [], missing: [] } };
const quiet = { formations: [] };
const QUALS = { generated_at: 1789000000, n_symbols: 2, verdicts: [
  { symbol: 'NOPAT', matches: [], no_match: true, candles: quiet, sepa: { rs_rank: 5, stage: 1 } },
  { symbol: '^NDX', matches: [], no_match: true, candles: quiet, sepa: {} }] };

beforeEach(() => {
  vi.stubGlobal('open', vi.fn());
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const p = String(u);
    const body = p.includes('/bnf-dip') ? BNF : p.includes('/short-term/chart/') ? SST_CHART
      : p.includes('/antonacci/fund/') ? { state: 'ready', symbol: 'BUG', chart: { ...clone(G.charts.XBI), symbol: 'BUG' } }
        : p.includes('/antonacci/timing/') ? { state: 'ready', symbol: 'CART', frame: '5m', session: '2026-12-24', from_et: '04:00', frame_min: 5,
          bars: [{ t: '2026-12-24 09:35', o: 57, h: 58, l: 56, c: 57, v: 900 }, { t: '2026-12-24 09:40', o: 57, h: 58, l: 56, c: 57, v: 900 }], levels: {} }
          : p.includes('/patterns/qualifiers') ? QUALS
            : p.includes('/patterns/latest') ? { ok: true, generated_at: 1789000000, results: [], validation: {} }
              : p.includes('/patterns/accuracy') ? { ok: true, patterns: {}, candles: {}, pending: 0 } : { ok: true };
    return { ok: true, status: 200, json: async () => clone(body), text: async () => '' } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0)); });

let loc = '';
function Probe() { const l = useLocation(); loc = l.pathname + l.search; return null; }
/** Stands in for pages/SepaCandidate.tsx: the symbol, and where its back button goes (the page's own resolver). */
function Detail() {
  const { symbol } = useParams();
  const l = useLocation();
  const [q] = useSearchParams();
  const b = resolveBack(l.state as any, q.get('from'), q.get('from_q'));
  return <div data-testid="detail">{`${symbol}|${b?.path}|${b?.label}`}</div>;
}
const outer = vi.fn();
async function at(url: string, el: ReactElement | null) {
  outer.mockClear();
  render(
    <MemoryRouter initialEntries={[url]}>
      <Probe />
      <Routes>
        <Route path="/sepa/:symbol" element={<Detail />} />
        <Route path="*" element={<div onClick={outer}>{el}</div>} />
      </Routes>
    </MemoryRouter>);
  await flush();
}

type Place = { what: string; url: string; el: () => ReactElement; sym: string; link: () => HTMLElement; key: string; label: string;
  /** The box handler a symbol click must not reach. false = nothing around this link listens in the app. */ guarded?: boolean };
const ANTU = '/sepa?view=antonacci';
const CM = '/chart-maps?tab=';
const id = (t: string) => () => screen.getByTestId(t);
const named = (box: string, sym: string) => () => within(screen.getByTestId(box)).getByRole('link', { name: new RegExp(`\\b${sym}\\b`) });
const byText = (t: string) => () => screen.getByRole('link', { name: t });
const hb = (view: 'price' | 'sales') => (
  <HighBetaBoardNote board={(HB as any).default.high_beta_board} rows={(HB as any).default.rows} sorts={(HB as any).default.sorts} sort="hb_swing"
                     onSort={vi.fn()} onToggleFilter={vi.fn()} onToggleMode={vi.fn()} onToggleGreen={vi.fn()} onHeaderSort={vi.fn()} onView={vi.fn()} view={view} />);
const HB0 = (HB as any).default.rows[0].symbol as string;
const hbLink = () => within(screen.getByTestId(`cm-hb-row-${HB0}`)).getByRole('link', { name: HB0 });
const DM0 = DMN.rows[0].symbol;
const funds = () => <AntonacciFunds funds={antFunds({ funds: FUNDS })} />;
const industries = () => <AntonacciIndustries rows={G.industries} charts={G.charts} unverified={[{ ...G.industries[0], etf: 'MLPX' }]} />;

const PLACES: Place[] = [
  { what: 'SEPA Short Term row symbol', url: '/sepa?view=short_term', el: () => <SstSymbolLink symbol="CUZ" />, sym: 'CUZ', link: id('sst-detail-link'), key: 'sepa-short-term', label: 'SEPA Short Term', guarded: false },
  { what: 'Antonacci symbol (went back to SEPA Short Term before)', url: ANTU, el: () => <SstSymbolLink symbol="BRK.B" />, sym: 'BRK.B', link: id('sst-detail-link'), key: 'sepa-antonacci', label: ANTONACCI_TITLE, guarded: false },
  { what: 'SEPA Short Term chart caption', url: '/sepa?view=short_term', el: () => <SstRuleChart rule="SST-CH-MID" symbol="CXW" />, sym: 'CXW', link: named('sst-rule-chart-SST-CH-MID-CXW', 'CXW'), key: 'sepa-short-term', label: 'SEPA Short Term' },
  { what: 'the same caption on the Watch List', url: `${CM}gajjala_watch&cw=swing`, el: () => <SstRuleChart rule="SST-CH-MID" symbol="CXW" />, sym: 'CXW', link: named('sst-rule-chart-SST-CH-MID-CXW', 'CXW'), key: 'chart-maps', label: 'Chart Maps' },
  { what: 'Antonacci chart caption', url: ANTU, el: () => <AntonacciChart chart={G.charts.CART} testid="c" />, sym: 'CART', link: named('c-header', 'CART'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'Antonacci fund line', url: ANTU, el: funds, sym: 'BUG', link: id('ant-fund-link-BUG'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'Antonacci funds, not ranked: old bars', url: ANTU, el: funds, sym: 'KRE', link: id('ant-fund-link-KRE'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'Antonacci funds, not ranked: no bars', url: ANTU, el: funds, sym: 'XYZ', link: id('ant-fund-link-XYZ'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'Antonacci industry line', url: ANTU, el: industries, sym: 'XBI', link: id('ant-fund-link-XBI'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'Antonacci unverified list', url: ANTU, el: industries, sym: 'MLPX', link: named('ant-ind-unverified-line', 'MLPX'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'Antonacci A to Z, fund column', url: ANTU, el: () => <AntonacciUniverse universe={{ rows: [{ symbol: 'CART', etf: 'XBI', outcome: 'card' } as any], n: 1 }} />, sym: 'XBI', link: named('ant-u-CART', 'XBI'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'Antonacci A to Z, fund table', url: ANTU, el: () => <AntonacciUniverse universe={{ rows: [], n: 0, industries_all: [{ etf: 'SMH', labels: ['Chips'] } as any] }} />, sym: 'SMH', link: named('ant-u-etf-SMH', 'SMH'), key: 'sepa-antonacci', label: ANTONACCI_TITLE },
  { what: 'BNF, a name not read', url: `${CM}bnf_dip`, el: () => <BnfDipTab />, sym: 'SHO', link: named('bd-unread-short-SHO', 'SHO'), key: 'chart-maps', label: 'BNF dip' },
  { what: 'Chart Patterns, a "no pattern" chip', url: `${CM}patterns`, el: () => <PatternsBoard />, sym: 'NOPAT', link: byText('NOPAT'), key: 'chart-maps', label: 'Chart Maps', guarded: false },
  { what: 'Chart Patterns match card', url: `${CM}patterns`, el: () => <PatternMatchCards />, sym: 'MTCH', link: byText('MTCH'), key: 'chart-maps', label: 'Chart Maps' },
  { what: 'High Beta, Price', url: `${CM}high_beta&hb_view=price&sort=hb_swing`, el: () => hb('price'), sym: HB0, link: hbLink, key: 'chart-maps', label: 'High Beta', guarded: false },
  { what: 'High Beta, Sales', url: `${CM}high_beta&hb_view=sales&sort=hb_ret_5d&hb_dir=asc`, el: () => hb('sales'), sym: HB0, link: hbLink, key: 'chart-maps', label: 'High Beta', guarded: false },
];

describe.each(PLACES)('$what', (p) => {
  const [path, q] = p.url.split('?');
  const href = `/sepa/${p.sym}?${new URLSearchParams({ from: p.key, from_q: new URLSearchParams(q).toString() })}`;
  const linkOf = () => { const a = p.link(); expect(a.tagName).toBe('A'); expect(a.textContent).toBe(p.sym); return a; };

  it('a plain click opens /sepa/SYM with from and from_q, and back returns to the exact view', async () => {
    await at(p.url, p.el());
    const a = linkOf();
    expect(a.getAttribute('href')).toBe(href);
    fireEvent.click(a);
    expect(loc).toBe(href);
    expect(screen.getByTestId('detail').textContent).toBe(`${p.sym}|${p.url}|${p.label}`);
    if (p.guarded !== false) expect(outer).not.toHaveBeenCalled();
  });
  it('a new tab that has only the address comes back to the same view', async () => {
    await at(href, null);
    const [sym, back] = screen.getByTestId('detail').textContent!.split('|');
    expect(sym).toBe(p.sym);
    expect(back.split('?')[0]).toBe(path);
    expect(Object.fromEntries(new URLSearchParams(back.split('?')[1]))).toEqual(Object.fromEntries(new URLSearchParams(q)));
  });
  it('N: Cmd, Ctrl, Shift and middle click are the browser\'s: not cancelled, and this page does not move', async () => {
    await at(p.url, p.el());
    const a = linkOf();
    // jsdom cannot open a tab: note what the page did with the click, then stop jsdom itself. React listens on
    // the render root, so a listener added there now runs after every handler of the page.
    const seen: boolean[] = [];
    const last = (e: Event) => { seen.push(e.defaultPrevented); e.preventDefault(); };
    document.body.firstElementChild!.addEventListener('click', last);
    for (const how of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }, { button: 1 }]) fireEvent.click(a, how);
    expect(seen).toEqual([false, false, false, false]);
    expect(loc).toBe(p.url);
    expect(window.open).not.toHaveBeenCalled();
    if (p.guarded !== false) expect(outer).not.toHaveBeenCalled();
  });
  it('Enter: a named link in the tab order whose keydown nobody cancels', async () => {
    await at(p.url, p.el());
    const a = linkOf();
    a.focus();
    expect(document.activeElement).toBe(a);
    expect(a.getAttribute('tabindex')).toBeNull();
    expect(fireEvent.keyDown(a, { key: 'Enter' })).toBe(true);
    expect(loc).toBe(p.url);
  });
  it('N: no link inside a button and no button inside a link', async () => {
    await at(p.url, p.el());
    expect(document.querySelectorAll('a button, button a, [role="button"] a, a [role="button"]')).toHaveLength(0);
  });
});

describe('the control that keeps the old job', () => {
  it('a fund: the button opens the chart and does not leave; the ticker leaves and does not open the chart', async () => {
    await at(ANTU, funds());
    const b = screen.getByRole('button', { name: 'BUG chart' });
    expect(b.textContent).toBe('▸ Cybersecurity');
    fireEvent.click(b);
    await flush();
    expect(loc).toBe(ANTU);
    expect(b.getAttribute('aria-expanded')).toBe('true');
    expect(screen.getByTestId('ant-fund-chart-BUG')).toBeTruthy();
    fireEvent.click(screen.getByTestId('ant-fund-more-cyber'));
    expect(screen.getByRole('button', { name: 'HACK chart' }).textContent).toBe('▸');
    /* 2026-12-29: the closed line is cells; the served line stands in the opened row */
    expect(screen.getByTestId('ant-fund-line-HACK').textContent!.replace(/\s+/g, ' ')).toBe('▸ HACK narrow +50.0% stop 48.79 20.5% away holdings not verified');
    fireEvent.click(screen.getByRole('button', { name: 'HACK chart' }));
    await flush();
    expect(loc).toBe(ANTU);
    expect(screen.getByTestId('ant-fund-facts-HACK').textContent).toMatch(/^narrow · .*in trend since 2026-11-30/);
  });
  it('N: a fund ticker click asks for no chart', async () => {
    await at(ANTU, funds());
    fireEvent.click(screen.getByTestId('ant-fund-link-BUG'));
    await flush();
    expect((fetch as any).mock.calls.filter((c: any[]) => String(c[0]).includes('/fund/'))).toEqual([]);
  });
  it('an industry: the same; its served line reads as before in the opened row', async () => {
    await at(ANTU, industries());
    const line = screen.getByTestId('ant-ind-line-XBI').textContent!;
    expect(line.replace(/\s+/g, ' ')).toMatch(/^▸ Biotechnology XBI 12m .+ vs SPY .+ stop 148\.79 5\.3% away holdings verified$/);
    fireEvent.click(screen.getByRole('button', { name: 'XBI chart' }));
    expect(loc).toBe(ANTU);
    expect(screen.getByTestId('ant-ind-chart-XBI')).toBeTruthy();
    expect(screen.getByTestId('ant-ind-facts-XBI').textContent).toMatch(/^in trend since .+\/day$/);
  });
  it('Top 10: a row tap still opens the row; its fund then links; N: the fund and the ticker do not close it', async () => {
    await at(ANTU, <AntonacciTop10 top={TOP} />);
    fireEvent.click(screen.getByTestId('ant-top10-ZZTA'));
    const box = screen.getByTestId('ant-top10-open-ZZTA');
    expect(box.textContent).toBe('Five-week base · fund XBI (our label) · deal not checked · split history not proven');
    const xbi = within(box).getByTestId('ant-fund-link-XBI');
    expect(xbi.textContent).toBe('XBI');
    fireEvent.click(xbi, { ctrlKey: true, button: 1 });
    fireEvent.click(screen.getByTestId('sst-detail-link'), { ctrlKey: true, button: 1 });
    expect(screen.getByTestId('ant-top10-open-ZZTA')).toBeTruthy();
    fireEvent.click(xbi);
    expect(loc).toBe('/sepa/XBI?from=sepa-antonacci&from_q=view%3Dantonacci');
  });
  it('the 5-minute timing caption links its symbol; the tabs still switch', async () => {
    await at(ANTU, <AntonacciCard card={G.cards[0]} chart={G.charts.CART} />);
    fireEvent.click(screen.getByTestId('ant-tab-timing-CART'));
    await flush();
    expect(loc).toBe(ANTU);
    fireEvent.click(named('ant-timing-CART-header', 'CART')());
    expect(loc).toBe('/sepa/CART?from=sepa-antonacci&from_q=view%3Dantonacci');
  });
  it('a match card: a click beside the symbol opens the same page, Cmd-click opens a new tab with the source', async () => {
    const want = `/sepa/MTCH?from=chart-maps&from_q=${encodeURIComponent('tab=patterns')}`;
    await at(`${CM}patterns`, <PatternMatchCards />);
    fireEvent.click(screen.getAllByText('RS 70')[0], { metaKey: true });
    expect(window.open).toHaveBeenCalledWith(want, '_blank', 'noopener,noreferrer');
    expect(loc).toBe(`${CM}patterns`);
    fireEvent.click(screen.getAllByText('RS 70')[0]);
    expect(loc).toBe(want);
  });
  it('N: a match card box is not a button and takes no focus', async () => {
    await at(`${CM}patterns`, <PatternMatchCards />);
    const card = screen.getByText('MTCH').closest('[title^="Double bottom"]')!;
    expect(card.getAttribute('role')).toBeNull();
    expect(card.getAttribute('tabindex')).toBeNull();
    fireEvent.keyDown(card, { key: 'Enter' });
    expect(loc).toBe(`${CM}patterns`);
  });
});

describe('Dual Momentum, next in line (a served address)', () => {
  const one = (href: unknown) => <DualMomentumNextInLine block={{ ...clone(DMN), rows: [{ ...clone(DMN.rows[0]), href }], top_rows: [] }} />;
  const cell = () => screen.getByTestId(`cm-dm-next-row-${DM0}`);
  it('keeps the served tab and frame and adds where he came from', async () => {
    const url = `${CM}dual_momentum&dm=cap`;
    await at(url, one(`/sepa/${DM0}?tab=supply&tf=1d`));
    const a = within(cell()).getByRole('link', { hidden: true });
    const u = new URL(a.getAttribute('href')!, 'http://x');
    expect(u.pathname).toBe(`/sepa/${DM0}`);
    expect(Object.fromEntries(u.searchParams)).toEqual({ tab: 'supply', tf: '1d', from: 'chart-maps', from_q: 'tab=dual_momentum&dm=cap' });
    fireEvent.click(a, { metaKey: true, button: 1 });
    expect(loc).toBe(url);
    fireEvent.click(a);
    expect(screen.getByTestId('detail').textContent).toBe(`${DM0}|${url}|Chart Maps`);
  });
  it.each(['https://evil.example/sepa/X', '//evil.example/x', 'javascript:alert(1)', null])('N: %s is never a link', async (href) => {
    await at(`${CM}dual_momentum`, one(href));
    expect(cell().querySelector('a')).toBeNull();
    expect(cell().textContent).toContain(DM0);
    expect(document.body.innerHTML).not.toContain('evil');
  });
});

describe('N: what is not a ticker is printed, never linked', () => {
  it.each(['', '^VIX', 'VIX', 'O:SPY261219C00600000', 'ES=F', 'A/B', '//evil.example', 'https://evil.example', 'nvda', 'QQQ·50'])('SstSymbolLink %j', async (s) => {
    await at(ANTU, <SstSymbolLink symbol={s} />);
    expect(document.querySelector('a')).toBeNull();
    expect(document.querySelector('strong')!.textContent).toBe(s);
  });
  it('the lists: a bad symbol stays text beside good ones', async () => {
    await at(ANTU, funds());
    expect(screen.getByTestId('ant-funds-out').textContent).toContain('^VIX: no bars on file');
    expect(screen.queryByTestId('ant-fund-link-^VIX')).toBeNull();
    cleanup();
    await at(`${CM}bnf_dip`, <BnfDipTab />);
    expect(screen.getByTestId('bd-unread-short-O:SPY').querySelector('a')).toBeNull();
    cleanup();
    await at(`${CM}patterns`, <PatternsBoard />);
    expect(screen.getByText('^NDX').tagName).toBe('SPAN');
    for (const a of Array.from(document.querySelectorAll('a[href^="/sepa/"]'))) expect(a.getAttribute('href')).not.toContain('%5ENDX');
  });
  it('a match card for one does not navigate from its body', async () => {
    await at(`${CM}patterns`, <PatternMatchCards />);
    fireEvent.click(screen.getByText('RS 60'));
    expect(loc).toBe(`${CM}patterns`);
  });
  it('a missing fund on the A to Z list is a dash', async () => {
    await at(ANTU, <AntonacciUniverse universe={{ rows: [{ symbol: 'CART', etf: null, outcome: 'card' } as any], n: 1 }} />);
    expect(screen.getByTestId('ant-u-CART').querySelectorAll('td')[2].textContent).toBe('—');
    expect(screen.getByTestId('ant-u-CART').querySelectorAll('a')).toHaveLength(1);
  });
  it('strict /sepa is no source: the link has no from, and back is SEPA Short Term as before', async () => {
    await at('/sepa', <SstSymbolLink symbol="CUZ" />);
    expect(screen.getByTestId('sst-detail-link').getAttribute('href')).toBe('/sepa/CUZ');
    fireEvent.click(screen.getByTestId('sst-detail-link'));
    expect(screen.getByTestId('detail').textContent).toBe('CUZ|/sepa?view=short_term|SEPA Short Term');
  });
});
