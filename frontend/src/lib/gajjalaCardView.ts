/* 🚩 Gajjala card → ⤢ three-chart view — the FE plumbing (2026-11-16, ggcard3 spec §3.2, WP-A).
 *
 * Ajay 2026-11-16: "Also when I click on a card from any of the Gajjala I would like us to open the 3 chart extension like
 * in the Watch list... Also put a SEPA page link for it separaetely on the card I I want to but default its 3 chart
 * extension with 1 min, 3 min and 5 mins" and then "Actually instead of 3 mins make it 15 mins timeframe".
 *
 * ONE read-only GET (backend chart_maps/gajjala/card_frames.py, route `/chart-maps/gajjala/frames/{symbol}`) serves the
 * three frames from the docs the 🚩 5-minute pass and the 1-minute loop already store. Each frame is the 👀 Watch's frame
 * block (lib/gajjalaWatch.parseFrame reads it) plus its own served stamp / stale flag / empty words. This module holds
 * the route, the order, the parser and the overlay of the OPEN card's plan (lines, bands, markers, plan line) onto the
 * served frames. The ONE FE sentence is GGC_FETCH_FAILED (the request itself failed — there is no payload to serve one).
 * UNMEASURED — a chart view is information, not an entry. */
import type { CmBand } from './chartMaps';
import { TAB_META } from './chartMaps';   // 📊🅰️ 2026-12-15 (spec aplusvp §3.3): the tab's own label in the 📊 hover
import { GG_HIGH_SI_SUB, GG_PAST_APLUS_SUB, type GgTile } from './gajjala';
import {
  GGW_LAYOUT_DEFAULT, ggwClampPage, ggwPageOf, parseFrame, parseGgwLayout, parseRowLevels, type GgwFrame, type GgwLayout,
  type GgwLevels, type GgwRow,
} from './gajjalaWatch';
import { videoLayers } from './videoLook';
import { parseGgwPbLines } from './ggwPbLines';   // 📍 2026-12-02 (spec pblines §3.4)
import { parseGgwVProfile, type GgwVProfile } from './ggwVProfile';   // 📊🅰️ 2026-12-15 (spec aplusvp §3.3)
import { parseDailyRange, type DailyRange } from './dailyRange';   // 2026-12-30 (spec atr9-adr9 §3.5)

/** The frames route base (== backend card_frames.API_BASE — a backend source-read test pins equality). */
export const GGC_PATH = '/chart-maps/gajjala/frames';
export const ggcPath = (sym: string): string => `${GGC_PATH}/${encodeURIComponent(sym.trim())}`;
/** His frames 1 / 5 / 15, stacked big → small top to bottom (the Watch's convention — HIS CALL #1). Since 2026-11-23 the
 *  👀 Watch's own GGW_STRETCH_ORDER is the same 15 / 5 / 1 (Ajay: "So 1 min, 5 and 15 accross board"; a test pins equality). */
export const GGC_STRETCH_ORDER = ['15m', '5m', '1m'] as const;
/** The ONE FE sentence (the GET itself failed — no payload to serve a reason). */
export const GGC_FETCH_FAILED = 'Could not load the three charts.';

export type GgcPayload = {
  state: 'ok'; symbol: string; session: string | null; is_today: boolean; in_window: boolean;
  as_of_et: string | null; stale: boolean; text: string | null; frames: GgwFrame[];
  /** 📐 2026-11-23 (vwapzones §3.7): the served daily-zones line (lib/gajjalaWatch.parseRowLevels). The key is set ONLY when
   *  served — a payload without it parses byte-identical to before. */
  levels?: GgwLevels | null;
  /** 📊🅰️ 2026-12-15 (spec aplusvp §3.2): the Watch's own served volume-profile block for this card (backend
   *  card_frames.py, `VP.served`), or null (no block / a Watch block that stopped loading / junk). The key is set ONLY when
   *  served — a payload without it parses byte-identical to before. Drawn on the 🅰️ Past A+ page only. */
  vprofile?: GgwVProfile | null;
  /** 2026-12-30 (spec atr9-adr9 §3.2): the served ATR9 / ADR9 block. The key is set ONLY when served. Display only. */
  daily_range?: DailyRange | null;
};
export type GgcError = { state: 'error'; reason: string | null };

