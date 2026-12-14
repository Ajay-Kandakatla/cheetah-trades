// ✨ 🎓 Stock Fessor float filter (Ajay 2026-12-14, spec sf_float rev 2 §4 main-session step 3). Listed once, directly above
// the 🎓 12-13 entry (newest on top, past every index pin — no index pin moves; the 12-13 entry still sits directly above
// the ⏰ 12-13 one, pinned by newFeatures.stockfessor.test.ts); his two lines verbatim in curly quotes; routed to the tab.
// His S3 phrase and the tab are READ from backend chart_maps/stockfessor/rules.py — never retyped as a rule here.
// NEGATIVES below: nothing about results (no typed figure, no win rate, never UNMEASURED / edge / helps / b-word / BUY).
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'stockfessor-float-filter-2026-12-14';
const NEXT = 'stockfessor-tab-2026-12-13';
const HIS = [
  '“stockfessor has one more rule to chceck if its a low float stock did we add that”',
  '“Yes make it hard filter please”',
];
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
const str = (src: string, name: string): string => {
  const m = new RegExp(`^${name} = "([^"]*)"`, 'm').exec(src);
  if (!m) throw new Error(`lost ${name}`);
  return m[1];
};
// his S3 phrase — the lead quote of the SF_FLOAT_MAX comment in rules.py (words._stated_sources parses the same lead)
const s3Phrase = (src: string): string => {
  const m = /^SF_FLOAT_MAX = [\d_]+\s+# SF S3 \S+ \[\d+:\d\d\] "([^"]+)"/m.exec(src);
  if (!m) throw new Error('lost the SF_FLOAT_MAX S3 lead');
  return m[1];
};

describe('✨ 🎓 float filter placement', () => {
  it('listed once, directly above the 🎓 12-13 entry, dated 2026-12-14, routed to the tab, recent on the day', async () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(ids.indexOf(NEXT)).toBe(ids.indexOf(ID) + 1);
    expect(ids.indexOf('gajjala-clock-now-plain-2026-12-13')).toBe(ids.indexOf(NEXT) + 1);   // the 12-13 pin holds
    expect(entry(ID).addedAt).toBe('2026-12-14');
    const tab = str(await backend('chart_maps/stockfessor/rules.py'), 'SF_TAB');
    expect(entry(ID).route).toBe(`/chart-maps?tab=${tab}`);
    expect(entry(ID).route).toBe('/chart-maps?tab=stockfessor');
    expect(isRecent(entry(ID).addedAt, new Date('2026-12-15T12:00:00'))).toBe(true);
  });
  it('NEGATIVE: no index pin moves — index 0 and NEW_FEATURES[102] hold; it sits past 102; ids stay unique', () => {
    expect(NEW_FEATURES[0].id).toBe('gajjala-clean-alerts-2026-11-24');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(ids.indexOf(ID)).toBeGreaterThan(102);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe('✨ 🎓 float filter label', () => {
  it('quotes his two lines verbatim', () => {
    for (const h of HIS) expect(entry(ID).label).toContain(h);
  });
  it('quotes his S3 phrase as rules.py files it, and says a float not on file keeps its card', async () => {
    const src = await backend('chart_maps/stockfessor/rules.py');
    const l = entry(ID).label;
    expect(l).toContain(`(S3): “${s3Phrase(src)}”`);
    expect(l.startsWith(str(src, 'SF_TAG_TEXT'))).toBe(true);
    for (const w of ['hard filter', 'a float not on file keeps its card', 'listed under the cards with its float',
      'no 🏁 track record row', 'no 🎓 Stock Fessor label', 'checked again on every pass', 'Only a float figure filters',
      'the one on file, not realtime', 'only the 🎓 label moves', 'no list, sort, alert or seat changed', 'Shadow only',
      'nothing rings your phone', 'Not advice']) expect(l, w).toContain(w);
  });
});

describe('✨ 🎓 float filter NEGATIVES', () => {
  it('nothing about results: no typed figure, no measured word, never edge / helps / b-word / predict / BUY', () => {
    const l = entry(ID).label;
    for (const n of ['20M', '20.0M', '20,000,000', '%', '114', '−0.24', '0.43', 'UNMEASURED', 'unmeasured',
      'cannot be measured', 'study', 'backtest']) expect(l, n).not.toContain(n);
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/bounc|poised|predict|expected to|likely to|will run|win rate|helps|works|better|worse/i);
    expect(l).not.toMatch(/\bBUY\b/);
    expect(l).not.toContain('"');
    expect(l).not.toMatch(/[\w.+-]+@[\w-]+\.[a-z]{2,}/i);
  });
  it('the route is the tab, never a 🚩 Gajjala sub (🔴 outside GG)', () => {
    expect(entry(ID).route).not.toMatch(/tab=gajjala|sub=/);
  });
});
