/* 📋 All strategies — ONE row per name, the served time-stamped trail (2026-12-03, spec §3.4, WP fe-names tests 1–13).
 *
 * Ajay 2026-12-03: "Where there are repeats here consolidate them" + "Show all tags and time stamps" + "Like it was in
 * Bull, then in EMA then in Horizintal Fade and then Tennis ball and such but just need one with time stamp.. Its burying
 * others".
 *
 * HAND-MADE test data shaped like all_table.names_block (§3.3) — "served …" strings, never a golden. Every assertion
 * compares the DOM to a served value: the FE prints each step's served separator + text verbatim, lays names out by a
 * SERVED rank only and reads the row of the served lead setup. NEGATIVES: no other card's tag / plan / mark reaches the
 * row; a null sep prints no separator; an invalid / absent names block → the per-card layout; no empty trail line; the
 * stylesheet matchers flag a nowrap + ellipsis trail, a px width and a 430 block placed before the desktop rule; the
 * source matchers flag typed words, arrows, dots, brackets and toFixed. */
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GG_ALL_SORT_KEY, GgAllTable, namesOf } from './GgAllTable';
import { GgSubFoldContext } from './GgFold';
import { resetGgFold } from '../lib/ggFold';
import { resetGgwList } from '../lib/ggWatchList';

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}

const HEADS = [
  { key: 'rank', label: 'served #' }, { key: 'symbol', label: 'served Ticker' }, { key: 'category', label: 'served Category' },
  { key: 'price', label: 'served Price' }, { key: 'plan', label: 'served Trigger / stop' },
  { key: 'dist', label: 'served To trigger' }, { key: 'volume', label: 'served Volume' }, { key: 'float', label: 'served Float' },
];
const FUTURE = () => new Date(Date.now() + 3_600_000).toISOString();
const card = (sym: string, setup: string, rank: number, over: Record<string, unknown> = {}) => ({
  rank, near_rank: rank, vol_rank: rank, tier: 3, tier_label: `served tier ${sym} ${setup}`, symbol: sym, setup,
  category_text: `served category ${sym} ${setup}`, state: 'forming',
  href: `/chart-maps?tab=gajjala&sub=${setup}&focus=${sym}`, card_href: `/chart-maps?tab=gajjala&sub=${setup}&focus=${sym}&card=1`,
  price_text: `served px ${sym}`, change_text: `served chg ${sym}`, volume_text: `served vol ${sym}`,
  rvol_text: `served rvol ${sym} ${setup}`, float_text: `served float ${sym}`, plan_text: `served plan ${sym} ${setup}`,
  dist_text: `served dist ${sym} ${setup}`, entry_plan: false, in_watch: true, vol_dried: null,
  broker_text: null, trader_text: null, promo_text: null, new_mark: null, spark: null, ...over,
});
const step = (sym: string, setup: string, over: Record<string, unknown> = {}) => ({
  setup, emoji: `e-${setup}`, label: `served label ${setup}`, at_et: null, at_src: null, mark: null, mark_at: null,
  state: 'forming', carded: true, sep: null, text: `served step ${sym} ${setup}`, tags_text: null,
  title: `served step title ${sym} ${setup}`, card_href: `/chart-maps?tab=gajjala&sub=${setup}&focus=${sym}&card=1`, ...over,
});
const nm = (sym: string, rank: number, lead: string, over: Record<string, unknown> = {}) => ({
  symbol: sym, cards_n: 1, rank, near_rank: rank, vol_rank: rank, lead: { rank: lead, near_rank: lead, vol_rank: lead },
  in_watch: true, rvol_text: null, trail: [], trail_text: null, trail_prefix: null, ...over,
});
const namesBlock = (rows: any[], over: Record<string, unknown> = {}) => ({
  rows, n: rows.length, cards_n: rows.length, count_text: 'served count line', more_n: 0, more_cards_n: 0,
  more_text: null, watch_text: 'served names divider', trail_title: 'served trail legend', ...over,
});
const block = (rows: any[], names: unknown, over: Record<string, unknown> = {}) => ({
  title: 'served title', heads: HEADS, order_text: 'served order line',
  watch: { n: 18, rows: rows.length, text: 'served card divider' }, rows, n: rows.length, more_n: null, more_text: null,
  faults_n: 0, fault_text: null, empty_text: null, honesty: 'served honesty', tape_head: null, names, ...over,
});
const SORTS = {
  default: 'vol', near_text: 'served near line', vol_text: 'served vol line',
  options: [{ key: 'vol', label: 'served vol sort', rank_key: 'vol_rank', text: 'served vol line' },
    { key: 'gg', label: 'served gg sort', rank_key: 'rank', text: 'served gg line' },
    { key: 'near', label: 'served near sort', rank_key: 'near_rank', text: 'served near line' }],
};

