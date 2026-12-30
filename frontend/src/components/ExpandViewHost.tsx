/* ⤢ The one host of the shared expanded chart (2026-12-29, spec shared-expand rev 2 §3.4, package E). The GgRunChartHost
 * pattern, mounted ONCE in App.tsx beside the chat widget.
 *
 * Nothing is rendered or loaded while closed, or for anyone but the owner; the one thing asked is who the user is
 * (/auth/me, once, only when no other component already has). A tap on a card's ⤢ (lib/expandView) loads
 * the chart, which portals itself onto <body>; closing unmounts it, and its requests, streams and listeners go with it.
 *
 * Escape: this listener sits on `document` in the BUBBLE phase, the node ⤢'s own listener sits on, so ⤢ still closes while
 * the event never reaches `window`, where the SEPA page listens to go back. Never capture: that would starve ⤢ itself. An
 * open menu, an armed drawing tool and the guide take their Escape before it gets here.
 *
 * It closes when the page changes, on Back / Forward, and on a link to the page it is on (the ticker inside ⤢); not on a
 * page REPLACING its own query string (Chart Maps does).
 * Focus goes back to the button that opened it. One usage tick per open. Display only. */
import { Component, Suspense, useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useLocation, useNavigationType } from 'react-router-dom';
import { closeExpandView, useExpandAllowed, useExpandOpen, type ExpandOpen } from '../lib/expandView';
import { lazyWithReload } from '../lib/lazyWithReload';
import { useCurrentUser } from '../hooks/useUser';
import { trackFeature } from '../lib/usageTracker';
import '../styles/expandView.css';

const ExpandView = lazyWithReload(() => import('./ExpandView'));
const DIALOG = '.ggw-stretch';

function Cover({ children, alert }: { children: ReactNode; alert?: boolean }) {
  return createPortal(
    <div className="expand-cover" role={alert ? 'alert' : 'status'} data-testid="expand-cover">
      <span>{children}</span>
      <button type="button" className="expand-cover-close" onClick={closeExpandView}>Close</button>
    </div>,
    document.body,
  );
}

/** A chart that cannot be loaded or drawn must not take the page (or the whole app shell) down with it. */
class ExpandBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <Cover alert>The full chart could not be opened.</Cover> : this.props.children;
  }
}

function OpenHost({ open }: { open: ExpandOpen }) {
  const opener = useRef(open.opener);
  opener.current = open.opener;

  // Layout effect, never a passive one: from the second open on the chart chunk is already loaded, so the chart's own Escape
  // listener (a passive effect of a child) would register first, close ⤢, and the event would go on to the SEPA page.
  useLayoutEffect(() => {
    trackFeature(`expand-view:open:${open.from}`);
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      if (!document.querySelector(DIALOG)) closeExpandView();        // still loading, or it could not be drawn
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      const back = opener.current;
      if (back && document.contains(back)) back.focus({ preventScroll: true });
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    /* 2026-12-30: an alert open and a normal one of the same stock never share a mounted view (its ticks are React state) */
    <ExpandBoundary key={open.alert ? `${open.symbol}:alert` : open.symbol}>
      <Suspense fallback={<Cover>Loading the chart…</Cover>}>
        <ExpandView open={open} onClose={closeExpandView} />
      </Suspense>
    </ExpandBoundary>
  );
}

export default function ExpandViewHost(): JSX.Element | null {
  // The buttons read the CACHED /auth/me answer and never ask. On a phone the bar's avatar is folded away, so on a SEPA
  // page nobody had asked and no ⤢ was drawn (found in the 375 px walk, 2026-12-29). The host is on every page: it asks
  // once (the hook's own cache makes it a no-op when the answer is already there). The app's own api, never a provider.
  useCurrentUser();
  const open = useExpandOpen();
  const allowed = useExpandAllowed();
  const { pathname, key } = useLocation();
  const kind = useNavigationType();
  const at = useRef({ pathname, key });

  useEffect(() => () => closeExpandView(), []);
  useLayoutEffect(() => {
    const was = at.current;
    at.current = { pathname, key };
    if (was.pathname !== pathname || (was.key !== key && kind !== 'REPLACE')) closeExpandView();
  }, [pathname, key, kind]);

  return open && allowed ? <OpenHost open={open} /> : null;
}
