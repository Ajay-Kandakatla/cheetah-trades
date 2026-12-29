/* useGgwListPhase — the PASSIVE read of the ➕/➖ list phase (tvchart rev 2 §3.4 [C6b, P4], fe-lib, 2026-12-06).
 * The ⇄ TV chip learns "owner" from it without starting the list GET. NEGATIVES: mounting it makes ZERO fetches; an
 * owner_only answer reads `hidden`; the file only GAINED lines (nothing else moved). */
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { loadGgwList, resetGgwList, useGgwListPhase } from './ggWatchList';

const LABELS = { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Remove {sym}' };
let fetchSpy: ReturnType<typeof vi.fn>;
const serve = (body: unknown) => {
  fetchSpy = vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(body) }));
  vi.stubGlobal('fetch', fetchSpy);
};

beforeEach(() => { resetGgwList(); });
afterEach(() => { vi.unstubAllGlobals(); resetGgwList(); });

describe('useGgwListPhase', () => {
  it('NEGATIVE: mounting it makes ZERO fetches and reads idle', () => {
    serve({ state: 'ok', symbols: [], labels: LABELS });
    const { result } = renderHook(() => useGgwListPhase());
    expect(result.current).toBe('idle');
    expect(fetchSpy).not.toHaveBeenCalled();
  });
  it('after loadGgwList() answers ok it reads ok', async () => {
    serve({ state: 'ok', symbols: ['OMH'], labels: LABELS });
    const { result } = renderHook(() => useGgwListPhase());
    await act(async () => { await loadGgwList(); });
    expect(result.current).toBe('ok');
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });
  it('NEGATIVE: an owner_only answer → hidden', async () => {
    serve({ state: 'owner_only', reason: 'r', title: 't' });
    const { result } = renderHook(() => useGgwListPhase());
    await act(async () => { await loadGgwList(); });
    expect(result.current).toBe('hidden');
  });
  it('NEGATIVE: the diff of ggWatchList.ts is additions only (but the silent catch, 2026-12-29), and the one export is appended at the end', async () => {
    const src = (await import('./ggWatchList.ts?raw')).default as string;
    expect(src.trimEnd().endsWith('}')).toBe(true);
    expect(src.lastIndexOf('export function useGgwListPhase')).toBeGreaterThan(src.lastIndexOf('export function useGgwList()'));
    const cpName = 'node:child_process';                 // loaded by name: the project carries no node types
    let diff = '';
    try {
      const { execFileSync } = await import(/* @vite-ignore */ cpName);
      const cwd = (globalThis as unknown as { process: { cwd: () => string } }).process.cwd();   // vitest root = frontend/
      diff = execFileSync('git', ['diff', '--no-color', '-U0', 'HEAD', '--', 'src/lib/ggWatchList.ts'], { cwd, encoding: 'utf8' });
    } catch { return; }                                   // no git here (a CI tarball): the source checks above still ran
    const removed = diff.split('\n').filter((l) => l.startsWith('-') && !l.startsWith('---'));
    /* PIN MOVED 2026-12-29 (acceptance checks, 1a): a failed save must say so, so this one silent line goes; nothing else may */
    expect(removed.filter((l) => l !== '-    .catch(() => { patch({ msg: null }); })')).toEqual([]);
  });
});
