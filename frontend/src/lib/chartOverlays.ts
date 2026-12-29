/* chartOverlays — the legend, and which overlay families are hidden.
 *
 * Ajay 2026-08-31: "Chart feel so clumsy can you give me a ledger and some
 * check boxes to toggle these off from the view."
 *
 * One definition of the overlay FAMILIES a chart tile can carry, shared by
 * every surface that draws PatternChart tiles (the Chart Maps grid, the
 * Support tab, the Session tab), so a checkbox means the same thing
 * everywhere. Each entry doubles as the legend: swatch + name + what it is.
 *
 * Pure module — the component stays dumb and the filtering is testable.
 */
import type { CmTile } from './chartMaps';
import { withEmaOverlay } from './emaOverlay';
import { EMA_TRIO, isEmaTone } from './emaTrio';
import { DM_BREAKOUT_COLOR, DM_SURGE_COLOR, filterDmSurges } from './dmSurges';

export type OverlayGroup = {
  key: string;
  label: string;
  /** Matches PatternChart's BAND_FILL so the swatch IS the chart's color. */
  swatch: string;
  hint: string;
  /** Render this family's checkbox even when the payload carries none of it.
   *  The three study families are fetched ONLY when one of them is on, so a
   *  purely data-driven legend would never show the switch that turns them
   *  on — a control you cannot reach because it is off. */
  always?: boolean;
  bandKinds?: string[];
  lineTones?: string[];
  /** Dated marker kinds this family owns (2026-09-14): the swings that make a
   *  band (`touch_d` / `touch_s`), the AMD stage glyphs (`amd_a` … `amd_x`),
   *  the Keltner squeeze dots (`kc_sq`). Hidden with the family. */
  markerKinds?: string[];
  /** Case-insensitive LABEL prefixes ("swept 71.80", "support 68.43", ...).
   *  A prefix match beats a tone match: the support tab draws its support
   *  label with tone "buy", and without precedence the Trade-lines checkbox
   *  would swallow it (Ajay 2026-08-31: "I wanna able to toggle these", on a
   *  screenshot of exactly those right-edge labels). */
  linePrefixes?: string[];
};

const [E9, E21, E50] = EMA_TRIO;

