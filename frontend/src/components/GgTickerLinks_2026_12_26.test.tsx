/* The ticker links of the 🚩 / 👀 / 🎓 / 🥇 group (2026-12-26, ticker links spec §4 GG). Ajay: "Whenever I see a ticker I need it
 * to go to our details or ticker on SEPA please IN all these tabs."
 *
 * Real components, real router, real clicks. For every place: the symbol opens /sepa/SYM with from and the tab's own from_q;
 * Cmd / Ctrl / middle click is left to the browser; Enter reaches the link and nothing around it; the handler of the row or
 * card does not fire; the control beside it still does what the symbol did before. NEGATIVES: a string that is not a ticker,
 * and a served address that is not an in-app path, never become a link; no button in a link and no link in a button. */
import { act, cleanup, createEvent, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactElement } from 'react';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import onOpen from './__fixtures__/gajjala_on_open_golden_2026_10_15.json';
import potGolden from './__fixtures__/gajjala_potential_golden_2026_10_15.json';
import trGolden from './__fixtures__/gajjala_track_record_golden_2026_10_16.json';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import rosterGold from '../lib/__fixtures__/ggwRunRoster.golden.json';
import QQQ from '../test/fixtures/qqqFlowRead.json';

const M = vi.hoisted(() => ({ run: vi.fn(), user: null as any, phone: false }));
vi.mock('../lib/ggRunChart', async (orig) => ({ ...(await orig<typeof import('../lib/ggRunChart')>()), openGgRunChart: M.run }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: M.user, loading: false }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./GgWatchButton', () => ({ GgWatchButton: () => <span /> }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));
vi.mock('lightweight-charts', () => ({ ColorType: {}, CrosshairMode: {}, createChart: vi.fn() }));

import GajjalaBoard from './GajjalaBoard';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { GgwPager } from './GajjalaWatchLayout';
import { GgwStretch, Tile } from './GajjalaWatchTile';
import GgwNewPotStrip from './GgwNewPotStrip';
import GgwEodPotStrip from './GgwEodPotStrip';
import GgwRunRoster from './GgwRunRoster';
import GgRunnersStrip from './GgRunnersStrip';
import GgRunChart from './GgRunChart';
import { GgPotAll } from './GgPotAll';
import { GgHighSiPanel } from './GgHighSi';
import { GgDivergingPanel } from './GgDiverging';
import { GgDivergencePanel } from './GgDivergence';
import { GgPocPanel } from './GgPoc';
import { GgSiTrackSection } from './GgSiTrack';
import { GgSiAuditSection } from './GgSiAudit';
import { GgSsrNewSection } from './GgSsrNew';
import { GgSubFoldContext, GgSubState } from './GgFold';
import { GgStockfessorPanel } from './GgStockfessor';
import QqqFlowChip from './QqqFlowChip';
import { LukCard } from './LukCard';
import { LukScreens } from './LukScreens';
import { LukStrip } from './LukStrip';
import { PatternChart } from './PatternChart';
import { parseGgwNewPot } from '../lib/ggwNewPot';
import { parseGgwEodPot } from '../lib/ggwEodPot';
import { parseRunRoster } from '../lib/ggwRunRoster';
import { GGW_PHONE_MQ, parseGgw, type GgwBoard } from '../lib/gajjalaWatch';
import { sepaLinkTitle, showCardTitle } from '../lib/cardLinks';

const clone = (x: any): any => JSON.parse(JSON.stringify(x));
let loc: { path: string; search: string; state: any } = { path: '', search: '', state: null };
function Where() { const l = useLocation(); loc = { path: l.pathname, search: l.search, state: l.state }; return null; }
const row = vi.fn();
const at = (q: string) => `/chart-maps?${q}`;
const draw = (ui: ReactElement, q: string) => render(
  <MemoryRouter initialEntries={[at(q)]}><Where /><div onClick={row} onKeyDown={row} data-testid="around">{ui}</div></MemoryRouter>);
const GG_Q = 'tab=gajjala&sub=bull_flag&view=x';
const W_Q = 'tab=gajjala_watch&view=gg';

/** The one check every place goes through; the plain click comes last because it leaves the page. */
function opensSepa(a: Element, sym: string, q: string) {
  const href = a.getAttribute('href') || '';
  const [path, qs] = href.split('?');
  const p = new URLSearchParams(qs);
  expect(a.tagName).toBe('A');
  expect(path).toBe(`/sepa/${sym}`);
  expect(p.get('from')).toBe('chart-maps');
  expect(new URLSearchParams(p.get('from_q') || '').toString()).toBe(new URLSearchParams(q).toString());
  expect(a.closest('button')).toBeNull();
  expect(a.querySelector('button')).toBeNull();
  const own = a.classList.contains('sym-link');            // a served link keeps its bare <Link>: no row handler sits around it
  row.mockClear();
  for (const init of [{ metaKey: true }, { ctrlKey: true }, { button: 1 }]) {
    const ev = createEvent.click(a, init);
    fireEvent(a, ev);
    expect(ev.defaultPrevented).toBe(false);
    expect(loc.path + loc.search).toBe(at(q));
  }
  (a as HTMLElement).focus();
  expect(document.activeElement).toBe(a);
  expect(fireEvent.keyDown(a, { key: 'Enter' })).toBe(true); // not cancelled, so the browser turns it into the click below
  if (own) expect(row).not.toHaveBeenCalled();
  fireEvent.click(a, { detail: 0 });
  if (own) expect(row).not.toHaveBeenCalled();
  expect(loc.path).toBe(`/sepa/${sym}`);
  expect(loc.state).toEqual({ from: at(q), label: 'Chart Maps' });
}
const link = (el: ParentNode, sym: string) => {
  const hits = Array.from(el.querySelectorAll('a')).filter((a) => (a.getAttribute('href') || '').startsWith(`/sepa/${sym}?`));
  expect(hits, sym).toHaveLength(1);
  return hits[0];
};
const wellNested = (el: ParentNode) => expect(el.querySelectorAll('a button, button a, a a')).toHaveLength(0);
const flush = async (n = 6) => { for (let i = 0; i < n; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
const mem = (seed: Record<string, string> = {}) => {
  const m = new Map(Object.entries(seed));
  return { get length() { return m.size; }, key: (i: number) => [...m.keys()][i] ?? null, clear: () => m.clear(),
    getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); }, removeItem: (k: string) => { m.delete(k); } };
};
const serve = (pick: (u: URL) => unknown) => vi.stubGlobal('fetch', vi.fn(async (u: string) => (
  { ok: true, status: 200, json: async () => clone(pick(new URL(String(u), 'http://x')) ?? {}) })));

beforeEach(() => {
  M.user = null; M.phone = false; M.run.mockClear(); row.mockClear();
  vi.stubGlobal('localStorage', mem());
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: M.phone && q === GGW_PHONE_MQ, media: q, onchange: null,
    addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {}, dispatchEvent: () => false }));
  serve(() => ({}));
  vi.spyOn(console, 'error').mockImplementation(() => {});
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const ROWS = (parseGgw(watchFixture) as GgwBoard).rows;
const SYM = ROWS[0].symbol;

