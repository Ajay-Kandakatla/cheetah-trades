/* 📈 Golden Cross on the real Chart Maps page (2026-12-20, golden_cross spec §3.6 / §4 fe-page).
 *
 * Ajay 2026-12-20, verbatim: "Also can you give me a new page for Golden cross. Where 50day MA crosses over 200 MA? I
 * need this in chart maps left of Gajjala.." · "Show all, I pick" · "May be worth showing MAC D to be over the zero
 * line? to find the right uptrends?" · 2026-12-21: "In the golder cross just give am filter that says reclaiming 200 MA"
 * (spec gc_reclaim rev 2 §4.2 P1-P9: the `gc_reclaim` box, URL-only and client-only like the other two).
 *
 * The real page, fetch mocked (the ChartMapsDojiSweep.test template). A HAND payload typed from the spec §3.3 shape.
 * The two filters (`gc_macd`, `gc_angle`) are URL-only and CLIENT-only: they never reach the server and never refetch.
 * The DEFAULT view draws EVERY served tile with no count row. Every word on the page is served. */
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import ChartMaps from './ChartMaps';
import { CM_TABS, isBoardTab, parseTab } from '../lib/chartMaps';

type Board = Record<string, any> & { tiles: Array<Record<string, any>> };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const qs = (url: string) => new URLSearchParams(url.slice(url.indexOf('?') + 1));

// ── the HAND payload (spec §3.3) ────────────────────────────────────────────
const bars = (base: number) => Array.from({ length: 40 }, (_, i) => {
  const d = new Date(Date.UTC(2026, 10, 1) + i * 86_400_000).toISOString().slice(0, 10);
  const c = base + i * 0.05;
  return { t: d, o: c - 0.02, h: c + 0.3, l: c - 0.3, c, v: 1_000_000 };
});
type Row = { sym: string; state: string | null; angle: number | null; dir: string; ext200: number; reclaim: boolean | null };
const ROWS: Row[] = [
  { sym: 'AAAA', state: 'above', angle: 31.5, dir: 'rising', ext200: 3.4, reclaim: true },
  { sym: 'BBBB', state: 'not_above', angle: 12.0, dir: 'falling', ext200: 0.6, reclaim: false },
  { sym: 'CCCC', state: 'unknown', angle: null, dir: 'unknown', ext200: 1.1, reclaim: null },
  { sym: 'DDDD', state: 'above', angle: 8.2, dir: 'flat', ext200: 2.2, reclaim: false },
];
const DIR_BADGE: Record<string, { text: string; tone: string }> = {
  rising: { text: 'S-200 rising', tone: 'good' }, falling: { text: 'S-200 falling', tone: 'warn' },
  flat: { text: 'S-200 flat', tone: 'muted' }, unknown: { text: 'S-200 none', tone: 'muted' },
};
const ext200Text = (r: Row) => `S-ext ${r.ext200}`;
const tile = (r: Row) => ({
  symbol: r.sym, theme: null, href: `/sepa/${r.sym}`, last_close: 7.1, bars: bars(5), bands: [], lines: [],
  curves: [
    { tone: 'sma50', label: '50 SMA', values: bars(5).map((_, i) => (i < 2 ? null : 5 + i * 0.04)) },
    { tone: 'sma200', label: '200 SMA', values: bars(5).map((_, i) => (i < 4 ? null : 5.4 + i * 0.01)) },
  ],
  markers: [{ date: '2026-12-08', label: '50 × 200', kind: 'ma_cross' }],
  badges: [{ text: 'S-crossed', tone: 'muted' }, { text: `S-macd ${r.state}`, tone: 'muted' }, DIR_BADGE[r.dir]],
  stats: [{ k: 'Cross', v: 'S-cross-stat' }, { k: 'Close vs 200 SMA', v: ext200Text(r) }],
  why: 'S-why',
  golden_cross: {
    cross_date: '2026-12-08', sessions_ago: 1, asof: '2026-12-09', below_sessions: 37, below_capped: false,
    sma50: 6.4, sma200: 6.3, gap_pct: 0.2, ext50_pct: 1.0, ext200_pct: r.ext200, close_above_sma50: true,
    slope50_pct: 0.5, angle_deg: r.angle, slope200_pct: 0.01, angle200_deg: 0.5, sma200_dir: r.dir,
    macd: r.state === null ? null : { line: 0.1, signal: 0.05, hist: 0.05, state: r.state }, n_bars: 500,
    reclaim200: r.reclaim,
  },
});
const BLOCK = {
  state: 'ready', tab: 'golden_cross', label: 'L-gc', header: 'S-header 4 listed',
  info: ['S-info-1', 'S-info-2', 'S-info-3'], order_label: 'S-order',
  counts: { scanned: 9, listed: 4, shown: 4, macd_above: 2, macd_not_above: 1, macd_unknown: 1 },
  macd: { label: 'S-macd-label', default_on: true, fast: 12, slow: 26, signal: 9,
    hidden_text: 'S-macd-hidden', unknown_text: 'S-macd-unknown' },
  angle: { label: 'S-angle-label', min_deg: 0, max_deg: 90, default_deg: 0, unit_pct: 1.0, slope_sessions: 5,
    hidden_fmt: 'S-angle-under {deg}°', unknown_text: 'S-angle-unknown', all_text: 'S-all' },
  reclaim: { label: 'S-reclaim-label', default_on: false, prior_sessions: 4,
    hidden_text: 'S-reclaim-hidden', unknown_text: 'S-reclaim-unknown' },
  hidden_fmt: '{hidden} of {total} S-drawn-hidden', show_all_text: 'S-show-all',
  as_of: '2026-12-09', built_at: '2026-12-09T20:05:00-05:00',
};
const SORTS = [{ key: 'default', label: 'S-order' }];
function handServe(): Board {
  return {
    tab: 'golden_cross', sort: 'default', sorts: SORTS, tiles: ROWS.map(tile), matched: ROWS.length,
    enterable_kind: 'n/a', note: 'S-note', golden_cross_board: clone(BLOCK),
  };
}
const HAND_WARM: Board = {
  tab: 'golden_cross', tiles: [], warming: true, sort: 'default', sorts: SORTS, note: 'S-warming',
  golden_cross_board: { state: 'warming', tab: 'golden_cross', label: 'L-gc', header: 'S-warming' },
};
/* Another board tab, its tiles carrying a golden_cross read that the filters WOULD hide — they never may here. */
function otherServe(tab: string): Board {
  return { tab, sort: 'default', sorts: [], tiles: ROWS.map(tile).map((t) => ({ ...t, href: `/sepa/${t.symbol}?o=1` })),
    matched: ROWS.length, note: 'other tab' };
}

