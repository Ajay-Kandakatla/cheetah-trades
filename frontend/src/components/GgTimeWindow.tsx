/**
 * ⏰ GgTimeWindow (2026-11-24, ET clock strip 2026-12-09, NOW lead 2026-12-13) — on the 🚩 Gajjala page (and the 👀 Watch
 * head, mounted by the page) a compact strip: a live ET clock, then a NOW lead in every state it can know — the window
 * it is in with its range and an ends-in countdown (glowing), or that window plus GG's served no-trade chip, or the
 * served "no window" words (muted) — then the served closed / half-day marker, the NEXT tag with the next window's range
 * and a fixed-width countdown, the served fault text. Every sentence sits in the ⓘ fold. Study
 * eod-audits/research/2026-11-22_winner_time_of_day.
 *
 * Ajay 2026-11-24, verbatim: "can you add a reminder of that somwhere for me like radiating when we enter those timings".
 * Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
 * clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".
 * Ajay 2026-12-13, verbatim: "I need to know which winder we are in.. I don't understand 33% vs 9.5".
 *
 * The share on a tag is the share of winner days whose biggest burst BEGAN in that span, with the served multiple of the
 * average pace — not a win rate; the span's share of the clock is in the ⓘ fold. Unknown is not "no window": a stale
 * date, a fault or an unreadable served window → no NOW lead at all. No served block (first GET failed, wrong shape,
 * enabled false) → NOTHING. A failed refetch keeps the previous block (stale: clock, no NOW lead, no glow).
 * prefers-reduced-motion → a static highlight; the clock still updates. Not a live region (it changes every second).
 * Every word and number is served or comes from the lib; this file types none and no digit (source-guarded in
 * GgTimeWindow.test.tsx). It scrolls with its head — not pinned. Display only — never a gate, sort or filter.
 */
import { GgFoldBody, GgFoldToggle } from './GgFold';
import { useGgFold } from '../lib/ggFold';
import { dateKeyET } from '../lib/marketSession';
import {
  GG_CLOCK_TZ_LABEL, GG_TW_FOLD_KEY, etClock, foldLines, localClock, nextWindow, nonePieces, nowPieces, nowRead,
  nextPieces, quietNowPieces, quietPieces, type GgTwFoldLine, type GgTwNowRead, type GgTwPiece, type GgTimeWords,
} from '../lib/ggTimeWindows';
import { useGgTimeWindows } from '../hooks/useGgTimeWindows';
import '../styles/gajjala_time_window.css';

const REDUCE_QUERY = '(prefers-reduced-motion: reduce)';
const FOLD_ID = 'gg-clock-fold';

function reducedMotion(): boolean {
  try {
    return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      && window.matchMedia(REDUCE_QUERY).matches;
  } catch {
    return false;
  }
}

function servedText(v: unknown): v is string {
  return typeof v === 'string' && v.trim() !== '';
}

function Pieces({ pieces }: { pieces: GgTwPiece[] }) {
  return (
    <>
      {pieces.map((p, i) => (
        <span key={`${p.kind}-${i}`} className="gg-tw-piece" data-testid="gg-tw-piece" data-piece={p.kind}>
          {p.text}
          {p.cd !== undefined ? <>{' '}<span className="gg-tw-cd" data-testid="gg-tw-cd">{p.cd}</span></> : null}
        </span>
      ))}
    </>
  );
}

function Tag({ cls, testid, pieces }: { cls: string; testid: string; pieces: GgTwPiece[] }) {
  if (!pieces.length) return null;
  return <span className={`gg-tw-tag ${cls}`} data-testid={testid}><Pieces pieces={pieces} /></span>;
}

