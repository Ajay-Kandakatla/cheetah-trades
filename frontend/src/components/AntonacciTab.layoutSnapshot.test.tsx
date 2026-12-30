/* The Antonacci tab as HTML, for the real-browser probe (scripts/antonacci-layout-probe.mjs; spec antonacci-dash rev 2 §10).
 *
 * Skips unless ANT_LAYOUT_SNAPSHOT=<file> is set. It renders the real page behind his real /sepa switch, in jsdom, on the
 * made-up replies of `antonacciDashWorld.ts`, once per width: `matchMedia` really compares `(max-width: Npx)` with the width, so
 * the breakpoint before this work and the one after both answer truly. No server and no live api: `fetch` is a stand-in.
 *  - `open` = `live_shape` with the first Top 10 row, the first fund and the first industry opened.
 *  - `timing` = `qualified` with the first card's Timing tab opened (the stand-in answers `off`).
 *  - `loading` = the page while its one request has no answer.
 *  - ANT_LAYOUT_BODY=<file> adds one case, `saved_reply`, from a local JSON. Never put such a file in git.
 * Only test ids and imports the base commit has, so the same file draws the "before" pictures. */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SepaViewGate } from './SepaShortTerm';
import { ANTONACCI_PATH } from '../lib/antonacci';
import { DASH_NOW, dashCases, dashChart } from './__fixtures__/antonacciDashWorld';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const env: Record<string, string | undefined> = (globalThis as Any).process?.env ?? {};
const OUT = env.ANT_LAYOUT_SNAPSHOT;
const WIDTHS = [375, 430, 768, 1099, 1100, 1280];

/** A body for `serve`: the board's request stays open. */
const NO_ANSWER = Symbol('no answer');
let asked: string[] = [];
function serve(body: unknown) {
  asked = [];
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const path = String(u).split('?')[0];
    const ok = (b: unknown) => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(b)), text: async () => '' }) as unknown as Response;
    const at = path.indexOf(ANTONACCI_PATH);
    if (at < 0) return { ok: false, status: 404, json: async () => null, text: async () => '' } as unknown as Response;
    asked.push(path.slice(at));
    const [kind, symbol] = path.slice(at + ANTONACCI_PATH.length + 1).split('/');
    if (!kind) return body === NO_ANSWER ? new Promise<Response>(() => {}) : ok(body);
    const close = [...((body as Any).top_watch?.rows ?? []), ...((body as Any).funds?.rows ?? [])].find((r: Any) => r.symbol === symbol)?.close;
    if (kind === 'fund' || kind === 'stock') return ok({ state: 'ready', chart: dashChart(symbol, kind === 'fund' ? 'etf' : 'stock', close) });
    return ok({ state: 'off' });
  }));
}
function screenIs(width: number) {
  vi.stubGlobal('innerWidth', width);
  vi.stubGlobal('matchMedia', (q: string) => {
    const max = /\(max-width:\s*([\d.]+)px\)/.exec(q);
    const min = /\(min-width:\s*([\d.]+)px\)/.exec(q);
    return { matches: Boolean(max || min) && (!max || width <= Number(max[1])) && (!min || width >= Number(min[1])), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} };
  });
}
const flush = () => act(async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0)); });
const tap = async (root: HTMLElement, start: string) => {
  const b = root.querySelector(`[data-testid^="${start}"]`);
  if (!b) throw new Error(`nothing to open: ${start}`);
  fireEvent.click(b);
  await flush();
};
async function draw(width: number, body: unknown, then?: (root: HTMLElement) => Promise<void>): Promise<string> {
  screenIs(width);
  serve(body);
  const { container } = render(
    <MemoryRouter initialEntries={['/sepa?view=antonacci']}><SepaViewGate strict={<div>STRICT</div>} /></MemoryRouter>,
  );
  await flush();
  if (then) await then(container);
  const html = container.innerHTML;
  cleanup();
  return html;
}
async function readFile(path: string): Promise<string> {
  const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  return (fs.default ?? fs).readFileSync(path, 'utf8');
}

describe('gated snapshots for the real-browser probe (scripts/antonacci-layout-probe.mjs)', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

  it('the stand-in screen answers a max-width and a min-width query by the real width, and nothing else', () => {
    screenIs(768);
    const yes = (q: string) => window.matchMedia(q).matches;
    expect([yes('(max-width: 720px)'), yes('(max-width: 1099px)'), yes('(min-width: 721px)'), yes('(prefers-reduced-motion: reduce)')]).toEqual([false, true, true, false]);
  });

  it.skipIf(!OUT)('writes every case at every width when ANT_LAYOUT_SNAPSHOT is set', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date(DASH_NOW));
    const saved = env.ANT_LAYOUT_BODY ? JSON.parse(await readFile(env.ANT_LAYOUT_BODY)) : null;
    const widths: Record<string, Record<string, string>> = {};
    for (const w of WIDTHS) {
      const put: Record<string, string> = {};
      const cases = dashCases();
      for (const [name, body] of Object.entries(cases)) put[name] = await draw(w, body);
      put.open = await draw(w, cases.live_shape, async (root) => {
        await tap(root, 'ant-top10-toggle-');
        await tap(root, 'ant-fund-toggle-');
        await tap(root, 'ant-ind-toggle-');
      });
      expect(asked.filter((p) => p !== ANTONACCI_PATH)).toHaveLength(2);      // one stock, one fund: the industry's chart is served
      put.timing = await draw(w, cases.qualified, (root) => tap(root, 'ant-tab-timing-'));
      put.loading = await draw(w, NO_ANSWER);
      expect(put.loading).toContain('data-testid="ant-loading"');
      if (saved) put.saved_reply = await draw(w, saved);
      for (const [name, html] of Object.entries(put)) expect(html, `${name} at ${w}`).toContain('data-testid="ant-view"');
      widths[w] = put;
    }
    const fs: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    (fs.default ?? fs).writeFileSync(OUT, JSON.stringify({ widths }), 'utf8');
  }, 300000);
});