function stub(make: (q: URLSearchParams) => Record<string, unknown>) {
  return vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    if (url.includes('/chart-maps?')) {
      const q = qs(url);
      if (q.get('tab') !== 'golden_cross') return { ok: true, json: async () => otherServe(q.get('tab') || '') } as unknown as Response;
      return { ok: true, json: async () => make(q) } as unknown as Response;
    }
    return { ok: true, json: async () => ({}) } as unknown as Response;
  });
}
const allCalls = () => vi.mocked(fetch as never as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
const boardCalls = () => allCalls().filter((u) => u.includes('/chart-maps?'));

function Loc() {
  const l = useLocation();
  return <div data-testid="loc">{l.search}</div>;
}
const page = (entry: string) =>
  render(<MemoryRouter initialEntries={[entry]}><ChartMaps /><Loc /></MemoryRouter>);
const urlParam = (k: string) => new URLSearchParams(screen.getByTestId('loc').textContent || '').get(k);
const locSearch = () => screen.getByTestId('loc').textContent || '';
const order = () => Array.from(document.querySelectorAll('.cm-grid .cm-tile-id b')).map((b) => b.textContent);
const ALL = ROWS.map((r) => r.sym);
const settle = () => new Promise((r) => setTimeout(r, 60));
/* This runner has no Storage; the saved-overlay cases stub a memory one (the GgHighSi.test precedent). */
function memStorage(seed: Record<string, string> = {}): Storage {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => [...m.keys()][i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), removeItem: (k: string) => { m.delete(k); },
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
  } as Storage;
}
const SAVED_BOTH_HIDDEN = { 'cm-hidden-overlays-v2': JSON.stringify(['sma50', 'sma200']) };

