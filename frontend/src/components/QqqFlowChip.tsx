/* 🚦 QqqFlowChip — the owner-only QQQ order-flow read in the 👀 Watch head (2026-12-07, spec qqqflow rev 2 §3.8,
 * WP fe-chip). 🔴 OUTSIDE Gajjala's playbook (his T2: "I don't use level2 at all") — display only, UNMEASURED; no push,
 * alert, gate, sort, size or lane reads it.
 *
 * Ajay 2026-12-07: "Also can you tell where the order book is moving to? today is it going to be bullish toward to qqq
 * or bearish? bake this automation please" · "But QQQ is based on tech you need to look at major AI and Chip and tech
 * related to stocks to constitute that".
 *
 * Mounted by pages/ChartMaps.tsx as the Watch board's `headExtra` prop (never imported inside the board, so none of
 * the Watch test files starts a new fetch). Not the primary admin → renders nothing and never fetches.
 * On landing ONLY the chip shows (his standing declutter rule): one button printing the served `chip.text` verbatim,
 * `data-tone` / `data-state` = the served tone / state. A click opens an overlay panel under the head (absolute — the
 * grid never reflows); Esc and an outside click close it. Every word in the panel is SERVED; numbers are served values
 * printed as they come (a missing one is an em dash). The ledger lines are fetched only while the panel is open. */
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useCurrentUser } from '../hooks/useUser';
import { useQqqFlow, useQqqFlowLedger } from '../hooks/useQqqFlow';
import { SymbolLink, SymbolText } from './SymbolLink';
import type { QqqFlowGroup, QqqFlowMover, QqqFlowName, QqqFlowRead } from '../lib/qqqFlow';
import '../styles/qqqFlow.css';

export const QQF_DASH = '—';

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
/** A served percentage as served (2 dp), signed; anything else → an em dash. */
export function qqfPct(v: unknown): string {
  return finite(v) ? `${v > 0 ? '+' : ''}${v.toFixed(2)}` : QQF_DASH;
}
/** A served whole-dollar figure, grouped, signed; anything else → an em dash. */
export function qqfUsd(v: unknown): string {
  if (!finite(v)) return QQF_DASH;
  const s = Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 0 });
  return `${v < 0 ? '−' : ''}$${s}`;
}
/** A served unsigned number (weights, counts); anything else → an em dash. */
export function qqfNum(v: unknown, dp = 2): string {
  return finite(v) ? v.toFixed(dp) : QQF_DASH;
}
const txt = (v: unknown): string => (typeof v === 'string' && v ? v : QQF_DASH);

const NAME_COLS = ['Name', 'Group', 'Wt %', 'Buy $', 'Sell $', 'Δ $', 'Δ % vol', 'Blocks net $', 'vs VWAP %',
  'vs prior close %', 'Word'];
const GROUP_COLS = ['Group', 'Names', 'Wt %', 'Word', 'Δ % vol', 'Last 30 min %', 'Δ $'];

function NameRow({ n, groupLabel, testid }: { n: QqqFlowName; groupLabel: string; testid: string }) {
  return (
    <tr data-testid={testid} data-symbol={n.symbol} data-state={n.state}
        className={n.state === 'ok' ? undefined : 'qqf-row--off'}>
      <th scope="row">
        <SymbolLink symbol={n.symbol} />
        {n.state !== 'ok' ? <span className="qqf-state" data-testid="qqf-name-state">{` ${n.state}`}</span> : null}
      </th>
      <td>{groupLabel}</td>
      <td>{qqfNum(n.weight_pct)}</td>
      <td>{qqfUsd(n.buy_usd)}</td>
      <td>{qqfUsd(n.sell_usd)}</td>
      <td>{qqfUsd(n.delta_usd)}</td>
      <td>{qqfPct(n.delta_pct)}</td>
      <td>{qqfUsd(n.blocks?.net_usd)}</td>
      <td>{qqfPct(n.vs_vwap_pct)}</td>
      <td>{qqfPct(n.vs_prev_close_pct)}</td>
      <td>{txt(n.word)}</td>
    </tr>
  );
}

function GroupRow({ g }: { g: QqqFlowGroup }) {
  return (
    <tr data-testid="qqf-group-row" data-key={g.key}>
      <th scope="row">{txt(g.label)}</th>
      <td>{`${qqfNum(g.n_ok, 0)} of ${qqfNum(g.n, 0)}`}</td>
      <td>{qqfNum(g.weight_pct)}</td>
      <td>{txt(g.word)}</td>
      <td>{qqfPct(g.weighted_delta_pct)}</td>
      <td>{qqfPct(g.late_weighted_delta_pct)}</td>
      <td>{qqfUsd(g.delta_usd)}</td>
    </tr>
  );
}

