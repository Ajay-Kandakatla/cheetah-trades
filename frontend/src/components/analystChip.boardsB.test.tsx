import { act, cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import hand from './__fixtures__/gajjala_board_2026_10_13.json';
import golden from './__fixtures__/gajjala_potential_golden_2026_10_15.json';
import { VOYA } from '../lib/__fixtures__/cardLadder.tiles';

/* 🔭 The analyst chip on the 🚩 cards, the 📋 All strategies table and the 🥇 Luk cards (2026-12-27, analyst-targets spec
 * §3.9 / WP-6). Ajay: "all the other tabs add the actual analyst rating."
 *
 * The REAL boards, the REAL chip and the REAL PatternChart; the hook is mocked except in the request-count cases, which run
 * the real one. Three names: `ok`, `unverified` (its `?` visible) and `scale_unverified`; plus an unknown name (`no_data`).
 * NEGATIVES: a null read leaves the DOM as if the chip were not there; the chip never moves a card or a row, never prints
 * twice on a card, never nests a link; no file reads the badge itself, so no sort, gate or alert can use it. */

const h = vi.hoisted(() => ({ real: false, map: {} as Record<string, any> }));
vi.mock('../hooks/useAnalystTargets', async (orig) => {
  const real = await orig<typeof import('../hooks/useAnalystTargets')>();
  return {
    ...real,
    useAnalystTargets: (s: string) => (h.real ? real.useAnalystTargets(s)
      : { read: h.map[s.toUpperCase()] ?? null, loaded: true, failed: false }),
  };
});
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span data-testid="m-growth" /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span data-testid="m-short" /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span data-testid="m-explosive" /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span data-testid="m-enterable" /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));

import GajjalaBoard from './GajjalaBoard';
import LukBoard from './LukBoard';
import { GgAllTable } from './GgAllTable';
import { _resetAnalystTargetsCache } from '../hooks/useAnalystTargets';
import { _resetGgLiteCache } from './GgEntryTape';

const AS_OF = { price: '2026-12-24', copy: '2026-12-25', single_firm_action: '2026-10-05', rating: '2026-12-01' };
const T = 'Price: 12-24 close. Our copy: 12-25. Latest single-firm action: 10-05.';
const badge = (state: string, tone: string, text: string, compact: string) =>
  ({ state, tone, text, compact, title: T, band: null, discount_pct: null, as_of: AS_OF });
const OK = badge('ok', 'muted', '🔭 Analyst: Bullish · PT $16.68 · 69.3% below', '🔭 Analyst: Bullish · 69.3% below');
const UNV = badge('unverified', 'warn', '🔭 Analyst: Very Bullish · PT $16.68 · 59.96% below · ⚠ split unverified', '🔭 Analyst: Very Bullish · 59.96% below? ⚠');
const SCALE = badge('scale_unverified', 'warn', '🔭 Analyst: Bullish · PT $220.45 · price scale unverified', '🔭 Analyst: Bullish · scale ? ⚠');
const NONE = badge('no_data', 'muted', '🔭 Analyst: no data on file', '🔭 Analyst: no data on file');
const FOUR = [OK, UNV, SCALE, NONE];
const feed = (syms: string[]) => { h.map = Object.fromEntries(syms.map((s, i) => [s, FOUR[i % 4]])); };

