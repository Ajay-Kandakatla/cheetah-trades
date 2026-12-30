/* GgwFramesMenu — 👀 Gajjala's Watch: the frames dropdown (2026-11-27, spec watch5m rev 2 §3.3, WP lib-frames).
 * Ajay: "Give me a drop down or multi select like button to toggle 1 mins and 15 mins 5 mins by default..".
 *
 * One button (the on-frames' SERVED labels + ▾) opens a small group of checkboxes, one per served frame, then the
 * "Average volume line" opt-in (his "not sure what the line on volume is its blocking my story.."). Mounted on the board
 * head and inside ⤢, each with its own choice. The ticks are ggwFramesOn(options, on): a stored frame that is not served
 * never shows ticked. The only frame still on is disabled (one frame always stays on). Not a <details> (the board already
 * has two). Stays open across ticks; closes on the button, a pointerdown outside, or Escape — Escape is caught on
 * `document` in the CAPTURE phase and stopped, so it closes this menu, not ⤢ (GgwStretch listens in the bubble phase).
 * Every word is a served label or a GGW_FRAMES_WORDS control word.
 *
 * 🚩 2026-11-28 (spec gg5m rev 2 §3.4, WP engine — Ajay: "Make the same checkboxs in expand for other times"): one opt-in
 * `extra` for the card ⤢ — frames that view draws BEYOND the choice show ticked + disabled with their own hover. Absent
 * (the Watch) → today's DOM exactly.
 *
 * 📊 2026-11-29 (spec vprofile §3.5, WP fe — Ajay: "Can you draw me a volume profile with Delta please on our charts in
 * watch list …"): one opt-in `vprofile` (the 👀 Watch board and its ⤢) → a "📊 Volume profile" checkbox after the average
 * line. Absent (the 🚩 cards, GgCardView) → today's DOM exactly. 2026-12-15 (spec aplusvp): the 🅰️ Past A+ card board and
 * its ⤢ pass it too, with their own hover `title`.
 *
 * 📍 2026-12-02 (spec pblines rev 5 §3.4, WP fe-ui — Ajay: "...add good potential entry lines on these watch lists.. Like
 * after pull backs like now line vs Better entries based on the AMD or ICT type of logic please"): one opt-in `pbLines`
 * → a checkbox after 📊 whose label and hover are the SERVED pb_toggle words. Absent → today's DOM exactly.
 *
 * 〰️ 2026-12-28 (ema-overlay spec_all_charts rev 2 §3.4): one opt-in `emas` → three checkboxes (EMA 9 / 21 / 50) under the
 * average line, one choice for every Gajjala chart. The caller passes it only while the House chart is drawn: the TV-style
 * chart has its own indicator menu. `notes` (the card ⤢ only) = the late starts, one line each. Absent → today's DOM.
 *
 * 2026-12-30: one opt-in `tv` (the 👀 Watch ⤢ while the TV-style chart is drawn) — that chart has its own frame, so the
 * button names no House frame ("1-min" over a 5m chart) and the frame ticks are hidden. Absent / false → today's DOM. */
import { useEffect, useRef, useState } from 'react';
import { GGW_FRAMES_WORDS, ggwFramesOn, ggwVolAvgTitle } from '../lib/ggwFrames';
import { GGW_VPROFILE_WORDS } from '../lib/ggwVProfile';
import { EMA_TRIO } from '../lib/emaTrio';
import type { EmaOverlayCtl } from '../hooks/useEmaOverlay';
import { DailyRangeCheck } from './DailyRange';   // 2026-12-30 (spec atr9-adr9 §3.6)
import '../styles/ggwFrames.css';
import '../styles/emaLegend.css';

