// ✨ 🎯 A+ winner = +15% from the trigger (Ajay 2026-11-29; was +30% from 11-26). Spec win15 §3.6. Placed past index 100
// right above the 📊 volume-profile entry, his words verbatim, history ✨ keep +30% only as "until your 11-29 change";
// NEGATIVES below. Pinned by scripts/contracts.mjs ("🎯 A+ winner = +15% (2026-11-29)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const ID = 'gajjala-aplus-winner-15pct-2026-11-29';
const HIS_1 = 'Ok lets change that rule now I think even 15% is a win.. I am getting better with entries now..';
const HIS_2 = 'Its just takes patience with right setup';
const FADE = 'Horizontal fades are 🧠 potentials, never A+, so this tag does not cover them.';
const at = NEW_FEATURES.findIndex((x) => x.id === ID);
const f = NEW_FEATURES[at];

describe('✨ 🎯 A+ winner = +15% (2026-11-29)', () => {
  it('is listed once, past index 100, right above the 📊 volume-profile entry; NEW_FEATURES[102] unchanged', () => {
    expect(at).toBeGreaterThan(100);
    expect(NEW_FEATURES.filter((x) => x.id === ID).length).toBe(1);
    expect(f.addedAt).toBe('2026-11-29');
    expect(f.route).toBe('/chart-maps?tab=replays');
    expect(NEW_FEATURES[at + 1].id).toBe('gajjala-watch-volume-profile-2026-11-29');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
  });

  it('quotes both of his sentences in curly quotes and says what changed and what did not', () => {
    expect(f.label).toContain(`“${HIS_1}”`);
    expect(f.label).toContain(`“${HIS_2}”`);
    for (const w of ['+15% or more above its A+ trigger', '(it was +30% from 11-26)', 'BNAI', 'The Track record grade (W +1R / L −1R) is unchanged',
      'studies already reported stay at +30%', 'No alert, gate, stop or entry changed.', 'UNMEASURED', 'Not advice.',
      "every A+ reel's label updated", 'were not re-made', 'the 5-min reels set aside on 11-26']) expect(f.label).toContain(w);
  });

  it('says the exact horizontal-fade sentence (fades are not covered)', () => {
    expect(f.label).toContain(FADE);
  });

  it('NEGATIVE: no straight double quote, never the b-word, signal or edge, never "relabel"', () => {
    expect(f.label).not.toContain('"');
    expect(f.label).not.toMatch(/\bbounc/i);
    expect(f.label).not.toMatch(/\b(signal|edge)s?\b/i);
    expect(f.label).not.toMatch(/relabel/i);
  });

  it('NEGATIVE: never states +30% as the live bar', () => {
    expect(f.label).not.toContain('+30% or more above');
  });

  it('NEGATIVE: no other ✨ states +30% above the A+ trigger as current', () => {
    const bad = NEW_FEATURES.filter((x) => /\+30% or more above the A\+ trigger/.test(x.label) && !x.label.includes('until your 11-29 change'));
    expect(bad.map((x) => x.id)).toEqual([]);
  });

  it('the two history ✨ now state +15% and keep +30% as history', () => {
    const runners = NEW_FEATURES.find((x) => x.id === 'gajjala-watch-runners-two-weeks-2026-11-26');
    const replays = NEW_FEATURES.find((x) => x.id === 'chart-maps-replays-win30-groups-2026-11-26');
    expect(runners?.label).toContain('+15% or more above the A+ trigger after it rang (+30% until your 11-29 change)');
    expect(replays?.label).toContain('ran +15% or more above the A+ trigger the same session (to 8 PM; +30% until your 11-29 change);');
  });

  it('NEGATIVE: an unknown id is not listed', () => {
    expect(NEW_FEATURES.findIndex((x) => x.id === 'gajjala-aplus-winner-30pct-2026-11-29')).toBe(-1);
  });
});
