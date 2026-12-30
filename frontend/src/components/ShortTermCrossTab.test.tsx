/* ShortTermCrossTab — states, filters, sort, words and the phone (spec st_cross rev 2 §3.9, WP-4, 2026-12-30). The served fixture
 * runs in ShortTermCrossTab.fixture.test.tsx. Fetch is stubbed; symbols are synthetic. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ShortTermCrossTab from './ShortTermCrossTab';
import { STC_BANNER } from '../lib/shortTermCross';

type P = Record<string, any>;
const row = (symbol: string, at: P = {}, rest: P = {}): P => ({
  symbol, name: `${symbol} Inc`, industry: '28', close: 10, adv50: 5e6, adr20: 3, crosses: { x930: { date: '2026-12-28', ago: 1 }, x921: null },
  at_cross: {
    pair: 'x930', slope: { 9: 0.3, 21: 0.2, 30: 0.1, 50: -0.01 }, both_rising: true, all_rising: false, spread_pct: 0.8, spread_back_pct: 1.2,
    spread_state: 'narrowing', macd_line: 0.1, macd_state: 'above', vs_qqq: 1.1, vs_industry: -2, ...at,
  },
  pullback: { state: 'none_yet', date: null, ago: null, failing: ['stack', 'touch'] }, arms: ['x930'], aggressive: null, ...rest,
});
const BASE: P = {
  status: 'ready', key: 'short_term_cross', label: '✂️ Short-Term Cross', as_of: '2026-12-29', expected_as_of: '2026-12-29', built_at: '2026-12-29T16:20:00-05:00',
  banner: STC_BANNER, params: { fast: 9, slow: 30, slow_alt: 21, k: 5, rs_sessions: 21, window: 5, cuts: null },
  counts: { scanned: 40, listed: 3, dropped: { shell: 3, stale: 0 } }, measured: null,
  rows: [row('ZZA'), row('ZZB', { vs_qqq: null, spread_pct: null, spread_back_pct: null, spread_state: 'unknown' }, { name: null }), row('ZZC', { vs_qqq: 9 })],
};
const flush = () => act(async () => { for (let i = 0; i < 8; i += 1) await Promise.resolve(); });

/** Answers in turn; the last one stays. An Error rejects, a number is that HTTP status. */
async function mount(...answers: unknown[]) {
  let n = 0;
  const get = vi.fn(async (_u: RequestInfo | URL, _i?: RequestInit) => {
    const a = answers[Math.min(n, answers.length - 1)];
    n += 1;
    if (a instanceof Error) throw a;
    return { ok: typeof a !== 'number', status: typeof a === 'number' ? a : 200, json: async () => JSON.parse(JSON.stringify(a)) } as unknown as Response;
  });
  vi.stubGlobal('fetch', get);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=short_term_cross']}><ShortTermCrossTab /></MemoryRouter>);
  await flush();
  return { r, get, board: () => r.container.querySelector('.stc-board') as HTMLElement };
}
const tap = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };
const drawn = (el: HTMLElement) => [...el.querySelectorAll('tbody tr')].map((x) => x.getAttribute('data-testid')!.slice('stc-row-'.length));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('states', () => {
  it('one GET of the route, with the banner and the rows in the served order', async () => {
    const { get, r, board } = await mount(BASE);
    expect(get).toHaveBeenCalledTimes(1);
    expect(String(get.mock.calls[0][0])).toMatch(/\/chart-maps\/short-term-cross$/);
    expect(get.mock.calls[0][1]).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(board().dataset.state).toBe('ready');
    expect(r.getByTestId('stc-banner').textContent).toBe(STC_BANNER);
    expect(drawn(board())).toEqual(['ZZA', 'ZZB', 'ZZC']);
    expect(r.getByTestId('stc-order').textContent).toContain('The order is not measured.');
  });
  it('NEGATIVE off: one line, no banner, no table, no filter', async () => {
    const { r, board } = await mount({ status: 'off' });
    expect(board().textContent).toBe('This view is off.');
    expect(r.queryByRole('button')).toBeNull();
  });
  it('building says so, asks nothing on its own, and Check again reads once more', async () => {
    const { r, get, board } = await mount({ ...BASE, status: 'building', as_of: null, counts: null, rows: [] }, BASE);
    expect(board().dataset.state).toBe('building');
    expect(board().textContent).toContain('being built');
    expect(r.queryByRole('table')).toBeNull();
    expect(get).toHaveBeenCalledTimes(1);
    await tap(r.getByText('Check again'));
    expect(get).toHaveBeenCalledTimes(2);
    expect(drawn(board())).toHaveLength(3);
  });
  it.each([['a served error', { ...BASE, status: 'error', as_of: null, counts: null, rows: [] }], ['HTTP 500', 500], ['no network', new Error('x')], ['not an answer', {}], ['ready without rows', { ...BASE, rows: null }]])(
    'NEGATIVE %s is an error, never "no name crossed"', async (_w, answer) => {
      const { r, board } = await mount(answer);
      expect(board().dataset.state).toBe('error');
      expect(r.getByRole('alert').textContent).toContain('could not be read');
      expect(board().textContent).not.toMatch(/No name crossed|0 of 0/);
      expect(r.getByTestId('stc-banner').textContent).toBe(STC_BANNER);
    });
  it('an older list says its own date; a failed new read keeps it and says so', async () => {
    const { r, board } = await mount({ ...BASE, as_of: '2026-12-28' }, 500);
    expect(r.getByTestId('stc-as-of').textContent).toContain('12-28');
    expect(r.getByTestId('stc-late').textContent).toContain('12-29');
    await tap(r.getByText('Check again'));
    expect(r.getByTestId('stc-unread')).toBeTruthy();
    expect(drawn(board())).toHaveLength(3);
  });
  it('a list with no name says so', async () => {
    const { r, board } = await mount({ ...BASE, rows: [] });
    expect(board().textContent).toContain('No name crossed in this window.');
    expect(r.queryByRole('table')).toBeNull();
  });
});

