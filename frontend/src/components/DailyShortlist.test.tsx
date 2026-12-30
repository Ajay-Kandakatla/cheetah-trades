/* Daily Shortlist, drawn (2026-12-30). Ajay: "Tests must verify report parity and empty groups." The two shared fixtures are the
 * backend here: what is on the page is read back and compared with the STORED document, field by field, in order. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import morning from '../test/fixtures/daily_shortlist.json';
import levels from '../test/fixtures/daily_shortlist_levels.json';
import SRC from './DailyShortlist.tsx?raw';
import HOOK from '../hooks/useDailyShortlist.ts?raw';
import { DailyShortlist } from './DailyShortlist';
import { DS_OPEN_KEY, DS_PATH } from '../lib/dailyShortlist';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const clone = (x: unknown): Any => JSON.parse(JSON.stringify(x));
const edit = (f: (r: Any) => void, from: Any = morning.served): Any => { const r = clone(from); f(r); return r; };
const groupOf = (r: Any, key: string): Any => r.report.sections.flatMap((s: Any) => s.groups).find((g: Any) => g.key === key);
const NINE = ['luk_watch', 'luk_buy', 'luk_short', 'gajjala_watch', 'gajjala_aplus', 'antonacci_strict', 'antonacci_legacy', 'minervini_short_term', 'previous_runners'];

let reply: (query: string) => { status?: number; body?: unknown } | Promise<never>;
let asked: { method: string; url: string }[];
let kept: Map<string, string>;
beforeEach(() => {
  asked = [];
  kept = new Map();
  reply = () => ({ body: morning.served });
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  });
  vi.stubGlobal('fetch', vi.fn(async (u: string, init?: RequestInit) => {
    const url = new URL(String(u), 'http://x');
    asked.push({ method: init?.method ?? 'GET', url: url.pathname + url.search });
    const { status = 200, body } = await reply(url.search);
    return { ok: status < 400, status, json: async () => clone(body) };
  }));
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const flush = async (ms = 0) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };
async function open(body?: unknown, props: { startClosed?: boolean } = {}) {
  if (body) reply = () => ({ body });
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><DailyShortlist {...props} /></MemoryRouter>);
  await flush();
  return r;
}
const back = async () => { act(() => { document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('focus')); }); await flush(); };
const section = () => screen.getByTestId('ds-section');
const tap = async (name: string | RegExp) => { fireEvent.click(screen.getByRole('button', { name })); await flush(); };
const rawText = () => within(screen.getByTestId('ds-raw')).getByRole('button').nextElementSibling!.textContent;
const field = (el: Element, k: string, label = ''): string | null => {
  const f = el.querySelector(`[data-f="${k}"]`);
  if (!f) return null;
  const t = f.textContent!;
  if (label) expect(t.startsWith(`${label} `)).toBe(true);
  return label ? t.slice(label.length + 1) : t;
};
/** The groups as they stand on the page, in the shape of the stored `groups`. */
function drawn(): [string, Any][] {
  return [...section().querySelectorAll('[data-testid^="ds-group-"]')].map((g) => {
    const key = (g as HTMLElement).dataset.testid!.replace('ds-group-', '');
    return [key, {
      stated: field(g, 'not_stated') == null, note: field(g, 'note'), source: field(g, 'source'), as_of: field(g, 'as_of', 'as of'),
      rows: [...g.querySelectorAll('[data-testid^="ds-row-"]')].map((r) => ({
        symbol: r.querySelector('b')!.textContent, words: field(r, 'words'), trigger: field(r, 'trigger', 'trigger'), stop: field(r, 'stop', 'stop'),
        target: field(r, 'target', 'target'),
      })),
    }];
  });
}
const FIXTURES: [string, Any][] = [['his morning sample', morning], ['the made-up levels report', levels]];

