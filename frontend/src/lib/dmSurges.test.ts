import { describe, it, expect } from 'vitest';
import {
  breakoutAt, dmNoteLevels, dmNoteTextBox, eventAt, eventTitle, filterDmSurges, layoutDmNotes, parseDmSurgeBoard,
  parseDmSurges, runAt, surgeTitle, type DmNoteIn, type DmNoteOut, type DmSurgeBlock,
} from './dmSurges';
import { xFor } from './chartMaps';

/* 📝 Surge and breakout notes (2026-12-20, spec dm_surge §3.6) — the pure FE module. */

const CAVEAT = 'A date that lines up, never proof of cause.';

const fullRun = (over: Record<string, unknown> = {}) => ({
  date: '2026-11-18', high_date: '2026-12-18', pct: 88.4, sessions: 22, open: true, in_window: true,
  label: '+88%/22d', word: '', theme_note: 'infosec +37%', start_kind: null,
  head: '+88.4% in 22 sessions · 2026-11-18 → 2026-12-18 · 20.85 → 39.29 · still at its high',
  start_line: 'At the start (2026-11-17 to 2026-11-18): no tagged cause — nothing dated on file.',
  during_line: 'Later inside the surge (to 2026-12-18): 16 dated on file.',
  items: [
    { role: 'during', kind: 'earnings', date: '2026-12-02', url: null, mark: '2026-12-03', word: 'earnings',
      text: 'earnings report 2026-12-02 after the close · EPS −0.01 vs −0.03 est' },
    { role: 'during', kind: 'news', date: '2026-11-23', url: 'https://example.com/a', text: 'headline 2026-11-23: “x”' },
  ],
  items_more: { start: 0, during: 12, after: 0 },
  group_line: 'XLK +3.1% · theme infosec median +36.7% (n=14) · RSP −0.3% over the same sessions',
  gaps_line: 'Not covered at the start — earnings: first on file 2026-12-02',
  ...over,
});
const oneLine = (over: Record<string, unknown> = {}) => ({
  date: '2026-06-11', high_date: '2026-08-13', pct: 91.4, sessions: 44, open: false, in_window: false,
  label: '+91%/44d', word: '', theme_note: '', start_kind: null, head: '+91.4% in 44 sessions', ...over,
});
const block = (over: Record<string, unknown> = {}) => ({
  as_of: '2026-12-18', lookback_bars: 252,
  runs: [fullRun(), oneLine()],
  breakouts: [{ date: '2026-12-03', in_window: true, text: 'breakout 2026-12-03 · close 37.03 · volume 4.04× its 50-day average' }],
  runs_line: '📝 5 surges of +20% or more in 252 sessions — latest +88%/22d from 2026-11-18 · infosec +37%',
  breakouts_line: '6 breakouts — latest 2026-12-18',
  window_note: '3 surges began before this chart’s first bar (2026-06-16).',
  caveat: CAVEAT,
  ...over,
});