const mount = (b: any) => render(
  <MemoryRouter initialEntries={['/chart-maps?tab=gajjala&sub=all_strategies']}>
    <GgAllTable block={b} search="?tab=gajjala" back="/chart-maps" />
  </MemoryRouter>);
const ALL_KEY = 'sub:all_strategies';
const foldMount = (b: any) => render(
  <MemoryRouter initialEntries={['/chart-maps?tab=gajjala&sub=all_strategies']}>
    <GgSubFoldContext.Provider value={ALL_KEY}><GgAllTable block={b} search="" back="/" /></GgSubFoldContext.Provider>
  </MemoryRouter>);
const rowIds = (c: HTMLElement) => [...c.querySelectorAll('tbody tr')].map((tr) => tr.getAttribute('data-testid'))
  .filter((x): x is string => !!x && x.startsWith('gg-all-row-'));
const ranks = (c: HTMLElement) => [...c.querySelectorAll('td.gg-all-rank')].map((td) => td.textContent);

/* INV on three setups (his 13:41 screenshot shape): the 🚩 card leads GG's order. */
const INV = () => [card('INV', 'bull_flag', 1), card('INV', 'kiss_fly', 2), card('INV', 'horizontal_fade', 3)];
const INV_NAME = (over: Record<string, unknown> = {}) => nm('INV', 1, 'bull_flag', {
  cards_n: 3, trail_text: 'served trail INV',
  trail: [step('INV', 'bull_flag', { at_et: '09:42', text: 'served 🚩 09:42' }),
    step('INV', 'kiss_fly', { sep: 'served sep one', at_et: '10:15', text: 'served 💋 10:15' }),
    step('INV', 'horizontal_fade', { sep: 'served sep two', text: 'served ➖ untimed' })],
  ...over,
});

beforeEach(() => {
  vi.stubGlobal('localStorage', memStorage());
  resetGgwList(); resetGgFold();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ state: 'owner_only', reason: 'r', title: 't' }) })));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('1 — three cards, one name → ONE row (the lead\'s id), the steps in served order with their own separators', () => {
  it('one gg-all-row, id = the lead card; steps + seps verbatim in served order', () => {
    const { container } = mount(block(INV(), namesBlock([INV_NAME()])));
    expect(rowIds(container)).toEqual(['gg-all-row-INV-bull_flag']);
    const trail = screen.getByTestId('gg-all-trail-INV-bull_flag');
    expect([...trail.children].map((el) => el.textContent))
      .toEqual(['served 🚩 09:42', 'served sep one', 'served 💋 10:15', 'served sep two', 'served ➖ untimed']);
    expect([...trail.querySelectorAll('[data-testid^="gg-all-step-INV-"]')].map((el) => el.getAttribute('data-testid')))
      .toEqual(['gg-all-step-INV-bull_flag', 'gg-all-step-INV-kiss_fly', 'gg-all-step-INV-horizontal_fade']);
    expect(trail.getAttribute('title')).toBe('served trail INV');
    expect(screen.getByTestId('gg-all-lead-INV-bull_flag').textContent).toBe('served category INV bull_flag');
  });

  it('NEGATIVE: the other setups\' plan / dist / category words are nowhere in the row', () => {
    mount(block(INV(), namesBlock([INV_NAME()])));
    const tr = screen.getByTestId('gg-all-row-INV-bull_flag');
    expect(tr.textContent).toContain('served plan INV bull_flag');
    for (const s of ['kiss_fly', 'horizontal_fade']) {
      expect(tr.textContent).not.toContain(`served plan INV ${s}`);
      expect(tr.textContent).not.toContain(`served dist INV ${s}`);
      expect(tr.textContent).not.toContain(`served category INV ${s}`);
    }
  });
});

describe('2 — a one-card name with an empty trail looks like today\'s row [C3]', () => {
  it('names vs names: null → same row id, same text in every cell, NO .gg-all-trail element', () => {
    const rows = [card('ONE', 'kiss_fly', 1, { vol_dried: 'served dried ONE' })];
    const a = mount(block(rows, namesBlock([nm('ONE', 1, 'kiss_fly')])));
    const idsA = rowIds(a.container);
    const cellsA = [...a.container.querySelectorAll('tbody tr td')].map((td) => td.textContent);
    expect(a.container.querySelector('.gg-all-trail')).toBeNull();
    a.unmount();
    const b = mount(block(rows, null));
    expect(rowIds(b.container)).toEqual(idsA);
    expect(idsA).toEqual(['gg-all-row-ONE-kiss_fly']);
    expect([...b.container.querySelectorAll('tbody tr td')].map((td) => td.textContent)).toEqual(cellsA);
    expect(b.container.querySelector('.gg-all-trail')).toBeNull();
  });
});

