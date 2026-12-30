/* 📖 DepthBookSlot — the owner's "📖 Book" button and the order-book panel for the ⤢ chart (2026-11-29, spec l2book
 * rev 2 §3.11, WP fe-book).
 *
 * Ajay 2026-11-29: "Do we have any live order book to render something like this" · "Let's do IBKR with API please".
 * 🔴 OUTSIDE Gajjala's playbook (GG reads volume bars, not the book) — Ajay chose it anyway. DISPLAY ONLY: nothing
 * rings, gates, sorts or sizes on depth. UNMEASURED. READ-ONLY.
 *
 * The slot shape is the ▶ Rules model ({ button, panel, open }) plus `heat` = the 15-s store while the heat checkbox is
 * on. The CALLER passes `enabled` (the owner flag it already holds) — this file never reads the user itself (no fetch of its own). ONE book at a
 * time: stepping to another stock shows its button closed. The server stays the gate: a 404 turns the slot off for the
 * rest of the visit and prints nothing. Declutter rule: faults stay OUTSIDE the ⓘ fold (banner, notice, status words,
 * the row warning, the link line); explanations go INSIDE it (served honesty, served coverage, agg note, IBKR text).
 * 2026-12-08 (spec booklean rev 2, WP fe-lean): the two served Book lean sentences (what, honesty) join the fold.
 * 🔴 outside Gajjala, DISPLAY ONLY, UNMEASURED.
 * 2026-12-29 (spec shared-expand rev 2 §3.9): the panel prints its source (the real IBKR feed only) and the time of a
 * book that is no longer live; both outside the fold. `useDepthBookSlot(enabled, { release: true })` = the shared ⤢: it asks for
 * its IBKR slot back on close (🔒 off, lib/depthBook DEPTH_RELEASE_ON) and, on a 404, says owner only instead of vanishing.
 * 2026-12-30: beside the source, the price levels received per side, and an amber line when a side is one level or less.
 * With one argument everything is as before. The best bid / ask is never printed as depth. */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  DEPTH_FOLD_KEY, DEPTH_HEAT_LS, DEPTH_UI, depthLevelsText, depthSourceText, depthStaleText, depthThinText, type DepthBook, type DepthCol,
} from '../lib/depthBook';
import { useDepthBook, type DepthPhase } from '../hooks/useDepthBook';
import { DepthLadder } from './DepthLadder';
import { GgFoldBody, GgFoldToggle } from './GgFold';
import { usePhone } from './GajjalaWatchTile';
import '../styles/depthBook.css';

export type DepthBookSlot = { button: ReactNode; panel: ReactNode; open: boolean; heat?: { cols: ReadonlyArray<DepthCol> } };

function readHeat(): boolean {
  try { return localStorage.getItem(DEPTH_HEAT_LS) !== '0'; } catch { return true; }
}
function writeHeat(on: boolean): void {
  try { localStorage.setItem(DEPTH_HEAT_LS, on ? '1' : '0'); } catch { /* blocked storage — the choice holds for the visit */ }
}

export function DepthBookButton({ sym, open, onToggle }: { sym: string; open: boolean; onToggle: () => void }) {
  const title = open ? DEPTH_UI.closeTitle : DEPTH_UI.openTitle;
  return (
    <button type="button" className="ggw-btn depth-btn" data-testid={`depth-btn-${sym}`} title={title} aria-label={title}
            aria-expanded={open} onClick={onToggle}>
      {`${DEPTH_UI.glyph} ${DEPTH_UI.label}`}
    </button>
  );
}

const LINK: Partial<Record<DepthPhase, string>> = {
  failed: DEPTH_UI.failed, gaveUp: DEPTH_UI.gaveUp, reconnecting: DEPTH_UI.reconnecting,
  forbidden: DEPTH_UI.ownerOnly,
};