/** The NOW lead: the window it is in, that window + GG's ⏳ chip, or the served "no window" words; unknown → nothing. */
function NowLead({ read, words, now }: { read: GgTwNowRead | null; words: GgTimeWords | null; now: Date }) {
  if (!read) return null;
  if (read.kind === 'none') return <Tag cls="gg-tw-none" testid="gg-clock-none" pieces={nonePieces(words)} />;
  if (read.kind === 'window') return <Tag cls="gg-tw-now" testid="gg-clock-now" pieces={nowPieces(read.w, words, now)} />;
  return (
    <>
      <Tag cls="gg-tw-now" testid="gg-clock-now" pieces={quietNowPieces(read.w, words)} />
      <Tag cls="gg-tw-quiet" testid="gg-clock-quiet" pieces={quietPieces(read.w, read.q, words, now)} />
    </>
  );
}

const LINE: Record<GgTwFoldLine['kind'], { cls: string; testid: string }> = {
  text: { cls: 'gg-tw-text', testid: 'gg-time-window-text' },
  clock: { cls: 'gg-tw-src gg-tw-clocktxt', testid: 'gg-clock-clocktxt' },
  caveat: { cls: 'gg-tw-src gg-tw-caveat', testid: 'gg-clock-caveat' },
  cost: { cls: 'gg-tw-src gg-tw-cost', testid: 'gg-clock-cost' },
  src: { cls: 'gg-tw-src', testid: 'gg-time-window-src' },
};

export function GgTimeWindow({ enabled = true }: { enabled?: boolean } = {}) {
  const { block, active, now } = useGgTimeWindows(enabled);
  const fold = useGgFold(GG_TW_FOLD_KEY);
  if (!enabled || !block) return null;

  const fault = block.state === 'fault';
  const today = block.date === dateKeyET(now);
  const words = block.words ?? null;
  const read = fault ? null : nowRead(block, now);
  const next = !fault && !active ? nextWindow(block, now) : null;
  const lines = fault ? [] : foldLines(block);
  const dayText = !fault && today && servedText(block.day_text) ? block.day_text : null;
  const local = localClock(now);
  const still = active ? reducedMotion() : false;
  const state = fault ? 'fault' : active ? 'now' : next ? 'next' : 'idle';

  const cls = ['gg-tw'];
  if (active) cls.push('gg-tw-on', still ? 'gg-tw-static' : 'gg-tw-glow');
  if (fold.open && lines.length) cls.push('gg-tw-open');

  return (
    <div className={cls.join(' ')} data-testid="gg-time-window" data-state={state}
         data-window={(active ?? next?.w)?.key} data-motion={active ? (still ? 'reduce' : 'glow') : undefined}
         data-now={read?.kind}>
      <span className="gg-tw-row">
        <time className="gg-tw-clock" data-testid="gg-clock-et" aria-live="off">{`${etClock(now)} ${GG_CLOCK_TZ_LABEL}`}</time>
        {local ? <span className="gg-tw-local" data-testid="gg-clock-local">{local}</span> : null}
        <NowLead read={read} words={words} now={now} />
        {dayText ? <span className="gg-tw-tag gg-tw-day" data-testid="gg-clock-day">{dayText}</span> : null}
        {next ? <Tag cls="gg-tw-next" testid="gg-clock-next" pieces={nextPieces(next, words, now)} /> : null}
        {fault && servedText(block.fault_text)
          ? <span className="gg-tw-tag gg-tw-fault" data-testid="gg-clock-fault">{block.fault_text}</span> : null}
        {lines.length ? <GgFoldToggle k={GG_TW_FOLD_KEY} testid="gg-clock-fold-toggle" controls={FOLD_ID} /> : null}
      </span>
      {lines.length ? (
        <GgFoldBody k={GG_TW_FOLD_KEY} id={FOLD_ID} testid={FOLD_ID}>
          {lines.map((l, i) => (
            <span key={`${l.kind}-${i}`} className={LINE[l.kind].cls} data-testid={LINE[l.kind].testid}>{l.text}</span>
          ))}
        </GgFoldBody>
      ) : null}
    </div>
  );
}

export default GgTimeWindow;
