/* 2026-12-30 UI fixes — the stylesheet halves (jsdom draws no layout): the ⤢ that stays put (D), the Hot sectors heading on
 * the phone (E-i), the chart footer that never prints over the bar-time note (E-ii). Geometry itself was measured in Chrome. */
import { describe, expect, it } from 'vitest';

async function readSource(rel: string): Promise<string> {
  const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  return (fs.default || fs).readFileSync(`${(globalThis as any).process.cwd()}/${rel}`, 'utf8');
}

const bare = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '');
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const body = (src: string, sel: string): string | null =>
  bare(src).match(new RegExp(`(?:^|[}{;,])\\s*${esc(sel)}\\s*(?:,[^{}]*)?\\{([^}]*)\\}`))?.[1] ?? null;
const T = '.ggw-grid--fit:not(.ggw-grid--stretch) .ggw-tile--one';
const orderOf = (src: string, cls: string): number => Number(body(src, `${T} .ggw-actions > .${cls}`)?.match(/order:\s*(-?\d+)/)?.[1] ?? 0);

describe('D — ⤢ never moves, ✕ never beside it', () => {
  /* the group is right-anchored: only what is drawn LEFT of ⤢ may appear on hover */
  const safe = (src: string): boolean => {
    const st = orderOf(src, 'ggw-stretch-btn'), dr = orderOf(src, 'ggw-drawer-btn'), rm = orderOf(src, 'ggw-remove');
    return [orderOf(src, 'ggw-tv'), orderOf(src, 'ggw-yahoo'), 0].every((o) => o < st) && st < dr && dr < rm;
  };
  it('hover-only buttons order before ⤢; ⋯ sits between ⤢ and ✕; ✕ has a left margin; inside the mouse-only media query', async () => {
    const src = await readSource('src/styles/ggwFrames.css');
    expect(safe(src)).toBe(true);
    expect(body(src, `${T} .ggw-actions > .ggw-remove`)).toMatch(/margin-left:\s*0\.6rem/);
    const mq = src.indexOf('@media (min-width: 641px) and (hover: hover)');
    expect(mq).toBeGreaterThan(-1);
    expect(src.search(/\border:\s*-?\d/)).toBeGreaterThan(mq);
  });
  it('a narrow tile cuts the group at its left, never ⤢ ⋯ ✕', async () => {
    const g = body(await readSource('src/styles/ggwFrames.css'), `${T} .ggw-tile-head > .ggw-actions`)!;
    expect(g).toMatch(/justify-content:\s*flex-end/);
    expect(g).toMatch(/overflow:\s*clip/);
  });
  it('NEGATIVE: the old sheet (no order) and hover buttons after ⤢ both fail; the ⤢ view itself is not reordered', async () => {
    expect(safe('')).toBe(false);
    const src = await readSource('src/styles/ggwFrames.css');
    expect(safe(src.replace('{ order: -1; }', '{ order: 2; }'))).toBe(false);
    const ordered = bare(src).split('}').filter((r) => /\border:\s*-?\d/.test(r));
    expect(ordered).toHaveLength(4);
    for (const r of ordered) expect(r).toContain(':not(.ggw-grid--stretch)');
  });
});

describe('E — text stays inside its box on the phone', () => {
  it('E-i: the Hot sectors heading wraps at ≤640px; NEGATIVE: the shared .hs-head (table heads) stays on one line', async () => {
    const src = await readSource('src/styles.css');
    expect(src).toContain('@media (max-width: 640px) { .hs > .hs-head { white-space: normal; } }');
    expect(body(src, '.hs-head')).toMatch(/white-space:\s*nowrap/);
    expect(bare(src)).not.toMatch(/\{\s*\.hs-head\s*\{\s*white-space:\s*normal/);
  });
  it('E-ii: the footer and its button keep their width, the note gives way; NEGATIVE: a toolbar without the footer is untouched', async () => {
    const src = await readSource('src/styles/ggwVpRefresh.css');
    expect(body(src, '.tvc-toolbar .ggw-vp-foot')).toMatch(/flex:\s*0 0 auto/);
    expect(body(src, '.ggw-vp-foot .ggw-vp-btn')).toMatch(/flex:\s*none/);
    const st = body(src, '.tvc-toolbar .ggw-vp-foot ~ .tvc-stamp')!;
    for (const re of [/flex:\s*0 1 auto/, /min-width:\s*0/, /overflow:\s*hidden/, /text-overflow:\s*ellipsis/]) expect(st).toMatch(re);
    expect(body(src, '.tvc-toolbar .tvc-stamp')).toBeNull();
    expect(body(src, '.tvc-stamp')).toBeNull();
    expect(body(await readSource('src/styles/tvc.css'), '.tvc-stamp')).toMatch(/flex:\s*0 0 auto/);
  });
});
