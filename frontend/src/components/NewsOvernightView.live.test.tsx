/* 🌙 NewsOvernightView + 🧾 Track record — the REAL payload (2026-12-20, spec §3.5 / fe-track 13).
 *
 * Fixture: __fixtures__/news_overnight_live_2026_12_18.json = a byte copy of the planner's capture
 * scratchpad/news_track/build/live_overnight_show_2026-12-18.json, taken through
 * `python -m chart_maps.news_overnight show` (= served(start=False): no scoring kick) on 2026-12-20 for the settled
 * session 2026-12-18. The live store was MOVING when it was taken, so no count is typed here: every count, symbol,
 * order and cell is read from the file. The fold then opens with the frozen-capture /track shape (L) of spec §3.3:
 * live block null, the late block present, one open row and one partial row scored after the open.
 * NEGATIVES are marked N. */
import { cleanup, fireEvent, render, screen, waitFor, within, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsOvernightView from './NewsOvernightView';
import { NO_PATH, NO_STATE_WORDS, noFmtPct } from '../lib/newsOvernight';
import { NTR_PATH } from '../lib/newsOvernightTrack';
import { resetGgFold } from '../lib/ggFold';
import LIVE from './__fixtures__/news_overnight_live_2026_12_18.json';

type Obj = Record<string, unknown>;
const R = LIVE as unknown as Obj;
const BULL = R.bullish as Obj[];
const BEAR = R.bearish as Obj[];

const STATE_EMPTY_LINE = "No session scored before the open has settled yet. A session's row fills from the day "
  + 'after it closes, once it is settled.';
const LATE_LINE = '38 name-sessions in 1 session were scored after the open \u2014 the label was not on screen before '
  + 'the move. Shown apart, never pooled.';
const sideOf = (o: Obj = {}): Obj => ({ names: 0, final: 0, live: 0, pending: 0, no_bars: 0, wins: 0,
  win_rate_pct: null, mean_pct: null, gap_final: 0, gap_wins: 0, gap_win_rate_pct: null, gap_mean_pct: null, ...o });
const TRACK_L: Obj = {
  ok: true, reason: null, badge: 'UNMEASURED', measured: false, verdict_line: null, state: 'empty',
  state_line: STATE_EMPTY_LINE, late_line: LATE_LINE, pending_line: null,
  sessions: [
    { session: '2026-12-21', state: 'open', scored: null, bull: sideOf({ names: 4, pending: 4 }),
      bear: sideOf({ names: 6, pending: 6 }), base: { names: 67, final: 0, live: 0, pending: 67, no_bars: 0 } },
    { session: '2026-12-18', state: 'partial', scored: 'after_open',
      bull: sideOf({ names: 22, final: 18, pending: 4, wins: 11, win_rate_pct: 61.1, mean_pct: 1.44,
        gap_final: 18, gap_wins: 13, gap_win_rate_pct: 72.2, gap_mean_pct: 0.26 }),
      bear: sideOf({ names: 2, pending: 2 }),
      base: { names: 61, final: 38, live: 0, pending: 23, no_bars: 0, up: 24, up_rate_pct: 63.2, down: 14,
        down_rate_pct: 36.8 } },
  ],
  cumulative: {
    live: null,
    late: { kind: 'late', label: 'Scored after the open', sessions: 1, too_small: true,
      bull: { final: 18, wins: 11, win_rate_pct: 61.1, mean_pct: 1.44, gap_final: 18, gap_wins: 13,
        gap_win_rate_pct: 72.2 },
      bear: { final: 0, wins: 0, win_rate_pct: null, mean_pct: null, gap_final: 0, gap_wins: 0, gap_win_rate_pct: null },
      base: { final: 38, up_rate_pct: 63.2, down_rate_pct: 36.8 },
      excess_lines: ["Scored after the open \u00b7 \u{1F7E2} bullish vs the same day's names: win rate \u22122.0 pts "
        + '\u00b7 mean +0.71% (1 session with 2+ bullish names) \u00b7 TOO SMALL, no interval'],
      price: { split_usd: 5, unknown: 0,
        le: { label: 'prior close \u2264 $5', bull: { final: 2, wins: 2, win_rate_pct: 100, mean_pct: 4.71 },
          bear: { final: 0, wins: 0, win_rate_pct: null, mean_pct: null }, base: { final: 2, up_rate_pct: 100, down_rate_pct: 0 } },
        gt: { label: 'prior close > $5', bull: { final: 16, wins: 9, win_rate_pct: 56.2, mean_pct: 1.03 },
          bear: { final: 0, wins: 0, win_rate_pct: null, mean_pct: null }, base: { final: 36, up_rate_pct: 61.1, down_rate_pct: 38.9 } } } },
  },
  cost: { line: 'Long-short: no session scored before the open yet with 2 or more names on both sides.',
    paper_line: "The paper's own trade is unprofitable at 20 bps round-trip.",
    citation_label: 'Lopez-Lira & Tang, arXiv 2304.07619v6 \u00a76.2', citation_url: 'https://arxiv.org/pdf/2304.07619v6' },
  left_out_line: null, note: 'Display only.',
};

let calls: string[] = [];

beforeEach(() => {
  try { localStorage.clear(); } catch { /* blocked storage is fine */ }
  resetGgFold();
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const url = String(u);
    calls.push(url);
    const body = url.endsWith(NTR_PATH) ? TRACK_L : LIVE;
    return { ok: true, status: 200, json: async () => body };
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function mount() {
  render(
    <MemoryRouter initialEntries={['/chart-maps?tab=news&view=overnight&session=2026-12-18']}>
      <NewsOvernightView />
    </MemoryRouter>,
  );
  await screen.findByTestId('no-cols');
}

const viewText = () => screen.getByTestId('news-overnight-view').textContent || '';

describe('the captured 2026-12-18 payload through the real view (fe-track 13)', () => {
  it('the fixture is the settled session it claims to be (read from the file)', () => {
    expect(R.session).toBe('2026-12-18');
    expect(BULL.length + BEAR.length).toBeGreaterThan(0);
    expect([...BULL, ...BEAR].some((r) => r.reaction_state === 'final')).toBe(true);
  });
  it('as many rows a side as the fixture lists, in served order; the served badge', async () => {
    await mount();
    for (const [side, rows] of [['bull', BULL], ['bear', BEAR]] as const) {
      const col = screen.getByTestId(`no-col-${side}`);
      expect(within(col).queryAllByTestId(`no-row-${side}`)).toHaveLength(rows.length);
      expect(within(col).queryAllByTestId('no-sym').map((e) => e.textContent)).toEqual(rows.map((r) => r.symbol));
    }
    expect(screen.getByTestId('no-badge').textContent).toBe(R.badge);
  });
  it('a final row prints its gap and open→close cells; a pending row prints the pending word', async () => {
    await mount();
    for (const [side, rows] of [['bull', BULL], ['bear', BEAR]] as const) {
      const els = within(screen.getByTestId(`no-col-${side}`)).queryAllByTestId(`no-row-${side}`);
      rows.forEach((r, i) => {
        const gap = within(els[i]).getByTestId('no-gap').textContent;
        const oc = within(els[i]).getByTestId('no-oc').textContent;
        if (r.reaction_state === 'final') {
          expect(noFmtPct(r.gap_pct)).not.toBe('');
          expect(gap).toBe(`gap ${noFmtPct(r.gap_pct)}`);
          expect(oc).toBe(`open→close ${noFmtPct(r.oc_pct)}`);
        } else if (r.reaction_state === 'pending') {
          expect(gap).toBe(`gap ${NO_STATE_WORDS.pending}`);
          expect(oc).toBe(`open→close ${NO_STATE_WORDS.pending}`);
        }
      });
    }
  });
  it('the 🧾 fold is present and closed; exactly ONE fetch; N no NaN / undefined in the text', async () => {
    await mount();
    expect((screen.getByTestId('ntr') as HTMLDetailsElement).open).toBe(false);
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(new RegExp(`${NO_PATH}\\?session=2026-12-18$`));
    const t = viewText();
    expect(t).not.toContain('NaN');
    expect(t).not.toContain('undefined');
    expect(t).not.toContain('[object Object]');
  });
  it('opening the fold with (L) → the "No session scored before the open" line and the late row', async () => {
    await mount();
    const d = screen.getByTestId('ntr') as HTMLDetailsElement;
    act(() => {
      d.open = true;
      fireEvent(d, new Event('toggle'));
    });
    expect(await screen.findByTestId('ntr-state-line')).toHaveTextContent(STATE_EMPTY_LINE);
    expect(screen.getByTestId('ntr-late-line').textContent).toBe(LATE_LINE);
    expect(screen.getByTestId('ntr-cum-late')).toHaveClass('ntr-cum--late');
    expect(screen.queryByTestId('ntr-cum-live')).toBeNull();
    await waitFor(() => expect(calls.filter((u) => u.endsWith(NTR_PATH))).toHaveLength(1));
    expect(calls).toHaveLength(2);
    const t = viewText();
    for (const bad of ['NaN', 'undefined', '[object Object]']) expect(t).not.toContain(bad);
  });
});
