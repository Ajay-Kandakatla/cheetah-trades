/* 🧾 NewsTabBoard — the 📰 / 🧾 switch (2026-12-04, News FUD spec §3.6). Negative cases marked N.
 * The owner flag comes from hooks/userCache (never a fetch); the market view still fetches exactly ONCE. */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsTabBoard from './NewsTabBoard';
import { publishCachedUser } from '../hooks/userCache';
import type { CurrentUser } from '../hooks/useUser';

const base = { email: 'someone@example.invalid', display_name: 'X', given_name: null, picture: null, is_default_user: false };
const OWNER: CurrentUser = { ...base, is_admin: true, is_primary_admin: true };
const HOUSE: CurrentUser = { ...base, is_admin: true, is_primary_admin: false };

let calls: string[] = [];
let fudListStatus = 200;

beforeEach(() => {
  calls = [];
  fudListStatus = 200;
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const url = String(u);
    calls.push(url);
    if (/\/chart-maps\/news\/fud$/.test(url)) {
      return { ok: fudListStatus === 200, status: fudListStatus,
        json: async () => ({ ok: true, reports: [], count: 0, note: 'n' }) };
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

describe('who sees the chips [C7]', () => {
  it('N: nothing published, no view → the market board, NO chip, exactly ONE fetch ending /chart-maps/news', async () => {
    renderAt('?tab=news');
    expect(await screen.findByTestId('news-tab-board')).toBeInTheDocument();
    expect(screen.queryByTestId('nt-newsview-market')).toBeNull();
    expect(screen.queryByTestId('nt-newsview-fud')).toBeNull();
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatch(/\/chart-maps\/news$/);
  });

  it('N: a published NON-owner (admin, not primary) → no chip', async () => {
    publishCachedUser(HOUSE);
    renderAt('?tab=news');
    await screen.findByTestId('news-tab-board');
    expect(screen.queryByTestId('nt-newsview-fud')).toBeNull();
  });

  it('the published primary owner → both chips, 📰 pressed, still ONE fetch; N: no /auth/me', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news');
    await screen.findByTestId('news-tab-board');
    expect(screen.getByTestId('nt-newsview-market')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('nt-newsview-fud')).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByTestId('nt-newsview-fud')).toHaveTextContent('\u{1F9FE} FUD check');
    expect(calls).toHaveLength(1);
    expect(calls.some((u) => u.includes('/auth/me'))).toBe(false);
  });

  it('the chip appears when /auth/me lands after the board mounted (never a flash before)', async () => {
    renderAt('?tab=news');
    await screen.findByTestId('news-tab-board');
    expect(screen.queryByTestId('nt-newsview-fud')).toBeNull();
    act(() => publishCachedUser(OWNER));
    expect(screen.getByTestId('nt-newsview-fud')).toBeInTheDocument();
  });
});

describe('the FUD view', () => {
  it('view=fud → NewsFudView mounted; N: no fetch ending /chart-maps/news', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news&view=fud');
    expect(await screen.findByTestId('news-fud-view')).toBeInTheDocument();
    await screen.findByTestId('nf-empty');
    expect(screen.queryByTestId('news-tab-board')).toBeNull();
    expect(calls.some((u) => /\/chart-maps\/news$/.test(u))).toBe(false);
    expect(screen.getByTestId('nt-newsview-fud')).toHaveAttribute('aria-pressed', 'true');
  });

  it('N: view=fud with nothing published → the chips ARE shown and a list 404 shows nf-unavailable', async () => {
    fudListStatus = 404;
    renderAt('?tab=news&view=fud');
    expect(await screen.findByTestId('nf-unavailable')).toHaveTextContent('Not available.');
    expect(screen.getByTestId('nt-newsview-market')).toBeInTheDocument();
    expect(screen.getByTestId('nt-newsview-fud')).toBeInTheDocument();
  });

  it('the owner clicking 🧾 mounts the view; clicking 📰 returns and N: `run` is gone', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news&run=2026-12-03');
    await screen.findByTestId('news-tab-board');
    fireEvent.click(screen.getByTestId('nt-newsview-fud'));
    expect(await screen.findByTestId('news-fud-view')).toBeInTheDocument();
    await waitFor(() => expect(loc().get('view')).toBe('fud'));
    expect(loc().get('tab')).toBe('news');
    fireEvent.click(screen.getByTestId('nt-newsview-market'));
    expect(await screen.findByTestId('news-tab-board')).toBeInTheDocument();
    await waitFor(() => expect(loc().has('view')).toBe(false));
    expect(loc().has('run')).toBe(false);
    expect(loc().get('tab')).toBe('news');
  });

  it('N: view=timeline (🚩\'s value) shows the market board', async () => {
    publishCachedUser(OWNER);
    renderAt('?tab=news&view=timeline');
    expect(await screen.findByTestId('news-tab-board')).toBeInTheDocument();
    expect(screen.queryByTestId('news-fud-view')).toBeNull();
    expect(screen.getByTestId('nt-newsview-market')).toHaveAttribute('aria-pressed', 'true');
  });
});

/* tsc-safe source read (the GajjalaBoard.potential.test precedent): no node types in the app tsconfig. */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('source guards [C12]', () => {
  it('reads useCachedUser; N: never useCurrentUser, no house chip; keeps both contract phrases', async () => {
    const src = await readSource('src/components/NewsTabBoard.tsx');
    expect(src).toMatch(/import \{ useCachedUser \} from '\.\.\/hooks\/userCache'/);
    expect(src).not.toContain('useCurrentUser');
    expect(src).not.toContain('<GrowthChip ');
    expect(src).not.toContain('<ExplosiveChip ');
    expect(src).not.toContain('<ShortInterestChip ');
    expect(src).toContain('no ticker rows on this tab');
    expect(src).toContain('no read on this board to rank by');
    expect(src).toContain('exposed names');
    expect(src).toContain('volume table');
    expect(src).toContain('<ModelReadBlock b={payload.model_read} />');
    expect(src).toContain('<NewsFudView />');
  });
});
