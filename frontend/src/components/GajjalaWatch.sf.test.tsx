/* 🎓 👀 Watch A+ seats carry the Stock Fessor tag (2026-12-13, stockfessor spec rev 5 §3.8, WP-7) — Q9 "Everywhere". The
 * tile head prints the ONE chip right after the 🎯 chip (`ggw-sf`); the compact ⋯ drawer prints it after the 🎯 title line
 * (`ggw-sf-compact`, a phone has no hover). Every word is a stand-in for a served one. NEGATIVES: no key / junk → no chip,
 * no empty span / div, byte-identical tile (plain + compact) incl. the 11-23 and 11-17 Watch fixtures; the chip only ADDS
 * its own node; the 🚩 card view's rows (ggcRow) never carry the key; no "bounce". */
import { cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import autoFixture from './__fixtures__/gajjala_watch_board_auto_2026_11_17.json';
import fix1123 from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import { Tile } from './GajjalaWatchTile';
import { _resetShortInterestCache } from '../hooks/useShortInterest';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';
import { _resetGrowthTagsCache } from '../hooks/useGrowthTags';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const B = parseGgw(clone(autoFixture)) as GgwBoard;
const B23 = parseGgw(clone(fix1123)) as GgwBoard;
const OK = B.rows.find((r) => r.symbol === 'XXII')!;
const APLUS = { tag: '🎯', text: 'served-aplus-chip', title: 'served-aplus-title', items: [] };
const rowOf = (base: GgwRow, o: Partial<GgwRow> & Record<string, unknown> = {}): GgwRow =>
  ({ ...clone(base), aplus: APLUS, ...o } as GgwRow);
function mount(row: GgwRow, extra: Record<string, unknown> = {}) {
  return render(
    <Tile row={row} phone={false} fit={false} removeLabel="served-remove" focused={false} busy={false}
          onRemove={() => {}} onStretch={() => {}} tags={{ room: null, study: null }} siNote {...extra} />,
    { wrapper: MemoryRouter },
  ).container;
}
/* React useId counters (chart gradient ids) advance per mount — normalised so two mounts compare byte for byte. */
const norm = (h: string) => h.replace(/([-:])r[0-9a-z]+([-:])/g, '$1rX$2');
const q = (c: HTMLElement, id: string) => c.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;
const TAG = { sf_text: 'served-sf', sf_title: 'served-sf-title' };

beforeEach(() => {
  _resetShortInterestCache();
  _resetBounceRoomCache();
  _resetGrowthTagsCache();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }) as unknown as Response));
  vi.stubGlobal('matchMedia', (m: string) => ({ matches: false, media: m, addEventListener: () => {}, removeEventListener: () => {} }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('🎓 Watch tile head chip (ggw-sf)', () => {
  it('the served text + title, right after the 🎯 chip', () => {
    const c = mount(rowOf(OK, TAG));
    const chip = q(c, 'ggw-sf')!;
    expect(chip.textContent).toBe('served-sf');
    expect(chip.getAttribute('title')).toBe('served-sf-title');
    expect(q(c, 'ggw-aplus')!.nextElementSibling).toBe(chip);
    expect(c.querySelectorAll('[data-testid="ggw-sf"]').length).toBe(1);
    expect(q(c, 'ggw-sf-compact')).toBeNull();
  });
  it('NEGATIVE: no key / null / "" / number / object → no chip, byte-identical tile', () => {
    const base = mount(rowOf(OK)).innerHTML;
    cleanup();
    expect(base).not.toContain('ggw-sf');
    for (const v of [null, '', '  ', 5, { t: 1 }]) {
      const html = mount(rowOf(OK, { sf_text: v as any, sf_title: 'served-sf-title' })).innerHTML;
      cleanup();
      expect(html).toBe(base);
    }
  });
  it('the chip only ADDS its own span (plain tile)', () => {
    const base = mount(rowOf(OK)).innerHTML;
    cleanup();
    const c = mount(rowOf(OK, TAG));
    q(c, 'ggw-sf')!.remove();
    expect(c.innerHTML).toBe(base);
  });
});

describe('🎓 compact ⋯ drawer chip (ggw-sf-compact)', () => {
  it('the drawer prints it right after the 🎯 title line; the head keeps ggw-sf after 🎯', () => {
    const c = mount(rowOf(OK, TAG), { compact: true });
    const chip = q(c, 'ggw-sf-compact')!;
    expect(chip.textContent).toBe('served-sf');
    expect(chip.getAttribute('title')).toBe('served-sf-title');
    expect(chip.parentElement!.classList.contains('ggw-drawer-row')).toBe(true);
    expect(q(c, 'ggw-aplus-title')!.nextElementSibling).toBe(chip.parentElement);
    expect(q(c, 'ggw-aplus')!.nextElementSibling).toBe(q(c, 'ggw-sf'));
  });
  it('NEGATIVE: no served sf_text → no chip AND no empty drawer row; byte-identical compact tile', () => {
    const base = mount(rowOf(OK), { compact: true }).innerHTML;
    cleanup();
    expect(base).not.toContain('ggw-sf');
    for (const v of [null, '', 0, ['x']]) {
      const html = mount(rowOf(OK, { sf_text: v as any }), { compact: true }).innerHTML;
      cleanup();
      expect(html).toBe(base);
    }
  });
  it('the compact chip only ADDS its own drawer row + the head span', () => {
    const base = mount(rowOf(OK), { compact: true }).innerHTML;
    cleanup();
    const c = mount(rowOf(OK, TAG), { compact: true });
    q(c, 'ggw-sf-compact')!.parentElement!.remove();
    q(c, 'ggw-sf')!.remove();
    expect(c.innerHTML).toBe(base);
  });
});

describe('🎓 NEGATIVE: the existing Watch fixtures render the same DOM', () => {
  it('every 11-23 and 11-17 row: no chip, and junk keys → byte-identical (plain + compact)', () => {
    for (const r of [...B23.rows, ...B.rows.slice(0, 6), OK]) {
      for (const compact of [false, true]) {
        const extra = compact ? { compact: true } : {};
        const base = norm(mount(clone(r), extra).innerHTML);
        cleanup();
        expect(base).not.toContain('ggw-sf');
        const junk = norm(mount({ ...clone(r), sf_text: '', sf_title: 'x' } as GgwRow, extra).innerHTML);
        cleanup();
        expect(junk).toBe(base);
      }
    }
  });
  it('the 🚩 card view row builder never carries the key (no second chip on the board tiles)', async () => {
    const src = await readSource('src/lib/gajjalaCardView.ts');
    expect(src).not.toMatch(/sf_(text|title)/);
  });
});
