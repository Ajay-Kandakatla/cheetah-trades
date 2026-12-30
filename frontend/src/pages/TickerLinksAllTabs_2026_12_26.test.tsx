/* Every ticker on every named tab opens its SEPA page (2026-12-26). Ajay: "Whenever I see a ticker I need it to go to our
 * details or ticker on SEPA please IN all these tabs."
 *
 * The real pages (Chart Maps, the two /sepa views, the SEPA detail page), the real router, the tabs' own fixtures
 * (test/tickerTabsWorld), every fold open. Three checks per tab:
 *   1. no served ticker is printed outside a /sepa/ link; what is allowed is listed below with its reason, and an entry
 *      nobody needs any more fails too;
 *   2. no link inside a button, no button inside a link, no link in a link;
 *   3. there and back: the exact tab and sub-view, by router state and, in a new tab, from the address alone.
 * Only the API, the user and the TV chart library are stand-ins. jsdom has no layout: looks are checked in a browser. */
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { answer, servedTickers, BNF_FILE, LUK_FILE, TABS, type BackendBoards } from '../test/tickerTabsWorld';
import { tvcPickForTests } from '../test/tvcPick';
import shortlist from '../test/fixtures/daily_shortlist.json';

vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: { email: 'x', is_admin: true, is_primary_admin: true }, loading: false }) }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps', 'catalysts', 'sepa']), catalog: [], email: null }),
}));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('lightweight-charts', () => ({ ColorType: {}, CrosshairMode: {}, createChart: vi.fn() }));
/* The 5-min box and his own list have their own files and CommonWatchWire_2026_12_29.test: here a card draws its strategy's chart alone. */
vi.mock('../components/CommonWatchRich', () => ({ CommonWatchRich: ({ own }: any) => <>{own}</>, CwRichProvider: ({ children }: any) => <>{children}</> }));   // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('../components/CommonWatchMine', () => ({ CommonWatchMine: () => null, CwPlus: () => null }));
import ChartMaps from './ChartMaps';
import { SepaCandidatePage } from './SepaCandidate';
import { SepaViewGate } from '../components/SepaShortTerm';
import { TickerCell } from '../components/TickerCell';

/** Tickers that stay plain text: where (the nearest test id, or the tab strip), which, and why. */
const PLAIN: { tab: RegExp; at: string; tickers: string[]; why: string }[] = [
  { tab: /^GG Watch$/, at: 'cm-tabs-bar', tickers: ['AMD'], why: 'the name of the 🌀 AMD Raided tab, a pattern and not the stock' },
  { tab: /^Gajjala, recap$/, at: 'gg-tile-AVGR', tickers: ['AVGR'], why: 'the company name in the fixture is "AVGR Inc"; the ticker beside it links' },
  { tab: /^Luk/, at: 'luk-market-note', tickers: ['IWM'], why: 'a served sentence with no symbol field; the lines above it link IWM' },
  { tab: /^SEPA Short Term$/, at: 'sst-param-SST-PP-flag_zone_pct', tickers: ['VRDN', 'BRBR'], why: 'a rule note that names two past examples, no symbol field' },
  { tab: /^Dual Momentum$/, at: 'cm-dm-next-row-ZQXE', tickers: ['ZQXE'], why: 'a next-in-line row served with no address; DualMomentumNextInLine.test pins it as text' },
];
/** Older than this change and shared by about 17 boards: the default PatternChart card is one link with its ➕ / TV / badge buttons inside. */
const CARD_LINK = 'a > .cm-tile';
const CARD_LINK_TABS = /^(Dual Momentum|High Beta)/;
const NESTED = 'a a, a button, button a, button button, [role="button"] a, a [role="button"]';

