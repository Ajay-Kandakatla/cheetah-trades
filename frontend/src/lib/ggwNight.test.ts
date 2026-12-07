/* 🌙 2026-12-06 (SPEC overnight §3.4 / §4.3, WP fe-watch-night) — the overnight parsers and the board's two clocks.
 * Ajay: "Over night trading is enabled in US from tonight.. So Massive must be providing current date too for us.." ·
 * "I am talking about Gajjala's watch list". NEGATIVES: junk / unknown state / missing text / refresh_sec ≤ 0 → null;
 * ggwNextGetSec ignores 0 / negative / NaN / undefined / null on either side; both unusable → null; the module imports
 * nothing from gajjalaWatch.ts and does no fetch. */
import { describe, expect, it } from 'vitest';
import libSrc from './ggwNight.ts?raw';
import {
  GGW_NIGHT_FLAG, ggwCadenceSec, ggwNextGetSec, parseNightBoard, parseNightRow,
} from './ggwNight';

const ROW = { state: 'ok', text: '🌙 1.86 +63.2%', title: 'served title', price: 1.86, pct: 63.2, as_of_et: '22:29',
  high: 4.12, low: 1.14, volume: 840173, base: '2026-12-04', base_t: '19:59' };
const BOARD = { state: 'ok', trade_date: '2026-12-07', from_et: '20:00', to_et: '04:00', refresh_sec: 60,
  as_of_et: '22:30', text: '🌙 overnight · bars to 22:29 ET', title: 'served board title', n: 3, n_traded: 2 };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

describe('🌙 parseNightRow', () => {
  it('a full served row parses to its served values', () => {
    expect(parseNightRow(clone(ROW))).toEqual({
      state: 'ok', text: ROW.text, title: ROW.title, price: 1.86, pct: 63.2, as_of_et: '22:29',
    });
  });
  it('a scale row keeps pct null and its served text (no % made up)', () => {
    const r = parseNightRow({ ...clone(ROW), state: 'scale', text: '🌙 1.67 🔀', pct: null })!;
    expect(r.state).toBe('scale');
    expect(r.pct).toBeNull();
    expect(r.text).toBe('🌙 1.67 🔀');
  });
  it('a stale row parses', () => {
    expect(parseNightRow({ ...clone(ROW), state: 'stale' })!.state).toBe('stale');
  });
  it('NEGATIVE: junk / unknown state / missing or blank text → null', () => {
    for (const junk of [null, undefined, 3, 'ok', [], [ROW], {}, { ...ROW, state: 'reading' }, { ...ROW, state: 'OK' },
      { ...ROW, state: undefined }, { ...ROW, text: '' }, { ...ROW, text: '  ' }, { ...ROW, text: 7 }, { ...ROW, text: undefined }]) {
      expect(parseNightRow(junk), JSON.stringify(junk)).toBeNull();
    }
  });
  it('NEGATIVE: a non-finite / non-number price or pct → null; no title → empty title', () => {
    for (const junk of [Number.NaN, Infinity, '1.86', true, null]) {
      const r = parseNightRow({ ...clone(ROW), price: junk, pct: junk, title: undefined })!;
      expect(r.price, String(junk)).toBeNull();
      expect(r.pct, String(junk)).toBeNull();
      expect(r.title).toBe('');
    }
  });
});

describe('🌙 parseNightBoard', () => {
  it('a full served block parses', () => {
    expect(parseNightBoard(clone(BOARD))).toEqual({
      state: 'ok', refresh_sec: 60, text: BOARD.text, title: BOARD.title, trade_date: '2026-12-07',
    });
    for (const s of ['reading', 'stale']) expect(parseNightBoard({ ...clone(BOARD), state: s })!.state).toBe(s);
  });
  it('NEGATIVE: unknown state, missing text, refresh_sec 0 / negative / NaN / missing / a string → null', () => {
    for (const junk of [null, undefined, 3, [], {}, { ...BOARD, state: 'scale' }, { ...BOARD, state: undefined },
      { ...BOARD, text: '' }, { ...BOARD, text: undefined }, { ...BOARD, refresh_sec: 0 }, { ...BOARD, refresh_sec: -60 },
      { ...BOARD, refresh_sec: Number.NaN }, { ...BOARD, refresh_sec: Infinity }, { ...BOARD, refresh_sec: undefined },
      { ...BOARD, refresh_sec: '60' }]) {
      expect(parseNightBoard(junk), JSON.stringify(junk)).toBeNull();
    }
  });
});

describe('🌙 ggwCadenceSec', () => {
  const night = parseNightBoard(clone(BOARD));
  it('in window = the served refresh_sec (a served night block is ignored)', () => {
    expect(ggwCadenceSec({ refresh_sec: 60 })).toBe(60);
    expect(ggwCadenceSec({ refresh_sec: 30, night })).toBe(30);
  });
  it('at night = the served night.refresh_sec', () => {
    expect(ggwCadenceSec({ refresh_sec: 0, night })).toBe(60);
  });
  it('NEGATIVE: neither → 0 (no chain)', () => {
    expect(ggwCadenceSec({ refresh_sec: 0 })).toBe(0);
    expect(ggwCadenceSec({ refresh_sec: 0, night: null })).toBe(0);
  });
});

describe('🌙 ggwNextGetSec [C1]', () => {
  it('the SMALLEST positive of next_window_sec and night_opens_sec', () => {
    expect(ggwNextGetSec({ next_window_sec: 30600, night_opens_sec: 1800 })).toBe(1800);
    expect(ggwNextGetSec({ next_window_sec: 1800, night_opens_sec: 30600 })).toBe(1800);
    expect(ggwNextGetSec({ next_window_sec: 30600, night_opens_sec: null })).toBe(30600);
    expect(ggwNextGetSec({ next_window_sec: 30600 })).toBe(30600);
    expect(ggwNextGetSec({ next_window_sec: null, night_opens_sec: 1800 })).toBe(1800);
  });
  it('NEGATIVE: 0 / negative / NaN / Infinity / undefined / null on either side are ignored', () => {
    for (const junk of [0, -1, -1800, Number.NaN, Infinity, undefined, null]) {
      expect(ggwNextGetSec({ next_window_sec: 30600, night_opens_sec: junk as any }), String(junk)).toBe(30600);
      expect(ggwNextGetSec({ next_window_sec: junk as any, night_opens_sec: 1800 }), String(junk)).toBe(1800);
    }
  });
  it('NEGATIVE: both unusable → null', () => {
    for (const junk of [0, -1, Number.NaN, undefined, null]) {
      expect(ggwNextGetSec({ next_window_sec: junk as any, night_opens_sec: junk as any }), String(junk)).toBeNull();
    }
    expect(ggwNextGetSec({})).toBeNull();
  });
});

describe('🌙 module hygiene', () => {
  it('the flag is the served word "night"', () => {
    expect(GGW_NIGHT_FLAG).toBe('night');
  });
  it('NEGATIVE: imports nothing (no gajjalaWatch cycle), no fetch, no b-word', () => {
    expect(libSrc).not.toMatch(/^\s*import\s/m);
    expect(libSrc).not.toMatch(/gajjalaWatch['"]/);
    expect(libSrc).not.toMatch(/fetch\(/);
    expect(libSrc.toLowerCase()).not.toContain('bounce');
  });
});