describe('report parity', () => {
  it.each(FIXTURES)('%s: every group and row on the page is the stored one, field by field, in order', async (_n, f) => {
    await open(f.served);
    expect(drawn()).toEqual(f.served.report.sections.flatMap((s: Any) => s.groups).map((g: Any) => [g.key, f.doc.groups[g.key]]));
    expect(drawn().map(([k]) => k)).toEqual(NINE);
    const stored = new Set(Object.values<Any>(f.doc.groups).flatMap((g) => g.rows.map((r: Any) => r.symbol)));
    expect(new Set(within(section()).getAllByRole('link').map((a) => decodeURIComponent(a.getAttribute('href')!.split('?')[0].replace('/sepa/', ''))))).toEqual(stored);
  });
  it('a shuffled report is drawn shuffled: no sorting here', async () => {
    const r = edit((x) => { groupOf(x, 'minervini_short_term').rows.reverse(); });
    await open(r);
    expect(Object.fromEntries(drawn()).minervini_short_term.rows.map((x: Any) => x.symbol)).toEqual(['HNGE', 'OKTA', 'KOD', 'GDYN']);
  });
  it('draws the levels it was sent, and no label for one it was not', async () => {
    await open(levels.served);
    const zzbb = screen.getByTestId('ds-row-luk_buy-ZZBB');
    for (const t of ['trigger 28.60', 'stop 27.10', 'target 31.25']) expect(within(zzbb).getByText(t)).toBeInTheDocument();
    const zzaa = screen.getByTestId('ds-row-luk_short-ZZAA');
    expect(within(zzaa).getByText('trigger 1,234.50')).toBeInTheDocument();
    expect(zzaa.textContent).not.toMatch(/stop|target/);
    const buy = screen.getByTestId('ds-group-luk_buy');
    for (const t of ['thin volume', 'Luk board', 'as of 15:50 ET']) expect(within(buy).getByText(t)).toBeInTheDocument();
  });
  it('NEG: a bare number is not called a trigger', async () => {
    await open();
    const row = screen.getByTestId('ds-row-luk_watch-SAIL');
    expect(within(row).getByText('28.60')).toBeInTheDocument();
    expect(row.textContent).not.toMatch(/trigger|stop|target/);
  });
  it('"BB extended" stands as he wrote it: no row, no link', async () => {
    await open();
    expect(field(screen.getByTestId('ds-group-luk_watch'), 'note')).toBe('BB extended');
    await tap(/Report as sent/);
    expect(screen.queryByTestId('ds-row-luk_watch-BB')).toBeNull();
    expect(section().querySelector('a[href^="/sepa/BB?"], a[href="/sepa/BB"]')).toBeNull();
  });
});

describe('empty groups', () => {
  it('Buy and Short say none; A+ and Strict also say who said they were not mentioned', async () => {
    await open();
    for (const k of ['luk_buy', 'luk_short']) {
      const g = screen.getByTestId(`ds-group-${k}`);
      expect(within(g).getByText('none')).toBeInTheDocument();
      expect(within(g).queryByText('not mentioned, says the sender')).toBeNull();
    }
    for (const k of ['gajjala_aplus', 'antonacci_strict']) {
      const g = screen.getByTestId(`ds-group-${k}`);
      expect(within(g).getByText('none')).toBeInTheDocument();
      expect(within(g).getByText('not mentioned, says the sender')).toBeInTheDocument();
    }
    expect(within(screen.getByTestId('ds-group-luk_watch')).queryByText('none')).toBeNull();
  });
  it('an empty group keeps its note', async () => {
    await open(levels.served);
    const g = screen.getByTestId('ds-group-minervini_short_term');
    expect(within(g).getByText('market in correction')).toBeInTheDocument();
    expect(within(g).getByText('none')).toBeInTheDocument();
  });
  it('nine empty groups are nine boxes, each with none', async () => {
    await open(edit((r) => r.report.sections.forEach((s: Any) => s.groups.forEach((g: Any) => { g.rows = []; }))));
    expect(drawn().map(([k]) => k)).toEqual(NINE);
    expect(within(section()).getAllByText('none')).toHaveLength(9);
  });
  it('no report at all says so, and draws no group', async () => {
    await open(morning.served_empty);
    expect(within(section()).getByText('No report stored yet. Saving is off.')).toBeInTheDocument();
    expect(drawn()).toEqual([]);
    expect(screen.queryByTestId('ds-raw')).toBeNull();
    expect(screen.queryByTestId('ds-history')).toBeNull();
  });
});

