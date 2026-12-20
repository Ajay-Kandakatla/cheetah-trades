/* 📰 PatternChart — the overnight-news chip is PROP-FED (spec news_track §4 fe-chip 4). Only a tile that carries
 * `news_overnight` (the reader's GET /chart-maps tiles) draws it, in the ident row right after 🩳; every other route's
 * tile has no block, so 🚩 / 👀 / 🥇 / Support / EMA frames / POTUS draw nothing without an opt-out. A tap on the chip
 * opens the Overnight view and never the tile's SEPA link or its onOpenView. Negative cases marked N. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import { _resetSignalWatchlist } from '../hooks/useSignalWatchlist';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import { resetGgwList } from '../lib/ggWatchList';
import { openViewTestId } from '../lib/cardLinks';
import type { CmBar, CmTile } from '../lib/chartMaps';

const BLOCK = {
  side: 'bearish', n: 2, score: -1.0, yes: 0, no: 2, unknown: 0,
  session: '2026-12-21', badge: 'UNMEASURED', measured: false,
  text: '📰 🔴 bearish · n 2 · UNMEASURED',
  title: 'Overnight news · session 2026-12-21 · Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET\n2 headlines: 0 good, 2 bad, 0 unknown → bearish (score \u22121.00)\nUNMEASURED on this app\'s data — a label, not a forecast.\nTrack record: no session scored before the open has settled yet.\nDisplay only — gates nothing. Tap for the headlines.',
  href: '/chart-maps?tab=news&view=overnight&session=2026-12-21',
};

const bars = (n = 40): CmBar[] => Array.from({ length: n }, (_, i) => {
  const c = 10 + i * 0.1;
  return { t: `2026-12-18 ${String(9 + Math.floor((30 + i * 5) / 60)).padStart(2, '0')}:${String((30 + i * 5) % 60).padStart(2, '0')}`,
    o: c - 0.1, h: c + 0.3, l: c - 0.4, c, v: 1_000 };
});
const HREF = '/sepa/NVDA?tab=supply';
const PLAIN: CmTile = { symbol: 'NVDA', name: 'NVIDIA', href: HREF, bars: bars(), bands: [], lines: [], markers: [], stats: [], why: '' };
const WITH: CmTile = { ...PLAIN, news_overnight: BLOCK };

let loc = { pathname: '', search: '' };
function Probe() { const l = useLocation(); loc = { pathname: l.pathname, search: l.search }; return null; }
const START = '/chart-maps?tab=vcp';
const draw = (tile: CmTile, props: Record<string, unknown> = {}) => render(
  <MemoryRouter initialEntries={[START]}>
    <Probe />
    <PatternChart tile={tile} {...props} />
  </MemoryRouter>,
);

beforeEach(() => {
  resetGgwList();
  _resetSignalWatchlist();
  _resetShortInterestCache();
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) })));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('📰 chip on the Chart Maps tile', () => {
  it('a tile with the block → the served chip in the ident row', () => {
    draw(WITH);
    const chip = screen.getByTestId('noc-chip');
    expect(chip.tagName).toBe('BUTTON');
    expect(chip.textContent).toBe(BLOCK.text);
    expect(chip.getAttribute('title')).toBe(BLOCK.title);
    expect(chip.getAttribute('data-side')).toBe('bearish');
    expect(chip.closest('.cm-tile-ident')).toBeTruthy();
    expect(chip.closest('a')).toBeTruthy();                       // inside the tile's one router link — never an anchor itself
  });

  it('N: the same tile without the block → no chip', () => {
    draw(PLAIN);
    expect(screen.queryByTestId('noc-chip')).toBeNull();
  });

  it('N: a hostile block (a list, a string, an unknown side) → no chip', () => {
    for (const b of [[BLOCK], 'x', { ...BLOCK, side: 'up' }, {}]) {
      draw({ ...PLAIN, news_overnight: b });
      expect(screen.queryByTestId('noc-chip')).toBeNull();
      cleanup();
    }
  });

  it('N: chartOnly with the block → no chip (the 👀 chart-alone tile has no head)', () => {
    draw(WITH, { chartOnly: true });
    expect(screen.queryByTestId('noc-chip')).toBeNull();
  });

  it('N: an onOpenView render (🚩 cards) without the block → no chip', () => {
    draw(PLAIN, { onOpenView: vi.fn() });
    expect(screen.queryByTestId('noc-chip')).toBeNull();
  });

  it('a click on the chip opens the Overnight view, never the tile SEPA link', () => {
    draw(WITH);
    expect(loc.pathname + loc.search).toBe(START);
    fireEvent.click(screen.getByTestId('noc-chip'));
    expect(loc.pathname + loc.search).toBe(BLOCK.href);
    expect(loc.pathname).not.toBe('/sepa/NVDA');
  });

  it('N: under onOpenView a click on the chip does not call onOpenView', () => {
    const open = vi.fn();
    draw(WITH, { onOpenView: open });
    expect(screen.getByTestId(openViewTestId('NVDA'))).toBeTruthy();
    fireEvent.click(screen.getByTestId('noc-chip'));
    expect(open).not.toHaveBeenCalled();
    expect(loc.pathname + loc.search).toBe(BLOCK.href);
  });

  it('N: a chip with no href → the click goes nowhere and still opens neither the link nor the view', () => {
    const open = vi.fn();
    draw({ ...PLAIN, news_overnight: { ...BLOCK, href: null } }, { onOpenView: open });
    fireEvent.click(screen.getByTestId('noc-chip'));
    expect(open).not.toHaveBeenCalled();
    expect(loc.pathname + loc.search).toBe(START);
    cleanup();
    draw({ ...PLAIN, news_overnight: { ...BLOCK, href: 'https://evil.example' } });
    fireEvent.click(screen.getByTestId('noc-chip'));
    expect(loc.pathname + loc.search).toBe(START);
  });

  it('the chip asks nothing: a prop-fed tile makes no /chips request', () => {
    draw(WITH);
    const calls = (globalThis.fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
    expect(calls.some((u) => u.includes('/chart-maps/news/overnight'))).toBe(false);
  });
});
