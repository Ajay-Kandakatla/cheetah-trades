/* navSource — remembering which page sent you into a SEPA detail view.
 *
 * Ajay 2026-08-16: "The back button from Chartmaps is going to Sepa make it
 * track from sepa ticket to back to chartmaps please."
 *
 * The detail page already accepted `navigate('/sepa/X', { state: { from,
 * label } })`, but router state is ephemeral in two ways that both bite here:
 *
 *   1. `setSearchParams(next, { replace: true })` — how the detail page
 *      switches tabs — replaces the history entry WITHOUT carrying state
 *      forward, so the first tab click silently forgets where you came from.
 *   2. A reload, or a shared/bookmarked link, never had state to begin with.
 *
 * So the source also rides in the URL as `?from=<key>`, which survives both.
 * State stays the primary signal (it can carry a label the URL does not know),
 * and the query param is the durable fallback.
 */

import { WATCH_LIST_LABEL } from './cardLinks';

/** `view` = the entry is one `?view=` of a page that is not a source by itself (see `sourceKeyAt`). */
export type NavSource = { path: string; label: string; view?: string };

/** Pages that link INTO a SEPA detail view and want to be returned to.
 *  Keyed by a short slug so the URL stays readable and cannot be used to
 *  bounce a user to an arbitrary path. */
export const NAV_SOURCES: Record<string, NavSource> = {
  'chart-maps': { path: '/chart-maps', label: 'Chart Maps' },
  // Ajay 2026-08-17: "Take me to the setup tab direct from chart maps and
  // demand zone page". The Back in Demand panel already passed router state,
  // which is enough for the back button UNTIL the first tab click replaces the
  // history entry and drops it — exactly the bug this module exists to fix.
  'supply-demand': { path: '/supply-demand', label: 'Supply & Demand' },
  // Ajay 2026-08-24: "back button from supply demand doesnt take me to same
  // page ... it goes to sepa always". The zones list page is part of the same
  // family and had the same raw-Link problem.
  'demand-zones': { path: '/demand-zones', label: 'Demand Zones' },
  // Ajay 2026-09-05: "can I go to a dedicated page to see the list of alerts?"
  // Every row on /alerts links its ticker to the Supply / Demand tab; the back
  // button has to return to the alert he was reading, not to /sepa.
  alerts: { path: '/alerts', label: 'Alerts' },
  // 2026-09-20: /notifications (and the 🔔 bell that renders on every page)
  // grew per-ticker chips. A chip opened from there has to come BACK there —
  // without a key of its own the back button hard-falls to /sepa, the same bug
  // this module was built for.
  notifications: { path: '/notifications', label: 'Notifications' },
  // 2026-12-26: the two views of /sepa that link tickers. Never a plain '/sepa'
  // entry: the prefix match below would claim every '/sepa/NVDA' page with it.
  // The way back is rebuilt from `from_q`, which carries `view=`. The values and
  // the words are lib/sepaShortTerm's; navSource.test.ts pins them equal.
  'sepa-short-term': { path: '/sepa', label: 'SEPA Short Term', view: 'short_term' },
  'sepa-antonacci': { path: '/sepa', label: 'Antonacci', view: 'antonacci' },
};

/** The Watch List is one tab of Chart Maps with its own name (2026-12-28). A new tab knows only the address, so the name is
 *  read from the tab it carries. `view=gg` is the old board behind the same tab and keeps the page's name. The values and the
 *  word are lib/commonWatch's and lib/cardLinks'; navSource.test.ts pins them equal. */
const backLabel = (key: string, carried: string): string => {
  const q = new URLSearchParams(carried);
  const watchList = key === 'chart-maps' && q.get('tab') === 'gajjala_watch' && q.get('view') !== 'gg';
  return watchList ? WATCH_LIST_LABEL : NAV_SOURCES[key].label;
};