describe('Report as sent', () => {
  it.each(FIXTURES)('%s: closed at first; opened, it is the whole text, line breaks too', async (_n, f) => {
    await open(f.served);
    const btn = within(screen.getByTestId('ds-raw')).getByRole('button');
    expect(btn).toHaveAttribute('aria-expanded', 'false');
    expect(rawText()).toBe('');
    await tap(/Report as sent/);
    expect(rawText()).toBe(f.doc.raw_text);
    for (const g of Object.values<Any>(f.doc.groups)) {
      for (const r of g.rows) expect(screen.getByTestId('ds-raw').querySelector(`a[href^="/sepa/${r.symbol}?"]`)?.textContent).toBe(r.symbol);
    }
  });
  const wrong: [string, (r: Any) => void][] = [
    ['LSCC left out of the rows', (r) => { groupOf(r, 'luk_watch').rows.pop(); }],
    ['Gajjala Watch falsely not mentioned', (r) => { Object.assign(groupOf(r, 'gajjala_watch'), { stated: false, rows: [] }); }],
    ['SAIL moved to Buy', (r) => { groupOf(r, 'luk_buy').rows.push(groupOf(r, 'luk_watch').rows.shift()); }],
  ];
  it.each(wrong)('%s: the fold still shows the full text', async (_n, f) => {
    await open(edit(f));
    await tap(/Report as sent/);
    expect(rawText()).toBe(morning.doc.raw_text);
  });
  it('NEG: a ticker left out of the rows is plain text there: the app does not guess', async () => {
    await open(edit(wrong[0][1]));
    await tap(/Report as sent/);
    expect(section().querySelector('a[href^="/sepa/LSCC"]')).toBeNull();
  });
});

describe('freshness and source', () => {
  it.each([
    ['his sample', morning, '2026-12-30 08:10 ET · Dot chat report', 'data time not stated · received 2026-12-30 08:12 ET', null],
    ['the levels one', levels, '2026-12-29 16:05 ET · made-up report', 'data time 15:55 ET · received 2026-12-29 16:06 ET', "Not today's report."],
  ])('%s: both lines, open or closed', async (_n, f, when, fresh, day) => {
    await open(f.served);
    for (let i = 0; i < 2; i += 1) {
      expect(screen.getByTestId('ds-when')).toHaveTextContent(when);
      expect(screen.getByTestId('ds-fresh')).toHaveTextContent(fresh);
      if (day) expect(screen.getByText(day)).toHaveClass('cw-warn'); else expect(screen.queryByText(/Not today/)).toBeNull();
      fireEvent.click(screen.getByTestId('ds-toggle'));
    }
    fireEvent.click(screen.getByTestId('ds-toggle'));
    expect(drawn()).toEqual([]);
  });
});

