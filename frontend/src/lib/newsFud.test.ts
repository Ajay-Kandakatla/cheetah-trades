/* 🧾 newsFud helpers (2026-12-04, News FUD spec §3.4). Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import {
  NEWS_OWN_PARAMS, NEWS_RUN_PARAM, NEWS_VIEWS, NEWS_VIEW_PARAM, NF_LABEL_TONE, NF_OWNER_ONLY, NF_VOL_COLS,
  newsRunParams, newsViewParams, newsViewsShown, nfAsofLine, nfDirGlyph, nfDirKind, nfFmtPct, nfFmtX, nfLabelText, nfLabelTone,
  nfMd, nfOddCells, nfPickRun, nfStrList, nfText, nfVolCell, nfVolCols, nfVolGroups, nfVolStamp, parseNewsView,
} from './newsFud';
import { NO_OWNER_ONLY, NO_SESSION_PARAM, NO_VIEW_LABEL } from './newsOvernight';

/* Three volume blocks shaped like the three real runs (spec §1.1). */
const DAYTIME = {
  asof: '2026-12-03T13:29:16.646526-05:00',
  last_bar_cutoff: '13:25:00',
  base_days: Array.from({ length: 20 }, (_, i) => `2026-11-${String(3 + i).padStart(2, '0')}`),
  prior3_days: ['2026-11-27', '2026-11-30', '2026-12-01'],
  rows: [{ symbol: 'MSTR', group: 'crypto_treasury', prev_chg_pct: -1.66, prev_rvol: 0.6, prev_last_hour_x: 0.52,
    prev_ah_x: 0.4, ah_chg_pct: -0.87, today_pm_x: 12.61, today_so_far_x: 3.74, today_chg_pct: -16.67,
    prior3_rvol: [0.81, 1.48, 1.13], word: 'mixed' }],
};
const EVENING = {
  rows: [{ symbol: 'PATH', group: 'ah_earnings', word: 'rising', prev_chg_pct: -3.02, prev_rvol: 1.97,
    prev_last_hour_x: 2.16, prev_ah_x: 3.31, ah_chg_pct: -0.5, today_pm_x: 2.61, today_so_far_x: 2.58,
    today_chg_pct: -13.03, prior3_day_x: [0.48, 1.07, 1.46] }],
  legend_md: 'Baseline = mean per-session volume …',
};
const PREOPEN_ROWS = [
  { symbol: 'IONQ', group: 'quantum', prev_chg_pct: 20.32, prev_rvol: 3.39, prev_last_hour_x: 3.36, prev_ah_x: 1.84,
    ah_chg_pct: -0.13, today_pm_x: 0.0, today_so_far_x: null, today_chg_pct: null,
    prior3_day_vol_x: { '2026-11-30': 0.87, '2026-12-01': 0.96, '2026-12-02': 0.84 }, word: 'mixed' },
  { symbol: 'RGTI', group: 'quantum', prev_chg_pct: 9.1, prev_rvol: 2.2, prev_last_hour_x: 1.1, prev_ah_x: 0.9,
    ah_chg_pct: 0.4, today_pm_x: 0.0, today_so_far_x: null, today_chg_pct: null,
    prior3_day_vol_x: { '2026-11-30': 1.0 }, word: 'rising' },
];
const PREOPEN = { rows: PREOPEN_ROWS, legend_md: 'fetched at 2026-12-04 03:21 ET' };

describe('labels', () => {
  it('nfLabelTone maps the five keys', () => {
    expect(nfLabelTone('FUD')).toBe('fud');
    expect(nfLabelTone('MOSTLY_FUD')).toBe('fud');
    expect(nfLabelTone('MIXED')).toBe('mixed');
    expect(nfLabelTone('MOSTLY_REAL')).toBe('real');
    expect(nfLabelTone(' REAL ')).toBe('real');
    expect(Object.keys(NF_LABEL_TONE).sort()).toEqual(['FUD', 'MIXED', 'MOSTLY_FUD', 'MOSTLY_REAL', 'REAL']);
  });
  it('N: anything else is neutral', () => {
    for (const v of ['UNVERIFIED', 'REAL_EVENT_OVERSTATED', 'real', '', null, 7, {}, undefined, 'toString']) {
      expect(nfLabelTone(v)).toBe('neutral');
    }
  });
  it('nfLabelText swaps _ for space; N: null / blank / non-string → UNLABELLED', () => {
    expect(nfLabelText('MOSTLY_FUD')).toBe('MOSTLY FUD');
    for (const v of [null, undefined, '', '  ', 7, {}]) expect(nfLabelText(v)).toBe('UNLABELLED');
  });
});

