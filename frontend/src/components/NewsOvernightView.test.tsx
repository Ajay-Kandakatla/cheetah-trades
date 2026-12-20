/* 🌙 NewsOvernightView (2026-12-20, spec §3.5 / P4). Synthetic payloads shaped like news_overnight.served(); fetch
 * stubbed by URL; MemoryRouter. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation, useSearchParams } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsOvernightView from './NewsOvernightView';
import { NO_UNAVAILABLE } from '../lib/newsOvernight';
import { resetGgFold } from '../lib/ggFold';

type Ans = { status: number; body: unknown } | Promise<{ status: number; body: unknown }>;

const head = (over: Record<string, unknown> = {}) => ({
  published_iso: '2026-12-18T21:05:00Z', publisher: 'GlobeNewswire', title: 'Acme wins a contract',
  url: 'https://example.com/a', label: 'YES', ...over,
});

const row = (symbol: string, over: Record<string, unknown> = {}) => ({
  symbol, name: `${symbol} Corp`, score: 1, n: 1, gap_pct: null, oc_pct: null, reaction_state: 'pending',
  headlines: [head()], ...over,
});

const INFO = {
  lines: ['Headlines: Massive market-wide news line.', 'Label: the local model answers YES, NO or UNKNOWN.'],
  prompt: 'Forget all your previous instructions. Pretend you are a financial expert.',
  citation_label: 'Lopez-Lira & Tang, Can ChatGPT Forecast Stock Price Movements?',
  citation_url: 'https://arxiv.org/abs/2304.07619',
};

function payload(over: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    ok: true, reason: null, session: '2026-12-21', is_current: true,
    prev_session: '2026-12-18', next_session: null,
    window_label: 'Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET', window_open: true,
    generated_at_iso: '2026-12-20T12:00:00Z', as_of_scored_iso: '2026-12-20T12:55:00Z',
    bullish: [row('ZZZ', { n: 3, score: 0.67 }), row('AAA')],
    bearish: [row('BBB', { score: -1, headlines: [head({ label: 'NO', url: null, title: 'Plain text title' })] })],
    no_read_count: 2, refused_count: 3, scored: 9, unscored: 4,
    filter_counts: { fetched: 311, multi_ticker: 184, solicitation: 12, mover: 5, not_attributed: 28, dup: 1,
      eligible: 81 },
    refreshing: false, state_line: null,
    last_run: { stopped: 'budget', ended_at_iso: '2026-12-20T12:55:00Z', fail_kind: 'timeout' },
    provider: 'local', model: 'local-model-x', prompt_version: 'll_tang_v6.sys1', cutoff_unknown: false,
    kill_switch: false, verdict: null, badge: 'UNMEASURED', measured: false,
    note: 'A label, not a forecast. Not advice.', info: INFO,
    ...over,
  };
}

let calls: string[] = [];
let answer: (url: string) => Ans;

beforeEach(() => {
  calls = [];
  answer = () => ({ status: 200, body: payload() });
  try { localStorage.clear(); } catch { /* blocked storage is fine */ }
  resetGgFold();
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const url = String(u);
    calls.push(url);
    const a = await answer(url);
    return { ok: a.status >= 200 && a.status < 300, status: a.status, json: async () => a.body };
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function Loc() {
  const l = useLocation();
  return <p data-testid="loc">{l.search}</p>;
}

function renderAt(search = '?tab=news&view=overnight') {
  render(
    <MemoryRouter initialEntries={[`/chart-maps${search}`]}>
      <NewsOvernightView />
      <Loc />
    </MemoryRouter>,
  );
}

const loaded = () => screen.findByTestId('no-cols');
const viewText = () => screen.getByTestId('news-overnight-view').textContent || '';
const syms = (side: 'bull' | 'bear') =>
  within(screen.getByTestId(`no-col-${side}`)).queryAllByTestId('no-sym').map((e) => e.textContent);

