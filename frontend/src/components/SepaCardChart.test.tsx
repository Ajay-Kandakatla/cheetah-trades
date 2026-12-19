import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { SepaCardChartSlot } from './SepaCardChartSlot';
import SepaCardChart from './SepaCardChart';
import { PatternChart, PATTERN_CHART_VIEW_W } from './PatternChart';
import {
  CARD_CHART_H, CARD_CHART_VIEW_W, ERROR_NOTE, cardChartTile, validServedTile, type ServedCardTile,
} from '../lib/sepaCardChart';
import {
  CARD_CHART_FLUSH_MS, CARD_CHART_RETRY_MS, CARD_CHART_TTL_MS, __resetCardChartsForTest,
} from '../hooks/useCardChart';
import type { SepaCandidate } from '../hooks/useSepa';
import DM_TILE from './__fixtures__/cardChart.dmTile.json';

/* 📈 The /sepa card chart slot and its lazy chart (Ajay 2026-12-18: "Can you just put the charts on this please from
 * 1 year like duam momentum tab"). The fixture is ONE real 🏎️ tile (SLS, 2026-12-18) cut to the endpoint's
 * TILE_KEYS, fed through the real slot → hook → lazy chunk → PatternChart. */

// Count cardChartTile calls (test 10) without changing what it returns.
vi.mock('../lib/sepaCardChart', async (orig) => {
  const m = await orig<typeof import('../lib/sepaCardChart')>();
  return { ...m, cardChartTile: vi.fn(m.cardChartTile) };
});

/* ── IntersectionObserver double: nothing intersects until the test says so ── */
class MockIO {
  static all: MockIO[] = [];
  els = new Set<Element>();
  constructor(public cb: IntersectionObserverCallback, public opts?: IntersectionObserverInit) { MockIO.all.push(this); }
  observe(el: Element) { this.els.add(el); }
  unobserve(el: Element) { this.els.delete(el); }
  disconnect() { this.els.clear(); }
  takeRecords() { return []; }
}
function setView(el: Element, on: boolean) {
  act(() => {
    for (const io of MockIO.all) {
      if (io.els.has(el)) io.cb([{ target: el, isIntersecting: on } as unknown as IntersectionObserverEntry], io as any);
    }
  });
}

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const res = (body: unknown, status = 200) =>
  ({ ok: status >= 200 && status < 300, status, json: async () => body }) as unknown as Response;
const okBody = (sym: string, t: unknown = { ...clone(DM_TILE), symbol: sym }) =>
  ({ bars: 252, tiles: { [sym]: t }, missing: [], failed: [] });

const TURN = {
  from_stage: 1, entered_date: '2026-12-09', sessions_ago: 7, back_in_sessions_ago: 7,
  back_in_date: '2026-12-09', as_of: '2026-12-18', path: [1], from_volume_only: false, stage2_sessions: 8,
};
const ROW = (over: Record<string, unknown> = {}): SepaCandidate => ({
  symbol: 'SLS', last_close: 10.96,
  stage: { stage: 2, label: 'Advancing', dist_200_pct: 20 },
  stage_turn: TURN,
  entry_setup: { type: 'VCP', pivot: 11.5, stop: 10.4 },
  setup_ready: true,
  ...over,
} as unknown as SepaCandidate);

async function tick(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  await act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); });
}
/** Flush the batch, let the fetch settle, and let the lazy chunk resolve. */
const settle = async () => { await tick(CARD_CHART_FLUSH_MS); await tick(0); await tick(0); };

