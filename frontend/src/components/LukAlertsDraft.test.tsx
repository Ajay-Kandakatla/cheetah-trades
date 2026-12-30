import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/setup_watch_2026_12_30.json';
import { LukAlertsDraft } from './LukAlertsDraft';
import { SETUP_WATCH_PATH, SW_FAULT_TEXT, SW_GROUPS } from '../lib/setupWatch';

/* 🥇 Luk alerts (draft), 2026-12-30. SYNTHETIC rows only. NEGATIVES: a 404, hidden or junk answer draws nothing; a potential
 * never carries the A+ chip; a confirmed row served among the forming ones is not drawn; nothing polls while closed or hidden. */
type Any = any;                                                  // eslint-disable-line @typescript-eslint/no-explicit-any
const copy = (): Any => JSON.parse(JSON.stringify(fixture));
const ROWS: Any[] = (fixture.groups as Any[]).flatMap((g) => g.rows);
const res = (body: unknown, status = 200) => ({ ok: status < 300, status, json: async () => body });
const serve = (...answers: unknown[]) => {
  let i = 0;
  const f = vi.fn(async (_url?: unknown, _init?: RequestInit) => {
    const a = answers[Math.min(i++, answers.length - 1)];
    if (a instanceof Error) throw a;
    return a as Any;
  });
  vi.stubGlobal('fetch', f);
  return f;
};
const mount = () => render(<MemoryRouter initialEntries={['/chart-maps?tab=luk']}><LukAlertsDraft /></MemoryRouter>);
const flush = () => act(async () => { for (let i = 0; i < 6; i += 1) await Promise.resolve(); });
const details = () => screen.getByTestId('luk-alerts-draft').querySelector('details') as HTMLDetailsElement;
const toggle = (open: boolean) => { const d = details(); d.open = open; fireEvent(d, new Event('toggle')); };
const opened = async (body: unknown = copy()) => { serve(res(body)); const r = mount(); await flush(); toggle(true); return r; };
const id = (sym: string, setup = 'opening_range_high') => `2026-12-30|${sym}|${setup}`;
const setHidden = (v: boolean) => { Object.defineProperty(document, 'hidden', { configurable: true, value: v }); document.dispatchEvent(new Event('visibilitychange')); };

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); delete (document as Any).hidden; });

