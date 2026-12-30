/* Antonacci card — package E 2026-12-25: the timing tab asks with the board's industry filter, and the channel stop is
 * named "channel stop, display only" beside SST's trade stop. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { AntonacciCard } from './AntonacciCard';
import { cssProblems } from '../test/antonacciCss';

const card = FX.good.cards[0] as any;
const chart = (FX.good.charts as any).CART;
const flush = () => act(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0)); });
let urls: string[] = [];
beforeEach(() => {
  urls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    if (String(u).includes('/sepa/antonacci/')) urls.push(String(u));
    return { ok: true, status: 200, json: async () => ({ state: 'off' }) } as unknown as Response;
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
async function open(props: { industryFilter?: boolean } = {}) {
  render(<MemoryRouter><AntonacciCard card={card} chart={chart} {...props} /></MemoryRouter>);
  fireEvent.click(screen.getByTestId('ant-tab-timing-CART'));
  await flush();
}

describe('AntonacciCard', () => {
  it('a card shown with the filter on asks for its timing with the filter on', async () => {
    await open({ industryFilter: true });
    expect(urls).toEqual([expect.stringMatching(/\/timing\/CART\?industry_filter=true$/)]);
  });
  it('N: the default card sends no filter', async () => {
    await open();
    expect(urls).toEqual([expect.stringMatching(/\/timing\/CART$/)]);
  });
  it('the daily tab names both stops, each with its own price', () => {
    render(<MemoryRouter><AntonacciCard card={card} chart={chart} /></MemoryRouter>);
    const head = screen.getByTestId('ant-chart-CART-header').textContent ?? '';
    expect(head).toContain('SST stop 55.59');
    expect(head).toContain('channel stop, display only: 56.00');
    const leg = screen.getByTestId('ant-chart-CART-legend');
    expect(leg.querySelector('[data-key="channel_stop"]')!.textContent).toMatch(/^channel stop, display only: .*NOT the trade stop/);
    expect(leg.querySelector('[data-key="sst_stop"]')!.textContent).toMatch(/the trade stop/);
  });
});

describe('the state pill over the face (2026-12-29)', () => {
  const show = (over: object = {}) => render(<MemoryRouter><AntonacciCard card={{ ...card, ...over }} chart={chart} /></MemoryRouter>);
  const pill = () => { const p = screen.getByTestId('ant-card-pill'); return [p.textContent, p.dataset.antTone, p.hasAttribute('data-solid')]; };
  it.each([
    ['buy_ready', ['Buy-ready', 'good', true]], ['ready', ['Setup ready', 'good', false]],
    ['watch', ['State not known', 'none', false]], ['', ['State not known', 'none', false]], [undefined, ['State not known', 'none', false]],
  ])('state %s; N: an unknown one is never green', (state, want) => {
    show({ state });
    expect(pill()).toEqual(want);
    expect(screen.getByTestId('ant-card-CART').getAttribute('data-ant-tone')).toBe(want[1]);
  });
  it('the served last close is beside it; N: a missing one is n/a, never 0', () => {
    show();
    expect(screen.getByTestId('ant-card-close').textContent).toBe('Close 56.50');
    for (const bad of [null, undefined, NaN]) { cleanup(); show({ last_close: bad }); expect(screen.getByTestId('ant-card-close').textContent).toBe('Close n/a'); }
  });
  it('the head comes first, then the six served lines, word for word', () => {
    show({ also: [] });
    const box = screen.getByTestId('ant-card-CART');
    expect(Array.from(box.children).slice(0, 2).map((x) => x.getAttribute('data-testid'))).toEqual(['ant-card-head', 'ant-face']);
    expect(Array.from(screen.getByTestId('ant-face').children).map((x) => x.textContent)).toEqual(card.face);
  });
  it('line 5 has an amber edge only while the deal is not checked', () => {
    const edges = () => Array.from(screen.getByTestId('ant-face').children).map((x) => x.getAttribute('data-ant-tone'));
    show();
    expect(edges()).toEqual([null, null, null, null, null, null]);
    for (const ok of [false, undefined, 'yes']) { cleanup(); show({ deal: { ...card.deal, ok } }); expect(edges()).toEqual([null, null, null, null, 'warn', null]); }
  });
  it('the sheet breaks no rule', () => { expect(cssProblems('antonacciLists.css')).toEqual([]); });
});
