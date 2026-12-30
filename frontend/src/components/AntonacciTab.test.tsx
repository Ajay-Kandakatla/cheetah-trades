/* Antonacci tab — the page (spec antonacci 2026-12-24 §3.1-§3.4, §12, WP-J; his answers 2026-12-24 / 12-25).
 * fetch is stubbed with WP-I's own build replies on the backend test world (the frozen fixture): good (one CART card,
 * XBI / SMH in trend), correction (CART blocked only by the market), needs_deal (CART waits for a deal check),
 * bill_not_loaded (the app's state today: no cards). Re-pinned 2026-12-29 for the dashboard (docs/sepa/antonacci_tab.md). Phone: Ajay reads the app at 430 px; jsdom has no layout, so these
 * are the house DOM guards (SepaShortTerm.prior_phone_2026_12_24.test.tsx), each matcher proven on a planted bad node.
 * Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { AntonacciTab } from './AntonacciTab';
import { toneColor } from '../lib/chartMaps';
import {
  ANT_DASH, ANT_SERIES, ANTONACCI_CAVEAT_FALLBACK, ANTONACCI_PATH, ANTONACCI_SUBTITLE, ANT_LOAD_ERROR,
  ANTONACCI_TIMING_PATH, ANT_TIMING_WORDS,
} from '../lib/antonacci';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
let body: () => unknown;
let status = 200;
beforeEach(() => {
  body = () => FX.good;
  status = 200;
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    if (!String(u).split('?')[0].endsWith(ANTONACCI_PATH)) return { ok: false, status: 404, json: async () => null } as unknown as Response;
    return { ok: status < 400, status, json: async () => clone(body()) } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
async function mount() {
  render(<MemoryRouter initialEntries={['/sepa?view=antonacci']}><AntonacciTab /></MemoryRouter>);
  await flush();
}
const visibleText = (el: Element) => {
  /* text outside every CLOSED <details> body (a summary stays visible) */
  const c = el.cloneNode(true) as Element;
  c.querySelectorAll('details:not([open])').forEach((d) => {
    Array.from(d.children).forEach((ch) => { if (ch.tagName !== 'SUMMARY') ch.remove(); });
  });
  return c.textContent ?? '';
};

