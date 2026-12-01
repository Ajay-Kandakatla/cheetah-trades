/* 🌆 👀 Watch — end-of-session seats on the real board (2026-11-30, spec onwatch §3.5 / §4 WP-C).
 * Ajay 2026-11-30: "Don't add it as a separate tab but bake them in to watch list.. Its just a criteraia..". The real board,
 * fetch stubbed (the newpot_2026_11_30 harness). A 🌆 seat is an ordinary row of the served 🤖 section (`auto.why "eod"`):
 * its served `reason_text` is the FIRST 🏷 chip (hover = the served `auto.title`), the served ⓘ line sits inside the fold
 * only, the served fault line outside it on `unreadable` only; the live POST orders 👤/🤖 → ✅ → 🌆 → ⛔🩳🔒 [C9]; ⬆ takes
 * the ➕ add path and × the plain DELETE. Every word in these fixtures is a stand-in for a served one. NEGATIVES: no
 * `ggw-section-eod`, no new header / tab / strip; the chip never on a 🤖 potential / ✅ / ⛔🩳🔒 / his row, even one
 * carrying a `reason_text`; blank / junk reason → no chip (and an otherwise empty 🏷 row stays null); no ⓘ line on the
 * landing; no b-word / admin email. */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gajjala_watch_board_2026_11_15.json';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { API } from '../lib/apiBase';
import { GGW_LIVE_PATH, GGW_PATH, ggwSymbolPath } from '../lib/gajjalaWatch';
import { GGW_MOVE_TOP_ADD_TITLE } from '../lib/ggwMoveTop';
import tagsSrc from './GajjalaWatchTags.tsx?raw';
import boardSrc from './GajjalaWatchBoard.tsx?raw';

vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;

function memStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), key: (i: number) => Array.from(m.keys())[i] ?? null,
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
  } as Storage;
}
const AUTO = (why: string, sym: string, o: Record<string, unknown> = {}) => ({
  tag: why === 'rules' ? '✅' : '🤖', text: `served-auto-${why}-${sym}`, why, added_text: 'served-added-words',
  remove_title: `served-remove-title-${why}-${sym}`, ...o,
});
const EOD = (sym: string, o: Record<string, unknown> = {}) =>
  AUTO('eod', sym, { reason_text: `🌆 served-reason-${sym}`, title: `served-eod-title-${sym}`, ...o });
const ORG = (group: string, sym: string) => ({
  group, when: { bucket: 'intraday', text: `served-when-${sym}`, title: null }, setup: null, ran: null, past_winner: null,
});
function rowOf(sym: string, group: string, o: Record<string, unknown> = {}): any {
  const base = clone(RAW.rows[2]);
  base.symbol = sym;
  if (typeof base.text === 'string') base.text = base.text.split('XYZQ').join(sym);
  delete base.float;
  return { ...base, auto: null, aplus: null, added_at: null, tags: null, broker_text: null, org: ORG(group, sym), ...o };
}
const SEC = (key: string, n: number, syms: string[], o: Record<string, unknown> = {}) => ({
  key, title: `served-title-${key}`, text: `served-head-${key} · ${n}`, hint: `served-hint-${key}`, n, symbols: syms, ...o,
});
const EOD_RULE = 'served-eod-rule-line';
const EOD_FAULT = 'served-eod-fault-line';
/** served order: 👤 H1 H2 · 🤖 AU1 E1 E2 (the 🌆 seats INSIDE 🤖) · ✅ R1 · ⛔🩳🔒 S1 */
function board(o: { rows?: any[]; eod?: unknown; info?: Record<string, unknown>; sections?: boolean; refresh?: number } = {}): any {
  const b = clone(RAW);
  b.rows = o.rows ?? [
    rowOf('H1', 'yours'), rowOf('H2', 'yours'),
    rowOf('AU1', 'auto', { auto: AUTO('potential', 'AU1', { reason_text: 'served-not-mine', title: 'served-not-mine' }) }),
    rowOf('E1', 'auto', { auto: EOD('E1') }), rowOf('E2', 'auto', { auto: EOD('E2') }),
    rowOf('R1', 'rules', { auto: AUTO('rules', 'R1', { reason_text: 'served-not-mine' }) }),
    rowOf('S1', 'sissr', { auto: AUTO('sissr', 'S1', { reason_text: 'served-not-mine' }) }),
  ];
  b.symbols = ['H1', 'H2'];
  b.refresh_sec = o.refresh ?? 0;
  b.next_window_sec = null;
  delete b.pending_poll_sec;
  delete b.pending_wait_max_sec;
  b.auto = { state: 'ok', n: 1, symbols: ['AU1'], title: 'served-auto-head', hint: 'served-auto-hint', removed: [] };
  if (o.sections !== false) {
    b.sections = [SEC('yours', 2, ['H1', 'H2']), SEC('auto', 3, ['AU1', 'E1', 'E2']),
      SEC('rules', 1, ['R1'], { folded_default: true }), SEC('sissr', 1, ['S1'], { folded_default: true })];
  }
  b.info = { ...b.info, eod_text: EOD_RULE, ...(o.info ?? {}) };
  if (o.eod !== undefined) b.eod = o.eod; else b.eod = { state: 'ok', n: 2 };
  return b;
}
const res = (body: unknown, ok = true, status = 200) => ({ ok, status, json: async () => body }) as unknown as Response;

