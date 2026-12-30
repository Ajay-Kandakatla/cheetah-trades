/* "Top 10 to watch" (brief top10 2026-12-25, stages 1 and 2). Rows are synthetic: made-up tickers and prices. jsdom has no
 * layout, so the phone checks are DOM guards plus a stubbed matchMedia. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import SRC from './AntonacciTop10.tsx?raw';
import {
  AntonacciTop10, TOP10_NONE_LEFT, TOP10_NOT_READ, TOP10_STACK_MQ, TOP10_WORDS, heldWords, parseTopWatch, tagPill, tagWords, type AntTopRow, type AntTopWatch,
} from './AntonacciTop10';
import { dashCases } from './__fixtures__/antonacciDashWorld';
import { cssProblems } from '../test/antonacciCss';

const row = (rank: number, symbol: string, over: Partial<AntTopRow> = {}): AntTopRow => ({
  rank, symbol, group: 'Biotech', fund: 'XBI', group_note: 'our industry label, not the fund\'s verified holdings', close: 50.6, buy_above: 53.15, stop: 49.23, risk_pct: 7.4, to_go_pct: 5.04,
  mom_12_1: 0.4, setup: 'Five-week base', setup_state: 'ready', status: 'ready', missing: null, deal_ok: false,
  deal_text: 'deal not checked', split_ok: false, split_text: 'split history not proven',
  tag: 'Check deal', holding: ['setup done', 'deal not checked', 'splits not proven'], ...over,
});
const reply = (rows: AntTopRow[], over: Partial<AntTopWatch> = {}): AntTopWatch => ({
  as_of: '2026-12-24', rows, market: { state: 'correction', text: 'Market in correction: wait. Watch only.' }, text: null, ...over,
});
/* served order is deliberately not alphabetical and not by any number on the row */
const THREE = [row(1, 'ZZTA'), row(2, 'AATB'), row(3, 'MMTC', { status: 'almost', missing: 'under a falling 200-day', group: 'Cybersecurity', fund: 'BUG',
  holding: ['under a falling 200-day', 'deal not checked'] })];
/* every input known: the only row that may read Ready */
const GOOD: Partial<AntTopRow> = { deal_ok: true, deal_text: 'no deal found as of 12-25', split_ok: true, split_text: 'split history proven', tag: 'Ready', holding: ['setup done'] };
const CLEAR: Partial<AntTopWatch> = { market: { state: 'not_correction', text: 'Market not in correction. Watch only.' } };

function screenIs(phone: boolean) {
  const subs = new Set<() => void>();
  const mq = {
    matches: phone, media: TOP10_STACK_MQ,
    addEventListener: (_: string, f: () => void) => subs.add(f), removeEventListener: (_: string, f: () => void) => subs.delete(f),
  };
  vi.stubGlobal('matchMedia', vi.fn(() => mq));
  return { turn: (p: boolean) => act(() => { mq.matches = p; subs.forEach((f) => f()); }), subs };
}
const mount = (top: unknown, onOpen?: (s: string) => React.ReactNode, more: Partial<Parameters<typeof AntonacciTop10>[0]> = {}) =>
  render(<MemoryRouter><AntonacciTop10 top={top} onOpen={onOpen} {...more} /></MemoryRouter>);