describe('👀 GG Watch', () => {
  it('a tile head: the symbol opens SEPA; the chart has no link', () => {
    draw(<Tile row={ROWS[0]} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false} onRemove={() => {}} />, W_Q);
    const tile = screen.getByTestId(`ggw-tile-${SYM}`);
    expect(tile.querySelectorAll('a')).toHaveLength(1);
    expect(tile.querySelector('figure a')).toBeNull();
    wellNested(tile);
    opensSepa(tile.querySelector('b.ggw-sym > a')!, SYM, W_Q);
  });
  it('⤢: the symbol opens SEPA and leaving gives the page its scroll back; Esc still closes', () => {
    document.body.style.overflow = '';
    const onClose = vi.fn();
    const r = draw(<Leaves><GgwStretch row={ROWS[0]} phone={false} removeLabel={null} onClose={onClose} onStep={null} /></Leaves>, W_Q);
    expect(document.body.style.overflow).toBe('hidden');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
    opensSepa(document.querySelector('[data-testid="ggw-stretch"] b.ggw-sym > a')!, SYM, W_Q);
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(document.body.style.overflow).toBe('');
    r.unmount();
  });
  it('a name chip: the name opens SEPA and does not toggle; "show" toggles and stays here; × removes', () => {
    const on = { toggle: vi.fn(), remove: vi.fn() };
    draw(<GgwPager rows={ROWS} onPage={(i) => i === 0} paged={false} cur={0} pages={1} usePick={false} busy={false} removeLabel="Remove"
                   onToggle={on.toggle} onPrev={() => {}} onNext={() => {}} onRemove={on.remove} />, W_Q);
    wellNested(screen.getByTestId('ggw-pager'));
    const show = screen.getByTestId(`ggw-pager-${SYM}`);
    expect([show.tagName, show.getAttribute('data-word'), show.getAttribute('aria-label'), show.getAttribute('aria-pressed')])
      .toEqual(['BUTTON', 'show', showCardTitle(SYM), 'true']);
    fireEvent.click(show);
    expect(on.toggle.mock.calls).toEqual([[SYM]]);
    fireEvent.click(screen.getByTestId(`ggw-pager-x-${SYM}`));
    expect(on.remove.mock.calls).toEqual([[SYM]]);
    expect(loc.path).toBe('/chart-maps');
    const a = screen.getByTestId(`ggw-ptk-${SYM}`).querySelector('a')!;
    expect(a.getAttribute('aria-label')).toBe(sepaLinkTitle(SYM));
    opensSepa(a, SYM, W_Q);
    expect(on.toggle).toHaveBeenCalledTimes(1);
  });
  it('on the board: "show" scrolls to the tile and keeps the page', async () => {
    const scrolled: string[] = [];
    const before = (Element.prototype as any).scrollIntoView;
    (Element.prototype as any).scrollIntoView = function (this: Element) { scrolled.push(this.id); };
    serve((u) => (u.pathname.endsWith('/gajjala-watch') ? watchFixture : {}));
    draw(<Leaves><GajjalaWatchBoard /></Leaves>, W_Q);
    await flush();
    fireEvent.click(await screen.findByTestId(`ggw-pager-${ROWS[1].symbol}`));
    await flush();
    expect(scrolled).toContain(`ggw-${ROWS[1].symbol}`);
    expect(loc.path).toBe('/chart-maps');
    wellNested(screen.getByTestId('ggw-board'));
    opensSepa(screen.getByTestId(`ggw-ptk-${ROWS[1].symbol}`).querySelector('a')!, ROWS[1].symbol, loc.search.slice(1));   // the board writes its own `per=`
    (Element.prototype as any).scrollIntoView = before;
  });
  const POT = { symbol: 'VESI', setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', text: 'served words', state: 'armed', live: true, kind: 'armed' };
  it.each([[true], [false]])('🆕 chip (seated %s): the name opens SEPA; the rest keeps its job; ✓ hides', (seated) => {
    const on = { focus: vi.fn(), open: vi.fn(), seen: vi.fn() };
    draw(<GgwNewPotStrip block={parseGgwNewPot({ state: 'ok', lead: '🆕', seen_label: '✓', items: [{ ...POT, url: '/chart-maps?focus=VESI' }] })}
                         rows={seated ? [{ symbol: 'VESI' }] : []} hidden={new Set()} onFocus={on.focus} onOpen={on.open} onSeen={on.seen} />, W_Q);
    const chip = screen.getByTestId('ggw-newpot-chip-VESI');
    wellNested(chip);
    fireEvent.click(chip.querySelector('.ggw-newpot-main')!);
    expect([on.focus.mock.calls, on.open.mock.calls]).toEqual(seated ? [[['VESI']], []] : [[], [['/chart-maps?focus=VESI']]]);
    opensSepa(link(chip, 'VESI'), 'VESI', W_Q);
    expect(on.focus.mock.calls.length + on.open.mock.calls.length).toBe(1);
    expect(on.seen).not.toHaveBeenCalled();
  });
  it('🌙 card: the name opens SEPA; the button inside keeps its job and names the ticker', () => {
    const on = { focus: vi.fn(), open: vi.fn() };
    draw(<GgwEodPotStrip block={parseGgwEodPot({ state: 'ok', lead: '🌙', title: 't', items: [{ ...POT, url: '/chart-maps?focus=VESI' }] })}
                         rows={[]} onFocus={on.focus} onOpen={on.open} />, W_Q);
    const card = screen.getByTestId('ggw-eodpot-card-VESI');
    wellNested(card);
    const go = screen.getByTestId('ggw-eodpot-go-VESI');
    expect(go.getAttribute('aria-label')).toBe(`${showCardTitle('VESI')}: 🌀 Intraday VCP served words`);
    fireEvent.click(go);
    expect(on.open.mock.calls).toEqual([['/chart-maps?focus=VESI']]);
    opensSepa(link(card, 'VESI'), 'VESI', W_Q);
    expect(on.open).toHaveBeenCalledTimes(1);
  });
  it('📅 roster: the name opens SEPA; "chart" opens the run chart with the roster as its list', () => {
    const block = parseRunRoster(clone((rosterGold as any).runners))!;
    draw(<GgwRunRoster block={block} phone={false} onChanged={() => {}} />, W_Q);
    const li = screen.getByTestId('ggw-rr-row-GLXG');
    wellNested(li);
    const chart = screen.getByTestId('ggw-rr-sym-GLXG');
    expect(chart.getAttribute('data-word')).toBe('chart');
    fireEvent.click(chart);
    expect(M.run.mock.calls).toEqual([['GLXG', block.rows.map((r) => r.symbol)]]);
    opensSepa(link(li, 'GLXG'), 'GLXG', W_Q);
    expect(M.run).toHaveBeenCalledTimes(1);
  });
  it('📅 roster fold: the record\'s ticker column and the "not seated" symbols link; a name\'s own table holds words', async () => {
    const G = rosterGold as any;
    serve((u) => (u.pathname.endsWith('/track') || u.pathname.includes('runners/track') ? (u.searchParams.get('symbol') ? G.track_symbol : G.track_all) : {}));
    draw(<GgwRunRoster block={parseRunRoster(clone(G.runners))!} phone={false} onChanged={() => {}} />, W_Q);
    const det = screen.getByTestId('ggw-rr-info') as HTMLDetailsElement;
    act(() => { det.open = true; fireEvent(det, new Event('toggle')); });
    await flush();
    const trs = Array.from(screen.getByTestId('ggw-rr-track-table').querySelectorAll('tbody tr'));
    expect(trs.length).toBeGreaterThan(0);
    for (const tr of trs) {
      expect(tr.querySelectorAll('a')).toHaveLength(1);
      expect(tr.querySelector('td')!.firstElementChild!.tagName).toBe('A');
    }
    fireEvent.click(screen.getByTestId('ggw-rr-hist-btn-BGLC'));
    await flush();
    expect(screen.getByTestId('ggw-rr-doc-table-BGLC').querySelector('a')).toBeNull();
    const ns = screen.getAllByTestId('ggw-rr-not-seated');
    expect(ns.map((p) => p.textContent)).toEqual(G.runners.not_seated.map((n: any) => n.text));
    opensSepa(link(ns[0], 'HZN'), 'HZN', W_Q);
  });
});

