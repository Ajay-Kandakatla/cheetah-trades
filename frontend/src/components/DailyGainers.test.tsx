/* Daily Gainers · previous session: the section and its list (2026-12-29). Ajay (relayed): "Do this everyday please ... remove
 * them the next day." The frozen payload is the backend here; the charts have their own file. Names and prices are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import fixture from '../test/fixtures/daily_gainers.json';
import watch from '../test/fixtures/common_watch.json';

const seen = vi.hoisted(() => ({ charts: [] as string[], gone: [] as string[] }));
vi.mock('./DailyGainersChart', async () => {
  const { useEffect } = await import('react');
  return { DailyGainersChart: ({ symbol }: { symbol: string }) => {
    useEffect(() => { seen.charts.push(symbol); return () => { seen.gone.push(symbol); }; }, [symbol]);
    return <div data-testid={`chart-${symbol}`} />;
  } };
});
vi.mock('./CommonWatchChart', () => ({ CommonWatchChart: () => <div /> }));
import { DailyGainers } from './DailyGainers';
import { CommonWatchBoard } from './CommonWatchBoard';
import { parseCommonWatch } from '../lib/commonWatch';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const list = (edit: (r: Any) => void = () => {}): Any => { const r = JSON.parse(JSON.stringify(fixture.list)); edit(r); return r; };
/** The other states, as the backend serves them: nothing of its own; the old list only under `last_good`. */
const away = (state: string, status_text: string, keep = false) => list((r) => {
  const old = { session: r.session, coverage: r.coverage, finality: r.finality, rows: r.rows, groups: r.groups };
  Object.assign(r, { state, status_text, expected_session: '2026-12-30', session: null, prev_session: null, coverage: null, finality: null, source: null,
    counts: null, empty_text: null, rows: [], groups: [], last_good: keep ? old : null });
});
const PENDING = away('pending', 'The 12-30 list is not built yet. Due before 04:00 ET 12-31. The nightly build is off.', true);
const STALE = away('stale', 'The 12-30 list is missing. The nightly build is off.', true);

const T0 = Date.parse('2026-12-30T10:00:00-05:00');
const UNTIL = 6 * 3600_000 + 30_000;
let answer: (init?: RequestInit) => Promise<unknown>;
let asked: { url: string; init?: RequestInit }[];
let at: string;
const ok = (body: unknown) => async () => ({ ok: true, json: async () => body });
function Where() { const l = useLocation(); at = l.pathname + l.search; return null; }
async function flush(ms = 0) { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); }
const id = (t: string) => screen.getByTestId(t);
const head = () => within(id('dg-section')).getAllByRole('button')[0];
const tap = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };
const fold = (t: string) => tap(within(id(t)).getAllByRole('button')[0]);
async function mount(open = true) {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><Where /><DailyGainers /></MemoryRouter>);
  await flush();
  if (open) await tap(head());
  return r;
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  seen.charts = []; seen.gone = []; asked = [];
  answer = ok(list());
  vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => { asked.push({ url: String(url).replace(/^https?:\/\/[^/]+/, ''), init }); return answer(init); }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('closed, open, and the next day', () => {
  it('closed on mount and nothing is asked, however long it stays closed', async () => {
    await mount(false);
    expect(head().textContent).toBe('▸ Daily Gainers · previous session');
    expect(head().getAttribute('aria-expanded')).toBe('false');
    expect(document.getElementById(head().getAttribute('aria-controls')!)!.hidden).toBe(true);
    await flush(UNTIL * 4);
    expect(asked).toEqual([]);
  });
  it('open, close, open: the list is read each time it opens', async () => {
    await mount();
    expect(asked.map((a) => a.url)).toEqual(['/chart-maps/daily-gainers']);
    expect(asked[0].init).toMatchObject({ credentials: 'include', cache: 'no-store' });
    await tap(head());
    expect(screen.queryByTestId('dg-body')).toBeNull();
    await tap(head());
    expect(asked).toHaveLength(2);
  });
  it('the session stops being current: one more read, and the old rows leave the list for their fold', async () => {
    await mount();
    answer = ok(PENDING);
    await flush(UNTIL - 1);
    expect(asked).toHaveLength(1);
    expect(id('dg-row-AAAA')).toBeTruthy();
    await flush(1);
    expect(asked).toHaveLength(2);
    expect(screen.queryByTestId('dg-row-AAAA')).toBeNull();
    expect(id('dg-status').textContent).toContain('The 12-30 list is not built yet.');
  });
  it('N: an answer that keeps the same end is asked once more, not in a loop', async () => {
    await mount();
    await flush(UNTIL + 60_000);
    expect(asked).toHaveLength(2);
    await flush(UNTIL * 3);
    expect(asked).toHaveLength(2);
  });
  it('N: closed before the session ends, nothing more is asked', async () => {
    await mount();
    await tap(head());
    await flush(UNTIL * 2);
    expect(asked).toHaveLength(1);
  });
  it('the rows on screen stay until the new answer lands, and through a failed one, which says so', async () => {
    await mount();
    let land: (v: unknown) => void = () => {};
    answer = () => new Promise((res) => { land = res; });
    await flush(UNTIL);
    expect(asked).toHaveLength(2);
    expect(id('dg-row-AAAA')).toBeTruthy();
    expect(screen.queryByText('Loading…')).toBeNull();
    await act(async () => { land({ ok: false, status: 502 }); await vi.advanceTimersByTimeAsync(0); });
    expect(id('dg-row-AAAA')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('Could not load the list.');
    answer = ok(PENDING);
    await tap(screen.getByRole('button', { name: 'Try again' }));
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryByTestId('dg-row-AAAA')).toBeNull();
  });
  it('closing or leaving drops the request in flight', async () => {
    answer = () => new Promise(() => {});
    const r = await mount();
    expect(screen.getByRole('status').textContent).toBe('Loading…');
    expect(asked[0].init!.signal!.aborted).toBe(false);
    await tap(head());
    expect(asked[0].init!.signal!.aborted).toBe(true);
    await tap(head());
    r.unmount();
    expect(asked[1].init!.signal!.aborted).toBe(true);
  });
});