export const OVERLAY_GROUPS: OverlayGroup[] = [
  { key: 'demand', label: 'Support / demand', swatch: 'var(--positive, #22c55e)',
    hint: 'tested demand bands and pattern bases — ▲ marks the swing lows that made a band',
    bandKinds: ['demand', 'base'], linePrefixes: ['support'], markerKinds: ['touch_d'] },
  // The demand BOARD's own band on the per-ticker views (2026-09-14): what
  // Back in Demand, Deep Demand, the alert gate and the lanes use. Its own
  // family so it can be hidden without hiding the finer levels, and ON by
  // default because it is the band an alert would name.
  { key: 'board', label: 'Board band · alerts', swatch: 'var(--cm-amber, #d97706)',
    hint: 'The demand board\u2019s band for this name — swing 5, merge 4%, 252 closed bars — the one every S/D board, the alert gate and the paper lanes read. Drawn dashed.',
    bandKinds: ['board_demand', 'board_supply'], linePrefixes: ['board '] },
  { key: 'supply', label: 'Overhead / supply', swatch: 'var(--negative, #ef4444)',
    hint: 'bands of overhead supply — ▼ marks the swing highs that made a band',
    bandKinds: ['supply'], linePrefixes: ['overhead'], markerKinds: ['touch_s'] },
  // 📁 My holdings (2026-09-14): his cost and the stop he typed, on any tile
  // of a name he owns. ON by default and its own family, so the `trade`
  // checkbox (the engine's BUY / STOP / TARGET) never takes his own numbers
  // off the chart with it.
  { key: 'position', label: 'Your position', swatch: 'var(--cm-pink, #ec4899)',
    hint: 'your cost (pink) and the stop you typed on the Portfolio page (blue)',
    lineTones: ['cost', 'ownstop'], linePrefixes: ['your '] },
  { key: 'order_block', label: 'Order blocks', swatch: 'var(--accent, #a78bfa)',
    hint: 'last opposing candle before an institutional-sized impulse (SMC, uncited)',
    bandKinds: ['order_block'], linePrefixes: ['order block'] },
  { key: 'fvg', label: 'Fair value gaps', swatch: 'var(--info, #38bdf8)',
    hint: 'unfilled three-bar imbalances',
    bandKinds: ['fvg_demand', 'fvg_supply'], linePrefixes: ['fvg'] },
  { key: 'range', label: 'Ranges', swatch: 'var(--text-muted, #94a3b8)',
    hint: 'opening range / gamma walls — a range has no side',
    bandKinds: ['neutral'], linePrefixes: ['orb'] },
  { key: 'trade', label: 'Trade lines', swatch: 'var(--cm-amber, #d97706)',
    hint: 'BUY / STOP / TARGET prices',
    lineTones: ['buy', 'stop', 'target'] },
  { key: 'structure', label: 'SMC reads', swatch: 'var(--warn, #e8a33d)',
    hint: 'BOS / CHoCH / swept-level lines (uncited convention)',
    linePrefixes: ['bos', 'choch', 'swept'] },
  { key: 'now', label: 'Now line', swatch: 'var(--ink, #e7e7e7)',
    hint: 'the last price marker',
    lineTones: ['now'] },
  // Ajay 2026-09-12: "I wanna be able to toggle AMD ... and Fibonacci" and
  // "Also mean reversion please". All three are UNCITED and UNMEASURED, and
  // all three gate nothing — which is why each gets its OWN family rather than
  // being folded into `trade` or `demand`. An unmeasured read must never share
  // a checkbox with the levels he actually trades.
  { key: 'amd', always: true, label: 'AMD phases', swatch: 'var(--cm-violet, #8b5cf6)',
    hint: 'accumulation base, the raid that swept it, the markup after — A / M / D on the bars it happened, ✗ where the base failed (ICT convention, uncited; MEASURED INVERTED 2026-09-13) — every raid numbered on its bar (3·2 = a re-sweep of raid 3\u2019s base; dashed = today, not closed; ? = beyond the edge now); the chip beside the verdict lists them all',
    bandKinds: ['amd_accumulation'], lineTones: ['amd'], linePrefixes: ['amd'],
    markerKinds: ['amd_a', 'amd_m', 'amd_d', 'amd_x'] },
  { key: 'fib', always: true, label: 'Fibonacci', swatch: 'var(--cm-teal, #14b8a6)',
    hint: 'retracements 0.382/0.5/0.618/0.786 + extensions 1.272/1.618 off the last major swing (convention, uncited)',
    lineTones: ['fib'], linePrefixes: ['fib'] },
  { key: 'meanrev', always: true, label: 'Mean reversion', swatch: 'var(--cm-slate, #64748b)',
    hint: 'least-squares mean of the visible window with ±1σ/±2σ — σ is dispersion, NOT a probability',
    lineTones: ['meanrev'], linePrefixes: ['mean'] },
  // Ajay 2026-09-12 asked for "the Keltner channel strategy a new tab", then
  // chose the overlay instead: "Over lay I think is better to toggle off if I
  // want to." Same deal as the other three — uncited, unmeasured, gates
  // nothing, off by default.
  { key: 'keltner', always: true, label: 'Keltner channel', swatch: 'var(--cm-amberlt, #f59e0b)',
    hint: 'EMA20 ± 2×ATR10 as a curve, with a dot under every bar the TTM squeeze is on — a squeeze is compression, NOT a direction (convention, uncited; MEASURED INVERTED 2026-09-13)',
    lineTones: ['keltner'], linePrefixes: ['kc '], markerKinds: ['kc_sq'] },
  // Ajay 2026-09-23: "I need 9 EMA and 20 SMA on our charts and also 200 MA on
  // our charts as check boxes.." THREE families, not one, because he asked for
  // three boxes — hiding the 200 must not take the 9 with it.
  //
  // No 10. The periods are his (Rule #1), and each line is a DRAWING:
  // nothing sorts, filters, gates or alerts on it (Rule #10). The 50 is his
  // too, 2026-12-20 ("Where 50day MA crosses over 200 MA?"), and it is drawn
  // on the 📈 Golden Cross tab only — the family below `sma200`.
  { key: 'ema9', label: '9 EMA', swatch: E9.color,   // yellow, the videos' 9 (2026-11-15); the one definition is lib/emaTrio
    hint: 'the 9-day exponential moving average of the close — a fast line that weights recent closes most; a drawing, not a signal',
    lineTones: ['ema9'] },
  // Ajay 2026-12-28: "I like how he is looking for clustering 9ema, 21 ema and 50 ema ... Can you add all three of these
  // please in my charts." Served beside `curves` (tile.ema_overlay), merged in by filterTile. For stocks the two boxes
  // start unticked (LATE_DEFAULT_SHOWN); an index or sector ETF tile follows the third box, which starts ticked.
  { key: 'ema21', label: E21.curveLabel, swatch: E21.color,
    hint: 'the 21-bar exponential moving average of this chart’s own bars; a drawing, not a signal',
    lineTones: ['ema21'] },
  { key: 'ema50', label: E50.curveLabel, swatch: E50.color,
    hint: 'the 50-bar exponential moving average of this chart’s own bars (the 50 SMA is a different line); a drawing, not a signal',
    lineTones: ['ema50'] },
  { key: 'ema_index', label: 'EMAs on index / sector ETFs', swatch: `linear-gradient(90deg, ${E21.color} 50%, ${E50.color} 50%)`,
    hint: 'SPY, QQQ, IWM and sector ETF charts open with the 21 and 50 drawn; untick to follow the 21 and 50 boxes. This chart’s own bars; a drawing, not a signal' },
  { key: 'sma20', label: '20 SMA', swatch: 'var(--cm-mint, #6ee7b7)',
    hint: 'the plain 20-day average of the close — every one of the last 20 closes counted equally; a drawing, not a signal',
    lineTones: ['sma20'] },
  // SIMPLE, and that is the whole reason it is here (his answer, 2026-09-23):
  // Minervini’s trend template and this app’s SEPA gate both read the
  // 200-DAY SIMPLE average, so the line on the chart is the same number as the
  // gate that put the name on the board. An EMA200 here would draw a line that
  // disagreed with the board beside it.
  { key: 'sma200', label: '200 SMA', swatch: 'var(--gold, #c9a227)',
    hint: 'the plain 200-day average of the close — the same 200-day simple average Minervini’s trend template and the SEPA gate read. Drawn only where 200 closes exist; the first 199 bars of a frame are a gap, not a guess.',
    lineTones: ['sma200'] },
  // 📈 Golden Cross (Ajay 2026-12-20: "Also can you give me a new page for Golden cross. Where 50day MA crosses over
  // 200 MA?"). SIMPLE, like the 200 beside it; the backend serves the curve on that tab's tiles only. The swatch is an
  // existing token (--cm-vcp) — which blue the 50 wears is HIS CALL 7 of the spec. A drawing, not a signal.
  { key: 'sma50', label: '50 SMA', swatch: 'var(--cm-vcp, #2563eb)',
    hint: 'the plain 50-day average of the close — drawn on the 📈 Golden Cross tab, where it is one half of the cross; a drawing, not a signal',
    lineTones: ['sma50'] },
  // 🔑 Key levels (Ajay 2026-09-25): "Can you build be key levels in to our
  // charts? … With check box give it a brigh color in the chart. I wanna know
  // when key levels are broken for a stock." Owned by TONE ONLY — no
  // linePrefixes: the ICT tab's own `key low X` / `key high X` lines are tone
  // neutral and must never be claimed (or hidden) by this box. Every key label
  // starts with 🔑, so no existing prefix claims one either.
  { key: 'key_levels', label: '\u{1F511} Key levels', swatch: 'var(--cm-key, #d946ef)',
    hint: 'Regular-session (RTH) highs and lows of the prior day, week, month and 52 weeks — each frozen at the close of its own period and never recalculated during the day — plus the pre-market high/low on the 5-minute frames. Dashed = the price is through it now, or closed through it today. One above and one below the price on the cards, two on the Support tab and the \u{1F511} Key Levels tab. Unmeasured — a drawing, not a signal.',
    lineTones: ['key', 'key_broken'] },
  // 📝 Surge and breakout notes on the 🏎️ Dual Momentum charts (Ajay 2026-12-20: "Add notes on the charts with
  // pointers on when the bursts happened and why", and "add when there are breakouts"). Two boxes because he named two
  // things. NO DIGIT in either label or hint (spec dm_surge §3.6, C7): the rule and its numbers are SERVED in the 📝
  // fold under the grid, built from the backend's constants, so a changed constant can never disagree with this text.
  // Display only, UNMEASURED. The box also governs the words: filterTile empties the tile's `dm_surges` rows with it.
  { key: 'dm_surge', label: '📝 Surge notes', swatch: DM_SURGE_COLOR,
    hint: 'a note on the first bar of a surge — how far and how long, and what this app had on file when it began; a small word on a later bar is a dated item that came out during it. A date that lines up, never proof of cause. The rule and its numbers are in the 📝 fold under the grid.',
    markerKinds: ['dm_surge', 'dm_event'] },
  { key: 'dm_breakout', label: 'Breakout marks', swatch: DM_BREAKOUT_COLOR,
    hint: 'the Breakouts page’s own breakout days, a small mark over the bar — the rule is in the 📝 fold under the grid.',
    markerKinds: ['dm_breakout'] },
];

