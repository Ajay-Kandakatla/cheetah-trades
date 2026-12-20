import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PatternChart } from './PatternChart';
import type { CmBar, CmMarker, CmTile } from '../lib/chartMaps';
import { DM_BREAKOUT_KIND, DM_EVENT_KIND, DM_SURGE_KIND } from '../lib/dmSurges';
import { STAGE_TURN_MARKER_KIND } from '../lib/sepaCardChart';

/* 📝 The DM tab's surge notes on the chart (2026-12-20, spec dm_surge §3.6). Markers carry only {date, kind}; the
 * label, the word, the theme part and every hover come from `tile.dm_surges`. A dm_* marker with no served row draws
 * NOTHING — never the gold "confirmed" line an unknown kind falls to. */

const bars: CmBar[] = Array.from({ length: 40 }, (_, i) => ({
  t: new Date(Date.UTC(2026, 10, 1 + i)).toISOString().slice(0, 10),
  o: 100 + i, h: 102 + i, l: 98 + i, c: 100 + i + (i % 2 ? 0.5 : -0.5), v: 1000,
}));
const CAVEAT = 'A date that lines up, never proof of cause.';
const block = () => ({
  as_of: '2026-12-10', lookback_bars: 252, caveat: CAVEAT,
  runs_line: '📝 2 surges', breakouts_line: '1 breakout', window_note: null,
  runs: [
    { date: '2026-11-05', high_date: '2026-11-20', pct: 30.2, sessions: 15, open: false, in_window: true,
      label: '+30%/15d', word: 'earnings', theme_note: 'ai semis +18%', start_kind: 'earnings',
      head: '+30.2% in 15 sessions · 2026-11-05 → 2026-11-20', start_line: 'At the start (2026-11-04 to 2026-11-05): 1 dated on file.',
      during_line: 'Later inside the surge (to 2026-11-20): 1 dated on file.',
      items: [
        { role: 'start', kind: 'earnings', date: '2026-11-04', url: null, text: 'earnings report 2026-11-04 after the close' },
        { role: 'during', kind: 'analyst', date: '2026-11-12', url: null, mark: '2026-11-12', word: 'analyst',
          text: 'analyst 2026-11-12: up' },
      ],
      items_more: { start: 0, during: 0, after: 0 }, group_line: 'XLK +1.0% over the same sessions', gaps_line: '' },
  ],
  breakouts: [{ date: '2026-11-25', in_window: true, text: 'breakout 2026-11-25 · close 124.50' }],
});
const tile = (markers: CmMarker[], dm: unknown = block()): CmTile => ({
  symbol: 'DMS', href: '/sepa/DMS', bars, bands: [], lines: [], markers, stats: [], why: '',
  dm_surges: dm as any,
});
const draw = (t: CmTile) => render(<MemoryRouter><PatternChart tile={t} chartOnly /></MemoryRouter>);
const ALL: CmMarker[] = [
  { date: '2026-11-05', kind: DM_SURGE_KIND }, { date: '2026-11-12', kind: DM_EVENT_KIND },
  { date: '2026-11-25', kind: DM_BREAKOUT_KIND },
];
const gold = (c: HTMLElement) => Array.from(c.querySelectorAll('svg.cm-svg line'))
  .filter((l) => l.getAttribute('stroke') === 'var(--gold, #c9a227)');

