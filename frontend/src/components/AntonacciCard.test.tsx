/* Antonacci card — package E 2026-12-25: the timing tab asks with the board's industry filter, and the channel stop is
 * named "channel stop, display only" beside SST's trade stop. Negative cases marked N. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/antonacci_2026_12_24.json';
import { AntonacciCard } from './AntonacciCard';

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
