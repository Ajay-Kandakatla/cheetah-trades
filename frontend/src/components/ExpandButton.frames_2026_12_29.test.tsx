/* ⤢ opens on the frame the card is drawn on, on the three boards whose served links carry no `tf` (2026-12-29, spec
 * shared-expand rev 2 §3.2, wave 3): Supply / Demand, Session, EMA Frames. The REAL boards and the REAL PatternChart.
 * NEGATIVES: a board that hands no frame over, and a link without one → Daily, the documented default; the served link and
 * TV ↗ are untouched. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { type ReactElement } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CurrentUser } from '../hooks/useUser';
import { publishCachedUser } from '../hooks/userCache';
import { closeExpandView, useExpandOpen } from '../lib/expandView';
import type { CmTile } from '../lib/chartMaps';
import EmaFramesBoard from './EmaFramesBoard';
import { PatternChart } from './PatternChart';
import SessionBoard from './SessionBoard';
import { SupportLevels } from './SupportLevels';

const bars = Array.from({ length: 28 }, (_, i) => ({ t: `2026-11-${String(i + 1).padStart(2, '0')}`, o: 10, h: 10.4, l: 9.8, c: 10 + i * 0.01, v: 1000 }));
const HREF = '/sepa/IONQ?tab=supply';
const tile = (href = HREF): CmTile => ({ symbol: 'IONQ', name: 'IonQ Inc', href, bars, bands: [], lines: [], markers: [], stats: [], why: '' });

let sessionTf: string;
const answers = (url: string): unknown => {
  if (url.includes('/chart-maps/support')) {
    return { symbol: 'IONQ', name: 'IonQ Inc', window: '1d', window_label: '1 day', windows: [{ key: '1d', label: '1 day', bars: 1 }], recent_bars: 21,
      last_price: 10, bars_used: 28, short_history: null, tile: tile(), supports: [], overhead: [], standing_in: null, levels_capped: false, note: '', disclaimer: '' };
  }
  if (url.includes('/supply-demand/session-board')) {
    return { rows: [{ symbol: 'IONQ', name: 'IonQ', sources: ['deep'], last_price: 10, band: null, at_band: false, mood: null, orb: null, orb_state: 'none',
      fair_value_gaps: [], session_gaps: [], smc: null, signal: null, bias: 'bullish', session_score: 1, session: '2026-12-29', tf: sessionTf, bars: 28,
      unavailable: [], tile: tile() }], count: 1, unreadable: 0, tf: sessionTf, session: '2026-12-29', live: true, disclaimer: '' };
  }
  if (url.includes('/signal-lab/watchlist')) return { symbols: ['IONQ'], held: [], watch_n: 1 };
  if (url.includes('/chart-maps/ema-frames')) {
    return { symbol: 'IONQ', frame: /frame=(\w+)/.exec(url)![1], tile: tile(), periods: 28, completed_periods: 28, forming: null, curve_reason: null, error: null };
  }
  return {};
};
const flush = () => act(async () => { for (let i = 0; i < 6; i += 1) await new Promise((r) => setTimeout(r, 0)); });
const at = async (el: ReactElement) => { const r = render(<MemoryRouter initialEntries={['/chart-maps']}>{el}</MemoryRouter>); await flush(); return r; };
const press = () => {
  const open = renderHook(() => useExpandOpen());
  fireEvent.click(screen.getByTestId('expand-btn-IONQ'));
  const got = open.result.current!;
  act(() => closeExpandView());
  return { symbol: got.symbol, tf: got.tf, note: got.note };
};
const noop = () => undefined;

beforeEach(() => {
  sessionTf = '15m';
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { get length() { return m.size; }, clear: () => m.clear(), getItem: (k: string) => m.get(k) ?? null,
    key: (i: number) => Array.from(m.keys())[i] ?? null, removeItem: (k: string) => { m.delete(k); }, setItem: (k: string, v: string) => { m.set(k, String(v)); } });
  vi.stubGlobal('fetch', vi.fn(async (u: unknown) => ({ ok: true, status: 200, json: async () => answers(String(u)) })));
  closeExpandView();
  publishCachedUser({ is_primary_admin: true } as unknown as CurrentUser);
});
afterEach(() => { cleanup(); act(() => { closeExpandView(); publishCachedUser(null); }); vi.unstubAllGlobals(); });

describe('Supply / Demand', () => {
  it.each([['15m', '15m'], ['5m_today', '5m'], ['1min', '1m']])('a %s chart → the %s view', async (tf, want) => {
    await at(<SupportLevels symbol="IONQ" window="1d" tf={tf} onSymbol={noop} onWindow={noop} />);
    expect(press()).toEqual({ symbol: 'IONQ', tf: want, note: null });
  });
  it('NEGATIVE: no frame, or a junk one, is drawn as daily → Daily', async () => {
    for (const tf of [undefined, 'junk']) {
      const r = await at(<SupportLevels symbol="IONQ" window="3m" tf={tf} onSymbol={noop} onWindow={noop} />);
      expect(press()).toEqual({ symbol: 'IONQ', tf: '1D', note: null });
      r.unmount();
    }
  });
});

describe('Session', () => {
  it('a 15-minute card → the 15-minute view', async () => {
    await at(<SessionBoard />);
    expect(press()).toEqual({ symbol: 'IONQ', tf: '15m', note: null });
  });
  it('the frame of the card that is drawn counts, not the picker; an hour has no stored frame here, and it says so', async () => {
    sessionTf = '60m';
    await at(<SessionBoard />);
    expect(press()).toEqual({ symbol: 'IONQ', tf: '1D', note: 'Opened on Daily: this view has no 60-minute frame.' });
  });
});

describe('EMA Frames (weekly / monthly only)', () => {
  it('neither frame exists in the view: Daily, and it says which one is missing instead of switching in silence', async () => {
    await at(<EmaFramesBoard />);
    expect(press()).toEqual({ symbol: 'IONQ', tf: '1D', note: 'Opened on Daily: this view has no weekly frame.' });
    fireEvent.click(screen.getAllByRole('tab')[1]);
    await flush();
    expect(press()).toEqual({ symbol: 'IONQ', tf: '1D', note: 'Opened on Daily: this view has no monthly frame.' });
  });
});

describe('PatternChart expandTf', () => {
  it('wins over the link; a 15-minute frame opens the 15-minute view', async () => {
    await at(<PatternChart tile={tile('/sepa/IONQ?tf=5m')} expandTf="15m" />);
    expect(press().tf).toBe('15m');
  });
  it('NEGATIVE: none given → the link\'s frame; none there either → Daily, no sentence', async () => {
    const r = await at(<PatternChart tile={tile('/sepa/IONQ?tf=5m')} expandTf={null} />);
    expect(press().tf).toBe('5m');
    r.unmount();
    await at(<PatternChart tile={tile()} />);
    expect(press()).toEqual({ symbol: 'IONQ', tf: '1D', note: null });
  });
  it('NEGATIVE: the card itself and TV ↗ do not change', async () => {
    const html = async (el: ReactElement) => { const r = await at(el); const h = r.container.innerHTML; r.unmount(); return h.replace(/:r[0-9a-z]+:/g, ''); };
    expect(await html(<PatternChart tile={tile()} expandTf="15m" />)).toBe(await html(<PatternChart tile={tile()} />));
    const open = vi.fn();
    vi.stubGlobal('open', open);
    await at(<PatternChart tile={tile()} expandTf="15m" />);
    fireEvent.click(screen.getByTestId('tv-link-IONQ'));
    expect(String(open.mock.calls[0][0])).not.toContain('interval=');
  });
});