describe('the top of the page, in every state', () => {
  it.each([
    ['ready', () => FX.good, 200],
    ['a served error', () => ({ state: 'error', reason: 'price store not readable' }), 200],
    ['HTTP 500', () => ({}), 500],
    ['off', () => FX.off, 200],
  ])('%s: subtitle, header and paper caveat are visible, not in a drawer', async (_n, b, s) => {
    body = b as () => unknown;
    status = s as number;
    await mount();
    const view = screen.getByTestId('ant-view');
    const vis = visibleText(view);
    expect(screen.getByTestId('ant-subtitle').textContent).toBe(ANTONACCI_SUBTITLE);
    expect(vis).toContain(ANTONACCI_SUBTITLE);
    expect(vis).toContain('Research. Unmeasured. No proven edge.');
    const cav = screen.getByTestId('ant-caveat');
    expect(cav.closest('details')).toBeNull();
    expect(cav.textContent).toMatch(/7\.7%.*10\.0%.*p25/);
  });
  it('ready: the short caveat on top, the served one whole in the fold; both market reads by name, with as-of and basis', async () => {
    await mount();
    const cav = screen.getByTestId('ant-caveat').textContent!;
    expect(cav).toBe(ANTONACCI_CAVEAT_FALLBACK);
    for (const w of ['7.7%', '10.0%', 'p25']) expect(cav).toContain(w);
    expect(Array.from(screen.getByTestId('ant-info').querySelectorAll('li')).map((l) => l.textContent)).toContain(FX.good.info.caveat);
    expect(screen.getByTestId('ant-read-spy').textContent).toBe('SPY vs bill: risk-on');
    expect(screen.getByTestId('ant-read-house').textContent).toBe('House market state: no correction');
    expect(screen.getByTestId('ant-reads').textContent).toMatch(/As of 2026-12-24 · price return \(no dividends\)/);
  });
  it('N: a served caveat with one more sentence is printed whole on top, never cut', async () => {
    const g = clone(FX.good) as any;
    g.info.caveat = `${g.info.caveat} Costs are not in it.`;
    body = () => g;
    await mount();
    expect(screen.getByTestId('ant-caveat').textContent).toBe(g.info.caveat);
  });
  it('N: a failed load is an error with a retry, never an empty board', async () => {
    status = 500;
    await mount();
    const err = screen.getByTestId('ant-error');
    expect(err.getAttribute('role')).toBe('alert');
    expect(err.textContent).toContain(ANT_LOAD_ERROR);
    expect(err.textContent).toContain('HTTP 500');
    expect(screen.queryByTestId('ant-empty')).toBeNull();
    expect(screen.queryByTestId('ant-cards')).toBeNull();
    expect(screen.getByTestId('ant-caveat').textContent).toBe(ANTONACCI_CAVEAT_FALLBACK);
    status = 200;
    fireEvent.click(within(err).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(screen.getByTestId('ant-card-CART')).toBeTruthy();
  });
  it('N: a served error shows its reason; no board, no "No qualified setup."', async () => {
    body = () => ({ state: 'error', reason: 'deal_checks.json refused: bad schema' });
    await mount();
    expect(screen.getByTestId('ant-error').textContent).toContain('deal_checks.json refused: bad schema');
    expect(screen.queryByText(/No qualified setup/)).toBeNull();
  });
});

describe('a card', () => {
  it('six short face lines, served verbatim; the symbol is the SEPA detail link', async () => {
    await mount();
    const card = screen.getByTestId('ant-card-CART');
    const face = within(card).getByTestId('ant-face');
    const lines = Array.from(face.children).map((l) => l.textContent);
    const served = FX.good.cards[0].face;
    expect(lines).toHaveLength(6);
    expect(lines[0]!.startsWith(served[0])).toBe(true);
    expect(lines.slice(1)).toEqual(served.slice(1));
    const link = within(face).getByTestId('sst-detail-link');
    expect(link.getAttribute('href')).toMatch(/\/sepa\/CART/);
    expect(within(card).getAllByTestId('ant-also').map((x) => x.textContent)).toEqual(['also: SST-MO', 'also: SST-S5W']);
  });
  it('the deal words are on the face, not only in the drawer', async () => {
    await mount();
    const face = within(screen.getByTestId('ant-card-CART')).getByTestId('ant-face');
    expect(face.textContent).toContain('deal checked: none as target');
    expect(face.closest('details')).toBeNull();
  });
  it('N: "deal not checked" on a card is on the face, never drawer-only', async () => {
    const g = clone(FX.good) as any;
    g.cards[0].deal = { ok: false, text: 'deal not checked' };
    g.cards[0].face[4] = 'earnings date unknown · deal not checked';
    body = () => g;
    await mount();
    const face = within(screen.getByTestId('ant-card-CART')).getByTestId('ant-face');
    expect(face.textContent).toContain('deal not checked');
    expect(visibleText(screen.getByTestId('ant-card-CART'))).toContain('deal not checked');
  });
  it('the ⋯ drawer is closed and holds the context: vs bill / SPY / industry, months, RS, Stockbee raw, scores labelled house', async () => {
    await mount();
    const d = screen.getByTestId('ant-drawer-CART') as HTMLDetailsElement;
    expect(d.open).toBe(false);
    const t = d.textContent ?? '';
    for (const s of ['12-1 vs bill', '12-1 vs SPY', '12-1 vs XBI', '1 / 3 / 6 / 12 month', 'RS: 90', 'tier strong · YoY 31',
      'house data, not Bonde\'s', 'recorded, not a gate', 'no budget set', 'shadow only']) expect(t).toContain(s);
  });
  it('the chart: shared engine, closed daily candles with volume, only the rule\'s lines, PIVOT + SST STOP, channel stop display only', async () => {
    await mount();
    const fig = screen.getByTestId('ant-chart-CART');
    expect(fig.getAttribute('data-role')).toBe('stock');
    const svg = fig.querySelector('svg.cm-svg')!;
    expect(svg.getAttribute('aria-label')).toBe('CART daily chart, 252 bars');
    const labels = Array.from(svg.querySelectorAll('text')).map((x) => x.textContent ?? '');
    expect(labels.some((l) => l.startsWith('PIVOT 58.34'))).toBe(true);
    expect(labels.some((l) => l.startsWith('SST STOP 55.59'))).toBe(true);
    /* the curves themselves (the engine may drop a colliding right-edge label; the line is still drawn) */
    const strokes = Array.from(svg.querySelectorAll('polyline')).map((p) => p.getAttribute('stroke'));
    expect([...new Set(strokes)].sort()).toEqual([ANT_SERIES.ema20, ANT_SERIES.keltner_up, ANT_SERIES.donchian_up, ANT_SERIES.donchian_dn40,
      ANT_SERIES.channel_stop].map((x) => toneColor(x.tone)).sort());
    expect(strokes).not.toContain(toneColor(ANT_SERIES.stop.tone));   // red = SST's structural stop, a level only
    /* refix 12-25: the band is shaded, the Donchian dashed, the channel stop stepped; exits tagged "▼ ch" */
    const fills = svg.querySelectorAll('polygon.pc-curve-fill');
    expect(fills.length).toBeGreaterThan(0);
    expect(Array.from(fills).every((f) => f.getAttribute('fill') === toneColor(ANT_SERIES.keltner_up.tone))).toBe(true);
    const dashed = Array.from(svg.querySelectorAll('polyline')).filter((p) => p.getAttribute('stroke-dasharray') === ANT_DASH);
    expect(dashed.length).toBeGreaterThan(0);
    expect(dashed.every((p) => p.getAttribute('stroke') === toneColor(ANT_SERIES.donchian_up.tone))).toBe(true);
    const steps = Array.from(svg.querySelectorAll('polyline.pc-curve-step'));
    expect(steps.length).toBeGreaterThan(0);
    expect(steps.every((p) => p.getAttribute('stroke') === toneColor(ANT_SERIES.channel_stop.tone))).toBe(true);
    expect(labels.filter((l) => l === '▼ ch').length).toBe(4);
    expect(within(fig).getByTestId('ant-chart-CART-legend').textContent).toMatch(/channel, display only: NOT the trade stop/);
    expect(within(fig).getByTestId('ant-chart-CART-legend').textContent).toMatch(/SEPA Short Term structural stop: the trade stop/);
    expect(labels.some((x) => /^stop /.test(x))).toBe(false);
    expect(labels.some((x) => /\b(9|21|50|150|200) (EMA|SMA)\b|SMA ?200|EMA ?9\b/.test(x))).toBe(false);
    expect(svg.querySelector('path.pc-vol-sma')).toBeNull();
    expect(within(fig).getByTestId('ant-chart-CART-header').textContent).toMatch(/^CART · Ready · SST stop 55\.59/);
    expect(within(fig).getByTestId('ant-chart-CART-role').textContent).toMatch(/display only/);
    expect(within(fig).getByTestId('ant-chart-CART-legend').textContent).toMatch(/display only, NOT the stop/);
  });
  it('N: no chart served for a card says so; the card still shows', async () => {
    const g = clone(FX.good) as any;
    g.charts = {};
    body = () => g;
    await mount();
    expect(screen.getByTestId('ant-chart-CART-none').textContent).toMatch(/No chart served/);
    expect(screen.getByTestId('ant-card-CART')).toBeTruthy();
  });
});

describe('leading industries', () => {
  it('rows in the served order; a tap opens the ETF chart with the ratcheting stop and the channel', async () => {
    await mount();
    const sec = screen.getByTestId('ant-industries');
    const rows = Array.from(sec.querySelectorAll('li[data-testid^="ant-ind-"]')).map((x) => x.getAttribute('data-testid'));
    expect(rows).toEqual(FX.good.industries.map((r: any) => `ant-ind-${r.etf}`));
    const xbi = screen.getByTestId('ant-ind-XBI');
    expect(xbi.textContent!.replace(/\s+/g, ' ')).toBe('▸ Biotechnology XBI 12m +25.8% vs SPY +18.2% stop 148.79 5.3% away holdings verified');
    expect(screen.queryByTestId('ant-ind-chart-XBI')).toBeNull();
    expect(screen.queryByTestId('ant-ind-facts-XBI')).toBeNull();
    fireEvent.click(screen.getByTestId('ant-ind-toggle-XBI'));
    expect(screen.getByTestId('ant-ind-facts-XBI').textContent).toMatch(/^in trend since 2026-11-30 · upper .* · stop 148\.79 \(5\.3% away\) · 12m .* vs SPY .* · vol14 .* · \$1\.3B\/day$/);
    const fig = screen.getByTestId('ant-ind-chart-XBI');
    expect(fig.getAttribute('data-role')).toBe('etf');
    const labels = Array.from(fig.querySelectorAll('svg text')).map((x) => x.textContent ?? '');
    const strokes = Array.from(fig.querySelectorAll('svg polyline')).map((p) => p.getAttribute('stroke'));
    expect(strokes).toContain(toneColor(ANT_SERIES.stop.tone));
    expect(new Set(strokes).size).toBe(5);
    expect(labels.some((l) => l.startsWith('PIVOT'))).toBe(false);
    expect(within(fig).getByTestId('ant-ind-chart-XBI-header').textContent).toBe(
      'XBI · ACTIVE · in trend since 2026-11-30 · stop next session 148.79 (5.3% below close) · 12-1 +25.6%');
    const tags = Array.from(fig.querySelectorAll('svg text')).map((x) => x.textContent);
    expect(tags).toContain('▲');
    expect(tags).toContain('▼');
  });
  it('ETF chart (refix 12-25): its own ratcheting stop is a red step; band shaded; Donchian dashed', async () => {
    await mount();
    fireEvent.click(screen.getByTestId('ant-ind-toggle-XBI'));
    const svg = screen.getByTestId('ant-ind-chart-XBI').querySelector('svg.cm-svg')!;
    const steps = Array.from(svg.querySelectorAll('polyline.pc-curve-step'));
    expect(steps.length).toBeGreaterThan(0);
    expect(steps.every((p) => p.getAttribute('stroke') === toneColor(ANT_SERIES.stop.tone))).toBe(true);
    expect(svg.querySelectorAll('polygon.pc-curve-fill').length).toBeGreaterThan(0);
    expect(Array.from(svg.querySelectorAll('polyline')).some((p) => p.getAttribute('stroke-dasharray') === ANT_DASH)).toBe(true);
    const tags = Array.from(svg.querySelectorAll('text')).map((x) => x.textContent);
    expect(tags).not.toContain('▼ ch');
  });
  it('unverified (refix 12-25): ETFs in trend with unverified holdings are named, never "No industry in trend."', async () => {
    body = () => FX.unverified;
    await mount();
    expect(screen.queryByTestId('ant-ind-empty')).toBeNull();
    expect(screen.getByTestId('ant-ind-unverified-line').textContent).toBe('2 in trend, holdings not verified: XBI, MLPX');
    expect(screen.getByTestId('ant-empty-reason').textContent).toBe('2 in trend, holdings not verified');
    for (const etf of ['XBI', 'MLPX']) expect(screen.getByTestId(`ant-ind-unverified-${etf}`).textContent).toBe('holdings not verified');
    expect(screen.getByTestId('ant-ind-unverified-note').textContent).toMatch(/holdings not verified: not a qualifying industry/);
    fireEvent.click(screen.getByTestId('ant-ind-toggle-MLPX'));
    expect(screen.getByTestId('ant-ind-chart-MLPX').querySelector('svg.cm-svg')).toBeTruthy();
    expect(screen.queryByTestId(/^ant-card-/)).toBeNull();
  });
  it('N: the good world (one verified industry set) shows no unverified line', async () => {
    await mount();
    expect(screen.queryByTestId('ant-ind-unverified')).toBeNull();
  });
  it('N: no industry in trend reads so', async () => {
    const g = clone(FX.good) as any;
    g.industries = [];
    body = () => g;
    await mount();
    expect(screen.getByTestId('ant-ind-empty').textContent).toBe('No industry in trend.');
  });
});

describe('empty board and the folds', () => {
  it('N: today (bill not loaded): no card, "Not decided: inputs missing." in amber with ONE reason, never a finished zero', async () => {
    body = () => FX.bill_not_loaded;
    await mount();
    expect(screen.queryByTestId(/^ant-card-/)).toBeNull();
    const e = screen.getByTestId('ant-empty');
    expect(e.textContent).toBe('Not decided: inputs missing. Treasury-bill rate not loaded.');
    expect(e.dataset.antTone).toBe('warn');
    expect(screen.getByTestId('ant-view').textContent).not.toContain('No qualified setup');
    expect(screen.getByTestId('ant-empty-reason').textContent).toBe('Treasury-bill rate not loaded');
    expect(Array.from(screen.getByTestId('ant-gates').querySelectorAll('li')).slice(0, 6).map((l) => [l.dataset.testid, l.querySelector('b')!.textContent])).toEqual([
      ['ant-gate-names', '2'], ['ant-gate-industry', '2'],
      ...['momentum', 'eligibility', 'structure', 'deal_check'].map((g) => [`ant-gate-${g}`, 'not decided'])]);
  });
  it('correction: no card; CART waits in "Blocked only by the market (1)" naming the read', async () => {
    body = () => FX.correction;
    await mount();
    expect(screen.queryByTestId('ant-card-CART')).toBeNull();
    expect(screen.getByTestId('ant-read-house').textContent).toBe('House market state: correction');
    const f = screen.getByTestId('ant-market-fold');
    expect(f.querySelector('summary')!.textContent).toBe('Blocked only by the market (1)');
    expect(within(f).getByTestId('ant-market-CART').textContent).toMatch(/SST-5W · pivot 58\.34 · stop 55\.59 · Ready if clear · stopped by: house market in correction/);
    expect(screen.getByTestId('ant-empty-reason').textContent).toBe(FX.correction.empty_reason.text);
    expect(screen.queryByTestId('ant-deal-fold')).toBeNull();
  });
  it('needs a deal check: never a card; the fold is visible and open, and says "deal not checked"', async () => {
    body = () => FX.needs_deal;
    await mount();
    expect(screen.queryByTestId('ant-card-CART')).toBeNull();
    const f = screen.getByTestId('ant-deal-fold') as HTMLDetailsElement;
    expect(f.open).toBe(true);
    expect(f.querySelector('summary')!.textContent).toBe('Needs a deal check (1)');
    expect(visibleText(screen.getByTestId('ant-view'))).toContain('deal not checked');
    expect(within(f).getByTestId('ant-deal-CART').textContent).toContain('deal not checked');
  });
  it('N: with nobody waiting the deal fold is not drawn (no empty fold)', async () => {
    await mount();
    expect(screen.queryByTestId('ant-deal-fold')).toBeNull();
  });
  it('the one-sector warning and the sector count show, with no cap', async () => {
    const g = clone(FX.good) as any;
    g.concentration = { lines: ['2 of 2 are Healthcare'], all_one_sector: true, warning: 'all 2 are Healthcare: five cards could be one bet' };
    body = () => g;
    await mount();
    expect(screen.getByTestId('ant-concentration').textContent).toBe('2 of 2 are Healthcare');
    expect(screen.getByTestId('ant-concentration-warning').textContent).toMatch(/could be one bet/);
  });
  it('research universe: every name with its outcome and first failing gate; every ETF; no chart data', async () => {
    body = () => FX.correction;
    await mount();
    const u = screen.getByTestId('ant-universe') as HTMLDetailsElement;
    expect(u.open).toBe(false);
    expect(u.querySelector('summary')!.textContent).toBe(`${FX.correction.universe.n} names checked for the cards (reference, A to Z)`);
    expect(within(u).getByTestId('ant-u-CART').getAttribute('data-outcome')).toBe('blocked_by_market');
    expect(within(u).getByTestId('ant-u-CART').textContent).toMatch(/house market: house market in correction/);
    expect(within(u).getByTestId('ant-u-etf-XOP').textContent).toMatch(/inactive.*industry ETF inactive/);
    expect(within(u).getByTestId('ant-universe-no-etf').textContent).toMatch(/Leisure \(1\)/);
    expect(u.querySelector('svg')).toBeNull();
  });
});

// ── 430 px ─────────────────────────────────────────────────────────────────────────────────────────────────────
const px = (v: string) => (/^\d+(\.\d+)?px$/.test(v) ? parseFloat(v) : null);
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

describe('the view at 430 px (DOM guards) and on desktop', () => {
  beforeEach(() => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 430 });
    window.dispatchEvent(new Event('resize'));
  });
  it.each([['good', () => FX.good], ['needs_deal', () => FX.needs_deal], ['correction', () => FX.correction]])(
    '%s: every box fits with every fold and chart open; the chart scales to its box', async (_n, b) => {
      const g = clone(b()) as any;
      g.charts = clone(FX.good.charts);
      g.funds = { rows: ['AAA', 'BBB'].map((symbol) => ({ symbol, group: 'g', group_name: 'X'.repeat(300), scope: 'narrow' })), stale: [{ symbol: 'CCC' }] };
      if (g.cards[0]) g.cards[0].face[5] = `${g.cards[0].face[5]} ${'X'.repeat(300)}`;
      body = () => g;
      await mount();
      for (const t of screen.queryAllByTestId(/^ant-ind-toggle-/)) fireEvent.click(t);
      fireEvent.click(screen.getByTestId('ant-fund-more-g'));
      for (const t of screen.queryAllByTestId(/^ant-fund-toggle-/)) fireEvent.click(t);
      for (const d of Array.from(document.querySelectorAll('details'))) (d as HTMLDetailsElement).open = true;
      await flush();
      const view = screen.getByTestId('ant-view');
      expect(view.style.maxWidth).toBe('100%');
      expect(view.style.minWidth).toMatch(/^0(px)?$/);
      expect(all(view).flatMap(problems)).toEqual([]);
      for (const svg of Array.from(view.querySelectorAll('svg.cm-svg'))) {
        expect(svg.getAttribute('width')).toBeNull();
        expect(svg.getAttribute('viewBox')).toBe('0 0 620 260');
      }
      expect(view.querySelectorAll('svg.cm-svg').length).toBeGreaterThan(0);
    });
  it('cards sit in a grid that is one column on a phone and several on a desktop (min(100%, 26rem) tracks)', async () => {
    await mount();
    const grid = screen.getByTestId('ant-card-CART').parentElement!.parentElement!;
    expect(grid.style.display).toBe('grid');
    expect(grid.style.gridTemplateColumns).toBe('repeat(auto-fill, minmax(min(100%, 26rem), 1fr))');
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
  });
});

