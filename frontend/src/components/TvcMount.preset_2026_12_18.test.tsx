/* 🏆 TvcHost with a LOCKED preset (2026-12-18, spec big winners rev 1 §3.7, WP-3 fe-chart).
 * `./TvcChart` is mocked (a stub that records its props) — the TvcMount.test.tsx way. TvcHost forwards `preset`; far from
 * the window nothing mounts; with a preset the fault box has no House button and onHouse falls nothing back.
 * NEGATIVES: without a preset the fault box still has it and onHouse still falls the card back. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { TvcBoundary, TvcHost } from './TvcMount';
import { resetTvcStoreForTests, useTvcCardHouse } from '../lib/tvcStore';
import { TVC_WORDS } from '../lib/tvcBars';
import { TVC_PRESET_DAILY_INDS, type TvcPreset } from '../lib/tvcPreset';

const chart = vi.hoisted(() => ({ props: [] as any[], throwFor: new Set<string>() }));
vi.mock('./TvcChart', () => ({
  default: (p: any) => {
    chart.props.push(p);
    if (chart.throwFor.has(p.symbol)) throw new Error('boom');
    return <div data-testid={`tvc-chart-${p.symbol}`}>{p.symbol}</div>;
  },
}));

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

const PRESET: TvcPreset = {
  tf: '1D', inds: TVC_PRESET_DAILY_INDS, marks: [{ date: '2026-01-02', text: 'S2', tone: 's2' }], viewFrom: '2025-10-01', poll: false,
};

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  resetTvcStoreForTests();
  chart.props.length = 0; chart.throwFor.clear(); IO.all = [];
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); });

describe('TvcHost — preset', () => {
  it('forwards the preset to the chart untouched', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" preset={PRESET} />);
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).preset).toBe(PRESET);
  });

  it('NEGATIVE: no preset prop → the chart gets undefined (today)', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" />);
    await screen.findByTestId('tvc-chart-MU');
    expect(chart.props.at(-1).preset).toBeUndefined();
  });

  it('NEGATIVE: far from the window nothing mounts, even with a preset; near → mounted', async () => {
    vi.stubGlobal('IntersectionObserver', IO);
    render(<TvcHost symbol="MU" preset={PRESET} />);
    const host = screen.getByTestId('tvc-host-MU');
    IO.fire(host, false);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
    expect(chart.props).toHaveLength(0);
    IO.fire(host, true);
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
    IO.fire(host, false);
    expect(screen.queryByTestId('tvc-chart-MU')).toBeNull();
  });

  it('with a preset: onHouse handed to the chart falls nothing back', async () => {
    vi.stubGlobal('IntersectionObserver', undefined);
    render(<TvcHost symbol="MU" preset={PRESET} />);
    await screen.findByTestId('tvc-chart-MU');
    act(() => chart.props.at(-1).onHouse());
    expect(renderHook(() => useTvcCardHouse('MU')).result.current.house).toBe(false);
  });

  it('with a preset: the fault box shows the words + ↻ only — no House button; ↻ mounts again', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.stubGlobal('IntersectionObserver', undefined);
    chart.throwFor.add('MU');
    render(<TvcHost symbol="MU" preset={PRESET} />);
    const f = await screen.findByTestId('tvc-fault-MU');
    expect(f.textContent).toContain(TVC_WORDS.fault);
    expect(screen.queryByTestId('tvc-house-MU')).toBeNull();
    chart.throwFor.clear();
    fireEvent.click(screen.getByTestId('tvc-retry-MU'));
    expect(await screen.findByTestId('tvc-chart-MU')).toBeTruthy();
  });

  it('NEGATIVE: without a preset the fault box still has the House button and it falls the card back', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.stubGlobal('IntersectionObserver', undefined);
    chart.throwFor.add('MU');
    render(<TvcHost symbol="MU" />);
    await screen.findByTestId('tvc-fault-MU');
    fireEvent.click(screen.getByTestId('tvc-house-MU'));
    expect(renderHook(() => useTvcCardHouse('MU')).result.current.house).toBe(true);
  });

  it('NEGATIVE: TvcBoundary with noHouse absent renders the House button (today)', () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const Kid = () => { throw new Error('x'); };
    render(<TvcBoundary symbol="AMD" onHouse={() => {}}><Kid /></TvcBoundary>);
    expect(screen.getByTestId('tvc-house-AMD')).toBeTruthy();
    cleanup();
    render(<TvcBoundary symbol="AMD" onHouse={() => {}} noHouse><Kid /></TvcBoundary>);
    expect(screen.queryByTestId('tvc-house-AMD')).toBeNull();
    expect(screen.getByTestId('tvc-retry-AMD')).toBeTruthy();
  });
});
