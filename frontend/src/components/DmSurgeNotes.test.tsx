import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { DmSurgeBoardNote, DmSurgeTileFold } from './DmSurgeNotes';

/* 📝 The surge-notes fold under a DM tile and the board note under the grid (2026-12-20, spec dm_surge §3.6).
 * Served text verbatim; role order start → during → after; the only words owned here are "more on file". */

const CAVEAT = 'A date that lines up, never proof of cause.';
const NO_CAUSE = 'At the start (2026-11-17 to 2026-11-18): no tagged cause — nothing dated on file.';
const GAPS = 'Not covered at the start — earnings: first on file 2026-12-02 · none for this name: medical, 8-K / offering';
const block = (over: Record<string, unknown> = {}) => ({
  as_of: '2026-12-18', lookback_bars: 252, caveat: CAVEAT,
  runs_line: '📝 5 surges of +20% or more in 252 sessions — latest +88%/22d from 2026-11-18 · infosec +37%',
  breakouts_line: '6 breakouts — latest 2026-12-18',
  window_note: '3 surges began before this chart’s first bar (2026-06-16); 1 of them runs into it.',
  runs: [
    { date: '2026-11-18', high_date: '2026-12-18', pct: 88.4, sessions: 22, open: true, in_window: true,
      label: '+88%/22d', word: '', theme_note: 'infosec +37%', start_kind: null,
      head: '+88.4% in 22 sessions · 2026-11-18 → 2026-12-18 · 20.85 → 39.29 · still at its high',
      start_line: NO_CAUSE,
      during_line: 'Later inside the surge (to 2026-12-18): 16 dated on file.',
      // served out of role order on purpose: the fold groups start → during → after
      items: [
        { role: 'after', kind: 'news', date: '2026-12-19', url: null, text: 'after the high: headline 2026-12-19: “z”' },
        { role: 'during', kind: 'earnings', date: '2026-12-02', url: null, mark: '2026-12-03', word: 'earnings',
          text: 'earnings report 2026-12-02 after the close' },
        { role: 'during', kind: 'news', date: '2026-11-23', url: 'https://example.com/n', text: 'headline 2026-11-23: “y”' },
        { role: 'start', kind: 'news', date: '2026-11-18', url: 'javascript:alert(1)', text: 'headline 2026-11-18: “x”' },
      ],
      items_more: { start: 0, during: 12, after: 2 },
      group_line: 'XLK +3.1% · theme infosec median +36.7% (n=14) · RSP −0.3% over the same sessions',
      gaps_line: GAPS },
    { date: '2026-06-11', high_date: '2026-08-13', pct: 91.4, sessions: 44, open: false, in_window: false,
      label: '+91%/44d', word: '', theme_note: '', start_kind: null, head: '+91.4% in 44 sessions · 2026-06-11 → 2026-08-13' },
    { date: '2026-03-30', high_date: '2026-06-01', pct: 66.0, sessions: 44, open: false, in_window: false,
      label: '+66%/44d', word: 'earnings', theme_note: '', start_kind: 'earnings', head: '+66.0% in 44 sessions' },
  ],
  breakouts: [{ date: '2026-12-03', in_window: true, text: 'breakout 2026-12-03 · close 37.03 · volume 4.04× its 50-day average' }],
  ...over,
});
const fold = (b: unknown) => render(<DmSurgeTileFold block={b} />).container;
const JUNK = ['[object Object]', 'NaN', 'undefined', 'Infinity'];