describe('PatternChart — 📝 dm_surge / dm_event / dm_breakout markers', () => {
  it('the surge note: label, word and theme part and the <title> come from tile.dm_surges', () => {
    const { container } = draw(tile(ALL));
    const g = container.querySelector('g.pc-dm-surge')!;
    expect(g).toBeTruthy();
    expect(g.getAttribute('data-dm-surge')).toBe('2026-11-05');
    const texts = Array.from(g.querySelectorAll('text')).map((t) => t.textContent);
    expect(texts[0]).toBe('+30%/15d');
    expect(texts.join(' ')).toContain('earnings');
    expect(texts.length).toBeLessThanOrEqual(2);
    const title = g.querySelector('title')!.textContent!;
    expect(title.split('\n')).toEqual([
      '+30.2% in 15 sessions · 2026-11-05 → 2026-11-20', 'At the start (2026-11-04 to 2026-11-05): 1 dated on file.',
      'earnings report 2026-11-04 after the close', 'Later inside the surge (to 2026-11-20): 1 dated on file.',
      'XLK +1.0% over the same sessions', CAVEAT]);
    expect(g.querySelector('line')).toBeTruthy();
  });

  it('the theme part prints on the note when there is room', () => {
    const { container } = draw(tile([ALL[0]]));
    const texts = Array.from(container.querySelectorAll('g.pc-dm-surge text')).map((t) => t.textContent);
    expect(texts).toEqual(['+30%/15d', 'earnings · ai semis +18%']);
  });

  it('a dm_event mark: its word and its title (the item texts, then the caveat)', () => {
    const { container } = draw(tile(ALL));
    const g = container.querySelector('g.pc-dm-event')!;
    expect(g.getAttribute('data-dm-event')).toBe('2026-11-12');
    const texts = Array.from(g.querySelectorAll('text')).map((t) => t.textContent);
    expect(texts).toEqual(['analyst']);
    expect(g.querySelector('title')!.textContent).toBe(`analyst 2026-11-12: up\n${CAVEAT}`);
  });

  it('a breakout mark: a hollow circle with its served title and no text', () => {
    const { container } = draw(tile(ALL));
    const g = container.querySelector('g.pc-dm-breakout')!;
    expect(g.querySelector('title')!.textContent).toBe('breakout 2026-11-25 · close 124.50');
    expect(g.querySelector('circle')!.getAttribute('fill')).toBe('none');
    expect(g.querySelector('text')).toBeNull();
  });

  it('the hollow breakout ring is hoverable across its whole disc (pointer-events all)', () => {
    const { container } = draw(tile(ALL));
    const c = container.querySelector('g.pc-dm-breakout circle')!;
    expect(c.getAttribute('pointer-events')).toBe('all');
    expect(c.getAttribute('fill')).toBe('none');
  });

  it('NEG pointer-events all is only on the breakout ring — no other mark widens its hit area', () => {
    const { container } = draw(tile(ALL));
    const hits = Array.from(container.querySelectorAll('[pointer-events="all"]'));
    expect(hits).toHaveLength(1);
    expect(hits[0].closest('g.pc-dm-breakout')).not.toBeNull();
  });

  it('NEG a marker dated outside the bars draws nothing', () => {
    const { container } = draw(tile([{ date: '2027-01-05', kind: DM_SURGE_KIND },
      { date: '2027-01-05', kind: DM_EVENT_KIND }, { date: '2027-01-05', kind: DM_BREAKOUT_KIND }]));
    expect(container.querySelector('[class^="pc-dm-"]')).toBeNull();
    expect(gold(container)).toHaveLength(0);
  });

  it('NEG a dm_* marker with no row in dm_surges draws nothing — no gold "confirmed" line', () => {
    const unmatched: CmMarker[] = [
      { date: '2026-11-07', kind: DM_SURGE_KIND }, { date: '2026-11-08', kind: DM_EVENT_KIND },
      { date: '2026-11-09', kind: DM_BREAKOUT_KIND },
    ];
    for (const dm of [block(), null, undefined, { runs: 'junk' }]) {
      const { container, unmount } = draw(tile(unmatched, dm));
      expect(container.querySelector('[class^="pc-dm-"]')).toBeNull();
      expect(gold(container)).toHaveLength(0);
      expect(container.textContent).not.toContain('confirmed');
      unmount();
    }
  });

  it('NEG stage_turn and the default gold marker are unchanged beside the dm marks', () => {
    const { container } = draw(tile([...ALL, { date: '2026-11-15', kind: STAGE_TURN_MARKER_KIND, label: 'turn' },
      { date: '2026-11-16' }]));
    expect(container.querySelector('g.pc-stage-turn')).toBeTruthy();
    const conf = Array.from(container.querySelectorAll('svg.cm-svg text')).filter((t) => t.textContent === 'confirmed');
    expect(conf).toHaveLength(1);
    expect(gold(container)).toHaveLength(2);
  });

  it('NEG the rendered chart carries no junk', () => {
    const { container } = draw(tile(ALL));
    for (const bad of ['[object Object]', 'NaN', 'undefined', 'Infinity']) {
      expect(container.innerHTML.includes(bad), bad).toBe(false);
    }
  });
});
