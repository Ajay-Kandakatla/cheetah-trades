/* 🆕 2026-11-30 (SPEC loudmac REV 2 §3.5) — the strip renders served words only. Ajay: "I might be missing them focused on
 * my list already". NEGATIVES: nothing for null / empty / all-hidden; unreadable → the warn line only; `--aplus` ONLY when
 * aplus_rang === true (false / null → none) [C3]; no explanation paragraph on the landing. */
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import GgwNewPotStrip from './GgwNewPotStrip';
import { ggwNewPotHideKey, ggwNewPotVisible, parseGgwNewPot, type GgwNewPot } from '../lib/ggwNewPot';

const item = (o: Record<string, unknown> = {}) => ({
  symbol: 'VESI', setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', state: 'armed', aplus_rang: false,
  trigger: 1.4, stop: 1.28, rang_et: '16:51', broke_et: null, text: 'served-live-text', url: '/served/vesi', ...o,
});
const block = (items: unknown[], o: Record<string, unknown> = {}): GgwNewPot =>
  parseGgwNewPot({ state: 'ok', items, lead: '🆕', seen_label: '✓', seen_title: 'served-seen-title', ...o })!;

function mount(b: GgwNewPot | null, o: { rows?: { symbol: string }[]; hidden?: Set<string> } = {}) {
  const on = { focus: vi.fn(), open: vi.fn(), seen: vi.fn() };
  const r = render(<GgwNewPotStrip block={b} rows={o.rows ?? []} hidden={o.hidden ?? new Set()}
                                   onFocus={on.focus} onOpen={on.open} onSeen={on.seen} />);
  return { c: r.container, on };
}
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const q = (c: HTMLElement, id: string) => c.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;

afterEach(() => cleanup());

describe('GgwNewPotStrip', () => {
  it('served text verbatim, the lead, the ✓ with its served hover', () => {
    const { c } = mount(block([item()]));
    expect(q(c, 'ggw-newpot')!.getAttribute('role')).toBe('list');
    expect(c.textContent).toContain('🆕');
    expect(c.textContent).toContain('VESI');
    expect(c.textContent).toContain('🌀 Intraday VCP');
    expect(c.textContent).toContain('served-live-text');
    const seen = q(c, 'ggw-newpot-seen-VESI')!;
    expect(seen.getAttribute('aria-label')).toBe('Seen VESI');
    expect(seen.getAttribute('title')).toBe('served-seen-title');
    expect(c.querySelector('.ggw-newpot-main')!.getAttribute('aria-label')).toBe('VESI Intraday VCP — served-live-text');
  });
  it('NEGATIVE: nothing for null, an empty list or every chip hidden', () => {
    expect(mount(null).c.innerHTML).toBe('');
    cleanup();
    expect(mount(block([])).c.innerHTML).toBe('');
    cleanup();
    expect(mount(block([item()]), { hidden: new Set(['VESI|']) }).c.innerHTML).toBe('');
  });
  it('unreadable → the served warn line only', () => {
    const { c } = mount(parseGgwNewPot({ state: 'unreadable', text: 'served-fault', items: [] }));
    expect(q(c, 'ggw-newpot')).toBeNull();
    const w = q(c, 'ggw-newpot-unreadable')!;
    expect(w.textContent).toBe('served-fault');
    expect(w.className).toBe('ggw-line ggw-warn');
  });
  it('✓ → onSeen(item); a seated tap → onFocus; an unseated tap → onOpen(url)', () => {
    const { c, on } = mount(block([item(), item({ symbol: 'AAA', url: '/served/aaa' })]), { rows: [{ symbol: 'VESI' }] });
    fireEvent.click(q(c, 'ggw-newpot-seen-VESI')!);
    expect(on.seen).toHaveBeenCalledWith(expect.objectContaining({ symbol: 'VESI', broke_et: null }));
    fireEvent.click(q(c, 'ggw-newpot-chip-VESI')!.querySelector('.ggw-newpot-main')!);
    expect(on.focus).toHaveBeenCalledWith('VESI');
    fireEvent.click(q(c, 'ggw-newpot-chip-AAA')!.querySelector('.ggw-newpot-main')!);
    expect(on.open).toHaveBeenCalledWith('/served/aaa');
    expect(on.focus).toHaveBeenCalledTimes(1);
  });
  it('[C3] --aplus ONLY when aplus_rang === true; NEGATIVE false / null → no --aplus (--broke on a break)', () => {
    const { c } = mount(block([
      item({ symbol: 'YES', broke_et: '16:56', aplus_rang: true, state: 'aplus' }),
      item({ symbol: 'NO', broke_et: '08:01', aplus_rang: false, state: 'aplus' }),
      item({ symbol: 'UNK', broke_et: '08:01', aplus_rang: null, state: 'aplus' }),
      item({ symbol: 'LIVE' }),
    ]));
    const cls = (s: string) => q(c, `ggw-newpot-chip-${s}`)!.className;
    expect(cls('YES')).toBe('ggw-newpot-chip ggw-newpot-chip--aplus');
    expect(cls('NO')).toBe('ggw-newpot-chip ggw-newpot-chip--broke');
    expect(cls('UNK')).toBe('ggw-newpot-chip ggw-newpot-chip--broke');
    expect(cls('LIVE')).toBe('ggw-newpot-chip');
  });
  it('NEGATIVE: no explanation paragraph on the landing', () => {
    const { c } = mount(block([item()]));
    expect(c.querySelectorAll('p').length).toBe(0);
  });
  it('the CSS scrolls the row inside its own box (430 px phone)', async () => {
    const css = (await readSource('src/styles/ggwNewPot.css'))
      .replace(/\/\*[\s\S]*?\*\//g, '').replace(/\s+/g, '');
    const rule = (sel: string) => (css.match(new RegExp(`(?:^|\\})${sel.replace('.', '\\.')}\\{([^}]*)\\}`)) || [])[1] || '';
    expect(rule('.ggw-newpot')).toContain('overflow-x:auto');
    expect(rule('.ggw-newpot')).toContain('min-width:0');
    expect(rule('.ggw-newpot')).toContain('flex-wrap:nowrap');
    expect(rule('.ggw-newpot-chip')).toContain('85vw');
    expect(rule('.ggw-newpot-chip')).toContain('min-width:0');
  });
});

describe('review fix 2026-11-30 — ggwNewPotVisible == the strip draws something', () => {
  it.each([
    ['ok, one chip', block([item()]), new Set<string>()],
    ['ok, the chip ✓\'d', block([item()]), new Set([ggwNewPotHideKey(item() as any)])],
    ['ok, no items', block([]), new Set<string>()],
    ['unreadable with words', block([], { state: 'unreadable', text: 'served-unreadable' }), new Set<string>()],
    ['unreadable, no words', block([], { state: 'unreadable', text: null }), new Set<string>()],
    ['null', null, new Set<string>()],
  ])('%s', (_n, b, hidden) => {
    const { c } = mount(b, { hidden });
    expect(c.childElementCount > 0).toBe(ggwNewPotVisible(b, hidden));
  });
});