describe('the list', () => {
  it('is one closed fold whose summary carries the served words', async () => {
    const f = serve(res(copy()));
    mount();
    await flush();
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain(SETUP_WATCH_PATH);
    expect(details().open).toBe(false);
    expect(screen.queryByTestId('lad-body')).toBeNull();
    for (const t of [fixture.title, fixture.summary_text, fixture.run.text, fixture.mode_text]) expect(screen.getByTestId('lad-summary')).toHaveTextContent(t);
    expect(screen.queryByTestId('lad-day')).toBeNull();
  });

  it('draws six groups in order; "Broke before we saw it" and "No longer forming" are closed folds, never the A+ group', async () => {
    await opened();
    const gs = [...document.querySelectorAll('[data-testid^="lad-group-"]')] as HTMLElement[];
    expect(gs.map((g) => g.dataset.group)).toEqual([...SW_GROUPS]);
    expect(gs.map((g) => g.querySelector('h3')!.textContent)).toEqual(fixture.groups.map((g) => `${g.label} ${g.n}`));
    expect(gs.map((g) => g.tagName)).toEqual(['SECTION', 'SECTION', 'SECTION', 'DETAILS', 'DETAILS', 'SECTION']);
    for (const i of [3, 4]) expect((gs[i] as HTMLDetailsElement).open).toBe(false);
    for (const [k, t] of [['latency', fixture.latency_text], ['limit', fixture.limit_text], ['not-aplus', fixture.not_aplus_text],
      ['unscreened', fixture.unscreened_text], ['pre-new', fixture.pre_new_text]]) expect(screen.getByTestId(`lad-${k}`)).toHaveTextContent(t);
    const how = screen.getByTestId('lad-how') as HTMLDetailsElement;
    expect(how.open).toBe(false);
    for (const t of fixture.fold) expect(how).toHaveTextContent(t);
  });

  it('every row shows its numbers, times, age, price, source, send line and the exact message', async () => {
    await opened();
    for (const r of ROWS) {
      const el = screen.getByTestId(`lad-row-${r.id}`);
      if (r.then) expect(screen.getByTestId(`lad-then-${r.id}`).textContent).toBe(`at ${r.then.at_et}trigger ${r.then.trigger}stop ${r.then.stop}R ${r.then.r}`);
      for (const t of [r.setup_label, r.time_text, r.age_text, r.timing_text, r.quote_text, r.now_text, r.end_text, r.source_text, r.send_text, ...r.lists, ...r.missing]) {
        if (t) expect(el, `${r.symbol}: ${t}`).toHaveTextContent(t);
      }
      const box = screen.getByTestId(`lad-draft-${r.id}`);
      expect([...box.children].map((c) => c.textContent)).toEqual([r.draft.title, r.draft.body]);
      expect((box.closest('details') as HTMLDetailsElement).open).toBe(false);
    }
  });

  it('DDD shows both sets of numbers with their times and why it ended; AAA shows one set', async () => {
    await opened();
    const d = screen.getByTestId(`lad-row-${id('DDD')}`);
    expect(within(d).getByTestId(`lad-then-${id('DDD')}`)).toHaveTextContent('at 09:41');
    expect(within(d).getByTestId(`lad-now-${id('DDD')}`)).toHaveTextContent('at 09:46');
    expect(within(d).getByTestId(`lad-now-${id('DDD')}`)).toHaveTextContent('9.50 (−3.6%)');
    expect(within(d).getByTestId(`lad-status-${id('DDD')}`)).toHaveTextContent('his no-chase rule');
    expect(screen.queryByTestId(`lad-now-${id('AAA')}`)).toBeNull();
  });

  it('says what nobody judged: the daily screen, and the half-ADR cap', async () => {
    await opened();
    expect(screen.getByTestId(`lad-missing-${id('BBB')}`)).toHaveTextContent('daily screen not judged: no daily bars yet');
    expect(screen.getByTestId(`lad-partly-${id('BBB')}`)).toHaveTextContent('half-ADR not judged');
    expect(screen.queryByTestId(`lad-missing-${id('AAA')}`)).toBeNull();
    expect(screen.queryByTestId(`lad-partly-${id('AAA')}`)).toBeNull();
  });

  it('every ticker is a link to its SEPA page', async () => {
    await opened();
    for (const r of ROWS) {
      const a = screen.getByTestId(`lad-link-${r.id}`);
      expect(a.tagName).toBe('A');
      expect(a.getAttribute('href')).toMatch(new RegExp(`^/sepa/${r.symbol}(\\?|$)`));
    }
  });

  it('says how many rows are not shown, and which session when it is not today', async () => {
    const f = copy();
    f.groups[5].more_n = 12;
    f.session_label = 'Tue 29 Dec';
    await opened(f);
    expect(screen.getByTestId('lad-more-new')).toHaveTextContent('12 more not shown');
    expect(screen.queryByTestId('lad-more-aplus')).toBeNull();
    expect(screen.getByTestId('lad-day')).toHaveTextContent('Tue 29 Dec');
  });
});

describe('a potential never looks or reads like a confirmed A+', () => {
  it('chips: words, state and group differ; only the confirmed row has the A+ chip', async () => {
    const f = copy();
    f.groups[4].rows.push({ ...f.groups[4].rows[0], id: id('III'), symbol: 'III', state: 'expired', state_label: 'window over' });
    await opened(f);
    const chips = [...document.querySelectorAll('[data-testid^="lad-chip-"]')] as HTMLElement[];
    expect(chips.map((c) => [c.textContent, c.dataset.group, c.dataset.state])).toEqual([
      ['A+', 'aplus', 'confirmed_aplus'], ['forming · not A+', 'forming', 'forming'], ['building · not A+', 'potential', 'building'],
      ['broke earlier', 'earlier', 'triggered_earlier'], ['was forming', 'ended', 'forming'], ['window over', 'ended', 'expired'],
      ['new', 'new', 'new'], ['new', 'new', 'new']]);
    expect(screen.getByTestId(`lad-timing-${id('CCC')}`)).toHaveTextContent('late');
  });

  it('NEGATIVE: a confirmed row served among the forming ones is not drawn, nor a forming row among the confirmed', async () => {
    const f = copy();
    f.groups[1].rows.push({ ...f.groups[0].rows[0], id: 'sneak-a', symbol: 'SNA' });
    f.groups[0].rows.push({ ...f.groups[1].rows[0], id: 'sneak-b', symbol: 'SNB' });
    await opened(f);
    expect(screen.queryByTestId('lad-row-sneak-a')).toBeNull();
    expect(screen.queryByTestId('lad-row-sneak-b')).toBeNull();
  });

  it('NEGATIVE: no "fresh", no order words, no house-banned word; "entry" only inside the served fold and draft boxes', async () => {
    await opened();
    const root = screen.getByTestId('luk-alerts-draft').cloneNode(true) as HTMLElement;
    expect(root.textContent).not.toMatch(/\bfresh\b|\bbuy now\b|\bsell\b|b[o]unce/i);
    root.querySelectorAll('.lad-box, [data-testid="lad-how"]').forEach((n) => n.remove());
    expect(root.textContent).not.toMatch(/\bentry\b|\bbuy\b/i);
  });
});