describe('the ready list', () => {
  it('session, coverage, close stamps and the build time, each with its date', async () => {
    await mount();
    const body = id('dg-body').textContent!;
    expect(body).toContain('Session 12-29');
    expect(id('dg-coverage').textContent).toBe(fixture.list.coverage.text);
    expect(id('dg-coverage').className).toBe('cw-warn');
    expect(id('dg-finality').textContent).toBe('Closes stored 12-29 16:30 to 16:32 ET. Volume can still change.');
    expect(body).toContain('Last built 12-29 20:16 ET');
    expect(screen.queryByTestId('dg-status')).toBeNull();
    expect(screen.queryByTestId('dg-last-good')).toBeNull();
  });
  it('N: complete coverage carries no warning', async () => {
    answer = ok(list((r) => { r.coverage = { state: 'complete', text: '4,092 stored names, all with a confirmed 12-29 close. Not the whole market.' }; }));
    await mount();
    expect(id('dg-coverage').className).toBe('');
  });
  it('a row: rank, ticker, move, close, dollars, chips, the block with its mark, the profile numbers', async () => {
    await mount();
    const a = id('dg-row-AAAA');
    for (const w of ['1', 'AAAA', '▲ +50.0%', '$6.00', '$12.0M', 'POC 4.42 · VAL 3.48 · VAH 4.71 · daily bars, 25 sessions to 12-29']) expect(a.textContent).toContain(w);
    const z = id('dg-zone-AAAA');
    expect(z.textContent).toBe(`✓ ${fixture.list.rows[0].zone_line.text}`);
    expect([z.dataset.status, z.title]).toEqual(['intact', fixture.list.rows[0].zone_line.text]);
    const chip = (t: string) => within(a).getByText(t);
    expect(chip('Split not checked').className).toContain('cw-warn');
    expect(chip('Split not checked').title).toBe('Last split check on file: 12-24');
    expect(chip('Reverse split 1-for-10 on 11-19').className).toBe('dg-chip');
    expect(id('dg-zone-BBBB').textContent).toBe('No order block in 22 daily bars to 12-29');
    expect(within(id('dg-row-BBBB')).getByText('Leveraged: 2x long AAAA').className).toContain('cw-warn');
  });
  it.each([['broken', '✕'], ['unknown', '?']])('a %s block wears %s beside the served words', async (status, mark) => {
    answer = ok(list((r) => { r.rows[0].zone_line = { status, text: 'served words at the 12-29 close' }; }));
    await mount();
    expect(id('dg-zone-AAAA').textContent).toBe(`${mark} served words at the 12-29 close`);
    expect(id('dg-zone-AAAA').querySelector('[aria-hidden]')!.textContent!.trim()).toBe(mark);
  });
  it('N: a missing number is left out, never 0, NaN or a dash', async () => {
    answer = ok(list((r) => { Object.assign(r.rows[0], { chg_pct: null, close: null, dollar_vol: null, profile_line: null, zone_line: null, chips: [] }); r.rows.push(null, { symbol: 'JUNK' }); }));
    await mount();
    expect(id('dg-row-AAAA').textContent).toBe('1AAAACharts');
    expect(screen.queryByText('JUNK')).toBeNull();
  });
  it('N: nothing passed: the served words, no row', async () => {
    answer = ok(list((r) => { r.rows = []; r.empty_text = 'No stored name with a confirmed 12-29 close passed the filters.'; }));
    await mount();
    expect(id('dg-empty').textContent).toBe('No stored name with a confirmed 12-29 close passed the filters.');
    expect(document.querySelector('.dg-row')).toBeNull();
  });
});

