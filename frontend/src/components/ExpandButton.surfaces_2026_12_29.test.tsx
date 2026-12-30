/* ⤢ on every card (2026-12-29, spec shared-expand rev 2 §2, §5 F, §6.2 F). Ajay 2026-12-29: "Add the same Expand button on
 * SEPA candidate menu top-right, every relevant SEPA candidate/chart card".
 *
 * Every surface of this branch, one table: the owner's button opens that card's own ticker on that card's own frame, by
 * click, Enter and Space, and the card's own navigation does not fire. The button is outside any link and any other
 * button; the one agreed exception is the PatternChart tile, which IS one link (TV ↗ / Yahoo ↗ / ➕ sit in it too).
 * NEGATIVES: nobody signed in or another user → today's DOM, no button, no request; `onOpenView` and `chartOnly` charts,
 * index symbols, an unlisted research pin and a toggle without `symbol` draw none; the ticker still opens its SEPA page. */
import { type ReactElement } from 'react';
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CurrentUser } from '../hooks/useUser';
import { publishCachedUser } from '../hooks/userCache';
import { closeExpandView, useExpandOpen } from '../lib/expandView';
import { attRow, type AttRow } from '../lib/analystTargetsTab';
import { rwRow } from '../lib/researchWatch';
import { parseRules, SST_PATH, SST_RULES_PATH, type SstReply, type SstSection } from '../lib/sepaShortTerm';
import type { CmTile } from '../lib/chartMaps';
import ANT from './__fixtures__/antonacci_2026_12_24.json';
import SST from './__fixtures__/sst_2026_12_24.json';
import { AnalystTargetCard } from './AnalystTargetCard';
import { AntonacciCard } from './AntonacciCard';
import { BrokenTrendSection } from './BrokenTrendSection';
import { GgPocPanel } from './GgPoc';
import { PatternChart } from './PatternChart';
import { ResearchWatchCard } from './ResearchWatchCard';
import { SepaCandidateCard } from './SepaCandidateCard';
import { SepaShortTerm } from './SepaShortTerm';
import { SstChartToggle } from './SstChartToggle';
import { BwTile } from '../pages/BigWinners';
import { SepaCandidatePage } from '../pages/SepaCandidate';

vi.mock('./AnalystTargetChart', () => ({ AnalystTargetChart: () => null }));
vi.mock('./SstRuleChart', () => ({ SstRuleChart: () => null }));
vi.mock('./LiveCandlesChart', () => ({ default: () => null, LiveCandlesChart: () => null }));

const owner = { is_primary_admin: true } as unknown as CurrentUser;
const guest = { is_primary_admin: false } as unknown as CurrentUser;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const START = '/start?x=1';

let loc = '';
function Probe() { const l = useLocation(); loc = l.pathname + l.search; return null; }
const at = (el: ReactElement, path = START) => render(<MemoryRouter initialEntries={[path]}><Probe />{el}</MemoryRouter>);
const flush = () => act(async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0)); });
const signIn = (u: CurrentUser | null) => act(() => { publishCachedUser(u); });
const btns = () => Array.from(document.querySelectorAll<HTMLButtonElement>('.expand-btn'));

/** What a browser does with Enter / Space on a focused button: the key event, then a click unless the key was refused. */
function press(el: HTMLElement, key: 'Enter' | ' ') {
  el.focus();
  expect(document.activeElement).toBe(el);
  if (fireEvent.keyDown(el, { key })) fireEvent.click(el);
}

let fetchMock: ReturnType<typeof vi.fn>;
class NoopEventSource { close() {} addEventListener() {} removeEventListener() {} onmessage: unknown = null; onerror: unknown = null; }

const sstReply = () => {
  const o = clone(SST.not_correction) as any;
  o.sections = [...o.sections, ...clone(SST.correction.sections).filter((s: any) => ['4', '5'].includes(s.section))];
  return o;
};
let sst: unknown;

beforeEach(() => {
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { get length() { return m.size; }, clear: () => m.clear(), getItem: (k: string) => m.get(k) ?? null,
    key: (i: number) => Array.from(m.keys())[i] ?? null, removeItem: (k: string) => { m.delete(k); }, setItem: (k: string, v: string) => { m.set(k, String(v)); } });
  sst = sstReply();
  fetchMock = vi.fn(async (u: unknown) => {
    const url = String(u);
    const path = url.split('?')[0];
    const ok = (b: unknown) => ({ ok: true, status: 200, json: async () => b, text: async () => '' }) as unknown as Response;
    if (path.endsWith(SST_RULES_PATH)) return ok(SST.rules);
    if (path.endsWith(SST_PATH)) return ok(sst);
    const cand = url.match(/\/sepa\/candidate\/([A-Z]+)/);
    if (cand) return ok({ base: { symbol: cand[1], name: 'X Inc', score: 72, rating: 'B', last_close: 7, trend: { passed: 8, checks: {} } } });
    return ok(null);
  });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', NoopEventSource);
  closeExpandView();
  publishCachedUser(null);
});
afterEach(() => { act(() => { closeExpandView(); publishCachedUser(null); }); cleanup(); vi.unstubAllGlobals(); });