describe('parseDmSurges', () => {
  it('parses a valid block and keeps served order and text', () => {
    const b = parseDmSurges(block())!;
    expect(b.runs.map((r) => r.date)).toEqual(['2026-11-18', '2026-06-11']);
    expect(b.runs[0].items!.map((i) => i.role)).toEqual(['during', 'during']);
    expect(b.runs[0].items![0].mark).toBe('2026-12-03');
    expect(b.runs[0].items_more).toEqual({ start: 0, during: 12, after: 0 });
    expect(b.runs[1].items).toBeUndefined();
    expect(b.breakouts).toHaveLength(1);
    expect(b.caveat).toBe(CAVEAT);
  });

  it('NEG drops a NaN / Infinity pct and a missing date; junk and an emptied block are null', () => {
    const b = parseDmSurges(block({
      runs: [fullRun({ pct: NaN }), fullRun({ pct: Infinity, date: '2026-09-08' }), oneLine({ date: undefined }), oneLine()],
      breakouts: [{ in_window: true, text: 'x' }],
    }))!;
    expect(b.runs.map((r) => r.date)).toEqual(['2026-06-11']);
    expect(b.breakouts).toEqual([]);
    expect(parseDmSurges(block({ runs: [fullRun({ pct: NaN })], breakouts: [] }))).toBeNull();
    for (const junk of [null, undefined, 3, 'x', [], { runs: 'no' }, {}]) expect(parseDmSurges(junk)).toBeNull();
  });

  it('NEG an item without text or with an unknown role is dropped (never "[object Object]")', () => {
    const b = parseDmSurges(block({ runs: [fullRun({ items: [
      { role: 'during', text: { a: 1 } }, { role: 'later', text: 'x' }, { role: 'start', kind: 'news', text: 'ok' }] })] }))!;
    expect(b.runs[0].items!.map((i) => i.text)).toEqual(['ok']);
  });

  it('parseDmSurgeBoard: headline + lines; NEG junk / no lines → null', () => {
    const ok = parseDmSurgeBoard({ headline: 'h', lines: ['a', 3, 'b'], sources_line: 's', counts_line: null });
    expect(ok).toEqual({ headline: 'h', lines: ['a', 'b'], sources_line: 's', counts_line: null, as_of: null });
    expect(parseDmSurgeBoard({ headline: 'h', lines: [] })).toBeNull();
    expect(parseDmSurgeBoard({ lines: ['a'] })).toBeNull();
    expect(parseDmSurgeBoard(null)).toBeNull();
  });
});

describe('filterDmSurges', () => {
  it('neither hidden → the SAME object', () => {
    const b = block();
    expect(filterDmSurges(b, false, false)).toBe(b);
    expect(filterDmSurges(undefined, false, false)).toBeUndefined();
  });
  it('surges hidden → runs emptied, breakouts kept; breakouts hidden → the reverse; both → null', () => {
    const b = block();
    const s = filterDmSurges(b, true, false)! as any;
    expect(s.runs).toEqual([]);
    expect(s.runs_line).toBeNull();
    expect(s.breakouts).toHaveLength(1);
    const k = filterDmSurges(b, false, true)! as any;
    expect(k.breakouts).toEqual([]);
    expect(k.breakouts_line).toBeNull();
    expect(k.runs).toHaveLength(2);
    expect(filterDmSurges(b, true, true)).toBeNull();
    expect(b.runs).toHaveLength(2);   // the served block is never mutated
  });
  it('NEG a missing block stays missing', () => {
    expect(filterDmSurges(null, true, false)).toBeNull();
    expect(filterDmSurges(undefined, true, true)).toBeNull();
  });
});

describe('lookups by date', () => {
  const b = parseDmSurges(block()) as DmSurgeBlock;
  it('runAt hit and miss', () => {
    expect(runAt(b, '2026-11-18')!.label).toBe('+88%/22d');
    expect(runAt(b, '2026-11-19')).toBeNull();
    expect(runAt(null, '2026-11-18')).toBeNull();
  });
  it('eventAt: the marked items of any run; NEG an unmarked date is null', () => {
    expect(eventAt(b, '2026-12-03')).toEqual({ word: 'earnings',
      texts: ['earnings report 2026-12-02 after the close · EPS −0.01 vs −0.03 est'] });
    expect(eventAt(b, '2026-11-23')).toBeNull();   // a headline never carries a mark
    expect(eventAt(undefined, '2026-12-03')).toBeNull();
  });
  it('breakoutAt hit and miss', () => {
    expect(breakoutAt(b, '2026-12-03')!.text).toContain('breakout 2026-12-03');
    expect(breakoutAt(b, '2026-12-04')).toBeNull();
  });
});

