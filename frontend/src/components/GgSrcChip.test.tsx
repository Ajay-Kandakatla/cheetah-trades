/* A+ source chip — GgSrcChip (2026-12-14, spec lukaplus §3.4 / §4 fe-page; the GgSfChip recipe). The ONE chip: the served
 * `src_text` verbatim, hover = the served `src_title`. NEGATIVES: a missing / null / "" / blank / number / NaN / object /
 * array / boolean `src_text` → srcOf null and NO element (no empty span); a junk title → no title attribute; a non-object
 * row → nothing; the source types no system word and no tag outside comments and never says the b-word; the stylesheet
 * keeps the chip whole (nowrap + flex none, 430 px). UNMEASURED. */
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { GgSrcChip, srcOf } from './GgSrcChip';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const code = (src: string) => src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
afterEach(() => cleanup());

describe('srcOf', () => {
  it('a served non-empty src_text → {text, title}; the title only when a served non-empty string', () => {
    expect(srcOf({ src_text: 'served-src', src_title: 'served-src-title' })).toEqual({ text: 'served-src', title: 'served-src-title' });
    expect(srcOf({ src_text: 'served-src' })).toEqual({ text: 'served-src', title: null });
    for (const t of [null, undefined, '', '  ', 3, Number.NaN, {}, ['x'], true]) {
      expect(srcOf({ src_text: 'served-src', src_title: t })).toEqual({ text: 'served-src', title: null });
    }
  });
  it('NEGATIVE: missing / null / "" / blank / number / NaN / object / array / boolean src_text → null', () => {
    for (const v of [{}, { src_text: null }, { src_text: undefined }, { src_text: '' }, { src_text: '   ' }, { src_text: 7 },
      { src_text: Number.NaN }, { src_text: { text: 'x' } }, { src_text: ['x'] }, { src_text: true },
      { src_title: 'only a title' }, { sf_text: 'another chip key' }]) {
      expect(srcOf(v)).toBeNull();
    }
  });
  it('NEGATIVE: a non-object row → null', () => {
    for (const r of [null, undefined, 'src_text', 5, true]) expect(srcOf(r)).toBeNull();
  });
});

describe('GgSrcChip', () => {
  it('prints the served text verbatim with the served title on hover, under the given testid, on the muted badge classes', () => {
    render(<GgSrcChip row={{ src_text: 'served-src', src_title: 'served-src-title' }} testid="t-src" />);
    const el = screen.getByTestId('t-src');
    expect(el.tagName).toBe('SPAN');
    expect(el.textContent).toBe('served-src');
    expect(el.getAttribute('title')).toBe('served-src-title');
    for (const c of ['cm-badge', 'cm-badge-muted', 'gg-src']) expect(el.classList.contains(c)).toBe(true);
  });
  it('a served two-tag text prints whole, untouched', () => {
    render(<GgSrcChip row={{ src_text: 'a b', src_title: 'x · y' }} testid="t-src" />);
    expect(screen.getByTestId('t-src').textContent).toBe('a b');
  });
  it('NEGATIVE: no served title → no title attribute', () => {
    render(<GgSrcChip row={{ src_text: 'served-src', src_title: '' }} testid="t-src" />);
    expect(screen.getByTestId('t-src').hasAttribute('title')).toBe(false);
  });
  it('NEGATIVE: no served src_text → renders NOTHING (no empty span), never "NaN" / "null"', () => {
    for (const row of [null, undefined, {}, { src_text: null, src_title: 'x' }, { src_text: '' }, { src_text: 4 },
      { src_text: Number.NaN }, { src_text: {} }, 'src', 9]) {
      const { container } = render(<GgSrcChip row={row} testid="t-src" />);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });
  it('NEGATIVE: the source types no system word and no tag outside comments, never the b-word; the chip is kept whole', async () => {
    const src = await readSource('src/components/GgSrcChip.tsx');
    const c = code(src);
    expect(c).not.toMatch(/luk/i);
    expect(c).not.toMatch(/gajjala/i);
    expect(c).not.toMatch(/\u{1F6A9}|\u{1F947}|\u{1F393}/u);
    expect(src.toLowerCase()).not.toContain('bounce');
    const css = await readSource('src/styles/ggSrc.css');
    expect(css).toMatch(/\.gg-src\s*\{[^}]*white-space:\s*nowrap/);
    expect(css).toMatch(/\.gg-src\s*\{[^}]*flex:\s*none/);
    expect(css.toLowerCase()).not.toContain('bounce');
    expect(code(css)).not.toMatch(/luk|gajjala/i);
  });
  it('NEGATIVE: the guard regexes catch what they claim (a typed tag / word outside a comment is seen)', () => {
    expect(code('const x = "\u{1F947}";')).toMatch(/\u{1F947}/u);
    expect(code('/* \u{1F947} */ const y = 1;')).not.toMatch(/\u{1F947}/u);
    expect(code('const z = "Luk";')).toMatch(/luk/i);
  });
});
