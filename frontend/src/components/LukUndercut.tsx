/* 🥇 Luk · undercut and reclaim strip (2026-12-30, luk undercut spec §3.8). Ajay via Dot: "add undercut and reclaim alerts on
 * the persistent Luk strong-stock watchlist … Keep A+ criteria unchanged, no forced trades, no extra data feed."
 * OBSERVATION ONLY, unmeasured. One closed strip; one read-only GET, asked again on the served cadence. It writes nothing,
 * rings nothing and changes nothing else on the page. Every word, count and level is the server's.
 * Counts are names the last read still had; a name no longer read sits in one closed "last known" group with its last read
 * time. VWAP is its own closed part. Amber = undercut with no reclaim, or a read that is old or failed; all else is neutral. */
import { useEffect, useRef, useState } from 'react';
import { SymbolLink } from './SymbolLink';
import { API } from '../lib/apiBase';
import {
  LU_ALSO_WORD, luBuilt, luCount, luPartHasRows, luPct, parseUndercut, undercutUrl,
  type LuAsk, type LuDaily, type LuGroup, type LuMembers, type LuPart, type LuPayload, type LuRow,
} from '../lib/lukUndercut';
import '../styles/lukUndercut.css';

const LAG_UNKNOWN = 'lag not known';
const withCount = (label: string, names: number | null, rows: number | null = null): string => [label, luCount(names, rows)].filter(Boolean).join(' · ');

/** true = found late; null = the daily read, which has no "late". */
function LateChip({ late }: { late: boolean | null }) {
  if (late === false) return null;
  return <span className={`luc-chip${late ? ' luc-chip-late' : ''}`} data-chip={late ? 'late' : 'daily'}>{late ? 'found late' : 'daily close'}</span>;
}

function AlsoChips({ cohorts, shown }: { cohorts: string[]; shown: string }) {
  return <>{cohorts.filter((c) => c !== shown && LU_ALSO_WORD[c]).map((c) => <span key={c} className="luc-chip" data-chip="also">{LU_ALSO_WORD[c]}</span>)}</>;
}

/** The close of the bar the row's stage was read on, with that bar's time: never the price now. */
function Close({ text, pct, at }: { text: string | null; pct: number | null; at?: string | null }) {
  const p = luPct(pct);
  if (!text && !p) return null;
  return <span className="luc-num">{[text ? `close${at ? ` at ${at}:` : ''} ${text}` : null, p ? `${p} against the level` : null].filter(Boolean).join(' · ')}</span>;
}

function Row({ r, shown, lastKnown }: { r: LuRow; shown: string; lastKnown?: boolean }) {
  return (
    <li className="luc-row" data-testid={`luc-row-${r.symbol}-${r.kind}`} data-stage={r.stage}>
      <div className="luc-row-head">
        <span className="luc-sym"><SymbolLink symbol={r.symbol} tap testid={`luc-link-${r.symbol}-${r.kind}`} /></span>
        <span className="luc-kind">{r.kind_label}</span>
        {r.level_text ? <span className="luc-num">{r.level_text}</span> : null}
        {r.level_note ? <span className="luc-muted">{r.level_note}</span> : null}
        <AlsoChips cohorts={r.cohorts} shown={shown} />
      </div>
      {lastKnown || r.last_read_text ? <p className="luc-line luc-last" data-testid={`luc-last-${r.symbol}-${r.kind}`}>{r.last_read_text ?? 'last read time not known'}</p> : null}
      {r.steps.length ? (
        <ol className="luc-steps">
          {r.steps.map((s) => (
            <li key={s.stage} data-step={s.stage}>
              <span>{[s.label, s.bar_et].filter(Boolean).join(' ')}</span>
              <span className="luc-muted">{` · ${s.lag_text ?? LAG_UNKNOWN}`}</span>
              {s.late === true ? <LateChip late /> : null}
            </li>
          ))}
        </ol>
      ) : <p className="luc-line luc-muted">{LAG_UNKNOWN}</p>}
      <p className="luc-line"><Close text={r.close_text} pct={r.vs_level_pct} at={r.steps.find((s) => s.stage === r.stage)?.bar_et} /></p>
      {r.inval_text ? <p className="luc-line">{r.inval_text}</p> : null}
      {r.context.length ? <p className="luc-line luc-muted">{r.context.join(' · ')}</p> : null}
    </li>
  );
}

function More({ more, total, onAll }: { more: number; total: number | null; onAll: () => void }) {
  if (more <= 0) return null;
  return <button type="button" className="luc-btn luc-more" onClick={onAll}>{total === null ? 'Show all' : `Show all ${total}`}</button>;
}

function Group({ g, shown, onAll }: { g: LuGroup; shown: string; onAll: () => void }) {
  const body = (
    <>
      <ul className="luc-rows">{g.rows.map((r) => <Row key={r.id} r={r} shown={shown} />)}</ul>
      <More more={g.more_n} total={g.rows_n} onAll={onAll} />
    </>
  );
  const label = withCount(g.label, g.names_n, g.rows_n);
  if (g.stage === 'invalidated') {
    return <details className="luc-group" data-testid={`luc-group-${g.stage}`} data-tone={g.tone}><summary>{label}</summary>{body}</details>;
  }
  return <section className="luc-group" data-testid={`luc-group-${g.stage}`} data-tone={g.tone}><h3 className="luc-h">{label}</h3>{body}</section>;
}