/** The families that are ON when he has never touched a checkbox.
 *
 *  Ajay 2026-09-12: "Default toggle on only supple demand and order block for
 *  me." Everything else starts hidden — including the three overlays added
 *  that same day, which is the point: a new uncited read must not arrive
 *  switched on over the levels he trades. `position` (2026-09-14) is his own
 *  cost and stop, not a read, and it is on: a saved v2 hidden-set from before
 *  it existed simply does not list it, so it shows for everyone.
 *
 *  THE THREE MOVING AVERAGES ARE ON (2026-09-23), and that is not a loophole
 *  in the rule above — read the rule again. What must not arrive switched on
 *  is a NEW UNCITED READ: something that claims to tell him what a chart
 *  means, arriving over the levels he actually trades. A 9 EMA is not a read.
 *  It is a drawing he asked for by name ("I need 9 EMA and 20 SMA on our
 *  charts and also 200 MA on our charts as check boxes"), it says nothing, and
 *  it gates nothing — exactly like `position`, which is on for the same
 *  reason: his own numbers, not our opinion. Arriving OFF would mean he asked
 *  for three lines and got three empty checkboxes.
 *
 *  Please do not "fix" this to match the other families. AMD / fib / meanrev /
 *  keltner are off because they are unmeasured READS; these are axes on a
 *  chart. If he ever wants one off, the checkbox is right there and his choice
 *  persists from then on. */
