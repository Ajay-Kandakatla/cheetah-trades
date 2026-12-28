/* Antonacci — the third button on the /sepa switch (spec antonacci 2026-12-24 §3, §8 PR 3 WP-K). Negative cases marked N.
 *
 * Rule changed 2026-12-28 [Ajay: "I noticed Anatoccie tab gets hidden by default ... can you remove that logic I wanna see
 * SEPA and Anatoci by default"]: the three buttons are always drawn, whatever GET /sepa/antonacci answers, and the switch
 * asks the server nothing. Off, a failed read and a broken reply used to hide the button and show the strict page; each is
 * now said inside the tab. The goldens are the switch's outerHTML (same clock, empty storage).
 * The "on" replies are WP-I's own build replies (components/__fixtures__/antonacci_2026_12_24.json, WP-J's fixture). */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { SepaViewGate, SepaViewSwitch } from './SepaShortTerm';
import { ANTONACCI_PATH, ANTONACCI_TITLE, ANT_LOAD_ERROR, ANT_OFF_WORDS } from '../lib/antonacci';
import { ANT_VIEW, SEPA_VIEWS, SST_PATH, VIEW_WORDS, sepaViewOf, type SepaView } from '../lib/sepaShortTerm';

const STYLE_ON = 'padding: 4px 12px; font-size: 0.78rem; cursor: default; background: var(--gold-faint, rgba(201,162,39,0.14)); color: var(--gold, #c9a227); font-weight: 700;';
const STYLE_OFF = 'padding: 4px 12px; font-size: 0.78rem; cursor: pointer; background: transparent; color: var(--cm-slate, #94a3b8); font-weight: 400;';
const goldenBtn = (v: SepaView, word: string, on: SepaView) =>
  `<button type="button" aria-pressed="${v === on}" data-testid="sepa-view-${v}" style="${v === on ? STYLE_ON : STYLE_OFF}">${word}</button>`;
const goldenSwitch = (on: SepaView) =>
  '<div class="sepa-view-switch" role="group" aria-label="SEPA view" style="display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; margin: 0.4rem 0px;">'
  + '<div style="display: inline-flex; border: 1px solid var(--hairline,#2a2a2a); border-radius: 8px; overflow: hidden;">'
  + goldenBtn('strict', 'Strict 8/8', on) + goldenBtn('short_term', 'SEPA Short Term', on) + goldenBtn('antonacci', 'Antonacci', on)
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

describe('served off: the three buttons stay, and the tab says it is off', () => {
  it('N: served {"state":"off"} — /sepa draws all three buttons with strict picked, and asks the Antonacci route nothing', async () => {
    const c = mountGate('/sepa');
    expect(switchHtml(c)).toBe(goldenSwitch('strict'));      // the first paint, before any answer
    await flush();
    expect(switchHtml(c)).toBe(goldenSwitch('strict'));
    expect(screen.getByTestId('strict-page').textContent).toBe('STRICT');
    expect(screen.queryByTestId('ant-view')).toBeNull();
    expect(antCalls().length).toBe(0);
  });
  it('N: /sepa?view=antonacci served off is the tab with its off words, never the strict page', async () => {
    const c = mountGate('/sepa?view=antonacci');
    await flush();
    expect(switchHtml(c)).toBe(goldenSwitch('antonacci'));
    expect(screen.getByTestId('ant-off').textContent).toBe(ANT_OFF_WORDS);
    expect(screen.queryByTestId('strict-page')).toBeNull();
    expect(screen.queryByTestId('ant-error')).toBeNull();
    expect(screen.queryByTestId('ant-cards')).toBeNull();
    expect(antCalls()).toHaveLength(1);                      // the one status read; no chart, fund or timing read after "off"
    expect(fetchSpy.mock.calls.map((x) => String(x[0])).filter((u) => u.includes(`${ANTONACCI_PATH}/`))).toEqual([]);
  });
  it('N: /sepa?view=short_term with Antonacci off is Short Term, with all three buttons', async () => {
    const c = mountGate('/sepa?view=short_term');
    await flush();
    expect(switchHtml(c)).toBe(goldenSwitch('short_term'));
    expect(screen.getByTestId('sst-view')).toBeTruthy();
    expect(sstCalls().length).toBeGreaterThan(0);
    expect(antCalls().length).toBe(0);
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
    it(`N: ${name} — the button stays and the tab shows the error with a retry, never the strict page`, async () => {
      answer = a;
      const c = mountGate('/sepa?view=antonacci');
      await flush();
      expect(switchHtml(c)).toBe(goldenSwitch('antonacci'));
      expect(screen.getByTestId('ant-error').textContent).toContain(ANT_LOAD_ERROR);
      expect(screen.queryByTestId('ant-off')).toBeNull();
      expect(screen.queryByTestId('strict-page')).toBeNull();
      answer = { body: FX.good };
      fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
      await flush();
      expect(screen.queryByTestId('ant-error')).toBeNull();
      expect(screen.getByTestId('ant-cards')).toBeTruthy();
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
  it('a deep link to /sepa?view=antonacci lands on the tab', async () => {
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
  it('sepaViewOf: each view\'s own value, exactly; everything else is strict', () => {
    expect(sepaViewOf(ANT_VIEW)).toBe('antonacci');
    expect(sepaViewOf('short_term')).toBe('short_term');
    for (const v of [null, undefined, '', 'Antonacci', 'ANTONACCI', 'antonacci ', 'nonsense']) {
      expect(sepaViewOf(v as string)).toBe('strict');
    }
  });
  it('SEPA_VIEWS: always the three, in order; the label is the tab\'s own title', () => {
    expect(SEPA_VIEWS).toEqual(['strict', 'short_term', 'antonacci']);
    expect(VIEW_WORDS.antonacci).toBe(ANTONACCI_TITLE);
  });
  it('N: SepaViewSwitch takes no list of views: on its own it draws the three', () => {
    const r = render(<SepaViewSwitch view="strict" onChange={() => undefined} />);
    expect(switchHtml(r.container)).toBe(goldenSwitch('strict'));
  });
});