const HAND: Record<string, any> = (hand as any).boards;
const GOLD: Record<string, any> = (golden as any).boards;
const clone = <X,>(x: X): X => JSON.parse(JSON.stringify(x));
function memStorage(seed: Record<string, string>) {
  const m = new Map(Object.entries(seed));
  return {
    getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: () => null, length: 0,
  };
}
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/${rel}`, 'utf8');
}

const LUK_TILE = (symbol: string, extra: Record<string, unknown> = {}) => ({
  symbol, href: `/sepa/${symbol}`, setup: 'pullback_reversal', state: 'forming', state_label: 'served state', criteria: [],
  chips: {}, bars: VOYA.bars, curves: [], lines: [], markers: [], live_level: null, read_at_text: 'read 10:06 ET', ...extra,
});
const LUK_TILES = [LUK_TILE('LLL'), LUK_TILE('SSS', { side: 'short', side_text: 'served side', setup: 'pullback_short' }),
  LUK_TILE('NOB', { bars: [], bars5: [] }), LUK_TILE('UNK')];
const LUK_BOARD = { tab: 'luk', sub: 'pullback_reversal', title: 'served title', honesty: 'served', subs: [],
  session: { badge: 'served', refresh_sec: 0 }, tiles: LUK_TILES };

const HEADS = [{ key: 'rank', label: '#' }, { key: 'symbol', label: 'Ticker' }, { key: 'category', label: 'Category' }];
const TABLE_SYMS = ['AAA', 'BBB', 'CCC', 'DDD'];
const TABLE: any = { title: 't', heads: HEADS, order_text: 'served order', watch: null, honesty: 'served',
  rows: TABLE_SYMS.map((symbol, i) => ({ rank: i + 1, tier: 1, symbol, setup: 'bull_flag', category_text: `c ${symbol}`,
    href: `/sepa/${symbol}`, sf_text: 'served-sf', in_watch: true })) };

let mapGets: string[] = [];
let ggBoard: any;
beforeEach(() => {
  h.real = false; h.map = {}; mapGets = []; ggBoard = HAND.bull_flag;
  _resetAnalystTargetsCache(); _resetGgLiteCache();
  vi.stubGlobal('localStorage', memStorage({ 'gg-card-watch': '0' }));
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const u = new URL(String(url), 'http://x');
    const ok = (body: any) => ({ ok: true, status: 200, json: async () => clone(body) });
    if (u.pathname.endsWith('/chart-maps/analyst-targets/map')) {
      mapGets.push(u.searchParams.get('symbols') || '');
      return ok({ items: h.map });
    }
    if (u.pathname.endsWith('/scan')) return ok({ state: 'closed', latest_at: null, text: 'served' });
    if (u.pathname.endsWith('/chart-maps/gajjala')) return ok({ ...ggBoard, session: { ...(ggBoard.session || {}), refresh_sec: 0 } });
    if (u.pathname.endsWith('/chart-maps/luk')) return ok(LUK_BOARD);
    return ok({});
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

async function gajjala(sub = 'bull_flag', board = HAND.bull_flag) {
  ggBoard = board;
  const r = render(<MemoryRouter initialEntries={[`/chart-maps?tab=gajjala&sub=${sub}`]}><GajjalaBoard variant="gajjala" /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-card')).not.toBeNull());
  return (r.container.querySelector('.cm-grid') ?? r.container) as HTMLElement;
}
async function luk() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=luk']}><LukBoard /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('[data-testid="luk-grid"]')).not.toBeNull());
  return r.container.querySelector('[data-testid="luk-grid"]') as HTMLElement;
}
async function table() {
  return render(<MemoryRouter><GgAllTable block={TABLE} search="" back="/" /></MemoryRouter>).container;
}

const chipsIn = (el: Element) => [...el.querySelectorAll('[data-testid="at-chip"]')] as HTMLElement[];
const ids = (el: Element, prefix: string) => [...el.querySelectorAll(`[data-testid^="${prefix}"]`)].map((x) => x.getAttribute('data-testid'));
/** The DOM with every analyst chip and its own leading space taken out. */
function stripped(root: HTMLElement): string {
  for (const c of chipsIn(root)) {
    const el = c.closest('.at-chip-link') ?? c;
    expect(el.previousSibling?.textContent).toBe(' ');
    el.previousSibling!.remove();
    el.remove();
  }
  return root.innerHTML;
}

const SURFACES = [
  { name: '🚩 cards', draw: () => gajjala(), syms: HAND.bull_flag.tiles.map((t: any) => t.symbol) as string[], card: 'gg-tile-', link: true, compact: false },
  { name: '🧠 cards, a 🎾 read among them', draw: () => gajjala('potential', GOLD.potential), syms: GOLD.potential.tiles.map((t: any) => t.symbol) as string[], card: 'gg-tile-', link: true, compact: false },
  { name: '📋 All strategies', draw: table, syms: TABLE_SYMS, card: 'gg-all-row-', link: true, compact: true },
  { name: '🥇 Luk cards', draw: luk, syms: LUK_TILES.map((t) => t.symbol), card: 'luk-tile-', link: false, compact: false },
];

describe.each(SURFACES)('🔭 $name', ({ draw, syms, card, link, compact }) => {
  const cardOf = (root: Element, s: string) => [...root.querySelectorAll(`[data-testid^="${card}"]`)]
    .find((x) => x.getAttribute('data-testid') === `${card}${s}` || x.getAttribute('data-testid')!.startsWith(`${card}${s}-`))!;

  it('one chip per name, known / split-unverified / scale-unverified / unknown alike, with the served words', async () => {
    feed(syms);
    const root = await draw();
    syms.forEach((s, i) => {
      const chips = chipsIn(cardOf(root, s));
      const want = FOUR[i % 4];
      expect(chips.map((c) => c.textContent), s).toEqual([compact ? want.compact : want.text]);
      expect(chips[0].getAttribute('data-at-state')).toBe(want.state);
    });
    expect(chipsIn(root)).toHaveLength(syms.length);
    if (compact) expect(chipsIn(root)[1].textContent).toContain('?');
    expect(chipsIn(root)[3].textContent).toBe('🔭 Analyst: no data on file');
  });

  it('NEGATIVE: the order and everything else on the board are identical with the chip on and off', async () => {
    const off = await draw();
    expect(chipsIn(off)).toHaveLength(0);
    const offHtml = off.innerHTML;
    const offIds = ids(off, card);
    cleanup();
    feed(syms);
    const on = await draw();
    expect(ids(on, card)).toEqual(offIds);
    expect(stripped(on)).toBe(offHtml);
  });

  it(link ? 'the chip opens the Analysis tab; NEGATIVE: no link inside a link' : 'NEGATIVE: the chip is no link here', async () => {
    feed(syms);
    const root = await draw();
    expect(root.querySelector('a a')).toBeNull();
    for (const c of chipsIn(root)) {
      const a = c.closest('a');
      if (link) expect(a!.getAttribute('href')).toMatch(/^\/sepa\/[A-Z]+\?tab=analysis/);
      else expect(a).toBeNull();
    }
  });

  it('ONE request for the whole board, every name in it once', async () => {
    h.real = true;
    feed(syms);
    const root = await draw();
    await waitFor(() => expect(chipsIn(root)).toHaveLength(syms.length));
    await act(async () => { await new Promise((r) => setTimeout(r, 150)); });
    expect(mapGets).toHaveLength(1);
    expect(mapGets[0].split(',').sort()).toEqual([...syms].sort());
  });
});

describe('🔭 placement', () => {
  it('a 🎾 card carries it although its 🩳 chip is skipped', async () => {
    feed(['FCHL']);
    const root = await gajjala('reversal_squeeze', HAND.reversal_squeeze);
    expect(root.querySelector('[data-testid="gg-chips-FCHL"] [data-testid="m-short"]')).toBeNull();
    expect(chipsIn(root.querySelector('[data-testid="gg-chips-FCHL"]')!)).toHaveLength(1);
  });
  it('the Watch layout card prints it once too', async () => {
    vi.stubGlobal('localStorage', memStorage({ 'gg-card-watch': '1' }));
    const syms = HAND.bull_flag.tiles.map((t: any) => t.symbol) as string[];
    feed(syms);
    const root = await gajjala();
    for (const s of syms) expect(chipsIn(root.querySelector(`[data-testid="gg-tile-${s}"]`)!), s).toHaveLength(1);
  });
  it('📋 it sits right after the 🎓 tag and adds no column', async () => {
    feed(TABLE_SYMS);
    const root = await table();
    const sf = root.querySelector('[data-testid="gg-sf-all-AAA-bull_flag"]')!;
    expect(sf.nextElementSibling!.classList.contains('at-chip-link')).toBe(true);
    expect(root.querySelector('[data-testid="gg-all-row-AAA-bull_flag"]')!.children).toHaveLength(HEADS.length);
  });
  it('🥇 a short card carries 🩳 and 🔭 only', async () => {
    feed(['SSS']);
    const root = await luk();
    const row = root.querySelector('[data-testid="luk-house-chips-SSS"]')!;
    expect([...row.children].map((c) => c.getAttribute('data-testid'))).toEqual(['m-short', 'at-chip']);
  });
});

describe('🔭 context only', () => {
  it('NEGATIVE: no board reads the badge — the files mount the chip and nothing else, so no sort, gate or alert can use it', async () => {
    for (const [f, n] of [['GajjalaBoard', 1], ['GgAllTable', 1], ['LukBoard', 2]] as const) {
      const src = await readSource(`src/components/${f}.tsx`);
      expect(src.match(/<AnalystTargetChip /g), f).toHaveLength(n);
      expect(src, f).not.toMatch(/useAnalystTargets|lib\/analystTargets|analyst-targets\/map/);
    }
  });
  it('430 px: the chip wraps on the cards, in the 📋 ticker cell and in the 🥇 chip row', async () => {
    const chip = await readSource('src/styles/analystTargetChip.css');
    expect(chip).toMatch(/\.at-chip, \.cm-badge\.at-chip \{[^}]*white-space:\s*normal/);
    const gg = await readSource('src/styles/gajjala.css');
    expect(gg).toMatch(/\.gg-all-table td\.gg-all-sym \.cm-badge \{[^}]*white-space:\s*normal[^}]*max-width:\s*9rem/);
    expect(await readSource('src/styles/luk.css')).toMatch(/\.luk-house-chips \{[^}]*flex-wrap:\s*wrap/);
  });
});
