/* 👀 Watch List: the box with two views (2026-12-29, watch_mine spec rev 2 §3.4, §4 fe-rich). The REAL Watch frame, readers and
 * parsers; PatternChart alone is a stand-in that records the tile it was handed. Bars are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import type { ReactNode } from 'react';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const S = vi.hoisted(() => ({ view: true, crash: false, plus: false, tiles: [] as Any[] }));   // eslint-disable-line @typescript-eslint/no-explicit-any
/* the page's own ➕ is held off as shipped (lib/cwMine CW_PLUS_ON): a test that needs it on sets S.plus */
vi.mock('../lib/cwMine', async (orig) => {
  const real = await orig<typeof import('../lib/cwMine')>();
  return { ...real, get CW_PLUS_ON() { return S.plus || real.CW_PLUS_ON; } };
});
vi.mock('./PatternChart', () => ({
  PATTERN_CHART_VIEW_W: 620,
  PatternChart: ({ tile }: Any) => {   // eslint-disable-line @typescript-eslint/no-explicit-any
    if (S.crash) throw new Error('boom');
    S.tiles.push(tile);
    return <div data-testid="pc" />;
  },
}));
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => S.view }));
import { CommonWatchChart } from './CommonWatchChart';
import { CommonWatchRich, CwRichProvider, type CwRichProps } from './CommonWatchRich';
import { CW_RICH_WORDS } from '../lib/cwRich';
import { CW_TIMEOUT_MS } from '../lib/commonWatch';
import { resetCwWatchTiles } from '../lib/cwWatchTiles';
import { emaOverlayStore } from '../lib/emaOverlay';
import { resetGgwList } from '../lib/ggWatchList';
import { GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';

const bars = (n: number) => Array.from({ length: n }, (_, i) => ({ t: `2026-12-29 10:0${i}`, o: 10, h: 11, l: 9, c: 10 + i, v: 5 }));
const curve = (tone: string, n: number) => ({ tone, label: tone, values: Array(n).fill(10) });
const LINES = [{ price: 10, label: '💋 GG trigger', tone: 'trigger' }, { price: 9, label: '💋 stop', tone: 'stop' }];
const frame = (tf: string, n: number, more: Any = {}, tile: Any = {}) => ({
  tf, label: `${tf} words`,
  tile: {
    symbol: 'AAAA', bars: bars(n), bands: [{ kind: 'demand', lo: 9, hi: 9.5, ctx: true }], lines: LINES,
    curves: [curve('ema9', n), curve('ema21', n), curve('vwap', n)], ema_overlay: [curve('ema50', n)],
    markers: [{ date: '2026-12-29 10:01', kind: 'buy', label: 'A+' }, { date: '2026-12-29 10:01', label: '🔀' }], ...tile,
  }, ...more,
});
const PROFILE = {
  rows: [[9, 10, 5, 3], [10, 11, 2, 1]], poc_i: 0, val_i: 0, vah_i: 1, poc: 9.5, val: 9, vah: 11, lo: 9, hi: 11, buy: 7, sell: 4, bars: 3,
  from_et: null, to_et: null, prev_session: null, prev_missing: false, px_dp: 2, method: 'm', title: 'served',
};
const FRAMES = [frame('15m', 2), frame('5m', 3), frame('1m', 4)];
const body = (more: Any = {}) => ({
  state: 'ok', symbol: 'AAAA', session: '2026-12-29', is_today: true, as_of_et: '10:05 ET', stale: false, text: null,
  frames: FRAMES, levels: { state: 'ok', text: 'zone 9 to 9.5' }, vprofile: PROFILE, ...more,
});
const chart = (more: Any = {}) => ({ state: 'ok', symbol: 'AAAA', payload: body(more) });
const watch = (more: Any = {}) => ({ state: 'ok', rows: [{ ...body(), from_session: null, ...more }] });
const EMPTY = { state: 'empty', symbol: 'AAAA', reason: 'no bars stored for AAAA', payload: null };
const GG_URL = '/chart-maps/common-watch/chart/gajjala/AAAA?setup=vcp';

let route: Any; let tiles: Any; let mine: string[]; let own: Any; let hold: boolean;
let asked: string[];
const settle = () => act(async () => { for (let i = 0; i < 3; i += 1) await new Promise((r) => setTimeout(r, 2)); });
const rich = () => asked.filter((u) => u.includes('rich=1'));
const watched = () => asked.filter((u) => u.includes('gajjala-watch?symbols='));
const depth = () => asked.filter((u) => u.includes('/orderflow/depth'));
const last = () => S.tiles[S.tiles.length - 1];
const OWN = <p data-testid="own">the strategy chart</p>;
const box = (p: Partial<CwRichProps> = {}) => <CommonWatchRich source="gajjala" symbol="AAAA" chartUrl={GG_URL} stamp="a" state="armed" {...p} />;
const HIS = { source: 'mine', chartUrl: undefined, state: undefined } as const;
const wrap = (x: ReactNode) => <CwRichProvider>{x}</CwRichProvider>;
const root = () => document.querySelector('.cw-rich') as HTMLElement;
const btn = (name: string, i = 0) => screen.getAllByRole('button', { name })[i];
const frameBtns = () => within(screen.getByRole('group', { name: 'Chart frame' })).getAllByRole('button');
const pressed = () => frameBtns().filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.textContent);
const failedLine = () => screen.queryByText((_, el) => el?.tagName === 'P' && !!el.textContent?.startsWith(CW_RICH_WORDS.failed));
const toRich = () => fireEvent.click(within(screen.getByRole('group', { name: CW_RICH_WORDS.view })).getByRole('button', { name: '5-min' }));

