/* 📍 Pullback lines on the 🚩 cards — ggcRow + the 📺 whitelist (2026-12-02, spec pblines rev 5 §3.4, WP fe-gg).
 *
 * Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch lists.. Like after pull
 * backs like now line vs Better entries based on the AMD or ICT type of logic please" · §7 #2 (📺 whitelist): BUILD IT.
 *
 * 🔴 Outside Gajjala's playbook. Display only. UNMEASURED. The card's served `pb_lines` block reaches the ⤢ / Watch-layout
 * row; its dashed lines (src "pb", tone alt_entry) already ride in the card's `lines`, so they land on EVERY frame after
 * BUY / STOP and survive the 📺 look. NEGATIVES: a card without the key → today's row exactly; under 📺 the 🧪 band, ➖
 * diamonds and every non-whitelisted tone (amd, fib, gg_level) are still dropped; buy / stop unchanged with 📍 on or off. */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/gajjala_watch_board_2026_11_15.json';
import type { GgTile } from './gajjala';
import { ggcRow, parseGgc, type GgcPayload } from './gajjalaCardView';
import { GGW_PB_SRC, GGW_PB_TONE, parseGgwPbLines } from './ggwPbLines';
import { VIDEO_LOOK_LINE_TONES, videoLayers } from './videoLook';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
function servedFrames(): any[] {
  const fr = clone((fixture as any).rows[0].frames) as any[];
  for (const x of fr) { if (x.tf === '3m') x.tf = '15m'; x.as_of_et = '09:41'; x.stale = false; x.empty_text = null; }
  return fr;
}
const pay = (): GgcPayload => parseGgc({
  state: 'ok', symbol: 'OMH', session: '2026-11-13', is_today: true, in_window: true, as_of_et: '09:41', stale: false,
  text: null, frames: servedFrames(),
}) as GgcPayload;

const BUY = { label: 'BUY 4.20', price: 4.2, tone: 'buy' };
const STOP = { label: 'STOP 3.90', price: 3.9, tone: 'stop' };
const PB1 = { label: 'FVG 4.05', price: 4.05, tone: 'alt_entry', src: 'pb', ctx: true };
const PB2 = { label: 'AMD 3.98', price: 3.98, tone: 'alt_entry', src: 'pb', ctx: true };
const BLOCK = {
  title: '📍 Pullback lines · 5-min bar 10:25',
  as_of: '10:27',
  rows: [{ kind: 'fvg', text: 'served FVG row words' }, { kind: 'amd', text: 'served AMD row words' }],
};

function card(over: Partial<GgTile> & Record<string, unknown> = {}): GgTile {
  return {
    symbol: 'OMH', href: '/sepa/OMH?tab=supply&tf=5m_today', bars: [], stats: [], why: '', tf: '5m',
    lines: [BUY, STOP, PB1, PB2] as any,
    bands: [{ kind: 'gg_entry', lo: 3.95, hi: 4.05, label: '🧪 entry' }] as any,
    markers: [
      { date: '2026-11-13 09:35', kind: 'buy', label: 'A+' }, { date: '2026-11-13 09:40', kind: 'ema_cross_up' },
    ] as any,
    gajjala: { plan_text: 'trigger 4.20 · stop 3.90 · risk 7.1%' } as any,
    pb_lines: BLOCK,
    ...over,
  } as GgTile;
}

describe('📍 ggcRow — the served pb_lines block and its lines', () => {
  it('row.pb_lines = parseGgwPbLines(card.pb_lines); the 📍 lines on EVERY frame (15m / 5m / 1m), after BUY / STOP', () => {
    const row = ggcRow(card(), pay());
    expect(row.pb_lines).toEqual(parseGgwPbLines(BLOCK));
    expect(row.pb_lines!.rows.map((r) => r.text)).toEqual(['served FVG row words', 'served AMD row words']);
    expect(row.frames.map((f) => f.tf).sort()).toEqual(['15m', '1m', '5m']);
    for (const fr of row.frames) {
      const lines = fr.tile.lines || [];
      expect(lines.map((l) => l.tone)).toEqual(['buy', 'stop', GGW_PB_TONE, GGW_PB_TONE]);
      expect(lines.slice(2).every((l) => l.src === GGW_PB_SRC)).toBe(true);
    }
  });

  it('under look "video" the 📍 lines survive; the 🧪 band and ➖ diamonds are still stripped', () => {
    const row = ggcRow(card(), pay(), 'video');
    expect(row.pb_lines).toEqual(parseGgwPbLines(BLOCK));
    for (const fr of row.frames) {
      expect((fr.tile.lines || []).map((l) => l.label)).toEqual(['BUY 4.20', 'STOP 3.90', 'FVG 4.05', 'AMD 3.98']);
      expect(fr.tile.bands).toEqual([]);
      for (const m of fr.tile.markers || []) expect(m.kind).toBe('buy');
    }
  });

  it('a junk block is served → row.pb_lines null (the key is set: the server sent it), the lines unchanged', () => {
    const row = ggcRow(card({ pb_lines: { rows: [{ text: '' }] } }), pay());
    expect('pb_lines' in row).toBe(true);
    expect(row.pb_lines).toBeNull();
  });

  it('NEGATIVE: a card without pb_lines → the row is today\'s row for the same inputs (no key, same JSON)', () => {
    const c = card();
    delete (c as any).pb_lines;
    const p = pay();
    const row = ggcRow(c, p);
    expect('pb_lines' in row).toBe(false);
    const { pb_lines: _drop, ...withoutKey } = ggcRow(card(), p);
    void _drop;
    expect(row).toEqual(withoutKey);
    const v = ggcRow(c, p, 'video');
    expect('pb_lines' in v).toBe(false);
  });

  it('NEGATIVE: ggcRow never mutates the card', () => {
    const c = card();
    const before = clone(c);
    ggcRow(c, pay(), 'video');
    ggcRow(c, pay());
    expect(c).toEqual(before);
  });
});

describe('📺 VIDEO_LOOK_LINE_TONES gains alt_entry only', () => {
  it('the whitelist is buy / stop / now / alt_entry', () => {
    expect([...VIDEO_LOOK_LINE_TONES]).toEqual(['buy', 'stop', 'now', 'alt_entry']);
  });

  it('NEGATIVE: a non-whitelisted tone (amd, fib, gg_level) is still dropped under 📺', () => {
    const t = card({
      lines: [BUY, STOP, PB1,
        { label: 'AMD low', price: 3.8, tone: 'amd' }, { label: 'fib 61.8', price: 4.1, tone: 'fib' },
        { label: '🎯 GG level', price: 4.3, tone: 'gg_level', src: 'gg' }] as any,
    });
    const v = videoLayers(t);
    expect(v.lines.map((l) => l.tone)).toEqual(['buy', 'stop', 'alt_entry']);
    for (const fr of ggcRow(t, pay(), 'video').frames) {
      expect((fr.tile.lines || []).some((l) => ['amd', 'fib', 'gg_level'].includes(String(l.tone)))).toBe(false);
    }
  });

  it('NEGATIVE: buy / stop lines are the same objects with 📍 lines present or absent', () => {
    const on = videoLayers(card());
    const off = videoLayers(card({ lines: [BUY, STOP] as any }));
    expect(on.lines.filter((l) => l.tone === 'buy' || l.tone === 'stop')).toEqual(off.lines);
    expect(on.lines[0]).toBe(BUY);
    expect(on.lines[1]).toBe(STOP);
  });
});