/* ── the surfaces ────────────────────────────────────────────────────── */
const bars = Array.from({ length: 28 }, (_, i) => ({ t: `2026-11-${String(i + 1).padStart(2, '0')}`, o: 10, h: 10.4, l: 9.8, c: 10 + i * 0.01, v: 1000 }));
const tile = (href: string, symbol = 'IONQ'): CmTile => ({
  symbol, name: 'IonQ Inc', href, bars, bands: [], lines: [], markers: [], stats: [], why: '',
});
const att = attRow({ symbol: 'ONDS', name: 'Ondas', section: 'both_dates' }) as AttRow;
const rw = (state: string) => rwRow({ symbol: 'ZZAA', name: 'Made Up Co', group: 'sensors', groups: [], listing: { state }, facts: { symbol: 'ZZAA' } })!;
const pocCard = { symbol: 'POCO', href: '/sepa/POCO', date: '2026-11-23', chips: [], days: [], tile: { ...tile('/sepa/POCO', 'POCO'), tf: '5m' } };
const bwBlk = {
  first_date: '2026-01-15', first_close: 39, peak_date: '2026-11-09', peak_close: 269, multiple: 6.8, pct_peak: 583, pct_last: 511,
  sessions_to_peak: 205, x2_date: null, x2_sessions: null, x3_date: null, x3_sessions: null, x5_date: null, x5_sessions: null,
  sessions_on: 167, still_on: true, last_on: null, months_on: [], chart_from: null, carried: false,
};
const bwRow = { symbol: 'MRNA', is_etf: false, first_list: 's2', state: 'ok', state_text: null, stale: false, s2: bwBlk, dm: null };
const antCard = ANT.good.cards[0] as any;
const antChart = (ANT.good.charts as any).CART;
const btSection = () => (clone(SST.correction) as unknown as SstReply).sections.find((s) => s.section === '5') as SstSection;
const onSelect = vi.fn();
const sepaRow = { symbol: 'KO', name: 'Coca-Cola', score: 72, rating: 'B', last_close: 70, trend: { passed: 8, checks: {} } };

type Surface = {
  name: string; sym: string; tf: string; note?: string | null; from: string; el: () => ReactElement; path?: string;
  after?: () => void; nested?: true; ticker?: true;
};
const page = (path: string, tf: string, over: Partial<Surface> = {}): Surface => ({
  name: `SEPA page header ${path}`, sym: 'AAA', tf, from: 'SEPA page', path,
  el: () => <Routes><Route path="/sepa/:symbol" element={<SepaCandidatePage />} /></Routes>, ...over,
});
const SURFACES: Surface[] = [
  { name: 'chart tile, no frame in its link', sym: 'IONQ', tf: '1D', from: 'Chart card', nested: true, el: () => <PatternChart tile={tile('/sepa/IONQ?tab=supply')} /> },
  { name: 'chart tile on 15m', sym: 'IONQ', tf: '15m', from: 'Chart card', nested: true, el: () => <PatternChart tile={tile('/sepa/IONQ?tab=supply&tf=15m')} /> },
  { name: 'chart tile on 60m', sym: 'IONQ', tf: '1D', note: 'Opened on Daily: this view has no 60-minute frame.', from: 'Chart card', nested: true,
    el: () => <PatternChart tile={tile('/sepa/IONQ?tf=60m')} /> },
  { name: 'SEPA card', sym: 'KO', tf: '1D', from: 'SEPA card', el: () => <SepaCandidateCard row={sepaRow as any} onSelect={onSelect} /> },
  { name: 'Broken Trend row', sym: 'ONDS', tf: '1D', from: 'SEPA Short Term', ticker: true,
    el: () => <BrokenTrendSection section={btSection()} reply={clone(SST.correction) as unknown as SstReply} rules={parseRules(clone(SST.rules))} />,
    after: () => fireEvent.click(screen.getByTestId('sst-bt-toggle')) },
  { name: 'SEPA Short Term row', sym: 'CUZ', tf: '1D', from: 'SEPA Short Term', ticker: true, el: () => <SepaShortTerm /> },
  { name: 'Antonacci card, daily tab', sym: 'CART', tf: '1D', from: 'Antonacci', ticker: true, el: () => <AntonacciCard card={antCard} chart={antChart} /> },
  { name: 'Antonacci card, timing tab', sym: 'CART', tf: '5m', from: 'Antonacci', ticker: true, el: () => <AntonacciCard card={antCard} chart={antChart} />,
    after: () => fireEvent.click(screen.getByTestId('ant-tab-timing-CART')) },
  { name: 'Analyst Targets card', sym: 'ONDS', tf: '1D', from: 'Analyst Targets', ticker: true, el: () => <AnalystTargetCard row={att} /> },
  { name: 'Research Watch List card', sym: 'ZZAA', tf: '1D', from: 'Research Watch List', ticker: true,
    el: () => <ResearchWatchCard row={rw('on_file')} legend={{ facts: [], note: null } as any} /> },
  { name: 'POC card', sym: 'POCO', tf: '5m', from: 'POC', ticker: true, el: () => <GgPocPanel block={{ cards: [pocCard] } as any} emptyNote={null} onDay={() => undefined} /> },
  { name: 'Big Winners tile', sym: 'MRNA', tf: '1D', from: 'Big Winners', ticker: true,
    el: () => <BwTile row={bwRow as any} list="s2" gated data={{ labels: {}, mark_labels: {}, chips: [] } as any} /> },
  page('/sepa/AAA', '1D'),
  page('/sepa/AAA?tab=supply&tf=15m', '15m'),
  page('/sepa/AAA?tab=supply&tf=5m_today', '5m'),
  page('/sepa/AAA?tab=supply&tf=weekly', '1D', { note: 'Opened on Daily: this view has no weekly frame.' }),
  page('/sepa/AAA?tab=trend&tf=15m', '1D', { name: 'SEPA page header, a tab with no frame of its own' }),
];