describe('3 — the FE prints step.text and step.sep verbatim [C1/C2]', () => {
  it('two different served separators land where served; a step served without a time prints no digit', () => {
    const name = nm('TDIC', 1, 'horizontal_fade', { cards_n: 2, trail: [
      step('TDIC', 'horizontal_fade', { at_et: '10:01', at_src: 'stage', text: 'served ➖ 10:01' }),
      step('TDIC', 'kiss_fly', { sep: 'served arrow', at_et: '10:31', at_src: 'stage', text: 'served 💋 10:31' }),
      step('TDIC', 'bull_flag', { sep: 'served dot', text: 'served 🚩 no clock' }),
    ] });
    mount(block([card('TDIC', 'horizontal_fade', 1), card('TDIC', 'kiss_fly', 2)], namesBlock([name])));
    const trail = screen.getByTestId('gg-all-trail-TDIC-horizontal_fade');
    const seps = [...trail.querySelectorAll('.gg-all-trail-sep')];
    expect(seps.map((s) => s.textContent)).toEqual(['served arrow', 'served dot']);
    expect(seps[0].nextElementSibling!.getAttribute('data-testid')).toBe('gg-all-step-TDIC-kiss_fly');
    expect(seps[1].nextElementSibling!.getAttribute('data-testid')).toBe('gg-all-step-TDIC-bull_flag');
    expect(screen.getByTestId('gg-all-step-TDIC-bull_flag').textContent).toBe('served 🚩 no clock');
    expect(screen.getByTestId('gg-all-step-TDIC-bull_flag').textContent).not.toMatch(/\d/);
  });

  it('NEGATIVE: a null sep renders no separator span (first step, and a null one mid-trail); a malformed step is skipped', () => {
    const name = nm('XX', 1, 'kiss_fly', { cards_n: 1, trail: [
      step('XX', 'kiss_fly', { text: 'served a' }), step('XX', 'bull_flag', { sep: null, text: 'served b', carded: false }),
      { setup: 'intraday_vcp', sep: 'served sep x' }, step('XX', 'reversal_squeeze', { sep: 'served sep y', text: 'served c' }),
    ] });
    mount(block([card('XX', 'kiss_fly', 1)], namesBlock([name])));
    const trail = screen.getByTestId('gg-all-trail-XX-kiss_fly');
    expect(trail.querySelectorAll('.gg-all-trail-sep')).toHaveLength(1);
    expect(trail.firstElementChild!.getAttribute('data-testid')).toBe('gg-all-step-XX-kiss_fly');
    expect(trail.textContent).toBe('served aserved bserved sep yserved c');
    expect(screen.queryByTestId('gg-all-step-XX-intraday_vcp')).toBeNull();
  });
});