export function DepthBookPanel({ sym, book, notice, phase, last, heatOn, onHeat, onClose }: {
  sym: string; book: DepthBook | null; notice: string | null; phase: DepthPhase; last: number | null;
  heatOn: boolean; onHeat: (on: boolean) => void; onClose: () => void;
}) {
  const phone = usePhone();
  const link = LINK[phase] ?? null;
  const venues = book && book.venues_seen.length ? book.venues_seen : null;
  const status = book?.text ?? null;
  const source = depthSourceText(book);
  const stale = depthStaleText(book);
  const received = depthLevelsText(book);
  const thin = depthThinText(book);
  const hasLevels = !!book && (book.bids.length > 0 || book.asks.length > 0);
  const foldLines = [book?.honesty, book?.coverage, book?.agg?.note, book?.book_lean?.what, book?.book_lean?.honesty, book?.ib_text]
    .filter((t): t is string => !!t);
  return (
    <aside className="depth-panel" role="region" aria-label={`${DEPTH_UI.glyph} ${DEPTH_UI.label} · ${sym}`}
           data-testid={`depth-panel-${sym}`}>
      <div className="depth-panel-head">
        <span className="depth-title">{`${DEPTH_UI.glyph} ${DEPTH_UI.label} · ${sym}`}</span>
        {venues ? <span className="depth-venues" data-testid="depth-venues">{`${DEPTH_UI.venues}: ${venues.join(' · ')}`}</span> : null}
        <GgFoldToggle k={DEPTH_FOLD_KEY} testid="depth-fold-toggle" controls={`depth-fold-${sym}`} />
        <label className="depth-heat">
          <input type="checkbox" checked={heatOn} data-testid="depth-heat" onChange={(e) => onHeat(e.target.checked)} />
          {` ${DEPTH_UI.heat}`}
        </label>
        <button type="button" className="ggw-btn depth-close" data-testid={`depth-close-${sym}`} title={DEPTH_UI.closeTitle}
                aria-label={DEPTH_UI.closeTitle} onClick={onClose}>
          {DEPTH_UI.close}
        </button>
      </div>
      {book?.banner ? <p className="depth-banner" data-testid="depth-banner">{book.banner}</p> : null}
      {notice ? <p className="depth-line depth-notice" data-testid="depth-notice">{notice}</p> : null}
      {status || book?.venues_note ? (
        <p className="depth-line depth-text" data-testid="depth-text">
          {status}{status && book?.venues_note ? ' · ' : ''}{book?.venues_note ?? null}
        </p>
      ) : null}
      {stale ? <p className="depth-line depth-text" data-testid="depth-stale">{stale}</p> : null}
      {book?.sanity_note ? <p className="depth-warn" data-testid="depth-sanity">{book.sanity_note}</p> : null}
      {link ? <p className="depth-line depth-link" data-testid="depth-link">{link}</p> : null}
      {book && (hasLevels || !status) ? <DepthLadder book={book} last={last} phone={phone} /> : null}
      {book?.as_of_et ? <p className="depth-asof" data-testid="depth-asof">{book.as_of_et}</p> : null}
      {source ? <p className="depth-asof" data-testid="depth-source">{source}</p> : null}
      {received ? <p className="depth-asof" data-testid="depth-levels">{received}</p> : null}
      {thin ? <p className="depth-warn" data-testid="depth-thin">{thin}</p> : null}
      <GgFoldBody k={DEPTH_FOLD_KEY} id={`depth-fold-${sym}`} testid="depth-fold">
        {foldLines.map((t, i) => <p key={i} className="depth-line depth-fold-line">{t}</p>)}
      </GgFoldBody>
    </aside>
  );
}

/** The ⤢ view's book slot. `enabled` false (not the owner) → `slotOf` is undefined for every symbol and no depth route
 *  is ever asked. ONE open book at a time; a 404 turns the slot off for the rest of the visit.
 *  The book closes when he steps ◀ ▶ (spec §7 item 4) or closes the ⤢ view: every render records which symbols
 *  `slotOf` was asked for, and an effect closes the open book when its symbol was not asked this render — so a hidden
 *  book never keeps its stream (and the host's re-renders) running. */
export function useDepthBookSlot(enabled: boolean, opts?: { release?: boolean }): { slotOf: (sym: string, last: number | null) => DepthBookSlot | undefined } {
  const [openSym, setOpenSym] = useState<string | null>(null);
  const [openLast, setOpenLast] = useState<number | null>(null);
  const [off, setOff] = useState(false);
  const [heatOn, setHeatOn] = useState<boolean>(readHeat);
  const db = useDepthBook(enabled && !off ? openSym : null, openLast, opts);
  const shared = opts?.release === true;
  const forbidden = db.phase === 'forbidden';
  if (forbidden && !off) setOff(true);                   // the server said no: off for the rest of the visit
  const heat = useMemo(() => ({ cols: db.cols }), [db.cols]);
  const asked = useRef<Set<string>>(new Set());
  asked.current = new Set();                             // refilled by slotOf during this render
  useEffect(() => {                                      // no deps: checked after every commit of the host
    if (openSym !== null && !asked.current.has(openSym)) setOpenSym(null);
  });

  const close = useCallback(() => setOpenSym(null), []);
  const onHeat = useCallback((on: boolean) => { writeHeat(on); setHeatOn(on); }, []);

  const slotOf = (sym: string, last: number | null): DepthBookSlot | undefined => {
    asked.current.add(sym);
    const refused = off || forbidden;                    // Gajjala's ⤢: the button goes; the shared ⤢: it says why
    if (!enabled || (refused && !shared)) return undefined;
    const open = sym === openSym;
    const toggle = () => {
      if (open) { setOpenSym(null); return; }
      setOpenLast(typeof last === 'number' && Number.isFinite(last) ? last : null);
      setOpenSym(sym);
    };
    return {
      button: <DepthBookButton sym={sym} open={open} onToggle={toggle} />,
      panel: open ? (
        <DepthBookPanel sym={sym} book={db.book} notice={db.notice} phase={refused ? 'forbidden' : db.phase} last={last} heatOn={heatOn}
                        onHeat={onHeat} onClose={close} />
      ) : null,
      open,
      ...(open && heatOn && db.cols.length ? { heat } : {}),
    };
  };
  return { slotOf };
}
