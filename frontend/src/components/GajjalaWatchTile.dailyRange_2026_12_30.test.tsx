/* ATR9 / ADR9 on the Watch tile (2026-12-30, spec atr9-adr9 §3.6, WP-2). Synthetic bars only.
 *
 * The "no block" snapshots were written against GajjalaWatchTile.tsx BEFORE this change: a row without a served
 * `daily_range` draws the DOM it drew before. Do not regenerate them for this feature. */
import { act, cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgwStretch, Tile } from './GajjalaWatchTile';
import { parseFrame, type GgwFrame, type GgwRow } from '../lib/gajjalaWatch';
import { TvcScopeContext } from '../lib/tvcStore';
import { tvcPickForTests } from '../test/tvcPick';
import { DR_NO_RANGE, drFace, drOk, drText } from '../test/drFace';
import golden from '../test/fixtures/daily_range.json';
import { parseDailyRange } from '../lib/dailyRange';
import { parseGgw } from '../lib/gajjalaWatch';
import { ggcRow, parseGgc, type GgcPayload } from '../lib/gajjalaCardView';
import { dailyRangeStore } from '../hooks/useDailyRange';

vi.mock('./TvcChart', async () => {
  const { DailyRangeReadout } = await import('./DailyRange');
  return { default: (p: any) => <div data-testid={`tvc-chart-${p.symbol}`}><DailyRangeReadout /></div> };
});

const two = (n: number) => String(n).padStart(2, '0');
const DAY = '2026-12-17';
const MIN: Record<string, number> = { '1m': 1, '5m': 5, '15m': 15 };
const START = Date.UTC(2026, 11, 17, 9) / 1000;   // 04:00 ET
/** Bars from 09:15 to 10:00 ET, stamped at their END: high 13.10 and low 12.60 in regular hours, 14.00 / 12.00 before. */
function rawFrame(tf: string): any {
  const m = MIN[tf];
  const ends: number[] = [];
  for (let e = 9 * 60 + 15; e <= 10 * 60; e += m) ends.push(e);
  const bars = ends.map((e) => {
    const pre = e <= 9 * 60 + 30;
    return { t: `${DAY} ${two(Math.floor(e / 60))}:${two(e % 60)}`, o: 12.8, h: pre ? 14 : e === 600 ? 13.1 : 13, l: pre ? 12 : e === 600 ? 12.6 : 12.7, c: 12.9, v: 100 };
  });
  return {
    tf, label: `${m}-min`,
    tile: { symbol: 'AAA', name: null, href: '', bars, bands: [], lines: [], markers: [], curves: [], stats: [], why: '' },
    axis: { slots: 960 / m, x: ends.map((e) => (e - 240) / m - 1), shade: [], ticks: [{ slot: 0, label: '4a' }], start_epoch: START, frame_min: m, from_et: '04:00' },
  };
}
const frames = (): GgwFrame[] => ['1m', '5m', '15m'].map((tf) => parseFrame(rawFrame(tf), 'AAA')!);
const rowOf = (x: Partial<GgwRow> = {}): GgwRow => (
  { symbol: 'AAA', state: 'ok', text: null, from_session: null, as_of_et: '10:00', stale: false, frames: frames(), rang: [], ...x });

function mem(seed: Record<string, string> = {}) {
  const m = new Map(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => [...m.keys()][i] ?? null,
    get length() { return m.size; },
  };
}
beforeEach(() => { vi.stubGlobal('localStorage', mem()); dailyRangeStore.resetForTests(); tvcPickForTests('house'); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); document.body.style.overflow = ''; });

const TV = { on: true, watch: true, owner: false };
const page = (ui: JSX.Element) => <MemoryRouter><TvcScopeContext.Provider value={TV}>{ui}</TvcScopeContext.Provider></MemoryRouter>;
type TP = Partial<Parameters<typeof Tile>[0]>;
const board = (r: GgwRow, p: TP = {}) => (
  <Tile row={r} phone={false} fit={false} removeLabel="Remove" focused={false} busy={false} foot={<i data-testid="foot" />} {...p} />);
const wide = (r: GgwRow, p: any = {}) => <GgwStretch row={r} phone={false} removeLabel={null} onClose={() => {}} onStep={null} {...p} />;
/** The TV chart is a lazy chunk: a cold run takes longer than any number of ticks. */
const drawn = async () => { await screen.findByTestId('tvc-chart-AAA', {}, { timeout: 15000 }); await settle(); };
const settle = () => act(async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); });

describe('no served block: the DOM of before', () => {
  it('House, on the board, stacked, with one frame, and with no frame at all', () => {
    expect(render(page(board(rowOf()))).container.innerHTML).toMatchSnapshot('board');
    cleanup();
    expect(render(page(board(rowOf(), { stack: true, frames: ['5m'] }))).container.innerHTML).toMatchSnapshot('stack');
    cleanup();
    expect(render(page(board(rowOf(), { one: true, frames: ['5m'], compact: true }))).container.innerHTML).toMatchSnapshot('one');
    cleanup();
    expect(render(page(board(rowOf({ state: 'pending', text: 'reading', frames: [] })))).container.innerHTML).toMatchSnapshot('pending');
  });

  it('House, the expanded view', () => {
    render(page(wide(rowOf())));
    expect(document.querySelector('.ggw-stretch')!.innerHTML).toMatchSnapshot('stretch');
  });

  it('TV, on the board and expanded', async () => {
    tvcPickForTests('tv');
    const r = render(page(board(rowOf())));
    await drawn();
    expect(r.container.innerHTML).toMatchSnapshot('tv board');
    cleanup();
    render(page(wide(rowOf())));
    await drawn();
    expect(document.querySelector('.ggw-stretch')!.innerHTML).toMatchSnapshot('tv stretch');
  });
});

