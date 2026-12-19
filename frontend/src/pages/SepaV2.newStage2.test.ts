/* SepaV2.applyFilters — the 🆕 New Stage 2 clause on /sepa-v2 (Ajay
 * 2026-12-18). The table shares SepaFilterBar, so a chip that did nothing
 * there would be a bug. Pins: chip on keeps only new rows; chip off /
 * undefined returns exactly the rows it returned before; the single-row
 * `passesOthers` form the V2 count line uses agrees with the list form (C8). */
import { describe, it, expect } from 'vitest';
import { applyFilters } from './SepaV2';
import type { SepaFilters } from '../components/SepaFilterBar';
import type { SepaCandidate } from '../hooks/useSepa';
import { isNewStage2, newStage2Counts } from '../lib/stageTurn';

const OPEN: SepaFilters = {
  rating: 'ALL', setup: 'ALL', rsMin: 0, search: '', showAll: true,
  dmEligibleOnly: false, volX15Only: false, hideEarningsSoon: false, type: 'all',
  pioneerOnly: false, stage: 'ALL', moatMin: 0, hideDistributing: false, whalesAccumOnly: false,
  hedgeFundTopBuyer: false, potusFamilyOnly: false, usGovOnly: false, insiderClusterBuy: false,
  momentumLeaderOnly: false, bounceDemandOnly: false, weekly21SmaPass: false, atrPctMax: 0, adxMin: 0,
  sortBy: 'score',
};

const TURN = {
  from_stage: 3, entered_date: '2026-12-11', sessions_ago: 5,
  back_in_sessions_ago: 0, back_in_date: '2026-12-18', as_of: '2026-12-18',
  path: [3, 1, 3, 1, 3, 1, 3], from_volume_only: false, stage2_sessions: 3,
};

const mk = (symbol: string, stage: number | null, turn: unknown, rs = 90, extra: Record<string, unknown> = {}) => {
  const r: any = { symbol, score: 70, rs_rank: rs, stage: stage == null ? null : { stage, label: `Stage ${stage}`, dist_200_pct: 5 }, ...extra };
  if (turn !== undefined) r.stage_turn = turn;
  return r as SepaCandidate;
};

const ROWS: SepaCandidate[] = [
  mk('NEW1', 2, TURN),
  mk('NEW2', 2, { ...TURN, from_stage: 1, path: [1], back_in_sessions_ago: 5, back_in_date: '2026-12-11' }),
  mk('NEWWEAK', 2, TURN, 40),
  mk('OLD', 2, null),
  mk('NOKEY', 2, undefined),
  mk('S3LEFT', 3, TURN),
  mk('BAD', 2, { ...TURN, path: [3, 2] }),
  mk('NOSTAGE', null, TURN),
];

describe('SepaV2.applyFilters — 🆕 newStage2Only', () => {
  it('chip on keeps only the new Stage-2 rows', () => {
    const out = applyFilters(ROWS, { ...OPEN, newStage2Only: true }, true);
    expect(out.map((r) => r.symbol)).toEqual(['NEW1', 'NEW2', 'NEWWEAK']);
    expect(out.every((r) => isNewStage2(r))).toBe(true);
  });

  it('chip off and chip undefined return the same rows as before the clause existed (negative)', () => {
    const before = applyFilters(ROWS, OPEN, true).map((r) => r.symbol);
    expect(before).toEqual(ROWS.map((r) => r.symbol));
    expect(applyFilters(ROWS, { ...OPEN, newStage2Only: false }, true).map((r) => r.symbol)).toEqual(before);
  });

  it('AND with RS: chip on + rsMin 70 drops the weak new row', () => {
    const out = applyFilters(ROWS, { ...OPEN, newStage2Only: true, rsMin: 70 }, true);
    expect(out.map((r) => r.symbol)).toEqual(['NEW1', 'NEW2']);
  });

  it('the single-row passesOthers form agrees with the list form on a mixed list (C8)', () => {
    const f: SepaFilters = { ...OPEN, newStage2Only: true, rsMin: 70 };
    const others = { ...f, newStage2Only: false };
    const listForm = new Set(applyFilters(ROWS, others, true).map((r) => r.symbol));
    for (const r of ROWS) {
      expect(applyFilters([r], others, true).length === 1).toBe(listForm.has(r.symbol));
    }
    const c = newStage2Counts(ROWS, (r) => applyFilters([r], others, true).length === 1);
    // OLD, NOKEY, S3LEFT, BAD, NOSTAGE pass the others but are not new; NEWWEAK is new but fails RS.
    expect(c).toEqual({ inList: 3, hidByChip: 5, hidByOthers: 1, widenAdds: 0 });
    // rows shown by the chip = inList − hidByOthers
    expect(applyFilters(ROWS, f, true).length).toBe(c.inList - c.hidByOthers);
  });
});