describe('4 — sorts lay names out by a SERVED rank; the row becomes the lead card of that order', () => {
  const rows = () => [
    card('AAA', 'kiss_fly', 1, { tier: 1, near_rank: 4, vol_rank: 2 }),
    card('AAA', 'bull_flag', 2, { tier: 2, near_rank: 1, vol_rank: 3 }),
    card('BBB', 'horizontal_fade', 3, { near_rank: 2, vol_rank: 1 }),
    card('CCC', 'intraday_vcp', 4, { near_rank: 3, vol_rank: 4 }),
  ];
  const names = () => namesBlock([
    nm('AAA', 1, 'kiss_fly', { cards_n: 2, near_rank: 1, vol_rank: 2, lead: { rank: 'kiss_fly', near_rank: 'bull_flag', vol_rank: 'kiss_fly' } }),
    nm('BBB', 2, 'horizontal_fade', { near_rank: 2, vol_rank: 1 }),
    nm('CCC', 3, 'intraday_vcp', { near_rank: 3, vol_rank: 3 }),
  ]);

  it('vol (served default) by vol_rank, printed in #; gg = served order; near = by near_rank with the near lead\'s row', () => {
    const { container } = mount(block(rows(), names(), { sorts: SORTS }));
    expect(rowIds(container)).toEqual(['gg-all-row-BBB-horizontal_fade', 'gg-all-row-AAA-kiss_fly', 'gg-all-row-CCC-intraday_vcp']);
    expect(ranks(container)).toEqual(['1', '2', '3']);
    fireEvent.click(screen.getByTestId('gg-all-sort-gg'));
    expect(rowIds(container)).toEqual(['gg-all-row-AAA-kiss_fly', 'gg-all-row-BBB-horizontal_fade', 'gg-all-row-CCC-intraday_vcp']);
    expect(ranks(container)).toEqual(['1', '2', '3']);
    fireEvent.click(screen.getByTestId('gg-all-sort-near'));
    expect(rowIds(container)).toEqual(['gg-all-row-AAA-bull_flag', 'gg-all-row-BBB-horizontal_fade', 'gg-all-row-CCC-intraday_vcp']);
    const tr = screen.getByTestId('gg-all-row-AAA-bull_flag');
    expect(tr.querySelector('td.gg-all-plan')!.textContent).toBe('served plan AAA bull_flag');
    expect(tr.className).toContain('gg-all-tier-2');
    expect(tr.className).not.toContain('gg-all-tier-1');
    expect(screen.getByTestId('gg-all-tier-AAA-bull_flag').textContent).toBe('served tier AAA bull_flag');
  });

  it('NEGATIVE: the stored gg-all-sort pick wins over the served default', () => {
    window.localStorage.setItem(GG_ALL_SORT_KEY, 'gg');
    const { container } = mount(block(rows(), names(), { sorts: SORTS }));
    expect(rowIds(container)).toEqual(['gg-all-row-AAA-kiss_fly', 'gg-all-row-BBB-horizontal_fade', 'gg-all-row-CCC-intraday_vcp']);
  });

  it('NEGATIVE: a name missing vol_rank → GG\'s order (never a guessed position)', () => {
    const nb = names();
    (nb.rows[1] as any).vol_rank = null;
    const { container } = mount(block(rows(), nb, { sorts: SORTS }));
    expect(rowIds(container)).toEqual(['gg-all-row-AAA-kiss_fly', 'gg-all-row-BBB-horizontal_fade', 'gg-all-row-CCC-intraday_vcp']);
  });
});

describe('5 — a 🚫 name served last renders last, dimmed', () => {
  it('the served last name is the last row and carries gg-all-broker', () => {
    const rows = [card('AAA', 'kiss_fly', 1), card('ZZZ', 'bull_flag', 2, { broker_text: 'served broker', vol_rank: 3 }),
      card('ZZZ', 'kiss_fly', 3, { broker_text: 'served broker' }), card('BBB', 'horizontal_fade', 4, { vol_rank: 2 })];
    const names = namesBlock([nm('AAA', 1, 'kiss_fly'), nm('BBB', 2, 'horizontal_fade'),
      nm('ZZZ', 3, 'bull_flag', { cards_n: 2 })]);
    const { container } = mount(block(rows, names));
    const ids = rowIds(container);
    expect(ids[ids.length - 1]).toBe('gg-all-row-ZZZ-bull_flag');
    expect(screen.getByTestId('gg-all-row-ZZZ-bull_flag').className).toContain('gg-all-broker');
    expect(screen.getByTestId('gg-all-row-AAA-kiss_fly').className).not.toContain('gg-all-broker');
  });
});

describe("6 — GG's 18 divider after the 18th NAME, the served names words", () => {
  const twenty = (watchAll = false) => {
    const rows: any[] = []; const names: any[] = [];
    for (let i = 1; i <= 20; i += 1) {
      const sym = `N${i}`;
      rows.push(card(sym, 'kiss_fly', rows.length + 1));
      if (i === 3) rows.push(card(sym, 'bull_flag', rows.length + 1));
      names.push(nm(sym, i, 'kiss_fly', { in_watch: watchAll || i <= 18, vol_rank: 21 - i, near_rank: 21 - i,
        cards_n: i === 3 ? 2 : 1 }));
    }
    return block(rows, namesBlock(names), { sorts: SORTS });
  };

  it('under GG\'s order: after the 18th name row, text = names.watch_text (never the per-card watch text)', () => {
    window.localStorage.setItem(GG_ALL_SORT_KEY, 'gg');
    const { container } = mount(twenty());
    const trs = [...container.querySelectorAll('tbody > tr')];
    expect(trs.filter((t) => t.getAttribute('data-testid')?.startsWith('gg-all-row-'))).toHaveLength(20);
    const at = trs.findIndex((t) => t.getAttribute('data-testid') === 'gg-all-divider');
    expect(at).toBe(18);
    expect(trs[at - 1].getAttribute('data-testid')).toBe('gg-all-row-N18-kiss_fly');
    expect(screen.getByTestId('gg-all-divider').textContent).toBe('served names divider');
    expect(container.textContent).not.toContain('served card divider');
    expect(screen.getAllByTestId('gg-all-divider')).toHaveLength(1);
  });

  it('NEGATIVE: none under vol / near; none when every name is in the watch', () => {
    const a = mount(twenty());
    expect(screen.queryByTestId('gg-all-divider')).toBeNull();
    fireEvent.click(screen.getByTestId('gg-all-sort-near'));
    expect(screen.queryByTestId('gg-all-divider')).toBeNull();
    a.unmount();
    window.localStorage.setItem(GG_ALL_SORT_KEY, 'gg');
    mount(twenty(true));
    expect(screen.queryByTestId('gg-all-divider')).toBeNull();
  });
});

