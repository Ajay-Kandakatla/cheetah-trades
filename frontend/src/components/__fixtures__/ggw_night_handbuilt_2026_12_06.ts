/* 🌙 A HAND-BUILT 👀 Watch board in the SPEC overnight §3.3 shape (2026-12-06, WP fe-watch-night) — never a measured
 * payload. Every word is a stand-in for a served one; the real one comes from backend
 * scripts/gajjala_watch_night_fixture_2026_12_06.py (→ gajjala_watch_night_2026_12_06.json, the main session).
 *
 * `ggwNightBoardAt()` = Sun 2026-12-06 22:30 ET, night window open, base session Fri 2026-12-04:
 *   JEM  — ok row, night chip state "ok" (price + %), frames 1m / 5m / 15m merged: day bars to 20:00, then night bars
 *          (`s: "night"`) right of slot S = 960 / fm, an axis shade [S, S + 480 / fm) kind "night", curves + vol_avg
 *          padded with null over the night part, axis to_et "04:00";
 *   ABTS — ok row, night chip state "scale" (🔀, NO %), frames NOT merged (day axis only);
 *   MU   — ok row, NO night key (no overnight print) — no chip.
 *   Board: in_window false, refresh_sec 0, next_window_sec 19800 (→ Mon 04:00), `night` {refresh_sec 60}, info.night_text.
 * `ggwNightBoardBeforeOpen()` = Sun 2026-12-06 19:30 ET [C1]: no `night`, no row chips, next_window_sec 30600,
 *   night_opens_sec 1800. */

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

export const NIGHT_SESSION = '2026-12-04';
export const NIGHT_TRADE_DATE = '2026-12-07';
export const NIGHT_REFRESH = 60;
export const NIGHT_FRAMES: ReadonlyArray<readonly [string, number]> = [['1m', 1], ['5m', 5], ['15m', 15]];

const DAY_SLOT_MIN = 960;     // 04:00 → 20:00
const NIGHT_SLOT_MIN = 480;   // 20:00 → 04:00
const hhmm = (m: number) => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

/** Day bars END-stamped at 19:00 + k·fm (after hours), the last at 20:00; night bars END-stamped 21:00 + k·fm. */
function frameBlock(tf: string, fm: number, merged: boolean) {
  const S = DAY_SLOT_MIN / fm;
  const dayEnds = [0, 1, 2, 3].map((k) => 20 * 60 - (3 - k) * fm);            // …, 20:00
  const nightEnds = [0, 1, 2].map((k) => 21 * 60 + (k + 1) * fm);           // 21:00 + fm, …
  const dayBars = dayEnds.map((m, i) => ({
    t: `${NIGHT_SESSION} ${hhmm(m)}`, o: 1.1 + i * 0.01, h: 1.16 + i * 0.01, l: 1.09 + i * 0.01, c: 1.11 + i * 0.01,
    v: 1000 + i, s: 'ah',
  }));
  const dayX = dayEnds.map((m) => (m - 4 * 60) / fm - 1);
  const nightBars = nightEnds.map((m, i) => ({
    t: `2026-12-06 ${hhmm(m)}`, o: 1.5 + i * 0.1, h: 1.9 + i * 0.1, l: 1.45 + i * 0.1, c: 1.8 + i * 0.02,
    v: 50000 + i, s: 'night',
  }));
  const nightX = nightEnds.map((m) => S + (m - fm - 20 * 60) / fm);
  const bars = merged ? [...dayBars, ...nightBars] : dayBars;
  const x = merged ? [...dayX, ...nightX] : dayX;
  const pad = merged ? nightBars.map(() => null) : [];
  const ticks = Array.from({ length: (merged ? 24 : 16) + 1 }, (_, h) => ({ slot: (h * 60) / fm, label: hhmm(4 * 60 + h * 60) }));
  return {
    tf, label: tf,
    axis: {
      from_et: '04:00', to_et: merged ? '04:00' : '20:00', slots: merged ? S + NIGHT_SLOT_MIN / fm : S, x,
      shade: [
        { from_slot: 0, to_slot: 330 / fm, kind: 'pre' },
        { from_slot: 720 / fm, to_slot: S, kind: 'ah' },
        ...(merged ? [{ from_slot: S, to_slot: S + NIGHT_SLOT_MIN / fm, kind: 'night' }] : []),
      ],
      ticks,
      start_epoch: Date.UTC(2026, 11, 4, 9, 0, 0) / 1000,   // 04:00 ET Fri = 09:00 UTC
      frame_min: fm,
    },
    tile: {
      symbol: 'X', href: '', bands: [], lines: [], markers: [], stats: [], why: '',
      bars,
      curves: [
        { tone: 'ema9', label: '9 EMA', values: [...dayBars.map((b) => b.c), ...pad] },
        { tone: 'ema21', label: '21 EMA', values: [...dayBars.map((b) => b.c - 0.01), ...pad] },
      ],
      vol_avg: { period: 20, label: 'served avg', values: [...dayBars.map(() => 1000), ...pad] },
    },
    ema_cross: null, uptrend: null, held: null,
  };
}

