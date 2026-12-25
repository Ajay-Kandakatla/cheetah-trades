/* 📐 SEPA Short Term — video sources and earlier failed breakouts (2026-12-24 evening). Negative cases marked N.
 * Sources: the rules module serves a video as {kind, url, start, end, phrase, supports, basis}; the panel used to
 * read only `at`, so every timestamp and link was dropped. History: his answer "retain earlier failed breakouts
 * separately from fresh setups" — a row may carry `prior_breakouts`, printed as one folded line, never a state. */
import { describe, expect, it } from 'vitest';
import FX from '../components/__fixtures__/sst_2026_12_24.json';
import {
  PRIOR_OUTCOME_WORDS, priorLines, priorSummary, sourceHref, sourceStamp, sourceText, stampSeconds,
  type SstRow, type SstSource,
} from './sepaShortTerm';

const VID: SstSource = {
  kind: 'video_minervini', url: 'https://www.youtube.com/watch?v=8x5KrPGtkNc', start: '4:40', end: '5:01',
  phrase: "they don't give the long-term trend time to turn up", supports: 'x', basis: 'auto-captions',
};
const served = (): SstSource[] => (FX.rules.rules as any[]).flatMap((r) => r.sources ?? []);

describe('video sources', () => {
  it('the served stamp and phrase are printed', () => {
    expect(sourceStamp(VID)).toBe('4:40–5:01');
    expect(sourceText(VID)).toBe("video_minervini 4:40–5:01 “they don't give the long-term trend time to turn up”");
  });
  it('the link opens the clip at its start on YouTube', () => {
    expect(stampSeconds('4:40')).toBe(280);
    expect(stampSeconds('1:02:03')).toBe(3723);
    expect(sourceHref(VID)).toBe('https://www.youtube.com/watch?v=8x5KrPGtkNc&t=280s');
    expect(sourceHref({ ...VID, url: 'https://youtu.be/abc' })).toBe('https://youtu.be/abc?t=280s');
  });
  it('every served video source keeps its stamp and its link (the bug: none did)', () => {
    const vids = served().filter((s) => String(s.kind).startsWith('video'));
    expect(vids.length).toBeGreaterThan(5);
    for (const s of vids) {
      expect(sourceText(s)).toContain(String(s.start));
      expect(sourceHref(s)).toMatch(/^https:\/\/www\.youtube\.com\/watch\?v=[\w-]+&t=\d+s$/);
    }
  });
  it('N: an older `at` source still prints; one stamp only when start = end', () => {
    expect(sourceText({ kind: 'video_presenter', at: '2:08' })).toBe('video_presenter 2:08');
    expect(sourceStamp({ kind: 'v', start: '2:08', end: '2:08' })).toBe('2:08');
  });
  it('N: no url, a non-http url, a non-YouTube url or a bad stamp never invents a link or a time', () => {
    expect(sourceHref({ kind: 'tlsw', page: 229 })).toBeNull();
    expect(sourceHref({ ...VID, url: 'javascript:alert(1)' })).toBeNull();
    expect(sourceHref({ ...VID, url: 'https://example.com/v' })).toBe('https://example.com/v');
    expect(sourceHref({ ...VID, start: 'soon' })).toBe(VID.url);
    expect(sourceHref({ ...VID, url: `${VID.url}&t=9s` })).toBe(`${VID.url}&t=9s`);
    expect(stampSeconds('4:4x')).toBeNull();
    expect(sourceText({ kind: 'tlsw', page: 229, start: '1:00' })).toBe('tlsw p.229');
  });
});

const ROW = (prior?: unknown): SstRow => ({ symbol: 'CXW', rule: 'SST-CH-MID', state: 'watch', prior_breakouts: prior as any });

describe('earlier failed breakouts', () => {
  const P = [
    { rule: 'SST-CH-LOW', pivot: 31.6, stop: 28.46, window_end: '2026-12-01', first_cross: '2026-12-02', outcome: 'crossed_and_lost', failed_on: '2026-12-07' },
    { rule: 'SST-CH-MID', pivot: 32.48, stop: 29.54, window_end: '2026-12-03', first_cross: '2026-12-23', outcome: 'stopped', failed_on: '2026-12-24' },
  ];
  it('one short line, the last break named', () => {
    expect(priorSummary(ROW(P))).toBe('History: 2 earlier breakouts failed · last 2026-12-23');
    expect(priorSummary(ROW(P.slice(0, 1)))).toBe('History: 1 earlier breakout failed · last 2026-12-02');
  });
  it('one line per entry, oldest first, in words', () => {
    expect(priorLines(ROW(P))).toEqual([
      '$31.60 · broke 2026-12-02 · closed back under 2026-12-07 · SST-CH-LOW',
      '$32.48 · broke 2026-12-23 · stop hit 2026-12-24 · SST-CH-MID',
    ]);
    expect(PRIOR_OUTCOME_WORDS.crossed_and_lost).toBe('closed back under');
  });
  it('N: no list, an empty list or a non-list is no history line', () => {
    expect(priorSummary(ROW(undefined))).toBeNull();
    expect(priorSummary(ROW([]))).toBeNull();
    expect(priorSummary(ROW({ a: 1 }))).toBeNull();
    expect(priorLines(ROW(null))).toEqual([]);
  });
  it('N: a missing field is printed unknown, never guessed', () => {
    expect(priorLines(ROW([{ outcome: 'crossed_and_lost' }]))).toEqual(['— · broke unknown · closed back under unknown']);
  });
});
