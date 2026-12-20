import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import PAYLOAD from './__fixtures__/dm_surge_tab_2026_12_20.json';
import { PatternChart } from './PatternChart';
import { DmSurgeBoardNote, DmSurgeTileFold } from './DmSurgeNotes';
import { defaultHidden, filterTile } from '../lib/chartOverlays';
import { DM_BREAKOUT_KIND, DM_EVENT_KIND, DM_SURGE_KIND, parseDmSurges } from '../lib/dmSurges';
import type { CmTile } from '../lib/chartMaps';

/* 📝 A GET /chart-maps?tab=dual_momentum payload with surge notes through the REAL components (2026-12-20, spec
 * dm_surge §3.6). The fixture is the probe's real 3-tile payload of 2026-12-20 (NTSK, SLS, CON); this file asserts
 * STRUCTURE, not counts, so a later re-capture does not break it.
 * The tile is rendered the way ChartMaps renders a DM tile: filterTile(default boxes) → PatternChart + the fold. */

const tiles = (PAYLOAD as unknown as { tiles: CmTile[] }).tiles;
const DM_KINDS = new Set([DM_SURGE_KIND, DM_EVENT_KIND, DM_BREAKOUT_KIND]);
const JUNK = ['[object Object]', 'NaN', 'undefined', 'Infinity'];

const renderTile = (raw: CmTile) => {
  const t = filterTile(raw, defaultHidden());
  return render(
    <MemoryRouter>
      <PatternChart tile={t} />
      {t.dm_surges ? <DmSurgeTileFold block={t.dm_surges} /> : null}
    </MemoryRouter>,
  );
};

/* A tile with no block, built here from a real one (on live data every DM tile carries a block, so the swapped-in
 * probe payload has none without): `dm_surges` and every dm_* marker removed, all else untouched. */
const bareOf = (t: CmTile): CmTile => {
  const { dm_surges: _drop, ...rest } = t;
  return { ...rest, markers: t.markers.filter((m) => !DM_KINDS.has(String(m.kind))) };
};

