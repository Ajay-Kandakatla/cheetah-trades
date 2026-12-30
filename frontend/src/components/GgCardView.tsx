/* GgCardView — 🚩 Gajjala card click → the ⤢ three-chart view (15-min / 5-min / 1-min), 2026-11-16 (ggcard3 spec §3.4).
 *
 * Ajay 2026-11-16: "Also when I click on a card from any of the Gajjala I would like us to open the 3 chart extension like
 * in the Watch list... Also put a SEPA page link for it separaetely on the card I I want to but default its 3 chart
 * extension with 1 min, 3 min and 5 mins" and then "Actually instead of 3 mins make it 15 mins timeframe".
 *
 * The 👀 Watch's OWN full-screen view (components/GajjalaWatchTile GgwStretch — never a second implementation) over ONE
 * read-only GET (GGC_PATH/{symbol}, backend chart_maps/gajjala/card_frames.py) that serves the three frames from the docs
 * the 🚩 5-min pass and the 1-minute loop already store. The card's served lines / bands / markers / plan line overlay
 * the frames (lib/gajjalaCardView.ggcRow).
 *
 *  - Cadence [C1]: ONE GET in an effect whose deps are EXACTLY [at, boardSeq] — the open symbol and the board's own
 *    landed-GET counter. Never the tiles array or `card`: the board re-renders on every quotes batch (≈ 1/s in RTH) and
 *    hands a new tiles array each time. Newest wins (seq ref); the previous GET is aborted.
 *  - Live: the board's EXISTING stream (no interest POST here — the board's useCardLive holds it): every `gajjala.update`
 *    quotes batch of THIS board's variant is folded by lib/ggwLive.ggwApplyBatch(…, variant) against
 *    ggwFrameMetas([row]) — a stale frame (its own served `stale`) or a stale / prior-session row carries no forming bar.
 *  - Words: every sentence about the stock is served; the FE types only GGC_FETCH_FAILED (no payload to serve one).
 *
 *  - 🚩 2026-11-28 (spec gg5m rev 2 §3.6, WP cards) — Ajay: "Make the same checkboxs in expand for other times but default
 *    view should be exact same as Watch list pretty much in all Gajjalas". Opt-in `fx` (the board's useGgcFrames): ⤢ draws
 *    ggcFramesFor(…).tfs on the cards' OWN ⤢ choice (5-min by default; a card read on another frame keeps it), the
 *    Watch's frames menu in the ⤢ head (a frame drawn beyond the choice shows ticked + disabled), the average line off
 *    unless ticked. The GET, its deps and the live fold are untouched: every served frame is still fetched and folded.
 *    Absent → every served frame, no menu (the retired 1-min page).
 *
 *  - 📖 2026-11-29 (spec l2book §3.13, WP fe-wire) — Ajay: "Do we have any live order book to render something like
 *    this", then "Let's do IBKR with API please". Opt-in `book` (the board's owner flag, passed DOWN — this view never
 *    reads /auth/me): useDepthBookSlot(book === true) builds the ⤢ view's 📖 Book button, panel and heat for the open
 *    symbol, its last price = the newest live close when the row is live (lib/depthBook.depthLastPrice). Absent / false →
 *    no button and no request to any depth route (today's view exactly). 🔴 outside Gajjala's playbook; UNMEASURED.
 *
 *  - 📊🅰️ 2026-12-15 (spec aplusvp rev 2 §3.3, WP fe-wire) — Ajay: "Can I get volume profile in past A+ too please default
 *    on on all the charts". Opt-in `vp` (the 🅰️ Past A+ board's own tick, passed DOWN — this view reads no storage key):
 *    the view provides the 👀 Watch's GgwVpCtx for its OWN payload's served `vprofile` (none → GGC_VP_NONE) and the ⤢
 *    frames menu gains the 📊 checkbox with the 🅰️ hover. Absent → no provider, no checkbox (today's view exactly). No
 *    extra GET. 🔴 outside Gajjala's playbook; UNMEASURED.
 *
 *  - 〰️ 2026-12-28 (ema-overlay spec_all_charts rev 2 §3.4): opt-in `ema` (the board's one Gajjala choice) → the frames draw
 *    EMA 9 / 21 / 50, and while the House chart is drawn the ⤢ frames menu gains the three switches and, under them, the
 *    start time of a 50 that begins after its chart does. Absent → today's view exactly. No extra GET.
 *
 *  - ⤢ 2026-12-29 (spec shared-expand rev 2 §3.6): opt-in `view` and `guide`, forwarded to GgwStretch untouched (the shared
 *    expanded view, and the guide button beside ⤡). Absent → today's view exactly.
 *
 * DISPLAY ONLY, UNMEASURED — a chart view is information, not an entry. Nothing here rings, gates, sizes or trades. */
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { API } from '../lib/apiBase';
import { subscribe, type BusEvent } from '../lib/eventBus';
import { GG_UPDATE_EVENT, parseGgUpdate } from '../lib/cardLive';
import { ggwRowLive, type GgwRow } from '../lib/gajjalaWatch';
import { ggwApplyBatch, ggwFrameMetas, type GgwFrameMeta, type GgwLiveMap } from '../lib/ggwLive';
import {
  GGC_FETCH_FAILED, GGC_NO_FRAMES, GGC_STRETCH_ORDER, GGC_VP_NONE, ggcPath, ggcRow, ggcVProfileTitle, parseGgc, type GgcPayload,
} from '../lib/gajjalaCardView';
import { GgwVpCtx, type GgwVpCtxValue } from '../hooks/useGgwVProfile';   // 📊🅰️ 2026-12-15 (spec aplusvp §3.3)
import type { GgTile } from '../lib/gajjala';
import { GgwStretch, usePhone } from './GajjalaWatchTile';
import { ggwEma50Start } from './GajjalaWatchTile';   // 〰️ 2026-12-28
import { useTvcShown } from './TvcMount';
import type { EmaOverlayCtl } from '../hooks/useEmaOverlay';
import { GgwFramesMenu } from './GgwFramesMenu';
import { ggcOwnTf } from '../lib/gajjalaCardView';
import { GGC_FRAMES_WORDS, GGW_FRAMES_WORDS, ggcFrameOptions, ggcFramesFor } from '../lib/ggwFrames';
import { useGgcHeldOptions, type GgcFramesCtl } from '../hooks/useGgwFrames';
import { depthLastPrice } from '../lib/depthBook';
import { useDepthBookSlot } from './DepthBookSlot';
import type { TvcView } from '../lib/tvcView';

