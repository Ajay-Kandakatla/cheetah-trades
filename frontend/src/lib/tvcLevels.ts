/* ⇄ TV-style chart — the card's served entry / trigger and stop lines as TV levels (2026-12-07, spec tvdefault rev 2 §3.4,
 * package fe-lib, [relayed]).
 *
 * Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the house button but on the
 * top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it" — with "Your calls: Yes
 * to all." relayed as yes to drawing the card's trigger and stop on the TV chart.
 *
 * Reads the lines the server ALREADY put on the row (three builders: 🚩 tab._tile_lines, 👀 gg_entry.lines_of, 🧨
 * divergence_tab's `ENTRY x`) and hands them to the chart verbatim — never computes, rounds or re-words a price or a label.
 * The internal side is `entry` (never `trigger`): a 🧨 card's line is that sub's entry, not a Gajjala trigger [fixed: C5].
 * A row that is not `ok`, or is from another session, gives NO level — the Watch's own rule (backend
 * gajjala_watch/payload._apply_gg_entry) [fixed: C1]. The price scale follows the House rule (barDomain) and, when a level
 * sets a bound, gets one plate height (labelLayout.BOX_H) of the engine's own margin so the line is never on the pane's edge
 * row [fixed: C2]. DISPLAY ONLY: no alert, gate, seat, sort, trigger or stop computation. UNMEASURED. */
import { barDomain, toneColor, type CmBar, type CmLine, type CmLineTone } from './chartMaps';
import { BOX_H } from './labelLayout';
import type { GgwRow } from './gajjalaWatch';

/** Which side of the plan a served line is. INTERNAL — never printed: the plate prints the served label. [fixed: C5] */
export type TvcLevelSide = 'entry' | 'stop';
export type TvcLevel = { side: TvcLevelSide; price: number; label: string; color: string; dashed: boolean; ctx: boolean };

/** == backend gajjala_watch/gg_entry.LINE_SRC. */
export const TVC_LEVEL_GG_SRC = 'gg';
/** == PatternChart.lineDash's default '5,4' (a test reads PatternChart.tsx and pins it). */
export const TVC_LEVEL_DASH: ReadonlyArray<number> = [5, 4];
/** == lib/zoneChart.planLines (stop 0, buy 1): when a pane cannot hold every plate, the stop survives first. A test pins it. */
export const TVC_LEVEL_PRIORITY: Readonly<Record<TvcLevelSide, number>> = { stop: 0, entry: 1 };

const HEX_RE = /#[0-9a-f]{3,8}\b/i;

/** The hex inside a CSS colour such as "var(--name, #hex)" (a canvas cannot read a CSS var); null when there is none
 *  (e.g. an rgba(...) colour). No hex is typed here. (2026-12-07, spec tvvp §3.2: shared with lib/tvcVProfile.ts.) */
export function tvcCssHex(css: string | null | undefined): string | null {
  const m = typeof css === 'string' ? HEX_RE.exec(css) : null;
  return m ? m[0] : null;
}

/** The fallback hex inside toneColor(tone) (the part after the comma of "var(--name, hex)"); null when there is none. No hex is
 *  typed here. */
export function tvcToneHex(tone: CmLineTone): string | null {
  return tvcCssHex(toneColor(tone));
}

/** Watch shape: src === TVC_LEVEL_GG_SRC and kind 'trigger' → 'entry', kind 'stop' → 'stop'. Card shape: no src AND no
 *  kind, tone 'buy' → 'entry', tone 'stop' → 'stop'. Anything else → null. */
export function tvcLevelSideOf(l: CmLine): TvcLevelSide | null {
  if (!l || typeof l !== 'object') return null;
  if (l.src === TVC_LEVEL_GG_SRC) {
    if (l.kind === 'trigger') return 'entry';
    if (l.kind === 'stop') return 'stop';
    return null;
  }
  if (l.src == null && l.kind == null) {
    if (l.tone === 'buy') return 'entry';
    if (l.tone === 'stop') return 'stop';
  }
  return null;
}

