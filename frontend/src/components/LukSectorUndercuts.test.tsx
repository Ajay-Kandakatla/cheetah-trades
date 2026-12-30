import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/luk_sector_undercuts_2026_12_30.json';
import { LukSectorUndercuts } from './LukSectorUndercuts';
import { publishCachedUser } from '../hooks/userCache';
import type { CurrentUser } from '../hooks/useUser';
import type { UcScope } from '../lib/lukSectorUndercuts';

/* 🥇 Luk · ⤵️ Undercut subtab (2026-12-30, undercut tab spec §3.7 / U3). SYNTHETIC names only. It draws the SERVED list and
 * works out nothing. NEGATIVES: 404 draws nothing; a failed read is never "no rows"; a missing number is never 0; one list's
 * answer never stands under the other's name; nobody but the owner sees ⤢. */
type Any = any;                                                  // eslint-disable-line @typescript-eslint/no-explicit-any
const clone = (x: unknown): Any => JSON.parse(JSON.stringify(x));
const OK = () => clone(FX.ok_long);
const WARM = () => clone(FX.warming);
const DOWN = () => clone(FX.unavailable);
const LAG = () => ({ ...OK(), scope: 'lagging', left_out: { label: 'Not in this list', lagging: [], link_text: 'Leading and Mediocre sectors', link_sub: 'undercut', other_text: null } });
const OFF = { state: 'off', title: 'Undercut by sector' };

type Answer = { body?: unknown; status?: number };
let f: ReturnType<typeof vi.fn>;
const serve = (answer: (url: string) => Answer | Promise<Answer>) => {
  f = vi.fn(async (url: string) => {
    const { body, status = 200 } = await answer(String(url));
    return { ok: status >= 200 && status < 300, status, json: async () => { if (body === undefined) throw new Error('not json'); return body; } };
  });
  vi.stubGlobal('fetch', f);
};
const urls = () => f.mock.calls.map((c) => String(c[0]).replace(/^.*(?=\/chart-maps\/)/, ''));
const settle = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const page = (scope: UcScope, q = '') => (
  <MemoryRouter initialEntries={[`/chart-maps?tab=luk&sub=${scope === 'long' ? 'undercut' : 'undercut_lagging'}${q}`]}><LukSectorUndercuts scope={scope} /></MemoryRouter>
);
const mount = async (scope: UcScope = 'long', q = '') => { const r = render(page(scope, q)); await settle(); return r; };
const show = async (body: unknown, scope: UcScope = 'long', q = '') => { serve(() => ({ body })); return mount(scope, q); };
const at = (id: string) => screen.getByTestId(id);
const cell = (sym: string, k: string) => at(`lsu-row-${sym}`).querySelector(`[data-cell="${k}"]`) as HTMLElement;
let hidden = false;

beforeEach(() => {
  vi.useFakeTimers();
  hidden = false;
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  publishCachedUser({ is_primary_admin: true } as unknown as CurrentUser);
});
afterEach(() => { cleanup(); act(() => publishCachedUser(null)); vi.useRealTimers(); vi.unstubAllGlobals(); delete (document as Any).hidden; });

