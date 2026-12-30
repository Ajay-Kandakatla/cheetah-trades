/* GajjalaWatchTile — the 👀 Watch's tile, frame and ⤢ full-screen view, shared (2026-11-16, ggcard3 spec §3.3, WP-A).
 *
 * A PURE MOVE out of GajjalaWatchBoard.tsx (phoneNow / usePhone / useFitBox / Frame / Tile / Stretch → GgwStretch) so
 * the 🚩 Gajjala cards open the SAME three-chart view, never a second implementation. Ajay 2026-11-16: "Also when I
 * click on a card from any of the Gajjala I would like us to open the 3 chart extension like in the Watch list..." and
 * "Actually instead of 3 mins make it 15 mins timeframe".
 *
 * Additions, every one opt-in (the Watch passes none of them, so its DOM is byte-identical):
 *   - `order` on GgwStretch / Tile → ggwStretchFrames(row.frames, order) (default GGW_STRETCH_ORDER, the Watch's 15/5/1
 *     since 2026-11-23);
 *   - `kind` on GgwStretch → `ggw-stretch--${kind}` + data-kind on the root (absent → today's root exactly);
 *   - a frame with no bars and a SERVED `empty_text` prints those words in place of the chart (caption still printed);
 *   - a frame with a SERVED `as_of_et` prints its own stamp chip in the caption (`⚠️ ` on a served `stale`, the head
 *     chip's exact look). Watch frames carry neither key → no chip.
 * The FE composes no word about a stock here: every string is served, except the structural glyphs.
 *
 * 🤖 2026-11-17 (watch-auto spec §3.6, WP-C) — Ajay: "Can you add more stocks in to watch list basically I need
 * portentials from Gajjals's 1 min and regular and also Audited potentials with good volume to Watchlist on an
 * interval.. Remove as they are not progressing". A row the server added carries `auto`: the tile head prints its served
 * chip after SYM (hover = the served added / volume / leaving words) and the ✕ title is its served `remove_title`.
 * Rows without `auto` (his, the 🚩 cards) render exactly as before.
 *
 * 🎯 2026-11-17 (spec ggwaplus) — Ajay: "Also add an A+ tag on watch list as they become A+". A row with a served
 * `aplus` block prints its chip right after SYM (text verbatim, hover = the served title). No block → nothing.
 *
 * 🩳 2026-11-18 (spec sinote §3.5, WP fe-watch) — Ajay: "When there are extreme cases of short interest make a not for
 * them on reversal squeeze like percentage of short interest on the tickers card and also on watch list". `siNote` on
 * Tile / GgwStretch (the Watch passes it; GgCardView does not, so the 🚩 card's ⤢ view is unchanged) mounts
 * GgSiExtremeNote after the 🤖 chip: the SERVED short form verbatim, hover = the served sentence, nothing when the read
 * is not extreme. Display only; UNMEASURED (eod-audits/research/2026-11-17_si_cradle_squeeze/report.md).
 *
 * 👀 2026-11-18 (cardview spec §3.4, WP-A) — Ajay: "I need the watch list kinda chart formant view video view as default
 * here too from the tabs pages". The 🚩 / 🧪 card grid draws THIS tile; three opt-in props on Tile, none passed by the
 * Watch (its DOM is byte-identical):
 *   - `stack` → the frames stacked in `order` (the ⤢ block) on a board tile, `ggw-charts--stack` + testid
 *     `ggw-stack-charts`; a fitted empty frame (served words, no bars) gets flexGrow 0 there, so the words take their own
 *     height and the charts the rest (the ⤢ view keeps flexGrow 1 on every frame);
 *   - `extra` → caller content right after SYM (absent → nothing);
 *   - `onRemove` is optional → no ✕ without it (a 🚩 card cannot be removed from a board).
 * And `data-empty="1"` on a Frame that prints its served empty words (a Watch frame never carries `empty_text`).
 *
 * 🏷️ 2026-11-18 (spec wtags §3.4, WP-B) — Ajay: "Also add Short Interest tag and other tags on top of stock ticker
 * information for me to read, like here". `tags` on Tile / GgwStretch (the Watch passes it; the 🚩 / 🧪 card grid and
 * GgCardView never do → their DOM is byte-identical) mounts GgwTagsRow (its own module, GajjalaWatchTags.tsx) as the
 * FIRST child of the tile, above the head. This file mounts no house chip itself.
 *
 * 🗂 2026-11-22 (spec watch_org rev 4 §3.5, WP-FE-WATCH) — Ajay: "I need gajjalas watch tab little more organized. With
 * less info …" and "Manual ones I add them need to be on top then auto intraday..". Two opt-in props on Tile, one on
 * GgwStretch — the Watch passes them ONLY when the server serves sections; the 🚩 / 🧪 card grid and GgCardView never do,
 * so their DOM (and the card_watch_off snapshot) is byte-identical:
 *   - `compact` → head = SYM · 🎯 · the served setup chip · float · 🚫 · 🩳 EXTREME · row text · from_session · as-of
 *     ONLY when stale · 🔔 rang · ⋯ ⤢ ↗ ✕; then the ONE served time line (GgwProvLine); then the ⋯ drawer (GgwDrawer —
 *     the tags row, the 🤖 chip, every served title, the non-stale as-of); then the charts. Each testid once per tile.
 *   - `drawerOpen` → the drawer starts open (the ⤢ view).
 * `usePhone` keeps its export and signature (the 📅 runners strip imports it).
 *
 * 📈📐 2026-11-23 (vwapzones spec §3.9, WP fe-watch) — Ajay: "can you add vwap and supply demand zone in the daily time
 * frame on the watch list please" · "Can you remove 3 mins just add 15 mins instead.. So 1 min, 5 and 15 accross board" ·
 * "Add vwap and supply demand too". The frames are SERVED 1m / 5m / 15m (1-min on top, the 5-/15-min pair below; ⤢ 15/5/1);
 * the VWAP curve and the dashed daily-zone bands ride in each frame's served tile (PatternChart draws them). This file adds:
 *   - GgwLevelsLine — the row's served daily-zones line (text verbatim, hover = the served title): under the head on a
 *     plain tile, inside the ⋯ drawer on a compact one (GajjalaWatchCompact mounts it there). No served text → nothing.
 *   - `seed` on Frame — the forming 5- / 15-min candle from the row's own 1-min chart (lib/ggwLive.ggwSeedLive), folded
 *     ONLY when GGW_SEED_FORMING is on (BUILT, OFF — HIS CALL #13); off, the forming candle is main's exactly.
 *
 * ▶ 2026-11-24 (spec ggrun §3.5, WP fe-run) — Ajay: "On the Watch list I need a run button to run against Gajjalas rules
 * of a stock to see for patterns of 5 patterns he has especially reversal squeeze.. so can check for patterns mid day
 * when I can add a small slide in in the chart window …". ONE opt-in prop `run` on Tile and GgwStretch (the Watch passes
 * it; GgCardGrid / GgCardView never do → their DOM is byte-identical): `run.button` rides the action group right after
 * `actions` (board AND ⤢ view); while `run.open` the chart window gains `ggw-charts--run` and `run.panel` as its LAST
 * child (a pending tile hosts it in `ggw-dark ggw-run-host` after its pending words). Closed → today's DOM exactly.
 *
 * 🧘 2026-11-27 (spec gglike §3.9, WP fe-watch) — Ajay: "find calmer and better setups..". A compact tile prints the
 * SERVED GG-like chip (GajjalaWatchCompact.GgwGgLikeChip) right after the setup chip; the ✓ / ✗ rows sit in the ⋯ drawer.
 * Nothing is hidden, toggled or stored; a row without a served block draws nothing new. UNMEASURED.
 *
 * 📊 2026-12-01 (spec vpbtn §3.9, WP fe) — Ajay: "...like the rules button give me a volume profile button. at the
 * bottom". ONE opt-in prop `foot` on Tile and GgwStretch (forwarded): drawn as the LAST child of the tile section, after
 * the charts / pending block. The Watch passes it while 📊 is on; the 🚩 / 🧪 card grid and GgCardView never do → their
 * DOM is byte-identical.
 *
 * 📍 2026-12-02 (spec pblines rev 5 §3.4, WP fe-ui) — Ajay: "...add good potential entry lines on these watch lists.. Like
 * after pull backs like now line vs Better entries based on the AMD or ICT type of logic please". Frame passes its shown
 * tile through useGgwPbTile at the ONE draw seam (the served `src` "pb" lines hidden while the board's 📍 box is
 * unticked; no provider or ticked → the SAME tile object). A non-compact Tile mounts the CLOSED 📍 fold (GgwPbFold) right
 * after the 📐 levels line; a compact tile prints the rows in the ⋯ drawer. A row without `pb_lines` draws nothing new.
 * 🔴 Outside Gajjala's playbook; display only; UNMEASURED.
 *
 * ⇄ 2026-12-06 (spec tvchart rev 2 §3.6, WP fe-mount) — Ajay: "Since we have full night trading enabled.. Can you
 * actually use Traderview charts please. Give me a toggle for traderview.. I will add the indicators manually. but I want
 * you to hook up our massive data in to trader view." A TV-style card draws ONE `tvc-wrap` box (TvcHost) in place of the
 * frames, the run panel last; a pending tile draws no chart of either kind.
 *
 * ⇄ 2026-12-07 (spec tvdefault rev 2 §3.8, WP fe-mount) — Ajay: "Can you default trading view on the top not the button
 * on the chart itself the house button but on the top." · "Also make it available on all Gajjals tabs and hide the
 * gajjals audited tab.. Not using it". The per-card chip is gone: the tile reads `useTvcShown(row.symbol)` (the page's
 * scope + the ONE remembered pick, TV by default + this card's own House fall-back) and hands the chart the row's SERVED
 * entry / trigger and stop lines (lib/tvcLevels.tvcLevelsOf — none for a row that is not `ok` or is another session's).
 * The House branches are the pre-12-06 DOM again.
 *
 * ⇄📊 2026-12-07 (spec tvvp §3.4, WP-B tvvp-wire) — Ajay: "Also anyway to see volume profile from our Trading view
 * chart?" The TV chart gets the row's SERVED 📊 profile through the board's context (`useGgwVpOf`: the same 📊 tick and
 * 📊 refresh overlay as the House frame; no provider — the 🚩 / 🧪 cards — or the tick off → null). Never re-binned.
 * Display only, 🔴 outside Gajjala's playbook, UNMEASURED.
 * 📊🅰️ 2026-12-15 (spec aplusvp §3.3): the 🅰️ Past A+ board (GajjalaBoard) and its ⤢ (GgCardView) now provide the same
 * context — each card's own served block, under the cards' own tick. Every other 🚩 / 🧪 card grid still provides none.
 * No code change here: the Frame and the TV chart read the context only.
 *
 * 📖 2026-11-29 (spec l2book §3.13, WP fe-wire) — Ajay: "Do we have any live order book to render something like this",
 * then "Let's do IBKR with API please". ONE opt-in prop `book` on Tile and GgwStretch (GgCardView and the Watch's ⤢ pass
 * it for the owner; the board tiles and the 🚩 / 🧪 card grid never do), honoured ONLY in the ⤢ view (`onUnstretch` set):
 * `book.button` rides the action group right after the frames menu; while `book.open` the chart window gains
 * `ggw-charts--book`, every Frame gets `heat` (→ PatternChart's `depthHeat`, built from the frame's OWN served
 * `start_epoch` and `frame_min * 60`; a frame lacking either passes nothing) and `book.panel` is the window's LAST child,
 * after the ▶ Rules panel (a tile with no frames hosts it in `ggw-dark ggw-book-host`). On a board tile `book` is ignored.
 * GgwBookSlot is a structural twin of DepthBookSlot: this file imports nothing from the depth files. 🔴 outside
 * Gajjala's playbook; display only, UNMEASURED — no alert, gate, push or sort reads it.
 *
 * 〰️ 2026-12-28 (ema-overlay spec_all_charts rev 2 §3.4) — Ajay, relayed: "EMA 9, EMA 21 and EMA 50 visible by DEFAULT on
 * ALL charts in the strategy scans". ONE opt-in prop `ema` on Frame, Tile and GgwStretch (the 🚩 cards, their ⤢ and the
 * old 👀 board pass it): the frame's tile goes through lib/emaOverlay.withEmaOverlay BEFORE the live fold, a line the
 * server could not compute is one short note in the caption, and a 50 that starts late is named only in the caption
 * label's hover title. Luk and the 👀 Watch List hand over tiles that are merged already and never pass it. Absent → the
 * DOM as before. The 50 is not one of Gajjala's lines: no rule reads it.
 *
 * ⤢ 2026-12-29 (spec shared-expand rev 2 §3.6) — Ajay, relayed: "Reuse the currently working Gajjala ⤢ expanded view as the
 * single shared component". TWO opt-in props on Tile and GgwStretch: `view` (lib/tvcView: the frame, the stored bars, the
 * daily zones and 🔑 lines of the shared view, handed to the TV chart; with it an empty row still draws that chart, with its
 * words, never empty House frames) and `guide` (a button right before ⤡, ⤢ only). Absent → the DOM as before, pinned by
 * GajjalaWatchTile.view_off_2026_12_29.snapshot.test.tsx. Display only. */
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from 'react';
import { createPortal } from 'react-dom';
import {
  GGW_DRAWER, GGW_FIT_GROW, GGW_LIVE_EMA_TIP, GGW_PAGER, GGW_PHONE_MQ, GGW_SEED_FORMING, GGW_STRETCH, ggwChartHeight, ggwFitViewBoxH,
  ggwFitViewW, ggwSplitFrames, ggwStretchFrames, ggwStretchTitle, type GgwFrame, type GgwRow,
} from '../lib/gajjalaWatch';
import { ggwLiveFrame, ggwSeedLive, type GgwLiveBar, type GgwLiveSym } from '../lib/ggwLive';
import { ggwFramesShown } from '../lib/ggwFrames';
import { GgSiExtremeNote } from './GgSiExtremeNote';
import { GgHardToBorrowChip } from './GgHardToBorrow';
import { GgSsrChip } from './GgSsr';
import { GgwBrokerChip, GgwFloatChip, GgwTagsRow, type GgwTagsCtx } from './GajjalaWatchTags';
import { GgwDrawer, GgwGgLikeChip, GgwLevelsLine, GgwProvLine, GgwSetupChip } from './GajjalaWatchCompact';
import { GgTapeTags } from './GgTapeTags';   // 🏷 2026-12-10 (spec tapetags §3.7)
import { GgwGgEntryLine } from './GgwGgEntry';   // 🎯 2026-12-02 (spec ggentry §3.6)
import { GgwPendingPanel, ggwPendingPanelShown } from './GajjalaWatchPending';
import { GgSfChip } from './GgSfChip';   // 🎓 2026-12-13 (stockfessor §3.8): the served Stock Fessor tag
import { GgwNightChip } from './GgwNightChip';   // 🌙 2026-12-06 (spec overnight §3.4)
import { openYahoo, yahooTitle, YAHOO_LABEL } from '../lib/yahooLink';
import { openTvChart, tvLinkTestId, tvTitle, TV_LABEL } from '../lib/tvChart';
import { PATTERN_CHART_VIEW_W, PatternChart } from './PatternChart';
import { EmaBlinkDot } from './EmaBlink';
import { SymbolLink, SymbolText } from './SymbolLink';   // 2026-12-26 (ticker links): the head's symbol opens SEPA; the chart still does not
import { emaBlinkLine } from '../lib/emaBlink';
import { tfBarMin } from '../lib/chartMaps';
import { emaStates, withEmaOverlay } from '../lib/emaOverlay';   // 〰️ 2026-12-28 (spec_all_charts §3.4)
import { EMA_BASE } from '../lib/ema';
import type { EmaPeriod } from '../lib/emaTrio';
import type { EmaOverlayCtl } from '../hooks/useEmaOverlay';
import { EmaShortNote } from './EmaShortNote';
import { useGgwVpOf, useGgwVpTile } from '../hooks/useGgwVProfile';   // 📊 2026-11-29 (spec vprofile): the served profile on the shown tile
import { useGgwPbTile } from '../hooks/useGgwPbLines';   // 📍 2026-12-02 (spec pblines §3.4): hides the served "pb" lines while unticked
import { GgwPbFold } from './GgwPbLines';   // 📍 2026-12-02 (spec pblines §3.4): the CLOSED fold on a non-compact tile
import { TvcHost, useTvcShown } from './TvcMount';   // ⇄ 2026-12-07 (spec tvdefault §3.8): the TV-style chart, TV by default
import { tvcLevelsOf } from '../lib/tvcLevels';   // ⇄ 2026-12-07: the card's served entry / trigger + stop lines, verbatim
import type { TvcView } from '../lib/tvcView';   // ⤢ 2026-12-29 (spec shared-expand §3.6)
import { tvcZonesOf } from '../lib/tvcZones';
import { DailyRangeRow, DailyRangeScope } from './DailyRange';   // 2026-12-30 (spec atr9-adr9 §3.6): the served ATR9 / ADR9
import '../styles/gajjalaWatch.css';

