/* LukShortResearch — 🔬 the short research view on 🥇 Luk → 🏁 Track record → ↓ Shorts (2026-12-27, spec luk_short §3.9).
 *
 * Mounted by LukTrackRecord under the side note, only when the block serves its link (the backend display flag is on and
 * the reader is the owner). A closed fold: one line on the page, and the ONE GET goes out when he opens it.
 * Open: the sample line · the exit variants as chips · the ledger's own block and the replayed block, two titles, never
 * subtracted across · one line per difference, always with its closed-only words · the claims (ticker → SEPA page; Why
 * and Chart are their own buttons and never leave the page) · ⓘ rules, sources, spreads, names on the screen.
 * Why: the needed rules only, failed first; the rows shown for reading and the sources sit in an inner fold.
 * The picked variant is this view's own state (never on the URL). Every sentence and number is served; this file types
 * only the column heads and the button words. No order, no push, no gate reads anything here. UNMEASURED. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { lukMark, lukText } from '../lib/luk';
import {
  LUK_SR_BASE, lukSrClaimTile, lukSrExit, lukSrGrid, lukSrTable, lukSrUrl, lukSrVariant, lukSrWhyParts, parseLukSr,
  parseLukSrClaim, parseLukSrLink, type LukSrClaim, type LukSrPayload, type LukSrRow, type LukSrTable, type LukSrWhy,
} from '../lib/lukShortResearch';
import { PatternChart } from './PatternChart';
import { TickerLink } from './TickerLink';
import '../styles/luk.css';

type Load<T> = { url: string; state: 'loading' | 'ok' | 'error'; data: T | null };
const HEADS = ['', 'n', 'mean R', 'with open', 'after assumed costs', 'stopped'] as const;
const BACK_LABEL = 'Luk track record';
/** The inner fold of Why: rows printed for reading, not asked by the verdict (the server prints the first words as some
 *  rows' `need`), and whose rule each needed one is. */
const SHOWN_ONLY = 'shown only';
const MORE_LABEL = `${SHOWN_ONLY}, sources`;
/** Ahead of a difference's second line in ⓘ, per set. */
const PART_WORDS = { illustration: 'illustration', holdout: 'forward' } as const;

/** One GET per url while `on`; an answer for another url, or after unmount, is dropped. Off and on again re-asks only
 *  after a failure or a served fault. */
