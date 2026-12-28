/* 🔬 Research Watch List tab (2026-12-28, spec §5 R4): the component with fetch stubbed and answers built inline (§3.5
 * shape). The test against the server's own fixture belongs to the wiring package. Tickers are made up.
 * Negatives throughout: one read per change and none on a timer, one POST per act and none from a link, nothing re-ordered,
 * an unreadable list never shown as empty, no control while saving is off, no address of a person in the sources. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import ResearchWatchTab from './ResearchWatchTab';

vi.mock('./AnalystTargetChart', () => ({ AnalystTargetChart: ({ row }: any) => <div data-testid={`chart-${row.symbol}`} /> }));

type P = Record<string, any>;
const LABEL: P = { sensors: 'Sensors', named: 'Named watches', empty: 'Quiet theme' };
const pin = (symbol: string, group = 'sensors', over: P = {}): P => ({
  symbol, name: `${symbol} Co`, group, groups: [{ key: group, label: LABEL[group] }],
  pin: { status: 'active', reason: `reason of ${symbol}`, asked: null, listing_note: null, flags: [], origin_text: null, added_day: '2026-12-28',
    archived_day: null, archive_note: null, review: null, review_text: 'not reviewed yet' },
  listing: { state: 'on_file', exchange: 'NMS', text: 'On file' },
  now: { state: 'unknown', text: 'Cannot tell now: ADR', weak_base: null, days_text: 'close of 2026-12-24, scan of 2026-12-28',
    parts: [{ key: 'adr', label: 'ADR', state: 'unknown', text: 'sides differ', as_of: '2026-12-24', why: null }] },
  strict: { group: 'fail', text: 'Misses a limit (served)' }, chart: { text: 'Stage 2, scan of 2026-12-28' },
  facts: { symbol, price: { value: 5, text: 'close of 12-24' }, risk: { line: 'risk line (served)' } }, ...over,
});
const archived = (symbol: string, group = 'sensors') => pin(symbol, group, { pin: { ...pin(symbol).pin, status: 'archived', archived_day: '2026-12-29' } });
const page = (rows: P[], over: P = {}) => ({ number: 1, size: 25, total: rows.length, pages: 1, from: rows.length ? 1 : 0, to: rows.length, ...over });
/* Not alphabetical: the served order must survive. */
const ROWS: Record<string, P[]> = { sensors: [pin('ZZBB'), pin('ZZAA')], named: [pin('ZZCC', 'named')], empty: [] };
const answer = (group = 'sensors', status = 'active', over: P = {}, rows: P[] = status === 'active' ? ROWS[group] : [], pages: P = {}): P => ({
  status: 'ready', reason: null, tab: 'research_watch', label: 'x', display_only: true, headline: 'Outside Gajjala. Research only (served).',
  generated_at: '2026-12-28T12:00:00-05:00', session_close: '2026-12-24', scan_at: '2026-12-28T09:00:00-05:00',
  writes: { on: true, text: 'Only you can add (served)' }, limits: { symbols_max: 9, reason_max: 40, note_max: 30, label_max: 20 },
  counts: { pins: 3, names: 3, groups: 3, archived: 1, not_on_file: 0, line: '3 pins · 3 names (served)' },
  groups: [{ key: 'sensors', label: 'Sensors', kind: 'theme', note: null, active: 2, archived: 1, now: {}, line: '2 pins · 2 cannot tell (served)' },
    { key: 'named', label: 'Named watches', kind: 'named', note: 'a group note (served)', active: 1, archived: 0, now: {}, line: '1 pin (served)' },
    { key: 'empty', label: 'Quiet theme', kind: 'theme', note: null, active: 0, archived: 0, now: {}, line: 'no active pin' }],
  params: { group, status, symbol: null }, list: { group, status, page: page(rows, pages), rows }, lookup: null,
  risk_legend: { facts: [], note: null }, lines: { honesty: 'Honesty (served).', rules: ['Rule (served).'], data: [], sources: [], gaps: ['Gap (served).'] }, ...over,
});
const res = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response;