beforeEach(() => {
  S.view = true; S.crash = false; S.tiles = [];
  asked = []; mine = []; route = chart(); tiles = watch(); hold = false;
  own = { state: 'empty', symbol: 'AAAA', reason: 'own words', payload: null };
  const store: Record<string, string> = {};
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => { store[k] = String(v); }, removeItem: (k: string) => { delete store[k]; },
  });
  resetGgwList(); resetCwWatchTiles(); emaOverlayStore.resetForTests();
  vi.stubGlobal('fetch', vi.fn(async (u: string, init?: RequestInit) => {
    const url = decodeURIComponent(String(u).replace(/^https?:\/\/[^/]+/, ''));
    asked.push(url);
    if (hold && url.includes('rich=1')) await new Promise((_, rej) => { init?.signal?.addEventListener('abort', () => rej(new Error('aborted'))); });
    const reply = url.includes('/gajjala-watch/symbols') ? { state: 'ok', symbols: mine, labels: { add: '+', remove: '-', add_title: '+', remove_title: '-' } }
      : url.includes('gajjala-watch?symbols=') ? tiles : url.includes('rich=1') ? route : own;
    if (reply instanceof Error) throw reply;
    return typeof reply === 'number' ? { ok: false, status: reply, json: async () => ({}) } : { ok: true, status: 200, json: async () => reply };
  }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); S.plus = false; });

