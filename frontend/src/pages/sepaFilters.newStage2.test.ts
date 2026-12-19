/* passesSepaFilters — the 🆕 New Stage 2 clause (Ajay 2026-12-18: "recently
 * moved from S3 to S2 or S1 to S2 or S4 to S2 … I wanna see recent turned
 * ones").
 *
 * Pins, with negatives:
 *   - chip on keeps Stage 2 + a valid served turn; hides Stage 2 with a null
 *     turn, a row with no key, Stage 3 with a leftover turn, a malformed turn;
 *   - chip off AND chip undefined (an older persisted filter object) gate nothing;
 *   - AND with the other chips (stage 3, volume);
 *   - the widen count through the REAL gate chain, the two predicates built
 *     exactly as Sepa.tsx builds them (C4);
 *   - source pins: counts only on the 'all' tab, the tag at the three /sepa
 *     card mounts, and NOT on Kell / TopConfluence / CrossJunctions (C8, C9). */
import { describe, it, expect } from 'vitest';
import { passesSepaFilters, type SepaFilterDeps } from './Sepa';
import type { SepaFilters } from '../components/SepaFilterBar';
import type { SepaCandidate } from '../hooks/useSepa';
import { NEW_STAGE2_WIDEN, newStage2Counts } from '../lib/stageTurn';

const OPEN: SepaFilters = {
  rating: 'ALL', setup: 'ALL', decision: 'ALL', rsMin: 0, search: '', showAll: true,
  dmEligibleOnly: false, type: 'all', pioneerOnly: false, stage: 'ALL', moatMin: 0,
  hideDistributing: false, volX15Only: false, hideEarningsSoon: false, whalesAccumOnly: false,
  hedgeFundTopBuyer: false, potusFamilyOnly: false, usGovOnly: false, insiderClusterBuy: false,
  momentumLeaderOnly: false, bounceDemandOnly: false, weekly21SmaPass: false, atrPctMax: 0, adxMin: 0,
  sortBy: 'score',
};
const ON: SepaFilters = { ...OPEN, newStage2Only: true };

const DEPS: SepaFilterDeps = { earningsMap: new Map(), whalesFlow: new Map(), bounceRoom: new Map() };

const TURN = {
  from_stage: 1, entered_date: '2026-12-15', sessions_ago: 3,
  back_in_sessions_ago: 3, back_in_date: '2026-12-15', as_of: '2026-12-18',
  path: [1], from_volume_only: false, stage2_sessions: 4,
};

const row = (over: Record<string, unknown> = {}): SepaCandidate => ({
  symbol: 'ABC', score: 80, rs_rank: 90,
  stage: { stage: 2, label: 'Stage 2', dist_200_pct: 10 },
  volume: { last_vol: 3_000_000, avg_vol_50: 1_000_000 },
  stage_turn: TURN,
  ...over,
} as unknown as SepaCandidate);

describe('passesSepaFilters — 🆕 newStage2Only', () => {
  it('chip on: a Stage-2 row with a valid turn passes', () => {
    expect(passesSepaFilters(row(), ON, DEPS)).toBe(true);
  });

  it('chip on: hides Stage 2 with stage_turn null, a row without the key, Stage 3 with a leftover turn, a malformed turn (negatives)', () => {
    expect(passesSepaFilters(row({ stage_turn: null }), ON, DEPS)).toBe(false);
    const noKey = row() as any; delete noKey.stage_turn;
    expect(passesSepaFilters(noKey, ON, DEPS)).toBe(false);
    expect(passesSepaFilters(row({ stage: { stage: 3, label: 'Stage 3', dist_200_pct: 2 } }), ON, DEPS)).toBe(false);
    expect(passesSepaFilters(row({ stage_turn: { ...TURN, from_stage: 2 } }), ON, DEPS)).toBe(false);
    expect(passesSepaFilters(row({ stage_turn: { ...TURN, path: [] } }), ON, DEPS)).toBe(false);
    expect(passesSepaFilters(row({ stage_turn: { ...TURN, entered_date: 'Dec 15' } }), ON, DEPS)).toBe(false);
    expect(passesSepaFilters(row({ stage: null }), ON, DEPS)).toBe(false);
  });

  it('chip off and chip undefined (an older persisted filter object) gate nothing (negative)', () => {
    const OFF: SepaFilters = { ...OPEN, newStage2Only: false };
    const UNDEF: SepaFilters = { ...OPEN };
    expect('newStage2Only' in UNDEF).toBe(false);
    const noKey = row() as any; delete noKey.stage_turn;
    const rows = [row(), row({ stage_turn: null }), noKey,
      row({ stage: { stage: 3, label: 'Stage 3', dist_200_pct: 2 } }),
      row({ stage_turn: { ...TURN, path: [7] } })];
    for (const r of rows) {
      expect(passesSepaFilters(r, OFF, DEPS)).toBe(true);
      expect(passesSepaFilters(r, UNDEF, DEPS)).toBe(true);
    }
  });

  it('AND with the stage chip: chip on + stage 3 → nothing passes', () => {
    const both: SepaFilters = { ...ON, stage: 3 };
    expect(passesSepaFilters(row(), both, DEPS)).toBe(false);
    expect(passesSepaFilters(row({ stage: { stage: 3, label: 'Stage 3', dist_200_pct: 2 } }), both, DEPS)).toBe(false);
    // and chip on + stage 2 keeps the new row (the stage chip is not touched)
    expect(passesSepaFilters(row(), { ...ON, stage: 2 }, DEPS)).toBe(true);
  });

  it('AND with the volume chip: chip on + volX15Only still applies the volume clause', () => {
    const both: SepaFilters = { ...ON, volX15Only: true };
    expect(passesSepaFilters(row(), both, DEPS)).toBe(true);
    expect(passesSepaFilters(row({ volume: { last_vol: 1_000_000, avg_vol_50: 1_000_000 } }), both, DEPS)).toBe(false);
  });
});

