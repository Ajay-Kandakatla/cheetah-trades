import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/setup_watch_2026_12_30.json';
import {
  SETUP_WATCH_PATH, SW_ALLOWED, SW_GROUPS, parseSetupWatch, swChip, swPartly, type SwGroupKey, type SwPayload,
} from './setupWatch';

/* 🥇 Luk alerts (draft), 2026-12-30. The shared SYNTHETIC fixture. The parser moves no state and computes no number. */
const copy = () => JSON.parse(JSON.stringify(fixture));
const ok = (x: unknown) => parseSetupWatch(x) as SwPayload;
const group = (p: SwPayload, k: SwGroupKey) => p.groups.find((g) => g.key === k)!;

describe('parseSetupWatch', () => {
  it('reads the fixture: six groups in order, every row, served text untouched', () => {
    const p = ok(copy());
    expect(SETUP_WATCH_PATH).toBe('/chart-maps/setup-watch');
    expect(p.groups.map((g) => g.key)).toEqual([...SW_GROUPS]);
    expect(p.groups.flatMap((g) => g.rows.map((r) => r.symbol))).toEqual(['AAA', 'BBB', 'GGB', 'CCC', 'DDD', 'EEE', 'FFF']);
    expect(p.groups.map((g) => g.closed)).toEqual([false, false, false, false, true, false]);
    expect(p.mode_text).toBe(fixture.mode_text);
    expect(p.refresh_sec).toBe(30);
    expect(group(p, 'aplus').rows[0].then).toEqual({ at_et: '09:36', trigger: '41.20', stop: '40.60 (−1.5%)', r: '$0.60' });
    expect(group(p, 'ended').rows[0].now).toEqual(fixture.groups[4].rows[0].now);
    expect(group(p, 'aplus').rows[0].draft).toEqual(fixture.groups[0].rows[0].draft);
  });

  it('puts groups in the page order whatever order they are served in, and drops an unknown one', () => {
    const f = copy();
    f.groups.reverse();
    f.groups.push({ key: 'winners', label: 'Winners', n: 1, rows: [f.groups[0].rows[0]] });
    expect(ok(f).groups.map((g) => g.key)).toEqual([...SW_GROUPS]);
  });

  it('NEGATIVE: a state is only ever drawn in a group that may hold it', () => {
    const all = ['confirmed_aplus', 'forming', 'building', 'armed', 'triggered_earlier', 'expired', 'new', 'aplus', '', null];
    for (const k of SW_GROUPS) {
      const f = copy();
      const base = f.groups[0].rows[0];
      f.groups = [{ key: k, label: 'x', n: 1, rows: all.map((state, i) => ({ ...base, id: String(i), state })) }];
      expect(group(ok(f), k).rows.map((r) => r.state), k).toEqual(all.filter((s) => (SW_ALLOWED[k] as unknown[]).includes(s)));
    }
    expect(SW_GROUPS.filter((k) => SW_ALLOWED[k].includes('confirmed_aplus'))).toEqual(['aplus']);
    expect(SW_ALLOWED.aplus).toEqual(['confirmed_aplus']);
  });

  it('NEGATIVE: a potential whose served label says A+ falls back to its own word', () => {
    const f = copy();
    f.groups[1].rows[0].state_label = 'A+ soon';
    const g = group(ok(f), 'forming');
    expect(swChip(g.rows[0], 'forming')).toBe('forming · not A+');
  });

  it('off, hidden and junk', () => {
    expect(parseSetupWatch({ state: 'off', title: 'Luk alerts (draft)' })).toEqual({ state: 'off', title: 'Luk alerts (draft)' });
    for (const x of [{ state: 'hidden' }, null, undefined, [], 'x', 7, {}, { state: 'later' }, { tiles: [], tab: 'luk' }]) {
      expect(parseSetupWatch(x)).toBeNull();
    }
  });

  it('missing arrays read as empty and broken rows are skipped', () => {
    const p = ok({ state: 'ok', groups: [{ key: 'new', label: 'New', n: 'x', rows: [null, { symbol: 'AAA' }, { id: 'a', state: 'new' }, { id: 'b', symbol: 'BBB', state: 'new' }] }] });
    expect([p.title, p.run, p.fold, p.refresh_sec]).toEqual(['Luk alerts (draft)', null, [], null]);
    expect(p.groups[0].rows).toHaveLength(1);
    expect(p.groups[0].rows[0]).toMatchObject({ symbol: 'BBB', lists: [], met: [], missing: [], then: null, now: null, draft: null, state_label: 'new' });
    expect(ok({ state: 'unavailable', fault_text: 'down' })).toMatchObject({ state: 'unavailable', groups: [], fault_text: 'down' });
    for (const refresh_sec of [0, -5, '30', null]) expect(ok({ state: 'ok', refresh_sec }).refresh_sec).toBeNull();
  });

  it('chip words, and a met criterion that is only partly judged', () => {
    const p = ok(copy());
    expect(p.groups.map((g) => swChip(g.rows[0], g.key))).toEqual(
      ['A+', 'forming · not A+', 'building · not A+', 'broke earlier', 'was forming', 'new']);
    expect(swPartly(group(p, 'forming').rows[0])).toEqual(['stop within 5% · half-ADR not judged']);
    expect(swPartly(group(p, 'aplus').rows[0])).toEqual([]);
  });
});
