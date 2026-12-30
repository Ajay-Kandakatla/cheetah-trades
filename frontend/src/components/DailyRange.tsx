/* DailyRange — ATR9 / ADR9 beside a chart and the one switch for it (2026-12-30, spec atr9-adr9 §3.5).
 *
 * The words and numbers come from lib/dailyRange (served values; today's range folded from bars already on the page). A
 * Watch tile puts its row's block in DailyRangeScope: the TV-style chart prints it in its readout, the House charts print
 * it as a line below. A one-chart surface uses DailyRangeLine. No served block = no DOM at all. Display only: it names
 * numbers, it never says what they mean. */
import { createContext, useContext, useEffect, useMemo, useRef, type MouseEvent, type ReactNode } from 'react';
import {
  DR_WORDS, dailyRangeView, dayRangeOfFrames, readToday, type DailyRange, type DailyRangePart, type DailyRangeView, type DayRange,
} from '../lib/dailyRange';
import type { GgwFrame } from '../lib/gajjalaWatch';
import type { GgwLiveSym } from '../lib/ggwLive';
import { useDailyRangeOn, useDailyRangeSeen, useMarkDailyRange } from '../hooks/useDailyRange';
import '../styles/dailyRange.css';

type Scope = { block: DailyRange; frames: ReadonlyArray<GgwFrame>; live?: GgwLiveSym };
const Ctx = createContext<Scope | null>(null);

/** Context only, no DOM. */
export function DailyRangeScope({ block, frames, live, children }: {
  block: DailyRange | null | undefined; frames: ReadonlyArray<GgwFrame>; live?: GgwLiveSym; children: ReactNode;
}): JSX.Element {
  const value = useMemo(() => (block ? { block, frames, live } : null), [block, frames, live]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** The scope's words while the switch is on; nothing is folded while it is off. */
function useScopeView(): DailyRangeView | null {
  const scope = useContext(Ctx);
  const { on } = useDailyRangeOn();
  return useMemo(() => {
    if (!scope || !on) return null;
    const { block, frames, live } = scope;
    const day = block.state === 'ok' && block.day_state == null ? dayRangeOfFrames(frames, live, block) : null;
    return dailyRangeView(block, readToday(block, day));
  }, [scope, on]);
}

const cls = (p: DailyRangePart) => (p.warn ? 'dr-part dr-warn' : 'dr-part');

function Parts({ parts }: { parts: ReadonlyArray<DailyRangePart> }) {
  return (
    <>
      {parts.map((p, i) => (
        <span key={p.id} className={cls(p)} data-part={p.id}>
          {i ? ' · ' : ''}{p.lead ? <span className="dr-lead">{p.lead}</span> : null}{p.text}{p.wide ? <><span className="dr-wide">{p.wide}</span>)</> : null}
        </span>
      ))}
    </>
  );
}

/** A tap in the fold is not a tap on the card it stands in. */
const own = (e: MouseEvent) => e.stopPropagation();

/** At most two lines; the last one is the button of a closed fold that holds every other word. */
function View({ view, children }: { view: DailyRangeView; children?: ReactNode }) {
  const two = view.today.length > 0;
  const warn = view.more.some((p) => p.warn);
  return (
    <>
      {two ? <div className="dr-row"><Parts parts={view.values} /></div> : null}
      <details className="dr-more" onClick={own}>
        <summary className="dr-row">
          <Parts parts={two ? view.today : view.values} />
          <span className={warn ? 'dr-i dr-warn' : 'dr-i'} role="img" aria-label={warn ? DR_WORDS.moreWarn : DR_WORDS.more}>ⓘ</span>
        </summary>
        <div className="dr-fold" role="group" aria-label={DR_WORDS.fold} tabIndex={0}>
          {view.more.map((p) => <p key={p.id} className={p.warn ? 'dr-warn' : undefined} data-part={p.id}>{p.text}</p>)}
          {children}
        </div>
      </details>
    </>
  );
}

/** Inside `.tvc-readout`. */
export function DailyRangeReadout(): JSX.Element | null {
  const view = useScopeView();
  return view?.values.length ? (
    <div className="dr-readout" role="group" aria-label={DR_WORDS.group} data-testid="daily-range-readout"><View view={view} /></div>
  ) : null;
}

/** The House line under a tile's charts. */
export function DailyRangeRow(): JSX.Element | null {
  const symbol = useContext(Ctx)?.frames[0]?.tile.symbol ?? '';
  const view = useScopeView();
  return view?.values.length ? (
    <div className="dr-line" role="group" aria-label={DR_WORDS.group} data-testid={`daily-range-row-${symbol}`}><View view={view} /></div>
  ) : null;
}

/** The line of a surface with one chart. `toggle` = it carries the switch: in the fold while the line is on, alone on the
 *  page while it is off. */
export function DailyRangeLine({ block, day, carries, symbol, toggle }: {
  block: DailyRange | null; day: DayRange | null; carries?: boolean; symbol: string; toggle?: boolean;
}): JSX.Element | null {
  const sw = useDailyRangeOn();
  useMarkDailyRange(block != null);
  const tapped = useRef(false);   // the button moves when it is tapped: keep a keyboard on it
  const view = useMemo(() => (block && sw.on ? dailyRangeView(block, readToday(block, day, carries)) : null), [block, day, carries, sw.on]);
  if (!block || (!view?.values.length && !toggle)) return null;
  const button = toggle ? (
    <button type="button" className="dr-toggle" aria-pressed={sw.on} title={DR_WORDS.toggleTitle} autoFocus={!sw.on && tapped.current}
            data-testid={`daily-range-toggle-${symbol}`} onClick={() => { tapped.current = true; sw.toggle(); }}>{DR_WORDS.toggle}</button>
  ) : null;
  return (
    <div className="dr-line" role="group" aria-label={DR_WORDS.group} data-testid={`daily-range-${symbol}`}>
      {view?.values.length ? <View view={view}>{button}</View> : button}
    </div>
  );
}

/** The switch as a menu row. Without `always` it is there only while the chart's own row brought a block. */
export function DailyRangeCheck({ className, testid, always }: { className: string; testid: string; always?: boolean }): JSX.Element | null {
  const scope = useContext(Ctx);
  const { on, toggle } = useDailyRangeOn();
  if (!always && !scope) return null;
  return (
    <label className={className} title={DR_WORDS.toggleTitle}>
      <input type="checkbox" checked={on} data-testid={testid} onChange={toggle} />
      {DR_WORDS.selector}
    </label>
  );
}

/** The switch as a pill, for a board of small charts: there only while a chart on the page was served a block. */
export function DailyRangeSwitch(): JSX.Element | null {
  const { on, toggle } = useDailyRangeOn();
  const seen = useDailyRangeSeen();
  /* read by sepaCardChart.css: a card keeps the line's height free only while the line is on */
  useEffect(() => {
    if (on) return undefined;
    document.documentElement.setAttribute('data-daily-range', 'off');
    return () => document.documentElement.removeAttribute('data-daily-range');
  }, [on]);
  if (!seen) return null;
  return (
    <button type="button" className="dr-toggle dr-toggle--pill" aria-pressed={on} title={DR_WORDS.toggleTitle} data-testid="daily-range-switch"
            onClick={toggle}>{DR_WORDS.toggle}</button>
  );
}
