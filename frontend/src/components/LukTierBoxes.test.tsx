import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { LukTierBoxes } from './LukTierBoxes';
import { LUK_TIER_BOXES_PATH, ltbEtfLine, ltbPrior, parseTierBoxes, type LtbRow } from '../lib/lukTierBoxes';

/* 🥇 Luk tier boxes (2026-12-28). SYNTHETIC rows only. The component draws the SERVED tier and computes none; a sector
 * ETF's tier is printed beside the sector and never moves a stock; every ticker is a link to its SEPA page; a sector
 * shows its first names and keeps the rest one tap away. NEGATIVES: off / junk / a failed read draw nothing; a row whose
 * tier is not its box's is not drawn there; no prior tier stored → no prior words; an unplaced name is in no box. */

const row = (symbol: string, tier: string | null, more: Partial<LtbRow> = {}) => ({
  symbol, tier, close: 100, ema50: 90, ema150: 80, vs50_pct: 11.11, vs150_pct: 25, boundary: null, as_of: '2026-12-23',
  lists: ['leader'], sector: 'Technology', industry: null, theme: null, prior_tier: null, prior_as_of: null, direction: null,
  split_checked: true, reason: null, reason_text: null, ...more,
});
const sec = (sector: string, names: unknown[], more: Record<string, unknown> = {}) => ({
  sector, etf: 'XLK', etf_tier: 'lag', etf_tier_text: 'Lagging', etf_as_of: '2026-12-23', etf_reason_text: null,
  mismatch: false, n: names.length, names, ...more,
});
const EIGHT = Array.from({ length: 8 }, (_, i) => row(`T${i}`, 'lead'));
const OK = {
  state: 'ok', title: '🥇 Luk tiers by sector', as_of: '2026-12-23',
  rule_text: 'Daily close against the 50 and 150 EMA. Leading = above both.',
  timing_note: 'The 9 / 21 / 50 EMA cluster is timing context. It is not part of this tier.',
  order_note: 'This is not a ranking and not a signal to buy or short.', focus_n: 5,
  source: { key: 'luk_screens', date: '2026-12-23', text: 'Saved Luk lists of 2026-12-23: Pre-market 1, Leader 9, Potent 0 (top 25 each)' },
  roster: { state: 'not_deployed', text: 'The weekly observer roster is not deployed. Names come from the saved Luk lists only.' },
  coverage: { text: '11 of 13 names placed · 2 not placed · closed bars as of 2026-12-23 · split list read' },
  boxes: [
    { tier: 'lead', label: 'Leading', text: 'Lead — above the 50 and the 150 EMA', n: 9, sectors: [
      sec('Technology', EIGHT, { mismatch: true }),
      sec('Energy', [row('ENG', 'lead', { sector: 'Energy', theme: 'space', prior_tier: 'mediocre', prior_as_of: '2026-12-22', direction: 'up' })],
        { etf: 'XLE', etf_tier: 'lead', etf_tier_text: 'Leading' }),
    ] },
    { tier: 'mediocre', label: 'Mediocre', text: null, n: 1, sectors: [
      sec('Utilities', [row('MID', 'mediocre', { sector: 'Utilities', boundary: 'exactly on the 50 EMA', vs50_pct: 0 })],
        { etf: 'XLU', etf_tier: null, etf_tier_text: null, etf_reason_text: 'no saved daily bars' }),
    ] },
    { tier: 'lag', label: 'Lagging', text: null, n: 1, sectors: [
      sec('Shipping', [row('LAG', 'lag', { sector: 'Shipping', vs50_pct: -8.2, vs150_pct: -20 }), row('WRONG', 'lead')],
        { etf: null, etf_tier: null, etf_tier_text: null, etf_reason_text: 'no sector ETF mapped' }),
    ] },
  ],
  not_placed: [
    row('OLD', null, { reason: 'stale', reason_text: 'last closed bar is older than the expected session', as_of: '2026-12-22' }),
    row('SPL', null, { reason: 'split_questionable', reason_text: 'split questionable (a split cliff)', close: null }),
    row('SNEAK', 'lead'),
  ],
  sector_etfs: [], fault_text: null,
};