type Call = { url: string; method: string; body: string | null };
let serve: () => any = () => board();
let calls: Call[] = [];
let phoneNow = false;
const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });

async function mount() {
  vi.stubGlobal('matchMedia', (qq: string) => ({ matches: phoneNow, media: qq, addEventListener: () => {}, removeEventListener: () => {} }));
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL, init?: RequestInit) => {
    const url = String(u);
    const method = (init?.method || 'GET').toUpperCase();
    calls.push({ url, method, body: typeof init?.body === 'string' ? init.body : null });
    if (method === 'POST' && url.endsWith(GGW_LIVE_PATH)) return res({ state: 'ok', stream: { on: true, state: 'live' }, symbols: [] });
    if (method === 'POST' || method === 'DELETE') {
      if (url.includes(`${GGW_PATH}/symbols/`)) return res({ state: 'absent', symbols: ['H1', 'H2'], symbol: null, text: null });
      return res({ items: {}, rows: {} });
    }
    if (url.includes(GGW_PATH)) return res(serve());
    return res({}, false, 404);
  }));
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><GajjalaWatchBoard /></MemoryRouter>);
  for (let i = 0; i < 5; i += 1) await flush();
  return r.container;
}
const q = (c: ParentNode, id: string) => c.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;
const tile = (c: ParentNode, s: string) => q(c, `ggw-tile-${s}`);
const leafWith = (c: ParentNode, text: string) =>
  Array.from(c.querySelectorAll('*')).filter((e) => e.children.length === 0 && (e.textContent ?? '').includes(text));