describe('hover titles — joins of served lines', () => {
  it('surgeTitle is exactly the served lines joined by a newline, the start items in, the empty ones skipped', () => {
    const run = parseDmSurges(block({ runs: [fullRun({
      during_line: '',
      items: [{ role: 'start', kind: 'medical', date: '2026-11-17', url: null, text: 'medical event 2026-11-17: P3' },
              { role: 'during', kind: 'news', date: '2026-11-20', url: null, text: 'later headline' }],
    })] }))!.runs[0];
    expect(surgeTitle(run, CAVEAT)).toBe([run.head, run.start_line, 'medical event 2026-11-17: P3',
      run.group_line, run.gaps_line, CAVEAT].join('\n'));
    expect(surgeTitle(run, CAVEAT)).not.toContain('later headline');
    expect(surgeTitle(run, CAVEAT)).not.toContain('\n\n');
  });
  it('eventTitle = the texts, then the caveat', () => {
    expect(eventTitle({ texts: ['a', 'b'] }, CAVEAT)).toBe(`a\nb\n${CAVEAT}`);
    expect(eventTitle({ texts: [] }, '')).toBe('');
  });
});

/* ── layout ── */
const BOX = { plotW: 560, top: 10, bottom: 180 };
const NB = 130;
const xAt = (i: number) => xFor(i, NB, 620, 60);
const surge = (key: string, i: number, over: Partial<DmNoteIn> = {}): DmNoteIn => ({
  key, rank: 0, x: xAt(i), yLow: 100, yHigh: 90, label: '+88%/22d', word: 'earnings', theme: 'infosec +37%', ...over,
});
const boxes = (out: DmNoteOut[]) => out.map(dmNoteTextBox).filter((b): b is NonNullable<typeof b> => !!b);
const noOverlap = (out: DmNoteOut[]) => {
  const bs = boxes(out);
  for (let a = 0; a < bs.length; a++) {
    for (let b = a + 1; b < bs.length; b++) {
      const p = bs[a]; const q = bs[b];
      expect(p.x0 < q.x1 && q.x0 < p.x1 && p.y0 < q.y1 && q.y0 < p.y1, `${a} vs ${b}`).toBe(false);
    }
  }
};
const inBox = (out: DmNoteOut[]) => {
  for (const b of boxes(out)) {
    expect(b.x0).toBeGreaterThanOrEqual(0);
    expect(b.x1).toBeLessThanOrEqual(BOX.plotW);
    expect(b.y0).toBeGreaterThanOrEqual(BOX.top);
    expect(b.y1).toBeLessThanOrEqual(BOX.bottom);
  }
};

