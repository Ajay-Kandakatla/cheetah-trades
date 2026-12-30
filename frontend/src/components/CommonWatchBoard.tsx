/* 👀 Common Watch: the page body (2026-12-26, common_watch build contract §6). Ajay (relayed 2026-12-26 12:04 CT): "get the
 * repurposed Gajjala's Watch / Common Watch deployed for him to review" · "Preserve individual strategy boards."
 *
 * Two subviews (relayed 13:18 CT): "I wanna see expandable sections per strategy of course intraday priotiry. May be create
 * two day one for intraday in it and another for Swing tab.." Intraday is first and the default; `?cw=swing` is the other. Only
 * the one on screen is mounted, so the other asks for no chart. Each has its own top strip, then one section per strategy.
 *
 * Explanations live in the one closed ⓘ. The TV-style chart is off here (the scope provider below): it would draw lines that
 * are not the strategy's own. The old board keeps it.
 *
 * 2026-12-29 (watch_mine spec §3.5): "Ajay's Watch List" is the first section under the tabs in every subview, and the way to
 * the old board is a button, first in the head. A chart is read only for a box that is on screen or a row he opened. The page's
 * only write is the owner's own add / remove of a name on his list.
 *
 * 2026-12-30: the Daily Shortlist (a stored chat report, shown as sent) sits above the tabs, once for all subviews. It opens
 * closed when an alert's `?focus=` brought him here, so it cannot push that card down. */
import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CommonWatchMine } from './CommonWatchMine';
import { CommonWatchRich, CwRichProvider } from './CommonWatchRich';
import { CommonWatchStrip } from './CommonWatchStrip';
import { CommonWatchSource, CwFoldBox } from './CommonWatchSource';
import { DailyShortlist } from './DailyShortlist';
import { TvcScopeContext } from '../lib/tvcStore';
import { GGW_FOCUS_PARAM } from '../lib/gajjalaWatch';
import {
  CW_FOCUS_SOURCE, CW_SUB_PARAM, CW_WORDS, cwAutoOpen, cwBlockOf, cwCardId, cwFocusId, cwSources, cwTabText, cwWhen, readCwOpen,
  readCwView, saveCwOpen, saveCwView, type CwAuto, type CwData, type CwView,
} from '../lib/commonWatch';
import { CW_MINE_SOURCE } from '../lib/cwRich';
import '../styles/commonWatch.css';
import { DailyGainers } from './DailyGainers';

/** `mine` = the sections he tapped (remembered); `sent` = the ones a landing opened (this visit only). */
type Taps = { mine: Record<string, boolean>; sent: Record<string, boolean> };

const NO_TV = { on: false, watch: false, owner: false };

/** Scroll to a card and give it the keyboard focus. */
function goTo(id: string): void {
  const el = document.getElementById(id);
  if (!el) return;
  el.scrollIntoView?.({ block: 'start' });
  el.focus({ preventScroll: true });
}

