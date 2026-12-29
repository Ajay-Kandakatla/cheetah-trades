/* Ajay's Watch List, the acceptance checks on the page side (2026-12-29). Nothing of the store, the button or the section is a
 * mock: a small server holds his list. NEGATIVES: a failed add draws no row; nothing is asked on a timer, twice at once, or
 * after the section is gone. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { CommonWatchMine } from './CommonWatchMine';
import { GgWatchButton } from './GgWatchButton';
import patternChart from './PatternChart.tsx?raw';
import supportLevels from './SupportLevels.tsx?raw';
import sepaPage from '../pages/SepaCandidate.tsx?raw';
import { CW_MINE_PATH, CW_MINE_TITLE } from '../lib/cwMine';
import { GGW_LIST_PATH, GGW_SAVE_FAILED, resetGgwList } from '../lib/ggWatchList';

let his: string[];                                            // the server's list, oldest first
let asked: string[];
let post: null | (() => unknown);                             // null = the server saves
let hold: Promise<unknown> | null;                            // a list read that waits
const ok = (body: unknown) => ({ ok: true, status: 200, json: async () => body });

function server(u: string, init?: RequestInit): unknown {
  const path = u.replace(/^.*(?=\/chart-maps)/, ''), method = init?.method ?? 'GET';
  asked.push(`${method} ${path}`);
  if (path === CW_MINE_PATH) {
    return ok({
      state: 'ok', title: CW_MINE_TITLE, count: his.length, max: 18, rows: [...his].reverse().map((symbol) => ({ symbol, added_at: null })),
      words: { empty: 'No names yet.', remove_label: '✕', remove_title: 'Remove {sym}', chart_label: 'Chart', info: [] },
    });
  }
  if (path === GGW_LIST_PATH) {
    return ok({ state: 'ok', symbols: [...his], max: 18, full: false, full_text: null, labels: { add: '➕ Watch', remove: '➖ Watch', add_title: 'Add {sym}', remove_title: 'Take {sym} off' } });
  }
  if (method === 'POST' && post) return post();
  const symbol = path.slice(GGW_LIST_PATH.length + 1);
  his = his.filter((s) => s !== symbol);
  if (method === 'POST') his = [...his, symbol];
  return ok({ state: method === 'POST' ? 'added' : 'removed', symbols: [...his], symbol, text: 'done' });
}

let shown: DocumentVisibilityState;
beforeEach(() => {
  his = ['OMH', 'NVDA']; asked = []; post = null; hold = null; shown = 'visible';
  resetGgwList();
  vi.useFakeTimers();
  vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {}, removeItem: () => {} });
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => shown });
  vi.stubGlobal('fetch', vi.fn(async (u: string, init?: RequestInit) => {
    const a = server(String(u), init);
    if (hold && String(u).endsWith(GGW_LIST_PATH)) await hold;
    return a;
  }));
});
afterEach(() => {
  cleanup(); resetGgwList(); vi.useRealTimers(); vi.unstubAllGlobals();
  delete (document as unknown as Record<string, unknown>).visibilityState;
});

const flush = async () => { for (let i = 0; i < 5; i += 1) await act(async () => { await vi.advanceTimersByTimeAsync(0); }); };
const names = () => screen.queryAllByTestId(/^cw-mine-row-/).map((e) => e.dataset.testid!.replace('cw-mine-row-', ''));
const lists = () => asked.filter((a) => a === `GET ${GGW_LIST_PATH}`).length;
const button = (s: string) => screen.getByTestId(`ggw-card-btn-${s}`);
const come = async (how: 'visibilitychange' | 'focus') => {
  act(() => { if (how === 'focus') window.dispatchEvent(new Event('focus')); else document.dispatchEvent(new Event('visibilitychange')); });
  await flush();
};
/** The section, and a ➕ in a tree of its own: any other page's card. */
async function open(other?: string) {
  if (other) render(<GgWatchButton symbol={other} />);
  const r = render(<MemoryRouter><CommonWatchMine tick="t" renderChart={() => null} /></MemoryRouter>);
  await flush();
  expect(names()).toEqual(['NVDA', 'OMH']);
  asked = [];
  return r;
}