describe('layoutDmNotes', () => {
  it('the level order: label + word · theme, label + word, word, nothing; later marks: word, nothing', () => {
    expect(dmNoteLevels({ rank: 0, label: 'L', word: 'w', theme: 't' }))
      .toEqual([['L', 'w · t'], ['L', 'w'], ['w'], []]);
    expect(dmNoteLevels({ rank: 0, label: 'L', theme: 't' })).toEqual([['L', 't'], ['L'], []]);
    expect(dmNoteLevels({ rank: 0, label: 'L' })).toEqual([['L'], []]);
    expect(dmNoteLevels({ rank: 1, label: '', word: 'w' })).toEqual([['w'], []]);
  });

  it('one note in the open: below the low, full text, anchor start', () => {
    const [o] = layoutDmNotes([surge('a', 50)], BOX);
    expect(o.side).toBe('below');
    expect(o.anchor).toBe('start');
    expect(o.lines).toEqual(['+88%/22d', 'earnings · infosec +37%']);
    expect(o.tipY).toBeGreaterThan(100);
  });

  it('right-edge flip: a note on the last bar anchors end and stays inside the plot', () => {
    const out = layoutDmNotes([surge('a', NB - 1)], BOX);
    expect(out[0].anchor).toBe('end');
    expect(out[0].lines).toHaveLength(2);
    inBox(out);
  });

  it('below → above flip when the low sits at the bottom of the box', () => {
    const out = layoutDmNotes([surge('a', 50, { yLow: 175, yHigh: 120 })], BOX);
    expect(out[0].side).toBe('above');
    expect(out[0].lines).toEqual(['+88%/22d', 'earnings · infosec +37%']);
    inBox(out);
  });

  it('[C5] three surge notes 10 bars apart on a 130-bar plot each keep their word', () => {
    // Each later surge starts a little higher (12 units — under one two-line text block), so the middle one collides
    // below and must flip; the rightmost anchors end. Every note keeps its word.
    const out = layoutDmNotes([
      surge('a', 100, { yLow: 124, yHigh: 116 }), surge('b', 110, { yLow: 112, yHigh: 104 }),
      surge('c', 120, { yLow: 100, yHigh: 92 })], BOX);
    for (const o of out) expect(o.lines.join(' ')).toContain('earnings');
    expect(out.map((o) => o.side)).toEqual(['below', 'above', 'below']);
    expect(out[2].anchor).toBe('end');
    noOverlap(out);
    inBox(out);
  });

  it('[C5] NEG the side flips before any text is dropped (forced collision below)', () => {
    // `a` is placed first (rightmost); `b` sits just left of it on the same low, so its full text below collides.
    const out = layoutDmNotes([surge('b', 95), surge('a', 100)], BOX);
    const b = out[0];
    expect(out[1].side).toBe('below');
    expect(b.side).toBe('above');
    expect(b.lines).toEqual(['+88%/22d', 'earnings · infosec +37%']);
    noOverlap(out);
  });

  it('[C5] NEG the theme part is dropped before the word (both sides taken at full text)', () => {
    // `a` takes below and `b` above, both starting ~40 units right of `c`: `c`'s full second line reaches them on
    // both sides, its label + word does not. The theme goes, the word stays, and the note stays below.
    const out = layoutDmNotes([surge('c', 90), surge('b', 99), surge('a', 100)], BOX);
    expect(out[2].side).toBe('below');
    expect(out[1].side).toBe('above');
    const c = out[0];
    expect(c.lines).toEqual(['+88%/22d', 'earnings']);
    expect(c.side).toBe('below');
    noOverlap(out);
  });

  it('a later mark never displaces a surge note', () => {
    const later: DmNoteIn = { key: 'e', rank: 1, x: xAt(101), yLow: 100, yHigh: 90, label: '', word: 'earnings' };
    const alone = layoutDmNotes([surge('a', 100)], BOX)[0];
    const out = layoutDmNotes([later, surge('a', 100)], BOX);
    expect(out[1]).toEqual(alone);
    expect(out[0].lines.length).toBeLessThanOrEqual(1);
    noOverlap(out);
  });

  it('NEG two notes on adjacent bars never overlap and never leave the box (sweep)', () => {
    for (let i = 0; i < NB - 1; i += 7) {
      for (const [lo, hi] of [[100, 90], [178, 170], [14, 11]]) {
        const out = layoutDmNotes([surge('a', i, { yLow: lo, yHigh: hi }), surge('b', i + 1, { yLow: lo, yHigh: hi }),
          { key: 'e', rank: 1, x: xAt(i + 1), yLow: lo, yHigh: hi, label: '', word: 'analyst' }], BOX);
        noOverlap(out);
        inBox(out);
      }
    }
  });

  it('same input → same output; returned in input order', () => {
    const marks = [surge('a', 30), surge('b', 31), surge('c', 32)];
    const one = layoutDmNotes(marks, BOX);
    expect(layoutDmNotes(marks.map((m) => ({ ...m })), BOX)).toEqual(one);
    expect(one.map((o) => o.key)).toEqual(['a', 'b', 'c']);
  });
});

describe('source pins (spec dm_surge §3.6)', () => {
  it('NEG formats no number: no toFixed( and no template that interpolates a number', async () => {
    const src = (await import('./dmSurges.ts?raw')).default as string;
    expect(src.includes('toFixed(')).toBe(false);
    expect(/toLocaleString|Intl\.NumberFormat/.test(src)).toBe(false);
  });
  it('NEG never says because / bounce', async () => {
    const src = (await import('./dmSurges.ts?raw')).default as string;
    expect(/because|bounc/i.test(src)).toBe(false);
  });
});
