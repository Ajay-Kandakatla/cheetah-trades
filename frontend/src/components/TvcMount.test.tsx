/* ⇄ TvcMount — the allowed hook, the chip, the host and the boundary (2026-12-06, spec tvchart rev 2 §3.6, WP fe-mount).
 * Ajay 2026-12-06: "Give me a toggle for traderview.. I will add the indicators manually."
 * `./TvcChart` is mocked (a stub that records its props). NEGATIVES FIRST: not allowed → the chip is no node at all and
 * nothing is fetched; denied beats every owner signal; an out-of-window host mounts no chart; no observer / a null margin
 * → mounted (fail open, no observer built); a throwing chart takes down its own box only. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { TVC_FLIP_LABEL, TVC_FLIP_TITLE, TvcBoundary, TvcFlipChip, TvcHost, useTvcAllowed, useTvcShown } from './TvcMount';
import { loadGgwList, resetGgwList } from '../lib/ggWatchList';
import { resetTvcStoreForTests, tvcDeny, useTvcOn } from '../lib/tvcStore';
import { TVC_WORDS } from '../lib/tvcBars';

const chart = vi.hoisted(() => ({ props: [] as any[], throwFor: new Set<string>() }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    if (chart.throwFor.has(p.symbol)) throw new Error('boom');
    return <div data-testid={`tvc-chart-${p.symbol}`} />;
  },
}));
const margin = vi.hoisted(() => ({ value: '50% 0px' as string | null }));
vi.mock('../lib/ggwScroll', async (orig) => {
  const m = await orig<typeof import('../lib/ggwScroll')>();
  return { ...m, get GGW_NEAR_MARGIN() { return margin.value; } };
});

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (t: string) => t.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/[^\n]*/g, '$1');
function resp(j: unknown) { return { ok: true, json: async () => j } as unknown as Response; }
const okList = { state: 'ok', symbols: ['MU'], full: false, full_text: null,
  labels: { add: '➕', remove: '➖', add_title: 'Add {sym}', remove_title: 'Remove {sym}' } };
async function listAnswer(j: unknown) {
  vi.stubGlobal('fetch', vi.fn(async () => resp(j)));
  await act(async () => { await loadGgwList(); });
}

/** An IntersectionObserver stub: records instances; `fire(el, on)` reports the box in / out of the window. */
class IO {
  static all: IO[] = [];
  els: Element[] = [];
  constructor(public cb: IntersectionObserverCallback, public opts?: IntersectionObserverInit) { IO.all.push(this); }
  observe(el: Element) { this.els.push(el); }
  unobserve() {}
  disconnect() { this.els = []; }
  takeRecords() { return []; }
  static fire(el: Element, on: boolean) {
    for (const o of IO.all) if (o.els.includes(el)) {
      act(() => o.cb([{ target: el, isIntersecting: on } as unknown as IntersectionObserverEntry], o as unknown as IntersectionObserver));
    }
  }
}

function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  resetTvcStoreForTests(); resetGgwList();
  chart.props.length = 0; chart.throwFor.clear(); margin.value = '50% 0px'; IO.all = [];
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); resetGgwList(); });

describe('useTvcAllowed — fails closed', () => {
  it('NEGATIVE: not a Watch tile and the list idle → false, zero fetches', () => {
    const f = vi.fn(); vi.stubGlobal('fetch', f);
    const h = renderHook(() => useTvcAllowed(false));
    expect(h.result.current).toBe(false);
    expect(f).not.toHaveBeenCalled();
  });
  it('NEGATIVE: the list answered owner_only (hidden) → false', async () => {
    await listAnswer({ state: 'owner_only' });
    expect(renderHook(() => useTvcAllowed(false)).result.current).toBe(false);
  });
  it('watch → true; list ok → true', async () => {
    expect(renderHook(() => useTvcAllowed(true)).result.current).toBe(true);
    await listAnswer(okList);
    expect(renderHook(() => useTvcAllowed(false)).result.current).toBe(true);
  });
  it('NEGATIVE: denied beats watch and list ok', async () => {
    await listAnswer(okList);
    act(() => tvcDeny());
    expect(renderHook(() => useTvcAllowed(true)).result.current).toBe(false);
    expect(renderHook(() => useTvcAllowed(false)).result.current).toBe(false);
  });
  it('flips live when the list answer lands (idle → ok)', async () => {
    const h = renderHook(() => useTvcAllowed(false));
    expect(h.result.current).toBe(false);
    await listAnswer(okList);
    expect(h.result.current).toBe(true);
  });
  it('useTvcShown = on AND allowed; NEGATIVE: on but not allowed → false', () => {
    const t = renderHook(() => useTvcOn('MU'));
    act(() => t.result.current.flip());
    expect(renderHook(() => useTvcShown('MU', false)).result.current).toBe(false);
    expect(renderHook(() => useTvcShown('MU', true)).result.current).toBe(true);
    expect(renderHook(() => useTvcShown('AMD', true)).result.current).toBe(false);
  });
});

