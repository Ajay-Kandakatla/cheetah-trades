/* ⬆ GgwMoveTopButton — the Move-to-top button of one 👀 Watch tile (2026-11-29, spec ggwup §3.2 / §4 WP fe).
 * Ajay 2026-11-29: "Also in the watch list I want to have a custom sort like a Move Up button to move something to top".
 * Positives: icon only, the control title / aria-label, the house class, a click hands the name over. NEGATIVES: nothing
 * on the first shown of his rows, on machine rows, on a row not shown; never `disabled`. */
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GgwMoveTopButton } from './GgwMoveTop';
import type { GgwRow, GgwRowAuto } from '../lib/gajjalaWatch';
import btnSrc from './GgwMoveTop.tsx?raw';

/* vitest runs with `css: false` (a `?raw` css import is ''), so the stylesheets are read from disk — jsdom has no layout. */
async function styleSrc(name: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/src/styles/${name}`, 'utf8');
}

const row = (symbol: string, auto: GgwRowAuto | null = null): GgwRow => ({
  symbol, state: 'ok', text: null, from_session: null, as_of_et: null, stale: false, frames: [], rang: [], auto, added_at: null,
});
const NVDA = row('NVDA');
const OMH = row('OMH');
const AMD = row('AMD');
const SEAT = row('AAA', { why: 'aplus' } as unknown as GgwRowAuto);
const POT = row('MMM', { why: 'potential' } as unknown as GgwRowAuto);

describe('⬆ GgwMoveTopButton', () => {
  afterEach(() => cleanup());
  it('icon only, title "Move to top", aria-label "Move OMH to top", class ggw-btn ggw-movetop, enabled; click → onMove("OMH")', () => {
    const onMove = vi.fn();
    const { container } = render(<GgwMoveTopButton row={OMH} shown={[NVDA, OMH, AMD]} onMove={onMove} />);
    const b = container.querySelector('button')!;
    expect(b.textContent).toBe('⬆');
    expect(b.title).toBe('Move to top');
    expect(b.getAttribute('aria-label')).toBe('Move OMH to top');
    expect(b.className).toBe('ggw-btn ggw-movetop');
    expect(b.getAttribute('data-testid')).toBe('ggw-movetop-OMH');
    expect(b.disabled).toBe(false);
    expect(b.hasAttribute('disabled')).toBe(false);
    fireEvent.click(b);
    expect(onMove).toHaveBeenCalledTimes(1);
    expect(onMove).toHaveBeenCalledWith('OMH');
  });
  /* PIN MOVED 2026-11-29 (his pick: make it mine) — machine rows were in this NEGATIVE list; they now carry ⬆. */
  it('NEGATIVE: renders nothing on the first shown his row, on a his row not in shown', () => {
    const cases: Array<[GgwRow, GgwRow[]]> = [
      [NVDA, [NVDA, OMH, AMD]], [AMD, [NVDA, OMH]], [OMH, [OMH, AMD]], [NVDA, [SEAT, NVDA, OMH]],
    ];
    for (const [r, shown] of cases) {
      const { container } = render(<GgwMoveTopButton row={r} shown={shown} onMove={() => {}} />);
      expect(container.innerHTML, r.symbol).toBe('');
      cleanup();
    }
  });
  it('a 🤖 row (🎯 seat / 🤖): icon only, title "Move to top — adds it to your names", same aria-label + class, enabled; click → onMove', () => {
    for (const [r, shown] of [[SEAT, [NVDA, OMH, SEAT]], [POT, [POT]], [SEAT, [SEAT, NVDA]]] as Array<[GgwRow, GgwRow[]]>) {
      const onMove = vi.fn();
      const { container } = render(<GgwMoveTopButton row={r} shown={shown} onMove={onMove} />);
      const b = container.querySelector('button')!;
      expect(b.textContent, r.symbol).toBe('⬆');
      expect(b.title).toBe('Move to top — adds it to your names');
      expect(b.getAttribute('aria-label')).toBe(`Move ${r.symbol} to top`);
      expect(b.className).toBe('ggw-btn ggw-movetop');
      expect(b.disabled).toBe(false);
      fireEvent.click(b);
      expect(onMove).toHaveBeenCalledTimes(1);
      expect(onMove).toHaveBeenCalledWith(r.symbol);
      cleanup();
    }
  });
  it('NEGATIVE: his row never gets the add title', () => {
    const { container } = render(<GgwMoveTopButton row={OMH} shown={[NVDA, OMH, SEAT]} onMove={() => {}} />);
    expect(container.querySelector('button')!.title).toBe('Move to top');
  });
  it('NEGATIVE source: never `disabled=`, never ggw.pickAt', () => {
    expect(btnSrc).not.toMatch(/\bdisabled=/);
    expect(btnSrc).not.toMatch(/saveGgwPickAt|GGW_PICK_AT_KEY|ggw\.pickAt/);
  });
  /* §5.4 2026-11-29: measured on his surface at 430 × 932, his non-first compact tile's `.ggw-actions` ended at 409.5 px
   * against the tile's 408 px right edge with ⬆ in; the spec's one rule (verbatim) brought it to 403.1 px. */
  it('§5.4: the button imports styles/ggwMoveTop.css, which holds exactly the spec rule (phones only, ⬆ only)', async () => {
    const moveTopCss = await styleSrc('ggwMoveTop.css');
    expect(btnSrc).toContain("import '../styles/ggwMoveTop.css';");
    expect(moveTopCss).toContain('@media (max-width: 640px) { .ggw-actions > .ggw-movetop { padding-inline: 0.3rem; } }');
  });
  it('NEGATIVE §5.4: no ⬆ rule outside the phone media query, no other selector, gajjalaWatch.css / ggwFrames.css untouched', async () => {
    const [moveTopCss, watchCss, framesCss] = await Promise.all(
      ['ggwMoveTop.css', 'gajjalaWatch.css', 'ggwFrames.css'].map(styleSrc));
    const rules = moveTopCss.replace(/\/\*[\s\S]*?\*\//g, '').trim();
    expect(rules).toBe('@media (max-width: 640px) { .ggw-actions > .ggw-movetop { padding-inline: 0.3rem; } }');
    expect(rules).not.toMatch(/display|visibility|opacity|disabled/);
    expect(watchCss).not.toMatch(/ggw-movetop/);
    expect(framesCss).not.toMatch(/ggw-movetop/);
  });
});
