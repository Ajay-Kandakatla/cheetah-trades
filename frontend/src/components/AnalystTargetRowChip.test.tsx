import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import type { ReactElement } from 'react';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AnalystTargetRowChip } from './AnalystTargetRowChip';
import { _resetAnalystTargetsCache } from '../hooks/useAnalystTargets';

/* 🔭 AnalystTargetRowChip on the row shapes of 👀 Watch List and 📈 Antonacci (2026-12-27, follow-up spec §3.2 / §5 F6).
 * Neither tab is on this branch, so the shapes are typed here, copied field by field at commit ed574628 (PR #39):
 *   CwRow       frontend/src/lib/commonWatch.ts:58
 *   AntTopRow   frontend/src/components/AntonacciTop10.tsx:28
 *   AntCard     frontend/src/lib/antonacci.ts:88
 *   AntFoldRow  frontend/src/lib/antonacci.ts:103
 * They pin what the chip accepts, not what those tabs serve later: re-check them when the patch is applied.
 * The values are invented. NEGATIVES: no symbol asks nothing; nothing on file is compact, muted and never a rating. */
type CwRow = {
  setup_key: string; symbol: string; side: 'long' | 'short'; playbook: 'day' | 'swing'; setup_words: string | null;
  state: 'confirmed' | 'armed' | 'observed' | 'watching' | 'missed' | 'invalidated'; state_label: string; fold: string | null; fresh_until: string | null; as_of: string | null; is_top: boolean;
  trigger: number | null; trigger_word: string; stop: number | null; stop_word: string; risk_pct: number | null;
  zone: { lo: number; hi: number; rule: string | null } | null;
  exit_text: string | null; plan_note: string | null; evidence: { key: string; label: string; ok: boolean | null; value: string | null }[];
  met: number | null; checks: number | null; missing: string[]; why_not: string[]; unknown: string[];
  deal_text: string | null; deal_status: string | null; also: string[]; also_setups: string[]; chart: { kind: string; url: string; frame: string; frame_label: string; params: Record<string, unknown> } | null;
};
type AntDeal = { ok: boolean; text: string; reason?: string | null; source?: string | null };
type AntTopRow = {
  rank: number; symbol: string; group: string; fund?: string | null; group_note?: string | null;
  close: number | null; buy_above: number | null; stop: number | null;
  risk_pct: number | null; to_go_pct: number | null; mom_12_1?: number | null;
  setup?: string | null; setup_state?: string | null; status: 'ready' | 'almost'; missing?: string | null;
  tag?: string | null; holding?: string[] | null; caution?: string | null;
  deal_ok?: boolean | null; deal_text?: string | null; split_ok?: boolean | null; split_text?: string | null;
};
type AntCard = {
  symbol: string; industry?: string | null; sector?: string | null; etf?: string | null; state: string;
  state_label: string; rule?: string | null; rule_title?: string | null; frame?: string | null;
  pivot?: number | null; stop?: number | null; mom_12_1?: number | null; spy_12_1?: number | null;
  industry_12_1?: number | null; industry_diff?: number | null; etf_in_trend_since?: string | null;
  earnings?: { date?: string | null; text: string } | null; deal: AntDeal; splits_text?: string | null;
  also?: string[]; hidden_on_sst?: string | null; face: string[]; why?: string;
  drawer?: Record<string, unknown>; entry?: Record<string, unknown>;
};
type AntFoldRow = {
  symbol: string; industry?: string | null; sector?: string | null; etf?: string | null;
  state_if_clear?: string | null; rule?: string | null; pivot?: number | null; stop?: number | null;
  mom_12_1?: number | null; deal?: AntDeal | null; blocked_by?: string[]; line: string;
};

