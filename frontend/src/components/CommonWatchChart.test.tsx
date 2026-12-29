/* 👀 Common Watch: one card's chart (2026-12-26, common_watch build contract §4, §8 traps 28 and 8). The chart components
 * are the strategies' own (tested in their own files); here only which one draws, when it asks, and what a fault says. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';

const S = vi.hoisted(() => ({ crash: false, view: true }));
vi.mock('./PatternChart', () => ({
  PATTERN_CHART_VIEW_W: 620,
  PatternChart: ({ tile }: any) => {   // eslint-disable-line @typescript-eslint/no-explicit-any
    if (S.crash) throw new Error('boom');
    return <div data-testid="pc" data-marks={(tile.markers || []).map((m: any) => m.label).join(',')} data-n={tile.bars.length} />;   // eslint-disable-line @typescript-eslint/no-explicit-any
  },
}));
vi.mock('./SstRuleChart', () => ({
  SST_CHART_VIEW: { desktop: { w: 620, h: 300 }, phone: { w: 430, h: 280 } },
  SstRuleChart: ({ rule, symbol }: { rule: string; symbol: string }) => <div data-testid="sst">{rule} {symbol}</div>,
}));
vi.mock('./LukCardChart', () => ({ LukCardChart: ({ tile }: any) => <div data-testid="luk" data-marks={tile.markers.map((m: any) => m.label).join(',')} /> }));   // eslint-disable-line @typescript-eslint/no-explicit-any
vi.mock('../hooks/useInView', () => ({ CARD_CHART_PRELOAD_MARGIN: '400px 0px', useInView: () => S.view }));
import { CommonWatchChart } from './CommonWatchChart';
import type { CwState } from '../lib/commonWatch';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const BARS = Array.from({ length: 3 }, (_, i) => ({ t: `2026-12-2${i + 1}`, o: 1, h: 2, l: 1, c: 2, v: 5 }));
const tile = (extra: Any = {}) => ({ symbol: 'AAAA', bars: BARS, bands: [], lines: [], markers: [], ...extra });
const ref = (kind: string, more: Any = {}) => ({
  kind, url: `/chart-maps/common-watch/chart/x/AAAA?setup=s`, frame: '1D', frame_label: 'Daily', params: {}, ...more,
});
const GG = { state: 'ok', symbol: 'AAAA', frames: ['15m', '5m', '1m'].map((tf) => ({ tf, label: `${tf} words`, tile: tile({ markers: [{ date: '2026-12-21', kind: 'buy', label: 'A+' }] }) })) };
let reply: Any; let asked: string[];
const settle = () => act(async () => { await Promise.resolve(); await new Promise((r) => setTimeout(r, 5)); });
const show = (chart: Any, more: { stamp?: string; state?: CwState } = {}) => (
  <CommonWatchChart chart={chart} symbol="AAAA" stamp={more.stamp ?? 'a'} state={more.state ?? 'armed'} />
);

beforeEach(() => {
  S.crash = false; S.view = true; asked = [];
  reply = { state: 'ok', symbol: 'AAAA', payload: tile({ curves: [{ tone: 'meanrev', label: '25-day average', values: [1, 1, 1] }] }) };
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    asked.push(String(u).replace(/^https?:\/\/[^/]+/, ''));
    if (reply instanceof Error) throw reply;
    return typeof reply === 'number' ? { ok: false, status: reply, json: async () => ({}) } : { ok: true, json: async () => reply };
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('which chart', () => {
  it('daily: one read, the frame word, the curve named', async () => {
    render(show(ref('daily')));
    expect(screen.getByTestId('cw-frame').textContent).toBe('Daily');    // printed while the chart still loads
    await settle();
    expect(screen.getByTestId('pc').dataset.n).toBe('3');
    expect(screen.getByText('25-day average')).toBeTruthy();
    expect(asked).toEqual(['/chart-maps/common-watch/chart/x/AAAA?setup=s']);
  });
  it('daily: a payload that wraps its tile is read too', async () => {
    reply = { state: 'ok', symbol: 'AAAA', payload: { tile: tile() } };
    render(show(ref('daily')));
    await settle();
    expect(screen.getByTestId('pc')).toBeTruthy();
  });
  it('Gajjala: 5-min first, 1-min and 15-min a tap away', async () => {
    reply = { state: 'ok', symbol: 'AAAA', payload: GG };
    render(show(ref('gg_frames', { frame: '5m', frame_label: '5-min' })));
    await settle();
    /* 2026-12-28: the frame buttons only; the EMA chips under the chart are buttons too */
    expect(within(screen.getByTestId('cw-frame')).getAllByRole('button').map((b) => b.textContent)).toEqual(['5-min', '1-min', '15-min']);
    expect(screen.getByTestId('ggw-frame-AAAA-5m')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: '15-min' }));
    expect(screen.getByTestId('ggw-frame-AAAA-15m')).toBeTruthy();
    expect(screen.queryByTestId('ggw-frame-AAAA-5m')).toBeNull();
  });
  it('Minervini draws its rule chart and asks nothing here', async () => {
    render(show(ref('sst', { url: '/sepa/short-term/chart/SST-5W/AAAA', params: { rule: 'SST-5W' }, frame_label: 'Weekly' })));
    await settle();
    expect(screen.getByTestId('sst').textContent).toBe('SST-5W AAAA');
    expect(screen.getByTestId('cw-frame').textContent).toBe('Weekly');
    expect(asked).toEqual([]);
  });
  it('Antonacci asks its own stock route', async () => {
    reply = { state: 'off' };
    render(show(ref('antonacci', { url: '/sepa/antonacci/stock/AAAA' })));
    await settle();
    expect(asked).toEqual(['/sepa/antonacci/stock/AAAA']);
  });
  it('the long notes of a strategy chart are closed until tapped; a plain chart has no such button', async () => {
    const r = render(show(ref('sst', { url: '/sepa/short-term/chart/SST-5W/AAAA', params: { rule: 'SST-5W' }, frame_label: 'Weekly' })));
    await settle();
    expect(screen.getByTestId('cw-own-AAAA').dataset.words).toBe('0');
    fireEvent.click(screen.getByRole('button', { name: 'AAAA Chart notes' }));
    expect(screen.getByTestId('cw-own-AAAA').dataset.words).toBe('1');
    r.unmount();
    render(show(ref('daily')));
    await settle();
    expect(screen.queryByRole('button', { name: 'AAAA Chart notes' })).toBeNull();
  });
  it('the ids the stylesheet closes are the ones those charts carry, and the frame line is not one of them', async () => {
    const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };      // no node types in this project (BnfDipTab.fixture.test)
    const fs = await import(/* @vite-ignore */ NODE.fs), path = await import(/* @vite-ignore */ NODE.path);
    const here = path.dirname((await import(/* @vite-ignore */ NODE.url)).fileURLToPath(import.meta.url));
    const read = (f: string): string => fs.readFileSync(path.resolve(here, '..', f), 'utf8');
    const css = read('styles/commonWatch.css'), sst = read('components/SstRuleChart.tsx'), ant = read('components/AntonacciCard.tsx');
    for (const id of ['facts', 'notes', 'missing']) {
      expect(css).toContain(`[data-testid="sst-rule-chart-${id}"]`);
      expect(sst).toContain(`data-testid="sst-rule-chart-${id}"`);
    }
    expect(sst).toContain('data-testid="sst-rule-chart-legend"');
    for (const id of ['-legend', '-role']) { expect(css).toContain(`[data-testid$="${id}"]`); expect(ant).toContain('`${testid}' + id + '`'); }
    expect(css).not.toContain('sst-rule-chart-frame');
  });
  it('NEGATIVE: an unknown kind, no chart, or a url outside the route draws words and asks nothing', async () => {
    for (const c of [ref('new'), null, ref('daily', { url: '/portfolio/x' })]) {
      const r = render(show(c));
      await settle();
      expect(r.container.textContent).toContain('No chart for this row');
      r.unmount();
    }
    expect(asked).toEqual([]);
  });
});

