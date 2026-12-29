/* ⇄ The TV-style chart's mount on the shared Watch tile (2026-12-06, spec tvchart rev 2 §3.6, WP fe-mount).
 *
 * Ajay 2026-12-06: "Since we have full night trading enabled.. Can you actually use Traderview charts please. Give me a
 * toggle for traderview.. I will add the indicators manually. but I want you to hook up our massive data in to trader view."
 *
 * Ajay 2026-12-07 (spec tvdefault rev 2 §3.7, WP fe-mount): "Can you default trading view on the top not the button on
 * the chart itself the house button but on the top." · "Also make it available on all Gajjals tabs and hide the gajjals
 * audited tab.. Not using it"
 *
 * Five pieces, all in the page from the first paint (the chart itself is a lazy chunk):
 *   - useTvcAllowed — fails CLOSED: a TvcScopeContext provider (set by the PAGE), `on`, not denied AND (TVC_AUDIENCE
 *     'signed_in' OR the 👀 Watch tab OR the served owner flag). No provider = House everywhere and no switch.
 *   - useTvcShown — allowed AND the ONE remembered pick is 'tv' AND this card has not fallen back to House.
 *   - TvcTopSwitch — the ONE `TV | House` switch in a board head (kind 'ggw' = the Watch head, 'phase' = the 🚩 (5) row).
 *     `stretchOnly` (the 🚩 board with its Watch layout off): the ⤢ glyph leads it and both titles say the small cards
 *     keep the House chart. Nothing at all for anyone not allowed. Since 12-07 there is no per-card chip.
 *   - TvcHost — the box that holds the chart: mounted only while in / near the window (ONE IntersectionObserver on
 *     itself, GGW_NEAR_MARGIN; no observer → mounted), loaded through lazyWithReload, never a raw lazy / a static import.
 *     It hands the card's served entry / trigger and stop levels to the chart, untouched — and (12-07, spec tvvp §3.4;
 *     Ajay: "Also anyway to see volume profile from our Trading view chart?") the 👀 Watch row's served 📊 profile,
 *     untouched (null / absent when the 📊 tick is off or the card has none).
 *   - TvcBoundary — a chart that throws takes down its own box (fault words + House chart + ↻), never the page.
 *     "House chart" puts THAT card on the House chart for this page visit; a tap on the top switch clears it.
 *     Nothing falls back by itself.
 * 🏆 2026-12-18 (spec big winners rev 1 §3.7, WP-3): TvcHost takes an optional LOCKED `preset` (lib/tvcPreset.ts),
 * forwarded to the chart; with one there is no House fall-back (onHouse a no-op, the fault box shows the words + ↻ only).
 * Absent → today's DOM.
 * ⤢ 2026-12-29 (spec shared-expand rev 2 §3.5 / §3.6): the shared expanded view. The scope's `force` draws the TV chart
 * whatever the saved pick is; TvcHost takes an optional `view` + `zones`, forwarded to the chart, and with a view there is
 * no House fall-back (as with a preset), so a fault here never flips a Gajjala card. Absent → today's DOM.
 * Display only: nothing here pushes, alerts, seats, gates or sorts. */