const CW: CwRow = {
  setup_key: '2026-12-28|AAAA|minervini|long|vcp', symbol: 'AAAA', side: 'long', playbook: 'swing', setup_words: 'VCP',
  state: 'armed', state_label: 'armed', fold: null, fresh_until: null, as_of: '2026-12-28', is_top: false,
  trigger: 4.2, trigger_word: 'trigger', stop: 4.02, stop_word: 'stop', risk_pct: 4.3, zone: null, exit_text: null, plan_note: null,
  evidence: [], met: 8, checks: 8, missing: [], why_not: ['not triggered yet'], unknown: [], deal_text: 'deal not checked',
  deal_status: 'not_checked', also: [], also_setups: [], chart: { kind: 'sst', url: '/x', frame: 'D', frame_label: 'daily', params: {} },
};
const TOP: AntTopRow = {
  rank: 1, symbol: 'ZZTA', group: 'Biotechnology', fund: 'XBI', group_note: null, close: 50.6, buy_above: 53.15, stop: 49.23,
  risk_pct: 7.4, to_go_pct: 5, setup: 'base', setup_state: 'ready', status: 'almost', tag: 'Almost', holding: ['deal not checked'],
  deal_ok: null, deal_text: 'deal not checked', split_ok: true, split_text: null,
};
const CARD: AntCard = {
  symbol: 'CART', industry: 'Software', sector: 'Technology', etf: 'IGV', state: 'ready', state_label: 'Ready', rule: 'SST-MO',
  pivot: 40, stop: 37, deal: { ok: true, text: 'no deal found as of 2026-12-24' }, also: ['SST-S5W'], face: ['CART · Ready'],
};
const FOLD: AntFoldRow = {
  symbol: 'MMTC', industry: 'Cybersecurity', etf: 'CIBR', state_if_clear: 'ready', rule: 'SST-MO', pivot: 53.15, stop: 49.23,
  deal: { ok: false, text: 'deal not checked' }, blocked_by: ['SPY vs bill'], line: 'MMTC',
};
const ROWS: [string, { symbol: string }][] = [['CwRow', CW], ['AntTopRow', TOP], ['AntCard', CARD], ['AntFoldRow', FOLD]];

/* Served blocks, as GET /chart-maps/analyst-targets/map answers them. */
const T = 'Price: 12-24 close. Our copy: 12-25.';
const RATED = { state: 'ok', tone: 'muted', text: '🔭 Analyst: Bullish · PT $16.68 · 69.3% below', compact: '🔭 Analyst: Bullish · 69.3% below', title: T, as_of: {} };
const NONE = {
  state: 'no_data', tone: 'muted', text: '🔭 Analyst: no data on file', compact: '🔭 Analyst: no data',
  title: 'No target copy and no rating on file for this name. Unknown, not a low rating.', as_of: {},
};
/** Every name asked for gets `block`. */
const serve = (block: unknown = RATED, ok = true) => {
  const f = vi.fn(async (u: string) => {
    const asked = new URL(u, 'http://x').searchParams.get('symbols')!.split(',');
    return { ok, status: ok ? 200 : 503, json: async () => ({ items: Object.fromEntries(asked.map((s) => [s, block])) }) } as unknown as Response;
  });
  vi.stubGlobal('fetch', f);
  return f;
};
const askedBy = (f: ReturnType<typeof serve>): string[][] =>
  f.mock.calls.map(([u]) => new URL(u, 'http://x').searchParams.get('symbols')!.split(','));
const wrap = (el: ReactElement) => render(<MemoryRouter>{el}</MemoryRouter>);
async function settle() {
  await act(async () => { await vi.advanceTimersByTimeAsync(100); });
  await act(async () => { await Promise.resolve(); await Promise.resolve(); });
}

