import { describe, it, expect, afterEach, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import { EnterableChip } from './EnterableChip';
import { ExplosiveChip } from './ExplosiveChip';
import { SignalWatchButton } from './SignalWatchButton';
import { SUPPORT_OUTER_CHIPS } from './SupportLevels';
import { POTUS_OUTER_CHIPS } from './PotusBoard';
import { EMA_OUTER_CHIPS } from './EmaFramesBoard';
import type { OuterChip } from '../lib/cardLadder';
import { outerChipsFor } from '../lib/outerChips';
import { VOYA } from '../lib/__fixtures__/cardLadder.tiles';
import { _resetSignalWatchlist } from '../hooks/useSignalWatchlist';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import { _resetAnalystTargetsCache } from '../hooks/useAnalystTargets';

/* 📋 D8 (2026-09-25): three wrappers print chips in their own head beside the
 * tile — the Support tab's sl-head (🚀 🎪 🧨 🎯), the POTUS pb-tile head
 * (🚀 🎪 🧨 🎯 + Signals) and the 9 EMA strip (🚀 🧨 🎯). The tile skips
 * exactly those, so each prints ONCE on the card. The wrapper's own chip is
 * drawn here the way the wrapper draws it, off the same read. */

const EXPLOSIVE = { room: { state: 'ROOM', room_pct: 7.2 }, floor: 'held', measured: { status: 'no_signal' } } as any;
const TILE = { ...VOYA, explosive: EXPLOSIVE };

/* The wrapper draws its own 🎯 / 🧨 off ITS read (the room endpoint); the
 * list the tile skips is outerChipsFor(base, tile, wrapperReads) — exactly
 * what SupportLevels / PotusBoard / EmaFramesBoard pass. */
type Reads = { enterable?: any; explosive?: any };
const card = (base: ReadonlyArray<OuterChip> | undefined, withWatch = false,
              reads: Reads = { enterable: TILE.enterable, explosive: TILE.explosive }) => render(
  <MemoryRouter>
    <div className="wrapper-head">
      <ExplosiveChip read={reads.explosive} />
      <EnterableChip read={reads.enterable} />
      {withWatch ? <SignalWatchButton symbol={TILE.symbol} /> : null}
    </div>
    <PatternChart tile={TILE}
                  outerChips={base ? outerChipsFor(base, TILE, { ...reads, outerStudy: null, tileStudy: null }) : undefined} />
  </MemoryRouter>,
);

const count = (re: RegExp) => screen.queryAllByText(re).length;

describe('outerChips — each wrapper chip prints once on the card', () => {
  afterEach(() => { cleanup(); _resetSignalWatchlist(); });

  it('Support: 🎯 and 🧨 once each', () => {
    /* 'analyst' joined the three lists: follow-up spec §3.2 (2026-12-27), the head prints the 🔭 chip. */
    expect(SUPPORT_OUTER_CHIPS).toEqual(['growth', 'promo', 'explosive', 'enterable', 'short', 'analyst']);
    card(SUPPORT_OUTER_CHIPS);
    expect(count(/^🎯 READY$/)).toBe(1);
    expect(count(/^🧨/)).toBe(1);
  });

  it('POTUS: 🎯, 🧨 and + Signals once each; the tile keeps Yahoo ↗', () => {
    expect(POTUS_OUTER_CHIPS).toEqual(['growth', 'promo', 'explosive', 'enterable', 'watch', 'short', 'analyst']);
    card(POTUS_OUTER_CHIPS, true);
    expect(count(/^🎯 READY$/)).toBe(1);
    expect(count(/^🧨/)).toBe(1);
    expect(screen.getAllByRole('button', { name: /VOYA (to|from) Signals/ })).toHaveLength(1);
    expect(screen.getByRole('button', { name: /VOYA on Yahoo Finance/ })).toBeInTheDocument();
  });

  it('9 EMA: 🎯 and 🧨 once each; 🪜 stays on the tile (the strip has none)', () => {
    expect(EMA_OUTER_CHIPS).toEqual(['growth', 'explosive', 'enterable', 'short', 'analyst']);
    const { container } = card(EMA_OUTER_CHIPS);
    expect(count(/^🎯 READY$/)).toBe(1);
    expect(count(/^🧨/)).toBe(1);
    expect(container.textContent).toContain('🪜 ceiling 2.7% wide');
  });

  it('NEGATIVE: with no outerChips (the Chart Maps grid) the tile prints its own — twice beside a wrapper chip', () => {
    card(undefined);
    expect(count(/^🎯 READY$/)).toBe(2);
    expect(count(/^🧨/)).toBe(2);
  });

  /* Repair 2026-09-25: the head's 🎯 / 🧨 come from a DIFFERENT endpoint than
   * the tile's. Skip the tile's copy only when the two chip strings are equal. */
  it('NEGATIVE: wrapper read absent (room loading / failed) → the tile keeps its 🎯 and 🧨', () => {
    for (const base of [SUPPORT_OUTER_CHIPS, POTUS_OUTER_CHIPS, EMA_OUTER_CHIPS]) {
      card(base, false, {});
      expect(count(/^🎯 READY$/)).toBe(1);
      expect(count(/^🧨/)).toBe(1);
      cleanup();
    }
  });

  it('NEGATIVE: wrapper 🎯 text differs from the tile\'s → both print (dedupe only on equality)', () => {
    const other = { ...TILE.enterable, verdict: 'WATCH', reason_short: ['down day'] };
    card(SUPPORT_OUTER_CHIPS, false, { enterable: other, explosive: TILE.explosive });
    expect(count(/^🎯 READY$/)).toBe(1);                   // the tile's own
    expect(count(/^🎯 WATCH · down day$/)).toBe(1);        // the head's
    expect(count(/^🧨/)).toBe(1);                          // equal → once
  });

  it('outerChipsFor: equal reads hand back the SAME array (PatternChart memo holds); unequal drop only that chip', () => {
    const same = outerChipsFor(POTUS_OUTER_CHIPS, TILE, { enterable: TILE.enterable, explosive: TILE.explosive });
    expect(same).toBe(POTUS_OUTER_CHIPS);
    const a = outerChipsFor(POTUS_OUTER_CHIPS, TILE, { explosive: TILE.explosive });
    expect(a).toEqual(['growth', 'promo', 'explosive', 'watch', 'short', 'analyst']);   // §3.2
    expect(outerChipsFor(POTUS_OUTER_CHIPS, TILE, { explosive: TILE.explosive })).toBe(a);
    expect(outerChipsFor(EMA_OUTER_CHIPS, TILE, {})).toEqual(['growth', 'short', 'analyst']);   // §3.2
    /* No read on either side → nothing to print twice → skip stands. */
    expect(outerChipsFor(EMA_OUTER_CHIPS, { enterable: null, explosive: null }, {})).toBe(EMA_OUTER_CHIPS);
  });
});

/* 🩳 short interest (2026-10-03): Support, POTUS and the 9 EMA strip print the
 * chip in their own head, so the tile skips its copy ('short' in each list);
 * a plain board tile prints it exactly once. */
describe('outerChips — 🩳 short interest prints once', () => {
  const SI = { symbol: 'VOYA', status: 'ok', chip: '🩳 SI 2.0% float · 1.5d · 9/15', title: 't', rows: [] };
  const stubSi = () => vi.stubGlobal('fetch', vi.fn(async (url: string) => (
    String(url).includes('/short-interest/map')
      ? { ok: true, json: async () => ({ items: { VOYA: SI }, n: 1, max_symbols: 200 }) }
      : { ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
  afterEach(() => { cleanup(); _resetSignalWatchlist(); _resetShortInterestCache(); vi.unstubAllGlobals(); });

  it('a plain board tile (no outerChips) renders the 🩳 chip once', async () => {
    _resetShortInterestCache(); stubSi();
    const { container } = render(<MemoryRouter><PatternChart tile={TILE} /></MemoryRouter>);
    await waitFor(() => expect(container.querySelectorAll('.cm-tile [data-testid=si-chip]')).toHaveLength(1));
    expect(container.querySelector('[data-testid=si-chip]')?.textContent).toBe(SI.chip);
  });

  it('NEGATIVE: Support / POTUS / 9 EMA tiles skip their own 🩳 (the wrapper head prints it)', async () => {
    for (const base of [SUPPORT_OUTER_CHIPS, POTUS_OUTER_CHIPS, EMA_OUTER_CHIPS]) {
      expect(base).toContain('short');
      _resetShortInterestCache(); stubSi();
      const { container, unmount } = render(
        <MemoryRouter>
          <PatternChart tile={TILE} outerChips={outerChipsFor(base, TILE, { enterable: TILE.enterable, explosive: TILE.explosive })} />
          <PatternChart tile={TILE} />
        </MemoryRouter>,
      );
      /* The sibling plain tile proves the read landed; the skipped tile has none. */
      await waitFor(() => expect(container.querySelectorAll('[data-testid=si-chip]')).toHaveLength(1));
      const tiles = container.querySelectorAll('.cm-tile');
      expect(tiles[0].querySelector('[data-testid=si-chip]')).toBeNull();
      expect(tiles[1].querySelector('[data-testid=si-chip]')).not.toBeNull();
      unmount();
      vi.unstubAllGlobals();
    }
  });
});

/* 🔭 analyst chip (2026-12-27, WP-5): a tile prints it once; a wrapper that lists 'analyst' prints its own copy instead. */
describe('outerChips — 🔭 analyst chip prints once', () => {
  const AT = {
    state: 'ok', tone: 'muted', text: '🔭 Analyst: Bullish · PT $90.00 · 12.0% below', compact: '🔭 Analyst: Bullish · 12.0% below', title: 't',
    band: null, discount_pct: 12, as_of: { price: '2026-12-24', copy: '2026-12-25', single_firm_action: '2026-12-03', rating: null },
  };
  const stubAt = () => vi.stubGlobal('fetch', vi.fn(async (url: string) => (
    String(url).includes('/analyst-targets/map')
      ? { ok: true, json: async () => ({ items: { VOYA: AT } }) }
      : { ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
  const chips = (el: Element) => el.querySelectorAll('[data-testid=at-chip]');
  afterEach(() => { cleanup(); _resetSignalWatchlist(); _resetShortInterestCache(); _resetAnalystTargetsCache(); vi.unstubAllGlobals(); });

  it("'analyst' in outerChips skips the tile's copy; without it the tile prints once, inside the ident row", async () => {
    _resetAnalystTargetsCache(); stubAt();
    const { container } = render(
      <MemoryRouter>
        <PatternChart tile={TILE} outerChips={['analyst']} />
        <PatternChart tile={TILE} />
      </MemoryRouter>,
    );
    await waitFor(() => expect(chips(container)).toHaveLength(1));
    const tiles = container.querySelectorAll('.cm-tile');
    expect(chips(tiles[0])).toHaveLength(0);
    expect(chips(tiles[1].querySelector('.cm-tile-ident')!)).toHaveLength(1);
    expect(chips(tiles[1])[0].textContent).toBe(AT.text);
  });

  /* Was "do not list it, so their tile still prints it once" (PR #40); follow-up spec §3.2 mounts it in the head. */
  it('Support / POTUS / 9 EMA: the head lists it, so the tile does not print it', async () => {
    for (const base of [SUPPORT_OUTER_CHIPS, POTUS_OUTER_CHIPS, EMA_OUTER_CHIPS]) {
      expect(base).toContain('analyst');
      _resetAnalystTargetsCache(); stubAt();
      const { container, unmount } = render(
        <MemoryRouter>
          <PatternChart tile={TILE} outerChips={outerChipsFor(base, TILE, { enterable: TILE.enterable, explosive: TILE.explosive })} />
          <PatternChart tile={TILE} />
        </MemoryRouter>,
      );
      /* The sibling plain tile proves the read landed; the skipped tile has none. */
      await waitFor(() => expect(chips(container)).toHaveLength(1));
      const tiles = container.querySelectorAll('.cm-tile');
      expect(chips(tiles[0])).toHaveLength(0);
      expect(chips(tiles[1])).toHaveLength(1);
      unmount();
      vi.unstubAllGlobals();
    }
  });
});