/* ---- source + stylesheet guards (jsdom has no layout — the F9 / F10 house pattern) ---- */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

/* 7's matcher: top-level rules vs the ≤ 430 px blocks, comments stripped. */
const noComments = (css: string) => css.replace(/\/\*[\s\S]*?\*\//g, '');
const MEDIA = /@media \(max-width: 430px\) \{([\s\S]*?)\n\}/g;
const declsOf = (css: string, sel: string) => [...css.matchAll(/(?:^|\n|\})\s*([^{}\n]+?)\s*\{([^{}]*)\}/g)]
  .filter((m) => m[1].split(',').map((x) => x.trim()).includes(sel)).map((m) => ({ at: m.index!, decl: m[2] }));
const remOf = (decl: string) => { const m = /min-width:\s*([\d.]+)rem/.exec(decl); return m ? Number(m[1]) : null; };
function cssFaults(raw: string): string[] {
  const css = noComments(raw);
  const errs: string[] = [];
  const top = css.replace(MEDIA, (m) => ' '.repeat(m.length));
  const cat = declsOf(top, '.gg-all-table td.gg-all-cat').find((d) => remOf(d.decl) != null);
  if (!cat) errs.push('td.gg-all-cat has no top-level rem min-width');
  const blocks = [...css.matchAll(MEDIA)].map((m) => ({ at: m.index!, body: m[1] }));
  const phone = cat ? blocks.find((b) => b.at > cat.at && declsOf(b.body, '.gg-all-table td.gg-all-cat')
    .some((d) => remOf(d.decl) != null && remOf(d.decl)! < remOf(cat.decl)!)) : undefined;
  if (!phone) errs.push('no 430 block AFTER the desktop rule with a smaller rem min-width on td.gg-all-cat');
  else if (!declsOf(phone.body, '.gg-all-step').some((d) => /white-space:\s*normal/.test(d.decl))) errs.push('the 430 block lets no step break');
  const trail = declsOf(top, '.gg-all-trail').map((d) => d.decl).join(';');
  if (!/white-space:\s*normal/.test(trail)) errs.push('.gg-all-trail does not wrap');
  if (/text-overflow/.test(trail) || /overflow:\s*hidden/.test(trail) || /max-width/.test(trail)) errs.push('.gg-all-trail cuts or caps');
  if (!declsOf(top, '.gg-all-step').some((d) => /white-space:\s*nowrap/.test(d.decl))) errs.push('.gg-all-step is not nowrap');
  for (const m of css.matchAll(/([^{}\n]*\.gg-all[^{}\n]*)\{([^}]*)\}/g)) {
    if (/(?:^|[;\s])(?:min-|max-)?width:\s*[\d.]+px/.test(m[2])) errs.push(`px width on ${m[1].trim()}`);
  }
  return errs;
}

describe('7 — stylesheet: rem Category floor, a later 430 block, a wrapping uncut trail, nowrap steps [C3/C4]', () => {
  it('the real gajjala.css passes every matcher', async () => {
    expect(cssFaults(await readSource('src/styles/gajjala.css'))).toEqual([]);
  });

  const GOOD = ['.gg-all-table td.gg-all-cat { white-space: normal; min-width: 16rem; }',
    '.gg-all-trail { display: block; white-space: normal; }', '.gg-all-step { white-space: nowrap; }',
    '@media (max-width: 430px) {\n  .gg-all-table td.gg-all-cat { min-width: 9rem; }\n  .gg-all-step { white-space: normal; }\n}'];
  it('NEGATIVE: a nowrap + ellipsis trail, a px min-width and a 430 block placed BEFORE the desktop rule each fail', () => {
    expect(cssFaults(GOOD.join('\n'))).toEqual([]);
    const ellipsis = GOOD.join('\n').replace('.gg-all-trail { display: block; white-space: normal; }',
      '.gg-all-trail { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }');
    expect(cssFaults(ellipsis)).not.toEqual([]);
    expect(cssFaults(GOOD.join('\n').replace('min-width: 16rem', 'min-width: 16rem; max-width: 300px'))).not.toEqual([]);
    expect(cssFaults(GOOD.join('\n').replace('min-width: 16rem', 'min-width: 256px'))).not.toEqual([]);
    expect(cssFaults([GOOD[3], GOOD[0], GOOD[1], GOOD[2]].join('\n'))).not.toEqual([]);
    expect(cssFaults([GOOD[0], GOOD[1], GOOD[2]].join('\n'))).not.toEqual([]);
    expect(cssFaults(GOOD.join('\n').replace('.gg-all-step { white-space: nowrap; }', ''))).not.toEqual([]);
  });
});

