/* 🚦 The Watch head's `headExtra` slot (2026-12-07, spec qqqflow rev 2 §3.8 / §4.4, WP fe-chip).
 * The page passes the owner-only QQQ flow chip in as a prop; the board never imports it (so none of the Watch test
 * files starts its fetch). The REAL board over the 2026-11-15 Watch fixture (fetch stubbed, fake timers); the live
 * hook is stubbed to serve a degraded feed word so the 📡 span is in the head.
 * Pins: no prop → the head's children are what they are today (identical to an explicit undefined); with a node →
 * that node sits RIGHT AFTER ggw-feed-word and nothing else moves. NEGATIVE: the board's source names no chip. */
import { act, cleanup, render } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';

const FEED_WORD = 'served feed word: degraded';
let feedWord: string | null = FEED_WORD;
vi.mock('../hooks/useGgwLive', () => ({ useGgwLive: () => ({ word: feedWord }) }));

import GajjalaWatchBoard from './GajjalaWatchBoard';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
function memStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; } };
}
let urls: string[] = [];
function stubFetch() {
  urls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    urls.push(String(u));
    return { ok: true, json: async () => clone(fixture) } as unknown as Response;
  }));
}
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
async function mount(extra?: { headExtra?: ReactNode }) {
  const board = extra ? <GajjalaWatchBoard {...extra} /> : <GajjalaWatchBoard />;
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}>{board}</MemoryRouter>);
  for (let i = 0; i < 3; i += 1) await flush();
  return r;
}
const sig = (el: Element) => `${el.tagName}.${el.className}#${el.getAttribute('data-testid') ?? ''}`;
const headKids = (c: ParentNode) => Array.from((c.querySelector('.ggw-head') as HTMLElement).children).map(sig);

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q,   // desktop
    addEventListener: () => {}, removeEventListener: () => {} }));
  feedWord = FEED_WORD;
  stubFetch();
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('👀 Watch head — headExtra', () => {
  it('no prop: the head holds the feed word and no extra node; identical to an explicit headExtra={undefined}', async () => {
    const a = await mount();
    const kidsA = headKids(a.container);
    expect(kidsA).toContain(`SPAN.ggw-line ggw-warn#ggw-feed-word`);
    expect(a.container.querySelector('[data-testid="hx-probe"]')).toBeNull();
    expect(a.container.querySelector('.qqf')).toBeNull();
    a.unmount();
    const b = await mount({ headExtra: undefined });
    expect(headKids(b.container)).toEqual(kidsA);
  });

  it('with headExtra: the node sits RIGHT AFTER ggw-feed-word and nothing else in the head moves', async () => {
    const a = await mount();
    const base = headKids(a.container);
    a.unmount();
    const b = await mount({ headExtra: <span className="hx" data-testid="hx-probe">probe</span> });
    const head = b.container.querySelector('.ggw-head') as HTMLElement;
    const probe = head.querySelector('[data-testid="hx-probe"]') as HTMLElement;
    expect(probe).toBeTruthy();
    expect(probe.parentElement).toBe(head);
    expect(probe.previousElementSibling?.getAttribute('data-testid')).toBe('ggw-feed-word');
    const at = base.indexOf('SPAN.ggw-line ggw-warn#ggw-feed-word') + 1;
    expect(headKids(b.container)).toEqual([...base.slice(0, at), 'SPAN.hx#hx-probe', ...base.slice(at)]);
  });

  it('NEGATIVE: with no feed word the node still sits in the head, in the same slot (before the legend)', async () => {
    feedWord = null;
    const a = await mount();
    const base = headKids(a.container);
    a.unmount();
    const b = await mount({ headExtra: <span className="hx" data-testid="hx-probe">probe</span> });
    const kids = headKids(b.container);
    expect(kids).toHaveLength(base.length + 1);
    expect(kids.filter((k) => k !== 'SPAN.hx#hx-probe')).toEqual(base);
    expect(b.container.querySelector('[data-testid="ggw-feed-word"]')).toBeNull();
  });

  it('NEGATIVE: the board makes no QQQ flow request of its own', async () => {
    await mount();
    await mount({ headExtra: <span data-testid="hx-probe" /> });
    expect(urls.some((u) => u.includes('qqq-flow'))).toBe(false);
  });
});
