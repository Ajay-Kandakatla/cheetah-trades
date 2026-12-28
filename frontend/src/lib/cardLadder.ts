/* 📋 cardLadder — which rung of the Chart Maps card every served fact sits on.
 *
 * Ajay 2026-09-24: "Can you organize the chips on the cards they very over
 * whelming we have touch a similar feature in the past see if you can reuse
 * some of that work. I want them to categorized in a good way so I have enough
 * info for entry of a stock." → 2026-09-25: "Yes, build the ladder".
 *
 * The card reads top to bottom as the entry decision:
 *   ENTRY  (can I enter?) → PRICE (where is it now?) → chart → SETUP (pattern
 *   tabs only) → PLAN (buy / stop / target / room) → TIMING (fresh or stale)
 *   → ▸ more (risk, tape, floor, sector, study reads).
 *
 * ORGANISE FIRST, FOLD SECOND (the Hot-sectors lesson: "Instead of hiding this
 * is more organized"). Only context folds, and the fold stays in the DOM.
 *
 * THIS FILE IS STRINGS ONLY. It matches served text by leading phrase, exact
 * equality, suffix and substring, and served stats by their exact key. It never
 * parses, rounds or scales a number; the one numeric operation is strict
 * equality between two SERVED prices (the last close against a plan price).
 * A badge it does not know lands in SETUP, on the face — never in the fold —
 * so a new served chip can never be hidden by this table going stale.
 *
 * Dedupes drop a copy ONLY when the kept copy carries the identical served
 * string. If two strings differ, both print. The payload is never changed.
 */
import type { CmBadge, CmLine, CmStat, CmTile } from './chartMaps';
import { isPlanLine } from './chartOverlays';
import { bandStructureChipText } from './bandStructure';
import { padStrip } from './zonePad';

export type FoldGroup = 'risk' | 'tape' | 'floor' | 'sector' | 'reads';
export const FOLD_GROUPS: FoldGroup[] = ['risk', 'tape', 'floor', 'sector', 'reads'];
export const FOLD_LABEL: Record<FoldGroup, string> = {
  risk: 'RISK', tape: 'TAPE', floor: 'FLOOR', sector: 'SECTOR', reads: 'READS',
};

/** A chip the WRAPPER already prints beside the tile (Support head, POTUS
 *  head, the 9 EMA strip), so the tile skips its own copy. */
export type OuterChip = 'growth' | 'promo' | 'explosive' | 'enterable' | 'band' | 'watch' | 'short' | 'analyst';

export type FoldItem = {
  badge?: CmBadge; stat?: CmStat;
  /** A chip mounted by the card itself, not a served badge. `last` is the
   *  card's own last close, folded when it equals a plan price. */
  slot?: 'explosive' | 'enterable' | 'zone' | 'last' | 'keylevels';
};

export type Ladder = {
  ident: CmBadge[];
  entry: CmBadge[]; entryNotes: string[]; enterableOnFace: boolean;
  zone: { text: string; tone: 'warn' | 'muted'; onFace: boolean } | null;
  approach: CmBadge | null;
  /** Position pills — printed BEFORE the approach line. */
  price: CmBadge[];
  /** Served tape pills (⚡ tape burst / pocket pivot) then money flow —
   *  printed AFTER the approach line and the ⚡ momentum-burst slot. */
  priceAfter: CmBadge[];
  /** 🔑 The served key-level chip (2026-09-25) — printed after the position
   *  pills, before the approach line. Non-null only while the price is through
   *  a level now, or after the close-confirm minute when it CLOSED through one;
   *  the server decides, this file only checks the shape. */
  keyLevel: { text: string; tone: CmBadge['tone'] } | null;
  why: string | null;                              // null when wholly printed elsewhere
  setup: { badges: CmBadge[]; stats: CmStat[] };
  plan: {
    /** `pad_lo` (🧱 2026-09-30) only when the server sent a well-formed pad
     *  under the band (lib/zonePad.padStrip); absent otherwise. */
    buyZone: { lo: number; hi: number; pad_lo?: number } | null;
    lines: CmLine[]; stats: CmStat[]; pills: CmBadge[]; lastOnFace: boolean;
  };
  timing: { badges: CmBadge[]; stats: CmStat[]; mergedBoard: string | null };  // group badges are NOT here
  more: Record<FoldGroup, FoldItem[]>;
  moreCount: number; moreWarn: CmBadge[];
  dropped: string[];                               // exact duplicates printed once elsewhere (tests read it)
};

