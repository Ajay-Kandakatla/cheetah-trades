/* IpStatus — what the market-wide scan covered and, when there are no cards, exactly why (2026-12-31). Not run, still
 * running, incomplete, unavailable and a clean zero are five different facts and never share a sentence. */
import { IP_DASH, IP_SETUPS, ipCoverage, ipInt, type IpResult, type IpRunState, type IpSetup } from '../lib/intradayPatterns';

const raw = (v: number | null) => (v == null ? IP_DASH : String(v));
const sentence = (s: string) => (/[.!?]$/.test(s) ? s : `${s}.`);
const nameOf = (setup: IpSetup) => IP_SETUPS.find(([k]) => k === setup)![1];

/** The coverage strip; nothing before a first run. */
export function IpCoverageStrip({ run, word }: { run: IpResult; word: string }) {
  const c = ipCoverage(run);
  const cut = run.as_of ? new Date(run.as_of) : null;
  const cutText = cut && Number.isFinite(cut.getTime()) ? `${cut.toLocaleString('en-US', { timeZone: 'America/Chicago' })} CT` : IP_DASH;
  const attempted = `${raw(c.attempted)} / ${raw(c.total)} attempted`;
  return (
    <div className="ip-coverage" data-testid="ip-coverage">
      <div className="ip-bar" role="progressbar" aria-label="Scan coverage" aria-valuemin={0} aria-valuemax={c.total ?? undefined}
           aria-valuenow={c.pct == null ? undefined : c.attempted!} aria-valuetext={attempted}>
        <span className="ip-bar-fill" style={{ width: `${c.pct ?? 0}%` }} />
      </div>
      <div className="ip-chips-row">
        <b className="ggw-chip ip-run" data-run={run.status} data-testid="ip-run-word">{word}</b>
        <span className="ggw-line">{attempted}</span>
        <span className="ggw-chip">{`Read: ${raw(c.read)}`}</span>
        <span className="ggw-chip">{`No bars: ${raw(c.noBars)}`}</span>
        <span className="ggw-chip">{`No prior history: ${raw(c.noPrior)}`}</span>
        <span className={`ggw-chip${c.failed ? ' ggw-warn' : ''}`}>{`Failed: ${raw(c.failed)}`}</span>
        <span className="ggw-line">{`${run.session || IP_DASH} session · scan cutoff ${cutText}`}</span>
      </div>
      <p className="ggw-line">Snapshots of closed bars, not live quotes</p>
    </div>
  );
}

export const IP_RUN_WORD: Readonly<Record<IpRunState, string>> = {
  loading: 'Loading', unavailable: 'Unknown state', not_run: 'Not run', running: 'Running', complete: 'Complete', partial: 'Partial',
  interrupted: 'Interrupted', failed: 'Failed',
};

/** The one message block of the current state, or null when the cards speak for themselves. */
export function IpStateBlock({ state, zeroHits, setup, result, error, cards, stopped }: {
  state: IpRunState; zeroHits: boolean; setup: IpSetup; result: IpResult | null; error: string; cards: number;
  /** A read failed while the scan runs, which ends the 5-second re-reads. */
  stopped: boolean;
}) {
  const name = nameOf(setup);
  if (state === 'unavailable') {
    return (
      <p className="ip-state" data-state="unavailable" role="alert">
        {error ? sentence(error) : 'The scan reported a state this page does not know.'}
        {cards ? ' The cards below are the last good read and may be out of date.' : ' Scan results are unavailable, which is not the same as no patterns.'}
        {stopped ? ' Auto-refresh stopped. Press Refresh.' : ''}
      </p>
    );
  }
  if (state === 'loading') return <p className="ip-state" data-state="loading" role="status">Loading scan status…</p>;
  if (state === 'not_run') {
    return <p className="ip-state" data-state="not_run" role="status">No scan yet. Select Scan all stocks to start a background market-wide sweep.</p>;
  }
  if (cards) return null;
  if (state === 'running') {
    return <p className="ip-state" data-state="running" role="status">{`Still scanning. No ${name} rows yet.`}</p>;
  }
  const c = ipCoverage(result);
  if (!zeroHits) return <p className="ip-state" data-state="no_rows" role="status">No rows were returned for this page.</p>;
  const line = `No ${name} patterns in ${ipInt(c.read)} names read.`;
  if (state === 'complete') return <p className="ip-state" data-state="zero" role="status">{line}</p>;
  return (
    <p className="ip-state" data-state={`zero_${state}`} role="status">
      {`${line} Coverage was incomplete (${IP_RUN_WORD[state].toLowerCase()}: ${raw(c.attempted)} / ${raw(c.total)} attempted, ${raw(c.failed)} failed, ${raw(c.noPrior)} without prior history), so this is not a clean zero.`}
    </p>
  );
}