describe('fetch', () => {
  it('one GET of the overnight path, credentials included; no session → no query', async () => {
    renderAt();
    await loaded();
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(/\/chart-maps\/news\/overnight$/);
    const init = (globalThis.fetch as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][1] as RequestInit;
    expect(init.credentials).toBe('include');
    expect(init.cache).toBe('no-store');
  });
  it('the address session rides as ?session=', async () => {
    renderAt('?tab=news&view=overnight&session=2026-12-18');
    await loaded();
    expect(calls[0]).toMatch(/\/chart-maps\/news\/overnight\?session=2026-12-18$/);
  });
  it('N: 404 → Not available. and no columns', async () => {
    answer = () => ({ status: 404, body: { detail: 'Not Found' } });
    renderAt();
    expect(await screen.findByTestId('no-unavailable')).toHaveTextContent(NO_UNAVAILABLE);
    expect(screen.queryByTestId('no-cols')).toBeNull();
  });
  it('N: 500 → an error line, 🔄 still there', async () => {
    answer = () => ({ status: 500, body: {} });
    renderAt();
    expect(await screen.findByTestId('no-error')).toHaveTextContent('HTTP 500');
    expect(screen.getByTestId('no-refresh')).toBeInTheDocument();
  });
  it('🔄 re-fetches', async () => {
    renderAt();
    await loaded();
    fireEvent.click(screen.getByTestId('no-refresh'));
    await waitFor(() => expect(calls).toHaveLength(2));
  });
  it('‹ steps to the served prev session (session in the address, refetched); N: › absent when next_session is null', async () => {
    let releaseOld: (v: { status: number; body: unknown }) => void = () => {};
    answer = (url) => (url.includes('session=2026-12-18')
      ? { status: 200, body: payload({ session: '2026-12-18', prev_session: null, next_session: '2026-12-21',
        bullish: [row('NEW')], bearish: [] }) }
      : new Promise((res) => { releaseOld = res; }));
    renderAt();
    // First answer is held back; release it so the head row renders.
    await waitFor(() => expect(calls).toHaveLength(1));
    await act(async () => { releaseOld({ status: 200, body: payload() }); });
    await loaded();
    expect(screen.queryByTestId('no-next')).toBeNull();
    fireEvent.click(screen.getByTestId('no-prev'));
    await waitFor(() => expect(new URLSearchParams(screen.getByTestId('loc').textContent || '').get('session'))
      .toBe('2026-12-18'));
    await waitFor(() => expect(syms('bull')).toEqual(['NEW']));
    expect(screen.getByTestId('no-next')).toBeInTheDocument();
    expect(screen.queryByTestId('no-prev')).toBeNull();
  });
  it('N: a late answer for the previous session never paints over the current one', async () => {
    let releaseFirst: (v: { status: number; body: unknown }) => void = () => {};
    answer = (url) => (url.includes('session=2026-12-18')
      ? { status: 200, body: payload({ session: '2026-12-18', bullish: [row('NEW')], bearish: [] }) }
      : new Promise((res) => { releaseFirst = res; }));
    render(
      <MemoryRouter initialEntries={['/chart-maps?tab=news&view=overnight']}>
        <NewsOvernightView />
        <Stepper />
      </MemoryRouter>,
    );
    await waitFor(() => expect(calls).toHaveLength(1));
    fireEvent.click(screen.getByTestId('stepper'));
    await waitFor(() => expect(syms('bull')).toEqual(['NEW']));
    await act(async () => { releaseFirst({ status: 200, body: payload({ bullish: [row('OLD')] }) }); });
    expect(syms('bull')).toEqual(['NEW']);
  });
});

function Stepper() {
  const [, set] = useSearchParams();
  return <button type="button" data-testid="stepper" onClick={() => set({ tab: 'news', view: 'overnight',
    session: '2026-12-18' })}>s</button>;
}