/* ── the served literals, by rung ─────────────────────────────────────────── */

const KNIFE = '\u{1F52A} falling knife';            // board.KNIFE_BADGE_TEXT
const SWEPT = '\u{1F3AF} swept the stops';          // board.SWEPT_BADGE_TEXT
const BROKEN = '\u{1F52A} band broken';             // board.BROKEN_BADGE_TEXT

/** The board's premise on a demand tab. Its pill agrees, so it folds. */
const ZONE_PREMISE = 'At_Demand';
/** price_zones.state, as `_zone_badges` serves it: str(state).title(). */
const ZONE_STATES = new Set([
  'At_Demand', 'At_Supply', 'Into_Supply', 'Extended_No_Support', 'Clear_Runway', 'Mid_Range',
]);
/** Only the states that argue AGAINST a long entry tint amber (his call #4 was
 *  "At Supply · caution"). Clear runway / mid range are neutral facts: an amber
 *  "Clear Runway" would read as a warning it is not. */
const ZONE_CAUTION = new Set(['At_Supply', 'Into_Supply', 'Extended_No_Support']);

/** `\u{1F3CE}\u{FE0F} #` (2026-09-29): the 🏎️ Dual Momentum tab's served rank
 *  chip (`🏎️ #3 dual momentum`, dual_momentum_tab.RANK_CHIP_FMT) — WHO the
 *  name is on the page it came from, so it sits on the identity line. The
 *  VS16 is part of the served literal and of this prefix, byte for byte. */
const IDENT_PREFIX = ['\u{1F7E2} Sales', '\u{1F4C9} Sales', '❔ Sales data missing',
  '\u{1F48E} ', 'Recent IPO', '\u{1F3CE}\u{FE0F} #',
  // 🛡️ Resiliency (2026-09-30): the served hold-record chip
  // (`🛡️ T1 held 34/43 (79%)`, resiliency_tab.T1_BADGE_FMT) — what the name
  // IS on this board, so the identity line. rungOf checks IDENT BEFORE the
  // 🛡️ → PRICE (Gabbar position) rule, so these never reach PRICE.
  '\u{1F6E1}\u{FE0F} T1 held', '\u{1F6E1}\u{FE0F} T2 held',
  // 🚀 Resiliency (2026-10-07): the served growth chip (`Sales -5.5% · EPS -6.2%
  // YoY (FY2026 Q2)`, resiliency_tab.GROWTH_CHIP_PREFIX, pinned by contract) —
  // what the business IS, so the identity line. It never starts with 🚀
  // (that prefix is the supply-break PRICE badge).
  'Sales ',
  // 🎢 High Beta (2026-10-14): the served category pill (`🎢 β 2.34 · ≥1.5 ·
  // ≥2.0 · top 20% · QQQ`, high_beta_tab.tile_badges) — what the name IS on
  // this board, so the identity line.
  '\u{1F3A2} \u03B2 ',
  // 🔗 (2026-10-14, Ajay: "Can you add a short tag on these stocks for their
  // Leverage equivalents like IRE for IREN, VSTL for VST"): the served
  // leveraged-ETF chip (`🔗 2× IRE · IREX · IREG +1`, levered_etf.chip, MARK
  // + " ") — what trades ON the name, so the identity line. Never ⚡ / 🔻:
  // those are PRICE_AFTER rungs.
  '\u{1F517} '];
/** The 🏎️ Dual Momentum filter-box badges (2026-09-29, Ajay: "How can I see
 *  all of these? at the same time?") — served per ticked box a shown leader
 *  passes, text = the box's own label (dual_momentum_tab.FILTER_LABELS,
 *  pinned equal by contract). They say WHY the name is on this filtered page,
 *  so they sit on the identity line beside the 🏎️ rank chip. Exact match only:
 *  the 🔑 position pill ('🔑 0.41% above PWL …') still goes to PRICE. */
