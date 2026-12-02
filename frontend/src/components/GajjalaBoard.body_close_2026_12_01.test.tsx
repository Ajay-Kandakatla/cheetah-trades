import '../test/ggCardWatchOff';
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import handFixture from './__fixtures__/gajjala_board_2026_10_13.json';
import onOpen from './__fixtures__/gajjala_on_open_golden_2026_10_15.json';
import type { CurrentUser } from '../hooks/useUser';
import { resetGgFold } from '../lib/ggFold';
import { GG_FOLD_GLYPH } from './GgFold';

/* 🕯 body-close trigger — the FRONTEND side (2026-12-01, spec bodyclose WP-G `fe-tests`). TESTS ONLY: no component moved.
 *
 * Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".
 *
 * The board composes none of the body-close words: every one is SERVED (tab.plan_text, tab.state_label, the line label,
 * tab.count_legend, ledger.rule_text + the track_mix count) and printed verbatim where the wick words were printed.
 * Pinned here, with the spec §3.9 sentences as the served values:
 *   1. a served plan_text "Entry on a close above …" prints verbatim; NEGATIVE the FE composes no "Entry above" of its own;
 *   2. a served line {label: "BUY close > 1.98", tone: "buy", text: "1.98"} → the PLAN row is still named "Entry" and
 *      prints "1.98" (the row is named by TONE, PatternChart); the board passes the line through untouched;
 *   3. an A+ pill with the served body-close state label prints verbatim;
 *   4. the counts-legend rows (A+ / forming) print verbatim inside the closed counts-legend fold;
 *   5. a 🏁 rule_text carrying the body-close sentence and the track_mix count renders inside its <details> only;
 *      NEGATIVE the landing face shows only the 🔄 + 🧾 action row (nothing new outside a fold);
 *   6. NEGATIVE a read carrying the unknown keys break_on / break_close renders exactly as before. */

