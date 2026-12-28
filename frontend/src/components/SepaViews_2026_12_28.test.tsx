/* /sepa: the three views are always on the switch (Ajay 2026-12-28: "I wanna see SEPA and Anatoci by default" · "also
 * Minervinis short term"). `?view=` picks the content, never which buttons exist; a view that is off, loading or failed says
 * so inside itself. Real gate, real views, stubbed fetch with the builds' own replies. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation, useNavigate, type NavigateFunction } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ANT from './__fixtures__/antonacci_2026_12_24.json';
import SST from './__fixtures__/sst_2026_12_24.json';
import { SepaViewGate } from './SepaShortTerm';
import { ANTONACCI_PATH, ANT_LOAD_ERROR, ANT_OFF_WORDS } from '../lib/antonacci';
import { LOAD_ERROR_WORDS, SST_DEALS_PATH, SST_PATH, SST_RULES_PATH, WARMING_WORDS } from '../lib/sepaShortTerm';

type Served = { body?: unknown; status?: number; reject?: boolean; pending?: boolean };
let ant: Served;
let sst: Served;
let fetchSpy: ReturnType<typeof vi.fn>;
const asked = (p: string) => fetchSpy.mock.calls.map((c) => String(c[0]).split('?')[0]).filter((u) => u.endsWith(p)).length;
const give = (a: Served): Promise<Response> => {
  if (a.pending) return new Promise(() => undefined);
  if (a.reject) return Promise.reject(new Error('network down'));
  const st = a.status ?? 200;
  return Promise.resolve({ ok: st < 400, status: st, json: async () => JSON.parse(JSON.stringify(a.body ?? null)), text: async () => '' } as unknown as Response);
};

beforeEach(() => {
  ant = { body: ANT.good };
  sst = { body: SST.correction };
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); }, removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(), key: (i: number) => [...m.keys()][i] ?? null, get length() { return m.size; },
  });
  fetchSpy = vi.fn((u: string) => {
    const p = String(u).split('?')[0];
    if (p.endsWith(ANTONACCI_PATH)) return give(ant);
    if (p.endsWith(SST_RULES_PATH)) return give({ body: SST.rules });
    if (p.endsWith(SST_DEALS_PATH)) return give({ body: SST.deals });
    if (p.endsWith(SST_PATH)) return give(sst);
    return give({});
  });
  vi.stubGlobal('fetch', fetchSpy);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

let loc = '';
let nav: NavigateFunction;
function Probe() { const l = useLocation(); loc = l.pathname + l.search; nav = useNavigate(); return null; }
const flush = () => act(async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0)); });
async function open(url: string) {
  render(
    <MemoryRouter initialEntries={[url]}>
      <Probe />
      <SepaViewGate strict={<div data-testid="strict-page">STRICT</div>} />
    </MemoryRouter>);
  await flush();
}
const pick = async (v: string) => { fireEvent.click(screen.getByTestId(`sepa-view-${v}`)); await flush(); };
const go = async (n: number) => { act(() => nav(n)); await flush(); };

const BODY: Record<string, string> = { strict: 'strict-page', short_term: 'sst-view', antonacci: 'ant-view' };
/** Three buttons, exactly one pressed, and only the pressed one's content on the page. */
function showing(v: string) {
  const btns = Array.from(document.querySelectorAll('.sepa-view-switch button'));
  expect(btns.map((b) => b.textContent)).toEqual(['Strict 8/8', 'SEPA Short Term', 'Antonacci']);
  expect(btns.filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.getAttribute('data-testid'))).toEqual([`sepa-view-${v}`]);
  for (const [k, id] of Object.entries(BODY)) expect([k, screen.queryByTestId(id) !== null]).toEqual([k, k === v]);
}

describe('which view opens', () => {
  it('bare /sepa: the three buttons, strict picked, and neither other view is read', async () => {
    await open('/sepa');
    showing('strict');
    expect([asked(ANTONACCI_PATH), asked(SST_PATH)]).toEqual([0, 0]);
  });
  it.each(['short_term', 'antonacci'])('?view=%s opens that view, keeps the address, and opens it again after a reload', async (v) => {
    const url = `/sepa?view=${v}`;
    await open(url);
    showing(v);
    expect(loc).toBe(url);
    cleanup();
    await open(loc);
    showing(v);
    expect(loc).toBe(url);
  });
  it.each(['nonsense', 'ANTONACCI', 'short-term', ''])('N: ?view=%s is strict, with all three buttons', async (v) => {
    await open(`/sepa?view=${v}`);
    showing('strict');
  });
  it('N: nothing stored in the browser hides or picks a view', async () => {
    for (const k of ['sepa_view', 'sepa_short_term_filters_v1', 'view']) localStorage.setItem(k, 'antonacci');
    await open('/sepa');
    showing('strict');
  });
});