import { Component, Suspense, useContext, useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from 'react';
import { TVC_AUDIENCE, TvcScopeContext, useTvcCardHouse, useTvcChart, type TvcChartPick } from '../lib/tvcStore';
import { TVC_WORDS, tvcTickOf } from '../lib/tvcBars';
import type { TvcLevel } from '../lib/tvcLevels';
import type { TvcVProfile } from '../lib/tvcVProfile';
import type { TvcPreset } from '../lib/tvcPreset';
import type { TvcView } from '../lib/tvcView';
import type { BandSpec } from '../lib/zoneChart';
import { GGW_STRETCH } from '../lib/gajjalaWatch';
import { GGW_NEAR_MARGIN } from '../lib/ggwScroll';
import { lazyWithReload } from '../lib/lazyWithReload';
import type { GgwLiveSym } from '../lib/ggwLive';
import '../styles/tvcMount.css';

const TvcChart = lazyWithReload(() => import('./TvcChart'));

const RETRY_LABEL = '↻';

/** Every hook is called on every render. Fails CLOSED: no provider, `on` false or denied → false. */
export function useTvcAllowed(): boolean {
  const scope = useContext(TvcScopeContext);
  const { denied } = useTvcChart();
  if (!scope || !scope.on || denied) return false;
  return TVC_AUDIENCE === 'signed_in' || scope.watch || scope.owner;
}

/** The tile draws the TV-style chart: allowed AND (the scope forces it OR the pick is 'tv' and this card has not fallen
 *  back). */
export function useTvcShown(symbol: string): boolean {
  const allowed = useTvcAllowed();
  const force = useContext(TvcScopeContext)?.force === true;
  const { chart } = useTvcChart();
  const { house } = useTvcCardHouse(symbol);
  return allowed && (force || (chart === 'tv' && !house));
}

/** ⇄ 2026-12-07 — the ONE `TV | House` switch at the top of a board. No words beside it (the landing rule): the titles
 *  carry them. */
export function TvcTopSwitch(p: { kind: 'ggw' | 'phase'; stretchOnly?: boolean }): JSX.Element | null {
  const allowed = useTvcAllowed();
  const { chart, setChart } = useTvcChart();
  if (!allowed) return null;
  const cls = (on: boolean): string => (p.kind === 'ggw'
    ? `ggw-btn ggw-layout-btn tvc-top-btn${on ? ' is-on' : ''}`
    : `cm-phase-btn tvc-top-btn${on ? ' cm-phase-on' : ''}`);
  const tip = (t: string): string => (p.stretchOnly ? `${t} ${TVC_WORDS.topStretchOnly}` : t);
  const pick = (c: TvcChartPick) => () => setChart(c);
  return (
    <span className="tvc-top" role="group" aria-label={TVC_WORDS.topLabel} data-testid="tvc-top"
          data-scope={p.stretchOnly ? 'stretch' : 'cards'}>
      {p.stretchOnly ? <span className="tvc-top-scope" data-testid="tvc-top-scope" aria-hidden="true">{GGW_STRETCH.open}</span> : null}
      <button type="button" data-testid="tvc-top-tv" aria-pressed={chart === 'tv'} title={tip(TVC_WORDS.topTvTitle)}
              className={cls(chart === 'tv')} onClick={pick('tv')}>{TVC_WORDS.topTv}</button>
      <button type="button" data-testid="tvc-top-house" aria-pressed={chart === 'house'} title={tip(TVC_WORDS.topHouseTitle)}
              className={cls(chart === 'house')} onClick={pick('house')}>{TVC_WORDS.topHouse}</button>
    </span>
  );
}

function HouseBtn({ onHouse, symbol }: { onHouse: () => void; symbol: string }) {
  return (
    <button type="button" className="tvc-house" data-testid={`tvc-house-${symbol}`} title={TVC_WORDS.houseCardTitle}
            onClick={(e) => { e.preventDefault(); e.stopPropagation(); onHouse(); }}>
      {TVC_WORDS.houseCard}
    </button>
  );
}

/** One card's chart fault: the fault words + House chart + ↻ (clears and mounts the chart again). Logs the error's NAME only. */
export class TvcBoundary extends Component<{ symbol: string; onHouse: () => void; noHouse?: boolean; children?: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  componentDidCatch(err: unknown): void {
    console.warn('tvc chart fault:', err instanceof Error ? err.name : typeof err);
  }

  render() {
    const { symbol, onHouse, noHouse } = this.props;
    if (this.state.failed) {
      return (
        <p className="tvc-fault" data-testid={`tvc-fault-${symbol}`}>
          <span>{TVC_WORDS.fault}</span>
          {noHouse ? null : <HouseBtn onHouse={onHouse} symbol={symbol} />}
          <button type="button" className="tvc-retry" data-testid={`tvc-retry-${symbol}`} title={TVC_WORDS.retry}
                  onClick={(e) => { e.preventDefault(); e.stopPropagation(); this.setState({ failed: false }); }}>
            {RETRY_LABEL}
          </button>
        </p>
      );
    }
    return this.props.children ?? null;
  }
}

/** 👀 2026-12-15 — Ajay: "Can you make all watch list live charts please?" → (asked) "👀 Watch: load all cards". On the
 *  👀 Watch tab (TvcScopeContext `watch`) every card's TV chart mounts at once and stays mounted — off-screen cards too —
 *  so every chart keeps its live candle; other boards keep the near-the-window mount. Display only. false → the 12-07
 *  lazy mount everywhere. */
export const TVC_WATCH_EAGER = true;

/** In / near the window: ONE observer on the box — built only when the margin is set, the browser has one (the
 *  useGgwScroll guard) and the caller is not eager; otherwise the box counts as visible (fail open). */
function useNear(box: RefObject<HTMLDivElement>, eager = false): boolean {
  const gated = !eager && GGW_NEAR_MARGIN != null && typeof IntersectionObserver === 'function';
  const [near, setNear] = useState<boolean>(!gated);
  useEffect(() => {
    if (!gated || GGW_NEAR_MARGIN == null) { setNear(true); return; }
    const el = box.current;
    if (!el) return;
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.target === el) setNear(e.isIntersecting);
    }, { root: null, rootMargin: GGW_NEAR_MARGIN, threshold: 0 });
    io.observe(el);
    return () => io.disconnect();
  }, [box, gated]);
  return near;
}

