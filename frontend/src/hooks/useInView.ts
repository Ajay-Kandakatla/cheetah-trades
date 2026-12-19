/* useInView — true while the element is inside the viewport (widened by `rootMargin`), false once it leaves.
 *
 * Follows the observer both ways, so a /sepa card chart is fetched only when its card comes into range and its SVG is
 * unmounted when the card leaves. No IntersectionObserver global (older browsers, some test hosts) reads as in view —
 * the useCardEnrichment precedent: degrade to fetching, never to a blank. */
import { useEffect, useState, type RefObject } from 'react';

/** How far outside the viewport a card chart starts loading (2026-12-18 spec §3.2). */
export const CARD_CHART_PRELOAD_MARGIN = '400px 0px';

export function useInView<T extends Element>(ref: RefObject<T>, rootMargin?: string): boolean {
  const [inView, setInView] = useState<boolean>(() => typeof IntersectionObserver === 'undefined');

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') {
      setInView(true);
      return;
    }
    const el = ref.current;
    if (!el) return;
    const obs = new IntersectionObserver(
      (entries) => {
        let seen: boolean | null = null;
        for (const e of entries) if (e.target === el) seen = e.isIntersecting;
        if (seen != null) setInView(seen);
      },
      rootMargin ? { rootMargin } : undefined,
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [ref, rootMargin]);

  return inView;
}