/** Unmounts its child once the router leaves the page — what the real route does. */
function Leaves({ children }: { children: ReactElement }) {
  return useLocation().pathname === '/chart-maps' ? children : null;
}

const RUN = (over: object = {}) => ({ state: 'ok', title: '📅 served', text: '2', refresh_sec: 0, fold_at: 8, fold_at_phone: 3, more_text: '+{n} more',
  less_text: 'less', n: 2, n_not_read: 0, no_bars: 0, removed_text: 'served gone', removed: [{ symbol: 'VIVS', run_text: '+241%', today_pct: 1, text: 'served' }],
  rows: ['MEDS', 'MSS'].map((symbol) => ({ symbol, run_pct: 50, run_text: '+50%', timing: null, timing_text: null, peak_et: null, float_text: null,
    float_title: null, past_winner_text: null, past_winner_title: null, broker_text: null, today_state: null, today_pct: null, today_text: null, title: null })), ...over });

describe('📅 runners', () => {
  it('a chip: the name opens SEPA; "chart" opens the run chart; a removed name links too', async () => {
    serve(() => RUN());
    draw(<GgRunnersStrip />, GG_Q);
    const chip = await screen.findByTestId('ggr-chip-MEDS');
    wellNested(chip);
    fireEvent.click(screen.getByTestId('ggr-open-MEDS'));
    expect(M.run.mock.calls).toEqual([['MEDS', ['MEDS', 'MSS']]]);
    expect(loc.path).toBe('/chart-maps');
    expect(link(screen.getByTestId('ggr-removed-VIVS'), 'VIVS').textContent).toBe('VIVS');
    opensSepa(link(chip, 'MEDS'), 'MEDS', GG_Q);
    expect(M.run).toHaveBeenCalledTimes(1);
  });
  it('📱 a mini: the name opens SEPA; the gain opens the run chart', async () => {
    M.phone = true;
    serve(() => RUN());
    draw(<GgRunnersStrip />, GG_Q);
    const gain = await screen.findByTestId('ggr-mini-MSS');
    wellNested(gain.parentElement!);
    fireEvent.click(gain);
    expect(M.run.mock.calls).toEqual([['MSS', ['MEDS', 'MSS']]]);
    opensSepa(link(gain.parentElement!, 'MSS'), 'MSS', GG_Q);
    expect(M.run).toHaveBeenCalledTimes(1);
  });
  it('the run chart title: the symbol opens SEPA and the page scrolls again after', () => {
    document.body.style.overflow = '';
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})));
    const onClose = vi.fn();
    draw(<Leaves><GgRunChart symbol="MEDS" list={['MEDS']} onClose={onClose} onStep={null} /></Leaves>, GG_Q);
    expect(document.body.style.overflow).toBe('hidden');
    opensSepa(link(screen.getByTestId('ggrc-title'), 'MEDS'), 'MEDS', GG_Q);
    expect(onClose).not.toHaveBeenCalled();
    expect(document.body.style.overflow).toBe('');
  });
});