describe('8 — count / names more / names fault lines print verbatim', () => {
  it('count by the title; names.more_text REPLACES the per-card more_text; names_fault_text in both modes', () => {
    const rows = [card('AAA', 'kiss_fly', 1)];
    const a = mount(block(rows, namesBlock([nm('AAA', 1, 'kiss_fly')], { more_text: 'served names more' }),
      { more_text: 'served card more', names_fault_text: 'served names fault' }));
    expect(screen.getByTestId('gg-all-count').textContent).toBe('served count line');
    expect(screen.getByTestId('gg-all-count').previousElementSibling).toBe(screen.getByTestId('gg-all-title'));
    expect(screen.getByTestId('gg-all-more').textContent).toBe('served names more');
    expect(a.container.textContent).not.toContain('served card more');
    expect(screen.getByTestId('gg-all-names-fault').textContent).toBe('served names fault');
    expect(screen.getByTestId('gg-all-names-fault').className).toBe('cm-note cm-note-err');
    a.unmount();
    mount(block(rows, null, { names_fault_text: 'served names fault' }));
    expect(screen.getByTestId('gg-all-names-fault').textContent).toBe('served names fault');
    expect(screen.queryByTestId('gg-all-count')).toBeNull();
  });

  it('NEGATIVE: null count / more / fault → nothing (the per-card more line is NOT the fallback)', () => {
    mount(block([card('AAA', 'kiss_fly', 1)], namesBlock([nm('AAA', 1, 'kiss_fly')], { count_text: null, more_text: null }),
      { more_text: 'served card more', names_fault_text: null }));
    for (const t of ['gg-all-count', 'gg-all-more', 'gg-all-names-fault']) expect(screen.queryByTestId(t), t).toBeNull();
  });
});

describe('9 — NEGATIVE fallback: an invalid names block → the per-card layout', () => {
  const rows = () => [card('AAA', 'kiss_fly', 1), card('AAA', 'bull_flag', 2)];
  const PER_CARD = ['gg-all-row-AAA-kiss_fly', 'gg-all-row-AAA-bull_flag'];
  for (const [what, names] of [
    ['names null', null],
    ['names absent', undefined],
    ['a lead that names no served row', namesBlock([nm('AAA', 1, 'intraday_vcp', { cards_n: 2 })])],
    ['a row symbol missing from names', namesBlock([nm('BBB', 1, 'kiss_fly')])],
    ['a name with no number rank', namesBlock([nm('AAA', 1, 'kiss_fly', { rank: '1' })])],
    ['a name listed twice', namesBlock([nm('AAA', 1, 'kiss_fly'), nm('AAA', 2, 'bull_flag')])],
    ['rows not an array', { rows: 'served junk' }],
  ] as [string, unknown][]) {
    it(`${what} → two rows for two cards, no trail, no count`, () => {
      const b: any = block(rows(), names);
      if (names === undefined) delete b.names;
      const { container } = mount(b);
      expect(rowIds(container)).toEqual(PER_CARD);
      expect(container.querySelector('.gg-all-trail')).toBeNull();
      expect(screen.queryByTestId('gg-all-count')).toBeNull();
      expect(namesOf(b, b.rows)).toBeNull();
    });
  }
  it('a valid block → namesOf returns the served list (the positive twin)', () => {
    const b: any = block(rows(), namesBlock([nm('AAA', 1, 'kiss_fly', { cards_n: 2 })]));
    expect(namesOf(b, b.rows)).toBe(b.names.rows);
  });
});

