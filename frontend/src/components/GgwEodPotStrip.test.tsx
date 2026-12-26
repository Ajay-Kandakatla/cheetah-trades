/* 🌙 2026-12-02 (SPEC eodpot REV 2 §3.5 / §4 WP fe-ui) — the EOD-potentials strip renders served words only. Ajay: "Can you
 * add a tag or make the potentials to watch list EOD automatically.. Use this space". A MARK: a seated tap focuses the
 * name's tile (fold equality BRK.B == BRK-B), an unseated tap opens its served url. NEGATIVES: nothing for null /
 * unreadable / empty / junk; NO ✓ button, NO fetch, NO POST; a level-free card prints its served text and no number of its
 * own; the CSS keeps every strip inside its own box (min-width 0, sideways scroll, the 640 px stack). Every word in these
 * fixtures is a stand-in for a served one. */
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import GgwEodPotStrip from './GgwEodPotStrip';
import stripSrc from './GgwEodPotStrip.tsx?raw';
import { parseGgwEodPot, type GgwEodPot } from '../lib/ggwEodPot';

const item = (sym: string, o: Record<string, unknown> = {}) => ({
  symbol: sym, setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', kind: 'armed', live: true, trigger: 3.57,
  stop: 3.23, at_et: '16:06', text: `served-eod-${sym}`, url: `/served/card/${sym}`, ...o,
});
const block = (items: unknown[], o: Record<string, unknown> = {}): GgwEodPot =>
  parseGgwEodPot({ state: 'ok', base: '2026-12-02', lead: '🌙', title: 'served-eodpot-title', n: items.length, items,
    skipped_text: null, ...o })!;