export function GgwFramesMenu(p: {
  /** SERVED labels ("1-min", "5-min", "15-min"). */
  options: ReadonlyArray<{ tf: string; label: string }>;
  /** The RAW choice; ticks = ggwFramesOn(options tfs, on). */
  on: ReadonlyArray<string>;
  onToggle: (tf: string) => void;
  volAvg: boolean; onVolAvg: () => void;
  /** GGW_FRAMES_WORDS.boardTitle | stretchTitle */
  title: string;
  /** 'ggw-frames' (board) | 'ggw-sframes' (⤢) */
  testid: string;
  /** 🚩 2026-11-28 (the card ⤢ only): frames this view draws BEYOND the choice. Each shows ticked AND disabled, its
   *  hover is `title`, its label joins the button text. Absent, or none of its tfs among the unticked options →
   *  today's DOM exactly. The Watch never passes it.
   *  `tick` (11-28 D1, the card's OWN frame): the box stays clickable and a click ticks that frame INTO the stored
   *  choice (it is never in the choice, so a click can never untick) — no box can trap. Without it the box is disabled. */
  extra?: { tfs: ReadonlyArray<string>; title: string; tick?: boolean };
  /** 📊 2026-11-29 (the 👀 Watch board + its ⤢ only): the volume-profile checkbox. Absent → today's DOM exactly.
   *  📊🅰️ 2026-12-15 (spec aplusvp §3.3): `title` = the label's hover (the 🅰️ Past A+ page passes its own sentence, its
   *  tick being the cards' own); absent → GGW_VPROFILE_WORDS.title (the Watch passes none — today's DOM exactly). */
  vprofile?: { on: boolean; onToggle: () => void; title?: string };
  /** 📍 2026-12-02 (the 👀 Watch board + its ⤢, the 🚩 card ⤢ — only while the server serves the words): the
   *  pullback-lines checkbox; `label` / `title` are the SERVED pb_toggle words. Absent → today's DOM exactly. */
  pbLines?: { on: boolean; onToggle: () => void; label: string; title: string };
  /** 〰️ 2026-12-28 (the 🚩 cards, their ⤢ and the old 👀 board, House chart only): the EMA switches. Absent → today's DOM
   *  exactly. */
  emas?: { ctl: EmaOverlayCtl; notes?: string[] };
  /** 2026-12-30: the TV-style chart is the one drawn → no frame names on the button, no frame ticks in the menu. */
  tv?: boolean;
  /** 2026-12-30 (a row with a served `daily_range`; under `tv` too): the ATR9 / ADR9 switch, last. Absent → today's DOM
   *  exactly. */
  dailyRange?: boolean;
}): JSX.Element | null {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      setOpen(false);
    };
    const onDown = (e: Event) => {
      const el = root.current;
      if (el && e.target instanceof Node && el.contains(e.target)) return;
      setOpen(false);
    };
    document.addEventListener('keydown', onKey, true);
    document.addEventListener('pointerdown', onDown, true);
    return () => {
      document.removeEventListener('keydown', onKey, true);
      document.removeEventListener('pointerdown', onDown, true);
    };
  }, [open]);

  if (!p.options.length) return null;
  const tfs = p.options.map((o) => o.tf);
  const ticked = ggwFramesOn(tfs, p.on);
  const extra = p.extra;
  const ex = extra ? tfs.filter((tf) => extra.tfs.includes(tf) && !ticked.includes(tf)) : [];
  const shown = ex.length ? tfs.filter((tf) => ticked.includes(tf) || ex.includes(tf)) : ticked;
  const text = p.tv ? GGW_FRAMES_WORDS.tvLabel : p.options.filter((o) => shown.includes(o.tf)).map((o) => o.label).join(' · ');
  const title = p.tv ? GGW_FRAMES_WORDS.tvTitle : p.title;
  /* on the CHOICE: the engine never unticks the last chosen frame, whatever else this view draws */
  const lone = ticked.length === 1 ? ticked[0] : null;

  return (
    <span className="ggw-frames" data-testid={p.testid} ref={root}>
      <button type="button" className="ggw-btn ggw-frames-btn" aria-haspopup="true" aria-expanded={open}
              title={title} data-testid={`${p.testid}-btn`} onClick={() => setOpen((o) => !o)}>
        {`${text} ▾`}
      </button>
      {open ? (
        <span className="ggw-frames-menu" role="group" aria-label={title} data-testid={`${p.testid}-menu`}>
          {p.tv ? null : p.options.map((o) => {
            const isLone = o.tf === lone;
            const isExtra = ex.includes(o.tf);
            const extraTick = isExtra && !!extra?.tick;
            return (
              <label key={o.tf} className="ggw-frames-item">
                <input type="checkbox" checked={shown.includes(o.tf)} disabled={isLone || (isExtra && !extraTick)}
                       title={isExtra && extra ? extra.title : isLone ? GGW_FRAMES_WORDS.lastOn : undefined}
                       data-extra={isExtra ? '1' : undefined}
                       data-testid={`${p.testid}-${o.tf}`}
                       onChange={() => { if (!isLone && (!isExtra || extraTick)) p.onToggle(o.tf); }} />
                {o.label}
              </label>
            );
          })}
          <label className="ggw-frames-item ggw-frames-item--vol" title={ggwVolAvgTitle()}>
            <input type="checkbox" checked={p.volAvg} data-testid={`${p.testid}-volavg`} onChange={() => p.onVolAvg()} />
            {GGW_FRAMES_WORDS.volAvg}
          </label>
          {p.emas ? EMA_TRIO.map((s) => (
            <label key={s.tone} className="ggw-frames-item"
                   title={`${s.label}: exponential average of each chart's own closes. A drawing, not a signal.`}>
              <input type="checkbox" checked={p.emas!.ctl.on.has(s.period)} data-testid={`${p.testid}-${s.tone}`}
                     onChange={() => p.emas!.ctl.toggle(s.period)} />
              {s.label}
            </label>
          )) : null}
          {(p.emas?.notes ?? []).map((n) => <span key={n} className="ema-note" data-testid={`${p.testid}-ema-note`}>{n}</span>)}
          {p.vprofile ? (
            <label className="ggw-frames-item ggw-frames-item--vp" title={p.vprofile.title ?? GGW_VPROFILE_WORDS.title}>
              <input type="checkbox" checked={p.vprofile.on} data-testid={`${p.testid}-vprofile`}
                     onChange={() => p.vprofile!.onToggle()} />
              {GGW_VPROFILE_WORDS.label}
            </label>
          ) : null}
          {p.pbLines ? (
            <label className="ggw-frames-item ggw-frames-item--pb" title={p.pbLines.title}>
              <input type="checkbox" checked={p.pbLines.on} data-testid={`${p.testid}-pblines`}
                     onChange={() => p.pbLines!.onToggle()} />
              {p.pbLines.label}
            </label>
          ) : null}
          {p.dailyRange ? <DailyRangeCheck always className="ggw-frames-item" testid={`${p.testid}-dailyrange`} /> : null}
        </span>
      ) : null}
    </span>
  );
}