describe('the names that could not be ranked', () => {
  it('a closed fold each, with its true total, its reason and how many are shown', async () => {
    await mount();
    const g = id('dg-group-not_final');
    expect(g.textContent).toBe('▸ Not confirmed final (3)');
    await fold('dg-group-not_final');
    expect(g.textContent).toContain('not ranked');
    expect(id('dg-held-CCCC').textContent).toBe('CCCC$1.75▲ +48.3%Stored at 13:00 ET, before the closeExchange not on file');
    expect(g.textContent).toContain('1 of 3 shown.');
    expect(g.textContent).toContain('Only names that would have made the list are shown.');
    await fold('dg-group-split_held');
    expect(id('dg-group-split_held').textContent).not.toMatch(/ shown/);
  });
  it('N: no rank and no Charts button; "No session bar" prints no % and no price', async () => {
    await mount();
    for (const k of ['not_final', 'split_held', 'no_session_bar']) await fold(`dg-group-${k}`);
    for (const s of ['CCCC', 'DDDD', 'EEEE', 'FFFF']) {
      expect(within(id(`dg-held-${s}`)).queryByRole('button')).toBeNull();
      expect(id(`dg-held-${s}`).querySelector('.dg-rank')).toBeNull();
    }
    for (const s of ['EEEE', 'FFFF']) expect(id(`dg-held-${s}`).textContent).not.toMatch(/%|\$|▲/);
  });
  it('N: a group with nobody in it has no fold', async () => {
    answer = ok(list((r) => { r.groups[1] = { ...r.groups[1], total: 0, rows: [] }; }));
    await mount();
    expect(screen.queryByTestId('dg-group-split_held')).toBeNull();
    expect(id('dg-group-not_final')).toBeTruthy();
  });
});