describe('the address', () => {
  it('parseNewsView', () => {
    expect(parseNewsView('fud')).toBe('fud');
    expect(parseNewsView(' FUD ')).toBe('fud');
    for (const v of ['timeline', '', null, undefined, 'fudge']) expect(parseNewsView(v)).toBe('market');
  });
  it('NEWS_OWN_PARAMS is view + run + session (🌙 2026-12-20)', () => {
    expect(NEWS_OWN_PARAMS).toEqual([NEWS_VIEW_PARAM, NEWS_RUN_PARAM, NO_SESSION_PARAM]);
    expect(NEWS_OWN_PARAMS).toEqual(['view', 'run', 'session']);
    expect(NF_OWNER_ONLY).toBe(true);
    expect(NO_OWNER_ONLY).toBe(true);
  });
  it('🌙 parseNewsView reads overnight; N: near misses stay market', () => {
    expect(parseNewsView('overnight')).toBe('overnight');
    expect(parseNewsView(' OVERNIGHT ')).toBe('overnight');
    for (const v of ['overnights', 'night', 'over night', 'session']) expect(parseNewsView(v)).toBe('market');
  });
  it('🌙 NEWS_VIEWS: overnight is the THIRD entry with the served label constant', () => {
    expect(NEWS_VIEWS.map((v) => v.key)).toEqual(['market', 'fud', 'overnight']);
    expect(NEWS_VIEWS[2].label).toBe(NO_VIEW_LABEL);
  });
  it('🌙 newsViewParams for all three views; N: input never mutated', () => {
    const prev = new URLSearchParams('tab=news&run=r1&session=2026-12-18&symbol=X');
    const f = newsViewParams(prev, 'fud');
    expect(f.get('view')).toBe('fud');
    expect(f.get('run')).toBe('r1');
    expect(f.has('session')).toBe(false);
    const o = newsViewParams(prev, 'overnight');
    expect(o.get('view')).toBe('overnight');
    expect(o.get('session')).toBe('2026-12-18');
    expect(o.has('run')).toBe(false);
    const m = newsViewParams(new URLSearchParams('tab=news&view=overnight&run=r1&session=2026-12-18'), 'market');
    expect(m.has('view')).toBe(false);
    expect(m.has('run')).toBe(false);
    expect(m.has('session')).toBe(false);
    expect(m.get('tab')).toBe('news');
    expect(prev.toString()).toBe('tab=news&run=r1&session=2026-12-18&symbol=X');
  });
  it('🌙 newsViewsShown truth table', () => {
    const keys = (view: 'market' | 'fud' | 'overnight', owner: boolean) => newsViewsShown(view, owner).map((v) => v.key);
    for (const view of ['market', 'fud', 'overnight'] as const) {
      expect(keys(view, true)).toEqual(['market', 'fud', 'overnight']);
    }
    expect(keys('market', false)).toEqual([]);
    expect(keys('fud', false)).toEqual(['market', 'fud']);
    expect(keys('overnight', false)).toEqual(['market', 'overnight']);
  });
  it('newsViewParams: fud sets view; market deletes view AND run; N: input never mutated', () => {
    const prev = new URLSearchParams('tab=news&run=2026-12-03&symbol=X');
    const f = newsViewParams(prev, 'fud');
    expect(f.get('view')).toBe('fud');
    expect(f.get('run')).toBe('2026-12-03');
    const m = newsViewParams(new URLSearchParams('tab=news&view=fud&run=2026-12-03'), 'market');
    expect(m.has('view')).toBe(false);
    expect(m.has('run')).toBe(false);
    expect(m.get('tab')).toBe('news');
    expect(prev.toString()).toBe('tab=news&run=2026-12-03&symbol=X');
  });
  it('newsRunParams: newest deletes run, another sets it; N: input never mutated', () => {
    const prev = new URLSearchParams('tab=news&view=fud&run=old');
    expect(newsRunParams(prev, 'new', 'new').has('run')).toBe(false);
    expect(newsRunParams(prev, 'mid', 'new').get('run')).toBe('mid');
    expect(newsRunParams(prev, 'x', null).get('run')).toBe('x');
    expect(prev.toString()).toBe('tab=news&view=fud&run=old');
  });
  it('nfPickRun: found / N: unknown → newest + missing / N: empty → null', () => {
    const rows = [{ run_id: 'b' }, { run_id: 'a' }];
    expect(nfPickRun(rows, 'a')).toEqual({ runId: 'a', missing: false });
    expect(nfPickRun(rows, null)).toEqual({ runId: 'b', missing: false });
    expect(nfPickRun(rows, 'nope')).toEqual({ runId: 'b', missing: true });
    expect(nfPickRun([], 'a')).toEqual({ runId: null, missing: false });
    expect(nfPickRun(null, null)).toEqual({ runId: null, missing: false });
    expect(nfPickRun([{ run_id: 7 } as never, { run_id: '' }, { run_id: 'c' }], null)).toEqual({ runId: 'c', missing: false });
  });
});

