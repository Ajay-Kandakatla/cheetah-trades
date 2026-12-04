/* 🧾 userCache — the /auth/me answer another component already fetched, readable WITHOUT a fetch (2026-12-04,
 * News FUD spec §3.6, the useMyMenu.ts store shape).
 *
 * Why a new module: 61 test files replace `hooks/useUser` with a factory that returns ONLY `useCurrentUser`; a new
 * export there would be undefined under every one of those mocks (planner P3). And NewsTabBoard must not start an
 * /auth/me fetch of its own (NewsTabBoard.test.tsx pins exactly one fetch) — ChartMaps.tsx already asked.
 * useCurrentUser publishes here when its answer lands; nothing here ever fetches. */
import { useSyncExternalStore } from 'react';
import type { CurrentUser } from './useUser';                 // TYPE only — no runtime cycle

let _user: CurrentUser | null = null;
const _subs = new Set<() => void>();
const subscribe = (fn: () => void) => { _subs.add(fn); return () => { _subs.delete(fn); }; };
const snapshot = () => _user;

/** Called by useCurrentUser when /auth/me lands (and by tests). */
export function publishCachedUser(u: CurrentUser | null): void { _user = u; _subs.forEach((fn) => fn()); }
/** The cached /auth/me answer, or null while nobody has fetched it. NEVER fetches. */
export function useCachedUser(): CurrentUser | null { return useSyncExternalStore(subscribe, snapshot, snapshot); }