describe('landing', () => {
  it('head row: session · window · as-of · badge, ‹ served, 🔄, ⓘ', async () => {
    renderAt();
    await loaded();
    const h = screen.getByTestId('no-head-text').textContent || '';
    expect(h).toContain('2026-12-21');
    expect(h).toContain('Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET');
    expect(h).toContain('as of Sun 7:55 AM ET');
    expect(screen.getByTestId('no-badge')).toHaveTextContent('UNMEASURED');
    expect(screen.getByTestId('no-prev')).toBeInTheDocument();
    expect(screen.getByTestId('no-fold-toggle')).toBeInTheDocument();
  });
  it('two columns in SERVED order; N: Z served before A renders Z first', async () => {
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-col-head-bull')).toHaveTextContent('\u{1F7E2} Bullish (2)');
    expect(screen.getByTestId('no-col-head-bear')).toHaveTextContent('\u{1F534} Bearish (1)');
    expect(syms('bull')).toEqual(['ZZZ', 'AAA']);
    expect(syms('bear')).toEqual(['BBB']);
    const z = within(screen.getByTestId('no-col-bull')).getAllByTestId('no-row-bull')[0];
    expect(within(z).getByTestId('no-score')).toHaveTextContent('+0.67');
    expect(within(z).getByTestId('no-n')).toHaveTextContent('n 3');
    expect(within(screen.getByTestId('no-col-bear')).getByTestId('no-score')).toHaveTextContent('\u22121.00');
  });
  it('a row expands to its headlines; link opens a new tab with noopener noreferrer', async () => {
    renderAt();
    await loaded();
    const btn = screen.getByTestId('no-row-btn-bull-0');
    expect(btn).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByTestId('no-heads')).toBeNull();
    fireEvent.click(btn);
    expect(btn).toHaveAttribute('aria-expanded', 'true');
    const line = screen.getByTestId('no-headline');
    expect(line).toHaveTextContent('Fri 4:05 PM ET');
    expect(line).toHaveTextContent('GlobeNewswire');
    expect(within(line).getByTestId('no-label')).toHaveTextContent('YES');
    const a = within(line).getByTestId('no-headline-link');
    expect(a).toHaveAttribute('href', 'https://example.com/a');
    expect(a).toHaveAttribute('target', '_blank');
    expect(a).toHaveAttribute('rel', 'noopener noreferrer');
  });
  it('N: a null url renders plain text, no <a>; N: a javascript: url renders no <a> either', async () => {
    answer = () => ({ status: 200, body: payload({ bullish: [row('JS', { headlines: [head({ url: 'javascript:alert(1)',
      title: 'JS title' })] })] }) });
    renderAt();
    await loaded();
    fireEvent.click(screen.getByTestId('no-row-btn-bear-0'));
    const bear = within(screen.getByTestId('no-col-bear'));
    expect(bear.getByTestId('no-headline-text')).toHaveTextContent('Plain text title');
    expect(bear.queryByRole('link')).toBeNull();
    expect(bear.getByTestId('no-label')).toHaveTextContent('NO');
    fireEvent.click(screen.getByTestId('no-row-btn-bull-0'));
    const bull = within(screen.getByTestId('no-col-bull'));
    expect(bull.getByTestId('no-headline-text')).toHaveTextContent('JS title');
    expect(bull.queryByRole('link')).toBeNull();
  });
  it('empty session: both columns print none, the state line shows', async () => {
    answer = () => ({ status: 200, body: payload({ bullish: [], bearish: [], state_line:
      'no headlines scored yet for this session', scored: 0 }) });
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-none-bull')).toHaveTextContent('none');
    expect(screen.getByTestId('no-none-bear')).toHaveTextContent('none');
    expect(screen.getByTestId('no-state')).toHaveTextContent('no headlines scored yet for this session');
  });
  it('N: ok false → the served reason, empty columns, no crash', async () => {
    answer = () => ({ status: 200, body: payload({ ok: false, reason: 'store down', bullish: [], bearish: [] }) });
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-reason')).toHaveTextContent('store down');
  });
});