function mountSlot(row: SepaCandidate = ROW(), onClick?: () => void) {
  const r = render(
    <MemoryRouter><div data-testid="card" onClick={onClick}><SepaCardChartSlot row={row} /></div></MemoryRouter>,
  );
  const sym = row.symbol.toUpperCase();
  const slot = () => r.container.querySelector(`[data-testid="sepa-card-chart-${sym}"]`) as HTMLElement;
  return { ...r, slot };
}

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const root = (globalThis as any).process?.cwd?.() || '.';
  return (mod?.default || mod).readFileSync(`${root}/${rel}`, 'utf8');
}
/** `selector-list { body }` pairs of a flat stylesheet (comments stripped). */
function cssRules(text: string): Array<{ sels: string[]; body: string }> {
  const plain = text.replace(/\/\*[\s\S]*?\*\//g, '');
  return Array.from(plain.matchAll(/([^{}]+)\{([^}]*)\}/g)).map((m) => ({
    sels: m[1].split(',').map((s) => s.trim()), body: m[2],
  }));
}

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  __resetCardChartsForTest();
  MockIO.all = [];
  vi.stubGlobal('IntersectionObserver', MockIO);
  fetchMock = vi.fn(async (url: string) => {
    const sym = decodeURIComponent(/symbols=([^&]*)$/.exec(url)![1]).split(',')[0];
    return res(okBody(sym));
  });
  vi.stubGlobal('fetch', fetchMock);
  vi.useFakeTimers();
  (cardChartTile as unknown as ReturnType<typeof vi.fn>).mockClear();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('SepaCardChartSlot — positives', () => {
  it('5. in view + 200 with the real tile: the SVG, PIVOT / STOP labels and the 🆕 text are drawn', async () => {
    const { slot } = mountSlot();
    setView(slot(), true);
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain('/chart-maps/card-charts?symbols=SLS');
    expect(slot().getAttribute('data-state')).toBe('ok');
    const svg = slot().querySelector('svg.cm-svg')!;
    expect(svg).toBeTruthy();
    expect(svg.getAttribute('aria-label')).toBe('SLS daily chart, 252 bars');
    const text = svg.textContent || '';
    expect(text).toContain('PIVOT 11.50');
    expect(text).toContain('STOP 10.40');
    expect(text).toContain('🆕 S1→S2 · Dec 9');
    expect(slot().querySelector('.sepa-card-chart__note')).toBeNull();
  });

  it('8. size pins: the viewBox is CARD_CHART_VIEW_W × CARD_CHART_H, the same as a PatternChart with no size props', async () => {
    expect(CARD_CHART_VIEW_W).toBe(PATTERN_CHART_VIEW_W);
    const { slot } = mountSlot();
    setView(slot(), true);
    await settle();
    const vb = slot().querySelector('svg.cm-svg')!.getAttribute('viewBox');
    expect(vb).toBe(`0 0 ${CARD_CHART_VIEW_W} ${CARD_CHART_H}`);
    const plain = render(
      <MemoryRouter><PatternChart tile={cardChartTile(validServedTile(clone(DM_TILE))!, ROW())} chartOnly /></MemoryRouter>,
    );
    expect(plain.container.querySelector('svg.cm-svg')!.getAttribute('viewBox')).toBe(vb);
  });

  it('8. the stylesheet: aspect-ratio from the two constants, min-width 0, relative, hidden; the layers absolute', async () => {
    const rules = cssRules(await readSource('src/styles/sepaCardChart.css'));
    const rootRule = rules.find((r) => r.sels.includes('.sepa-card-chart'))!;
    expect(rootRule.body).toContain(`aspect-ratio: ${CARD_CHART_VIEW_W} / ${CARD_CHART_H}`);
    expect(rootRule.body).toContain('min-width: 0');
    expect(rootRule.body).toContain('position: relative');
    expect(rootRule.body).toContain('overflow: hidden');
    for (const sel of ['.sepa-card-chart__fill', '.sepa-card-chart__msg', '.sepa-card-chart__note',
      '.sepa-card-chart .cm-tile-chart-only']) {
      const hit = rules.filter((r) => r.sels.includes(sel));
      expect(hit.length, sel).toBeGreaterThan(0);
      expect(hit.some((r) => /position:\s*absolute/.test(r.body)), sel).toBe(true);
    }
  });

  it('10. same tile + same row: cardChartTile runs once; a new row object runs it again', () => {
    const spy = cardChartTile as unknown as ReturnType<typeof vi.fn>;
    const tile = validServedTile(clone(DM_TILE))!;
    const row = ROW();
    const r = render(<MemoryRouter><SepaCardChart row={row} tile={tile} fullBars={252} /></MemoryRouter>);
    r.rerender(<MemoryRouter><SepaCardChart row={row} tile={tile} fullBars={252} /></MemoryRouter>);
    expect(spy).toHaveBeenCalledTimes(1);
    r.rerender(<MemoryRouter><SepaCardChart row={ROW()} tile={tile} fullBars={252} /></MemoryRouter>);
    expect(spy).toHaveBeenCalledTimes(2);
  });
});

