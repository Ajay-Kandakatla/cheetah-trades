import '../test/ggCardWatchOff';
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import onOpen from './__fixtures__/gajjala_on_open_golden_2026_10_15.json';
import fx from './__fixtures__/stockfessor_board_synthetic_2026_12_13.json';
import type { CurrentUser } from '../hooks/useUser';
import { GG_STOCKFESSOR_SUB } from '../lib/gajjala';
import { resetGgFold } from '../lib/ggFold';

/* 🎓 2026-12-14 — live defect, verified in Ajay's Chrome at 03:33 ET (pounce …/chart-maps?tab=stockfessor, main 8d051283):
 * the 🎓 Stock Fessor tab is GajjalaBoard locked to the stockfessor sub and inherited ALL of the 🚩 tab's GG chrome. 🎓 is
 * outside GG (its own nightly whole-market list, shadow, rings nothing); STANDING landing declutter.
 *
 * Pinned, per GG-only block: ABSENT on 🎓 (lockSub = stockfessor) AND still PRESENT on the 🚩 gajjala tab (the negative) —
 * (a) GG's quiet-day strip line, (b) the 📌 algo888 lines, (c) the GG pass chip (badge · label · as of), (d) the 🚫 Fidelity
 * editor, (e) 🌫️ Day read, (f) 🧾 My trades vs GG (button, sentence, footer — the GG journal), (g) the GG 🔄 scan: no button,
 * NO on-open POST, no answer line, no scan note, (h) the 📲 / 🧠 / ⚡ push lines, (i) 💧, (j) the ⏳ first-15 line and the ⏰
 * clock strip, (k) the 🎯 A+ line, (l) GG's ℹ️ Rules. KEPT on 🎓: the served 🎓 title, the read-state line, the 🏁 track, the
 * 5m / 15m toggle, the 🎓 cards, the served note, the ⓘ header toggle, and the 📺 / 👀 display toggles (they act on the 🎓
 * cards). Every board is a CLONE of a golden; the GG words are sentinels shaped like the live lines. */

let userRet: CurrentUser | null = null;
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: userRet, loading: false }) }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./PatternChart', async (importOriginal) => {
  const m: any = await importOriginal();
  return { ...m, PatternChart: (props: any) => <div data-testid={`chart-${props.tile.symbol}`} /> };
});
vi.mock('./GgWatchButton', () => ({ GgWatchButton: () => <span /> }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: ({ section }: any) => <span data-testid={`rules-info-${section}`} /> }));
vi.mock('./GgTimeWindow', () => ({ GgTimeWindow: ({ enabled }: any) => (enabled ? <div data-testid="gg-time-window" /> : null) }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));
vi.mock('../hooks/useCardLive', () => ({ useCardLive: () => ({ answer: null, footer: null }) }));
vi.mock('../hooks/useGgLive', () => ({ useGgLive: () => ({ quotesEvt: null, passNudge: 0, laneNudge: 0 }) }));

import GajjalaBoard from './GajjalaBoard';

const OPEN: Record<string, any> = (onOpen as any).boards;
const F: any = fx;
const clone = (x: any) => JSON.parse(JSON.stringify(x));

const OWNER: CurrentUser = {
  email: 'owner@example.com', display_name: 'Owner', given_name: 'Owner', picture: null,
  is_default_user: false, is_admin: true,
};

/* sentinels shaped like the lines the live 🎓 page showed */
const W = {
  quiet: '2 runners ≥100% · 2 ≥80% · best GNLN +204.3% — not quiet (served quiet line)',
  trader: "📌 5 of algo888's posted names on this pass's list (served)",
  skip: '📌 not on the list: POLA (served)',
  badge: 'closed · last session',
  label: 'last session 2026-12-11',
  asOf: 'as of 20:01 ET',
  myText: '🧾 nothing logged today — GG journals every trade (served)',
  myFooter: 'words only · the app never trades (served)',
  scanAnswer: 'market closed — no scan on open; last pass 20:01 ET 2026-12-11',
  scanNote: 'served scan note',
  push: '📲 A+ push SHADOW (served)',
  pushPot: '🧠 potentials push SHADOW (served)',
  pushBreak: '⚡ break-push SHADOW (served)',
  volDried: '💧 171 rang · 87 triggered (served)',
  first15: '⏳ GG no-trade until 09:45 (served)',
  aplus: '🎯 No A+ · market closed (served)',
  note: 'served note — UNMEASURED … Not advice.',
};
const DAY_READ = {
  state: 'read', session: '2026-12-11', is_today: true, computed_at_et: '10:31 ET', grades_through_et: null,
  head: 'served day read head', counts: { on: 1, off: 0, read: 1, missing: 0, pending: 0 }, fold_text: 'served fold',
  chips: [], note: 'served day note', caption: 'served caption', read_date_text: 'served rule', tags: {},
};
const MY = {
  state: 'ok', date: '2026-12-11',
  my_day: { text: W.myText, next_text: null, quiet_text: null, footer: W.myFooter, data_text: 'served data' },
  trades: [], voided: [], aplus_today: [],
};