/** ▶ 2026-11-24 (spec ggrun): the run slot a Tile / GgwStretch draws — the board builds it (GgwRunRules). */
export type GgwRunSlot = { button: ReactNode; panel: ReactNode; open: boolean };

/** 📖 2026-11-29 (spec l2book §3.13): the order-book slot a ⤢ Tile / GgwStretch draws — the caller builds it
 *  (DepthBookSlot.useDepthBookSlot). A structural twin of DepthBookSlot; `heat.cols` = the depth store's columns. */
export type GgwBookSlot = {
  button: ReactNode; panel: ReactNode; open: boolean;
  heat?: { cols: ReadonlyArray<{ t: number; dt: number; bp: number[]; bs: number[]; ap: number[]; as: number[] }> };
};

function phoneNow(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia(GGW_PHONE_MQ).matches;
}

export function usePhone(): boolean {
  const [phone, setPhone] = useState<boolean>(phoneNow);
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const m = window.matchMedia(GGW_PHONE_MQ);
    const h = () => setPhone(m.matches);
    h();
    m.addEventListener?.('change', h);
    return () => m.removeEventListener?.('change', h);
  }, []);
  return phone;
}

/** In a fitted tile: the viewBox height that fills this chart's measured box (null → the GGW_CHART_H height). */
function useFitBox(box: RefObject<HTMLDivElement>, fit: boolean): { w: number; h: number } | null {
  const [h, setH] = useState<{ w: number; h: number } | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!fit || !el) { setH(null); return; }
    const measure = () => {
      const r = el.getBoundingClientRect();
      const w = ggwFitViewW(r.width, PATTERN_CHART_VIEW_W);
      const vh = ggwFitViewBoxH(r.width, r.height, w);
      setH((p) => (vh == null ? null : p && p.w === w && p.h === vh ? p : { w, h: vh }));
    };
    measure();
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, [box, fit]);
  return h;
}

