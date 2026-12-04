/* 🧾 NewsFudView (2026-12-04, News FUD spec §3.5). Fetch stubbed by URL; MemoryRouter. Negative cases marked N.
 * Markdown goes through the REAL MarkdownLite (rich mode). */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsFudView from './NewsFudView';
import { NF_UNAVAILABLE, NF_VOL_NO_STAMP } from '../lib/newsFud';
import { resetGgFold } from '../lib/ggFold';

type Ans = { status: number; body: unknown } | Promise<{ status: number; body: unknown }>;

const PREOPEN_ROWS = [
  { symbol: 'IONQ', group: 'quantum', prev_chg_pct: 20.32, prev_rvol: 3.39, prev_last_hour_x: 3.36, prev_ah_x: 1.84,
    ah_chg_pct: -0.13, today_pm_x: 0.0, today_so_far_x: null, today_chg_pct: null,
    prior3_day_vol_x: { '2026-11-30': 0.87, '2026-12-01': 0.96 }, word: 'mixed' },
  { symbol: 'MSTR', group: 'crypto_treasury', prev_chg_pct: -1.66, prev_rvol: 0.6, prev_last_hour_x: 0.52,
    prev_ah_x: 0.4, ah_chg_pct: -0.87, today_pm_x: 0.0, today_so_far_x: null, today_chg_pct: null,
    prior3_day_vol_x: { '2026-11-30': 1.1 }, word: 'declining' },
];

function report(runId: string, over: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    run_id: runId,
    date: runId.slice(0, 10),
    title: `News FUD check ${runId}`,
    label_counts: { MOSTLY_FUD: 1, WEIRD_LABEL: 1, UNLABELLED: 1 },
    n_claims: 3,
    written_at_label: '2026-12-04 03:35 ET',
    ingested_at_label: '2026-12-04 04:10 ET',
    written_at_source: 'report file mtime',
    measured: false,
    day: {
      preamble_md: 'Preamble words of the run.',
      answer_md: 'The **answer** body.',
      mstr_md: 'MSTR body words.',
      dropped_md: '',
      caveats_md: 'Caveat body words.',
      volume: {
        rows: PREOPEN_ROWS,
        intro_md: 'Intro paragraph of section three.',
        legend_md: 'Baseline note, fetched at 2026-12-04 03:21 ET.',
        groups_md: 'Group lines words.',
        per_stock_md: 'Per stock words.',
      },
    },
    claims: [
      { id: 'c1', order: 1, title: 'Bitcoin encryption broken', label: 'MOSTLY_FUD', verdict: 'REAL_EVENT_OVERSTATED',
        md: 'Claim one body. Source https://www.cisa.gov/a?b=1 here.',
        exposed: [
          { symbol: 'MSTR', direction: 'hit (small)', mechanism: 'treasury coins' },
          { symbol: 'IONQ', direction: 'lifted (weak link)', mechanism: 'quantum names' },
          { symbol: 'COIN', direction: 'named only', mechanism: 'named in the piece' },
        ], cut: false },
      { id: 'c2', order: 2, title: 'Second claim', label: 'WEIRD_LABEL', verdict: null, md: 'Claim two body.',
        exposed: [], cut: true },
      { id: 'c3', order: 3, title: 'Third claim', label: null, verdict: null, md: 'Claim three body.', exposed: [] },
    ],
    ...over,
  };
}

const row = (run_id: string, n = 3) => ({ run_id, date: run_id.slice(0, 10), title: `t ${run_id}`, n_claims: n });
const LIST = {
  ok: true, count: 3, measured: false, note: 'The served note words. Not advice.',
  reports: [row('2026-12-04'), row('2026-12-04-preopen', 8), row('2026-12-03', 8)],
};

let calls: string[] = [];
let listAns: () => Ans;
let reportAns: (id: string) => Ans;

function stub() {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const url = String(u);
    calls.push(url);
    const m = url.match(/\/chart-maps\/news\/fud\/([^/?]+)$/);
    const a = await (m ? reportAns(decodeURIComponent(m[1])) : listAns());
    return { ok: a.status >= 200 && a.status < 300, status: a.status, json: async () => a.body };
  }));
}

const listCalls = () => calls.filter((u) => /\/chart-maps\/news\/fud$/.test(u));
const reportCalls = (id?: string) => calls.filter((u) =>
  (id ? u.endsWith(`/chart-maps/news/fud/${encodeURIComponent(id)}`) : /\/chart-maps\/news\/fud\/.+$/.test(u)));

