/* Antonacci — the third button on the /sepa switch (spec antonacci 2026-12-24 §3, §8 PR 3 WP-K). Negative cases marked N.
 *
 * The switch reads GET /sepa/antonacci once. Only a served state other than "off" draws the third button; every other
 * answer (off, a failed read, a non-2xx, a non-object, no state) keeps TODAY's two-button switch, byte for byte. The
 * goldens below are the switch's outerHTML captured from the code BEFORE this package's edit (same clock, empty storage).
 * The "on" replies are WP-I's own build replies (components/__fixtures__/antonacci_2026_12_24.json, WP-J's fixture). */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { SepaViewGate, SepaViewSwitch } from './SepaShortTerm';
import { ANTONACCI_PATH, ANTONACCI_TITLE } from '../lib/antonacci';
import { ANT_VIEW, SST_PATH, VIEW_WORDS, antonacciServedOn, sepaViewOf, sepaViews } from '../lib/sepaShortTerm';

const STYLE_ON = 'padding: 4px 12px; font-size: 0.78rem; cursor: default; background: var(--gold-faint, rgba(201,162,39,0.14)); color: var(--gold, #c9a227); font-weight: 700;';
const STYLE_OFF = 'padding: 4px 12px; font-size: 0.78rem; cursor: pointer; background: transparent; color: var(--cm-slate, #94a3b8); font-weight: 400;';
const goldenSwitch = (strictOn: boolean) =>
  '<div class="sepa-view-switch" role="group" aria-label="SEPA view" style="display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; margin: 0.4rem 0px;">'
  + '<div style="display: inline-flex; border: 1px solid var(--hairline,#2a2a2a); border-radius: 8px; overflow: hidden;">'
  + `<button type="button" aria-pressed="${strictOn}" data-testid="sepa-view-strict" style="${strictOn ? STYLE_ON : STYLE_OFF}">Strict 8/8</button>`
  + `<button type="button" aria-pressed="${!strictOn}" data-testid="sepa-view-short_term" style="${strictOn ? STYLE_OFF : STYLE_ON}">SEPA Short Term</button>`
  + '</div><span class="new-badge" role="status" title="New: SEPA Short Term — research view beside the strict 8/8 list — click to dismiss">✨ NEW</span></div>';

const memStorage = (): Storage => {
  const m = new Map<string, string>();
  return {
    get length() { return m.size; }, clear: () => m.clear(), getItem: (k) => (m.has(k) ? m.get(k)! : null),
    key: (i) => Array.from(m.keys())[i] ?? null, removeItem: (k) => { m.delete(k); }, setItem: (k, v) => { m.set(k, String(v)); },
  };
};
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

type Answer = { body?: unknown; status?: number; reject?: boolean };
let answer: Answer = { body: FX.off };
let fetchSpy: ReturnType<typeof vi.fn>;
const antCalls = () => fetchSpy.mock.calls.map((c) => String(c[0])).filter((u) => u.split('?')[0].endsWith(ANTONACCI_PATH));
const sstCalls = () => fetchSpy.mock.calls.map((c) => String(c[0])).filter((u) => u.split('?')[0].endsWith(SST_PATH));

beforeEach(() => {
  answer = { body: FX.off };
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-12-25T15:00:00Z'));
  vi.stubGlobal('localStorage', memStorage());
  fetchSpy = vi.fn(async (u: string) => {
    const path = String(u).split('?')[0];
    const ok = (body: unknown, st = 200) => ({ ok: st < 400, status: st, json: async () => body, text: async () => '' } as unknown as Response);
    if (path.endsWith(ANTONACCI_PATH)) {
      if (answer.reject) throw new Error('network down');
      return ok(clone(answer.body), answer.status ?? 200);
    }
    return ok(null);
  });
  vi.stubGlobal('fetch', fetchSpy);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

let loc = '';
function Probe() { const l = useLocation(); loc = l.pathname + l.search; return null; }
const flush = () => act(async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0)); });
function mountGate(entry = '/sepa') {
  const r = render(
    <MemoryRouter initialEntries={[entry]}>
      <Probe />
      <SepaViewGate strict={<div data-testid="strict-page">STRICT</div>} />
    </MemoryRouter>,
  );
  return r.container;
}
const switchHtml = (c: HTMLElement) => (c.querySelector('.sepa-view-switch') as HTMLElement).outerHTML;

