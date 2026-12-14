import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import fx from './__fixtures__/stockfessor_board_synthetic_2026_12_13.json';
import type { GgStockfessorBlock } from '../lib/gajjala';
import { GgStockfessorPanel } from './GgStockfessor';

/* 🎓 2026-12-14 (spec sf_float §4 WP-C sf-float-fe-proof) — Ajay 2026-12-14: "Yes make it hard filter please" (his S3 3:40
 * float under 20 million). The filter lives in the backend; a name over the cap leaves the cards and comes back as a quiet
 * row with why "float_over" and served words. This file proves the FE needs NO change: the quiet list prints the served
 * symbol, text, why and link as handed.
 * NEGATIVES: a reason the FE has never seen prints the same way; a float_over row with no text prints the symbol only (no
 * typed word); the component source types neither "float_over" nor "his under" (the FE types no rule and no reason).
 * The synthetic fixture is read-only — every test works on a clone. */

const F: any = fx;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

const ZSQR = {
  symbol: 'ZSQR',
  href: '/sepa/ZSQR?tab=supply',
  text: '🎓 float 51.7M — his under 20.0M (S3) · Fri +88.6% (regular hours)',
  why: 'float_over',
};

function withRow(row: Record<string, unknown>): GgStockfessorBlock {
  const b = clone(F.block);
  b.quiet = [...b.quiet, row];
  return b as GgStockfessorBlock;
}

function mount(block: GgStockfessorBlock) {
  return render(<MemoryRouter><GgStockfessorPanel block={block} /></MemoryRouter>);
}

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('🎓 float filter — the quiet float_over row prints as served', () => {
  it('ZSQR prints its symbol, the served text, data-why="float_over" and the link', () => {
    mount(withRow(ZSQR));
    const row = screen.getByTestId('gg-sf-row-ZSQR');
    expect(row.textContent).toBe(`${ZSQR.symbol}${ZSQR.text}`);
    expect(row.getAttribute('data-why')).toBe('float_over');
    expect(screen.getByTestId('gg-sf-text-ZSQR').textContent).toBe(ZSQR.text);
    const link = screen.getByTestId('gg-sf-link-ZSQR');
    expect(link.textContent).toBe('ZSQR');
    expect(link.getAttribute('href')).toContain('/sepa/ZSQR');
    expect(screen.queryByTestId('gg-sf-plain-ZSQR')).toBeNull();
  });

  it('the fixture rows still print beside it; the fixture itself is untouched', () => {
    const before = JSON.stringify(F.block);
    mount(withRow(ZSQR));
    for (const q of F.block.quiet) {
      expect(screen.getByTestId(`gg-sf-row-${q.symbol}`).getAttribute('data-why')).toBe(q.why);
    }
    expect(JSON.stringify(F.block)).toBe(before);
    expect(F.block.quiet.map((q: any) => q.symbol)).not.toContain('ZSQR');
  });

  it('NEGATIVE: a reason the FE has never seen prints the same way', () => {
    const odd = { ...ZSQR, symbol: 'ZZNEW', href: '/sepa/ZZNEW?tab=supply', text: '🎓 some later reason', why: 'never_seen_why' };
    mount(withRow(odd));
    const row = screen.getByTestId('gg-sf-row-ZZNEW');
    expect(row.textContent).toBe(`ZZNEW${odd.text}`);
    expect(row.getAttribute('data-why')).toBe('never_seen_why');
    expect(screen.getByTestId('gg-sf-link-ZZNEW').getAttribute('href')).toContain('/sepa/ZZNEW');
  });

  it('NEGATIVE: a float_over row with no text prints the symbol only — no typed word', () => {
    for (const text of [undefined, null, '', '   ', 51.7]) {
      const row: Record<string, unknown> = { ...ZSQR, text };
      const { unmount } = mount(withRow(row));
      const el = screen.getByTestId('gg-sf-row-ZSQR');
      expect(el.textContent).toBe('ZSQR');
      expect(el.getAttribute('data-why')).toBe('float_over');
      expect(screen.queryByTestId('gg-sf-text-ZSQR')).toBeNull();
      for (const w of ['float', 'his under', '20', 'filter']) expect(el.textContent).not.toContain(w);
      unmount();
    }
  });

  it('NEGATIVE: GgStockfessor.tsx types neither "float_over" nor "his under"', async () => {
    const src = await readSource('src/components/GgStockfessor.tsx');
    expect(src).not.toContain('float_over');
    expect(src.toLowerCase()).not.toContain('his under');
  });
});