describe('the other states, each in its own words', () => {
  it('NEGATIVE: 404, hidden, junk and a body that is not JSON draw nothing', async () => {
    const bad = { ok: true, status: 200, json: async () => { throw new Error('not json'); } };
    for (const a of [res({}, 404), res({ state: 'hidden' }), res(null), res([]), res({ tiles: [], tab: 'luk' }), bad]) {
      serve(a);
      const { container } = mount();
      await flush();
      expect(container.innerHTML).toBe('');
      cleanup();
    }
  });

  it('nothing while loading', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})));
    expect(mount().container.innerHTML).toBe('');
  });

  it('off is one line; a failed read and a closed store are not the same words', async () => {
    serve(res({ state: 'off', title: 'Luk alerts (draft)' }));
    const { container } = mount();
    await flush();
    expect(container.textContent).toBe('Luk alerts (draft): off');
    expect(container.querySelector('details')).toBeNull();
    cleanup();
    for (const a of [res({}, 500), res({}, 503), new Error('down')]) {
      serve(a);
      const r = mount();
      await flush();
      expect(r.container.textContent).toBe(SW_FAULT_TEXT);
      cleanup();
    }
    serve(res({ ...copy(), state: 'unavailable', groups: [], fault_text: 'The stored alerts could not be opened.', summary_text: null }));
    mount();
    await flush();
    expect(screen.getByTestId('lad-unavailable')).toHaveTextContent('The stored alerts could not be opened.');
    expect(screen.queryByTestId('lad-head')).toBeNull();
  });

  it('never run, no rows yet, and an old read are told apart', async () => {
    const empty = copy().groups.map((g: Any) => ({ ...g, n: 0, rows: [] }));
    for (const empty_text of ['No record yet: the 5-minute pass is not running this version. It needs its own rebuild.', "Starts with today's first pass.", 'Nothing recorded yet today.']) {
      await opened({ ...copy(), run: null, groups: empty, empty_text });
      expect(screen.getByTestId('lad-head').textContent).toBe(empty_text);
      expect(screen.queryByTestId('lad-run')).toBeNull();
      expect(document.querySelectorAll('.lad-row')).toHaveLength(0);
      cleanup();
    }
    await opened({ ...copy(), run: { ...fixture.run, stale: true, problem_text: 'the pass ran as off' } });
    expect(screen.getByTestId('lad-run')).toHaveTextContent('old read · read 09:46 ET');
    expect(screen.getByTestId('lad-run').className).toBe('lad-warn');
    expect(screen.getByTestId('lad-problem')).toHaveTextContent('the pass ran as off');
  });

  it('the mode sentence is the served one, never typed here', async () => {
    await opened({ ...copy(), mode: 'notify', mode_text: 'SERVED notify words' });
    expect(screen.getByTestId('lad-mode').textContent).toBe('SERVED notify words');
    expect(screen.getByTestId('luk-alerts-draft').textContent).not.toContain('Nothing is sent');
  });
});