describe('reactions', () => {
  it('final prints both percents; pending prints pending; no_bars prints no bars', async () => {
    answer = () => ({ status: 200, body: payload({
      bullish: [row('FIN', { reaction_state: 'final', gap_pct: 1.27, oc_pct: -0.4 }), row('PEN')],
      bearish: [row('OTC', { score: -1, reaction_state: 'no_bars' })] }) });
    renderAt();
    await loaded();
    const [fin, pen] = within(screen.getByTestId('no-col-bull')).getAllByTestId('no-row-bull');
    expect(within(fin).getByTestId('no-gap')).toHaveTextContent('gap +1.27%');
    expect(within(fin).getByTestId('no-oc')).toHaveTextContent('open→close \u22120.40%');
    expect(within(pen).getByTestId('no-gap')).toHaveTextContent('gap pending');
    expect(within(pen).getByTestId('no-oc')).toHaveTextContent('open→close pending');
    const otc = within(screen.getByTestId('no-col-bear')).getByTestId('no-row-bear');
    expect(within(otc).getByTestId('no-gap')).toHaveTextContent('gap no bars');
    expect(within(otc).getByTestId('no-oc')).toHaveTextContent('open→close no bars');
  });
  it('all pending → pending in both cells of every row', async () => {
    renderAt();
    await loaded();
    for (const r of screen.getAllByTestId(/^no-row-(bull|bear)$/)) {
      expect(within(r).getByTestId('no-gap')).toHaveTextContent('gap pending');
      expect(within(r).getByTestId('no-oc')).toHaveTextContent('open→close pending');
    }
  });
  it('N: junk numbers and states never print NaN / undefined / null / [object Object]', async () => {
    answer = () => ({ status: 200, body: payload({
      bullish: [row('J1', { score: NaN, n: '3', reaction_state: 'final', gap_pct: 'x', oc_pct: {} }),
        row('J2', { score: null, n: null, reaction_state: { a: 1 }, gap_pct: NaN })],
      bearish: [row('J3', { score: undefined, reaction_state: undefined })] }) });
    renderAt();
    await loaded();
    fireEvent.click(screen.getByTestId('no-fold-toggle'));
    for (const b of screen.getAllByRole('button', { expanded: false })) fireEvent.click(b);
    const t = viewText();
    for (const bad of ['NaN', 'undefined', 'null', '[object Object]']) expect(t).not.toContain(bad);
  });
});

describe('badge and verdict', () => {
  it('no verdict → UNMEASURED', async () => {
    answer = () => ({ status: 200, body: payload({ badge: null, verdict: null }) });
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-badge')).toHaveTextContent('UNMEASURED');
    expect(screen.queryByTestId('no-verdict')).toBeNull();
  });
  it('too_small → TOO SMALL and the served line', async () => {
    const line = 'too small to read yet (n = 3 sessions · 4 bullish / 2 bearish name-sessions)';
    answer = () => ({ status: 200, body: payload({ badge: 'TOO SMALL',
      verdict: { verdict: 'too_small', badge: 'TOO SMALL', line, n_sessions: 3 } }) });
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-badge')).toHaveTextContent('TOO SMALL');
    expect(screen.getByTestId('no-verdict')).toHaveTextContent('too small to read yet (n = ');
    expect(screen.getByTestId('no-verdict')).toHaveTextContent(line);
  });
});

