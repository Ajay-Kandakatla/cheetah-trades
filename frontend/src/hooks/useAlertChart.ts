/* useAlertChart — the ticks of ONE alert-opened ⤢ chart (2026-12-30, spec alert_links §3.4).
 *
 * Ajay, relayed: "with 9/21/50 EMA, VWAP, volume/profile, MACD, ATR9/ADR9, RVOL, existing supply/demand ... available by
 * default in alert-opened chart (not changing unrelated chart saved preferences)". So everything here starts ON and is React
 * state: no saved choice is read, none is written, and closing the chart forgets it. The normal ⤢ keeps his own ticks. */
import { useCallback, useMemo, useState } from 'react';
import { tvcEditInd, tvcNewInd, type TvcInd, type TvcIndKind } from '../lib/tvcIndicators';
import type { TvcInds, TvcSwitch } from '../lib/tvcView';

/** EMA 9 / 21 / 50, VWAP, volume and MACD 12 / 26 / 9, built by the add menu's own rule: no length or colour is typed here. */
export const ALERT_INDS: ReadonlyArray<TvcInd> = (['ema', 'ema', 'ema', 'vwap', 'vol', 'macd'] as const)
  .reduce<TvcInd[]>((have, k) => { const i = tvcNewInd(k, have); return i ? [...have, i] : have; }, []);

function useOn(): TvcSwitch {
  const [on, setOn] = useState(true);
  const toggle = useCallback(() => setOn((v) => !v), []);
  return useMemo(() => ({ on, toggle }), [on, toggle]);
}

export function useAlertChart(): { inds: TvcInds; vp: TvcSwitch; zones: TvcSwitch; range: TvcSwitch } {
  const [list, setList] = useState<TvcInd[]>(() => ALERT_INDS.map((i) => ({ ...i })));
  const add = useCallback((k: TvcIndKind) => setList((l) => { const i = tvcNewInd(k, l); return i ? [...l, i] : l; }), []);
  const edit = useCallback((id: string, patch: Partial<TvcInd>) => setList((l) => tvcEditInd(l, id, patch)), []);
  const remove = useCallback((id: string) => setList((l) => l.filter((i) => i.id !== id)), []);
  const inds = useMemo(() => ({ list, add, edit, remove }), [list, add, edit, remove]);
  return { inds, vp: useOn(), zones: useOn(), range: useOn() };
}