function useOneGet<T>(url: string | null, on: boolean, parse: (j: unknown) => T | null, again: (d: T | null) => boolean): Load<T> | null {
  const [load, setLoad] = useState<Load<T> | null>(null);
  const held = useRef<Load<T> | null>(null);
  held.current = load;
  useEffect(() => {
    if (!on || !url) return;
    const h = held.current;
    if (h && h.url === url && h.state === 'ok' && !again(h.data)) return;
    const ctrl = new AbortController();
    let live = true;
    setLoad({ url, state: 'loading', data: null });
    fetch(`${API}${url}`, { credentials: 'include', cache: 'no-store', signal: ctrl.signal })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
      .then((j) => { if (live) setLoad({ url, state: 'ok', data: parse(j) }); })
      .catch(() => { if (live) setLoad({ url, state: 'error', data: null }); });
    return () => { live = false; ctrl.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, on]);
  return load;
}

const tone = (t: string | null): string => (t ? ` luk-sr-${t.replace(/[^a-z_]/gi, '')}` : '');

function Table({ t, part }: { t: LukSrTable; part: string }) {
  return (
    <div data-testid={`luk-sr-table-${part}`}>
      {t.blocks.map((b) => (
        <div key={b.title} className="luk-sr-block" data-testid={`luk-sr-block-${part}`}>
          <h5 className="luk-h4">{b.title}</h5>
          <div className="gg-tr-scroll">
            <table className="gg-tr-table luk-sr-table">
              <thead><tr>{HEADS.map((h) => <th key={h}>{h}</th>)}</tr></thead>
              <tbody>
                {b.rows.map((r) => (
                  <tr key={r.key} data-testid={`luk-sr-cell-${part}-${r.key}`}>
                    <td>{r.label}</td>
                    {[r.n_text, r.mean_text, r.marked_text, r.cost_text, r.stop_text].map((x, i) => <td key={HEADS[i + 1]}>{x ?? '—'}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
      {t.diffs.map((d) => (
        <p key={d.key} className="luk-line" data-testid={`luk-sr-diff-${part}-${d.key}`}>
          {d.label}: {[d.few_text, d.text, d.range_text].filter(Boolean).join(' · ')} <span className="luk-muted">{d.closed_text}</span>
        </p>
      ))}
      {t.note ? <p className="luk-line luk-muted" data-testid={`luk-sr-note-${part}`}>{t.note}</p> : null}
    </div>
  );
}

const never = () => false;

function ClaimChart({ path, row, variant }: { path: string; row: LukSrRow; variant: string | null }) {
  const load = useOneGet<LukSrClaim>(lukSrUrl(path, { claim: row.id }), true, parseLukSrClaim, never);
  const claim = load?.state === 'ok' && load.data?.id === row.id ? load.data : null;
  const tile = useMemo(() => (claim ? lukSrClaimTile(claim, variant) : null), [claim, variant]);
  if (!load || load.state === 'loading') return <p className="luk-line luk-muted">…</p>;
  if (!claim || !tile) return <p className="luk-line luk-muted" data-testid={`luk-sr-nochart-${row.id}`}>No chart on file.</p>;
  const legs = (variant && claim.legs[variant]) || [];
  return (
    <div className="luk-chart" data-testid={`luk-sr-chart-${row.id}`}>
      <PatternChart tile={tile} chartOnly volAvg={false} />
      {legs.map((l, i) => (l.text ? <p key={`${i}-${l.text}`} className="luk-line" data-testid={`luk-sr-leg-${row.id}`}>{l.text}</p> : null))}
      {claim.note ? <p className="luk-line luk-muted">{claim.note}</p> : null}
    </div>
  );
}

const sourceOf = (w: LukSrWhy): string => [w.src_text, w.as_of].filter(Boolean).join(' · ');

function Why({ why, id }: { why: LukSrWhy[]; id: string }) {
  const { needed, shown } = lukSrWhyParts(why);
  const cited = needed.filter(sourceOf);
  return (
    <>
      <ul className="luk-criteria" data-testid={`luk-sr-needed-${id}`}>
        {needed.map((w, i) => (
          <li key={`${i}-${w.label}`} className={w.ok === true ? 'luk-ok' : w.ok === false ? 'luk-miss' : 'luk-unjudged'}>
            {lukMark(w.ok)} {w.label}{w.value ? ` — ${w.value}` : ''}
            {w.need ? <span className="luk-muted"> ({w.need})</span> : null}
          </li>
        ))}
      </ul>
      {shown.length || cited.length ? (
        <details className="luk-ended" data-testid={`luk-sr-more-${id}`}>
          <summary className="luk-line">{MORE_LABEL}</summary>
          <ul className="luk-criteria">
            {shown.map((w, i) => (
              <li key={`${i}-${w.label}`} className="luk-unjudged">
                {w.label}{w.value ? ` — ${w.value}` : ''}
                {w.need && w.need !== SHOWN_ONLY ? <span className="luk-muted"> ({w.need})</span> : null}
                {sourceOf(w) ? <span className="luk-cite"> {sourceOf(w)}</span> : null}
              </li>
            ))}
            {cited.map((w, i) => (
              <li key={`src-${i}-${w.label}`} className="luk-unjudged">
                {w.label}: <span className="luk-cite">{sourceOf(w)}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </>
  );
}

function Claim({ path, row: r, variant }: { path: string; row: LukSrRow; variant: string | null }) {
  const [why, setWhy] = useState(false);
  const [chart, setChart] = useState(false);
  const base = lukSrExit(r, LUK_SR_BASE);
  const got = variant === LUK_SR_BASE ? null : lukSrExit(r, variant);
  return (
    <li className="luk-sr-claim" data-testid={`luk-sr-claim-${r.id}`} data-verdict={r.verdict ?? undefined}>
      <div className="luk-sr-l1">
        <TickerLink ticker={r.symbol} fromLabel={BACK_LABEL} showWatchlist={false} />
        {r.date_text ? <span className="luk-muted">{r.date_text}</span> : null}
        {r.verdict_text ? <span className={`luk-trade luk-sr-verdict${tone(r.verdict)}`} title={r.verdict_text}>{r.verdict_text}</span> : null}
      </div>
      <div className="luk-sr-l2">
        <span className="luk-sr-r" data-testid={`luk-sr-r-${r.id}`}>
          <span className={`luk-sr-x${tone(base?.tone ?? null)}`}>{base?.text ?? '—'}</span>
          {variant !== LUK_SR_BASE ? <> → <span className={`luk-sr-x${tone(got?.tone ?? null)}`}>{got?.text ?? '—'}</span></> : null}
        </span>
        <button type="button" className="cm-badge luk-sr-btn" aria-expanded={why} aria-label={`Why ${r.symbol}`}
                onClick={() => setWhy((v) => !v)}>Why</button>
        <button type="button" className="cm-badge luk-sr-btn" aria-expanded={chart} aria-label={`Chart ${r.symbol}`}
                onClick={() => setChart((v) => !v)}>Chart</button>
      </div>
      {why ? (
        <div className="luk-sr-why" data-testid={`luk-sr-why-${r.id}`}>
          {[r.verdict_text, r.basis_text, r.fill_text, base?.flags_text, got?.flags_text].map((x, i) => (
            x ? <p key={i} className="luk-line">{x}</p> : null
          ))}
          <Why why={r.why} id={r.id} />
        </div>
      ) : null}
      {chart ? <ClaimChart path={path} row={r} variant={variant} /> : null}
    </li>
  );
}

function Body({ p, path }: { p: LukSrPayload; path: string }) {
  const [picked, setPicked] = useState<string | null>(null);
  const variant = lukSrVariant(p, picked);
  const past = lukSrTable(p, variant, 'illustration');
  const ahead = lukSrTable(p, variant, 'holdout');
  const grid = lukSrGrid(p, variant);
  return (
    <>
      {p.sample_text ? <p className="luk-line" data-testid="luk-sr-sample">{p.sample_text}</p> : null}
      <div className="luk-chip-row" role="group" aria-label="exit" data-testid="luk-sr-variants">
        {p.variants.map((v) => (
          <button key={v.key} type="button" className={`cm-badge luk-sr-btn${v.key === variant ? ' is-active' : ''}`}
                  aria-pressed={v.key === variant} data-primary={v.primary ? 'true' : undefined}
                  data-testid={`luk-sr-variant-${v.key}`} onClick={() => setPicked(v.key)}>{v.label}</button>
        ))}
      </div>
      {past ? <Table t={past} part="illustration" /> : null}
      {p.holdout_text && ahead ? (
        <details className="luk-ended" data-testid="luk-sr-holdout">
          <summary className="luk-line">{p.holdout_text}</summary>
          <Table t={ahead} part="holdout" />
        </details>
      ) : p.holdout_text ? <p className="luk-line luk-muted" data-testid="luk-sr-holdout-text">{p.holdout_text}</p> : null}
      {p.rows.length ? (
        <ul className="luk-sr-claims" data-testid="luk-sr-claims">
          {p.rows.map((r) => <Claim key={r.id} path={path} row={r} variant={variant} />)}
        </ul>
      ) : null}
      <details className="luk-fold" data-testid="luk-sr-info">
        <summary aria-label="rules">{'ⓘ'}</summary>
        {p.rules.map((x, i) => <p key={i} className="luk-line">{x}</p>)}
        {p.by_rule.map((r, i) => (
          <p key={`${i}-${r.label}`} className="luk-line" data-testid="luk-sr-rule">
            {[r.label, r.failed_text, r.unknown_text, r.only_text].filter(Boolean).join(' · ')}
          </p>
        ))}
        {([['illustration', past], ['holdout', ahead]] as const).flatMap(([part, t]) => (t?.diffs ?? []).filter((d) => d.more_text).map((d) => (
          <p key={`${part}-${d.key}`} className="luk-line" data-testid={`luk-sr-more-${part}-${d.key}`}>
            {d.label}, {PART_WORDS[part]}: {d.more_text}
          </p>
        )))}
        {grid.map((g) => (
          <p key={g.spread_text} className="luk-line" data-testid="luk-sr-grid">{g.spread_text} · {g.mean_text}</p>
        ))}
        {[p.parity_text, p.counts_text].map((x, i) => (x ? <p key={i} className="luk-line luk-muted">{x}</p> : null))}
        {p.screen.length ? (
          <p className="luk-line luk-chip-row" data-testid="luk-sr-screen">
            {p.screen.map((s) => (
              <span key={s.symbol}>
                <TickerLink ticker={s.symbol} fromLabel={BACK_LABEL} showWatchlist={false} />
                {s.verdict_text ? <span className="luk-muted"> {s.verdict_text}</span> : null}
              </span>
            ))}
          </p>
        ) : null}
      </details>
    </>
  );
}

const faulted = (d: LukSrPayload | null) => !d || d.fault;

export function LukShortResearch({ link: raw, span }: { link?: unknown; span?: string | null }): JSX.Element | null {
  const link = parseLukSrLink(raw);
  const [open, setOpen] = useState(false);
  const load = useOneGet<LukSrPayload>(link ? lukSrUrl(link.path, { span }) : null, open && !!link, parseLukSr, faulted);
  if (!link) return null;
  const p = load?.state === 'ok' ? load.data : null;
  return (
    <details className="luk-ended luk-sr" data-testid="luk-sr" open={open}>
      <summary data-testid="luk-sr-title" onClick={(e) => { e.preventDefault(); setOpen((v) => !v); }}>{link.label}</summary>
      {open ? (
        <div className="luk-sr-body" data-testid="luk-sr-body">
          {!load || load.state === 'loading' ? <p className="luk-line luk-muted" data-testid="luk-sr-loading">…</p> : null}
          {load?.state === 'error' ? <p className="luk-line luk-stale" role="status" data-testid="luk-sr-err">Did not load. Close and open again.</p> : null}
          {p?.fault ? (lukText(p.fault_text) ? <p className="luk-line luk-stale" role="status" data-testid="luk-sr-fault">{p.fault_text}</p> : null)
            : p ? <Body p={p} path={link.path} /> : null}
        </div>
      ) : null}
    </details>
  );
}

export default LukShortResearch;