beforeEach(() => { vi.useFakeTimers(); _resetAnalystTargetsCache(); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('one chip per row, on each row shape', () => {
  it.each(ROWS)('%s: the short text, linked to the Analysis tab; a click does not reach the row', async (_n, row) => {
    serve();
    const onRow = vi.fn();
    wrap(<ul><li onClick={onRow}><AnalystTargetRowChip row={row} /></li></ul>);
    await settle();
    const chip = screen.getByTestId('at-chip');                 // getBy: exactly one
    expect([chip.textContent, chip.className]).toEqual([RATED.compact, 'cm-badge at-chip at-chip--muted']);
    const a = screen.getByRole('link');
    expect(a.getAttribute('href')).toBe(`/sepa/${row.symbol}?tab=analysis`);
    expect(a.contains(chip)).toBe(true);
    fireEvent.click(a);
    fireEvent.click(chip);
    expect(onRow).not.toHaveBeenCalled();
  });

  it('beside other text it puts one space first', async () => {
    serve();
    const { container } = wrap(<p>MMTC<AnalystTargetRowChip row={FOLD} /></p>);
    await settle();
    expect(container.textContent).toBe(`MMTC ${RATED.compact}`);
  });

  it('cell: its own line in the ticker cell, no lead space, same cells; the row does not toggle', async () => {
    serve();
    const toggle = vi.fn();
    wrap(<table><tbody><tr onClick={toggle}><td><AnalystTargetRowChip row={TOP} cell /></td><td>{TOP.group}</td></tr></tbody></table>);
    await settle();
    const cells = screen.getAllByRole('cell');
    expect(cells).toHaveLength(2);
    expect(cells[0].textContent).toBe(RATED.compact);
    expect(within(cells[0]).getByTestId('at-chip').className).toBe('at-chip--cell at-chip at-chip--muted');
    fireEvent.click(within(cells[0]).getByRole('link'));
    expect(toggle).not.toHaveBeenCalled();
    fireEvent.click(cells[1]);                                  // the rest of the row still toggles
    expect(toggle).toHaveBeenCalledTimes(1);
  });
});

describe('nothing on file', () => {
  it.each(ROWS)('NEGATIVE: %s: compact and muted, says unknown, and reads as no rating', async (_n, row) => {
    serve(NONE);
    wrap(<><AnalystTargetRowChip row={row} /><AnalystTargetRowChip row={row} cell /></>);
    await settle();
    const chips = screen.getAllByTestId('at-chip');
    expect(chips).toHaveLength(2);
    for (const c of chips) {
      expect(c.textContent).toBe('🔭 Analyst: no data');
      expect(c.getAttribute('data-at-state')).toBe('no_data');
      expect(c.className).toContain('at-chip--muted');
      expect(c.className).not.toMatch(/-(warn|bad|good)\b/);
      expect(c.getAttribute('title')).toContain('Unknown, not a low rating.');
      expect(c.textContent).not.toMatch(/bearish|bullish|fail|weak|0%/i);
    }
  });
});

describe('requests', () => {
  it('NEGATIVE: no per-row request: both tabs\' rows, repeats and bad rows cost one', async () => {
    const f = serve();
    const many = Array.from({ length: 40 }, (_, i) => ({ ...CW, symbol: `S${i}` }));
    wrap(
      <>
        {many.map((r) => <AnalystTargetRowChip key={r.symbol} row={r} />)}
        {ROWS.map(([n, r]) => <AnalystTargetRowChip key={n} row={r} />)}
        <AnalystTargetRowChip row={CW} />
        <AnalystTargetRowChip row={null} />
      </>,
    );
    await settle();
    expect(f).toHaveBeenCalledTimes(1);
    expect(askedBy(f)[0].sort()).toEqual([...many.map((r) => r.symbol), 'AAAA', 'CART', 'MMTC', 'ZZTA'].sort());
    expect(screen.getAllByTestId('at-chip')).toHaveLength(45);
  });

  it.each<[string, unknown]>([
    ['null', null], ['undefined', undefined], ['{}', {}], ['a null symbol', { symbol: null }], ['an empty symbol', { symbol: '' }],
    ['a blank symbol', { symbol: '   ' }], ['a number', { symbol: 42 }], ['a list', { symbol: ['ONDS'] }],
  ])('NEGATIVE: row %s: nothing drawn, nothing asked', async (_n, row) => {
    const f = serve();
    const { container } = wrap(<><AnalystTargetRowChip row={row as never} /><AnalystTargetRowChip row={row as never} cell /></>);
    await settle();
    expect(container.innerHTML).toBe('');
    expect(f).not.toHaveBeenCalled();
  });

  it('NEGATIVE: while loading and after a failed read the row is as it was', async () => {
    serve(RATED, false);
    const { container } = wrap(<b>AAAA<AnalystTargetRowChip row={CW} /></b>);
    expect(container.innerHTML).toBe('<b>AAAA</b>');
    await settle();
    expect(container.innerHTML).toBe('<b>AAAA</b>');
  });
});