describe('🚩 Gajjala board — every line that names a ticker', () => {
  const HAND = (hand as any).boards, POT = (potGolden as any).boards, OPEN = (onOpen as any).boards, TR = (trGolden as any).boards;
  const board = async (b: any, q: string) => {
    const full = clone(b);
    full.session = { ...(full.session || {}), refresh_sec: 0 };
    serve((u) => (u.pathname.endsWith('/chart-maps/gajjala') ? full : {}));
    const r = draw(<GajjalaBoard />, q);
    await waitFor(() => expect(r.container.querySelector('.gg-board[data-state="loaded"]')).not.toBeNull());
    return r.container;
  };
  const CARD = '/chart-maps?tab=gajjala&sub=bull_flag&focus=PFAI';

  it('🎯 A+ line: symbol to SEPA, the rest to its card', async () => {
    const q = 'tab=gajjala&sub=bull_flag';
    await board(OPEN.bull_flag, q);
    const r = OPEN.bull_flag.enterable.rows[0];
    const pill = screen.getByTestId(`gg-aplus-row-${r.symbol}-${r.setup}`);
    expect(pill.textContent).toBe(r.text);
    const card = screen.getByTestId(`gg-aplus-card-${r.symbol}-${r.setup}`);
    expect(card.getAttribute('aria-label')).toContain(showCardTitle(r.symbol));
    fireEvent.click(card);
    expect(loc.path + loc.search).toBe(r.href);
    cleanup();
    await board(OPEN.bull_flag, q);
    opensSepa(link(screen.getByTestId(`gg-aplus-row-${r.symbol}-${r.setup}`), r.symbol), r.symbol, q);
  });
  it.each(['//evil.example/x', 'https://evil.example', null])('NEGATIVE: an A+ row served %j → only the SEPA link', async (href) => {
    const b = clone(OPEN.bull_flag);
    b.enterable.rows.forEach((r: any) => { r.href = href; });
    const c = await board(b, 'tab=gajjala&sub=bull_flag');
    const links = Array.from(screen.getByTestId('gg-aplus').querySelectorAll('a'));
    expect(links).toHaveLength(b.enterable.rows.length);
    for (const a of links) expect(a.getAttribute('href')).toMatch(/^\/sepa\/[A-Z]+\?from=chart-maps/);
    expect(c.innerHTML).not.toContain('evil.example');
  });
  it('🌙 recap and 🌅 Day-2 rows: symbol to SEPA, the rest to its card', async () => {
    const b = clone(HAND.postmarket);
    b.postmarket.recap.rows = b.postmarket.recap.rows.map((r: any) => ({ ...r, setup: 'bull_flag', href: CARD }));
    const q = 'tab=gajjala&sub=postmarket';
    await board(b, q);
    opensSepa(link(screen.getByTestId('gg-recap-row-PFAI-bull_flag'), 'PFAI'), 'PFAI', q);
    cleanup();
    const d = clone(HAND.premarket);
    d.day2 = { title: 'served', rows: [{ symbol: 'PFAI', text: 'PFAI · served day two', href: CARD }] };
    const pq = 'tab=gajjala&sub=premarket';
    await board(d, pq);
    fireEvent.click(screen.getByTestId('gg-day2-link-PFAI'));
    expect(new URLSearchParams(loc.search).get('focus')).toBe('PFAI');
    cleanup();
    await board(d, pq);
    opensSepa(link(screen.getByTestId('gg-day2-row-PFAI'), 'PFAI'), 'PFAI', pq);
  });
  it('🧠 strip: the symbol opens SEPA without focusing; the rest of the row focuses the tile', async () => {
    const q = 'tab=gajjala&sub=bull_flag';
    const c = await board(POT.bull_flag, q);
    const btn = screen.getByTestId('gg-potential-row-JJJ');
    wellNested(c.querySelector('[data-testid="gg-potential"]')!);
    expect(btn.getAttribute('aria-label')).toContain(showCardTitle('JJJ'));
    const a = link(btn.parentElement!, 'JJJ');
    fireEvent.click(btn);
    await waitFor(() => expect(new URLSearchParams(loc.search).get('focus')).toBe('JJJ'));
    expect(loc.path).toBe('/chart-maps');
    expect(a.isConnected).toBe(true);
    cleanup();
    await board(POT.bull_flag, q);
    opensSepa(link(screen.getByTestId('gg-potential-row-JJJ').parentElement!, 'JJJ'), 'JJJ', q);
  });
  it('📈 Track rows, the 👀 line and the 🧠 list: symbol to SEPA, the card control beside it', async () => {
    const q = 'tab=gajjala&sub=potential';
    const b = POT.potential;
    const t = b.track.today.rows[0], w = b.watch.symbols[0], p = b.all_potentials.rows[0];
    const places: [string, () => Element][] = [
      [t.symbol, () => screen.getByTestId(`gg-track-row-${t.symbol}-${t.setup}`).querySelector('.gg-track-text')!],
      [w.symbol, () => screen.getByTestId(`gg-watch-tk-${w.symbol}`).parentElement!],
      [p.symbol, () => screen.getByTestId(`gg-potall-row-${p.symbol}-${p.setup}`)],
    ];
    for (const [sym, el] of places) {
      await board(b, q);
      wellNested(el());
      opensSepa(link(el(), sym), sym, q);
      cleanup();
    }
    await board(b, q);
    const card = screen.getByTestId(`gg-watch-card-${w.symbol}`);
    expect([card.tagName, card.getAttribute('data-word'), card.getAttribute('aria-label')]).toEqual(['A', 'card', showCardTitle(w.symbol)]);
    fireEvent.click(card);
    expect(loc.path + loc.search).toBe(w.href);
  });
  it('NEGATIVE: a 👀 name with no safe card address keeps its name and its SEPA link, with no card control', async () => {
    const b = clone(POT.potential);
    b.watch.symbols[0].href = '//evil.example/x';
    const c = await board(b, 'tab=gajjala&sub=potential');
    expect(screen.getByTestId('gg-watch').textContent).toBe(b.watch.text);
    expect(screen.getByTestId(`gg-watch-tk-${b.watch.symbols[0].symbol}`).tagName).toBe('A');
    expect(screen.queryByTestId(`gg-watch-card-${b.watch.symbols[0].symbol}`)).toBeNull();
    expect(c.innerHTML).not.toContain('evil.example');
  });
  it('🏁 record: the ticker opens SEPA; "card" at the end of the cell opens the card', async () => {
    const q = 'tab=gajjala&sub=track_record';
    await board(TR['5d'], q);
    const r = TR['5d'].track_record.days.flatMap((d: any) => d.rows).find((x: any) => x.href);
    const card = screen.getByTestId(`gg-tr-card-${r.key}`);
    const cell = card.parentElement!;
    expect(cell.lastElementChild).toBe(card);
    fireEvent.click(card);
    expect(loc.path + loc.search).toBe(r.href);
    cleanup();
    await board(TR['5d'], q);
    opensSepa(link(screen.getByTestId(`gg-tr-card-${r.key}`).parentElement!, r.symbol), r.symbol, q);
  });
  it('🚫 strip: the name opens SEPA; ✕ still removes and does not leave', async () => {
    M.user = { email: 'owner@example.com', is_admin: true };
    const b = clone(OPEN.bull_flag);
    b.broker_flags = { ...b.broker_flags, editable: true, symbols: ['ABCD'] };
    const q = 'tab=gajjala&sub=bull_flag';
    await board(b, q);
    const pill = screen.getByTestId('gg-broker-sym-ABCD');
    wellNested(pill);
    const f = vi.mocked(fetch);
    fireEvent.click(within(pill).getByTestId('gg-broker-del-ABCD'));
    await flush(2);
    expect(f.mock.calls.some(([u, i]) => String(u).includes('broker-flags') && i?.method === 'DELETE')).toBe(true);
    expect(loc.path).toBe('/chart-maps');
    opensSepa(link(screen.getByTestId('gg-broker-sym-ABCD'), 'ABCD'), 'ABCD', q);
  });
});