const IDENT_EXACT = new Set(['\u{1F300} AMD raided', '\u{1F4CD} Near demand zone',
  '\u{1F511} Near a lower key level',
  // 🛡️ Resiliency filter-box badges (2026-09-30) — resiliency_tab.FILTER_LABELS,
  // pinned equal by contract; same WHY-it-is-here role as the 🏎️ boxes.
  '\u{1F6E1}\u{FE0F} Held on T1', '\u{1F6E1}\u{FE0F} Held on T2',
  '\u{1F4C8} Bullish tape EOD', '\u{1F305} Bullish tape pre-market',
  // 🎢 High Beta filter-box badges (2026-10-14) — high_beta_tab.FILTER_LABELS,
  // pinned equal by contract; the same WHY-it-is-here role. Exact match: the
  // 📉 box badge never captures another 📉 pill.
  '\u{1F3A2} \u03B2 \u2265 1.5', '\u{1F3A2} \u03B2 \u2265 2.0', '\u{1F3A2} Top 20% by \u03B2',
  'QQQ \u00B7 Nasdaq-100', '\u{1F4C9} Down 5%+ today']);

const ENTRY_EXACT = new Set([
  'Buyable', 'Setup ready', 'Qualifier', 'Buyable then', 'SEPA qualifier', 'Target hit', 'Backtested',
  'Pinned', 'Amplifying', 'Gamma unsettled', 'Theta > 2x premium', 'Nothing tradeable',
  'Single-name gamma', KNIFE, '✳︎ recycled ticker',
]);
const ENTRY_PREFIX = ['\u{1F52A} closed under the floor', 'Reports ', 'S4 Decline', 'S3 Topping'];
/** The Holdings tile's P/L against his cost — always FIRST in ENTRY. */
const COST_SUFFIX = ' vs your cost';

/** `\u{1F511} ` (2026-09-28): the 🔑 Key Levels tab's served position pill
 *  (`🔑 0.41% above PWL 97.20 …`, key_levels.near_text) — a distance to a
 *  level, i.e. a PRICE fact. The 🔑 key CHIP is not a badge (it rides on
 *  `tile.key_levels.chip`) and keeps its own `keyLevel` slot. */
const PRICE_PREFIX = ['◉ ', '→ ', '↓ ', '↑ ', '\u{1FA79} ', '\u{1F680} ', '\u{1F511} ',
  // 🏔️ / ↘️ (2026-09-29): the 🏔️ ATH tab's served pill (`🏔️ 0.40% under the
  // all-time high …`, `↘️ 4.10% under the 52-week high … set …`,
  // ath_tab.tile_badge) — a distance to a high, a PRICE fact, the 🔑 precedent.
  // VS16 on both: a bare `🏔 ` is not the served text and stays in SETUP.
  '\u{1F3D4}\u{FE0F} ', '\u{2198}\u{FE0F} ',
  // 📅 (2026-09-30): the 🛡️ Resiliency tab's served today pill on a T1/T2
  // session (`📅 T1 today · holding +0.42%`, resiliency_tab.TODAY_HOLD_FMT /
  // TODAY_DOWN_FMT) — today's move against the prior close, a PRICE fact.
  '\u{1F4C5} T1 today', '\u{1F4C5} T2 today',
  // 📅 (2026-10-07): the same pill on EVERY session (resiliency_tab.
  // TODAY_PLAIN_FMT `📅 today · +4.53%` / TODAY_LAST_FMT `📅 last session Wed
  // 10-07 · +4.53%`). The ` · ` / trailing space are part of the prefix, so a
  // bare `📅 today` stays out of PRICE.
  '\u{1F4C5} today · ', '\u{1F4C5} last session '];
/** 🎯 Gabbar position (the aggressive-band twin of 🛡️, board.py gabbar
 *  badges): `🎯 In Gabbar band (…)` or `🎯 {d}% above|below {label}`. Any
 *  other 🎯 badge falls through to SETUP, the unknown-badge safety net. */