describe('the 5-min view opens first in his section and on Gajjala rows', () => {
  it('Gajjala: 5-min pressed, its own address kept, everything served reaches the chart', async () => {
    render(wrap(box({ own: OWN, ownLabel: 'Gajjala' })));
    expect(root().dataset.view).toBe('rich');
    await settle();
    expect(rich()).toEqual([`${GG_URL}&rich=1`]);
    expect(watched()).toEqual([]);
    expect(frameBtns().map((b) => b.textContent)).toEqual(['5-min', '1-min', '15-min']);
    expect(pressed()).toEqual(['5-min']);
    const t = last();
    expect(t.bars).toHaveLength(3);
    expect(t.curves.map((c: Any) => c.tone).sort()).toEqual(['ema21', 'ema50', 'ema9', 'vwap']);
    expect(t.bands).toHaveLength(1);
    expect(t.vprofile.rows).toHaveLength(2);
    expect(t.lines).toHaveLength(2);
    expect(within(screen.getByTestId('ema-legend-AAAA')).getAllByRole('button')).toHaveLength(3);
    expect(screen.getByTestId('ggw-levels-AAAA').textContent).toBe('zone 9 to 9.5');
    expect(screen.queryByTestId('own')).toBeNull();            // never mounted behind the 5-min view
    fireEvent.click(btn('1-min'));
    expect(screen.getByTestId('ggw-frame-AAAA-1m')).toBeTruthy();
    fireEvent.click(btn('15-min'));
    expect(screen.getByTestId('ggw-frame-AAAA-15m')).toBeTruthy();
    expect(rich()).toHaveLength(1);
  });
  it('his section: the stored tile, its own lines and marks, no view switch', async () => {
    mine = ['AAAA'];
    render(wrap(box(HIS)));
    await settle();
    expect(watched()).toEqual(['/chart-maps/gajjala-watch?symbols=AAAA']);
    expect(rich()).toEqual([]);
    expect(pressed()).toEqual(['5-min']);
    expect(last().lines).toHaveLength(2);
    expect(last().markers.map((m: Any) => m.label)).toEqual(['entry', '🔀']);
    expect(screen.queryByRole('group', { name: CW_RICH_WORDS.view })).toBeNull();
  });
  it('one 📊 tap moves every box under one provider; off = no profile on any chart', async () => {
    render(wrap(<>{box()}{box(HIS)}</>));
    await settle();
    expect(screen.getAllByRole('button', { name: GGW_VPROFILE_WORDS.label }).map((b) => b.getAttribute('aria-pressed'))).toEqual(['true', 'true']);
    S.tiles = [];
    fireEvent.click(btn(GGW_VPROFILE_WORDS.label));
    expect(S.tiles).toHaveLength(2);
    expect(S.tiles.every((t) => !t.vprofile)).toBe(true);
    expect(screen.getAllByRole('button', { name: GGW_VPROFILE_WORDS.label }).map((b) => b.getAttribute('aria-pressed'))).toEqual(['false', 'false']);
  });
  it('a new stamp is one more read and the chart stays; the same stamp, or a scroll away and back, is none', async () => {
    const r = render(wrap(box()));
    await settle();
    r.rerender(wrap(box({ stamp: 'b' })));
    expect(screen.getByTestId('pc')).toBeTruthy();
    await settle();
    expect(rich()).toHaveLength(2);
    S.view = false; r.rerender(wrap(box({ stamp: 'b', ownLabel: 'x' }))); await settle();
    S.view = true; r.rerender(wrap(box({ stamp: 'b', ownLabel: 'y' }))); await settle();
    expect(rich()).toHaveLength(2);
  });
  it('↻ asks once more', async () => {
    render(wrap(box()));
    await settle();
    fireEvent.click(btn(CW_RICH_WORDS.refreshTitle));
    await settle();
    expect(rich()).toHaveLength(2);
  });
});

describe('NEGATIVE: every other strategy opens on its own chart and asks nothing for the 5-min view', () => {
  const REF = { kind: 'daily', url: '/chart-maps/common-watch/chart/luk/AAAA?setup=s', frame: '1D', frame_label: 'Daily', params: {} };
  const el = <CommonWatchChart chart={REF} symbol="AAAA" stamp="a" state="armed" />;
  it.each(['luk', 'minervini', 'antonacci', 'growth'])('%s: at mount, on a new stamp, and when the name joins his list', async (source) => {
    const r = render(wrap(box({ source, chartUrl: REF.url, own: el })));
    expect(root().dataset.view).toBe('own');
    expect(screen.getByTestId('cw-chart-AAAA')).toBeTruthy();   // on the first paint
    await settle();
    r.rerender(wrap(box({ source, chartUrl: REF.url, own: el, stamp: 'b' })));
    await settle();
    r.unmount();
    mine = ['AAAA']; resetGgwList();
    render(wrap(box({ source, chartUrl: REF.url, own: el })));
    await settle();
    expect(rich()).toEqual([]);
    expect(watched()).toEqual([]);
    expect(depth()).toEqual([]);
    expect(root().dataset.view).toBe('own');
  });
  it('its chart is the very one a direct render draws', async () => {
    own = { state: 'ok', symbol: 'AAAA', payload: { ...frame('5m', 3).tile } };
    const a = render(el);
    await settle();
    const html = a.container.innerHTML;
    a.unmount();
    render(wrap(box({ source: 'luk', chartUrl: REF.url, own: el })));
    await settle();
    expect(screen.getByTestId('cw-chart-AAAA').outerHTML).toBe(html);
  });
  it('a tap on 5-min asks: the route for a name not on his list, the stored tile for one that is', async () => {
    const r = render(wrap(box({ source: 'luk', chartUrl: REF.url, own: OWN, ownLabel: 'Luk' })));
    await settle();
    toRich();
    await settle();
    expect(rich()).toEqual(['/chart-maps/common-watch/chart/gajjala/AAAA?rich=1']);
    expect(watched()).toEqual([]);
    expect(screen.queryByTestId('own')).toBeNull();
    fireEvent.click(btn('Luk'));
    expect(screen.getByTestId('own')).toBeTruthy();
    r.unmount();
    asked = []; mine = ['AAAA']; resetGgwList();
    render(wrap(box({ source: 'luk', chartUrl: REF.url, own: OWN })));
    await settle();
    toRich();
    await settle();
    expect(watched()).toHaveLength(1);
    expect(rich()).toEqual([]);
  });
});