describe('the top of the list', () => {
  it('one plain GET; the title says observation, unmeasured', async () => {
    await show(OK());
    expect(urls()).toEqual(['/chart-maps/sector-undercuts?scope=long']);
    expect((f.mock.calls[0][1] as Any)?.method).toBeUndefined();
    expect(at('lsu-title')).toHaveTextContent('Undercut · observation, unmeasured');
  });

  it('the left-out line is outside every fold, names each Lagging sector with its count and links to the research view', async () => {
    await show(OK());
    const left = at('lsu-left-out');
    expect(left).toHaveTextContent('Not in this list: Technology · 2 names · Industrials · 1 name');
    expect(left.closest('details')).toBeNull();
    expect(within(left).getByRole('link', { name: 'Lagging: research view' }).getAttribute('href')).toBe('/chart-maps?tab=luk&sub=undercut_lagging');
  });

  it('draws every served line above the groups, unfolded', async () => {
    await show({ ...OK(), stale_text: 'saved closes for 12-30 not in yet' });
    const want: [string, string][] = [['other', FX.ok_long.left_out.other_text], ['gate', FX.ok_long.gate_note], ['market', FX.ok_long.market_text],
      ['today', FX.ok_long.today_text], ['coverage', FX.ok_long.coverage_text], ['stale', 'saved closes for 12-30 not in yet'], ['head', FX.ok_long.head_text]];
    for (const [id, t] of want) {
      expect(at(`lsu-${id}`)).toHaveTextContent(t);
      expect(at(`lsu-${id}`).closest('details')).toBeNull();
    }
    const out = at('lsu-outside');
    expect(out).toHaveTextContent('MMMM Luk A+ 12-30 09:44 ET · not a Hot Sectors member');
    expect(within(out).getByRole('link', { name: /TTTT/ }).getAttribute('href')).toMatch(/^\/sepa\/TTTT\?/);
    expect(at('lsu-stale').className).toContain('lsu-warn');
  });

  it('a silent 1-minute part reads not computed yet', async () => {
    await show({ ...OK(), today_text: null });
    expect(at('lsu-today')).toHaveTextContent('1-minute undercut read: not computed yet');
    expect(at('lsu-more-AAAA')).toHaveTextContent('1-minute steps' + 'not computed yet');
  });

  it('a focus name that is not listed says why, with its own link', async () => {
    await show({ ...OK(), focus: { symbol: 'TTTT', text: 'TTTT: Technology is Lagging, so it is not in this list' } }, 'long', '&focus=TTTT');
    expect(urls()).toEqual(['/chart-maps/sector-undercuts?scope=long&focus=TTTT']);
    expect(at('lsu-focus')).toHaveTextContent('TTTT: Technology is Lagging, so it is not in this list');
    expect(at('lsu-focus').querySelector('a')).not.toBeNull();
  });
});

describe('the states', () => {
  it('six states, each with its own word; an empty group says 0 names', async () => {
    await show(OK());
    const chip = (k: string) => at(`lsu-group-${k}`).querySelector('.lsu-state')!;
    expect(['confirmed', 'forming', 'undercut', 'approaching', 'failed', 'stale'].map((k) => chip(k).textContent)).toEqual([
      'CONFIRMED · Luk A+', 'RECLAIM FORMING', 'UNDERCUT', 'APPROACHING', 'FAILED', 'STALE']);
    expect(at('lsu-group-undercut')).toHaveTextContent('not back above · 0 names');
    expect((at('lsu-group-confirmed') as HTMLDetailsElement).open).toBe(true);
    expect((at('lsu-group-failed') as HTMLDetailsElement).open).toBe(false);
  });

  it('a fold he opened stays open over a refresh', async () => {
    await show(OK());
    (at('lsu-group-failed') as HTMLDetailsElement).open = true;
    await settle(300_000);
    expect(f).toHaveBeenCalledTimes(2);
    expect((at('lsu-group-failed') as HTMLDetailsElement).open).toBe(true);
  });

  it('a Luk A+ is its own dated line with its own trigger and stop; the daily event stands apart under its heading', async () => {
    await show(OK());
    const ap = at('lsu-aplus-AAAA');
    expect(ap).toHaveTextContent('Luk A+ 12-30 09:41 ET at $41.95 · trigger $41.90, stop $41.35');
    expect(ap).toHaveTextContent('price was still under it');
    expect(ap).toHaveTextContent('On daily closes:');
    expect(ap).not.toHaveTextContent('$41.42');
    expect(cell('AAAA', 'level')).toHaveTextContent('Daily 21 EMA $41.42');
    expect(at('lsu-group-confirmed')).toHaveTextContent('It does not mean the level was reclaimed.');
  });

  it('NEGATIVE: an A+ with no daily event says why and invents no level', async () => {
    await show(OK());
    expect(cell('EEEE', 'why')).toHaveTextContent('no undercut of a level on daily closes in the last 5 sessions');
    for (const k of ['level', 'undercut', 'reclaim']) expect(cell('EEEE', k)).toBeNull();
  });

  it('a stopped A+ keeps its line and its outcome, once', async () => {
    const b = OK();
    b.groups[5].rows[0].aplus = [{ ...b.groups[0].rows[0].aplus[0], outcome_text: "stopped out, by Luk's own read" }];
    await show(b);
    expect(at('lsu-aplus-CCCC').textContent!.match(/stopped out/g)).toHaveLength(1);
    expect(at('lsu-row-CCCC').dataset.state).toBe('failed');
    expect(cell('CCCC', 'reclaim')).toHaveTextContent('12-29: the low was traded again');
  });

  it('approaching and undercut rows say what has not happened yet', async () => {
    const b = OK();
    const r = { ...b.groups[1].rows[0], undercut_text: null, reclaim_text: null, failed_before_text: null, inval_text: 'no invalidation level: not undercut yet' };
    b.groups[4].rows = [{ ...r, symbol: 'GGGG' }];
    b.groups[3].rows = [{ ...r, symbol: 'HHHH', undercut_text: '12-29, low $86.02' }];
    await show(b);
    expect(cell('GGGG', 'undercut')).toHaveTextContent('not undercut yet');
    expect(cell('HHHH', 'reclaim')).toHaveTextContent('not back above');
    expect(cell('GGGG', 'risk')).toHaveTextContent('no invalidation level: not undercut yet');
  });
});