/** The registry, read backwards: which source key does a pathname belong to?
 *
 *  This exists because the durable `?from=` signal was OPT-IN per callsite,
 *  and callsites forgot. Router state covers a plain click, but a Cmd-click,
 *  middle-click or `window.open` starts a fresh tab with NO state and NO
 *  history — the detail page's back button then falls through to its hard
 *  `/sepa` default, which is exactly the bug Ajay hit from Supply & Demand.
 *  Deriving the key from where the link is RENDERED makes the durable signal
 *  automatic for every registered page instead of a per-link chore.
 *
 *  Prefix match, longest first, so '/supply-demand/anything' still resolves
 *  and a future '/demand-zones-x' route cannot be claimed by '/demand-zones'. */
export function sourceKeyFor(pathname: string | null | undefined): string | null {
  const p = (pathname || '').split('?')[0];
  let best: string | null = null;
  let bestLen = 0;
  for (const [key, src] of Object.entries(NAV_SOURCES)) {
    if (src.view || src.path.length <= bestLen) continue;
    if (p === src.path || p.startsWith(src.path + '/')) {
      best = key;
      bestLen = src.path.length;
    }
  }
  return best;
}

/** `sourceKeyFor`, plus the pages that are a source only on one `?view=` (2026-12-26). Exact path there, so neither the
 *  strict /sepa list nor a /sepa/NVDA page is ever a source. */
export function sourceKeyAt(pathname: string | null | undefined, search: string | null | undefined): string | null {
  const whole = sourceKeyFor(pathname);
  if (whole) return whole;
  const view = new URLSearchParams(search || '').get('view');
  if (!view) return null;
  return Object.keys(NAV_SOURCES).find((k) => NAV_SOURCES[k].path === pathname && NAV_SOURCES[k].view === view) ?? null;
}

/** The source page's own query, filtered so it can be trusted on the way
 *  back: `from`/`from_q` are stripped (no recursion), and re-serializing
 *  through URLSearchParams means nothing that isn't a query survives — the
 *  value can only ever be appended after `<registry path>?`. */
export function sanitizeSourceQuery(search: string | null | undefined): string {
  if (!search) return '';
  const q = new URLSearchParams(search.startsWith('?') ? search.slice(1) : search);
  q.delete('from');
  q.delete('from_q');
  return q.toString();
}

/** Append `from=<key>` to a detail href, preserving any query it already has
 *  (the chart-map tiles ship `?tab=supply`, purposed chips `?tab=insider`
 *  etc.; a bare href lands on Supply / Demand since 2026-09-03). Unknown keys are
 *  dropped rather than written, so the param can always be trusted on read.
 *
 *  `sourceSearch` is the SOURCE page's location.search. Without it the back
 *  target loses the page's own state — Ajay 2026-08-25, the day two new
 *  Chart Maps tabs shipped: "The back button do not take me to the same
 *  place in these tabs" — /chart-maps?tab=gabbar came back as /chart-maps,
 *  i.e. the VCP tab. */
export function withSource(href: string, key: string, sourceSearch?: string): string {
  if (!href || !NAV_SOURCES[key]) return href;
  const [path, query = ''] = href.split('?');
  const params = new URLSearchParams(query);
  params.set('from', key);
  const carry = sanitizeSourceQuery(sourceSearch);
  if (carry) params.set('from_q', carry);
  return `${path}?${params.toString()}`;
}

/** Where "← Back" should go. Router state wins — it may carry a label for a
 *  page not in the registry — then the URL param, then nothing (the caller
 *  falls back to browser history). */
export function resolveBack(
  state: { from?: string; label?: string } | null | undefined,
  fromParam: string | null | undefined,
  fromQuery?: string | null,
): NavSource | null {
  if (state?.from) return { path: state.from, label: state.label || 'Back' };
  if (fromParam && NAV_SOURCES[fromParam]) {
    const src = NAV_SOURCES[fromParam];
    const carry = sanitizeSourceQuery(fromQuery);
    return carry ? { path: `${src.path}?${carry}`, label: backLabel(fromParam, carry) } : src;
  }
  return null;
}
