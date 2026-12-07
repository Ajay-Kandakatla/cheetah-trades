/* 🌙 2026-12-06 (SPEC overnight §3.4, WP fe-watch-night) — parseGgw carries the served night keys. Ajay: "Over night
 * trading is enabled in US from tonight.." · "I am talking about Gajjala's watch list". The row `night`, the board
 * `night`, `info.night_text` and `night_opens_sec` are set ONLY when served (a day payload parses byte-equal). NEGATIVES:
 * absent → no key; junk → null; a junk `night_opens_sec` → null. */
import { describe, expect, it } from 'vitest';
import { parseGgw, type GgwBoard } from './gajjalaWatch';
import {
  ggwNightBoardAt, ggwNightBoardBeforeOpen, NIGHT_BLOCK, NIGHT_CHIP_OK, NIGHT_CHIP_SCALE, NIGHT_INFO_TEXT,
} from '../components/__fixtures__/ggw_night_handbuilt_2026_12_06';

const parse = (raw: unknown) => parseGgw(raw) as GgwBoard;

describe('🌙 parseGgw — night at 22:30', () => {
  const b = parse(ggwNightBoardAt());
  it('the board block, the ⓘ line and the row chips parse', () => {
    expect(b.night).toEqual({ state: 'ok', refresh_sec: 60, text: NIGHT_BLOCK.text, title: NIGHT_BLOCK.title,
      trade_date: NIGHT_BLOCK.trade_date });
    expect(b.info?.night_text).toBe(NIGHT_INFO_TEXT);
    const by = Object.fromEntries(b.rows.map((r) => [r.symbol, r]));
    expect(by.JEM.night).toEqual({ state: 'ok', text: NIGHT_CHIP_OK.text, title: NIGHT_CHIP_OK.title, price: 1.86,
      pct: 63.2, as_of_et: '22:29' });
    expect(by.ABTS.night?.state).toBe('scale');
    expect(by.ABTS.night?.pct).toBeNull();
    expect(by.ABTS.night?.text).toBe(NIGHT_CHIP_SCALE.text);
    expect('night' in by.MU).toBe(false);
    expect(b.refresh_sec).toBe(0);
    expect(b.in_window).toBe(false);
    expect('night_opens_sec' in b).toBe(false);
  });
  it('night bars keep their served `s` and the night shade its kind', () => {
    const jem = b.rows.find((r) => r.symbol === 'JEM')!;
    const f = jem.frames.find((x) => x.tf === '5m')!;
    expect(f.tile.bars.filter((x) => x.s === 'night').length).toBe(3);
    expect((f.axis?.shade ?? []).some((s) => s.kind === 'night')).toBe(true);
    expect(f.axis?.slots).toBe(960 / 5 + 480 / 5);
  });
});

describe('🌙 parseGgw — before the open [C1]', () => {
  it('night_opens_sec parses beside next_window_sec; no night, no chips, no ⓘ line', () => {
    const b = parse(ggwNightBoardBeforeOpen());
    expect(b.night_opens_sec).toBe(1800);
    expect(b.next_window_sec).toBe(30600);
    expect('night' in b).toBe(false);
    expect(b.rows.every((r) => !('night' in r))).toBe(true);
    expect(b.info && 'night_text' in b.info).toBe(false);
  });
  it('NEGATIVE: a junk night_opens_sec → null (the board then waits for next_window_sec only)', () => {
    for (const junk of ['1800', Number.NaN, null, true]) {
      const raw = ggwNightBoardBeforeOpen();
      raw.night_opens_sec = junk;
      expect(parse(raw).night_opens_sec, String(junk)).toBeNull();
    }
  });
});

describe('🌙 parseGgw — NEGATIVES', () => {
  it('a day payload (no night keys anywhere) parses with NO night key (byte-equal to before)', () => {
    const raw = ggwNightBoardAt();
    delete raw.night;
    delete raw.info.night_text;
    for (const r of raw.rows) delete r.night;
    const b = parse(raw);
    expect('night' in b).toBe(false);
    expect('night_opens_sec' in b).toBe(false);
    expect(b.info && 'night_text' in b.info).toBe(false);
    expect(b.rows.some((r) => 'night' in r)).toBe(false);
  });
  it('junk blocks → null (no chip, no stamp); a blank ⓘ line → null', () => {
    const raw = ggwNightBoardAt();
    raw.night = { ...raw.night, refresh_sec: 0 };
    raw.info.night_text = '  ';
    raw.rows[0].night = { state: 'weird', text: 'x' };
    raw.rows[1].night = { state: 'ok' };
    const b = parse(raw);
    expect(b.night).toBeNull();
    expect(b.info?.night_text).toBeNull();
    expect(b.rows[0].night).toBeNull();
    expect(b.rows[1].night).toBeNull();
  });
});