const isObj = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() ? v : null);

/** The served answer, a served error (its reason verbatim), or null for junk (no symbol, no frames list, another state). */
export function parseGgc(raw: unknown): GgcPayload | GgcError | null {
  if (!isObj(raw)) return null;
  if (raw.state === 'error') return { state: 'error', reason: str(raw.reason) };
  if (raw.state !== 'ok' || !str(raw.symbol) || !Array.isArray(raw.frames)) return null;
  const symbol = raw.symbol as string;
  return {
    state: 'ok',
    symbol,
    session: str(raw.session),
    is_today: raw.is_today === true,
    in_window: raw.in_window === true,
    as_of_et: str(raw.as_of_et),
    stale: raw.stale === true,
    text: str(raw.text),
    frames: raw.frames.map((f: unknown) => parseFrame(f, symbol)).filter((f: GgwFrame | null): f is GgwFrame => !!f),
    ...('levels' in raw ? { levels: parseRowLevels(raw.levels) } : {}),
    ...('vprofile' in raw ? { vprofile: parseGgwVProfile(raw.vprofile) } : {}),
    ...('daily_range' in raw ? { daily_range: parseDailyRange(raw.daily_range) } : {}),
  };
}

/** 📐 2026-11-23: a SERVED context band (the daily zones — `ctx: true`): drawn where it falls, never the card's overlay. */
export function ggcIsCtx(b: unknown): b is CmBand {
  return !!b && typeof b === 'object' && (b as { ctx?: unknown }).ctx === true;
}

/** The card's plan on the served frames: `lines` + `bands` of the card on EVERY frame (prices, frame-free); `markers`
 *  ONLY on the frame whose tf === card.tf (PatternChart maps them by date — a mark outside the frame's bars drops). The
 *  head line = the served `text` (no bars at all), else the card's served plan line, else none.
 *  📺 2026-11-17 (video view spec §3.4, his call #4): `look === 'video'` strips the overlay through the SAME
 *  lib/videoLook.videoLayers the cards use — no 🧪 band, no ➖ diamonds; BUY / STOP / now + the A+ tag kept. `look`
 *  absent → the card's own `lines` / `bands` / `markers` references, byte-identical to before.
 *  👀 2026-11-18 (card grid in the Watch layout, spec cardview §3.1): `opts` absent → byte-identical to the 11-17 row (the ⤢
 *  view passes none). `opts.plan === false` → the head text is the served `text` ONLY (the no-bars words): on the board
 *  tile the plan prints once, in the card's own CardExtras below.
 *  📐 2026-11-23 (vwapzones §3.9): the frame's SERVED `ctx` bands (the daily zones) are KEPT under both looks, drawn first
 *  (the card's own bands on top): `videoLayers` strips only the CARD's overlay. No served `ctx` band → the card's `bands`
 *  reference exactly as before. A served `levels` reaches the row (key set only when served). The 15 / 5 / 1 order is
 *  GGC_STRETCH_ORDER (unchanged). */