/** 〰️ '5-min' for a frame token (a served label can carry a whole sentence); an unknown token → its served label. */
const frameWord = (f: GgwFrame): string => { const m = tfBarMin(f.tf); return m == null ? f.label : `${m}-min`; };

/** 〰️ '5-min EMA 50 starts 11:05' — only while the 50 is on and its first value is not on the chart's first bar; else null.
 *  Takes the frame BEFORE the merge. */
export function ggwEma50Start(f: GgwFrame, on: ReadonlySet<EmaPeriod>): string | null {
  const from = emaStates(f.tile, on).find((s) => s.period === EMA_BASE)?.from;
  return from ? `${frameWord(f)} EMA ${EMA_BASE} starts ${from}` : null;
}

export function Frame({ f, phone, fit, style, live, seed, volAvg, heat, ema }: {
  f: GgwFrame; phone: boolean; fit: boolean; style?: CSSProperties;
  /** This frame's forming bars (lib/ggwLive), or undefined → the stored frame exactly as served. */
  live?: GgwLiveBar[];
  /** 📈 2026-11-23: the row's 1-min frame + its live 1-min bars — folded by ggwSeedLive ONLY when GGW_SEED_FORMING is on. */
  seed?: { f1: GgwFrame | null; live1?: GgwLiveBar[] };
  /** 👀 2026-11-27 (spec watch5m §3.5): the 50-bar average-volume line on this chart — forwarded to PatternChart's `volAvg`.
   *  ABSENT → not passed at all (today's pane, the line drawn). */
  volAvg?: boolean;
  /** 📖 2026-11-29 (spec l2book §3.13): the open book's depth columns → PatternChart's `depthHeat` on this frame's OWN served
   *  grid. ABSENT, or an axis without `start_epoch` / `frame_min` → `depthHeat` is not passed at all (today's chart). */
  heat?: GgwBookSlot['heat'];
  /** 〰️ 2026-12-28: which of EMA 9 / 21 / 50 to draw. ABSENT → the tile exactly as handed over (merged by its caller). */
  ema?: EmaOverlayCtl;
}) {
  const box = useRef<HTMLDivElement>(null);
  const fitH = useFitBox(box, fit);
  const blink = emaBlinkLine(f.ema_blink);
  const hasSeed = !!seed;
  const f1 = seed?.f1 ?? null;
  const live1 = seed?.live1;
  /* 📈 [O2] OFF (the shipped value) → `live` itself, so the forming candle is main's byte for byte. */
  const bars = useMemo(() => (GGW_SEED_FORMING && hasSeed ? ggwSeedLive(f, live, f1, live1) : live),
    [f, live, f1, live1, hasSeed]);
  /* 〰️ the merge, once per served frame and choice, BEFORE the live fold (so the 50 gets its live tip like the 9 and 21). */
  const emaOn = ema?.on;
  const { drawn, starts } = useMemo(() => {
    if (!emaOn) return { drawn: f, starts: null };
    const tile = withEmaOverlay(f.tile, emaOn);
    return { drawn: tile === f.tile ? f : { ...f, tile }, starts: ggwEma50Start(f, emaOn) };
  }, [f, emaOn]);
  /* The SAME frame object when nothing is live, so PatternChart's memo skips the redraw. */
  const shown = useMemo(() => ggwLiveFrame(drawn, bars, { emaTip: GGW_LIVE_EMA_TIP }), [drawn, bars]);
  const vpTile = useGgwVpTile(shown.tile);   /* 📊 2026-11-29 */
  const pbTile = useGgwPbTile(vpTile);   /* 📍 2026-12-02 */
  /* 2026-11-16 (ggcard3): no stored bars and SERVED words → the words in place of an empty chart. */
  const empty = f.tile.bars.length === 0 && f.empty_text ? f.empty_text : null;
  const heatCols = heat?.cols;
  const heatStart = shown.axis?.start_epoch ?? null;
  const heatMin = shown.axis?.frame_min ?? null;
  const depthHeat = useMemo(
    () => (heatCols && heatStart != null && heatMin != null ? { cols: heatCols, startEpoch: heatStart, slotSec: heatMin * 60 } : null),
    [heatCols, heatStart, heatMin]);
  return (
    <figure className="ggw-frame" data-tf={f.tf} data-testid={`ggw-frame-${f.tile.symbol}-${f.tf}`} style={style}
            data-empty={empty ? '1' : undefined}>
      <div className="ggw-chartbox" ref={box}>
        {empty ? (
          <p className="ggw-line ggw-frame-empty" data-testid={`ggw-frame-empty-${f.tile.symbol}-${f.tf}`}>{empty}</p>
        ) : (
          <PatternChart tile={pbTile} chartOnly emaStyle="bold" axis={shown.axis}
                        candleLook={f.tf === '1m' ? '1m' : undefined}
                        barMin={tfBarMin(f.tf) ?? undefined}
                        viewW={fit && fitH ? fitH.w : undefined}
                        height={fit && fitH ? fitH.h : ggwChartHeight(f.tf, phone)}
                        {...(volAvg === undefined ? {} : { volAvg })}
                        {...(depthHeat ? { depthHeat } : {})} />
        )}
      </div>
      <figcaption className="ggw-cap">
        {/* 🔀 the served 9/21 EMA cross blinker of THIS frame — the dot first, then its served sentence as one chip; the
            chart box itself carries no dot (C9: the svg's top-right holds the price axis). */}
        <EmaBlinkDot block={f.ema_blink} testid={`ggw-ema-blink-dot-${f.tile.symbol}-${f.tf}`} />
        <span className="ggw-cap-label" title={starts ?? undefined}>{f.uptrend ? `${f.label} · ${f.uptrend.short}` : f.label}</span>
        {f.held ? <span className="ggw-chip ggw-held" data-testid="ggw-held">{f.held.text}</span> : null}
        {/* 📶 the served base-count line of the 5-min frame (the ONE engine's card line), verbatim; hover = served title */}
        {f.run_bases ? (
          <span className="ggw-chip ggw-bases" data-testid="ggw-bases" title={f.run_bases.title || undefined}>
            {f.run_bases.text}
          </span>
        ) : null}
        {blink ? (
          <span className="ggw-chip ema-blink-chip" data-testid={`ggw-ema-blink-${f.tile.symbol}-${f.tf}`}
                title={blink.title || undefined}>
            {blink.text}
          </span>
        ) : null}
        {/* 2026-11-16 (ggcard3 C3): THIS frame's own served stamp (its source doc), the head chip's exact look; a Watch
            frame carries no `as_of_et` → no chip. */}
        {f.as_of_et != null ? (
          <span className={`ggw-chip ggw-asof${f.stale ? ' ggw-warn' : ''}`} data-testid={`ggw-frame-asof-${f.tile.symbol}-${f.tf}`}>
            {f.stale ? '⚠️ ' : ''}{f.as_of_et}
          </span>
        ) : null}
        {emaOn && !empty ? <EmaShortNote tile={f.tile} on={emaOn} frame={frameWord(f)} /> : null}
      </figcaption>
    </figure>
  );
}