let calls: ReturnType<typeof vi.fn>;
let onGet: (q: URLSearchParams) => Response | Promise<Response>;
let onPost: (body: P) => Response | Promise<Response>;
const gets = () => calls.mock.calls.filter((c) => (c[1]?.method ?? 'GET') === 'GET').map((c) => new URLSearchParams(String(c[0]).split('?')[1] ?? ''));
const posts = () => calls.mock.calls.filter((c) => c[1]?.method === 'POST').map((c) => ({ url: String(c[0]), init: c[1] as RequestInit, body: JSON.parse(String(c[1]!.body)) as P }));
const normal = (q: URLSearchParams) => res(answer(q.get('group') ?? 'sensors', q.get('status') ?? 'active'));

function Where() { const l = useLocation(); return <output data-testid="where">{l.search}</output>; }
const flush = () => act(async () => { for (let i = 0; i < 40; i += 1) await Promise.resolve(); });
async function mount(search = '?tab=research_watch') {
  const r = render(<MemoryRouter initialEntries={[`/chart-maps${search}`]}><ResearchWatchTab /><Where /></MemoryRouter>);
  await flush();
  return r;
}
type R = Awaited<ReturnType<typeof mount>>;
const click = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };
const type = (el: HTMLElement, value: string) => fireEvent.change(el, { target: { value } });
const group = (r: R, key: string) => within(r.getByTestId(`rw-group-${key}`));
const head = (r: R, key: string) => r.getByTestId(`rw-group-${key}`).querySelector('h4 button') as HTMLButtonElement;
const cards = (r: R, key: string) => Array.from(r.getByTestId(`rw-group-${key}`).querySelectorAll('article')).map((a) => a.getAttribute('data-testid')!.slice(8));
const board = (r: R) => r.container.querySelector('.rw-board')!;

