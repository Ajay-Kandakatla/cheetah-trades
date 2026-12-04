/* 🧾 NewsFudView — the REAL payload (News FUD spec 2026-12-04, WP main-session M5; §3.5, §5.3).
 *
 * Fixture: __fixtures__/news_fud_report_live_2026_12_04_preopen.json = the 200 body GET
 * /chart-maps/news/fud/2026-12-04-preopen returns, built on the host venv with no Mongo and no network:
 * eod-audits/news/_tools/app_bundle.py (plain mode) on 2026-12-04_preopen.md + _work/2026-12-04_preopen/vol.json →
 * news_fud.validate_bundle → news_fud.ingest(written_at = the bundle's, into the tests' FakeColl) →
 * news_fud.report_response → rotation.api._scrub (exactly what the route serves). ingested_at = the build clock
 * (2026-12-04 04:48 ET); written_at = the report file's save time (03:35 ET).
 * This run is the hardest real shape: a DICT cell (prior3_day_vol_x) in every row, two all-null columns
 * (today_so_far_x, today_chg_pct), no volume stamp fields.
 *
 * Fixture grep before it was kept (spec M5):
 *  - the owner's address (ollama_chat.api.PRIMARY_ADMIN_EMAIL) and `@gmail.`: ZERO hits — nothing replaced.
 *  - `/Users/`: ONE hit, the caveats' "Files:" line (…/eod-audits/news/_work/2026-12-04/vol_probe.py). Allowed.
 *
 * NEGATIVES are marked N. The word `null` is NOT forbidden: this report's own prose says "null before 09:30". */
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsFudView from './NewsFudView';
import { NF_VOL_NO_STAMP } from '../lib/newsFud';
import { resetGgFold } from '../lib/ggFold';
import LIVE from './__fixtures__/news_fud_report_live_2026_12_04_preopen.json';

const RUN = '2026-12-04-preopen';
const R = LIVE as unknown as Record<string, unknown>;
const LIST = {
  ok: true, count: 1, measured: false, note: 'The served note words.',
  reports: [{
    run_id: R.run_id, date: R.date, title: R.title, label_counts: R.label_counts, n_claims: R.n_claims,
    written_at_iso: R.written_at_iso, written_at_label: R.written_at_label,
    ingested_at_iso: R.ingested_at_iso, ingested_at_label: R.ingested_at_label,
  }],
};

let calls: string[] = [];