const serve = (body: unknown, ok = true) => {
  const f = vi.fn(async (_url?: unknown) => ({ ok, json: async () => body }));
  vi.stubGlobal('fetch', f);
  return f;
};
const mount = (label?: string) => render(<MemoryRouter initialEntries={['/chart-maps?tab=luk']}><LukTierBoxes fromLabel={label} /></MemoryRouter>);
const ready = () => screen.findByTestId('luk-tier-boxes');
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('LukTierBoxes', () => {
  it('draws three boxes in order with the served counts, the dated as-of, the coverage and the source', async () => {
    const f = serve(OK);
    mount();
    await ready();
    expect(f).toHaveBeenCalledTimes(1);
    expect(String((f.mock.calls as unknown[][])[0][0])).toContain(LUK_TIER_BOXES_PATH);
    const cols = screen.getByTestId('ltb-cols');
    expect([...cols.children].map((c) => c.getAttribute('data-tier'))).toEqual(['lead', 'mediocre', 'lag']);
    expect(within(cols).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Leading 9', 'Mediocre 1', 'Lagging 1']);
    expect(screen.getByTestId('ltb-asof')).toHaveTextContent('closed bars as of 2026-12-23');
    expect(screen.getByTestId('ltb-coverage')).toHaveTextContent('11 of 13 names placed');
    expect(screen.getByTestId('ltb-source')).toHaveTextContent('Saved Luk lists of 2026-12-23');
    expect(screen.getByTestId('ltb-roster')).toHaveTextContent('roster is not deployed');
    expect(screen.getByText(/timing context/)).toBeInTheDocument();
  });

  it('prints the sector ETF tier beside the sector and says when it differs; the stock stays in its own box', async () => {
    serve(OK);
    mount();
    await ready();
    const tech = screen.getByTestId('ltb-sec-lead-Technology');
    expect(tech.getAttribute('data-mismatch')).toBe('1');
    expect(screen.getByTestId('ltb-etf-lead-Technology')).toHaveTextContent('sector ETF XLK: Lagging · differs from this box');
    expect(screen.getByTestId('ltb-etf-lead-Energy')).toHaveTextContent('sector ETF XLE: Leading');
    expect(screen.getByTestId('ltb-etf-lead-Energy')).not.toHaveTextContent('differs');
    expect(within(screen.getByTestId('ltb-box-lead')).getByTestId('ltb-row-T0')).toBeInTheDocument();
    expect(screen.getByTestId('ltb-etf-mediocre-Utilities')).toHaveTextContent('XLU: tier unknown (no saved daily bars)');
    expect(screen.getByTestId('ltb-etf-lag-Shipping')).toHaveTextContent('no sector ETF mapped');
  });

  it('a row shows the close against the 50 and 150, the boundary, the theme and a stored prior tier', async () => {
    serve(OK);
    mount();
    await ready();
    expect(screen.getByTestId('ltb-row-LAG')).toHaveTextContent('$100.00');
    expect(screen.getByTestId('ltb-row-LAG')).toHaveTextContent('50: -8.2%');
    expect(screen.getByTestId('ltb-row-LAG')).toHaveTextContent('150: -20.0%');
    expect(screen.getByTestId('ltb-boundary-MID')).toHaveTextContent('exactly on the 50 EMA');
    expect(screen.getByTestId('ltb-prior-ENG')).toHaveTextContent('was Mediocre 12-22 ↑ moved up');
    expect(screen.getByTestId('ltb-row-ENG')).toHaveTextContent('theme: space');
    expect(screen.queryByTestId('ltb-prior-T0')).toBeNull();                       // NEGATIVE: nothing stored, nothing said
  });

  it('every ticker is a link to its SEPA page, in the boxes and in the not-placed list', async () => {
    serve(OK);
    mount();
    await ready();
    fireEvent.click(screen.getByTestId('ltb-more-lead-Technology'));
    const syms = [...EIGHT.map((r) => r.symbol), 'ENG', 'MID', 'LAG', 'OLD', 'SPL'];
    for (const s of syms) {
      const a = screen.getByTestId(`ltb-link-${s}`);
      expect(a.tagName, s).toBe('A');
      expect(a.getAttribute('href'), s).toMatch(new RegExp(`^/sepa/${s}(\\?|$)`));
      expect(a.textContent, s).toBe(s);
    }
    expect(document.querySelectorAll('[data-testid^="ltb-link-"]').length).toBe(syms.length);
  });

  it('a sector shows the first five and keeps the rest one tap away, never dropped', async () => {
    serve(OK);
    mount();
    await ready();
    const tech = screen.getByTestId('ltb-sec-lead-Technology');
    const shown = () => [...tech.querySelectorAll('.ltb-row')].map((li) => li.getAttribute('data-testid'));
    expect(shown()).toEqual(['T0', 'T1', 'T2', 'T3', 'T4'].map((s) => `ltb-row-${s}`));
    const more = screen.getByTestId('ltb-more-lead-Technology');
    expect(more).toHaveTextContent('Show all 8 (3 more)');
    expect(more.getAttribute('aria-expanded')).toBe('false');
    expect(more.getAttribute('aria-controls')).toBe(tech.querySelector('ul')!.id);
    fireEvent.click(more);
    expect(shown().length).toBe(8);
    expect(more.getAttribute('aria-expanded')).toBe('true');
    expect(screen.queryByTestId('ltb-more-lead-Energy')).toBeNull();               // one name: no button
  });

  it('NEGATIVE: a name with no provable tier is listed apart with its reason and sits in no box', async () => {
    serve(OK);
    mount();
    await ready();
    const out = screen.getByTestId('ltb-not-placed');
    expect(out).toHaveTextContent('Not placed: 2 (no box is guessed)');
    expect(within(out).getByTestId('ltb-row-OLD')).toHaveTextContent('older than the expected session');
    expect(within(out).getByTestId('ltb-row-OLD')).toHaveTextContent('bar of 12-22');
    expect(within(out).getByTestId('ltb-row-SPL')).toHaveTextContent('split questionable');
    expect(within(screen.getByTestId('ltb-cols')).queryByTestId('ltb-row-OLD')).toBeNull();
    expect(screen.queryByTestId('ltb-row-SNEAK')).toBeNull();                      // a placed row smuggled into the list
    expect(screen.queryByTestId('ltb-row-WRONG')).toBeNull();                      // a lead row served inside the lag box
    expect(screen.getByTestId('ltb-n-lag')).toHaveTextContent('1');
  });

  it('NEGATIVE: off, junk, a non-200 and a failed read draw nothing', async () => {
    for (const body of [{ state: 'off' }, null, [], { tiles: [], tab: 'luk' }, 'x']) {
      const f = serve(body);
      const { container } = mount();
      await waitFor(() => expect(f).toHaveBeenCalled());
      await Promise.resolve();
      expect(container.innerHTML).toBe('');
      cleanup();
    }
    serve(OK, false);
    expect(mount().container.innerHTML).toBe('');
    cleanup();
    vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('down'); }));
    const { container } = mount();
    await Promise.resolve();
    expect(container.innerHTML).toBe('');
  });

  it('unavailable says why and draws no box', async () => {
    serve({ ...OK, state: 'unavailable', boxes: [], not_placed: [], fault_text: 'No saved Luk list to read. Nothing is placed.' });
    mount();
    await ready();
    expect(screen.getByTestId('ltb-fault')).toHaveTextContent('No saved Luk list to read');
    expect(screen.queryByTestId('ltb-cols')).toBeNull();
  });

  it('an empty box says so instead of vanishing', async () => {
    serve({ ...OK, boxes: [OK.boxes[0]] });
    mount();
    await ready();
    expect(screen.getByTestId('ltb-empty-mediocre')).toHaveTextContent('No name in this box.');
    expect(screen.getByTestId('ltb-empty-lag')).toBeInTheDocument();
  });

  it('is labelled for a screen reader and carries no signal word', async () => {
    serve(OK);
    mount();
    const root = await ready();
    expect(root.getAttribute('aria-label')).toBe(OK.title);
    for (const t of ['lead', 'mediocre', 'lag']) {
      const b = screen.getByTestId(`ltb-box-${t}`);
      expect(document.getElementById(b.getAttribute('aria-labelledby')!)).not.toBeNull();
    }
    expect(root.textContent).not.toMatch(/b[o]unce|A\+|entry|buy now|sell|target/i);
  });
});