describe('switch off: today\'s two-button DOM, exactly', () => {
  it('N: served {"state":"off"} — the switch is byte-equal to the pre-edit golden on /sepa', async () => {
    const c = mountGate('/sepa');
    await flush();
    expect(switchHtml(c)).toBe(goldenSwitch(true));
    expect(screen.queryByTestId('sepa-view-antonacci')).toBeNull();
    expect(screen.getByTestId('strict-page').textContent).toBe('STRICT');
    expect(screen.queryByTestId('ant-view')).toBeNull();
    expect(antCalls().length).toBe(1);                       // the one probe; the tab never mounts, so no second read
  });
  it('N: /sepa?view=antonacci with the switch off is the strict default, as before (pre-edit golden)', async () => {
    const c = mountGate('/sepa?view=antonacci');
    await flush();
    expect(switchHtml(c)).toBe(goldenSwitch(true));
    expect(screen.getByTestId('strict-page')).toBeTruthy();
    expect(screen.queryByTestId('ant-view')).toBeNull();
  });
  it('N: /sepa?view=short_term with the switch off is unchanged (pre-edit golden)', async () => {
    const c = mountGate('/sepa?view=short_term');
    await flush();
    expect(switchHtml(c)).toBe(goldenSwitch(false));
    expect(screen.getByTestId('sst-view')).toBeTruthy();
    expect(sstCalls().length).toBeGreaterThan(0);
  });
  const broken: [string, Answer][] = [
    ['a failed read', { reject: true }],
    ['HTTP 500', { body: { state: 'ready' }, status: 500 }],
    ['HTTP 401 (signed out)', { body: { detail: 'no' }, status: 401 }],
    ['null', { body: null }],
    ['an array', { body: [{ state: 'ready' }] }],
    ['no state', { body: { cards: [] } }],
    ['an empty state', { body: { state: '' } }],
    ['a non-string state', { body: { state: 1 } }],
  ];
  for (const [name, a] of broken) {
    it(`N: ${name} — stays off, today's switch`, async () => {
      answer = a;
      const c = mountGate('/sepa?view=antonacci');
      await flush();
      expect(switchHtml(c)).toBe(goldenSwitch(true));
      expect(screen.queryByTestId('sepa-view-antonacci')).toBeNull();
      expect(screen.queryByTestId('ant-view')).toBeNull();
    });
  }
});

describe('switch on: the third button', () => {
  it('a served board draws Strict 8/8 | SEPA Short Term | Antonacci, in that order', async () => {
    answer = { body: FX.good };
    mountGate('/sepa');
    await flush();
    const btns = Array.from(document.querySelectorAll('.sepa-view-switch button')).map((b) => b.textContent);
    expect(btns).toEqual(['Strict 8/8', 'SEPA Short Term', 'Antonacci']);
    expect(screen.getByTestId('sepa-view-antonacci').getAttribute('aria-pressed')).toBe('false');
    expect(screen.getByTestId('strict-page')).toBeTruthy();       // the default view is still the strict page
    expect(screen.queryByTestId('ant-view')).toBeNull();
  });
  it('clicking it opens /sepa?view=antonacci and mounts the tab; Strict drops the parameter', async () => {
    answer = { body: FX.good };
    mountGate('/sepa');
    await flush();
    fireEvent.click(screen.getByTestId('sepa-view-antonacci'));
    await flush();
    expect(loc).toBe('/sepa?view=antonacci');
    expect(screen.queryByTestId('strict-page')).toBeNull();
    expect(screen.getByTestId('ant-view')).toBeTruthy();
    expect(screen.getByTestId('sepa-view-antonacci').getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(screen.getByTestId('sepa-view-short_term'));
    await flush();
    expect(loc).toBe('/sepa?view=short_term');
    expect(screen.queryByTestId('ant-view')).toBeNull();
    fireEvent.click(screen.getByTestId('sepa-view-strict'));
    await flush();
    expect(loc).toBe('/sepa');
    expect(screen.getByTestId('strict-page')).toBeTruthy();
  });
  it('a deep link to /sepa?view=antonacci lands on the tab once the server says on', async () => {
    answer = { body: FX.bill_not_loaded };
    mountGate('/sepa?view=antonacci');
    await flush();
    expect(screen.getByTestId('ant-view')).toBeTruthy();
    expect(screen.queryByTestId('strict-page')).toBeNull();
  });
  it('a served build error is still "on": the button shows and the tab shows the error, never an empty board', async () => {
    answer = { body: { state: 'error', reason: 'the price store is not reachable' } };
    mountGate('/sepa?view=antonacci');
    await flush();
    expect(screen.getByTestId('sepa-view-antonacci')).toBeTruthy();
    expect(screen.getByTestId('ant-error').textContent).toContain('not reachable');
  });
});

describe('the pure switch helpers', () => {
  it('sepaViewOf: antonacci only while on; everything else as before', () => {
    expect(sepaViewOf(ANT_VIEW)).toBe('strict');
    expect(sepaViewOf(ANT_VIEW, false)).toBe('strict');
    expect(sepaViewOf(ANT_VIEW, true)).toBe('antonacci');
    expect(sepaViewOf('short_term', true)).toBe('short_term');
    for (const v of [null, undefined, '', 'Antonacci', 'ANTONACCI', 'antonacci ', 'nonsense']) {
      expect(sepaViewOf(v as string, true)).toBe('strict');
    }
  });
  it('sepaViews: two buttons off, three on; the label is the tab\'s own title', () => {
    expect(sepaViews()).toEqual(['strict', 'short_term']);
    expect(sepaViews(false)).toEqual(['strict', 'short_term']);
    expect(sepaViews(true)).toEqual(['strict', 'short_term', 'antonacci']);
    expect(VIEW_WORDS.antonacci).toBe(ANTONACCI_TITLE);
  });
  it('antonacciServedOn: only a non-empty, non-"off" string state is on', () => {
    for (const s of ['ready', 'error', 'warming']) expect(antonacciServedOn({ state: s })).toBe(true);
    for (const raw of [FX.off, { state: 'off' }, { state: '' }, { state: null }, { state: true }, {}, null, undefined, [], 'ready', 1]) {
      expect(antonacciServedOn(raw)).toBe(false);
    }
  });
  it('N: SepaViewSwitch with no views prop draws today\'s two buttons', () => {
    const r = render(<SepaViewSwitch view="strict" onChange={() => undefined} />);
    expect(switchHtml(r.container)).toBe(goldenSwitch(true));
  });
});