beforeEach(() => {
  vi.restoreAllMocks();
  try { window.localStorage.clear(); } catch { /* no store in this runner */ }
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('📈 Golden Cross — the strip', () => {
  it('sits between 🇯🇵 BNF dip and 🚩 Gajjala, parses, and is a board tab', () => {
    expect(CM_TABS.indexOf('golden_cross')).toBeGreaterThan(-1);
    expect(CM_TABS.indexOf('golden_cross')).toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(CM_TABS.indexOf('gajjala')).toBe(CM_TABS.indexOf('golden_cross') + 1);
    expect(parseTab('golden_cross')).toBe('golden_cross');
    expect(isBoardTab('golden_cross')).toBe(true);
  });
});

describe('📈 Golden Cross — the HAND payload on the page', () => {
  it('the board request carries tab=golden_cross and NEGATIVE no gc_ key, even from a filtered deep link', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=on&gc_angle=20&gc_reclaim=on&show=all');
    await waitFor(() => expect(boardCalls().length).toBeGreaterThan(0));
    await waitFor(() => expect(screen.getByTestId('cm-gc-header')).toBeTruthy());
    expect(qs(boardCalls()[0]).get('tab')).toBe('golden_cross');
    expect(boardCalls().every((u) => ![...qs(u).keys()].some((k) => k.startsWith('gc_')))).toBe(true);
  });

  it('default view: "MACD above zero" starts ticked — not_above hidden and counted, unknown drawn; NEGATIVE no gc_ key in the URL', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    expect(screen.getByTestId('cm-gc-header').textContent).toBe(BLOCK.header);
    expect(screen.getByTestId('cm-gc-hidden').textContent || '').toContain('1 S-macd-hidden');
    expect((screen.getByTestId('cm-gc-macd') as HTMLInputElement).checked).toBe(true);
    expect(urlParam('gc_macd')).toBeNull();
    expect(urlParam('gc_angle')).toBeNull();
  });

  it('?gc_macd=on hides the not_above tile and the count line reads the served words; unknown is drawn and counted', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=on&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    const line = screen.getByTestId('cm-gc-hidden').textContent || '';
    expect(line).toContain('1 of 4 S-drawn-hidden');
    expect(line).toContain('1 S-macd-hidden');
    expect(line).toContain('1 S-macd-unknown');
    expect(line).toContain('S-show-all');
    expect((screen.getByTestId('cm-gc-macd') as HTMLInputElement).checked).toBe(true);
  });

  it('unticking the box writes gc_macd=off, re-ticking removes the key — and NEGATIVE neither fires a second fetch', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    await settle();
    const before = boardCalls().length;
    fireEvent.click(screen.getByTestId('cm-gc-macd'));
    await waitFor(() => expect(urlParam('gc_macd')).toBe('off'));
    await waitFor(() => expect(order()).toEqual(ALL));
    fireEvent.click(screen.getByTestId('cm-gc-macd'));
    await waitFor(() => expect(urlParam('gc_macd')).toBeNull());
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    await settle();
    expect(boardCalls().length).toBe(before);
  });

  it('?gc_angle=20 hides finite angles under 20 and counts them; the null angle is drawn and counted', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=off&gc_angle=20&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC']));
    const line = screen.getByTestId('cm-gc-hidden').textContent || '';
    expect(line).toContain('2 of 4 S-drawn-hidden');
    expect(line).toContain('2 S-angle-under 20°');
    expect(line).toContain('1 S-angle-unknown');
    expect(screen.getByTestId('cm-gc-angle-value').textContent).toBe('20°');
  });

  it('moving the slider writes gc_angle; back to 0 deletes it — NEGATIVE no second fetch', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=off&show=all');
    await waitFor(() => expect(order()).toEqual(ALL));
    await settle();
    const before = boardCalls().length;
    fireEvent.change(screen.getByTestId('cm-gc-angle'), { target: { value: '10' } });
    await waitFor(() => expect(urlParam('gc_angle')).toBe('10'));
    await waitFor(() => expect(order()).toEqual(['AAAA', 'BBBB', 'CCCC']));
    fireEvent.change(screen.getByTestId('cm-gc-angle'), { target: { value: '0' } });
    await waitFor(() => expect(urlParam('gc_angle')).toBeNull());
    await waitFor(() => expect(order()).toEqual(ALL));
    await settle();
    expect(boardCalls().length).toBe(before);
  });

  it('filters hide everything → the count line, and NEGATIVE no "Nothing matched" / served-note fallback', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=on&gc_angle=90&show=all');
    await waitFor(() => expect(screen.getByTestId('cm-gc-hidden')).toBeTruthy());
    await waitFor(() => expect(order()).toEqual(['CCCC']));   // the null-angle, unknown-MACD tile is never hidden
    const line = screen.getByTestId('cm-gc-hidden').textContent || '';
    expect(line).toContain('3 of 4 S-drawn-hidden');
    expect(document.body.textContent || '').not.toContain('Nothing matched');
  });

  it('filters hide every drawn tile (all readable) → the count line and NEGATIVE no "Nothing matched" note', async () => {
    const allKnown = (): Board => {
      const b = handServe();
      b.tiles = b.tiles.filter((t) => t.symbol === 'BBBB' || t.symbol === 'DDDD');
      return b;
    };
    vi.stubGlobal('fetch', stub(allKnown));
    page('/chart-maps?tab=golden_cross&gc_macd=on&gc_angle=10&show=all');
    await waitFor(() => expect(screen.getByTestId('cm-gc-hidden')).toBeTruthy());
    await settle();
    expect(order()).toEqual([]);
    expect(screen.getByTestId('cm-gc-hidden').textContent || '').toContain('2 of 2 S-drawn-hidden');
    expect(document.body.textContent || '').not.toContain('Nothing matched');
    expect(document.body.textContent || '').not.toContain('S-note');
  });

  it('"show all" clears both params in ONE navigation and every tile comes back', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=on&gc_angle=20&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC']));
    const seen: string[] = [];
    const obs = new MutationObserver(() => seen.push(locSearch()));
    obs.observe(screen.getByTestId('loc'), { childList: true, characterData: true, subtree: true });
    fireEvent.click(screen.getByTestId('cm-gc-show-all'));
    await waitFor(() => expect(order()).toEqual(ALL));
    obs.disconnect();
    expect(urlParam('gc_macd')).toBe('off');   // MACD starts ON, so "show all" must say off
    expect(urlParam('gc_angle')).toBeNull();
    expect(urlParam('tab')).toBe('golden_cross');
    // ONE navigation: no intermediate address that still carries the angle or MACD on
    expect(seen.filter((s) => s.includes('gc_angle') || s.includes('gc_macd=on'))).toEqual([]);
    expect(screen.queryByTestId('cm-gc-hidden')).toBeNull();
  });

  it('the tile: the served 200-day badge and the Close vs 200 SMA stat reach the card unchanged', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=off&show=all');
    await waitFor(() => expect(order()).toEqual(ALL));
    for (const r of ROWS) {
      const card = Array.from(document.querySelectorAll('.cm-grid .cm-tile'))
        .find((c) => c.querySelector('.cm-tile-id b')?.textContent === r.sym)!;
      expect(card).toBeTruthy();
      const badges = Array.from(card.querySelectorAll('.cm-badge')).map((b) => b.textContent);
      expect(badges).toContain(DIR_BADGE[r.dir].text);
      const stat = Array.from(card.querySelectorAll('.cm-stat'))
        .find((s) => s.querySelector('.cm-stat-k')?.textContent === 'Close vs 200 SMA')!;
      expect(stat).toBeTruthy();
      expect(stat.querySelector('.cm-stat-v')!.textContent).toBe(ext200Text(r));
    }
  });

  it('the tile draws both served curves and the 50 × 200 marker; with both families saved hidden they still draw, boxes locked', async () => {
    vi.stubGlobal('localStorage', memStorage(SAVED_BOTH_HIDDEN));
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=off&show=all');
    await waitFor(() => expect(order()).toEqual(ALL));
    const card = document.querySelector('.cm-grid .cm-tile')!;
    const strokes = Array.from(card.querySelectorAll('svg polyline')).map((p) => p.getAttribute('stroke'));
    expect(strokes).toContain('var(--cm-vcp, #2563eb)');
    expect(strokes).toContain('var(--gold, #c9a227)');
    expect(card.querySelector('g.pc-ma-cross')).toBeTruthy();
    const legend = screen.getByRole('group', { name: 'Chart overlays' });
    for (const label of ['50 SMA', '200 SMA']) {
      const box = Array.from(legend.querySelectorAll('label'))
        .find((l) => (l.textContent || '').trim() === label)!.querySelector('input') as HTMLInputElement;
      expect(box.checked).toBe(true);
      expect(box.disabled).toBe(true);
    }
    expect(document.body.textContent || '').not.toMatch(/NaN|undefined/);
  });

  it('NEGATIVE: on another tab a saved-hidden sma200 stays hidden and its box is not locked', async () => {
    vi.stubGlobal('localStorage', memStorage(SAVED_BOTH_HIDDEN));
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=ath&show=all');
    await waitFor(() => expect(order()).toEqual(ALL));
    const strokes = Array.from(document.querySelectorAll('.cm-grid svg polyline')).map((p) => p.getAttribute('stroke'));
    expect(strokes).not.toContain('var(--cm-vcp, #2563eb)');
    expect(strokes).not.toContain('var(--gold, #c9a227)');
    const legend = screen.getByRole('group', { name: 'Chart overlays' });
    const box = Array.from(legend.querySelectorAll('label'))
      .find((l) => (l.textContent || '').trim() === '200 SMA')!.querySelector('input') as HTMLInputElement;
    expect(box.checked).toBe(false);
    expect(box.disabled).toBe(false);
  });

  it('NEGATIVE: another board tab with ?gc_macd=on&gc_angle=40 (and P8 gc_reclaim=on) draws the identical grid and no golden-cross note', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=ath&show=all');
    await waitFor(() => expect(order()).toEqual(ALL));
    const plain = order();
    cleanup();
    page('/chart-maps?tab=ath&gc_macd=on&gc_angle=40&show=all');
    await waitFor(() => expect(order()).toEqual(plain));
    expect(screen.queryByTestId('cm-gc-board')).toBeNull();
    expect(screen.queryByTestId('cm-gc-hidden')).toBeNull();
    expect(boardCalls().every((u) => ![...qs(u).keys()].some((k) => k.startsWith('gc_')))).toBe(true);
    cleanup();
    page('/chart-maps?tab=ath&gc_reclaim=on&gc_macd=off&show=all');
    await waitFor(() => expect(order()).toEqual(plain));
    expect(screen.queryByTestId('cm-gc-board')).toBeNull();
    expect(screen.queryByTestId('cm-gc-reclaim')).toBeNull();
    expect(screen.queryByTestId('cm-gc-hidden')).toBeNull();
    expect(boardCalls().every((u) => ![...qs(u).keys()].some((k) => k.startsWith('gc_')))).toBe(true);
  });

  it('NEGATIVE: while the memo warms, only the note\'s served line shows — no controls, no generic warming copy, no demand counter', async () => {
    vi.stubGlobal('fetch', stub(() => clone(HAND_WARM)));
    page('/chart-maps?tab=golden_cross');
    await waitFor(() => expect(screen.getByTestId('cm-gc-header').textContent).toBe('S-warming'));
    expect(screen.getByTestId('cm-gc-header').getAttribute('role')).toBe('status');
    await settle();
    expect(screen.queryByTestId('cm-gc-controls')).toBeNull();
    expect(document.body.textContent || '').not.toContain('The charts appear here as soon as it lands');
    expect(document.body.textContent || '').not.toContain('Nothing matched');
    expect(allCalls().some((u) => u.includes('/supply-demand/demand-reentry/progress'))).toBe(false);
    expect(order()).toEqual([]);
  });
});