describe('switching', () => {
  it('writes the address; back and forward walk the views', async () => {
    await open('/sepa');
    await pick('antonacci');
    expect(loc).toBe('/sepa?view=antonacci');
    await pick('short_term');
    expect(loc).toBe('/sepa?view=short_term');
    showing('short_term');
    await go(-1);
    expect(loc).toBe('/sepa?view=antonacci');
    showing('antonacci');
    await go(-1);
    expect(loc).toBe('/sepa');
    showing('strict');
    await go(1);
    showing('antonacci');
  });
  it('N: tapping the picked view adds no step to the history', async () => {
    await open('/sepa');
    await pick('antonacci');
    await pick('antonacci');
    await go(-1);
    showing('strict');
  });
  it('the controls are plain buttons in the tab order, named as a group', async () => {
    await open('/sepa');
    expect(screen.getByRole('group', { name: 'SEPA view' })).toBeTruthy();
    for (const b of Array.from(document.querySelectorAll<HTMLButtonElement>('.sepa-view-switch button'))) {
      expect([b.tagName, b.type, b.disabled, b.tabIndex]).toEqual(['BUTTON', 'button', false, 0]);
      b.focus();
      expect(document.activeElement).toBe(b);
      expect(fireEvent.keyDown(b, { key: 'Enter' })).toBe(true);      // not swallowed: the browser's own Enter clicks it
    }
  });
  it.each([['antonacci', 'ant-view', 'sepa-antonacci'], ['short_term', 'sst-view', 'sepa-short-term']])(
    'a ticker opened from %s carries the view back', async (v, box, from) => {
      await open('/sepa');
      await pick(v);
      const hrefs = Array.from(screen.getByTestId(box).querySelectorAll('a[href^="/sepa/"]')).map((a) => a.getAttribute('href')!);
      expect(hrefs.length).toBeGreaterThan(0);
      for (const h of hrefs) {
        const q = new URLSearchParams(h.split('?')[1]);
        expect([q.get('from'), q.get('from_q')]).toEqual([from, `view=${v}`]);
      }
    });
});

describe('Antonacci says its own state', () => {
  const words = () => screen.getByTestId('ant-view').textContent!;
  it('N: off: the off words, not strict, not an error, and one read only', async () => {
    ant = { body: ANT.off };
    await open('/sepa');
    await pick('antonacci');
    showing('antonacci');
    expect(screen.getByTestId('ant-off').textContent).toBe(ANT_OFF_WORDS);
    expect(words()).not.toContain(ANT_LOAD_ERROR);
    expect(fetchSpy.mock.calls.filter((c) => String(c[0]).includes(ANTONACCI_PATH))).toHaveLength(1);
  });
  it.each([['a failed read', { reject: true }, 'network down'], ['HTTP 503', { status: 503 }, 'HTTP 503'],
    ['a served error', { body: { state: 'error', reason: 'no scan on file' } }, 'no scan on file']] as [string, Served, string][])(
    'N: %s: the error and its reason; Try again recovers', async (_n, a, reason) => {
      ant = a;
      await open('/sepa');
      await pick('antonacci');
      showing('antonacci');
      expect(screen.getByTestId('ant-error').textContent).toContain(reason);
      expect(screen.queryByTestId('ant-off')).toBeNull();
      ant = { body: ANT.good };
      fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
      await flush();
      expect(screen.getByTestId('ant-cards')).toBeTruthy();
    });
  it('N: no answer yet: loading, on a tap and on a deep link; never strict, off or error', async () => {
    ant = { pending: true };
    for (const url of ['/sepa', '/sepa?view=antonacci']) {
      await open(url);
      if (url === '/sepa') await pick('antonacci');
      showing('antonacci');
      expect(screen.getByTestId('ant-loading')).toBeTruthy();
      expect(screen.queryByTestId('ant-off') ?? screen.queryByTestId('ant-error')).toBeNull();
      cleanup();
    }
  });
  it('on: the board', async () => {
    await open('/sepa?view=antonacci');
    showing('antonacci');
    expect(screen.getByTestId('ant-cards')).toBeTruthy();
    expect(screen.queryByTestId('ant-loading')).toBeNull();
  });
});

describe('SEPA Short Term says its own state (it has no off switch)', () => {
  it('N: a failed read: the error; Try again recovers', async () => {
    sst = { status: 500 };
    await open('/sepa');
    await pick('short_term');
    showing('short_term');
    expect(screen.getByTestId('sst-error').textContent).toContain(LOAD_ERROR_WORDS);
    sst = { body: SST.correction };
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await flush();
    expect(screen.queryByTestId('sst-error')).toBeNull();
    expect(screen.getByTestId('sst-headline')).toBeTruthy();
  });
  it('N: no answer yet: loading', async () => {
    sst = { pending: true };
    await open('/sepa?view=short_term');
    showing('short_term');
    expect(screen.getByTestId('sst-loading')).toBeTruthy();
  });
  it('N: the server still building: the building words', async () => {
    sst = { body: { state: 'warming', view: 'short_term', sections: null } };
    await open('/sepa?view=short_term');
    showing('short_term');
    expect(screen.getByTestId('sst-warming').textContent).toBe(WARMING_WORDS);
  });
  it('N: Antonacci off or down changes nothing here', async () => {
    for (const a of [{ body: ANT.off }, { reject: true }]) {
      ant = a;
      await open('/sepa?view=short_term');
      showing('short_term');
      expect(screen.getByTestId('sst-headline')).toBeTruthy();
      cleanup();
    }
  });
});