describe('DmSurgeTileFold', () => {
  it('is a closed <details> whose summary is the served runs and breakouts lines', () => {
    const c = fold(block());
    const d = c.querySelector('details.cm-dm-surge-fold') as HTMLDetailsElement;
    expect(d).toBeTruthy();
    expect(d.open).toBe(false);
    expect(d.querySelector('summary')!.textContent).toBe(`${block().runs_line}${block().breakouts_line}`);
  });

  it('served lines verbatim, items in the role order start → during → after', () => {
    const c = fold(block());
    const run = c.querySelector('[data-testid="cm-dm-surge-run"]')!;
    expect(run.querySelector('[data-testid="cm-dm-surge-head"]')!.textContent).toBe(block().runs[0].head);
    const roles = Array.from(run.querySelectorAll('li.cm-dm-surge-item')).map((li) => li.getAttribute('data-testid'));
    expect(roles).toEqual(['cm-dm-surge-item-start', 'cm-dm-surge-item-during', 'cm-dm-surge-item-during',
      'cm-dm-surge-item-after']);
    const texts = Array.from(run.querySelectorAll('li.cm-dm-surge-item')).map((li) => li.textContent);
    expect(texts).toEqual(['headline 2026-11-18: “x”', 'earnings report 2026-12-02 after the close',
      'headline 2026-11-23: “y”', 'after the high: headline 2026-12-19: “z”']);
    expect(run.querySelector('[data-testid="cm-dm-surge-line-during"]')!.textContent)
      .toBe('Later inside the surge (to 2026-12-18): 16 dated on file.');
  });

  it('a url item is a safe external link; a url: null item and an unsafe url are plain text', () => {
    const c = fold(block());
    const links = Array.from(c.querySelectorAll('a'));
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute('href')).toBe('https://example.com/n');
    expect(links[0].getAttribute('target')).toBe('_blank');
    expect(links[0].getAttribute('rel')).toBe('noopener noreferrer');
    expect(c.innerHTML).not.toContain('javascript:');
  });

  it('+N more on file per role; none for a zero count', () => {
    const c = fold(block());
    expect(c.querySelector('[data-testid="cm-dm-surge-more-during"]')!.textContent).toBe('+12 more on file');
    expect(c.querySelector('[data-testid="cm-dm-surge-more-after"]')!.textContent).toBe('+2 more on file');
    expect(c.querySelector('[data-testid="cm-dm-surge-more-start"]')).toBeNull();
  });

  it('the no-tagged-cause line, the group line and the gap line', () => {
    const c = fold(block());
    expect(c.querySelector('[data-testid="cm-dm-surge-line-start"]')!.textContent).toBe(NO_CAUSE);
    expect(c.querySelector('[data-testid="cm-dm-surge-group"]')!.textContent).toBe(block().runs[0].group_line);
    expect(c.querySelector('[data-testid="cm-dm-surge-gaps"]')!.textContent).toBe(GAPS);
  });

  it('a one-line surge prints its head only (and its word when served); breakouts, window note, caveat', () => {
    const c = fold(block());
    const older = Array.from(c.querySelectorAll('[data-testid="cm-dm-surge-older-run"]')).map((li) => li.textContent);
    expect(older).toEqual(['+91.4% in 44 sessions · 2026-06-11 → 2026-08-13', '+66.0% in 44 sessions earnings']);
    expect(c.querySelectorAll('[data-testid="cm-dm-surge-run"]')).toHaveLength(1);
    expect(c.querySelector('[data-testid="cm-dm-surge-breakouts"]')!.textContent).toBe(block().breakouts[0].text);
    expect(c.querySelector('[data-testid="cm-dm-surge-window-note"]')!.textContent).toBe(block().window_note);
    expect(c.querySelector('[data-testid="cm-dm-surge-caveat"]')!.textContent).toBe(CAVEAT);
  });

  it('NEG a null / empty / junk block renders nothing', () => {
    for (const b of [null, undefined, {}, { runs: [], breakouts: [] }, 'x', block({ runs_line: null, breakouts_line: null })]) {
      expect(fold(b).innerHTML).toBe('');
    }
  });

  it('NEG the rendered text has no junk, even with junk rows served', () => {
    const c = fold(block({ runs: [...block().runs, { date: '2026-01-02', pct: NaN }, { pct: 3 },
      { ...block().runs[0], date: '2026-10-01', items: [{ role: 'during', text: { x: 1 } }], items_more: { during: NaN } }] }));
    for (const bad of JUNK) expect(c.innerHTML.includes(bad), bad).toBe(false);
  });

  it('NEG the component source holds no "because" and no "bounc"', async () => {
    const src = (await import('./DmSurgeNotes.tsx?raw')).default as string;
    expect(/because/i.test(src)).toBe(false);
    expect(/bounc/i.test(src)).toBe(false);
  });
});

describe('DmSurgeBoardNote', () => {
  const board = {
    headline: '📝 Surge and breakout notes — how to read them',
    lines: ['Surge = closes up 20% or more …', 'UNMEASURED: …'],
    sources_line: 'On file — earnings: 78 names', counts_line: '391 surges on 80 names', as_of: '2026-12-18',
  };
  it('a closed StudyNote: headline visible, the served lines, sources and counts inside', () => {
    const c = render(<DmSurgeBoardNote block={board} />).container;
    const root = c.querySelector('[data-testid="cm-dm-surge-board"]')!;
    expect(root).toBeTruthy();
    expect(root.textContent).toContain(board.headline);
    const d = root.closest('details') || root.querySelector('details') || (root as HTMLDetailsElement);
    expect((d as HTMLDetailsElement).open).toBe(false);
    expect(Array.from(c.querySelectorAll('[data-testid="cm-dm-surge-board-lines"] li')).map((l) => l.textContent))
      .toEqual(board.lines);
    expect(c.querySelector('[data-testid="cm-dm-surge-board-sources"]')!.textContent).toBe(board.sources_line);
    expect(c.querySelector('[data-testid="cm-dm-surge-board-counts"]')!.textContent).toBe(board.counts_line);
  });
  it('NEG null / no lines renders nothing', () => {
    expect(render(<DmSurgeBoardNote block={null} />).container.innerHTML).toBe('');
    expect(render(<DmSurgeBoardNote block={{ ...board, lines: [] }} />).container.innerHTML).toBe('');
  });
});