beforeEach(() => {
  try { localStorage.clear(); } catch { /* blocked storage is fine */ }
  resetGgFold();
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const url = String(u);
    calls.push(url);
    const m = url.match(/\/chart-maps\/news\/fud\/([^/?]+)$/);
    const body = m ? (decodeURIComponent(m[1]) === RUN ? LIVE : null) : LIST;
    const status = body === null ? 404 : 200;
    return { ok: status === 200, status, json: async () => body ?? { detail: 'report not found' } };
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function mountAllOpen() {
  const view = render(
    <MemoryRouter initialEntries={['/chart-maps?tab=news&view=fud']}>
      <NewsFudView />
    </MemoryRouter>,
  );
  await screen.findByTestId('nf-title');
  fireEvent.click(screen.getByTestId('nf-fold-toggle'));
  const claims = screen.getAllByTestId(/^nf-claim-c\d+$/);
  for (const c of claims) {
    const id = c.getAttribute('data-testid')!.replace('nf-claim-', '');
    fireEvent.click(screen.getByTestId(`nf-claim-toggle-${id}`));
    expect(screen.getByTestId(`nf-claim-body-${id}`)).toBeInTheDocument();
  }
  for (const k of ['volume', 'mstr', 'dropped', 'caveats']) {
    fireEvent.click(screen.getByTestId(`nf-toggle-${k}`));
    expect(screen.getByTestId(`nf-body-${k}`)).toBeInTheDocument();
  }
  expect(screen.getByTestId('nf-body-answer')).toBeInTheDocument();
  fireEvent.click(screen.getByTestId('nf-toggle-perstock'));
  expect(screen.getByTestId('nf-body-perstock')).toBeInTheDocument();
  return { view, claims };
}

describe('NewsFudView — real 2026-12-04 pre-open payload', () => {
  it('the fixture is the pre-open run (guards the file itself)', () => {
    expect(R.run_id).toBe(RUN);
    expect(R.n_claims).toBe(8);
    expect(R.written_at_label).toBe('2026-12-04 03:35 ET');
  });

  it('draws, fetches the one served run, and shows the stamp line', async () => {
    await mountAllOpen();
    expect(calls.filter((u) => u.endsWith(`/chart-maps/news/fud/${RUN}`))).toHaveLength(1);
    expect(screen.queryByTestId('nf-report-crash')).toBeNull();
    expect(screen.queryByTestId('nf-report-error')).toBeNull();
    expect(screen.getByTestId('nf-title')).toHaveTextContent('News FUD check — 2026-12-04 (pre-open)');
    expect(screen.getByTestId('nf-asof')).toHaveTextContent('written 2026-12-04 03:35 ET');
  });

  it('8 claims, every one opens', async () => {
    const { claims } = await mountAllOpen();
    expect(claims).toHaveLength(8);
    expect(screen.getAllByTestId(/^nf-claim-body-c\d+$/)).toHaveLength(8);
  });

  it('[C4] volume: no-stamp as-of first, the run note under the table, report-day header words', async () => {
    await mountAllOpen();
    const body = screen.getByTestId('nf-body-volume');
    const asof = within(body).getByTestId('nf-vol-asof');
    expect(asof.textContent).toBe(NF_VOL_NO_STAMP);
    const table = within(body).getByTestId('nf-vol-table');
    expect(asof.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const legend = within(body).getByTestId('nf-vol-legend');
    expect(legend.textContent).toContain('fetched at 2026-12-04 03:21 ET');
    expect(table.compareDocumentPosition(legend) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const head = Array.from(table.querySelectorAll('thead th')).map((th) => th.textContent ?? '');
    expect(head).toContain('Report day premarket ×');
    expect(head).not.toContain('Report day so far ×');                 // N: all-null column
    expect(head).not.toContain('Report day %');                        // N: all-null column
    expect(head.some((h) => /today/i.test(h))).toBe(false);            // N
    expect(table.querySelectorAll('tbody tr')).toHaveLength(60);
  });

  it('N: no [object Object] / undefined / NaN text anywhere once everything is open', async () => {
    const { view } = await mountAllOpen();
    const text = view.container.textContent ?? '';
    expect(text.length).toBeGreaterThan(1000);
    expect(text).not.toContain('[object Object]');
    expect(text).not.toContain('undefined');
    expect(text).not.toContain('NaN');
  });

  it('N: every anchor is https with rel="noopener noreferrer"', async () => {
    const { view } = await mountAllOpen();
    const anchors = Array.from(view.container.querySelectorAll('a'));
    expect(anchors.length).toBeGreaterThan(0);
    for (const a of anchors) {
      expect(a.getAttribute('href') ?? '').toMatch(/^https:\/\//);
      expect(a.getAttribute('rel')).toBe('noopener noreferrer');
    }
    expect(view.container.querySelector('script')).toBeNull();
  });

  it('N: run=nope → the pre-open run is shown and "nope" is never requested', async () => {
    render(
      <MemoryRouter initialEntries={['/chart-maps?tab=news&view=fud&run=nope']}>
        <NewsFudView />
      </MemoryRouter>,
    );
    await screen.findByTestId('nf-run-missing');
    await waitFor(() => expect(screen.getByTestId('nf-title')).toBeInTheDocument());
    expect(calls.some((u) => u.endsWith('/chart-maps/news/fud/nope'))).toBe(false);
  });
});
