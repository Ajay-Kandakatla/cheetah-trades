/* 🆕 New Stage 2 — the client guard and wording (spec §3.5 / §4.2, 2026-12-18).
 * Negatives are the point: a malformed turn must never tag a card, a missing
 * rule must never print a number, and the line must say nothing while loading. */
import { describe, it, expect } from 'vitest';
import src from './stageTurn.ts?raw';
import {
  validTurn, validRule, isNewStage2, cameBack, shortDate, stageTurnLabel, stageTurnDetail,
  hasStageTurnField, newStage2State, newStage2Counts, newStage2LineText, NEW_STAGE2_WIDEN,
  type StageTurn,
} from './stageTurn';

const TURN: StageTurn = {
  from_stage: 1, entered_date: '2026-12-15', sessions_ago: 3,
  back_in_sessions_ago: 3, back_in_date: '2026-12-15', as_of: '2026-12-18',
  path: [1], from_volume_only: false, stage2_sessions: 4,
};
const turn = (over: Record<string, unknown> = {}) => ({ ...TURN, ...over });
const without = (k: string) => { const o: Record<string, unknown> = { ...TURN }; delete o[k]; return o; };
const ASST_PATH = [3, 1, 3, 1, 3, 1, 3, 1];

describe('validTurn', () => {
  it('accepts the §3.1 shape and returns it', () => {
    expect(validTurn(TURN)).toEqual(TURN);
    for (const fs of [1, 3, 4]) expect(validTurn(turn({ from_stage: fs, path: [fs] }))).not.toBeNull();
  });
  it('accepts the 8-item ASST path ending in from_stage 1 (no length cap, repeats allowed) [C3]', () => {
    expect(validTurn(turn({ from_stage: 1, path: ASST_PATH }))).not.toBeNull();
  });
  it('accepts a 20-item alternating path', () => {
    const p = Array.from({ length: 20 }, (_, i) => (i % 2 === 0 ? 3 : 4));
    expect(validTurn(turn({ from_stage: 4, path: p }))).not.toBeNull();
  });
  it('accepts sessions_ago 0 and a come-back', () => {
    expect(validTurn(turn({ sessions_ago: 0, back_in_sessions_ago: 0, stage2_sessions: 1 }))).not.toBeNull();
    expect(validTurn(turn({ sessions_ago: 5, back_in_sessions_ago: 0 }))).not.toBeNull();
  });
  it('NEG: non-objects', () => {
    for (const v of [null, undefined, {}, [], 'x', 3, true]) expect(validTurn(v)).toBeNull();
  });
  it('NEG: from_stage 2 / 5 / "1"', () => {
    for (const fs of [2, 5, '1', 0, null]) expect(validTurn(turn({ from_stage: fs, path: [fs] }))).toBeNull();
  });
  it('NEG: sessions_ago -1 / NaN / 1.5 / "3"', () => {
    for (const v of [-1, NaN, 1.5, '3', null, Infinity]) {
      expect(validTurn(turn({ sessions_ago: v, back_in_sessions_ago: 0 }))).toBeNull();
    }
  });
  it('NEG: back_in_sessions_ago -1 / greater than sessions_ago / missing / non-integer', () => {
    expect(validTurn(turn({ back_in_sessions_ago: -1 }))).toBeNull();
    expect(validTurn(turn({ back_in_sessions_ago: 4 }))).toBeNull();
    expect(validTurn(without('back_in_sessions_ago'))).toBeNull();
    expect(validTurn(turn({ back_in_sessions_ago: 1.5 }))).toBeNull();
  });
  it('NEG: stage2_sessions below 1 or not an integer', () => {
    for (const v of [0, -1, 1.5, '2', null]) expect(validTurn(turn({ stage2_sessions: v }))).toBeNull();
  });
  it('NEG: bad entered_date / back_in_date / as_of', () => {
    for (const k of ['entered_date', 'back_in_date', 'as_of']) {
      for (const v of ['2026-12-5', '12/15/2026', '2026-12-15T00:00:00', '', null, 20261215]) {
        expect(validTurn(turn({ [k]: v }))).toBeNull();
      }
    }
  });
  it('NEG: from_volume_only not a boolean', () => {
    for (const v of ['true', 1, null]) expect(validTurn(turn({ from_volume_only: v }))).toBeNull();
  });
  it('NEG: path empty / with a 2 / with a 7 / last item ≠ from_stage / not an array', () => {
    expect(validTurn(turn({ path: [] }))).toBeNull();
    expect(validTurn(turn({ path: [2, 1] }))).toBeNull();
    expect(validTurn(turn({ path: [7, 1] }))).toBeNull();
    expect(validTurn(turn({ path: ['1'] }))).toBeNull();
    expect(validTurn(turn({ from_stage: 1, path: [1, 3] }))).toBeNull();
    expect(validTurn(turn({ from_stage: 3, path: ASST_PATH }))).toBeNull();
    expect(validTurn(turn({ path: '1' }))).toBeNull();
    expect(validTurn(turn({ path: { 0: 1, length: 1 } }))).toBeNull();
  });
  it('NEG: any missing key', () => {
    for (const k of Object.keys(TURN)) expect(validTurn(without(k))).toBeNull();
  });
});