// ── P5 2026-12-25: the "Timing (5-min)" tab (his pick "Strategy frame + timing tab") ─────────────────────────────────
describe('the swing card\'s Timing (5-min) tab', () => {
  const TB = [
    { t: '2026-12-24 04:05', o: 57, h: 57.2, l: 56.9, c: 57.1, v: 1200, s: 'pre' },
    { t: '2026-12-24 09:35', o: 57.1, h: 57.5, l: 57, c: 57.4, v: 9000 },
    { t: '2026-12-24 09:40', o: 57.4, h: 58.5, l: 57.3, c: 58.4, v: 12000 },
  ];
  const daily = () => clone(FX.good.charts.CART) as any;
  const ready = () => {
    const d = daily();
    return { state: 'ready', symbol: 'CART', frame: '5m', session: '2026-12-24', from_et: '04:00', frame_min: 5, bars: clone(TB),
      axis: { slots: 108, x: [0, 66, 67] }, levels: { ...d.levels, channel_stop: d.bars[d.bars.length - 1].channel_stop,
        channel_stop_label: 'channel stop (display only)', channel_status: d.header.channel_status, channel_stop_role: d.header.channel_stop_role },
      levels_source: 'copied from the daily (swing) frame' };
  };
  let timing: () => unknown;
  let tStatus = 200;
  let calls: string[] = [];
  beforeEach(() => {
    timing = ready;
    tStatus = 200;
    calls = [];
    vi.stubGlobal('fetch', vi.fn(async (u: string) => {
      const path = String(u).split('?')[0];
      calls.push(path);
      if (path.includes(`${ANTONACCI_TIMING_PATH}/`)) {
        return { ok: tStatus < 400, status: tStatus, json: async () => clone(timing()) } as unknown as Response;
      }
      if (!path.endsWith(ANTONACCI_PATH)) return { ok: false, status: 404, json: async () => null } as unknown as Response;
      return { ok: true, status: 200, json: async () => clone(body()) } as unknown as Response;
    }));
  });
  const timingCalls = () => calls.filter((c) => c.includes('/timing/'));
  async function openTiming() {
    fireEvent.click(screen.getByTestId('ant-tab-timing-CART'));
    await flush();
  }
  const svgLabels = (el: Element) => Array.from(el.querySelectorAll('svg text')).map((x) => x.textContent ?? '');

  it('N: the card does not fetch the timing route until the tab opens; the daily chart is the main tab', async () => {
    await mount();
    expect(calls.length).toBeGreaterThan(0);
    expect(timingCalls()).toEqual([]);
    expect(screen.getByTestId('ant-tab-daily-CART').getAttribute('aria-selected')).toBe('true');
    expect(screen.getByTestId('ant-tab-timing-CART').getAttribute('aria-selected')).toBe('false');
    expect(screen.getByTestId('ant-tab-timing-CART').textContent).toBe('Timing (5-min)');
    expect(screen.getByTestId('ant-chart-CART')).toBeTruthy();
    expect(screen.queryByTestId('ant-timing-CART')).toBeNull();
  });
  it('opening the tab reads ONE symbol once: 5-minute bars, the daily levels copied and labelled so', async () => {
    await mount();
    const dailyLabels = svgLabels(screen.getByTestId('ant-chart-CART'));
    await openTiming();
    expect(timingCalls()).toHaveLength(1);
    expect(timingCalls()[0].endsWith(`${ANTONACCI_TIMING_PATH}/CART`)).toBe(true);
    const fig = screen.getByTestId('ant-timing-CART');
    expect(fig.getAttribute('data-frame')).toBe('5m');
    expect(screen.queryByTestId('ant-chart-CART')).toBeNull();
    expect(screen.getByTestId('ant-tab-timing-CART').getAttribute('aria-selected')).toBe('true');
    expect(fig.querySelector('svg.cm-svg')!.getAttribute('aria-label')).toBe('CART daily chart, 3 bars');
    const labels = svgLabels(fig);
    /* the levels on the timing tab are the daily card's, exactly */
    for (const want of ['PIVOT 58.34', 'SST STOP 55.59']) {
      expect(dailyLabels.some((l) => l.startsWith(want))).toBe(true);
      expect(labels.some((l) => l.startsWith(want))).toBe(true);
    }
    expect(labels.some((l) => l.startsWith('CH STOP 56.00'))).toBe(true);
    expect(within(fig).getByTestId('ant-timing-CART-header').textContent).toBe('CART · 5-min · 2026-12-24 from 04:00 ET · timing only');
    expect(within(fig).getByTestId('ant-timing-CART-only').textContent).toBe(ANT_TIMING_WORDS.only);
    const leg = within(fig).getByTestId('ant-timing-CART-legend').textContent ?? '';
    expect(leg).toContain('pivot 58.34, copied from the daily (swing) frame');
    expect(leg).toContain('SEPA Short Term structural stop 55.59 (the trade stop), copied from the daily (swing) frame');
    expect(leg).toContain('channel stop, display only: 56.00, copied from the daily (swing) frame');
    expect(screen.queryByTestId('ant-timing-CART-moved')).toBeNull();
    /* the 5-minute chart creates nothing: no curve, no marker tag, no volume average */
    expect(fig.querySelectorAll('polyline').length).toBe(0);
    expect(labels.some((l) => /[▲▼]/.test(l))).toBe(false);
    expect(fig.querySelector('path.pc-vol-sma')).toBeNull();
    /* back to the daily tab: the daily chart again, no new read */
    fireEvent.click(screen.getByTestId('ant-tab-daily-CART'));
    await flush();
    expect(screen.getByTestId('ant-chart-CART')).toBeTruthy();
    expect(timingCalls()).toHaveLength(1);
  });
  it('N: no 5-minute bars = the served plain sentence, never an empty chart', async () => {
    /* refix 2026-12-25: the served sentence names the session the tab shows (build.NO_BARS_TEXT) */
    const text = 'The 5-minute cache holds no bars for CART on 2026-12-23 (for example a holiday, or before 04:00 ET). Sessions tried: 2026-12-24, 2026-12-23. No timing chart.';
    timing = () => ({ state: 'no_bars', symbol: 'CART', reason: 'no_bars', session: '2026-12-23', text });
    await mount();
    await openTiming();
    const none = screen.getByTestId('ant-timing-CART-none');
    expect(none.textContent).toBe(text);
    expect(screen.queryByTestId('ant-timing-CART')).toBeNull();
    expect(none.querySelector('svg')).toBeNull();
  });
  it('N: a reply of ready with zero bars is the plain sentence too', async () => {
    timing = () => ({ ...ready(), bars: [] });
    await mount();
    await openTiming();
    expect(screen.getByTestId('ant-timing-CART-none').textContent).toMatch(/cache holds no bars for CART on 2026-12-24/);
    expect(screen.queryByTestId('ant-timing-CART')).toBeNull();
  });
  it('the violet line is the daily step line\'s last value, labelled "channel stop, display only", never the header\'s', async () => {
    /* refix 2026-12-25: the header's channel stop = stop_next_session = max(stop, lower[T]); the daily step ends on
     * max(stop, lower[T-1]). Test values: header 57.25, step 56.10. */
    body = () => {
      const g = clone(FX.good) as any;
      g.charts.CART.header.channel_stop = 57.25;
      g.charts.CART.bars[g.charts.CART.bars.length - 1].channel_stop = 56.1;
      return g;
    };
    timing = () => ({ ...ready(), levels: { ...ready().levels, channel_stop: 56.1 } });
    await mount();
    await openTiming();
    const fig = screen.getByTestId('ant-timing-CART');
    const labels = svgLabels(fig);
    expect(labels.some((l) => l.startsWith('CH STOP 56.10'))).toBe(true);
    expect(labels.some((l) => l.includes('57.25'))).toBe(false);
    expect(within(fig).getByTestId('ant-timing-CART-legend').textContent).toContain('channel stop, display only: 56.10, copied from the daily (swing) frame');
    expect(screen.queryByTestId('ant-timing-CART-moved')).toBeNull();
  });
  it('N: served levels that differ from this page\'s daily card are named; the lines drawn stay the daily card\'s', async () => {
    timing = () => ({ ...ready(), levels: { ...ready().levels, pivot: 60 } });
    await mount();
    await openTiming();
    expect(screen.getByTestId('ant-timing-CART-moved').textContent).toBe(ANT_TIMING_WORDS.moved);
    const labels = svgLabels(screen.getByTestId('ant-timing-CART'));
    expect(labels.some((l) => l.startsWith('PIVOT 58.34'))).toBe(true);
    expect(labels.some((l) => l.startsWith('PIVOT 60'))).toBe(false);
  });
  it('N: a failed read is an error with a retry, never "no bars"', async () => {
    tStatus = 500;
    await mount();
    await openTiming();
    const err = screen.getByTestId('ant-timing-CART-error');
    expect(err.getAttribute('role')).toBe('alert');
    expect(err.textContent).toContain('HTTP 500');
    expect(screen.queryByTestId('ant-timing-CART-none')).toBeNull();
    tStatus = 200;
    fireEvent.click(within(err).getByRole('button', { name: 'Try again' }));
    await flush();
    expect(screen.getByTestId('ant-timing-CART')).toBeTruthy();
    expect(timingCalls()).toHaveLength(2);
  });
  it('N: the server switch off reads as off, not as a chart', async () => {
    timing = () => ({ state: 'off' });
    await mount();
    await openTiming();
    expect(screen.getByTestId('ant-timing-CART-off').textContent).toBe(ANT_TIMING_WORDS.off);
  });
  it('430 px: the open timing tab fits (the house DOM guards)', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 430 });
    window.dispatchEvent(new Event('resize'));
    await mount();
    await openTiming();
    const view = screen.getByTestId('ant-view');
    expect(all(view).flatMap(problems)).toEqual([]);
    const svg = screen.getByTestId('ant-timing-CART').querySelector('svg.cm-svg')!;
    expect(svg.getAttribute('width')).toBeNull();
    expect(svg.getAttribute('viewBox')).toBe('0 0 620 260');
  });
});
