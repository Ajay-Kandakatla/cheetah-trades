/* Daily Gainers: what the stylesheet relies on, and the snapshots for the real-browser check (2026-12-29). jsdom lays nothing
 * out, so the widths, the taps and the overlaps are proved by scripts/daily-gainers-layout-probe.mjs on pages this file writes:
 *   DG_LAYOUT_SNAPSHOT=<prefix> npx vitest run src/components/DailyGainers.layout.test.tsx
 *   node scripts/daily-gainers-layout-probe.mjs <prefix>
 * The page around the section is the real Watch List board; the names are invented, with one row that holds the longest words. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fixture from '../test/fixtures/daily_gainers.json';
import watch from '../test/fixtures/common_watch.json';
import css from '../styles/dailyGainers.css?raw';
import { CommonWatchBoard } from './CommonWatchBoard';
import { parseCommonWatch } from '../lib/commonWatch';

vi.mock('./CommonWatchChart', () => ({ CommonWatchChart: () => <div className="cw-chart" /> }));

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const clone = (x: Any): Any => JSON.parse(JSON.stringify(x));
const env = (k: string): string | undefined => (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env?.[k];

/** The frozen list plus one row with every chip, a price under $1 and the longest served words. */
function longList(): Any {
  const r = clone(fixture.list), a = r.rows[0];
  r.rows.push({
    ...clone(a), rank: 30, symbol: 'GGGG.WS', close: 0.3312, chg_pct: 1234.56, dollar_vol: 1234567890,
    chips: [...clone(a.chips), { key: 'levered', text: 'Leveraged or inverse fund', tone: 'warn', title: null }, { key: 'split_window', text: 'Split in window, adjusted closes', tone: 'warn', title: null }],
    zone_line: { status: 'unknown', text: 'Order block 0.3300–0.3600 · daily bars · formed 12-28 (1 session before 12-29) · too new to judge at the 12-29 close · broken by a daily close under 0.3300' },
    profile_line: 'POC 0.3412 · VAL 0.3301 · VAH 0.3507 · daily bars, 60 sessions to 12-29',
  });
  return r;
}
/** The frozen chart plus one block with four-decimal prices. */
function longChart(): Any {
  const c = clone(fixture.chart), b = c.blocks.items[0];
  c.blocks.items.unshift({ ...b, lo: 0.33, hi: 0.36, formed: '2026-12-28', age_sessions: 1, status: 'unknown', status_text: 'too new to judge at the 12-29 close', invalidation: 0.33 });
  return c;
}

async function flush() { await act(async () => { await new Promise((r) => { setTimeout(r, 0); }); }); }
const tap = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };
const id = (t: string) => screen.getByTestId(t);
const fold = (t: string) => tap(within(id(t)).getAllByRole('button')[0]);

/** closed → open → one row expanded (5-min) → the same row on Daily with every fold open. */
async function walk(at: (state: string, html: string) => void) {
  const data = parseCommonWatch(clone(watch.on))!;
  const { container } = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}><CommonWatchBoard data={data} failed={false} focus={null} /></MemoryRouter>);
  await flush();
  at('closed', container.innerHTML);
  await fold('dg-section');
  at('open', container.innerHTML);
  await tap(screen.getByRole('button', { name: 'AAAA Charts' }));
  at('expanded', container.innerHTML);
  await tap(within(id('dg-panel-AAAA')).getByRole('button', { name: 'Daily' }));
  for (const f of ['dg-method', 'dg-broken', 'dg-group-not_final', 'dg-group-split_held', 'dg-group-no_session_bar', 'dg-how']) await fold(f);
  at('all-open', container.innerHTML);
}

const screenIs = (phone: boolean) => vi.stubGlobal('matchMedia', (q: string) => (
  { matches: phone, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));

beforeEach(() => {
  const kept = new Map<string, string>();
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); },
  } });
  vi.stubGlobal('fetch', vi.fn(async (url: string) => ({ ok: true, json: async () => (String(url).includes('/chart/') ? longChart() : longList()) })));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('the stylesheet', () => {
  const rules = css.replace(/\/\*[\s\S]*?\*\//g, '');
  it('every selector starts at the section', () => {
    for (const sel of Array.from(rules.matchAll(/([^{}]+)\{/g)).flatMap((m) => m[1].split(/,(?![^(]*\))/))) expect(sel.trim()).toMatch(/^\.dg(-|\b)/);
  });
  it('N: no text under 12 px, no fixed width in px, no colour of its own', () => {
    for (const m of rules.matchAll(/font-size: ([\d.]+)rem/g)) expect(Number(m[1])).toBeGreaterThanOrEqual(0.75);
    expect(rules).not.toMatch(/font-size: [\d.]+(px|em)|(^|[^-])width: \d+px|#[0-9a-f]{3,8}\b|rgb\(/i);
  });
});

describe('the four states', () => {
  it('draw what the snapshots claim to show', async () => {
    const got: Record<string, string> = {};
    await walk((k, html) => { got[k] = html; });
    expect(Object.keys(got)).toEqual(['closed', 'open', 'expanded', 'all-open']);
    expect(got.closed).not.toContain('dg-body');
    expect(got.open).toContain('GGGG.WS');
    expect(got.open).not.toContain('dg-panel');
    expect(got.expanded).toContain('ggw-frame-AAAA-5m');
    expect(got['all-open']).toContain('pc-ov-spans');
    expect(got['all-open']).toContain('Broken (1)');
  });
  it.runIf(!!env('DG_LAYOUT_SNAPSHOT'))('writes them for the real-browser probe, desktop and phone', async () => {
    const mod: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    for (const phone of [false, true]) {
      screenIs(phone);
      await walk((k, html) => { (mod.default || mod).writeFileSync(`${env('DG_LAYOUT_SNAPSHOT')}-${phone ? 'phone' : 'desk'}-${k}.html`, html, 'utf8'); });
      cleanup();
    }
  });
});
