/* 🌙 NewsTabBoard — the 📰 / 🧾 / 🌙 switch (2026-12-20, spec §3.5 / P4). Negative cases marked N.
 * The owner flag comes from hooks/userCache (never a fetch). NewsTabBoard.fud.test.tsx stays unchanged beside this. */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsTabBoard from './NewsTabBoard';
import { publishCachedUser } from '../hooks/userCache';
import type { CurrentUser } from '../hooks/useUser';
import { resetGgFold } from '../lib/ggFold';

const base = { email: 'someone@example.invalid', display_name: 'X', given_name: null, picture: null, is_default_user: false };
const OWNER: CurrentUser = { ...base, is_admin: true, is_primary_admin: true };
const HOUSE: CurrentUser = { ...base, is_admin: true, is_primary_admin: false };

const OVERNIGHT = {
  ok: true, session: '2026-12-21', window_label: 'Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET', badge: 'UNMEASURED',
  bullish: [{ symbol: 'AAA', score: 1, n: 1, reaction_state: 'pending', headlines: [] }], bearish: [],
  info: { lines: [] },
};

let calls: string[] = [];

beforeEach(() => {
  calls = [];
  resetGgFold();
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const url = String(u);
    calls.push(url);
    if (/\/chart-maps\/news\/overnight(\?|$)/.test(url)) {
      return { ok: true, status: 200, json: async () => OVERNIGHT };
    }
    if (/\/chart-maps\/news\/fud$/.test(url)) {
      return { ok: true, status: 200, json: async () => ({ ok: true, reports: [], count: 0, note: 'n' }) };
    }
    return { ok: true, status: 200, json: async () => ({}) };
  }));
});

afterEach(() => {
  act(() => publishCachedUser(null));
  vi.unstubAllGlobals();
});

function Loc() {
  const l = useLocation();
  return <p data-testid="loc">{l.search}</p>;
}

function renderAt(search: string) {
  render(
    <MemoryRouter initialEntries={[`/chart-maps${search}`]}>
      <NewsTabBoard />
      <Loc />
    </MemoryRouter>,
  );
}

const loc = () => new URLSearchParams(screen.getByTestId('loc').textContent || '');

describe('🌙 chips', () => {
  it('the owner sees three chips, 🌙 third with its label', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news');
    await screen.findByTestId('news-tab-board');
    const chips = screen.getAllByRole('button', { pressed: false }).concat(screen.getAllByRole('button', { pressed: true }))
      .filter((b) => (b.getAttribute('data-testid') || '').startsWith('nt-newsview-'));
    expect(chips).toHaveLength(3);
    expect(screen.getByTestId('nt-newsview-overnight')).toHaveTextContent('\u{1F319} Overnight news');
    expect(screen.getByTestId('nt-newsview-overnight')).toHaveAttribute('aria-pressed', 'false');
    const order = Array.from(document.querySelectorAll('[data-testid^="nt-newsview-"]')).map((e) => e.getAttribute('data-testid'));
    expect(order).toEqual(['nt-newsview-market', 'nt-newsview-fud', 'nt-newsview-overnight']);
  });

  it('N: a non-owner on ?tab=news sees no chip at all', async () => {
    publishCachedUser(HOUSE);
    renderAt('?tab=news');
    await screen.findByTestId('news-tab-board');
    expect(document.querySelectorAll('[data-testid^="nt-newsview-"]')).toHaveLength(0);
  });

  it('N: a non-owner on view=overnight sees 📰 + 🌙 only (no 🧾)', async () => {
    publishCachedUser(HOUSE);
    renderAt('?tab=news&view=overnight');
    await screen.findByTestId('news-overnight-view');
    expect(screen.getByTestId('nt-newsview-market')).toBeInTheDocument();
    expect(screen.getByTestId('nt-newsview-overnight')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByTestId('nt-newsview-fud')).toBeNull();
  });
});

describe('🌙 the view', () => {
  it('view=overnight mounts NewsOvernightView; N: fetches neither /chart-maps/news nor /chart-maps/news/fud', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news&view=overnight');
    expect(await screen.findByTestId('news-overnight-view')).toBeInTheDocument();
    await screen.findByTestId('no-cols');
    expect(screen.queryByTestId('news-tab-board')).toBeNull();
    expect(screen.queryByTestId('news-fud-view')).toBeNull();
    expect(calls.some((u) => /\/chart-maps\/news$/.test(u))).toBe(false);
    expect(calls.some((u) => /\/chart-maps\/news\/fud(\/|$)/.test(u))).toBe(false);
    expect(calls.filter((u) => /\/chart-maps\/news\/overnight(\?|$)/.test(u))).toHaveLength(1);
  });

  it('the owner clicking 🌙 mounts it; clicking 📰 returns and N: `view` AND `session` are gone', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news&run=2026-12-03&session=2026-12-18');
    await screen.findByTestId('news-tab-board');
    fireEvent.click(screen.getByTestId('nt-newsview-overnight'));
    expect(await screen.findByTestId('news-overnight-view')).toBeInTheDocument();
    await waitFor(() => expect(loc().get('view')).toBe('overnight'));
    expect(loc().has('run')).toBe(false);
    expect(loc().get('session')).toBe('2026-12-18');
    fireEvent.click(screen.getByTestId('nt-newsview-market'));
    expect(await screen.findByTestId('news-tab-board')).toBeInTheDocument();
    await waitFor(() => expect(loc().has('view')).toBe(false));
    expect(loc().has('session')).toBe(false);
    expect(loc().has('run')).toBe(false);
    expect(loc().get('tab')).toBe('news');
  });

  it('🧾 from 🌙 drops `session`', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news&view=overnight&session=2026-12-18');
    await screen.findByTestId('news-overnight-view');
    fireEvent.click(screen.getByTestId('nt-newsview-fud'));
    expect(await screen.findByTestId('news-fud-view')).toBeInTheDocument();
    await waitFor(() => expect(loc().get('view')).toBe('fud'));
    expect(loc().has('session')).toBe(false);
  });

  it('N: view=timeline (🚩\'s value) still shows the market board, not the overnight view', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news&view=timeline');
    expect(await screen.findByTestId('news-tab-board')).toBeInTheDocument();
    expect(screen.queryByTestId('news-overnight-view')).toBeNull();
    expect(screen.getByTestId('nt-newsview-market')).toHaveAttribute('aria-pressed', 'true');
    expect(calls.some((u) => u.includes('/chart-maps/news/overnight'))).toBe(false);
  });
});

/* tsc-safe source read (the GajjalaBoard.potential test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('🌙 source guards', () => {
  it('mounts <NewsOvernightView />, keeps <NewsFudView /> and useCachedUser(, and the contract lines', async () => {
    const src = await readSource('src/components/NewsTabBoard.tsx');
    expect(src).toContain('<NewsOvernightView />');
    expect(src).toContain('<NewsFudView />');
    expect(src).toContain('useCachedUser(');
    expect(src).toContain('no ticker rows on this tab');
    expect(src).toContain('no read on this board to rank by');
    expect(src).toContain('plain');
    expect(src).toMatch(/House\s+(\*\s+)?chips there are HIS CALL/);
    expect(src).not.toContain('useCurrentUser');
  });
});
