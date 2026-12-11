/* 🏷 useGgTapeRead — ONE name's tape read on tap (2026-12-10, spec tapetap §3.7 rev 2, WP fe-tags).
 * Ajay 2026-12-10: "Yes please dd these love it", then "May be add tags".
 *
 * Fetch stubbed per symbol (each GET is held until the test answers it). Pinned: mounting asks nothing · ask = ONE GET
 * at once · [C6] no page queue — a second name's GET goes out while the first is pending, and a busy answer is unread
 * with the served sentence, never "loading" · the served why verbatim · failures → GG_TAPE_WORDS.failed, no retry ·
 * the latch · [C2] a read of another session is never returned, and ask() removes it · no timer in the source. */
import { act, cleanup, render } from '@testing-library/react';
import { createElement, Fragment } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from '../components/__fixtures__/gg_tape_read_2026_12_10.json';
import { GG_TAPE_READ_PATH, GG_TAPE_WORDS } from '../lib/ggTapeTags';
import { _resetGgTapeReadCache, useGgTapeRead, type GgTapeReadHit } from './useGgTapeRead';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const READ = fixture as Record<string, any>;
const D = '2026-12-10';
const D1 = '2026-12-11';
const T0 = Date.UTC(2026, 11, 10, 15, 7, 0);

type Answer = { ok?: boolean; status?: number; body?: unknown; reject?: boolean; notJson?: boolean };
let calls: string[] = [];
let held: Record<string, Array<(a: Answer) => void>> = {};
const symOf = (url: string) => new URL(url, 'http://x').searchParams.get('symbol') || '';
function stub() {
  calls = [];
  held = {};
  vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL) => {
    const url = String(u);
    calls.push(url);
    return new Promise<Response>((res, rej) => {
      (held[symOf(url)] ||= []).push((a: Answer) => {
        if (a.reject) { rej(new Error('down')); return; }
        res({
          ok: a.ok ?? true, status: a.status ?? 200,
          json: async () => {
            if (a.notJson) return JSON.parse('{"state":"ok","read":"ok","tape":{"n":NaN}}');
            return clone(a.body);
          },
        } as unknown as Response);
      });
    });
  }));
}
const flush = () => act(async () => { for (let i = 0; i < 12; i += 1) await Promise.resolve(); });
async function answer(sym: string, a: Answer) {
  const fn = (held[sym] || []).shift();
  if (!fn) throw new Error(`no GET held for ${sym}`);
  fn(a);
  await flush();
}
const body = (key: string, o: Record<string, unknown> = {}) => ({ ...clone(READ[key]), ...o });

const seen: Record<string, GgTapeReadHit> = {};
function Probe({ sym, session }: { sym: string; session: string | null }) {
  seen[sym] = useGgTapeRead(sym, session);
  return null;
}
const probes = (list: Array<[string, string | null]>) =>
  createElement(Fragment, null, ...list.map(([s, d]) => createElement(Probe, { key: s, sym: s, session: d })));
async function tap(sym: string) {
  await act(async () => { seen[sym].ask(); });
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(T0);
  _resetGgTapeReadCache();
  for (const k of Object.keys(seen)) delete seen[k];
  stub();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  _resetGgTapeReadCache();
});