/** The main part and the VWAP part are the same shape and are drawn by this one component. */
function Part({ part, shown, onAll }: { part: LuPart; shown: string; onAll: () => void }) {
  const lk = part.last_known;
  return (
    <>
      {part.groups.filter((g) => g.rows.length > 0).map((g) => <Group key={g.stage} g={g} shown={shown} onAll={onAll} />)}
      {lk && lk.rows.length ? (
        <details className="luc-group" data-testid="luc-last-known">
          <summary>{withCount(lk.label, lk.names_n, lk.rows_n)}</summary>
          <ul className="luc-rows">{lk.rows.map((r) => <Row key={r.id} r={r} shown={shown} lastKnown />)}</ul>
          <More more={lk.more_n} total={lk.rows_n} onAll={onAll} />
        </details>
      ) : null}
    </>
  );
}

function Daily({ d, shown }: { d: LuDaily; shown: string }) {
  return (
    <section className="luc-group" data-testid="luc-daily">
      <h3 className="luc-h">{withCount(d.label, d.names_n, d.rows_n)}</h3>
      {d.read_n !== null ? <p className="luc-line luc-muted">{`daily closes read for ${luCount(d.read_n)}`}</p> : null}
      {d.unavailable_text ? <p className="luc-line luc-muted">{d.unavailable_text}</p> : null}
      <ul className="luc-rows">
        {d.rows.map((r) => (
          <li key={r.id} className="luc-row" data-testid={`luc-daily-${r.symbol}-${r.kind}`}>
            <div className="luc-row-head">
              <span className="luc-sym"><SymbolLink symbol={r.symbol} tap testid={`luc-daily-link-${r.symbol}-${r.kind}`} /></span>
              <span className="luc-kind">{r.text ?? r.kind_label}</span>
              {r.level_text ? <span className="luc-num">{r.level_text}</span> : null}
              <LateChip late={r.late} />
              <AlsoChips cohorts={r.cohorts} shown={shown} />
            </div>
            <p className="luc-line"><Close text={r.close_text} pct={r.vs_level_pct} /></p>
            <p className="luc-line luc-muted">{r.lag_text ?? LAG_UNKNOWN}</p>
            {r.context.length ? <p className="luc-line luc-muted">{r.context.join(' · ')}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Members({ m, built }: { m: LuMembers; built: string | null }) {
  return (
    <details className="luc-group" data-testid="luc-members">
      <summary>{m.text ?? withCount('Golden Cross names', m.n)}</summary>
      {built ? <p className="luc-line luc-muted" data-testid="luc-built">{built}</p> : null}
      <ul className="luc-rows">
        {m.rows.map((r) => (
          <li key={r.symbol} className="luc-row" data-testid={`luc-member-${r.symbol}`} data-intraday={r.intraday ?? 'unknown'}>
            <div className="luc-row-head">
              <span className="luc-sym"><SymbolLink symbol={r.symbol} tap testid={`luc-member-link-${r.symbol}`} /></span>
              {r.cross_text ? <span>{r.cross_text}</span> : null}
              {r.intraday_text ? <span className="luc-muted">{r.intraday_text}</span> : null}
            </div>
            {r.sides_text ? <p className="luc-line">{r.sides_text}</p> : null}
          </li>
        ))}
      </ul>
    </details>
  );
}

function Body({ d, busy, pick }: { d: LuPayload; busy: boolean; pick: (next: Partial<LuAsk>) => void }) {
  const cohort = d.cohorts.find((c) => c.key === d.cohort) ?? null;
  const kind = d.kinds.find((k) => k.key === d.kind) ?? null;
  const onAll = () => pick({ cohort: d.cohort, kind: d.kind, full: true });
  const hasMain = luPartHasRows(d.main);
  return (
    <div className="luc-body" data-testid="luc-body" aria-busy={busy ? 'true' : undefined}>
      {d.cohorts.length ? (
        <div className="luc-switch" role="group" aria-label="Which list">
          {d.cohorts.map((c) => (
            <button key={c.key} type="button" className="luc-btn" aria-pressed={c.key === d.cohort} data-testid={`luc-cohort-${c.key}`}
                    onClick={() => pick({ cohort: c.key, kind: d.kind, full: false })}>
              {c.label}{c.n !== null ? ` · ${c.n}` : ''}
            </button>
          ))}
        </div>
      ) : null}
      {cohort?.text ? <p className="luc-line luc-muted" data-testid="luc-cohort-text">{cohort.text}</p> : null}
      {cohort?.problem_text ? <p className="luc-line luc-warn" role="status" data-testid="luc-cohort-problem">{cohort.problem_text}</p> : null}
      {d.kinds.length ? (
        <div className="luc-switch" role="group" aria-label="Which level">
          <button type="button" className="luc-btn" aria-pressed={kind === null} data-testid="luc-kind-all"
                  onClick={() => pick({ cohort: d.cohort, kind: '', full: false })}>All</button>
          {d.kinds.map((k) => (
            <button key={k.key} type="button" className="luc-btn" aria-pressed={k.key === d.kind} data-testid={`luc-kind-${k.key}`}
                    onClick={() => pick({ cohort: d.cohort, kind: k.key, full: false })}>
              {k.label}{k.names_n !== null ? ` · ${k.names_n}` : ''}
            </button>
          ))}
        </div>
      ) : null}
      {kind?.unavailable_text ? <p className="luc-line luc-muted" data-testid="luc-kind-unavailable">{kind.unavailable_text}</p> : null}
      {kind && kind.under_since_open_n ? (
        <p className="luc-line luc-muted" data-testid="luc-kind-under">{`${kind.under_since_open_n} under it since the open: no undercut recorded`}</p>
      ) : null}
      {d.empty_text && d.summary_text ? <p className="luc-line" data-testid="luc-empty">{d.empty_text}</p> : null}
      {d.state === 'ok' && d.run && !d.empty_text && !hasMain ? <p className="luc-line luc-muted" data-testid="luc-none">No row for this choice.</p> : null}
      {d.main && hasMain ? <div data-testid="luc-main"><Part key={`${d.cohort}|${d.kind}`} part={d.main} shown={d.cohort} onAll={onAll} /></div> : null}
      {d.vwap && luPartHasRows(d.vwap) ? (
        <details key={`vwap-${d.cohort}`} className="luc-part" data-testid="luc-vwap">
          <summary>{withCount(d.vwap.label ?? 'VWAP', d.vwap.names_n)}</summary>
          <Part part={d.vwap} shown={d.cohort} onAll={onAll} />
        </details>
      ) : null}
      {d.daily ? <Daily d={d.daily} shown={d.cohort} /> : null}
      {d.members ? <Members m={d.members} built={luBuilt(cohort)} /> : null}
      {d.fold.length ? (
        <details className="luc-group" data-testid="luc-fold">
          <summary>ⓘ What this is</summary>
          <ul className="luc-fold">{d.fold.map((t) => <li key={t}>{t}</li>)}</ul>
        </details>
      ) : null}
    </div>
  );
}

export function LukUndercut(): JSX.Element | null {
  const [ask, setAsk] = useState<LuAsk>({ cohort: '', kind: '', full: false });
  const [data, setData] = useState<LuPayload | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const last = useRef<LuPayload | null>(null);

  /* One request and one timer per ask. A new ask or the unmount drops both, so a late answer can never replace a newer one
   * or another list's; the next request is armed only after an answer, and waits while the tab is hidden. */
  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    const arm = () => {
      const sec = last.current?.refresh_sec ?? null;
      if (sec === null) return;
      timer = window.setTimeout(() => { if (document.hidden) arm(); else setAsk((a) => ({ ...a })); }, sec * 1000);
    };
    const show = (next: LuPayload | null, bad: boolean) => {
      if (!alive) return;
      last.current = next;
      setData(next);
      setFailed(bad);
      setBusy(false);
      arm();
    };
    setBusy(true);
    (async () => {
      try {
        const r = await fetch(`${API}${undercutUrl(ask)}`, { credentials: 'include', cache: 'no-store' });
        if (r.status === 404) { show(null, false); return; }          // an API older than this page: nothing is drawn
        if (!r.ok) { show(last.current, true); return; }
        const parsed = parseUndercut(await r.json().catch(() => null));
        show(parsed ?? last.current, parsed === null && last.current !== null);
      } catch {
        show(last.current, true);
      }
    })();
    return () => { alive = false; window.clearTimeout(timer); };
  }, [ask]);

  const failLine = failed ? <p className="luc-line luc-warn" role="status" data-testid="luc-error">Undercut · reclaim could not be read</p> : null;
  if (!data) return failLine;
  if (data.state === 'off') return <>{failLine}<p className="luc-line luc-muted" data-testid="luc-off">{`${data.title}: off`}</p></>;
  const quiet = data.summary_text ?? data.empty_text;
  return (
    <>
      {failLine}
      <details className="luc" data-testid="luk-undercut" data-state={data.state} open={open}>
        <summary data-testid="luc-summary" onClick={(e) => { e.preventDefault(); setOpen((v) => !v); }}>
          <span className="luc-title">{data.title}</span>
          {quiet ? <span data-testid="luc-summary-text">{` · ${quiet}`}</span> : null}
          {data.run?.text ? <span className={data.run.stale ? 'luc-warn' : 'luc-muted'} data-testid="luc-run">{` · ${data.run.text}`}</span> : null}
          {data.run?.problem_text ? <span className="luc-warn" data-testid="luc-problem">{` · ${data.run.problem_text}`}</span> : null}
          {data.fault_text ? <span className="luc-warn" data-testid="luc-fault">{` · ${data.fault_text}`}</span> : null}
        </summary>
        {open ? <Body d={data} busy={busy} pick={(next) => setAsk((a) => ({ ...a, ...next }))} /> : null}
      </details>
    </>
  );
}
