/* 📊 GgwVpRefreshFoot + useGgwVpRefresh (2026-12-01, spec vpbtn §3.7 / §3.8, §4 WP fe). Ajay 2026-12-01: "So I can
 * refresh it if the volume profile is stale like the rules button give me a volume profile button. at the bottom".
 * The footer face (label, data end, ⚠️, one message line tied to the block it was made against) and the hook's response
 * table: 404 → cleared; network / !ok / junk → the FE failed word; ok + block → fresh (a line only when not stored);
 * ok + null → nothing; building → the served line; any other state → the served line as a failure.
 * NEGATIVES: d double tap = ONE POST; j unmount mid-request → no late setState; k 430 px → min-width 0, the end time
 * and the message ellipsised (never widen the tile); o a line made against an older block hides. */
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgwVpRefreshFoot } from './GgwVpRefresh';
import { useGgwVpRefresh, type GgwVpRefreshState } from '../hooks/useGgwVProfile';
import { API } from '../lib/apiBase';
import {
  GGW_VP_REFRESH, GGW_VPROFILE_WORDS, ggwVpRefreshPath, ggwVpRefreshTitle, parseGgwVProfile, type GgwVProfile,
} from '../lib/ggwVProfile';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}
/* css: false in vitest → a `?raw` CSS import is empty; read the file itself. */
const css: string = await readSource('src/styles/ggwVpRefresh.css');

function block(toEt: string, o: Record<string, unknown> = {}): any {
  return {
    rows: [[10, 10.5, 100, 50], [10.5, 11, 80, 120]], poc_i: 1, val_i: 0, vah_i: 1, poc: 10.75, val: 10.25, vah: 10.75,
    lo: 10, hi: 11, buy: 180, sell: 170, delta: 10, bars: 30, from_et: '2026-11-30 09:30', to_et: toEt,
    prev_session: '2026-11-30', prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '20:00', stale: false,
    title: 'SERVED TITLE', row_text: null, poc_text: null, off_text: { above: null, below: null }, ...o,
  };
}
const P = (toEt: string, o: Record<string, unknown> = {}) => parseGgwVProfile(block(toEt, o)) as GgwVProfile;
const res = (body: unknown, status = 200) => ({
  ok: status >= 200 && status < 300, status, json: async () => { if (body === SyntaxError) throw new SyntaxError('x'); return body; },
}) as unknown as Response;

let urls: string[] = [];
let next: () => Promise<Response> = async () => res({});
beforeEach(() => {
  urls = [];
  vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL, init?: RequestInit) => {
    urls.push(`${(init?.method || 'GET').toUpperCase()} ${String(u)}`);
    return next();
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.head.querySelectorAll('style[data-vp]').forEach((s) => s.remove()); });

