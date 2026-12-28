/* 🔭 analystTargets — the served analyst badge block (2026-12-27, analyst-targets spec §3.5 / §3.6, WP-3).
 *
 * Ajay: "Also to explosive growth and High BETA and BNF and all the other tabs add the actual analyst rating."
 *
 * Every word and number is built on the backend (sepa/analyst_targets.py) and served by GET /chart-maps/analyst-targets/map.
 * This module only SHAPES the JSON defensively and hands the served strings to the chip verbatim. It does no math and holds
 * no cutoff. Display only: never a gate, sort, filter, push or order input. */

/** The states the server names today. The FE never branches on them: the served text already says each one. `no_copy` = we never
 *  copied a target for the name; `no_target` = a copy on file that holds none; `fetch_failed` = the copy failed. */
export type AtState = 'ok' | 'unverified' | 'scale_unverified' | 'quarantined' | 'fetch_failed' | 'no_target' | 'no_copy' | 'no_price' | 'no_data';
export type AtTone = 'muted' | 'warn';

/** The served day of each input, each on its own; null = not on file. `single_firm_action` is one firm's action, never a consensus date. */
export type AtAsOf = { price: string | null; copy: string | null; single_firm_action: string | null; rating: string | null };

export type AtBadge = {
  state: AtState | string;
  tone: AtTone;
  /** The full served chip text. */
  text: string;
  /** The served short form for table cells. */
  compact: string;
  /** The served hover: dates, split-check state, flags, sources. */
  title: string;
  band: string | null;
  discount_pct: number | null;
  as_of: AtAsOf;
};

const words = (v: unknown): v is string => typeof v === 'string' && v.trim() !== '';
const strOrNull = (v: unknown): string | null => (words(v) ? v : null);
const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

/** One served block, or null when a printed string is missing. Any tone but `warn` reads `muted`: never a good tone. */
function badgeOf(v: unknown): AtBadge | null {
  if (!isObj(v)) return null;
  if (!words(v.state) || !words(v.text) || !words(v.compact) || typeof v.title !== 'string') return null;
  const a = isObj(v.as_of) ? v.as_of : {};
  return {
    state: v.state,
    tone: v.tone === 'warn' ? 'warn' : 'muted',
    text: v.text,
    compact: v.compact,
    title: v.title,
    band: strOrNull(v.band),
    discount_pct: typeof v.discount_pct === 'number' && Number.isFinite(v.discount_pct) ? v.discount_pct : null,
    as_of: {
      price: strOrNull(a.price), copy: strOrNull(a.copy),
      single_firm_action: strOrNull(a.single_firm_action), rating: strOrNull(a.rating),
    },
  };
}

/** The `items` map keyed by uppercase ticker; a malformed payload → {}, a malformed block is dropped alone. */
export function parseAtMap(j: unknown): Record<string, AtBadge> {
  if (!isObj(j) || !isObj(j.items)) return {};
  const out: Record<string, AtBadge> = {};
  for (const [key, val] of Object.entries(j.items)) {
    const b = key ? badgeOf(val) : null;
    if (b) out[key.toUpperCase()] = b;
  }
  return out;
}

/** The hover / screen-reader sentence of a compact chip: the full served text first, then the served title. */
export function atFullLabel(b: AtBadge): string {
  if (!b.title.trim()) return b.text;
  return b.title.startsWith(b.text) ? b.title : `${b.text}\n${b.title}`;
}