describe('a row', () => {
  it('level and its date, undercut low, back above, stored price with its own time, invalidation, risk', async () => {
    await show(OK());
    const row = at('lsu-row-BBBB');
    for (const t of ['Consumer Cyclical · Mediocre', 'Weekly 9 EMA $88.10', 'from the week ended 12-24', '+0.6% · 0.1 daily ranges', '12-28, low $86.02',
      '12-29, closed $88.63', 'an earlier reclaim failed 12-28', "09:50 ET, Luk's 5-minute close", '21 min old', 'under this level at 09:50',
      'invalidation level $86.02', '1.8% away']) expect(row).toHaveTextContent(t);
    expect(cell('BBBB', 'last').querySelector('.lsu-late')).toHaveTextContent('21 min old');
    expect(cell('BBBB', 'trend').querySelector('[data-chip="ema"]')).toHaveTextContent('9 EMA falling: a warning, not a veto');
    expect(at('lsu-group-forming').contains(row)).toBe(true);                               // a warning removes nobody
  });

  it('More: rank, tiers, order and slopes, spread, volume, other levels, room and risk', async () => {
    await show(OK());
    const more = at('lsu-more-AAAA') as HTMLDetailsElement;
    expect(more.open).toBe(false);
    for (const t of ['5d 10 · 10d 9 (ETF) · 21d 7 of 11', 'Biotechnology: cold, 5d', '9 > 21 > 50 · 9 rising, 21 rising, 50 rising', '3.1%, narrowing from 4.4%',
      '1.6× on 12-29', "Next session's prior-day low $40.87", 'room ÷ risk 1.9', 'past his 3% line', '+12.3 pts over QQQ in 21 sessions']) expect(more).toHaveTextContent(t);
  });

  it('NEGATIVE: what is missing is said, never 0; R and risk are drawn only where served', async () => {
    const b = OK();
    b.groups[1].rows = [{ symbol: 'ZZZZ' }];
    b.sectors = [];
    await show(b);
    for (const k of ['level', 'undercut', 'reclaim', 'last', 'rs', 'trend', 'room', 'risk']) expect(cell('ZZZZ', k), k).toHaveTextContent('not known');
    expect(at('lsu-row-ZZZZ')).toHaveTextContent('sector not known · tier not known');
    expect(at('lsu-more-ZZZZ')).toHaveTextContent('Sector rank' + 'not stored');
    expect(at('lsu-more-ZZZZ')).not.toHaveTextContent('Room and risk');
    expect(at('lsu-row-ZZZZ').textContent).not.toMatch(/\b0(\.0)?\b|\$0|null|undefined|NaN/);
  });
  it('NEGATIVE: one missing return length reads not known beside the ones that are there', async () => {
    await show(OK());
    expect(cell('BBBB', 'rs')).toHaveTextContent('5d −0.4' + '10d not known' + '21d +4.0');
    expect(cell('EEEE', 'room')).toHaveTextContent('no stored bands for this name');
  });

  it('research stands on failed rows only, in its own box, and moves nothing', async () => {
    await show(OK());
    expect(at('lsu-research-CCCC')).toHaveTextContent('Separate research, not a stop and not an average');
    expect(at('lsu-research-CCCC')).toHaveTextContent('Order block $17.80 to $18.35');
    expect(at('lsu-research-FFFF')).toHaveTextContent('no order block still intact under the price');
    expect(cell('CCCC', 'risk')).toHaveTextContent('invalidation level $19.70 was traded on 12-29');
    expect(document.querySelectorAll('.lsu-research')).toHaveLength(2);
  });

  it('every name row, the stale one too, opens its SEPA page and the shared chart', async () => {
    await show(OK());
    const rows = [...document.querySelectorAll('li[data-testid^="lsu-row-"]')];
    expect(rows).toHaveLength(6);
    for (const li of rows) {
      const sym = li.getAttribute('data-testid')!.slice('lsu-row-'.length);
      expect(li.querySelector(`[data-testid="lsu-link-${sym}"]`)!.getAttribute('href')).toMatch(new RegExp(`^/sepa/${sym}\\?`));
      expect(li.querySelector(`[data-testid="expand-btn-${sym}"]`), sym).not.toBeNull();
    }
    expect(at('lsu-row-DDDD')).toHaveTextContent('last completed bar is older than the expected session');
  });
  it('NEGATIVE: nobody but the owner gets ⤢', async () => {
    publishCachedUser(null);
    await show(OK());
    expect(document.querySelector('.expand-btn')).toBeNull();
  });
  it('the focus name is marked', async () => {
    await show(OK(), 'long', '&focus=BBBB');
    expect([...document.querySelectorAll('[data-focus]')].map((e) => e.getAttribute('data-testid'))).toEqual(['lsu-row-BBBB']);
  });
});

