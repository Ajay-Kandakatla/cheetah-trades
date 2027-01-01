/* 📌 CatalystContext (2026-12-31): the panel and the header chip. */
import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { CatalystContextChip, CatalystContextPanel } from './CatalystContext';

const panel = (symbol: string) => render(<MemoryRouter><CatalystContextPanel symbol={symbol} /></MemoryRouter>);
const chip = (symbol: string) => render(<MemoryRouter><CatalystContextChip symbol={symbol} /></MemoryRouter>);

describe('CatalystContextPanel', () => {
  it('CRML: company and sector in separate sections, each row dated, marked and sourced', () => {
    panel('CRML');
    const company = screen.getByTestId('catctx-company');
    const sector = screen.getByTestId('catctx-sector');
    expect(within(company).getAllByRole('listitem')).toHaveLength(4);
    expect(within(sector).getAllByRole('listitem')).toHaveLength(2);
    const velta = screen.getByTestId('catctx-row-crml-velta-acquisition-2026-12-21');
    expect(velta).toHaveTextContent('2026-12-21');
    expect(velta).toHaveTextContent('✅ Confirmed event');
    expect(velta).toHaveTextContent('published 2026-12-21 · read 2026-12-31');
    expect(within(velta).getByRole('link').getAttribute('href')).toMatch(/^https:\/\/www\.criticalmetalscorp\.com\//);
    expect(screen.getByTestId('catctx-row-crml-velta-divestment-loi-2026-12-21')).toHaveTextContent('📝 Proposal · not final');
    expect(screen.getByTestId('catctx-row-ree-china-export-curb-talk-2026-12-30')).toHaveTextContent('💬 Rumor · unconfirmed');
    expect(within(company).queryByText(/Thailand/)).toBeNull();
  });

  it('NEGATIVE: a name with nothing on file says coverage is limited in BOTH sections, never "no catalyst"', () => {
    panel('ZZZZ');
    for (const id of ['catctx-company-empty', 'catctx-sector-empty']) {
      expect(screen.getByTestId(id).textContent).toBe('no catalyst on file (coverage is limited)');
    }
    expect(screen.queryAllByRole('listitem')).toHaveLength(0);
  });

  it('NEGATIVE: no row or status carries a good / bad tone class, and the explanation sits in a closed fold', () => {
    const { container } = panel('CRML');
    expect(container.querySelector('.pos, .neg, [class*="good"], [class*="bad"], [class*="bull"], [class*="bear"]')).toBeNull();
    const fold = container.querySelector('details.catctx-fold') as HTMLDetailsElement;
    expect(fold.open).toBe(false);
    expect(fold).toHaveTextContent(/moves no score, gate, chip tone or alert/);
  });
});

describe('CatalystContextChip', () => {
  it('counts on file and opens the SEPA Catalyst tab', () => {
    chip('crml');
    const a = screen.getByTestId('catctx-chip');
    expect(a.textContent).toBe('📌 Catalysts on file: 4 company · 2 sector · 3 not confirmed');
    expect(a.getAttribute('href')).toBe('/sepa/CRML?tab=catalyst');
  });

  it('NEGATIVE: nothing on file reads coverage-limited; no symbol renders nothing', () => {
    chip('ZZZZ');
    expect(screen.getByTestId('catctx-chip').textContent).toBe('📌 no catalyst on file (coverage is limited)');
    const { container } = chip('  ');
    expect(container.querySelector('[data-testid="catctx-chip"]')).toBeNull();
  });
});