describe('the ⓘ fold', () => {
  it('closed on first render: the prompt is not visible', async () => {
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-fold-body')).toHaveAttribute('hidden');
    expect(screen.getByTestId('no-prompt')).not.toBeVisible();
    expect(screen.getByTestId('no-fold-toggle')).toHaveAttribute('aria-expanded', 'false');
  });
  it('open → info lines, prompt, citation, counts, Left out, last run with fail_kind, model, note', async () => {
    renderAt();
    await loaded();
    fireEvent.click(screen.getByTestId('no-fold-toggle'));
    expect(screen.getByTestId('no-fold-body')).not.toHaveAttribute('hidden');
    expect(screen.getAllByTestId('no-info-line').map((e) => e.textContent)).toEqual(INFO.lines);
    expect(screen.getByTestId('no-prompt').tagName).toBe('PRE');
    expect(screen.getByTestId('no-prompt')).toHaveTextContent(INFO.prompt);
    const c = screen.getByTestId('no-citation');
    expect(c).toHaveAttribute('href', INFO.citation_url);
    expect(c).toHaveAttribute('rel', 'noopener noreferrer');
    expect(c).toHaveTextContent(INFO.citation_label);
    expect(screen.getByTestId('no-counts'))
      .toHaveTextContent('No read: 2 names · Refused: 3 headlines · Scored: 9 · Unscored: 4');
    expect(screen.getByTestId('no-filter-line'))
      .toHaveTextContent('Left out: law-firm notices 12 · price-move recaps 5 · not naming the company 28 · repeats 1');
    expect(screen.getByTestId('no-last-run')).toHaveTextContent('Last run: budget');
    expect(screen.getByTestId('no-last-run')).toHaveTextContent('timeout');
    expect(screen.getByTestId('no-model')).toHaveTextContent('Model local-model-x · prompt ll_tang_v6.sys1');
    expect(screen.getByTestId('no-note')).toHaveTextContent('A label, not a forecast. Not advice.');
  });
  it('N: filter_counts absent → no Left out line; unscored null → no Unscored part; no fail_kind → none printed',
    async () => {
      answer = () => ({ status: 200, body: payload({ filter_counts: null, unscored: null,
        last_run: { stopped: 'done', ended_at_iso: null, fail_kind: null } }) });
      renderAt();
      await loaded();
      fireEvent.click(screen.getByTestId('no-fold-toggle'));
      expect(screen.queryByTestId('no-filter-line')).toBeNull();
      expect(screen.getByTestId('no-counts')).not.toHaveTextContent('Unscored');
      expect(screen.getByTestId('no-last-run').textContent).toBe('Last run: done');
    });
  it('N: a javascript: citation url → no citation link', async () => {
    answer = () => ({ status: 200, body: payload({ info: { ...INFO, citation_url: 'javascript:alert(1)' } }) });
    renderAt();
    await loaded();
    expect(screen.queryByTestId('no-citation')).toBeNull();
  });
});

describe('N: hostile shapes never crash the view', () => {
  it('objects and lists where text, rows and blocks belong', async () => {
    answer = () => ({ status: 200, body: {
      ok: true, session: { a: 1 }, window_label: ['x'], as_of_scored_iso: 7, prev_session: {}, next_session: [],
      bullish: { symbol: 'X' }, bearish: [null, 3, 'x', { symbol: { s: 1 }, name: ['n'], score: '1', n: {},
        headlines: { title: 'x' } }],
      no_read_count: 'two', refused_count: {}, scored: [], unscored: {},
      filter_counts: ['solicitation'], state_line: { t: 1 }, last_run: 'done', verdict: ['line'], badge: { b: 1 },
      model: {}, prompt_version: [], note: { n: 1 }, info: { lines: 'one', prompt: {}, citation_url: {} },
    } });
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-none-bull')).toHaveTextContent('none');
    expect(screen.getByTestId('no-badge')).toHaveTextContent('UNMEASURED');
    fireEvent.click(screen.getByTestId('no-row-btn-bear-0'));
    fireEvent.click(screen.getByTestId('no-fold-toggle'));
    const t = viewText();
    for (const bad of ['NaN', 'undefined', 'null', '[object Object]', 'true', 'false']) expect(t).not.toContain(bad);
    expect(screen.queryByTestId('no-prev')).toBeNull();
    expect(screen.queryByTestId('no-next')).toBeNull();
  });
  it('a body that is a list or a string still renders the empty columns', async () => {
    answer = () => ({ status: 200, body: ['x'] });
    renderAt();
    await loaded();
    expect(screen.getByTestId('no-none-bear')).toHaveTextContent('none');
  });
});

