/* 📰 newsOvernightChip — parsers (spec news_track §4 fe-chip 1, 2). Negative cases marked N.
 * Contract fixtures = the two JSON examples of spec §3.1, typed here. */
import { describe, expect, it } from 'vitest';
import { NOC_HREF_PREFIX, NOC_PATH, parseNocChip, parseNocMap } from './newsOvernightChip';

const BLOCK = {
  side: 'bullish', n: 1, score: 1.0, yes: 1, no: 0, unknown: 0,
  session: '2026-12-21', badge: 'UNMEASURED', measured: false,
  text: '📰 🟢 bullish · n 1 · UNMEASURED',
  title: 'Overnight news · session 2026-12-21 · Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET\n1 headline: 1 good, 0 bad, 0 unknown → bullish (score +1.00)\nUNMEASURED on this app\'s data — a label, not a forecast.\nTrack record: no session scored before the open has settled yet.\nDisplay only — gates nothing. Tap for the headlines.',
  href: '/chart-maps?tab=news&view=overnight&session=2026-12-21',
};

const PAYLOAD = {
  ok: true, reason: null, session: '2026-12-21', window: 'Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET',
  badge: 'UNMEASURED', measured: false,
  href: '/chart-maps?tab=news&view=overnight&session=2026-12-21',
  track_line: 'Track record: no session scored before the open has settled yet.',
  refresh_sec: 1800, counts: { bullish: 4, bearish: 6, no_read: 57 },
  by_symbol: { AAPL: BLOCK, TSM: { ...BLOCK, text: '📰 🟢 bullish · n 2 · UNMEASURED', n: 2 } },
};

describe('parseNocChip', () => {
  it('the §3.1 block parses: side, served text, served title, in-app href', () => {
    expect(parseNocChip(BLOCK)).toEqual({ side: 'bullish', text: BLOCK.text, title: BLOCK.title, href: BLOCK.href });
    expect(parseNocChip({ ...BLOCK, side: 'bearish' })?.side).toBe('bearish');
    expect(parseNocChip({ ...BLOCK, side: 'no_read' })?.side).toBe('no_read');
  });

  it('the paths are the served ones', () => {
    expect(NOC_PATH).toBe('/chart-maps/news/overnight/chips');
    expect(BLOCK.href.startsWith(NOC_HREF_PREFIX)).toBe(true);
  });

  it('N: unknown side / blank text / object text / a list / null → null', () => {
    expect(parseNocChip({ ...BLOCK, side: 'neutral' })).toBeNull();
    expect(parseNocChip({ ...BLOCK, side: undefined })).toBeNull();
    expect(parseNocChip({ ...BLOCK, text: '   ' })).toBeNull();
    expect(parseNocChip({ ...BLOCK, text: '' })).toBeNull();
    expect(parseNocChip({ ...BLOCK, text: { a: 1 } })).toBeNull();
    expect(parseNocChip({ ...BLOCK, text: 3 })).toBeNull();
    expect(parseNocChip([BLOCK])).toBeNull();
    expect(parseNocChip(null)).toBeNull();
    expect(parseNocChip(undefined)).toBeNull();
    expect(parseNocChip('📰 🟢 bullish')).toBeNull();
  });

  it('N: an href that is not an in-app Chart Maps URL → chip kept, href null', () => {
    for (const href of ['https://x', 'javascript:alert(1)', '//evil', '/sepa', '', 7, { a: 1 }, null]) {
      const c = parseNocChip({ ...BLOCK, href });
      expect(c).not.toBeNull();
      expect(c!.href).toBeNull();
      expect(c!.text).toBe(BLOCK.text);
    }
  });

  it('N: a non-string title → an empty title, the chip kept', () => {
    expect(parseNocChip({ ...BLOCK, title: { a: 1 } })?.title).toBe('');
  });
});

describe('parseNocMap', () => {
  it('good entries kept, bad dropped; refresh_sec 1800 → 1,800,000 ms', () => {
    const { map, refreshMs } = parseNocMap({
      ...PAYLOAD,
      by_symbol: { ...PAYLOAD.by_symbol, BAD: { ...BLOCK, side: 'up' }, LST: [BLOCK], NUL: null, STR: 'x' },
    });
    expect(Object.keys(map).sort()).toEqual(['AAPL', 'TSM']);
    expect(map.AAPL.text).toBe(BLOCK.text);
    expect(map.TSM.text).toBe('📰 🟢 bullish · n 2 · UNMEASURED');
    expect(refreshMs).toBe(1_800_000);
  });

  it('N: refresh_sec 0 / negative / a string / NaN / Infinity / missing → null', () => {
    for (const rs of [0, -5, '1800', NaN, Infinity, null, undefined]) {
      expect(parseNocMap({ ...PAYLOAD, refresh_sec: rs }).refreshMs).toBeNull();
    }
  });

  it('N: hostile bodies → an empty map, null interval, no throw', () => {
    for (const v of [null, undefined, 'x', 3, [PAYLOAD], { by_symbol: [BLOCK] }, { by_symbol: 'AAPL' }, {}]) {
      const out = parseNocMap(v);
      expect(out.map).toEqual({});
      if (!(v && typeof v === 'object' && !Array.isArray(v))) expect(out.refreshMs).toBeNull();
    }
  });

  it('the store-down payload (ok false, by_symbol {}) → an empty map, the served interval kept', () => {
    const down = { ...PAYLOAD, ok: false, reason: 'overnight news store unavailable', window: null, track_line: null,
                   counts: { bullish: 0, bearish: 0, no_read: 0 }, by_symbol: {} };
    expect(parseNocMap(down)).toEqual({ map: {}, refreshMs: 1_800_000 });
  });
});
