import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

/* 🅰️ 2026-12-13 (spec ptag §3.3 / §4.3 WP fe-page) — Ajay: "Can you add an A+ page in Gajjalas like SI..". The page's own
 * two pieces, alone: GgPastAplusPanel (inside the sub's ⓘ fold) and GgPastAplusState (the list under the cards). Every
 * string served; the FE composes no premarket word and imports no tape-tag chip (G6). NEGATIVES throughout: null / NaN /
 * number / empty strings print nothing; quiet_open other than the boolean true stays closed; no row → no list; the 430 px
 * classes carry min-width 0 + overflow-wrap; no fixed width; no e-mail, no "bounce". UNMEASURED. */

vi.mock('./GgWatchButton', () => ({
  GgWatchButton: ({ symbol }: any) => <button type="button" data-testid={`ggw-card-btn-${symbol}`}>w</button>,
}));

import { GgPastAplusPanel, GgPastAplusState, ggPastAplusRows } from './GgPastAplus';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

const BLOCK: any = {
  title: 'T served', window_text: 'W served', day_text: 'D served', counts_text: 'C served', order_note: 'O served',
  rule_label: 'R label', rule_text: 'R text', shown_text: 'S served', notes_fault_text: 'N fault served',
  ptag_note: 'P note served', empty_text: null, quiet_summary: 'Q served', quiet_open: false,
  quiet: [
    { symbol: 'AXG', href: '/sepa/AXG?tab=supply', text: 'AXG words', ptag_text: 'AXG p words', why: 'no_chart' },
    { symbol: 'LAES', href: 'https://evil.example/x', text: 'LAES words', ptag_text: null, why: 'over_limit' },
  ],
};
const renderIn = (el: JSX.Element) => render(<MemoryRouter>{el}</MemoryRouter>);
afterEach(() => cleanup());