describe('NEGATIVE: lazy', () => {
  it('not near the window → no request, on either loader', async () => {
    S.view = false;
    render(wrap(<>{box()}{box(HIS)}</>));
    await settle();
    expect([...rich(), ...watched()]).toEqual([]);
  });
  it('📖 untouched → no depth request', async () => {
    render(wrap(box()));
    await settle();
    expect(depth()).toEqual([]);
  });
});

describe('NEGATIVE: frames', () => {
  it('no 5-min bars but 1-min ones → the 1-min frame, pressed; an empty frame he picks says its served words', async () => {
    route = chart({ frames: [frame('15m', 0), frame('5m', 0, { empty_text: 'no 5-min bars yet' }), frame('1m', 4)] });
    render(wrap(box()));
    await settle();
    expect(pressed()).toEqual(['1-min']);
    expect(last().bars).toHaveLength(4);
    fireEvent.click(btn('5-min'));
    expect(pressed()).toEqual(['5-min']);
    expect(screen.getByText('no 5-min bars yet')).toBeTruthy();
    expect(screen.queryByTestId('pc')).toBeNull();
  });
  it('all three empty is no chart at all', async () => {
    route = chart({ frames: [frame('15m', 0), frame('5m', 0), frame('1m', 0)], text: 'nothing stored' });
    render(wrap(box()));
    await settle();
    expect(screen.getByText(/nothing stored/)).toBeTruthy();
    expect(screen.queryByRole('group', { name: 'Chart frame' })).toBeNull();
  });
});

describe('NEGATIVE: marks', () => {
  const marks = () => last().markers.map((m: Any) => m.label);
  it('a stored tile under another strategy carries no line and no mark', async () => {
    mine = ['AAAA'];
    render(wrap(box({ source: 'luk', own: OWN, state: 'confirmed' })));
    await settle();
    toRich();
    await settle();
    expect(watched()).toHaveLength(1);
    expect(last().lines).toEqual([]);
    expect(marks()).toEqual([]);
    expect(last().curves.length).toBeGreaterThan(3);
  });
  it('a host row\'s "confirmed" never reaches his section, nor another strategy on the route', async () => {
    const r = render(wrap(box({ ...HIS, state: 'confirmed' })));
    await settle();
    expect(marks()).toEqual(['entry', '🔀']);
    r.unmount();
    render(wrap(box({ source: 'luk', own: OWN, state: 'confirmed' })));
    await settle();
    toRich();
    await settle();
    expect(marks()).toEqual(['entry', '🔀']);
  });
  it('A+ on a confirmed Gajjala row only; when it stops being confirmed the mark and the old lines go before the new read lands', async () => {
    const r = render(wrap(box({ state: 'confirmed' })));
    await settle();
    expect(marks()).toEqual(['A+', '🔀']);
    hold = true;
    r.rerender(wrap(box({ state: 'missed' })));
    await settle();
    expect(rich()).toHaveLength(2);
    expect(marks()).toEqual(['entry', '🔀']);
    expect(last().lines).toEqual([]);
    expect(last().bars).toHaveLength(3);
  });
  it.each(['armed', 'observed', 'watching', 'missed', 'invalidated', undefined] as const)('Gajjala %s: never A+', async (state) => {
    render(wrap(box({ state })));
    await settle();
    expect(marks()).toEqual(['entry', '🔀']);
  });
});

describe('the as-of line', () => {
  const chips = () => [...document.querySelectorAll('.cw-rich-asof .ggw-chip')].map((c) => [c.textContent, c.className]);
  it('served words; ⚠️ when stale; the session when it is another one', async () => {
    tiles = watch({ stale: true, from_session: 'from 12-28' });
    render(wrap(box(HIS)));
    await settle();
    expect(chips()).toEqual([['from 12-28', 'ggw-chip ggw-from'], ['⚠️ 10:05 ET', 'ggw-chip ggw-asof ggw-warn']]);
  });
  it('fresh and today → the plain stamp alone', async () => {
    render(wrap(box(HIS)));
    await settle();
    expect(chips()).toEqual([['10:05 ET', 'ggw-chip ggw-asof']]);
  });
  it('NEGATIVE: a frame with its own stamp prints no second one', async () => {
    route = chart({ frames: [frame('5m', 3, { as_of_et: '10:04 ET', stale: false })] });
    render(wrap(box()));
    await settle();
    expect(chips()).toEqual([]);
    expect(screen.getByTestId('ggw-frame-asof-AAAA-5m').textContent).toBe('10:04 ET');
  });
});