describe('🧠 list and the off-layout card', () => {
  it('NEGATIVE: a served row whose symbol is not a ticker stays text', () => {
    const { container } = draw(<GgPotAll block={{ rows: [{ symbol: 'QQQ·50', setup: 'x', text: 'QQQ·50 · served' }] } as any} />, GG_Q);
    expect(container.querySelector('a')).toBeNull();
    expect(container.textContent).toBe('QQQ·50 · served');
  });
  const bars = Array.from({ length: 12 }, (_, i) => ({ t: `2026-12-23 10:${String(i * 5).padStart(2, '0')}`, o: 4, h: 4.1, l: 3.9, c: 4, v: 1000 }));
  const tile = { symbol: 'IONQ', name: 'IonQ', href: '/sepa/IONQ?tab=supply', bars, lines: [], bands: [] } as any;
  it('a card that opens ⤢: the symbol opens SEPA and never the view; the card still opens the view', () => {
    const open = vi.fn();
    const { container } = draw(<PatternChart tile={tile} onOpenView={open} />, GG_Q);
    const body = container.querySelector('.cm-tile-openview')!;
    fireEvent.click(body.querySelector('svg')!);
    expect(open).toHaveBeenCalledTimes(1);
    opensSepa(body.querySelector('.cm-tile-id > b > a')!, 'IONQ', GG_Q);
    expect(open).toHaveBeenCalledTimes(1);
  });
  it('NEGATIVE: every other board keeps its whole-card link and gains none inside it', () => {
    const { container } = draw(<PatternChart tile={tile} />, GG_Q);
    expect(container.querySelectorAll('a')).toHaveLength(1);
    expect(container.querySelector('.sym-link')).toBeNull();
  });
});

