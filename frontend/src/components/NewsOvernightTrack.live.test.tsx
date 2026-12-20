/* 🧾 NewsOvernightTrack — the REAL /track payload (spec §5.3 item 2), captured 2026-12-20 13:08 ET from
 * news_overnight_track.served() against the live store (read-only probe). Every served line must print,
 * no NaN / undefined / null may reach the screen, and the after-the-open row stays apart. Negatives marked N. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsOvernightTrack from './NewsOvernightTrack';
import { NTR_PATH } from '../lib/newsOvernightTrack';
import { resetGgFold } from '../lib/ggFold';
import LIVE from './__fixtures__/news_overnight_track_live_2026_12_20.json';

type Obj = Record<string, unknown>;
const P = LIVE as unknown as Obj;
let body: unknown = P;
let status = 200;

beforeEach(() => {
  body = P;
  status = 200;
  try { localStorage.clear(); } catch { /* blocked storage is fine */ }
  resetGgFold();
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    expect(String(u).endsWith(NTR_PATH)).toBe(true);
    return { ok: status >= 200 && status < 300, status, json: async () => body };
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function openFold() {
  render(<NewsOvernightTrack onStep={() => {}} />);
  const d = screen.getByTestId('ntr') as HTMLDetailsElement;
  act(() => { d.open = true; fireEvent(d, new Event('toggle')); });
  await screen.findByTestId('ntr-refresh');
  return screen.getByTestId('ntr').textContent || '';
}

const linesOf = (v: unknown): string[] => (Array.isArray(v) ? v.filter((s): s is string => typeof s === 'string') : []);

describe('real /track payload through the real fold', () => {
  it('the payload is the shape the fold expects', () => {
    expect(P.ok).toBe(true);
    expect(P.badge).toBe('UNMEASURED');
    expect(Array.isArray(P.sessions)).toBe(true);
  });

  it('every served line prints verbatim', async () => {
    const text = await openFold();
    const served: string[] = [];
    for (const k of ['state_line', 'late_line', 'pending_line']) if (typeof P[k] === 'string') served.push(P[k] as string);
    const cum = (P.cumulative || {}) as Obj;
    for (const kind of ['live', 'late']) {
      const b = cum[kind] as Obj | null;
      if (b) served.push(...linesOf(b.excess_lines));
    }
    expect(served.length).toBeGreaterThan(0);
    for (const s of served) expect(text).toContain(s);
  });

  it('N: no NaN, undefined, null or Infinity reaches the screen', async () => {
    const text = await openFold();
    expect(text).not.toMatch(/NaN|undefined|null|Infinity/);
  });

  it('every served session gets its own row; the 12-18 row reads as scored after the open', async () => {
    await openFold();
    const rows = screen.getAllByTestId('ntr-row');
    const sessions = (P.sessions as Obj[]).map((s) => String(s.session));
    const shown = rows.map((tr) => within(tr).queryByTestId('ntr-session-btn')?.textContent);
    for (const s of sessions) expect(shown).toContain(s);
    const r1218 = rows.find((tr) => within(tr).queryByTestId('ntr-session-btn')?.textContent === '2026-12-18')!;
    expect(r1218.textContent || '').toMatch(/after the open/i);
  });

  it('N: the open session (12-21) prints no win-rate percent', async () => {
    await openFold();
    const r = screen.getAllByTestId('ntr-row')
      .find((tr) => within(tr).queryByTestId('ntr-session-btn')?.textContent === '2026-12-21')!;
    expect(within(r).getByTestId('ntr-c-bull-win').textContent || '').not.toMatch(/%/);
    expect(within(r).getByTestId('ntr-c-bear-win').textContent || '').not.toMatch(/%/);
  });

  it('N: a 404 on the same fold shows no numbers from the payload', async () => {
    status = 404;
    body = { detail: 'Not Found' };
    render(<NewsOvernightTrack onStep={() => {}} />);
    const d = screen.getByTestId('ntr') as HTMLDetailsElement;
    act(() => { d.open = true; fireEvent(d, new Event('toggle')); });
    await screen.findByText(/Not available/);
    expect(screen.getByTestId('ntr').textContent || '').not.toContain('66.7');
  });
});
