/* "Top 10 to watch" (brief top10 2026-12-25, stages 1 and 2). Rows are synthetic: made-up tickers and prices. jsdom has no
 * layout, so the phone checks are DOM guards plus a stubbed matchMedia. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import SRC from './AntonacciTop10.tsx?raw';
import { AntonacciTop10, TOP10_PHONE_MQ, TOP10_WORDS, parseTopWatch, tagWords, type AntTopRow, type AntTopWatch } from './AntonacciTop10';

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
const GOOD: Partial<AntTopRow> = { deal_ok: true, deal_text: 'no deal found as of 12-25', split_ok: true, split_text: 'split history proven', bill_ok: true, holdings_ok: true, tag: 'Ready', holding: ['setup done'] };
const CLEAR: Partial<AntTopWatch> = { market: { state: 'not_correction', text: 'Market not in correction. Watch only.' } };

function screenIs(phone: boolean) {
  const subs = new Set<() => void>();
  const mq = {
    matches: phone, media: TOP10_PHONE_MQ,
    addEventListener: (_: string, f: () => void) => subs.add(f), removeEventListener: (_: string, f: () => void) => subs.delete(f),
  };
  vi.stubGlobal('matchMedia', vi.fn(() => mq));
  return { turn: (p: boolean) => act(() => { mq.matches = p; subs.forEach((f) => f()); }), subs };
}
const mount = (top: unknown, onOpen?: (s: string) => React.ReactNode) =>
  render(<MemoryRouter><AntonacciTop10 top={top} onOpen={onOpen} /></MemoryRouter>);
const symbols = () => screen.getAllByTestId('sst-detail-link').map((a) => a.textContent);
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('desktop table', () => {
  it('title, one line that says what it is, one market line, the nine columns, one footer, and no other words', () => {
    mount(reply(THREE));
    expect(screen.getByTestId('ant-top10-what').textContent).toBe('Strongest stocks in trending funds, closest to a complete setup first.');
    expect(Array.from(screen.getByTestId('ant-top10').children).map((c) => c.getAttribute('data-testid') ?? c.tagName))
      .toEqual(['H3', 'ant-top10-what', 'ant-top10-market', 'DIV', 'ant-top10-footer']);
    expect(screen.getByRole('heading').textContent).toBe('Top 10 to watch');
    expect(screen.getByTestId('ant-top10-market').textContent).toBe('Market in correction: wait. Watch only.');
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent))
      .toEqual(['#', 'Ticker', 'Group', 'Close', 'Buy above', 'Stop', 'Risk', 'To go', 'Holding it back']);
    expect(screen.getByTestId('ant-top10-footer').textContent).toBe('Research, not tested. Not a buy list.');
  });
  it('prints the served values; percents are not multiplied again', () => {
    mount(reply(THREE));
    const cells = within(screen.getByTestId('ant-top10-ZZTA')).getAllByRole('cell').map((c) => c.textContent);
    expect(cells).toEqual(['▸ 1', 'ZZTACheck deal', 'Biotech', '50.60', '53.15', '49.23', '7.4%', '5.0%', 'setup done · deal not checked · splits not proven']);
    const almost = within(screen.getByTestId('ant-top10-MMTC')).getAllByRole('cell').map((c) => c.textContent);
    expect(almost[1]).toBe('MMTCCheck deal');
    expect(almost[2]).toBe('Cybersecurity');
    expect(almost[8]).toBe('under a falling 200-day · deal not checked');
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
    expect(tds.map((td) => td.style.whiteSpace)).toEqual(['', '', '', 'nowrap', 'nowrap', 'nowrap', 'nowrap', 'nowrap', '']);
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
  it.each(['Check deal', 'Watch only', 'Almost', 'Setup ready — watch only'])('prints the one served tag: %s', (tag) => {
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
    expect(screen.getByTestId('ant-top10-tag').textContent).toBe('Ready');
    expect(screen.getByTestId('ant-top10-ZZTA').textContent!).toMatch(/setup done$/);
  });
  it('N: six reasons stay short on the closed row ("+3 more") and are all printed in the opened one', () => {
    const six = ['setup done', 'deal not checked', 'RS 65', 'splits not proven', 'Treasury-bill rate not loaded', 'fund holdings not verified'];
    const t = text({ holding: six, bill_text: 'Treasury-bill rate not loaded', holdings_text: 'fund holdings not verified: no issuer list on hand' });
    expect(t).toContain('setup done · deal not checked · RS 65 · +3 more');
    expect(t).not.toContain('Treasury');
    expect(screen.queryByTestId('ant-top10-held-ZZTA')).toBeNull();
    fireEvent.click(screen.getByTestId('ant-top10-ZZTA'));
    expect(screen.getByTestId('ant-top10-held-ZZTA').textContent).toBe(`Holding it back: ${six.join(' · ')}`);
    expect(screen.getByTestId('ant-top10-open-ZZTA').textContent).toContain('no issuer list on hand');
  });
  it('N: three reasons or fewer are printed whole, with no "more" and no second line', () => {
    expect(text({})).not.toContain('more');
    fireEvent.click(screen.getByTestId('ant-top10-ZZTA'));
    expect(screen.queryByTestId('ant-top10-held-ZZTA')).toBeNull();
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
    ['splits not said', { split_ok: null }, 'not_correction'],
    ['bill not loaded', { bill_ok: false }, 'not_correction'], ['bill not said', { bill_ok: undefined }, 'not_correction'], ['bill said in words', { bill_ok: 'pass' as never }, 'not_correction'],
    ['holdings not verified', { holdings_ok: false }, 'not_correction'], ['holdings not said', { holdings_ok: null }, 'not_correction'],
    ['almost', { status: 'almost' }, 'not_correction'],
    ['correction', {}, 'correction'], ['market unknown', {}, 'unknown'], ['market not served', {}, undefined],
  ])('%s', (_n, over, market) => {
    expect(tagWords(row(1, 'ZZTA', { ...GOOD, ...over }), market)).toBe('Status not known');
  });
  it('"Setup ready — watch only" is printed as served, whatever the market, and never on a row whose setup is not done', () => {
    const tag = 'Setup ready \u2014 watch only';
    expect(TOP10_WORDS.setup_ready).toBe(tag);
    for (const m of ['correction', 'unknown', undefined, 'not_correction']) expect(tagWords(row(1, 'ZZTA', { ...GOOD, bill_ok: false, tag }), m)).toBe(tag);
    for (const status of ['almost', 'watch', undefined]) expect(tagWords(row(1, 'ZZTA', { ...GOOD, tag, status: status as never }), 'not_correction')).toBe('Status not known');
    for (const near of ['Setup ready - watch only', 'Setup ready', 'setup ready — watch only']) expect(tagWords(row(1, 'ZZTA', { ...GOOD, tag: near }), 'not_correction')).toBe('Status not known');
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
    for (const w of ['3', 'MMTC', 'Check deal', 'Cybersecurity', 'Close50.60', 'Buy above53.15', 'Stop49.23', 'Risk7.4%', 'To go5.0%', 'Holding it back: under a falling 200-day · deal not checked']) expect(t).toContain(w);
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
    expect(imports).toEqual(['react', './BrokenTrendSection', '../lib/antonacci']);
  });
  it('N: the only buttons are the row toggles', () => {
    mount(reply(THREE));
    expect(screen.getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual(['ZZTA details', 'AATB details', 'MMTC details']);
  });
});
