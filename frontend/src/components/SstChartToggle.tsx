/* 📐 SEPA Short Term — the per-row "chart" toggle and the lazily loaded rule chart (2026-12-25).
 * Shared by the pattern rows, the market-blocked lines and the pool rows (SepaShortTerm.tsx) and the Broken Trend
 * rows (BrokenTrendSection.tsx). It lives in its own file so neither of those imports the other in a loop.
 * The chart module (`./SstRuleChart`) and its data load only on the first tap: nothing is fetched on page load.
 * With `symbol`, the owner also gets ⤢ beside "chart" (2026-12-29): the shared expanded chart, on Daily. */
import { Suspense, lazy } from 'react';
import { ExpandButton } from './ExpandButton';
import { useExpandAllowed } from '../lib/expandView';

const SstRuleChartLazy = lazy(() => import('./SstRuleChart').then((m) => ({ default: m.SstRuleChart })));

/** A grid item that never sets the page width at 430 px (house phone lesson 2026-10-19). */
const FIT = { minWidth: 0, maxWidth: '100%', overflowWrap: 'anywhere' } as const;

export function SstChartToggle({ open, onToggle, style, symbol }: {
  open: boolean; onToggle: () => void; style?: Record<string, string | number>; symbol?: string;
}) {
  const expand = useExpandAllowed() && !!symbol;
  return (
    <>
      <button type="button" aria-expanded={open} data-testid="sst-chart-toggle" onClick={onToggle}
              style={{ background: 'transparent', border: 'none', color: 'var(--cm-slate, #94a3b8)', cursor: 'pointer', padding: 0, fontSize: '0.72rem', ...style }}>
        {open ? 'hide chart' : 'chart'}
      </button>
      {expand ? <>{' '}<ExpandButton symbol={symbol} tf="daily" from="SEPA Short Term" /></> : null}
    </>
  );
}

/** Mounted only while the toggle is open (React.lazy). One rule, one symbol per chart. */
export function SstRuleChartPanel({ rule, symbol }: { rule: string; symbol: string }) {
  return (
    <div data-testid="sst-chart" style={{ ...FIT, marginTop: '0.25rem' }}>
      <Suspense fallback={<span style={{ fontSize: '0.72rem', opacity: 0.7 }}>Loading chart…</span>}>
        <SstRuleChartLazy rule={rule} symbol={symbol} />
      </Suspense>
    </div>
  );
}
