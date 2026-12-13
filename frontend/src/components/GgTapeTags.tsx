/* 🏷 GG tape + premarket tags on 🚩 cards and 👀 Watch tiles (2026-12-10, spec tapetags §3.7 + spec tapetap §3.7 rev 2,
 * WP fe-tags).
 *
 * Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags".
 *
 * INFO ONLY — never a filter, sort, gate, push or alert. Served text only: chip text, hover title, ⓘ lines, reasons and
 * notes are the server's words (lib/ggTapeTags.ts reads them); GG_TAPE_WORDS are the three words that print before
 * anything is served. 🅿️ is the ONLY chip outside the fold; the five tape tags are read ON TAP (useGgTapeRead):
 *   head   — the 👀 compact head: the 🅿️ chip only.
 *   drawer — inside the ⋯ drawer: the FOLD only. `open` false → true asks for the tape; mounted already open (the ⤢
 *            view) asks NOTHING — there the tape is read on one tap of "Read tape".
 *   card   — a 🚩 card / 👀 non-compact tile: 🅿️ + one ⓘ button; opening it asks for the tape and shows the fold inline.
 * The fold: the 🅿️ lines (or its reason) · "reading the tape…" while asked · the read (same session only [C2]): the tape
 * chips in the served order, every line, the notes, the as-of line · the served reason when not read · "Read tape".
 * Nothing to print → null (no empty box).
 * 🅿️ # (2026-12-13, spec ptag §3.4): the 🅿️ chip carries `data-gg-tt-count` when a count is served (≥ 2); its text stays
 * the served text ("🅿️ 42% #3") and the fold prints the served count line as the last served line — nothing joined here. */
import { useEffect, useRef, useState } from 'react';
import { useGgTapeTags } from '../hooks/useGgTapeTags';
import { useGgTapeRead, type GgTapeReadHit } from '../hooks/useGgTapeRead';
import {
  GG_TAPE_WORDS, ggTapeAgeText, ggTapeAsOfLine, ggTapeChips, ggTapePmChip,
  type GgTapeChip, type GgTapeRow,
} from '../lib/ggTapeTags';
import '../styles/ggTapeTags.css';

const INFO_MARK = 'ⓘ';

export type GgTapeForm = 'head' | 'drawer' | 'card';

type Stale = { on: boolean; age: string | null };

function Chip({ c, stale, testid, base }: { c: GgTapeChip; stale: Stale; testid: string; base: string }) {
  const cls = [base, 'gg-tt-chip', c.tone === 'buy' ? 'gg-tt--buy' : '', c.tone === 'sell' ? 'gg-tt--sell' : '',
               c.tape && stale.on ? 'gg-tt--stale' : ''].filter(Boolean).join(' ');
  const text = c.tape && stale.on && stale.age ? `${c.text} · ${stale.age}` : c.text;
  return (
    <span className={cls} title={c.title ?? undefined} data-gg-tt-key={c.key} data-gg-tt-count={c.count ?? undefined}
          data-testid={`${testid}-chip-${c.key}`}>
      {text}
    </span>
  );
}

/** [C7] The ONLY stale path: the held read's own read_at + stale_after_sec + live. */
function staleOf(read: GgTapeReadHit): Stale {
  const age = read.tape ? ggTapeAgeText(read.tape.read_at, Date.now() / 1000, read.staleAfterSec, read.live) : null;
  return { on: age != null, age };
}