const FS = 'node:fs';
let be: BackendBoards;
let served: Set<string>;
let loc = '';
beforeEach(async () => {
  const fs = await import(/* @vite-ignore */ FS);
  const read = (f: string) => JSON.parse(fs.readFileSync(`../${f}`, 'utf8'));
  be = { luk: read(LUK_FILE), bnf: read(BNF_FILE) };
  served = new Set();
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); }, removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(), key: (i: number) => [...m.keys()][i] ?? null, get length() { return m.size; },
  });
  tvcPickForTests('house');
  vi.stubGlobal('EventSource', class { close() {} addEventListener() {} removeEventListener() {} });
  Element.prototype.scrollIntoView = vi.fn();
  vi.spyOn(console, 'error').mockImplementation(() => {});
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const body = JSON.parse(JSON.stringify(answer(String(u), be)));
    servedTickers(body, served);
    return { ok: true, status: 200, json: async () => body, text: async () => '' } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const flush = async (n = 6) => { for (let i = 0; i < n; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
function Probe() { const l = useLocation(); loc = l.pathname + l.search; return null; }
async function open(url: string) {
  const r = render(
    <MemoryRouter initialEntries={[url]}>
      <Probe />
      <Routes>
        <Route path="/chart-maps" element={<ChartMaps />} />
        <Route path="/sepa" element={<SepaViewGate strict={<div>strict list</div>} />} />
        <Route path="/sepa/:symbol" element={<SepaCandidatePage />} />
      </Routes>
    </MemoryRouter>);
  await flush(12);
  return r.container;
}
/** Opens every fold and every "expand" button, and what those reveal. */
async function unfold(c: HTMLElement) {
  const done = new Set<Element>();
  for (let round = 0; round < 4; round += 1) {
    for (const d of Array.from(c.querySelectorAll('details'))) if (!d.open) act(() => { d.open = true; fireEvent(d, new Event('toggle')); });
    for (const b of Array.from(c.querySelectorAll('button[aria-expanded="false"]'))) if (!done.has(b)) { done.add(b); fireEvent.click(b); }
    await flush(4);
  }
}
const inLink = (el: Element) => el.closest('a[href^="/sepa/"]');
/** Every served ticker the page prints: in a link, or where it is not. */
function sweep(root: Element, tickers: Set<string>) {
  const linked = new Set<string>();
  const bare: { ticker: string; at: string; text: string }[] = [];
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const el = n.parentElement!;
    if (el.closest('style, script')) continue;
    for (const t of (n.textContent || '').match(/[A-Z0-9](?:[A-Z0-9.\-]*[A-Z0-9])?/g) ?? []) {
      if (!tickers.has(t)) continue;
      if (inLink(el)) linked.add(t);
      else bare.push({ ticker: t, at: el.closest('[data-testid]')?.getAttribute('data-testid') ?? 'nowhere', text: (n.textContent || '').slice(0, 120) });
    }
  }
  return { linked, bare };
}
const nested = (root: ParentNode) => Array.from(root.querySelectorAll(NESTED))
  .filter((e) => !(e.tagName === 'BUTTON' && e.closest(CARD_LINK)));
const linkTo = (root: ParentNode, sym: string) => Array.from(root.querySelectorAll('a'))
  .find((a) => (a.getAttribute('href') || '').split('?')[0] === `/sepa/${sym}`) ?? null;

describe('the sweep itself', () => {
  it('sees a bare ticker, a nested button and a nested link when there is one', () => {
    const box = document.createElement('div');
    box.innerHTML = '<a href="/sepa/AAA?x=1">AAA</a><b data-testid="here">AAA +2%</b><a href="/chart-maps?focus=BBB">BBB</a><p>AAAB AA</p>'
      + '<button><a href="/sepa/AAA">AAA</a></button><a href="/x"><button>x</button></a><a href="/x"><div class="cm-tile"><button>old</button></div></a>';
    const r = sweep(box, new Set(['AAA', 'BBB']));
    expect([...r.linked]).toEqual(['AAA']);
    expect(r.bare.map((b) => [b.ticker, b.at])).toEqual([['AAA', 'here'], ['BBB', 'nowhere']]);
    expect(nested(box).map((e) => e.tagName)).toEqual(['A', 'BUTTON']);
  });
});

describe('every named tab', () => {
  const used = new Set<string>();
  it.each(TABS)('$tab: every ticker is a SEPA link, and no control sits inside another', async ({ tab, url, see }) => {
    const c = await open(url);
    await unfold(c);
    if (tab.startsWith('Watch List')) {                           // 2026-12-30: the Daily Shortlist's full text is swept too, not left closed
      expect(c.querySelector('[data-testid="ds-raw"] .cw-fold-head')!.getAttribute('aria-expanded')).toBe('true');
      expect(c.querySelector('[data-testid="ds-raw"]')!.textContent).toContain(shortlist.served.report.raw_text);
    }
    const { linked, bare } = sweep(document.body, served);
    for (const s of see) expect(linked, `${s} is drawn and linked`).toContain(s);
    const allowed = PLAIN.filter((p) => p.tab.test(tab));
    const left = bare.filter((b) => !allowed.some((p) => p.at === b.at && p.tickers.includes(b.ticker) && used.add(p.at)));
    expect(left).toEqual([]);
    for (const a of Array.from(document.querySelectorAll('a[href*="/sepa/"]'))) {
      expect(a.getAttribute('href')).toMatch(/^\/sepa\/(?=[^?]*[A-Z])[A-Z0-9][A-Z0-9.-]{0,9}(\?|$)/);
    }
    for (const s of see) expect(linkTo(c, s)!.getAttribute('href'), s).toMatch(/[?&]from=[a-z-]+&from_q=/);
    expect(nested(document.body).map((e) => e.outerHTML.slice(0, 160))).toEqual([]);
    expect(document.querySelector(`${CARD_LINK} button`) !== null, 'the old whole-card link').toBe(CARD_LINK_TABS.test(tab));
  });
  it('N: every plain-text exception is still needed', () => {
    expect([...used].sort()).toEqual(PLAIN.map((p) => p.at).sort());
  });
});

describe('there and back', () => {
  const backButton = () => waitFor(() => {
    const b = document.querySelector<HTMLButtonElement>('.sepa-candidate-page__back');
    expect(b).not.toBeNull();
    return b!;
  });
  const same = (a: string, b: string) => {
    const [pa, qa] = a.split('?'), [pb, qb] = b.split('?');
    expect(pa).toBe(pb);
    expect(Object.fromEntries(new URLSearchParams(qa))).toEqual(Object.fromEntries(new URLSearchParams(qb)));
  };
  it.each(TABS)('$tab', async ({ url, see: [sym] }) => {
    const c = await open(url);
    if (!linkTo(c, sym)) await unfold(c);
    const here = loc;                                             // GG Watch writes its own `per=` into the address first
    for (const [k, v] of new URLSearchParams(url.split('?')[1])) expect(new URLSearchParams(here.split('?')[1]).get(k)).toBe(v);
    const a = linkTo(c, sym)!;
    const href = a.getAttribute('href')!;
    fireEvent.click(a);
    expect(loc).toBe(href);
    fireEvent.click(await backButton());                          // the router state
    await flush(12);
    expect(loc).toBe(here);
    if (!linkTo(c, sym)) await unfold(c);
    expect(linkTo(c, sym)).not.toBeNull();
    cleanup();

    const d = await open(href);                                   // a new tab: the address is all it has
    fireEvent.click(await backButton());
    await flush(12);
    same(loc, here);
    if (!linkTo(d, sym)) await unfold(d);
    expect(linkTo(d, sym)).not.toBeNull();
  });
});

describe('where the packages meet', () => {
  it('a chart shared by two pages names the page he was on', async () => {
    const back = async (url: string, box: string) => {
      const c = await open(url);
      if (!c.querySelector(box)) await unfold(c);
      fireEvent.click(linkTo(c.querySelector(box)!, 'CART')!);
      const text = (await waitFor(() => { const b = document.querySelector('.sepa-candidate-page__back'); expect(b).not.toBeNull(); return b!; })).textContent;
      cleanup();
      return text;
    };
    expect(await back('/chart-maps?tab=gajjala_watch&cw=swing', '[data-testid="cw-chart-CART"]')).toBe('← Back to Watch List');
    expect(await back('/sepa?view=antonacci', '[data-testid="ant-card-CART"] figcaption')).toBe('← Back to Antonacci');
  });
  it('N: TickerCell (Chart Patterns) prints an index, an option or a blank as text; a ticker links', () => {
    const cell = (symbol: string) => render(<MemoryRouter><TickerCell symbol={symbol} /></MemoryRouter>).container;
    for (const s of ['^VIX', 'SPX', 'O:SPY261219C00600000', 'ES=F', '//EVIL.EXAMPLE', '']) {
      const c = cell(s);
      expect(c.querySelector('a'), s).toBeNull();
      expect(c.textContent).toBe(s);
    }
    expect(linkTo(cell('BRK.B'), 'BRK.B')).not.toBeNull();
  });
});