describe('the four 9 / 21 / 50 reads in the boxes', () => {
  const READ = {
    state: 'ok', reason: null, basis: 'daily', basis_text: 'daily completed bars', as_of: '2026-12-23', bars: 300, lookback: 5, close: 100,
    emas: [{ span: 9, value: 101, diff: -1, pct: -0.990099, side: 'below', then: 100, chg_pct: 1, slope: 'rising' }],
    order: { text: '9 > 21 > 50', strict: true }, compression: { pct: 3, prev_pct: 3.5, back_pct: 4, vs_prev: 'narrowing', vs_back: 'narrowing' },
  };
  const withReads = () => {
    const b = JSON.parse(JSON.stringify(OK));
    b.boxes[0].sectors[1].names[0].reads = { daily: READ, weekly: null };
    b.boxes[0].sectors[1].etf_reads = { daily: { ...READ, order: { text: '50 > 21 > 9', strict: true } }, weekly: null };
    return b;
  };
  it('a row and its sector ETF each carry their own reads; a Leading name can sit under its 9', async () => {
    serve(withReads());
    mount();
    await ready();
    const row = screen.getByTestId('ltb-row-ENG');
    expect(within(screen.getByTestId('ltb-box-lead')).getByTestId('ltb-row-ENG')).toBe(row);
    expect(within(row).getByTestId('ltb-reads-ENG-daily-ema-9')).toHaveTextContent('below · -1.00 · -0.99%');
    expect(within(row).getByTestId('ltb-reads-ENG-daily')).toHaveTextContent('daily completed bars');
    expect(screen.getByTestId('ltb-etf-reads-lead-Energy-daily-order')).toHaveTextContent('50 > 21 > 9');
  });
  it('NEGATIVE: a row with no served reads draws no reads block, and the links are unchanged', async () => {
    serve(withReads());
    mount();
    await ready();
    expect(screen.queryByTestId('ltb-reads-T0')).toBeNull();
    expect(screen.getByTestId('ltb-row-ENG').querySelectorAll('a').length).toBe(1);
  });
});