describe('asking again', () => {
  const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

  it('only while open and visible, on the served cadence, and never after leaving', async () => {
    vi.useFakeTimers();
    const f = serve(res(copy()));
    const { unmount } = mount();
    await tick(0);
    await tick(120_000);
    expect(f).toHaveBeenCalledTimes(1);                          // closed: no poll
    toggle(true);
    await tick(0);
    expect(f).toHaveBeenCalledTimes(2);                          // the answer is older than the cadence
    await tick(29_999);
    expect(f).toHaveBeenCalledTimes(2);
    await tick(1);
    expect(f).toHaveBeenCalledTimes(3);
    act(() => setHidden(true));
    await tick(120_000);
    expect(f).toHaveBeenCalledTimes(3);
    act(() => setHidden(false));
    await tick(0);
    expect(f).toHaveBeenCalledTimes(4);
    toggle(false);
    await tick(120_000);
    expect(f).toHaveBeenCalledTimes(4);
    toggle(true);
    await tick(0);
    unmount();
    const n = f.mock.calls.length;
    await tick(120_000);
    expect(f).toHaveBeenCalledTimes(n);
    for (const c of f.mock.calls) expect((c[1] as RequestInit).method ?? 'GET').toBe('GET');
  });

  it('opening an inner fold does not count as closing the list', async () => {
    await opened();
    fireEvent(screen.getByTestId('lad-group-ended'), new Event('toggle', { bubbles: true }));
    expect(screen.getByTestId('lad-body')).toBeInTheDocument();
  });

  it('a failed refresh keeps the rows and says so; the next good one clears it', async () => {
    vi.useFakeTimers();
    serve(res(copy()), res({}, 500), res({}, 404), res('junk'), res(copy()));
    mount();
    await tick(0);
    toggle(true);
    for (let i = 0; i < 3; i += 1) {
      await tick(30_000);
      expect(screen.getByTestId(`lad-row-${id('AAA')}`)).toBeInTheDocument();
      expect(screen.getByTestId('lad-failed')).toHaveTextContent(SW_FAULT_TEXT);
    }
    await tick(30_000);
    expect(screen.queryByTestId('lad-failed')).toBeNull();
  });

  it('a late answer never replaces a newer one', async () => {
    vi.useFakeTimers();
    const resolvers: ((v: unknown) => void)[] = [];
    vi.stubGlobal('fetch', vi.fn(() => new Promise((r) => { resolvers.push(r); })));
    mount();
    await act(async () => { resolvers[0](res(copy())); await vi.advanceTimersByTimeAsync(0); });
    toggle(true);
    await tick(30_000);                                          // request 2 out, unanswered
    toggle(false);
    await tick(30_000);
    toggle(true);
    await tick(0);                                               // request 3 out
    expect(resolvers).toHaveLength(3);
    await act(async () => { resolvers[2](res({ ...copy(), summary_text: 'NEWER' })); await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { resolvers[1](res({ ...copy(), summary_text: 'OLDER' })); await vi.advanceTimersByTimeAsync(0); });
    expect(screen.getByTestId('lad-head')).toHaveTextContent('NEWER');
  });
});

describe('source, styles and the mount', () => {
  const FS = 'node:fs';
  let read: (rel: string) => string;
  beforeAll(async () => { const fs = await import(/* @vite-ignore */ FS); read = (rel) => fs.readFileSync(rel, 'utf8'); });

  it('mounted once, on the Luk tab, right after the day read; GET only, no stream', () => {
    const board = read('src/components/LukBoard.tsx');
    expect(board.match(/<LukAlertsDraft/g)).toHaveLength(1);
    expect(board).toMatch(/<DayReadLine block=\{board\.day_read \?\? null\} \/>\n\s*<LukAlertsDraft \/>/);
    expect(read('src/components/LukAlertsDraft.tsx')).not.toMatch(/EventSource|WebSocket|method:|setInterval|WatchlistButton/);
  });

  it('no green, nothing under 12px, one chip rule per state, 40px taps on a phone, visible keyboard focus', () => {
    const css = read('src/styles/lukAlertsDraft.css');
    expect(css).not.toMatch(/var\(--positive|green-strong|#[0-9a-f]{3,6}/i);
    for (const m of css.matchAll(/font-size: ([\d.]+)rem/g)) expect(Number(m[1]) * 16).toBeGreaterThanOrEqual(12);
    const confirmed = css.match(/\.lad-chip\[data-state="confirmed_aplus"\] \{([^}]*)\}/)![1];
    expect(confirmed).toContain('background: var(--ink)');
    expect(css.match(/\.lad-chip\[data-group="potential"\] \{([^}]*)\}/)![1]).toMatch(/^ border: 1px dashed var\(--ink-muted\); $/);
    for (const s of ['triggered_earlier', 'expired', 'new']) expect(css).toContain(`[data-state="${s}"]`);
    expect(css).toMatch(/@media \(max-width: 640px\) \{\s*\.lad summary \{ min-height: 40px/);
    expect(css).toContain('.lad summary:focus-visible');
  });
});
