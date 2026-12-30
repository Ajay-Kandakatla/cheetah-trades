/* Daily Gainers · previous session, the last section of the 👀 Watch List (2026-12-29). Ajay (relayed 12-29): "Do this everyday
 * please and add it to Ajay Watch list section with Orderblock value and Volume profile charts.. remove them the next day."
 *
 * Closed on every mount and it asks for nothing until it is opened. The list of an earlier session is never drawn as the
 * current one: it sits in its own closed fold, marked "not current". Read only: no list, seat or alert is touched here.
 * Every status and date is served (backend/daily_gainers/serve.py). Docs docs/common_watch/daily_gainers_2026_12_29.md. */
import { CwFoldBox } from './CommonWatchSource';
import { DailyGainersHeld, DailyGainersRow } from './DailyGainersRow';
import { useDailyGainers } from '../hooks/useDailyGainers';
import { cwWhen } from '../lib/commonWatch';
import { DG_TITLE, DG_WORDS, dgDay, type DgPart } from '../lib/dailyGainers';
import '../styles/dailyGainers.css';

/** One list: its session, what it covers, its rows, and the names it could not rank. */
function Part({ p, empty, built }: { p: DgPart; empty?: string | null; built?: string | null }) {
  return (
    <>
      <div className="dg-facts cw-meta">
        {p.session ? <p>Session {dgDay(p.session)}</p> : null}
        {p.coverage ? <p className={p.coverage.state === 'thin' ? 'cw-warn' : undefined} data-testid="dg-coverage">{p.coverage.text}</p> : null}
        {p.finality ? <p data-testid="dg-finality">{p.finality.text}</p> : null}
        {built ? <p>Last built {built}</p> : null}
      </div>
      {p.rows.length ? (
        <ol className="cw-rows dg-rows">
          {p.rows.map((r) => <DailyGainersRow key={`${p.session}-${r.symbol}`} r={r} />)}
        </ol>
      ) : empty ? <p className="cw-muted" data-testid="dg-empty">{empty}</p> : null}
      {p.groups.filter((g) => g.total > 0).map((g) => (
        <CwFoldBox key={g.key} title={g.title} count={g.total} testid={`dg-group-${g.key}`}>
          {() => (
            <>
              {g.note ? <p className="cw-muted">{g.note}</p> : null}
              <ul className="cw-rows">{g.rows.map((r) => <DailyGainersHeld key={r.symbol} r={r} />)}</ul>
              {g.rows.length < g.total ? <p className="cw-muted">{g.rows.length} of {g.total} shown.</p> : null}
            </>
          )}
        </CwFoldBox>
      ))}
    </>
  );
}

function Body() {
  const { data: d, loading, failed, reload } = useDailyGainers();
  const old = d?.last_good;
  return (
    <div className="dg-body" data-testid="dg-body" data-state={d?.state}>
      {failed && !loading ? (
        <p className="cw-warn" role="alert">{DG_WORDS.listFailed} <button type="button" className="cw-btn" onClick={reload}>{DG_WORDS.again}</button></p>
      ) : null}
      {!d ? (loading ? <p className="cw-muted" role="status">{DG_WORDS.loading}</p> : null) : (
        <>
          {d.status_text ? <p className="cw-warn" data-testid="dg-status">{d.status_text}</p> : null}
          <Part p={d} empty={d.empty_text} built={cwWhen(d.built_at)} />
          {old ? (
            <CwFoldBox title={`Last good list: ${old.session ? dgDay(old.session) : 'no date'} (not current)`} testid="dg-last-good">
              {() => <Part p={old} />}
            </CwFoldBox>
          ) : null}
          {d.notes.length || d.method_text ? (
            <CwFoldBox title={DG_WORDS.how} testid="dg-how">
              {() => <div className="cw-lines">{[...d.notes, d.method_text].map((n) => (n ? <p key={n}>{n}</p> : null))}</div>}
            </CwFoldBox>
          ) : null}
        </>
      )}
    </div>
  );
}

export function DailyGainers() {
  return (
    <section className="dg" aria-label={DG_TITLE}>
      <CwFoldBox title={DG_TITLE} testid="dg-section">{() => <Body />}</CwFoldBox>
    </section>
  );
}
