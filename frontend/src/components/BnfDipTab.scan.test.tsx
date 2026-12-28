/* 🔄 Scan button on 🇯🇵 BNF 25-day dip (2026-12-10, bnfscan spec §3.4 / §4.2, tests G1–G18).
 * Ajay 2026-12-10: "Can you give me a scan button on BNF page please". 🔴 outside GG; display only.
 * The component with fetch stubbed (GET table / POST scan routed by method) and payloads built inline in the §3.2 shape
 * (the backend fixture arrives from the other package). Fake timers drive the re-read chain.
 * NEGATIVES throughout: no button without a served label, never an empty line, one POST per tap, no poll without a tap,
 * no fetch after the cap or unmount, no FE-typed scan sentence, the sticky block never vanishes mid-answer. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import BnfDipTab, {
  BD_WARM_TRIES, BNF_DIP_PATH, BNF_DIP_SCAN_PATH, bdScan, bdScanAnswer, type BdPayload, type BdRow,
} from './BnfDipTab';

/* 🔭 The analyst chip's own batched read (2026-12-27) is not this file's subject: its fetch counts are the scan button's. */
vi.mock('../hooks/useAnalystTargets', () => ({ useAnalystTargets: () => ({ read: null, loaded: false, failed: false }) }));

const FOLD = [
  'Scan fold one (served F1).', 'Scan fold two (served F2).', 'Scan fold three (served F3).',
  'Scan fold four (served F4).', 'Scan fold five (served F5).',
];
const DATA = ['Data one (test D1).', 'Data two (test D2).'];

type Block = Record<string, unknown>;
const block = (over: Block = {}): Block => ({
  label: 'LBL served label', title: 'served hover title', state: 'idle', text: 'served idle line (first)',
  change: 'first', built_at: '2026-12-10T22:00:00-05:00', started_at: null, fold: FOLD,
  fault: 'served fault line', stalled: 'served stalled line', ...over,
});
const SCANNING = (over: Block = {}) => block({ state: 'scanning', text: 'served scanning line', change: null, ...over });

const row = (symbol: string, section: string): BdRow => ({
  symbol, name: `${symbol} Inc`, is_etf: false, section, as_of: '2026-12-09', close: 4.12, sma25: 6.01,
  dev_pct: -31.45, vol_x: 3.21, wick_pct: 62.5, entry: 4.12, stop: 3.85, target: 6.01, risk_pct: 6.55,
  reward_pct: 45.87, reward_risk: 7, liquid: true, missing_sessions: 0,
});

const READY: BdPayload = {
  status: 'ready', tab: 'bnf_dip', label: 'BNF', session: '2026-12-10', expected_as_of: '2026-12-09',
  built_at: '2026-12-10T22:00:00-05:00', stale_scan: false, display_only: true, headline: 'served headline',
  thresholds: { sma_n: 25 },
  sections: [
    { key: 'signal', label: 'S', count: 2, empty: 'no S' },
    { key: 'watch', label: 'W', count: 3, empty: 'no W' },
  ],
  counts: { universe: 10, read: 10, signal: 2, watch: 3, no_bars: 0, short: 0, stale: 0, suspect: 0 },
  lines: { honesty: 'served honesty', rules: ['r1'], measured: ['m1'], data: DATA, source_url: 'https://example.org/v' },
  rows: [row('AAA', 'signal'), row('BBB', 'signal'), row('CCC', 'watch')],
};
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const ready = (scan?: Block | null, over: Partial<BdPayload> = {}): Record<string, unknown> => {
  const p: Record<string, unknown> = { ...clone(READY), ...over };
  if (scan !== undefined) p.scan = scan;
  return p;
};
const warming = (scan?: Block | null, retry = 4): Record<string, unknown> => {
  const p: Record<string, unknown> = { status: 'warming', retry_sec: retry, rows: [] };
  if (scan !== undefined) p.scan = scan;
  return p;
};
const NEW_ROWS = [row('NEW', 'signal'), row('AAA', 'signal'), row('CCC', 'watch')];