export function ggcRow(card: GgTile, p: GgcPayload, look?: 'video', opts?: { plan?: boolean }): GgwRow {
  const src = look === 'video' ? videoLayers(card) : card;
  const lines = Array.isArray(src.lines) ? src.lines : [];
  const bands = Array.isArray(src.bands) ? src.bands : [];
  const markers = Array.isArray(src.markers) ? src.markers : [];
  return {
    symbol: p.symbol,
    state: p.text ? 'no_bars' : 'ok',
    text: p.text ?? (opts?.plan === false ? null : card.gajjala?.plan_text ?? null),
    from_session: p.is_today ? null : p.session,
    as_of_et: p.as_of_et,
    stale: p.stale,
    frames: p.frames.map((f) => {
      const ctx = Array.isArray(f.tile.bands) ? f.tile.bands.filter(ggcIsCtx) : [];
      return {
        ...f,
        tile: {
          ...f.tile, lines, bands: ctx.length ? [...ctx, ...bands] : bands,
          markers: card.tf != null && f.tf === card.tf ? markers : [],
        },
      };
    }),
    rang: [],
    ...(p.levels !== undefined ? { levels: p.levels } : {}),
    /* 📍 2026-12-02 (spec pblines rev 5 §3.4): the card's served Pullback-lines block reaches the row (the fold / drawer read
     * it); its dashed lines already ride in the card's `lines` above. Key set only when served → a card without it gives
     * a row byte-identical to before. Display only. UNMEASURED. */
    ...('pb_lines' in card ? { pb_lines: parseGgwPbLines(card.pb_lines) } : {}),
    ...(p.daily_range !== undefined ? { daily_range: p.daily_range } : {}),
  };
}

/* 👀 2026-11-18 — the card grid in the Watch layout (spec cardview §3.1, WP-B). Ajay 2026-11-18: "I need the watch list
 * kinda chart formant view video view as default here too from the tabs pages" → his pick "Tab cards as Watch tiles": the
 * 🚩 / 🧪 card grid draws as the 👀 Watch does (big tiles, 2 per screen side by side, live 15 / 5 / 1-min stacked charts).
 * Display only — no rule, gate, ring, order or count changes. UNMEASURED. */

/** The per-device mode. Stored '1' = ON, '0' = OFF; absent or a blocked store = the default; ANY other value = OFF (the
 *  📺 GG_LOOK_LS rule). Per viewer, per device. Display only.
 *  REVERTED 2026-11-23 to default OFF — Ajay ~19:20 ET, verbatim: "The problem with this view is I cannot see the height of
 *  the chart its compressed look throws away the move perspective" + "I needed the video view default in all the places
 *  of charts" + "Work on reverting and lmk". OFF = the 📺 video-view cards (one tall 5-min chart) as before 11-18; the
 *  👀 Watch layout stays one tap away. */
export const GGC_WATCH_LS = 'gg-card-watch';
/* RESTORED 2026-11-28 to default ON — Ajay, verbatim: "I want 5 mins only charts here too like Watch.." · "Make the same
 * checkboxs in expand for other times but default view should be exact same as Watch list pretty much in all Gajjalas".
 * His 11-23 height complaint was the THREE stacked short frames; each tile now draws one 5-min chart (the frames button
 * adds 1-min / 15-min). A stored '0' on a device still wins; the 📺 button stays. Display only. */
export const GGC_WATCH_DEFAULT_ON = true;
export function loadGgcWatch(): boolean {
  try {
    const v = window.localStorage.getItem(GGC_WATCH_LS);
    return v === null || v === undefined ? GGC_WATCH_DEFAULT_ON : v === '1';
  } catch {
    return GGC_WATCH_DEFAULT_ON;
  }
}
export function saveGgcWatch(on: boolean): void {
  try { window.localStorage.setItem(GGC_WATCH_LS, on ? '1' : '0'); } catch { /* private window: the choice lasts this visit */ }
}
/** The boards that draw the Watch layout — == lib/gajjala.GG_VIDEO_LOOK_VKEYS (a test pins equality); never gajjala_1m / luk. */
export const GGC_WATCH_VKEYS: ReadonlyArray<string> = ['gajjala', 'gajjala_audited'];
/** This browser's per-screen pick for the CARD grid (its own key — the 👀 Watch keeps ggw.layout). Same parser / default. */
export const GGC_LAYOUT_KEY = 'ggc.layout';
export function readGgcLayout(): GgwLayout {
  try { return parseGgwLayout(window.localStorage.getItem(GGC_LAYOUT_KEY)); } catch { return GGW_LAYOUT_DEFAULT; }
}
export function saveGgcLayout(l: GgwLayout): void {
  try { window.localStorage.setItem(GGC_LAYOUT_KEY, String(l)); } catch { /* private window: the pick lasts this visit */ }
}
/** The control's label + hover (FE control words, the 📺 precedent — never a sentence about a stock). */
export const GGC_WATCH_LABEL = '👀 Watch layout';
export const GGC_WATCH_TITLE = 'Draw the cards as the 👀 Watch does: big tiles, 2 per screen side by side (1 · 2 · 4 · 9 to pick), each on its live 5-min chart (the frames button adds 1-min and 15-min) and the card\'s own trigger, stop, plan, tags and chips. ◀ ▶ and the tickers move the view; ⤢ opens one stock full screen. Order, filters, counts and the 🏁 Track record are unchanged. Display only — no rule, alert or ring changes. Tap to go back to the small cards.';
/* 🚩 2026-11-28 (spec gg5m rev 2 §3.6, WP cards [C1]). Ajay 2026-11-28: "I want 5 mins only charts here too like
 * Watch.." · "Make the same checkboxs in expand for other times but default view should be exact same as Watch list pretty
 * much in all Gajjalas". docs/gajjala/cards_5m_only_2026_11_28.md. */