const tones = () => Array.from(screen.getByTestId('ant-top10').querySelectorAll('[data-ant-tone]')).map((e) => e.getAttribute('data-ant-tone'));
const symbols = () => screen.getAllByTestId('sst-detail-link').map((a) => a.textContent);
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('desktop table', () => {
  it('title, one line that says what it is, one market line, the eleven columns, one footer, and no other words', () => {
    mount(reply(THREE));
    expect(screen.getByTestId('ant-top10-what').textContent).toBe('Strongest stocks in trending funds, closest to a complete setup first.');
    expect(Array.from(screen.getByTestId('ant-top10').children).map((c) => c.getAttribute('data-testid') ?? c.tagName))
      .toEqual(['H3', 'ant-top10-what', 'ant-top10-market', 'DIV', 'ant-top10-footer']);
    expect(screen.getByRole('heading').textContent).toBe('Top 10 to watch');
    expect(screen.getByTestId('ant-top10-market').textContent).toBe('Market in correction: wait. Watch only.');
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent))
      .toEqual(['#', 'Ticker', '12-1 vs SPY', 'Close', 'Daily EMA 9 · 12-24', 'Daily EMA 21 · 12-24', 'Buy above', 'Stop', 'Risk', 'To go', 'Status']);
    expect(screen.getByTestId('ant-top10-footer').textContent).toBe('Research, not tested. Not a buy list.');
  });
  it('prints the served values; percents are not multiplied again', () => {
    mount(reply(THREE));
    const cells = within(screen.getByTestId('ant-top10-ZZTA')).getAllByRole('cell').map((c) => c.textContent);
    expect(cells).toEqual(['▸ 1', 'ZZTABiotech', '+40.0%SPY not served', '50.60', '—not served', '—not served', '53.15', '49.23', '7.4%', '5.0%', 'Check dealsetup done · deal not checked · splits not proven']);
    const almost = within(screen.getByTestId('ant-top10-MMTC')).getAllByRole('cell').map((c) => c.textContent);
    expect(almost[1]).toBe('MMTCCybersecurity');
    expect(almost[10]).toBe('Check dealunder a falling 200-day · deal not checked');
  });
  it('N: keeps the served order, never alphabetical', () => {
    mount(reply(THREE));
    expect(symbols()).toEqual(['ZZTA', 'AATB', 'MMTC']);
  });
  it('N: three names are three rows, not padded to ten; eleven served are cut to ten', () => {
    mount(reply(THREE));
    expect(screen.getAllByTestId('ant-top10-tag')).toHaveLength(3);
    cleanup();
    mount(reply(Array.from({ length: 11 }, (_, i) => row(i + 1, `T${i}X`))));
    expect(symbols()).toHaveLength(10);
    expect(symbols()).not.toContain('T10X');
  });
  it('N: NaN, Infinity and null never reach the page as numbers', () => {
    mount(reply([row(1, 'BADN', { close: NaN, buy_above: null, stop: Infinity, risk_pct: NaN, to_go_pct: null })]));
    const text = screen.getByTestId('ant-top10-BADN').textContent!;
    expect(text).not.toMatch(/NaN|Infinity|null|undefined/);
    expect(text.match(/n\/a/g)).toHaveLength(5);
  });
  it('N: the table never takes the app-wide 1400 px floor (styles.css `table`), which pushed "Holding it back" off screen', () => {
    mount(reply(THREE));
    const t = screen.getByTestId('ant-top10-table');
    expect([t.style.minWidth.replace('px', ''), t.style.width]).toEqual(['0', '100%']);
  });
  it('N: no price or percent breaks across two lines; the words still wrap', () => {
    mount(reply(THREE));
    const tds = Array.from(screen.getByTestId('ant-top10-table').querySelectorAll('tbody tr')[0].querySelectorAll('td'));
    expect(tds.map((td) => td.style.whiteSpace)).toEqual(['', '', 'nowrap', 'nowrap', 'nowrap', 'nowrap', 'nowrap', 'nowrap', 'nowrap', 'nowrap', '']);
  });
  it('N: an unknown status is never called Ready', () => {
    mount(reply([row(1, 'ODDS', { ...GOOD, status: 'watch' as never })], CLEAR));
    expect(screen.getByTestId('ant-top10-tag').textContent).toBe('Status not known');
  });
  it('N: no market text reads as not known, never as clear', () => {
    mount(reply(THREE, { market: null }));
    expect(screen.getByTestId('ant-top10-market').textContent).toBe('Market state not known: watch only.');
  });
});

