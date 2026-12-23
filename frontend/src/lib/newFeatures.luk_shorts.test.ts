// ✨ 🥇 Luk ↓ Shorts · tiers on the 50 / 150 EMA · screened names get their daily facts first (Ajay 2026-12-22, spec
// luk-shorts rev 2 §4 main-session step 3). His ask and his answers verbatim; every number a label types equals the
// backend constant it describes (read from chart_maps/luk/constants.py and gajjala/constants.py as TEXT); placed past
// every index pin (no NEW_FEATURES[n] or neighbour pin moves); the 2026-11-01 Luk entry says "sells no product".
// NEGATIVES below: a drifted number is caught, no b-word / edge / straight double quote, no claim that a short pays or
// rings, the old "sells nothing" wording is gone.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

async function readRepo(rel: string): Promise<string | null> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  const path = `${root}/${rel}`;
  return fs.existsSync(path) ? fs.readFileSync(path, 'utf8') : null;
}
const LC_PY = (await readRepo('../backend/chart_maps/luk/constants.py')) || '';
const GC_PY = (await readRepo('../backend/chart_maps/gajjala/constants.py')) || '';

/** The right-hand side of `NAME = …` at column 0 (up to the two-space comment), as text. */
const rhs = (src: string, name: string): string | null => {
  const m = new RegExp(`^${name} = (.+?)(?:\\s{2,}#.*)?$`, 'm').exec(src);
  return m ? m[1].trim() : null;
};
const num = (src: string, name: string): number => Number(rhs(src, name));
const tuple = (src: string, name: string): number[] =>
  (rhs(src, name) || '').replace(/[()_\s]/g, '').split(',').filter(Boolean).map(Number);

const SHORTS = 'luk-shorts-2026-12-22';
const TIERS = 'luk-tiers-50-150-2026-12-22';
const WARM = 'luk-daily-facts-first-2026-12-22';
const ids = NEW_FEATURES.map((f) => f.id);
const get = (id: string) => NEW_FEATURES.find((f) => f.id === id)!;

const ASK = 'Luk has a new video now can you check if he has any new fórmulas or updates and update our tab please i think he is also shorting stocks now not just bullish';

/** Every number the ↓ Shorts label types, checked against the constants it describes. -> the drift messages. */
function shortsErrors(label: string): string[] {
  const out: string[] = [];
  const [e9, e21] = tuple(LC_PY, 'LUK_SHORT_PULLBACK_EMAS');
  const need: [string, string][] = [
    [`lost the daily ${num(LC_PY, 'LUK_SHORT_BREAK_EMA')} EMA`, 'LUK_SHORT_BREAK_EMA'],
    [`the ${e9} EMA falling and under the ${e21}`, 'LUK_SHORT_PULLBACK_EMAS'],
    [`a rally into the daily ${e9} EMA`, 'LUK_SHORT_PULLBACK_EMAS'],
    [`in the first ${num(LC_PY, 'LUK_FIVE_MIN_UNTIL_MIN')} minutes`, 'LUK_TRIGGER_WINDOW_END_MIN'],
    [`about ${num(LC_PY, 'LUK_PARABOLIC_ADR_MULT')}× its daily range above the weekly ${num(LC_PY, 'LUK_WEEKLY_EMA')} EMA`, 'LUK_PARABOLIC_ADR_MULT / LUK_WEEKLY_EMA'],
    [`in the first ${num(LC_PY, 'LUK_PARABOLIC_WINDOW_MIN')} minutes`, 'LUK_PARABOLIC_WINDOW_MIN'],
    [`one more than ${num(LC_PY, 'LUK_STOP_MAX_PCT')}% away is listed`, 'LUK_STOP_MAX_PCT'],
    [`the high of the day with a ${num(LC_PY, 'LUK_STOP_MAX_PCT')}% cap`, 'LUK_STOP_MAX_PCT'],
    [`first daily close above the ${e9} EMA`, 'LUK_SHORT_EXIT_RULE'],
    [`The ${num(LC_PY, 'LUK_PARABOLIC_ADR_MULT')}× size`, 'LUK_PARABOLIC_ADR_MULT'],
  ];
  for (const [w, who] of need) if (!label.includes(w)) out.push(`missing "${w}" (${who})`);
  for (const t of (rhs(LC_PY, 'LUK_SHORT_ETFS_ASKED') || '').match(/[A-Z]+/g) || []) if (!label.includes(t)) out.push(`missing ETF ${t} (LUK_SHORT_ETFS_ASKED)`);
  for (const t of (rhs(LC_PY, 'LUK_SHORT_ETFS_HIS') || '').match(/[A-Z]+/g) || []) if (!label.includes(t)) out.push(`missing ETF ${t} (LUK_SHORT_ETFS_HIS)`);
  return out;
}