const NO_HOUSE = (): void => {};

export function TvcHost({ symbol, big, live, levels, vprofile, toolbarExtra, preset, view, zones }: {
  symbol: string; big?: boolean; live?: GgwLiveSym; levels?: ReadonlyArray<TvcLevel>; vprofile?: TvcVProfile | null;
  /** 📊 2026-12-15: forwarded to TvcChart's toolbar row (the Watch card's 📊 button). Absent → today's DOM. */
  toolbarExtra?: ReactNode;
  /** 🏆 2026-12-18: a LOCKED chart preset; no House fall-back with one. Absent → today's DOM. */
  preset?: TvcPreset | null;
  /** ⤢ 2026-12-29: the shared expanded view; no House fall-back with one. Absent → today's DOM. */
  view?: TvcView;
  /** ⤢ 2026-12-29: the served supply / demand bands of that view (lib/tvcZones). Read only with `view`. */
  zones?: BandSpec[];
}): JSX.Element {
  const { fall: cardFall } = useTvcCardHouse(symbol);
  const noHouse = !!preset || !!view;
  const fall = noHouse ? NO_HOUSE : cardFall;
  const box = useRef<HTMLDivElement>(null);
  const scope = useContext(TvcScopeContext);
  const eager = TVC_WATCH_EAGER && scope?.watch === true;
  const near = useNear(box, eager);
  const tick = useMemo(() => tvcTickOf(live), [live]);
  return (
    <div className={`tvc-host${big ? ' tvc-host--big' : ''}`} data-testid={`tvc-host-${symbol}`} ref={box}>
      {near ? (
        <TvcBoundary key={symbol} symbol={symbol} onHouse={fall} noHouse={noHouse}>
          <Suspense fallback={(
            <p className="tvc-wait" data-testid={`tvc-wait-${symbol}`}>
              <span>{TVC_WORDS.loading}</span>
            </p>
          )}>
            <TvcChart symbol={symbol} big={!!big} visible tick={tick} onHouse={fall} levels={levels} vprofile={vprofile}
                      toolbarExtra={toolbarExtra} preset={preset} view={view} zones={zones} />
          </Suspense>
        </TvcBoundary>
      ) : null}
    </div>
  );
}
