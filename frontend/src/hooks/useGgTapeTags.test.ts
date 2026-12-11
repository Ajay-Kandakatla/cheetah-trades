/* 🏷 useGgTapeTags — one GET per commit, chunks of 200, entry life from the served ttl_sec, the owner_only / off latch
 * (2026-12-10, spec tapetags §3.7, WP fe-tags). Ajay 2026-12-10: "May be add tags". Fetch stubbed; Date faked only.
 * Rev 2 (spec tapetap §3.7 [C2]): the hit carries the batched `session`; no session served / a failed batch → null. */
import { act, cleanup, render, waitFor } from '@testing-library/react';
import { createElement, Fragment } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from '../components/__fixtures__/gg_tape_tags_2026_12_10.json';
import { GG_TAPE_CHUNK, GG_TAPE_TTL_MS, _resetGgTapeTagsCache, useGgTapeTags } from './useGgTapeTags';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;
const T0 = Date.UTC(2026, 11, 10, 15, 7, 0);

let calls: string[] = [];
let body: (syms: string[]) => unknown = () => clone(RAW);
let hold: Promise<void> | null = null;
function stub() {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    calls.push(url);
    if (hold) await hold;
    const syms = (new URL(url, 'http://x').searchParams.get('symbols') || '').split(',');
    return { ok: true, status: 200, json: async () => body(syms) } as unknown as Response;
  }));
}
const symsOf = (url: string) => (new URL(url, 'http://x').searchParams.get('symbols') || '').split(',');

const seen: Record<string, unknown> = {};
const sess: Record<string, string | null> = {};
function Probe({ sym }: { sym: string }) {
  const hit = useGgTapeTags(sym);
  seen[sym] = hit.row;
  sess[sym] = hit.session;
  return null;
}
const many = (syms: string[]) => createElement(Fragment, null, ...syms.map((s) => createElement(Probe, { key: s, sym: s })));
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 10)); });

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(T0);
  _resetGgTapeTagsCache();
  body = () => clone(RAW);
  hold = null;
  for (const k of Object.keys(seen)) delete seen[k];
  for (const k of Object.keys(sess)) delete sess[k];
  stub();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  _resetGgTapeTagsCache();
});

