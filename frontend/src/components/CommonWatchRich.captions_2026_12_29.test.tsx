/* The two lines under the 5-min chart (Ajay's Watch List acceptance checks, 2026-12-29): what the chart is drawn from, and what
 * the volume profile is. The REAL chart, so "drawn" is the layer on screen. Bars are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
import { CommonWatchRich, type CwRichProps } from './CommonWatchRich';
import richSrc from './CommonWatchRich.tsx?raw';
import { CW_RICH_SOURCE, CW_RICH_VP_NOTE, CW_RICH_WORDS, cwRichSource, cwRichVpDrawn } from '../lib/cwRich';
import libSrc from '../lib/cwRich.ts?raw';
import { resetCwWatchTiles } from '../lib/cwWatchTiles';
import { emaOverlayStore } from '../lib/emaOverlay';
import { resetGgwList } from '../lib/ggWatchList';
import { GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';

const bars = (n: number) => Array.from({ length: n }, (_, i) => ({ t: `2026-12-29 10:0${i}`, o: 10, h: 11, l: 9, c: 10, v: 5 }));
const frame = (tf: string, n: number, more: Any = {}) => ({
  tf, label: `${tf} words`, tile: { symbol: 'AAAA', bars: bars(n), bands: [], lines: [], curves: [], markers: [] }, ...more,
});
const PROFILE = {
  rows: [[9, 10, 5, 3], [10, 11, 2, 1]], poc_i: 0, val_i: 0, vah_i: 1, poc: 9.5, val: 9, vah: 11, lo: 9, hi: 11, buy: 7, sell: 4, bars: 3,
  from_et: null, to_et: null, prev_session: null, prev_missing: false, px_dp: 2, method: 'm', title: 'served',
};
const FRAMES = [frame('15m', 2), frame('5m', 3), frame('1m', 4)];
const payload = (more: Any = {}) => ({
  state: 'ok', symbol: 'AAAA', session: '2026-12-29', is_today: true, as_of_et: '10:05', stale: false, text: null, frames: FRAMES,
  levels: null, vprofile: PROFILE, ...more,
});
let body: Any;
const settle = () => act(async () => { for (let i = 0; i < 4; i += 1) await new Promise((r) => setTimeout(r, 2)); });
async function open(more: Any = {}, p: Partial<CwRichProps> = {}) {
  body = payload(more);
  const r = render(<MemoryRouter><CommonWatchRich source="gajjala" symbol="AAAA" stamp="a" state="armed" {...p} /></MemoryRouter>);
  await settle();
  return r;
}
const src = () => screen.queryByTestId('cw-rich-src-AAAA')?.textContent ?? null;
const vp = () => screen.queryByTestId('cw-rich-vp-AAAA')?.textContent ?? null;
const drawn = () => screen.queryByTestId('ggw-vp') != null;
const tap = (name: string) => fireEvent.click(screen.getByRole('button', { name }));

beforeEach(() => {
  const store: Record<string, string> = {};
  vi.stubGlobal('localStorage', { getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => { store[k] = v; }, removeItem: (k: string) => { delete store[k]; } });
  resetGgwList(); resetCwWatchTiles(); emaOverlayStore.resetForTests();
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const reply = String(u).includes('rich=1') ? { state: 'ok', symbol: 'AAAA', payload: body }
      : String(u).includes('gajjala-watch?symbols=') ? { state: 'ok', rows: [{ ...body, from_session: null }] } : { state: 'owner_only' };
    return { ok: true, status: 200, json: async () => reply };
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('the source line', () => {
  it('names the frame on screen, the source and the served as-of', async () => {
    await open();
    expect(src()).toBe('5-min · stored minute bars · as of 10:05');
    tap('1-min');
    expect(src()).toBe('1-min · stored minute bars · as of 10:05');
    tap('15-min');
    expect(src()).toBe('15-min · stored minute bars · as of 10:05');
  });
  it('is on his own rows too, and a frame with its own stamp says that one', async () => {
    const r = await open({}, { source: 'mine', state: undefined });
    expect(src()).toBe('5-min · stored minute bars · as of 10:05');
    r.unmount();
    await open({ frames: [frame('5m', 3, { as_of_et: '10:04', stale: false })] });
    expect(src()).toBe('5-min · stored minute bars · as of 10:04');
  });
  it('NEGATIVE: no as-of served, none printed', async () => {
    await open({ as_of_et: null });
    expect(src()).toBe('5-min · stored minute bars');
    expect(cwRichSource('5-min', '')).toBe('5-min · stored minute bars');
  });
  it('NEGATIVE: never on the Strategy view, and none over a frame with no bars', async () => {
    await open({ frames: [frame('5m', 0, { empty_text: 'no 5-min bars yet' }), frame('1m', 4)] }, { own: <i data-testid="own" /> });
    expect(src()).toBe('1-min · stored minute bars · as of 10:05');
    fireEvent.click(screen.getAllByRole('button', { name: '5-min' })[1]);
    expect([src(), vp()]).toEqual([null, null]);
    tap(CW_RICH_WORDS.own);
    expect(screen.getByTestId('own')).toBeTruthy();
    expect([src(), vp()]).toEqual([null, null]);
  });
  it('NEGATIVE: a strategy that opens on its own chart shows neither line', async () => {
    await open({}, { source: 'luk', own: <i data-testid="own" /> });
    expect([src(), vp()]).toEqual([null, null]);
  });
});

describe('the volume-profile line', () => {
  it('is there exactly while the profile is drawn', async () => {
    await open();
    expect([drawn(), vp()]).toEqual([true, 'Volume profile: up / down volume estimated from 1-minute bars. Not institutional flow.']);
    tap(GGW_VPROFILE_WORDS.label);
    expect([drawn(), vp()]).toEqual([false, null]);
    tap(GGW_VPROFILE_WORDS.label);
    expect([drawn(), vp()]).toEqual([true, CW_RICH_VP_NOTE]);
  });
  it.each<[string, Any]>([['no profile served', null], ['a profile with no volume', { ...PROFILE, rows: [[9, 10, 0, 0]], poc_i: 0, val_i: 0, vah_i: 0, buy: 0, sell: 0 }]])(
    'NEGATIVE: %s: nothing drawn, nothing said', async (_n, vprofile) => {
      await open({ vprofile });
      expect([drawn(), vp()]).toEqual([false, null]);
      expect(src()).not.toBeNull();
    });
  it('NEGATIVE: cwRichVpDrawn(null) is false', () => { expect(cwRichVpDrawn(null)).toBe(false); });
});

describe('NEGATIVE: the words', () => {
  it('no claim of institutional flow, no provider named, no b-word', async () => {
    const { container } = await open();
    expect(container.textContent!.replace(CW_RICH_VP_NOTE, '')).not.toMatch(/institution/i);
    for (const s of [richSrc, libSrc]) {
      expect(s.replace('Not institutional flow.', '')).not.toMatch(/institution/i);
      expect(s).not.toMatch(/b[o]unc/i);
    }
    expect(CW_RICH_SOURCE).toBe('stored minute bars');
    expect(`${src()} ${vp()}`).not.toMatch(/massive|polygon|alpaca|yahoo/i);
  });
  it('each line is typed once', () => {
    expect(libSrc.split(CW_RICH_VP_NOTE)).toHaveLength(2);
    expect(libSrc.split(`'${CW_RICH_SOURCE}'`)).toHaveLength(2);
    expect(richSrc).not.toMatch(/stored minute bars'|Not institutional/);
  });
});