describe('when it asks', () => {
  it('nothing until the card is near the window', async () => {
    S.view = false;
    const r = render(show(ref('daily')));
    await settle();
    expect(asked).toEqual([]);
    expect(screen.getByTestId('cw-frame').textContent).toBe('Daily');
    S.view = true;
    r.rerender(show(ref('daily'), { stamp: 'b' }));
    await settle();
    expect(asked).toHaveLength(1);
  });
  it('an unchanged row is not asked again; a new stamp is, and the old chart stays if that read fails', async () => {
    const r = render(show(ref('daily')));
    await settle();
    r.rerender(show(ref('daily')));
    await settle();
    expect(asked).toHaveLength(1);
    reply = 500;
    r.rerender(show(ref('daily'), { stamp: 'b' }));
    await settle();
    expect(asked).toHaveLength(2);
    expect(screen.getByTestId('pc')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('HTTP 500');
  });
});

describe('A+ on a chart follows the row', () => {
  it.each(['gg_frames', 'luk_tile'])('%s: the mark goes when the row is no longer confirmed', async (kind) => {
    const marks = () => (screen.queryByTestId('luk') ?? screen.getByTestId('pc')).dataset.marks;
    reply = { state: 'ok', symbol: 'AAAA', payload: kind === 'gg_frames' ? GG : {
      ...tile({ markers: [{ date: '2026-12-21', kind: 'buy', label: 'A+ (shadow)' }] }),
      chart: { tf: '5m', options: [{ tf: '5m', label: '5-min' }], markers: [] } } };
    const c = ref(kind, { frame: '5m', frame_label: '5-min' });
    const r = render(show(c, { state: 'confirmed' }));
    await settle();
    expect(marks()).toContain('A+');
    r.rerender(show(c, { state: 'missed' }));
    await settle();
    expect(marks()).toBe('entry');
    expect(asked).toHaveLength(2);
  });
});

describe('a fault stays on its own card', () => {
  it.each([
    ['HTTP 404', 404, 'HTTP 404'], ['the network', new Error('down'), 'down'], ['a served error', { state: 'error', reason: 'OSError' }, 'OSError'],
    ['another name', { state: 'ok', symbol: 'ZZZZ', payload: {} }, 'not for this name'], ['junk', 'x', 'not a chart answer'],
  ])('%s', async (_n, r, words) => {
    reply = r;
    render(<>{show(ref('daily'))}<div data-testid="next" /></>);
    await settle();
    expect(screen.getByRole('alert').textContent).toContain(words);
    expect(screen.getByTestId('next')).toBeTruthy();
    reply = { state: 'ok', symbol: 'AAAA', payload: tile() };
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    await settle();
    expect(screen.getByTestId('pc')).toBeTruthy();
  });
  it('no bars on file is not a fault: the served words, no alert', async () => {
    reply = { state: 'empty', symbol: 'AAAA', reason: 'no daily bars on file', payload: null };
    render(show(ref('daily')));
    await settle();
    expect(screen.getByText('no daily bars on file')).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
  });
  it('a chart that crashes while drawing says so and the page lives', async () => {
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {});
    S.crash = true;
    render(<>{show(ref('daily'))}<div data-testid="next" /></>);
    await settle();
    expect(screen.getByRole('alert').textContent).toBe('This chart could not be read');
    expect(screen.getByTestId('next')).toBeTruthy();
    quiet.mockRestore();
  });
});
