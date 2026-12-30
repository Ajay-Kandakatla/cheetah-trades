import { describe, expect, it } from 'vitest';
import FX from '../components/__fixtures__/luk_undercut_2026_12_30.json';
import {
  LUK_UNDERCUT_PATH, LU_KINDS, LU_STAGES, luBuilt, luCount, luPartHasRows, luPct, parseUndercut, undercutUrl,
} from './lukUndercut';

/* 🥇 Luk undercut / reclaim (2026-12-30): the served payload, read defensively. SYNTHETIC names only. */
type Any = any;
const clone = (x: unknown): Any => JSON.parse(JSON.stringify(x));

describe('parseUndercut on the frozen payloads', () => {
  it('keeps every group, row, count and word of all three', () => {
    for (const key of ['luk_pass', 'golden_cross', 'never_run'] as const) {
      const raw = clone(FX[key]);
      const p = parseUndercut(raw)!;
      expect(p.title, key).toBe('Undercut · reclaim · observation, unmeasured');
      expect(p.kinds.map((k) => k.key), key).toEqual([...LU_KINDS]);
      expect(p.main!.groups.map((g) => [g.stage, g.names_n, g.rows_n, g.rows.length]), key)
        .toEqual(raw.main.groups.map((g: Any) => [g.stage, g.names_n, g.rows_n, g.rows.length]));
      expect([...p.main!.groups.map((g) => g.stage)].sort(), key).toEqual([...LU_STAGES].sort());
      expect(p.fold, key).toEqual(raw.fold);
      expect(p.refresh_sec, key).toBe(30);
      expect(p.summary_text, key).toBe(raw.summary_text);
    }
  });

  it('last known keeps a row of any stage, off the list, with its last read time', () => {
    const lk = parseUndercut(clone(FX.luk_pass))!.main!.last_known!;
    expect(lk.rows.map((r) => [r.symbol, r.stage, r.on_list, r.last_read_text])).toEqual([['DDD', 'invalidated', false, 'last read 09:56 ET']]);
  });

  it('late: true, false and null stay three different things', () => {
    const p = parseUndercut(clone(FX.luk_pass))!;
    expect(p.main!.groups[1].rows[0].steps.map((s) => s.late)).toEqual([true, false]);
    expect(parseUndercut(clone(FX.golden_cross))!.daily!.rows.map((r) => r.late)).toEqual([null, null]);
  });

  it('NEGATIVE: a row whose stage is not its group, an unknown kind and an unknown stage are dropped', () => {
    const raw = clone(FX.luk_pass);
    const good = raw.main.groups[0].rows[0];
    raw.main.groups[0].rows = [{ ...good, stage: 'breach' }, { ...good, kind: 'ema200' }, { ...good, symbol: '' }, 7, null, good];
    raw.main.groups.push({ stage: 'a_plus', label: 'x', rows: [good] });
    raw.main.last_known.rows.push({ ...good, stage: 'mystery' });
    raw.kinds.push({ key: 'ema200', label: 'x' });
    const p = parseUndercut(raw)!;
    expect(p.main!.groups[0].rows.map((r) => r.symbol)).toEqual(['AAA']);
    expect(p.main!.groups).toHaveLength(5);
    expect(p.main!.last_known!.rows).toHaveLength(1);
    expect(p.kinds).toHaveLength(6);
  });

  it('NEGATIVE: an intraday row never passes as a daily one, nor the reverse', () => {
    const raw = clone(FX.golden_cross);
    raw.daily.rows.push(raw.main.groups[0].rows[0]);
    raw.main.last_known.rows.push(raw.daily.rows[0]);
    const p = parseUndercut(raw)!;
    expect(p.daily!.rows.map((r) => r.symbol)).toEqual(['EEE', 'FFF']);
    expect(p.main!.last_known!.rows).toEqual([]);
  });

  it('NEGATIVE: every key null, or every key missing, still parses and holds nothing', () => {
    const nulls = Object.fromEntries(Object.keys(FX.luk_pass).map((k) => [k, null]));
    for (const raw of [{ ...nulls, state: 'ok' }, { state: 'ok' }]) {
      const p = parseUndercut(raw)!;
      expect(p.main).toBeNull();
      expect(p.kinds).toEqual([]);
      expect(p.refresh_sec).toBeNull();
      expect(p.title).toContain('unmeasured');
    }
  });

  it('NEGATIVE: junk is null, and a zero or negative refresh is no refresh', () => {
    for (const x of [null, undefined, 7, 'x', [], {}, { state: 'live' }, { tiles: [], tab: 'luk' }]) expect(parseUndercut(x)).toBeNull();
    for (const s of [0, -5, 'x', NaN]) expect(parseUndercut({ state: 'ok', refresh_sec: s })!.refresh_sec).toBeNull();
    expect(parseUndercut({ state: 'off', title: 'Undercut · reclaim' })!.state).toBe('off');
  });
});

describe('words and the address', () => {
  it('the address carries only what was chosen', () => {
    expect(undercutUrl({ cohort: '', kind: '', full: false })).toBe(LUK_UNDERCUT_PATH);
    expect(undercutUrl({ cohort: 'golden_cross', kind: 'ema21', full: true })).toBe('/chart-maps/undercut?cohort=golden_cross&kind=ema21&full=1');
  });
  it('a count is names; the rows are named only when one name holds more than one', () => {
    expect(luCount(1, 1)).toBe('1 name');
    expect(luCount(1, 2)).toBe('1 name, 2 rows');
    expect(luCount(0)).toBe('0 names');
    expect(luCount(null, 3)).toBe('');
    expect([luPct(0.46), luPct(-0.22), luPct(0), luPct(null)]).toEqual(['+0.46%', '-0.22%', '0.00%', null]);
  });
  it('how much the Golden Cross list was built from: the served counts, on that entry only', () => {
    for (const key of ['luk_pass', 'golden_cross'] as const) {
      const [luk, gold] = parseUndercut(clone(FX[key]))!.cohorts;
      expect([gold.scanned_n, gold.stale_n, gold.no_bars_n], key).toEqual([2740, 8, 0]);
      expect(luBuilt(gold), key).toBe('list built from 2,740 names read · 8 stale · 0 with no bars');
      expect([luk.scanned_n, luk.stale_n, luk.no_bars_n, luBuilt(luk)], key).toEqual([null, null, null, null]);
    }
  });
  it('NEGATIVE: a missing, null or unreadable count is no line, never a 0', () => {
    const gold = parseUndercut(clone(FX.golden_cross))!.cohorts[1];
    expect(luBuilt(null)).toBeNull();
    expect(luBuilt(parseUndercut(clone(FX.never_run))!.cohorts[1])).toBeNull();
    for (const k of ['scanned_n', 'stale_n', 'no_bars_n']) {
      for (const v of [undefined, null, '8', NaN]) {
        const raw = clone(FX.golden_cross);
        raw.cohorts[1][k] = v;
        expect(luBuilt(parseUndercut(raw)!.cohorts[1]), `${k}=${String(v)}`).toBeNull();
      }
    }
    expect(luBuilt({ ...gold, scanned_n: 1, stale_n: 0, no_bars_n: 1 })).toBe('list built from 1 name read · 0 stale · 1 with no bars');
  });
  it('a part with only a last known row still has rows; null has none', () => {
    const p = parseUndercut(clone(FX.luk_pass))!;
    expect(luPartHasRows({ ...p.main!, groups: [] })).toBe(true);
    expect(luPartHasRows(parseUndercut(clone(FX.never_run))!.main)).toBe(false);
    expect(luPartHasRows(null)).toBe(false);
  });
});