type Ans = { ok: boolean; status?: number; body?: unknown; badJson?: boolean; reject?: boolean; raw?: boolean };
type Server = { get: () => Ans; post?: () => Ans | Promise<Ans> };
function serve(s: Server) {
  const f = vi.fn(async (_u: RequestInfo | URL, init?: RequestInit) => {
    const isPost = init?.method === 'POST';
    const a = isPost ? await (s.post ?? ((): Ans => ({ ok: false, status: 404 })))() : s.get();
    if (a.reject) throw new Error('offline');
    return {
      ok: a.ok, status: a.status ?? (a.ok ? 200 : 500),
      json: async () => {
        if (a.badJson) throw new SyntaxError('x');
        return a.raw ? a.body : JSON.parse(JSON.stringify(a.body ?? {}));
      },
    } as unknown as Response;
  });
  vi.stubGlobal('fetch', f);
  return f;
}
const gets = (f: ReturnType<typeof serve>) => f.mock.calls.filter((c) => (c[1] as RequestInit | undefined)?.method !== 'POST').length;
const posts = (f: ReturnType<typeof serve>) => f.mock.calls.filter((c) => (c[1] as RequestInit | undefined)?.method === 'POST');
/** GET answers in order; the last one repeats. */
const seq = (...xs: Ans[]) => { let i = 0; return () => xs[Math.min(i++, xs.length - 1)]; };
const ok = (body: unknown): Ans => ({ ok: true, body });

async function adv(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  await act(async () => { await vi.advanceTimersByTimeAsync(0); });
}
async function mountFake() {
  vi.useFakeTimers();
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=bnf_dip']}><BnfDipTab /></MemoryRouter>);
  await adv(0);
  return r;
}
async function tap(r: ReturnType<typeof render>) {
  await act(async () => { fireEvent.click(r.getByTestId('bd-scan')); await vi.advanceTimersByTimeAsync(0); });
  await adv(0);
}
const btn = (r: ReturnType<typeof render>) => r.getByTestId('bd-scan') as HTMLButtonElement;
const lineEl = (r: ReturnType<typeof render>) => r.queryByTestId('bd-scan-line');
const symbols = (c: HTMLElement) => Array.from(c.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const outsideFold = (c: HTMLElement): string => {
  const copy = c.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('details').forEach((d) => d.remove());
  return copy.textContent || '';
};
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const started = (over: Block = {}): Ans => ok({ state: 'started', text: 'served started line', change: null,
  built_at: null, expected_as_of: '2026-12-09', poll_sec: 3, ...over });

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🔄 BNF scan — the button', () => {
  it('G1: NEGATIVE no block / empty label / non-object / non-string label → no button, no line, zero <button>; ONE GET', async () => {
    for (const scan of [undefined, null, 'x', [], {}, { label: '' }, { label: 5 }, { title: 't' }] as unknown[]) {
      const f = serve({ get: () => ok(scan === undefined ? ready() : { ...ready(), scan }) });
      const r = await mountFake();
      expect(r.queryByTestId('bd-scan')).toBeNull();
      expect(lineEl(r)).toBeNull();
      expect(r.container.querySelectorAll('button')).toHaveLength(0);
      expect(r.container.querySelectorAll('p.bd-line[data-line="scan"]')).toHaveLength(0);
      await adv(600_000);
      expect(f).toHaveBeenCalledTimes(1);
      cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();
    }
  });

  it('G1: NEGATIVE warming / error payloads without a block → no button', async () => {
    for (const body of [warming(), { status: 'error', reason: 'x', rows: [] }]) {
      serve({ get: () => ok(body) });
      const r = await mountFake();
      expect(r.container.querySelectorAll('button')).toHaveLength(0);
      cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();
    }
  });

  it('G2: a served block → ONE bd-scan with the served label + hover, in bd-headrow, outside the fold; head text unchanged; five fold lines inside after data', async () => {
    const f = serve({ get: () => ok(ready(block())) });
    const r = await mountFake();
    expect(f).toHaveBeenCalledTimes(1);
    const all = r.container.querySelectorAll('[data-testid="bd-scan"]');
    expect(all).toHaveLength(1);
    const b = btn(r);
    expect(b.tagName).toBe('BUTTON');
    expect(b.getAttribute('type')).toBe('button');
    expect(b.textContent).toBe('LBL served label');
    expect(b.getAttribute('title')).toBe('served idle line (first) — served hover title');
    expect(b.disabled).toBe(false);
    expect(b.hasAttribute('aria-busy')).toBe(false);
    expect(b.hasAttribute('data-scanning')).toBe(false);
    const row = r.getAllByTestId('bd-headrow')[0];
    expect(row.contains(b)).toBe(true);
    expect(row.contains(r.getByTestId('bd-head'))).toBe(true);
    expect(r.getByTestId('bd-note').contains(b)).toBe(false);
    expect(r.getByTestId('bd-head').textContent).toBe('✅ 2 · 👀 3 · closes through 12-09');
    expect(lineEl(r)).toBeNull();
    const d = r.getByTestId('bd-note');
    const lines = Array.from(d.querySelectorAll('p.bd-line[data-line]'));
    const keys = lines.map((p) => p.getAttribute('data-line'));
    expect(lines.filter((p) => p.getAttribute('data-line') === 'scan').map((p) => p.textContent)).toEqual(FOLD);
    expect(keys.indexOf('scan')).toBeGreaterThan(keys.lastIndexOf('data'));
    const src = r.getByTestId('bd-source');
    const lastScan = lines[lines.length - 1];
    expect(lastScan.getAttribute('data-line')).toBe('scan');
    expect(lastScan.compareDocumentPosition(src) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const outside = outsideFold(r.container);
    for (const s of FOLD) expect(outside).not.toContain(s);
    expect(outside).toContain('LBL served label');
  });

  it('G2: hover takes whichever of text / title is served; NEGATIVE neither → no title attribute', async () => {
    serve({ get: () => ok(ready(block({ text: null }))) });
    let r = await mountFake();
    expect(btn(r).getAttribute('title')).toBe('served hover title');
    cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();
    serve({ get: () => ok(ready(block({ text: null, title: null }))) });
    r = await mountFake();
    expect(btn(r).hasAttribute('title')).toBe(false);
  });
});

