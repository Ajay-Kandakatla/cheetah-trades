/* 👀 Common Watch on a phone (2026-12-26, layout L7): every button, link and menu row in Luk's own chart head is a 40 px tap.
 * That head is the shared 👀 Watch tile's, so the page's stylesheet sizes it. The REAL chart is drawn here: a control the
 * rules miss, or a new one, fails. jsdom has no layout, so the rules are matched, not measured. Bars are invented. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => true }));
import { CommonWatchChart } from './CommonWatchChart';

const BARS = Array.from({ length: 6 }, (_, i) => ({ t: `2026-12-28 09:${30 + i * 5}`, o: 4, h: 4.2, l: 3.9, c: 4.1, v: 1000 }));
const TILE = {
  symbol: 'AAAA', href: '/sepa/AAAA', setup: 's', state: 'forming', state_label: 'forming', bars5: BARS, curves5: [], lines: [], markers: [],
  chart: { tf: '5m', label: '5-min', default_tf: '5m', options: [{ tf: '1d', label: 'Daily' }, { tf: '5m', label: '5-min' }], order: ['1d', '5m'], legend: [] },
};

async function css(): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));   // eslint-disable-line @typescript-eslint/no-explicit-any
  const fs = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/styles/commonWatch.css`, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');   // eslint-disable-line @typescript-eslint/no-explicit-any
}
/** The selectors of the rules in `text` whose body matches every pattern. */
const selectors = (text: string, ...want: RegExp[]) => [...text.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
  .filter((m) => want.every((w) => w.test(m[2]))).map((m) => m[1].trim());

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (u: string) => ({
    ok: true, status: 200, json: async () => (String(u).includes('/common-watch/chart/') ? { state: 'ok', symbol: 'AAAA', payload: TILE } : {}),
  })));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('Luk chart head at 430 px', () => {
  it('every control that shows is 40 px tall, and 40 px wide unless it is a menu row', async () => {
    const all = await css();
    const phone = all.slice(all.indexOf('@media (max-width: 640px)')).replace(/^[^{]*\{/, '');
    const tall = selectors(phone, /min-height: 40px/).join(',');
    const wide = selectors(phone, /min-height: 40px/, /min-width: 40px/).join(',');
    const gone = selectors(all, /display: none/).filter((s) => s.startsWith('.cw-chart ')).join(',');
    render(
      <MemoryRouter><div className="cw-board">
        <CommonWatchChart symbol="AAAA" stamp="a" state="armed" chart={{
          kind: 'luk_tile', url: '/chart-maps/common-watch/chart/luk/AAAA?setup=s', frame: '5m', frame_label: '5-min', params: {},
        }} />
      </div></MemoryRouter>);
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    fireEvent.click(screen.getByTestId('luk-frames-AAAA').querySelector('button')!);
    const chart = screen.getByTestId('cw-chart-AAAA');
    const taps = [...chart.querySelectorAll('button, a')].filter((e) => !e.matches(gone));
    expect(taps.map((e) => e.textContent).join(' ')).toMatch(/SEPA page.*5-min.*TV.*Yahoo/);      // the head was really drawn
    for (const e of taps) expect(e.matches(wide), e.outerHTML.slice(0, 160)).toBe(true);
    const rows = [...chart.querySelectorAll('label')];
    expect(rows.length).toBeGreaterThan(1);
    for (const e of rows) expect(e.matches(tall), e.outerHTML.slice(0, 160)).toBe(true);
  });
});
