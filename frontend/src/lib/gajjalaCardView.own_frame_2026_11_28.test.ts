import { describe, expect, it } from 'vitest';
import fade from '../components/__fixtures__/gajjala_board_horizontal_fade_2026_11_27.json';
import whlrFrames from '../components/__fixtures__/gajjala_card_frames_WHLR_2026_11_27.json';
import {
  GGC_OWN_FRAME_ON, GGC_WATCH_TITLE, ggcOwnTf, ggcRow, parseGgc, type GgcPayload,
} from './gajjalaCardView';
import { GGW_FRAME_DEFAULT, ggcFramesFor, ggwFramesShown } from './ggwFrames';
import type { GgTile } from './gajjala';

/* 🚩 2026-11-28 (spec gg5m rev 2 §3.6 / §4 WP cards [C1]) — Ajay: "I want 5 mins only charts here too like Watch.." ·
 * "Make the same checkboxs in expand for other times but default view should be exact same as Watch list pretty much in
 * all Gajjalas". A card read on 15-minute bars (a ➖ Fade read) keeps its 15-min chart so its served marks (the A+ tag)
 * never leave the card — HIS CALL 1, one switch GGC_OWN_FRAME_ON. REAL payloads, verbatim (the 11-27 ➖ Horizontal Fade
 * board + the WHLR frames answer), through the REAL ggcRow + ggcFramesFor + ggwFramesShown. NEGATIVES: the switch off →
 * 5-min alone and 0 marks (the loss it prevents); a 5m card on the same board → 5-min alone; junk tf → null. */

const tiles = (fade as any).tiles as GgTile[];
const tileOf = (sym: string) => tiles.find((t) => t.symbol === sym)!;
const whlr = parseGgc(whlrFrames) as GgcPayload;
const CHOICE = [GGW_FRAME_DEFAULT];

function drawn(card: GgTile, ownTf: string | null, look?: 'video') {
  const row = ggcRow(card, whlr, look);
  const draw = ggcFramesFor(row.frames, CHOICE, ownTf);
  return { draw, shown: ggwFramesShown(row.frames, draw.tfs) };
}

describe('GGC_OWN_FRAME_ON / ggcOwnTf', () => {
  it('the switch is on (built = HIS CALL 1 (a)); a served string tf comes back as is', () => {
    expect(GGC_OWN_FRAME_ON).toBe(true);
    expect(ggcOwnTf({ tf: '15m' })).toBe('15m');
    expect(ggcOwnTf({ tf: '5m' })).toBe('5m');
  });

  it('NEGATIVE: null / undefined / "" / blank / a number / no key → null', () => {
    for (const tf of [null, undefined, '', '   ', 15, {}, []]) expect(ggcOwnTf({ tf } as any), String(tf)).toBeNull();
    expect(ggcOwnTf({})).toBeNull();
    expect(ggcOwnTf(null as any)).toBeNull();
  });

  it('NEGATIVE: the switch passed false → null whatever the tf (what HIS CALL 1 "strict" does)', () => {
    expect(ggcOwnTf({ tf: '15m' }, false)).toBeNull();
    expect(ggcOwnTf({ tf: '5m' }, false)).toBeNull();
  });
});

describe('REAL 11-27 payloads — WHLR, a 15-minute ➖ Fade card with an A+', () => {
  it('the fixture is what the spec measured: board tf 15m, WHLR tf 15m with buy A+ + two cross marks, frames 52 / 142 / 413', () => {
    expect((fade as any).tf).toBe('15m');
    expect(tileOf('WHLR').tf).toBe('15m');
    expect(tileOf('WHLR').markers!.map((m: any) => m.kind)).toEqual(['buy', 'ema_cross_up', 'ema_cross_dn']);
    expect(whlr.frames.map((f) => [f.tf, f.tile.bars.length])).toEqual([['15m', 52], ['5m', 142], ['1m', 413]]);
  });

  it('default choice → 15m then 5m; the 15m frame carries the A+ and both cross marks, the 5m none', () => {
    const { draw, shown } = drawn(tileOf('WHLR'), ggcOwnTf(tileOf('WHLR')));
    expect(draw).toEqual({ tfs: ['15m', '5m'], extra: ['15m'], why: 'own' });
    expect(shown.map((f) => f.tf)).toEqual(['15m', '5m']);
    const m15 = shown[0].tile.markers as any[];
    expect(m15.map((m) => m.kind)).toEqual(['buy', 'ema_cross_up', 'ema_cross_dn']);
    expect(m15[0].label).toBe('A+');
    expect(shown[1].tile.markers).toEqual([]);
  });

  it('under look "video" the A+ mark alone stays on the 15m frame', () => {
    const { shown } = drawn(tileOf('WHLR'), ggcOwnTf(tileOf('WHLR')), 'video');
    expect(shown.map((f) => f.tf)).toEqual(['15m', '5m']);
    expect((shown[0].tile.markers as any[]).map((m) => [m.kind, m.label])).toEqual([['buy', 'A+']]);
  });

  it('NEGATIVE: the switch off → 5m alone and 0 marks on the card (the loss the switch prevents)', () => {
    const { draw, shown } = drawn(tileOf('WHLR'), ggcOwnTf(tileOf('WHLR'), false));
    expect(draw).toEqual({ tfs: ['5m'], extra: [], why: null });
    expect(shown.map((f) => f.tf)).toEqual(['5m']);
    expect(shown.reduce((n, f) => n + (f.tile.markers?.length ?? 0), 0)).toBe(0);
  });

  it('NEGATIVE: AREC and FISN (tf 5m, same board, ➖ reads that fell back to 5-minute) → 5m alone', () => {
    for (const sym of ['AREC', 'FISN']) {
      const t = tileOf(sym);
      expect(t.tf, sym).toBe('5m');
      const { draw, shown } = drawn(t, ggcOwnTf(t));
      expect(draw, sym).toEqual({ tfs: ['5m'], extra: [], why: null });
      expect(shown.map((f) => f.tf), sym).toEqual(['5m']);
    }
  });

  it('TTEC and SILO (tf 15m) draw two charts, like WHLR', () => {
    for (const sym of ['TTEC', 'SILO']) {
      const t = tileOf(sym);
      expect(t.tf, sym).toBe('15m');
      expect(drawn(t, ggcOwnTf(t)).draw.tfs, sym).toEqual(['15m', '5m']);
    }
  });
});

describe('GGC_WATCH_TITLE (the 👀 Watch layout hover)', () => {
  it('no longer says "15-min, 5-min and 1-min charts"; names the 5-min chart; still "2 per screen"', () => {
    expect(GGC_WATCH_TITLE).not.toContain('15-min, 5-min and 1-min charts');
    expect(GGC_WATCH_TITLE).toContain('live 5-min chart');
    expect(GGC_WATCH_TITLE).toContain('2 per screen');
    expect(GGC_WATCH_TITLE.toLowerCase()).not.toContain('bounce');
  });
});