describe('🅰️ GgPastAplusPanel', () => {
  it('every served line verbatim, in order, incl. the premarket note; the rule in its own <details>', () => {
    renderIn(<GgPastAplusPanel block={BLOCK} />);
    const ids = ['gg-pa-title', 'gg-pa-window', 'gg-pa-day', 'gg-pa-counts', 'gg-pa-order', 'gg-pa-shown',
      'gg-pa-notes-fault', 'gg-pa-ptag-note', 'gg-pa-rule'];
    const els = ids.map((id) => screen.getByTestId(id));
    expect(els.map((e) => e.textContent)).toEqual(['T served', 'W served', 'D served', 'C served', 'O served', 'S served',
      'N fault served', 'P note served', 'R labelR text']);
    for (let i = 1; i < els.length; i += 1) {
      expect(!!(els[i - 1].compareDocumentPosition(els[i]) & Node.DOCUMENT_POSITION_FOLLOWING)).toBe(true);
    }
    const rule = screen.getByTestId('gg-pa-rule') as HTMLDetailsElement;
    expect(rule.tagName).toBe('DETAILS');
    expect(rule.open).toBe(false);
  });

  it('NEGATIVE: null / undefined / a non-object block → nothing', () => {
    for (const b of [null, undefined, 'x', 3] as any[]) {
      const { container } = renderIn(<GgPastAplusPanel block={b} />);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });

  it('NEGATIVE: NaN / number / empty / null lines print nothing; no rule_text → no rule fold; no rule_label → the ⓘ fallback', () => {
    const { container } = renderIn(<GgPastAplusPanel block={{ ...BLOCK, title: Number.NaN, window_text: 4, day_text: '  ',
      ptag_note: null, notes_fault_text: undefined, rule_text: null }} />);
    for (const id of ['gg-pa-title', 'gg-pa-window', 'gg-pa-day', 'gg-pa-ptag-note', 'gg-pa-notes-fault', 'gg-pa-rule']) {
      expect(screen.queryByTestId(id)).toBeNull();
    }
    expect(container.textContent).not.toMatch(/NaN|null|undefined/);
    cleanup();
    renderIn(<GgPastAplusPanel block={{ ...BLOCK, rule_label: null }} />);
    expect(screen.getByTestId('gg-pa-rule').querySelector('summary')!.textContent).toBe('ⓘ');
  });
});

describe('🅰️ GgPastAplusState — the list', () => {
  it('ONE <details>, closed on quiet_open false; summary served; rows in served order with link / text / p span / Watch', () => {
    renderIn(<GgPastAplusState block={BLOCK} />);
    const d = screen.getByTestId('gg-pa-quiet') as HTMLDetailsElement;
    expect(d.tagName).toBe('DETAILS');
    expect(d.open).toBe(false);
    expect(screen.getByTestId('gg-pa-quiet-summary').textContent).toBe('Q served');
    const rows = [...document.querySelectorAll('[data-testid^="gg-pa-row-"]')].map((e) => e.getAttribute('data-testid'));
    expect(rows).toEqual(['gg-pa-row-AXG', 'gg-pa-row-LAES']);
    expect(screen.getByTestId('gg-pa-link-AXG').getAttribute('href')).toContain('/sepa/AXG');
    expect(screen.getByTestId('gg-pa-text-AXG').textContent).toBe('AXG words');
    expect(screen.getByTestId('gg-pa-ptag-AXG').textContent).toBe('AXG p words');
    expect(screen.getByTestId('ggw-card-btn-AXG')).toBeTruthy();
    expect(screen.getByTestId('ggw-card-btn-LAES')).toBeTruthy();
    expect(screen.getByTestId('gg-pa-row-AXG').getAttribute('data-why')).toBe('no_chart');
  });

  it('opens on the boolean true only', () => {
    renderIn(<GgPastAplusState block={{ ...BLOCK, quiet_open: true }} />);
    expect((screen.getByTestId('gg-pa-quiet') as HTMLDetailsElement).open).toBe(true);
  });

  it('NEGATIVE: quiet_open "true" / 1 / null / undefined / "yes" → closed', () => {
    for (const v of ['true', 1, null, undefined, 'yes', {}]) {
      renderIn(<GgPastAplusState block={{ ...BLOCK, quiet_open: v }} />);
      expect((screen.getByTestId('gg-pa-quiet') as HTMLDetailsElement).open).toBe(false);
      cleanup();
    }
  });

  it('NEGATIVE: an href that is not an in-app path → the symbol as plain text (no link)', () => {
    renderIn(<GgPastAplusState block={BLOCK} />);
    expect(screen.queryByTestId('gg-pa-link-LAES')).toBeNull();
    expect(screen.getByTestId('gg-pa-plain-LAES').textContent).toBe('LAES');
  });

  it('NEGATIVE: ptag_text null / absent / a number / "" / NaN → no p span, never "null" in the DOM', () => {
    const quiet = [
      { symbol: 'A', text: 'a' }, { symbol: 'B', text: 'b', ptag_text: null }, { symbol: 'C', text: 'c', ptag_text: 5 },
      { symbol: 'D', text: 'd', ptag_text: '' }, { symbol: 'E', text: 'e', ptag_text: Number.NaN },
    ];
    const { container } = renderIn(<GgPastAplusState block={{ ...BLOCK, quiet }} />);
    for (const s of ['A', 'B', 'C', 'D', 'E']) expect(screen.queryByTestId(`gg-pa-ptag-${s}`)).toBeNull();
    expect(container.textContent).not.toMatch(/null|NaN|undefined|5/);
  });

  it('NEGATIVE: quiet [] / null / junk rows only → nothing at all; a row with no served symbol is dropped', () => {
    for (const q of [[], null, undefined, 'x', [null, 3, { symbol: '' }, { symbol: Number.NaN, text: 'x' }]] as any[]) {
      const { container } = renderIn(<GgPastAplusState block={{ ...BLOCK, quiet: q }} />);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
    expect(ggPastAplusRows({ quiet: [{ symbol: 'OK' }, { symbol: ' ' }, null] as any }).map((r) => r.symbol)).toEqual(['OK']);
    expect(ggPastAplusRows(null)).toEqual([]);
  });

  it('NEGATIVE: no served summary → the structural fallback, never "null"', () => {
    renderIn(<GgPastAplusState block={{ ...BLOCK, quiet_summary: null }} />);
    expect(screen.getByTestId('gg-pa-quiet-summary').textContent).toBe('…');
  });

  it('NEGATIVE: null / non-object block → nothing', () => {
    for (const b of [null, undefined, 7] as any[]) {
      const { container } = renderIn(<GgPastAplusState block={b} />);
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });
});

describe('🅰️ source guards', () => {
  it('the FE composes no premarket word and does not import the tape-tag chip (G6)', async () => {
    const src = await readSource('src/components/GgPastAplus.tsx');
    expect(src).not.toContain('\u{1F17F}');
    expect(src).not.toMatch(/import[^;]*GgTapeTags/);
    expect(src).not.toMatch(/import[^;]*useGgTapeTags/);
    expect(src).not.toMatch(/import[^;]*ggTapeTags/);
  });

  it('no e-mail address and not the word "bounce" in the new files', async () => {
    for (const f of ['src/components/GgPastAplus.tsx']) {
      const src = await readSource(f);
      expect(src).not.toMatch(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/);
      expect(src.toLowerCase()).not.toContain('bounce');
    }
  });

  it('430 px: no fixed width in the component; every class it uses carries min-width 0 + overflow-wrap anywhere', async () => {
    const src = await readSource('src/components/GgPastAplus.tsx');
    expect(src).not.toMatch(/\bwidth\s*:/);
    expect(src).not.toMatch(/style=\{\{/);
    const css = await readSource('src/styles/gajjala.css');
    const rule = (sel: string) => {
      const m = css.match(new RegExp(`(^|\\n)[^{}\\n]*${sel.replace(/[.]/g, '\\.')}(\\s*,[^{]*)?\\s*\\{([^}]*)\\}`));
      return m ? m[3] : null;
    };
    for (const sel of ['.gg-dv', '.gg-dv-line', '.gg-dv-title', '.gg-potall-row', '.gg-potall-text']) {
      const d = rule(sel);
      expect(d, sel).not.toBeNull();
      expect(d!, sel).toMatch(/min-width:\s*0\b/);
      expect(d!, sel).toMatch(/overflow-wrap:\s*anywhere/);
    }
    for (const sel of ['.gg-potall', '.gg-potall-rows']) expect(rule(sel)!, sel).toMatch(/min-width:\s*0\b/);
    expect(src).toContain('className="gg-potall-row"');
    expect(src).toContain('gg-potall-text');
    expect(src).toContain('className="gg-dv"');
  });

  it('NEGATIVE: the 430 px matcher rejects a rule without min-width 0', () => {
    const css = '.gg-potall-row { display: flex; }';
    const m = css.match(/(^|\n)[^{}\n]*\.gg-potall-row(\s*,[^{]*)?\s*\{([^}]*)\}/);
    expect(m![3]).not.toMatch(/min-width:\s*0\b/);
  });
});