const GABBAR_AIM = '\u{1F3AF} ';
const isGabbarAim = (t: string) => t.startsWith(`${GABBAR_AIM}In Gabbar band`)
  || (t.startsWith(GABBAR_AIM) && (t.includes('% above ') || t.includes('% below ')));
const PRICE_EXACT = new Set(['At the lid']);
/** ` below the 52-week high` (2026-10-02): the 📉 Down 40%+ tab's served pill
 *  (`📉 63.18% below the 52-week high`, fallen_tab.tile_badges) — a distance
 *  to a high, a PRICE fact, the 🏔️ precedent. Matched by its exact SUFFIX so
 *  the 📈 Bonde tab's `📉 Sales …` badge (IDENT, checked first) and any other
 *  📉 badge keep their rungs. */
const PRICE_SUFFIX = [' above the band', ' below the 52-week high'];
/** 🛡️ Gabbar position — but NOT the 🛡️ put wall, which is tape. */
const SHIELD = '\u{1F6E1}️ ';
const PUT_WALL = '\u{1F6E1}️ Put wall';
const PRICE_AFTER_PREFIX = ['⚡ Tape burst', '⚡ Pocket pivot', '⚡ Sell burst',
  '\u{1F4B0} ', '\u{1F53B} '];

const PLAN_EXACT = new Set(['clear above', 'new highs', '◎ new highs', 'More room down']);
const PLAN_PREFIX = ['tested '];
const PLAN_SUFFIX = [' supply above', 'R to the lid'];

const TIMING_EXACT = new Set(['\u{1F195} new today', 'Tested recently', 'Reported today']);
const TIMING_PREFIX = ['\u{1F4CC} '];
const TIMING_SUFFIX = [' bars old'];

const DWELL = '\u{1F4CC} ';
const FAST = '\u{1F406} Fast supply';
const HEAVY = '\u{1F418} Heavy supply';

const FOLD_EXACT: Record<string, FoldGroup> = {
  [SWEPT]: 'floor', [BROKEN]: 'floor', 'Liquidity swept': 'floor',
  'SMC · uncited': 'reads',
  "⚠ Trend gate failed — that's the premise": 'reads',
  'calendar: no record': 'reads',
};
const FOLD_PREFIX: Array<[string, FoldGroup]> = [
  [FAST, 'tape'], [HEAVY, 'tape'], ['Dark ', 'tape'], ['\u{1F9F2} ', 'tape'], [PUT_WALL, 'tape'],
  ['\u{1F525} hot sector', 'sector'], ['\u{1F9CA} cold sector', 'sector'],
  ['— sector flat', 'sector'],
];

/* ── the served stat keys, by rung ────────────────────────────────────────── */

const PLAN_KEYS = new Set(['R:R', 'room', 'Room', 'Risk', 'To band', 'To break', 'Ceiling', 'Level',
  'Dist', 'Conserv.', 'Tested', '52w high', 'Lid breaks',
  // A `Bands` stat that is NOT the 🪜 sentence word for word stays, beside it.
  'Bands']);
const TIMING_KEYS = new Set(['Back in', 'On board', 'Since', '1st day', 'Last quick']);
const FOLD_KEYS: Record<string, FoldGroup> = {
  'Break-even': 'risk', Liquidity: 'risk', Knife: 'risk',
  'Float/day': 'tape', Flow: 'tape', 'Vol days': 'tape', 'Avg $/day': 'tape',
  Band: 'floor',
  'Sector flow (5d)': 'sector',
  // 🛡️ Resiliency (2026-09-30): context reads. T1 held / T2 held / EOD tape /
  // Pre-market / Today stay on the face.
  'T1 worst': 'reads', 'Last T1': 'reads', 'σ · β': 'reads',
  // 🚀 (2026-10-07): the growth fold sentence (resiliency_tab.GROWTH_STAT_KEY).
  Growth: 'reads',
  // 🔗 (2026-10-14): the full leveraged-ETF list (levered_etf.STAT_KEY) sits
  // under ▸ more; the chip on the identity line carries the first three.
  'Leveraged ETFs': 'reads',
  // 🎢 High Beta (2026-10-14): NO entry. β / Today / β × drop / σ all stay on
  // the face — his K3a "σ is a column beside β on every card" (DECISIONS,
  // which outranks BUILD_SPEC §3.8's fold). The σ key is the served
  // high_beta_tab.STAT_SIGMA (window from SIGMA_BARS, still his call); a key
  // typed here would silently stop matching the day the window changes.
};

