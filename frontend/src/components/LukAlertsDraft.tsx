/* 🥇 Luk alerts (draft) (Ajay via Dot 2026-12-30: "implement LUK opening-range breakout alerts, intraday new watchlist
 * additions, and potential A+ forming alerts"; "Keep potential/observations separate from confirmed A+").
 * DISPLAY ONLY: what the 5-minute pass recorded, and the exact message each would send. Every word and number is the server's.
 * One closed fold on the 🥇 tab. One GET on mount; re-asked on the served cadence only while the fold is open and the page is
 * visible. Nobody else's page, a missing route or an answer that is not this payload draws nothing; off, a failed read and a
 * closed store each say so in their own words. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { SymbolLink } from './SymbolLink';
import { API } from '../lib/apiBase';
import {
  SETUP_WATCH_PATH, SW_FAULT_TEXT, parseSetupWatch, swChip, swPartly,
  type SwAnswer, type SwGroup, type SwGroupKey, type SwNumbers, type SwPayload, type SwRow,
} from '../lib/setupWatch';
import '../styles/lukAlertsDraft.css';

function Numbers({ n, testid }: { n: SwNumbers; testid: string }) {
  return (
    <p className="lad-nums" data-testid={testid}>
      {n.at_et ? <span className="lad-faint">at {n.at_et}</span> : null}
      {n.trigger ? <span>trigger <b>{n.trigger}</b></span> : null}
      {n.stop ? <span>stop <b>{n.stop}</b></span> : null}
      {n.r ? <span>R <b>{n.r}</b></span> : null}
    </p>
  );
}

function Row({ r, group }: { r: SwRow; group: SwGroupKey }) {
  const status = r.end_text ?? r.now_text;
  const partly = swPartly(r);
  const when = [r.time_text, r.age_text].filter(Boolean).join(' · ');
  return (
    <li className="lad-row" data-testid={`lad-row-${r.id}`} data-state={r.state}>
      <div className="lad-row-head">
        <span className="lad-sym"><SymbolLink symbol={r.symbol} tap testid={`lad-link-${r.id}`} /></span>
        <span className="lad-chip" data-group={group} data-state={r.state} data-testid={`lad-chip-${r.id}`}>{swChip(r, group)}</span>
        {r.timing_text ? <span className="lad-chip lad-late" data-testid={`lad-timing-${r.id}`}>{r.timing_text}</span> : null}
        {r.setup_label ? <span>{r.setup_label}</span> : null}
        {r.lists.length ? <span className="lad-faint">{r.lists.join(', ')}</span> : null}
      </div>
      {r.then ? <Numbers n={r.then} testid={`lad-then-${r.id}`} /> : null}
      {r.now ? <Numbers n={r.now} testid={`lad-now-${r.id}`} /> : null}
      {status ? <p data-testid={`lad-status-${r.id}`}>{status}</p> : null}
      {when ? <p data-testid={`lad-when-${r.id}`}>{when}</p> : null}
      {r.quote_text ? <p>{r.quote_text}</p> : null}
      {r.missing.length ? <p data-testid={`lad-missing-${r.id}`}>Missing: {r.missing.join('; ')}</p> : null}
      {partly.length ? <p data-testid={`lad-partly-${r.id}`}>Partly judged: {partly.join('; ')}</p> : null}
      {r.source_text ? <p className="lad-faint" data-testid={`lad-source-${r.id}`}>Source: {r.source_text}</p> : null}
      {r.send_text ? <p className="lad-faint" data-testid={`lad-send-${r.id}`}>{r.send_text}</p> : null}
      {r.draft ? (
        <details className="lad-msg">
          <summary aria-label={`${r.symbol}: draft message`}>Draft message</summary>
          <div className="lad-box" data-testid={`lad-draft-${r.id}`}>
            <p className="lad-box-title">{r.draft.title}</p>
            <p>{r.draft.body}</p>
          </div>
        </details>
      ) : null}
    </li>
  );
}

function Group({ g }: { g: SwGroup }) {
  const head = <h3 className="lad-group-head">{g.label} <span className="lad-count">{g.n}</span></h3>;
  const body = (
    <>
      {g.rows.length ? <ul className="lad-rows">{g.rows.map((r) => <Row key={r.id} r={r} group={g.key} />)}</ul> : null}
      {g.more_n ? <p className="lad-faint" data-testid={`lad-more-${g.key}`}>{g.more_n} more not shown</p> : null}
    </>
  );
  return g.closed ? (
    <details className="lad-group" data-group={g.key} data-testid={`lad-group-${g.key}`}><summary>{head}</summary>{body}</details>
  ) : (
    <section className="lad-group" data-group={g.key} data-testid={`lad-group-${g.key}`}>{head}{body}</section>
  );
}

function Body({ d }: { d: SwPayload }) {
  return (
    <div className="lad-body" data-testid="lad-body">
      {[['latency', d.latency_text], ['limit', d.limit_text], ['not-aplus', d.not_aplus_text]].map(([k, t]) => (
        t ? <p key={k} className="lad-faint" data-testid={`lad-${k}`}>{t}</p> : null
      ))}
      {d.groups.map((g) => <Group key={g.key} g={g} />)}
      {[['unscreened', d.unscreened_text], ['pre-new', d.pre_new_text]].map(([k, t]) => (
        t ? <p key={k} className="lad-faint" data-testid={`lad-${k}`}>{t}</p> : null
      ))}
      {d.fold.length ? (
        <details className="lad-how" data-testid="lad-how">
          <summary>ⓘ How this works</summary>
          {d.fold.map((t) => <p key={t} className="lad-faint">{t}</p>)}
        </details>
      ) : null}
    </div>
  );
}

export function LukAlertsDraft(): JSX.Element | null {
  const [data, setData] = useState<SwAnswer | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const alive = useRef(true);
  const asked = useRef(0);                    // the newest request sent
  const settled = useRef(0);                  // the newest request whose answer was used
  const lastAsk = useRef(0);
  const have = useRef(false);

  const load = useCallback(async (): Promise<void> => {
    const seq = ++asked.current;
    lastAsk.current = Date.now();
    let next: SwAnswer | null = null;
    let fault = false;
    try {
      const r = await fetch(`${API}${SETUP_WATCH_PATH}`, { credentials: 'include', cache: 'no-store' });
      if (r.ok) {
        const j: unknown = await r.json().catch(() => null);
        next = parseSetupWatch(j);
        if (!next && have.current) {          // a refresh that says `hidden` closes the list; junk keeps the rows
          if ((j as { state?: unknown } | null)?.state !== 'hidden') fault = true;
        }
      } else fault = r.status !== 404 || have.current;
    } catch { fault = true; }
    if (!alive.current || seq < settled.current) return;
    settled.current = seq;
    setFailed(fault);
    if (fault) return;                        // the rows already drawn stay
    have.current = next !== null;
    setData(next);
  }, []);

  useEffect(() => {
    alive.current = true;
    void load();
    return () => { alive.current = false; };
  }, [load]);

  const every = data && data.state !== 'off' ? data.refresh_sec : null;
  useEffect(() => {
    if (!open || !every) return undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let live = true;
    const arm = () => {
      clearTimeout(timer);
      if (!live || document.hidden) return;
      timer = setTimeout(() => { void load().then(arm); }, Math.max(0, every * 1000 - (Date.now() - lastAsk.current)));
    };
    arm();
    document.addEventListener('visibilitychange', arm);
    return () => { live = false; clearTimeout(timer); document.removeEventListener('visibilitychange', arm); };
  }, [open, every, load]);

  const fault = failed ? <p className="lad-warn" role="status" data-testid="lad-failed">{SW_FAULT_TEXT}</p> : null;
  if (!data) return fault ? <div className="lad lad-line">{fault}</div> : null;
  if (data.state === 'off') return <p className="lad lad-line lad-faint" data-testid="lad-off">{data.title}: off</p>;
  const down = data.state === 'unavailable';
  const head = down ? null : data.empty_text ?? data.summary_text;
  const day = data.session_label && data.session_label !== 'today' ? data.session_label : null;
  return (
    <section className="lad" aria-label={data.title} data-testid="luk-alerts-draft" data-state={data.state} data-mode={data.mode ?? undefined}>
      <details onToggle={(e) => { if (e.target === e.currentTarget) setOpen(e.currentTarget.open); }}>
        <summary className="lad-summary" data-testid="lad-summary">
          <span className="lad-title">{data.title}</span>
          {down ? <span className="lad-warn" data-testid="lad-unavailable">{data.fault_text ?? SW_FAULT_TEXT}</span> : null}
          {head ? <span data-testid="lad-head">{head}</span> : null}
          {day ? <span data-testid="lad-day">{day}</span> : null}
          {data.run?.text ? (
            <span className={data.run.stale ? 'lad-warn' : 'lad-faint'} data-testid="lad-run">{data.run.stale ? `old read · ${data.run.text}` : data.run.text}</span>
          ) : null}
          {data.mode_text ? <span className="lad-faint" data-testid="lad-mode">{data.mode_text}</span> : null}
        </summary>
        {data.run?.problem_text ? <p className="lad-warn" data-testid="lad-problem">{data.run.problem_text}</p> : null}
        {open ? <Body d={data} /> : null}
      </details>
      {fault}
    </section>
  );
}
