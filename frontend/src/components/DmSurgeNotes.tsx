/* 📝 Surge and breakout notes on the 🏎️ Dual Momentum tab (2026-12-20, spec dm_surge §3.6).
 *
 * Ajay 2026-12-20: "Add notes on the charts with pointers on when the bursts happened and why when there are huge
 * surges of 20 to 30% in a month or sometimes a week... like SLS had one recently and NTSK also".
 *
 * DmSurgeTileFold — one CLOSED fold under a DM tile, a SIBLING of PatternChart (the tile is one <Link>; an item's
 * source is a link of its own). The phone has no hover, so this fold is its reading surface for the notes.
 * DmSurgeBoardNote — the house study fold under the grid: how to read the notes, the sources on file, the counts.
 *
 * Every line printed here is SERVED (chart_maps/dm_surges.tile_block / board_block), verbatim. The items are grouped
 * by role in the order start → during → after; nothing else is sorted, counted, formatted or composed — the only words
 * this file owns are "more on file". A date that lines up is never proof of cause; the served caveat says so.
 * An invalid or empty block renders NOTHING. Display only, UNMEASURED.
 */
import { StudyNote } from './StudyNote';
import { safeHref } from '../lib/markdownLite';
import {
  DM_SURGE_ROLES, parseDmSurgeBoard, parseDmSurges, type DmSurgeItem, type DmSurgeRole, type DmSurgeRun,
} from '../lib/dmSurges';
import '../styles/dmSurgeNotes.css';

function Item({ it }: { it: DmSurgeItem }) {
  const href = safeHref(it.url);
  return (
    <li className={`cm-dm-surge-item cm-dm-surge-item-${it.role}`} data-testid={`cm-dm-surge-item-${it.role}`}>
      {href ? <a href={href} target="_blank" rel="noopener noreferrer">{it.text}</a> : it.text}
    </li>
  );
}

function More({ n, role }: { n: number; role: DmSurgeRole }) {
  if (!(n > 0)) return null;
  return <p className="cm-dim cm-dm-surge-more" data-testid={`cm-dm-surge-more-${role}`}>+{n} more on file</p>;
}

function RoleLine({ text, role }: { text?: string; role: DmSurgeRole }) {
  return text ? <p className="cm-dm-surge-role-line" data-testid={`cm-dm-surge-line-${role}`}>{text}</p> : null;
}

function FullRun({ run }: { run: DmSurgeRun }) {
  const items = run.items || [];
  const more = run.items_more || { start: 0, during: 0, after: 0 };
  return (
    <div className="cm-dm-surge-run" data-testid="cm-dm-surge-run" data-date={run.date}>
      {run.head ? <p className="cm-dm-surge-head" data-testid="cm-dm-surge-head">{run.head}</p> : null}
      {DM_SURGE_ROLES.map((role) => {
        const mine = items.filter((it) => it.role === role);
        return (
          <div key={role} className="cm-dm-surge-role" data-role={role}>
            {role === 'start' ? <RoleLine text={run.start_line} role={role} /> : null}
            {role === 'during' ? <RoleLine text={run.during_line} role={role} /> : null}
            {mine.length ? (
              <ul className="cm-dm-surge-items">
                {mine.map((it, k) => <Item key={`${it.date}-${k}`} it={it} />)}
              </ul>
            ) : null}
            <More n={more[role]} role={role} />
          </div>
        );
      })}
      {run.group_line ? <p className="cm-dim" data-testid="cm-dm-surge-group">{run.group_line}</p> : null}
      {run.gaps_line ? <p className="cm-dim" data-testid="cm-dm-surge-gaps">{run.gaps_line}</p> : null}
    </div>
  );
}

export function DmSurgeTileFold({ block }: { block: unknown }) {
  const b = parseDmSurges(block);
  if (!b || (!b.runs_line && !b.breakouts_line)) return null;
  const full = b.runs.filter((r) => r.in_window);
  const older = b.runs.filter((r) => !r.in_window);
  return (
    <details className="cm-dm-surge-fold" data-testid="cm-dm-surge-fold">
      <summary>
        {b.runs_line ? <span className="cm-dm-surge-sum" data-testid="cm-dm-surge-runs-line">{b.runs_line}</span> : null}
        {b.breakouts_line
          ? <span className="cm-dm-surge-sum" data-testid="cm-dm-surge-breakouts-line">{b.breakouts_line}</span>
          : null}
      </summary>
      {full.map((r) => <FullRun key={r.date} run={r} />)}
      {older.length ? (
        <ul className="cm-dm-surge-older" data-testid="cm-dm-surge-older">
          {older.map((r) => (
            <li key={r.date} data-testid="cm-dm-surge-older-run">
              {r.head}
              {r.word ? <span className="cm-dm-surge-word"> {r.word}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {b.breakouts.length ? (
        <ul className="cm-dm-surge-breakouts" data-testid="cm-dm-surge-breakouts">
          {b.breakouts.filter((x) => !!x.text).map((x) => <li key={x.date}>{x.text}</li>)}
        </ul>
      ) : null}
      {b.window_note ? <p className="cm-dim" data-testid="cm-dm-surge-window-note">{b.window_note}</p> : null}
      {b.caveat ? <p className="cm-dim" data-testid="cm-dm-surge-caveat">{b.caveat}</p> : null}
    </details>
  );
}

export function DmSurgeBoardNote({ block }: { block: unknown }) {
  const b = parseDmSurgeBoard(block);
  if (!b) return null;
  return (
    <StudyNote id="dm-surge-notes" testId="cm-dm-surge-board" className="cm-dm-surge-board"
               headline={b.headline} defaultOpen={false}>
      <ul className="cm-dm-surge-board-lines" data-testid="cm-dm-surge-board-lines">
        {b.lines.map((l, i) => <li key={i}>{l}</li>)}
      </ul>
      {b.sources_line ? <p className="cm-dim" data-testid="cm-dm-surge-board-sources">{b.sources_line}</p> : null}
      {b.counts_line ? <p className="cm-dim" data-testid="cm-dm-surge-board-counts">{b.counts_line}</p> : null}
    </StudyNote>
  );
}

export default DmSurgeTileFold;