describe('GgwVpRefreshFoot — the face', () => {
  const R = (prof: GgwVProfile | null, state: GgwVpRefreshState | null = null, on = vi.fn()) => {
    render(<GgwVpRefreshFoot sym="ZONE" prof={prof} state={state} onRefresh={on} />);
    return on;
  };
  it('label + data end; the hover is the served title; a tap hands (sym, the shown to_et)', () => {
    const on = R(P('2026-12-01 20:00'));
    const b = screen.getByTestId('ggw-vp-btn-ZONE') as HTMLButtonElement;
    expect(b.textContent).toBe(GGW_VPROFILE_WORDS.label);
    expect(b.title).toBe(ggwVpRefreshTitle('ZONE'));
    expect(b.getAttribute('aria-label')).toBe(ggwVpRefreshTitle('ZONE'));
    expect(b.className).toBe('ggw-btn ggw-vp-btn');
    expect(b.getAttribute('aria-busy')).toBeNull();
    expect(screen.getByTestId('ggw-vp-asof-ZONE').textContent).toBe('12-01 20:00');
    expect(screen.getByTestId('ggw-vp-asof-ZONE').title).toBe('SERVED TITLE');
    expect(screen.queryByTestId('ggw-vp-msg-ZONE')).toBeNull();
    fireEvent.click(b);
    expect(on).toHaveBeenCalledWith('ZONE', '2026-12-01 20:00');
  });
  it('stale → ⚠️ and ggw-warn; no profile → "—" and a tap hands null', () => {
    R(P('2026-12-01 20:00', { stale: true }));
    expect(screen.getByTestId('ggw-vp-asof-ZONE').textContent).toBe('⚠️ 12-01 20:00');
    expect(screen.getByTestId('ggw-vp-asof-ZONE').className).toBe('ggw-vp-asof ggw-warn');
    cleanup();
    const on = R(null);
    expect(screen.getByTestId('ggw-vp-asof-ZONE').textContent).toBe(GGW_VP_REFRESH.none);
    expect(screen.getByTestId('ggw-vp-asof-ZONE').className).toBe('ggw-vp-asof');
    fireEvent.click(screen.getByTestId('ggw-vp-btn-ZONE'));
    expect(on).toHaveBeenCalledWith('ZONE', null);
  });
  it('busy → "📊 Recomputing…", aria-busy, disabled; no message', () => {
    const on = R(P('2026-12-01 20:00'), { phase: 'busy' });
    const b = screen.getByTestId('ggw-vp-btn-ZONE') as HTMLButtonElement;
    expect(b.textContent).toBe(GGW_VP_REFRESH.busy);
    expect(b.getAttribute('aria-busy')).toBe('true');
    expect(b.disabled).toBe(true);
    fireEvent.click(b);
    expect(on).not.toHaveBeenCalled();
    expect(screen.queryByTestId('ggw-vp-msg-ZONE')).toBeNull();
  });
  it('a note / failure made against the shown block prints ONE line (failed = warn); o. NEGATIVE against another block → hidden', () => {
    R(P('2026-12-01 20:00'), { phase: 'note', text: 'served note', asOf: '2026-12-01 20:00' });
    expect(screen.getByTestId('ggw-vp-msg-ZONE').textContent).toBe('served note');
    expect(screen.getByTestId('ggw-vp-msg-ZONE').className).toBe('ggw-line ggw-vp-msg');
    cleanup();
    R(P('2026-12-01 20:00'), { phase: 'failed', text: 'served failed', asOf: '2026-12-01 20:00' });
    expect(screen.getByTestId('ggw-vp-msg-ZONE').className).toBe('ggw-line ggw-vp-msg ggw-warn');
    cleanup();
    R(P('2026-12-01 20:05'), { phase: 'failed', text: 'served failed', asOf: '2026-12-01 20:00' });
    expect(screen.queryByTestId('ggw-vp-msg-ZONE')).toBeNull();
    cleanup();
    R(null, { phase: 'note', text: 'served building', asOf: null });
    expect(screen.getByTestId('ggw-vp-msg-ZONE').textContent).toBe('served building');
    cleanup();
    R(P('2026-12-01 20:00'), { phase: 'note', text: 'served building', asOf: null });   // a chart landed since
    expect(screen.queryByTestId('ggw-vp-msg-ZONE')).toBeNull();
  });
  it('k. 430 px: min-width 0 on the row; the end time and the message ellipsised; no fixed width', () => {
    const body = css.replace(/\/\*[\s\S]*?\*\//g, '');
    const decl = (sel: string) => {
      const m = new RegExp(`(?:^|[},])\\s*[^{}]*${sel.replace(/[.]/g, '\\.')}[^{}]*\\{([^}]*)\\}`, 'm').exec(body);
      return m?.[1] ?? '';
    };
    expect(decl('.ggw-vp-foot ')).toMatch(/min-width: 0/);
    const text = decl('.ggw-vp-foot .ggw-vp-msg');
    for (const d of ['min-width: 0', 'overflow: hidden', 'text-overflow: ellipsis', 'white-space: nowrap']) expect(text).toContain(d);
    expect(body).not.toMatch(/(?:^|[;{\s])width:\s*\d/);
    expect(body).not.toMatch(/min-width:\s*[1-9]/);
    /* the computed style in jsdom (the media wrapper dropped: jsdom does not match it) */
    const st = document.createElement('style');
    st.setAttribute('data-vp', '1');
    st.textContent = body.replace(/@media[^{]*\{([\s\S]*?\})\s*\}/g, '$1');
    document.head.appendChild(st);
    R(P('2026-12-01 20:00'), { phase: 'failed', text: 'x'.repeat(400), asOf: '2026-12-01 20:00' });
    const f = screen.getByTestId('ggw-vp-foot-ZONE');
    expect(['0', '0px']).toContain(getComputedStyle(f).minWidth);
    for (const id of ['ggw-vp-asof-ZONE', 'ggw-vp-msg-ZONE']) {
      const cs = getComputedStyle(screen.getByTestId(id));
      expect(cs.textOverflow, id).toBe('ellipsis');
      expect(cs.whiteSpace, id).toBe('nowrap');
      expect(cs.overflow, id).toBe('hidden');
      expect(['0', '0px'], id).toContain(cs.minWidth);
    }
  });
});

describe('useGgwVpRefresh — the response table', () => {
  const run = async (resp: () => Promise<Response>, asOfNow: string | null = '2026-12-01 20:00') => {
    next = resp;
    const h = renderHook(() => useGgwVpRefresh());
    await act(async () => { h.result.current.refresh('ZONE', asOfNow); });
    await act(async () => { await Promise.resolve(); });
    return h;
  };
  it('ONE POST to the path (credentials include, no-store); ok + block, stored → fresh set, state cleared', async () => {
    const h = await run(async () => res({ state: 'ok', symbol: 'ZONE', text: 'served ok', at_et: '20:06', stored: true, vprofile: block('2026-12-01 20:05') }));
    expect(urls).toEqual([`POST ${API}${ggwVpRefreshPath('ZONE')}`]);
    const init = (fetch as any).mock.calls[0][1];
    expect(init).toMatchObject({ method: 'POST', credentials: 'include', cache: 'no-store' });
    expect(h.result.current.fresh.ZONE.to_et).toBe('2026-12-01 20:05');
    expect(h.result.current.stateOf('ZONE')).toBeNull();
  });
  it('ok + block, NOT stored → fresh set AND the served line tied to the answered block', async () => {
    const h = await run(async () => res({ state: 'ok', symbol: 'ZONE', text: 'served not saved', at_et: '20:06', stored: false, vprofile: block('2026-12-01 20:05') }));
    expect(h.result.current.fresh.ZONE.to_et).toBe('2026-12-01 20:05');
    expect(h.result.current.stateOf('ZONE')).toEqual({ phase: 'note', text: 'served not saved', asOf: '2026-12-01 20:05' });
  });
  it('i. NEGATIVE ok + vprofile null (or junk) → nothing overlaid, state cleared', async () => {
    for (const vprofile of [null, { rows: 'junk' }]) {
      const h = await run(async () => res({ state: 'ok', symbol: 'ZONE', text: 'served', at_et: null, stored: false, vprofile }));
      expect(h.result.current.fresh).toEqual({});
      expect(h.result.current.stateOf('ZONE')).toBeNull();
      h.unmount();
    }
  });
  it('building → the served line (asOf = the footer\'s), nothing overlaid', async () => {
    const h = await run(async () => res({ state: 'building', symbol: 'ZONE', text: 'served building', at_et: null, stored: false, vprofile: null }), null);
    expect(h.result.current.stateOf('ZONE')).toEqual({ phase: 'note', text: 'served building', asOf: null });
    expect(h.result.current.fresh).toEqual({});
  });
  it('f. NEGATIVE any other served state → the served line as a failure; a served block is NOT overlaid', async () => {
    for (const state of ['failed', 'busy', 'not_listed', 'no_prints', 'off', 'error']) {
      const h = await run(async () => res({ state, symbol: 'ZONE', text: `served ${state}`, at_et: null, stored: false, vprofile: block('2026-12-02 09:00') }));
      expect(h.result.current.stateOf('ZONE'), state).toEqual({ phase: 'failed', text: `served ${state}`, asOf: '2026-12-01 20:00' });
      expect(h.result.current.fresh).toEqual({});
      h.unmount();
    }
    const h = await run(async () => res({ state: 'failed', symbol: 'ZONE', text: null, stored: false, vprofile: null }));
    expect(h.result.current.stateOf('ZONE')).toEqual({ phase: 'failed', text: GGW_VP_REFRESH.failed, asOf: '2026-12-01 20:00' });
  });
  it('e. NEGATIVE 404 → cleared, nothing printed, nothing overlaid', async () => {
    const h = await run(async () => res({ detail: 'Not Found' }, 404));
    expect(h.result.current.stateOf('ZONE')).toBeNull();
    expect(h.result.current.fresh).toEqual({});
  });
  it('g / h. NEGATIVE network error, HTTP 500, junk JSON, an unparsable body → GGW_VP_REFRESH.failed', async () => {
    const cases: Array<() => Promise<Response>> = [
      async () => { throw new TypeError('network'); },
      async () => res({ state: 'ok' }, 500),
      async () => res('junk'),
      async () => res({ state: 7 }),
      async () => res(SyntaxError),
    ];
    for (const c of cases) {
      const h = await run(c);
      expect(h.result.current.stateOf('ZONE')).toEqual({ phase: 'failed', text: GGW_VP_REFRESH.failed, asOf: '2026-12-01 20:00' });
      expect(h.result.current.fresh).toEqual({});
      h.unmount();
    }
  });
  it('d. NEGATIVE a second / third tap while busy → still ONE POST; after the answer a new tap POSTs again', async () => {
    let release: (r: Response) => void = () => {};
    next = () => new Promise<Response>((ok) => { release = ok; });
    const h = renderHook(() => useGgwVpRefresh());
    act(() => { h.result.current.refresh('ZONE', null); h.result.current.refresh('ZONE', null); });
    act(() => { h.result.current.refresh('ZONE', null); });
    expect(urls).toHaveLength(1);
    expect(h.result.current.stateOf('ZONE')).toEqual({ phase: 'busy' });
    await act(async () => { release(res({ state: 'ok', stored: true, vprofile: block('2026-12-01 20:05') })); await Promise.resolve(); });
    expect(h.result.current.stateOf('ZONE')).toBeNull();
    next = async () => res({ state: 'ok', stored: true, vprofile: null });
    await act(async () => { h.result.current.refresh('ZONE', null); await Promise.resolve(); });
    expect(urls).toHaveLength(2);
  });
  it('another name is its own token: two names → two POSTs', async () => {
    next = () => new Promise<Response>(() => {});
    const h = renderHook(() => useGgwVpRefresh());
    act(() => { h.result.current.refresh('ZONE', null); h.result.current.refresh('PENNY', null); });
    expect(urls).toEqual([`POST ${API}${ggwVpRefreshPath('ZONE')}`, `POST ${API}${ggwVpRefreshPath('PENNY')}`]);
  });
  it('j. NEGATIVE unmount mid-request → the late answer sets nothing (no React warning)', async () => {
    let release: (r: Response) => void = () => {};
    next = () => new Promise<Response>((ok) => { release = ok; });
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    const h = renderHook(() => useGgwVpRefresh());
    act(() => { h.result.current.refresh('ZONE', null); });
    const last = h.result.current;
    h.unmount();
    await act(async () => { release(res({ state: 'ok', stored: true, vprofile: block('2026-12-01 20:05') })); await Promise.resolve(); await Promise.resolve(); });
    expect(err).not.toHaveBeenCalled();
    expect(last.fresh).toEqual({});
  });
});