/** HIS CALL 1. true: a card read on another frame (a ➖ Fade read is 15-minute) keeps that frame beside the ticked ones,
 *  so its served marks (the A+ tag) never leave the card. false: strictly the ticked frames. Display only. */
export const GGC_OWN_FRAME_ON = true;
/** The card's own frame for ggcFramesFor (lib/ggwFrames), or null (switch off / no served tf). Never stored. */
export function ggcOwnTf(card: { tf?: unknown }, on: boolean = GGC_OWN_FRAME_ON): string | null {
  if (!on) return null;
  const tf = card?.tf;
  return typeof tf === 'string' && tf.trim() !== '' ? tf : null;
}
/** The floor of one stacked chart in a fitted card tile (CSS px) — MINE (layout), HIS CALL to move. Below it the row
 *  grows and the page scrolls instead of the chart shrinking further. */
export const GGC_FRAME_MIN_PX = 160;
/** The frame-less part of a row (a served error, a failed GET, a load still out) — ONE definition, GgCardView reuses it. */
export const GGC_NO_FRAMES: Pick<GgwRow, 'from_session' | 'as_of_et' | 'stale' | 'frames' | 'rang'> = {
  from_session: null, as_of_et: null, stale: false, frames: [], rang: [],
};
/** The shown symbol set of a paged / picked list (pure; the Watch's onPage inlined): `size` = Infinity → all; a pick
 *  (filtered to the list) that is non-empty → the pick; else the names on the (clamped) page. */
export function ggcShown(symbols: ReadonlyArray<string>, page: number, size: number,
                         pick: ReadonlyArray<string> | null): Set<string> {
  if (!Number.isFinite(size)) return new Set(symbols);
  const picked = pick ? pick.filter((s) => symbols.includes(s)) : [];
  if (picked.length) return new Set(picked);
  const n = symbols.length;
  const cur = ggwClampPage(page, n, size);
  return new Set(symbols.filter((_, i) => ggwPageOf(i, size) === cur));
}

/* 🩳 2026-11-30 (spec sisort §3.2, WP fe-all) — Ajay, verbatim: "Can you show all cards on SI tab please by deafult no filter
 * view for # of cards..". The card Watch layout offers 'All' (every card on one page, nothing paged) on these subs only, and
 * opens on it. Each such sub remembers its OWN pick (ggcSubLayoutKey); every other sub keeps GGC_LAYOUT_KEY. Display only —
 * no rule, gate, order or count changes. UNMEASURED. */
/* 🅰️ 2026-12-13 (spec ptag §3.3) — Ajay: "Can you add an A+ page in Gajjalas like SI.." The past-A+ page opens on All too,
 * its own pick under ggc.layout.past_aplus. */