/** The tiers label's numbers vs LUK_TIER_EMAS / LUK_WATCH_PXVOL_SPLIT_USD. */
function tiersErrors(label: string): string[] {
  const out: string[] = [];
  const [a, b] = tuple(LC_PY, 'LUK_TIER_EMAS');
  const [lo, hi] = tuple(LC_PY, 'LUK_WATCH_PXVOL_SPLIT_USD').map((x) => x / 1_000_000);
  for (const w of [`above the ${a} and the ${b} EMA`, `fewer than ${b} daily bars`, `switch to ${a}/${b}`,
    `$ volume over $${hi}M — his first list`, `$ volume $${lo}M–$${hi}M — his second list`, `QQQ against its ${num(LC_PY, 'LUK_INDEX_TREND_EMA')} EMA`])
    if (!label.includes(w)) out.push(`missing "${w}"`);
  return out;
}

/** The warm label's cap and budget vs LUK_DAILY_MAX_NEW_PER_PASS (= GC.DAILY_MAX_NEW_PER_PASS) / LUK_DAILY_WARM_BUDGET_SEC. */
function warmErrors(label: string): string[] {
  const out: string[] = [];
  const derived = rhs(LC_PY, 'LUK_DAILY_MAX_NEW_PER_PASS');
  const cap = derived === 'GC.DAILY_MAX_NEW_PER_PASS' ? num(GC_PY, 'DAILY_MAX_NEW_PER_PASS') : Number(derived);
  const w = `still ${cap} fetches a pass inside ${num(LC_PY, 'LUK_DAILY_WARM_BUDGET_SEC')} seconds`;
  if (!label.includes(w)) out.push(`missing "${w}"`);
  return out;
}

const BAD = /b[o]unc|\bedges?\b|\bpredict|likely to|expected to|poised|rebound|\bsignals?\b|\bpays?\b|\bprofit/i;

describe('✨ 🥇 Luk 2026-12-22 — listing and placement', () => {
  it('three entries, each listed once, dated 2026-12-22, recent the next day', () => {
    for (const id of [SHORTS, TIERS, WARM]) {
      expect(ids.filter((x) => x === id).length, id).toBe(1);
      expect(get(id).addedAt, id).toBe('2026-12-22');
      expect(isRecent(get(id).addedAt, new Date('2026-12-23T12:00:00')), id).toBe(true);
    }
  });
  it('routed: ↓ Shorts to its sub, tiers to the tab, the warm to ☀️ Premarket', () => {
    expect(get(SHORTS).route).toBe('/chart-maps?tab=luk&sub=shorts');
    expect(get(TIERS).route).toBe('/chart-maps?tab=luk');
    expect(get(WARM).route).toBe('/chart-maps?tab=luk&sub=premarket');
  });
  it('right under the 12-15 Watch entry and above the 12-22 Enterable entry — past every index pin; ids unique', () => {
    const at = ids.indexOf(SHORTS);
    expect(ids.indexOf('watch-all-cards-live-2026-12-15')).toBe(at - 1);
    expect(ids.slice(at, at + 4)).toEqual([SHORTS, TIERS, WARM, 'chart-maps-enterable-default-off-2026-12-22']);
    expect(NEW_FEATURES[103].id).toBe('gajjala-past-aplus-volume-profile-2026-12-15');
    expect(at).toBeGreaterThan(103);
    expect(new Set(ids).size).toBe(ids.length);
  });
  it('NEGATIVE: not recent once the window has passed', () => {
    expect(isRecent(get(SHORTS).addedAt, new Date('2027-03-01T12:00:00'))).toBe(false);
  });
});