export const DEFAULT_ON = ['demand', 'supply', 'board', 'order_block', 'position',
  // `ema_index` (2026-12-28): index and sector ETF charts open with the 21 and 50 EMA drawn. ON-by-default: no bump.
  'ema9', 'ema_index', 'sma20', 'sma200',
  // 📈 The 50 SMA (2026-12-20) is ON by the same rule — a drawing he asked for by name. ON-by-default: no LS_KEY bump.
  'sma50',
  // 🔑 Key levels (2026-09-25) are ON by the same rule: a drawing he asked for
  // by name ("give it a brigh color in the chart"), gating nothing. A saved v2
  // hidden-set cannot list a key that did not exist, so no LS_KEY bump.
  'key_levels',
  // 📝 Surge notes and breakout marks (2026-12-20) are ON: he asked for both by name ("add when there are breakouts
  // and rapid", "Add notes on the charts"). Whether "Breakout marks" should start OFF is HIS CALL 7 of the spec.
  // ON-by-default families need no LS_KEY bump (a saved v2 set cannot list a key that did not exist).
  'dm_surge', 'dm_breakout'];

/** Families added after v2 was saved that do NOT start on (2026-12-28). A saved v2 set cannot say "hidden" for a key it
 *  never heard of, so these keep their own state in LATE_KEY. To start both boxes ticked for stocks (HIS CALL 1 of the
 *  ema-overlay spec) flip LATE_DEFAULT_SHOWN; nothing else. */
export const LATE_FAMILIES: ReadonlyArray<string> = ['ema21', 'ema50'];
export const LATE_DEFAULT_SHOWN = false;

export function defaultHidden(): Set<string> {
  return new Set(OVERLAY_GROUPS.map((g) => g.key)
    .filter((k) => (LATE_FAMILIES.includes(k) ? !LATE_DEFAULT_SHOWN : !DEFAULT_ON.includes(k))));
}