describe('validRule', () => {
  it('accepts {10, 10} and {0, 1} [P6]', () => {
    expect(validRule({ window_sessions: 10, min_sessions_out: 10 })).toEqual({ window_sessions: 10, min_sessions_out: 10 });
    expect(validRule({ window_sessions: 0, min_sessions_out: 1 })).toEqual({ window_sessions: 0, min_sessions_out: 1 });
  });
  it('NEG: window -1, sessions-out 0, floats, strings, missing, non-objects', () => {
    expect(validRule({ window_sessions: -1, min_sessions_out: 10 })).toBeNull();
    expect(validRule({ window_sessions: 10, min_sessions_out: 0 })).toBeNull();
    expect(validRule({ window_sessions: 1.5, min_sessions_out: 10 })).toBeNull();
    expect(validRule({ window_sessions: 10, min_sessions_out: 2.5 })).toBeNull();
    expect(validRule({ window_sessions: '10', min_sessions_out: 10 })).toBeNull();
    expect(validRule({ window_sessions: 10, min_sessions_out: '10' })).toBeNull();
    expect(validRule({ window_sessions: 10 })).toBeNull();
    expect(validRule({ min_sessions_out: 10 })).toBeNull();
    expect(validRule({ window_sessions: NaN, min_sessions_out: 10 })).toBeNull();
    for (const v of [null, undefined, [], 10, 'x']) expect(validRule(v)).toBeNull();
  });
});

describe('isNewStage2', () => {
  it('Stage 2 with a valid turn', () => {
    expect(isNewStage2({ stage: { stage: 2 }, stage_turn: TURN })).toBe(true);
  });
  it('NEG: stage 3 with a leftover turn; stage 2 with null; no key; stage null; null row; malformed turn', () => {
    expect(isNewStage2({ stage: { stage: 3 }, stage_turn: TURN })).toBe(false);
    expect(isNewStage2({ stage: { stage: 2 }, stage_turn: null })).toBe(false);
    expect(isNewStage2({ stage: { stage: 2 } })).toBe(false);
    expect(isNewStage2({ stage: null, stage_turn: TURN })).toBe(false);
    expect(isNewStage2({ stage_turn: TURN })).toBe(false);
    expect(isNewStage2(null)).toBe(false);
    expect(isNewStage2(undefined)).toBe(false);
    expect(isNewStage2({ stage: { stage: 2 }, stage_turn: turn({ path: [2] }) })).toBe(false);
  });
});

describe('cameBack', () => {
  it('true only when back_in_sessions_ago < sessions_ago', () => {
    expect(cameBack(TURN)).toBe(false);
    expect(cameBack(turn({ back_in_sessions_ago: 0 }) as StageTurn)).toBe(true);
  });
});

describe('shortDate [P4]', () => {
  it('splits the string', () => {
    expect(shortDate('2026-12-05')).toBe('Dec 5');
    expect(shortDate('2026-01-31')).toBe('Jan 31');
    expect(shortDate('2026-12-15')).toBe('Dec 15');
  });
  it('NEG: a non-date string comes back unchanged', () => {
    for (const s of ['soon', '', '2026-12-5', '12/05/2026', '2026-13-01', '2026-00-10']) expect(shortDate(s)).toBe(s);
  });
  it('NEG: source pin — no Date parsing anywhere in stageTurn.ts', () => {
    expect(src).not.toContain('new Date(');
    expect(src).not.toContain('Date.parse');
  });
});