const TONE_RANK: Record<string, number> = { warn: 0, good: 1, muted: 2 };

/** Warnings first, then good, then muted — a STABLE sort, so ties keep the
 *  served order (the 2026-09-14 `orderChips`, recovered). A veto sorting
 *  behind a green chip is a veto he can miss. */
export function orderChips(badges: CmBadge[]): CmBadge[] {
  return badges
    .map((b, i) => [b, i] as const)
    .sort((a, b) => (TONE_RANK[a[0].tone] ?? 9) - (TONE_RANK[b[0].tone] ?? 9) || a[1] - b[1])
    .map(([b]) => b);
}

const startsAny = (t: string, xs: string[]) => xs.some((x) => t.startsWith(x));
const endsAny = (t: string, xs: string[]) => xs.some((x) => t.endsWith(x));
const isApproach = (t: string) => /^[↑↓] [A-Z]/.test(t);

type Rung = 'ident' | 'entry' | 'zone' | 'price' | 'priceAfter' | 'plan' | 'timing' | FoldGroup | 'setup';

function rungOf(text: string): Rung {
  if (ZONE_STATES.has(text)) return 'zone';
  if (text in FOLD_EXACT) return FOLD_EXACT[text];
  if (IDENT_EXACT.has(text) || startsAny(text, IDENT_PREFIX)
      || (text.startsWith('$') && text.endsWith(' cap'))) return 'ident';
  if (ENTRY_EXACT.has(text) || startsAny(text, ENTRY_PREFIX) || text.endsWith(COST_SUFFIX)) return 'entry';
  if (text.startsWith(PUT_WALL)) return 'tape';
  if (PRICE_EXACT.has(text) || startsAny(text, PRICE_PREFIX) || endsAny(text, PRICE_SUFFIX)
      || text.startsWith(SHIELD) || isGabbarAim(text)) return 'price';
  if (startsAny(text, PRICE_AFTER_PREFIX)) return 'priceAfter';
  if (PLAN_EXACT.has(text) || startsAny(text, PLAN_PREFIX) || endsAny(text, PLAN_SUFFIX)) return 'plan';
  if (TIMING_EXACT.has(text) || startsAny(text, TIMING_PREFIX) || endsAny(text, TIMING_SUFFIX)) return 'timing';
  for (const [p, g] of FOLD_PREFIX) if (text.startsWith(p)) return g;
  return 'setup';
}

const cleanBadges = (xs: unknown): CmBadge[] =>
  (Array.isArray(xs) ? xs : []).filter((b): b is CmBadge =>
    !!b && typeof b === 'object' && typeof (b as CmBadge).text === 'string' && (b as CmBadge).text.length > 0);
const cleanStats = (xs: unknown): CmStat[] =>
  (Array.isArray(xs) ? xs : []).filter((s): s is CmStat =>
    !!s && typeof s === 'object' && typeof (s as CmStat).k === 'string'
    && (typeof (s as CmStat).v === 'string' || typeof (s as CmStat).v === 'number'));

/** The rung of every fact on one tile. Pure; never mutates `tile`. `skip`
 *  lists the chips the wrapper prints beside the tile, so they neither render
 *  nor count here. */
