/* 🔔 /chart/:symbol — an alert opens its chart (2026-12-30, spec alert_links §3.3, package A).
 *
 * Ajay 2026-12-30 (relayed): "wants all alerts clickable directly to exact ticker/chart and appropriate timeframe".
 *
 * Draws no chart itself: it opens the ONE shared ⤢ (lib/expandView; the host sits in the app shell) on the alert's frame,
 * and closing ⤢ goes to the page the alert always opened. For the owner only, as ⤢ is; anyone else lands on that page
 * directly. The address holds everything, so a reload opens the same chart. Nothing is saved. Display only, UNMEASURED. */
import { useEffect, useRef } from 'react';
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { TickerLink } from '../components/TickerLink';
import { useCurrentUser } from '../hooks/useUser';
import { parseAlertChart } from '../lib/alertChart';
import { openExpandView, useExpandOpen } from '../lib/expandView';

const box = { padding: '3rem 1.5rem', textAlign: 'center', color: '#888', fontSize: '0.9rem' } as const;

type Opened = { symbol: string; kind: string | null; tf: string; note: string | null; to: string };

function OpenedChart({ symbol, kind, tf, note, to }: Opened) {
  const navigate = useNavigate();
  const open = useExpandOpen();
  const asked = useRef(false);
  const seen = useRef(false);

  // BEFORE the opening effect below, on purpose: on the first pass `open` can still be the chart of the alert he was on, and
  // that one closing must not send him to this alert's page.
  useEffect(() => {
    if (open) { if (asked.current) seen.current = true; return; }
    if (seen.current) navigate(to, { replace: true });
  }, [open, navigate, to]);

  // Passive, never a layout effect: the host closes ⤢ in a layout effect when the page changes (spec §6 trap 5).
  useEffect(() => {
    asked.current = true;
    openExpandView({ symbol, tf, note, from: `alert:${kind ?? 'link'}`, alert: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div style={box} data-testid="alert-chart">
      <TickerLink ticker={symbol} showWatchlist={false} />{' · '}<Link to={to}>Open the alert's page</Link>
    </div>
  );
}

function AlertChartGate({ symbol, q }: { symbol: string | undefined; q: URLSearchParams }) {
  const { user, loading } = useCurrentUser();
  const a = parseAlertChart(symbol, q);
  if (user === null && loading) return <div style={box}>Loading…</div>;
  if (user?.is_primary_admin !== true || a.stays || !a.symbol) return <Navigate to={a.to} replace />;
  return <OpenedChart symbol={a.symbol} kind={a.kind} tf={a.tf} note={a.note} to={a.to} />;
}

export function AlertChartPage() {
  const { symbol } = useParams();
  const [q] = useSearchParams();
  return <AlertChartGate key={`${symbol}|${q}`} symbol={symbol} q={q} />;
}