/** One served board carrying EVERY GG header line (the 🚩 owner shape); the same words ride the 🎓 board. */
function gg(): any {
  const b = clone(OPEN.bull_flag);
  b.session = { ...b.session, refresh_sec: 0, badge: W.badge, label: W.label, first15: true, first15_text: W.first15 };
  b.strip = { ...b.strip, text: W.quiet, trader_text: W.trader, trader_skip_text: W.skip };
  b.scan = { ...b.scan, state: 'open', as_of_text: W.asOf, note: W.scanNote, rescan_label: 'served scan now' };
  b.push = { mode: 'shadow', text: W.push };
  b.push_potential = { mode: 'shadow', text: W.pushPot };
  b.push_break = { mode: 'shadow', text: W.pushBreak };
  b.push_vol_dried = { mode: 'shadow', text: W.volDried };
  b.broker_flags = { ...b.broker_flags, text: 'served broker text', fault_text: null };
  b.day_read = clone(DAY_READ);
  b.enterable = { ...b.enterable, rows: [], empty_text: W.aplus };
  b.note = W.note;
  b.pass = { ...(b.pass || {}), stale: !!passFlags.stale, warming: !!passFlags.warming, stale_text: 'served GG stale', warming_text: 'served GG warming' };
  return b;
}
let passFlags: { stale?: boolean; warming?: boolean } = {};

/** The 🎓 board: the same GG words + sub stockfessor, the served 🎓 block, the synthetic cards as tiles. */
function sf(block: any = clone(F.block)): any {
  const b = gg();
  b.sub = 'stockfessor';
  b.sub_resolved_from = 'param';
  b.empty_note = null;
  b.tiles = F.cards.map((c: any, i: number) => {
    const t = clone(OPEN.bull_flag.tiles[i % OPEN.bull_flag.tiles.length]);
    t.symbol = c.symbol;
    t.href = `/sepa/${c.symbol}?tab=supply`;
    t.tf = '5m';
    t.gajjala = { ...t.gajjala, setup: 'stockfessor', state: c.state, state_label: c.state_label, criteria: c.criteria,
                  missed: [], unjudged: [], plan_text: null, chips: {} };
    return t;
  });
  b.stockfessor = block;
  return b;
}

type Call = { method: string; path: string };
let calls: Call[] = [];
let boardFor: () => any = () => gg();
function stubFetch() {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(String(url), 'http://x');
    const method = String(init?.method || 'GET').toUpperCase();
    calls.push({ method, path: u.pathname });
    const ok = (body: any) => ({ ok: true, status: 200, json: async () => clone(body) });
    if (u.pathname.endsWith('/scan')) {
      return ok({ state: 'closed', latest_at: null, eta_sec: null, poll_sec: null, wait_max_sec: null, text: W.scanAnswer });
    }
    if (u.pathname.endsWith('/chart-maps/gajjala/my-trades')) return ok(MY);
    if (u.pathname.includes('/chart-maps/gajjala/broker-flags')) return ok({});
    if (/\/chart-maps\/gajjala(-1m|-audited)?$/.test(u.pathname)) return ok(boardFor());
    return ok({});
  }));
}
const posts = () => calls.filter((c) => c.method === 'POST' && c.path.endsWith('/scan'));
const myGets = () => calls.filter((c) => c.path.endsWith('/my-trades'));
const sleep = (ms: number) => act(() => new Promise<void>((r) => setTimeout(r, ms)));