describe('the order', () => {
  it('starts as listed with the served reason; his pick re-orders inside the tier, says why, and asks nothing', async () => {
    const b = OK();
    const r = b.groups[0].rows[0];
    b.groups[0].rows = [{ ...r, symbol: 'LOWW', rs: [{ n: 21, vs_qqq: 1, vs_sector: 0 }] }, { ...r, symbol: 'HIGH', rs: [{ n: 21, vs_qqq: 8, vs_sector: 0 }] },
      { ...r, symbol: 'MIDD', sector_tier_text: 'Mediocre', rs: [{ n: 21, vs_qqq: 90, vs_sector: 0 }] }];
    await show(b);
    const order = () => [...at('lsu-group-confirmed').querySelectorAll('li')].map((l) => l.getAttribute('data-testid')!.slice(8)).join(' ');
    expect(at('lsu-sort')).toHaveTextContent(FX.ok_long.sort_text);
    expect(order()).toBe('LOWW HIGH MIDD');
    fireEvent.click(at('lsu-order-21'));
    expect(order()).toBe('HIGH LOWW MIDD');
    expect(at('lsu-order-21').getAttribute('aria-pressed')).toBe('true');
    expect(at('lsu-sort')).toHaveTextContent('Your order: sector tier first, then points over QQQ in 21 sessions');
    fireEvent.click(at('lsu-order-served'));
    expect(order()).toBe('LOWW HIGH MIDD');
    expect(f).toHaveBeenCalledTimes(1);
  });
  it('a cut group offers the rest: one request with full=1', async () => {
    const b = OK();
    b.groups[0].more_n = 40;
    serve(() => ({ body: b }));
    await mount();
    fireEvent.click(at('lsu-all-confirmed'));
    await settle();
    expect(urls()[1]).toBe('/chart-maps/sector-undercuts?scope=long&full=1');
  });
});