function Fold({ row, read, testid, chipBase }: { row: GgTapeRow; read: GgTapeReadHit; testid: string; chipBase: string }) {
  const stale = staleOf(read);
  const tape = read.tape;
  const chips = ggTapeChips(tape);
  const asOf = ggTapeAsOfLine(tape, read.live);
  return (
    <div className="gg-tt-fold" data-testid={`${testid}-fold`}>
      {row.pm && row.pm.lines.length ? (
        <div className="gg-tt-item" data-gg-tt-key="pm">
          {row.pm.lines.map((s, i) => <p key={i} className="gg-tt-line">{s}</p>)}
        </div>
      ) : null}
      {!row.pm && row.pm_why ? <p className="gg-tt-line gg-tt-why" data-testid={`${testid}-why`}>{row.pm_why}</p> : null}
      {read.phase === 'loading' ? (
        <p className="gg-tt-line gg-tt-loading" data-testid={`${testid}-tape-loading`}>{GG_TAPE_WORDS.loading}</p>
      ) : null}
      {tape && chips.length ? (
        <div className="gg-tt-chips">
          {chips.map((c) => <Chip key={c.key} c={c} stale={stale} testid={testid} base={chipBase} />)}
        </div>
      ) : null}
      {(tape?.tags ?? []).filter((t) => t.lines.length).map((t) => (
        <div key={t.key} className="gg-tt-item" data-gg-tt-key={t.key}>
          {t.lines.map((s, i) => <p key={i} className="gg-tt-line">{s}</p>)}
        </div>
      ))}
      {(tape?.notes ?? []).map((s, i) => (
        <p key={`n${i}`} className="gg-tt-line gg-tt-note" data-testid={`${testid}-note`}>{s}</p>
      ))}
      {asOf ? <p className="gg-tt-line gg-tt-asof" data-testid={`${testid}-asof`}>{asOf}</p> : null}
      {read.phase === 'unread' && read.why ? (
        <p className="gg-tt-line gg-tt-why" data-testid={`${testid}-tape-why`}>{read.why}</p>
      ) : null}
      {read.phase !== 'loading' ? (
        <button type="button" className="gg-tt-read" data-testid={`${testid}-tape-read`} onClick={read.ask}>
          {GG_TAPE_WORDS.read}
        </button>
      ) : null}
    </div>
  );
}

export function GgTapeTags({ symbol, form, testid, open }:
  { symbol: string; form: GgTapeForm; testid?: string; open?: boolean }) {
  const { row, session } = useGgTapeTags(symbol);
  const read = useGgTapeRead(symbol, session);
  const [cardOpen, setCardOpen] = useState(false);
  /* drawer: ask on a false → true edge of `open` only; the value at mount is the starting edge (mounted open asks
   * nothing). */
  const wasOpen = useRef(open === true);
  const { ask } = read;
  useEffect(() => {
    const now = open === true;
    if (form === 'drawer' && now && !wasOpen.current && row) ask();
    wasOpen.current = now;
  }, [open, form, row, ask]);

  if (!row) return null;
  const tid = testid ?? `gg-tt-${(symbol || '').toUpperCase()}`;
  const pm = ggTapePmChip(row);
  const chipBase = form === 'card' ? 'cm-badge' : 'ggw-chip';
  const noStale: Stale = { on: false, age: null };

  if (form === 'head') {
    if (!pm) return null;
    return (
      <span className="gg-tt gg-tt--head" data-testid={tid}>
        <Chip c={pm} stale={noStale} testid={tid} base={chipBase} />
      </span>
    );
  }

  if (form === 'drawer') {
    return (
      <div className="ggw-drawer-row gg-tt gg-tt--drawer" data-testid={tid}>
        <Fold row={row} read={read} testid={tid} chipBase={chipBase} />
      </div>
    );
  }

  const onInfo = () => {
    const next = !cardOpen;
    setCardOpen(next);
    if (next) ask();
  };
  return (
    <div className="gg-tt gg-tt--card" data-testid={tid}>
      {pm ? <Chip c={pm} stale={noStale} testid={tid} base={chipBase} /> : null}
      <button type="button" className="gg-tt-info" aria-expanded={cardOpen} data-testid={`${tid}-info`} onClick={onInfo}>
        {INFO_MARK}
      </button>
      {cardOpen ? <Fold row={row} read={read} testid={tid} chipBase={chipBase} /> : null}
    </div>
  );
}

export default GgTapeTags;
