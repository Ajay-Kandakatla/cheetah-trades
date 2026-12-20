/* 📰 SepaCandidateCard — the overnight-news chip is SYMBOL-FED from the ONE shared /chips read (spec news_track §4
 * fe-chip 6). Owner only (hooks/userCache, never a fetch of its own); on the always-visible symbol line; a tap opens
 * the Overnight view and never calls the card's onSelect. Negative cases marked N. Harness: SepaCandidateCard.stageTurn. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SepaCandidateCard } from './SepaCandidateCard';
import { _resetNewsOvernightChips } from '../hooks/useNewsOvernightChips';
import { publishCachedUser } from '../hooks/userCache';
import type { CurrentUser } from '../hooks/useUser';
import { NOC_PATH } from '../lib/newsOvernightChip';

class NoopEventSource {
  close() {}
  addEventListener() {}
  removeEventListener() {}
  onmessage: unknown = null;
  onerror: unknown = null;
}

const base = { email: 'someone@example.invalid', display_name: 'X', given_name: null, picture: null, is_default_user: false };
const OWNER: CurrentUser = { ...base, is_admin: true, is_primary_admin: true };
const HOUSE: CurrentUser = { ...base, is_admin: true, is_primary_admin: false };

const BLOCK = {
  side: 'no_read', n: 1, score: 0.0, yes: 0, no: 0, unknown: 1,
  session: '2026-12-21', badge: 'UNMEASURED', measured: false,
  text: '📰 no read · n 1 · UNMEASURED',
  title: 'Overnight news · session 2026-12-21 · Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET\n1 headline: 0 good, 0 bad, 1 unknown → no read (score 0.00)\nUNMEASURED on this app\'s data — a label, not a forecast.\nDisplay only — gates nothing. Tap for the headlines.',
  href: '/chart-maps?tab=news&view=overnight&session=2026-12-21',
};
const PAYLOAD = { ok: true, reason: null, session: '2026-12-21', badge: 'UNMEASURED', measured: false, refresh_sec: 1800,
                  counts: { bullish: 0, bearish: 0, no_read: 1 }, by_symbol: { KO: BLOCK } };

let fetchSpy: ReturnType<typeof vi.fn>;
const chipCalls = () => fetchSpy.mock.calls.filter((c) => String(c[0]).endsWith(NOC_PATH)).length;

beforeEach(() => {
  _resetNewsOvernightChips();
  vi.stubGlobal('EventSource', NoopEventSource);
  fetchSpy = vi.fn(async (u: string) => {
    if (String(u).endsWith(NOC_PATH)) return { ok: true, status: 200, json: async () => PAYLOAD } as unknown as Response;
    return { ok: true, status: 200, json: async () => null, text: async () => '' } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchSpy);
});
afterEach(() => {
  cleanup();
  act(() => publishCachedUser(null));
  _resetNewsOvernightChips();
  vi.unstubAllGlobals();
});

const ROW = (symbol = 'KO') => ({
  symbol, name: 'Coca-Cola', score: 72, rating: 'B', last_close: 70,
  trend: { passed: 8, checks: {} }, stage: { stage: 2, label: 'Stage 2', dist_200_pct: 10 },
});

let loc = '';
function Probe() { const l = useLocation(); loc = l.pathname + l.search; return null; }

function mount(symbol = 'KO', onSelect = vi.fn()) {
  render(
    <MemoryRouter initialEntries={['/sepa']}>
      <Probe />
      <SepaCandidateCard row={ROW(symbol) as any} onSelect={onSelect} />
    </MemoryRouter>,
  );
  return onSelect;
}

const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); await new Promise((r) => setTimeout(r, 0)); });

describe('📰 chip on the SEPA card', () => {
  it('owner + a map holding the card symbol → the served chip on the symbol line, ONE /chips fetch', async () => {
    publishCachedUser(OWNER);
    mount();
    await flush();
    const chip = await screen.findByTestId('noc-chip');
    expect(chip.tagName).toBe('BUTTON');
    expect(chip.textContent).toBe(BLOCK.text);
    expect(chip.getAttribute('title')).toBe(BLOCK.title);
    expect(chip.getAttribute('data-side')).toBe('no_read');
    expect(chip.className).toBe('sepa-tag sepa-tag-muted noc-chip noc-chip--no_read');
    expect(chip.closest('.sepa-card__sym-line')).toBeTruthy();
    expect(chipCalls()).toBe(1);
  });

  it('N: the card symbol absent from the map → no chip', async () => {
    publishCachedUser(OWNER);
    mount('PEP');
    await flush();
    expect(screen.queryByTestId('noc-chip')).toBeNull();
    expect(chipCalls()).toBe(1);
  });

  it('N: a non-owner → no chip and ZERO /chips fetches', async () => {
    publishCachedUser(HOUSE);
    mount();
    await flush();
    expect(screen.queryByTestId('noc-chip')).toBeNull();
    expect(chipCalls()).toBe(0);
  });

  it('N: no cached user → no chip and ZERO /chips fetches', async () => {
    mount();
    await flush();
    expect(screen.queryByTestId('noc-chip')).toBeNull();
    expect(chipCalls()).toBe(0);
  });

  it('a click on the chip opens the Overnight view and does not call onSelect', async () => {
    publishCachedUser(OWNER);
    const onSelect = mount();
    await flush();
    const chip = await screen.findByTestId('noc-chip');
    fireEvent.click(chip);
    expect(onSelect).not.toHaveBeenCalled();
    expect(loc).toBe(BLOCK.href);
    fireEvent.click(chip.closest('.sepa-card__sym-line')!);       // control: the card's own click still reaches onSelect
    expect(onSelect).toHaveBeenCalledTimes(1);
  });
});