describe('every other state', () => {
  it.each([['pending', PENDING], ['stale', STALE]])('%s: the old list only inside its closed fold, marked not current', async (_n, body) => {
    answer = ok(body);
    await mount();
    expect(id('dg-status').textContent).toBe(body.status_text);
    expect(id('dg-status').className).toBe('cw-warn');
    expect(screen.queryByTestId('dg-row-AAAA')).toBeNull();
    expect(id('dg-body').textContent).not.toContain('Session 12-29');
    expect(within(id('dg-last-good')).getByRole('button').textContent).toBe('▸ Last good list: 12-29 (not current)');
    await fold('dg-last-good');
    const old = within(id('dg-last-good'));
    expect(old.getByTestId('dg-row-AAAA')).toBeTruthy();
    expect(old.getByTestId('dg-coverage').textContent).toContain('Thin coverage');
    expect(old.getByTestId('dg-group-not_final')).toBeTruthy();
    expect(screen.getAllByTestId('dg-row-AAAA')).toHaveLength(1);
  });
  it.each([['never', 'No list stored yet.'], ['off', 'Switched off.'], ['owner_only', 'Owner only.'], ['error', 'The list could not be read.']])('%s: its own words, no row, no fold of old rows', async (state, text) => {
    answer = ok(away(state, text));
    await mount();
    expect(id('dg-status').textContent).toBe(text);
    expect(document.querySelector('.dg-row')).toBeNull();
    expect(screen.queryByTestId('dg-last-good')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });
  it.each<[string, () => Promise<unknown>]>([
    ['HTTP 500', async () => ({ ok: false, status: 500, json: async () => list() })],
    ['not JSON', async () => ({ ok: true, json: async () => { throw new Error('html'); } })],
    ['a bad shape', ok({ rows: [] })], ['no network', async () => { throw new TypeError('down'); }],
  ])('N: %s: says it could not load, and Try again reads it', async (_n, a) => {
    answer = a;
    await mount();
    expect(screen.getByRole('alert').textContent).toBe('Could not load the list. Try again');
    expect(document.querySelector('.dg-row')).toBeNull();
    answer = ok(list());
    await tap(screen.getByRole('button', { name: 'Try again' }));
    expect(id('dg-row-AAAA')).toBeTruthy();
    expect(asked).toHaveLength(2);
  });
  it('N: no answer at all is a failure after the page\'s own time limit, not an endless wait', async () => {
    answer = (init) => new Promise((_r, rej) => { init!.signal!.addEventListener('abort', () => rej(new Error('aborted'))); });
    await mount();
    await flush(30_000);
    expect(screen.getByRole('alert').textContent).toContain('Could not load the list.');
    expect(screen.queryByText('Loading…')).toBeNull();
  });
});

describe('the controls', () => {
  it('Charts opens and closes one row\'s charts, by name', async () => {
    await mount();
    const b = screen.getByRole('button', { name: 'AAAA Charts' });
    const panel = document.getElementById(b.getAttribute('aria-controls')!)!;
    expect([b.getAttribute('aria-expanded'), panel.hidden, seen.charts]).toEqual(['false', true, []]);
    await tap(b);
    expect([b.getAttribute('aria-expanded'), panel.hidden, seen.charts]).toEqual(['true', false, ['AAAA']]);
    expect(within(panel).getByTestId('chart-AAAA')).toBeTruthy();
    await tap(b);
    expect([screen.queryByTestId('chart-AAAA'), seen.gone]).toEqual([null, ['AAAA']]);
  });
  it('the ticker opens its SEPA page with the way back, and does not open the row', async () => {
    await mount();
    const a = within(id('dg-row-AAAA')).getByRole('link', { name: /on the SEPA page$/ });
    expect(a.textContent).toBe('AAAA');
    expect(a.getAttribute('href')).toBe(`/sepa/AAAA?${new URLSearchParams({ from: 'chart-maps', from_q: 'tab=gajjala_watch' })}`);
    a.focus();
    expect(document.activeElement).toBe(a);
    fireEvent.click(a);
    expect(at).toContain('/sepa/AAAA');
    expect(seen.charts).toEqual([]);
  });
  it('N: every fold open: no add, remove, star, trade or alert control, no write, no claim', async () => {
    answer = ok(STALE);
    const { container } = await mount();
    await fold('dg-last-good');
    for (const k of ['not_final', 'split_held', 'no_session_bar']) await fold(`dg-group-${k}`);
    await fold('dg-how');
    expect(container.querySelectorAll('button[aria-expanded="false"]')).toHaveLength(2);       // the two Charts buttons
    for (const b of Array.from(container.querySelectorAll('button'))) expect(`${b.textContent} ${b.getAttribute('aria-label') ?? ''}`).not.toMatch(/➕|✕|⬆|★|☆|buy|sell|order|alert/i);
    expect(container.querySelector('form, input')).toBeNull();
    expect(container.textContent).not.toMatch(/bounc|resting|institution|x ATR|@/i);
    expect(asked.every((a) => !a.init?.method)).toBe(true);
  });
  it('the notes and the method are in one closed fold', async () => {
    await mount();
    expect(id('dg-how').textContent).toBe('▸ How this list works');
    await fold('dg-how');
    expect(Array.from(id('dg-how').querySelectorAll('p')).map((p) => p.textContent)).toEqual([...fixture.list.notes, fixture.list.method_text]);
  });
});

describe('on the Watch List', () => {
  it('closed, once, after the last strategy, in every subview, and it asks for nothing', async () => {
    const data = parseCommonWatch(JSON.parse(JSON.stringify(watch.on)))!;
    render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><CommonWatchBoard data={data} failed={false} focus={null} /></MemoryRouter>);
    await flush();
    for (const b of data.blocks) {
      await tap(id(`cw-tab-${b.key}`));
      const block = id(`cw-block-${b.key}`);
      expect(screen.getAllByTestId('dg-section')).toHaveLength(1);
      expect(block.lastElementChild!.contains(id('dg-section'))).toBe(true);
      expect(head().getAttribute('aria-expanded')).toBe('false');
    }
    expect(asked.filter((a) => a.url.includes('daily-gainers'))).toEqual([]);
  });
});