describe('stageTurnLabel', () => {
  it('S{from}→S2 · {short date} for 1, 3 and 4', () => {
    for (const fs of [1, 3, 4]) {
      expect(stageTurnLabel(turn({ from_stage: fs, path: [fs] }) as StageTurn)).toBe(`S${fs}→S2 · Dec 15`);
    }
  });
  it('adds "· back in" on a come-back [C2]', () => {
    const t = turn({
      from_stage: 3, path: [3], entered_date: '2026-12-11', sessions_ago: 5,
      back_in_sessions_ago: 0, back_in_date: '2026-12-18', stage2_sessions: 2,
    }) as StageTurn;
    expect(stageTurnLabel(t)).toBe('S3→S2 · Dec 11 · back in Dec 18');
  });
  it('NEG: no " · back in " when it never slipped out; never "bounce", "today" or "ago"', () => {
    expect(stageTurnLabel(TURN)).not.toContain(' · back in ');
    const labels = [
      TURN, turn({ sessions_ago: 0, back_in_sessions_ago: 0 }), turn({ back_in_sessions_ago: 0 }),
    ].map((t) => stageTurnLabel(t as StageTurn).toLowerCase());
    for (const l of labels) {
      expect(l).not.toContain('bounce');
      expect(l).not.toContain('today');
      expect(l).not.toContain('ago');
    }
  });
});

describe('stageTurnDetail', () => {
  it('carries both ISO dates and the source stage', () => {
    const d = stageTurnDetail(TURN);
    expect(d).toContain('Turned Stage 2 on 2026-12-15, from Stage 1.');
    expect(d).toContain('(2026-12-18)');
  });
  it('detail 2 — 0 / 1 session / N sessions', () => {
    expect(stageTurnDetail(turn({ sessions_ago: 0, back_in_sessions_ago: 0, stage2_sessions: 1 }) as StageTurn))
      .toContain(' That is the last bar read (2026-12-18); in market hours it can still be forming, so this can change by the close.');
    const one = stageTurnDetail(turn({ sessions_ago: 1, back_in_sessions_ago: 1 }) as StageTurn);
    expect(one).toContain(' 1 session before the last bar read (2026-12-18).');
    expect(one).not.toContain('1 sessions');
    expect(stageTurnDetail(TURN)).toContain(' 3 sessions before the last bar read (2026-12-18).');
    expect(stageTurnDetail(TURN)).not.toContain('That is the last bar read');
  });
  it('detail 3 — unique stages, ascending, never the chain [C3]', () => {
    const d = stageTurnDetail(turn({ from_stage: 1, path: ASST_PATH }) as StageTurn);
    expect(d).toContain(' Before the turn it read Stage 1 and Stage 3.');
    expect(d).not.toContain('S3→S1');
    expect(d).not.toContain('→');
    expect(d.match(/Stage 3/g)?.length).toBe(1);
    const three = stageTurnDetail(turn({ from_stage: 1, path: [4, 3, 1] }) as StageTurn);
    expect(three).toContain(' Before the turn it read Stage 1, Stage 3 and Stage 4.');
  });
  it('NEG: no detail 3 with one unique stage', () => {
    expect(stageTurnDetail(TURN)).not.toContain('Before the turn');
  });
  it('detail 4 only when from_volume_only', () => {
    const v = ' The moving-average stack was already Stage 2; the volume read stopped disagreeing.';
    expect(stageTurnDetail(turn({ from_stage: 3, path: [3], from_volume_only: true }) as StageTurn)).toContain(v);
    expect(stageTurnDetail(turn({ from_stage: 3, path: [3] }) as StageTurn)).not.toContain('moving-average');
  });
  it('detail 5 only when cameBack', () => {
    const t = turn({
      from_stage: 3, path: [3], entered_date: '2026-12-11', sessions_ago: 5,
      back_in_sessions_ago: 0, back_in_date: '2026-12-18', stage2_sessions: 2,
    }) as StageTurn;
    expect(stageTurnDetail(t)).toContain(
      ' It slipped out of Stage 2 after that and came back on 2026-12-18: Stage 2 on 2 of the 6 sessions since the turn.',
    );
    expect(stageTurnDetail(TURN)).not.toContain('slipped out');
  });
  it('NEG: never "bounce"', () => {
    expect(stageTurnDetail(turn({ from_volume_only: true, back_in_sessions_ago: 0 }) as StageTurn).toLowerCase()).not.toContain('bounce');
  });
});