describe('links', () => {
  it('the ticker opens SEPA and Chart opens the chart tab: two links, neither inside another control', async () => {
    await open();
    const row = screen.getByTestId('ds-row-luk_watch-SAIL');
    const [sepa, chart] = within(row).getAllByRole('link');
    const a = new URL(sepa.getAttribute('href')!, 'http://x'), b = new URL(chart.getAttribute('href')!, 'http://x');
    expect([a.pathname, a.searchParams.get('tab')]).toEqual(['/sepa/SAIL', null]);
    expect([b.pathname, b.searchParams.get('tab')]).toEqual(['/sepa/SAIL', 'chart']);
    for (const u of [a, b]) expect(u.searchParams.get('from')).toBeTruthy();
    expect(chart).toHaveAccessibleName('SAIL chart');
    expect(section().querySelector('a a, button a, a button, button button')).toBeNull();
  });
  it('NEG: a name the SEPA page cannot open is text with no Chart', async () => {
    await open(edit((r) => { groupOf(r, 'previous_runners').rows[0].symbol = '^VIX'; }));
    const row = screen.getByTestId('ds-row-previous_runners-^VIX');
    expect(row).toHaveTextContent('^VIX');
    expect(within(row).queryByRole('link')).toBeNull();
  });
});

describe('earlier reports', () => {
  const both = [...morning.served.history, ...levels.served.history];
  const latest = edit((r) => { Object.assign(r, { history: both, history_total: 2 }); });
  const older = edit((r) => { r.report.is_latest = false; Object.assign(r, { history: both, history_total: 2 }); }, levels.served);
  it('opens an older one with its own time and text, and comes back to the latest', async () => {
    reply = (q) => ({ body: q ? older : latest });
    await open();
    expect(screen.queryByRole('button', { name: 'Show the latest' })).toBeNull();
    await tap(/Report as sent/);
    await tap('Earlier reports (2)');
    await tap('2026-12-29 16:05 ET · made-up report');
    expect(asked.map((a) => a.url)).toEqual([DS_PATH, `${DS_PATH}?report=${encodeURIComponent('2026-12-29T21:05:00Z')}`]);
    expect(screen.getByTestId('ds-when')).toHaveTextContent('2026-12-29 16:05 ET');
    expect(screen.getByText("Not today's report.")).toBeInTheDocument();
    expect(rawText()).toBe('');                                   // closed again: this is another report
    await tap(/Report as sent/);
    expect(rawText()).toBe(levels.doc.raw_text);
    await tap('Show the latest');
    expect(asked.at(-1)!.url).toBe(DS_PATH);
    expect(screen.getByTestId('ds-when')).toHaveTextContent('2026-12-30 08:10 ET');
  });
  it('says how many are listed when there are more', async () => {
    await open(edit((r) => { r.history_total = 75; }));
    await tap('Earlier reports (75)');
    expect(screen.getByText('1 of 75 shown.')).toBeInTheDocument();
  });
  it('a report that is not stored says so, with the way back, never another report', async () => {
    reply = (q) => ({ body: q ? { ...latest, state: 'not_found', text: 'That report is not stored.', report: null } : latest });
    await open();
    await tap('Earlier reports (2)');
    await tap(/made-up report/);
    expect(screen.getByText('That report is not stored.')).toBeInTheDocument();
    expect(drawn()).toEqual([]);
    expect(screen.queryByTestId('ds-when')).toBeNull();
    await tap('Show the latest');
    expect(drawn()).toHaveLength(9);
  });
});

describe('open and closed', () => {
  it('is open at first and remembers his tap', async () => {
    await open();
    expect(screen.getByTestId('ds-toggle')).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(screen.getByTestId('ds-toggle'));
    expect(kept.get(DS_OPEN_KEY)).toBe('0');
    cleanup();
    await open();
    expect(screen.getByTestId('ds-toggle')).toHaveAttribute('aria-expanded', 'false');
    expect(drawn()).toEqual([]);
  });
  it('startClosed wins for that visit and is not saved', async () => {
    kept.set(DS_OPEN_KEY, '1');
    await open(undefined, { startClosed: true });
    expect(screen.getByTestId('ds-toggle')).toHaveAttribute('aria-expanded', 'false');
    expect(kept.get(DS_OPEN_KEY)).toBe('1');
    cleanup();
    await open();
    expect(screen.getByTestId('ds-toggle')).toHaveAttribute('aria-expanded', 'true');
  });
});

