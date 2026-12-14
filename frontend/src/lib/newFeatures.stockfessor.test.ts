// ✨ 🎓 Stock Fessor (Ajay 2026-12-13, spec stockfessor rev 5 §4 shared). Listed once, directly above the ⏰ 12-13 entry (newest
// on top, past every index pin — no index pin moves); his three lines verbatim in curly quotes; routed to the tab; the label
// is READ against backend chart_maps/stockfessor/rules.py (SF_TAB, SF_TAB_LABEL, SF_TAG_TEXT, SF_PUSH_MODE) — never retyped
// as a rule here. NEGATIVES below: no typed measured figure, no win rate, never edge / b-word / predict / BUY.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'stockfessor-tab-2026-12-13';
const NEXT = 'gajjala-clock-now-plain-2026-12-13';
const HIS = [
  '“https://www.youtube.com/watch?v=UuibHWRfdOw Can you build this guys setup please.. call it stock fessor he is very much like Gajjala but this what I am trying with my previous day A+ setups”',
  '“Ok for stock fessor do not go by Gajjala just list list any runners based on his starategy that kept 50% of the highs or something..”',
  '“Look at his setup as a standalone but tag the card with Stockfessor or something in A+ for me to distinguish”',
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

describe('✨ 🎓 placement', () => {
  it('listed once, directly above the ⏰ 12-13 entry, dated 2026-12-13, routed to the tab, recent on the day', async () => {
    expect(ids.filter((x) => x === ID)).toHaveLength(1);
    expect(ids.indexOf(NEXT)).toBe(ids.indexOf(ID) + 1);
    expect(entry(ID).addedAt).toBe('2026-12-13');
    const tab = str(await backend('chart_maps/stockfessor/rules.py'), 'SF_TAB');
    expect(entry(ID).route).toBe(`/chart-maps?tab=${tab}`);
    expect(isRecent(entry(ID).addedAt, new Date('2026-12-14T12:00:00'))).toBe(true);
  });
  it('NEGATIVE: no index pin moves — index 0 and NEW_FEATURES[102] hold; it sits past 102; ids stay unique', () => {
    expect(NEW_FEATURES[0].id).toBe('gajjala-clean-alerts-2026-11-24');
    expect(NEW_FEATURES[0].id).not.toBe(ID);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(ids.indexOf(ID)).toBeGreaterThan(102);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe('✨ 🎓 label', () => {
  it('quotes his three lines verbatim', () => {
    for (const h of HIS) expect(entry(ID).label).toContain(h);
  });
  it('names the tab and the tag with the backend words, says shadow / owner / UNMEASURED / not advice', async () => {
    const src = await backend('chart_maps/stockfessor/rules.py');
    const l = entry(ID).label;
    expect(l.startsWith(str(src, 'SF_TAB_LABEL'))).toBe(true);
    expect(l).toContain(`The ${str(src, 'SF_TAG_TEXT')} label`);
    expect(str(src, 'SF_PUSH_MODE')).toBe('shadow');
    for (const w of ["right after 🥇 Luk's", 'our own nightly list', 'held half', 'open to high', '5-minute cards',
      'first push over yesterday’s high has to fail', 'not Gajjala’s rules', 'A+ cards and rows everywhere', '🅰️',
      '🚩 subs', '👀 Watch', '📋 all strategies', '🏁 track record', 'a label only', 'no list, sort, alert or seat changed',
      'only after hours or only premarket is not seen', 'Shadow only', 'nothing rings your phone', 'Shown to you only',
      'UNMEASURED', 'Not advice']) expect(l, w).toContain(w);
  });
});

describe('✨ 🎓 NEGATIVES', () => {
  it('no win rate or typed figure of his, never edge / b-word / predict / BUY, no straight double quote, no e-mail', () => {
    const l = entry(ID).label;
    for (const n of ['92', '12,608', '23/25', '18 of 18', '+40%', '8%', '100%', '10:30']) expect(l, n).not.toContain(n);
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/bounc|poised|predict|expected to|likely to|will run|win rate/i);
    expect(l).not.toMatch(/\bBUY\b/);
    expect(l).not.toContain('"');
    expect(l).not.toMatch(/[\w.+-]+@[\w-]+\.[a-z]{2,}/i);
  });
  it('the route is the tab, never a 🚩 Gajjala sub (🔴 outside GG)', () => {
    expect(entry(ID).route).not.toMatch(/tab=gajjala|sub=/);
  });
});
