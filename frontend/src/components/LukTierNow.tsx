/* 🥇 The price of today under one row of the Luk tier boxes (Ajay via Dot 2026-12-30: "Preserve completed daily tier/prior close
 * as dated historical, show separate cached/WS current price + RTH VWAP, timestamp"). DISPLAY ONLY: every word is the view's
 * (lib/lukTierNow viewOf); this file adds none. A side is compared at the time printed above the list, and the pullback levels
 * are the stored numbers. No link here: the row has exactly one. */
import { memo } from 'react';
import type { NowView } from '../lib/lukTierNow';
import '../styles/lukTierNow.css';

export const LukTierNow = memo(function LukTierNow({ v, id }: { v: NowView; id: string }): JSX.Element {
  return (
    <div className="ltn" data-testid={`ltn-${id}`} data-state={v.state}>
      <p className="ltn-line ltn-price" data-testid={`ltn-price-${id}`}>{v.price_text}</p>
      {v.ext_text ? <p className="ltn-line" data-testid={`ltn-ext-${id}`}>{v.ext_text}</p> : null}
      <p className="ltn-line ltn-muted" data-testid={`ltn-vwap-${id}`}>{v.vwap_text}</p>
      {v.sides_head ? <p className="ltn-line ltn-head" data-testid={`ltn-head-${id}`}>{v.sides_head}</p> : null}
      {v.sides.length ? (
        <ul className="ltn-sides" data-testid={`ltn-sides-${id}`}>
          {v.sides.map((s) => <li key={s.key} data-key={s.key} data-side={s.side}>{s.text}</li>)}
        </ul>
      ) : null}
      {v.plan_text ? <p className="ltn-line" data-testid={`ltn-plan-${id}`}>{v.plan_text}</p> : null}
      {v.note ? <p className="ltn-line ltn-muted" data-testid={`ltn-note-${id}`}>{v.note}</p> : null}
    </div>
  );
});