describe('empty and broken replies', () => {
  it('empty = the one served reason, no table, no market line', () => {
    mount(reply([], { text: 'SPY history not known.' }));
    expect(screen.getByTestId('ant-top10-empty').textContent).toBe('SPY history not known.');
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.queryByTestId('ant-top10-market')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });
  it('a retry handed in is a button beside the reason; N: none without it, and none beside a list or an error', () => {
    const retry = vi.fn();
    const show = (top: unknown, r?: () => void) => { cleanup(); render(<MemoryRouter><AntonacciTop10 top={top} onRetry={r} /></MemoryRouter>); };
    show(reply([], { text: 'still building' }), retry);
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(retry).toHaveBeenCalledTimes(1);
    show(reply([], { text: 'still building' }));
    expect(screen.queryByRole('button')).toBeNull();
    show(reply(THREE), retry);
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
    show(null, retry);
    expect(screen.queryByRole('button')).toBeNull();
  });
  it('N: empty with no reason says so', () => {
    mount(reply([]));
    expect(screen.getByTestId('ant-top10-empty').textContent).toBe(TOP10_WORDS.no_reason);
  });
  it.each([
    ['undefined', undefined], ['null', null], ['a list', []], ['no rows', { text: 'x' }], ['rows not a list', { rows: {} }],
    ['a null row', { rows: [row(1, 'GOOD'), null] }], ['a row with no symbol', { rows: [{ ...row(1, 'GOOD'), symbol: '' }] }],
    ['a row with no rank', { rows: [{ ...row(1, 'GOOD'), rank: null }] }],
  ])('N: %s is an error, never an empty list', (_n, bad) => {
    expect(parseTopWatch(bad)).toBeNull();
    mount(bad);
    expect(screen.getByRole('alert').textContent).toBe(TOP10_WORDS.error);
    expect(screen.queryByTestId('ant-top10-empty')).toBeNull();
    expect(screen.queryAllByTestId('sst-detail-link')).toHaveLength(0);
  });
});

describe.each([['desktop', false], ['phone', true]])('opening a row on %s', (_n, phone) => {
  it('a row tap calls onOpen with that symbol, shows its chart and its deal and split words; a second tap closes', () => {
    screenIs(phone);
    const onOpen = vi.fn((s: string) => <div data-testid="chart">{s} chart</div>);
    mount(reply(THREE), onOpen);
    expect(onOpen).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('ant-top10-AATB'));
    expect(new Set(onOpen.mock.calls.map((c) => c[0]))).toEqual(new Set(['AATB']));
    expect(screen.getByTestId('chart').textContent).toBe('AATB chart');
    expect(screen.getByTestId('ant-top10-open-AATB').textContent)
      .toContain('Five-week base · fund XBI (our industry label, not the fund\'s verified holdings) · deal not checked · split history not proven');
    fireEvent.click(screen.getByTestId('ant-top10-AATB'));
    expect(screen.queryByTestId('chart')).toBeNull();
  });
  it('one row is open at a time; the button toggles once and says so', () => {
    screenIs(phone);
    mount(reply(THREE), (s) => <div data-testid="chart">{s}</div>);
    fireEvent.click(screen.getByTestId('ant-top10-toggle-ZZTA'));
    expect(screen.getByTestId('ant-top10-toggle-ZZTA').getAttribute('aria-expanded')).toBe('true');
    fireEvent.click(screen.getByTestId('ant-top10-toggle-MMTC'));
    expect(screen.getAllByTestId('chart').map((c) => c.textContent)).toEqual(['MMTC']);
    expect(screen.getByTestId('ant-top10-toggle-ZZTA').getAttribute('aria-expanded')).toBe('false');
  });
  it('N: a tap on the ticker or inside the open chart does not toggle the row', () => {
    screenIs(phone);
    const onOpen = vi.fn(() => <div data-testid="chart">c</div>);
    mount(reply(THREE), onOpen);
    const link = screen.getAllByTestId('sst-detail-link')[0];
    expect(link.getAttribute('href')).toContain('/sepa/ZZTA');
    fireEvent.click(link);
    expect(onOpen).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('ant-top10-ZZTA'));
    fireEvent.click(screen.getByTestId('chart'));
    expect(screen.getByTestId('chart')).toBeTruthy();
  });
  it('N: the closed row does not name the fund; a row with no note prints the fund alone', () => {
    screenIs(phone);
    mount(reply([row(1, 'ZZTA', { group_note: null })]));
    expect(screen.getByTestId('ant-top10-ZZTA').textContent).not.toContain('XBI');
    fireEvent.click(screen.getByTestId('ant-top10-ZZTA'));
    expect(screen.getByTestId('ant-top10-open-ZZTA').textContent).toContain('· fund XBI · deal');
  });
  it('without onOpen a row still opens its words', () => {
    screenIs(phone);
    mount(reply(THREE));
    fireEvent.click(screen.getByTestId('ant-top10-ZZTA'));
    expect(screen.getByTestId('ant-top10-open-ZZTA').textContent).toContain('deal not checked');
  });
});