describe('lukTierBoxes lib', () => {
  it('parses only this payload and reads every field defensively', () => {
    expect(parseTierBoxes({ state: 'off' })).toBeNull();
    expect(parseTierBoxes(undefined)).toBeNull();
    const p = parseTierBoxes({ state: 'ok', focus_n: 'x', boxes: 'junk', not_placed: [{ symbol: 7 }, row('OK1', null)] })!;
    expect(p.focus_n).toBe(5);
    expect(p.boxes.map((b) => [b.tier, b.n])).toEqual([['lead', 0], ['mediocre', 0], ['lag', 0]]);
    expect(p.not_placed.map((r) => r.symbol)).toEqual(['OK1']);
  });

  it('prior and ETF words', () => {
    expect(ltbPrior(row('A', 'lead') as LtbRow)).toBeNull();
    expect(ltbPrior(row('A', 'lead', { prior_tier: 'lead', prior_as_of: '2026-12-22', direction: 'same' }) as LtbRow)).toBe('same as 12-22');
    expect(ltbPrior(row('A', 'lag', { prior_tier: 'lead', prior_as_of: '2026-12-22', direction: 'down' }) as LtbRow)).toBe('was Leading 12-22 ↓ moved down');
    const p = parseTierBoxes(OK)!;
    expect(ltbEtfLine(p.boxes[0].sectors[0])).toBe('XLK: Lagging · differs from this box');
  });
});

describe('layout and mounts (source)', () => {
  const FS = 'node:fs';
  let read: (rel: string) => string;
  beforeAll(async () => { const fs = await import(/* @vite-ignore */ FS); read = (rel) => fs.readFileSync(rel, 'utf8'); });
  it('three columns on a desktop, one stack on a phone, 40px taps on a phone', () => {
    const css = read('src/styles/lukTierBoxes.css');
    expect(css).toMatch(/\.ltb-cols \{[^}]*grid-template-columns: minmax\(0, 1fr\)/);
    expect(css).toMatch(/@media \(min-width: 900px\) \{ \.ltb-cols \{ grid-template-columns: repeat\(3, minmax\(0, 1fr\)\)/);
    expect(css).toMatch(/@media \(max-width: 640px\) \{[^}]*min-height: 40px/);
  });
  it('mounted once on the Luk page and once in the Luk section of the Watch List, nowhere else', () => {
    expect(read('src/components/LukBoard.tsx').match(/<LukTierBoxes/g)?.length).toBe(1);
    const cw = read('src/components/CommonWatchSource.tsx');
    expect(cw.match(/<LukTierBoxes/g)?.length).toBe(1);
    expect(cw).toContain("{s.key === 'luk' ? <LukTierBoxes fromLabel={WATCH_LIST_LABEL} /> : null}");
    const comp = read('src/components/LukTierBoxes.tsx');
    expect(comp).not.toMatch(/setInterval|EventSource|WatchlistButton|method:/);
  });
});