describe('hasStageTurnField', () => {
  it('true when one row has the key, even with null', () => {
    expect(hasStageTurnField([{ a: 1 }, { stage_turn: null }])).toBe(true);
  });
  it('NEG: empty list, rows without the key, non-objects', () => {
    expect(hasStageTurnField([])).toBe(false);
    expect(hasStageTurnField([{ a: 1 }, { stage: { stage: 2 } }])).toBe(false);
    expect(hasStageTurnField([null, undefined, 'stage_turn', 3, ['stage_turn']])).toBe(false);
  });
});

describe('newStage2State — 6-step order', () => {
  const RULE = { window_sessions: 10, min_sessions_out: 10 };
  const WITH = [{ stage_turn: null }];
  const OLD = [{ symbol: 'X' }];
  const base = { hasData: true, revalidating: false, historical: false, rule: RULE, rows: WITH as unknown[] };
  it('1. !hasData → loading', () => {
    expect(newStage2State({ ...base, hasData: false })).toBe('loading');
  });
  it('2. historical → past_date', () => {
    expect(newStage2State({ ...base, historical: true })).toBe('past_date');
  });
  it('3. a row carries the key → ok', () => {
    expect(newStage2State(base)).toBe('ok');
    expect(newStage2State({ ...base, revalidating: true, rule: undefined })).toBe('ok');
  });
  it('4. revalidating → loading', () => {
    expect(newStage2State({ ...base, rows: OLD, revalidating: true })).toBe('loading');
  });
  it('5. valid rule → ok when no rows, list_stale otherwise', () => {
    expect(newStage2State({ ...base, rows: [] })).toBe('ok');
    expect(newStage2State({ ...base, rows: OLD })).toBe('list_stale');
  });
  it('6. else → scan_predates', () => {
    expect(newStage2State({ ...base, rows: OLD, rule: undefined })).toBe('scan_predates');
    expect(newStage2State({ ...base, rows: OLD, rule: { window_sessions: -1, min_sessions_out: 10 } })).toBe('scan_predates');
  });
  it('NEG [C7]: nothing loaded yet is loading, never scan_predates', () => {
    expect(newStage2State({ hasData: false, revalidating: false, historical: false, rule: undefined, rows: [] })).toBe('loading');
  });
  it('NEG [P3]: a cached scan without the key while a fresh one is in flight → loading', () => {
    expect(newStage2State({ ...base, rows: OLD, rule: undefined, revalidating: true })).toBe('loading');
  });
  it('NEG: the same with revalidating false and no rule → scan_predates', () => {
    expect(newStage2State({ ...base, rows: OLD, rule: undefined, revalidating: false })).toBe('scan_predates');
  });
  it('NEG: historical wins over everything except !hasData', () => {
    expect(newStage2State({ ...base, historical: true, revalidating: true, rule: undefined, rows: OLD })).toBe('past_date');
    expect(newStage2State({ ...base, historical: true, hasData: false })).toBe('loading');
  });
});

describe('newStage2Counts [C4]', () => {
  type R = { id: string; stage: { stage: number } | null; stage_turn?: unknown; ok: boolean; wide?: boolean };
  const rows: R[] = [
    { id: 'n-pass', stage: { stage: 2 }, stage_turn: TURN, ok: true, wide: true },
    { id: 'n-fail-wide', stage: { stage: 2 }, stage_turn: TURN, ok: false, wide: true },
    { id: 'n-fail-narrow', stage: { stage: 2 }, stage_turn: TURN, ok: false, wide: false },
    { id: 'old-pass', stage: { stage: 2 }, stage_turn: null, ok: true, wide: true },
    { id: 's3-pass', stage: { stage: 3 }, stage_turn: TURN, ok: true, wide: true },
    { id: 'old-fail', stage: { stage: 2 }, ok: false, wide: true },
  ];
  const others = (r: R) => r.ok;
  const widened = (r: R) => !!r.wide;
  it('mixed list arithmetic', () => {
    const c = newStage2Counts(rows, others, widened);
    expect(c).toEqual({ inList: 3, hidByChip: 2, hidByOthers: 2, widenAdds: 1 });
    const shown = rows.filter((r) => others(r)).filter((r) => r.stage?.stage === 2 && r.stage_turn === TURN).length;
    expect(c.inList - c.hidByOthers).toBe(shown);
  });
  it('NEG: empty list → zeros', () => {
    expect(newStage2Counts([] as R[], others, widened)).toEqual({ inList: 0, hidByChip: 0, hidByOthers: 0, widenAdds: 0 });
  });
  it('NEG: passesOthers always false → hidByChip 0', () => {
    const c = newStage2Counts(rows, () => false, widened);
    expect(c.hidByChip).toBe(0);
    expect(c.hidByOthers).toBe(3);
  });
  it('NEG: passesWidened omitted → widenAdds 0', () => {
    expect(newStage2Counts(rows, others).widenAdds).toBe(0);
  });
  it('NEG: a row that already passes is never in widenAdds; a non-new row never is', () => {
    expect(newStage2Counts([rows[0]], others, () => true).widenAdds).toBe(0);
    expect(newStage2Counts([rows[3], rows[4], rows[5]], () => false, () => true).widenAdds).toBe(0);
  });
});