describe.each([['desktop', false], ['phone', true]])('what the closed row says on %s', (_n, phone) => {
  const text = (over: Partial<AntTopRow>) => {
    screenIs(phone);
    mount(reply([row(1, 'ZZTA', over)]));
    return screen.getByTestId('ant-top10-ZZTA').textContent!;
  };
  it.each(['Check deal', 'Watch only', 'Almost'])('prints the one served tag: %s', (tag) => {
    text({ tag });
    expect(screen.getAllByTestId('ant-top10-tag').map((x) => x.textContent)).toEqual([tag]);
  });
  it('N: an open deal or split is said before any tap, and the setup still says where it stands', () => {
    const t = text({});
    expect(t).toContain('setup done · deal not checked · splits not proven');
    expect(t).not.toContain('Ready');
    expect(screen.queryByTestId('ant-top10-open-ZZTA')).toBeNull();
  });
  it('the long deal sentence is short on the closed row and whole in the opened one', () => {
    const long = 'deal not checked: the review of 12-25 cannot be dated against this setup (no pivot date)';
    expect(text({ deal_text: long })).not.toContain('cannot be dated');
    fireEvent.click(screen.getByTestId('ant-top10-ZZTA'));
    expect(screen.getByTestId('ant-top10-open-ZZTA').textContent).toContain(long);
  });
  it('Ready shows when the row and the market line agree with it, with nothing else held back', () => {
    screenIs(phone);
    mount(reply([row(1, 'ZZTA', GOOD)], CLEAR));
    const pill = screen.getByTestId('ant-top10-tag');
    expect([pill.textContent, pill.dataset.antTone]).toEqual(['Setup ready · watch only', 'setup']);
    expect(tones()).not.toContain('good');
    expect(screen.getByTestId('ant-top10-ZZTA').textContent!).toMatch(/setup done$/);
  });
  it('the caution is a short word at the end', () => {
    expect(text({ holding: ['setup done', 'RS 65'] })).toMatch(/setup done · RS 65$/);
  });
  it.each([[undefined], [null], [[]], ['setup done'], [[null, 3, ' ']]])('N: holding %j reads not known, never clear', (holding) => {
    expect(text({ holding: holding as never })).toMatch(/not known$/);
  });
  it('N: a row that already broke out says so and never prints a negative distance', () => {
    const t = text({ setup_state: 'buy_ready', to_go_pct: -0.97 });
    expect(t).toContain('broke out');
    expect(t).not.toMatch(/-\s?\d|0\.97|1\.0%/);
    cleanup();
    expect(text({ setup_state: 'ready', to_go_pct: 2 })).not.toContain('broke out');
  });
});

describe('N: a served "Ready" that its own row or the market does not back is never printed', () => {
  it.each<[string, Partial<AntTopRow>, string | null | undefined]>([
    ['deal not checked', { deal_ok: false }, 'not_correction'], ['deal not said', { deal_ok: undefined }, 'not_correction'],
    ['deal said in words', { deal_ok: 'yes' as never }, 'not_correction'], ['splits not proven', { split_ok: false }, 'not_correction'],
    ['splits not said', { split_ok: null }, 'not_correction'], ['almost', { status: 'almost' }, 'not_correction'],
    ['correction', {}, 'correction'], ['market unknown', {}, 'unknown'], ['market not served', {}, undefined],
  ])('%s', (_n, over, market) => {
    expect(tagWords(row(1, 'ZZTA', { ...GOOD, ...over }), market)).toBe('Status not known');
  });
  it('and an unknown or missing tag is not printed as it came', () => {
    for (const tag of [undefined, null, '', 'ready', 'Buy now']) expect(tagWords(row(1, 'ZZTA', { ...GOOD, tag }), 'not_correction')).toBe('Status not known');
    expect(tagWords(row(1, 'ZZTA', GOOD), 'not_correction')).toBe('Ready');
  });
});