type Load =
  | { at: string; kind: 'ok'; p: GgcPayload }
  | { at: string; kind: 'error'; reason: string | null }
  | { at: string; kind: 'failed' };

export function GgCardView({ card, at, variant, boardSeq, onClose, onStep, look, fx, book, vp, ema, view, guide }: {
  /** The OPEN card (the board's drawn tile) — its lines / bands / markers / plan line overlay the frames. */
  card: GgTile;
  /** The open symbol. */
  at: string;
  /** The board's variant key — the bus `variant` its quotes batches carry. */
  variant: string;
  /** GajjalaBoard's landed-GET counter — with `at`, the ONLY refetch cadence. */
  boardSeq: number;
  onClose: () => void;
  /** null with one card (the Watch rule: no ◀ ▶). */
  onStep: ((d: -1 | 1) => void) | null;
  /** 📺 the board's toggle (2026-11-17); the frames are already bold + dark + on the served axis, so the look only strips
   *  the overlay: no 🧪 band, no ➖ diamonds, BUY/STOP/now + the A+ tag kept. Never a GET input. */
  look?: 'video';
  /** 🚩 2026-11-28: the cards' ⤢ frames choice + the average line (the board's useGgcFrames — it outlives this view).
   *  Absent → every served frame, the average line on, no menu. */
  fx?: Pick<GgcFramesCtl, 'stretch' | 'volAvg' | 'toggleStretch' | 'toggleVolAvg'>;
  /** 📖 2026-11-29: the board's owner flag → the ⤢ 📖 Book (the server's 404 stays the real gate). Absent → no button,
   *  no request to any depth route. */
  book?: boolean;
  /** 📊🅰️ 2026-12-15: the 🅰️ Past A+ board's 📊 tick (its own key, read by the board). Absent → no profile, no checkbox. */
  vp?: { on: boolean; toggle: () => void };
  /** 〰️ 2026-12-28: EMA 9 / 21 / 50 (the 🚩 variant only). Absent → the served curves as they are, no switches. */
  ema?: EmaOverlayCtl;
  /** ⤢ 2026-12-29: the shared expanded view, handed in and forwarded. Absent → today's view. */
  view?: TvcView;
  /** ⤢ 2026-12-29: the guide button beside ⤡. Absent → none. */
  guide?: ReactNode;
}) {
  const phone = usePhone();
  const bk = useDepthBookSlot(book === true);
  const [load, setLoad] = useState<Load | null>(null);
  const seq = useRef(0);

  useEffect(() => {
    const my = ++seq.current;
    const ctrl = typeof AbortController === 'function' ? new AbortController() : null;
    fetch(`${API}${ggcPath(at)}`, { credentials: 'include', cache: 'no-store', signal: ctrl?.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((j: unknown) => {
        if (my !== seq.current) return;
        const p = parseGgc(j);
        if (p && p.state === 'ok') setLoad({ at, kind: 'ok', p });
        else if (p && p.state === 'error') setLoad({ at, kind: 'error', reason: p.reason });
        else setLoad((prev) => (prev && prev.at === at && prev.kind === 'ok' ? prev : { at, kind: 'failed' }));
      })
      .catch(() => {
        if (my !== seq.current) return;
        /* a failed RE-read keeps the frames already on screen for this symbol; a failed first read prints the sentence */
        setLoad((prev) => (prev && prev.at === at && prev.kind === 'ok' ? prev : { at, kind: 'failed' }));
      });
    return () => { ctrl?.abort(); };
  }, [at, boardSeq]);

  const cur = load && load.at === at ? load : null;
  const payload = cur && cur.kind === 'ok' ? cur.p : null;
  const row = useMemo<GgwRow>(() => {
    if (payload) return ggcRow(card, payload, look);
    if (cur && cur.kind === 'error') return { symbol: at, state: 'error', text: cur.reason ?? GGC_FETCH_FAILED, ...GGC_NO_FRAMES };
    if (cur && cur.kind === 'failed') return { symbol: at, state: 'error', text: GGC_FETCH_FAILED, ...GGC_NO_FRAMES };
    return { symbol: at, state: 'loading', text: null, ...GGC_NO_FRAMES };
  }, [card, payload, cur, at, look]);

  /* the live tail — the board's own stream, folded per (symbol, frame) on the served grid */
  const [live, setLive] = useState<GgwLiveMap>({});
  useEffect(() => { setLive({}); }, [at]);
  const metas = useMemo<Record<string, GgwFrameMeta[]>>(() => ggwFrameMetas([row]), [row]);
  const metasRef = useRef(metas);
  metasRef.current = metas;
  useEffect(() => {
    if (typeof EventSource === 'undefined') return;
    let alive = true;
    const off = subscribe(GG_UPDATE_EVENT, (evt: BusEvent) => {
      if (!alive) return;
      const u = parseGgUpdate(evt?.payload);
      if (!u || u.kind !== 'quotes' || u.variant !== variant) return;
      setLive((prev) => ggwApplyBatch(prev, u, metasRef.current, variant));
    });
    return () => { alive = false; off(); };
  }, [variant]);

  /* 🚩 2026-11-28: what ⤢ draws (draw time only, never stored) and the menu over the row's own served frames; the held
   * options keep the menu mounted while ◀ ▶ waits on the next GET. */
  const draw = fx ? ggcFramesFor(row.frames, fx.stretch, ggcOwnTf(card)) : null;
  const opts = useGgcHeldOptions(ggcFrameOptions([row]));
  const served = opts.map((o) => o.tf);
  const tvShown = useTvcShown(at);
  const emaOn = ema?.on;
  const drawTfs = draw ? draw.tfs.join(',') : null;
  const lateStarts = useMemo(() => (emaOn && !tvShown
    ? row.frames.filter((f) => drawTfs == null || drawTfs.split(',').includes(f.tf))
      .map((f) => ggwEma50Start(f, emaOn)).filter((n): n is string => n != null) : []), [emaOn, tvShown, row, drawTfs]);
  const menu = fx && opts.length ? (
    <GgwFramesMenu options={opts} on={fx.stretch} onToggle={(tf) => fx.toggleStretch(served, tf)}
                   volAvg={fx.volAvg} onVolAvg={fx.toggleVolAvg} testid="ggc-sframes" title={GGW_FRAMES_WORDS.stretchTitle}
                   vprofile={vp ? { on: vp.on, onToggle: vp.toggle, title: ggcVProfileTitle() } : undefined}
                   emas={ema && !tvShown ? { ctl: ema, notes: lateStarts } : undefined}
                   dailyRange={!tvShown && !!row.daily_range}
                   extra={draw && draw.why
                     ? { tfs: draw.extra, title: draw.why === 'own' ? GGC_FRAMES_WORDS.ownOn : GGC_FRAMES_WORDS.everyOn,
                         tick: draw.why === 'own' }
                     : undefined} />
  ) : null;

  /* 📊🅰️ 2026-12-15: the context for THIS view's own payload only (the served block, the same parsed object) */
  const prof = payload?.vprofile ?? null;
  const vpOn = vp ? vp.on : null;
  const vpCtx = useMemo<GgwVpCtxValue | null>(
    () => (vpOn == null ? null : { on: vpOn, by: prof ? { [row.symbol]: prof } : GGC_VP_NONE }), [vpOn, prof, row.symbol]);

  const liveSym = ggwRowLive(row) ? live[row.symbol] : undefined;
  const drawn = (
    <GgwStretch kind="card" row={row} order={GGC_STRETCH_ORDER} phone={phone} removeLabel={null}
                onClose={onClose} onStep={onStep} live={liveSym}
                frames={draw ? draw.tfs : undefined} volAvg={fx ? fx.volAvg : undefined} framesMenu={menu ?? undefined}
                book={bk.slotOf(row.symbol, depthLastPrice(row, liveSym))} ema={ema} view={view} guide={guide} />
  );
  return vp ? <GgwVpCtx.Provider value={vpCtx}>{drawn}</GgwVpCtx.Provider> : drawn;
}

export default GgCardView;
