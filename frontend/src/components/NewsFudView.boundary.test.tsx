/* 🧾 NewsFudView — the report-body error boundary (2026-12-04, News FUD spec §3.5, critique C3).
 * MarkdownLite is mocked to THROW; the picker, 🔄 and the page around it must survive, and the next run (the boundary
 * is keyed on the run) draws again once the renderer works. Negative cases marked N. */
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const ctl = vi.hoisted(() => ({ throwing: true }));

vi.mock('../lib/markdownLite', () => ({
  MarkdownLite: ({ text }: { text: string; rich?: boolean }) => {
    if (ctl.throwing) throw new Error('renderer exploded');
    return <div data-testid="md-ok">{text}</div>;
  },
  safeHref: () => null,
}));

import NewsFudView from './NewsFudView';

const report = (id: string) => ({
  run_id: id, date: id.slice(0, 10), title: `Report ${id}`, label_counts: { REAL: 1 },
  day: { answer_md: `Answer of ${id}`, preamble_md: 'p' },
  claims: [{ id: 'c1', title: 'T', label: 'REAL', md: 'b', exposed: [] }],
});
const LIST = { ok: true, note: 'n', reports: [{ run_id: '2026-12-04', n_claims: 1 }, { run_id: '2026-12-03', n_claims: 1 }] };

function Loc() {
  const l = useLocation();
  return <p data-testid="loc">{l.search}</p>;
}

beforeEach(() => {
  ctl.throwing = true;
  vi.spyOn(console, 'error').mockImplementation(() => {});
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const m = String(u).match(/\/chart-maps\/news\/fud\/([^/?]+)$/);
    const body = m ? report(decodeURIComponent(m[1])) : LIST;
    return { ok: true, status: 200, json: async () => body };
  }));
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('NfBoundary', () => {
  it('a throwing renderer → nf-report-crash; N: the picker, 🔄 and the page are still there; the next run draws', async () => {
    render(
      <MemoryRouter initialEntries={['/chart-maps?tab=news&view=fud']}>
        <p data-testid="around">page around</p>
        <NewsFudView />
        <Loc />
      </MemoryRouter>,
    );
    expect(await screen.findByTestId('nf-report-crash'))
      .toHaveTextContent('This report could not be drawn. Pick another one above.');
    expect(screen.getByTestId('news-fud-view')).toBeInTheDocument();
    expect(screen.getByTestId('nf-picker')).toBeInTheDocument();
    expect(screen.getByTestId('nf-refresh')).toBeInTheDocument();
    expect(screen.getByTestId('nf-fold-toggle')).toBeInTheDocument();
    expect(screen.getByTestId('around')).toBeInTheDocument();
    expect(screen.queryByTestId('nf-title')).toBeNull();

    ctl.throwing = false;
    fireEvent.change(screen.getByTestId('nf-picker'), { target: { value: '2026-12-03' } });
    await waitFor(() => expect(new URLSearchParams(screen.getByTestId('loc').textContent || '').get('run')).toBe('2026-12-03'));
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('Report 2026-12-03');
    expect(screen.queryByTestId('nf-report-crash')).toBeNull();
    expect(screen.getByTestId('nf-body-answer')).toHaveTextContent('Answer of 2026-12-03');
  });

  it('N: 🔄 remounts the boundary too (keyed on the list answer)', async () => {
    render(
      <MemoryRouter initialEntries={['/chart-maps?tab=news&view=fud']}>
        <NewsFudView />
      </MemoryRouter>,
    );
    await screen.findByTestId('nf-report-crash');
    ctl.throwing = false;
    fireEvent.click(screen.getByTestId('nf-refresh'));
    expect(await screen.findByTestId('nf-title')).toHaveTextContent('Report 2026-12-04');
    expect(screen.queryByTestId('nf-report-crash')).toBeNull();
  });
});
