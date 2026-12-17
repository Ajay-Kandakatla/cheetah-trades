/* 📑 Filings — the REAL served payload through the REAL component (filings spec §4 main-session, §5 item 4; the News-tab
 * lesson: a dict where a string was expected only shows up on a real payload).
 *
 * Fixture `__fixtures__/filings_payload_2026_12_16.json` = backend `filing_tracker.board.served(kick=False)` built
 * 2026-12-16 22:12 ET in a throwaway container (worktree backend mounted read-only): the repo fixture
 * backend/tests/fixtures/filingtracker_2026_12_16.json (49 posts) fed into an in-memory fake store, `progress.run` with
 * the real minute fetch, then `served` with the real snapshot and caches. Every pymongo write was counted and skipped
 * (0 attempted). Nothing stripped. The poll block says "No read yet" because the fake feed state is empty — the
 * StockTwits feed was never called.
 *
 * Checks: no throw; one rendered row per served row; RCUS reads Sold at 14.59; NXGL prints the insider gap; post
 * 671757174 is three rows (HOOD / SYM / TDW, "i of 3"); no cell text or title is 'NaN' / 'undefined' /
 * '[object Object]'; every row with a % has lo <= now <= hi and prints it; every row without one prints an EMPTY cell
 * with a reason (never 0, never a dash). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import FilingsTab from './FilingsTab';
import { ftPct, ftPrice } from '../lib/filings';
import type { FtPayload, FtRow } from '../lib/filings';
import { _resetGrowthTagsCache } from '../hooks/useGrowthTags';
import REAL from './__fixtures__/filings_payload_2026_12_16.json';

const PAYLOAD = REAL as unknown as FtPayload;
const ROWS = PAYLOAD.rows as FtRow[];
const BAD = /\bNaN\b|\bundefined\b|\[object Object\]/;

function stub() {
  const f = vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    if (url.includes('/growth/tags')) {
      return { ok: true, status: 200, json: async () => ({ tags: {} }) } as unknown as Response;
    }
    return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(REAL)) } as unknown as Response;
  });
  vi.stubGlobal('fetch', f);
  return f;
}
async function mount() {
  stub();
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=filings']}><FilingsTab /></MemoryRouter>);
  await screen.findByTestId('ft-table');
  return r;
}
const rowIds = () => Array.from(document.querySelectorAll('[data-testid^="ft-row-"]'))
  .map((el) => (el.getAttribute('data-testid') || '').replace('ft-row-', ''));
const cell = (key: string, rowId: string) => screen.getByTestId(`ft-cell-${key}-${rowId}`);
const rowOf = (sym: string) => ROWS.find((r) => r.symbol === sym)!;

beforeEach(() => { _resetGrowthTagsCache(); });
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('📑 the real 12-16 payload (fixture sanity — the numbers the checks below lean on)', () => {
  it('is the 49 posts of 12-16 served as 53 rows (47 one-name posts + 2 posts x 3 names)', () => {
    expect(PAYLOAD.counts?.posts?.total).toBe(49);
    expect(ROWS).toHaveLength(53);
    expect(new Set(ROWS.map((r) => r.row_id)).size).toBe(ROWS.length);
    expect(() => JSON.stringify(PAYLOAD)).not.toThrow();
  });
  it('NEG every row that carries a % has lo <= now <= hi (and the three are numbers)', () => {
    const withPct = ROWS.filter((r) => r.px && typeof r.px.pct === 'number');
    expect(withPct.length).toBeGreaterThan(0);
    for (const r of withPct) {
      const { lo, now, hi } = r.px!;
      expect([lo, now, hi].every((v) => typeof v === 'number' && Number.isFinite(v)), r.row_id).toBe(true);
      expect(lo! <= now! && now! <= hi!, `${r.row_id} lo ${lo} now ${now} hi ${hi}`).toBe(true);
    }
  });
});

describe('📑 the real 12-16 payload through FilingsTab', () => {
  it('renders without throwing, one row per served row, in the served order', async () => {
    await mount();
    expect(rowIds()).toHaveLength(ROWS.length);
    expect(new Set(rowIds())).toEqual(new Set(ROWS.map((r) => r.row_id)));
    expect(screen.queryByTestId('ft-empty')).toBeNull();
    expect(screen.queryByTestId('ft-failed')).toBeNull();
  });

  it('RCUS reads Sold at 14.59 (the sell chip, never a buy)', async () => {
    await mount();
    const r = rowOf('RCUS');
    expect(r.insider_price).toBe(14.59);
    const what = screen.getByTestId(`ft-what-${r.row_id}`);
    expect(what.textContent).toBe('Sold');
    expect(what.className).toContain('ft-sell');
    expect(cell('insider_price', r.row_id).textContent).toContain('14.59');
  });

  it('NXGL prints the insider gap vs the price at post, in the neutral class', async () => {
    await mount();
    const r = rowOf('NXGL');
    expect(typeof r.insider_gap_pct).toBe('number');
    const gap = screen.getByTestId(`ft-gap-${r.row_id}`);
    expect(gap.textContent).toBe(`${ftPct(r.insider_gap_pct as number)} vs price at post`);
    expect(gap.className).toContain('ft-neutral');
    expect(cell('insider_price', r.row_id).textContent).toContain(ftPrice(r.insider_price as number));
  });

  it('post 671757174 shows as three rows — HOOD / SYM / TDW, each "i of 3" with its own link', async () => {
    await mount();
    const ids = rowIds().filter((id) => id.startsWith('671757174:'));
    expect(ids).toEqual(['671757174:HOOD', '671757174:SYM', '671757174:TDW']);
    ids.forEach((id, i) => {
      expect(screen.getByTestId(`ft-of-${id}`).textContent).toBe(`${i + 1} of 3`);
      const sym = id.split(':')[1];
      expect(within(cell('symbol', id)).getByRole('link', { name: sym })).toBeTruthy();
    });
  });

  it("NEG no cell text and no title reads 'NaN' / 'undefined' / '[object Object]'", async () => {
    await mount();
    const root = screen.getByTestId('ft-tab');
    const offenders: string[] = [];
    for (const el of Array.from(root.querySelectorAll('td, th'))) {
      if (BAD.test(el.textContent || '')) offenders.push(`text ${el.getAttribute('data-testid')}: ${el.textContent}`);
    }
    for (const el of Array.from(root.querySelectorAll('[title]'))) {
      const t = el.getAttribute('title') || '';
      if (BAD.test(t)) offenders.push(`title ${el.getAttribute('data-testid')}: ${t}`);
    }
    expect(offenders).toEqual([]);
  });

  it('NEG a row with a % prints it; a row without one prints an EMPTY cell with a reason — never 0, never a dash', async () => {
    await mount();
    let blanks = 0;
    for (const r of ROWS) {
      const c = cell('pct', r.row_id);
      if (r.px && typeof r.px.pct === 'number') {
        expect(c.textContent, r.row_id).toBe(ftPct(r.px.pct));
      } else {
        blanks += 1;
        expect(c.textContent, r.row_id).toBe('');
        expect((c.getAttribute('title') || '').length, r.row_id).toBeGreaterThan(0);
      }
    }
    expect(blanks).toBeGreaterThan(0);
  });
});