describe('SepaCardChartSlot — negatives', () => {
  it('18. off screen: NO fetch, no SVG, the reserved box is there', async () => {
    const { slot } = mountSlot();
    await tick(CARD_CHART_FLUSH_MS * 5);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(slot()).toBeTruthy();
    expect(slot().getAttribute('data-state')).toBe('idle');
    expect(slot().querySelector('svg')).toBeNull();
    expect(slot().children).toHaveLength(0);
  });

  it('19. a card that leaves view before the flush is not in any request', async () => {
    const { slot } = mountSlot();
    setView(slot(), true);
    setView(slot(), false);
    await settle();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('21. leaves view after load: SVG unmounted, box stays; re-entering inside the TTL does not refetch', async () => {
    const { slot } = mountSlot();
    setView(slot(), true);
    await settle();
    expect(slot().querySelector('svg.cm-svg')).toBeTruthy();
    setView(slot(), false);
    expect(slot().querySelector('svg')).toBeNull();
    expect(slot()).toBeTruthy();
    await tick(5000);
    setView(slot(), true);
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(slot().querySelector('svg.cm-svg')).toBeTruthy();
  });

  it('21. past the TTL the chart stays drawn while the re-fetch is pending and after it fails; one retry after RETRY', async () => {
    let n = 0;
    let rejectSecond: (e: Error) => void = () => {};
    fetchMock.mockImplementation((url: string) => {
      n += 1;
      if (n === 2) return new Promise<Response>((_, rej) => { rejectSecond = rej; });
      const sym = decodeURIComponent(/symbols=([^&]*)$/.exec(url)![1]);
      return Promise.resolve(res(okBody(sym)));
    });
    const { slot } = mountSlot();
    setView(slot(), true);
    await settle();
    await tick(CARD_CHART_TTL_MS);
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(slot().getAttribute('data-state')).toBe('ok');
    expect(slot().querySelector('svg.cm-svg')).toBeTruthy();

    await act(async () => { rejectSecond(new Error('down')); });
    await tick(0);
    expect(slot().getAttribute('data-state')).toBe('ok');
    expect(slot().querySelector('svg.cm-svg')).toBeTruthy();
    expect(slot().textContent).not.toContain(ERROR_NOTE);

    await tick(CARD_CHART_RETRY_MS - 1000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await tick(1000);
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  const failures: Array<[string, () => Promise<Response>]> = [
    ['fetch rejects', async () => { throw new Error('net'); }],
    ['500', async () => res({}, 500)],
    ['503', async () => res({ detail: 'price cache unavailable — charts cannot be read right now' }, 503)],
    ['413', async () => res({}, 413)],
    ['invalid JSON', async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('x'); } }) as unknown as Response],
    ['null body', async () => res(null)],
  ];
  for (const [name, answer] of failures) {
    it(`22. ${name}: "${ERROR_NOTE}", no SVG, no throw; no retry before RETRY, one after`, async () => {
      fetchMock.mockImplementation(answer);
      const { slot } = mountSlot();
      setView(slot(), true);
      await settle();
      expect(slot().getAttribute('data-state')).toBe('error');
      expect(slot().textContent).toBe(ERROR_NOTE);
      expect(slot().querySelector('svg')).toBeNull();
      expect(fetchMock).toHaveBeenCalledTimes(1);
      await tick(CARD_CHART_RETRY_MS - 1000);
      expect(fetchMock).toHaveBeenCalledTimes(1);
      await tick(1000);
      await settle();
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });
  }

  it('23. 200 with the symbol in `missing`: the no-history line, no SVG, no .cm-tile, not asked again in the TTL', async () => {
    fetchMock.mockImplementation(async () => res({ bars: 252, tiles: {}, missing: ['WEN'], failed: [] }));
    const { slot } = mountSlot(ROW({ symbol: 'WEN' }));
    setView(slot(), true);
    await settle();
    expect(slot().getAttribute('data-state')).toBe('empty');
    expect(slot().textContent).toBe('No price history for WEN yet — no chart.');
    expect(slot().querySelector('svg')).toBeNull();
    expect(slot().querySelector('.cm-tile')).toBeNull();
    expect(slot().querySelector('.sepa-card-chart__msg')).toBeTruthy();
    await tick(CARD_CHART_TTL_MS - 2000);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  const notMissing: Array<[string, unknown]> = [
    ['in `failed`', { bars: 252, tiles: {}, missing: [], failed: ['WEN'] }],
    ['an invalid tile', { bars: 252, tiles: { WEN: { symbol: 'WEN', bars: [{ t: '2026-12-18', o: null, h: 1, l: 1, c: 1 }] } }, missing: [], failed: [] }],
    ['in none of the three lists', { bars: 252, tiles: {}, missing: [], failed: [] }],
  ];
  for (const [name, body] of notMissing) {
    it(`23. 200 with the symbol ${name}: error and ERROR_NOTE, never the no-history line`, async () => {
      fetchMock.mockImplementation(async () => res(body));
      const { slot } = mountSlot(ROW({ symbol: 'WEN' }));
      setView(slot(), true);
      await settle();
      expect(slot().getAttribute('data-state')).toBe('error');
      expect(slot().textContent).toBe(ERROR_NOTE);
      expect(slot().textContent).not.toContain('No price history');
    });
  }

  it('24. in each of the five states the root holds only a fill / msg layer (or nothing) and no inline style', async () => {
    const seen = new Set<string>();
    const check = (el: HTMLElement) => {
      seen.add(el.getAttribute('data-state') || '');
      expect(el.hasAttribute('style')).toBe(false);
      for (const c of Array.from(el.children)) {
        expect(['sepa-card-chart__fill', 'sepa-card-chart__msg']).toContain(c.className);
      }
      expect(el.children.length).toBeLessThanOrEqual(1);
    };
    // idle → loading → ok
    const a = mountSlot(ROW({ symbol: 'AAA' }));
    check(a.slot());
    setView(a.slot(), true);
    check(a.slot());
    await settle();
    check(a.slot());
    // empty
    fetchMock.mockImplementation(async () => res({ bars: 252, tiles: {}, missing: ['BBB'], failed: [] }));
    const b = mountSlot(ROW({ symbol: 'BBB' }));
    setView(b.slot(), true);
    await settle();
    check(b.slot());
    // error
    fetchMock.mockImplementation(async () => res({}, 503));
    const c = mountSlot(ROW({ symbol: 'CCC' }));
    setView(c.slot(), true);
    await settle();
    check(c.slot());
    expect([...seen].sort()).toEqual(['empty', 'error', 'idle', 'loading', 'ok']);

    // No rule keyed on data-state may size the box.
    const rules = cssRules(await readSource('src/styles/sepaCardChart.css'));
    for (const r of rules.filter((x) => x.sels.some((s) => s.includes('data-state')))) {
      expect(r.body).not.toMatch(/(^|[;\s])(aspect-ratio|height|min-height|padding|border)\s*:/);
    }
  });

  it('25. 90 bars of a 252-bar window: chart drawn + the short-history note INSIDE the fill layer', async () => {
    const short = clone(DM_TILE) as any;
    short.bars = short.bars.slice(-90);
    short.curves = short.curves.map((c: any) => ({ ...c, values: c.values.slice(-90) }));
    short.vol_avg = { ...short.vol_avg, values: short.vol_avg.values.slice(-90) };
    fetchMock.mockImplementation(async () => res(okBody('SLS', short)));
    const { slot } = mountSlot();
    setView(slot(), true);
    await settle();
    expect(slot().querySelector('svg.cm-svg')!.getAttribute('aria-label')).toBe('SLS daily chart, 90 bars');
    const note = slot().querySelector('.sepa-card-chart__note')!;
    expect(note.textContent).toBe('90 sessions of history — under 1 year.');
    expect(note.parentElement!.className).toBe('sepa-card-chart__fill');
    expect(slot().nextElementSibling).toBeNull();
  });

  it('26. no IntersectionObserver global: treated as in view, fetches', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    const { slot } = mountSlot();
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(slot().querySelector('svg.cm-svg')).toBeTruthy();
  });

  it('27. a click on the chart reaches the card\'s onClick exactly once; the slot holds no link', async () => {
    const onClick = vi.fn();
    const { slot } = mountSlot(ROW(), onClick);
    setView(slot(), true);
    await settle();
    fireEvent.click(slot().querySelector('svg.cm-svg')!);
    expect(onClick).toHaveBeenCalledTimes(1);
    expect(slot().querySelector('a')).toBeNull();
  });

  it('32. only SepaCardChart.tsx imports PatternChart', async () => {
    const imports = /(from\s+['"][^'"]*\/PatternChart['"]|import\(\s*['"][^'"]*\/PatternChart['"]\s*\))/;
    for (const f of ['src/lib/sepaCardChart.ts', 'src/hooks/useCardChart.ts', 'src/hooks/useInView.ts',
      'src/components/SepaCardChartSlot.tsx']) {
      expect(imports.test(await readSource(f)), f).toBe(false);
    }
    expect(imports.test(await readSource('src/components/SepaCardChart.tsx'))).toBe(true);
    // The slot reaches the chart only through the lazy wrapper.
    const slotSrc = await readSource('src/components/SepaCardChartSlot.tsx');
    expect(slotSrc).toContain("lazyWithReload(() => import('./SepaCardChart'))");
    expect(slotSrc).not.toMatch(/React\.lazy|\blazy\(/);
  });

  it('33. nothing in the new files or the rendered text says "bounc"', async () => {
    for (const f of ['src/lib/sepaCardChart.ts', 'src/hooks/useCardChart.ts', 'src/hooks/useInView.ts',
      'src/components/SepaCardChartSlot.tsx', 'src/components/SepaCardChart.tsx', 'src/styles/sepaCardChart.css']) {
      expect(/bounc/i.test(await readSource(f)), f).toBe(false);
    }
    const { slot } = mountSlot();
    setView(slot(), true);
    await settle();
    expect(/bounc/i.test(slot().textContent || '')).toBe(false);
    expect(ERROR_NOTE).not.toMatch(/bounc/i);
  });
});

/* Keeps the type import honest for tsc. */
export type _Served = ServedCardTile;
