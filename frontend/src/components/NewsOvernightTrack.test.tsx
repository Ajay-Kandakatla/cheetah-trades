/* 🧾 NewsOvernightTrack (2026-12-20, spec §3.5 / fe-track 2–12, 14). Contract fixtures typed from the §3.3 examples:
 * (E) store empty · (L) the frozen-capture state (live block null, late block present, one open row and one partial
 * row scored after the open) · (P) populated · (D) descriptive with an interval in its excess lines. fetch stubbed by
 * URL; MemoryRouter for the view. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsOvernightTrack from './NewsOvernightTrack';
import NewsOvernightView from './NewsOvernightView';
import { NO_PATH, NO_UNAVAILABLE } from '../lib/newsOvernight';
import { NTR_BLANK, NTR_PATH } from '../lib/newsOvernightTrack';
import { resetGgFold } from '../lib/ggFold';

type Obj = Record<string, unknown>;
type Ans = { status: number; body: unknown } | Promise<{ status: number; body: unknown }>;

// ── contract fixtures (shapes of news_overnight_track.served(), spec §3.3) ──

const side = (o: Obj = {}): Obj => ({
  names: 0, final: 0, live: 0, pending: 0, no_bars: 0, wins: 0, win_rate_pct: null, mean_pct: null,
  gap_final: 0, gap_wins: 0, gap_win_rate_pct: null, gap_mean_pct: null, ...o,
});
const base = (o: Obj = {}): Obj => ({
  names: 0, final: 0, live: 0, pending: 0, no_bars: 0, up: 0, up_rate_pct: null, down: 0, down_rate_pct: null,
  gap_final: 0, gap_up_rate_pct: null, gap_down_rate_pct: null, ...o,
});

const ROW_1218: Obj = {
  session: '2026-12-18', state: 'partial', scored: 'after_open',
  bull: side({ names: 22, final: 18, pending: 4, wins: 11, win_rate_pct: 61.1, mean_pct: 1.44,
    gap_final: 18, gap_wins: 13, gap_win_rate_pct: 72.2, gap_mean_pct: 0.26 }),
  bear: side({ names: 2, pending: 2 }),
  base: base({ names: 61, final: 38, pending: 23, up: 24, up_rate_pct: 63.2, down: 14, down_rate_pct: 36.8,
    gap_final: 38, gap_up_rate_pct: 60.5, gap_down_rate_pct: 36.8 }),
};
const ROW_1221_OPEN: Obj = {
  session: '2026-12-21', state: 'open', scored: null,
  bull: side({ names: 4, pending: 4 }), bear: side({ names: 6, pending: 6 }), base: base({ names: 67, pending: 67 }),
};

const LATE_EXCESS = "Scored after the open \u00b7 \u{1F7E2} bullish vs the same day's names: win rate \u22122.0 pts "
  + '\u00b7 mean +0.71% (1 session with 2+ bullish names) \u00b7 TOO SMALL, no interval';
const LATE_BLOCK: Obj = {
  kind: 'late', label: 'Scored after the open', sessions: 1, study_sessions: 0,
  bull: { final: 18, symbols: 18, wins: 11, win_rate_pct: 61.1, mean_pct: 1.44,
    gap_final: 18, gap_wins: 13, gap_win_rate_pct: 72.2, gap_mean_pct: 0.26 },
  bear: { final: 0, symbols: 0, wins: 0, win_rate_pct: null, mean_pct: null,
    gap_final: 0, gap_wins: 0, gap_win_rate_pct: null, gap_mean_pct: null },
  base: { final: 38, up: 24, up_rate_pct: 63.2, down: 14, down_rate_pct: 36.8,
    gap_final: 38, gap_up_rate_pct: 60.5, gap_down_rate_pct: 36.8 },
  excess: {
    bull: { sessions: 1, win_pts: -2.0, win_ci_pts: [null, null], mean_pct: 0.71, mean_ci_pct: [null, null] },
    bear: { sessions: 0, win_pts: null, win_ci_pts: [null, null], mean_pct: null, mean_ci_pct: [null, null] },
  },
  excess_lines: [LATE_EXCESS],
  price: {
    split_usd: 5.0, unknown: 0,
    le: { label: 'prior close \u2264 $5', bull: { final: 2, wins: 2, win_rate_pct: 100.0, mean_pct: 4.71 },
      bear: { final: 0, wins: 0, win_rate_pct: null, mean_pct: null },
      base: { final: 2, up_rate_pct: 100.0, down_rate_pct: 0.0 } },
    gt: { label: 'prior close > $5', bull: { final: 16, wins: 9, win_rate_pct: 56.2, mean_pct: 1.03 },
      bear: { final: 0, wins: 0, win_rate_pct: null, mean_pct: null },
      base: { final: 36, up_rate_pct: 61.1, down_rate_pct: 38.9 } },
  },
  too_small: true,
  floors: { sessions: 60, names: 200, symbols: 30 },
  have: { sessions: 0, bull_names: 18, bear_names: 0, bull_symbols: 18, bear_symbols: 0 },
  ci_level_pct: 95, ci_method: 'the wider of the symbol-clustered and the session-clustered bootstrap',
  draws: 2000, seed: 20261220,
};

const COST_NONE: Obj = {
  levels_bps: [5, 10, 20], verdict_bps: 10, paper_break_bps: 20, round_trips: 2, n_sessions: 0,
  gross_pct: null, net_pct: { 5: null, 10: null, 20: null }, gross_ci_pct: [null, null],
  line: 'Long-short: no session scored before the open yet with 2 or more names on both sides.',
  paper_line: "The paper's own trade is unprofitable at 20 bps round-trip.",
  citation_label: 'Lopez-Lira & Tang, "Can ChatGPT Forecast Stock Price Movements?", arXiv 2304.07619v6 \u00a76.2',
  citation_url: 'https://arxiv.org/pdf/2304.07619v6',
};

const STATE_EMPTY_LINE = "No session scored before the open has settled yet. A session's row fills from the day "
  + 'after it closes, once it is settled.';
const NOTE = 'A win: open\u2192close above 0 for a bullish name, below 0 for a bearish name; exactly 0 is neither. '
  + 'Costs are not in a win. Display only.';

const E: Obj = {
  ok: true, reason: null, generated_at_iso: '2026-12-20T16:46:47Z', prompt_version: 'll_tang_v6.sys1',
  badge: 'UNMEASURED', measured: false, verdict_line: null, state: 'empty', state_line: STATE_EMPTY_LINE,
  late_line: null, pending_line: null, sessions: [], cumulative: { live: null, late: null }, cost: COST_NONE,
  counts: {}, left_out_line: null, summary_line: 'Track record: no session scored before the open has settled yet.',
  note: NOTE, min_leg_names: 2,
};

const LATE_LINE = '38 name-sessions in 1 session were scored after the open \u2014 the label was not on screen before '
  + 'the move. Shown apart, never pooled.';
const PENDING_LINE = "1 closed session not settled yet (23 names). Open a session's page to settle it.";
const L: Obj = {
  ...E, late_line: LATE_LINE, pending_line: PENDING_LINE, sessions: [ROW_1221_OPEN, ROW_1218],
  cumulative: { live: null, late: LATE_BLOCK },
};

const LIVE_EXCESS = "Scored before the open \u00b7 \u{1F7E2} bullish vs the same day's names: win rate +4.0 pts "
  + '\u00b7 mean +0.30% (3 sessions with 2+ bullish names) \u00b7 TOO SMALL, no interval';
const LIVE_BLOCK: Obj = {
  ...LATE_BLOCK, kind: 'live', label: 'Scored before the open', sessions: 4, too_small: true,
  bull: { final: 25, symbols: 20, wins: 14, win_rate_pct: 56.0, mean_pct: 0.5,
    gap_final: 25, gap_wins: 15, gap_win_rate_pct: 60.0, gap_mean_pct: 0.2 },
  bear: { final: 4, symbols: 4, wins: 0, win_rate_pct: 0.0, mean_pct: 0.9,
    gap_final: 4, gap_wins: 1, gap_win_rate_pct: 25.0, gap_mean_pct: 0.1 },
  base: { final: 60, up: 31, up_rate_pct: 51.7, down: 29, down_rate_pct: 48.3,
    gap_final: 60, gap_up_rate_pct: 50.0, gap_down_rate_pct: 50.0 },
  excess_lines: [LIVE_EXCESS],
  price: {
    split_usd: 5.0, unknown: 0,
    le: { label: 'prior close \u2264 $5', bull: { final: 5, wins: 3, win_rate_pct: 60.0, mean_pct: 1.2 },
      bear: { final: 1, wins: 0, win_rate_pct: 0.0, mean_pct: 2.0 },
      base: { final: 12, up_rate_pct: 58.3, down_rate_pct: 41.7 } },
    gt: { label: 'prior close > $5', bull: { final: 20, wins: 11, win_rate_pct: 55.0, mean_pct: 0.33 },
      bear: { final: 3, wins: 0, win_rate_pct: 0.0, mean_pct: 0.53 },
      base: { final: 48, up_rate_pct: 50.0, down_rate_pct: 50.0 } },
  },
};
const LATE_ONE_BUCKET: Obj = {
  ...LATE_BLOCK,
  price: { ...(LATE_BLOCK.price as Obj),
    le: { label: 'prior close \u2264 $5', bull: { final: 0, wins: 0, win_rate_pct: null, mean_pct: null },
      bear: { final: 0, wins: 0, win_rate_pct: null, mean_pct: null },
      base: { final: 0, up_rate_pct: null, down_rate_pct: null } } },
};

const R_OPEN: Obj = { ...ROW_1221_OPEN, session: '2027-01-06' };
const R_PEND: Obj = {
  session: '2027-01-05', state: 'pending', scored: null,
  bull: side({ names: 3, pending: 3 }), bear: side({ names: 1, pending: 1 }), base: base({ names: 10, pending: 10 }),
};
const R_MIX: Obj = {
  session: '2027-01-04', state: 'final', scored: 'mixed',
  bull: side({ names: 4, final: 4, live: 2, wins: 3, win_rate_pct: 75.0, mean_pct: 0.8,
    gap_final: 4, gap_wins: 2, gap_win_rate_pct: 50.0, gap_mean_pct: 0.1 }),
  bear: side({ names: 1, final: 1, live: 1, wins: 1, win_rate_pct: 100.0, mean_pct: -1.1,
    gap_final: 1, gap_wins: 1, gap_win_rate_pct: 100.0, gap_mean_pct: -0.3 }),
  base: base({ names: 10, final: 10, live: 6, up: 6, up_rate_pct: 60.0, down: 4, down_rate_pct: 40.0, gap_final: 10 }),
};
const R_PART: Obj = {
  session: '2027-01-01', state: 'partial', scored: 'before_open',
  bull: side({ names: 5, final: 4, live: 4, pending: 1, wins: 2, win_rate_pct: 50.0, mean_pct: 0.1,
    gap_final: 4, gap_wins: 2, gap_win_rate_pct: 50.0, gap_mean_pct: 0.05 }),
  bear: side({ names: 2, final: 2, live: 2, wins: 1, win_rate_pct: 50.0, mean_pct: 0.2,
    gap_final: 2, gap_wins: 1, gap_win_rate_pct: 50.0, gap_mean_pct: 0.0 }),
  base: base({ names: 20, final: 18, live: 18, pending: 2, up: 9, up_rate_pct: 50.0, down: 9, down_rate_pct: 50.0 }),
};
const R_FIN: Obj = {
  session: '2026-12-31', state: 'final', scored: 'before_open',
  bull: side({ names: 6, final: 6, live: 6, wins: 4, win_rate_pct: 66.7, mean_pct: 0.42,
    gap_final: 6, gap_wins: 3, gap_win_rate_pct: 50.0, gap_mean_pct: 0.12 }),
  bear: side(),                                                     // a zero-name side
  base: base({ names: 15, final: 15, live: 15, up: 8, up_rate_pct: 53.3, down: 7, down_rate_pct: 46.7 }),
};

const COST_SOME: Obj = {
  ...COST_NONE, n_sessions: 3, gross_pct: 0.4, net_pct: { 5: 0.2, 10: 0.0, 20: -0.4 },
  line: 'Long-short, mean a session: +0.40% before costs \u00b7 after 5 / 10 / 20 bps a round trip on each side: '
    + '+0.20% / 0.00% / \u22120.40% (3 sessions with 2+ names a side). The verdict is read at 10 bps.',
};
const TOO_SMALL_LINE = 'TOO SMALL to read \u2014 0 of 60 sessions with 2+ names a side \u00b7 25 bullish / 4 bearish of '
  + '200 name-sessions a side \u00b7 20 / 4 of 30 symbols a side. Descriptive only.';
const LEFT_OUT = 'Left out: 7 name-sessions from 1 session before the model\u2019s cutoff date.';
const P: Obj = {
  ...E, state: 'too_small', state_line: TOO_SMALL_LINE, late_line: LATE_LINE, pending_line: PENDING_LINE,
  sessions: [R_OPEN, R_PEND, R_MIX, R_PART, R_FIN, ROW_1218],
  cumulative: { live: LIVE_BLOCK, late: LATE_ONE_BUCKET }, cost: COST_SOME, left_out_line: LEFT_OUT,
};

const D_EXCESS = "Scored before the open \u00b7 \u{1F7E2} bullish vs the same day's names: win rate +3.1 pts "
  + '\u00b7 mean +0.21% (64 sessions with 2+ bullish names) \u00b7 95% interval \u22121.0 to +7.2 pts';
const D: Obj = {
  ...P, state: 'descriptive',
  state_line: 'Descriptive only \u2014 the verdict is read at the pre-set looks (60, 120, 240 sessions), not here.',
  verdict_line: 'NULL \u2014 no edge shown at the 60-session look.',
  cumulative: { live: { ...LIVE_BLOCK, too_small: false, excess_lines: [D_EXCESS] }, late: null },
};

// ── harness ──

let calls: string[] = [];
let inits: RequestInit[] = [];
let answer: (url: string) => Ans;

beforeEach(() => {
  calls = [];
  inits = [];
  answer = () => ({ status: 200, body: L });
  try { localStorage.clear(); } catch { /* blocked storage is fine */ }
  resetGgFold();
  vi.stubGlobal('fetch', vi.fn(async (u: string, init: RequestInit) => {
    const url = String(u);
    calls.push(url);
    inits.push(init);
    const a = await answer(url);
    return { ok: a.status >= 200 && a.status < 300, status: a.status, json: async () => a.body };
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const trackCalls = () => calls.filter((u) => u.endsWith(NTR_PATH));

function mount(onStep: (s: string) => void = () => {}) {
  render(<NewsOvernightTrack onStep={onStep} />);
}

function setOpen(open: boolean) {
  const d = screen.getByTestId('ntr') as HTMLDetailsElement;
  act(() => {
    d.open = open;
    fireEvent(d, new Event('toggle'));
  });
}

async function openWith(body: unknown, status = 200, onStep: (s: string) => void = () => {}) {
  answer = () => ({ status, body });
  mount(onStep);
  setOpen(true);
  if (status === 200) await screen.findByTestId('ntr-refresh');
}

const tbodyRows = () => Array.from(screen.getByTestId('ntr-table').querySelectorAll('tbody > tr')) as HTMLElement[];
const cell = (tr: HTMLElement, id: string) => within(tr).getByTestId(id).textContent || '';
const sessionRow = (s: string) =>
  screen.getAllByTestId('ntr-row').find((tr) => within(tr).queryByTestId('ntr-session-btn')?.textContent === s)!;
const RATE_CELLS = ['ntr-c-bull-win', 'ntr-c-bull-mean', 'ntr-c-bull-gap', 'ntr-c-bear-win', 'ntr-c-bear-mean',
  'ntr-c-bear-gap', 'ntr-c-base'];
const bodyText = () => screen.getByTestId('ntr').textContent || '';

// ── 2. closed by default ──

describe('closed by default (fe-track 2)', () => {
  it('mounting makes ZERO fetches; the details is closed and holds no body', () => {
    mount();
    const d = screen.getByTestId('ntr') as HTMLDetailsElement;
    expect(d.tagName).toBe('DETAILS');
    expect(d.open).toBe(false);
    expect(screen.getByTestId('ntr-summary')).toHaveTextContent('\u{1F9FE} Track record');
    expect(calls).toHaveLength(0);
    expect(screen.queryByTestId('ntr-table')).toBeNull();
  });
  it('through the real view: exactly ONE fetch (the overnight GET), the fold present and closed', async () => {
    answer = (url) => (url.includes('/track')
      ? { status: 200, body: L }
      : { status: 200, body: { ok: true, session: '2026-12-21', bullish: [], bearish: [], badge: 'UNMEASURED' } });
    render(<MemoryRouter initialEntries={['/chart-maps?tab=news&view=overnight']}><NewsOvernightView /></MemoryRouter>);
    await screen.findByTestId('no-cols');
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(new RegExp(`${NO_PATH}$`));
    expect((screen.getByTestId('ntr') as HTMLDetailsElement).open).toBe(false);
    expect(trackCalls()).toHaveLength(0);
  });
});

// ── 3. fetch on first open only ──

describe('fetch (fe-track 3)', () => {
  it('first open → ONE GET of NTR_PATH with credentials; close + re-open → still one; 🔄 → two', async () => {
    await openWith(L);
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(new RegExp(`${NTR_PATH}$`));
    expect(inits[0].credentials).toBe('include');
    expect(inits[0].cache).toBe('no-store');
    setOpen(false);
    setOpen(true);
    await screen.findByTestId('ntr-refresh');
    expect(calls).toHaveLength(1);
    fireEvent.click(screen.getByTestId('ntr-refresh'));
    await waitFor(() => expect(calls).toHaveLength(2));
    await screen.findByTestId('ntr-table');
  });
  it('N: toggling while the first answer is in flight never re-fetches', async () => {
    let releaseOld: (v: { status: number; body: unknown }) => void = () => {};
    let n = 0;
    answer = () => (++n === 1 ? new Promise((res) => { releaseOld = res; }) : { status: 200, body: E });
    mount();
    setOpen(true);
    await waitFor(() => expect(calls).toHaveLength(1));
    setOpen(false);
    setOpen(true);
    expect(calls).toHaveLength(1);
    expect(screen.getByTestId('ntr-loading')).toBeInTheDocument();
    await act(async () => { releaseOld({ status: 200, body: L }); });
    expect(await screen.findByTestId('ntr-state-line')).toHaveTextContent(STATE_EMPTY_LINE);
  });
});

// ── 4. (E) ──

describe('(E) store empty (fe-track 4)', () => {
  it('the served state line, no cumulative row, no session row, the cost "no session" line', async () => {
    await openWith(E);
    expect(screen.getByTestId('ntr-state-line').textContent).toBe(STATE_EMPTY_LINE);
    expect(screen.queryByTestId('ntr-cum-live')).toBeNull();
    expect(screen.queryByTestId('ntr-cum-late')).toBeNull();
    expect(screen.queryAllByTestId('ntr-row')).toHaveLength(0);
    expect(screen.queryByTestId('ntr-table')).toBeNull();
    expect(screen.getByTestId('ntr-cost-line').textContent).toBe(COST_NONE.line);
    expect(screen.queryByTestId('ntr-late-line')).toBeNull();
    expect(screen.queryByTestId('ntr-pending-line')).toBeNull();
  });
});

// ── 5. (L) ──

describe('(L) the frozen-capture state (fe-track 5)', () => {
  it('state line AND late line; only the late block, dimmed, with its served label', async () => {
    await openWith(L);
    expect(screen.getByTestId('ntr-state-line').textContent).toBe(STATE_EMPTY_LINE);
    expect(screen.getByTestId('ntr-late-line').textContent).toBe(LATE_LINE);
    expect(screen.getByTestId('ntr-pending-line').textContent).toBe(PENDING_LINE);
    expect(screen.queryByTestId('ntr-cum-live')).toBeNull();
    const late = screen.getByTestId('ntr-cum-late');
    expect(late).toHaveClass('ntr-cum--late');
    expect(late).toHaveClass('ntr-cum--too-small');
    expect(cell(late, 'ntr-c-label')).toBe('Scored after the open');
    expect(cell(late, 'ntr-c-bull-names')).toBe('18');
  });
  it('the 12-18 row: dimmed, State cell, win beside mean and base', async () => {
    await openWith(L);
    const r = sessionRow('2026-12-18');
    expect(r).toHaveClass('ntr-row--late');
    expect(cell(r, 'ntr-c-state')).toBe('part settled \u00b7 scored after the open \u00b7 23 pending');
    expect(cell(r, 'ntr-c-bull-win')).toBe('61.1% (11/18)');
    expect(cell(r, 'ntr-c-bull-mean')).toBe('+1.44%');
    expect(cell(r, 'ntr-c-base')).toBe('\u2191 63.2% \u2193 36.8%');
    expect(cell(r, 'ntr-c-bull-gap')).toBe('72.2% (13/18)');
    expect(cell(r, 'ntr-c-bull-names')).toBe('18 of 22');
    expect(cell(r, 'ntr-c-bear-names')).toBe('0 of 2');
    expect(cell(r, 'ntr-c-bear-win')).toBe(NTR_BLANK);
  });
  it('the served excess line prints verbatim', async () => {
    await openWith(L);
    const lines = screen.getAllByTestId('ntr-excess-line').map((e) => e.textContent);
    expect(lines).toEqual([LATE_EXCESS]);
  });
  it('N: no % in the open row\'s rate cells; its State reads open + pending', async () => {
    await openWith(L);
    const r = sessionRow('2026-12-21');
    expect(r).not.toHaveClass('ntr-row--late');
    for (const id of RATE_CELLS) {
      expect(cell(r, id)).toBe(NTR_BLANK);
      expect(cell(r, id)).not.toContain('%');
    }
    expect(cell(r, 'ntr-c-bull-names')).toBe('0 of 4');
    expect(cell(r, 'ntr-c-state')).toBe('open \u00b7 67 pending');
  });
});

// ── 6. (P) order, states, blanks; (D) interval only in excess lines ──

describe('(P) populated (fe-track 6)', () => {
  it('block rows first (live, then late), then sessions in SERVED order', async () => {
    await openWith(P);
    const ids = tbodyRows().map((tr) => tr.getAttribute('data-testid'));
    expect(ids[0]).toBe('ntr-cum-live');
    expect(ids.indexOf('ntr-cum-late')).toBeGreaterThan(0);
    expect(ids.indexOf('ntr-cum-late')).toBeLessThan(ids.indexOf('ntr-row'));
    const order = screen.getAllByTestId('ntr-session-btn').map((b) => b.textContent);
    expect(order).toEqual((P.sessions as Obj[]).map((r) => r.session));
    expect(screen.getByTestId('ntr-cum-live')).toHaveClass('ntr-cum--too-small');
    expect(screen.getByTestId('ntr-cum-live')).not.toHaveClass('ntr-cum--late');
  });
  it('N: a payload served old-first renders old-first (never re-sorted)', async () => {
    const rev = [...(P.sessions as Obj[])].reverse();
    await openWith({ ...P, sessions: rev });
    expect(screen.getAllByTestId('ntr-session-btn').map((b) => b.textContent)).toEqual(rev.map((r) => r.session));
  });
  it('the mixed row says N of M scored after the open; it is not dimmed', async () => {
    await openWith(P);
    const r = sessionRow('2027-01-04');
    expect(cell(r, 'ntr-c-state')).toBe('4 of 10 scored after the open');
    expect(r).not.toHaveClass('ntr-row--late');
    expect(cell(sessionRow('2027-01-01'), 'ntr-c-state')).toBe('part settled \u00b7 2 pending');
    expect(cell(sessionRow('2026-12-31'), 'ntr-c-state')).toBe('');
  });
  it('N: pending and open rows print names + state and a dash in every rate cell', async () => {
    await openWith(P);
    for (const [s, state] of [['2027-01-05', 'pending \u00b7 10 pending'], ['2027-01-06', 'open \u00b7 67 pending']]) {
      const r = sessionRow(s);
      expect(cell(r, 'ntr-c-state')).toBe(state);
      expect(cell(r, 'ntr-c-bull-names')).not.toBe('');
      for (const id of RATE_CELLS) expect(cell(r, id)).toBe(NTR_BLANK);
    }
  });
  it('N: a pending row with stray served rates still prints dashes', async () => {
    const stray = { ...R_PEND, bull: side({ names: 3, final: 3, wins: 3, win_rate_pct: 100, mean_pct: 2 }),
      base: base({ names: 10, final: 3, up_rate_pct: 100, down_rate_pct: 0 }) };
    await openWith({ ...P, sessions: [stray] });
    const r = screen.getAllByTestId('ntr-row')[0];
    for (const id of RATE_CELLS) expect(cell(r, id)).toBe(NTR_BLANK);
  });
  it('N: a zero-name side prints a dash, never 0%', async () => {
    await openWith(P);
    const r = sessionRow('2026-12-31');
    for (const id of ['ntr-c-bear-win', 'ntr-c-bear-mean', 'ntr-c-bear-gap']) {
      expect(cell(r, id)).toBe(NTR_BLANK);
      expect(cell(r, id)).not.toContain('0%');
    }
    expect(cell(r, 'ntr-c-bear-names')).toBe('0');
  });
  it('a REAL 0% (names, no wins) prints 0% with its counts', async () => {
    await openWith(P);
    expect(cell(screen.getByTestId('ntr-cum-live'), 'ntr-c-bear-win')).toBe('0% (0/4)');
  });
  it('N: no table cell carries CI or interval; (D) the interval prints only inside its served excess line', async () => {
    await openWith(D);
    const cells = Array.from(screen.getByTestId('ntr-table').querySelectorAll('td, th'));
    expect(cells.length).toBeGreaterThan(0);
    for (const c of cells) {
      expect(c.textContent || '').not.toContain('CI');
      expect(c.textContent || '').not.toMatch(/interval/i);
    }
    expect(screen.getAllByTestId('ntr-excess-line').map((e) => e.textContent)).toEqual([D_EXCESS]);
    const withInterval = Array.from(screen.getByTestId('ntr').querySelectorAll('p'))
      .filter((p) => /interval/i.test(p.textContent || ''));
    expect(withInterval.length).toBe(1);
    expect(withInterval[0].getAttribute('data-testid')).toBe('ntr-excess-line');
    expect(screen.getByTestId('ntr-verdict-line').textContent).toBe(D.verdict_line);
    expect(screen.queryByTestId('ntr-cum-late')).toBeNull();
    expect(screen.getByTestId('ntr-cum-live')).not.toHaveClass('ntr-cum--too-small');
  });
  it('N: (P) the table carries no interval text either', async () => {
    await openWith(P);
    for (const c of Array.from(screen.getByTestId('ntr-table').querySelectorAll('td, th'))) {
      expect(c.textContent || '').not.toMatch(/interval|\bCI\b/i);
    }
  });
});

// ── 7. price rows ──

describe('price rows (fe-track 7)', () => {
  it('(P) two price rows directly under the live block row, served labels', async () => {
    await openWith(P);
    const rows = tbodyRows();
    const i = rows.findIndex((tr) => tr.getAttribute('data-testid') === 'ntr-cum-live');
    expect(rows[i + 1].getAttribute('data-testid')).toBe('ntr-price');
    expect(rows[i + 2].getAttribute('data-testid')).toBe('ntr-price');
    expect(cell(rows[i + 1], 'ntr-c-label')).toBe('prior close \u2264 $5');
    expect(cell(rows[i + 2], 'ntr-c-label')).toBe('prior close > $5');
    expect(rows[i + 1]).toHaveClass('ntr-sub');
    expect(cell(rows[i + 1], 'ntr-c-bull-win')).toBe('60% (3/5)');
    expect(cell(rows[i + 1], 'ntr-c-bull-gap')).toBe(NTR_BLANK);
    expect(cell(rows[i + 1], 'ntr-c-base')).toBe('\u2191 58.3% \u2193 41.7%');
  });
  it('N: (P) the late block has one empty bucket → no price row under it', async () => {
    await openWith(P);
    const rows = tbodyRows();
    const i = rows.findIndex((tr) => tr.getAttribute('data-testid') === 'ntr-cum-late');
    expect(rows[i + 1].getAttribute('data-testid')).toBe('ntr-row');
    expect(screen.getAllByTestId('ntr-price')).toHaveLength(2);
  });
  it('(L) 2 names ≤ $5 and 36 above → two price rows under the late row', async () => {
    await openWith(L);
    const rows = tbodyRows();
    expect(rows.map((tr) => tr.getAttribute('data-testid')))
      .toEqual(['ntr-cum-late', 'ntr-price', 'ntr-price', 'ntr-row', 'ntr-row']);
    expect(cell(rows[1], 'ntr-c-bull-win')).toBe('100% (2/2)');
    expect(cell(rows[2], 'ntr-c-bull-win')).toBe('56.2% (9/16)');
  });
  it('N: a block whose le bucket is empty → no price row at all', async () => {
    await openWith({ ...L, cumulative: { live: null, late: LATE_ONE_BUCKET } });
    expect(screen.queryAllByTestId('ntr-price')).toHaveLength(0);
  });
});

// ── 8. never a rate alone ──

describe('a win cell rides with its mean and the base (fe-track 8)', () => {
  it('final row and every block row print win, mean and base together', async () => {
    await openWith(P);
    const rows = [sessionRow('2026-12-31'), screen.getByTestId('ntr-cum-live'), screen.getByTestId('ntr-cum-late')];
    for (const r of rows) {
      for (const id of ['ntr-c-bull-win', 'ntr-c-bull-mean', 'ntr-c-base']) {
        expect(cell(r, id)).not.toBe('');
        expect(cell(r, id)).not.toBe(NTR_BLANK);
      }
    }
  });
});

// ── 9. step ──

describe('session button (fe-track 9)', () => {
  it('calls onStep with the served session', async () => {
    const onStep = vi.fn();
    await openWith(L, 200, onStep);
    fireEvent.click(within(sessionRow('2026-12-18')).getByTestId('ntr-session-btn'));
    expect(onStep).toHaveBeenCalledWith('2026-12-18');
    expect(onStep).toHaveBeenCalledTimes(1);
  });
  it('N: block rows and price rows carry no button', async () => {
    await openWith(P);
    for (const tr of [screen.getByTestId('ntr-cum-live'), screen.getByTestId('ntr-cum-late'),
      ...screen.getAllByTestId('ntr-price')]) {
      expect(tr.querySelector('button')).toBeNull();
    }
  });
  it('N: a row with no served session prints no button', async () => {
    await openWith({ ...P, sessions: [{ ...R_FIN, session: { x: 1 } }] });
    expect(screen.queryByTestId('ntr-session-btn')).toBeNull();
    expect(screen.getAllByTestId('ntr-row')).toHaveLength(1);
  });
});

// ── 10. cost ──

describe('cost (fe-track 10)', () => {
  it('both served lines verbatim; citation link http(s) with rel noopener noreferrer', async () => {
    await openWith(P);
    expect(screen.getByTestId('ntr-cost-line').textContent).toBe(COST_SOME.line);
    expect(screen.getByTestId('ntr-paper-line').textContent).toBe(COST_SOME.paper_line);
    const a = screen.getByTestId('ntr-citation') as HTMLAnchorElement;
    expect(a.getAttribute('href')).toBe(COST_SOME.citation_url);
    expect(a.getAttribute('rel')).toBe('noopener noreferrer');
    expect(a.textContent).toBe(COST_SOME.citation_label);
    expect(screen.getByTestId('ntr-left-out').textContent).toBe(LEFT_OUT);
    expect(screen.getByTestId('ntr-note').textContent).toBe(NOTE);
  });
  it('N: a javascript: url → no link', async () => {
    await openWith({ ...P, cost: { ...COST_SOME, citation_url: 'javascript:alert(1)' } });
    expect(screen.queryByTestId('ntr-citation')).toBeNull();
    expect(screen.getByTestId('ntr-cost-line').textContent).toBe(COST_SOME.line);
  });
  it('body order: state · verdict · late · pending · table · excess · cost · paper · left out · note', async () => {
    await openWith(D);
    const order = ['ntr-state-line', 'ntr-verdict-line', 'ntr-late-line', 'ntr-pending-line', 'ntr-scroll',
      'ntr-excess-line', 'ntr-cost-line', 'ntr-paper-line', 'ntr-citation', 'ntr-left-out', 'ntr-note'];
    const els = order.map((id) => screen.getAllByTestId(id)[0]);
    for (let i = 1; i < els.length; i += 1) {
      expect(els[i - 1].compareDocumentPosition(els[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });
});

// ── 11. failures and hostile shapes ──

describe('failures (fe-track 11)', () => {
  it('N: 404 → Not available.', async () => {
    answer = () => ({ status: 404, body: { detail: 'Not Found' } });
    mount();
    setOpen(true);
    expect(await screen.findByTestId('ntr-unavailable')).toHaveTextContent(NO_UNAVAILABLE);
    expect(screen.queryByTestId('ntr-table')).toBeNull();
  });
  it('N: 500 → an error line and 🔄 (which re-fetches)', async () => {
    answer = () => ({ status: 500, body: {} });
    mount();
    setOpen(true);
    expect(await screen.findByTestId('ntr-error')).toHaveTextContent('HTTP 500');
    answer = () => ({ status: 200, body: L });
    fireEvent.click(screen.getByTestId('ntr-refresh'));
    await screen.findByTestId('ntr-table');
    expect(calls).toHaveLength(2);
  });
  it('N: a thrown fetch → an error line', async () => {
    answer = () => { throw new Error('offline'); };
    mount();
    setOpen(true);
    expect(await screen.findByTestId('ntr-error')).toHaveTextContent('offline');
  });
  it('N: a not-ok payload → its reason only, no table, no lines', async () => {
    await openWith({ ...P, ok: false, reason: 'The store is down.' });
    expect(screen.getByTestId('ntr-reason').textContent).toBe('The store is down.');
    expect(screen.queryByTestId('ntr-table')).toBeNull();
    expect(screen.queryByTestId('ntr-state-line')).toBeNull();
    expect(screen.queryByTestId('ntr-cost-line')).toBeNull();
  });
  const HOSTILE: Array<[string, unknown]> = [
    ['rows a string', { ...P, sessions: 'rows' }],
    ['a row a list', { ...P, sessions: [[1, 2], R_FIN] }],
    ['numbers as objects', { ...P, sessions: [{ ...R_FIN,
      bull: { names: {}, final: { n: 1 }, wins: [], win_rate_pct: { v: 1 }, mean_pct: [1], gap_final: 'x' },
      base: { final: {}, up_rate_pct: {}, down_rate_pct: [] }, state: { s: 1 }, scored: [] }],
    cumulative: { live: { ...LIVE_BLOCK, label: { t: 1 }, bull: 'x', base: [], price: 'p' }, late: null } }],
    ['cumulative a list', { ...P, cumulative: [LIVE_BLOCK] }],
    ['excess_lines a string', { ...P, cumulative: { live: { ...LIVE_BLOCK, excess_lines: 'a line' }, late: 5 } }],
    ['cost a list, lines objects', { ...P, cost: [COST_SOME], state_line: { a: 1 }, note: ['x'], late_line: 7 }],
    ['body a list', [P]],
    ['body null', null],
  ];
  for (const [name, body] of HOSTILE) {
    it(`N: hostile shape — ${name} → no crash, no raw value in the text`, async () => {
      answer = () => ({ status: 200, body });
      mount();
      setOpen(true);
      await screen.findByTestId('ntr-refresh');
      const t = bodyText();
      for (const bad of ['NaN', 'undefined', 'null', '[object Object]', 'Infinity']) expect(t).not.toContain(bad);
    });
  }
});

// ── 12. no trade / push control ──

describe('no trade, order, push or alert control (fe-track 12)', () => {
  it('N: buttons are the session steps and 🔄 only; the one link is the citation; nothing links into 🚩 / 👀', async () => {
    await openWith(P);
    const root = screen.getByTestId('ntr');
    const sessions = new Set((P.sessions as Obj[]).map((r) => r.session));
    for (const b of Array.from(root.querySelectorAll('button'))) {
      const t = b.textContent || '';
      expect(sessions.has(t) || t === '\u{1F504}').toBe(true);
      expect(t).not.toMatch(/buy|sell|order|trade|alert|push|watch/i);
    }
    const links = Array.from(root.querySelectorAll('a'));
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute('href')).toBe(COST_SOME.citation_url);
    expect(root.innerHTML).not.toMatch(/gajjala|\/watch|tab=gg|order|alpaca/i);
    expect(root.querySelector('input, select, form')).toBeNull();
  });
});

// ── 14. source guards ──

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
function rule(src: string, sel: string): string | null {
  const esc = sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const m = src.match(new RegExp(`(^|\\n)${esc}\\s*\\{([^}]*)\\}`));
  return m ? m[2] : null;
}

describe('source guards (fe-track 14)', () => {
  it('.ntr-scroll scrolls sideways inside itself; no fixed pixel width anywhere in the sheet', async () => {
    const css = await readSource('src/styles/newsOvernightTrack.css');
    const scroll = rule(css, '.ntr-scroll') || '';
    expect(scroll).toMatch(/overflow-x:\s*auto/);
    expect(scroll).toMatch(/(^|[;\s])min-width:\s*0/);
    expect(css).not.toMatch(/(^|[^-\w])(min-|max-)?width\s*:\s*\d+(\.\d+)?px/);
    expect(css).not.toMatch(/table-layout\s*:\s*fixed/);
  });
  it('N: neither banned word of spec §3.6 / fe-track 14 appears in the new files', async () => {
    const files = ['src/lib/newsOvernightTrack.ts', 'src/lib/newsOvernightTrack.test.ts',
      'src/components/NewsOvernightTrack.tsx', 'src/components/NewsOvernightTrack.test.tsx',
      'src/components/NewsOvernightView.live.test.tsx', 'src/styles/newsOvernightTrack.css',
      '../docs/chart_maps/news_overnight_track_frontend_2026_12_20.md'];
    const words = new RegExp(['boun' + 'ce', 'back' + 'fill'].join('|'), 'i');
    for (const f of files) expect(await readSource(f)).not.toMatch(words);
  });
  it('N: the component never fetches outside the toggle / 🔄 path (no useEffect fetch on mount)', async () => {
    const src = await readSource('src/components/NewsOvernightTrack.tsx');
    expect(src.match(/fetch\(/g) || []).toHaveLength(1);
    expect(src).toMatch(/onToggle=\{onToggle\}/);
    expect(src).not.toMatch(/<details[^>]*\sopen[\s=>]/);
  });
});