export function cardLadder(tile: CmTile, opts: { skip?: ReadonlyArray<OuterChip> } = {}): Ladder {
  const skip = new Set(opts.skip || []);
  const t = (tile || {}) as Partial<CmTile>;
  const badges = cleanBadges(t.badges);
  const stats = cleanStats(t.stats);
  const dropped: string[] = [];

  const ident: CmBadge[] = [];
  const entryCost: CmBadge[] = [];
  const entryRest: CmBadge[] = [];
  let zoneBadge: CmBadge | null = null;
  let approach: CmBadge | null = null;
  const price: CmBadge[] = [];
  const priceAfter: CmBadge[] = [];
  const setupBadges: CmBadge[] = [];
  const planPills: CmBadge[] = [];
  const timingBadges: CmBadge[] = [];
  const foldBadges: Record<FoldGroup, CmBadge[]> = { risk: [], tape: [], floor: [], sector: [], reads: [] };

  for (const b of badges) {
    // A study verdict (🌀 AMD / KC) is the TIMING rung's study run, rendered
    // by the card beside the raids chip — it belongs to no bucket here.
    if (b.group) continue;
    const text = b.text;
    if (!approach && isApproach(text)) { approach = b; continue; }
    const r = rungOf(text);
    switch (r) {
      case 'zone': if (!zoneBadge) zoneBadge = b; else setupBadges.push(b); break;
      case 'ident': ident.push(b); break;
      case 'entry': (text.endsWith(COST_SUFFIX) ? entryCost : entryRest).push(b); break;
      case 'price': price.push(b); break;
      case 'priceAfter': priceAfter.push(b); break;
      case 'plan': planPills.push(b); break;
      case 'timing': timingBadges.push(b); break;
      case 'setup': setupBadges.push(b); break;
      default: foldBadges[r].push(b);
    }
  }

  /* D2 — the why line's tail IS the approach line, in lower case. */
  let why: string | null = typeof t.why === 'string' && t.why.trim() ? t.why : null;
  let head: string | null = null;
  if (why && approach) {
    const tail = ' — ' + approach.text.toLowerCase();
    if (why.toLowerCase().endsWith(tail)) {
      head = why.slice(0, why.length - tail.length).trim() || null;
      dropped.push('why-tail');
      why = head;
    }
  }

  /* The zone pill: underscore → space, plus the why head word it came with. */
  let zone: Ladder['zone'] = null;
  if (zoneBadge) {
    const words = zoneBadge.text.split('_').join(' ');
    const onFace = zoneBadge.text !== ZONE_PREMISE;
    zone = { text: head ? `${words} · ${head}` : words,
             tone: onFace && ZONE_CAUTION.has(zoneBadge.text) ? 'warn' : 'muted', onFace };
    if (head) why = null;                         // the head word now rides on the pill
  }

  /* 🎯 on the face unless it is the n/a kind (the "chip only when it matters"
   * rule) or the wrapper prints it. */
  const ent = t.enterable || null;
  const entReadable = !!ent && ent.kind !== 'n/a' && !!ent.verdict;
  const enterableOnFace = entReadable && !skip.has('enterable');
  const entryNotes = enterableOnFace
    ? (Array.isArray(ent!.reason_short) ? ent!.reason_short : [])
      .slice(1).filter((s) => typeof s === 'string' && s.length > 0)
    : [];

  /* Stats by exact key, with the four render-time dedupes. */
  const bandStat = typeof t.band_structure?.stat === 'string' ? t.band_structure.stat : null;
  const bandChipShows = !!bandStructureChipText(t.band_structure) || skip.has('band');
  const heatPill = foldBadges.sector[0] || null;
  const tapePill = foldBadges.tape.find((b) => b.text.startsWith(FAST) || b.text.startsWith(HEAVY)) || null;
  const dwellPill = timingBadges.find((b) => b.text.startsWith(DWELL)) || null;
  const hasDwellish = timingBadges.some((b) => b.text.startsWith(DWELL) || b.text === '\u{1F195} new today');

  const setupStats: CmStat[] = [];
  const planStats: CmStat[] = [];
  let timingStats: CmStat[] = [];
  const foldStats: Record<FoldGroup, CmStat[]> = { risk: [], tape: [], floor: [], sector: [], reads: [] };
  for (const s of stats) {
    const v = String(s.v);
    if (s.k === 'Bands' && bandStat !== null && v === bandStat && bandChipShows) {
      dropped.push('Bands'); continue;                                           // D1
    }
    if (s.k === 'On board' && dwellPill && v.endsWith('d')
        && dwellPill.text.startsWith(DWELL + v.slice(0, -1) + ' board day')) {
      dropped.push('On board'); continue;                                        // D3
    }
    if (s.k === 'Sector flow (5d)' && heatPill && heatPill.text.includes(v)) {
      dropped.push('Sector flow (5d)'); continue;                                // D4
    }
    if (s.k === 'Float/day' && tapePill && tapePill.text.includes(v)) {
      dropped.push('Float/day'); continue;                                       // D5
    }
    const stat: CmStat = { k: s.k, v };
    if (PLAN_KEYS.has(s.k)) planStats.push(stat);
    else if (TIMING_KEYS.has(s.k)) timingStats.push(stat);
    else if (s.k in FOLD_KEYS) foldStats[FOLD_KEYS[s.k]].push(stat);
    else setupStats.push(stat);
  }

  /* G5 — no dwell pill but both stats: one line. */
  let mergedBoard: string | null = null;
  const onBoard = timingStats.find((s) => s.k === 'On board');
  const backIn = timingStats.find((s) => s.k === 'Back in');
  if (!hasDwellish && onBoard && backIn) {
    mergedBoard = `On board ${onBoard.v} · Back in ${backIn.v}`;
    timingStats = timingStats.filter((s) => s !== onBoard && s !== backIn);
  }

  /* PLAN — the plan's own lines (unfiltered by the Trade-lines box). */
  const rawLines = Array.isArray(t.plan_lines) ? t.plan_lines : Array.isArray(t.lines) ? t.lines : [];
  const planLines = rawLines.filter((l) => !!l && !l.quiet && isPlanLine(l));
  const band = ent && ent.band && typeof ent.band === 'object' ? ent.band : null;
  /* 🧱 The served pad (2026-09-30) passes through; malformed is dropped. A
   * band with no kind is demand (level_pad.band_kind's convention — the
   * enterable band is always the demand band the read is about). */
  const pad = band
    ? padStrip({ kind: (band as { kind?: unknown }).kind ?? 'demand', lo: band.lo,
                 pad_lo: (band as { pad_lo?: unknown }).pad_lo })
    : null;
  const buyZone = band
    ? (pad ? { lo: band.lo, hi: band.hi, pad_lo: pad.lo } : { lo: band.lo, hi: band.hi })
    : null;
  const bars = Array.isArray(t.bars) ? t.bars : [];
  const lastBar = bars.length ? bars[bars.length - 1] : null;
  const lastC = lastBar ? lastBar.c : undefined;
  const lastOnFace = !planLines.some((l) => l.price === lastC);   // the one numeric op: ===

  /* 🔑 Key levels (2026-09-25): the served chip for PRICE and the served fold
   * line for READS. A malformed block (levels not an array, chip text empty or
   * not a string) prints nothing — never a crash, never a guessed sentence. */
  const kl = keyLevelsOf(t.key_levels);
  const keyLevel = kl ? keyChip(kl.chip) : null;
  const keyFold = !!kl && typeof kl.fold === 'string' && kl.fold.trim().length > 0;

  /* ▸ more — labelled groups, each drawn only when it has items. */
  const more: Record<FoldGroup, FoldItem[]> = { risk: [], tape: [], floor: [], sector: [], reads: [] };
  for (const g of FOLD_GROUPS) {
    for (const s of foldStats[g]) more[g].push({ stat: s });
    for (const b of foldBadges[g]) more[g].push({ badge: b });
  }
  if (lastBar && !lastOnFace) more.risk.push({ slot: 'last' });
  // The fold holds the order: stats first within RISK / TAPE, the zone pill
  // and the study chips in READS.
  const reads: FoldItem[] = [];
  if (t.explosive && !skip.has('explosive')) reads.push({ slot: 'explosive' });
  if (zone && !zone.onFace) reads.push({ slot: 'zone' });
  if (ent && ent.kind === 'n/a' && !skip.has('enterable')) reads.push({ slot: 'enterable' });
  if (keyFold) reads.push({ slot: 'keylevels' });
  more.reads = [...reads, ...more.reads];

  const moreCount = FOLD_GROUPS.reduce((n, g) => n + more[g].length, 0);
  const moreWarn = FOLD_GROUPS.flatMap((g) => more[g])
    .map((it) => it.badge).filter((b): b is CmBadge => !!b && b.tone === 'warn');

  return {
    ident,
    entry: [...entryCost, ...orderChips(entryRest)],
    entryNotes,
    enterableOnFace,
    zone,
    approach,
    price,
    priceAfter,
    keyLevel,
    why,
    setup: { badges: setupBadges, stats: setupStats },
    plan: { buyZone, lines: planLines, stats: planStats, pills: planPills, lastOnFace },
    timing: { badges: timingBadges, stats: timingStats, mergedBoard },
    more,
    moreCount,
    moreWarn,
    dropped,
  };
}