beforeEach(() => {
  try { localStorage.clear(); } catch { /* no storage in this host */ }
  onGet = normal;
  onPost = () => res({ state: 'reviewed', text: 'Reviewed (served).', symbol: 'ZZBB', group: 'sensors' });
  calls = vi.fn(async (u: RequestInfo | URL, i?: RequestInit) => (i?.method === 'POST' ? onPost(JSON.parse(String(i.body)))
    : onGet(new URLSearchParams(String(u).split('?')[1] ?? ''))));
  vi.stubGlobal('fetch', calls);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

describe('reading', () => {
  it('one read on mount, with no parameter; the group the server chose is open, in the served order', async () => {
    const r = await mount();
    expect(calls).toHaveBeenCalledTimes(1);
    expect(String(calls.mock.calls[0][0])).toMatch(/\/chart-maps\/research-watch$/);
    expect(calls.mock.calls[0][1]).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(cards(r, 'sensors')).toEqual(['ZZBB', 'ZZAA']);
    expect(['sensors', 'named', 'empty'].map((k) => head(r, k).getAttribute('aria-expanded'))).toEqual(['true', 'false', 'false']);
    expect(head(r, 'named').textContent).toBe('▸Named watches (1)1 pin (served)');
    expect(r.getByTestId('rw-count-line').textContent).toBe('3 pins · 3 names (served)');
  });

  it('the landing holds the closed fold, one count line, the controls and the groups', async () => {
    const r = await mount();
    const note = r.getByTestId('rw-note') as HTMLDetailsElement;
    expect(note.open).toBe(false);
    expect(note.querySelector('summary')!.textContent).toContain('ⓘ Outside Gajjala. Research only (served).');
    expect(Array.from(r.getByTestId('rw-fold').querySelectorAll('[data-line]')).map((e) => e.textContent)).toEqual(['Honesty (served).', 'Rule (served).', 'Gap (served).']);
    expect(Array.from(board(r).children).map((e) => e.getAttribute('data-testid'))).toEqual(
      ['rw-note', 'rw-count-line', 'rw-controls', 'rw-group-sensors', 'rw-group-named', 'rw-group-empty']);
  });

  it('opening a group sends one read and leaves the first one open; closing sends none', async () => {
    const r = await mount();
    await click(head(r, 'named'));
    expect(gets().slice(1).map(String)).toEqual(['group=named&status=active']);
    expect(cards(r, 'sensors')).toEqual(['ZZBB', 'ZZAA']);
    expect(cards(r, 'named')).toEqual(['ZZCC']);
    expect(group(r, 'named').getByText('a group note (served)')).toBeTruthy();
    await click(head(r, 'sensors'));
    expect(cards(r, 'sensors')).toEqual([]);
    expect(cards(r, 'named')).toEqual(['ZZCC']);
    expect(calls).toHaveBeenCalledTimes(2);
  });

  it('two groups opened before either answers: each answer lands in its own group', async () => {
    const r = await mount();
    const free: Record<string, () => void> = {};
    onGet = (q) => new Promise((ok) => { free[q.get('group')!] = () => ok(normal(q)); });
    fireEvent.click(head(r, 'named')); fireEvent.click(head(r, 'empty'));
    expect(group(r, 'named').getByRole('status').textContent).toBe('Loading…');
    free.empty(); await flush();
    free.named(); await flush();
    expect(cards(r, 'named')).toEqual(['ZZCC']);
    expect(r.getByTestId('rw-empty-empty').textContent).toBe('No active pin in this group.');
  });

  it('each group has its own pager; a page moves the focus to its heading', async () => {
    const two = (n: number) => ({ number: n, pages: 2, total: 27, from: n === 1 ? 1 : 26, to: n === 1 ? 25 : 27 });
    onGet = (q) => res(answer('sensors', 'active', {}, q.get('page') === '2' ? [pin('ZZDD')] : ROWS.sensors, two(q.get('page') === '2' ? 2 : 1)));
    const r = await mount();
    expect(r.getByTestId('rw-page-text').textContent).toBe('1–25 of 27');
    await click(group(r, 'sensors').getByRole('button', { name: 'Next ›' }));
    expect(gets()[1].toString()).toBe('group=sensors&status=active&page=2');
    expect(cards(r, 'sensors')).toEqual(['ZZDD']);
    expect(document.activeElement).toBe(head(r, 'sensors'));
    expect((group(r, 'sensors').getByRole('button', { name: 'Next ›' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('Archived is one read and shows only archived pins, with their own count', async () => {
    onGet = (q) => (q.get('status') === 'archived' ? res(answer('sensors', 'archived', {}, [archived('ZZEE')])) : normal(q));
    const r = await mount();
    await click(r.getByRole('button', { name: 'Archived (1)' }));
    expect(gets().slice(1).map(String)).toEqual(['status=archived']);
    expect(cards(r, 'sensors')).toEqual(['ZZEE']);
    expect(head(r, 'sensors').textContent).toBe('▾Sensors (1)');
    expect(r.getByRole('button', { name: 'Archived (1)' }).getAttribute('aria-pressed')).toBe('true');
    await click(r.getByRole('button', { name: 'Archived (1)' }));
    expect(calls).toHaveBeenCalledTimes(2);
  });

  it('NEG: an active answer that lands after a tap on Archived is dropped', async () => {
    const r = await mount();
    let late: () => void = () => {};
    onGet = (q) => (q.get('status') === 'archived' ? res(answer('sensors', 'archived', {}, [archived('ZZEE')]))
      : new Promise((ok) => { late = () => ok(normal(q)); }));
    await click(head(r, 'sensors'));                                          // closed, then asked for again
    fireEvent.click(head(r, 'sensors'));
    await click(r.getByRole('button', { name: 'Archived (1)' }));
    late(); await flush();
    expect(cards(r, 'sensors')).toEqual(['ZZEE']);
  });

  it('Find sends one read, prints the served words and keeps the list; Clear sends none', async () => {
    onGet = (q) => res(answer('sensors', 'active', q.get('symbol') ? { lookup: { symbol: 'ZZCC', state: 'pinned', text: 'ZZCC is pinned in: Named watches. (served)', row: ROWS.named[0] } } : {}));
    const r = await mount();
    type(r.getByRole('search').querySelector('input')!, 'zzcc');
    fireEvent.submit(r.getByRole('search')); await flush();
    expect(gets()[1].toString()).toBe('group=sensors&status=active&page=1&symbol=zzcc');
    const look = within(r.getByTestId('rw-lookup'));
    expect(look.getByRole('status').textContent).toBe('ZZCC — ZZCC is pinned in: Named watches. (served)');
    expect(look.getByTestId('rw-card-ZZCC')).toBeTruthy();
    expect(cards(r, 'sensors')).toEqual(['ZZBB', 'ZZAA']);
    await click(r.getByRole('button', { name: 'Clear' }));
    expect(r.queryByTestId('rw-lookup')).toBeNull();
    expect(calls).toHaveBeenCalledTimes(2);
  });

  it('a text the server did not take as a ticker says so, and is no link', async () => {
    const r = await mount();
    type(r.getByRole('search').querySelector('input')!, '??');
    fireEvent.submit(r.getByRole('search')); await flush();
    expect(r.getByTestId('rw-lookup').textContent).toContain('?? — could not be looked up as a ticker');
    expect(r.getByTestId('rw-lookup').querySelector('a')).toBeNull();
  });

  it('the table has the same pins and fields; switching sends nothing', async () => {
    const r = await mount();
    await click(r.getByRole('button', { name: 'Table' }));
    const table = group(r, 'sensors').getByRole('table');
    expect(Array.from(table.querySelectorAll('tbody tr')).map((e) => e.getAttribute('data-testid'))).toEqual(['rw-row-ZZBB', 'rw-row-ZZAA']);
    expect(Array.from(table.querySelectorAll('thead th')).map((e) => e.textContent)).toEqual(['Symbol', 'Price', 'Now', 'Reason', 'Added, reviewed', 'Origin',
      'Bonde sales check', 'Sales Confidence', 'ADR, 20 days', 'Market cap', 'Analyst target', 'Against target', 'Target coverage', 'Split record',
      'Chart context', 'Strict filter', 'Business-risk facts on record', 'Change']);
    const row = r.getByTestId('rw-row-ZZBB');
    for (const s of ['ZZBB Co', 'reason of ZZBB', '? Cannot tell now: ADR', 'Misses a limit (served)', 'risk line (served)']) expect(row.textContent).toContain(s);
    expect(row.querySelector('a')!.getAttribute('href')).toMatch(/^\/sepa\/ZZBB\?/);
    expect(calls).toHaveBeenCalledTimes(1);
  });

  it('the news column exists only for an answer that carries the news head', async () => {
    onGet = () => res(answer('sensors', 'active', { fud: { state: 'ok', text: 'news head (served)' } }));
    const r = await mount();
    expect(r.getByTestId('rw-fud-head').textContent).toBe('news head (served)');
    await click(r.getByRole('button', { name: 'Table' }));
    expect(r.getByRole('columnheader', { name: 'News claims on file (yours only)' })).toBeTruthy();
  });

  it('NEG: never polls', async () => {
    vi.useFakeTimers();
    await mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(60 * 60 * 1000); });
    expect(calls).toHaveBeenCalledTimes(1);
  });
});

describe('five different texts', () => {
  const said = async (f: typeof onGet) => { onGet = f; const r = await mount(); const t = board(r).textContent!; const n = board(r).querySelectorAll('button').length; cleanup(); return { t, n }; };

  it('no access, a failed read, a served error, an empty roster and an empty group each say their own thing', async () => {
    const gone = await said(() => res({ detail: 'Not Found' }, 404));
    expect(gone).toEqual({ t: 'Nothing to show here.', n: 0 });
    expect(gone.t).not.toMatch(/private|owner|list|pin|watch/i);
    for (const f of [() => res({}, 500), () => { throw new Error('net'); }, () => res({ hello: 1 }), () => res({ status: 'ready' })]) {
      expect(await said(f)).toEqual({ t: 'Could not load this tab.', n: 0 });
    }
    expect(await said(() => res({ status: 'error', reason: 'The store did not answer (served).', groups: [] }))).toEqual({ t: 'Could not read the pins. The store did not answer (served).', n: 0 });
    expect((await said(() => res(answer('sensors', 'active', { groups: [], list: { group: null, rows: [] }, counts: { line: null } })))).t).toContain('Nothing is pinned yet.');
    const served = (await said(() => res(answer('sensors', 'active', { groups: [], list: null, counts: { line: 'Nothing is pinned yet.' } })))).t;
    expect(served.split('Nothing is pinned yet.')).toHaveLength(2);      // once, not twice
    expect((await said(() => res(answer('empty')))).t).toContain('No active pin in this group.');
  });

  it('while it loads it does not say what it is', async () => {
    onGet = () => new Promise(() => {});
    expect(board(await mount()).textContent).toBe('Loading…');
  });

  it('NEG: a later failure keeps what is on screen, and an unread group is not an empty one', async () => {
    const r = await mount();
    onGet = () => res({}, 503);
    await click(head(r, 'named'));
    expect(r.getByRole('alert').textContent).toBe('Could not load this tab. What is below is the answer before it.');
    expect(r.getByTestId('rw-unread-named').textContent).toBe('Could not load this group.');
    expect(cards(r, 'sensors')).toEqual(['ZZBB', 'ZZAA']);
  });

  it('NEG: no rows of a list that is not empty is not "no pin"', async () => {
    onGet = () => res(answer('sensors', 'active', {}, [], { total: 4 }));
    expect((await mount()).getByTestId('rw-empty-sensors').textContent).toBe('This answer carries no pin of this group.');
    cleanup();
    onGet = () => res(answer('sensors', 'active', {}, [pin('ZZAA'), { name: 'no ticker' }]));
    expect(group(await mount(), 'sensors').getByText('Some rows of this answer could not be read.')).toBeTruthy();
  });

  it('a later 404 takes everything off the screen', async () => {
    const r = await mount();
    onGet = () => res({}, 404);
    await click(head(r, 'named'));
    expect(board(r).textContent).toBe('Nothing to show here.');
  });
});

describe('editing', () => {
  const choose = async (r: R, key: string, symbol: string, name: string) => {
    await click(group(r, key).getByRole('button', { name: `More for ${symbol}` }));
    await click(group(r, key).getByRole('button', { name }));
  };

  it('NEG: saving off: no Add, no menu, no form from a link, one muted line', async () => {
    onGet = (q) => res(answer(q.get('group') ?? 'sensors', 'active', { writes: { on: false, text: 'Read only for now' } }));
    const r = await mount('?tab=research_watch&rw_add=ZZAA&rw_group=sensors&rw_reason=why');
    expect(r.getByTestId('rw-read-only').textContent).toBe('Read only for now');
    expect(r.queryByRole('button', { name: '＋ Add' })).toBeNull();
    expect(r.queryByRole('button', { name: /^More for/ })).toBeNull();
    expect(r.queryByTestId('rw-add-form')).toBeNull();
    await click(r.getByRole('button', { name: 'Table' }));
    expect(r.queryByRole('columnheader', { name: 'Change' })).toBeNull();
    expect(posts()).toEqual([]);
  });

  it('a review sends one act, prints the served words, then reads every open group again, one after the other', async () => {
    const r = await mount();
    await click(head(r, 'named'));
    let out = 0; let most = 0;
    onGet = async (q) => { out += 1; most = Math.max(most, out); await Promise.resolve(); out -= 1; return normal(q); };
    await choose(r, 'sensors', 'ZZBB', 'Reviewed');
    await click(r.getByRole('button', { name: 'Save review' }));
    expect(posts().map((p) => p.body)).toEqual([{ act: 'review', symbol: 'ZZBB', group: 'sensors' }]);
    expect(posts()[0].url).toMatch(/\/chart-maps\/research-watch\/edit$/);
    expect(posts()[0].init).toMatchObject({ credentials: 'include', headers: { 'Content-Type': 'application/json' } });
    expect(gets().slice(2).map(String)).toEqual(['group=sensors&status=active&page=1', 'group=named&status=active&page=1']);
    expect(most).toBe(1);
    expect(r.getByTestId('rw-said').textContent).toBe('Reviewed (served).');
    expect(document.activeElement).toBe(r.getByTestId('rw-said'));
  });

  it('an archived pin leaves after the read, not before; its words and the focus stay at the group', async () => {
    const r = await mount();
    onPost = () => res({ state: 'archived', text: 'Archived (served).', symbol: 'ZZBB', group: 'sensors' });
    let free: () => void = () => {};
    onGet = () => new Promise((ok) => { free = () => ok(res(answer('sensors', 'active', {}, [pin('ZZAA')]))); });
    await choose(r, 'sensors', 'ZZBB', 'Archive');
    await click(r.getByRole('button', { name: 'Yes, archive' }));
    expect(cards(r, 'sensors')).toEqual(['ZZBB', 'ZZAA']);
    free(); await flush();
    expect(cards(r, 'sensors')).toEqual(['ZZAA']);
    expect(r.getByTestId('rw-group-said').textContent).toBe('ZZBB: Archived (served).');
    expect(document.activeElement).toBe(head(r, 'sensors'));
  });

  it('NEG: a refused act prints the served words and changes nothing on screen', async () => {
    const r = await mount();
    onPost = () => res({ state: 'absent', text: 'There is no such pin (served).', symbol: 'ZZBB', group: 'sensors' });
    const before = cards(r, 'sensors');
    await choose(r, 'sensors', 'ZZBB', 'Edit reason');
    await click(r.getByRole('button', { name: 'Save reason' }));
    expect(r.getByTestId('rw-said').textContent).toBe('There is no such pin (served).');
    expect(cards(r, 'sensors')).toEqual(before);
    expect(r.getByTestId('rw-reason-ZZBB').textContent).toBe('reason of ZZBB');
  });

  it('NEG: a request that was turned away or lost is never called saved', async () => {
    const r = await mount();
    onPost = () => res({ detail: 'x' }, 415);
    await choose(r, 'sensors', 'ZZBB', 'Reviewed');
    await click(r.getByRole('button', { name: 'Save review' }));
    expect(r.getByTestId('rw-said').textContent).toBe('The server did not accept this. Nothing was saved.');
    expect(gets()).toHaveLength(1);
    onPost = () => { throw new Error('net'); };
    await click(r.getByRole('button', { name: 'Save review' }));
    expect(r.getByTestId('rw-said').textContent).toBe('No readable answer. It may or may not be saved: check below.');
    expect(gets()).toHaveLength(2);
  });

  it('Add: the form opens on a tap, a saved pin closes it, and the served words take the focus', async () => {
    const r = await mount();
    onPost = () => res({ state: 'added', text: 'ZZFF is pinned (served).', symbol: 'ZZFF', group: 'sensors' });
    const button = r.getByRole('button', { name: '＋ Add' });
    await click(button);
    expect(button.getAttribute('aria-expanded')).toBe('true');
    const form = within(r.getByTestId('rw-add-form'));
    type(form.getByLabelText('Ticker'), 'zzff'); type(form.getByLabelText('Group'), 'sensors'); type(form.getByLabelText('Reason'), 'why');
    onGet = (q) => res(answer(q.get('group')!, 'active', {}, [...ROWS.sensors, pin('ZZFF')]));
    await click(form.getByRole('button', { name: 'Add' }));
    expect(posts().map((p) => p.body)).toEqual([{ act: 'add', symbol: 'zzff', group: 'sensors', reason: 'why' }]);
    expect(gets()).toHaveLength(2);
    expect(cards(r, 'sensors')).toEqual(['ZZBB', 'ZZAA', 'ZZFF']);
    expect(r.queryByTestId('rw-add-form')).toBeNull();
    expect(r.getByTestId('rw-add-said').textContent).toBe('ZZFF is pinned (served).');
    expect(document.activeElement).toBe(r.getByTestId('rw-add-said'));
  });

  it('a filled-in link: the form is filled and cut, nothing is sent until the tap, then the link leaves the address', async () => {
    onPost = () => res({ state: 'already', text: 'Already pinned (served).', symbol: 'ZZBB', group: 'sensors' });
    const long = 'x'.repeat(60);
    const r = await mount(`?tab=research_watch&rw_add=ZZBB&rw_group=named&rw_reason=${long}`);
    const form = within(r.getByTestId('rw-add-form'));
    expect((form.getByLabelText('Ticker') as HTMLInputElement).value).toBe('ZZBB');
    expect((form.getByLabelText('Group') as HTMLSelectElement).value).toBe('named');
    expect((form.getByLabelText('Reason') as HTMLTextAreaElement).value).toBe('x'.repeat(40));
    expect(posts()).toEqual([]);
    expect(gets()).toHaveLength(1);
    await click(form.getByRole('button', { name: 'Add' }));
    expect(posts()).toHaveLength(1);
    expect(r.getByTestId('rw-said').textContent).toBe('Already pinned (served).');
    expect(r.getByTestId('where').textContent).toContain('rw_add=ZZBB');          // refused: the form and the link stay
    onPost = () => res({ state: 'added', text: 'Pinned (served).', symbol: 'ZZBB', group: 'named' });
    await click(form.getByRole('button', { name: 'Add' }));
    expect(r.getByTestId('where').textContent).toBe('?tab=research_watch');
    expect(r.queryByTestId('rw-add-form')).toBeNull();
  });

  it('closing the form of a link sends nothing, drops the three parameters and returns the focus', async () => {
    const r = await mount('?tab=research_watch&rw_add=ZZBB&rw_reason=%3Cimg%20src%3Dx%3E');
    expect(r.getByTestId('rw-add-form').querySelector('img')).toBeNull();
    await click(r.getByRole('button', { name: 'Close' }));
    expect(r.getByTestId('where').textContent).toBe('?tab=research_watch');
    expect(r.queryByTestId('rw-add-form')).toBeNull();
    expect(document.activeElement).toBe(r.getByRole('button', { name: '＋ Add' }));
    expect(calls).toHaveBeenCalledTimes(1);
  });

  it('an act on the card in Find asks for that name again', async () => {
    const look = { symbol: 'ZZEE', state: 'archived', text: 'ZZEE is archived (served).', row: archived('ZZEE') };
    onGet = (q) => res(answer('sensors', 'active', q.get('symbol') ? { lookup: look } : {}));
    onPost = () => res({ state: 'repinned', text: 'Pinned again (served).', symbol: 'ZZEE', group: 'sensors' });
    const r = await mount();
    type(r.getByRole('search').querySelector('input')!, 'ZZEE');
    fireEvent.submit(r.getByRole('search')); await flush();
    const box = within(r.getByTestId('rw-lookup'));
    await click(box.getByRole('button', { name: 'More for ZZEE' }));
    await click(box.getByRole('button', { name: 'Re-pin' }));
    await click(box.getByRole('button', { name: 'Re-pin' }));
    expect(posts()[0].body).toEqual({ act: 'add', symbol: 'ZZEE', group: 'sensors', reason: 'reason of ZZEE' });
    expect(gets()[2].get('symbol')).toBe('ZZEE');
    expect(box.getByTestId('rw-said').textContent).toBe('Pinned again (served).');      // it stays there: the card in Find is still here
    expect(r.queryByTestId('rw-group-said')).toBeNull();
  });
});

describe('every control can be named and reached', () => {
  it('each input has a label; each heading is a button that controls its body', async () => {
    const r = await mount();
    await click(r.getByRole('button', { name: '＋ Add' }));
    for (const el of Array.from(r.container.querySelectorAll('input, select, textarea'))) expect((el as HTMLInputElement).labels!.length).toBe(1);
    for (const k of ['sensors', 'named']) expect(document.getElementById(head(r, k).getAttribute('aria-controls')!)).not.toBeNull();
    for (const b of Array.from(r.container.querySelectorAll('button'))) expect(b.type).toMatch(/^(button|submit)$/);
  });
});

describe('the sources', () => {
  const FILES = ['lib/researchWatch.ts', 'components/ResearchWatchTab.tsx', 'components/ResearchWatchCard.tsx', 'components/ResearchWatchEdit.tsx'];
  const read = async (rel: string): Promise<string> => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    return (mod?.default || mod).readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/${rel}`, 'utf8');
  };

  it('NEG: no address of a person, no access rule, no timer, no delete, no typed limit, no sum on a market figure, no banned word', async () => {
    let post = 0;
    const hits: string[] = [];
    for (const f of FILES) {
      const src = await read(f);
      const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
      expect(src.length, f).toBeGreaterThan(500);
      const none = (text: string, ...res: RegExp[]) => { for (const re of res) { const m = re.exec(text); if (m) hits.push(`${f}: ${m[0]}`); } };
      none(src, /[\w.]+@[\w-]+\.\w+|is_admin|is_primary_admin|useCurrentUser/, /setInterval|setTimeout|dangerouslySetInnerHTML|localStorage/,
        /['"](?:DELETE|PUT|PATCH)['"]/, /\b(?:buy|enter|position|bounce)\b/i);
      none(code, /\b(?:280|500|200|4096|20|15|6)\b(?! days)/, /\.sort\(|\.reverse\(/,
        /\b(?:price|mean|value|ratio|discount\w*|score|market_cap|adr\w*|pct|active|archived|total)\)?\s*[*/+-]\s+[\w(]/);
      post += (src.match(/method: 'POST'/g) ?? []).length;
    }
    expect(hits).toEqual([]);
    expect(post).toBe(1);
    expect(await read('components/ResearchWatchTab.tsx')).toContain('No house chips on this tab');
    expect(await read('components/ResearchWatchTab.tsx')).toContain('the served order orders this list');
    expect(await read('components/ResearchWatchCard.tsx')).toContain('showWatchlist={false}');
  });

  it('phone width: one column, wrapped controls, and only the table box scrolls sideways', async () => {
    const css = await read('styles/researchWatch.css');
    expect(css).toMatch(/@media \(max-width: 430px\)/);
    expect(css).not.toMatch(/overflow-x|positive|22c55e|\bgreen\b/);
    expect(css).toMatch(/\.rw-table tr > :first-child \{ position: sticky; left: 0/);
    expect(css).toMatch(/\.rw-table tbody th \{[^}]*white-space: normal/);        // or a long name runs over the next column
    expect(await read('styles/analystTargets.css')).toMatch(/\.att-table-wrap \{[^}]*overflow-x: auto/);
  });
});

it('the loaded tab is not left busy', async () => {
  const r = await mount();
  await waitFor(() => expect(board(r).getAttribute('aria-busy')).toBe('false'));
});