const livePosts = () => calls.filter((x) => x.method === 'POST' && x.url.endsWith(GGW_LIVE_PATH));

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(Date.parse('2026-12-01T09:05:00.000Z'));
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('EventSource', function EventSource() {} as unknown as typeof EventSource);
  serve = () => board();
  phoneNow = false;
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('🌆 the chip', { timeout: 20000 }, () => {
  it('prints the served reason_text verbatim as the FIRST 🏷 chip, hover = the served auto.title', async () => {
    const c = await mount();
    for (const s of ['E1', 'E2']) {
      const chip = q(c, `ggw-eod-${s}`)!;
      expect(chip, s).not.toBeNull();
      expect(chip.textContent).toBe(`🌆 served-reason-${s}`);
      expect(chip.getAttribute('title')).toBe(`served-eod-title-${s}`);
      expect(chip.classList.contains('cm-badge')).toBe(true);
      expect(q(c, `ggw-tags-${s}`)!.firstElementChild).toBe(chip);
      expect(tile(c, s)!.contains(chip)).toBe(true);
    }
  });
  it('a served null title → no title attribute; the chip still prints', async () => {
    serve = () => board({ rows: [rowOf('H1', 'yours'), rowOf('E1', 'auto', { auto: EOD('E1', { title: null }) })] });
    const c = await mount();
    expect(q(c, 'ggw-eod-E1')!.hasAttribute('title')).toBe(false);
    expect(q(c, 'ggw-eod-E1')!.textContent).toBe('🌆 served-reason-E1');
  });
  it('NEGATIVE: a 🤖 potential / ✅ / ⛔🩳🔒 / his row never prints it — even one served a reason_text', async () => {
    serve = () => {
      const b = board();
      b.rows[0].auto = null;
      (b.rows[0] as any).reason_text = 'served-not-mine';
      return b;
    };
    phoneNow = false;
    const c = await mount();
    for (const s of ['H1', 'H2', 'AU1', 'R1', 'S1']) expect(q(c, `ggw-eod-${s}`), s).toBeNull();
    expect(c.querySelectorAll('.ggw-eod')).toHaveLength(2);
    expect(leafWith(c, 'served-not-mine').filter((e) => e.closest('.ggw-tags'))).toHaveLength(0);
  });
  it('NEGATIVE: blank / junk reason_text → no chip; an otherwise empty 🏷 row stays null (positive control: served → row)', async () => {
    for (const junk of ['', '   ', 3, null, ['x'], { t: 'x' }]) {
      serve = () => board({ rows: [rowOf('H1', 'yours'), rowOf('E1', 'auto', { auto: EOD('E1', { reason_text: junk }) })] });
      const c = await mount();
      expect(tile(c, 'E1'), JSON.stringify(junk)).not.toBeNull();
      expect(q(c, 'ggw-eod-E1'), JSON.stringify(junk)).toBeNull();
      expect(q(c, 'ggw-tags-E1'), JSON.stringify(junk)).toBeNull();
      cleanup();
    }
    serve = () => board({ rows: [rowOf('H1', 'yours'), rowOf('E1', 'auto', { auto: EOD('E1') })] });
    const c = await mount();
    expect(q(c, 'ggw-tags-E1')).not.toBeNull();
    expect(q(c, 'ggw-tags-H1')).toBeNull();
  });
});

describe('🌆 baked into 🤖 — no section, no tab, no strip', { timeout: 20000 }, () => {
  it('(phone) the 🌆 tiles sit in the served 🤖 section, between its header and the next one; their when-line is the served org.when', async () => {
    phoneNow = true;
    const c = await mount();
    const grid = c.querySelector('.ggw-grid')!;
    const order = Array.from(grid.children).map((e) => e.getAttribute('data-testid') ?? '');
    const at = (id: string) => order.indexOf(id);
    expect(at('ggw-section-auto')).toBeGreaterThanOrEqual(0);
    for (const s of ['E1', 'E2']) {
      expect(at(`ggw-tile-${s}`)).toBeGreaterThan(at('ggw-section-auto'));
      expect(at(`ggw-tile-${s}`)).toBeLessThan(at('ggw-section-rules'));
      expect(q(c, `ggw-when-${s}`)!.textContent).toContain(`served-when-${s}`);
    }
  });
  it('NEGATIVE (phone): no ggw-section-eod, exactly the served headers, nothing eod-keyed but the chip / ⓘ line', async () => {
    phoneNow = true;
    const c = await mount();
    expect(q(c, 'ggw-section-eod')).toBeNull();
    expect(q(c, 'ggw-section-btn-eod')).toBeNull();
    expect(Array.from(c.querySelectorAll('h3.ggw-section')).map((e) => e.getAttribute('data-testid')))
      .toEqual(['ggw-section-yours', 'ggw-section-auto', 'ggw-section-rules', 'ggw-section-sissr']);
    const eodIds = Array.from(c.querySelectorAll('[data-testid]')).map((e) => e.getAttribute('data-testid')!)
      .filter((t) => /eod/i.test(t)).sort();
    expect(eodIds).toEqual(['ggw-eod-E1', 'ggw-eod-E2', 'ggw-info-eod']);
    expect(c.querySelectorAll('[role="tab"]')).toHaveLength(0);
    expect(q(c, 'ggw-board')!.firstElementChild!.getAttribute('data-testid') ?? '').not.toMatch(/eod/);
  });
  it('NEGATIVE (desktop): the pager carries exactly the served group labels — 🌆 chips under 🤖, no eod group', async () => {
    const c = await mount();
    const groups = Array.from(c.querySelectorAll('.ggw-pager-group')).map((e) => e.getAttribute('data-testid'));
    expect(groups).toEqual(['ggw-pager-group-yours', 'ggw-pager-group-auto', 'ggw-pager-group-rules', 'ggw-pager-group-sissr']);
    const eodIds = Array.from(c.querySelectorAll('[data-testid]')).map((e) => e.getAttribute('data-testid')!)
      .filter((t) => /eod/i.test(t)).sort();
    expect(eodIds).toEqual(['ggw-eod-E1', 'ggw-eod-E2', 'ggw-info-eod']);
  });
  it('NEGATIVE: the head (`eod`) draws nothing on state ok — no count, no strip', async () => {
    const c = await mount();
    expect(leafWith(c, 'served-eod-fault')).toHaveLength(0);
    expect(q(c, 'ggw-eod-unreadable')).toBeNull();
  });
});