describe('served SEPA links carry the source now', () => {
  const H = (s: string) => `/sepa/${s}?tab=supply`;
  const heads = [['symbol', 'served'], ['x', 'served x']];
  const line = { symbol: 'AAAA', text: 'AAAA served', state_label: 'AAAA served', href: H('AAAA') };
  const bad = { symbol: 'BBBB', text: 'BBBB served', state_label: 'BBBB served', href: '//evil.example/BBBB' };
  const two = [line, bad];
  const unfold = (id: string) => { const d = screen.getByTestId(id) as HTMLDetailsElement; act(() => { d.open = true; fireEvent(d, new Event('toggle')); }); };
  const places: [string, () => ReactElement, string[]][] = [
    ['🩳 High SI', () => <GgHighSiPanel block={{ chartless: two } as any} />, []],
    ['🌱 Diverging', () => <GgDivergingPanel block={{ chartless: two } as any} />, []],
    ['🧨 Divergence', () => <GgDivergencePanel block={{ chartless: two } as any} />, []],
    ['⛔ New SSR', () => <GgSsrNewSection block={{ groups: [{ key: 'a', summary: 's', open: true, rows: two }] } as any} />, []],
    ['🩳 SI track', () => <GgSiTrackSection block={{ summary_text: 's', heads, days: [{ date: 'd', rows: two }] } as any} />, ['gg-st']],
    ['🩳 SI follow', () => <GgSiTrackSection block={{ summary_text: 's', follow: { summary_text: 's', names_heads: heads, names: two } } as any} />, ['gg-st', 'gg-st-follow']],
    ['SI audit', () => <GgSiAuditSection block={{ summary_text: 's', heads, rows: two } as any} />, ['gg-sa']],
    ['🎯 POC table', () => <GgPocPanel block={{ summary_text: 's', heads, days: [{ date: 'd', rows: two }] } as any} emptyNote={null} onDay={() => {}} />, ['gg-poc-units']],
    ['the closed fold\'s lines', () => (
      <GgSubFoldContext.Provider value="k"><GgSubState lines={two.map((l) => ({ kind: 'chartless', key: l.symbol, text: l.text, href: l.href }))} /></GgSubFoldContext.Provider>), []],
    ['🥇 Luk scan', () => <LukScreens screen={{ key: 'k', title: 't', heads: heads.map(([key, label]) => ({ key, label })), rows: two } as any} />, []],
    ['🥇 Luk card with no bars', () => <LukCard tile={{ ...line, setup: 's', state: 'x', bars5: [], criteria: [] } as any} />, []],
  ];
  it.each(places)('%s', (_n, ui, folds) => {
    const { container } = draw(ui(), GG_Q);
    folds.forEach(unfold);
    expect(container.innerHTML).not.toContain('evil.example');
    const links = container.querySelectorAll('a');
    expect(links).toHaveLength(1);
    expect(new URLSearchParams(links[0].getAttribute('href')!.split('?')[1]).get('tab')).toBe('supply');
    opensSepa(links[0], 'AAAA', GG_Q);
  });
  it('NEGATIVE: a Luk card whose served address is another site prints the symbol only', () => {
    const { container } = draw(<LukCard tile={{ ...bad, setup: 's', state: 'x', bars5: [], criteria: [] } as any} />, GG_Q);
    expect(container.querySelector('a')).toBeNull();
    expect(container.textContent).toContain('BBBB');
  });
});

