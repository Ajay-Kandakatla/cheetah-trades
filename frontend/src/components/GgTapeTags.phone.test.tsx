/* 🏷 GG tape + premarket tags on the phone (2026-12-10, spec tapetags §3.7 [C11], WP fe-tags).
 * Ajay 2026-12-10: "May be add tags".
 *
 * jsdom has no layout: SOURCE guards on the new stylesheet (the GajjalaBoard.phone.test.tsx pattern). Every new box
 * carries min-width: 0 + max-width: 100%; text wraps; nothing fixed-width. [C11] the CSS sets NO height / min-height /
 * max-height and touches no `.ggw-tile`, `.ggw-charts` or `.ggw-frame` selector — an open fold grows its card's row and
 * the chart keeps its floor. Each matcher bites a planted bad stylesheet in memory. The b-word (built by parts) is in
 * none of the new files.
 * Rev 2 (spec tapetap §3.7): the matchers cover `.gg-tt-read` ("Read tape") and `.gg-tt-loading` ("reading the tape…");
 * the b-word and e-mail guards cover useGgTapeRead.ts, its test and the read fixture. */
import { describe, expect, it } from 'vitest';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const CSS = 'src/styles/ggTapeTags.css';
const NEW_FILES = [
  'src/lib/ggTapeTags.ts', 'src/hooks/useGgTapeTags.ts', 'src/components/GgTapeTags.tsx', CSS,
  'src/components/__fixtures__/gg_tape_tags_2026_12_10.json', 'src/components/GgTapeTags.test.tsx',
  'src/components/GgTapeTags.mounts.test.tsx', 'src/components/GgTapeTags.phone.test.tsx', 'src/hooks/useGgTapeTags.test.ts',
  'src/hooks/useGgTapeRead.ts', 'src/hooks/useGgTapeRead.test.ts', 'src/components/__fixtures__/gg_tape_read_2026_12_10.json',
];

