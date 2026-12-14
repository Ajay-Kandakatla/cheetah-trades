// ✨ ⏰ NOW lead + plain share words (Ajay 2026-12-13, spec twin §4 main-session). Listed once, directly above the
// 🅰️ 12-13 entry (no index pin moves); his sentence verbatim in curly quotes; says it replaces the 12-09 row wording
// (share beside clock share → share + times the average pace, clock share in the ⓘ); the 12-09 entry keeps its
// pinned phrase. The served phrases are READ from backend time_windows.py, never retyped. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'gajjala-clock-now-plain-2026-12-13';
const OLD = 'gajjala-clock-strip-2026-12-09';
const PAGE = 'gajjala-aplus-page-2026-12-13';
const HIS = '“I need to know which winder we are in.. I don\'t understand 33% vs 9.5”';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = (id: string) => NEW_FEATURES.find((f) => f.id === id)!;
const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };

async function backend(rel: string): Promise<string> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  return fs.readFileSync(path.resolve(here, '../../../backend', rel), 'utf8');
}
const tpl = (src: string, name: string): string => {
  const m = new RegExp(`^${name} = "([^"]*)"`, 'm').exec(src);
  if (!m) throw new Error(`lost ${name}`);
  return m[1];
};

describe('✨ ⏰ NOW lead + plain share words — placement', () => {
  it('listed once, directly above the 🅰️ 12-13 entry, dated 2026-12-13, routed to 🚩 Gajjala, recent on the day', () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(ids.indexOf(PAGE)).toBe(ids.indexOf(ID) + 1);
    expect(entry(ID).addedAt).toBe('2026-12-13');
    expect(entry(ID).route).toBe('/chart-maps?tab=gajjala');
    expect(isRecent(entry(ID).addedAt, new Date('2026-12-14T12:00:00'))).toBe(true);
  });
  it('NEGATIVE: no index pin moves — index 0, NEW_FEATURES[102] and the last two ids hold; ids stay unique', () => {
    expect(NEW_FEATURES[0].id).toBe('gajjala-clean-alerts-2026-11-24');
    expect(NEW_FEATURES[0].id).not.toBe(ID);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(ids[ids.length - 2]).toBe(OLD);
    expect(ids[ids.length - 1]).toBe('watch-allrules-broken-leave-2026-12-09');
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe('✨ ⏰ NOW lead + plain share words — label', () => {
  it('quotes his 12-13 sentence verbatim and says what changed', () => {
    const l = entry(ID).label;
    expect(l).toContain(HIS);
    for (const w of ['which window you are in', 'NOW', 'no window', 'time left', 'countdown',
      'never a guessed no window', 'the average pace', 'not a typical hour', 'whole ET clock we track',
      'replaces the 12-09 row wording', 'clock share moved into the ⓘ fold', 'no number changed',
      'Display only', 'UNMEASURED', 'Not advice']) {
      expect(l).toContain(w);
    }
  });
  it('its words are the served ones: the pace phrase and the NOW / no window words come from time_windows.py', async () => {
    const src = await backend('chart_maps/gajjala/time_windows.py');
    const pace = tpl(src, 'PACE_TPL');
    expect(pace).toMatch(/^%s× /);
    expect(entry(ID).label).toContain(pace.replace(/^%s× /, ''));
    expect(tpl(src, 'SHORT_TPL').endsWith(pace)).toBe(true);
    expect(src).toMatch(/"now": "NOW:"/);
    expect(src).toMatch(/"none": "no window"/);
  });
  it('the 12-09 entry is left as history: its pinned phrase stays, and it does not carry the new wording', () => {
    const old = entry(OLD).label;
    expect(old).toContain('share of burst starts beside its share of the clock, not a win rate');
    expect(old).not.toContain('average pace');
    expect(old).not.toContain(HIS);
  });
  it('NEGATIVE: outside his quote no typed percent or multiple, no bounce / win rate / ideal / normal / here / vs / of clock', () => {
    const rest = entry(ID).label.replace(HIS, '');
    expect(rest).not.toMatch(/\d+(\.\d+)?\s*%/);
    expect(rest).not.toMatch(/\d+(\.\d+)?\s*×/);
    expect(rest).not.toMatch(/bounc/i);
    expect(rest).not.toMatch(/win rate|winners win|win %|winning %/i);
    expect(rest).not.toMatch(/ideal|always-on/i);
    expect(rest).not.toMatch(/\bnormal\b|\bhere\b|\bvs\b|of clock/i);
  });
  it('NEGATIVE: no e-mail, no straight double quote, his quote appears once', () => {
    const l = entry(ID).label;
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
    expect(l.split(HIS)).toHaveLength(2);
  });
  it('NEGATIVE: not recent a month and more later', () => {
    expect(isRecent(entry(ID).addedAt, new Date('2027-01-20T12:00:00'))).toBe(false);
  });
});
