/* DepthBookSlot — 📖 the owner's Book button + panel for the ⤢ chart (2026-11-29, spec l2book rev 2 §3.11, WP fe-book).
 * Ajay: "Let's do IBKR with API please". 🔴 outside Gajjala; DISPLAY ONLY, UNMEASURED, READ-ONLY.
 * Declutter rule: faults OUTSIDE the ⓘ fold (banner, notice, status words, the row warning C5, the link line C3);
 * explanations INSIDE it (served honesty, served coverage C7). The C7 head prints the served venues_seen.
 * NEGATIVES: enabled false → no slot and no fetch; a 404 turns the slot off; another symbol's button stays closed;
 * an empty venues_seen prints no "venues" word; a null sanity_note prints nothing; phase live prints no link line. */
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { resetGgFold } from '../lib/ggFold';
import { DEPTH_HEAT_LS, DEPTH_UI, parseDepthBook, type DepthBook } from '../lib/depthBook';
import type { DepthPhase } from '../hooks/useDepthBook';
import { DepthBookPanel, useDepthBookSlot } from './DepthBookSlot';

class FakeES {
  static all: FakeES[] = [];
  url: string;
  readyState = 0;
  closed = false;
  onerror: ((e: Event) => void) | null = null;
  private ls = new Map<string, Set<(e: MessageEvent) => void>>();
  constructor(url: string) { this.url = url; FakeES.all.push(this); }
  addEventListener(t: string, fn: (e: MessageEvent) => void) { if (!this.ls.has(t)) this.ls.set(t, new Set()); this.ls.get(t)!.add(fn); }
  removeEventListener(t: string, fn: (e: MessageEvent) => void) { this.ls.get(t)?.delete(fn); }
  close() { this.closed = true; this.readyState = 2; }
  fire(t: string, data: unknown) { this.ls.get(t)?.forEach((fn) => fn({ data: JSON.stringify(data) } as MessageEvent)); }
  error(rs: 0 | 2) { this.readyState = rs; this.onerror?.(new Event('error')); }
}

function memStorage(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; },
    _m: m,
  };
}

function rawBook(over: Record<string, unknown> = {}) {
  return {
    symbol: 'AAPL', state: 'ok', text: null, provider: 'fake', fake: true, banner: 'FAKE FEED', rev: 'r', seq: 1,
    as_of_et: '10:00:00 ET', bids: [{ price: 100, size: 300, cum: 300, venues: [{ mm: 'NSDQ', size: 300 }] }],
    asks: [{ price: 100.02, size: 200, cum: 200, venues: [] }], best_bid: 100, best_ask: 100.02, mid: 100.01,
    spread: 0.02, spread_pct: 0.02, crossed: false, agg: null, col_seq: 0, venues_seen: ['NSDQ', 'ARCA'],
    venues_note: null, sanity_note: null, ib_text: null, honesty: 'served honesty sentence',
    coverage: 'served coverage sentence', ...over,
  };
}

let subStatus = 200;
let subBook: Record<string, unknown> = rawBook();
let subNotice: string | null = 'served notice';
let histCols: unknown[] = [];
let fetchMock: ReturnType<typeof vi.fn>;
let store: ReturnType<typeof memStorage>;
const depthCalls = () => fetchMock.mock.calls.filter((c) => String(c[0]).includes('/orderflow/depth/'));

async function flush() {
  await act(async () => { for (let i = 0; i < 30; i += 1) await Promise.resolve(); });
}

