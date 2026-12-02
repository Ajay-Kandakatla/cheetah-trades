/* 📊 The 🚩 / 🧪 card surfaces stay untouched by the Watch volume profile (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view" — the 👀 Watch only (HIS CALL #10 for the cards).
 * NEGATIVES: a 🚩 card ⤢ (the REAL GgCardView over a routed fetch stub) whose payload carries a forged `vprofile`, and a
 * card-grid `Tile` (the GgCardGrid mount: `stack`, GGC_STRETCH_ORDER) fed a row that carries a forged `vprofile`, draw NO
 * `ggw-vp` — no provider. Control: the SAME Tile row inside the Watch board's provider DOES draw it (the forge is real). */
import { cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import watchFixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import board23 from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import { GGC_STRETCH_ORDER } from '../lib/gajjalaCardView';
import { parseGgw, type GgwRow } from '../lib/gajjalaWatch';
import { parseGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';
import type { GgTile } from '../lib/gajjala';
import { GgwVpCtx } from '../hooks/useGgwVProfile';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { GgCardView } from './GgCardView';
import { Tile } from './GajjalaWatchTile';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
/** A served-shaped block over a symbol's 5-min candle range (POC inside the candles). */
function forged(lo: number, hi: number): any {
  const n = 10;
  const step = (hi - lo) / n;
  const rows = Array.from({ length: n }, (_, i) => [lo + i * step, i < n - 1 ? lo + (i + 1) * step : hi, 100 + i * 10, 90]);
  return {
    rows, poc_i: 9, val_i: 6, vah_i: 9, poc: lo + 9.5 * step, val: lo + 6.5 * step, vah: lo + 9.5 * step, lo, hi,
    buy: 1, sell: 1, bars: 10, from_et: null, to_et: null, prev_session: null, prev_missing: false, px_dp: 2,
    method: 'bar_direction_1m', title: 'FORGED', row_text: null, poc_text: null, off_text: null,
  };
}
const rangeOf = (bars: any[]) => [Math.min(...bars.map((b) => b.l)), Math.max(...bars.map((b) => b.h))] as const;

/* the 🚩 card ⤢ payload: the 2026-11-15 Watch fixture's frames relabelled 15m / 5m / 1m (the GgCardView tests' way) */
const START = Date.UTC(2026, 10, 13, 9, 0, 0) / 1000;
const SRC_TF: Record<string, string> = { '15m': '3m', '5m': '5m', '1m': '1m' };
const SRC_MIN: Record<string, number> = { '15m': 3, '5m': 5, '1m': 1 };
function frame(sym: string, tf: string) {
  const f = clone((watchFixture as any).rows[0].frames.find((x: any) => x.tf === SRC_TF[tf]));
  f.tf = tf;
  f.tile.symbol = sym;
  f.tile.href = '';
  f.axis.start_epoch = START;
  f.axis.frame_min = SRC_MIN[tf];
  f.ema_tail = null;
  return f;
}
function payload(sym: string) {
  const frames = GGC_STRETCH_ORDER.map((tf) => frame(sym, tf));
  const [lo, hi] = rangeOf(frames.find((f: any) => f.tf === '5m').tile.bars);
  return {
    state: 'ok', symbol: sym, session: '2026-11-13', is_today: true, in_window: true, as_of_et: '10:30', stale: false,
    text: null, frames, vprofile: forged(lo, hi),
  };
}
const card = (sym: string): GgTile =>
  ({ symbol: sym, name: null, href: `/sepa/${sym}?tab=supply&tf=5m_today`, bars: [], lines: [], bands: [], stats: [],
     why: '', tf: '5m', gajjala: { plan_text: 'served plan' }, markers: [] } as unknown as GgTile);

/* the card-grid Tile row: the real 11-23 Watch row ZONE, carrying a forged (valid) block */
function forgedRow(): { row: GgwRow; prof: GgwVProfile } {
  const p = parseGgw(clone(board23)) as any;
  const row: GgwRow = p.rows.find((r: GgwRow) => r.symbol === 'ZONE');
  const [lo, hi] = rangeOf(row.frames.find((f) => f.tf === '5m')!.tile.bars as any[]);
  const prof = parseGgwVProfile(forged(lo, hi))!;
  expect(prof).not.toBeNull();
  return { row: { ...row, vprofile: prof }, prof };
}
const gridTile = (row: GgwRow) => (
  <Tile row={row} phone={false} fit={false} removeLabel={null} focused={false} busy={false} stack
        order={GGC_STRETCH_ORDER} />
);

beforeEach(() => {
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const sym = decodeURIComponent(String(url).split('/').pop() || '');
    return { ok: true, status: 200, json: async () => payload(sym) };
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.body.style.overflow = ''; });

describe('📊 the 🚩 / 🧪 card surfaces are unchanged', () => {
  it('NEGATIVE a 🚩 card ⤢ (GgCardView) with a forged vprofile in its payload draws NO ggw-vp', async () => {
    render(
      <MemoryRouter>
        <GgCardView card={card('PFAI')} at="PFAI" variant="gajjala" boardSeq={1} onClose={() => {}} onStep={null} />
      </MemoryRouter>,
    );
    await waitFor(() => expect(document.querySelectorAll('.ggw-stretch .ggw-frame svg').length).toBeGreaterThan(0));
    expect(document.querySelectorAll('[data-testid="ggw-vp"]')).toHaveLength(0);
    expect(document.querySelector('[data-testid$="-vprofile"]')).toBeNull();
  });
  it('NEGATIVE a card-grid Tile fed a row carrying a forged vprofile draws NO ggw-vp (no provider)', () => {
    const { row } = forgedRow();
    const { container } = render(<MemoryRouter>{gridTile(row)}</MemoryRouter>);
    expect(container.querySelectorAll('.ggw-frame svg').length).toBeGreaterThan(0);
    expect(container.querySelectorAll('[data-testid="ggw-vp"]')).toHaveLength(0);
  });
  it('control: the SAME Tile row inside the Watch provider (on) draws it; off → nothing', () => {
    const { row, prof } = forgedRow();
    const on = render(
      <MemoryRouter><GgwVpCtx.Provider value={{ on: true, by: { ZONE: prof } }}>{gridTile(row)}</GgwVpCtx.Provider></MemoryRouter>,
    );
    expect(on.container.querySelectorAll('[data-testid="ggw-vp"]').length).toBeGreaterThan(0);
    cleanup();
    const off = render(
      <MemoryRouter><GgwVpCtx.Provider value={{ on: false, by: { ZONE: prof } }}>{gridTile(row)}</GgwVpCtx.Provider></MemoryRouter>,
    );
    expect(off.container.querySelectorAll('[data-testid="ggw-vp"]')).toHaveLength(0);
  });
});
