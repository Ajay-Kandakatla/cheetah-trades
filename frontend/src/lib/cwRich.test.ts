/* 👀 Watch List: which view, which answer, which frame (2026-12-29, watch_mine spec rev 2 §3.4). Bars are invented. */
import { describe, expect, it } from 'vitest';
import richSrc from '../components/CommonWatchRich.tsx?raw';
import bookSrc from '../components/CommonWatchBook.tsx?raw';
import hookSrc from '../hooks/useCwRich.ts?raw';
import libSrc from './cwRich.ts?raw';
import tilesSrc from './cwWatchTiles.ts?raw';
import {
  CW_BOOK_ON, CW_MINE_SOURCE, CW_RICH_WORDS, cwRichFrame, cwRichFromRoute, cwRichFromWatch, cwRichLoader, cwRichStart, cwRichUrl,
} from './cwRich';
import { parseGgw, type GgwRow } from './gajjalaWatch';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const ORDER = ['5m', '1m', '15m'];
const bars = (n: number) => Array.from({ length: n }, (_, i) => ({ t: `2026-12-29 10:0${i}`, o: 1, h: 2, l: 1, c: 2, v: 5 }));
const frame = (tf: string, n: number, more: Any = {}) => ({
  tf, label: tf, tile: { bars: bars(n), bands: [], lines: [{ price: 1, label: '💋 GG trigger', tone: 'trigger' }, { price: 1, label: '💋 stop', tone: 'stop' }], markers: [{ date: '2026-12-29 10:00', kind: 'buy', label: '🔀' }] }, ...more,
});
const payload = (more: Any = {}) => ({
  state: 'ok', symbol: 'AAAA', session: '2026-12-29', is_today: true, as_of_et: '10:05 ET', stale: false, text: null,
  frames: [frame('15m', 2), frame('5m', 3), frame('1m', 4)], levels: { state: 'ok', text: 'zone 1 to 2' }, ...more,
});
const route = (more: Any = {}, p: Any = {}) => ({ state: 'ok', symbol: 'AAAA', reason: null, payload: payload(p), ...more });
const row = (more: Any = {}): GgwRow => {
  const p = parseGgw({ state: 'ok', rows: [{ symbol: 'AAAA', state: 'ok', text: null, as_of_et: '10:05 ET', frames: [frame('5m', 3)], levels: { state: 'ok', text: 'z' }, ...more }] });
  return (p as Any).rows[0];
};

describe('which view, which loader, which address', () => {
  it.each([['mine', 'rich'], ['gajjala', 'rich'], ['luk', 'own'], ['minervini', 'own'], ['antonacci', 'own'], ['growth', 'own'], ['stockfessor', 'own'], ['bnf', 'own'], ['', 'own']])(
    '%s opens on %s', (s, v) => { expect(cwRichStart(s)).toBe(v); });
  it('Gajjala always takes the route; his names the stored tile; the rest the route', () => {
    expect(cwRichLoader('gajjala', true)).toBe('route');
    expect(cwRichLoader('gajjala', false)).toBe('route');
    expect(cwRichLoader('mine', false)).toBe('watch');
    expect(cwRichLoader('luk', true)).toBe('watch');
    expect(cwRichLoader('luk', false)).toBe('route');
  });
  it('a Gajjala address keeps its setup; any other name asks the same route with none', () => {
    expect(cwRichUrl('AAAA', '/chart-maps/common-watch/chart/gajjala/AAAA?setup=vcp')).toBe('/chart-maps/common-watch/chart/gajjala/AAAA?setup=vcp&rich=1');
    expect(cwRichUrl('AAAA', '/chart-maps/common-watch/chart/gajjala/AAAA')).toBe('/chart-maps/common-watch/chart/gajjala/AAAA?rich=1');
    for (const u of [null, '/chart-maps/common-watch/chart/luk/BRK.B?setup=x', '/sepa/short-term/chart/SST-5W/BRK.B', 'https://x.test/chart/gajjala/BRK.B']) {
      expect(cwRichUrl('BRK.B', u)).toBe('/chart-maps/common-watch/chart/gajjala/BRK.B?rich=1');
    }
  });
});

describe('the route answer', () => {
  it('ok: frames, levels and the served stamps; another session is named', () => {
    const d = cwRichFromRoute(route(), 'aaaa');
    expect([d.state, d.frames.length, d.levels?.text, d.asOf, d.stale, d.fromSession]).toEqual(['ok', 3, 'zone 1 to 2', '10:05 ET', false, null]);
    expect(cwRichFromRoute(route({}, { is_today: false, session: '2026-12-28', stale: true }), 'AAAA')).toMatchObject({ fromSession: '2026-12-28', stale: true });
  });
  it('no bars is empty, with the served words', () => {
    expect(cwRichFromRoute({ state: 'empty', reason: 'no bars stored', payload: null }, 'AAAA')).toMatchObject({ state: 'empty', text: 'no bars stored' });
    expect(cwRichFromRoute(route({}, { frames: [frame('5m', 0)], text: 'nothing yet' }), 'AAAA')).toMatchObject({ state: 'empty', text: 'nothing yet' });
  });
  it.each<[string, unknown, string | null]>([
    ['null', null, null], ['a list', [], null], ['words', 'x', null], ['a served error', { state: 'error', reason: 'OSError' }, 'OSError'],
    ['a bad symbol', { state: 'bad_symbol', reason: 'Not a ticker' }, 'Not a ticker'], ['another name', route({ symbol: 'ZZZZ' }), null],
    ['another name inside', route({}, { symbol: 'ZZZZ' }), null], ['no payload', route({ payload: null }), null], ['owner only', { state: 'owner_only' }, null],
  ])('NEGATIVE: %s is an error, never empty', (_n, raw, text) => {
    expect(cwRichFromRoute(raw, 'AAAA')).toMatchObject({ state: 'error', text, frames: [] });
  });
});