describe('10 — steps: carded → a router link with the served title; carded false → a dim span; the lead step bold', () => {
  it('link / span / is-lead / is-off', () => {
    const name = nm('BYAH', 1, 'horizontal_fade', { cards_n: 2, trail: [
      step('BYAH', 'reversal_squeeze', { text: 'served 🎾 stopped', title: 'served title 🎾' }),
      step('BYAH', 'horizontal_fade', { sep: 'served sep', text: 'served ➖' }),
      step('BYAH', 'bull_flag', { sep: 'served sep', text: 'served 🚩 gone', carded: false, card_href: null }),
    ] });
    mount(block([card('BYAH', 'horizontal_fade', 1), card('BYAH', 'reversal_squeeze', 2)], namesBlock([name])));
    const sq = screen.getByTestId('gg-all-step-BYAH-reversal_squeeze');
    expect(sq.tagName).toBe('A');
    expect(sq.getAttribute('href')).toBe('/chart-maps?tab=gajjala&sub=reversal_squeeze&focus=BYAH&card=1');
    expect(sq.getAttribute('title')).toBe('served title 🎾');
    expect(sq.className).toBe('gg-all-step');
    const lead = screen.getByTestId('gg-all-step-BYAH-horizontal_fade');
    expect(lead.className).toBe('gg-all-step is-lead');
    const off = screen.getByTestId('gg-all-step-BYAH-bull_flag');
    expect(off.tagName).toBe('SPAN');
    expect(off.className).toBe('gg-all-step is-off');
  });

  it('NEGATIVE: a carded step with a non-in-app href → a span, never a link', () => {
    const name = nm('Q', 1, 'kiss_fly', { trail: [step('Q', 'kiss_fly', { card_href: '//evil.example/x' }),
      step('Q', 'bull_flag', { sep: 'served sep', card_href: 'https://evil.example/y' })] });
    mount(block([card('Q', 'kiss_fly', 1)], namesBlock([name])));
    expect(screen.getByTestId('gg-all-step-Q-kiss_fly').tagName).toBe('SPAN');
    expect(screen.getByTestId('gg-all-step-Q-bull_flag').tagName).toBe('SPAN');
  });
});

describe('11 — tags: a non-lead card\'s own tags ride its step, never the Ticker cell / the 💧 line [C5]', () => {
  const rows = () => [
    card('AAA', 'kiss_fly', 1, { entry_plan: false, rvol_text: 'served lead rvol' }),
    card('AAA', 'bull_flag', 2, { entry_plan: true, vol_dried: 'served dried B', rvol_text: 'served other rvol',
      new_mark: { kind: 'aplus', at_et: '10:05', until: FUTURE(), text: 'served new B', title: 'served new title B' } }),
  ];
  const name = (over: Record<string, unknown> = {}) => nm('AAA', 1, 'kiss_fly', { cards_n: 2, rvol_text: 'served name rvol',
    trail: [step('AAA', 'kiss_fly', { tags_text: 'served lead tags' }),
      step('AAA', 'bull_flag', { sep: 'served sep', tags_text: 'served tags B' })], ...over });

  it('the non-lead step prints its served tags inside it; the lead step prints none; name.rvol_text once in Volume', () => {
    mount(block(rows(), namesBlock([name()])));
    const tags = screen.getByTestId('gg-all-step-tags-AAA-bull_flag');
    expect(tags.textContent).toBe('served tags B');
    expect(screen.getByTestId('gg-all-step-AAA-bull_flag').contains(tags)).toBe(true);
    expect(screen.queryByTestId('gg-all-step-tags-AAA-kiss_fly')).toBeNull();
    const tr = screen.getByTestId('gg-all-row-AAA-kiss_fly');
    expect(tr.textContent).not.toContain('served lead tags');
    expect(tr.textContent!.split('served name rvol').length - 1).toBe(1);
    expect(tr.textContent).not.toContain('served lead rvol');
    expect(tr.textContent).not.toContain('served other rvol');
  });

  it('NEGATIVE: lead entry_plan false + a tagged non-lead → NO 🟢 in the row; the non-lead ✨ / 💧 are nowhere', () => {
    const { container } = mount(block(rows(), namesBlock([name()])));
    const tr = screen.getByTestId('gg-all-row-AAA-kiss_fly');
    expect(tr.querySelector('[data-testid^="gg-all-entry-"]')).toBeNull();
    expect(tr.querySelector('td.gg-all-sym')!.textContent).not.toContain('served new B');
    expect(container.textContent).not.toContain('served new B');
    expect(container.textContent).not.toContain('served dried B');
    expect(screen.queryByTestId('gg-all-dried-AAA-kiss_fly')).toBeNull();
  });

  it('NEGATIVE: name.rvol_text null → the lead row\'s own rvol_text, once', () => {
    mount(block(rows(), namesBlock([name({ rvol_text: null })])));
    const tr = screen.getByTestId('gg-all-row-AAA-kiss_fly');
    expect(tr.textContent!.split('served lead rvol').length - 1).toBe(1);
    expect(tr.textContent).not.toContain('served other rvol');
  });
});