describe('🏷 useGgTapeRead — ask on tap', () => {
  it('mounting fires NO GET; the hit is idle', async () => {
    render(probes([['CODX', D], ['PENNY', D]]));
    await flush();
    expect(calls).toHaveLength(0);
    expect(seen.CODX.phase).toBe('idle');
    expect(seen.CODX.tape).toBeNull();
    expect(seen.CODX.why).toBeNull();
  });

  it('ask → ONE GET to GG_TAPE_READ_PATH with the symbol; loading → ok with the served tape', async () => {
    render(probes([['codx', D]]));
    await tap('codx');
    expect(calls).toHaveLength(1);
    const u = new URL(calls[0], 'http://x');
    expect(u.pathname.endsWith(GG_TAPE_READ_PATH)).toBe(true);
    expect(u.searchParams.get('symbol')).toBe('CODX');
    expect(seen.codx.phase).toBe('loading');
    expect(seen.codx.tape).toBeNull();
    await answer('CODX', { body: body('ok') });
    expect(seen.codx.phase).toBe('ok');
    expect(seen.codx.tape!.tags.map((t) => t.key)).toEqual(['buyers', 'bursts', 'blocks', 'dark', 'retail']);
    expect(seen.codx.tape!.as_of_et).toBe('10:05');
    expect(seen.codx.live).toBe(true);
    expect(seen.codx.staleAfterSec).toBe(600);
    expect(seen.codx.why).toBeNull();
    expect(calls).toHaveLength(1);
  });

  it('the symbol is URL-encoded (a dotted class share)', async () => {
    render(probes([['BRK.B', D]]));
    await tap('BRK.B');
    expect(calls[0]).toContain(`${GG_TAPE_READ_PATH}?symbol=BRK.B`);
  });

  it('NEGATIVE a second ask for the SAME symbol in flight → still ONE GET', async () => {
    render(probes([['CODX', D]]));
    await tap('CODX');
    await tap('CODX');
    await tap('CODX');
    expect(calls).toHaveLength(1);
    await answer('CODX', { body: body('ok') });
    expect(seen.CODX.phase).toBe('ok');
  });

  it('[C6] ask A, then ask B while A is pending → TWO GETs out at once; B busy is unread while A still loads; A lands ok', async () => {
    render(probes([['CODX', D], ['BUSY', D]]));
    await tap('CODX');
    await tap('BUSY');
    expect(calls.map(symOf)).toEqual(['CODX', 'BUSY']);
    expect(seen.CODX.phase).toBe('loading');
    expect(seen.BUSY.phase).toBe('loading');
    await answer('BUSY', { body: body('busy') });
    expect(seen.BUSY.phase).toBe('unread');
    expect(seen.BUSY.why).toBe(READ.busy.why);
    expect(seen.BUSY.why).toBe('another tape read is running — open again in a moment');
    expect(seen.BUSY.tape).toBeNull();
    expect(seen.CODX.phase).toBe('loading');
    await answer('CODX', { body: body('ok') });
    expect(seen.CODX.phase).toBe('ok');
    expect(seen.BUSY.phase).toBe('unread');
    expect(calls).toHaveLength(2);
  });

  it('after a busy answer the same name can be asked again (one more GET) — nothing asks by itself', async () => {
    render(probes([['BUSY', D]]));
    await tap('BUSY');
    await answer('BUSY', { body: body('busy') });
    await flush();
    expect(calls).toHaveLength(1);
    await tap('BUSY');
    expect(calls).toHaveLength(2);
    expect(seen.BUSY.phase).toBe('loading');
  });

  for (const key of ['failed', 'truncated', 'thin', 'none', 'busy'] as const) {
    it(`unread (${key}) shows the served why verbatim; no tape`, async () => {
      const sym = READ[key].symbol as string;
      render(probes([[sym, D]]));
      await tap(sym);
      await answer(sym, { body: body(key) });
      expect(seen[sym].phase).toBe('unread');
      expect(seen[sym].why).toBe(READ[key].why);
      expect(seen[sym].tape).toBeNull();
    });
  }

  it('final: the read is held with live false (the body says so)', async () => {
    render(probes([['CODX', D]]));
    await tap('CODX');
    await answer('CODX', { body: body('final') });
    expect(seen.CODX.phase).toBe('ok');
    expect(seen.CODX.live).toBe(false);
    expect(seen.CODX.tape!.final).toBe(true);
  });
});

describe('🏷 useGgTapeRead — NEGATIVE failures, the latch, no timer', () => {
  const FAILS: Array<[string, Answer]> = [
    ['HTTP 500', { ok: false, status: 500, body: {} }],
    ['rejected', { reject: true }],
    ['not JSON (a NaN token)', { notJson: true }],
    ['state error (bad_symbol)', { body: { state: 'error', reason: 'bad_symbol' } }],
    ['state error (RuntimeError)', { body: { state: 'error', reason: 'RuntimeError' } }],
    ['read ok without a tape', { body: { ...clone(READ.ok), tape: undefined } }],
    ['unread without a why', { body: { ...clone(READ.failed), why: '' } }],
  ];
  for (const [name, a] of FAILS) {
    it(`${name} → unread with GG_TAPE_WORDS.failed, nothing throws, NO second GET after 10 fake minutes`, async () => {
      vi.useRealTimers();
      vi.useFakeTimers();
      vi.setSystemTime(T0);
      render(probes([['CODX', D]]));
      await tap('CODX');
      await answer('CODX', a);
      expect(seen.CODX.phase).toBe('unread');
      expect(seen.CODX.why).toBe(GG_TAPE_WORDS.failed);
      expect(seen.CODX.tape).toBeNull();
      await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
      await flush();
      expect(calls).toHaveLength(1);
    });
  }

  for (const state of ['owner_only', 'off'] as const) {
    it(`${state} LATCHES: idle, entries cleared, a later ask (any symbol) fires nothing`, async () => {
      render(probes([['CODX', D], ['PENNY', D]]));
      await tap('PENNY');
      await answer('PENNY', { body: body('penny') });
      expect(seen.PENNY.phase).toBe('ok');
      await tap('CODX');
      await answer('CODX', { body: { state, rows: {} } });
      expect(seen.CODX.phase).toBe('idle');
      expect(seen.PENNY.phase).toBe('idle');
      expect(seen.PENNY.tape).toBeNull();
      await tap('CODX');
      await tap('PENNY');
      expect(calls).toHaveLength(2);
    });
  }

  it('NEGATIVE session null → ask fires nothing', async () => {
    render(probes([['CODX', null]]));
    await tap('CODX');
    await flush();
    expect(calls).toHaveLength(0);
    expect(seen.CODX.phase).toBe('idle');
  });

  it('NEGATIVE an empty symbol → ask fires nothing', async () => {
    render(probes([['', D]]));
    await tap('');
    expect(calls).toHaveLength(0);
  });

  it('the source holds no interval and no timeout', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    const src: string = fs.readFileSync(`${root}/src/hooks/useGgTapeRead.ts`, 'utf8');
    expect(src).not.toMatch(/set(Interval|Timeout)/);
    expect(src).not.toMatch(/requestAnimationFrame/);
  });
});