const G = golden as unknown as Record<string, unknown>;
const blockOf = (k: string) => parseDailyRange(G[k])!;
const TEXT = drOk('to 10:00 ET');
const rowText = () => drText(screen.getByTestId('daily-range-row-AAA'));

describe('a served block', () => {
  it('House: one line under the charts, above the foot, the same on every frame, board and expanded', () => {
    for (const fr of [undefined, ['1m'], ['5m'], ['15m']]) {
      for (const ui of [board, wide]) {
        render(page(ui(rowOf({ daily_range: blockOf('ok') }), { frames: fr })));
        expect(rowText(), `${fr}`).toBe(TEXT);
        cleanup();
      }
    }
    render(page(board(rowOf({ daily_range: blockOf('ok') }))));
    const el = screen.getByTestId('daily-range-row-AAA');
    expect(el.previousElementSibling!.classList.contains('ggw-charts')).toBe(true);
    expect(el.nextElementSibling).toBe(screen.getByTestId('foot'));
  });

  it('TV: the same words in the chart\'s readout, no House line, board and expanded', async () => {
    tvcPickForTests('tv');
    for (const ui of [board, wide]) {
      render(page(ui(rowOf({ daily_range: blockOf('ok') }))));
      await drawn();
      expect(drText(screen.getByTestId('daily-range-readout'))).toBe(TEXT);
      expect(screen.queryByTestId('daily-range-row-AAA')).toBeNull();
      cleanup();
    }
  });

  it('the rest of the tile is the tile of before', () => {
    const plain = render(page(board(rowOf()))).container.innerHTML;
    cleanup();
    const { container } = render(page(board(rowOf({ daily_range: blockOf('ok') }))));
    screen.getByTestId('daily-range-row-AAA').remove();
    expect(container.innerHTML).toBe(plain);
  });

  it('a live 1-minute bar moves the ratios and the clock, never ATR9 or ADR9', () => {
    const live = { last_epoch: 1, by: { '1m': [{ bucket: 360, o: 12.9, h: 14.1, l: 12.6, c: 14, v: 1, as_of: START + 21601 }] } };
    render(page(board(rowOf({ daily_range: blockOf('ok') }), { live, frames: ['15m'] })));
    expect(rowText()).toBe(drOk('to 10:01 ET', 'today DTR/ATR9 2.20× · range/ADR9 2.33×'));
  });

  it('store down and a broken scale: one amber line; NEGATIVE: with the switch off, nothing', () => {
    for (const k of ['store_down', 'scale_changed', 'split_unproven']) {
      render(page(board(rowOf({ daily_range: blockOf(k) }))));
      const el = screen.getByTestId('daily-range-row-AAA');
      expect(drFace(el), k).toHaveLength(1);
      expect(el.querySelector('.dr-part')!.className).toContain('dr-warn');
      expect(el.textContent).toMatch(/^No ATR9\/ADR9: /);
      expect(el.textContent).not.toMatch(/ATR9 \$|ADR9 \$/);
      act(() => dailyRangeStore.toggle());
      expect(screen.queryByTestId('daily-range-row-AAA')).toBeNull();
      act(() => dailyRangeStore.toggle());
      cleanup();
    }
  });

  it('NEGATIVE: nine 1-minute bars and no block print nothing', () => {
    const f = parseFrame(rawFrame('1m'), 'AAA')!;
    const nine = { ...f, tile: { ...f.tile, bars: f.tile.bars.slice(-9) }, axis: { ...f.axis!, x: f.axis!.x.slice(-9) } };
    const { container } = render(page(board(rowOf({ frames: [nine] }))));
    expect(container.innerHTML).not.toMatch(/daily-range|ATR9|ADR9/);
  });

  it('NEGATIVE: before 09:31 there is no range, and it says so', () => {
    const f = parseFrame(rawFrame('5m'), 'AAA')!;
    const early = { ...f, tile: { ...f.tile, bars: f.tile.bars.slice(0, 4) }, axis: { ...f.axis!, x: f.axis!.x.slice(0, 4) } };
    render(page(board(rowOf({ frames: [early], daily_range: blockOf('ok') }))));
    expect(rowText()).toBe(DR_NO_RANGE);
  });
});

describe('the parsers', () => {
  const watch = (x: any) => (parseGgw({ state: 'ok', rows: [{ symbol: 'AAA', state: 'ok', frames: [], ...x }] }) as any).rows[0];
  const card = (x: any) => parseGgc({ state: 'ok', symbol: 'AAA', frames: [], ...x }) as GgcPayload;
  it('the Watch row and the card row carry the block only when it is served', () => {
    expect(watch({ daily_range: G.ok }).daily_range).toEqual(G.ok);
    expect(ggcRow({ symbol: 'AAA' } as any, card({ daily_range: G.ok })).daily_range).toEqual(G.ok);
    for (const r of [watch({}), card({}), ggcRow({ symbol: 'AAA' } as any, card({}))]) expect('daily_range' in r).toBe(false);
    expect(watch({ daily_range: 'x' }).daily_range).toBeNull();
    expect(ggcRow({ symbol: 'AAA' } as any, card({ daily_range: {} })).daily_range).toBeNull();
  });
});