const BY_BAND: Record<string, string> = {};
const BY_TONE: Record<string, string> = {};
const BY_PREFIX: Array<[string, string]> = [];
const BY_MARKER: Record<string, string> = {};
for (const g of OVERLAY_GROUPS) {
  for (const k of g.bandKinds || []) BY_BAND[k] = g.key;
  for (const t of g.lineTones || []) BY_TONE[t] = g.key;
  for (const p of g.linePrefixes || []) BY_PREFIX.push([p, g.key]);
  for (const m of g.markerKinds || []) BY_MARKER[m] = g.key;
}

/** The family a dated marker belongs to, or undefined for an unowned kind
 *  (buy / sell / sweep / bos — the board's own markers, never filtered). */
export function markerGroup(m: { kind?: string } | null | undefined): string | undefined {
  return BY_MARKER[(m && m.kind) || ''];
}

/** A flat Keltner line on a tile that already carries the Keltner CURVE
 *  (2026-09-14). The backend stopped sending both, but a board doc cached
 *  before that, or a tile assembled from two payloads, can still arrive with
 *  the curve AND three horizontal lines at the last bar's values — three
 *  straight lines drawn across a bending channel, plus a duplicate label for
 *  each. The line is dropped; the curve is the channel. */
function isStaleFlatKeltner(l: { tone?: string }, curves: any[] | undefined): boolean {
  return (l.tone || '') === 'keltner'
    && Boolean(curves && curves.some((c) => (c && c.tone) === 'keltner'));
}

/** The overlay family a TAB is about, when it is about one.
 *
 *  The 🌀 boards (2026-09-13) draw exactly one family each, and both families
 *  are OFF in the default hidden-set — so without this, opening KC Coiled
 *  would show a grid of bare candles with a verdict badge and no channel, and
 *  the only way to see the thing the tab exists for would be to know which
 *  checkbox to tick. A tab's own family is forced visible ON THAT TAB ONLY;
 *  his saved choices are untouched and every other tab still honours them. */
export function tabFamily(tab: string): string | undefined {
  // 🔑 Key Levels tab (2026-09-28): the tab exists for the 🔑 lines, so its
  // own family is forced visible and locked there — the keltner / amd precedent.
  return tab === 'keltner' ? 'keltner' : tab === 'amd' ? 'amd'
    : tab === 'key_levels' ? 'key_levels' : undefined;
}

/** Every family a TAB is about (2026-12-20). The 📈 Golden Cross tab exists
 *  for TWO lines — the cross is the 50 over the 200 — so both are forced
 *  visible and locked there; every other tab keeps `tabFamily`'s one (or none).
 *  `tabFamily` itself is unchanged. */
export function tabFamilies(tab: string): string[] {
  if (tab === 'golden_cross') return ['sma50', 'sma200'];
  const fam = tabFamily(tab);
  return fam ? [fam] : [];
}

/** `hidden` minus the tab's own families. Returns the SAME set when there is
 *  nothing to force, so the common case allocates nothing and memo keys on
 *  identity still hold. */
export function hiddenForTab(hidden: Set<string>, tab: string): Set<string> {
  const fams = tabFamilies(tab).filter((f) => hidden.has(f));
  if (!fams.length) return hidden;
  const next = new Set(hidden);
  for (const f of fams) next.delete(f);
  return next;
}

/** Which family a LINE belongs to. Label prefix beats tone — see the type. */
function lineGroup(l: { label?: string; tone?: string }): string | undefined {
  const lab = (l.label || '').toLowerCase();
  for (const [p, key] of BY_PREFIX) {
    if (lab.startsWith(p)) return key;
  }
  return BY_TONE[l.tone || ''];
}

/** 📋 Is this line one of the PLAN's prices (2026-09-25, the entry ladder)?
 *  Exactly the lines the "Trade lines" and "Your position" families own —
 *  BUY / STOP / TARGET and his cost / stop — decided by the SAME `lineGroup`
 *  the checkboxes use, so a BOS or swept line that happens to carry a stop
 *  tone never prints as the plan's stop. */
export function isPlanLine(l: { label?: string; tone?: string } | null | undefined): boolean {
  if (!l) return false;
  const g = lineGroup(l);
  return g === 'trade' || g === 'position';
}