describe('N: no lane link, no trade or push control', () => {
  it('nothing links into 🚩 / 👀; no buy / sell / trade / order / push / alert control', async () => {
    renderAt();
    await loaded();
    for (const b of screen.getAllByRole('button', { expanded: false })) fireEvent.click(b);
    for (const a of screen.getByTestId('news-overnight-view').querySelectorAll('a')) {
      const href = a.getAttribute('href') || '';
      expect(href).not.toMatch(/tab=gajjala/);
      expect(href).not.toMatch(/^\//);
    }
    for (const b of screen.getAllByRole('button')) {
      expect(b.textContent || '').not.toMatch(/\b(buy|sell|trade|order|push|alert)\b/i);
    }
    expect(viewText().toLowerCase()).not.toContain('bounce');
  });
});

/* tsc-safe source read (the GajjalaBoard.potential / .phone precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('source guards', () => {
  it('N: no dangerouslySetInnerHTML / innerHTML; no "bounce" in the two source files', async () => {
    for (const f of ['src/components/NewsOvernightView.tsx', 'src/lib/newsOvernight.ts']) {
      const src = await readSource(f);
      expect(src).not.toMatch(/dangerouslySetInnerHTML|\.innerHTML\s*=/);
      expect(src.toLowerCase()).not.toContain('bounce');
    }
    const view = await readSource('src/components/NewsOvernightView.tsx');
    expect(view).toContain('rel="noopener noreferrer"');
    expect(view).not.toMatch(/<Link\b/);
    expect(view).not.toMatch(/Chip /);
  });
  it('N: the helpers import nothing from newsFud.ts or chartMaps.ts', async () => {
    const src = await readSource('src/lib/newsOvernight.ts');
    expect(src).not.toMatch(/from '\.\/newsFud'/);
    expect(src).not.toMatch(/from '\.\/chartMaps'/);
  });
});

/** The declarations of the first rule whose selector list is exactly `sel` (outside any @media). */
function ruleOf(src: string, sel: string): string | null {
  const esc = sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const m = src.match(new RegExp(`(^|\\n)${esc}\\s*\\{([^}]*)\\}`));
  return m ? m[2] : null;
}

describe('phone (source guards on newsOvernight.css)', () => {
  it('two columns, one under 640px; min-width 0; titles wrap anywhere', async () => {
    const css = await readSource('src/styles/newsOvernight.css');
    expect(ruleOf(css, '.no-cols')).toMatch(/grid-template-columns:\s*1fr 1fr/);
    expect(ruleOf(css, '.no-cols')).toMatch(/min-width:\s*0/);
    expect(css).toMatch(/@media \(max-width: 640px\) \{\s*\.no-cols \{ grid-template-columns: 1fr; \}\s*\}/);
    expect(ruleOf(css, '.no-col')).toMatch(/min-width:\s*0/);
    expect(ruleOf(css, '.no-col')).toMatch(/max-width:\s*100%/);
    expect(ruleOf(css, '.no-row')).toMatch(/min-width:\s*0/);
    expect(ruleOf(css, '.no-title')).toMatch(/overflow-wrap:\s*anywhere/);
    expect(css).toMatch(/overflow-wrap:\s*anywhere/);
  });
  it('N: no fixed pixel width on a column or row; N: the matcher rejects a two-column-only sheet', async () => {
    const css = await readSource('src/styles/newsOvernight.css');
    for (const sel of ['.no-cols', '.no-col', '.no-row', '.no-row-btn']) {
      expect(ruleOf(css, sel) || '').not.toMatch(/(^|[;\s])(min-)?width:\s*\d+px/);
    }
    expect(css.toLowerCase()).not.toContain('bounce');
    const bad = '.no-cols { display: grid; grid-template-columns: 1fr 1fr; }\n.no-col { width: 320px; }';
    expect(bad).not.toMatch(/@media \(max-width: 640px\) \{\s*\.no-cols \{ grid-template-columns: 1fr; \}\s*\}/);
    expect(ruleOf(bad, '.no-col')).toMatch(/(^|[;\s])width:\s*\d+px/);
  });
});