describe('🌆 ⓘ line and fault line', { timeout: 20000 }, () => {
  it('the ⓘ line prints the served eod_text ONLY inside the fold — once, never on the landing', async () => {
    const c = await mount();
    const line = q(c, 'ggw-info-eod')!;
    expect(line.textContent).toBe(EOD_RULE);
    expect(line.closest('details.ggw-info')).not.toBeNull();
    const all = leafWith(c, EOD_RULE);
    expect(all).toHaveLength(1);
    expect(all[0]).toBe(line);
  });
  it('the fold opens for the eod_text alone (flat board, every other ⓘ text absent)', async () => {
    serve = () => {
      const b = board({ sections: false });
      b.info = { eod_text: EOD_RULE };
      b.legend = [];
      return b;
    };
    const c = await mount();
    expect(q(c, 'ggw-info-eod')!.closest('details.ggw-info')).not.toBeNull();
  });
  it('NEGATIVE: eod_text absent / null / blank → no ⓘ line', async () => {
    for (const v of [undefined, null, '  ']) {
      serve = () => {
        const b = board();
        if (v === undefined) delete b.info.eod_text; else b.info.eod_text = v;
        return b;
      };
      const c = await mount();
      expect(q(c, 'ggw-info-eod'), String(v)).toBeNull();
      cleanup();
    }
  });
  it('the fault line: served text verbatim OUTSIDE ⓘ on state "unreadable" only; the rest of the board stays', async () => {
    serve = () => board({ eod: { state: 'unreadable', n: 0, text: EOD_FAULT } });
    const c = await mount();
    const w = q(c, 'ggw-eod-unreadable')!;
    expect(w.textContent).toBe(EOD_FAULT);
    expect(w.closest('details')).toBeNull();
    expect(leafWith(c, EOD_FAULT)).toHaveLength(1);
    for (const s of ['H1', 'AU1', 'R1']) expect(tile(c, s), s).not.toBeNull();
  });
  it('NEGATIVE: state ok / off with a text, junk head, absent head → no fault line', async () => {
    for (const eod of [{ state: 'ok', n: 1, text: EOD_FAULT }, { state: 'off', n: null, text: EOD_FAULT }, 'junk', null]) {
      serve = () => board({ eod });
      const c = await mount();
      expect(q(c, 'ggw-eod-unreadable'), JSON.stringify(eod)).toBeNull();
      cleanup();
    }
    serve = () => { const b = board(); delete b.eod; return b; };
    const c = await mount();
    expect(q(c, 'ggw-eod-unreadable')).toBeNull();
  });
});

describe('🌆 live order, ⬆ and ×', { timeout: 20000 }, () => {
  it('the live POST: 👤/🤖 → ✅ → 🌆 → ⛔🩳🔒 [C9]', async () => {
    serve = () => board({ refresh: 60 });
    await mount();
    const last = livePosts().pop()!;
    expect(JSON.parse(last.body!).symbols).toEqual(['H1', 'H2', 'AU1', 'R1', 'E1', 'E2', 'S1']);
  });
  it('NEGATIVE: no 🌆 row → the 11-25 order (rest → ✅ → ⛔🩳🔒)', async () => {
    serve = () => { const b = board({ refresh: 60 }); b.rows = b.rows.filter((r: any) => r.auto?.why !== 'eod'); return b; };
    await mount();
    expect(JSON.parse(livePosts().pop()!.body!).symbols).toEqual(['H1', 'H2', 'AU1', 'R1', 'S1']);
  });
  it('⬆ on a 🌆 row takes the ➕ add path (add title, ONE POST to the symbol route, never /top)', async () => {
    const c = await mount();
    const up = q(c, 'ggw-movetop-E2') as HTMLButtonElement;
    expect(up).not.toBeNull();
    expect(up.title).toBe(GGW_MOVE_TOP_ADD_TITLE);
    calls.length = 0;
    fireEvent.click(up);
    for (let i = 0; i < 4; i += 1) await flush();
    const writes = calls.filter((x) => x.method === 'POST' && x.url.includes(`${GGW_PATH}/symbols/`));
    expect(writes.map((x) => x.url)).toEqual([`${API}${ggwSymbolPath('E2')}`]);
  });
  it('× sends the plain DELETE of the symbol route (no query, no body); its title is the served remove_title', async () => {
    const c = await mount();
    const x = tile(c, 'E1')!.querySelector('.ggw-remove') as HTMLButtonElement;
    expect(x.title).toBe('served-remove-title-eod-E1');
    calls.length = 0;
    fireEvent.click(x);
    for (let i = 0; i < 4; i += 1) await flush();
    const del = calls.filter((y) => y.method === 'DELETE');
    expect(del).toHaveLength(1);
    expect(del[0].url).toBe(`${API}${ggwSymbolPath('E1')}`);
    expect(del[0].body).toBeNull();
  });
});

