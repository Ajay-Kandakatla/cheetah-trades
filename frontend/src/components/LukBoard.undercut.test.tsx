import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/luk_sector_undercuts_2026_12_30.json';
import LukBoard from './LukBoard';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';

vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));

/* 🥇 Luk · ⤵️ the Undercut subtab on the board (2026-12-30, undercut tab spec §3.7 / U3). SYNTHETIC names.
 * NEGATIVES: never two subs lit; no card poll and no room POST on the subtab; every other sub asks exactly what it asked. */
type Any = any;                                                  // eslint-disable-line @typescript-eslint/no-explicit-any
const SUBS = [['pullback_reversal', 'Pullback reversal'], ['shorts', 'Shorts'], ['premarket', 'Premarket'], ['playbook', 'Playbook'], ['track_record', 'Track record']]
  .map(([key, label]) => ({ key, label, emoji: null, n: 1, title: null }));
const tile = { symbol: 'AAA', href: '/sepa/AAA', setup: 'pullback_reversal', state: 'forming', state_label: 'forming', criteria: [], chips: {}, bars5: [], curves5: [] };
const board = (sub: string, subs = SUBS): Any => ({
  tab: 'luk', label: 'x', title: "🥇 Luk's", sub, subs, session: { badge: 'regular session', refresh_sec: 300, date: '2026-12-30' }, pass: { text: 'pass 10:06 ET' },
  counts_text: '1 forming', counts_legend: { forming: 'forming — a definition' }, tiles: ['playbook', 'track_record', 'premarket'].includes(sub) ? [] : [tile],
});
let f: ReturnType<typeof vi.fn>;
/** The server: an address it does not know gets its default sub, as the real one does. */
const serve = (subs = SUBS, uc: Any = FX.ok_long) => {
  f = vi.fn(async (u: RequestInfo | URL) => {
    const url = new URL(String(u), 'http://x');
    let body: Any = {};
    if (url.pathname.endsWith('/chart-maps/luk')) { const s = url.searchParams.get('sub') || ''; body = board(SUBS.some((x) => x.key === s) ? s : 'pullback_reversal', subs); }
    if (url.pathname.endsWith('/chart-maps/sector-undercuts')) body = { ...uc, scope: url.searchParams.get('scope') };
    return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)), text: async () => '' };
  });
  vi.stubGlobal('fetch', f);
};
const asked = () => f.mock.calls.map((c) => { const u = new URL(String(c[0]), 'http://x'); return `${u.pathname.replace(/^.*(?=\/(chart-maps|supply-demand|growth|sepa)\b)/, '')}${u.search}`; });
const count = (re: RegExp) => asked().filter((u) => re.test(u)).length;
const flush = () => act(async () => { for (let i = 0; i < 12; i += 1) await new Promise((r) => setTimeout(r, 0)); });
const open = async (q: string) => { const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=luk${q}`]}><LukBoard /></MemoryRouter>); await flush(); return r; };
const lit = () => [...screen.getByTestId('luk-subs').querySelectorAll('[aria-current="page"]')].map((a) => a.getAttribute('data-testid'));
const go = async (sub: string) => { fireEvent.click(screen.getByTestId(`luk-sub-${sub}`)); await flush(); };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); _resetBounceRoomCache(); });

describe('the subtab', () => {
  it.each([['undercut', 'long'], ['undercut_lagging', 'lagging']])('sub=%s opens cold on its own list; exactly one sub is lit, Undercut', async (sub, scope) => {
    serve();
    await open(`&sub=${sub}`);
    expect(screen.getByTestId('luk-sector-undercuts').dataset.scope).toBe(scope);
    expect(asked()).toContain(`/chart-maps/sector-undercuts?scope=${scope}`);
    expect(lit()).toEqual(['luk-sub-undercut']);
    expect(document.querySelectorAll('.luk-subs .is-active')).toHaveLength(1);
    expect(document.querySelectorAll('[aria-current]')).toHaveLength(1);
  });

  it('asks the board for the sub without cards, whatever else the address carries, and hides counts, legend and tier boxes', async () => {
    serve();
    await open('&sub=undercut&focus=AAAA&span=5d&side=short');
    expect(asked().filter((u) => u.startsWith('/chart-maps/luk'))).toContain('/chart-maps/luk?sub=playbook');
    expect(count(/^\/chart-maps\/luk\?(?!sub=playbook$)/)).toBe(0);
    expect(asked()).toContain('/chart-maps/sector-undercuts?scope=long&focus=AAAA');
    expect(count(/\/live\b|bounce-room/)).toBe(0);
    for (const id of ['luk-counts', 'luk-legend', 'luk-grid']) expect(screen.queryByTestId(id)).toBeNull();
    expect(count(/tier-boxes/)).toBe(0);
    cleanup();
    await open('&sub=pullback_reversal');                                                    // the same checks do see them elsewhere
    expect(screen.getByTestId('luk-counts')).toBeInTheDocument();
    expect(Math.min(count(/bounce-room/), count(/tier-boxes/))).toBeGreaterThan(0);
  });

  it('the link stands after Shorts, and last when Shorts is not served', async () => {
    serve();
    await open('');
    const order = () => [...screen.getByTestId('luk-subs').querySelectorAll('a')].map((a) => a.getAttribute('data-testid')!.slice(8));
    expect(order()).toEqual(['pullback_reversal', 'shorts', 'undercut', 'premarket', 'playbook', 'track_record']);
    expect(screen.getByTestId('luk-sub-undercut').getAttribute('href')).toBe('/chart-maps?tab=luk&sub=undercut');
    expect(screen.getByTestId('luk-sub-undercut')).toHaveTextContent('⤵️ Undercut');
    cleanup();
    serve(SUBS.filter((s) => s.key !== 'shorts'));
    await open('');
    expect(order().pop()).toBe('undercut');
  });

  it('a round trip lights one sub at a time and asks the draft and the strip routes once', async () => {
    serve();
    await open('&sub=pullback_reversal');
    expect(lit()).toEqual(['luk-sub-pullback_reversal']);
    expect(screen.getByTestId('luk-grid')).toBeInTheDocument();
    const live = count(/\/chart-maps\/live/), room = count(/room/);
    await go('undercut');
    expect(lit()).toEqual(['luk-sub-undercut']);
    expect(screen.queryByTestId('luk-grid')).toBeNull();
    expect([count(/\/chart-maps\/live/), count(/room/)]).toEqual([live, room]);
    await go('pullback_reversal');
    expect(lit()).toEqual(['luk-sub-pullback_reversal']);
    expect(screen.queryByTestId('luk-sector-undercuts')).toBeNull();
    expect(count(/^\/chart-maps\/setup-watch/)).toBe(1);
    expect(count(/^\/chart-maps\/undercut/)).toBe(1);
    expect(count(/^\/chart-maps\/sector-undercuts/)).toBe(1);
  });

  it('NEGATIVE: the old board still on screen lights nothing but Undercut and draws no card', async () => {
    serve();
    await open('&sub=pullback_reversal');
    const was = f.getMockImplementation()!;
    f.mockImplementation(async (u: Any) => (String(u).includes('/chart-maps/luk?') ? new Promise(() => {}) : was(u)));
    await go('undercut');
    expect(lit()).toEqual(['luk-sub-undercut']);
    expect(screen.queryByTestId('luk-grid')).toBeNull();
    expect(screen.getByTestId('luk-sector-undercuts')).toBeInTheDocument();
  });
});

describe('every other sub', () => {
  it.each(['', '&sub=premarket', '&sub=shorts&focus=AAA', '&sub=track_record&side=short&span=5d', '&sub=constructor'])('%s asks what it asked before, and nothing of this tab', async (q) => {
    serve();
    await open(q);
    const p = new URLSearchParams(q.slice(1));
    const want = new URLSearchParams();
    for (const k of ['sub', 'span', 'focus', 'side']) if (p.get(k)) want.set(k, p.get(k)!);
    expect(asked().filter((u) => /^\/chart-maps\/luk(\?|$)/.test(u))[0]).toBe(`/chart-maps/luk${want.toString() ? `?${want}` : ''}`);
    expect(count(/sector-undercuts/)).toBe(0);
    expect(lit()).toHaveLength(1);
    expect(lit()).not.toContain('luk-sub-undercut');
  });
});

describe('source', () => {
  const FS = 'node:fs';
  let src = '';
  beforeAll(async () => { src = (await import(/* @vite-ignore */ FS)).readFileSync('src/components/LukBoard.tsx', 'utf8'); });
  it('one mount each: the subtab body, the undercut strip, the draft fold', () => {
    const code = src.replace(/\/\*[\s\S]*?\*\//g, '');
    for (const c of ['LukSectorUndercuts', 'LukUndercut', 'LukAlertsDraft']) expect(code.match(new RegExp(`<${c}\\b`, 'g')), c).toHaveLength(1);
  });
});