describe('printing — no served value reaches JSX raw [C3]', () => {
  it('nfText', () => {
    expect(nfText('x')).toBe('x');
    expect(nfText(1.5)).toBe('1.5');
    expect(nfText(0)).toBe('0');
    for (const v of [{}, [], [1], null, undefined, NaN, Infinity, -Infinity, true, false, '', '  ']) {
      expect(nfText(v)).toBe('—');
    }
  });
  it('nfMd', () => {
    expect(nfMd('# a')).toBe('# a');
    expect(nfMd('')).toBe('');
    for (const v of [{}, null, 7, undefined, ['a']]) expect(nfMd(v)).toBe('');
  });
  it('nfStrList', () => {
    expect(nfStrList(['a', 1, {}, 'b'])).toEqual(['a', 'b']);
    for (const v of ['ab', {}, null, 7]) expect(nfStrList(v)).toEqual([]);
  });
  it('nfFmtX / nfFmtPct', () => {
    expect(nfFmtX(1.234)).toBe('1.23×');
    expect(nfFmtX(0)).toBe('0.00×');
    expect(nfFmtPct(1.234)).toBe('+1.23%');
    expect(nfFmtPct(-1.234)).toBe('-1.23%');
    for (const v of [null, NaN, '1.2', {}, undefined, Infinity]) {
      expect(nfFmtX(v)).toBe('—');
      expect(nfFmtPct(v)).toBe('—');
    }
  });
  it('nfVolCell routes by column; N: a non-number in a × column goes through nfText', () => {
    expect(nfVolCell('prev_rvol', 2)).toBe('2.00×');
    expect(nfVolCell('today_chg_pct', -3)).toBe('-3.00%');
    expect(nfVolCell('symbol', 'MSTR')).toBe('MSTR');
    expect(nfVolCell('prev_rvol', 'n/a')).toBe('n/a');
    expect(nfVolCell('word', { rule: 'rising' })).toBe('—');
    expect(nfVolCell('prev_rvol', [1])).toBe('—');
  });
});

describe('direction — FIRST word [P1]', () => {
  it('hit / lifted over the real values', () => {
    for (const v of ['hit', 'hit (small)', 'hit (weak)', 'hit (small, indirect)', 'Hit']) {
      expect(nfDirKind(v)).toBe('hit');
      expect(nfDirGlyph(v)).toBe('▼');
    }
    for (const v of ['lifted', 'lifted (minor)', 'lifted (weak link)']) {
      expect(nfDirKind(v)).toBe('lifted');
      expect(nfDirGlyph(v)).toBe('▲');
    }
  });
  it('N: other, no glyph', () => {
    for (const v of ['named only', 'if it stands', 'hitherto', 'liftedx', '', null, {}, 7]) {
      expect(nfDirKind(v)).toBe('other');
      expect(nfDirGlyph(v)).toBe('');
    }
  });
});