describe('🆕 widen arithmetic through the real gate chain (C4)', () => {
  // Built exactly as Sepa.tsx builds the counts memo.
  const counts = (rows: SepaCandidate[], filters: SepaFilters) => newStage2Counts(
    rows,
    (r) => passesSepaFilters(r, { ...filters, newStage2Only: false }, DEPS),
    (r) => passesSepaFilters(r, { ...filters, ...NEW_STAGE2_WIDEN, newStage2Only: false }, DEPS),
  );
  const PASSES = row({ symbol: 'ALLP' });
  const QUIET = row({ symbol: 'QUIET', volume: { last_vol: 900_000, avg_vol_50: 1_000_000 } });
  const WEAK = row({ symbol: 'WEAK', rs_rank: 40 });
  const OLD = row({ symbol: 'OLD', stage_turn: null });
  const F: SepaFilters = { ...ON, volX15Only: true, rsMin: 70 };

  it('one passes, one fails only volume, one fails only RS 70 → hidByOthers 2, widenAdds 1', () => {
    const c = counts([PASSES, QUIET, WEAK, OLD], F);
    expect(c).toEqual({ inList: 3, hidByChip: 1, hidByOthers: 2, widenAdds: 1 });
    // rows shown = inList − hidByOthers
    const shown = [PASSES, QUIET, WEAK, OLD].filter((r) => passesSepaFilters(r, F, DEPS));
    expect(shown.map((r) => r.symbol)).toEqual(['ALLP']);
    expect(shown.length).toBe(c.inList - c.hidByOthers);
  });

  it('after applying NEW_STAGE2_WIDEN: hidByOthers 1, widenAdds 0 — the button has nothing left to add (negative)', () => {
    const widened: SepaFilters = { ...F, ...NEW_STAGE2_WIDEN };
    const c = counts([PASSES, QUIET, WEAK, OLD], widened);
    expect(c.hidByOthers).toBe(1);
    expect(c.widenAdds).toBe(0);
  });

  it('the widen object clears exactly decision, setup and the volume chip — never RS or earnings', () => {
    expect(Object.keys(NEW_STAGE2_WIDEN).sort()).toEqual(['decision', 'setup', 'volX15Only']);
  });
});

/* tsc-safe source read (the GajjalaBoard.legend.test precedent). */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('🆕 source pins (C8, C9)', () => {
  it('Sepa.tsx computes the counts only on the all tab and passes stageTurnTag at its three card mounts', async () => {
    const src = await readSource('src/pages/Sepa.tsx');
    expect(src).toMatch(/filters\.newStage2Only && activeTab === 'all' && ns2State === 'ok'/);
    expect(src).toMatch(/counts=\{activeTab === 'all' \? ns2Counts : null\}/);
    expect(src).toContain("if (filters.newStage2Only && !isNewStage2(r)) return false;");
    expect((src.match(/^\s*stageTurnTag\s*$/gm) || []).length).toBe(3);
    expect((src.match(/<SepaCandidateCard\b/g) || []).length).toBe(3);
    // the sepa_filters_v3 key is not bumped
    expect(src).toContain("localStorage.getItem('sepa_filters_v3')");
    expect(src).not.toContain('sepa_filters_v4');
  });

  it('Kell, TopConfluence and CrossJunctions do not pass stageTurnTag (negative)', async () => {
    for (const f of ['src/pages/Kell.tsx', 'src/components/TopConfluence.tsx', 'src/components/CrossJunctions.tsx']) {
      expect(await readSource(f)).not.toContain('stageTurnTag');
    }
  });

  it('no typed rule number in the wiring — the window comes from the served stage_turn_rule', async () => {
    const src = await readSource('src/pages/Sepa.tsx');
    expect(src).toContain('validRule((data as any)?.stage_turn_rule)');
    expect(src).not.toMatch(/window_sessions\s*[:=]\s*\d/);
    expect(src).not.toMatch(/min_sessions_out\s*[:=]\s*\d/);
  });
});
