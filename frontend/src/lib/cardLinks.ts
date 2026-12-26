/* 🚩 Gajjala card click → the ⤢ three-chart view, and a separate SEPA page link (2026-11-16, spec ggcard3 §3.5).
 *
 * Ajay 2026-11-16: "Also when I click on a card from any of the Gajjala I would like us to open the 3 chart extension
 * like in the Watch list... Also put a SEPA page link for it separaetely on the card" and then "Actually instead of
 * 3 mins make it 15 mins timeframe".
 *
 * The structural words and test ids PatternChart prints when a board passes `onOpenView` (opt-in; every other board
 * keeps the whole card as its SEPA link). No sentence about a stock lives here. */

/** The action-row link's label — his words ("SEPA page"). */
export const SEPA_LINK_LABEL = 'SEPA page';

export const sepaLinkTitle = (sym: string): string => `Open ${sym} on the SEPA page`;

/** The control that still goes to a card, now that the ticker beside it opens SEPA (2026-12-26). */
export const showCardTitle = (sym: string): string => `Show the ${sym} card`;

/** What "← Back to …" says on the detail page for a ticker opened from the 👀 Watch List. */
export const WATCH_LIST_LABEL = 'Watch List';

export const sepaLinkTestId = (sym: string): string => `cm-sepa-link-${sym}`;

/** The card body's title / aria-label when it opens the ⤢ view. Since 2026-11-28 ⤢ opens on the 5-minute chart and the
 *  frames ▾ box ticks 1-min / 15-min back (Ajay: "I want 5 mins only charts here too like Watch.."). */
export const openViewTitle = (sym: string): string => `Open ${sym} — 5-minute chart, other frames via the ▾ box (⤢)`;

export const openViewTestId = (sym: string): string => `cm-openview-${sym}`;
