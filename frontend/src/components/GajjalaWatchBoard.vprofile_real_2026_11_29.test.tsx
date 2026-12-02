/* 📊 👀 Gajjala's Watch — the volume profile over the REAL payload (2026-11-29, spec vprofile rev 2 §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view".
 * Reads the JSON the backend writes through the real `payload.build` (backend/scripts/watch_vprofile_probe_2026_11_29.py
 * --fixture --write → __fixtures__/gajjala_watch_vprofile_2026_11_29.json: AKAN + FTHM from real cached bars, session
 * 2026-11-27, plus a synthetic PREVMISS row). AKAN's 5-min tile draws rows, the ▼ marker (rows under its 11-27 range) and
 * the POC line; FTHM (sub-$1) draws distinct rows; PREVMISS's row title carries the served previous-session-missing
 * words. NEGATIVE: the body is NaN-free. Until the JSON exists this file reports itself as waiting (skipped), never green
 * on nothing (the 11-23 real-payload pattern). */
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import GajjalaWatchBoard from './GajjalaWatchBoard';

const FIXTURE = 'src/components/__fixtures__/gajjala_watch_vprofile_2026_11_29.json';
async function readFixture(): Promise<any> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const path = `${(globalThis as any).process?.cwd?.() || '.'}/${FIXTURE}`;
  return fs.existsSync(path) ? JSON.parse(fs.readFileSync(path, 'utf8')) : null;
}
const REAL: any = await readFixture();

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
async function mount(board: any) {
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => clone(board) }) as unknown as Response));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 4; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  return r;
}
const row = (s: string) => (REAL.rows as any[]).find((r) => r.symbol === s);
const frameEl = (c: ParentNode, s: string, tf = '5m') => c.querySelector(`[data-testid="ggw-frame-${s}-${tf}"]`) as HTMLElement | null;

beforeEach(() => { vi.useFakeTimers(); vi.stubGlobal('localStorage', memStorage()); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe.skipIf(!REAL)('📊 the real 2026-11-29 profile payload (backend payload.build → JSON)', () => {
  it('NEGATIVE the body is NaN-free; AKAN / FTHM / PREVMISS are served with a block; info.vprofile_text served', () => {
    expect(/NaN|Infinity/.test(JSON.stringify(REAL))).toBe(false);
    for (const s of ['AKAN', 'FTHM', 'PREVMISS']) expect(row(s)?.vprofile, s).toBeTruthy();
    expect(typeof REAL.info?.vprofile_text).toBe('string');
  });
  it("AKAN's 5-min tile draws rows and the POC line, no ▲ / ▼ (stretch to fit)", async () => {
    const { container } = await mount(REAL);
    const f = frameEl(container, 'AKAN')!;
    expect(f).not.toBeNull();
    expect(f.querySelectorAll('.ggw-vp g[data-vp-row]').length).toBeGreaterThan(0);
    // PIN MOVED 2026-11-29 (his pick: stretch to fit) — the scale widens to the whole profile: nothing is off the chart.
    expect(f.querySelector('.ggw-vp text[data-vp-off]')).toBeNull();
    expect(f.querySelector('.ggw-vp line[data-vp-poc-line]')).not.toBeNull();
  });
  it('FTHM (sub-$1) draws distinct rows', async () => {
    const { container } = await mount(REAL);
    const f = frameEl(container, 'FTHM')!;
    expect(f).not.toBeNull();
    const ys = Array.from(f.querySelectorAll('.ggw-vp g[data-vp-row] > rect[data-vp-side="sell"]')).map((r) => r.getAttribute('y'));
    expect(ys.length).toBeGreaterThan(1);
    expect(new Set(ys).size).toBe(ys.length);
  });
  it("PREVMISS's row title carries the served previous-session-missing words", async () => {
    const served = row('PREVMISS').vprofile;
    expect(served.prev_missing).toBe(true);
    const words = (served.title as string).split('\n').find((l: string) => l.includes(served.prev_session));
    expect(words).toBeTruthy();
    const { container } = await mount(REAL);
    const f = frameEl(container, 'PREVMISS')!;
    expect(f).not.toBeNull();
    const t = f.querySelector('.ggw-vp g[data-vp-row] > title')!.textContent!;
    expect(t).toContain(words!);
  });
});