function row(symbol: string, merged: boolean, night: Record<string, unknown> | undefined) {
  return {
    symbol, state: 'ok', text: null, from_session: null, as_of_et: '20:00', stale: false, rang: [],
    frames: NIGHT_FRAMES.map(([tf, fm]) => {
      const f = frameBlock(tf, fm, merged);
      f.tile.symbol = symbol;
      return f;
    }),
    ...(night ? { night } : {}),
  };
}

export const NIGHT_CHIP_OK = {
  state: 'ok', text: '🌙 1.86 +63.2%', title: 'served overnight title (JEM)', price: 1.86, pct: 63.2,
  high: 4.12, low: 1.14, volume: 840173, as_of_et: '22:29', base: NIGHT_SESSION, base_t: '19:59',
};
export const NIGHT_CHIP_SCALE = {
  state: 'scale', text: '🌙 1.67 🔀', title: 'served overnight scale title (ABTS)', price: 1.67, pct: null,
  high: 1.7, low: 1.6, volume: 2000, as_of_et: '22:29', base: NIGHT_SESSION, base_t: '19:59',
};
export const NIGHT_BLOCK = {
  state: 'ok', trade_date: NIGHT_TRADE_DATE, from_et: '20:00', to_et: '04:00', refresh_sec: NIGHT_REFRESH,
  as_of_et: '22:30', text: '🌙 overnight · bars to 22:29 ET', title: '2 of 3 names traded overnight · read 22:30 ET',
  n: 3, n_traded: 2,
};
export const NIGHT_INFO_TEXT = 'served overnight rule (ⓘ only)';
export const NIGHT_PASS_TEXT = 'served pass words · Fri 20:00';

function base() {
  return {
    state: 'ok', title: 'served watch title', session: NIGHT_SESSION, is_today: false, in_window: false,
    refresh_sec: 0, next_window_sec: 19800, pending_poll_sec: null, pending_wait_max_sec: null,
    pending_late_poll_sec: null, max_symbols: 18, symbols: ['JEM', 'ABTS', 'MU'], full: false, full_text: null,
    full_blocked: false, add_label: 'Add', add_placeholder: 'Ticker', remove_label: 'Remove', empty_text: 'served empty',
    pass: { at_et: '20:00', text: NIGHT_PASS_TEXT, stale: false },
    info: { honesty: 'served honesty', push_text: null, uptrend_rule: null, push_mode: null, push_frames: [] },
    legend: [], auto: null,
    rows: [] as unknown[],
  };
}

/** Sun 22:30 ET — the night window open (a deep copy every call). */
export function ggwNightBoardAt(): any {
  const b: any = base();
  b.rows = [row('JEM', true, clone(NIGHT_CHIP_OK)), row('ABTS', false, clone(NIGHT_CHIP_SCALE)), row('MU', false, undefined)];
  b.night = clone(NIGHT_BLOCK);
  b.info.night_text = NIGHT_INFO_TEXT;
  return b;
}

/** Sun 19:30 ET [C1] — the night window still closed: no `night`, no chips, `night_opens_sec` 1800. */
export function ggwNightBoardBeforeOpen(): any {
  const b: any = base();
  b.rows = [row('JEM', false, undefined), row('ABTS', false, undefined), row('MU', false, undefined)];
  b.next_window_sec = 30600;
  b.night_opens_sec = 1800;
  return b;
}
