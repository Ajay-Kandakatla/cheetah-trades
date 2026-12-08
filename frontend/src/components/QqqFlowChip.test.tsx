/* 🚦 QqqFlowChip — the owner-only QQQ order-flow read in the 👀 Watch head (2026-12-07, spec qqqflow rev 2 §3.8 /
 * §4.4, WP fe-chip). Ajay 2026-12-07: "today is it going to be bullish toward to qqq or bearish? bake this automation
 * please" · "But QQQ is based on tech you need to look at major AI and Chip and tech related to stocks to constitute that".
 *
 * The REAL chip + the REAL hooks over the fixtures built to §3.4 / §3.6 (src/test/fixtures/qqqFlow*.json — the main
 * session swaps in the live payloads at verification); /auth/me is mocked, fetch is a routed stub. Every word on
 * screen is SERVED. NEGATIVES: non-owner → nothing and no request; 404 / network error / ok:false → nothing; the panel
 * is closed on landing and the ledger is not requested until it opens; the word is never computed client-side; one
 * fixture per served state (stale, last_pass, last_session, no_data, n_ok == 0); null numbers print an em dash. */
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import READ from '../test/fixtures/qqqFlowRead.json';
import LEDGER from '../test/fixtures/qqqFlowLedger.json';
import { QQQ_FLOW_KEYS, QQQ_FLOW_LEDGER_PATH, QQQ_FLOW_READ_PATH, type QqqFlowRead } from '../lib/qqqFlow';

let userRet: any = null;
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: userRet, loading: false }) }));

import QqqFlowChip, { QQF_DASH } from './QqqFlowChip';

const OWNER = { email: 'owner', display_name: 'Owner', given_name: null, picture: null, is_default_user: false,
  is_admin: true, is_primary_admin: true };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const base = (): QqqFlowRead => clone(READ) as unknown as QqqFlowRead;

type Answer = { status?: number; body?: unknown; fail?: boolean };
let readAnswer: () => Answer = () => ({ body: base() });
let ledgerAnswer: () => Answer = () => ({ body: clone(LEDGER) });
let urls: string[] = [];
function stubFetch() {
  urls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    urls.push(url);
    const a = url.endsWith(QQQ_FLOW_LEDGER_PATH) ? ledgerAnswer() : readAnswer();
    if (a.fail) throw new TypeError('network');
    const status = a.status ?? 200;
    return { ok: status >= 200 && status < 300, status, json: async () => a.body } as unknown as Response;
  }));
}
const readGets = () => urls.filter((u) => u.endsWith(QQQ_FLOW_READ_PATH));
const ledgerGets = () => urls.filter((u) => u.endsWith(QQQ_FLOW_LEDGER_PATH));

async function mountChip() {
  const r = render(<div><QqqFlowChip /><p data-testid="outside">outside</p></div>);
  await act(async () => { await Promise.resolve(); });
  return r;
}
async function chip() { return waitFor(() => screen.getByTestId('qqf-chip')); }
async function openPanel() {
  fireEvent.click(await chip());
  return screen.getByTestId('qqf-panel');
}
async function settle() { await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); }

