/* 🎯 👀 GG's own entry on the Watch card — the SEAM on the FE side: the golden the backend writes through the REAL
 * `payload.build` (backend/scripts/watch_gg_entry_probe_2026_12_02.py --fixture --write →
 * src/lib/__fixtures__/ggwGgEntry.golden.json, seven names) rendered through the REAL GajjalaWatchBoard
 * (spec ggentry rev 2 §4.5 step 7, package `seam`, 2026-12-02).
 * Ajay 2026-12-02: "Like stem for example looks really good  to enter but pull back is what GG rules say.. Show me GG
 * based entry atleast  So I stay away".
 * The chip prints the served text on the five names with a block; each of the three frames draws the served lines with
 * the served labels; the ⤢ view shows them too; every chip sits in a `.ggw-prov` row (never the wrapping head).
 * NEGATIVE: the two names without a block render no chip and no GG line; the body is NaN-free; the two served tones
 * are members of the CmLineTone union (green = the positive variable). No word is typed here: every expected string
 * is read from the golden. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import golden from '../lib/__fixtures__/ggwGgEntry.golden.json';
import { toneColor, type CmLineTone } from '../lib/chartMaps';
import { GGW_FRAMES_KEY, GGW_STRETCH_FRAMES_KEY } from '../lib/ggwFrames';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));   // the live bus is not under test here

import GajjalaWatchBoard from './GajjalaWatchBoard';

const GOLD = golden as any;
const TFS = ['1m', '5m', '15m'];
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const rowOf = (s: string) => (GOLD.rows as any[]).find((r) => r.symbol === s);
const WITH = (GOLD.rows as any[]).filter((r) => r.gg_entry).map((r) => r.symbol as string);
const WITHOUT = (GOLD.rows as any[]).filter((r) => r.state === 'ok' && !r.gg_entry).map((r) => r.symbol as string);
const ggLines = (s: string, tf: string) => ((rowOf(s).frames as any[]).find((f) => f.tf === tf)?.tile?.lines || [])
  .filter((l: any) => l.src === 'gg');
const GG_TONES = Array.from(new Set((GOLD.rows as any[]).flatMap((r) => (r.frames as any[])
  .flatMap((f) => (f.tile?.lines || []).filter((l: any) => l.src === 'gg' && l.kind === 'trigger').map((l: any) => l.tone)))));

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
function memStorage(seed: Record<string, string> = {}): Storage {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
async function mount(board: any, frames: string | null = TFS.join(',')) {
  vi.stubGlobal('localStorage', memStorage(frames ? { [GGW_FRAMES_KEY]: frames, [GGW_STRETCH_FRAMES_KEY]: frames } : {}));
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
const texts = (el: ParentNode | null) => (el ? Array.from(el.querySelectorAll('text')).map((t) => t.textContent || '') : []);
const ggSvgLines = (el: ParentNode | null) => (el ? Array.from(el.querySelectorAll('line[data-tone]'))
  .filter((l) => ['gg_enter', 'gg_level'].includes(l.getAttribute('data-tone') || '')) : []);

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('🎯 the golden (backend payload.build → JSON)', () => {
  it('NEGATIVE the body is NaN-free; five names carry a block, two do not', () => {
    expect(/NaN|Infinity/.test(JSON.stringify(GOLD))).toBe(false);
    expect(WITH).toEqual(['STEM', 'SRTM', 'KFLY', 'OMH', 'TWOP']);
    expect(WITHOUT).toEqual(['INVD', 'NORD']);
  });
  it('both served trigger tones are CmLineTone members; gg_enter is the positive green, gg_level its own muted case', async () => {
    expect(GG_TONES.sort()).toEqual(['gg_enter', 'gg_level']);
    const src = await readSource('src/lib/chartMaps.ts');
    const code = src.split('\n').filter((l) => !l.trim().startsWith('//')).join('\n');
    const union = /export type CmLineTone\s*=([^;]+);/.exec(code)![1];
    for (const t of GG_TONES) expect(union).toContain(`'${t}'`);
    expect(toneColor('gg_enter' as CmLineTone)).toBe('var(--positive, #22c55e)');
    expect(toneColor('gg_level' as CmLineTone)).toBe('var(--text-muted, #94a3b8)');
  });
});

describe('🎯 the real board draws what is served', () => {
  it('the chip prints the served text, tone, state and title — inside a .ggw-prov row, never the head', async () => {
    const { container } = await mount(GOLD);
    for (const s of WITH) {
      const e = rowOf(s).gg_entry;
      const t = tileEl(container, s);
      expect(t, s).not.toBeNull();
      const chip = t!.querySelector(`[data-testid="ggw-ggentry-${s}"]`) as HTMLElement;
      expect(chip, s).not.toBeNull();
      expect(chip.textContent).toBe(e.text);
      expect(chip.getAttribute('title')).toBe(e.title);
      expect(chip.getAttribute('data-tone')).toBe(e.tone);
      expect(chip.getAttribute('data-state')).toBe(e.state);
      expect(chip.parentElement!.classList.contains('ggw-prov')).toBe(true);
      expect(chip.closest('.ggw-tile-head')).toBeNull();
    }
    expect(container.querySelectorAll('.ggw-ggentry')).toHaveLength(WITH.length);
  });

  it('each of the three frames draws the served GG lines with the served labels, character for character', async () => {
    const { container } = await mount(GOLD);
    for (const s of WITH) {
      for (const tf of TFS) {
        const svg = frameSvg(tileEl(container, s), tf);
        expect(svg, `${s} ${tf}`).not.toBeNull();
        const served = ggLines(s, tf);
        expect(served.length, `${s} ${tf}`).toBeGreaterThan(0);
        const gutter = texts(svg);
        for (const l of served) expect(gutter, `${s} ${tf} ${l.label}`).toContain(l.label);
        const trig = served.filter((l: any) => l.kind === 'trigger').map((l: any) => l.tone).sort();
        expect(ggSvgLines(svg).map((l) => l.getAttribute('data-tone')).sort(), `${s} ${tf}`).toEqual(trig);
        expect(svg!.querySelectorAll('line[data-tone="stop"]').length).toBeGreaterThanOrEqual(
          served.filter((l: any) => l.kind === 'stop').length);
      }
    }
  });

  it('the default board (no saved frames) still draws the lines on its 5-min chart', async () => {
    const { container } = await mount(GOLD, null);
    const svg = frameSvg(tileEl(container, 'STEM'), '5m');
    expect(svg).not.toBeNull();
    for (const l of ggLines('STEM', '5m')) expect(texts(svg)).toContain(l.label);
  });

  it('⤢ the stretched view shows the same chip and the same labels on every frame', async () => {
    await mount(GOLD);
    for (const s of ['TWOP', 'KFLY']) {
      fireEvent.click(screen.getByTestId(`ggw-stretch-btn-${s}`));
      const root = document.querySelector('[data-testid="ggw-stretch"]') as HTMLElement;
      expect(root, s).not.toBeNull();
      const chip = root.querySelector(`[data-testid="ggw-ggentry-${s}"]`) as HTMLElement;
      expect(chip.textContent).toBe(rowOf(s).gg_entry.text);
      expect(chip.parentElement!.classList.contains('ggw-prov')).toBe(true);
      for (const tf of TFS) {
        const svg = frameSvg(root, tf);
        expect(svg, `${s} ⤢ ${tf}`).not.toBeNull();
        for (const l of ggLines(s, tf)) expect(texts(svg), `${s} ⤢ ${tf}`).toContain(l.label);
      }
      fireEvent.click(screen.getByTestId('ggw-unstretch'));
    }
  });

  it('the two-pair card: the second (ctx) pair is drawn too — both looks on one chart', async () => {
    const { container } = await mount(GOLD);
    const svg = frameSvg(tileEl(container, 'TWOP'), '5m');
    expect(ggSvgLines(svg).map((l) => l.getAttribute('data-tone')).sort()).toEqual(['gg_enter', 'gg_level']);
  });
});

describe('🎯 NEGATIVE: names without a block look exactly as before', () => {
  it('no chip, no .ggw-ggentry row, no GG line and no GG label on any frame', async () => {
    const { container } = await mount(GOLD);
    const labels = (GOLD.rows as any[]).flatMap((r) => (r.frames as any[]).flatMap((f) => (f.tile?.lines || [])
      .filter((l: any) => l.src === 'gg').map((l: any) => l.label as string)));
    for (const s of WITHOUT) {
      const t = tileEl(container, s);
      expect(t, s).not.toBeNull();
      expect(t!.querySelector(`[data-testid="ggw-ggentry-${s}"]`)).toBeNull();
      expect(t!.querySelector(`[data-testid="ggw-ggentry-line-${s}"]`)).toBeNull();
      expect(t!.querySelector('.ggw-ggentry')).toBeNull();
      for (const tf of TFS) {
        const svg = frameSvg(t, tf);
        expect(svg, `${s} ${tf}`).not.toBeNull();
        expect(ggSvgLines(svg)).toHaveLength(0);
        for (const lb of labels) expect(texts(svg)).not.toContain(lb);
      }
    }
  });

  it('the same board with every gg_entry key and GG line stripped renders no chip and no GG line anywhere', async () => {
    const bare = clone(GOLD);
    for (const r of bare.rows) {
      delete r.gg_entry;
      for (const f of r.frames) f.tile.lines = (f.tile.lines || []).filter((l: any) => l.src !== 'gg');
    }
    const { container } = await mount(bare);
    expect(container.querySelectorAll('.ggw-ggentry')).toHaveLength(0);
    expect(ggSvgLines(container)).toHaveLength(0);
  });
});