describe('TvcFlipChip', () => {
  it('NEGATIVE: not allowed → no node at all', () => {
    const { container } = render(<TvcFlipChip symbol="MU" watch={false} />);
    expect(container.innerHTML).toBe('');
  });
  it('allowed → the button: class, testid, aria-pressed false, title, label; click flips with preventDefault + stopPropagation', () => {
    const outer = vi.fn();
    render(<div onClick={outer}><TvcFlipChip symbol="MU" watch /></div>);
    const b = screen.getByTestId('tvc-flip-MU') as HTMLButtonElement;
    expect(b.type).toBe('button');
    expect(b.className).toBe('tvc-flip');
    expect(b.getAttribute('aria-pressed')).toBe('false');
    expect(b.title).toBe(TVC_FLIP_TITLE);
    expect(b.textContent).toBe(TVC_FLIP_LABEL);
    const ev = new MouseEvent('click', { bubbles: true, cancelable: true });
    act(() => { b.dispatchEvent(ev); });
    expect(ev.defaultPrevented).toBe(true);
    expect(outer).not.toHaveBeenCalled();
    expect(renderHook(() => useTvcOn('MU')).result.current.on).toBe(true);
  });
  it('wording: "TradingView-style", never "TradingView chart"', () => {
    expect(TVC_FLIP_TITLE).toContain('TradingView-style');
    expect(TVC_FLIP_TITLE).not.toMatch(/TradingView chart/);
  });
});

describe('TvcHost — mounted only in / near the window', () => {
  it('no IntersectionObserver → mounted (fail open), visible true, tick null', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" />);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    const p = chart.props.at(-1);
    expect(p.visible).toBe(true);
    expect(p.tick).toBeNull();
    expect(p.big).toBe(false);
  });
  it('NEGATIVE: an observer that has not reported / reports out → not mounted; back in → mounted; out again → unmounted', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(<TvcHost symbol="MU" big />);
    const host = screen.getByTestId('tvc-host-MU');
    expect(IO.all).toHaveLength(1);
    expect(IO.all[0].opts?.rootMargin).toBe('50% 0px');
    expect(IO.all[0].els).toEqual([host]);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
    IO.fire(host, false);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
    IO.fire(host, true);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    expect(chart.props.at(-1).big).toBe(true);
    IO.fire(host, false);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
  });
  it('NEGATIVE: an off-page (hidden) tile whose box never intersects never mounts TvcChart', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(<section hidden><TvcHost symbol="MU" /></section>);
    IO.fire(screen.getByTestId('tvc-host-MU'), false);
    await act(async () => { await Promise.resolve(); });
    expect(chart.props).toHaveLength(0);
  });
  it('GGW_NEAR_MARGIN null → no observer is built and the chart mounts [C11]', async () => {
    margin.value = null;
    const ctor = vi.fn();
    vi.stubGlobal('IntersectionObserver', class { constructor() { ctor(); } observe() {} disconnect() {} });
    render(<TvcHost symbol="MU" />);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    expect(ctor).not.toHaveBeenCalled();
  });
  it('unmount disconnects the observer', () => {
    vi.stubGlobal('IntersectionObserver', IO);
    const { unmount } = render(<TvcHost symbol="MU" />);
    const spy = vi.spyOn(IO.all[0], 'disconnect');
    unmount();
    expect(spy).toHaveBeenCalled();
  });
  it('onHouse handed to the chart flips the name back off', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    const t = renderHook(() => useTvcOn('MU'));
    act(() => t.result.current.flip());
    render(<TvcHost symbol="MU" />);
    await screen.findByTestId('tvc-chart-MU');
    act(() => chart.props.at(-1).onHouse());
    expect(t.result.current.on).toBe(false);
  });
});

