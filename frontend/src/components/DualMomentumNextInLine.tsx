/* ⏭️ Next in line on the 🏎️ Dual Momentum tab (2026-12-19, spec dmnext §3.6).
 *
 * Ajay 2026-12-19, "for 2 Yes": the names ranked just below the top 80 on the same Dual Momentum ranking, shown as a
 * separate fold under the list, closed by default. A FACT list, never a signal: it changes no gate, sort, push or alert.
 *
 * The house fold for a measured study's verdict (StudyNote): the served headline (it carries the verdict) stays visible;
 * the served lines, limits, sessions note and the table fold. Everything printed here is served text, verbatim and in
 * served order — this component sorts nothing, formats no number and writes no sentence of its own.
 * An invalid or empty block renders NOTHING (parseDmNext → null): absent, never an empty-looking fold.
 */
import { ServedLink } from './SymbolLink';
import { StudyNote } from './StudyNote';
import { ggHref } from '../lib/gajjala';
import { parseDmNext, type CmDmNextRow } from '../lib/dmNextInLine';
import '../styles/dmNextInLine.css';

function Row({ r, testId }: { r: CmDmNextRow; testId: string }) {
  const href = ggHref(r.href);
  return (
    <tr data-testid={testId} className={r.on_list ? 'cm-dm-next-onlist' : undefined}>
      <td className="cm-dm-next-num">{r.rank_text}</td>
      <td className="cm-dm-next-sym">
        {href ? <ServedLink href={href}>{r.symbol}</ServedLink> : <span>{r.symbol}</span>}
        {r.name && r.name !== r.symbol ? <span className="cm-dim cm-dm-next-name"> {r.name}</span> : null}
      </td>
      <td className="cm-dm-next-num">{r.return_12m_text}</td>
      <td className="cm-dm-next-num">{r.sessions_text}</td>
    </tr>
  );
}

export default function DualMomentumNextInLine({ block }: { block: unknown }) {
  const b = parseDmNext(block);
  if (!b) return null;
  return (
    <StudyNote id="dm-next-in-line" testId="cm-dm-next" className="cm-dm-next"
               headline={b.headline} defaultOpen={false}>
      <ul className="cm-dm-next-lines" data-testid="cm-dm-next-lines">
        {b.lines.map((l, i) => <li key={i}>{l}</li>)}
      </ul>
      {b.limits ? <p className="cm-dim" data-testid="cm-dm-next-limits">{b.limits}</p> : null}
      {b.sessions_note ? (
        <p className="cm-dim" data-testid="cm-dm-next-sessions-note">{b.sessions_note}</p>
      ) : null}
      <div className="cm-dm-next-wrap">
        <table className="cm-dm-next-table" data-testid="cm-dm-next-table">
          {b.columns.length ? (
            <thead>
              <tr>{b.columns.map((c) => <th key={c.key} scope="col">{c.label}</th>)}</tr>
            </thead>
          ) : null}
          <tbody>
            {/* 2026-12-22: ranks 1..80 first (served `top_rows`), then a divider, then the band — all served text */}
            {b.top_rows.length && b.top_divider ? (
              <tr className="cm-dm-next-divider" data-testid="cm-dm-next-top-divider">
                <td colSpan={4}>{b.top_divider}</td>
              </tr>
            ) : null}
            {b.top_rows.map((r, i) => <Row key={`t${i}-${r.symbol}`} r={r} testId={`cm-dm-next-top-${r.symbol}`} />)}
            {b.top_rows.length && b.band_divider ? (
              <tr className="cm-dm-next-divider" data-testid="cm-dm-next-band-divider">
                <td colSpan={4}>{b.band_divider}</td>
              </tr>
            ) : null}
            {b.rows.map((r, i) => <Row key={`${i}-${r.symbol}`} r={r} testId={`cm-dm-next-row-${r.symbol}`} />)}
          </tbody>
        </table>
      </div>
    </StudyNote>
  );
}
