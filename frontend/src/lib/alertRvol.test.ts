/* alertRvol (2026-12-30, spec alert_links §3.5). NEGATIVES: nothing served → nothing said; a missing value is never a zero. */
import { describe, expect, it } from 'vitest';
import { alertRvolNote } from './alertRvol';

const ok = {
  state: 'ok', reason: null, text: null, as_of: '2026-12-29', written_at: '2026-12-30T06:10', settled: true, asof_text: null,
  rvol: 2.35, prior_rvol: 1.1, delta: 1.25,
};
const say = (read: unknown, sym = 'MU') => alertRvolNote({ status: 'ready', reads: { MU: read } }, sym)?.text ?? null;

describe('alertRvolNote', () => {
  it('prior → now (change), and the day it closed', () => {
    expect(alertRvolNote({ status: 'ready', reads: { MU: ok } }, 'MU')).toEqual({ kind: 'rvol', text: 'Relative volume 1.10× → 2.35× (+1.25), 12-29 close.' });
    expect(say({ ...ok, rvol: 0.8, delta: -0.3 })).toBe('Relative volume 1.10× → 0.80× (-0.30), 12-29 close.');
  });
  it('volume that is not final says so in the served words', () => {
    expect(say({ ...ok, settled: false, asof_text: 'as of 16:05, not final' })).toBe('Relative volume 1.10× → 2.35× (+1.25), 12-29 close (as of 16:05, not final).');
  });
  it('a half day keeps its served caveat; NEGATIVE: none served, junk, or no value → no caveat', () => {
    expect(say({ ...ok, half_text: '12-24 was a half day' })).toBe('Relative volume 1.10× → 2.35× (+1.25), 12-29 close. 12-24 was a half day.');
    for (const half_text of [null, '', 7]) expect(say({ ...ok, half_text })).toBe('Relative volume 1.10× → 2.35× (+1.25), 12-29 close.');
    expect(say({ ...ok, half_text: '12-24 was a half day', rvol: null })).toBe('Relative volume unavailable.');
  });
  it('NEGATIVE: no prior session → said, not drawn as 0; no date → no date', () => {
    expect(say({ ...ok, prior_rvol: null, delta: null })).toBe('Relative volume 2.35×, prior session unavailable, 12-29 close.');
    expect(say({ ...ok, as_of: null })).toBe('Relative volume 1.10× → 2.35× (+1.25).');
  });
  it('NEGATIVE: unavailable keeps the served reason; no read, another name, junk → plain "unavailable"', () => {
    expect(say({ ...ok, state: 'unavailable', text: 'unavailable · 12 of 21 bars', rvol: null })).toBe('Relative volume unavailable · 12 of 21 bars.');
    for (const r of [null, 7, {}, { ...ok, rvol: null }, { ...ok, rvol: 'x' }]) expect(say(r)).toBe('Relative volume unavailable.');
    expect(say(ok, 'NVDA')).toBe('Relative volume unavailable.');
    for (const raw of [7, 'x', [], {}, { status: 'ready' }]) expect(alertRvolNote(raw, 'MU')?.text).toBe('Relative volume unavailable.');
  });
  it('NEGATIVE: an error block → its served sentence; nothing served → null', () => {
    expect(alertRvolNote({ status: 'error', text: 'Relative volume could not be read.' }, 'MU')?.text).toBe('Relative volume could not be read.');
    for (const raw of [null, undefined]) expect(alertRvolNote(raw, 'MU')).toBeNull();
  });
});