/** Which groups actually appear on this view — a checkbox for an overlay the
 *  board never draws is a control that does nothing. */
export function presentGroups(tiles: Array<Partial<CmTile>>): OverlayGroup[] {
  const seen = new Set<string>();
  for (const t of tiles || []) {
    for (const b of t.bands || []) {
      const g = BY_BAND[b.kind as string];
      if (g) seen.add(g);
    }
    for (const l of t.lines || []) {
      const g = lineGroup(l as any);
      if (g) seen.add(g);
    }
    // A curve is a drawn overlay like any other, so the family that owns it
    // gets its checkbox even on a board whose only Keltner content is the
    // channel itself (the 🌀 tab draws NO flat KC lines — 2026-09-13).
    for (const c of (t as any).curves || []) {
      const g = lineGroup(c as any);
      if (g) seen.add(g);
    }
    for (const c of t.ema_overlay || []) {
      const g = lineGroup(c);
      if (g) seen.add(g);
    }
    if (t.ema_context && t.ema_overlay?.length) seen.add('ema_index');
    for (const m of t.markers || []) {
      const g = markerGroup(m as any);
      if (g) seen.add(g);
    }
  }
  return OVERLAY_GROUPS.filter((g) => g.always || seen.has(g.key));
}

/** Which of EMA 9 / 21 / 50 this tile draws. The 9 follows its own box. The 21 and 50 follow theirs, or, on an index /
 *  sector ETF tile, the `ema_index` box. */
function emaOn(tile: Partial<CmTile>, hidden: Set<string>) {
  const ctx = Boolean(tile.ema_context) && !hidden.has('ema_index');
  return new Set(EMA_TRIO.filter((s) => !hidden.has(s.tone) || (ctx && s.tone !== 'ema9')).map((s) => s.period));
}

/** The tile with hidden families removed. Identity when nothing is hidden,
 *  nothing is stale and there is no `ema_overlay` to merge. Unknown kinds/tones are always KEPT — a new overlay
 *  must appear by default, never vanish because the legend has not heard of
 *  it yet. */
export function filterTile<T extends Partial<CmTile>>(tile: T, hidden: Set<string>): T {
  if (!tile) return tile;
  const curves = (tile as any).curves as any[] | undefined;
  const stale = (tile.lines || []).some((l) => isStaleFlatKeltner(l as any, curves));
  if (!hidden.size && !stale && !tile.ema_overlay) return tile;
  const merged = withEmaOverlay(tile as CmTile, emaOn(tile, hidden));
  return {
    ...merged,
    bands: (tile.bands || []).filter((b) => !hidden.has(BY_BAND[b.kind as string] || '')),
    lines: (tile.lines || []).filter((l) => !hidden.has(lineGroup(l as any) || '')
                                            && !isStaleFlatKeltner(l as any, curves)),
    // The trio was decided by `emaOn` above; every other curve follows its own box.
    curves: (merged.curves || [])
      .filter((c) => isEmaTone(c.tone) || !hidden.has(lineGroup(c) || '')),
    markers: (tile.markers || []).filter((m) => !hidden.has(markerGroup(m as any) || '')),
    // The VERDICT SENTENCE is gated with its own drawing (2026-09-13). A badge
    // with no `group` is a board badge (Setup ready, Vol drying) and is never
    // touched — only a study verdict carries one.
    badges: (tile.badges || []).filter((b) => !b.group || !hidden.has(b.group)),
    // 🌀 Every AMD raid (2026-09-24) — the chip, its list and the numbered
    // circles go with the AMD box, exactly like the verdict sentence above.
    amd_raids: hidden.has('amd') ? null : (tile as any).amd_raids,
    // 🔑 The key-level chip and ▸ more line go with the 🔑 box, exactly like
    // the lines: one checkbox governs the drawing and the words together.
    key_levels: hidden.has('key_levels') ? null : (tile as any).key_levels,
    // 📝 The surge notes' rows go with their boxes — the drawing AND the words (the key_levels precedent).
    dm_surges: filterDmSurges((tile as any).dm_surges, hidden.has('dm_surge'), hidden.has('dm_breakout')),
    // 📋 The plan's prices, UNFILTERED (2026-09-25): the "Trade lines" box
    // decides what is DRAWN, never what the card's PLAN row says. Only in this
    // branch, so `filterTile(t, new Set())` stays the identity.
    plan_lines: ((tile as any).plan_lines ?? tile.lines ?? []).filter((l: any) => isPlanLine(l)),
  } as unknown as T;
}

