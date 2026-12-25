// ✨ the two 2026-12-25 SEPA Short Term notes say what the branch does (review findings on package E). The folds note
// used to say "Rules are unchanged — only the page" while the same branch caps unchecked names, stock / mixed deals and
// a monthly failed break at Watch; the charts note used to say the 5-month wide screen is daily. Each statement is read
// against the backend source, so a change there without a new note fails here. Negatives marked N.
import { beforeAll, describe, expect, it } from 'vitest';
import { NEW_FEATURES } from './newFeatures';

const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
const src: Record<string, string> = {};

beforeAll(async () => {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  for (const f of ['charts', 'deals', 'filters', 'contraction', 'rules']) {
    src[f] = fs.readFileSync(path.resolve(here, `../../../backend/sepa/short_term/${f}.py`), 'utf8');
  }
});

const entry = (id: string) => {
  const got = NEW_FEATURES.filter((x) => x.id === id);
  expect(got).toHaveLength(1);
  return got[0];
};
const folds = () => entry('sepa-short-term-folds-2026-12-25').label;
const charts = () => entry('sepa-short-term-rule-charts-2026-12-25').label;

describe('✨ SEPA Short Term folds note: the live rule changes are listed', () => {
  it('N: never says the rules are unchanged or that only the page changed', () => {
    expect(folds()).not.toMatch(/rules are unchanged|only the page/i);
    expect(folds()).toContain('Rules changed too, so fewer names can be Ready');
  });
  it('an unchecked name is never Ready, and the backend caps it', () => {
    expect(folds()).toContain('a name with no deal check on file is never Ready or Buy-ready');
    expect(folds()).toContain('“Needs a deal check”');
    expect(src.filters).toMatch(/add\(C_UNCHECKED,/);
  });
  it('stock, mixed and completed deals hold a row, as in deals.BLOCKING', () => {
    expect(folds()).toContain('pending stock or mixed deal is now held at Watch');
    expect(folds()).toContain('one whose deal has completed');
    const blocking = /^BLOCKING = \(([^)]*)\)/m.exec(src.deals)?.[1] ?? '';
    for (const k of ['CONFIRMED_CASH', 'STOCK', 'MIXED', 'COMPLETED']) expect(blocking).toContain(k);
    const noteOnly = /^NOTE_ONLY = \(([^)]*)\)/m.exec(src.deals)?.[1] ?? '';
    expect(noteOnly).not.toBe('');
    expect(noteOnly).not.toMatch(/STOCK|MIXED/);
  });
  it('a no-deal review counts from the pivot day; power-play and cheat rows store no pivot day', () => {
    expect(folds()).toContain("dated on or after the day the row's pivot was set");
    expect(folds()).toContain('Power Play and cheat rows, which store no pivot day, stay unchecked');
    expect(src.deals).toContain('pivot_set_on');
    expect(src.rules).toContain('the power-play and cheat rows');
  });
  it('the monthly hold: a break that failed during the month, even one that broke before it', () => {
    expect(folds()).toContain("an earlier month's break failed during the month the row is built on, even if it broke before that month");
    expect(src.contraction).toContain('w["hold_failed_inside"] = True');
  });
  it('keeps the unmeasured and research-only words', () => {
    for (const w of ['UNMEASURED', 'no order, alert or push', 'Not advice.']) expect(folds()).toContain(w);
  });
});

describe('✨ SEPA Short Term charts note: frames equal charts.FRAME_OF / COMPLETED_ONLY', () => {
  it('weekly = 5-week and 5-month wide, monthly = monthly, the rest daily', () => {
    const map = /^FRAME_OF = \{([^}]*)\}/m.exec(src.charts)?.[1] ?? '';
    const got = Object.fromEntries([...map.matchAll(/"(SST-[A-Z0-9-]+)":\s*FRAME_([DWM])/g)].map((m) => [m[1], m[2]]));
    expect(got).toEqual({ 'SST-5W': 'W', 'SST-MO': 'M', 'SST-S5W': 'W' });
    expect(charts()).toContain('5-week and 5-month wide rows draw weekly candles, monthly rows monthly candles, the rest daily');
  });
  it('the unfinished period is hollow, and left out on the 5-month wide screen only', () => {
    expect(/^COMPLETED_ONLY = \(([^)]*)\)/m.exec(src.charts)?.[1].replace(/[",\s]/g, '')).toBe('SST-S5W');
    expect(charts()).toContain('hollow and never a signal, and on the 5-month wide screen it is left out');
  });
  it('N: the old frame sentence is gone', () => {
    expect(charts()).not.toContain('5-week rows draw weekly candles, monthly rows');
  });
});