describe('430 px', () => {
  it('stacked rows carry every field, with no table', () => {
    screenIs(true);
    mount(reply(THREE));
    expect(screen.queryByRole('table')).toBeNull();
    expect(symbols()).toEqual(['ZZTA', 'AATB', 'MMTC']);
    const t = screen.getByTestId('ant-top10-MMTC').textContent!;
    for (const w of ['3', 'MMTC', 'Check deal', 'Cybersecurity', '+40.0%SPY not served', 'Close50.60', 'Buy above53.15', 'Stop49.23', 'Risk7.4%', 'To go5.0%', 'Holding it back: under a falling 200-day · deal not checked']) expect(t).toContain(w);
  });
  it('N: no box refuses to shrink or wrap', () => {
    screenIs(true);
    mount(reply([row(1, 'LONG', { group: 'G'.repeat(200), holding: ['M'.repeat(200)], tag: 'Watch only' })]));
    const els = Array.from(screen.getByTestId('ant-top10').querySelectorAll<HTMLElement>('*'));
    for (const el of els) {
      expect(el.style.whiteSpace).not.toBe('nowrap');
      expect(el.style.width).toBe('');
      if (el.parentElement?.style.display === 'grid') {
        expect([el.style.minWidth.replace('px', ''), el.style.maxWidth, el.style.overflowWrap]).toEqual(['0', '100%', 'anywhere']);
      }
    }
  });
  it('turning the phone switches layout and the listener is removed', () => {
    const s = screenIs(true);
    const { unmount } = mount(reply(THREE));
    s.turn(false);
    expect(screen.getByRole('table')).toBeTruthy();
    unmount();
    expect(s.subs.size).toBe(0);
  });
});