function mount(b: GgwEodPot | null | undefined, rows: { symbol: string }[] = []) {
  const on = { focus: vi.fn(), open: vi.fn() };
  const r = render(<GgwEodPotStrip block={b} rows={rows} onFocus={on.focus} onOpen={on.open} />);
  return { c: r.container, on };
}
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const q = (c: HTMLElement, id: string) => c.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;
const card = (c: HTMLElement, s: string) => q(c, `ggw-eodpot-card-${s}`);
// MOVED 2026-12-26 (ticker links; Ajay: "Whenever I see a ticker I need it to go to our details"): the tap is on the button inside the card.
const go = (c: HTMLElement, s: string) => q(c, `ggw-eodpot-go-${s}`);

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('GgwEodPotStrip', () => {
  it('cards in served order, served words only; the lead carries the served title as hover + aria', () => {
    const { c } = mount(block([item('LVWR'), item('BFRG'), item('VRAX')]));
    const strip = q(c, 'ggw-eodpot')!;
    expect(strip.getAttribute('role')).toBe('list');
    expect(strip.className).toBe('ggw-eodpot');
    const lead = strip.querySelector('.ggw-eodpot-lead')!;
    expect(lead.textContent).toBe('🌙');
    expect(lead.getAttribute('title')).toBe('served-eodpot-title');
    expect(lead.getAttribute('aria-label')).toBe('served-eodpot-title');
    const cards = Array.from(strip.querySelectorAll('.ggw-eodpot-card'));
    expect(cards.map((e) => e.getAttribute('data-testid'))).toEqual(
      ['ggw-eodpot-card-LVWR', 'ggw-eodpot-card-BFRG', 'ggw-eodpot-card-VRAX']);
    for (const e of cards) {
      expect(e.tagName).toBe('SPAN');
      expect(e.querySelectorAll('button')).toHaveLength(1);
      expect(e.getAttribute('role')).toBe('listitem');
    }
    const lv = card(c, 'LVWR')!;
    expect(lv.querySelector('b.ggw-eodpot-sym')!.textContent).toBe('LVWR');
    expect(lv.querySelector('span.ggw-eodpot-setup')!.textContent).toBe('🌀 Intraday VCP');
    expect(lv.querySelector('span.ggw-eodpot-text')!.textContent).toBe('served-eod-LVWR');
    expect(strip.textContent).toBe('🌙LVWR🌀 Intraday VCPserved-eod-LVWRBFRG🌀 Intraday VCPserved-eod-BFRG'
      + 'VRAX🌀 Intraday VCPserved-eod-VRAX');                                          // no typed word anywhere
  });
  it('data-live follows the served `live` (true / false)', () => {
    const { c } = mount(block([item('A'), item('B', { live: false })]));
    expect(card(c, 'A')!.getAttribute('data-live')).toBe('true');
    expect(card(c, 'B')!.getAttribute('data-live')).toBe('false');
  });
  it('a seated tap → onFocus(the ROW symbol) by fold equality (BRK.B == BRK-B); never onOpen', () => {
    const { c, on } = mount(block([item('BRK.B')]), [{ symbol: 'H1' }, { symbol: 'BRK-B' }]);
    fireEvent.click(go(c, 'BRK.B')!);
    expect(on.focus).toHaveBeenCalledTimes(1);
    expect(on.focus).toHaveBeenCalledWith('BRK-B');
    expect(on.open).not.toHaveBeenCalled();
  });
  it('an unseated tap → onOpen(served url); NEGATIVE an unseated card with no url does nothing', () => {
    const { c, on } = mount(block([item('VRAX'), item('NOURL', { url: null })]), [{ symbol: 'H1' }]);
    fireEvent.click(go(c, 'VRAX')!);
    expect(on.open).toHaveBeenCalledWith('/served/card/VRAX');
    fireEvent.click(go(c, 'NOURL')!);
    expect(on.open).toHaveBeenCalledTimes(1);
    expect(on.focus).not.toHaveBeenCalled();
  });
  it('NEGATIVE: no ✓ button, no hide, and a tap never fetches / POSTs', () => {
    const f = vi.fn();
    vi.stubGlobal('fetch', f);
    const { c } = mount(block([item('LVWR'), item('VRAX')]), [{ symbol: 'LVWR' }]);
    expect(c.querySelectorAll('button')).toHaveLength(2);                            // the two cards, nothing else
    expect(c.querySelector('[data-testid^="ggw-eodpot-seen"], .ggw-newpot-seen')).toBeNull();
    expect(c.textContent).not.toContain('✓');
    fireEvent.click(go(c, 'LVWR')!);
    fireEvent.click(go(c, 'VRAX')!);
    expect(f).not.toHaveBeenCalled();
    expect(card(c, 'LVWR')).not.toBeNull();                                          // a tap hides nothing
    expect(card(c, 'VRAX')).not.toBeNull();
  });
  it('NEGATIVE (source): the strip file has no fetch, no POST, no admin email, no b-word', () => {
    const src = stripSrc as string;
    expect(src).not.toMatch(/\bfetch\s*\(/);
    expect(src).not.toMatch(/POST'|"POST"|method:/);
    expect(src).not.toMatch(/gmail|PRIMARY_ADMIN|bounc/i);
  });
  it.each([
    ['null', null],
    ['undefined', undefined],
    ['an empty ok list', 'empty'],
    ['unreadable', 'unreadable'],
    ['a junk block', 'junk'],
    ['an off state with items', 'off'],
  ])('NEGATIVE: nothing drawn for %s', (_n, k) => {
    const b = k === 'empty' ? block([])
      : k === 'unreadable' ? parseGgwEodPot({ state: 'unreadable', text: 'served-fault', items: [item('X')] })
        : k === 'junk' ? parseGgwEodPot({ items: [item('X')] })
          : k === 'off' ? block([item('X')], { state: 'off' }) : (k as null | undefined);
    expect(mount(b).c.innerHTML).toBe('');
  });
  it('a level-free card (trigger / stop null) draws its served text and no number of its own', () => {
    const { c } = mount(block([item('NXAT', { trigger: null, stop: null, kind: 'building', emoji: null, label: null,
      text: 'served-building-words' })]));
    const e = card(c, 'NXAT')!;
    expect(e.textContent).toBe('NXATserved-building-words');
    expect(e.textContent).not.toMatch(/\d/);
    expect(e.querySelector('.ggw-eodpot-setup')).toBeNull();                        // no served setup → no empty span
  });
  it('no lead served → no lead span (the cards still draw)', () => {
    const { c } = mount(block([item('A')], { lead: null, title: null }));
    expect(c.querySelector('.ggw-eodpot-lead')).toBeNull();
    expect(card(c, 'A')).not.toBeNull();
  });
});

describe('ggwEodPot.css — each strip scrolls inside its own box', () => {
  const rule = (css: string, sel: string) => {
    const m = new RegExp(`(^|\\n)${sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*\\{([^}]*)\\}`).exec(css);
    return m ? m[2] : null;
  };
  it('.ggw-strips and .ggw-eodpot carry min-width:0; the strip overflow-x:auto; cards cap their width', async () => {
    const css = await readSource('src/styles/ggwEodPot.css');
    expect(rule(css, '.ggw-strips')).toMatch(/min-width:0/);
    expect(rule(css, '.ggw-strips')).toMatch(/display:flex/);
    const ep = rule(css, '.ggw-eodpot')!;
    expect(ep).toMatch(/min-width:0/);
    expect(ep).toMatch(/overflow-x:auto/);
    expect(ep).toMatch(/flex-wrap:nowrap/);
    expect(rule(css, '.ggw-strips > .ggw-eodpot')).toMatch(/flex:1 1 0/);
    expect(rule(css, '.ggw-eodpot-card')).toMatch(/max-width:min\(20rem,85vw\)/);
    expect(rule(css, '.ggw-eodpot-card')).toMatch(/overflow-wrap:anywhere/);
  });
  it('the 640 px rule stacks the two strips; NEGATIVE ggwNewPot.css is not edited (no .ggw-strips there)', async () => {
    const css = await readSource('src/styles/ggwEodPot.css');
    const m = /@media \(max-width: 640px\)\s*\{([\s\S]*?)\n\}/.exec(css);
    expect(m).not.toBeNull();
    expect(m![1]).toMatch(/\.ggw-strips\s*\{flex-direction:column\}/);
    expect(m![1]).toMatch(/\.ggw-strips > \.ggw-newpot\s*\{max-width:100%\}/);
    expect(await readSource('src/styles/ggwNewPot.css')).not.toContain('ggw-strips');
  });
});