describe('newStage2LineText', () => {
  const C = { inList: 12, hidByChip: 240, hidByOthers: 0, widenAdds: 0 };
  it('the two served numbers are in the visible text [C1]', () => {
    const t = newStage2LineText('ok', C, { window_sessions: 7, min_sessions_out: 4 });
    expect(t).toContain('no more than 7 sessions back');
    expect(t).toContain('at least 4 sessions out');
    expect(t).toBe('🆕 12 new Stage 2 in this list · turned no more than 7 sessions back, after at least 4 sessions out of Stage 2 · this filter hides 240 other rows');
  });
  it('singular for 1', () => {
    const t = newStage2LineText('ok', C, { window_sessions: 1, min_sessions_out: 1 });
    expect(t).toContain('no more than 1 session back');
    expect(t).toContain('at least 1 session out');
    expect(t).not.toContain('1 sessions');
  });
  it('the hidByOthers part only when > 0', () => {
    expect(newStage2LineText('ok', C, null)).not.toContain('your other filters');
    expect(newStage2LineText('ok', { ...C, hidByOthers: 9 }, null))
      .toBe('🆕 12 new Stage 2 in this list · this filter hides 240 other rows · your other filters hide 9 of the 12');
  });
  it('counts null → "New Stage 2 only" + RULE', () => {
    expect(newStage2LineText('ok', null, { window_sessions: 10, min_sessions_out: 10 }))
      .toBe('🆕 New Stage 2 only · turned no more than 10 sessions back, after at least 10 sessions out of Stage 2');
    expect(newStage2LineText('ok', null, null)).toBe('🆕 New Stage 2 only');
  });
  it('the three message states verbatim', () => {
    expect(newStage2LineText('scan_predates', C, null)).toBe('🆕 New Stage 2 is not in the latest scan yet — it fills on the next scan.');
    expect(newStage2LineText('list_stale', C, null)).toBe('🆕 This list was loaded before the scan carried New Stage 2 — reload the page.');
    expect(newStage2LineText('past_date', C, null)).toBe('🆕 New Stage 2 is not stored for past scan dates.');
  });
  it("'loading' → ''", () => {
    expect(newStage2LineText('loading', C, { window_sessions: 10, min_sessions_out: 10 })).toBe('');
  });
  it('NEG: rule null → no digit other than the counts', () => {
    const t = newStage2LineText('ok', { inList: 5, hidByChip: 6, hidByOthers: 8, widenAdds: 0 }, null);
    const digits = t.replace(/Stage 2/g, '').match(/\d+/g);
    expect(digits).toEqual(['5', '6', '8', '5']);
  });
  it('NEG: an invalid rule object prints no rule part', () => {
    const bad = { window_sessions: -1, min_sessions_out: 10 } as any;
    expect(newStage2LineText('ok', null, bad)).toBe('🆕 New Stage 2 only');
  });
  it('NEG: never bounce / signal / buy / edge in any state', () => {
    const all = (['ok', 'scan_predates', 'list_stale', 'past_date'] as const)
      .map((s) => newStage2LineText(s, C, { window_sessions: 10, min_sessions_out: 10 }).toLowerCase()).join(' ');
    for (const w of ['bounce', 'signal', 'buy', 'edge']) expect(all).not.toContain(w);
  });
});

describe('NEW_STAGE2_WIDEN', () => {
  it('clears decision, setup and the volume chip — nothing else', () => {
    expect(NEW_STAGE2_WIDEN).toEqual({ decision: 'ALL', setup: 'ALL', volX15Only: false });
  });
});