describe('🏷 useGgTapeRead — re-ask and [C2] the session', () => {
  it('a re-ask keeps the SAME-session tape while loading; an unread answer clears it', async () => {
    render(probes([['CODX', D]]));
    await tap('CODX');
    await answer('CODX', { body: body('ok') });
    await tap('CODX');
    expect(seen.CODX.phase).toBe('loading');
    expect(seen.CODX.tape).not.toBeNull();
    expect(seen.CODX.tape!.as_of_et).toBe('10:05');
    await answer('CODX', { body: body('failed', { symbol: 'CODX' }) });
    expect(seen.CODX.phase).toBe('unread');
    expect(seen.CODX.tape).toBeNull();
    expect(seen.CODX.why).toBe('read failed — error');
  });

  it('NEGATIVE an entry of session D read through session D+1 → idle, tape null, why null; ask() removes it — NO tape while loading; the D+1 answer shows', async () => {
    const r = render(probes([['CODX', D]]));
    await tap('CODX');
    await answer('CODX', { body: body('final') });
    expect(seen.CODX.phase).toBe('ok');
    r.rerender(probes([['CODX', D1]]));
    await flush();
    expect(seen.CODX.phase).toBe('idle');
    expect(seen.CODX.tape).toBeNull();
    expect(seen.CODX.why).toBeNull();
    await tap('CODX');
    expect(calls).toHaveLength(2);
    expect(seen.CODX.phase).toBe('loading');
    expect(seen.CODX.tape).toBeNull();
    /* the D read is gone, not parked: back on D it is idle too */
    r.rerender(probes([['CODX', D]]));
    await flush();
    expect(seen.CODX.phase).toBe('idle');
    expect(seen.CODX.tape).toBeNull();
    r.rerender(probes([['CODX', D1]]));
    await answer('CODX', { body: body('ok', { session: D1 }) });
    expect(seen.CODX.phase).toBe('ok');
    expect(seen.CODX.tape!.as_of_et).toBe('10:05');
  });

  it('NEGATIVE an unread entry of session D is not returned on D+1 either', async () => {
    const r = render(probes([['THIN', D]]));
    await tap('THIN');
    await answer('THIN', { body: body('thin') });
    expect(seen.THIN.why).toBe('thin tape — 12 prints');
    r.rerender(probes([['THIN', D1]]));
    await flush();
    expect(seen.THIN.phase).toBe('idle');
    expect(seen.THIN.why).toBeNull();
  });

  it('a body without session is stamped with the asked session', async () => {
    render(probes([['CODX', D]]));
    await tap('CODX');
    const b = body('ok');
    delete b.session;
    await answer('CODX', { body: b });
    expect(seen.CODX.phase).toBe('ok');
  });

  it('NEGATIVE a body of ANOTHER session than the asked one is held under its own session — not drawn here', async () => {
    render(probes([['CODX', D]]));
    await tap('CODX');
    await answer('CODX', { body: body('ok', { session: D1 }) });
    expect(seen.CODX.phase).toBe('idle');
    expect(seen.CODX.tape).toBeNull();
  });

  it('a failure is stamped with the asked session (shown on it)', async () => {
    render(probes([['CODX', D]]));
    await tap('CODX');
    await answer('CODX', { reject: true });
    expect(seen.CODX.phase).toBe('unread');
    expect(seen.CODX.why).toBe(GG_TAPE_WORDS.failed);
  });
});