async function mount(s: Surface) {
  onSelect.mockClear();
  const r = at(s.el(), s.path);
  await flush();
  s.after?.();
  await flush();
  return r;
}
const mine = (s: Surface) => screen.getAllByTestId(`expand-btn-${s.sym}`)
  .find((b) => (s.from === 'Chart card') === !!b.closest('.cm-tile:not(.ant-card)'))!;

describe.each(SURFACES)('⤢ on $name', (s) => {
  it('the owner opens its ticker and frame by click, Enter and Space; the card does not navigate; no request', async () => {
    await mount(s);
    signIn(owner);
    await flush();
    const open = renderHook(() => useExpandOpen());
    const b = mine(s);
    const where = loc;
    const asked = fetchMock.mock.calls.length;
    const want = { symbol: s.sym, tf: s.tf, note: s.note ?? null, from: s.from, opener: b };
    for (const go of [() => fireEvent.click(b), () => press(b, 'Enter'), () => press(b, ' ')]) {
      expect(open.result.current).toBeNull();
      go();
      expect(open.result.current).toEqual(want);
      act(() => closeExpandView());
    }
    expect(loc).toBe(where);
    expect(onSelect).not.toHaveBeenCalled();
    expect(fetchMock.mock.calls.length).toBe(asked);
  });

  it('has a name, is a real button, and sits in no other button and in no link (the chart tile excepted)', async () => {
    await mount(s);
    signIn(owner);
    const b = mine(s);
    expect(b.tagName).toBe('BUTTON');
    expect(b.getAttribute('aria-label')).toBe(`Open ${s.sym} in the full chart`);
    expect(b.classList.contains('expand-btn')).toBe(true);           // the 40 px phone size hangs on this class
    expect(b.parentElement!.closest('button')).toBeNull();
    expect(b.querySelector('a, button')).toBeNull();
    if (s.nested) expect(b.closest('a')!.querySelector('.cm-tile-actions')!.lastElementChild).toBe(b);
    else expect(b.closest('a')).toBeNull();
  });

  it('NEGATIVE: nobody, then another user → no button; the owner adds the button and nothing else', async () => {
    const { container } = await mount(s);
    const asked = fetchMock.mock.calls.length;
    const today = container.innerHTML;
    expect(btns()).toHaveLength(0);
    signIn(guest);
    expect(btns()).toHaveLength(0);
    expect(container.innerHTML).toBe(today);
    signIn(owner);
    expect(btns().length).toBeGreaterThan(0);
    expect(fetchMock.mock.calls.length).toBe(asked);
    const copy = container.cloneNode(true) as HTMLElement;
    copy.querySelectorAll('.expand-btn').forEach((b) => {
      const gap = b.previousSibling;                                 // the one space before ⤢ in running text
      if (gap?.nodeType === Node.TEXT_NODE && gap.textContent === ' ') gap.remove();
      b.remove();
    });
    expect(copy.innerHTML).toBe(today);
  });

  if (s.ticker) {
    it('the ticker is still its own link to the SEPA page', async () => {
      await mount(s);
      signIn(owner);
      const a = Array.from(document.querySelectorAll<HTMLAnchorElement>(`a[href^="/sepa/${s.sym}"]`))[0];
      expect(a.contains(mine(s))).toBe(false);
      fireEvent.click(a);
      expect(loc.startsWith(`/sepa/${s.sym}`)).toBe(true);
    });
  }
});