/** The key-level block when it has the served shape, else null. */
function keyLevelsOf(v: unknown): { chip?: unknown; fold?: unknown } | null {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null;
  if (!Array.isArray((v as { levels?: unknown }).levels)) return null;
  return v as { chip?: unknown; fold?: unknown };
}

const CHIP_TONES = new Set(['good', 'warn', 'muted']);
/** The served chip, only with a non-empty string text. The server always sends
 *  `warn`; an unknown tone reads as `warn` so a real break is never greyed. */
function keyChip(c: unknown): Ladder['keyLevel'] {
  if (!c || typeof c !== 'object') return null;
  const text = (c as { text?: unknown }).text;
  if (typeof text !== 'string' || !text.trim()) return null;
  const tone = (c as { tone?: unknown }).tone;
  return { text, tone: (typeof tone === 'string' && CHIP_TONES.has(tone) ? tone : 'warn') as CmBadge['tone'] };
}

/* ── PLAN row names (repair 2026-09-25) ─────────────────────────────────────
 * A PLAN row is named by WHAT THE LINE IS, not by its tone. The fixed word
 * ("Stop" / "Target" / "Cost" / "Your stop") prints only when the served label
 * is the canonical one for that tone; any other served label is the key,
 * verbatim. Breaking serves its lid as {label:'BREAK', tone:'target'}, so a
 * stock at 54 never reads "Target 52.00". An absent label keeps the fixed word
 * (nothing served contradicts it). Strings only: exact equality + prefix. */