beforeEach(() => {
  userRet = { ...OWNER };
  readAnswer = () => ({ body: base() });
  ledgerAnswer = () => ({ body: clone(LEDGER) });
  stubFetch();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('🚦 fixture shape', () => {
  it('the read fixture carries exactly QQQ_FLOW_KEYS, in the served order (mirror of PAYLOAD_KEYS, incl. pass)', () => {
    expect(Object.keys(READ)).toEqual([...QQQ_FLOW_KEYS]);
    expect(QQQ_FLOW_KEYS).toContain('pass');
    expect(READ.names).toHaveLength(20);
    expect(READ.groups.map((g) => g.key)).toEqual(['platforms', 'chips', 'tech']);
  });
});

describe('🚦 owner — the chip', () => {
  it('shows chip.text verbatim with the served tone and state', async () => {
    await mountChip();
    const c = await chip();
    expect(c.textContent).toBe(READ.chip.text);
    expect(c.getAttribute('data-tone')).toBe('buy');
    expect(c.getAttribute('data-state')).toBe('live');
    expect(c.className).toBe('ggw-line qqf-chip');
    expect(readGets()).toHaveLength(1);
  });

  it('NEGATIVE: the panel is closed on landing — no table, no fine print, no ledger GET', async () => {
    await mountChip();
    await chip();
    await settle();
    expect(screen.queryByTestId('qqf-panel')).toBeNull();
    expect(document.querySelector('table')).toBeNull();
    expect(document.querySelector('.qqf-info')).toBeNull();
    expect(screen.queryByText(READ.fine_print[0])).toBeNull();
    expect(ledgerGets()).toHaveLength(0);
  });

  it('open: basket, QQQ + agreement, split, 3 group rows, QQQ + 20 name rows, leaders / laggards, weights, ledger lines[0] first, fine print folded', async () => {
    await mountChip();
    const p = await openPanel();
    expect(p.className).toBe('qqf-panel');
    expect(screen.getByTestId('qqf-basket').textContent).toBe(READ.basket.text);
    expect(screen.getByTestId('qqf-agreement').textContent).toContain(READ.agreement.text);
    expect(screen.getByTestId('qqf-split').textContent).toBe(READ.split.text);
    const gRows = screen.getAllByTestId('qqf-group-row');
    expect(gRows).toHaveLength(3);
    expect(gRows.map((r) => r.getAttribute('data-key'))).toEqual(['platforms', 'chips', 'tech']);
    expect(gRows[0].textContent).toContain('🧠 AI / platforms');
    expect(screen.getAllByTestId('qqf-name-row')).toHaveLength(20);
    expect(screen.getAllByTestId('qqf-qqq-row')).toHaveLength(1);
    expect(screen.getAllByTestId('qqf-name-row').map((r) => r.getAttribute('data-symbol')))
      .toEqual(READ.names.map((n) => n.symbol));
    const lead = screen.getByTestId('qqf-leaders');
    for (const m of READ.basket.leaders) expect(lead.textContent).toContain(m.symbol);
    const lag = screen.getByTestId('qqf-laggards');
    for (const m of READ.basket.laggards) expect(lag.textContent).toContain(m.symbol);
    expect(screen.getByTestId('qqf-weights').textContent).toBe(READ.weights.text);
    expect(screen.queryByTestId('qqf-gaps')).toBeNull();                           // n_behind 0 → no gaps line
    await waitFor(() => expect(screen.getAllByTestId('qqf-ledger-line').length).toBe(LEDGER.lines.length));
    const lines = screen.getAllByTestId('qqf-ledger-line').map((l) => l.textContent);
    expect(lines[0]).toBe(LEDGER.lines[0]);
    expect(lines[0]).toBe('Primary — 10:00 basket → close: n=0, too few to judge');   // the too-few line verbatim
    expect(lines).toEqual(LEDGER.lines);
    expect(ledgerGets()).toHaveLength(1);
    const info = screen.getByTestId('qqf-info') as HTMLDetailsElement;
    expect(info.tagName).toBe('DETAILS');
    expect(info.open).toBe(false);
    expect(screen.getAllByTestId('qqf-fine').map((f) => f.textContent)).toEqual(READ.fine_print);
  });

  it('gaps.text shows only when n_behind > 0', async () => {
    readAnswer = () => {
      const d: any = base();
      d.gaps = { n_behind: 1, names: ['KLAC'], max_behind_s: 600, weight_behind_pct: 1.49,
        text: '1 left out — tape behind (max 600 s): KLAC · 1.49% of basket weight' };
      return { body: d };
    };
    await mountChip();
    await openPanel();
    expect(screen.getByTestId('qqf-gaps').textContent).toBe('1 left out — tape behind (max 600 s): KLAC · 1.49% of basket weight');
  });

  it('NEGATIVE: gaps with n_behind 0 and a text still prints no gaps line', async () => {
    readAnswer = () => { const d: any = base(); d.gaps = { n_behind: 0, text: 'should not show' }; return { body: d }; };
    await mountChip();
    await openPanel();
    expect(screen.queryByTestId('qqf-gaps')).toBeNull();
    expect(screen.queryByText('should not show')).toBeNull();
  });

  it('Esc and an outside click close the panel; a second click on the chip closes it too', async () => {
    await mountChip();
    await openPanel();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByTestId('qqf-panel')).toBeNull();
    await openPanel();
    fireEvent.mouseDown(screen.getByTestId('qqf-panel'));                         // inside → stays open
    expect(screen.getByTestId('qqf-panel')).toBeTruthy();
    fireEvent.mouseDown(screen.getByTestId('outside'));
    expect(screen.queryByTestId('qqf-panel')).toBeNull();
    fireEvent.click(await chip());
    expect(screen.getByTestId('qqf-panel')).toBeTruthy();
    fireEvent.click(await chip());
    expect(screen.queryByTestId('qqf-panel')).toBeNull();
  });

  it('NEGATIVE: a ledger that fails leaves the panel up with no ledger block', async () => {
    ledgerAnswer = () => ({ status: 500, body: null });
    await mountChip();
    await openPanel();
    await settle();
    expect(screen.getByTestId('qqf-basket')).toBeTruthy();
    expect(screen.queryByTestId('qqf-ledger')).toBeNull();
  });
});

describe('🚦 NEGATIVE — who sees it', () => {
  it('a house owner with is_admin only: nothing renders and NO request is made', async () => {
    userRet = { ...OWNER, is_primary_admin: false };
    const { container } = await mountChip();
    await settle();
    expect(container.querySelector('[data-testid="qqf-chip"]')).toBeNull();
    expect(urls).toHaveLength(0);
  });
  it('signed out / no flag: nothing and no request', async () => {
    userRet = null;
    const a = await mountChip();
    await settle();
    expect(a.container.querySelector('.qqf')).toBeNull();
    a.unmount();
    userRet = { ...OWNER, is_primary_admin: undefined };
    const b = await mountChip();
    await settle();
    expect(b.container.querySelector('.qqf')).toBeNull();
    expect(urls).toHaveLength(0);
  });
  it.each([
    ['404', { status: 404, body: { detail: 'Not Found' } }],
    ['403', { status: 403, body: null }],
    ['network error', { fail: true }],
    ['ok: false', { body: { ok: false, state: 'error' } }],
    ['a body with no chip', { body: { ok: true } }],
  ])('%s → nothing', async (_l, a) => {
    readAnswer = () => a as Answer;
    const { container } = await mountChip();
    await settle();
    expect(readGets()).toHaveLength(1);
    expect(container.querySelector('[data-testid="qqf-chip"]')).toBeNull();
  });
});

describe('🚦 NEGATIVE — the word is never computed client-side', () => {
  it('basket word mixed with every number positive → the chip and panel print mixed, as served', async () => {
    readAnswer = () => {
      const d: any = base();
      d.basket.word = 'mixed';
      d.chip = { mark: '🚦', word: 'mixed', tone: 'mixed', text: '🚦 QQQ flow · mixed · 20/20 · QQQ unclear · unmeasured · 11:35' };
      for (const n of d.names) { n.delta_pct = 3.1; n.contrib = 0.15; n.delta_usd = 1000; n.word = 'mixed'; }
      for (const g of d.groups) { g.word = 'mixed'; g.weighted_delta_pct = 2.5; g.late_weighted_delta_pct = 1.1; }
      return { body: d };
    };
    await mountChip();
    const c = await chip();
    expect(c.textContent).toBe('🚦 QQQ flow · mixed · 20/20 · QQQ unclear · unmeasured · 11:35');
    expect(c.getAttribute('data-tone')).toBe('mixed');
    expect(c.textContent).not.toContain('buyers');
    await openPanel();
    for (const r of screen.getAllByTestId('qqf-group-row')) {
      expect(r.textContent).toContain('mixed');
      expect(r.textContent).not.toContain('buyers');
    }
    for (const r of screen.getAllByTestId('qqf-name-row')) expect(r.lastElementChild!.textContent).toBe('mixed');
  });
  it('a served tone that disagrees with the word is printed as served (no colour rule here)', async () => {
    readAnswer = () => { const d: any = base(); d.chip.tone = 'sell'; return { body: d }; };
    await mountChip();
    expect((await chip()).getAttribute('data-tone')).toBe('sell');
  });
});

describe('🚦 NEGATIVE — one fixture per served state', () => {
  it('stale → the served stale text, tone stale', async () => {
    readAnswer = () => {
      const d: any = base();
      d.stale = true; d.refresh_s = 300;
      d.chip = { mark: '🚦', word: null, tone: 'stale', text: '🚦 QQQ flow · stale since 11:35' };
      return { body: d };
    };
    await mountChip();
    const c = await chip();
    expect(c.textContent).toBe('🚦 QQQ flow · stale since 11:35');
    expect(c.getAttribute('data-tone')).toBe('stale');
    expect(c.getAttribute('data-state')).toBe('live');
  });
  it('stale with no pass today → the served words', async () => {
    readAnswer = () => {
      const d: any = base();
      d.stale = true; d.state = 'live';
      d.chip = { mark: '🚦', word: null, tone: 'stale', text: '🚦 QQQ flow · stale — no pass today' };
      return { body: d };
    };
    await mountChip();
    expect((await chip()).textContent).toBe('🚦 QQQ flow · stale — no pass today');
  });
  it('last_pass → the served "last pass" text', async () => {
    readAnswer = () => {
      const d: any = base();
      d.state = 'last_pass'; d.as_of = '15:55'; d.refresh_s = 300;
      d.chip = { mark: '🚦', word: 'buyers in control', tone: 'buy',
        text: '🚦 QQQ flow · last pass 15:55 · buyers in control · 14/20 · QQQ agrees · unmeasured' };
      return { body: d };
    };
    await mountChip();
    const c = await chip();
    expect(c.textContent).toBe('🚦 QQQ flow · last pass 15:55 · buyers in control · 14/20 · QQQ agrees · unmeasured');
    expect(c.getAttribute('data-state')).toBe('last_pass');
  });
  it('last_session → the served text', async () => {
    readAnswer = () => {
      const d: any = base();
      d.state = 'last_session'; d.day = '2026-12-04'; d.as_of = '17:05';
      d.chip = { mark: '🚦', word: 'sellers in control', tone: 'sell',
        text: '🚦 QQQ flow · last Fri 12-04 17:05 · sellers in control' };
      return { body: d };
    };
    await mountChip();
    const c = await chip();
    expect(c.textContent).toBe('🚦 QQQ flow · last Fri 12-04 17:05 · sellers in control');
    expect(c.getAttribute('data-state')).toBe('last_session');
    expect(c.getAttribute('data-tone')).toBe('sell');
  });
  it('no_data → "no read yet"; the panel opens empty-handed and prints no NaN / null / undefined', async () => {
    readAnswer = () => {
      const d: any = {};
      for (const k of QQQ_FLOW_KEYS) d[k] = null;
      Object.assign(d, { ok: true, kind: 'qqq_flow', rule_rev: 1, label: 'UNMEASURED', state: 'no_data', stale: false,
        refresh_s: 300, chip: { mark: '🚦', word: null, tone: 'none', text: '🚦 QQQ flow · no read yet' },
        groups: [], names: [], book: { state: 'off', text: 'book leg off' }, fine_print: READ.fine_print });
      return { body: d };
    };
    await mountChip();
    const c = await chip();
    expect(c.textContent).toBe('🚦 QQQ flow · no read yet');
    expect(c.getAttribute('data-tone')).toBe('none');
    expect(c.getAttribute('data-state')).toBe('no_data');
    const p = await openPanel();
    expect(p.querySelector('table')).toBeNull();
    expect(p.textContent).not.toMatch(/NaN|null|undefined/);
  });
  it('n_ok == 0 → the served "no read — tape behind" text; the panel still opens with every name row marked behind', async () => {
    readAnswer = () => {
      const d: any = base();
      d.chip = { mark: '🚦', word: 'no read', tone: 'none', text: '🚦 QQQ flow · no read — tape behind · 11:35' };
      d.basket = { ...d.basket, word: 'no read', n_ok: 0, weight_ok_pct: 0, weighted_delta_pct: null,
        late_weighted_delta_pct: null, leaders: [], laggards: [], text: 'Basket (0 of 20): no read — tape behind' };
      for (const n of d.names) {
        Object.assign(n, { state: 'behind', behind_s: 900, word: null, buy_usd: null, sell_usd: null, delta_usd: null,
          delta_pct: null, vs_vwap_pct: null, vs_prev_close_pct: null, blocks: null });
      }
      d.gaps = { n_behind: 20, names: d.names.map((n: any) => n.symbol), max_behind_s: 900, weight_behind_pct: 100,
        text: '20 left out — tape behind (max 900 s): AAPL, NVDA … · 100.0% of basket weight' };
      return { body: d };
    };
    await mountChip();
    const c = await chip();
    expect(c.textContent).toBe('🚦 QQQ flow · no read — tape behind · 11:35');
    expect(c.getAttribute('data-tone')).toBe('none');
    const p = await openPanel();
    expect(screen.getByTestId('qqf-basket').textContent).toBe('Basket (0 of 20): no read — tape behind');
    const rows = screen.getAllByTestId('qqf-name-row');
    expect(rows).toHaveLength(20);
    for (const r of rows) {
      expect(r.getAttribute('data-state')).toBe('behind');
      expect(r.querySelector('[data-testid="qqf-name-state"]')!.textContent).toBe(' behind');
    }
    expect(screen.getByTestId('qqf-gaps').textContent).toContain('20 left out — tape behind');
    expect(screen.queryByTestId('qqf-leaders')).toBeNull();
    expect(p.textContent).not.toMatch(/NaN|null|undefined/);
  });
});

describe('🚦 NEGATIVE — null numbers', () => {
  it('null / NaN-shaped numbers render as an em dash, never NaN / null / undefined', async () => {
    readAnswer = () => {
      const d: any = base();
      const n = d.names[0];
      Object.assign(n, { weight_pct: null, buy_usd: null, sell_usd: null, delta_usd: null, delta_pct: null,
        vs_vwap_pct: null, vs_prev_close_pct: null, blocks: { net_usd: null }, word: null });
      d.groups[0].weighted_delta_pct = null; d.groups[0].delta_usd = null;
      d.qqq.delta_pct = null;
      return { body: d };
    };
    await mountChip();
    const p = await openPanel();
    const row = screen.getAllByTestId('qqf-name-row')[0];
    const cells = Array.from(row.querySelectorAll('td')).map((t) => t.textContent);
    expect(cells.slice(1)).toEqual(Array(cells.length - 1).fill(QQF_DASH));
    expect(screen.getByTestId('qqf-qqq').textContent).toContain(QQF_DASH);
    expect(p.textContent).not.toMatch(/NaN|null|undefined|Infinity/);
  });
});

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

describe('🚦 430 px and source hygiene', () => {
  it('the panel never exceeds the viewport: max-width calc(100vw - 16px), its own scroll, an overlay (absolute)', async () => {
    const css = await readSource('src/styles/qqqFlow.css');
    const rule = css.match(/\.qqf-panel\s*\{([^}]*)\}/);
    expect(rule).not.toBeNull();
    const body = rule![1].replace(/\s+/g, ' ');
    expect(body).toContain('max-width: calc(100vw - 16px)');
    expect(body).toContain('width: min(64rem, calc(100vw - 16px))');
    expect(body).toContain('overflow: auto');
    expect(body).toContain('position: absolute');
    const rules = css.replace(/\/\*[\s\S]*?\*\//g, '');                               // selectors only, comments out
    const classes = Array.from(rules.matchAll(/(?:^|[\s,>])\.([a-z][\w-]*)/gm)).map((m) => m[1]);
    expect(classes.length).toBeGreaterThan(5);
    expect(classes.filter((c) => c !== 'qqf' && !c.startsWith('qqf-'))).toEqual([]);   // .qqf-* only
  });
  it('NEGATIVE: no admin email and no word rule in the new files; the board never imports the chip', async () => {
    const files = ['src/lib/qqqFlow.ts', 'src/hooks/useQqqFlow.ts', 'src/components/QqqFlowChip.tsx',
      'src/styles/qqqFlow.css', 'src/components/QqqFlowChip.test.tsx', 'src/hooks/useQqqFlow.test.ts',
      'src/components/GajjalaWatchBoard.headExtra_2026_12_07.test.tsx', 'src/test/fixtures/qqqFlowRead.json',
      'src/test/fixtures/qqqFlowLedger.json'];
    for (const f of files) expect(await readSource(f)).not.toMatch(/[\w.+-]+@[\w-]+\.[a-z]{2,}/);
    for (const f of ['src/lib/qqqFlow.ts', 'src/hooks/useQqqFlow.ts', 'src/components/QqqFlowChip.tsx']) {
      const src = await readSource(f);
      expect(src).not.toMatch(/['"`](buyers|sellers) in control['"`]/);
      expect(src).not.toMatch(/['"`]QQQ (agrees|disagrees|unclear)['"`]/);
    }
    const board = await readSource('src/components/GajjalaWatchBoard.tsx');
    expect(board).not.toMatch(/QqqFlowChip|useQqqFlow|qqqFlow/);
  });
});