describe('TvcBoundary', () => {
  it('a throwing child → the fault box (words, ⇄ House, ↻); a sibling stays; ↻ mounts again; logs the error NAME only', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    let bad = true;
    const Kid = () => { if (bad) throw new TypeError('secret detail'); return <i data-testid="kid" />; };
    const onHouse = vi.fn();
    render(<div><b data-testid="sib" /><TvcBoundary symbol="MU" onHouse={onHouse}><Kid /></TvcBoundary></div>);
    const f = screen.getByTestId('tvc-fault-MU');
    expect(f.tagName).toBe('P');
    expect(f.className).toBe('tvc-fault');
    expect(f.textContent).toContain(TVC_WORDS.fault);
    expect(screen.getByTestId('sib')).toBeTruthy();
    expect(warn.mock.calls.flat().join(' ')).toContain('TypeError');
    expect(warn.mock.calls.flat().join(' ')).not.toContain('secret detail');
    fireEvent.click(screen.getByTestId('tvc-house-MU'));
    expect(onHouse).toHaveBeenCalledTimes(1);
    bad = false;
    fireEvent.click(screen.getByTestId('tvc-retry-MU'));
    expect(screen.getByTestId('kid')).toBeTruthy();
    expect(screen.queryByTestId('tvc-fault-MU')).toBeNull();
  });
  it('a symbol change clears the fault (the host keys the boundary by symbol)', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.stubGlobal('IntersectionObserver', undefined);
    chart.throwFor.add('MU');
    const { rerender } = render(<TvcHost symbol="MU" />);
    expect(await screen.findByTestId('tvc-fault-MU')).toBeTruthy();
    rerender(<TvcHost symbol="AMD" />);
    expect(await screen.findByTestId('tvc-chart-AMD')).toBeTruthy();
    expect(screen.queryByTestId('tvc-fault-AMD')).toBeNull();
  });
});

describe('lazy + Suspense fallback', () => {
  it('source: lazyWithReload(() => import(\'./TvcChart\')); NEGATIVE: no raw lazy(, no static import of ./TvcChart', async () => {
    const t = noComments(await readSource('src/components/TvcMount.tsx'));
    expect(t).toMatch(/lazyWithReload\(\s*\(\)\s*=>\s*import\(\s*'\.\/TvcChart'\s*\)\s*\)/);
    expect(t).not.toMatch(/(^|[^A-Za-z])lazy\(/);
    expect(t).not.toMatch(/import\s+[^;]*from\s+'\.\/TvcChart'/);
    expect(t).not.toMatch(/useGgwList\b|loadGgwList/);
  });
  it('the fallback already carries the loading words + ⇄ House', async () => {
    const t = noComments(await readSource('src/components/TvcMount.tsx'));
    const fb = t.slice(t.indexOf('fallback='), t.indexOf('<TvcChart '));
    expect(fb).toMatch(/TVC_WORDS\.loading/);
    expect(fb).toMatch(/HouseBtn/);
  });
});

describe('CSS — styled before the chunk arrives [C6a]', () => {
  it('TvcMount statically imports ../styles/tvcMount.css; the sheet holds the chip / container / host rules', async () => {
    const t = await readSource('src/components/TvcMount.tsx');
    expect(t).toMatch(/^import '\.\.\/styles\/tvcMount\.css';$/m);
    const css = (await readSource('src/styles/tvcMount.css')).replace(/\/\*[\s\S]*?\*\//g, '');
    const flip = css.match(/\.tvc-flip\s*\{([^}]*)\}/)![1];
    expect(flip).toMatch(/position:\s*absolute/);
    expect(css).not.toMatch(/z-index/);
    expect(css).toMatch(/\.ggw-charts:has\(>\s*\.tvc-flip\)\s*\{\s*position:\s*relative;?\s*\}/);
    const host = css.match(/\.tvc-host\s*\{([^}]*)\}/)![1];
    expect(host).toMatch(/min-width:\s*0/);
    expect(host).toMatch(/max-width:\s*100%/);
    expect(css).toMatch(/\.tvc-fault/);
    expect(css).toMatch(/@media \(hover: hover\)/);
  });
  it('NEGATIVE: no "bounc", no tradingview.com, no email literal in the mount', async () => {
    const t = await readSource('src/components/TvcMount.tsx');
    const css = await readSource('src/styles/tvcMount.css');
    for (const s of [t, css]) {
      expect(s.toLowerCase()).not.toContain('bounc');
      expect(s).not.toMatch(/tradingview\.com|\/tv\/udf/);
      expect(s).not.toMatch(/@[a-z0-9-]+\.[a-z]{2,}/i);
    }
  });
});