describe('📈 Golden Cross — "Reclaiming 200 MA" (Ajay 2026-12-21)', () => {
  const line = () => screen.getByTestId('cm-gc-hidden').textContent || '';
  const box = () => screen.getByTestId('cm-gc-reclaim') as HTMLInputElement;

  it('P1 NEG default off: no key in the URL, the box unticked, today\'s grid, no reclaim words on the line', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    expect(box().checked).toBe(false);
    expect(box().closest('label')?.textContent).toBe('S-reclaim-label');
    expect(urlParam('gc_reclaim')).toBeNull();
    expect(line()).not.toContain('S-reclaim-hidden');
    expect(line()).not.toContain('S-reclaim-unknown');
  });

  it('P2 ?gc_reclaim=on with MACD at its default: false hidden and counted, null drawn and counted', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_reclaim=on&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC']));
    expect(line()).toContain('2 of 4 S-drawn-hidden');
    expect(line()).toContain('1 S-macd-hidden');
    expect(line()).toContain('1 S-reclaim-hidden');
    expect(line()).toContain('1 S-reclaim-unknown');
    expect(line()).toContain('1 S-macd-unknown');
    expect(box().checked).toBe(true);
  });

  it('P3 ?gc_macd=off&gc_reclaim=on: both false tiles hidden; NEG the null tile CCCC is drawn, not hidden', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=off&gc_reclaim=on&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC']));
    expect(line()).toContain('2 of 4 S-drawn-hidden');
    expect(line()).toContain('2 S-reclaim-hidden');
    expect(line()).toContain('1 S-reclaim-unknown');
    expect(line()).not.toContain('S-macd-hidden');
    expect(order()).toContain('CCCC');
  });

  it('P4 NEG gc_reclaim never reaches the board request', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_reclaim=on&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC']));
    expect(boardCalls().length).toBeGreaterThan(0);
    expect(boardCalls().every((u) => ![...qs(u).keys()].some((k) => k.startsWith('gc_')))).toBe(true);
    expect(boardCalls().every((u) => !u.includes('reclaim'))).toBe(true);
  });

  it('P5 tick writes gc_reclaim=on and the grid shrinks; untick deletes the key — NEG no second fetch', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    await settle();
    const before = boardCalls().length;
    fireEvent.click(box());
    await waitFor(() => expect(urlParam('gc_reclaim')).toBe('on'));
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC']));
    expect(line()).toContain('1 S-reclaim-hidden');
    fireEvent.click(box());
    await waitFor(() => expect(urlParam('gc_reclaim')).toBeNull());
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    expect(locSearch()).not.toContain('gc_reclaim');
    await settle();
    expect(boardCalls().length).toBe(before);
  });

  it('P6 "show all" from all three on clears all three in ONE navigation and every tile comes back', async () => {
    vi.stubGlobal('fetch', stub(handServe));
    page('/chart-maps?tab=golden_cross&gc_macd=on&gc_angle=20&gc_reclaim=on&show=all');
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC']));
    expect(line()).toContain('1 S-reclaim-hidden');
    const seen: string[] = [];
    const obs = new MutationObserver(() => seen.push(locSearch()));
    obs.observe(screen.getByTestId('loc'), { childList: true, characterData: true, subtree: true });
    fireEvent.click(screen.getByTestId('cm-gc-show-all'));
    await waitFor(() => expect(order()).toEqual(ALL));
    obs.disconnect();
    expect(urlParam('gc_macd')).toBe('off');
    expect(urlParam('gc_angle')).toBeNull();
    expect(urlParam('gc_reclaim')).toBeNull();
    expect(urlParam('tab')).toBe('golden_cross');
    expect(seen.length).toBeGreaterThan(0);
    expect(seen.filter((s) => s.includes('gc_reclaim') || s.includes('gc_angle') || s.includes('gc_macd=on'))).toEqual([]);
    expect(box().checked).toBe(false);
    expect(screen.queryByTestId('cm-gc-hidden')).toBeNull();
  });

  it('P7 NEG an old payload (no reclaim block, no reclaim200) with gc_reclaim=on: no box, all four drawn, nothing hidden', async () => {
    const old = (): Board => {
      const b = handServe();
      delete b.golden_cross_board.reclaim;
      for (const t of b.tiles) delete t.golden_cross.reclaim200;
      return b;
    };
    vi.stubGlobal('fetch', stub(old));
    page('/chart-maps?tab=golden_cross&gc_macd=off&gc_reclaim=on&show=all');
    await waitFor(() => expect(order()).toEqual(ALL));
    expect(screen.queryByTestId('cm-gc-reclaim')).toBeNull();
    expect(screen.getByTestId('cm-gc-macd')).toBeTruthy();
    expect(line()).toContain('0 of 4 S-drawn-hidden');
    expect(document.body.textContent || '').not.toMatch(/S-reclaim|undefined|NaN/);
  });

  it.each(['1', 'ON', '', 'true', 'off'])('P9 NEG gc_reclaim=%j reads as off', async (raw) => {
    vi.stubGlobal('fetch', stub(handServe));
    page(`/chart-maps?tab=golden_cross&gc_reclaim=${raw}&show=all`);
    await waitFor(() => expect(order()).toEqual(['AAAA', 'CCCC', 'DDDD']));
    expect(box().checked).toBe(false);
    expect(line()).not.toContain('S-reclaim-hidden');
    expect(line()).toContain('1 of 4 S-drawn-hidden');
  });
});