export function Tile({ row, phone, fit, removeLabel, focused, onRemove, busy, onStretch, onUnstretch, offPage, onPrev, onNext, live, order, siNote,
  stack, extra, tags, actions, compact, drawerOpen, run, frames, one, volAvg, framesMenu, foot, book, ema, view, guide }: {
  row: GgwRow; phone: boolean; fit: boolean; removeLabel: string | null; focused: boolean; busy: boolean;
  /** This row's forming bars per frame — the caller passes them only when the tile is shown and ggwRowLive(row). */
  live?: GgwLiveSym;
  /** ✕ removes this name (the Watch). ABSENT → no ✕ at all (a 🚩 / 🧪 card tile). */
  onRemove?: (sym: string) => void;
  /** On the board: ⤢ opens this tile full screen. */
  onStretch?: (sym: string) => void;
  /** In the full-screen view: ⤡ goes back (and ✕ is not offered there — no remove one click from closing). */
  onUnstretch?: () => void;
  /** Not on the current page: kept mounted (its charts keep their bars) but not shown. */
  offPage?: boolean;
  /** In the full-screen view: ◀ ▶ step to the previous / next stock of HIS list. */
  onPrev?: () => void;
  onNext?: () => void;
  /** The full-screen frame order (absent → GGW_STRETCH_ORDER, the Watch's 15 / 5 / 1). */
  order?: ReadonlyArray<string>;
  /** 🩳 2026-11-18: mount the served EXTREME short-interest note in the head (the Watch only; absent → today's DOM). */
  siNote?: boolean;
  /** 2026-11-18: a board tile with its frames stacked in `order` (the 🚩 / 🧪 card grid); absent → the Watch's split. */
  stack?: boolean;
  /** 2026-11-18: caller content drawn right after SYM (the card grid's own head); absent → nothing. */
  extra?: ReactNode;
  /** 🏷️ 2026-11-18: the Watch's tags row above the head (the Watch only; the 🚩 / 🧪 card grid and GgCardView never
   *  pass it → their DOM is byte-identical). */
  tags?: GgwTagsCtx;
  /** 🚫 2026-11-19 (spec watchfid): Watch-only action buttons, FIRST in the action group (before ⤢, away from ✕); never in
   *  the ⤢ view. Absent → today's DOM (the 🚩 / 🧪 grid, GgCardView and GgwStretch never pass it). */
  actions?: ReactNode;
  /** 🗂 2026-11-22: the organised tile (the Watch in org mode only); absent → today's DOM exactly. */
  compact?: boolean;
  /** 🗂 2026-11-22: a compact tile's ⋯ drawer starts open (the ⤢ view); absent → closed. */
  drawerOpen?: boolean;
  /** ▶ 2026-11-24 (spec ggrun): the Watch's run button + its slide-in panel (open → drawn in the chart window). Absent →
   *  today's DOM (the 🚩 / 🧪 card grid and GgCardView never pass it). */
  run?: GgwRunSlot;
  /** 👀 2026-11-27 (spec watch5m §3.5, Ajay: "Only 5 mins may be give me option in our existing Watch charts to disable all
   *  15 and all 1 min"): the frames ticked on (lib/ggwFrames — read ONLY through ggwFramesShown). ABSENT → every served
   *  frame (the retired 1-min page). Since 2026-11-28 the 🚩 / 🧪 card grid and card click pass their own remembered choice. */
  frames?: ReadonlyArray<string>;
  /** 👀 2026-11-27: the BOARD's dense flag (ggwDenseMode — one rule, never re-derived here). With exactly one frame shown on
   *  a board tile (not ⤢, not `stack`) → the one-chart tile (`ggw-tile--one`, `ggw-one-charts`). Absent → today's tile. */
  one?: boolean;
  /** 👀 2026-11-27: forwarded to every Frame (false → no average-volume line). Absent → today's line. */
  volAvg?: boolean;
  /** 👀 2026-11-27: the frames menu (GgwFramesMenu), drawn in the action group right after the ▶ Rules button. Absent →
   *  nothing. */
  framesMenu?: ReactNode;
  /** 📊 2026-12-01 (spec vpbtn): the Watch's footer (GgwVpRefreshFoot) — the LAST child of the section. Absent → today's
   *  DOM exactly. */
  foot?: ReactNode;
  /** 📖 2026-11-29 (spec l2book §3.13): the owner's order-book button + panel + heat — honoured ONLY in the ⤢ view
   *  (`onUnstretch` set); a board tile ignores it entirely. Absent → today's DOM. */
  book?: GgwBookSlot;
  /** 〰️ 2026-12-28 (spec_all_charts §3.4): forwarded to every Frame — EMA 9 / 21 / 50 from the served `ema_overlay`. A caller
   *  whose tiles are merged already (Luk, the 👀 Watch List) must NOT pass it. Absent → today's DOM. */
  ema?: EmaOverlayCtl;
  /** ⤢ 2026-12-29: the shared expanded view, handed to the TV chart. Absent → today's DOM. */
  view?: TvcView;
  /** ⤢ 2026-12-29: the guide button, right before ⤡ — ⤢ view only. Absent → today's DOM. */
  guide?: ReactNode;
}) {
  const [open, setOpen] = useState<boolean>(!!drawerOpen);
  /* 👀 2026-11-27: the frames this tile draws; `f1` / `seedOf` keep reading the SERVED row.frames (the 5-min seed is
   * unchanged whether the 1-min chart is shown or not). */
  const shownFrames = frames ? ggwFramesShown(row.frames, frames) : row.frames;
  const { top, pair } = ggwSplitFrames(shownFrames);
  /* 📈 2026-11-23: every non-1m frame gets the row's 1-min frame + its live bars as `seed` when `live` is given (folded only
   * when GGW_SEED_FORMING is on — Frame). The 1-min frame itself never seeds. */
  const f1 = row.frames.find((x) => x.tf === '1m') ?? null;
  const seedOf = (f: GgwFrame) => (live && f !== f1 ? { f1, live1: live.by[f1?.tf ?? ''] } : undefined);
  const stacked = !onUnstretch && !!stack;
  const isOne = !!one && !onUnstretch && !stack && shownFrames.length === 1;
  const runOpen = !!run?.open;
  /* ⇄ 2026-12-07 (spec tvdefault §3.8): `tvOn` = the page allows it (scope + owner) AND the ONE pick is TV AND this card
   * has not fallen back to House. The levels are the row's served lines, re-drawn, never re-computed. */
  const tvOn = useTvcShown(row.symbol);
  const tvLevels = useMemo(() => tvcLevelsOf(row), [row]);
  const tvVp = useGgwVpOf(row.symbol);
  /* 📊 2026-12-15 — Ajay: "When I check volume profule all the charts shrink like this not showing the MACD and Volume
   * indicators" → "I wanna see all of them in a small view". On a TV card the 📊 footer rides in the chart's toolbar
   * row instead of a row under the chart, so ticking 📊 costs the chart no height. House cards keep it at the bottom. */
  const tvShown = !!(tvOn && (view || ((onUnstretch || stacked || isOne) && shownFrames.length) || top || pair.length));   /* ⇄📊 2026-12-07 (spec tvvp): the served profile for the TV chart */
  const daily = view?.daily;
  const tvZones = useMemo(() => (daily === undefined ? undefined : tvcZonesOf(row.frames, daily)), [row.frames, daily]);
  const bk = onUnstretch ? book : undefined;
  const bookOpen = !!bk?.open;
  /* 🤖 2026-11-17: an auto-added row's × carries its served title (removed until tomorrow); his rows keep `rm`. */
  const rm = row.auto?.remove_title ?? (removeLabel ? `${removeLabel} ${row.symbol}` : row.symbol);
  const autoTitle = row.auto
    ? [row.auto.added_text, row.auto.volume_text, row.auto.leaving_text].filter(Boolean).join(' · ') || undefined
    : undefined;
  return (
    <DailyRangeScope block={row.daily_range} frames={row.frames} live={live} sw={view?.range}>
    <section className={`ggw-tile${compact ? ' ggw-tile--compact' : ''}${focused ? ' ggw-tile-focus' : ''}${isOne ? ' ggw-tile--one' : ''}`}
             id={onUnstretch ? undefined : `ggw-${row.symbol}`}
             data-testid={onUnstretch ? `ggw-stretch-tile-${row.symbol}` : `ggw-tile-${row.symbol}`} data-state={row.state}
             hidden={offPage || undefined}>
      {tags && !compact ? <GgwTagsRow row={row} room={tags.room} study={tags.study} /> : null}
      {tags && !compact ? <GgTapeTags symbol={row.symbol} form="card" testid={`ggw-tt-${row.symbol}`} /> : null}
      <div className="ggw-tile-head">
        <b className="ggw-sym"><SymbolLink symbol={row.symbol} tap /></b>
        {extra ?? null}
        {/* 🎯 the served A+ chip (spec ggwaplus 2026-11-17) — its text verbatim, hover = the served title. No block → no chip. */}
        {row.aplus ? (
          <span className="ggw-chip ggw-aplus" data-testid="ggw-aplus" title={row.aplus.title ?? undefined}>
            {row.aplus.text}
          </span>
        ) : null}
        {/* 🎓 2026-12-13 (stockfessor spec §3.8): the served Stock Fessor tag right after the 🎯 chip — text verbatim, hover =
            the served title; no served `sf_text` → nothing. A label: it seats, sorts and rings nothing. */}
        <GgSfChip row={row} testid="ggw-sf" />
        {/* 🌙 2026-12-06 (spec overnight §3.4): the served overnight chip — text verbatim, hover = the served title; no block →
            nothing. Compact: the ONE time line (GgwProvLine) carries it instead, never twice. */}
        {compact ? null : <GgwNightChip row={row} />}
        {/* 🗂 2026-11-22 compact head: the served setup chip, then the float and 🚫 chips (the drawer's tags row omits them). */}
        {compact ? <GgwSetupChip row={row} /> : null}
        {/* 🧘 2026-11-27 (spec gglike §3.9): the served GG-like chip of THAT setup, right after it (a span; its ✓ / ✗ rows
            are in the ⋯ drawer). Display only — nothing on the Watch is hidden by it. No served block → nothing. */}
        {compact ? <GgwGgLikeChip row={row} /> : null}
        {compact ? <GgwFloatChip row={row} /> : null}
        {compact ? <GgwBrokerChip row={row} /> : null}
        {compact ? <GgTapeTags symbol={row.symbol} form="head" testid={`ggw-tt-${row.symbol}`} /> : null}
        {/* 🤖 the served auto chip (watch-auto 2026-11-17) — its text verbatim; hover = the served added / volume /
            leaving words. A row without `auto` (his, a 🚩 card) draws nothing here. Compact: behind ⋯. */}
        {row.auto && !compact ? (
          <span className="ggw-chip ggw-auto" data-testid="ggw-auto" title={autoTitle}>{row.auto.text}</span>
        ) : null}
        {/* 🩳 the served EXTREME short-interest note (sinote 2026-11-18) — the served short form verbatim; nothing when
            the read is not extreme, stale or missing. */}
        {siNote ? <GgSiExtremeNote symbol={row.symbol} testid={`ggw-si-extreme-${row.symbol}`} /> : null}
        {/* 🔒 2026-11-22: the served Hard to borrow tag, short form (the Watch only, behind the same siNote prop). */}
        {siNote ? <GgHardToBorrowChip symbol={row.symbol} testid={`ggw-htb-${row.symbol}`} className="ggw-chip" form="short" /> : null}
        {siNote ? <GgSsrChip symbol={row.symbol} testid={`ggw-ssr-${row.symbol}`} className="ggw-chip" form="short" /> : null}
        {/* ⏳ 2026-11-19 (watchnew2 §3.5): a pending row's words print in the BODY (GgwPendingPanel), never twice. */}
        {row.text && !ggwPendingPanelShown(row) ? (
          <span className={`ggw-line ggw-row-text${row.stale ? ' ggw-warn' : ''}`} data-testid="ggw-row-text">
            <SymbolText symbol={row.symbol} text={row.text} />
          </span>
        ) : null}
        {row.from_session ? <span className="ggw-chip ggw-from" data-testid="ggw-from">{row.from_session}</span> : null}
        {row.as_of_et && (!compact || row.stale) ? (
          <span className={`ggw-chip ggw-asof${row.stale ? ' ggw-warn' : ''}`} data-testid="ggw-asof">
            {row.stale ? '⚠️ ' : ''}{row.as_of_et}
          </span>
        ) : null}
        {row.rang.map((r, i) => (
          <span key={`${r.frame}-${r.at_et}-${i}`} className="ggw-chip ggw-rang" data-testid="ggw-rang">{r.text}</span>
        ))}
        <span className="ggw-actions">
          {actions && !onUnstretch ? actions : null}
          {run?.button ?? null}
          {framesMenu ?? null}
          {bk ? bk.button : null}
          {compact ? (
            <button type="button" className="ggw-btn ggw-drawer-btn" aria-expanded={open}
                    aria-controls={`ggw-drawer-${row.symbol}${onUnstretch ? '-x' : ''}`}
                    title={open ? GGW_DRAWER.closeTitle : GGW_DRAWER.openTitle}
                    aria-label={`${open ? GGW_DRAWER.closeTitle : GGW_DRAWER.openTitle} ${row.symbol}`}
                    data-testid={`ggw-drawer-btn-${row.symbol}`} onClick={() => setOpen((o) => !o)}>
              {GGW_DRAWER.glyph}
            </button>
          ) : null}
          {onStretch ? (
            <button type="button" className="ggw-btn ggw-stretch-btn" title={ggwStretchTitle(row.symbol)}
                    aria-label={ggwStretchTitle(row.symbol)} data-testid={`ggw-stretch-btn-${row.symbol}`}
                    onClick={() => onStretch(row.symbol)}>
              {GGW_STRETCH.open}
            </button>
          ) : null}
          {/* Ajay 2026-11-23: "Also add traderview charts on charts please.." — TV ↗ right BEFORE Yahoo ↗. A 3-frame tile
              has no single frame, so NO interval rides: his TradingView opens his last-used interval. */}
          <button type="button" className="ggw-btn ggw-tv" title={tvTitle(row.symbol)}
                  aria-label={tvTitle(row.symbol)} data-testid={tvLinkTestId(row.symbol)}
                  onClick={(e) => openTvChart(e, row.symbol)}>
            {TV_LABEL}
          </button>
          <button type="button" className="ggw-btn ggw-yahoo" title={yahooTitle(row.symbol)}
                  aria-label={yahooTitle(row.symbol)} onClick={(e) => openYahoo(e, row.symbol)}>
            {YAHOO_LABEL}
          </button>
          {onPrev ? (
            <button type="button" className="ggw-btn ggw-pager-btn" title={GGW_PAGER.prevTitle}
                    aria-label={GGW_PAGER.prevTitle} data-testid="ggw-stretch-prev" onClick={onPrev}>
              {GGW_PAGER.prev}
            </button>
          ) : null}
          {onNext ? (
            <button type="button" className="ggw-btn ggw-pager-btn" title={GGW_PAGER.nextTitle}
                    aria-label={GGW_PAGER.nextTitle} data-testid="ggw-stretch-next" onClick={onNext}>
              {GGW_PAGER.next}
            </button>
          ) : null}
          {onUnstretch && guide ? guide : null}
          {onUnstretch ? (
            <button type="button" className="ggw-btn ggw-unstretch" title={GGW_STRETCH.closeTitle}
                    aria-label={GGW_STRETCH.closeTitle} data-testid="ggw-unstretch" onClick={onUnstretch}>
              {GGW_STRETCH.close}
            </button>
          ) : onRemove ? (
            <button type="button" className="ggw-btn ggw-remove" title={rm} aria-label={rm} disabled={busy}
                    onClick={() => onRemove(row.symbol)}>
              {'✕'}
            </button>
          ) : null}
        </span>
      </div>
      {/* 🎯 2026-12-02 (spec ggentry §3.6): GG's served entry chip — inside the compact time line, else its own .ggw-prov row. */}
      {compact ? <GgwProvLine row={row} /> : <GgwGgEntryLine row={row} />}
      {/* 📐 2026-11-23: the served daily-zones line — under the head here; inside the ⋯ drawer on a compact tile. */}
      {compact ? null : <GgwLevelsLine row={row} />}
      {/* 📍 2026-12-02 (spec pblines §3.4): the served pullback-lines words in a CLOSED fold — never on the landing face;
          a compact tile prints them inside the ⋯ drawer instead. */}
      {compact ? null : <GgwPbFold row={row} />}
      {compact ? <GgwDrawer row={row} open={open} tags={tags} domId={`ggw-drawer-${row.symbol}${onUnstretch ? '-x' : ''}`} /> : null}
      {/* ⇄ 2026-12-06: a TV-style card → ONE container in place of the frames (the run panel last); otherwise today's
          containers. 2026-12-07: no chip on the card — the switch is at the top of the board. */}
      {tvShown ? (
        <div className={`ggw-dark ggw-charts tvc-wrap${runOpen ? ' ggw-charts--run' : ''}${bookOpen ? ' ggw-charts--book' : ''}`} data-testid={`tvc-wrap-${row.symbol}`}>
          <TvcHost symbol={row.symbol} big={!!onUnstretch} live={live} levels={tvLevels} vprofile={tvVp}
                   toolbarExtra={foot ?? undefined} view={view} zones={tvZones} />
          {runOpen && run ? run.panel : null}
          {bookOpen ? bk!.panel : null}
        </div>
      ) : (onUnstretch || stacked || isOne) && shownFrames.length ? (
        <div className={`ggw-dark ggw-charts ${isOne ? 'ggw-charts--one' : 'ggw-charts--stretch'}${stacked ? ' ggw-charts--stack' : ''}${runOpen ? ' ggw-charts--run' : ''}${bookOpen ? ' ggw-charts--book' : ''}`}
             data-testid={stacked ? 'ggw-stack-charts' : isOne ? 'ggw-one-charts' : 'ggw-stretch-charts'}>
          {ggwStretchFrames(shownFrames, order).map((f) => (
            <Frame key={f.tf} f={f} phone={phone} fit={fit}
                   style={fit ? { flexGrow: stacked && f.tile.bars.length === 0 && f.empty_text ? 0 : 1 } : undefined}
                   live={live?.by[f.tf]} seed={seedOf(f)} volAvg={volAvg} ema={ema}
                   {...(bookOpen && bk!.heat ? { heat: bk!.heat } : {})} />
          ))}
          {runOpen ? run!.panel : null}
          {bookOpen ? bk!.panel : null}
        </div>
      ) : top || pair.length ? (
        <div className={runOpen ? 'ggw-dark ggw-charts ggw-charts--run' : 'ggw-dark ggw-charts'}>
          {top ? (
            <Frame f={top} phone={phone} fit={fit} style={fit ? { flexGrow: GGW_FIT_GROW.top } : undefined}
                   live={live?.by[top.tf]} volAvg={volAvg} ema={ema} />
          ) : null}
          {pair.length ? (
            /* 👀 2026-11-27: with `frames` given, a pair of ONE frame is full width → its share is that frame's own
               GGW_CHART_H height (GGW_FIT_GROW.pair is the half-width pair's). No `frames` → today's share. */
            <div className="ggw-frame-pair"
                 style={fit ? { flexGrow: frames && pair.length === 1 ? ggwChartHeight(pair[0].tf, false) : GGW_FIT_GROW.pair } : undefined}>
              {pair.map((f) => <Frame key={f.tf} f={f} phone={phone} fit={fit} live={live?.by[f.tf]} seed={seedOf(f)} volAvg={volAvg} ema={ema} />)}
            </div>
          ) : null}
          {runOpen ? run!.panel : null}
        </div>
      ) : (
        <>
          <GgwPendingPanel row={row} />
          {runOpen ? <div className="ggw-dark ggw-run-host">{run!.panel}</div> : null}
          {bookOpen ? <div className="ggw-dark ggw-book-host">{bk!.panel}</div> : null}
        </>
      )}
      {tvShown ? null : <DailyRangeRow />}
      {tvShown ? null : foot ?? null}
    </section>
    </DailyRangeScope>
  );
}