/* v2 on 2026-09-12. The KEY IS BUMPED ON PURPOSE: the default flipped from
 * "show everything" to "supply/demand + order blocks only", and reading the v1
 * value would hand every existing browser an empty hidden-set — i.e. the OLD
 * default — and his instruction would silently never take effect. A fresh key
 * means the new default applies once, then his own choices persist.
 *
 * STILL v2 AFTER THE 2026-09-23 MOVING AVERAGES, deliberately. The v2 bump was
 * needed because that change flipped an EXISTING key's default from shown to
 * hidden, and a saved set that predated it said nothing about the new rule.
 * Adding an ON-BY-DEFAULT family is the opposite case: `saveHidden` writes only
 * the keys that ARE hidden, so a set saved before 'ema9' / 'sma20' / 'sma200'
 * existed cannot contain them, `loadHidden` returns it unchanged, and
 * `hidden.has('ema9')` is false — the three lines show. Bumping to v3 here
 * would buy nothing and would throw away every checkbox choice he has made
 * since 09-12. `test_a_saved_v2_set_from_before_the_MAs_still_shows_them` pins
 * it rather than leaving it to this paragraph. */
const LS_KEY = 'cm-hidden-overlays-v2';
/** {"ema21":true,"ema50":false}, true = shown. Its own key on purpose (2026-12-28): an older build drops family names it
 *  does not know when it re-saves v2, so a rollback would tick these two boxes behind his back. It never touches this. */
const LATE_KEY = 'cm-ema-boxes-v1';

function loadLateHidden(): string[] {
  let saved: Record<string, unknown> = {};
  try {
    const o = JSON.parse(window.localStorage.getItem(LATE_KEY) || '{}');
    if (o && typeof o === 'object' && !Array.isArray(o)) saved = o;
  } catch { /* the default below */ }
  return LATE_FAMILIES.filter((k) => (saved[k] ?? LATE_DEFAULT_SHOWN) !== true);
}

/** localStorage round-trip, both directions inside try/catch: a blocked or
 *  cleared store must render the DEFAULT view, never a broken one and never
 *  the everything-on view the default replaced. */
export function loadHidden(): Set<string> {
  let base: string[];
  try {
    const arr = JSON.parse(window.localStorage.getItem(LS_KEY) || 'null');
    const legal = new Set(OVERLAY_GROUPS.map((g) => g.key));
    base = Array.isArray(arr) ? arr.filter((k) => legal.has(k)) : [...defaultHidden()];
  } catch {
    base = [...defaultHidden()];
  }
  return new Set([...base.filter((k) => !LATE_FAMILIES.includes(k)), ...loadLateHidden()]);
}

export function saveHidden(hidden: Set<string>): void {
  try {
    window.localStorage.setItem(LS_KEY, JSON.stringify([...hidden].filter((k) => !LATE_FAMILIES.includes(k))));
    window.localStorage.setItem(LATE_KEY, JSON.stringify(
      Object.fromEntries(LATE_FAMILIES.map((k) => [k, !hidden.has(k)]))));
  } catch {
    /* per-viewer convenience only — losing it must cost nothing */
  }
}

/** The three uncited study families. The board fetches them only while at
 *  least one is visible, so a default view costs nothing to draw. */
export const STUDY_KEYS = ['amd', 'fib', 'meanrev', 'keltner'];

export function studiesWanted(hidden: Set<string>): boolean {
  return STUDY_KEYS.some((k) => !hidden.has(k));
}

/** Fibonacci draws on the EXPANDED chart only — Ajay 2026-09-12 picked
 *  "Expanded chart only, not every grid tile", because six fib lines on a
 *  small tile is noise. The family stays in the payload either way; this is a
 *  display rule, not a data one. */
export function filterForGrid<T extends { lines?: any[] }>(tile: T, expanded: boolean): T {
  if (expanded || !tile || !tile.lines?.length) return tile;
  return { ...tile, lines: tile.lines.filter((l) => (l?.tone || '') !== 'fib') };
}