describe('the SEPA page header', () => {
  it('⤢ is the last control of the header cluster', async () => {
    await mount(page('/sepa/AAA', '1D'));
    signIn(owner);
    const cluster = document.querySelector('.sepa-candidate-page__head-actions')!;
    expect(cluster.lastElementChild).toBe(mine(page('/sepa/AAA', '1D')));
    expect(cluster.lastElementChild!.className).toBe('expand-btn sepa-btn sepa-btn--ghost');
  });

  it('Chart tab: Daily on TradingView, the picked D / 1m on ● Live; it follows the Supply / Demand picker too', async () => {
    const s = page('/sepa/AAA?tab=chart', '1D');
    await mount(s);
    signIn(owner);
    const open = renderHook(() => useExpandOpen());
    const tf = () => { fireEvent.click(mine(s)); const t = open.result.current!.tf; act(() => closeExpandView()); return t; };
    expect(tf()).toBe('1D');
    fireEvent.click(screen.getByRole('button', { name: '● Live' }));
    expect(tf()).toBe('1D');
    fireEvent.click(screen.getByRole('button', { name: '1m' }));
    expect(tf()).toBe('1m');
    fireEvent.click(screen.getByRole('button', { name: 'TradingView' }));
    expect(tf()).toBe('1D');                                         // the hidden 1m pick is not what he sees
  });
});

describe('SEPA cards and rows', () => {
  it('⤢ sits right after 🔔; the card body still opens the SEPA page', async () => {
    await mount(SURFACES.find((x) => x.name === 'SEPA card')!);
    signIn(owner);
    const b = screen.getByTestId('expand-btn-KO');
    expect(b.previousElementSibling!.className).toBe('sepa-card__bell');
    fireEvent.click(document.querySelector('.sepa-card')!);
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it('a market-blocked line has ⤢ too; the "chart" toggle still opens only its own chart', async () => {
    sst = clone(SST.correction);
    await mount({ ...SURFACES.find((x) => x.name === 'SEPA Short Term row')!, after: () => {
      for (const t of screen.queryAllByTestId(/^sst-fold-toggle-.*-market$/)) fireEvent.click(t);
    } });
    signIn(owner);
    const open = renderHook(() => useExpandOpen());
    const line = screen.getAllByTestId(/^sst-mkt-/)[0];
    expect(line.querySelectorAll('.expand-btn')).toHaveLength(1);
    fireEvent.click(line.querySelector('[data-testid="sst-chart-toggle"]')!);
    expect(line.querySelector('[data-testid="sst-chart"]')).toBeTruthy();
    expect(open.result.current).toBeNull();
  });

  it('NEGATIVE: the toggle without a symbol is the toggle alone, for the owner too', () => {
    publishCachedUser(owner);
    const { container } = render(<SstChartToggle open={false} onToggle={() => undefined} />);
    expect(container.childNodes).toHaveLength(1);
    expect(container.textContent).toBe('chart');
  });
});

describe('NEGATIVE: no ⤢ for the owner either', () => {
  beforeEach(() => publishCachedUser(owner));

  it('a card whose body already opens the ⤢ view', () => {
    at(<PatternChart tile={tile('/sepa/IONQ')} onOpenView={() => undefined} />);
    expect(btns()).toHaveLength(0);
  });
  it('a chart alone (chartOnly)', () => {
    at(<PatternChart tile={tile('/sepa/IONQ')} chartOnly />);
    expect(btns()).toHaveLength(0);
  });
  it('an index or a future', () => {
    for (const sym of ['^GSPC', 'ES=F']) {
      const r = at(<PatternChart tile={tile('/sepa/X', sym)} />);
      expect(btns()).toHaveLength(0);
      r.unmount();
    }
  });
  it('a research pin our stores do not know: it has no chart on the card', () => {
    at(<ResearchWatchCard row={rw('not_on_file')} legend={{ facts: [], note: null } as any} />);
    expect(btns()).toHaveLength(0);
  });
});
