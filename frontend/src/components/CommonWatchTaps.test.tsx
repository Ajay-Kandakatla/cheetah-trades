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

async function css(file = 'commonWatch'): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));   // eslint-disable-line @typescript-eslint/no-explicit-any
  const fs = mod?.default || mod;
  return fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/styles/${file}.css`, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');   // eslint-disable-line @typescript-eslint/no-explicit-any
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

describe('the tickers and their controls at 430 px (2026-12-26)', () => {
  const phone = async (file: string) => { const all = await css(file); return all.slice(all.indexOf('@media (max-width: 640px)')).replace(/^[^{]*\{/, ''); };
  it('the ticker, "show card" and the row\'s chart button are 40 px tall', async () => {
    const tall = selectors(`${await phone('commonWatch')}${await phone('symbolLink')}`, /min-height: 40px/).join(',').split(',').map((x) => x.trim());
    for (const c of ['.cw-slot-go', '.cw-row-open', 'a.tk-link.sym-link--tap', '.sym-go']) expect(tall).toContain(c);
  });
  it('the ticker is 40 px wide too, however short it is; NEGATIVE: only on the Watch List and only on a phone', async () => {
    const all = await css('symbolLink');
    const wide = selectors(await phone('symbolLink'), /min-width: 40px/);
    expect(wide).toEqual(['.cw-board a.tk-link.sym-link--tap', '.sym-go']);
    expect(selectors(all.slice(0, all.indexOf('@media (max-width: 640px)')), /min-width/)).toEqual([]);
    const a = (box: string) => {
      const d = document.createElement('div');
      d.innerHTML = `<div class="${box}"><a class="tk-link sym-link sym-link--tap">F</a></div>`;
      return d.querySelector('a')!.matches(wide.join(','));
    };
    expect([a('cw-board'), a('gg-pot-line'), a('mono')]).toEqual([true, false, false]);
  });
  it('a name chip adds no padding above or below its 40 px link on a phone; NEGATIVE: a wide screen keeps the padding', async () => {
    const all = await css('gajjalaWatch');
    const pads: Record<string, string> = {};   // the last rule that names .ggw-ptk wins: same selector, same weight
    const read = (text: string) => {
      for (const m of text.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
        if (m[1].trim() !== '.ggw-ptk') continue;
        const all4 = /padding: (\S+)/.exec(m[2]);
        if (all4) pads.top = pads.bottom = all4[1];
        for (const side of ['top', 'bottom']) { const one = new RegExp(`padding-${side}: ([^;\\s]+)`).exec(m[2]); if (one) pads[side] = one[1]; }
      }
      return { ...pads };
    };
    const media = /@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}/g;
    expect(read(all.replace(media, ''))).toEqual({ top: '0.15rem', bottom: '0.15rem' });
    delete pads.top; delete pads.bottom;
    const onPhone = all.replace(media, (b) => (b.startsWith('@media (max-width: 640px)') ? b.replace(/^[^{]*\{/, '').replace(/\}$/, '') : ''));
    expect(read(onPhone)).toEqual({ top: '0', bottom: '0' });
  });
  it('NEGATIVE: the ticker link brings no colour, size or weight of its own, and is underlined only on hover and focus', async () => {
    const all = await css('symbolLink');
    expect(selectors(all, /color: inherit; font: inherit;/, /text-decoration: none/)).toEqual(['a.tk-link.sym-link']);
    expect(selectors(all, /text-decoration: underline/)).toEqual(['a.tk-link.sym-link:hover, a.tk-link.sym-link:focus-visible']);
  });
});