describe('when it cannot be read', () => {
  it('the title is there while the answer is on its way', async () => {
    reply = () => new Promise<never>(() => {});
    await open();
    expect(screen.getByTestId('ds-toggle')).toHaveTextContent('Daily Shortlist');
    expect(section()).toHaveTextContent('Loading…');
    await flush(60_000);                                          // no answer inside the time limit
    expect(section()).toHaveTextContent('The report could not be read.');
  });
  it('NEG: one bad row draws no partial list', async () => {
    await open(edit((r) => { groupOf(r, 'gajjala_watch').rows[1].words = 5; }));
    expect(section()).toHaveTextContent('The report could not be read.');
    expect(drawn()).toEqual([]);
    expect(section().textContent).not.toMatch(/DFLI|SAIL/);
  });
  it.each([['500', { status: 500 }], ['state error', { body: { state: 'error' } }]])('NEG: %s is a failed read, not an empty report', async (_n, a) => {
    reply = () => a;
    await open();
    expect(section()).toHaveTextContent('The report could not be read.');
    expect(section().textContent).not.toMatch(/none|No report/);
  });
  it.each([['404', { status: 404 }], ['401', { status: 401 }], ['off', { body: { state: 'off' } }]])('NEG: %s draws nothing', async (_n, a) => {
    reply = () => a;
    const r = await open();
    expect(r.container).toBeEmptyDOMElement();
  });
  it('NEG: a failed re-read keeps the report and says so', async () => {
    await open();
    const was = drawn();
    reply = () => ({ status: 502 });
    await back();
    expect(drawn()).toEqual(was);
    expect(section()).toHaveTextContent('last refresh failed');
    reply = () => ({ body: morning.served });
    await back();
    expect(section().textContent).not.toContain('last refresh failed');
  });
});

describe('what it asks for', () => {
  it('one read on load, one more when he comes back, none on a timer, GET only', async () => {
    await open();
    await flush(3_600_000);
    expect(asked).toEqual([{ method: 'GET', url: DS_PATH }]);
    await back();                                                 // both events, one read
    expect(asked).toEqual([{ method: 'GET', url: DS_PATH }, { method: 'GET', url: DS_PATH }]);
    cleanup();
    await back();
    expect(asked).toHaveLength(2);
  });
  it('NEG: no write and no timer in the source', () => {
    for (const s of [SRC, HOOK]) expect(s).not.toMatch(/method:|setInterval|POST|PUT|DELETE/);
  });
  it.each(FIXTURES)('NEG: %s: no list, order or alert button, and no NaN / undefined / null in words', async (_n, f) => {
    await open(f.served);
    await tap(/Report as sent/);
    await tap(/Earlier reports/);
    for (const b of within(section()).getAllByRole('button')) expect(b.textContent).not.toMatch(/➕|✕|⬆|★|buy|sell|order|alert/i);
    expect(section().querySelector('input, form, textarea, select')).toBeNull();
    expect(section().textContent).not.toMatch(/NaN|undefined|null/);
  });
});

describe('css', () => {
  it('40 px taps under 640 px, wraps, keeps line breaks, nothing under 12 px', async () => {
    const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const css: string = fs.readFileSync('src/styles/dailyShortlist.css', 'utf8');
    const phone = css.slice(css.indexOf('@media (max-width: 640px)'));
    for (const c of ['.ds-toggle', '.ds a.ds-chart']) expect(phone).toContain(`${c} { min-width: 40px; min-height: 40px; }`);
    expect(css).toMatch(/\.ds-text \{[^}]*white-space: pre-wrap;[^}]*overflow-wrap: anywhere;/);
    expect(css).not.toMatch(/overflow-x|nowrap|--positive|--negative|<table/);
    for (const m of css.matchAll(/font-size: ([\d.]+)rem/g)) expect(Number(m[1]) * 16).toBeGreaterThanOrEqual(12);
  });
});