const isPrice = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x) && x > 0;

function levelOf(l: CmLine): TvcLevel | null {
  const side = tvcLevelSideOf(l);
  if (!side || !isPrice(l.price) || typeof l.label !== 'string' || !l.label) return null;
  const color = tvcToneHex(l.tone);
  if (!color) return null;
  return { side, price: l.price, label: l.label, color, dashed: l.tone !== 'buy', ctx: l.ctx === true };
}

/** The served entry / trigger and stop lines of a row. [] unless the row is `ok` AND of this session (from_session ==
 *  null) — the Watch's own rule (backend payload._apply_gg_entry). [fixed: C1] The lines of the FIRST frame (served order)
 *  that carries a qualifying line; one level per (side, price), in served order — two pairs give four levels [fixed: C9]. */
export function tvcLevelsOf(row: Pick<GgwRow, 'frames' | 'from_session' | 'state'> | null | undefined): TvcLevel[] {
  if (!row || row.state !== 'ok' || row.from_session != null || !Array.isArray(row.frames)) return [];
  for (const f of row.frames) {
    const lines = f?.tile?.lines;
    if (!Array.isArray(lines)) continue;
    const out: TvcLevel[] = [];
    for (const l of lines) {
      const lv = levelOf(l);
      if (lv && !out.some((o) => o.side === lv.side && o.price === lv.price)) out.push(lv);
    }
    if (out.length) return out;
  }
  return [];
}

/** The House scale rule on the TV chart: barDomain([{h: max, l: min}], [], non-ctx levels as lines, 0) →
 *  {minValue: lo, maxValue: hi}. base null, a base bound not finite, no non-ctx level, or no bound moved → base,
 *  the SAME object (a NaN / Infinity range is never replaced by barDomain's no-bars {0, 1}). */
export function tvcLevelScale(
  base: { minValue: number; maxValue: number } | null, levels: ReadonlyArray<TvcLevel>,
): { minValue: number; maxValue: number } | null {
  if (!base) return base;
  if (!Number.isFinite(base.minValue) || !Number.isFinite(base.maxValue)) return base;
  const lines: CmLine[] = (levels || []).filter((v) => !v.ctx)
    .map((v) => ({ price: v.price, label: v.label, tone: v.side === 'stop' ? 'stop' : 'buy' }));
  if (!lines.length) return base;
  const bar = { t: '', o: base.maxValue, h: base.maxValue, l: base.minValue, c: base.minValue, v: 0 } as CmBar;
  const d = barDomain([bar], [], lines, 0);
  if (d.lo === base.minValue && d.hi === base.maxValue) return base;
  return { minValue: d.lo, maxValue: d.hi };
}

/** The engine's AutoscaleInfo shape, structurally. */
export type TvcAutoscale = { priceRange: { minValue: number; maxValue: number } | null; margins?: { above: number; below: number } };

/** What the chart's autoscaleInfoProvider returns. base null, priceRange null, or no bound moved → base, the SAME object
 *  (no `margins` key added). A level RAISED the top → margins.above = max(base's, BOX_H); LOWERED the bottom →
 *  margins.below = max(base's, BOX_H) — one plate height, so the line is never on the pane's edge row. [fixed: C2] */
export function tvcLevelAutoscale(base: TvcAutoscale | null, levels: ReadonlyArray<TvcLevel>): TvcAutoscale | null {
  if (!base || !base.priceRange) return base;
  const pr = base.priceRange;
  const scale = tvcLevelScale(pr, levels);
  if (!scale || scale === pr) return base;
  const raised = scale.maxValue > pr.maxValue;
  const lowered = scale.minValue < pr.minValue;
  const above0 = base.margins?.above ?? 0;
  const below0 = base.margins?.below ?? 0;
  return {
    ...base,
    priceRange: scale,
    margins: { above: raised ? Math.max(above0, BOX_H) : above0, below: lowered ? Math.max(below0, BOX_H) : below0 },
  };
}
