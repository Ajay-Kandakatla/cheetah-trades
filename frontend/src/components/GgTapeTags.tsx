/* 🏷 GG tape + premarket tags on 🚩 cards and 👀 Watch tiles (2026-12-10, spec tapetags §3.7, WP fe-tags).
 *
 * Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags".
 *
 * INFO ONLY — never a filter, sort, gate, push or alert. Served text only: chip text, hover title, ⓘ lines, reasons and
 * notes are the server's words (lib/ggTapeTags.ts reads them). Three forms:
 *   head   — the 👀 compact head: the two landing chips (🅿️ ⚖️) only.
 *   drawer — inside the ⋯ drawer: the FOLD only (the other chips + every line + reasons + notes + as-of). Never 🅿️ / ⚖️:
 *            the ⤢ view shows the compact head AND the open drawer together.
 *   card   — a 🚩 card / 👀 non-compact tile: 🅿️ ⚖️ + one ⓘ button that opens the same fold inline.
 * Nothing to print → null (no empty box). */
import { useState } from 'react';
import { useGgTapeTags } from '../hooks/useGgTapeTags';
import {
  GG_TAPE_KEYS, GG_TAPE_VISIBLE, ggTapeAgeText, ggTapeAsOfLine, ggTapeVisible,
  type GgTapeChip, type GgTapeRow,
} from '../lib/ggTapeTags';
import '../styles/ggTapeTags.css';

const INFO_MARK = 'ⓘ';
const FOLD_KEYS: ReadonlyArray<string> = GG_TAPE_KEYS.filter((k) => !GG_TAPE_VISIBLE.includes(k));

export type GgTapeForm = 'head' | 'drawer' | 'card';

type Stale = { on: boolean; age: string | null };

function Chip({ c, stale, testid, base }: { c: GgTapeChip; stale: Stale; testid: string; base: string }) {
  const cls = [base, 'gg-tt-chip', c.tone === 'buy' ? 'gg-tt--buy' : '', c.tone === 'sell' ? 'gg-tt--sell' : '',
               c.tape && stale.on ? 'gg-tt--stale' : ''].filter(Boolean).join(' ');
  const text = c.tape && stale.on && stale.age ? `${c.text} · ${stale.age}` : c.text;
  return (
    <span className={cls} title={c.title ?? undefined} data-gg-tt-key={c.key} data-testid={`${testid}-chip-${c.key}`}>
      {text}
    </span>
  );
}

/** The fold body: the non-landing chips, then every served line (in the served order), the reasons, the notes and the
 *  as-of line. null when there is nothing in it. */
function foldParts(row: GgTapeRow, live: boolean) {
  const chips = ggTapeVisible(row, FOLD_KEYS);
  const groups: Array<{ key: string; lines: string[] }> = [];
  if (row.pm && row.pm.lines.length) groups.push({ key: 'pm', lines: row.pm.lines });
  for (const t of row.tape?.tags ?? []) if (t.lines.length) groups.push({ key: t.key, lines: t.lines });
  const reasons = [row.pm ? null : row.pm_why, row.tape ? null : row.tape_why].filter((s): s is string => !!s);
  const notes = row.tape?.notes ?? [];
  const asOf = ggTapeAsOfLine(row.tape, live);
  const empty = !chips.length && !groups.length && !reasons.length && !notes.length && !asOf;
  return { chips, groups, reasons, notes, asOf, empty };
}

function Fold({ row, live, stale, testid, chipBase }:
  { row: GgTapeRow; live: boolean; stale: Stale; testid: string; chipBase: string }) {
  const f = foldParts(row, live);
  if (f.empty) return null;
  return (
    <div className="gg-tt-fold" data-testid={`${testid}-fold`}>
      {f.chips.length ? (
        <div className="gg-tt-chips">
          {f.chips.map((c) => <Chip key={c.key} c={c} stale={stale} testid={testid} base={chipBase} />)}
        </div>
      ) : null}
      {f.groups.map((g) => (
        <div key={g.key} className="gg-tt-item" data-gg-tt-key={g.key}>
          {g.lines.map((s, i) => <p key={i} className="gg-tt-line">{s}</p>)}
        </div>
      ))}
      {f.reasons.map((s, i) => <p key={`r${i}`} className="gg-tt-line gg-tt-why" data-testid={`${testid}-why`}>{s}</p>)}
      {f.notes.map((s, i) => <p key={`n${i}`} className="gg-tt-line gg-tt-note" data-testid={`${testid}-note`}>{s}</p>)}
      {f.asOf ? <p className="gg-tt-line gg-tt-asof" data-testid={`${testid}-asof`}>{f.asOf}</p> : null}
    </div>
  );
}

export function GgTapeTags({ symbol, form, testid }: { symbol: string; form: GgTapeForm; testid?: string }) {
  const { row, live, staleAfterSec } = useGgTapeTags(symbol);
  const [open, setOpen] = useState(false);
  if (!row) return null;
  const tid = testid ?? `gg-tt-${(symbol || '').toUpperCase()}`;
  const age = ggTapeAgeText(row.tape?.read_at ?? null, Date.now() / 1000, staleAfterSec, live);
  const stale: Stale = { on: live && (row.tape?.stale === true || age != null), age };
  const landing = ggTapeVisible(row, GG_TAPE_VISIBLE);
  const chipBase = form === 'card' ? 'cm-badge' : 'ggw-chip';

  if (form === 'head') {
    if (!landing.length) return null;
    return (
      <span className="gg-tt gg-tt--head" data-testid={tid}>
        {landing.map((c) => <Chip key={c.key} c={c} stale={stale} testid={tid} base={chipBase} />)}
      </span>
    );
  }

  if (form === 'drawer') {
    if (foldParts(row, live).empty) return null;
    return (
      <div className="ggw-drawer-row gg-tt gg-tt--drawer" data-testid={tid}>
        <Fold row={row} live={live} stale={stale} testid={tid} chipBase={chipBase} />
      </div>
    );
  }

  const hasFold = !foldParts(row, live).empty;
  if (!landing.length && !hasFold) return null;
  return (
    <div className="gg-tt gg-tt--card" data-testid={tid}>
      {landing.map((c) => <Chip key={c.key} c={c} stale={stale} testid={tid} base={chipBase} />)}
      {hasFold ? (
        <button type="button" className="gg-tt-info" aria-expanded={open} data-testid={`${tid}-info`}
                onClick={() => setOpen((o) => !o)}>
          {INFO_MARK}
        </button>
      ) : null}
      {open && hasFold ? <Fold row={row} live={live} stale={stale} testid={tid} chipBase={chipBase} /> : null}
    </div>
  );
}

export default GgTapeTags;