describe('12 — trail_title: the Category head hover + the ⓘ fold (touch); never on the face', () => {
  const b = () => block([card('AAA', 'kiss_fly', 1), card('AAA', 'bull_flag', 2)],
    namesBlock([nm('AAA', 1, 'kiss_fly', { cards_n: 2, trail: [step('AAA', 'kiss_fly'), step('AAA', 'bull_flag', { sep: 'served sep' })] })]));
  const catHead = (c: HTMLElement) => [...c.querySelectorAll('thead th')].find((th) => th.textContent === 'served Category')!;

  it('on the Category head title; inside gg-sub-body-table, hidden until the ⓘ click', () => {
    const { container } = foldMount(b());
    expect(catHead(container).getAttribute('title')).toBe('served trail legend');
    const hint = screen.getByTestId('gg-all-trail-hint');
    expect(hint.textContent).toBe('served trail legend');
    expect(screen.getByTestId('gg-sub-body-table').contains(hint)).toBe(true);
    expect(hint).not.toBeVisible();
    fireEvent.click(screen.getByTestId('gg-sub-toggle'));
    expect(hint).toBeVisible();
  });

  it('NEGATIVE: no fold context → the legend is not in the DOM text (head hover only); per-card mode → no head title', () => {
    const a = mount(b());
    expect(screen.queryByTestId('gg-all-trail-hint')).toBeNull();
    expect(a.container.textContent).not.toContain('served trail legend');
    expect(catHead(a.container).getAttribute('title')).toBe('served trail legend');
    a.unmount();
    const c = mount(block([card('AAA', 'kiss_fly', 1)], null));
    expect(catHead(c.container).hasAttribute('title')).toBe(false);
  });
});

/* 13 — the F9 matchers (copied: the file must not depend on another test file) on the new source. */
const strip = (src: string) => src.replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/[^\n]*$/gm, '');
const jsxText = (body: string) => [...body.matchAll(/(?<![=>])>(?!=)([^<>{}\n]+)</g)].map((m) => m[1].trim()).filter(Boolean);
const literals = (body: string) => [...body.matchAll(/'([^'\n]*)'|"([^"\n]*)"|`([^`]*)`/g)]
  .map((m) => (m[1] ?? m[2] ?? m[3]).replace(/\$\{[^}]*\}/g, ' '));
const SERVED_WORDS = ['Ticker', 'Tape', 'Category', 'Price', 'Trigger / stop', 'To trigger', 'To 9 EMA', 'Volume', 'Float',
  'Short interest', '\u{1F3AF} A+', '\u{1F9E0} potential', 'forming — close to a setup', 'a rule failed / stopped', "GG's",
  'triggered', 'stopped', 'broke'];
const GLYPHS = /[→·()[\]]|→|·/;
const wordHits = (body: string) => [...jsxText(body), ...literals(body)].flatMap((s) => SERVED_WORDS
  .filter((w) => (/^\w+$/.test(w) ? new RegExp(`\\b${w}\\b`).test(s) : s.includes(w))).map((w) => `${w} in "${s}"`));
const glyphHits = (body: string) => [...jsxText(body), ...literals(body)].filter((s) => GLYPHS.test(s));

describe('13 — source: no JSX text, no typed word, no arrow / dot / bracket literal, no toFixed', () => {
  it('GgAllTable.tsx passes', async () => {
    const src = strip(await readSource('src/components/GgAllTable.tsx'));
    expect(jsxText(src)).toEqual([]);
    expect(wordHits(src)).toEqual([]);
    expect(glyphHits(src)).toEqual([]);
    expect(src).not.toMatch(/toFixed|toLocale|Intl\./);
    // the names mode reads the served block, prints served seps / texts, and keeps the per-card fallback
    expect(src).toContain('block.names');
    expect(src).toContain('{s.sep}');
    expect(src).toContain('{step.text}');
  });

  it('NEGATIVE: the matchers flag typed JSX text, a typed arrow / dot / bracket, a typed state word and toFixed', () => {
    expect(jsxText('\n  return <span>stopped</span>;\n')).toEqual(['stopped']);
    expect(glyphHits("const sep = ' → ';")).not.toEqual([]);
    expect(glyphHits("const d = ' · ';")).not.toEqual([]);
    expect(glyphHits('const w = `(${m})`;')).not.toEqual([]);
    expect(wordHits("const w = 'triggered';")).not.toEqual([]);
    expect(wordHits("const c = 'gg-all-step is-lead';")).toEqual([]);
    expect('const t = x.toFixed(2);').toMatch(/toFixed|toLocale|Intl\./);
  });
});
