/* 🧾 userCache (2026-12-04, News FUD spec §3.6, planner P3): the /auth/me answer, readable WITHOUT a fetch.
 * Negative cases marked N. useUser.ts keeps a module cache, so the real-hook cases import both modules fresh. */
import { act, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { CurrentUser } from './useUser';

const OWNER: CurrentUser = {
  email: 'owner@example.invalid', display_name: 'O', given_name: null, picture: null,
  is_default_user: false, is_admin: true, is_primary_admin: true,
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
});

async function fresh() {
  vi.resetModules();
  const cache = await import('./userCache');
  const user = await import('./useUser');
  return { ...cache, ...user };
}

describe('useCachedUser', () => {
  it('N: nothing published → null, and fetch is never called', async () => {
    const spy = vi.fn();
    vi.stubGlobal('fetch', spy);
    const { useCachedUser } = await fresh();
    function Reader() {
      const u = useCachedUser();
      return <p data-testid="r">{u ? u.email : 'none'}</p>;
    }
    render(<Reader />);
    expect(screen.getByTestId('r').textContent).toBe('none');
    expect(spy).not.toHaveBeenCalled();
  });

  it('publishCachedUser → every mounted reader re-renders; null clears it', async () => {
    const { useCachedUser, publishCachedUser } = await fresh();
    function Reader({ id }: { id: string }) {
      const u = useCachedUser();
      return <p data-testid={id}>{u ? String(u.is_primary_admin) : 'none'}</p>;
    }
    render(<><Reader id="a" /><Reader id="b" /></>);
    act(() => publishCachedUser(OWNER));
    expect(screen.getByTestId('a').textContent).toBe('true');
    expect(screen.getByTestId('b').textContent).toBe('true');
    act(() => publishCachedUser(null));
    expect(screen.getByTestId('a').textContent).toBe('none');
    expect(screen.getByTestId('b').textContent).toBe('none');
  });

  it('N: a failed /auth/me publishes nothing', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 401, json: async () => ({}) })));
    const { useCachedUser, useCurrentUser } = await fresh();
    function Fetcher() {
      const { loading } = useCurrentUser();
      return <p data-testid="f">{loading ? 'loading' : 'done'}</p>;
    }
    function Reader() {
      const u = useCachedUser();
      return <p data-testid="r">{u ? u.email : 'none'}</p>;
    }
    render(<><Fetcher /><Reader /></>);
    await waitFor(() => expect(screen.getByTestId('f').textContent).toBe('done'));
    expect(screen.getByTestId('r').textContent).toBe('none');
  });

  it('the real useCurrentUser publishes its /auth/me answer to a reader beside it', async () => {
    const spy = vi.fn(async (_u: string) => ({ ok: true, status: 200, json: async () => OWNER }));
    vi.stubGlobal('fetch', spy);
    const { useCachedUser, useCurrentUser } = await fresh();
    function Fetcher() {
      const { user } = useCurrentUser();
      return <p data-testid="f">{user ? user.email : 'none'}</p>;
    }
    function Reader() {
      const u = useCachedUser();
      return <p data-testid="r">{u?.is_primary_admin ? 'owner' : 'none'}</p>;
    }
    render(<><Fetcher /><Reader /></>);
    await waitFor(() => expect(screen.getByTestId('r').textContent).toBe('owner'));
    expect(screen.getByTestId('f').textContent).toBe(OWNER.email);
    expect(spy).toHaveBeenCalledTimes(1);
    expect(String(spy.mock.calls[0][0])).toMatch(/\/auth\/me$/);
  });
});