describe('📝 DM surge-notes payload → PatternChart + fold', () => {
  it('the fixture holds at least one tile with a block', () => {
    expect(tiles.some((t) => t.dm_surges)).toBe(true);
  });

  it('NEG a tile without a block (built from a real one) draws no fold and no pc-dm-* mark', () => {
    const src = tiles.find((t) => t.dm_surges)!;
    const bare = bareOf(src);
    expect('dm_surges' in bare).toBe(false);
    expect(bare.markers.some((m) => DM_KINDS.has(String(m.kind)))).toBe(false);
    expect(bare.bars).toBe(src.bars);
    const { container, unmount } = renderTile(bare);
    expect(container.querySelectorAll('details.cm-dm-surge-fold')).toHaveLength(0);
    expect(container.querySelector('[class^="pc-dm-"]')).toBeNull();
    expect(container.querySelector('svg')).not.toBeNull();
    unmount();
  });

  it('NEG dm_surges: null with the dm_* markers left in draws no fold and no surge label', () => {
    const src = tiles.find((t) => t.dm_surges)!;
    const { container, unmount } = renderTile({ ...src, dm_surges: null });
    expect(container.querySelectorAll('details.cm-dm-surge-fold')).toHaveLength(0);
    expect(container.querySelectorAll('g.pc-dm-surge text')).toHaveLength(0);
    for (const bad of JUNK) expect(container.innerHTML.includes(bad), bad).toBe(false);
    unmount();
  });

  it('NEG every dm_* marker has exactly the two keys date and kind', () => {
    for (const t of tiles) {
      for (const m of t.markers.filter((x) => DM_KINDS.has(String(x.kind)))) {
        expect(Object.keys(m).sort(), t.symbol).toEqual(['date', 'kind']);
      }
    }
  });

  it.each(tiles.map((t) => [t.symbol, t] as const))('%s: one fold per block, drawn notes == served rows', (_s, raw) => {
    const { container, unmount } = renderTile(raw);
    const folds = container.querySelectorAll('details.cm-dm-surge-fold');
    const b = parseDmSurges(raw.dm_surges);
    const barDates = new Set(raw.bars.map((x) => x.t));
    if (!b) {
      expect(folds).toHaveLength(0);
      expect(container.querySelector('[class^="pc-dm-"]')).toBeNull();
      unmount();
      return;
    }
    expect(folds).toHaveLength(1);
    const inWin = b.runs.filter((r) => r.in_window && barDates.has(r.date));
    const surgeGs = Array.from(container.querySelectorAll('g.pc-dm-surge'));
    expect(surgeGs.map((g) => g.getAttribute('data-dm-surge')).sort()).toEqual(inWin.map((r) => r.date).sort());
    const marks = new Set<string>();
    for (const r of b.runs.filter((x) => x.in_window)) {
      for (const it of r.items || []) if (it.mark && barDates.has(it.mark)) marks.add(it.mark);
    }
    const eventGs = Array.from(container.querySelectorAll('g.pc-dm-event'));
    expect(eventGs.map((g) => g.getAttribute('data-dm-event')).sort()).toEqual([...marks].sort());
    const bos = b.breakouts.filter((x) => x.in_window && barDates.has(x.date));
    expect(container.querySelectorAll('g.pc-dm-breakout')).toHaveLength(bos.length);
    // The label, the word and the hover are read from dm_surges (the markers carry neither).
    for (const r of inWin) {
      const g = container.querySelector(`g.pc-dm-surge[data-dm-surge="${r.date}"]`)!;
      const texts = Array.from(g.querySelectorAll('text')).map((x) => x.textContent || '');
      const title = g.querySelector('title')!.textContent || '';
      expect(title.startsWith(r.head), `${raw.symbol} ${r.date} title`).toBe(true);
      expect(title).toContain(b.caveat);
      if (texts.length) expect([r.label, r.word].filter(Boolean)).toContain(texts[0]);
      if (texts.length === 2 && r.word) expect(texts[1]).toContain(r.word);
    }
    for (const bad of JUNK) expect(container.innerHTML.includes(bad), `${raw.symbol} ${bad}`).toBe(false);
    expect(container.textContent).not.toContain('confirmed');
    // eslint-disable-next-line no-console
    console.log([`📝 ${raw.symbol} — drawn notes`, ...[...surgeGs, ...eventGs].map((g) =>
      `${g.getAttribute('data-dm-surge') || g.getAttribute('data-dm-event')}: ${
        Array.from(g.querySelectorAll('text')).map((x) => x.textContent).join(' | ') || '(mark only)'}`)].join('\n'));
    unmount();
  });

  it('NTSK: +88%/22d with infosec +37% and NO kind word at 2026-11-18; an earnings word at 2026-12-03', () => {
    const raw = tiles.find((t) => t.symbol === 'NTSK');
    if (!raw) return;
    const { container } = renderTile(raw);
    const g = container.querySelector('g.pc-dm-surge[data-dm-surge="2026-11-18"]')!;
    const texts = Array.from(g.querySelectorAll('text')).map((x) => x.textContent);
    expect(texts[0]).toBe('+88%/22d');
    expect(texts.join(' ')).not.toMatch(/earnings|analyst|medical|8-K/);
    const ev = container.querySelector('g.pc-dm-event[data-dm-event="2026-12-03"]')!;
    expect(ev.querySelector('title')!.textContent).toContain('earnings report 2026-12-02');
  });

  it('SLS: +156%/1d with the medical word at 2026-11-17', () => {
    const raw = tiles.find((t) => t.symbol === 'SLS');
    if (!raw) return;
    const { container } = renderTile(raw);
    const g = container.querySelector('g.pc-dm-surge[data-dm-surge="2026-11-17"]')!;
    const texts = Array.from(g.querySelectorAll('text')).map((x) => x.textContent || '');
    expect(texts[0]).toBe('+156%/1d');
    expect(texts.join(' ')).toContain('medical');
  });

  it('the board note renders from dual_momentum_board.surge_notes', () => {
    const board = (PAYLOAD as any).dual_momentum_board?.surge_notes ?? null;
    const c = render(<DmSurgeBoardNote block={board} />).container;
    if (!board) {
      expect(c.innerHTML).toBe('');
      return;
    }
    expect(c.querySelector('[data-testid="cm-dm-surge-board"]')!.textContent).toContain(board.headline);
  });
});