describe('any ➕ feeds the list', () => {
  it('a button outside the Watch List puts the name on top at once, with no reload; a second tap takes it off', async () => {
    await open('AMD');
    expect(screen.getByTestId('cw-mine').contains(button('AMD'))).toBe(false);
    fireEvent.click(button('AMD'));
    await flush();
    expect(asked[0]).toBe(`POST ${GGW_LIST_PATH}/AMD`);
    expect(names()).toEqual(['AMD', 'NVDA', 'OMH']);
    expect(button('AMD')).toHaveTextContent('➖ Watch');
    fireEvent.click(button('AMD'));
    await flush();
    expect(names()).toEqual(['NVDA', 'OMH']);
  });
  it('survives a hard refresh: a fresh page reads it back', async () => {
    const r = await open('AMD');
    fireEvent.click(button('AMD'));
    await flush();
    r.unmount(); cleanup(); resetGgwList();
    render(<MemoryRouter><CommonWatchMine tick="t" renderChart={() => null} /></MemoryRouter>);
    await flush();
    expect(names()).toEqual(['AMD', 'NVDA', 'OMH']);
  });
  it('the ticker chart has the button: PatternChart draws it when not chartOnly, and the SEPA page\'s chart is not', () => {
    const at = patternChart.indexOf('  if (chartOnly) {');
    expect(at).toBeGreaterThan(0);
    const only = patternChart.slice(at, patternChart.indexOf('\n  }\n', at));
    expect(only).toMatch(/return/);
    expect(only).not.toContain('<GgWatchButton');
    expect(patternChart.slice(at + only.length).split('<GgWatchButton symbol={tile.symbol} />')).toHaveLength(2);
    expect(sepaPage).toMatch(/<SupportLevels\s/);
    const code = supportLevels.replace(/\/\*[\s\S]*?\*\//g, '');
    expect(code).toMatch(/<PatternChart tile=/);
    expect(code).not.toMatch(/\bchartOnly\b/);
  });
});

describe('a failed add', () => {
  const FAULTS: [string, () => unknown, string][] = [
    ['the network', () => Promise.reject(new Error('down')), GGW_SAVE_FAILED],
    ['HTTP 500', () => ({ ok: false, status: 500, json: async () => ({}) }), GGW_SAVE_FAILED],
    ['a served error', () => ok({ state: 'error', symbols: [], text: 'served words' }), 'served words'],
  ];
  it.each(FAULTS)('NEGATIVE: %s: no row, the ➕ stays, the reason is on the card; a later add works', async (_n, bad, words) => {
    await open('AMD');
    post = bad;
    fireEvent.click(button('AMD'));
    await flush();
    expect(names()).toEqual(['NVDA', 'OMH']);
    expect(button('AMD')).toHaveTextContent('➕ Watch');
    expect(button('AMD')).toBeEnabled();
    expect(screen.getByTestId('ggw-card-msg-AMD')).toHaveTextContent(words);
    post = null;
    fireEvent.click(button('AMD'));
    await flush();
    expect(names()).toEqual(['AMD', 'NVDA', 'OMH']);
    expect(screen.queryByTestId('ggw-card-msg-AMD')).toBeNull();
  });
});

describe('another device', () => {
  it.each(['visibilitychange', 'focus'] as const)('%s: a name added there appears, one removed there leaves, with no reload', async (how) => {
    await open();
    his = ['NVDA', 'CRML'];
    await come(how);
    expect(lists()).toBe(1);
    expect(names()).toEqual(['CRML', 'NVDA']);
  });
  it('NEGATIVE: leaving the page asks nothing', async () => {
    await open();
    shown = 'hidden';
    await come('visibilitychange');
    expect(asked).toEqual([]);
  });
  it('NEGATIVE: ten minutes on the page ask nothing', async () => {
    await open();
    his = ['NVDA'];
    await act(async () => { await vi.advanceTimersByTimeAsync(600_000); });
    expect(asked).toEqual([]);
    expect(names()).toEqual(['NVDA', 'OMH']);                 // so it is not live: the next focus brings it
  });
  it('NEGATIVE: one read at a time', async () => {
    await open();
    let go!: () => void;
    hold = new Promise<void>((r) => { go = r; });
    await come('visibilitychange'); await come('focus'); await come('focus');
    expect(lists()).toBe(1);
    hold = null;
    go();
    await flush();
    expect(lists()).toBe(1);
    await come('focus');
    expect(lists()).toBe(2);
  });
  it('NEGATIVE: the listeners go with the section', async () => {
    const r = await open();
    r.unmount();
    await come('visibilitychange'); await come('focus');
    expect(asked).toEqual([]);
  });
});
