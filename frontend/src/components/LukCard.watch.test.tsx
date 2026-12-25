import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import LukBoard from './LukBoard';
import { LukCard } from './LukCard';
import type { CardLiveAnswer } from '../lib/cardLive';
import { lukNewLiveEnds, lukSplitLive, type LukTile } from '../lib/luk';

/* 2026-12-25 — the served watch block (early-close review: 2026-12-24 closed 13:00 ET; Z entry bar 13:15, GDX 10:20).
 * Every word is a stand-in for a served string. NEGATIVES: no block / a flag that is not strictly true / a blank word →
 * nothing prints; a served trade_text is not said twice; the watch words never mark a card ended or fold it. */

vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));

const HISTORY = 'served history words 13:00';
const WATCH = 'served watch words 13:00';
const EXIT = 'served exit words';
const NOTE = 'served note words';
const tile = (extra: Record<string, unknown> = {}): LukTile => ({
  symbol: 'Z', href: '/sepa/Z', setup: 'pullback_short', side: 'short', state: 'listed', state_label: 'listed',
  trigger_text: 'trigger 27.75', stop_text: 'stop 27.85', criteria: [], chips: null, bars5: [], ...extra,
} as LukTile);
const mount = (t: LukTile) => render(<MemoryRouter><LukCard tile={t} /></MemoryRouter>).container;
const q = (c: HTMLElement, id: string) => c.querySelector(`[data-testid="${id}"]`);

describe('LukCard — the served watch block', () => {
  it('history words + watch words print as pills; the plan still shows', () => {
    const c = mount(tile({ watch: { ended: true, ended_text: WATCH, exit_text: null, history_only: true, history_text: HISTORY } }));
    expect(q(c, 'luk-history-Z')!.textContent).toBe(HISTORY);
    expect(q(c, 'luk-watch-Z')!.textContent).toBe(WATCH);
    expect(q(c, 'luk-watch-exit-Z')).toBeNull();
    expect(q(c, 'luk-trigger-Z')!.textContent).toBe('trigger 27.75');
    const card = q(c, 'luk-tile-Z')!;
    expect(card.getAttribute('data-history-only')).toBe('true');
    expect(card.getAttribute('data-watch-ended')).toBe('true');
    expect(card.getAttribute('data-ended')).toBeNull();
  });
  it('the exit words are their own line, apart from the watch pill, and never an ended card', () => {
    const c = mount(tile({ symbol: 'GDX', state: 'triggered',
      watch: { ended: true, ended_text: WATCH, exit_text: EXIT, history_only: false, history_text: null } }));
    expect(q(c, 'luk-watch-exit-GDX')!.textContent).toBe(EXIT);
    expect(q(c, 'luk-watch-GDX')!.textContent).toBe(WATCH);
    expect(q(c, 'luk-history-GDX')).toBeNull();
    expect(q(c, 'luk-ended-GDX')).toBeNull();
    expect(q(c, 'luk-tile-GDX')!.getAttribute('data-state')).toBe('triggered');
  });
  it('NEGATIVE: a served trade_text already says the window — the watch pill is not printed twice', () => {
    const c = mount(tile({ trade_text: 'served window', watch: { ended: true, ended_text: WATCH, exit_text: EXIT } }));
    expect(q(c, 'luk-trade-Z')!.textContent).toBe('served window');
    expect(q(c, 'luk-watch-Z')).toBeNull();
    expect(q(c, 'luk-watch-exit-Z')!.textContent).toBe(EXIT);
  });
  it('a card the live poll folds at its stop states its exit and never "exit not known"; before the fold it does', () => {
    const t = tile({ symbol: 'LNG', side: null, setup: 'pullback_reversal', state: 'triggered', stop: 9.5,
      trade_text: 'served window', live_fold: { kind: 'under_stop', session: 'rth', until_epoch: 2000, text: 'served fold words' },
      watch: { ended: true, ended_text: WATCH, exit_text: EXIT, history_only: false, history_text: null } });
    expect(q(mount(t), 'luk-watch-exit-LNG')!.textContent).toBe(EXIT);
    const answer = { session: 'rth', as_of_epoch: 1000,
      quotes: { LNG: { price: 9.4, vs: { kind: 'under_stop', text: 'served vs words' } } } } as unknown as CardLiveAnswer;
    const { live, ended } = lukSplitLive([t], lukNewLiveEnds([t], answer, {})!);
    expect([live.length, ended.length]).toEqual([0, 1]);
    const c = mount(ended[0]);
    expect(q(c, 'luk-ended-LNG')!.textContent).toBe('served fold words');
    expect(q(c, 'luk-watch-LNG')!.textContent).toBe(WATCH);
    expect(q(c, 'luk-watch-exit-LNG')).toBeNull();
  });
  it('NEGATIVE: a served ended card never prints the exit-not-known words', () => {
    const c = mount(tile({ ended: true, ended_text: 'served exit', watch: { ended: true, ended_text: WATCH, exit_text: EXIT } }));
    expect(q(c, 'luk-ended-Z')!.textContent).toBe('served exit');
    expect(q(c, 'luk-watch-exit-Z')).toBeNull();
  });
  for (const watch of [undefined, null, {}, { ended: false, ended_text: WATCH, exit_text: EXIT, history_only: false, history_text: HISTORY },
    { ended: null, ended_text: WATCH, exit_text: EXIT, history_only: 'true', history_text: HISTORY },
    { ended: true, ended_text: ' ', exit_text: '', history_only: true, history_text: '  ' }]) {
    it(`NEGATIVE: watch ${JSON.stringify(watch)} → no words`, () => {
      const c = mount(tile({ watch }));
      for (const id of ['luk-history-Z', 'luk-watch-Z', 'luk-watch-exit-Z']) expect(q(c, id)).toBeNull();
      expect(q(c, 'luk-tile-Z')!.getAttribute('data-history-only')).toBeNull();
    });
  }
});

describe('LukBoard — the served watch line', () => {
  afterEach(() => { vi.unstubAllGlobals(); });
  const show = async (watch: unknown) => {
    const board = { tab: 'luk', title: 'served title', session: { refresh_sec: 0 }, subs: [], sub: 'shorts', tiles: [], watch };
    vi.stubGlobal('fetch', vi.fn(async (u: string) => ({
      ok: true, status: 200, json: async () => (String(u).includes('/chart-maps/luk') ? board : {}),
    })));
    render(<MemoryRouter initialEntries={['/chart-maps?tab=luk&sub=shorts']}><LukBoard /></MemoryRouter>);
    await waitFor(() => expect(screen.getByTestId('luk-title')).toBeTruthy());
  };
  it('prints once the session closed, with the served note as its title', async () => {
    await show({ ended: true, ended_text: WATCH, note_text: NOTE });
    expect(screen.getByTestId('luk-watch-ended').textContent).toBe(WATCH);
    expect(screen.getByTestId('luk-watch-ended').getAttribute('title')).toBe(NOTE);
  });
  for (const w of [undefined, null, { ended: false, ended_text: WATCH }, { ended: true, ended_text: null }]) {
    it(`NEGATIVE: watch ${JSON.stringify(w)} → no line`, async () => {
      await show(w);
      expect(screen.queryByTestId('luk-watch-ended')).toBeNull();
    });
  }
});