describe('the banner', () => {
  it.each(['ready', 'building', 'error'])('NEGATIVE cannot be dismissed while measured is null (%s)', async (status) => {
    const { r } = await mount({ ...BASE, status });
    const b = r.getByTestId('stc-banner');
    expect(b.closest('details')).toBeNull();
    expect(within(b).queryByRole('button')).toBeNull();
    expect(r.queryByRole('button', { name: /dismiss|^close|hide|got it/i })).toBeNull();
    fireEvent.click(b);
    fireEvent.keyDown(b, { key: 'Escape' });
    expect(r.getByTestId('stc-banner').textContent).toBe(STC_BANNER);
  });
  it('NEGATIVE an answer that lost its banner still shows one', async () => {
    const { r } = await mount({ ...BASE, banner: null });
    expect(r.getByTestId('stc-banner').textContent).toBe(STC_BANNER);
  });
  it('the served line of a measured list is shown as it is', async () => {
    const { r } = await mount({ ...BASE, banner: 'Measured: not shown.', measured: { line: 'Measured: not shown.' } });
    expect(r.getByTestId('stc-banner').textContent).toBe('Measured: not shown.');
  });
});

describe('filters and sort', () => {
  it('every filter starts off, and the counts say what is hidden', async () => {
    const { r, board } = await mount(BASE);
    const chips = within(r.getByTestId('stc-filters')).getAllByRole('button');
    expect(chips.map((c) => c.textContent)).toEqual(['9×30 only', '9×21 only', 'Both EMAs rising', 'MACD line above 0', 'Stronger than QQQ',
      'Stronger than its industry', 'Healthy pullback', '9/21/50 spread shrinking', '9, 21 and 50 all rising']);
    expect(chips.every((c) => c.getAttribute('aria-pressed') === 'false')).toBe(true);
    expect((r.getByLabelText(/spread at most/) as HTMLInputElement).value).toBe('');
    expect(r.getByTestId('stc-shown').textContent).toBe('3 of 3 shown, 0 hidden by the filters.');
    await tap(r.getByText('Stronger than QQQ'));
    expect(drawn(board())).toEqual(['ZZA', 'ZZC']);                       // ZZB is unknown: it does not pass
    expect(r.getByTestId('stc-shown').textContent).toBe('2 of 3 shown, 1 hidden by the filters.');
    await tap(r.getByText('Stronger than QQQ'));
    expect(drawn(board())).toHaveLength(3);
  });
  it('the two pairs take turns', async () => {
    const { r, board } = await mount(BASE);
    await tap(r.getByText('9×30 only'));
    expect(drawn(board())).toHaveLength(3);
    await tap(r.getByText('9×21 only'));
    expect(r.getByText('9×30 only').getAttribute('aria-pressed')).toBe('false');
    expect(board().textContent).toContain('The filters hide every name.');
  });
  it('the spread box filters; NEGATIVE empty is no filter and a bad number says so', async () => {
    const { r, board } = await mount(BASE);
    const box = r.getByLabelText(/spread at most/);
    fireEvent.change(box, { target: { value: '1' } });
    expect(drawn(board())).toEqual(['ZZA', 'ZZC']);
    fireEvent.change(box, { target: { value: 'abc' } });
    expect(drawn(board())).toHaveLength(3);
    expect(box.getAttribute('aria-invalid')).toBe('true');
    expect(board().textContent).toContain('Not a number');
    fireEvent.change(box, { target: { value: '' } });
    expect(drawn(board())).toHaveLength(3);
    expect(board().textContent).not.toContain('Not a number');
  });
  it('a header sorts, sorts back, and returns to the served order; a missing value stays last', async () => {
    const { r, board } = await mount(BASE);
    const head = r.getByRole('button', { name: /Over QQQ/ });
    await tap(head);
    expect(drawn(board())).toEqual(['ZZC', 'ZZA', 'ZZB']);
    expect(head.closest('th')!.getAttribute('aria-sort')).toBe('descending');
    await tap(head);
    expect(drawn(board())).toEqual(['ZZA', 'ZZC', 'ZZB']);
    expect(r.getByTestId('stc-order').textContent).toContain('The order is not measured.');
    await tap(head);
    expect(drawn(board())).toEqual(['ZZA', 'ZZB', 'ZZC']);
  });
});

