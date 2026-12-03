/* 🌙 The served EOD-potential chip on a compact 👀 Watch tile (2026-12-02, SPEC eodpot REV 2 §3.5 / §4 WP fe-ui). Ajay:
 * "Can you add a tag or make the potentials to watch list EOD automatically.. Use this space". GgwProvLine draws ONE chip
 * from `row.eodpot` after the 📅 chips and before the ran chip (hover = the served title; GG's entry chip stays the LAST
 * child; the line renders for the 🌙 chip alone); GgwDrawer prints the served title right after the 📅 seat title.
 * NEGATIVES: a row without the key (or a junk one) → markup equal to today's; no word typed here. */
import { cleanup, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import board from '../lib/__fixtures__/ggwAllRules.golden.json';
import gold from '../lib/__fixtures__/ggwRunRoster.golden.json';
import ggGold from '../lib/__fixtures__/ggwGgEntry.golden.json';
import { parseGgw, type GgwBoard, type GgwRow } from '../lib/gajjalaWatch';
import { GgwDrawer, GgwProvLine } from './GajjalaWatchCompact';

const G = gold as any;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const TAG = { text: '🌙 12-02', title: 'served-eodpot-row-title', live: true };
function row(o: { eodpot?: unknown; runner?: unknown; org?: boolean; ran?: unknown } = {}): GgwRow {
  const raw = clone(board) as any;
  const r0 = raw.rows[0];
  if (o.eodpot !== undefined) r0.eodpot = o.eodpot;
  if (o.runner !== undefined) r0.runner = o.runner;
  if (o.org === false) r0.org = null;
  else if (o.ran !== undefined) r0.org = { ...r0.org, ran: o.ran };
  return (parseGgw(raw) as GgwBoard).rows[0];
}
function ggRow(eodpot?: unknown): GgwRow {
  const raw = clone(ggGold) as any;
  const i = (raw.rows as any[]).findIndex((r) => r.gg_entry);
  if (eodpot !== undefined) raw.rows[i].eodpot = eodpot;
  return (parseGgw(raw) as GgwBoard).rows[i];
}
const kids = (el: Element) => Array.from(el.children).map((e) => e.getAttribute('data-testid'));
afterEach(() => cleanup());

describe('🌙 chip on the compact tile', () => {
  it('ONE served chip after the 📅 chips and before the ran chip; hover = the served title; data-live served', () => {
    const r = row({ eodpot: clone(TAG), runner: clone(G.row_runner), ran: { text: 'served-ran', title: null } });
    const a = render(<GgwProvLine row={r} />);
    const line = a.getByTestId(`ggw-prov-${r.symbol}`);
    const ids = kids(line);
    const at = ids.indexOf(`ggw-eodpot-tag-${r.symbol}`);
    expect(ids.filter((x) => x === `ggw-eodpot-tag-${r.symbol}`)).toHaveLength(1);
    expect(at).toBe(ids.indexOf(`ggw-runner-seat-${r.symbol}`) + 1);
    expect(ids[at + 1]).toBe(`ggw-ran-${r.symbol}`);
    const chip = a.getByTestId(`ggw-eodpot-tag-${r.symbol}`);
    expect(chip.textContent).toBe(TAG.text);
    expect(chip.getAttribute('title')).toBe(TAG.title);
    expect(chip.getAttribute('data-live')).toBe('true');
    expect(chip.className).toBe('ggw-chip ggw-eodpot-tag');
  });
  it('data-live="false" for a served not-live tag; no title served → no title attribute', () => {
    const r = row({ eodpot: { text: '🌙 12-02', title: null, live: false } });
    const a = render(<GgwProvLine row={r} />);
    const chip = a.getByTestId(`ggw-eodpot-tag-${r.symbol}`);
    expect(chip.getAttribute('data-live')).toBe('false');
    expect(chip.hasAttribute('title')).toBe(false);
  });
  it('GG\'s entry chip stays the LAST child of the line', () => {
    const r = ggRow(clone(TAG));
    const a = render(<GgwProvLine row={r} />);
    const line = a.getByTestId(`ggw-prov-${r.symbol}`);
    expect(a.getByTestId(`ggw-eodpot-tag-${r.symbol}`)).not.toBeNull();
    const last = line.lastElementChild!;
    expect(last.getAttribute('data-testid')).not.toBe(`ggw-eodpot-tag-${r.symbol}`);
    expect(last.textContent).toBe((r as any).gg_entry.text);
  });
  it('the line renders for the 🌙 chip alone (no org, no runner, no GG chip)', () => {
    const r = row({ eodpot: clone(TAG), org: false });
    const a = render(<GgwProvLine row={r} />);
    expect(kids(a.getByTestId(`ggw-prov-${r.symbol}`))).toEqual([`ggw-eodpot-tag-${r.symbol}`]);
  });
  it('the drawer prints the served title right after the 📅 seat title (a phone has no hover)', () => {
    const r = row({ eodpot: clone(TAG), runner: clone(G.row_runner) });
    const a = render(<GgwDrawer row={r} open />);
    const t = a.getByTestId('ggw-eodpot-title');
    expect(t.textContent).toBe(TAG.title);
    expect(t.previousElementSibling!.getAttribute('data-testid')).toBe('ggw-runner-title');
  });
  it('NEGATIVE: a row without the key → markup equal to today\'s (chip + drawer line taken out of the 🌙 row)', () => {
    const plain = render(<><GgwProvLine row={row({ runner: clone(G.row_runner) })} /><GgwDrawer row={row({ runner: clone(G.row_runner) })} open /></>);
    const today = plain.container.innerHTML;
    expect(plain.container.querySelector('[data-testid^="ggw-eodpot-"]')).toBeNull();
    plain.unmount();
    const r = row({ eodpot: clone(TAG), runner: clone(G.row_runner) });
    const marked = render(<><GgwProvLine row={r} /><GgwDrawer row={r} open /></>);
    marked.container.querySelectorAll('[data-testid^="ggw-eodpot-"]').forEach((e) => e.remove());
    expect(marked.container.innerHTML).toBe(today);
  });
  it.each([
    ['no text', { title: 'x', live: true }],
    ['a string', '🌙 12-02'],
    ['an empty text', { text: '  ', title: 'x', live: true }],
  ])('NEGATIVE: junk `eodpot` (%s) → nothing new; with no org either → no line at all', (_n, junk) => {
    const r = row({ eodpot: junk });
    expect('eodpot' in r).toBe(false);
    const a = render(<><GgwProvLine row={r} /><GgwDrawer row={r} open /></>);
    expect(a.container.querySelector('[data-testid^="ggw-eodpot-"]')).toBeNull();
    a.unmount();
    const bare = render(<GgwProvLine row={row({ eodpot: junk, org: false })} />);
    expect(bare.container.innerHTML).toBe('');
  });
});