function Loc() {
  const l = useLocation();
  return <p data-testid="loc">{l.search}</p>;
}

function renderAt(search = '?tab=news&view=fud') {
  return render(
    <MemoryRouter initialEntries={[`/chart-maps${search}`]}>
      <NewsFudView />
      <Loc />
    </MemoryRouter>,
  );
}

const loc = () => new URLSearchParams(screen.getByTestId('loc').textContent || '');

beforeEach(() => {
  try { localStorage.clear(); } catch { /* blocked storage is fine */ }
  resetGgFold();
  listAns = () => ({ status: 200, body: LIST });
  reportAns = (id) => ({ status: 200, body: report(id) });
  stub();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('list states', () => {
  it('N: empty list → nf-empty and NO one-report fetch', async () => {
    listAns = () => ({ status: 200, body: { ok: true, reports: [], count: 0, note: 'n' } });
    renderAt();
    expect(await screen.findByTestId('nf-empty')).toHaveTextContent('No FUD check reports loaded yet.');
    expect(reportCalls()).toHaveLength(0);
  });

  it('list ok:false → the served reason', async () => {
    listAns = () => ({ status: 200, body: { ok: false, reason: 'report store unavailable', reports: [] } });
    renderAt();
    expect(await screen.findByTestId('nf-reason')).toHaveTextContent('report store unavailable');
    expect(screen.queryByTestId('nf-empty')).toBeNull();
    expect(reportCalls()).toHaveLength(0);
  });

  it('list HTTP 503 → nf-error', async () => {
    listAns = () => ({ status: 503, body: {} });
    renderAt();
    expect(await screen.findByTestId('nf-error')).toHaveTextContent('Could not load the FUD check — HTTP 503');
  });

  it('[C7] N: list HTTP 404 → Not available., no picker, no one-report fetch, not nf-error', async () => {
    listAns = () => ({ status: 404, body: { detail: 'Not Found' } });
    renderAt();
    expect(await screen.findByTestId('nf-unavailable')).toHaveTextContent(NF_UNAVAILABLE);
    expect(screen.getByTestId('nf-unavailable').textContent).toBe('Not available.');
    expect(screen.queryByTestId('nf-picker')).toBeNull();
    expect(screen.queryByTestId('nf-error')).toBeNull();
    expect(reportCalls()).toHaveLength(0);
  });
});

describe('the picker and the address', () => {
  it('the newest is picked by default; options in SERVED order', async () => {
    renderAt();
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('News FUD check 2026-12-04');
    const opts = within(screen.getByTestId('nf-picker')).getAllByRole('option').map((o) => o.textContent);
    expect(opts).toEqual(['2026-12-04 · 3 claims', '2026-12-04-preopen · 8 claims', '2026-12-03 · 8 claims']);
    expect(reportCalls()).toEqual([expect.stringMatching(/\/chart-maps\/news\/fud\/2026-12-04$/)]);
    expect(listCalls()).toHaveLength(1);
  });

  it('N: a list served oldest-first is NOT re-sorted (rows[0] is the one picked)', async () => {
    listAns = () => ({ status: 200, body: { ...LIST, reports: [row('2026-12-03'), row('2026-12-04')] } });
    renderAt();
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('2026-12-03');
    const opts = within(screen.getByTestId('nf-picker')).getAllByRole('option').map((o) => o.getAttribute('value'));
    expect(opts).toEqual(['2026-12-03', '2026-12-04']);
  });

  it('deep link run=<older> → that report is fetched and selected', async () => {
    renderAt('?tab=news&view=fud&run=2026-12-03');
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('News FUD check 2026-12-03');
    expect((screen.getByTestId('nf-picker') as HTMLSelectElement).value).toBe('2026-12-03');
    expect(reportCalls()).toHaveLength(1);
    expect(reportCalls('2026-12-03')).toHaveLength(1);
    expect(screen.queryByTestId('nf-run-missing')).toBeNull();
  });

  it('N: run=nope → the newest is fetched and nf-run-missing shows', async () => {
    renderAt('?tab=news&view=fud&run=nope');
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('News FUD check 2026-12-04');
    expect(screen.getByTestId('nf-run-missing')).toHaveTextContent('Report nope is not loaded — showing the newest.');
    expect(reportCalls('nope')).toHaveLength(0);
    expect(reportCalls('2026-12-04')).toHaveLength(1);
  });

  it('picking an older report sets run; picking the newest removes it', async () => {
    renderAt();
    await screen.findByTestId('nf-title');
    fireEvent.change(screen.getByTestId('nf-picker'), { target: { value: '2026-12-04-preopen' } });
    await waitFor(() => expect(loc().get('run')).toBe('2026-12-04-preopen'));
    expect(await screen.findByText('News FUD check 2026-12-04-preopen')).toBeInTheDocument();
    expect(loc().get('view')).toBe('fud');
    fireEvent.change(screen.getByTestId('nf-picker'), { target: { value: '2026-12-04' } });
    await waitFor(() => expect(loc().has('run')).toBe(false));
    expect(await screen.findByText('News FUD check 2026-12-04')).toBeInTheDocument();
  });

  it('[C4] nf-asof holds the date, written … and loaded …', async () => {
    renderAt();
    const a = await screen.findByTestId('nf-asof');
    expect(a.textContent).toBe('2026-12-04 · written 2026-12-04 03:35 ET · loaded 2026-12-04 04:10 ET');
  });
});

describe('claims', () => {
  it('label chips: tone + text; N: unknown → neutral with its own text; N: null → UNLABELLED neutral', async () => {
    renderAt();
    const l1 = await screen.findByTestId('nf-claim-label-c1');
    expect(l1).toHaveClass('nf-label', 'nf-label--fud');
    expect(l1.textContent).toBe('MOSTLY FUD');
    const l2 = screen.getByTestId('nf-claim-label-c2');
    expect(l2).toHaveClass('nf-label--neutral');
    expect(l2.textContent).toBe('WEIRD LABEL');
    const l3 = screen.getByTestId('nf-claim-label-c3');
    expect(l3).toHaveClass('nf-label--neutral');
    expect(l3.textContent).toBe('UNLABELLED');
    expect(screen.getByTestId('nf-count-MOSTLY_FUD')).toHaveTextContent('MOSTLY FUD · 1');
    expect(screen.getByTestId('nf-count-UNLABELLED')).toHaveClass('nf-label--neutral');
  });

  it('verdict with _ → space; N: absent when null', async () => {
    renderAt();
    expect(await screen.findByTestId('nf-claim-verdict-c1')).toHaveTextContent('REAL EVENT OVERSTATED');
    expect(screen.queryByTestId('nf-claim-verdict-c2')).toBeNull();
  });

  it('[P1] exposed chips: hit ▼, lifted ▲, title = full direction words; N: named only = other, no glyph', async () => {
    renderAt();
    const hit = await screen.findByTestId('nf-chip-c1-MSTR');
    expect(hit.textContent).toBe('MSTR ▼');
    expect(hit).toHaveClass('nf-chip--hit');
    expect(hit.getAttribute('title')).toBe('hit (small) — treasury coins');
    const lifted = screen.getByTestId('nf-chip-c1-IONQ');
    expect(lifted.textContent).toBe('IONQ ▲');
    expect(lifted).toHaveClass('nf-chip--lifted');
    expect(lifted.getAttribute('title')).toBe('lifted (weak link) — quantum names');
    const other = screen.getByTestId('nf-chip-c1-COIN');
    expect(other.textContent).toBe('COIN');
    expect(other).toHaveClass('nf-chip--other');
    expect(other.textContent).not.toMatch(/[▲▼]/);
  });

  it('N: a claim body is NOT in the DOM until its head is tapped; a second tap removes it', async () => {
    renderAt();
    const head = await screen.findByTestId('nf-claim-toggle-c1');
    expect(screen.queryByTestId('nf-claim-body-c1')).toBeNull();
    expect(head.getAttribute('aria-expanded')).toBe('false');
    fireEvent.click(head);
    expect(screen.getByTestId('nf-claim-body-c1')).toHaveTextContent('Claim one body.');
    expect(head.getAttribute('aria-expanded')).toBe('true');
    fireEvent.click(head);
    expect(screen.queryByTestId('nf-claim-body-c1')).toBeNull();
  });

  it('cut === true → the cut line; N: not for a claim with cut false', async () => {
    renderAt();
    expect(await screen.findByTestId('nf-claim-cut-c2')).toHaveTextContent('cut — the full text is in the report file');
    expect(screen.queryByTestId('nf-claim-cut-c1')).toBeNull();
  });

  it('N: zero claims → nf-claims-empty', async () => {
    reportAns = (id) => ({ status: 200, body: report(id, { claims: [] }) });
    renderAt();
    expect(await screen.findByTestId('nf-claims-empty')).toHaveTextContent('No claims in this report.');
  });
});

describe('sections', () => {
  it('answer open by default; N: volume / mstr / caveats closed; N: empty markdown → not rendered', async () => {
    renderAt();
    expect(await screen.findByTestId('nf-body-answer')).toHaveTextContent('The answer body.');
    expect(screen.getByTestId('nf-toggle-answer').getAttribute('aria-expanded')).toBe('true');
    for (const k of ['volume', 'mstr', 'caveats']) {
      expect(screen.getByTestId(`nf-section-${k}`)).toBeInTheDocument();
      expect(screen.queryByTestId(`nf-body-${k}`)).toBeNull();
      fireEvent.click(screen.getByTestId(`nf-toggle-${k}`));
      expect(screen.getByTestId(`nf-body-${k}`)).toBeInTheDocument();
    }
    expect(screen.getByTestId('nf-body-mstr')).toHaveTextContent('MSTR body words.');
    expect(screen.queryByTestId('nf-section-dropped')).toBeNull();
    fireEvent.click(screen.getByTestId('nf-toggle-answer'));
    expect(screen.queryByTestId('nf-body-answer')).toBeNull();
  });

  it('N: a volume block with no rows and no markdown is not rendered', async () => {
    reportAns = (id) => ({ status: 200, body: report(id, { day: { answer_md: 'a', volume: { rows: [], intro_md: '' } } }) });
    renderAt();
    await screen.findByTestId('nf-title');
    expect(screen.queryByTestId('nf-section-volume')).toBeNull();
    expect(screen.queryByTestId('nf-section-mstr')).toBeNull();
  });
});

describe('volume [C4]', () => {
  it('the 12-04 shape: table, NF_VOL_NO_STAMP first, intro + legend; N: no Today in the header', async () => {
    renderAt();
    fireEvent.click(await screen.findByTestId('nf-toggle-volume'));
    const asof = screen.getByTestId('nf-vol-asof');
    expect(asof.textContent).toBe(NF_VOL_NO_STAMP);
    const table = screen.getByTestId('nf-vol-table');
    expect(asof.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(asof.compareDocumentPosition(screen.getByTestId('nf-vol-intro')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByTestId('nf-vol-intro')).toHaveTextContent('Intro paragraph of section three.');
    expect(screen.getByTestId('nf-vol-legend')).toHaveTextContent('fetched at 2026-12-04 03:21 ET');
    expect(screen.getByTestId('nf-vol-groups')).toHaveTextContent('Group lines words.');
    const heads = within(table).getAllByRole('columnheader').map((h) => h.textContent);
    expect(heads).toContain('Report day premarket ×');
    expect(heads).not.toContain('Report day so far ×');
    expect(heads).not.toContain('Report day %');
    expect(heads.join(' ')).not.toMatch(/today/i);
    expect(within(table).getByText('3.39×')).toBeInTheDocument();
    expect(within(table).getByText('+20.32%')).toHaveClass('nt-word--up');
    expect(within(table).getByText('-1.66%')).toHaveClass('nt-word--down');
    expect(screen.queryByTestId('nf-vol-odd')).toBeNull();
    expect(screen.queryByTestId('nf-body-perstock')).toBeNull();
    fireEvent.click(screen.getByTestId('nf-toggle-perstock'));
    expect(screen.getByTestId('nf-body-perstock')).toHaveTextContent('Per stock words.');
  });

  it('the daytime shape prints its stamp; N: not NF_VOL_NO_STAMP', async () => {
    reportAns = (id) => ({ status: 200, body: report(id, { day: { answer_md: 'a', volume: {
      asof: '2026-12-03T13:29:16-05:00', last_bar_cutoff: '13:25:00',
      base_days: Array.from({ length: 20 }, (_, i) => `d${i}`), prior3_days: ['a', 'b', 'c'],
      rows: PREOPEN_ROWS } } }) });
    renderAt();
    fireEvent.click(await screen.findByTestId('nf-toggle-volume'));
    const t = screen.getByTestId('nf-vol-asof').textContent || '';
    expect(t).toContain('run clock 2026-12-03T13:29:16-05:00');
    expect(t).toContain('last bar 13:25:00 ET');
    expect(t).toContain('20 sessions');
    expect(t).not.toBe(NF_VOL_NO_STAMP);
    expect(screen.getByTestId('nf-asof')).toHaveTextContent('volume to 13:25:00 ET');
  });

  it('a group chip filters the rows', async () => {
    renderAt();
    fireEvent.click(await screen.findByTestId('nf-toggle-volume'));
    const table = () => screen.getByTestId('nf-vol-table');
    expect(within(table()).getAllByRole('row')).toHaveLength(3);
    fireEvent.click(screen.getByTestId('nf-vol-group-quantum'));
    expect(within(table()).getAllByRole('row')).toHaveLength(2);
    expect(within(table()).getByText('IONQ')).toBeInTheDocument();
    expect(within(table()).queryByText('MSTR')).toBeNull();
    fireEvent.click(screen.getByTestId('nf-vol-group-all'));
    expect(within(table()).getAllByRole('row')).toHaveLength(3);
  });

  it('[C3] N: odd cells read —, the odd count shows, no [object Object] / undefined / null / NaN cell', async () => {
    const odd = [{ ...PREOPEN_ROWS[0], word: { rule: 'rising' }, group: ['a'], prev_rvol: NaN }, PREOPEN_ROWS[1]];
    reportAns = (id) => ({ status: 200, body: report(id, { day: { answer_md: 'a', volume: { rows: odd } } }) });
    renderAt();
    fireEvent.click(await screen.findByTestId('nf-toggle-volume'));
    const table = screen.getByTestId('nf-vol-table');
    const cells = within(table).getAllByRole('cell').map((c) => c.textContent || '');
    for (const c of cells) expect(c).not.toMatch(/\[object Object\]|undefined|null|NaN/);
    const first = within(table).getAllByRole('row')[1];
    const firstCells = within(first).getAllByRole('cell').map((c) => c.textContent);
    expect(firstCells[0]).toBe('IONQ');
    expect(firstCells[1]).toBe('—');
    expect(firstCells[3]).toBe('—');
    expect(firstCells[firstCells.length - 1]).toBe('—');
    expect(cells.filter((c) => c === '—').length).toBe(3);
    expect(screen.getByTestId('nf-vol-odd')).toHaveTextContent('3 cells in this run are not a number or a word and show as —.');
  });

  it('[C3] N: a malformed report renders without a throw', async () => {
    reportAns = (id) => ({ status: 200, body: report(id, {
      label_counts: 'MOSTLY_FUD', title: { x: 1 },
      claims: { c1: { id: 'c1' } },
      day: { answer_md: 7, preamble_md: { a: 1 }, volume: { rows: 'x', base_days: [{}], asof: 5 } } }) });
    renderAt();
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('—');
    expect(screen.getByTestId('nf-claims-empty')).toBeInTheDocument();
    expect(screen.queryByTestId('nf-counts')).toBeNull();
    expect(screen.queryByTestId('nf-report-crash')).toBeNull();

    cleanupAndStub();
    reportAns = (id) => ({ status: 200, body: report(id, {
      claims: [{ id: 'c1', title: 'T', label: 'REAL', md: 'b', exposed: 'MSTR' }, 'junk', null] }) });
    renderAt();
    expect(await screen.findByTestId('nf-claim-c1')).toBeInTheDocument();
    expect(screen.queryByTestId('nf-claim-exposed-c1')).toBeNull();
    expect(document.body.textContent).not.toMatch(/\[object Object\]|undefined|NaN/);
  });
});

function cleanupAndStub() {
  cleanup();
  stub();
}

describe('the one-report fetch', () => {
  it('a one-report 404 → nf-report-error; the picker still works', async () => {
    reportAns = (id) => (id === '2026-12-04' ? { status: 404, body: { detail: 'report not found' } } : { status: 200, body: report(id) });
    renderAt();
    expect(await screen.findByTestId('nf-report-error')).toHaveTextContent('HTTP 404');
    fireEvent.change(screen.getByTestId('nf-picker'), { target: { value: '2026-12-03' } });
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('News FUD check 2026-12-03');
    expect(screen.queryByTestId('nf-report-error')).toBeNull();
  });

  it('[C10] 🔄 fetches the list AND the selected report again; a re-served title shows', async () => {
    renderAt();
    await screen.findByTestId('nf-title');
    expect(listCalls()).toHaveLength(1);
    expect(reportCalls()).toHaveLength(1);
    reportAns = (id) => ({ status: 200, body: report(id, { title: 'Re-loaded title' }) });
    fireEvent.click(screen.getByTestId('nf-refresh'));
    expect(await screen.findByText('Re-loaded title')).toBeInTheDocument();
    expect(listCalls()).toHaveLength(2);
    expect(reportCalls('2026-12-04')).toHaveLength(2);
    expect(calls).toHaveLength(4);
  });

  it('[C10] N: a stale answer is dropped — pick A, then B; B resolves, then A → B shows', async () => {
    const pending: Record<string, (v: { status: number; body: unknown }) => void> = {};
    reportAns = (id) => {
      if (id === '2026-12-04') return { status: 200, body: report(id) };
      return new Promise((res) => { pending[id] = res; });
    };
    renderAt();
    await screen.findByTestId('nf-title');
    fireEvent.change(screen.getByTestId('nf-picker'), { target: { value: '2026-12-04-preopen' } });
    await waitFor(() => expect(pending['2026-12-04-preopen']).toBeTypeOf('function'));
    fireEvent.change(screen.getByTestId('nf-picker'), { target: { value: '2026-12-03' } });
    await waitFor(() => expect(pending['2026-12-03']).toBeTypeOf('function'));
    await act(async () => { pending['2026-12-03']({ status: 200, body: report('2026-12-03', { title: 'Title B' }) }); });
    expect(await screen.findByText('Title B')).toBeInTheDocument();
    await act(async () => { pending['2026-12-04-preopen']({ status: 200, body: report('2026-12-04-preopen', { title: 'Title A' }) }); });
    expect(screen.getByTestId('nf-title').textContent).toBe('Title B');
    expect(screen.queryByText('Title A')).toBeNull();
  });
});

describe('XSS [C3]', () => {
  it('N: a script title is text; a javascript: link is no anchor; every anchor is https with rel', async () => {
    reportAns = (id) => ({ status: 200, body: report(id, { claims: [
      { id: 'c1', order: 1, title: '<script>alert(1)</script>', label: 'FUD', md: 'see [x](javascript:alert(1)) and https://www.reuters.com/a', exposed: [] },
    ] }) });
    renderAt();
    fireEvent.click(await screen.findByTestId('nf-claim-toggle-c1'));
    expect(document.querySelector('script')).toBeNull();
    expect(screen.getByTestId('nf-claim-toggle-c1')).toHaveTextContent('<script>alert(1)</script>');
    const body = screen.getByTestId('nf-claim-body-c1');
    expect(body.querySelectorAll('a')).toHaveLength(1);
    expect(body.querySelector('a')?.getAttribute('href')).toBe('https://www.reuters.com/a');
    for (const a of Array.from(body.querySelectorAll('a'))) {
      expect(a.getAttribute('href') || '').not.toMatch(/javascript/i);
    }
    for (const a of Array.from(document.querySelectorAll('[data-testid="news-fud-view"] a'))) {
      expect(a.getAttribute('href') || '').toMatch(/^https:\/\//);
      expect(a.getAttribute('rel')).toBe('noopener noreferrer');
    }
  });
});

describe('the ⓘ fold', () => {
  it('closed by default (note not shown on landing); the toggle opens it', async () => {
    renderAt();
    await screen.findByTestId('nf-title');
    const body = screen.getByTestId('nf-fold-body');
    expect(body).toHaveAttribute('hidden');
    expect(screen.getByTestId('nf-note')).toHaveTextContent('The served note words. Not advice.');
    expect(screen.getByTestId('nf-preamble')).toHaveTextContent('Preamble words of the run.');
    fireEvent.click(screen.getByTestId('nf-fold-toggle'));
    expect(screen.getByTestId('nf-fold-body')).not.toHaveAttribute('hidden');
  });
});

/* tsc-safe source read (the GajjalaBoard.potential.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('source guards', () => {
  it('no dangerouslySetInnerHTML; css wraps; N: no nowrap on an nf- rule; N: no bounce; N: no Today', async () => {
    const view = await readSource('src/components/NewsFudView.tsx');
    const css = await readSource('src/styles/newsFud.css');
    expect(view).not.toContain('dangerouslySetInnerHTML');
    expect(view).not.toContain('innerHTML');
    expect(css).toContain('min-width: 0');
    expect(css).toContain('overflow-wrap: anywhere');
    for (const rule of css.split('}')) {
      if (/\.nf-/.test(rule)) expect(rule).not.toMatch(/white-space:\s*nowrap/);
    }
    expect(view.toLowerCase()).not.toContain('bounce');
    expect(css.toLowerCase()).not.toContain('bounce');
    expect(view).not.toMatch(/\bToday\b/);
    expect(view).toContain('<MarkdownLite rich');
  });
});