describe('the row', () => {
  it('every ticker opens its SEPA page, QQQ too', async () => {
    const { r, board } = await mount(BASE);
    for (const s of ['ZZA', 'ZZB', 'ZZC', 'QQQ']) expect(r.getByText(s).closest('a')!.getAttribute('href')).toMatch(new RegExp(`^/sepa/${s}(\\?|$)`));
    expect(board().querySelectorAll('.tk-link')).toHaveLength(4);
  });
  it('NEGATIVE what is missing reads unknown, never 0, null or NaN', async () => {
    const empty = { symbol: 'ZZN', crosses: {}, at_cross: {}, pullback: {} };
    const { r } = await mount({ ...BASE, rows: [empty] });
    const cells = [...r.getByTestId('stc-row-ZZN').querySelectorAll('td')].map((c) => c.textContent);
    expect(cells).toEqual(['none recent', 'none recent', 'unknown', 'unknownsteep: cut-off not set', '21: unknown30: unknown50: unknown', 'both: unknown9, 21, 50: unknown',
      'unknownunknown', 'unknown', 'unknown', 'unknown', 'no industry', 'unknown', 'unknown', 'unknown']);
    expect(r.getByTestId('stc-row-ZZN').textContent).toContain('name unknown');
  });
  it('the pullback: a date, what is missing, or lost', async () => {
    const p = (state: string, rest: P = {}) => ({ pullback: { state, date: null, ago: null, failing: [], ...rest } });
    const { r } = await mount({ ...BASE, rows: [row('ZZA'), row('ZZS', {}, p('signal', { date: '2026-12-29', ago: 0 })), row('ZZL', {}, p('cross_lost')), row('ZZU', {}, p('unknown'))] });
    const cell = (s: string) => r.getByTestId(`stc-row-${s}`).querySelector('[data-col="pullback"]')!;
    expect(cell('ZZA').querySelectorAll('li')).toHaveLength(2);
    expect([cell('ZZS').textContent, cell('ZZL').textContent, cell('ZZU').textContent]).toEqual(['12-29last close', 'cross lost', 'unknown']);
  });
  it('steep only from the served answer', async () => {
    const { r } = await mount({ ...BASE, rows: [row('ZZA', {}, { aggressive: true }), row('ZZB', {}, { aggressive: false }), row('ZZC')] });
    const cell = (s: string) => r.getByTestId(`stc-row-${s}`).querySelector('[data-col="slope"] small')!.textContent;
    expect([cell('ZZA'), cell('ZZB'), cell('ZZC')]).toEqual(['steep', 'not steep', 'steep: cut-off not set']);
  });
});

describe('words, tone and the phone', () => {
  it('NEGATIVE no word of a trade, an edge or a bounce', async () => {
    const { board } = await mount({ ...BASE, rows: [row('ZZA'), row('ZZS', {}, { pullback: { state: 'signal', date: '2026-12-29', ago: 0 } })] });
    expect(board().textContent).not.toMatch(/\b(buy|sell|long|short(?!-)|entry|enter|green|signal|edge|win|bounce|A\+|alert)\b/i);
  });
  it('the fold says how the list is read and what was left out', async () => {
    const { r } = await mount(BASE);
    const fold = r.getByTestId('stc-fold') as HTMLDetailsElement;
    expect(fold.open).toBe(false);
    expect(fold.textContent).toContain('EMA9 closed over its EMA30 or its EMA21');
    expect(fold.textContent!.replace(/\s+/g, ' ')).toContain('Who counts (type, price, dollars traded, enough bars) is read at the last close, not on the cross day.');
    expect(r.getByTestId('stc-dropped').textContent).toBe('3: blank-check company');
  });
  it('430 px: the filters wrap, the table scrolls in its own box, and no tone calls a value good or bad', async () => {
    const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
    const [fs, path, url] = await Promise.all([import(/* @vite-ignore */ NODE.fs), import(/* @vite-ignore */ NODE.path), import(/* @vite-ignore */ NODE.url)]);
    const css: string = fs.readFileSync(path.resolve(path.dirname(url.fileURLToPath(import.meta.url)), '../styles/shortTermCross.css'), 'utf8');
    const rule = (sel: string) => css.slice(css.indexOf(`${sel} {`), css.indexOf('}', css.indexOf(`${sel} {`)));
    expect(rule('.stc-board')).toMatch(/min-width: 0/);
    expect(rule('.stc-filters')).toMatch(/flex-wrap: wrap/);
    expect(rule('.stc-wrap')).toMatch(/max-width: 100%; overflow-x: auto/);
    expect(css).not.toMatch(/--positive|--negative|green|22c55e|ef4444/i);
    const { board } = await mount(BASE);
    expect(board().querySelector('table')!.parentElement!.className).toBe('stc-wrap');
    expect(board().querySelectorAll('[style]')).toHaveLength(0);
  });
});