describe('silence and faults', () => {
  it('a first empty answer → the strategy chart, no sentence, and nothing asked on later stamps', async () => {
    route = EMPTY;
    const r = render(wrap(box({ own: OWN })));
    await settle();
    expect(root().dataset.view).toBe('own');
    expect(screen.getByTestId('own')).toBeTruthy();
    expect(root().textContent).not.toContain('no bars stored');
    expect(failedLine()).toBeNull();
    r.rerender(wrap(box({ own: OWN, stamp: 'b' })));
    await settle();
    r.rerender(wrap(box({ own: OWN, stamp: 'c' })));
    await settle();
    expect(rich()).toHaveLength(1);
  });
  it('NEGATIVE as shipped (no ➕ on this page): the served words alone, no "➕ Watch adds it" hint', async () => {
    route = EMPTY;
    render(wrap(box({ own: OWN })));
    await settle();
    toRich();
    await settle();
    expect(root().textContent).toContain('no bars stored for AAAA');
    expect(root().textContent).not.toContain(CW_RICH_WORDS.seatHint);
  });
  it('with the page ➕ on: a tap on 5-min asks again and says the served words and how to get bars', async () => {
    S.plus = true;
    route = EMPTY;
    render(wrap(box({ own: OWN })));
    await settle();
    toRich();
    await settle();
    expect(rich()).toHaveLength(2);
    expect(root().dataset.view).toBe('rich');                 // his tap: no fall back
    expect(root().textContent).toContain(`no bars stored for AAAA ${CW_RICH_WORDS.seatHint}`);
  });
  it('NEGATIVE: no hint for a name on his list, nor before the list is read', async () => {
    mine = ['AAAA']; tiles = watch({ frames: [], text: 'reading its bars', state: 'pending' });
    render(wrap(box(HIS)));
    await settle();
    expect(screen.getByText('reading its bars').textContent).toBe('reading its bars');
  });
  it.each<[string, Any]>([['HTTP 500', 500], ['the network', new Error('down')], ['a served error', { state: 'error', reason: 'OSError' }], ['another name', { ...chart(), symbol: 'ZZZZ' }]])(
    'a first answer that is %s → the strategy chart, one line and Try again', async (_n, bad) => {
      route = bad;
      const r = render(wrap(box({ own: OWN })));
      await settle();
      expect(root().dataset.view).toBe('own');
      expect(screen.getByTestId('own')).toBeTruthy();
      expect(failedLine()).toBeTruthy();
      r.rerender(wrap(box({ own: OWN, stamp: 'b' })));
      await settle();
      expect(rich()).toHaveLength(1);
      route = chart();
      fireEvent.click(btn(CW_RICH_WORDS.retry));
      await settle();
      expect(rich()).toHaveLength(2);
      expect(root().dataset.view).toBe('rich');
      expect(screen.getByTestId('pc')).toBeTruthy();
      expect(failedLine()).toBeNull();
    });
  it('no answer in time is a fault too', async () => {
    vi.useFakeTimers();
    hold = true;
    render(wrap(box({ own: OWN })));
    await act(async () => { await vi.advanceTimersByTimeAsync(CW_TIMEOUT_MS); });
    expect(root().dataset.view).toBe('own');
    expect(failedLine()).toBeTruthy();
  });
  it.each<[string, Partial<CwRichProps>]>([['the route', { own: OWN }], ['the stored tile', HIS]])('a later fault on %s keeps the chart and says so', async (_n, p) => {
    const r = render(wrap(box(p)));
    await settle();
    route = 500; tiles = 500;
    r.rerender(wrap(box({ ...p, stamp: 'b' })));
    await settle();
    expect(root().dataset.view).toBe('rich');
    expect(screen.getByTestId('pc')).toBeTruthy();
    expect(failedLine()).toBeTruthy();
    route = chart(); tiles = watch();
    fireEvent.click(btn(CW_RICH_WORDS.retry));
    await settle();
    expect(failedLine()).toBeNull();
  });
  it('a chart that crashes while drawing says so in its own box', async () => {
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    S.crash = true;
    render(wrap(<>{box()}<i data-testid="next" /></>));
    await settle();
    expect(screen.getByRole('alert').textContent).toBe('This chart could not be read');
    expect(screen.getByTestId('next')).toBeTruthy();
    quiet.mockRestore();
  });
});