export function CommonWatchBoard({ data: d, failed, focus }: { data: CwData; failed: boolean; focus: string | null }) {
  const [view, setView] = useState<CwView>(readCwView);
  const pick = (v: CwView) => { setView(v); saveCwView(v); };

  /* where to land: a tapped top pick, or `?focus=SYM` once per name. The subview and the section it needs are drawn first */
  const [tapped, setTapped] = useState<{ source: string; id: string } | null>(null);
  const [landed, setLanded] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const focusId = focus && landed !== focus ? cwFocusId(d, focus) : null;
  const landSource = tapped?.source ?? (focusId ? CW_FOCUS_SOURCE : null);
  const landId = tapped?.id ?? focusId;

  const [params, setParams] = useSearchParams();
  const asked = cwBlockOf(d, params.get(CW_SUB_PARAM));
  const active = (landSource && d.blocks.find((b) => b.sources.some((s) => s.key === landSource))) || asked;
  const home = d.blocks[0].key;
  const show = (key: string, byHim: boolean) => setParams((was) => {
    const next = new URLSearchParams(was);
    if (key === home) next.delete(CW_SUB_PARAM); else next.set(CW_SUB_PARAM, key);
    if (byHim) next.delete(GGW_FOCUS_PARAM);          // he moved on: a reload stays where he is
    return next;
  }, { replace: true });

  /* sections: his own tap (remembered), over what a landing opened (this visit only), over the page's default */
  const [taps, setTaps] = useState<Taps>(() => ({ mine: readCwOpen(), sent: {} }));
  const [held, setHeld] = useState<CwAuto>(() => cwAutoOpen({}, d));
  const openIn = (a: CwAuto, key: string, t: Taps = taps): boolean => key === landSource || (t.sent[key] ?? t.mine[key] ?? a[key]?.open ?? false);
  const auto = cwAutoOpen(held, d, { block: active.key, isOpen: (key) => openIn(held, key) });
  if (auto !== held) setHeld(auto);
  const isOpen = (key: string): boolean => openIn(auto, key);
  /* each tap starts from the tap before it, not from what was last drawn: two in the same instant both count */
  const toggle = (key: string) => setTaps((was) => {
    const { [key]: _gone, ...sent } = was.sent;
    return { mine: { ...was.mine, [key]: !openIn(auto, key, was) }, sent };
  });
  const saved = useRef(taps.mine);
  useEffect(() => {
    if (saved.current === taps.mine) return;
    saved.current = taps.mine;
    saveCwOpen(taps.mine);
  }, [taps.mine]);

  /* his list fills in above the card he landed on and pushes it down: land on it once more then, unless he moved himself */
  const moved = useRef(false);
  const again = useRef(false);
  const [settled, setSettled] = useState(0);
  const onSettled = useCallback(() => setSettled((n) => n + 1), []);
  useEffect(() => {
    if (!landSource || !landId) return;
    if (active.key !== asked.key) { show(active.key, false); return; }   // back here once the address says so
    setTaps((was) => ({ ...was, sent: { ...was.sent, [landSource]: true } }));
    setLit(landId);
    goTo(landId);
    moved.current = false;
    again.current = true;
    if (tapped) setTapped(null); else setLanded(focus);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [landSource, landId, active.key, asked.key]);
  useEffect(() => { if (!focus) setLanded(null); }, [focus]);

  useEffect(() => {
    const hand = () => { moved.current = true; };
    const on = ['wheel', 'touchmove', 'keydown'] as const;
    on.forEach((e) => window.addEventListener(e, hand, { passive: true, capture: true }));
    return () => on.forEach((e) => window.removeEventListener(e, hand, { capture: true }));
  }, []);
  useEffect(() => {
    if (!settled || !again.current) return;
    again.current = false;
    if (lit && !moved.current) goTo(lit);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);

  const base = useId();
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKey = (e: KeyboardEvent, i: number) => {
    const n = d.blocks.length;
    const to = e.key === 'ArrowRight' ? (i + 1) % n : e.key === 'ArrowLeft' ? (i + n - 1) % n
      : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : null;
    if (to == null) return;
    e.preventDefault();
    show(d.blocks[to].key, true);
    tabs.current[to]?.focus();
  };

  const notes = cwSources(d).filter((s) => s.notes.length);
  const head = [
    d.head.trade_date ? `Trade date ${d.head.trade_date}` : null, d.head.session,
    d.head.next_session ? `next session ${d.head.next_session}` : null,
  ].filter(Boolean).join(' · ');
  return (
    <TvcScopeContext.Provider value={NO_TV}><CwRichProvider>
      <div className="cw-board" data-testid="cw-board">
        <header className="cw-head">
          <h2>{d.title}</h2>
          <span className="cw-meta" data-testid="cw-head">{head}</span>
          {failed ? <span className="cw-warn" role="status">{CW_WORDS.failedPoll}, showing {cwWhen(new Date(d.server_ms).toISOString())}</span> : null}
          <span className="cw-tools">
            {d.gg_watch ? <Link className="cw-btn cw-old" data-testid="cw-old-board" to={d.gg_watch.to}>{d.gg_watch.label}</Link> : null}
            <span role="group" aria-label="Show as" className="cw-switch">
              <button type="button" className="cw-btn" aria-pressed={view === 'cards'} onClick={() => pick('cards')}>{CW_WORDS.cards}</button>
              <button type="button" className="cw-btn" aria-pressed={view === 'rows'} onClick={() => pick('rows')}>{CW_WORDS.rows}</button>
            </span>
          </span>
        </header>
        <p className="cw-meta" data-testid="cw-blurb">{CW_WORDS.blurb}</p>
        {d.honesty ? <p className="cw-honesty" data-testid="cw-honesty">{d.honesty}</p> : null}
        <CwFoldBox title={`ⓘ ${CW_WORDS.about}`} testid="cw-about">
          {() => (
            <div className="cw-lines">
              {d.order_note ? <p>{d.order_note}</p> : null}
              <p>confirmed: the strategy's own stored read says so, for the session open now, inside its own time window.</p>
              <p>armed: when it was last read the setup was ready and the trigger had not been hit. observed: it already happened, no live check here.</p>
              <p>No data means the list was not there to read. It is not the same as no setup.</p>
              {notes.map((s) => <p key={s.key}><b>{s.name}:</b> {s.notes.join(' ')}</p>)}
            </div>
          )}
        </CwFoldBox>
        <DailyShortlist startClosed={focus != null} />
        <div className="cw-tabs" role="tablist" aria-label={CW_WORDS.subviews}>
          {d.blocks.map((b, i) => {
            const on = b === active;
            return (
              <button key={b.key} ref={(el) => { tabs.current[i] = el; }} type="button" role="tab" className="cw-tab" id={`${base}-t-${b.key}`}
                      aria-selected={on} aria-controls={`${base}-p-${b.key}`} tabIndex={on ? 0 : -1} data-testid={`cw-tab-${b.key}`}
                      onClick={() => show(b.key, true)} onKeyDown={(e) => onKey(e, i)}>{cwTabText(b, on)}</button>
            );
          })}
        </div>
        {d.blocks.map((b) => (
          <div key={b.key} role="tabpanel" id={`${base}-p-${b.key}`} aria-labelledby={`${base}-t-${b.key}`} hidden={b !== active}
               className="cw-block" data-testid={`cw-block-${b.key}`}>
            {b === active ? (
              <>
                <CommonWatchStrip sources={b.sources} onGo={(source, symbol) => setTapped({ source, id: cwCardId(source, symbol) })} />
                <CommonWatchMine tick={String(Math.floor(d.server_ms / 60000))} onSettled={onSettled}
                                 renderChart={(sym, stamp) => <CommonWatchRich source={CW_MINE_SOURCE} symbol={sym} stamp={stamp} />} />
                {b.sources.map((s) => (
                  <CommonWatchSource key={s.key} s={s} view={view} focusId={lit} open={isOpen(s.key)} onToggle={() => toggle(s.key)} />
                ))}
                <DailyGainers />
              </>
            ) : null}
          </div>
        ))}
      </div>
    </CwRichProvider></TvcScopeContext.Provider>
  );
}

export default CommonWatchBoard;