describe('the stored tile', () => {
  it('his section keeps the lines and marks as served', () => {
    const r = row();
    const d = cwRichFromWatch(r, 'AAAA', CW_MINE_SOURCE);
    expect(d.frames).toBe(r.frames);
    expect(d.frames[0].tile.lines).toHaveLength(2);
    expect(d).toMatchObject({ state: 'ok', asOf: '10:05 ET', stale: false, fromSession: null });
  });
  it.each(['luk', 'minervini', 'gajjala', ''])('NEGATIVE: under "%s" no line and no mark of the old board', (source) => {
    const r = row();
    const d = cwRichFromWatch(r, 'AAAA', source);
    for (const f of d.frames) { expect(f.tile.lines).toEqual([]); expect(f.tile.markers).toEqual([]); expect(f.tile.bars).toHaveLength(3); }
    expect(r.frames[0].tile.lines).toHaveLength(2);           // the shared row is not changed
  });
  it('no row, no bars, another name', () => {
    expect(cwRichFromWatch(null, 'AAAA', 'mine')).toMatchObject({ state: 'empty', text: null });
    expect(cwRichFromWatch(row({ state: 'pending', text: 'reading', frames: [] }), 'AAAA', 'mine')).toMatchObject({ state: 'empty', text: 'reading' });
    expect(cwRichFromWatch(row({ text: 'reading', late_text: 'still reading', frames: [frame('1m', 0)] }), 'AAAA', 'mine')).toMatchObject({ state: 'empty', text: 'still reading' });
    expect(cwRichFromWatch(row(), 'ZZZZ', 'mine').state).toBe('error');
  });
});

describe('the frame on screen', () => {
  const at = (ns: Record<string, number>) => cwRichFromRoute(route({}, { frames: [...Object.entries(ns).map(([tf, n]) => frame(tf, n)), frame('60m', 1)] }), 'AAAA').frames;
  it('5-min when it has bars; else the first of the order that has; his pick wins, bars or none', () => {
    expect(cwRichFrame(at({ '15m': 2, '5m': 2, '1m': 2 }), null, ORDER)?.tf).toBe('5m');
    expect(cwRichFrame(at({ '15m': 0, '5m': 0, '1m': 9 }), null, ORDER)?.tf).toBe('1m');
    expect(cwRichFrame(at({ '15m': 3, '5m': 0, '1m': 0 }), null, ORDER)?.tf).toBe('15m');
    expect(cwRichFrame(at({ '15m': 3, '5m': 0, '1m': 0 }), '5m', ORDER)?.tf).toBe('5m');
  });
  it('NEGATIVE: nothing drawn → the 5-min frame and its words; no frames → null; a pick that is not served is no pick', () => {
    expect(cwRichFrame(at({ '15m': 0, '5m': 0, '1m': 0 }), null, ORDER)?.tf).toBe('5m');
    expect(cwRichFrame([], '5m', ORDER)).toBeNull();
    expect(cwRichFrame(at({ '5m': 2, '1m': 2 }), '3m', ORDER)?.tf).toBe('5m');
  });
});

describe('source checks', () => {
  const DEPTH = /(?:from\s*|import\s*\(?\s*)['"][^'"]*(?:depthBook|depthHeat|depthLean|useDepthBook|DepthBookSlot|DepthLadder|DepthHeatLayer|DepthLean|epthRank)['"]/;
  const code = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
  it('the 📖 is off on this page', () => { expect(CW_BOOK_ON).toBe(false); });
  it('one file reads a depth module', () => {
    for (const s of [richSrc, hookSrc, libSrc, tilesSrc]) expect(s).not.toMatch(DEPTH);
    expect(bookSrc).toMatch(DEPTH);
    expect(bookSrc.split('useDepthBook(').length).toBe(2);
    expect(bookSrc).not.toMatch(/useDepthBookSlot|book_lean|depthLean|DepthLean|BookLean/);
  });
  it('nothing here writes, streams, or says the wrong words', () => {
    for (const s of [richSrc, bookSrc, hookSrc, libSrc, tilesSrc]) {
      expect(code(s)).not.toMatch(/method:|sendBeacon|EventSource|WebSocket|['"`]ggw\.|toggleGgw|GgWatchButton/);
      expect(s).not.toMatch(/b[o]unc/i);
    }
    expect(richSrc).toContain('useInView(');
    expect(richSrc).toContain("view === 'rich' && near");
    expect(JSON.stringify(CW_RICH_WORDS)).not.toMatch(/\bbuy\b/i);
  });
});