describe('the research view', () => {
  it('has its own title, still says unmeasured, links back and to the shorts sub', async () => {
    await show(LAG(), 'lagging');
    expect(urls()).toEqual(['/chart-maps/sector-undercuts?scope=lagging']);
    expect(at('lsu-title')).toHaveTextContent('Lagging sectors · research, not the long list');
    expect(at('luk-sector-undercuts')).toHaveTextContent('observation, unmeasured');
    cleanup();
    await show({ ...LAG(), title: 'Lagging sectors · research, not the long list · unmeasured' }, 'lagging');
    expect(at('lsu-title')).toHaveTextContent('not the long list · unmeasured');                // the server's own title, once
    expect(screen.queryByTestId('lsu-served-title')).toBeNull();
    expect(within(at('lsu-lagging-note')).getByRole('link').getAttribute('href')).toBe('/chart-maps?tab=luk&sub=shorts');
    expect(within(at('lsu-left-out')).getByRole('link').getAttribute('href')).toBe('/chart-maps?tab=luk&sub=undercut');
    expect(within(at('lsu-switch')).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/chart-maps?tab=luk&sub=undercut']);
  });
  it('NEGATIVE: the other list\'s answer is never drawn under this title; a switch starts clean', async () => {
    await show(OK(), 'lagging');
    expect(at('lsu-error')).toBeInTheDocument();
    expect(screen.queryByTestId('lsu-row-AAAA')).toBeNull();
    cleanup();
    serve((u) => (u.includes('lagging') ? new Promise<Answer>(() => {}) : { body: OK() }));
    const r = await mount();
    expect(at('lsu-row-AAAA')).toBeInTheDocument();
    r.rerender(page('lagging'));
    await settle();
    expect(screen.queryByTestId('lsu-row-AAAA')).toBeNull();
    expect(at('lsu-loading')).toBeInTheDocument();
  });
});

describe('off, warming, unavailable, failed, absent', () => {
  it('each is its own line', async () => {
    serve(() => new Promise<Answer>(() => {}));
    await mount();
    expect(at('lsu-loading')).toHaveTextContent('Reading');
    cleanup();
    await show(OFF);
    expect(at('lsu-off').textContent).toBe('Undercut by sector: off');
    expect(screen.queryByTestId('luk-sector-undercuts')).toBeNull();
    cleanup();
    await show(DOWN());
    expect(at('lsu-fault')).toHaveTextContent('The saved bars could not be read.');
    expect(at('lsu-fault').className).toContain('lsu-warn');
    expect(screen.queryByTestId('lsu-today')).toBeNull();
    cleanup();
    serve(() => ({ status: 502 }));
    await mount();
    expect(at('lsu-error')).toHaveTextContent('could not be read');
    cleanup();
    serve(() => ({ status: 404, body: { detail: 'Not Found' } }));
    const { container } = await mount();
    expect(container.innerHTML).toBe('');
  });

  it('warming asks again on its served seconds and then shows the list', async () => {
    let n = 0;
    serve(() => ({ body: ++n === 1 ? WARM() : OK() }));
    await mount();
    expect(at('lsu-head')).toHaveTextContent('Reading the saved closes, about half a minute.');
    await settle(29_999);
    expect(f).toHaveBeenCalledTimes(1);
    await settle(1);
    expect(at('lsu-row-AAAA')).toBeInTheDocument();
  });

  it('a failed or unreadable refresh keeps the rows, says so in amber, and recovers', async () => {
    let bad: Answer | null = null;
    serve(() => bad ?? { body: OK() });
    await mount();
    for (const b of [{ status: 500 }, { body: undefined }, { body: [] }] as Answer[]) {
      bad = b;
      await settle(300_000);
      expect(at('lsu-error')).toHaveTextContent('last good read');
      expect(at('lsu-row-AAAA')).toBeInTheDocument();
      bad = null;
      await settle(300_000);
      expect(screen.queryByTestId('lsu-error')).toBeNull();
    }
  });
});

describe('the refresh', () => {
  it('waits while the tab is hidden, and stops on unmount', async () => {
    serve(() => ({ body: OK() }));
    const { unmount } = await mount();
    hidden = true;
    await settle(1_200_000);
    expect(f).toHaveBeenCalledTimes(1);
    hidden = false;
    await settle(300_000);
    expect(f).toHaveBeenCalledTimes(2);
    unmount();
    await settle(1_200_000);
    expect(f).toHaveBeenCalledTimes(2);
  });
  it('NEGATIVE: no served seconds, no timer', async () => {
    await show({ ...OK(), refresh_sec: null });
    await settle(3_600_000);
    expect(f).toHaveBeenCalledTimes(1);
  });
  it('NEGATIVE: a late answer never replaces a newer one', async () => {
    const waiting: ((a: Answer) => void)[] = [];
    let n = 0;
    const cut = OK();
    cut.groups[0].more_n = 5;
    serve(() => (++n === 1 ? { body: cut } : new Promise<Answer>((ok) => { waiting.push(ok); })));
    await mount();
    await settle(300_000);                                                 // the refresh is out
    fireEvent.click(at('lsu-all-confirmed'));                              // and he asks for all
    await settle();
    waiting[1]({ body: { ...OK(), head_text: 'all of them' } });
    await settle();
    waiting[0]({ body: { ...OK(), head_text: 'the old one' } });
    await settle();
    expect(at('lsu-head')).toHaveTextContent('all of them');
  });
});

describe('source guards', () => {
  const FS = 'node:fs';
  let read: (rel: string) => string;
  beforeAll(async () => { const fs = await import(/* @vite-ignore */ FS); read = (rel) => fs.readFileSync(rel, 'utf8'); });
  const code = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/ .*$/gm, '');

  it('reads only: one plain GET, no stream, no saved state, no list or order control', () => {
    const ui = code(read('src/components/LukSectorUndercuts.tsx')), lib = code(read('src/lib/lukSectorUndercuts.ts'));
    expect(ui.match(/\bfetch\(/g)).toHaveLength(1);
    expect(lib).not.toMatch(/\bfetch\(/);
    for (const s of [ui, lib]) {
      expect(s).not.toMatch(/method:|EventSource|WebSocket|setInterval|localStorage|WatchlistButton|GgWatchButton|aria-current/);
      expect(s).not.toMatch(/\b(buy|sell|entry|target|signal|edge)\b/i);
    }
    for (const p of ['src/components/LukSectorUndercuts.tsx', 'src/lib/lukSectorUndercuts.ts', 'src/styles/lukSectorUndercuts.css']) expect(read(p)).not.toMatch(/bounce/i);
  });
  it('no green; amber only through the warn colour; six state looks; no text under 12px; 40px taps on a phone', () => {
    const css = code(read('src/styles/lukSectorUndercuts.css'));
    expect(css).not.toMatch(/--positive|--negative|green|#[0-9a-f]{3,8}\b|rgba?\(/i);
    expect(read('src/components/LukSectorUndercuts.tsx')).not.toMatch(/--positive|green|style=\{/i);
    for (const s of ['confirmed', 'forming', 'undercut', 'approaching', 'failed', 'stale']) expect(css).toContain(`.lsu-state[data-state="${s}"] {`);
    for (const m of css.matchAll(/([^{}]+)\{([^}]*var\(--warn\)[^}]*)\}/g)) expect(m[1]).toMatch(/undercut|stale|lsu-warn|lsu-late/);
    const sizes = [...css.matchAll(/font-size: ([\d.]+)(px|rem|em)/g)];
    expect(sizes.length).toBeGreaterThan(5);
    for (const [, n, unit] of sizes) { expect(unit).toBe('px'); expect(Number(n)).toBeGreaterThanOrEqual(12); }
    const phone = css.slice(css.indexOf('@media (max-width: 640px)'));
    expect(phone).toMatch(/\.lsu summary \{ min-height: 40px/);
    expect(phone).toMatch(/\.lsu-btn \{ min-height: 40px/);
  });
});

describe('gated snapshots for the real-browser probe (scripts/luk-sector-undercuts-layout-probe.mjs)', () => {
  it('writes each state with everything open when LUK_SECTOR_UC_SNAPSHOT is set', async () => {
    const out = (globalThis as Any).process?.env?.LUK_SECTOR_UC_SNAPSHOT;
    if (!out) return;
    const wide = OK();
    const long = { ...wide.groups[0].rows[0], symbol: 'GOOGL', sector: 'Communication Services', fail_text: 'today, by Luk\'s 5-minute close 10:05 ET: $123,456.78, at or under the undercut low',
      chips: ['1-minute read stopped 10:41', 'Luk: forming'], failed_before_text: 'an earlier reclaim failed 12-28', trend: wide.groups[5].rows[0].trend,
      level: { ...wide.groups[0].rows[0].level, label: 'Prior-week low', text: '$123,456.78' }, last: { ...wide.groups[1].rows[0].last, text: '$123,456.78' },
      rs: [5, 10, 21].map((n) => ({ n, vs_qqq: -123.4, vs_sector: null })), research: wide.groups[5].rows[0].research };
    for (const g of wide.groups) if (g.key !== 'stale') { g.rows = [...g.rows, { ...long, symbol: 'GOOGL' }, { ...long, symbol: 'BRK.B', aplus: [], level: null, level_why: null }]; g.more_n = 240; g.n = 264; }
    wide.stale_text = 'saved closes for 12-30 not in yet: this is the list of 12-29';
    wide.focus = { symbol: 'TTTT', text: 'TTTT: Technology is Lagging, so it is not in this list' };
    const cases: Record<string, [Answer, UcScope]> = {
      ok: [{ body: OK() }, 'long'], wide: [{ body: wide }, 'long'], lagging: [{ body: LAG() }, 'lagging'], warming: [{ body: WARM() }, 'long'],
      unavailable: [{ body: DOWN() }, 'long'], off: [{ body: OFF }, 'long'], failed: [{ status: 500 }, 'long'],
    };
    const snap: Record<string, string> = {};
    for (const [name, [a, scope]] of Object.entries(cases)) {
      serve(() => a);
      const r = await mount(scope);
      for (const d of document.querySelectorAll('details')) d.setAttribute('open', '');
      snap[name] = r.container.innerHTML;
      cleanup();
    }
    const fs = await import(/* @vite-ignore */ 'node:' + 'fs');
    fs.writeFileSync(out, JSON.stringify(snap));
    expect(Object.keys(snap)).toHaveLength(7);
  });
});