describe('🎓 record, 🥇 strip, 🚦 QQQ flow', () => {
  it('🎓: only the symbol cell links; a cell that is not a ticker does not', () => {
    draw(<GgStockfessorPanel block={{ title: 't', track: { rows: [{ date: '2026-12-01', symbol: 'AAAA', in_text: 'IN' }, { symbol: 'served words' }] } } as any} />, GG_Q);
    const table = screen.getByTestId('gg-sf-track-table');
    expect(table.querySelectorAll('a')).toHaveLength(1);
    expect(screen.getByTestId('gg-sf-track-symbol-1').textContent).toBe('served words');
    opensSepa(link(screen.getByTestId('gg-sf-track-symbol-0'), 'AAAA'), 'AAAA', GG_Q);
  });
  it('🥇 market lines: QQQ links; NEGATIVE "QQQ·50", "IWM·QQQ" and "tiers" stay text', () => {
    const rows = [['QQQ', 'QQQ: 9 over 21'], ['QQQ·50', 'QQQ over its 50'], ['IWM·QQQ', 'IWM against QQQ'], ['tiers', 'tiers served']]
      .map(([symbol, text]) => ({ symbol, text }));
    draw(<LukStrip strip={{ folded: false, market_state: { title: 't', rows } } as any} />, GG_Q);
    const ul = screen.getByTestId('luk-market');
    expect(ul.querySelectorAll('a')).toHaveLength(1);
    expect(Array.from(ul.children).map((li) => li.textContent)).toEqual(rows.map((r) => r.text));
    opensSepa(link(ul, 'QQQ'), 'QQQ', GG_Q);
  });
  it('🚦 the owner\'s panel: names and movers link, groups do not', async () => {
    M.user = { is_primary_admin: true, is_admin: true };
    serve(() => QQQ);
    draw(<QqqFlowChip />, W_Q);
    fireEvent.click(await screen.findByTestId('qqf-chip'));
    const names = screen.getAllByTestId('qqf-name-row');
    expect(names.length).toBeGreaterThan(0);
    for (const tr of names) expect(tr.querySelector('th a')!.textContent).toBe(tr.getAttribute('data-symbol'));
    for (const m of Array.from(document.querySelectorAll('.qqf-mover'))) expect(m.querySelectorAll('a')).toHaveLength(1);
    expect(screen.getByTestId('qqf-groups').querySelector('a')).toBeNull();
    const sym = names[0].getAttribute('data-symbol')!;
    opensSepa(names[0].querySelector('th a')!, sym, W_Q);
  });
});