type Rule = { sel: string; decl: string };
function rules(src: string): Rule[] {
  const noComments = src.replace(/\/\*[\s\S]*?\*\//g, '');
  const out: Rule[] = [];
  const re = /([^{}]+)\{([^}]*)\}/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(noComments))) out.push({ sel: m[1].trim(), decl: m[2] });
  return out;
}
/** A box rule = one that sets display, flex or padding/margin (a layout box), or names a new gg-tt box class. */
const BOX = /^\.gg-tt(--head|--card|--drawer|-fold|-chips|-item|-line|-chip|-info|-read|-loading)?$/;
function boxProblems(src: string): string[] {
  const bad: string[] = [];
  for (const r of rules(src)) {
    for (const sel of r.sel.split(',').map((s) => s.trim())) {
      if (!BOX.test(sel)) continue;
      if (!/min-width:\s*0\b/.test(r.decl)) bad.push(`${sel}: no min-width 0`);
      if (!/max-width:\s*100%/.test(r.decl)) bad.push(`${sel}: no max-width 100%`);
    }
  }
  return bad;
}
function heightProblems(src: string): string[] {
  const bad: string[] = [];
  for (const r of rules(src)) {
    if (/(^|[;\s{])(min-|max-)?height\s*:/.test(r.decl)) bad.push(`${r.sel}: sets a height`);
    if (/\.ggw-tile|\.ggw-charts|\.ggw-frame/.test(r.sel)) bad.push(`${r.sel}: touches a Watch box`);
  }
  return bad;
}
function fixedWidth(src: string): string[] {
  const bad: string[] = [];
  for (const r of rules(src)) {
    for (const m of r.decl.matchAll(/(^|[;\s])(width|min-width|max-width|flex-basis)\s*:\s*([^;]+)/g)) {
      const v = m[3].trim();
      if (!/^(0|100%|auto|none)$/.test(v)) bad.push(`${r.sel}: ${m[2]} ${v}`);
    }
  }
  return bad;
}

describe('📱 🏷 the new stylesheet at 430 px', () => {
  it('every new box carries min-width: 0 and max-width: 100%', async () => {
    const src = await readSource(CSS);
    expect(rules(src).filter((r) => r.sel.split(',').some((s) => BOX.test(s.trim()))).length).toBeGreaterThanOrEqual(10);
    expect(boxProblems(src)).toEqual([]);
  });
  it('rev 2: the "Read tape" button and the "reading the tape…" line each have their own box rule', async () => {
    const src = await readSource(CSS);
    for (const sel of ['.gg-tt-read', '.gg-tt-loading']) expect(rules(src).some((r) => r.sel === sel), sel).toBe(true);
  });
  it('NEGATIVE a planted .gg-tt-read / .gg-tt-loading without the box rules fails the matcher', () => {
    expect(boxProblems('.gg-tt-read { padding: 0; max-width: 100%; }')).toEqual(['.gg-tt-read: no min-width 0']);
    expect(boxProblems('.gg-tt-loading { min-width: 0; }')).toEqual(['.gg-tt-loading: no max-width 100%']);
  });
  it('NEGATIVE a planted height on the new boxes fails the matcher', () => {
    expect(heightProblems('.gg-tt-read { height: 1.5rem; }')).toHaveLength(1);
    expect(heightProblems('.gg-tt-loading { min-height: 1rem; }')).toHaveLength(1);
  });
  it('NEGATIVE a planted box without min-width 0 fails the matcher', () => {
    expect(boxProblems('.gg-tt-fold { display: flex; max-width: 100%; }')).toEqual(['.gg-tt-fold: no min-width 0']);
  });

  it('text wraps: the chips, the fold and its lines are white-space normal + overflow-wrap anywhere', async () => {
    const src = await readSource(CSS);
    for (const sel of ['.gg-tt-chip', '.gg-tt-fold', '.gg-tt-line']) {
      const r = rules(src).find((x) => x.sel === sel);
      expect(r, sel).toBeTruthy();
      expect(r!.decl).toMatch(/white-space:\s*normal/);
      expect(r!.decl).toMatch(/overflow-wrap:\s*anywhere/);
    }
    expect(src).not.toMatch(/white-space:\s*nowrap/);
  });

  it('the fold is a wrapping flex block', async () => {
    const r = rules(await readSource(CSS)).find((x) => x.sel === '.gg-tt-fold');
    expect(r!.decl).toMatch(/display:\s*flex/);
    expect(r!.decl).toMatch(/flex-wrap:\s*wrap/);
  });

  it('nothing fixed-width', async () => {
    expect(fixedWidth(await readSource(CSS))).toEqual([]);
  });
  it('NEGATIVE a planted fixed width fails the matcher', () => {
    expect(fixedWidth('.gg-tt-chip { width: 120px; }')).toEqual(['.gg-tt-chip: width 120px']);
  });

  it('[C11] no height / min-height / max-height anywhere, no selector on .ggw-tile / .ggw-charts / .ggw-frame', async () => {
    expect(heightProblems(await readSource(CSS))).toEqual([]);
  });
  it('NEGATIVE [C11] planted height rules and Watch-box selectors fail the matcher', () => {
    expect(heightProblems('.gg-tt-fold { max-height: 8rem; }')).toHaveLength(1);
    expect(heightProblems('.gg-tt-fold { min-height: 0; }')).toHaveLength(1);
    expect(heightProblems('.ggw-tile .gg-tt { display: block; }')).toHaveLength(1);
    expect(heightProblems('.ggw-charts { flex: 1; }')).toHaveLength(1);
    expect(heightProblems('.ggw-frame-pair .gg-tt { gap: 0; }')).toHaveLength(1);
    expect(heightProblems('.gg-tt-line { line-height: 1.35; }')).toEqual([]);
  });
});

describe('🏷 wording guards on the new files', () => {
  const bWord = new RegExp(['b', 'o', 'u', 'n'].join(''), 'i');
  it('the b-word is in none of the new files', async () => {
    for (const f of NEW_FILES) expect(bWord.test(await readSource(f)), f).toBe(false);
  });
  it('NEGATIVE the matcher bites a planted word', () => {
    expect(bWord.test(['B', 'ounce'].join(''))).toBe(true);
  });
  it('no e-mail literal in the new FE files', async () => {
    for (const f of NEW_FILES) expect(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}/.test(await readSource(f)), f).toBe(false);
  });
});