describe('watch only', () => {
  it('N: the source has no fetch, order, alert, push or seat code, and no banned word', () => {
    const code = SRC.replace(/\/\*[\s\S]*?\*\//g, '');
    expect(code).not.toMatch(/fetch\(|useAntonacci|\/api\/|placeOrder|subscribe|pushKind|watchlist|gajjala/i);
    expect(SRC).not.toMatch(/bounce/i);
    const imports = Array.from(code.matchAll(/from '([^']+)'/g)).map((m) => m[1]);
    expect(imports).toEqual(['react', './AntonacciParts', './BrokenTrendSection', './SymbolLink', '../lib/antonacci', '../lib/antonacciView', '../lib/useSort']);
    expect(code).not.toMatch(/\.sort\(|localStorage/);
  });
  it('N: the only buttons are the two column sorts and the row toggles', () => {
    mount(reply(THREE));
    expect(screen.getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual(['Sort by Daily EMA 9', 'Sort by Daily EMA 21', 'ZZTA details', 'AATB details', 'MMTC details']);
  });
});

/* ── the dashboard look (spec antonacci-dash rev 2, 2026-12-29) ─────────────────────────────────────────────────────────── */
const GROUPS = { groups: [{ group: 'Biotech', spy_12_1: 0.06 }, { group: 'Cybersecurity', spy_12_1: 0.06 }] };
const COUNTS = { pool_n: 300, n_ready: 7, n_almost: 8 };

describe('the status pill', () => {
  it.each<[string, Partial<AntTopRow>, Partial<AntTopWatch>, unknown[]]>([
    ['Ready, setup done', { ...GOOD }, CLEAR, ['Setup ready · watch only', 'setup', '◆', false]],
    ['Ready, already broke out', { ...GOOD, setup_state: 'buy_ready' }, CLEAR, ['Broke out · watch only', 'setup', '▲', true]],
    ['Almost', { tag: 'Almost' }, CLEAR, ['Almost', 'warn', '◐', false]],
    ['Watch only', { tag: 'Watch only' }, CLEAR, ['Watch only', 'warn', '○', false]],
    ['Check deal', { tag: 'Check deal' }, CLEAR, ['Check deal', 'warn', '?', false]],
    ['N: a served Ready its row does not back', { tag: 'Ready' }, CLEAR, ['Status not known', 'none', '–', false]],
    ['N: a served Ready in a correction', { ...GOOD }, {}, ['Status not known', 'none', '–', false]],
  ])('%s', (_n, over, top, want) => {
    mount(reply([row(1, 'ZZTA', over)], top));
    const p = screen.getByTestId('ant-top10-tag');
    expect([p.textContent, p.dataset.antTone, p.dataset.icon, p.hasAttribute('data-dashed')]).toEqual(want);
    expect(p.hasAttribute('data-solid')).toBe(false);
    expect(screen.getByTestId('ant-top10-ZZTA').getAttribute('data-ant-tone')).toBe(want[1]);
  });
  it('N: no green for any tag, setup state or market state, in the table or the cards', () => {
    for (const stack of [false, true]) for (const state of ['not_correction', 'correction', 'unknown', undefined]) {
      cleanup();
      screenIs(stack);
      mount(reply(['Ready', 'Almost', 'Watch only', 'Check deal', 'x', null].flatMap((tag, i) => ['ready', 'buy_ready'].map((setup_state, j) =>
        row(i * 2 + j + 1, `T${'ABCDEF'[i]}${'XY'[j]}`, { ...GOOD, tag, setup_state }))).slice(0, 10), { ...GROUPS, market: { state, text: 'words' } }));
      expect(tones().length).toBeGreaterThan(10);
      expect(tones()).not.toContain('good');
      expect(tones()).not.toContain('clear');
    }
  });
  it('N: no case of the made-up world has a green Top 10', () => {
    for (const body of Object.values(dashCases()) as { top_watch?: unknown }[]) {
      if (!body.top_watch) continue;
      cleanup();
      mount(body.top_watch);
      expect(tones()).not.toContain('good');
      expect(screen.getByTestId('ant-top10').textContent).not.toMatch(/NaN|undefined|null|Infinity/);
    }
  });
});

describe('what holds a row back', () => {
  const main = (r: AntTopRow, m?: string) => heldWords(r, m).filter((w) => w.main).map((w) => w.text);
  const DONE = { ...GOOD, tag: 'Watch only', holding: ['setup done', 'RS 65'] };
  it('the first word that is not "setup done" is the bold one; every served word stays, in the served order', () => {
    mount(reply([row(1, 'ZZTA')]));
    const held = screen.getByTestId('ant-top10-held-ZZTA');
    expect(held.textContent).toBe('setup done · deal not checked · splits not proven');
    expect(Array.from(held.querySelectorAll('[data-main]')).map((x) => x.textContent)).toEqual(['deal not checked']);
    expect(Array.from(held.querySelectorAll('[data-done]')).map((x) => x.textContent)).toEqual(['setup done']);
    expect(main(row(1, 'A', { holding: ['setup done'] }), 'not_correction')).toEqual([]);
  });
  it.each([['correction', 'market in correction'], ['unknown', 'market not known'], [undefined, 'market not known']])(
    'only the market stops it (%s): the market is the bold word and the caution stays small', (state, word) => {
      expect(heldWords(row(1, 'A', DONE), state)).toEqual([{ text: word, main: true }, { text: 'setup done', main: false }, { text: 'RS 65', main: false }]);
    });
  it('N: the market is not named when it is clear, or when something else stops the row', () => {
    expect(heldWords(row(1, 'A', DONE), 'not_correction').map((w) => w.text)).toEqual(['setup done', 'RS 65']);
    for (const over of [{ split_ok: false }, { split_ok: null }, { status: 'almost' as const }, { tag: 'Check deal' }]) {
      expect(heldWords(row(1, 'A', { ...DONE, ...over }), 'correction').map((w) => w.text)).toEqual(['setup done', 'RS 65']);
    }
  });
});

describe('12-1 against SPY', () => {
  const cell = () => screen.getByTestId('ant-top10-ZZTA');
  it.each([[0.4, 'ahead', 'ahead of SPY'], [0.01, 'behind', 'behind SPY'], [0.06, 'level', 'level with SPY']])('%s reads %s', (mom, lead, said) => {
    mount(reply([row(1, 'ZZTA', { mom_12_1: mom })], GROUPS));
    const bar = within(cell()).getByRole('img');
    expect(bar.dataset.lead).toBe(lead);
    expect(bar.getAttribute('aria-label')).toMatch(new RegExp(`^12-1 .*, SPY \\+6\\.0%: ${said}$`));
    expect(cell().querySelector('.ant-lead')!.getAttribute('data-lead')).toBe(lead);
  });
  it('N: no SPY for the row\'s own group = the number, no bar, and why; another group\'s SPY is not borrowed', () => {
    mount(reply([row(1, 'ZZTA', { group: 'Water' })], GROUPS));
    expect(within(cell()).queryByRole('img')).toBeNull();
    expect(cell().textContent).toContain('+40.0%SPY not served');
    expect(cell().querySelector('.ant-lead')!.getAttribute('data-lead')).toBe('unknown');
  });
  it.each([[null], [undefined], [NaN], ['0.4']])('N: a 12-1 of %s is n/a with no bar, never 0', (mom) => {
    mount(reply([row(1, 'ZZTA', { mom_12_1: mom as never })], GROUPS));
    expect(within(cell()).queryByRole('img')).toBeNull();
    expect(cell().querySelector('.ant-lead')!.textContent).toBe('n/a');
    expect(cell().textContent).not.toContain('SPY not served');
  });
  it.each([[null], [{}], ['x'], [[null, 3]]])('N: groups of %j break nothing', (groups) => {
    mount(reply([row(1, 'ZZTA')], { groups: groups as never }));
    expect(cell().textContent).toContain('SPY not served');
  });
});

describe('the counts line and the market line', () => {
  const counts = () => screen.queryByTestId('ant-top10-counts')?.textContent ?? null;
  it('the served counts in words; N: seven setups done is never called ready', () => {
    mount(reply(THREE, { ...COUNTS, dropped: { 'fund not in trend': 180 } }));
    expect(counts()).toBe('300 stocks in the groups · 7 setups done · 8 one thing missing · 3 shown');
    expect(screen.getByTestId('ant-top10').textContent).not.toMatch(/\bready\b/i);
  });
  it('names not read are added up; the ones read and left out are not', () => {
    mount(reply(THREE, { ...COUNTS, dropped: { 'fund not read': 2, 'no bars': 1, '12-1 not known': 3, 'dollar volume not known': 4, 'no setup': 50 } }));
    expect(counts()).toMatch(/ · 3 shown · 10 not read$/);
    cleanup();
    mount(reply(THREE, { ...COUNTS, dropped: { 'no bars': 1, 'a reason left has no code: not judged': 5 } }));
    expect(counts()).toMatch(/ · 3 shown · 6 not read or not judged$/);
  });
  it.each(['pool_n', 'n_ready', 'n_almost'])('N: the line is left out when %s is missing', (k) => {
    for (const bad of [undefined, null, NaN, '7']) { cleanup(); mount(reply(THREE, { ...COUNTS, [k]: bad })); expect(counts()).toBeNull(); }
  });
  it.each<[unknown, string]>([
    [{ state: 'correction', text: 'a' }, 'bad'], [{ state: 'not_correction', text: 'a' }, 'none'], [{ state: 'unknown', text: 'a' }, 'warn'],
    [{ text: 'a' }, 'warn'], [null, 'warn'], [{ state: 'not_correction' }, 'warn'],
  ])('market %j is %s', (market, tone) => {
    mount(reply(THREE, { market: market as never }));
    expect(screen.getByTestId('ant-top10-market').dataset.antTone).toBe(tone);
  });
});

describe('five kinds of empty', () => {
  const NONE = { reason: TOP10_NONE_LEFT, text: TOP10_NONE_LEFT };
  const state = () => { const p = screen.getByTestId('ant-top10-empty-state'); return [p.textContent, p.dataset.antTone]; };
  const gap = () => screen.queryByTestId('ant-top10-gap')?.textContent ?? null;
  it.each([['building', ['Building', 'warn']], ['old_session', ['Old session', 'warn']], ['failed', ['Failed', 'bad']]] as const)(
    'wait %s wins over the reason, which is still printed', (wait, want) => {
      mount(reply([], { ...NONE, reason: 'SEPA Short Term list not ready' }), undefined, { wait, gap: 'x' });
      expect(state()).toEqual(want);
      expect(screen.getByTestId('ant-top10-empty').textContent).toBe('SEPA Short Term list not ready');
      expect(screen.queryByRole('alert')).toBeNull();
    });
  it('a finished zero is grey', () => {
    mount(reply([], { ...NONE, dropped: { 'fund not in trend': 300, 'fund not read': 0 } }));
    expect([state(), gap()]).toEqual([['None today', 'none'], null]);
  });
  it('the old reply with only `text` reads the same', () => {
    mount(reply([], { text: TOP10_NONE_LEFT }));
    expect(state()).toEqual(['None today', 'none']);
  });
  it.each(TOP10_NOT_READ.map((k) => [k]))('N: the same sentence with "%s" is not a finished zero', (k) => {
    mount(reply([], { ...NONE, dropped: { 'no setup': 9, [k]: 2 } }));
    expect([state(), gap()]).toEqual([['Inputs missing', 'warn'], `Not read: ${k} 2`]);
  });
  it('N: names the server did not judge are never "None today"; names it read and left out still are', () => {
    mount(reply([], { ...NONE, dropped: { 'a reason left has no code: not judged': 5 } }));
    expect([state(), gap()]).toEqual([['Inputs missing', 'warn'], 'Not read: a reason left has no code: not judged 5']);
    cleanup();
    mount(reply([], { ...NONE, dropped: { 'a reason left has no code: not judged': 0, 'two or more reasons left': 5 } }));
    expect([state(), gap()]).toEqual([['None today', 'none'], null]);
  });
  it('"Try again" is a real button with the page\'s button look, and runs the retry; N: no retry, no button', () => {
    const onRetry = vi.fn();
    mount(reply([], NONE), undefined, { wait: 'building', onRetry });
    const b = screen.getByRole('button', { name: 'Try again' });
    expect([b.tagName, b.className, b.getAttribute('type'), b.tabIndex, b.getAttribute('style')]).toEqual(['BUTTON', 'ant-again', 'button', 0, null]);
    expect(b.closest('.ant-empty-line')).toBeTruthy();                      // the sheet's selector
    fireEvent.click(b);
    expect(onRetry).toHaveBeenCalledTimes(1);
    cleanup();
    mount(reply([], NONE), undefined, { wait: 'building' });
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
  });
  it('N: nor with a gap the page hands in', () => {
    mount(reply([], NONE), undefined, { gap: 'Short Term bars stop at 2031-11-26' });
    expect([state(), gap()]).toEqual([['Inputs missing', 'warn'], 'Not read: Short Term bars stop at 2031-11-26']);
  });
  it.each([[{ reason: 'SPY 12-1 not known', text: 'x' }], [{ reason: 'no SEPA scan on file' }], [{}]])('N: %j is not known, never none', (over) => {
    mount(reply([], over));
    expect(state()).toEqual(['Not known', 'warn']);
  });
  it('N: `wait` and `gap` never touch a list that has rows; no counts and no sort beside an empty one', () => {
    mount(reply(THREE), undefined, { wait: 'failed', gap: 'x' });
    expect(screen.queryByTestId('ant-top10-empty-state')).toBeNull();
    expect(symbols()).toHaveLength(3);
    cleanup();
    mount(reply([], { ...NONE, ...COUNTS }));
    expect(screen.queryByTestId('ant-top10-counts')).toBeNull();
  });
});

describe('the break and the sheet', () => {
  it('cards up to 1099 px, the table from 1100', () => {
    expect(TOP10_STACK_MQ).toBe('(max-width: 1099px)');
    screenIs(true);
    mount(reply(THREE));
    expect((window.matchMedia as unknown as ReturnType<typeof vi.fn>).mock.calls[0][0]).toBe(TOP10_STACK_MQ);
    expect(screen.getByTestId('ant-top10-stack')).toBeTruthy();
  });
  it('the sheet breaks no rule, and gives the row toggle 40 px in the cards', async () => {
    expect(cssProblems('antonacciLists.css')).toEqual([]);
    screenIs(true);
    mount(reply(THREE));
    const b = screen.getByTestId('ant-top10-toggle-ZZTA');
    expect(document.querySelector('.ant-top10-mom')!.getAttribute('data-word')).toBe('12-1 vs SPY');      // the sheet draws the caption
    expect([b.className, b.closest('.ant-top10-card') != null]).toEqual(['ant-top10-toggle', true]);
  });
  it('N: a pill of an unknown row is grey whatever its setup says', () => {
    expect(tagPill(row(1, 'A', { tag: 'Buy now', setup_state: 'buy_ready' }), 'not_correction').tone).toBe('none');
  });
});