let userRet: CurrentUser | null = null;
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: userRet, loading: false }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
const chartProps: any[] = [];
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return { ...m, PatternChart: (props: any) => { chartProps.push(props); return <div data-testid={`chart-${props.tile.symbol}`} />; } };
});
vi.mock('./GgWatchButton', () => ({ GgWatchButton: () => <span /> }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('./GgTimeWindow', () => ({ GgTimeWindow: () => null }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));
vi.mock('../hooks/useCardLive', () => ({ useCardLive: () => ({ answer: null, footer: null }) }));
vi.mock('../hooks/useGgLive', () => ({ useGgLive: () => ({ quotesEvt: null, passNudge: 0, laneNudge: 0 }) }));

import GajjalaBoard from './GajjalaBoard';

/* tsc-safe source read (the GajjalaBoard.potential.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
/** The source with its block and line comments removed — a pin on CODE, not on the history the comments tell. */
const code = (src: string) => src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '').replace(/\{\s*\}/g, '');

const HAND: Record<string, any> = (handFixture as any).boards;
const OPEN: Record<string, any> = (onOpen as any).boards;
const clone = (x: any) => JSON.parse(JSON.stringify(x));

/* ---- the SERVED body-close words (spec §3.9, BR.WORDS), as fixture values; prices are test data ---- */
const PLAN_BODY = 'Entry on a close above 1.98 · stop 1.85 · risk 6.6%';
const BUY_LINE = { price: 1.98, label: 'BUY close > 1.98', tone: 'buy', text: '1.98' };
const STOP_LINE = { price: 1.85, label: 'STOP 1.85', tone: 'stop', text: '1.85' };
const STATE_APLUS = 'A+ — every rule met, the entry bar closed 2.04 above the trigger 1.98 · UNMEASURED';
const LEGEND_APLUS = 'every rule of the setup met and the name\'s latest closed bar at the pass CLOSED above the trigger — the '
  + 'candle body, never a wick (your rule); it rings only when that bar is fresh and inside the A+ window, once per name and '
  + 'setup a day';
const LEGEND_FORMING = 'no rule has failed yet and no bar has closed above the trigger — “ready” means the next bar that '
  + 'closes above the trigger would be the entry';
const TRACK_LINE = 'Your rule (“For triggers Ineed the candle body to go over not the wick”): a trigger is broken only when a closed 5-minute bar closes above it. An alert that rang under that rule: it fills at the open of the first 1-minute bar that starts 30 s or more after both that close and the alert, 09:45–16:00 ET — GG\'s “wait for the bar to close and enter in the next bar”; R = that fill − the stop; an open at or under the stop is no entry; a bar that trades under the stop before it closes above the trigger is no entry. It is never filled before it rang. Alerts from before the rule keep the grade they were given. UNMEASURED — the one bar-close test on file was too small to tell.';
const TRACK_MIX = 'Rang under that rule: 3 of the 12 listed here, the first on 2026-12-01; any other keeps GG\'s trade '
  + 'math above.';
const TRACK_MIX_NONE = 'Rang under that rule: 0 of the 12 listed here so far; each keeps GG\'s trade math above.';
const RULE_WICK = "GG's trade math (your answer, 2026-10-16). Entry = the trigger the alert gave. No entry and no plan are "
  + 'listed, never counted.';

const OWNER: CurrentUser = {
  email: 'owner@example.com', display_name: 'Owner', given_name: 'Owner', picture: null,
  is_default_user: false, is_admin: true,
};

let boardFor: (sub: string) => any = () => clone(HAND.bull_flag);
type Call = { method: string; path: string };
let calls: Call[] = [];
function stubFetch() {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(String(url), 'http://x');
    const method = String(init?.method || 'GET').toUpperCase();
    calls.push({ method, path: u.pathname });
    const ok = (body: any) => ({ ok: true, status: 200, json: async () => clone(body) });
    if (u.pathname.endsWith('/scan')) {
      return ok({ state: 'closed', latest_at: null, eta_sec: null, poll_sec: null, wait_max_sec: null, text: 'served closed answer' });
    }
    if (u.pathname.endsWith('/chart-maps/gajjala/my-trades')) {
      return ok({ state: 'ok', date: '2026-12-01', my_day: { text: 'served my day text', next_text: null, quiet_text: null,
        footer: 'served my footer', data_text: 'served data' }, trades: [], voided: [], aplus_today: [] });
    }
    if (/\/chart-maps\/gajjala$/.test(u.pathname)) {
      const b = boardFor(u.searchParams.get('sub') || 'bull_flag');
      if (b.session) b.session.refresh_sec = 0;
      return ok(b);
    }
    return ok({});
  }));
}
const sleep = (ms: number) => act(() => new Promise<void>((r) => setTimeout(r, ms)));
async function mount(q = 'tab=gajjala&sub=bull_flag') {
  stubFetch();
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?${q}`]}><GajjalaBoard /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  return r;
}

/** The hand fixture's 🚩 board with `edit` applied to each tile (by symbol). PFAI is its A+ read. */
const bullFlag = (edit: (sym: string, t: any) => void = () => undefined) => {
  const b = clone(HAND.bull_flag);
  for (const t of b.tiles) if (t.gajjala) edit(t.symbol, t);
  return b;
};
/** PFAI as a body-close A+ read: the served plan line, state label and line labels (spec §3.9). */
const bodyAplus = (sym: string, t: any) => {
  if (sym !== 'PFAI') return;
  t.gajjala.plan_text = PLAN_BODY;
  t.gajjala.state_label = STATE_APLUS;
  t.lines = [clone(BUY_LINE), clone(STOP_LINE)];
};

const inDetails = (el: Element) => el.closest('details') != null;
const shown = (el: Element | null): boolean => {
  for (let e: Element | null = el; e; e = e.parentElement) {
    if (e.hasAttribute('hidden')) return false;
    if ((e as HTMLElement).style?.display === 'none') return false;
  }
  return true;
};
/** The .gg-board children before the sub strip that are laid out (the fold-test helper). */
const shownAbove = (c: HTMLElement) => {
  const out: Element[] = [];
  for (const el of Array.from(c.querySelector('.gg-board')!.children)) {
    if (el.classList.contains('gg-subs')) break;
    if (el.classList.contains('gg-fold-body')) {
      if (shown(el)) out.push(...Array.from(el.children));
    } else if (shown(el)) out.push(el);
  }
  return out;
};
/** How many times `needle` occurs in `hay`. */
const occurrences = (hay: string, needle: string) => hay.split(needle).length - 1;

beforeEach(() => {
  resetGgFold();
  userRet = null;
  chartProps.length = 0;
  boardFor = () => clone(HAND.bull_flag);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); userRet = null; });

describe('🕯 1 the served plan line', () => {
  it('a served "Entry on a close above …" plan_text prints verbatim on its card', async () => {
    boardFor = () => bullFlag(bodyAplus);
    await mount();
    const pf = await screen.findByTestId('gg-tile-PFAI');
    expect(within(pf).getByTestId('gg-plan').textContent).toBe(PLAN_BODY);
    expect(screen.getAllByText(PLAN_BODY)).toHaveLength(1);
  });

  it('NEGATIVE: the FE composes no "Entry above" of its own — not in the DOM, not in the board code', async () => {
    boardFor = () => bullFlag(bodyAplus);
    const { container } = await mount();
    await screen.findByTestId('gg-tile-PFAI');
    expect(container.textContent).not.toContain('Entry above');
    for (const rel of ['src/components/GajjalaBoard.tsx', 'src/lib/gajjala.ts']) {
      const src = code(await readSource(rel));
      expect(src, rel).not.toContain('Entry above');
      expect(src, rel).not.toContain('Entry on a close');
      expect(src, rel).not.toContain('close above');
    }
  });

  it('NEGATIVE: a read with no plan_text gets no plan line — the FE never builds one from the trigger', async () => {
    boardFor = () => bullFlag((sym, t) => { if (sym === 'PFAI') { bodyAplus(sym, t); delete t.gajjala.plan_text; } });
    await mount();
    const pf = await screen.findByTestId('gg-tile-PFAI');
    expect(within(pf).queryByTestId('gg-plan')).toBeNull();
    expect(within(pf).getByTestId('gg-extras').textContent).not.toMatch(/Entry|close above 1\.98/);
  });
});

describe('🕯 2 the BUY close line → the PLAN row is still "Entry"', () => {
  it('the board hands PatternChart the served line untouched (label, tone, text)', async () => {
    boardFor = () => bullFlag(bodyAplus);
    await mount();
    await screen.findByTestId('gg-tile-PFAI');
    const props = chartProps.filter((p) => p.tile?.symbol === 'PFAI').pop();
    expect(props).toBeTruthy();
    const buy = (props.tile.lines || []).find((l: any) => l.tone === 'buy');
    expect(buy).toEqual(BUY_LINE);
  });

  it('PatternChart names the PLAN row "Entry" and prints the served 1.98; the label is the chart gutter word only', async () => {
    const { PatternChart: RealChart } = await vi.importActual<typeof import('./PatternChart')>('./PatternChart');
    const src = clone(HAND.bull_flag.tiles.find((t: any) => t.symbol === 'PFAI'));
    const k = 1.98 / 4.12;                    // the fixture bars around the 4.12 trigger, moved onto 1.98 (test data)
    src.bars = src.bars.map((b: any) => ({ ...b, o: b.o * k, h: b.h * k, l: b.l * k, c: b.c * k }));
    src.bands = [];
    src.lines = [clone(BUY_LINE), clone(STOP_LINE)];
    const { container } = render(<MemoryRouter initialEntries={['/chart-maps']}><RealChart tile={src} /></MemoryRouter>);
    const plan = container.querySelector('.cm-rung-plan')!;
    expect(plan).not.toBeNull();
    const rows = Array.from(plan.querySelectorAll('.cm-stat')).map((s) => [
      s.querySelector('.cm-stat-k')?.textContent, s.querySelector('.cm-stat-v')?.textContent]);
    expect(rows).toContainEqual(['Entry', '1.98']);
    expect(rows).toContainEqual(['Stop', '1.85']);
    // NEGATIVE: the served label never names a PLAN row and is never printed in the PLAN rung
    expect(rows.map((r) => r[0])).not.toContain('BUY close > 1.98');
    expect(plan.textContent).not.toContain('BUY close');
    // the label is drawn verbatim as the chart's line word
    const svgText = Array.from(container.querySelectorAll('svg text')).map((t) => t.textContent);
    expect(svgText).toContain('BUY close > 1.98');
  });
});

describe('🕯 3 the A+ pill', () => {
  it('the served body-close state label prints verbatim, the served state as its class', async () => {
    boardFor = () => bullFlag(bodyAplus);
    await mount();
    const pill = within(await screen.findByTestId('gg-tile-PFAI')).getByTestId('gg-state');
    expect(pill.textContent).toBe(STATE_APLUS);
    expect(pill.className).toContain('gg-state-aplus');
  });
});

describe('🕯 4 the counts legend', () => {
  it('the served A+ / forming rows print verbatim inside the closed counts-legend fold, nowhere else', async () => {
    boardFor = () => ({
      ...clone(HAND.bull_flag),
      counts_legend: [
        { key: 'aplus', word: 'A+', text: LEGEND_APLUS },
        { key: 'forming', word: 'forming', text: LEGEND_FORMING },
      ],
    });
    const { container } = await mount();
    const det = screen.getByTestId('gg-counts-legend');
    expect(det.tagName).toBe('DETAILS');
    expect(det.hasAttribute('open')).toBe(false);
    expect(within(det).getByTestId('gg-legend-aplus').textContent).toBe(`A+ — ${LEGEND_APLUS}`);
    expect(within(det).getByTestId('gg-legend-forming').textContent).toBe(`forming — ${LEGEND_FORMING}`);
    expect(within(det).getByTestId('gg-legend-aplus')).not.toBeVisible();
    // each legend sentence is in the DOM once as text: the fold row (the count span carries it as a title only)
    const all = container.textContent || '';
    expect(occurrences(all, LEGEND_APLUS)).toBe(1);
    expect(occurrences(all, LEGEND_FORMING)).toBe(1);
    expect(screen.getByTestId('gg-count-aplus')).toHaveAttribute('title', LEGEND_APLUS);
  });
});

describe('🕯 5 the 🏁 rule text + the track_mix count', () => {
  const trBoard = (rule: string, base = 'hand') => {
    const b = base === 'open' ? clone(OPEN.bull_flag) : clone(HAND.bull_flag);
    b.sub = 'track_record';
    b.tiles = [];
    b.track_record = {
      title: '🏁 Track record — served title', rule_label: 'ⓘ how each alert is graded', rule_text: rule,
      honesty: 'served honesty', span: '5d', spans: [{ key: '5d', label: 'Last 5 sessions' }],
      heads: [{ key: 'symbol', label: 'Ticker' }], counts_text: { same: 'served same counts', next: 'served next counts' },
      days: [], more_text: null, empty_text: 'served empty text', grade_at_et: '20:15',
    };
    return b;
  };

  for (const [what, mix] of [['track_mix', TRACK_MIX], ['track_mix_none', TRACK_MIX_NONE]] as const) {
    it(`${what}: the rule sentence and the count render verbatim inside the closed <details>, nowhere outside it`, async () => {
      const RULE = `${RULE_WICK} ${TRACK_LINE} ${mix}`;
      boardFor = () => trBoard(RULE);
      const { container } = await mount('tab=gajjala&sub=track_record');
      const det = await screen.findByTestId('gg-tr-rule');
      expect(det.tagName).toBe('DETAILS');
      expect(det.hasAttribute('open')).toBe(false);
      expect(det.querySelector('summary')!.textContent).toBe('ⓘ how each alert is graded');
      expect(det.textContent).toBe(`ⓘ how each alert is graded${RULE}`);
      const all = container.textContent || '';
      for (const s of [TRACK_LINE, mix]) {
        expect(occurrences(all, s), s).toBe(1);
        // every element whose OWN text holds the sentence sits inside a fold
        const holders = Array.from(container.querySelectorAll('*')).filter((e) =>
          Array.from(e.childNodes).some((n) => n.nodeType === 3 && (n.textContent || '').includes(s)));
        expect(holders.length, s).toBeGreaterThan(0);
        for (const h of holders) expect(inDetails(h), s).toBe(true);
      }
      expect(screen.getByTestId('gg-tr-honesty')).toBeVisible();
    });
  }

  it('NEGATIVE: the landing face shows only the 🔄 + 🧾 action row — the rule and the count are not on it', async () => {
    userRet = OWNER;
    boardFor = () => trBoard(`${RULE_WICK} ${TRACK_LINE} ${TRACK_MIX}`, 'open');
    const { container } = await mount('tab=gajjala&sub=track_record');
    await waitFor(() => expect(calls.filter((c) => c.method === 'POST' && c.path.endsWith('/scan'))).toHaveLength(1));
    await screen.findByTestId('my-day-open');
    await sleep(20);
    expect(shownAbove(container).map((e) => e.getAttribute('data-testid'))).toEqual(['gg-actions']);
    const row = screen.getByTestId('gg-actions');
    for (const id of ['gg-rescan', 'my-day-open', 'gg-head-toggle']) expect(row.contains(screen.getByTestId(id)), id).toBe(true);
    expect(row.textContent).toContain('🧾');
    expect(screen.getByTestId('gg-head-toggle').textContent).toBe(GG_FOLD_GLYPH);
    expect(row.textContent).not.toContain(TRACK_MIX);
    expect(row.textContent).not.toMatch(/close above|candle body/);
    // the fold holds the sentence; closed, it is not visible
    const det = screen.getByTestId('gg-tr-rule');
    expect(det.hasAttribute('open')).toBe(false);
    expect(det.textContent).toContain(TRACK_MIX);
  });
});

describe('🕯 6 NEGATIVE the unknown read keys change nothing', () => {
  it('a read carrying break_on / break_close renders byte-for-byte as the same read without them', async () => {
    const r1 = await mount();
    const before = (await screen.findByTestId('gg-tile-PFAI')).outerHTML;
    const boardBefore = r1.container.querySelector('.gg-board')!.innerHTML;
    r1.unmount();                              // fetch is re-stubbed by mount(); the card-grid storage stub stays
    boardFor = () => bullFlag((_sym, t) => { t.gajjala.break_on = 'body_close'; t.gajjala.break_close = 2.04; });
    const r2 = await mount();
    const after = (await screen.findByTestId('gg-tile-PFAI')).outerHTML;
    expect(after).toBe(before);
    expect(r2.container.querySelector('.gg-board')!.innerHTML).toBe(boardBefore);
    const all = r2.container.textContent || '';
    expect(all).not.toContain('body_close');
    expect(all).not.toContain('break_on');
    expect(all).not.toContain('2.04');
  });

  it('NEGATIVE: the board code reads neither key', async () => {
    for (const rel of ['src/components/GajjalaBoard.tsx', 'src/lib/gajjala.ts']) {
      const src = code(await readSource(rel));
      expect(src, rel).not.toContain('break_on');
      expect(src, rel).not.toContain('break_close');
    }
  });
});