const PLAN_CANON: Record<string, (label: string) => boolean> = {
  stop: (l) => l === 'STOP',
  target: (l) => l === 'TARGET',
  cost: (l) => l.startsWith('your cost'),          // holdingsBoard.ts line label
  ownstop: (l) => l.startsWith('your stop'),       // holdingsBoard.ts line label
};
export function planLineKey(tone: string, label: string | null | undefined, word: string,
                            text?: string | null): string {
  const l = typeof label === 'string' ? label.trim() : '';
  if (!l) return word;
  /* 2026-10-21 (Ajay, a NUAI 🚩 card: "STOP 3.41  3.41"): a line that also serves
   * its print (`text`, chart_maps/gajjala/tab._tile_lines) carries that print at
   * the end of its label for the chart gutter. The row prints the text once, so
   * the name is the label WITHOUT that tail — "STOP" → the fixed word "Stop";
   * "BREAK" stays "BREAK". Strings only: an exact " <text>" suffix, nothing parsed. */
  const t = typeof text === 'string' ? text.trim() : '';
  const bare = t && l.endsWith(` ${t}`) ? l.slice(0, -(t.length + 1)).trim() || l : l;
  const canon = PLAN_CANON[tone];
  return canon && canon(bare) ? word : bare;
}

/* ── ⊞ Expand all (his answer 2026-09-25: "Yes, off by default") ──────────
 * The 🔥 Hottest precedent (HottestSectors.tsx HS_EXPAND_KEY): one page-level
 * answer remembered per browser in the `pcw.capFloor` shape, `null` = never
 * chosen = closed, and a throwing accessor is a `null`, never a crash. A card
 * he opens or closes by hand keeps his choice until ⊞ is pressed again. */
export const CM_MORE_EXPAND_KEY = 'cm.expandMore';
export function readMoreExpandPref(): boolean | null {
  try {
    const v = localStorage.getItem(CM_MORE_EXPAND_KEY);
    return v === 'open' ? true : v === 'closed' ? false : null;
  } catch { return null; }
}
export function writeMoreExpandPref(v: boolean): void {
  try { localStorage.setItem(CM_MORE_EXPAND_KEY, v ? 'open' : 'closed'); } catch { /* private mode */ }
}