describe('volume [C3, C4]', () => {
  it('nfVolCols on the 12-04 shape → eight columns; N: the two all-null columns are absent', () => {
    const cols = nfVolCols(PREOPEN_ROWS).map(([k]) => k);
    expect(cols).toEqual(['symbol', 'group', 'prev_chg_pct', 'prev_rvol', 'prev_last_hour_x', 'prev_ah_x',
      'today_pm_x', 'word']);
    expect(cols).not.toContain('today_so_far_x');
    expect(cols).not.toContain('today_chg_pct');
    expect(cols).not.toContain('ah_chg_pct');
    expect(cols).not.toContain('prior3_day_vol_x');
  });
  it('N: a column whose only values are objects is absent; N: a non-array → []', () => {
    const cols = nfVolCols([{ symbol: 'A', word: { rule: 'x' } }, { symbol: 'B', word: ['y'] }]).map(([k]) => k);
    expect(cols).toEqual(['symbol']);
    expect(nfVolCols('rows')).toEqual([]);
    expect(nfVolCols({ rows: [] })).toEqual([]);
    expect(nfVolCols(null)).toEqual([]);
  });
  it('N: no label says Today; three say Report day', () => {
    expect(NF_VOL_COLS.some(([, l]) => /today/i.test(l))).toBe(false);
    expect(NF_VOL_COLS.filter(([, l]) => l.includes('Report day'))).toHaveLength(3);
  });
  it('nfOddCells', () => {
    expect(nfOddCells([{ symbol: 'A', word: { rule: 'rising' }, prev_rvol: [1] }])).toBe(2);
    expect(nfOddCells([{ symbol: 'A', prior3_day_vol_x: { a: 1 } }])).toBe(0);
    expect(nfOddCells([{ symbol: null, word: undefined, prev_rvol: null }])).toBe(0);
    expect(nfOddCells({ a: 1 })).toBe(0);
    expect(nfOddCells(PREOPEN_ROWS)).toBe(0);
    expect(nfOddCells([{ today_pm_x: true }])).toBe(1);
  });
  it('nfVolGroups: distinct sorted strings; N: a dict / list / blank group is skipped', () => {
    expect(nfVolGroups([{ group: 'b' }, { group: 'a' }, { group: 'b' }, { group: { x: 1 } }, { group: ['c'] }, { group: ' ' }]))
      .toEqual(['a', 'b']);
    expect(nfVolGroups('x')).toEqual([]);
  });
  it('nfVolStamp: the daytime block → one line with the clock, the last bar and 20 sessions', () => {
    const s = nfVolStamp(DAYTIME) as string;
    expect(s).toContain('run clock 2026-12-03T13:29:16');
    expect(s).toContain('last bar 13:25:00 ET');
    expect(s).toContain('20 sessions');
    expect(s).toContain('prior three 2026-11-27, 2026-11-30, 2026-12-01');
    expect(s).not.toContain('undefined');
  });
  it('N: the evening / 12-04 blocks (no stamp fields) → null; N: asof a number → null', () => {
    expect(nfVolStamp(EVENING)).toBeNull();
    expect(nfVolStamp(PREOPEN)).toBeNull();
    expect(nfVolStamp({ asof: 5 })).toBeNull();
    expect(nfVolStamp(null)).toBeNull();
    expect(nfVolStamp({ asof: 'x', base_days: [{}] })).toBe('run clock x');
  });
  it('nfAsofLine: all parts; N: a missing part leaves no undefined and no doubled separator', () => {
    const full = { date: '2026-12-03', written_at_label: '2026-12-03 13:54 ET', ingested_at_label: '2026-12-04 04:00 ET',
      day: { volume: { last_bar_cutoff: '13:25:00' } } };
    expect(nfAsofLine(full)).toBe('2026-12-03 · written 2026-12-03 13:54 ET · volume to 13:25:00 ET · loaded 2026-12-04 04:00 ET');
    const part = { date: '2026-12-03', written_at_label: null, ingested_at_label: 'x', day: 'junk' };
    const line = nfAsofLine(part);
    expect(line).toBe('2026-12-03 · loaded x');
    expect(line).not.toContain('undefined');
    expect(line).not.toContain('·  ·');
    expect(nfAsofLine(null)).toBe('');
    expect(nfAsofLine({ date: {}, written_at_label: 7 })).toBe('');
  });
});
