/* ShortTermCrossTab — the SERVED payload through the real component (spec st_cross rev 2 §4 WP-1/WP-4, 2026-12-30).
 *
 * Reads the answers the backend pins (backend/tests/fixtures/short_term_cross_served_2026_12_30.json: rows computed by the engine
 * on synthetic bars). This file pins that the backend's keys are the keys the component reads. No skip: a missing file FAILS.
 * STC_REAL_PAYLOAD=<path to one dumped answer> runs the shape checks on a real one. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ShortTermCrossTab from './ShortTermCrossTab';
import { STC_DROP_WORD, STC_TEST_WORD, STC_TOGGLES, stcFilter, stcPayload, STC_NO_FILTERS } from '../lib/shortTermCross';

type P = Record<string, any>;
const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
const REAL: string = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env?.STC_REAL_PAYLOAD || '';

async function answers(): Promise<Record<string, P>> {
  const [fs, path, url] = await Promise.all([import(/* @vite-ignore */ NODE.fs), import(/* @vite-ignore */ NODE.path), import(/* @vite-ignore */ NODE.url)]);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  const file = path.resolve(here, '../../../backend/tests/fixtures/short_term_cross_served_2026_12_30.json');
  const pinned = JSON.parse(fs.readFileSync(file, 'utf8'));
  return REAL ? { ...pinned, real: JSON.parse(fs.readFileSync(path.resolve(REAL), 'utf8')) } : pinned;
}
async function mount(body: P) {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=short_term_cross']}><ShortTermCrossTab /></MemoryRouter>);
  await act(async () => { for (let i = 0; i < 8; i += 1) await Promise.resolve(); });
  return { r, board: r.container.querySelector('.stc-board') as HTMLElement };
}
const drawn = (el: HTMLElement) => [...el.querySelectorAll('tbody tr')].map((x) => x.getAttribute('data-testid')!.slice('stc-row-'.length));
const col = (el: HTMLElement, s: string, c: string) => el.querySelector(`[data-testid="stc-row-${s}"] [data-col="${c}"]`)!.textContent;

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('every served answer', () => {
  it('draws its own state', async () => {
    const all = await answers();
    expect(Object.keys(all).slice(0, 5)).toEqual(['ready', 'ready_with_cuts', 'building', 'error', 'off']);
    for (const p of Object.values(all)) {
      const { r, board } = await mount(p);
      expect(board.dataset.state).toBe(p.status);
      expect(board.textContent).not.toMatch(/NaN|undefined|null|\[object/);
      if (p.status !== 'off') expect(r.getByTestId('stc-banner').textContent).toBe(p.banner);
      if (p.status === 'ready') expect(drawn(board)).toEqual(p.rows.map((x: P) => x.symbol));
      cleanup();
    }
  });
  it('carries every key the page reads', async () => {
    for (const p of Object.values(await answers()).filter((x) => x.status === 'ready')) {
      for (const k of ['banner', 'as_of', 'expected_as_of', 'params', 'counts', 'measured', 'rows']) expect(p).toHaveProperty(k);
      for (const k of ['fast', 'slow', 'slow_alt', 'k', 'rs_sessions', 'window']) expect(typeof p.params[k]).toBe('number');
      expect(Object.keys(STC_DROP_WORD).sort()).toEqual(Object.keys(p.counts.dropped).sort());
      for (const row of p.rows) {
        for (const k of ['symbol', 'name', 'industry', 'close', 'adv50', 'adr20', 'crosses', 'at_cross', 'pullback', 'aggressive']) expect(row).toHaveProperty(k);
        for (const k of ['pair', 'both_rising', 'all_rising', 'spread_pct', 'spread_back_pct', 'spread_state', 'macd_line', 'macd_state', 'vs_qqq', 'vs_industry']) expect(row.at_cross).toHaveProperty(k);
        expect(Object.keys(row.at_cross.slope)).toEqual(['9', '21', '30', '50']);
        expect(['narrowing', 'widening', 'same', 'unknown']).toContain(row.at_cross.spread_state);
        expect(['above', 'not_above', 'unknown']).toContain(row.at_cross.macd_state);
        expect(['signal', 'none_yet', 'cross_lost', 'unknown']).toContain(row.pullback.state);
        for (const f of row.pullback.failing) expect(STC_TEST_WORD).toHaveProperty(f);
      }
    }
  });
});

describe('the pinned list', () => {
  it('its cells', async () => {
    const { ready } = await answers();
    const { board } = await mount(ready);
    expect(col(board, 'ZZTA', 'x930')).toBe('12-281 session ago');
    expect(col(board, 'ZZTA', 'slope')).toBe('+0.30steep: cut-off not set');
    expect(col(board, 'ZZTA', 'spread')).toBe('0.76%shrinking, was 1.88%');
    expect(col(board, 'ZZTB', 'x930')).toBe('none recent');
    expect(col(board, 'ZZTB', 'vs_qqq')).toBe('unknown');
    expect(col(board, 'ZZTB', 'pullback')).toBe('unknown');
    expect(col(board, 'ZZTC', 'industry')).toBe('no industry');
    expect(col(board, 'ZZTC', 'vs_industry')).toBe('unknown');
    expect(col(board, 'ZZTD', 'pullback')).toBe('12-281 session ago');
  });
  it('NEGATIVE each filter passes only what the server says, and an unknown never', async () => {
    const { ready } = await answers();
    const p = stcPayload(ready);
    if (!p || p.status === 'off') throw new Error('not read');
    const pass = Object.fromEntries(STC_TOGGLES.map((t) => [t.key, stcFilter(p.rows, { ...STC_NO_FILTERS, on: new Set([t.key]) }).map((x) => x.symbol)]));
    const by = (f: (r: P) => boolean) => ready.rows.filter(f).map((r: P) => r.symbol);
    expect(pass).toEqual({
      rising: by((r) => r.at_cross.both_rising), macd: ['ZZTA', 'ZZTC', 'ZZTD'], qqq: ['ZZTE', 'ZZTA', 'ZZTC'], industry: ['ZZTE', 'ZZTA', 'ZZTD'],
      pullback: ['ZZTD'], shrinking: by((r) => r.at_cross.spread_state === 'narrowing'), all_rising: ['ZZTA', 'ZZTC', 'ZZTD'],
    });
  });
  it('with cut points it says steep or not', async () => {
    const { ready_with_cuts: p } = await answers();
    const { board, r } = await mount(p);
    expect(col(board, 'ZZTA', 'slope')).toBe('+0.30steep');
    expect(col(board, 'ZZTE', 'slope')).toBe('+0.17not steep');
    fireEvent.click(r.getByText('Healthy pullback', { selector: '[aria-pressed]' }));
    expect(drawn(board)).toEqual(['ZZTD']);
  });
});
