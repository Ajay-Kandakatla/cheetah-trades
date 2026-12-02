/* 📍 👀 Pullback lines on the Watch — the REAL payload through the REAL board (spec pblines rev 5 §4.7, WP be-probe,
 * 2026-12-02). Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch lists.. Like
 * after pull backs like now line vs Better entries based on the AMD or ICT type of logic please".
 *
 * The fixture is written by the backend through the REAL builders (backend/scripts/watch_pb_lines_probe_2026_12_02.py
 * watch_fixture → build.tile_update(…, pb=True) → payload.build; GG's seven fixture names + one AMD name), never by
 * hand. With no stored choice (📍 ON by default) every FVG / AMD name draws its served `alt_entry` lines on each frame
 * BESIDE GG's own lines; the closed 📍 fold prints the served rows; the ⓘ prints the served rule. NEGATIVE: the
 * no-pullback names draw none; unticking ▾ 📍 removes ONLY the teal lines (GG's stay); the body is NaN-free. 🔴 Outside
 * Gajjala's playbook; display only; UNMEASURED. No word is typed here: every expected string is read from the fixture. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_pb_lines_2026_12_02.json';
import { GGW_FRAMES_KEY, GGW_STRETCH_FRAMES_KEY } from '../lib/ggwFrames';
import { GGW_PB_KEY, GGW_PB_SRC, GGW_PB_TONE } from '../lib/ggwPbLines';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));   // the live bus is not under test here

import GajjalaWatchBoard from './GajjalaWatchBoard';

const FX = fixture as any;
const TFS = ['1m', '5m', '15m'];
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const rowOf = (s: string) => (FX.rows as any[]).find((r) => r.symbol === s);
const WITH = (FX.rows as any[]).filter((r) => r.pb_lines).map((r) => r.symbol as string);
const WITHOUT = (FX.rows as any[]).filter((r) => r.state === 'ok' && !r.pb_lines).map((r) => r.symbol as string);
const servedLines = (s: string, tf: string, src: string) => ((rowOf(s).frames as any[]).find((f) => f.tf === tf)?.tile?.lines || [])
  .filter((l: any) => l.src === src);

function memStorage(seed: Record<string, string> = {}): Storage & { peek: (k: string) => string | null } {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, peek: (k: string) => (m.has(k) ? m.get(k)! : null),
  } as Storage & { peek: (k: string) => string | null };
}
let store: ReturnType<typeof memStorage>;
async function mount(board: any, seed: Record<string, string> = {}) {
  const frames = TFS.join(',');
  store = memStorage({ [GGW_FRAMES_KEY]: frames, [GGW_STRETCH_FRAMES_KEY]: frames, ...seed });
  vi.stubGlobal('localStorage', store);
  vi.stubGlobal('EventSource', class {});
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
  vi.stubGlobal('fetch', vi.fn(async (url: string) => (String(url).includes('gajjala_watch') || String(url).includes('gajjala-watch')
    ? { ok: true, status: 200, json: async () => clone(board) }
    : { ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 4; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  return r;
}
const tileEl = (c: ParentNode, s: string) => c.querySelector(`[data-testid="ggw-tile-${s}"]`) as HTMLElement | null;
const frameSvg = (root: ParentNode | null, tf: string) => (root ? root.querySelector(`.ggw-frame[data-tf="${tf}"] svg`) : null);
const toneLines = (el: ParentNode | null, tones: string[]) => (el ? Array.from(el.querySelectorAll('line[data-tone]'))
  .filter((l) => tones.includes(l.getAttribute('data-tone') || '')) : []);
const pbLinesOn = (el: ParentNode | null) => toneLines(el, [GGW_PB_TONE]);
const ggLinesOn = (el: ParentNode | null) => toneLines(el, ['gg_enter', 'gg_level']);

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('📍 the fixture (backend → JSON, real builders)', () => {
  it('NEGATIVE the body is NaN-free; five names carry a block (4 FVG + the AMD name), three do not', () => {
    expect(/NaN|Infinity/.test(JSON.stringify(FX))).toBe(false);
    expect(WITH.sort()).toEqual(['AMDL', 'INVD', 'SRTM', 'STEM', 'TWOP']);
    expect(WITHOUT.sort()).toEqual(['KFLY', 'NORD', 'OMH']);
    const kinds = (rowOf('AMDL').pb_lines.rows as any[]).map((r) => r.kind);
    expect(kinds).toContain('amd');
    for (const s of WITH) for (const tf of TFS) {
      for (const l of servedLines(s, tf, GGW_PB_SRC)) {
        expect(l.tone).toBe(GGW_PB_TONE);
        expect(l.ctx).toBe(true);
      }
    }
  });
});

describe('📍 the real board draws what is served (storage absent → ON by default)', () => {
  it('each FVG / AMD name draws its alt_entry lines on every frame AND keeps its GG lines', async () => {
    const { container } = await mount(FX);
    expect(store.peek(GGW_PB_KEY)).toBeNull();
    for (const s of WITH) {
      for (const tf of TFS) {
        const svg = frameSvg(tileEl(container, s), tf);
        expect(svg, `${s} ${tf}`).not.toBeNull();
        const pb = servedLines(s, tf, GGW_PB_SRC);
        expect(pb.length, `${s} ${tf}`).toBeGreaterThan(0);
        expect(pbLinesOn(svg).length, `${s} ${tf}`).toBe(pb.length);
        const gg = servedLines(s, tf, 'gg').filter((l: any) => l.kind === 'trigger');
        expect(ggLinesOn(svg).length, `${s} ${tf} GG`).toBe(gg.length);
      }
    }
  });

  it('the closed 📍 fold prints the served title and rows verbatim; the ⓘ prints the served rule', async () => {
    const { container } = await mount(FX);
    for (const s of WITH) {
      const fold = tileEl(container, s)!.querySelector(`[data-testid="ggw-pb-fold-${s}"]`) as HTMLDetailsElement;
      expect(fold, s).not.toBeNull();
      expect(fold.open).toBe(false);
      const rows = Array.from(fold.querySelectorAll('[data-testid="ggw-pb-row"]')).map((p) => p.textContent);
      expect(rows).toEqual((rowOf(s).pb_lines.rows as any[]).map((r) => r.text));
      expect(fold.querySelector('[data-testid="ggw-pb-title"]')!.textContent).toBe(rowOf(s).pb_lines.title);
    }
    expect(screen.getByTestId('ggw-info-pb').textContent).toBe(FX.info.pb_text);
    fireEvent.click(screen.getByTestId('ggw-frames-btn'));
    const box = screen.getByTestId('ggw-frames-pblines') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.closest('label')!.textContent).toContain(FX.info.pb_toggle.label);
    expect(box.closest('label')!.getAttribute('title')).toBe(FX.info.pb_toggle.title);
  });

  it('⤢ the stretched view draws the same 📍 lines on every frame', async () => {
    await mount(FX);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AMDL'));
    const root = document.querySelector('[data-testid="ggw-stretch"]') as HTMLElement;
    expect(root).not.toBeNull();
    for (const tf of TFS) expect(pbLinesOn(frameSvg(root, tf)).length, tf).toBe(servedLines('AMDL', tf, GGW_PB_SRC).length);
  });
});

describe('📍 NEGATIVE', () => {
  it('KFLY / OMH / NORD draw no alt_entry line and no fold', async () => {
    const { container } = await mount(FX);
    for (const s of WITHOUT) {
      const t = tileEl(container, s);
      expect(t, s).not.toBeNull();
      expect(t!.querySelector(`[data-testid="ggw-pb-fold-${s}"]`)).toBeNull();
      for (const tf of TFS) expect(pbLinesOn(frameSvg(t, tf)), `${s} ${tf}`).toHaveLength(0);
    }
  });

  it('untick ▾ 📍 → no alt_entry line and no fold anywhere; GG lines stay; the choice is stored', async () => {
    const { container } = await mount(FX);
    const before = ggLinesOn(container).length;
    expect(before).toBeGreaterThan(0);
    fireEvent.click(screen.getByTestId('ggw-frames-btn'));
    fireEvent.click(screen.getByTestId('ggw-frames-pblines'));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(pbLinesOn(container)).toHaveLength(0);
    expect(container.querySelectorAll('[data-testid^="ggw-pb-fold-"]')).toHaveLength(0);
    expect(ggLinesOn(container).length).toBe(before);
    expect(store.peek(GGW_PB_KEY)).toBe('0');
  });

  it('a stored "0" → nothing 📍 drawn from the first paint; GG lines still drawn', async () => {
    const { container } = await mount(FX, { [GGW_PB_KEY]: '0' });
    expect(pbLinesOn(container)).toHaveLength(0);
    expect(ggLinesOn(container).length).toBeGreaterThan(0);
  });
});
