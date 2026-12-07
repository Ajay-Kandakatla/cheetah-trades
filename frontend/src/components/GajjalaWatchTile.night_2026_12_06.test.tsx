/* 🌙 2026-12-06 (SPEC overnight §3.4, WP fe-watch-night) — the overnight chip on the 👀 Watch tile, plain and compact,
 * and the merged night frame drawn through the real Tile. Ajay: "Over night trading is enabled in US from tonight.. So
 * Massive must be providing current date too for us.." · "I am talking about Gajjala's watch list".
 * Plain tile: ONE chip in the head right after the 🎯 A+ chip. Compact tile: ONE chip on the time line (GgwProvLine), right
 * before the 🌙 EOD-potential tag, NEVER in the head too. NEGATIVES: a row without `night` → no chip anywhere (head
 * byte-identical); a scale chip shows no %; the served text is printed as served. Every word is a stand-in. */
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Tile } from './GajjalaWatchTile';
import { GgwProvLine } from './GajjalaWatchCompact';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import { ggwNightBoardAt, NIGHT_CHIP_OK, NIGHT_CHIP_SCALE } from './__fixtures__/ggw_night_handbuilt_2026_12_06';

const board = () => parseGgw(ggwNightBoardAt()) as GgwBoard;
const rowOf = (sym: string, over: Partial<GgwRow> = {}): GgwRow => ({ ...board().rows.find((r) => r.symbol === sym)!, ...over });
const APLUS = { tag: 'aplus', text: 'served 🎯 A+', title: 'served a+ title', items: [] } as unknown as GgwRow['aplus'];

function mount(row: GgwRow, extra: Record<string, unknown> = {}) {
  return render(
    <Tile row={row} phone={false} fit={false} removeLabel="served-remove" focused={false} busy={false}
          onRemove={() => {}} onStretch={() => {}} {...extra} />,
    { wrapper: MemoryRouter },
  ).container;
}

beforeEach(() => {
  vi.stubGlobal('matchMedia', (m: string) => ({ matches: false, media: m, addEventListener: () => {}, removeEventListener: () => {} }));
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('🌙 plain tile', () => {
  it('ONE chip in the head, right after the 🎯 A+ chip; text and title as served', () => {
    const c = mount(rowOf('JEM', { aplus: APLUS }));
    const chips = c.querySelectorAll('[data-testid="ggw-night-JEM"]');
    expect(chips).toHaveLength(1);
    const chip = chips[0] as HTMLElement;
    expect(chip.closest('.ggw-tile-head')).toBe(c.querySelector('.ggw-tile-head'));
    expect(chip.previousElementSibling?.getAttribute('data-testid')).toBe('ggw-aplus');
    expect(chip.textContent).toBe(NIGHT_CHIP_OK.text);
    expect(chip.getAttribute('title')).toBe(NIGHT_CHIP_OK.title);
    expect(chip.getAttribute('data-state')).toBe('ok');
  });
  it('no A+ chip → right after SYM', () => {
    const c = mount(rowOf('JEM'));
    const chip = c.querySelector('[data-testid="ggw-night-JEM"]')!;
    expect(chip.previousElementSibling?.className).toBe('ggw-sym');
  });
  it('NEGATIVE: scale → the served 🔀 text, no %', () => {
    const chip = mount(rowOf('ABTS')).querySelector('[data-testid="ggw-night-ABTS"]')!;
    expect(chip.textContent).toBe(NIGHT_CHIP_SCALE.text);
    expect(chip.textContent).not.toContain('%');
  });
  it('NEGATIVE: a row without `night` → no chip, head byte-identical to the same row with the key removed', () => {
    const c = mount(rowOf('MU'));
    expect(c.querySelector('[data-testid^="ggw-night-"]')).toBeNull();
    const headMu = c.querySelector('.ggw-tile-head')!.innerHTML;
    cleanup();
    const jem = rowOf('JEM');
    delete (jem as any).night;
    const headJem = mount({ ...jem, symbol: 'MU' }).querySelector('.ggw-tile-head')!.innerHTML;
    expect(headJem).toBe(headMu);
  });
  it('the merged frame draws the night band and the night bars (5-min, the Watch default)', () => {
    const c = mount(rowOf('JEM'));
    const night = c.querySelectorAll('rect.pc-ext[data-shade="night"]');
    expect(night.length).toBeGreaterThan(0);
    const muC = (cleanup(), mount(rowOf('MU')));
    expect(muC.querySelector('rect.pc-ext[data-shade="night"]')).toBeNull();
  });
});

describe('🌙 compact tile', () => {
  it('ONE chip on the time line, never in the head', () => {
    const c = mount(rowOf('JEM', { aplus: APLUS }), { compact: true });
    expect(c.querySelectorAll('[data-testid="ggw-night-JEM"]')).toHaveLength(1);
    const chip = c.querySelector('[data-testid="ggw-night-JEM"]')!;
    expect(chip.closest('.ggw-tile-head')).toBeNull();
    expect(chip.closest('[data-testid="ggw-prov-JEM"]')).not.toBeNull();
  });
  it('GgwProvLine: the line renders for the 🌙 chip alone; right before the 🌙 EOD tag when both are served', () => {
    const r = rowOf('JEM');
    const a = render(<GgwProvLine row={r} />);
    expect(Array.from(a.getByTestId('ggw-prov-JEM').children).map((e) => e.getAttribute('data-testid')))
      .toEqual(['ggw-night-JEM']);
    cleanup();
    const b = render(<GgwProvLine row={{ ...r, eodpot: { text: '🌙 12-04', title: null, live: false } }} />);
    const ids = Array.from(b.getByTestId('ggw-prov-JEM').children).map((e) => e.getAttribute('data-testid'));
    expect(ids.indexOf('ggw-eodpot-tag-JEM')).toBe(ids.indexOf('ggw-night-JEM') + 1);
  });
  it('NEGATIVE: a row with nothing on the line and no `night` → no line', () => {
    const r = rowOf('MU');
    expect(render(<GgwProvLine row={r} />).container.innerHTML).toBe('');
  });
});
