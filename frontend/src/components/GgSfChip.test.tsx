/* 🎓 GgSfChip (2026-12-13, stockfessor spec rev 5 §3.7 / §3.8, WP-7) — Ajay: "tag the card with Stockfessor or something in
 * A+" · Q9 "Everywhere". The ONE chip: the served `sf_text` verbatim, hover = the served `sf_title`. NEGATIVES: a missing /
 * null / "" / blank / number / object / array `sf_text` → sfOf null and NO element (no empty span); a junk title → no title
 * attribute; the source types no word and never says "bounce"; the stylesheet keeps the chip whole (nowrap). */
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { GgSfChip, sfOf } from './GgSfChip';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
afterEach(() => cleanup());

describe('🎓 sfOf', () => {
  it('a served non-empty sf_text → {text, title}; the title only when a served non-empty string', () => {
    expect(sfOf({ sf_text: 'served-sf', sf_title: 'served-sf-title' })).toEqual({ text: 'served-sf', title: 'served-sf-title' });
    expect(sfOf({ sf_text: 'served-sf' })).toEqual({ text: 'served-sf', title: null });
    for (const t of [null, undefined, '', '  ', 3, NaN, {}, ['x'], true]) {
      expect(sfOf({ sf_text: 'served-sf', sf_title: t })).toEqual({ text: 'served-sf', title: null });
    }
  });
  it('NEGATIVE: missing / null / "" / blank / number / object / array sf_text → null', () => {
    for (const v of [{}, { sf_text: null }, { sf_text: undefined }, { sf_text: '' }, { sf_text: '   ' }, { sf_text: 7 },
      { sf_text: NaN }, { sf_text: { text: 'x' } }, { sf_text: ['x'] }, { sf_text: true }, { sf_title: 'only a title' }]) {
      expect(sfOf(v)).toBeNull();
    }
  });
  it('NEGATIVE: a non-object row → null', () => {
    for (const r of [null, undefined, 'sf_text', 5, true]) expect(sfOf(r)).toBeNull();
  });
});

describe('🎓 GgSfChip', () => {
  it('prints the served text verbatim with the served title on hover, under the given testid', () => {
    render(<GgSfChip row={{ sf_text: 'served-sf', sf_title: 'served-sf-title' }} testid="t-sf" />);
    const el = screen.getByTestId('t-sf');
    expect(el.tagName).toBe('SPAN');
    expect(el.textContent).toBe('served-sf');
    expect(el.getAttribute('title')).toBe('served-sf-title');
    expect(el.classList.contains('gg-sf')).toBe(true);
  });
  it('NEGATIVE: no served title → no title attribute', () => {
    render(<GgSfChip row={{ sf_text: 'served-sf', sf_title: '' }} testid="t-sf" />);
    expect(screen.getByTestId('t-sf').hasAttribute('title')).toBe(false);
  });
  it('NEGATIVE: no served sf_text → renders NOTHING (no empty span)', () => {
    for (const row of [null, {}, { sf_text: null, sf_title: 'x' }, { sf_text: '' }, { sf_text: 4 }, { sf_text: {} }]) {
      const { container } = render(<GgSfChip row={row} testid="t-sf" />);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });
  it('NEGATIVE: the source types no word about a stock and never says "bounce"; the chip is kept whole', async () => {
    const src = await readSource('src/components/GgSfChip.tsx');
    const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
    expect(code).not.toMatch(/Stock ?Fessor/i);
    expect(code).not.toMatch(/🎓/u);
    expect(src.toLowerCase()).not.toContain('bounce');
    const css = await readSource('src/styles/ggSf.css');
    expect(css).toMatch(/\.gg-sf\s*\{[^}]*white-space:\s*nowrap/);
    expect(css.toLowerCase()).not.toContain('bounce');
  });
});