function Movers({ title, list, testid }: { title: string; list: QqqFlowMover[] | null | undefined; testid: string }) {
  if (!list || !list.length) return null;
  return (
    <p className="qqf-line" data-testid={testid}>
      <span className="qqf-k">{title}</span>
      {list.map((m) => (
        <span key={m.symbol} className="qqf-mover" data-symbol={m.symbol}>
          <SymbolText symbol={m.symbol} text={m.text ? m.text : `${m.symbol} ${qqfPct(m.contrib)}`} />
        </span>
      ))}
    </p>
  );
}

function Panel({ d, ledgerLines }: { d: QqqFlowRead; ledgerLines: string[] | null }) {
  const groups = d.groups ?? [];
  const names = d.names ?? [];
  const labelOf = new Map(groups.map((g) => [g.key, g.label]));
  const qqq = d.qqq;
  const gapsText = d.gaps && d.gaps.n_behind > 0 && d.gaps.text ? d.gaps.text : null;
  const fine = d.fine_print ?? [];
  return (
    <>
      {d.basket?.text ? <p className="qqf-line qqf-basket" data-testid="qqf-basket">{d.basket.text}</p> : null}
      {qqq || d.agreement?.text ? (
        <p className="qqf-line" data-testid="qqf-qqq">
          {qqq ? `QQQ · ${txt(qqq.word)} · Δ ${qqfPct(qqq.delta_pct)}% of volume` : null}
          {d.agreement?.text ? <span className="qqf-agree" data-testid="qqf-agreement">{` · ${d.agreement.text}`}</span> : null}
        </p>
      ) : null}
      {d.split?.text ? <p className="qqf-line" data-testid="qqf-split">{d.split.text}</p> : null}
      {groups.length ? (
        <div className="qqf-scroll">
          <table className="qqf-table" data-testid="qqf-groups">
            <thead><tr>{GROUP_COLS.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
            <tbody>{groups.map((g) => <GroupRow key={g.key} g={g} />)}</tbody>
          </table>
        </div>
      ) : null}
      {names.length || qqq ? (
        <div className="qqf-scroll">
          <table className="qqf-table" data-testid="qqf-names">
            <thead><tr>{NAME_COLS.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
            <tbody>
              {qqq ? <NameRow n={qqq} groupLabel={QQF_DASH} testid="qqf-qqq-row" /> : null}
              {names.map((n) => (
                <NameRow key={n.symbol} n={n} groupLabel={(n.group && labelOf.get(n.group)) || txt(n.group)}
                         testid="qqf-name-row" />
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <Movers title="Leaders" list={d.basket?.leaders} testid="qqf-leaders" />
      <Movers title="Laggards" list={d.basket?.laggards} testid="qqf-laggards" />
      {gapsText ? <p className="qqf-line qqf-gaps" data-testid="qqf-gaps">{gapsText}</p> : null}
      {d.weights?.text ? <p className="qqf-line" data-testid="qqf-weights">{d.weights.text}</p> : null}
      {ledgerLines && ledgerLines.length ? (
        <div className="qqf-ledger" data-testid="qqf-ledger">
          {ledgerLines.map((l, i) => <p key={i} className="qqf-line" data-testid="qqf-ledger-line">{l}</p>)}
        </div>
      ) : null}
      {fine.length ? (
        <details className="qqf-info" data-testid="qqf-info">
          <summary>ⓘ</summary>
          {fine.map((l, i) => <p key={i} className="qqf-line" data-testid="qqf-fine">{l}</p>)}
        </details>
      ) : null}
    </>
  );
}

export default function QqqFlowChip() {
  const { user } = useCurrentUser();
  const owner = user?.is_primary_admin === true;
  const d = useQqqFlow(owner);
  const [open, setOpen] = useState(false);
  const ledger = useQqqFlowLedger(owner && open && !!d);
  const wrapRef = useRef<HTMLSpanElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    const onDown = (e: MouseEvent | TouchEvent) => {
      const w = wrapRef.current;
      if (w && e.target instanceof Node && !w.contains(e.target)) setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('touchstart', onDown);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('touchstart', onDown);
    };
  }, [open]);

  /* Layout only: keep the overlay inside the window (it is anchored under the chip; shift it left if it would run
   * past the right edge). Never a word or a number of the read. */
  useLayoutEffect(() => {
    const p = panelRef.current;
    if (!open || !p || typeof window === 'undefined') return;
    p.style.left = '';
    const r = p.getBoundingClientRect();
    const over = r.right - (window.innerWidth - 8);
    if (r.width > 0 && over > 0) p.style.left = `${-Math.min(over, Math.max(0, r.left - 8))}px`;
  }, [open, d]);

  if (!owner || !d) return null;
  return (
    <span className="qqf" ref={wrapRef}>
      <button type="button" className="ggw-line qqf-chip" data-testid="qqf-chip" data-tone={d.chip.tone}
              data-state={d.state} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        {d.chip.text}
      </button>
      {open ? (
        <div className="qqf-panel" data-testid="qqf-panel" ref={panelRef} role="dialog" aria-label={d.chip.text}>
          <Panel d={d} ledgerLines={ledger?.lines ?? null} />
        </div>
      ) : null}
    </span>
  );
}
