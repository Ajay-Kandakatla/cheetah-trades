/* ⇄ The TV-style chart's mount on the shared Watch tile (2026-12-06, spec tvchart rev 2 §3.6, WP fe-mount).
 *
 * Ajay 2026-12-06: "Since we have full night trading enabled.. Can you actually use Traderview charts please. Give me a
 * toggle for traderview.. I will add the indicators manually. but I want you to hook up our massive data in to trader view."
 *
 * Four pieces, all in the page from the first paint (the chart itself is a lazy chunk):
 *   - useTvcAllowed — fails CLOSED: not denied AND (TVC_AUDIENCE 'signed_in' OR a 👀 Watch tile OR the ➕/➖ list phase
 *     already read 'ok'). It reads the list store PASSIVELY (useGgwListPhase) — it never starts the list GET.
 *   - TvcFlipChip — the ⇄ TV button placed in a card's charts container; nothing at all for anyone not allowed.
 *   - TvcHost — the box that holds the chart: mounted only while in / near the window (ONE IntersectionObserver on
 *     itself, GGW_NEAR_MARGIN; no observer → mounted), loaded through lazyWithReload, never a raw lazy / a static import.
 *   - TvcBoundary — a chart that throws takes down its own box (fault words + ⇄ House + ↻), never the page.
 * Display only: nothing here pushes, alerts, seats, gates or sorts. The House chart's marks stay on the House chart. */
import { Component, Suspense, useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from 'react';
import { useGgwListPhase } from '../lib/ggWatchList';
import { TVC_AUDIENCE, useTvcOn } from '../lib/tvcStore';
import { TVC_WORDS, tvcTickOf } from '../lib/tvcBars';
import { GGW_NEAR_MARGIN } from '../lib/ggwScroll';
import { lazyWithReload } from '../lib/lazyWithReload';
import type { GgwLiveSym } from '../lib/ggwLive';
import '../styles/tvcMount.css';

const TvcChart = lazyWithReload(() => import('./TvcChart'));

export const TVC_FLIP_LABEL = '⇄ TV';
export const TVC_FLIP_TITLE = 'TradingView-style chart on our own Massive bars (in the app)';
/** The way back to the card's own chart (§3.7 wording). */
const HOUSE_LABEL = '⇄ House';
const HOUSE_TITLE = 'Back to the House chart (its trigger, stop and zone marks)';
const RETRY_LABEL = '↻';

/** Every hook is called on every render; the answer is false until one of the three owner signals is in. */
export function useTvcAllowed(watch: boolean): boolean {
  const { denied } = useTvcOn('');
  const phase = useGgwListPhase();
  if (denied) return false;
  return TVC_AUDIENCE === 'signed_in' || watch || phase === 'ok';
}

/** The tile draws the TV-style chart: his stored "on" for this name AND allowed. */
export function useTvcShown(symbol: string, watch: boolean): boolean {
  const { on } = useTvcOn(symbol);
  const allowed = useTvcAllowed(watch);
  return on && allowed;
}

export function TvcFlipChip({ symbol, watch }: { symbol: string; watch: boolean }): JSX.Element | null {
  const allowed = useTvcAllowed(watch);
  const { flip } = useTvcOn(symbol);
  if (!allowed) return null;
  return (
    <button type="button" className="tvc-flip" data-testid={`tvc-flip-${symbol}`} aria-pressed="false"
            title={TVC_FLIP_TITLE} aria-label={`${TVC_FLIP_TITLE} ${symbol}`}
            onClick={(e) => { e.preventDefault(); e.stopPropagation(); flip(); }}>
      {TVC_FLIP_LABEL}
    </button>
  );
}

function HouseBtn({ onHouse, symbol }: { onHouse: () => void; symbol: string }) {
  return (
    <button type="button" className="tvc-house" data-testid={`tvc-house-${symbol}`} title={HOUSE_TITLE}
            onClick={(e) => { e.preventDefault(); e.stopPropagation(); onHouse(); }}>
      {HOUSE_LABEL}
    </button>
  );
}

/** One card's chart fault: the fault words + ⇄ House + ↻ (clears and mounts the chart again). Logs the error's NAME only. */
export class TvcBoundary extends Component<{ symbol: string; onHouse: () => void; children?: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  componentDidCatch(err: unknown): void {
    console.warn('tvc chart fault:', err instanceof Error ? err.name : typeof err);
  }

  render() {
    const { symbol, onHouse } = this.props;
    if (this.state.failed) {
      return (
        <p className="tvc-fault" data-testid={`tvc-fault-${symbol}`}>
          <span>{TVC_WORDS.fault}</span>
          <HouseBtn onHouse={onHouse} symbol={symbol} />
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

/** In / near the window: ONE observer on the box — built only when the margin is set and the browser has one (the
 *  useGgwScroll guard); otherwise the box counts as visible (fail open). */
function useNear(box: RefObject<HTMLDivElement>): boolean {
  const gated = GGW_NEAR_MARGIN != null && typeof IntersectionObserver === 'function';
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

export function TvcHost({ symbol, big, live }: { symbol: string; big?: boolean; live?: GgwLiveSym }): JSX.Element {
  const { flip } = useTvcOn(symbol);
  const box = useRef<HTMLDivElement>(null);
  const near = useNear(box);
  const tick = useMemo(() => tvcTickOf(live), [live]);
  return (
    <div className={`tvc-host${big ? ' tvc-host--big' : ''}`} data-testid={`tvc-host-${symbol}`} ref={box}>
      {near ? (
        <TvcBoundary key={symbol} symbol={symbol} onHouse={flip}>
          <Suspense fallback={(
            <p className="tvc-wait" data-testid={`tvc-wait-${symbol}`}>
              <span>{TVC_WORDS.loading}</span>
              <HouseBtn onHouse={flip} symbol={symbol} />
            </p>
          )}>
            <TvcChart symbol={symbol} big={!!big} visible tick={tick} onHouse={flip} />
          </Suspense>
        </TvcBoundary>
      ) : null}
    </div>
  );
}