/** ⤢ One tile over the whole window (portal on <body>, so no transformed ancestor clips the fixed layer). Esc, ⤡ or a
 *  click on the dark margin closes it; the page under it does not scroll while it is open. The tile re-renders from
 *  the board's own rows, so the minute GET keeps moving its bars. */
export function GgwStretch({ row, phone, removeLabel, onClose, onStep, live, order, kind, siNote, tags, compact, run,
  frames, volAvg, framesMenu, foot, book, ema, view, guide }: {
  row: GgwRow; phone: boolean; removeLabel: string | null; onClose: () => void; onStep: ((d: -1 | 1) => void) | null;
  live?: GgwLiveSym;
  /** The frame order, top to bottom (absent → GGW_STRETCH_ORDER). */
  order?: ReadonlyArray<string>;
  /** Who opened it: 'card' = a 🚩 card; absent → the Watch's root exactly (no modifier class, no data-kind). */
  kind?: 'watch' | 'card';
  /** 🩳 2026-11-18: forwarded to the Tile (the Watch passes it; a 🚩 card does not). */
  siNote?: boolean;
  /** 🏷️ 2026-11-18: forwarded to the Tile (the Watch passes it; a 🚩 card does not). */
  tags?: GgwTagsCtx;
  /** 🗂 2026-11-22: the organised tile, its ⋯ drawer OPEN (the Watch in org mode only; absent → today's view). */
  compact?: boolean;
  /** ▶ 2026-11-24: forwarded to the Tile (the Watch passes it; a 🚩 card does not). */
  run?: GgwRunSlot;
  /** 👀 2026-11-27 (spec watch5m §3.5, Ajay: "on the expanded view I need 5 mins by default"): forwarded to the Tile (never
   *  `one`) — the frames on, the average line, the frames menu. The Watch's ⤢ passes them; since 2026-11-28 the 🚩 / 🧪
   *  card click passes its own remembered choice (docs/gajjala/cards_5m_only_2026_11_28.md); absent → every served frame. */
  frames?: ReadonlyArray<string>;
  volAvg?: boolean;
  framesMenu?: ReactNode;
  /** 📊 2026-12-01 (spec vpbtn): forwarded to the Tile (the Watch passes it while 📊 is on; a 🚩 card does not). */
  foot?: ReactNode;
  /** 📖 2026-11-29 (spec l2book §3.13): forwarded to the Tile (GgCardView / the Watch's ⤢ pass it for the owner). Absent →
   *  today's view exactly. */
  book?: GgwBookSlot;
  /** 〰️ 2026-12-28: forwarded to the Tile (GgCardView for a 🚩 card, the old 👀 board's ⤢). Absent → today's view exactly. */
  ema?: EmaOverlayCtl;
  /** ⤢ 2026-12-29: forwarded to the Tile (the shared expanded view). Absent → today's view exactly. */
  view?: TvcView;
  /** ⤢ 2026-12-29: forwarded to the Tile — the guide button beside ⤡. Absent → today's view exactly. */
  guide?: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      else if (onStep && e.key === 'ArrowLeft') onStep(-1);
      else if (onStep && e.key === 'ArrowRight') onStep(1);
    };
    document.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = prev; };
  }, [onClose, onStep]);
  useEffect(() => {
    (document.querySelector('[data-testid="ggw-unstretch"]') as HTMLElement | null)?.focus?.();
  }, []);
  return createPortal(
    <div className={kind ? `ggw-stretch ggw-stretch--${kind}` : 'ggw-stretch'} data-kind={kind}
         role="dialog" aria-modal="true" aria-label={ggwStretchTitle(row.symbol)}
         data-testid="ggw-stretch" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className={`ggw-grid ggw-grid--stretch${phone ? '' : ' ggw-grid--fit'}`}>
        <Tile row={row} phone={phone} fit={!phone} removeLabel={removeLabel} focused={false} busy={false}
              onRemove={() => {}} onUnstretch={onClose} live={live} order={order} siNote={siNote} tags={tags} run={run}
              frames={frames} volAvg={volAvg} framesMenu={framesMenu} foot={foot} book={book} ema={ema}
              view={view} guide={guide}
              {...(compact ? { compact: true, drawerOpen: true } : {})}
              onPrev={onStep ? () => onStep(-1) : undefined} onNext={onStep ? () => onStep(1) : undefined} />
      </div>
    </div>,
    document.body,
  );
}