describe('🏷 useGgTapeTags', () => {
  it('GG_TAPE_CHUNK equals the served max_symbols (200)', () => {
    expect(GG_TAPE_CHUNK).toBe(RAW.max_symbols);
    expect(GG_TAPE_TTL_MS).toBe(300000);
  });

  it('N mounts in one commit → ONE GET carrying every symbol', async () => {
    render(many(['CODX', 'PMONLY', 'STALE', 'codx']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(calls).toHaveLength(1);
    expect(symsOf(calls[0]).sort()).toEqual(['CODX', 'PMONLY', 'STALE']);
    expect(seen.CODX).not.toBeNull();
  });

  it('201 symbols → two GETs (200 + 1)', async () => {
    const syms = Array.from({ length: 201 }, (_, i) => `S${i}`);
    render(many(syms));
    await waitFor(() => expect(calls.length).toBe(2));
    await settle();
    expect(calls.map((u) => symsOf(u).length).sort((a, b) => a - b)).toEqual([1, 200]);
  });

  it('NEGATIVE a re-render while the GET is in flight asks nothing more', async () => {
    let release!: () => void;
    hold = new Promise<void>((r) => { release = r; });
    const r = render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    r.rerender(many(['CODX']));
    await act(async () => { await Promise.resolve(); });
    expect(calls).toHaveLength(1);
    release();
    await settle();
    expect(calls).toHaveLength(1);
  });

  it('entry life follows the served ttl_sec (60 s): no GET at 59 s, a GET at 60 s', async () => {
    body = () => ({ ...clone(RAW), ttl_sec: 60 });
    const r = render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    vi.setSystemTime(T0 + 59000);
    r.rerender(many(['CODX']));
    await settle();
    expect(calls).toHaveLength(1);
    vi.setSystemTime(T0 + 60000);
    r.rerender(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(2));
  });

  it('a served ttl_sec above 300 is capped at GG_TAPE_TTL_MS', async () => {
    body = () => ({ ...clone(RAW), ttl_sec: 3600 });
    const r = render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    vi.setSystemTime(T0 + GG_TAPE_TTL_MS - 1000);
    r.rerender(many(['CODX']));
    await settle();
    expect(calls).toHaveLength(1);
    vi.setSystemTime(T0 + GG_TAPE_TTL_MS);
    r.rerender(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(2));
  });

  it('NEGATIVE a served ttl_sec of 0 never hammers (falls back to GG_TAPE_TTL_MS)', async () => {
    body = () => ({ ...clone(RAW), ttl_sec: 0 });
    const r = render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    vi.setSystemTime(T0 + 5000);
    r.rerender(many(['CODX']));
    await settle();
    expect(calls).toHaveLength(1);
  });

  for (const state of ['owner_only', 'off'] as const) {
    it(`${state} LATCHES: rows null, and a later mount fires no GET`, async () => {
      body = () => ({ state, rows: {} });
      const r = render(many(['CODX']));
      await waitFor(() => expect(calls.length).toBe(1));
      await settle();
      expect(seen.CODX).toBeNull();
      r.rerender(many(['CODX', 'NEWX']));
      await settle();
      vi.setSystemTime(T0 + GG_TAPE_TTL_MS * 2);
      r.rerender(many(['CODX', 'NEWX', 'THIRD']));
      await settle();
      expect(calls).toHaveLength(1);
      expect(seen.NEWX).toBeNull();
    });
  }

  it('NEGATIVE state error does NOT latch: no rows, and a new symbol is still asked', async () => {
    body = () => ({ state: 'error', reason: 'RuntimeError', rows: {} });
    const r = render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(seen.CODX).toBeNull();
    r.rerender(many(['CODX', 'NEWX']));
    await waitFor(() => expect(calls.length).toBe(2));
    expect(symsOf(calls[1])).toEqual(['NEWX']);
  });

  it('NEGATIVE a rejected fetch → no rows, nothing throws; the failure is not re-asked inside GG_TAPE_TTL_MS', async () => {
    vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => { calls.push(String(u)); throw new Error('down'); }));
    const r = render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(seen.CODX).toBeNull();
    vi.setSystemTime(T0 + 60000);
    r.rerender(many(['CODX']));
    await settle();
    expect(calls).toHaveLength(1);
  });

  it('a symbol the payload does not serve reads null; a served one reads its row', async () => {
    render(many(['CODX', 'ZZZZ']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(seen.ZZZZ).toBeNull();
    expect((seen.CODX as any).pm.text).toBe('🅿️ 40%');
  });

  it('[C2] the hit carries the batched session; the row is 🅿️ only (no tape keys)', async () => {
    render(many(['CODX', 'TAPEONLY']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(sess.CODX).toBe('2026-12-10');
    expect(sess.TAPEONLY).toBe('2026-12-10');
    expect(Object.keys(seen.CODX as object).sort()).toEqual(['pm', 'pm_why']);
    expect((seen.TAPEONLY as any).pm_why).toBe('no float on file');
  });

  it('NEGATIVE [C2] a payload without session → session null (the row still reads)', async () => {
    body = () => { const p = clone(RAW); delete p.session; return p; };
    render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(seen.CODX).not.toBeNull();
    expect(sess.CODX).toBeNull();
  });

  it('NEGATIVE [C2] a failed batch → row null AND session null', async () => {
    vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
      calls.push(String(u));
      return { ok: false, status: 500, json: async () => clone(RAW) } as unknown as Response;
    }));
    render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(seen.CODX).toBeNull();
    expect(sess.CODX).toBeNull();
  });

  it('NEGATIVE a stray tape / tape_why on a batched row is not read into the row', async () => {
    body = () => {
      const p = clone(RAW);
      p.rows.CODX.tape = { as_of_et: '10:00', read_at: 1, n: 1, final: false, notes: [], tags: [] };
      p.rows.CODX.tape_why = 'no prints yet';
      return p;
    };
    render(many(['CODX']));
    await waitFor(() => expect(calls.length).toBe(1));
    await settle();
    expect(Object.keys(seen.CODX as object).sort()).toEqual(['pm', 'pm_why']);
  });
});