beforeEach(() => {
  vi.useFakeTimers();
  FakeES.all = [];
  subStatus = 200;
  subBook = rawBook();
  subNotice = 'served notice';
  histCols = [];
  store = memStorage();
  vi.stubGlobal('localStorage', store);
  resetGgFold();
  fetchMock = vi.fn(async (url: string) => {
    const u = String(url);
    if (u.includes('/subscribe')) {
      return { ok: subStatus === 200, status: subStatus, json: async () => ({ ok: true, symbol: 'AAPL', evicted: null, notice: subNotice, book: subBook }) };
    }
    if (u.includes('/history')) return { ok: true, status: 200, json: async () => ({ step_s: 15, cols: histCols }) };
    return { ok: true, status: 200, json: async () => ({}) };
  });
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', FakeES);
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

function Harness({ enabled, syms }: { enabled: boolean; syms: string[] }) {
  const { slotOf } = useDepthBookSlot(enabled);
  return (
    <div>
      {syms.map((s) => {
        const sl = slotOf(s, 100.01);
        return (
          <div key={s} data-testid={`host-${s}`}>
            {sl ? (
              <>
                {sl.button}
                {sl.panel}
                <span data-testid={`open-${s}`}>{String(sl.open)}</span>
                <span data-testid={`heat-${s}`}>{sl.heat ? String(sl.heat.cols.length) : 'none'}</span>
              </>
            ) : <span data-testid={`noslot-${s}`} />}
          </div>
        );
      })}
    </div>
  );
}

async function openBook(sym = 'AAPL') {
  await act(async () => { fireEvent.click(screen.getByTestId(`depth-btn-${sym}`)); });
  await flush();
}
const fold = () => screen.getByTestId('depth-fold');
const outsideFold = (el: HTMLElement) => !fold().contains(el);

describe('the slot', () => {
  it('NEGATIVE: enabled false → slotOf is undefined and fetch was never called', async () => {
    render(<Harness enabled={false} syms={['AAPL', 'MSFT']} />);
    await flush();
    expect(screen.getByTestId('noslot-AAPL')).toBeInTheDocument();
    expect(screen.getByTestId('noslot-MSFT')).toBeInTheDocument();
    expect(screen.queryByTestId('depth-btn-AAPL')).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(FakeES.all).toHaveLength(0);
  });

  it('enabled → a closed button and nothing asked; a tap opens the panel; banner and notice OUTSIDE the fold; the fold is closed and holds honesty AND coverage (C7)', async () => {
    render(<Harness enabled syms={['AAPL']} />);
    await flush();
    const btn = screen.getByTestId('depth-btn-AAPL');
    expect(btn.textContent).toBe(`${DEPTH_UI.glyph} ${DEPTH_UI.label}`);
    expect(btn.className).toBe('ggw-btn depth-btn');
    expect(btn.getAttribute('aria-expanded')).toBe('false');
    expect(depthCalls()).toHaveLength(0);
    await openBook();
    expect(screen.getByTestId('depth-btn-AAPL').getAttribute('aria-expanded')).toBe('true');
    expect(screen.getByTestId('depth-panel-AAPL').tagName).toBe('ASIDE');
    expect(screen.getByTestId('depth-panel-AAPL').textContent).toContain(`${DEPTH_UI.glyph} ${DEPTH_UI.label} · AAPL`);
    const banner = screen.getByTestId('depth-banner');
    expect(banner.textContent).toBe('FAKE FEED');
    expect(outsideFold(banner)).toBe(true);
    const notice = screen.getByTestId('depth-notice');
    expect(notice.textContent).toBe('served notice');
    expect(outsideFold(notice)).toBe(true);
    expect(fold().hidden).toBe(true);
    expect(fold().textContent).toContain('served honesty sentence');
    expect(fold().textContent).toContain('served coverage sentence');
    expect(screen.getByTestId('depth-ladder')).toBeInTheDocument();
    const subscribe = JSON.parse(String((depthCalls()[0][1] as RequestInit).body));
    expect(subscribe).toEqual({ ref_price: 100.01 });
  });

  it('✕ closes the panel; the button reads closed', async () => {
    render(<Harness enabled syms={['AAPL']} />);
    await openBook();
    await act(async () => { fireEvent.click(screen.getByTestId('depth-close-AAPL')); });
    await flush();
    expect(screen.queryByTestId('depth-panel-AAPL')).toBeNull();
    expect(screen.getByTestId('depth-btn-AAPL').getAttribute('aria-expanded')).toBe('false');
    expect(FakeES.all[0].closed).toBe(true);
  });

  it('heat: on with columns → { cols }; the checkbox off → heat undefined, and the choice survives a remount', async () => {
    histCols = [{ t: 0, dt: 15, bp: [100], bs: [3], ap: [100.02], as: [2] }];
    const a = render(<Harness enabled syms={['AAPL']} />);
    await openBook();
    expect(screen.getByTestId('heat-AAPL').textContent).toBe('1');
    await act(async () => { fireEvent.click(screen.getByTestId('depth-heat')); });
    expect(screen.getByTestId('heat-AAPL').textContent).toBe('none');
    expect(store._m.get(DEPTH_HEAT_LS)).toBe('0');
    a.unmount();
    render(<Harness enabled syms={['AAPL']} />);
    await openBook();
    expect((screen.getByTestId('depth-heat') as HTMLInputElement).checked).toBe(false);
    expect(screen.getByTestId('heat-AAPL').textContent).toBe('none');
  });

  it('NEGATIVE: heat stays undefined while closed or with no column', async () => {
    render(<Harness enabled syms={['AAPL']} />);
    await flush();
    expect(screen.getByTestId('heat-AAPL').textContent).toBe('none');
    await openBook();
    expect(screen.getByTestId('heat-AAPL').textContent).toBe('none');
  });

  it('NEGATIVE: after a 404 the slot is undefined for every symbol, for the rest of the visit', async () => {
    subStatus = 404;
    render(<Harness enabled syms={['AAPL', 'MSFT']} />);
    await openBook();
    expect(screen.getByTestId('noslot-AAPL')).toBeInTheDocument();
    expect(screen.getByTestId('noslot-MSFT')).toBeInTheDocument();
    expect(screen.queryByText(DEPTH_UI.failed)).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
    expect(depthCalls()).toHaveLength(1);
    expect(FakeES.all).toHaveLength(0);
  });

  it('NEGATIVE: stepping to another symbol shows its button closed; ONE book at a time', async () => {
    render(<Harness enabled syms={['AAPL', 'MSFT']} />);
    await openBook('AAPL');
    expect(screen.getByTestId('open-AAPL').textContent).toBe('true');
    expect(screen.getByTestId('open-MSFT').textContent).toBe('false');
    expect(screen.getByTestId('depth-btn-MSFT').getAttribute('aria-expanded')).toBe('false');
    expect(screen.queryByTestId('depth-panel-MSFT')).toBeNull();
    await openBook('MSFT');
    expect(screen.getByTestId('open-AAPL').textContent).toBe('false');
    expect(screen.queryByTestId('depth-panel-AAPL')).toBeNull();
    expect(FakeES.all).toHaveLength(2);
    expect(FakeES.all[0].closed).toBe(true);
  });

  it('C3 through the slot: a dead stream (CLOSED) clears the ladder and prints the link line outside the fold', async () => {
    render(<Harness enabled syms={['AAPL']} />);
    await openBook();
    await act(async () => { FakeES.all[0].error(2); });
    await flush();
    const link = screen.getByTestId('depth-link');
    expect(link.textContent).toBe(DEPTH_UI.failed);
    expect(outsideFold(link)).toBe(true);
    expect(screen.queryByTestId('depth-ladder')).toBeNull();
  });
});

/* Refix 2026-11-29 (critic MEDIUM): the ⤢ view asks slotOf for ONE symbol (GajjalaWatchBoard holds the hook at board
 * level). Stepping ◀ ▶ or closing the ⤢ view must close the book — spec §7 item 4 "the book closes when he steps". */
let hostRenders = 0;
function StretchHost({ sym, stretched, last = 100.01 }: { sym: string; stretched: boolean; last?: number }) {
  hostRenders += 1;
  const { slotOf } = useDepthBookSlot(true);
  const sl = stretched ? slotOf(sym, last) : undefined;
  return <div>{sl?.button}{sl?.panel}</div>;
}

describe('the book closes when he steps or leaves the ⤢ view', () => {
  beforeEach(() => { hostRenders = 0; });

  it('stepping AAPL → MSFT closes the AAPL stream; MSFT shows closed; no panel; no new stream', async () => {
    const r = render(<StretchHost sym="AAPL" stretched />);
    await openBook('AAPL');
    expect(FakeES.all).toHaveLength(1);
    r.rerender(<StretchHost sym="MSFT" stretched />);
    await flush();
    expect(FakeES.all[0].closed).toBe(true);
    expect(screen.getByTestId('depth-btn-MSFT').getAttribute('aria-expanded')).toBe('false');
    expect(screen.queryByTestId('depth-panel-MSFT')).toBeNull();
    expect(screen.queryByTestId('depth-panel-AAPL')).toBeNull();
    expect(FakeES.all).toHaveLength(1);
  });

  it('NEGATIVE: stepping back to AAPL shows it closed and opens no stream by itself', async () => {
    const r = render(<StretchHost sym="AAPL" stretched />);
    await openBook('AAPL');
    r.rerender(<StretchHost sym="MSFT" stretched />);
    await flush();
    r.rerender(<StretchHost sym="AAPL" stretched />);
    await flush();
    expect(screen.getByTestId('depth-btn-AAPL').getAttribute('aria-expanded')).toBe('false');
    expect(FakeES.all).toHaveLength(1);
    expect(depthCalls().filter((c) => String(c[0]).includes('/subscribe'))).toHaveLength(1);
  });

  it('closing the ⤢ view (slotOf not asked) closes the stream; 40 hidden book frames re-render the host 0 times', async () => {
    const r = render(<StretchHost sym="AAPL" stretched />);
    await openBook('AAPL');
    r.rerender(<StretchHost sym="AAPL" stretched={false} />);
    await flush();
    expect(FakeES.all[0].closed).toBe(true);
    const before = hostRenders;
    for (let i = 2; i < 42; i += 1) await act(async () => { FakeES.all[0].fire('book', rawBook({ seq: i, rev: `r${i}` })); });
    expect(hostRenders - before).toBe(0);
    r.rerender(<StretchHost sym="AAPL" stretched />);
    await flush();
    expect(screen.getByTestId('depth-btn-AAPL').getAttribute('aria-expanded')).toBe('false');
    expect(FakeES.all).toHaveLength(1);
  });

  it('NEGATIVE: re-rendering the SAME symbol (a new last price) keeps the book open and the one stream alive', async () => {
    const r = render(<StretchHost sym="AAPL" stretched />);
    await openBook('AAPL');
    r.rerender(<StretchHost sym="AAPL" stretched last={100.05} />);
    await flush();
    r.rerender(<StretchHost sym="AAPL" stretched last={100.07} />);
    await flush();
    expect(screen.getByTestId('depth-btn-AAPL').getAttribute('aria-expanded')).toBe('true');
    expect(screen.getByTestId('depth-panel-AAPL')).toBeInTheDocument();
    expect(FakeES.all).toHaveLength(1);
    expect(FakeES.all[0].closed).toBe(false);
  });

  it('NEGATIVE: a book frame while open still re-renders (the panel stays live)', async () => {
    render(<StretchHost sym="AAPL" stretched />);
    await openBook('AAPL');
    const before = hostRenders;
    await act(async () => { FakeES.all[0].fire('book', rawBook({ seq: 2, rev: 'r2' })); });
    await flush();
    expect(hostRenders - before).toBeGreaterThan(0);
    expect(screen.getByTestId('depth-panel-AAPL')).toBeInTheDocument();
  });
});

function servedLean() {
  return {
    label: 'served label', tag: 'UNMEASURED', step_s: 1, span_s: 60,
    lean: Array.from({ length: 60 }, (_, i) => (i === 59 ? 0.72 : null)),
    mark: Array.from({ length: 60 }, (_, i) => (i === 59 ? 'buy' : 'gap')),
    now: { t: 5, as_of_et: '10:00:00 ET', side: 'buy', lean: 0.72, pct: 72, text: 'served text', detail: 'served detail', title: 'served title' },
    whys: { gap: 'served gap' }, what: 'served lean what sentence', honesty: 'served lean honesty sentence',
  };
}

describe('book lean through the slot (2026-12-08, WP fe-lean)', () => {
  it('NEGATIVE: a dead stream (CLOSED) clears the strip with the ladder', async () => {
    subBook = rawBook({ book_lean: servedLean() });
    render(<Harness enabled syms={['AAPL']} />);
    await openBook();
    expect(screen.getByTestId('depth-lean')).toBeInTheDocument();
    expect(screen.getAllByTestId('depth-lean-slot')).toHaveLength(60);
    await act(async () => { FakeES.all[0].error(2); });
    await flush();
    expect(screen.queryByTestId('depth-ladder')).toBeNull();
    expect(screen.queryByTestId('depth-lean')).toBeNull();
    expect(screen.queryByTestId('depth-lean-strip')).toBeNull();
  });
});

describe('the panel', () => {
  const mk = (over: Record<string, unknown> = {}): DepthBook => parseDepthBook(rawBook(over))!;
  const panel = (book: DepthBook | null, phase: DepthPhase = 'live', notice: string | null = null) => render(
    <DepthBookPanel sym="AAPL" book={book} notice={notice} phase={phase} last={null} heatOn onHeat={() => {}} onClose={() => {}} />,
  );

  it('C7: the head prints "venues: NSDQ · ARCA" from the served venues_seen', () => {
    panel(mk());
    const v = screen.getByTestId('depth-venues');
    expect(v.textContent).toBe(`${DEPTH_UI.venues}: NSDQ · ARCA`);
    expect(outsideFold(v)).toBe(true);
  });

  it('C7 NEGATIVE: an empty venues_seen prints no venues word at all', () => {
    const { container } = panel(mk({ venues_seen: [] }));
    expect(screen.queryByTestId('depth-venues')).toBeNull();
    expect(container.querySelector('.depth-panel-head')!.textContent).not.toContain(DEPTH_UI.venues);
  });

  it('C5: a served sanity_note shows OUTSIDE the fold with the ladder still drawn; NEGATIVE null prints nothing', () => {
    const a = panel(mk({ sanity_note: 'served row warning' }));
    const w = screen.getByTestId('depth-sanity');
    expect(w.textContent).toBe('served row warning');
    expect(w.className).toBe('depth-warn');
    expect(outsideFold(w)).toBe(true);
    expect(a.container.querySelectorAll('.depth-row').length).toBe(2);
    a.unmount();
    panel(mk({ sanity_note: null }));
    expect(screen.queryByTestId('depth-sanity')).toBeNull();
  });

  it('C3: failed / gaveUp / reconnecting print their link line OUTSIDE the fold with NO ladder rows; NEGATIVE live prints none', () => {
    for (const [phase, text] of [['failed', DEPTH_UI.failed], ['gaveUp', DEPTH_UI.gaveUp], ['reconnecting', DEPTH_UI.reconnecting]] as const) {
      const r = panel(null, phase);
      const link = screen.getByTestId('depth-link');
      expect(link.textContent).toBe(text);
      expect(outsideFold(link)).toBe(true);
      expect(r.container.querySelector('.depth-row')).toBeNull();
      r.unmount();
    }
    const live = panel(mk(), 'live');
    expect(screen.queryByTestId('depth-link')).toBeNull();
    for (const t of [DEPTH_UI.failed, DEPTH_UI.gaveUp, DEPTH_UI.reconnecting]) expect(live.container.textContent).not.toContain(t);
  });

  it('the served status text + venues_note outside the fold, printed once (no empty table); ib_text and agg note inside', () => {
    const { container } = panel(mk({
      state: 'no_subscription', text: 'served no-subscription words', bids: [], asks: [], venues_note: 'served venues note',
      ib_text: 'served ibkr text', agg: { levels: 10, note: 'served agg note', largest_bid: [], largest_ask: [] },
    }));
    const t = screen.getByTestId('depth-text');
    expect(t.textContent).toBe('served no-subscription words · served venues note');
    expect(outsideFold(t)).toBe(true);
    expect(container.textContent!.split('served no-subscription words')).toHaveLength(2);
    expect(container.querySelector('.depth-row')).toBeNull();
    expect(fold().textContent).toContain('served ibkr text');
    expect(fold().textContent).toContain('served agg note');
  });

  /* 2026-12-08 book lean (spec booklean rev 2 §4.2, WP fe-lean). Ajay: "reg the order flow can you implement a bullish
   * vs bearish signal realtime sec on sec calculation based on ask vs spread." 🔴 outside Gajjala; DISPLAY ONLY;
   * UNMEASURED. The two served sentences go INSIDE the fold; the UNMEASURED tag stays outside it. */
  it('book lean: the fold holds the served what and honesty; NEGATIVE neither is outside the fold; the tag is outside it', () => {
    const { container } = panel(mk({ book_lean: servedLean() }));
    expect(fold().textContent).toContain('served lean what sentence');
    expect(fold().textContent).toContain('served lean honesty sentence');
    for (const t of ['served lean what sentence', 'served lean honesty sentence']) {
      expect(container.textContent!.split(t)).toHaveLength(2);
    }
    const tag = screen.getByTestId('depth-lean-tag');
    expect(tag.textContent).toBe('UNMEASURED');
    expect(outsideFold(tag)).toBe(true);
    expect(outsideFold(screen.getByTestId('depth-lean'))).toBe(true);
    const lines = Array.from(fold().querySelectorAll('.depth-fold-line')).map((p) => p.textContent);
    expect(lines).toEqual(['served honesty sentence', 'served coverage sentence', 'served lean what sentence', 'served lean honesty sentence']);
  });

  it('NEGATIVE (book lean): a book without book_lean adds no fold line and no lean block', () => {
    panel(mk());
    const lines = Array.from(fold().querySelectorAll('.depth-fold-line')).map((p) => p.textContent);
    expect(lines).toEqual(['served honesty sentence', 'served coverage sentence']);
    expect(screen.queryByTestId('depth-lean')).toBeNull();
  });

  it('NEGATIVE: no banner on a live (not fake) feed', () => {
    panel(mk({ banner: null, fake: false }));
    expect(screen.queryByTestId('depth-banner')).toBeNull();
  });
});
