/* LukModifiedStudy — the "Study cases" view of the LUK-MODIFIED tab (2026-12-31, spec §3). Cases picked by the study's own
 * rule, failures first. The chart stops at the signal date; what came next shows only after "Reveal 20 sessions", and only
 * here. Before that the page prints no exit, no entry fill and no result. */
import { useEffect, useMemo, useState } from 'react';
import { SymbolLink } from './SymbolLink';
import type { CmLine } from '../lib/chartMaps';
import { isLkmChart, LKM_BUCKETS, lkmArmVariant, lkmCasesInOrder, lkmStoredWords, price, signed, LKM_UNKNOWN, type LkmCase, type LkmStudy } from '../lib/lukModified';
import { lkmRequest } from '../lib/lukModifiedApi';
import { ChartNote, LkmBigChart, MarksButton, useLkmChart, useLkmMarks } from './LukModifiedChart';
import { Fold } from './LukModifiedFolds';
import { useFlipKeys } from '../hooks/useFlipKeys';

const idOf = (c: LkmCase) => `${c.bucket}|${c.arm}|${c.symbol}|${c.signal_date}`;

export function LukModifiedStudy() {
  const [study, setStudy] = useState<LkmStudy | null>(null);
  const [error, setError] = useState('');
  const [sel, setSel] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    lkmRequest<LkmStudy>('/study').then((s) => { if (active) setStudy(s); }, (e: Error) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, []);
  const cases = useMemo(() => lkmCasesInOrder(study?.cases ?? []), [study]);
  const cur = cases.find((c) => idOf(c) === sel) ?? cases[0] ?? null;
  const at = cur ? cases.indexOf(cur) : -1;
  useFlipKeys((d) => { const n = cases[at + d]; if (n) setSel(idOf(n)); }, cases.length > 0);

  if (error) return <p role="alert">{error}</p>;
  if (!study) return <p>Loading study cases…</p>;
  if (!study.available) return <p data-testid="lkm-study-none">Study not copied yet.</p>;
  if (!cur) return <><p>The study has no cases.</p><MeasuredFold measured={study.measured} /></>;
  return (
    <><p className="lkm-dim" data-testid="lkm-stored">{lkmStoredWords(cases)}</p>
    <div className="lkm-book" data-testid="lkm-study">
      <section className="lkm-pane lkm-buckets" aria-label="Study cases">
        {LKM_BUCKETS.map((b) => (
          <div key={b.key} className="lkm-bucket" data-testid={`lkm-bucket-${b.key}`}>
            <h3>{b.label}</h3>
            {cases.filter((c) => c.bucket === b.key).map((c) => (
              <div key={idOf(c)} className={`lkm-case${c === cur ? ' is-on' : ''}${c.stored === false ? ' lkm-case--off' : ''}`}>
                <b><SymbolLink symbol={c.symbol} /></b>
                <button type="button" className="lkm-pick" aria-pressed={c === cur} onClick={() => setSel(idOf(c))}
                        aria-label={`Show the ${c.symbol} case of ${c.signal_date}${c.stored === false ? ', no stored bars' : ''}`}>{c.signal_date}<small>{c.arm}</small></button>
              </div>
            ))}
          </div>
        ))}
      </section>
      <StudyCase key={idOf(cur)} c={cur} />
    </div>
      <Fold label="ⓘ Case prices" testid="lkm-case-prices">
        <p>Prices as printed then; a later split moves the candles, so a case&rsquo;s entry and stop may sit off them.</p>
      </Fold>
      <MeasuredFold measured={study.measured} />
    </>
  );
}

/** The study's measured file, as it is: its own top-level names beside their numbers and words. What is nested is not shown. */
function MeasuredFold({ measured }: { measured: LkmStudy['measured'] }) {
  const pairs = measured && !Array.isArray(measured)
    ? Object.entries(measured).filter(([, v]) => typeof v === 'string' || (typeof v === 'number' && Number.isFinite(v))) : [];
  if (!pairs.length) return null;
  return (
    <Fold label="Measured" testid="lkm-measured">
      <div className="lkm-read"><dl data-testid="lkm-measured-list">{pairs.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v)}</dd></div>)}</dl></div>
    </Fold>
  );
}

/** One case. Keyed by the case, so a new one always starts unrevealed. */
function StudyCase({ c }: { c: LkmCase }) {
  const [shown, setShown] = useState(false);
  const [zoom, setZoom] = useState(false);
  const [allMarks, flipMarks] = useLkmMarks();
  const variant = lkmArmVariant(c.arm);
  const { data, error, again } = useLkmChart(`study|${c.symbol}|${c.signal_date}|${variant ?? ''}`,
    `/study/chart/${encodeURIComponent(c.symbol)}?signal_date=${encodeURIComponent(c.signal_date)}${variant ? `&variant=${variant}` : ''}`);
  const chart = isLkmChart(data) ? data : null;
  const after = shown ? chart?.after : undefined;
  const curvesAfter = shown ? chart?.curves_after : undefined;
  const stop = useMemo(() => ({ price: c.stop, label: 'STOP' }), [c.stop]);
  const entry = useMemo<CmLine[] | undefined>(() => (shown && c.entry != null ? [{ price: c.entry, label: `ENTRY ${price(c.entry)}`, tone: 'buy' }] : undefined),
    [shown, c.entry]);
  const signal = useMemo(() => [{ date: c.signal_date, word: 'Signal' }], [c.signal_date]);
  return (
    <section className="lkm-pane" aria-label="Chart">
      <h2 className="lkm-title"><SymbolLink symbol={c.symbol} /> <small>signal {c.signal_date} · {c.arm}</small></h2>
      <div className="lkm-line" role="group" aria-label="Chart view">
        <button type="button" className={`ggw-btn${zoom ? '' : ' is-on'}`} aria-pressed={!zoom} onClick={() => setZoom(false)}>1Y · D</button>
        <button type="button" className={`ggw-btn${zoom ? ' is-on' : ''}`} aria-pressed={zoom} onClick={() => setZoom(true)}>Zoom 80</button>
        <MarksButton on={allMarks} onToggle={flipMarks} />
        <button type="button" className={`ggw-btn${shown ? ' is-on' : ''}`} aria-pressed={shown} disabled={!chart}
                data-testid="lkm-reveal" onClick={() => setShown((v) => !v)}>{shown ? 'Hide 20 sessions' : 'Reveal 20 sessions'}</button>
      </div>
      {chart ? <LkmBigChart chart={chart} zoom={zoom} line={stop} extraLines={entry} after={after} curvesAfter={curvesAfter} extraMarkers={signal} allMarks={allMarks} />
        : <ChartNote data={data} error={error} onAgain={again} />}
      {shown ? (
        <p className="lkm-result" data-testid="lkm-result">
          <b>Result {signed(c.r_net, 2, ' R')}</b> after costs. In at {price(c.entry)} on {c.entry_date ?? LKM_UNKNOWN}, out at {price(c.exit)} on
          {' '}{c.exit_date ?? LKM_UNKNOWN}, stop {price(c.stop)}.
        </p>
      ) : null}
    </section>
  );
}