export const GGC_ALL_SUBS: ReadonlyArray<string> = [GG_HIGH_SI_SUB, GG_PAST_APLUS_SUB];
export const GGC_ALL = 'all' as const;
export type GgcPick = GgwLayout | typeof GGC_ALL;
/** All's grid shape — the 9 pick's 3 columns + fitted row height; a taller card grows its row. MINE, HIS CALL 4. */
export const GGC_ALL_SHAPE: GgwLayout = 9;
/** The per-sub pick key ('ggc.layout.high_si'). */
export const ggcSubLayoutKey = (sub: string): string => `${GGC_LAYOUT_KEY}.${sub}`;
/** A stored per-sub pick: exactly a 1 / 2 / 4 / 9 (whitespace aside) → that number; anything else (absent, junk) → All. */
export function parseGgcSubPick(v: unknown): GgcPick {
  const n = parseGgwLayout(v);
  return String(n) === String(v ?? '').trim() ? n : GGC_ALL;
}
export function readGgcSubPick(sub: string): GgcPick {
  try { return parseGgcSubPick(window.localStorage.getItem(ggcSubLayoutKey(sub))); } catch { return GGC_ALL; }
}
/** Writes the sub's OWN key only — never GGC_LAYOUT_KEY. Never throws. */
export function saveGgcSubPick(sub: string, p: GgcPick): void {
  try { window.localStorage.setItem(ggcSubLayoutKey(sub), String(p)); } catch { /* private window: the pick lasts this visit */ }
}
/** The All control's label + hover (FE control words). */
export const GGC_ALL_LABEL = 'All';
export const GGC_ALL_TITLE = 'Every card on one page — scroll for the rest. 1 · 2 · 4 · 9 page them again.';
/** [C2] The All view's observed tiles: each `.gg-card` child's own `.ggw-tile` (id `ggw-SYM`, GajjalaWatchTile) — never a
 *  header, never a bare tile, never a nested (⤢ portal-like) copy. null → []. */
export function ggcGridTiles(grid: Element | null): HTMLElement[] {
  if (!grid) return [];
  const out: HTMLElement[] = [];
  for (const c of Array.from(grid.children)) {
    if (!c.classList.contains('gg-card')) continue;
    for (const t of Array.from(c.children)) if (t.classList.contains('ggw-tile')) out.push(t as HTMLElement);
  }
  return out;
}

/* 📊🅰️ 2026-12-15 (spec aplusvp rev 2 §3.3, WP fe-wire) — Ajay, verbatim: "Can I get volume profile in past A+ too please
 * default on on all the charts". The 👀 Watch's served 📊 block rides each card's frames GET (payload `vprofile`); the 🅰️
 * Past A+ board provides the Watch's GgwVpCtx under the cards' OWN remembered tick below. Display only — no alert, rule,
 * sort or push reads it. 🔴 Outside Gajjala's playbook. UNMEASURED. */
/** [C4] the cards' OWN 📊 tick — '0' = off; absent / anything else = ON (his "default on"). Never the Watch's key. */
export const GGC_VPROFILE_KEY = 'ggc.vprofile';
/** Only '0' is off — absent / junk / an unreadable store read ON. */
export function readGgcVProfile(): boolean {
  try { return window.localStorage.getItem(GGC_VPROFILE_KEY) !== '0'; } catch { return true; }
}
/** on → the key removed (the default); off → '0'. Never throws (a private window keeps the choice for this visit only). */
export function saveGgcVProfile(on: boolean): void {
  try {
    if (on) window.localStorage.removeItem(GGC_VPROFILE_KEY);
    else window.localStorage.setItem(GGC_VPROFILE_KEY, '0');
  } catch { /* private window: the choice lasts this visit */ }
}
/** The 📊 checkbox hover on the 🅰️ page — the Watch's sentence with the tab's OWN label (read at render, never at module
 *  load; a rename of the tab moves the sentence with it). */
export const ggcVProfileTitle = (): string =>
  `Volume profile on every ${TAB_META.gajjala_aplus.label} chart — remembered in this browser`;
/** symbol → its served block (the SAME parsed object, never a copy). */
export type GgcVpBy = Readonly<Record<string, GgwVProfile>>;
/** [C5] the ONE empty profile map — the board, the hook and the ⤢ view all import it. */
export const GGC_VP_NONE: GgcVpBy = Object.freeze({});