describe('✨ 🥇 Luk ↓ Shorts — words', () => {
  const L = get(SHORTS).label;
  it('quotes his ask and his answers verbatim', () => {
    for (const w of [`“${ASK}”`, '“yes, labelled as one trade”', '“close above the 9”', '“yes”'])
      expect(L, w).toContain(w);
  });
  it('every typed number equals the backend constant', () => {
    expect(LC_PY, 'luk/constants.py readable').not.toBe('');
    expect(shortsErrors(L)).toEqual([]);
  });
  it('says display only: shadow, never sent, no push, nothing trades, UNMEASURED, Not advice; the one-trade label', () => {
    for (const w of ['recorded in shadow, never sent', 'no push exists for a short', 'nothing trades', 'UNMEASURED',
      'Not advice.', 'from his one gold trade', 'never pooled', 'counted 2026-12-22', 'empty on almost every day',
      'Short cards carry only the 🩳 chip', 'the short side draws no tape'])
      expect(L, w).toContain(w);
  });
  it('NEGATIVE: a drifted number is caught (each constant flipped in the label)', () => {
    for (const [from, to] of [['daily 50 EMA', 'daily 21 EMA'], ['about 10×', 'about 12×'], ['first 30 minutes', 'first 15 minutes'],
      ['first 60 minutes', 'first 30 minutes'], ['5% away', '6% away'], ['above the 9 EMA, and', 'above the 21 EMA, and'], ['SOXS, ', 'SOXL, ']]) {
      expect(L.includes(from), from).toBe(true);
      expect(shortsErrors(L.replace(from, to)).length, `${from} → ${to}`).toBeGreaterThan(0);
    }
  });
  it('NEGATIVE: no b-word, edge, signal, pays or prediction; no straight double quote', () => {
    expect(L).not.toMatch(BAD);
    expect(L).not.toContain('"');
  });
  it('NEGATIVE: never says a short rings, alerts your phone or is a buy', () => {
    expect(L).not.toMatch(/rings your phone|alerts? your phone|\bBUY\b|sell signal/i);
  });
});

describe('✨ 🥇 Luk tiers 50 / 150 — words', () => {
  const L = get(TIERS).label;
  it('quotes his answer and the question verbatim', () => {
    expect(L).toContain('“switch”');
    expect(L).toContain('“Watch tiers: switch to 50/150, or show both?”');
  });
  it('every typed number equals the backend constant; the tie and the 2025 words', () => {
    expect(tiersErrors(L)).toEqual([]);
    for (const w of ['a tie is Mediocre', 'not applied', 'it filters nothing', 'Words only', 'UNMEASURED', 'Not advice.'])
      expect(L, w).toContain(w);
  });
  it('NEGATIVE: a drifted EMA or $-volume split is caught', () => {
    for (const [from, to] of [['the 150 EMA', 'the 200 EMA'], ['$500M — his first', '$400M — his first'], ['$100M–', '$50M–']]) {
      expect(L.includes(from), from).toBe(true);
      expect(tiersErrors(L.replace(from, to)).length, `${from} → ${to}`).toBeGreaterThan(0);
    }
  });
  it('NEGATIVE: no b-word, edge, signal or prediction; no straight double quote; never a gate', () => {
    expect(L).not.toMatch(BAD);
    expect(L).not.toContain('"');
    expect(L).not.toMatch(/\bonly (?:Lead|lead) names\b|filters to/i);
  });
});

describe('✨ 🥇 Luk daily facts first — words', () => {
  const L = get(WARM).label;
  it('quotes his yes; names the three screens; the cap and budget equal the backend constants', () => {
    expect(L).toContain('“Yes please”');
    for (const w of ['☀️ Premarket', '🏆 Leader', '⚡ Potent', 'fetches those names first', 'tried again on the next pass',
      'skipped for the rest of that session', 'No rule, screen setting or alert changed.', 'Not advice.'])
      expect(L, w).toContain(w);
    expect(warmErrors(L)).toEqual([]);
  });
  it('NEGATIVE: a drifted cap or budget is caught', () => {
    expect(warmErrors(L.replace('still 8 fetches', 'still 10 fetches')).length).toBeGreaterThan(0);
    expect(warmErrors(L.replace('inside 60 seconds', 'inside 90 seconds')).length).toBeGreaterThan(0);
  });
  it('NEGATIVE: no b-word, edge or prediction; no straight double quote', () => {
    expect(L).not.toMatch(BAD);
    expect(L).not.toContain('"');
  });
});

describe('✨ 🥇 Luk 2026-11-01 — the product sentence (line 1056)', () => {
  const L = get('chart-maps-luk-2026-11-01').label;
  it('says he sells no product (no paid subscription or service)', () => {
    expect(L).toContain('who sells no product (no paid subscription or service);');
  });
  it('NEGATIVE: "sells nothing" is gone from every ✨ label', () => {
    for (const f of NEW_FEATURES) expect(f.label, f.id).not.toMatch(/sells nothing/i);
  });
});