describe('📱 430 px — one 🏷 line with 🌆 first (jsdom has no layout: DOM + the stylesheet the board imports)', { timeout: 20000 }, () => {
  async function css(): Promise<string> {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    return fs.readFileSync(`${root}/src/styles/gajjalaWatch.css`, 'utf8');
  }
  const rule = (src: string, sel: string): string | null => {
    const esc = sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const m = src.match(new RegExp(`(^|\\n)${esc}\\s*\\{([^}]*)\\}`));
    return m ? m[2] : null;
  };
  it('the phone tile\'s ⋯ drawer holds ONE .ggw-tags row whose first chip is 🌆; the row is one nowrap line', async () => {
    phoneNow = true;
    const c = await mount();
    const t = tile(c, 'E1')!;
    expect(t.classList.contains('ggw-tile--compact')).toBe(true);
    const rows = t.querySelectorAll('.ggw-tags');
    expect(rows).toHaveLength(1);
    expect(rows[0].closest('.ggw-drawer')).not.toBeNull();
    expect(rows[0].firstElementChild!.getAttribute('data-testid')).toBe('ggw-eod-E1');
    expect(rows[0].firstElementChild!.classList.contains('cm-badge')).toBe(true);
    /* jsdom renders no 🚀 / 🩳 chip here, so pin the source order too: the 🌆 span comes before every other chip */
    const body = tagsSrc.slice(tagsSrc.indexOf('<div className="ggw-tags"'));
    expect(body.indexOf('ggw-eod-')).toBeGreaterThan(0);
    for (const later of ['<GrowthChip', '<ShortInterestChip', 'brokerChip}', 'floatChip}', '<ExplosiveChip', '<GgStages'])
      expect(body.indexOf('ggw-eod-'), later).toBeLessThan(body.indexOf(later));
    const src = await css();
    expect(rule(src, '.ggw-tile--compact .ggw-drawer .ggw-tags')).toMatch(/flex-wrap:\s*nowrap/);
    expect(src).toMatch(/\.ggw-tile--compact \.ggw-drawer \.ggw-tags \.cm-badge,[\s\S]*?\{[^}]*white-space:\s*nowrap/);
    expect(t.getAttribute('style') ?? '').not.toMatch(/width/);
  });
});

describe('🌆 words', { timeout: 20000 }, () => {
  it('NEGATIVE: no b-word / admin email in what a 🌆 tile renders, nor in the 🌆 source lines', async () => {
    const c = await mount();
    for (const s of ['E1', 'E2']) {
      const t = tile(c, s)!;
      const words = [t.textContent ?? '', ...Array.from(t.querySelectorAll('[title]')).map((e) => e.getAttribute('title') ?? '')].join(' ');
      expect(words).not.toMatch(/[Bb]ounce/);
      expect(words).not.toContain('@gmail');
    }
    const mine = [...tagsSrc.split('\n'), ...boardSrc.split('\n')].filter((l) => /🌆|eod/i.test(l)).join('\n');
    expect(mine.length).toBeGreaterThan(0);
    expect(mine).not.toMatch(/[Bb]ounce/);
    expect(mine).not.toMatch(/@\w+\.\w+/);
  });
});