describe('🔄 BNF scan — the tap and the chain', () => {
  it('G3: tap → ONE POST (path, method, credentials, no-store); busy while out; started → served line; re-GET each poll_sec; idle → chain ends with the served text and the new rows', async () => {
    let release: (a: Ans) => void = () => {};
    const f = serve({
      get: seq(ok(ready(block())), ok(ready(SCANNING())), ok(ready(block({ text: 'served built line', change: 'moved' }), { rows: NEW_ROWS }))),
      post: () => new Promise<Ans>((res) => { release = res; }),
    });
    const r = await mountFake();
    expect(symbols(r.container)).toEqual(['AAA', 'BBB', 'CCC']);
    await act(async () => { fireEvent.click(btn(r)); await vi.advanceTimersByTimeAsync(0); });
    expect(posts(f)).toHaveLength(1);
    const [u, init] = posts(f)[0];
    expect(String(u)).toContain(BNF_DIP_SCAN_PATH);
    expect(BNF_DIP_SCAN_PATH).toBe('/chart-maps/bnf-dip/scan');
    expect(init).toMatchObject({ method: 'POST', credentials: 'include', cache: 'no-store' });
    expect(btn(r).disabled).toBe(true);
    expect(btn(r).getAttribute('aria-busy')).toBe('true');
    await act(async () => { release(started()); await vi.advanceTimersByTimeAsync(0); });
    await adv(0);
    expect(lineEl(r)!.textContent).toBe('served started line');
    expect(lineEl(r)!.getAttribute('role')).toBe('status');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('started');
    expect(r.getByTestId('bd-note').contains(lineEl(r)!)).toBe(false);
    expect(btn(r).disabled).toBe(true);
    expect(btn(r).hasAttribute('aria-busy')).toBe(false);
    expect(btn(r).getAttribute('data-scanning')).toBe('true');
    expect(btn(r).getAttribute('title')).toBe('served started line');
    expect(gets(f)).toBe(1);
    await adv(2_900);
    expect(gets(f)).toBe(1);
    await adv(100);
    expect(gets(f)).toBe(2);
    expect(btn(r).getAttribute('data-scanning')).toBe('true');
    await adv(3_000);
    expect(gets(f)).toBe(3);
    expect(lineEl(r)!.textContent).toBe('served built line');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('idle');
    expect(symbols(r.container)).toEqual(['NEW', 'AAA', 'CCC']);
    expect(btn(r).disabled).toBe(false);
    expect(btn(r).hasAttribute('data-scanning')).toBe(false);
    await adv(600_000);
    expect(f).toHaveBeenCalledTimes(4);
  });

  it('G4: NEGATIVE double tap while posting and while polling → ONE POST', async () => {
    let release: (a: Ans) => void = () => {};
    const f = serve({ get: seq(ok(ready(block())), ok(ready(SCANNING()))), post: () => new Promise<Ans>((res) => { release = res; }) });
    const r = await mountFake();
    await act(async () => {
      fireEvent.click(btn(r)); fireEvent.click(btn(r)); fireEvent.click(btn(r));
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(posts(f)).toHaveLength(1);
    await act(async () => { release(started()); await vi.advanceTimersByTimeAsync(0); });
    await adv(0);
    expect(btn(r).getAttribute('data-scanning')).toBe('true');
    btn(r).disabled = false;            // even if the attribute were lost, the ref guard holds
    await act(async () => { fireEvent.click(btn(r)); fireEvent.click(btn(r)); await vi.advanceTimersByTimeAsync(0); });
    await adv(3_000);
    expect(posts(f)).toHaveLength(1);
  });

  it('G5: waiting polls on the served poll_sec', async () => {
    const f = serve({ get: seq(ok(ready(block())), ok(ready(SCANNING()))), post: () => ok({ state: 'waiting', text: 'served waiting line', change: null, built_at: null, poll_sec: 4 }) });
    const r = await mountFake();
    await tap(r);
    expect(lineEl(r)!.textContent).toBe('served waiting line');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('waiting');
    await adv(4_000);
    expect(gets(f)).toBe(2);
    await adv(4_000);
    expect(gets(f)).toBe(3);
  });

  it('G5: reused does not poll; a different built_at → exactly ONE re-GET; NEGATIVE the same built_at → none', async () => {
    const newer = ready(block({ text: 'served newer idle', change: 'same', built_at: '2026-12-10T22:05:00-05:00' }),
      { built_at: '2026-12-10T22:05:00-05:00', rows: NEW_ROWS });
    let f = serve({
      get: seq(ok(ready(block())), ok(newer)),
      post: () => ok({ state: 'reused', text: 'served reused line', change: 'same', built_at: '2026-12-10T22:05:00-05:00', poll_sec: 3 }),
    });
    let r = await mountFake();
    await tap(r);
    expect(gets(f)).toBe(2);
    expect(lineEl(r)!.textContent).toBe('served reused line');
    expect(symbols(r.container)).toEqual(['NEW', 'AAA', 'CCC']);
    expect(btn(r).disabled).toBe(false);
    expect(btn(r).hasAttribute('data-scanning')).toBe(false);
    await adv(600_000);
    expect(gets(f)).toBe(2);
    cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();

    f = serve({
      get: () => ok(ready(block())),
      post: () => ok({ state: 'reused', text: 'served reused line', change: 'same', built_at: READY.built_at, poll_sec: null }),
    });
    r = await mountFake();
    await tap(r);
    await adv(600_000);
    expect(gets(f)).toBe(1);
    expect(lineEl(r)!.textContent).toBe('served reused line');
  });

  it('G6: refused → the served line, no chain', async () => {
    const f = serve({ get: () => ok(ready(block())), post: () => ok({ state: 'refused', text: 'served refused line', change: null, built_at: null, poll_sec: null }) });
    const r = await mountFake();
    await tap(r);
    expect(lineEl(r)!.textContent).toBe('served refused line');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('refused');
    expect(btn(r).disabled).toBe(false);
    await adv(600_000);
    expect(gets(f)).toBe(1);
  });

  it('G7: a poll payload with scan.state failed → the served text, data-state failed, the old rows stay', async () => {
    const f = serve({
      get: seq(ok(ready(block())), ok(ready(block({ state: 'failed', text: 'served failed line', change: 'first' })))),
      post: () => started(),
    });
    const r = await mountFake();
    await tap(r);
    await adv(3_000);
    expect(lineEl(r)!.textContent).toBe('served failed line');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('failed');
    expect(symbols(r.container)).toEqual(['AAA', 'BBB', 'CCC']);
    expect(btn(r).disabled).toBe(false);
    await adv(600_000);
    expect(gets(f)).toBe(2);
  });

  it('G8: POST 500 with detail → the detail; 500 without, 404 with detail, non-JSON, rejected fetch, junk body → the served fault', async () => {
    const cases: Array<[Ans, string]> = [
      [{ ok: false, status: 500, body: { detail: 'served detail' } }, 'served detail'],
      [{ ok: false, status: 500, body: { detail: '   ' } }, 'served fault line'],
      [{ ok: false, status: 500, body: {} }, 'served fault line'],
      [{ ok: false, status: 404, body: { detail: 'Not Found' } }, 'served fault line'],
      [{ ok: false, status: 502, badJson: true }, 'served fault line'],
      [{ ok: true, badJson: true }, 'served fault line'],
      [{ ok: true, reject: true }, 'served fault line'],
      [{ ok: true, body: { text: 'no state' } }, 'served fault line'],
      [{ ok: true, body: 'junk' }, 'served fault line'],
    ];
    for (const [ans, want] of cases) {
      const f = serve({ get: () => ok(ready(block())), post: () => ans });
      const r = await mountFake();
      await tap(r);
      expect(lineEl(r)!.textContent).toBe(want);
      expect(lineEl(r)!.getAttribute('data-state')).toBe('fault');
      expect(btn(r).disabled).toBe(false);
      await adv(60_000);
      expect(gets(f)).toBe(1);
      cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();
    }
  });

  it('G8: NEGATIVE never an empty line — an answer with no text and a landed block with no text print the fault', async () => {
    serve({ get: () => ok(ready(block())), post: () => ok({ state: 'refused', text: null, change: null, built_at: null, poll_sec: null }) });
    let r = await mountFake();
    await tap(r);
    expect(lineEl(r)!.textContent).toBe('served fault line');
    cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();

    serve({ get: seq(ok(ready(block())), ok(ready(block({ text: null, change: null })))), post: () => started() });
    r = await mountFake();
    await tap(r);
    await adv(3_000);
    expect(lineEl(r)!.textContent).toBe('served fault line');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('idle');
    expect(lineEl(r)!.textContent).not.toMatch(/undefined|null/);
  });

  it('G9: the GET keeps saying scanning → exactly BD_WARM_TRIES re-GETs, then the served stalled line; NEGATIVE the scanning sentence is gone; no fetch after the cap', async () => {
    const f = serve({ get: seq(ok(ready(block())), ok(ready(SCANNING()))), post: () => started() });
    const r = await mountFake();
    await tap(r);
    for (let i = 0; i < BD_WARM_TRIES - 1; i++) await adv(3_000);
    expect(gets(f)).toBe(BD_WARM_TRIES);
    expect(btn(r).getAttribute('data-scanning')).toBe('true');
    await adv(3_000);
    expect(gets(f)).toBe(BD_WARM_TRIES + 1);
    expect(lineEl(r)!.textContent).toBe('served stalled line');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('stalled');
    expect(lineEl(r)!.hasAttribute('data-change')).toBe(false);
    expect(btn(r).disabled).toBe(false);
    expect(btn(r).hasAttribute('data-scanning')).toBe(false);
    expect(r.container.textContent).not.toContain('served scanning line');
    expect(r.container.textContent).not.toContain('served started line');
    await adv(600_000);
    expect(f).toHaveBeenCalledTimes(BD_WARM_TRIES + 2);
  });

  it('G10: NEGATIVE failing poll GETs keep the table (no blank, no error screen) and count toward the cap', async () => {
    let n = 0;
    const answers: Ans[] = [{ ok: false, status: 503 }, { ok: true, reject: true }, { ok: true, badJson: true }, ok({ status: 'later' })];
    const f = serve({ get: () => (n++ === 0 ? ok(ready(block())) : answers[(n - 2) % answers.length]), post: () => started() });
    const r = await mountFake();
    await tap(r);
    for (let i = 0; i < BD_WARM_TRIES; i++) {
      await adv(3_000);
      expect(r.container.querySelector('.bd-board')!.getAttribute('data-state')).toBe('ready');
      expect(symbols(r.container)).toEqual(['AAA', 'BBB', 'CCC']);
    }
    expect(gets(f)).toBe(BD_WARM_TRIES + 1);
    expect(lineEl(r)!.getAttribute('data-state')).toBe('stalled');
    expect(lineEl(r)!.textContent).toBe('served stalled line');
    await adv(600_000);
    expect(gets(f)).toBe(BD_WARM_TRIES + 1);
  });

  it('G11: poll_sec missing / 0 / NaN / negative / a string → the line, no chain', async () => {
    for (const poll of [undefined, 0, NaN, -3, '3', null, Infinity]) {
      const body: Record<string, unknown> = { state: 'started', text: 'served started line', change: null, built_at: null };
      if (poll !== undefined) body.poll_sec = poll;
      const f = serve({ get: () => ok(ready(block())), post: () => ({ ok: true, body, raw: true }) });
      const r = await mountFake();
      await tap(r);
      expect(lineEl(r)!.textContent).toBe('served started line');
      expect(btn(r).disabled).toBe(false);
      expect(btn(r).hasAttribute('data-scanning')).toBe(false);
      await adv(600_000);
      expect(gets(f)).toBe(1);
      cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();
    }
  });

  it('G12: a served error payload with the block → the error line + the button; a tap works and the table arrives', async () => {
    const f = serve({
      get: seq(ok({ status: 'error', reason: 'served reason', rows: [], scan: block({ state: 'failed', text: 'served failed' }) }),
        ok(ready(block({ text: 'served built line' })))),
      post: () => started(),
    });
    const r = await mountFake();
    expect(r.getByTestId('bd-error').textContent).toBe('Could not build the BNF dip table. served reason');
    expect(r.container.querySelectorAll('button')).toHaveLength(1);
    expect(r.queryByTestId('bd-head')).toBeNull();
    await tap(r);
    expect(posts(f)).toHaveLength(1);
    expect(lineEl(r)!.textContent).toBe('served started line');
    await adv(3_000);
    expect(symbols(r.container)).toEqual(['AAA', 'BBB', 'CCC']);
    expect(lineEl(r)!.textContent).toBe('served built line');
  });

  it('G13: NEGATIVE ready + scan.state scanning without a tap → never polled', async () => {
    const f = serve({ get: () => ok(ready(SCANNING())) });
    const r = await mountFake();
    expect(btn(r)).not.toBeNull();
    await adv(600_000);
    expect(f).toHaveBeenCalledTimes(1);
    expect(lineEl(r)).toBeNull();
  });

  it('G14: unmount mid-chain → no later fetch', async () => {
    const f = serve({ get: seq(ok(ready(block())), ok(ready(SCANNING()))), post: () => started() });
    const r = await mountFake();
    await tap(r);
    await adv(3_000);
    expect(gets(f)).toBe(2);
    r.unmount();
    await adv(600_000);
    expect(f).toHaveBeenCalledTimes(3);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('G16: a poll payload with NO scan key (or a bad one) mid-chain keeps the button and the line; a later idle block ends it', async () => {
    const f = serve({
      get: seq(ok(ready(block())), ok(ready()), ok(ready({ label: '' })), ok(ready(block({ text: 'served landed', change: 'same' })))),
      post: () => started(),
    });
    const r = await mountFake();
    await tap(r);
    for (let i = 0; i < 2; i++) {
      await adv(3_000);
      expect(r.queryByTestId('bd-scan')).not.toBeNull();
      expect(lineEl(r)!.textContent).toBe('served started line');
      expect(btn(r).getAttribute('data-scanning')).toBe('true');
      expect(r.container.querySelectorAll('p.bd-line[data-line="scan"]')).toHaveLength(5);
    }
    await adv(3_000);
    expect(lineEl(r)!.textContent).toBe('served landed');
    expect(lineEl(r)!.getAttribute('data-change')).toBe('same');
    expect(btn(r).disabled).toBe(false);
    expect(gets(f)).toBe(4);
  });

  it('G16: NEGATIVE no block ever again → ends at the cap on the LAST served block\'s stalled; never empty, never undefined', async () => {
    const f = serve({
      get: seq(ok(ready(block())), ok(ready(SCANNING({ stalled: 'served stalled v2', label: 'LBL v2' }))), ok(ready())),
      post: () => started(),
    });
    const r = await mountFake();
    await tap(r);
    for (let i = 0; i < BD_WARM_TRIES; i++) {
      await adv(3_000);
      expect(r.queryByTestId('bd-scan')).not.toBeNull();
      expect(lineEl(r)!.textContent).toBeTruthy();
      expect(lineEl(r)!.textContent).not.toMatch(/undefined|null/);
    }
    expect(gets(f)).toBe(BD_WARM_TRIES + 1);
    expect(btn(r).textContent).toBe('LBL v2');
    expect(lineEl(r)!.textContent).toBe('served stalled v2');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('stalled');
  });

  it('G17 (a): a tap on the warming screen → chain; it ends while still warming → the warming poll fires after that payload\'s retry_sec; a later ready shows the table', async () => {
    const f = serve({
      get: seq(ok(warming(block({ state: 'scanning', text: 'served scanning line' }), 5)),
        ok(warming(SCANNING(), 4)), ok(warming(block({ state: 'failed', text: 'served failed line', change: null }), 4)),
        ok(ready(block({ text: 'served built line' })))),
      post: () => started(),
    });
    const r = await mountFake();
    expect(r.getByTestId('bd-warming').textContent).toBe('Building the BNF dip table…');
    expect(r.container.querySelectorAll('button')).toHaveLength(1);
    await adv(1_000);
    await tap(r);
    expect(lineEl(r)!.textContent).toBe('served started line');
    await adv(3_000);
    expect(gets(f)).toBe(2);              // the chain's tick only — the mount's warming timer was cancelled
    await adv(1_000);
    expect(gets(f)).toBe(2);
    await adv(2_000);
    expect(gets(f)).toBe(3);
    expect(lineEl(r)!.textContent).toBe('served failed line');
    expect(lineEl(r)!.getAttribute('data-state')).toBe('failed');
    expect(btn(r).disabled).toBe(false);
    expect(r.getByTestId('bd-warming').textContent).toBe('Building the BNF dip table…');
    expect(vi.getTimerCount()).toBeGreaterThan(0);
    await adv(3_900);
    expect(gets(f)).toBe(3);
    await adv(100);
    expect(gets(f)).toBe(4);
    expect(symbols(r.container)).toEqual(['AAA', 'BBB', 'CCC']);
    expect(lineEl(r)!.textContent).toBe('served failed line');
    await adv(600_000);
    expect(gets(f)).toBe(4);
  });

  it('G17 (b): warming with no usable retry_sec at chain end → "Still building…"; NEGATIVE never "Building…" with zero pending timers', async () => {
    const f = serve({
      get: seq(ok(warming(SCANNING(), 5)), ok(warming(block({ state: 'failed', text: 'served failed line' }), 0))),
      post: () => started(),
    });
    const r = await mountFake();
    await tap(r);
    const check = () => {
      const w = r.queryByTestId('bd-warming');
      if (w && w.textContent === 'Building the BNF dip table…') expect(vi.getTimerCount()).toBeGreaterThan(0);
    };
    check();
    await adv(3_000);
    check();
    expect(r.getByTestId('bd-warming').textContent).toContain('Still building');
    expect(lineEl(r)!.textContent).toBe('served failed line');
    await adv(600_000);
    expect(gets(f)).toBe(2);
    check();
  });

  it('G17: NEGATIVE the chain capped on the warming screen hands back to the warming poll (never a dead "Building…")', async () => {
    const f = serve({ get: seq(ok(warming(SCANNING(), 5)), ok(warming(undefined, 6))), post: () => started() });
    const r = await mountFake();
    await tap(r);
    for (let i = 0; i < BD_WARM_TRIES; i++) await adv(3_000);
    expect(gets(f)).toBe(BD_WARM_TRIES + 1);
    expect(lineEl(r)!.getAttribute('data-state')).toBe('stalled');
    expect(r.getByTestId('bd-warming').textContent).toBe('Building the BNF dip table…');
    expect(vi.getTimerCount()).toBeGreaterThan(0);
    await adv(6_000);
    expect(gets(f)).toBe(BD_WARM_TRIES + 2);
  });

  it('G17: NEGATIVE a reused tap on the warming screen whose one re-GET fails hands back to the warming poll (never a dead "Building…")', async () => {
    const f = serve({
      get: seq(ok(warming(SCANNING({ built_at: null }), 4)), { ok: false, status: 502 }, ok(ready(block()))),
      post: () => ok({ state: 'reused', text: 'served reused line', change: 'first', built_at: READY.built_at, poll_sec: null }),
    });
    const r = await mountFake();
    expect(r.getByTestId('bd-warming').textContent).toBe('Building the BNF dip table…');
    expect(vi.getTimerCount()).toBe(1);
    await tap(r);
    expect(gets(f)).toBe(2);
    expect(lineEl(r)!.textContent).toBe('served reused line');
    expect(r.getByTestId('bd-warming').textContent).toBe('Building the BNF dip table…');
    expect(vi.getTimerCount()).toBeGreaterThan(0);
    await adv(4_000);
    expect(gets(f)).toBe(3);
    expect(r.queryByTestId('bd-warming')).toBeNull();
    expect(symbols(r.container).length).toBeGreaterThan(0);
    await adv(600_000);
    expect(gets(f)).toBe(3);
  });

  it('G18: the change is on the line — same / moved from the landed block; a reused answer\'s change too; NEGATIVE no change served → no data-change', async () => {
    const cases: Array<[string | null, string]> = [['same', 'served text with the served unchanged clause'], ['moved', 'served text 1 in']];
    for (const [change, text] of cases) {
      serve({ get: seq(ok(ready(block())), ok(ready(block({ text, change })))), post: () => started() });
      const r = await mountFake();
      await tap(r);
      await adv(3_000);
      expect(lineEl(r)!.textContent).toBe(text);
      expect(lineEl(r)!.getAttribute('data-change')).toBe(change);
      cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();
    }
    serve({ get: () => ok(ready(block())), post: () => ok({ state: 'reused', text: 'served reused', change: 'same', built_at: READY.built_at, poll_sec: null }) });
    let r = await mountFake();
    await tap(r);
    expect(lineEl(r)!.getAttribute('data-change')).toBe('same');
    cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();

    serve({ get: seq(ok(ready(block())), ok(ready(block({ text: 'served idle', change: null })))), post: () => started() });
    r = await mountFake();
    await tap(r);
    expect(lineEl(r)!.hasAttribute('data-change')).toBe(false);
    await adv(3_000);
    expect(lineEl(r)!.textContent).toBe('served idle');
    expect(lineEl(r)!.hasAttribute('data-change')).toBe(false);
    cleanup(); vi.unstubAllGlobals(); vi.useRealTimers();

    serve({ get: () => ok(ready(block())), post: () => ok({ state: 'refused', text: 'served refused', change: '', built_at: null, poll_sec: null }) });
    r = await mountFake();
    await tap(r);
    expect(lineEl(r)!.hasAttribute('data-change')).toBe(false);
  });
});

describe('🔄 BNF scan — source and helpers', () => {
  it('G15: no served sentence typed in the TSX; F10 pins hold; propless; no user hook', async () => {
    const src = await readSource('src/components/BnfDipTab.tsx');
    for (const w of ['scan now', 'not re-run', "today's bar", 'still running', 'no change', 'stopped checking', 'by itself']) {
      expect(src.toLowerCase()).not.toContain(w);
    }
    expect(src).not.toMatch(/\b(20|25|45|50|60)\b/);
    expect(src.toLowerCase()).not.toContain('draw');
    expect(src).not.toContain('useCurrentUser');
    expect(src).toMatch(/export default function BnfDipTab\(\)\s*\{/);
    expect(src).toContain("BNF_DIP_SCAN_PATH = '/chart-maps/bnf-dip/scan'");
    expect(src).toContain('data-testid="bd-scan"');
    expect(src).toContain('role="status"');
    expect(src).toContain('No house chips on this tab');
    expect(src).toContain('the served deviation order orders this table');
    expect(BNF_DIP_PATH).toBe('/chart-maps/bnf-dip');
  });

  it('bdScan: the served block; NEGATIVE junk → null, junk fields → null / dropped', () => {
    expect(bdScan(block())).toEqual({
      label: 'LBL served label', title: 'served hover title', state: 'idle', text: 'served idle line (first)',
      change: 'first', fold: FOLD, fault: 'served fault line', stalled: 'served stalled line',
    });
    expect(bdScan({ label: 'L', title: 5, state: '', text: null, change: {}, fold: ['a', 3, '', null, 'b'], fault: [], stalled: undefined }))
      .toEqual({ label: 'L', title: null, state: null, text: null, change: null, fold: ['a', 'b'], fault: null, stalled: null });
    expect(bdScan({ label: 'L', fold: 'x' })!.fold).toEqual([]);
    for (const v of [null, undefined, 'x', 3, [], {}, { label: '' }, { label: 7 }]) expect(bdScan(v)).toBeNull();
  });

  it('bdScanAnswer: pollSec only on started / waiting with a finite positive value; NEGATIVE junk → null', () => {
    expect(bdScanAnswer({ state: 'started', text: 't', change: null, built_at: 'b', poll_sec: 5 }))
      .toEqual({ state: 'started', text: 't', change: null, builtAt: 'b', pollSec: 5 });
    expect(bdScanAnswer({ state: 'waiting', poll_sec: 2 })!.pollSec).toBe(2);
    for (const s of ['reused', 'refused', 'idle']) expect(bdScanAnswer({ state: s, poll_sec: 5 })!.pollSec).toBeNull();
    for (const p of [0, -1, NaN, Infinity, '5', null, undefined]) expect(bdScanAnswer({ state: 'started', poll_sec: p })!.pollSec).toBeNull();
    expect(bdScanAnswer({ state: 'reused', change: 'same' })!.change).toBe('same');
    for (const v of [null, undefined, 'x', [], {}, { state: '' }, { state: 3 }, { text: 't' }]) expect(bdScanAnswer(v)).toBeNull();
  });
});