async function mountSf(block?: any) {
  boardFor = () => sf(block);
  stubFetch();
  const r = render(
    <MemoryRouter initialEntries={['/chart-maps?tab=stockfessor']}>
      <GajjalaBoard key="stockfessor" variant="gajjala" lockSub={GG_STOCKFESSOR_SUB} />
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  await sleep(30);
  return r;
}
async function mountGg() {
  boardFor = () => gg();
  stubFetch();
  const r = render(
    <MemoryRouter initialEntries={['/chart-maps?tab=gajjala&sub=bull_flag']}>
      <GajjalaBoard />
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board')?.getAttribute('data-state')).toBe('loaded'));
  await waitFor(() => expect(posts()).toHaveLength(1));
  await screen.findByTestId('my-day-open');
  await screen.findByTestId('my-day-text');
  await sleep(30);
  return r;
}

/** Each GG-only block: its test ids and the words it carries. */
const BLOCKS: ReadonlyArray<{ k: string; ids: string[]; words: string[] }> = [
  { k: '(a) GG quiet-day strip line', ids: ['gg-strip-text'], words: [W.quiet] },
  { k: '(b) 📌 algo888 lines', ids: ['gg-strip-trader', 'gg-strip-trader-skip'], words: [W.trader, W.skip] },
  { k: '(c) GG pass chip', ids: ['gg-session-badge', 'gg-session-label', 'gg-as-of'], words: [W.badge, W.label, W.asOf] },
  { k: '(d) 🚫 Fidelity editor', ids: ['gg-broker-strip'], words: [] },
  { k: '(e) 🌫️ Day read', ids: ['day-read'], words: ['served day read head'] },
  { k: '(f) 🧾 My trades vs GG', ids: ['my-day-open', 'my-day-text', 'gg-my-day-slot'], words: [W.myText, W.myFooter] },
  { k: '(g) GG 🔄 scan + its answer + note', ids: ['gg-rescan', 'gg-scan-reused', 'gg-scan-note'], words: [W.scanAnswer, W.scanNote] },
  { k: '(h) 📲 / 🧠 / ⚡ push lines', ids: ['gg-push', 'gg-push-potential', 'gg-push-break'], words: [W.push, W.pushPot, W.pushBreak] },
  { k: '(i) 💧 vol-dried line', ids: ['gg-push-vol-dried'], words: [W.volDried] },
  { k: '(j) ⏳ first-15 + ⏰ clock strip', ids: ['gg-first15', 'gg-time-window'], words: [W.first15] },
  { k: '(k) 🎯 A+ line', ids: ['gg-aplus'], words: [W.aplus] },
  { k: "(l) GG's ℹ️ Rules", ids: ['rules-info-gajjala'], words: [] },
];

beforeEach(() => {
  resetGgFold();
  userRet = OWNER;
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); userRet = null; });

describe('🎓 2026-12-14 — no GG chrome on the 🎓 Stock Fessor tab', () => {
  for (const b of BLOCKS) {
    it(`${b.k}: ABSENT on 🎓`, async () => {
      const { container } = await mountSf();
      for (const id of b.ids) expect(screen.queryByTestId(id), id).toBeNull();
      for (const w of b.words) expect(container.textContent, w).not.toContain(w);
    });
    it(`${b.k}: NEGATIVE — still PRESENT on the 🚩 gajjala tab`, async () => {
      const { container } = await mountGg();
      for (const id of b.ids) expect(screen.getByTestId(id), id).toBeTruthy();
      for (const w of b.words) expect(container.textContent, w).toContain(w);
    });
  }

  it('(g) 🎓 never POSTs the GG scan on open and never GETs the GG journal; 🚩 does both (the negative)', async () => {
    await mountSf();
    expect(posts()).toHaveLength(0);
    expect(myGets()).toHaveLength(0);
    cleanup();
    await mountGg();
    expect(posts()).toHaveLength(1);
    expect(myGets()).toHaveLength(1);
  });
});

describe('🎓 2026-12-14 — what stays on 🎓', () => {
  it('the served title, the read-state line and the 🏁 track still render (unread block)', async () => {
    const blk = clone(F.read_states.unread);
    await mountSf(blk);
    expect(screen.getByTestId('gg-sf-title').textContent).toBe(blk.title);
    expect(screen.getByTestId('gg-sf-read').textContent).toBe(blk.unread_text);
    expect(screen.getByTestId('gg-sf-read').textContent).toBe('🎓 not read yet for Fri — the 5-minute pass has not run.');
    expect(screen.getByTestId('gg-sf-track')).toBeTruthy();
    expect(screen.getByTestId('gg-sf-track-head').textContent).toBe(blk.track.head_text);
  });

  it('the ⓘ his-setup fold, the 5m / 15m toggle, the 🎓 cards, the served note, the ⓘ header toggle, 📺 and 👀 stay', async () => {
    await mountSf();
    expect(screen.getByTestId('gg-sf-info')).toBeTruthy();
    expect(screen.getByTestId('gg-tf-5m')).toBeTruthy();
    expect(screen.getByTestId('gg-tf-15m')).toBeTruthy();
    for (const c of F.cards) expect(screen.getByTestId(`gg-tile-${c.symbol}`)).toBeTruthy();
    expect(screen.getByTestId('gg-note').textContent).toBe(W.note);
    expect(screen.getByTestId('gg-head-toggle')).toBeTruthy();
    expect(screen.getByTestId('gg-look-video')).toBeTruthy();
    expect(screen.getByTestId('gg-card-watch')).toBeTruthy();
  });

  it('NEGATIVE: the 🚩 tab still draws no 🎓 panel', async () => {
    await mountGg();
    expect(screen.queryByTestId('gg-sf')).toBeNull();
    expect(screen.queryByTestId('gg-sf-title')).toBeNull();
  });
});


describe('🎓 2026-12-14 — GG pass stale / warming lines', () => {
  for (const k of ['stale', 'warming'] as const) {
    it(`${k}: hidden on 🎓, still shown on 🚩 (the negative)`, async () => {
      passFlags = { [k]: true };
      try {
        await mountSf();
        expect(screen.queryByTestId(`gg-${k}`)).toBeNull();
        cleanup();
        await mountGg();
        expect(screen.getByTestId(`gg-${k}`).textContent).toBe(`served GG ${k}`);
      } finally { passFlags = {}; }
    });
  }
});
