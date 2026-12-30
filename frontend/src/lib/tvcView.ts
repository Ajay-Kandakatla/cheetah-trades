/* ⤢ The shared expanded view — what a caller may hand the existing ⤢ (2026-12-29, spec shared-expand rev 2 §3.6, package A).
 *
 * Ajay 2026-12-29 (relayed): "Reuse the currently working Gajjala ⤢ expanded view as the single shared component". So the
 * view is Gajjala's own `GgwStretch` → `Tile` → `TvcHost` → `TvcChart` → `TvcToolbar`, and everything new rides ONE opt-in
 * prop, `view`. ABSENT → those components draw and ask exactly what they did (pinned by
 * GajjalaWatchTile.view_off_2026_12_29.snapshot.test.tsx, written by the code from before this file).
 *
 * Hand over a STABLE `stored` (memo it): its `p.bars` / `served` identity is what the chart re-draws on.
 * No price is computed here. Display only: nothing rings, gates, sorts or trades. UNMEASURED. */
import type { CmBand, CmLine } from './chartMaps';
import { EMA_BASE, EMA_FAST, EMA_SLOW } from './ema';
import type { TvcNote, TvcPayload, TvcTf } from './tvcBars';
import { TVC_IND_KINDS, tvcIndLabel, type TvcInd, type TvcIndKind } from './tvcIndicators';

export type TvcServedTone = 'ema9' | 'ema21' | 'ema50' | 'vwap';
/** The server's own averages, 1:1 with `p.bars`. A tone that is missing (or not 1:1) draws nothing and prints "–". */
export type TvcServed = Readonly<Partial<Record<TvcServedTone, ReadonlyArray<number | null>>>>;
export type TvcStored = {
  p: TvcPayload;
  served: TvcServed | null;
  /** The served curves' `last` (backend chart_maps/ema_last.py): printed on the newest bar, because the drawn values are
   *  rounded shorter. Absent → the newest drawn value is printed. */
  last?: Readonly<Partial<Record<TvcServedTone, number | null>>> | null;
  /** Not null → no chart is drawn: these words stand in the chart's message box. */
  words: string | null;
  /** The message box's "try again"; null → no button. */
  retry: (() => void) | null;
};
export type TvcOverlay = {
  key: 'vp' | 'zones'; label: string; on: boolean; onToggle: () => void;
  /** The tick's hover (e.g. why there is no volume profile). Absent → none. */
  title?: string;
};
/** An indicator list and its three edits: the shape of lib/tvcStore useTvcIndicators. */
export type TvcInds = {
  list: TvcInd[]; add: (k: TvcIndKind) => void; edit: (id: string, patch: Partial<TvcInd>) => void; remove: (id: string) => void;
};
export type TvcSwitch = { on: boolean; toggle: () => void };
export type TvcView = {
  /** Controlled: `tvc.tf` (the one frame of every Gajjala card) is neither read nor written. */
  tf: TvcTf; setTf: (tf: TvcTf) => void;
  /** Key PRESENT → the bars hook is off: no request, no timer, no scroll-back. Absent → the live route, as in Gajjala's ⤢. */
  stored?: TvcStored;
  /** The daily tile's supply / demand bands and 🔑 key-level lines. */
  daily: { bands: ReadonlyArray<CmBand>; lines: ReadonlyArray<CmLine> } | null;
  zonesOn: boolean;
  overlays: ReadonlyArray<TvcOverlay>;
  /** Added to the payload's own notes. */
  notes: ReadonlyArray<TvcNote>;
  /** 2026-12-30 (spec alert_links §3.4), an alert-opened chart only: this open's own indicators and ATR9 / ADR9 switch, in
   *  place of the saved ones, which are neither changed nor written. Absent → the saved ones, as before. */
  inds?: TvcInds;
  range?: TvcSwitch;
};

/** The key alone decides, so a `stored` still being built never opens the live route. */
export const tvcIsStored = (view: TvcView | null | undefined): boolean => !!view && 'stored' in view;

/** The served averages of this view, or null when the browser draws its own: Daily and live always do. */
export function tvcServedOf(view: TvcView | null | undefined): TvcServed | null {
  if (!view || !tvcIsStored(view) || view.tf === '1D') return null;
  return view.stored?.served ?? null;
}

/** Which served line an indicator is: an EMA of exactly 9 / 21 / 50, or VWAP. Anything else is computed → null. */
export function tvcServedTone(i: Pick<TvcInd, 'kind' | 'len'>): TvcServedTone | null {
  if (i.kind === 'vwap') return 'vwap';
  if (i.kind !== 'ema') return null;
  return i.len === EMA_FAST ? 'ema9' : i.len === EMA_SLOW ? 'ema21' : i.len === EMA_BASE ? 'ema50' : null;
}

/** The menu / readout name. A served VWAP is the server's 1-minute one, so "(from these bars)" would be false. */
export function tvcViewIndLabel(i: TvcInd, served: TvcServed | null): string {
  if (served && i.kind === 'vwap') return TVC_IND_KINDS.find((k) => k.kind === 'vwap')?.label ?? tvcIndLabel(i);
  return tvcIndLabel(i);
}
