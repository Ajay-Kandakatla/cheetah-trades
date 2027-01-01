/* SupportLevels — the Chart Maps tab that answers "where is support on <ticker>
 * at <zoom>".
 *
 * Ajay 2026-08-19: "a new feature where I can look at support levels on demand
 * … toggle a drop down to check montly vs 3 months vs 6 months demand zones …
 * I should be able to a search of all the Ticker I do today … I want look at
 * recent support levels as well."
 *
 * The other three Chart Maps tabs are boards fed by a scan. This one has no
 * list: you type a ticker and it computes. So it owns its own fetch rather than
 * riding the page's board loader — the shapes have nothing in common past the
 * tile.
 *
 * The chart is the SAME `PatternChart` the boards use, on the same tile
 * contract, so the two surfaces cannot drift apart. Underneath it is a table,
 * because a support level is a number you place a stop against and a chart
 * cannot be read to the cent.
 *
 * Ticker search reuses `SymbolSearch` (the /symbol-search typeahead already
 * wired for the watch table) rather than growing a second one.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import { PatternChart } from '../components/PatternChart';
import { EmaShortNote } from './EmaShortNote';
import { DailyRangeLine } from './DailyRange';
import { parseDailyRange } from '../lib/dailyRange';
import { SymbolSearch } from '../components/SymbolSearch';
import OverlayLegend from './OverlayLegend';
import { emaShown, filterTile, loadHidden, presentGroups, saveHidden, studiesWanted } from '../lib/chartOverlays';
import {
  bandLabel, distanceLabel,
  DEFAULT_TF, FALLBACK_TIMEFRAMES, FALLBACK_WINDOWS,
  emptySupportNote,
  evidenceLabel, frameFor,
  headline, money, sourceLabel, parseTf, windowForFrame, windowsForFrame, zoomApplies,
  normalizeSymbol, overnightLine, priceAsOf, recencyLabel, recentCount,
  recentWindowLabel,
  shortHistoryNote, supportQuery, testedCount,
  type SupportLevel, type SupportPayload,
} from '../lib/supportLevels';
import { yahooQuoteUrl, yahooTitle, YAHOO_LABEL } from '../lib/yahooLink';
import { tvChartUrl, tvLinkTestId, tvTitle, TV_LABEL } from '../lib/tvChart';
import { GrowthChip } from './GrowthChip';
import { PromoOriginChip } from './PromoOriginChip';
import { ShortInterestChip } from './ShortInterestChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { CatalystContextChip } from './CatalystContext';
import { entryChipText, frameWords, trendChipText } from '../lib/supportReadChips';
import { ExplosiveChip } from './ExplosiveChip';
import { EnterableChip } from './EnterableChip';
import { StudyNote } from './StudyNote';
import { useBounceRoom } from '../hooks/useBounceRoom';
import type { OuterChip } from '../lib/cardLadder';
import { outerChipsFor } from '../lib/outerChips';

/** 📋 The chips the sl-head prints for this one symbol (🚀 🎪 🧨 🎯) — the
 *  tile below skips its own copy, so the card shows each once (2026-09-25).
 *  🎯 / 🧨 are skipped only when the head's chip text EQUALS the tile's
 *  (`outerChipsFor`): the head reads bounce-room, the tile its own served read. */
export const SUPPORT_OUTER_CHIPS: ReadonlyArray<OuterChip> = ['growth', 'promo', 'explosive', 'enterable', 'short', 'analyst'];

type Props = {
  symbol: string;
  window: string;
  /** Bar timeframe (Ajay 2026-08-29). Optional so existing callers that
   *  only pass a zoom keep the daily behaviour they had. */
  tf?: string;
  onSymbol: (sym: string) => void;
  onWindow: (win: string) => void;
  /** Sets the window AND timeframe in one write. Two separate setters each
   *  rebuilt the URL from the same snapshot, so the second dropped the
   *  first — which is why picking a Daily view left the chart intraday. */
  onView?: (win: string, tf: string) => void;
  /** Set when the URL asked for a frame that was RETIRED (2026-09-22) and
   *  resolved to a surviving one. The page says so out loud — landing an old
   *  link on a different chart without a word is the silent substitution this
   *  whole change removes. Null on every ordinary load. */
  retired?: { from: string; was: string; to: string } | null;
};

/* `barLabel` is the SERVED unit the level read counted its bars in
 * (`levels_bar_label`). Without it the Last-tested column printed a
 * five-minute bar as "tested yesterday" on exactly the frames he was told to
 * use for entries (2026-09-23). */
function LevelRow({ lv, side, barLabel }: {
  lv: SupportLevel; side: 'support' | 'overhead'; barLabel?: string;
}) {
  return (
    <tr className={`sl-row${lv.recent ? ' sl-row-recent' : ''}`
                   + `${lv.tested ? '' : ' sl-row-untested'}`}>
      <td className="sl-band">{bandLabel(lv)}</td>
      <td className="sl-dist">{distanceLabel(lv, side)}</td>
      <td className="sl-ev">{evidenceLabel(lv)}</td>
      <td className="sl-when">
        {lv.recent ? <span className="sl-dot" aria-hidden="true">●</span> : null}
        {recencyLabel(lv, barLabel)}
      </td>
    </tr>
  );
}

function LevelTable({ title, levels, side, empty, barLabel }: {
  title: string; levels: SupportLevel[]; side: 'support' | 'overhead';
  empty: string; barLabel?: string;
}) {
  return (
    <div className="sl-table-wrap">
      <h3 className="sl-table-title">{title}</h3>
      {levels.length ? (
        <table className="sl-table">
          <thead>
            <tr>
              <th>Band</th><th>Distance</th><th>Evidence</th><th>Last tested</th>
            </tr>
          </thead>
          <tbody>
            {levels.map((lv) => (
              <LevelRow key={`${lv.lo}-${lv.hi}-${lv.origin}`} lv={lv} side={side}
                        barLabel={barLabel} />
            ))}
          </tbody>
        </table>
      ) : (
        <p className="sl-empty">{empty}</p>
      )}
    </div>
  );
}

export function SupportLevels({ symbol, window: win, tf, onSymbol, onWindow,
                               onView, retired }: Props) {
  const [data, setData] = useState<SupportPayload | null>(null);
  const dailyRange = useMemo(() => parseDailyRange((data as { daily_range?: unknown } | null)?.daily_range), [data]);
  // The chart ledger — same families, same localStorage key as the boards,
  // so hiding order blocks here hides them everywhere.
  const [hiddenOverlays, setHiddenOverlays] = useState<Set<string>>(() => loadHidden());
  // `load` reads the live set through a ref so the 30s poll closure is not
  // rebuilt on every checkbox click; the toggle below triggers one refetch of
  // its own when it crosses the studies boundary.
  const loadRef = useRef<((s?: AbortSignal, q?: boolean) => Promise<void>) | null>(null);
  const hiddenRef = useRef(hiddenOverlays);
  hiddenRef.current = hiddenOverlays;
  const toggleOverlay = (key: string) => {
    setHiddenOverlays((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key); else next.add(key);
      saveHidden(next);
      // Crossing the studies boundary changes what the SERVER must send, not
      // just what we draw — so refetch. Only on the crossing: toggling
      // supply/demand or an order block filters a payload we already hold.
      if (studiesWanted(next) !== studiesWanted(prev)) {
        hiddenRef.current = next;
        void loadRef.current?.(undefined, true);
      }
      return next;
    });
  };
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  /** A live poll missed but the board on screen is still good. */
  const [staleNote, setStaleNote] = useState<string | null>(null);

  /* Whoever asked LAST owns the screen. Without the seq guard, switching
   * 6 months -> 1 year while the 6m request was still in flight let the
   * STALE response land last and snap the chart back - dropdown saying
   * "1 year" over six months of candles (Ajay 2026-08-31: "The months at
   * the bottom do not change when I try to change to 1 year"). A cold
   * window computes for ~5s while a warm one answers in ~50ms, so the
   * out-of-order landing is the COMMON case, not a rarity. */
  const seq = useRef(0);
  /* The last good payload, readable inside `load` without making `load`
   * depend on `data` — that dependency would rebuild the poll interval on
   * every tick (review 2026-09-02: interval churn). */
  const dataRef = useRef<SupportPayload | null>(null);
  dataRef.current = data;
  /* `quiet` = a live re-read: no "updating the view…" flash every 30s, the
   * chart just moves. Errors still surface. */
  const load = useCallback(async (signal?: AbortSignal, quiet = false) => {
    const sym = normalizeSymbol(symbol);
    const my = ++seq.current;
    if (!sym) { setData(null); setErr(null); return; }
    if (!quiet) setLoading(true);
    setErr(null);
    try {
      const r = await fetch(
        // Ask for the study overlays when any of them is toggled on. THE BUG
        // AJAY HIT THREE TIMES (2026-09-12, "Still not seeing, AMD or keltners
        // indicators"): the overlay ledger below renders AMD / Fibonacci /
        // mean-reversion / Keltner on every surface that mounts it, because
        // those groups are declared `always: true` — so the checkboxes appeared
        // here, he ticked them, and nothing drew, because this endpoint was
        // never asked for them and until today could not answer anyway.
        // Requested only when wanted: they cost a second frame read per name.
        `${API}/chart-maps/support?${supportQuery({ symbol: sym, window: win, tf })}`
        + (studiesWanted(hiddenRef.current) ? '&studies=true' : ''),
        { credentials: 'include', cache: 'no-store', signal });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const payload = await r.json();
      if (my !== seq.current) return;
      // A 30s poll that comes back with an `error` payload (provider blip,
      // breaker open) must NOT unmount a good board — and must not stop the
      // loop, which is what happened when live/refresh_sec vanished with it
      // (review 2026-09-02). Keep the last good read, flag it, retry next tick.
      if (quiet && payload?.error && dataRef.current && !dataRef.current.error) {
        setStaleNote(String(payload.error));
        return;
      }
      setStaleNote(null);
      setData(payload);
    } catch (e: any) {
      if (my !== seq.current || e?.name === 'AbortError') return;
      if (quiet && dataRef.current && !dataRef.current.error) { setStaleNote(String(e?.message ?? e)); return; }
      setErr(String(e?.message ?? e));
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [symbol, win, tf]);
  loadRef.current = load;

  useEffect(() => {
    const ctl = new AbortController();
    void load(ctl.signal);
    return () => ctl.abort();
  }, [load]);

  /* Live frame (Ajay 2026-09-02): re-read while the tape is open. The
   * cadence is the SERVER's (0 = closed, don't poll a dead tape); the seq
   * guard makes a late poll harmless. */
  const refreshSec = data?.live?.refresh_sec || 0;
  useEffect(() => {
    if (!refreshSec) return;
    const id = setInterval(() => { void load(undefined, true); }, refreshSec * 1000);
    return () => clearInterval(id);
  }, [refreshSec, load]);

  // The server's own list once it lands, so retiring a window backend-side does
  // not need a frontend deploy.
  const tradeLevels = data?.trade_levels || [];
  const orb = data?.opening_range || null;
  const bullish = data?.bullish_patterns || null;
  const mood = data?.mood || null;
  const sig = data?.signal || null;
  const smc = data?.smc || null;
  const trend = data?.trend_read || null;
  const overlay = data?.overlay || null;
  const sym = normalizeSymbol(symbol);
  /* THE SERVER'S OWN LISTS, with the mirrored constants only until the first
   * payload lands. Retiring a frame or a zoom backend-side must not need a
   * frontend deploy — that half-ship is how the hourly week shipped invisible
   * in 2026-09-18. */
  const frames = data?.timeframes?.length ? data.timeframes : FALLBACK_TIMEFRAMES;
  const windows = data?.windows?.length ? data.windows : FALLBACK_WINDOWS;
  const curTf = parseTf(tf, frames);
  /* THE DAILY ZOOM SURVIVES A ROUND TRIP (2026-09-23).
   *
   * Every intraday frame PINS its own window (`FRAME_WINDOW`), and that pin is
   * written to the shared `window` param. So daily 1y -> "The last two weeks"
   * -> "The big picture" handed `windowForFrame('daily', '1m')` a current of
   * '1m' and came back at ONE MONTH — silently narrowing the one read he has
   * said works ("It does help with 6 months"). Before the picker collapsed
   * there was no bare `daily` row: every daily entry was an explicit
   * (window, tf) pair, so the zoom always came back. This remembers it
   * instead. Seeded with the window this tab was MOUNTED on, so a link that
   * spells out `?window=` keeps carrying it — the ref only defends against the
   * pin a FRAME write put there. */
  const mountWindow = useRef<string>(win);
  const lastWindow = useRef<Record<string, string>>({});
  if (zoomApplies(curTf)) lastWindow.current[parseTf(curTf)] = win;
  /* A frame he has not visited yet inherits the window this tab was MOUNTED
   * on, so `?tf=15m&window=3m` still carries 3m when he switches to daily.
   * Only a zoom he actually CHOSE on a frame overrides that for that frame. */
  const rememberedFor = (tf: string) =>
    lastWindow.current[parseTf(tf)] ?? mountWindow.current;
  const retiredTo = retired ? frameFor(retired.to, frames) : null;
  const supports = data?.supports || [];
  const overhead = data?.overhead || [];
  const shortNote = shortHistoryNote(data);
  /* 🧨 This tab is ONE name, so there is no ordering to offer — just the
   * read, from the same bulk endpoint every other board uses (a one-symbol
   * POST, cached 30 s server-side). */
  const roomSymbols = useMemo(() => (sym ? [sym] : []), [sym]);
  /* pollMs 0: this tab deliberately stops polling when the tape is closed
   * (see the live-frame cadence above), and a background band poll would put
   * that traffic straight back. The read is closed-bar; it re-fetches when the
   * symbol changes, which is the only time it can change. */
  const room = useBounceRoom(roomSymbols, { pollMs: 0 });

  return (
    <div className="sl-panel">
      <div className="sl-controls">
        <div className="sl-search">
          <SymbolSearch
            placeholder="Search any ticker — e.g. NVDA, DHI, MOS"
            onAdd={(s) => onSymbol(normalizeSymbol(s))}
          />
        </div>
        {/* FIVE OPTIONS, NAMED BY THE JOB (Ajay 2026-09-22: "Just simpliyfy
          * this drop down ... at any giving point This has been useless").
          * The list is the SERVER's — a frame retired backend-side vanishes
          * here without a frontend deploy — and each row carries the server's
          * own `span` after its name, because his complaint was that the span
          * could only be discovered by trying an option ("why do I need the
          * look at the drop down"). Nothing here composes that sentence: the
          * label and the span are two served strings with a separator. */}
        <label className="cm-ctl sl-ctl-frame"
               title="What this chart is for. Each option says its bar size and how far back it reaches; only the big-picture chart has a zoom.">
          Chart
          <select value={curTf}
                  onChange={(e) => {
                    const next = e.target.value;
                    // ONE write. Two setters would each rebuild the URL from
                    // the same snapshot and the second would drop the first.
                    // The zoom is remembered PER FRAME, not globally: `win`
                    // is whatever the frame he is LEAVING was on, and handing
                    // that back is how "The big picture" came back at 1 month
                    // after a detour through a two-week chart. Now that every
                    // frame can carry a zoom, one shared memory would let any
                    // of them clobber the others.
                    const w = windowForFrame(
                      next, rememberedFor(next));
                    if (onView) onView(w, next);
                    else onWindow(w);
                  }}>
            {frames.map((t) => (
              <option key={t.key} value={t.key}>
                {t.span ? `${t.label} · ${t.span}` : t.label}
              </option>
            ))}
          </select>
        </label>
        {/* THE ZOOM, ONLY WHERE IT MEANS ANYTHING. It used to be merged into
          * the one control because two dropdowns could contradict each other
          * — "1 month" + "15 min" was a combination with no meaning (Ajay
          * 2026-08-29). The merge is not being undone, it is being expressed
          * properly: this control offers ONLY the zooms the chosen frame can
          * actually answer, so the meaningless pair is still unreachable while
          * the meaningful ones survive.
          *
          * That matters because daily-only zoom silently dropped the hourly
          * 1-week chart he asked for on 2026-09-18, which is precisely what
          * `windowsForFrame` exists to stop. The 5-minute frames define their
          * own window, so they offer none and this does not render. */}
        {zoomApplies(curTf) ? (
          <label className="cm-ctl"
                 title={`How far back the ${frameFor(curTf, frames).label} chart reads. Only the zooms this chart's own bars can fill are offered.`}>
            How far back
            <select value={win}
                    onChange={(e) => {
                      const w = e.target.value;
                      if (onView) onView(w, parseTf(curTf));
                      else onWindow(w);
                    }}>
              {windows
                .filter((w) => windowsForFrame(curTf).includes(w.key))
                .map((w) => (
                  <option key={w.key} value={w.key}>{w.label}</option>
                ))}
            </select>
          </label>
        ) : null}
      </div>

      {/* AN OLD LINK LANDS SOMEWHERE ELSE, AND SAYS SO (2026-09-22). */}
      {retiredTo ? (
        <div className="cm-note cm-note-warn" data-testid="sl-tf-retired">
          The “{retired!.was}” chart was retired — showing “{retiredTo.label}”
          instead. Nothing you had bookmarked has stopped working.
        </div>
      ) : null}

      {!sym ? (
        <div className="cm-note">
          Search a ticker above to see where its support sits. The zoom changes
          the answer on purpose — a 1-month read finds the level this week's
          trade is standing on, a 1-year read finds the structural floor.
        </div>
      ) : null}

      {loading && !data ? <div className="cm-note">Reading {sym}…</div> : null}
      {/* A switch with a chart already up gave NO feedback while the new
          window computed (cold windows take seconds) - the dropdown looked
          dead. Say what is loading; the old chart stays visible under it. */}
      {loading && data ? <div className="cm-note">Reading {sym} · updating the view…</div> : null}
      {err ? (
        <div className="cm-note cm-note-err">Couldn't load {sym} — {err}</div>
      ) : null}

      {data?.error ? <div className="cm-note cm-note-warn">{data.error}</div> : null}

      {data && !data.error && data.tile ? (
        <>
          <div className="sl-head">
            <h2 className="sl-sym">
              {data.symbol}
              <GrowthChip symbol={data.symbol} className="cm-badge" />
              <PromoOriginChip symbol={data.symbol} className="cm-badge" />
              <ShortInterestChip symbol={data.symbol} className="cm-badge" />
              {data.name ? <span className="sl-name">{data.name}</span> : null}
            </h2>
            <div className="sl-meta">
              {/* The chip must name the chart on screen. It read "6 months" over a
    15-minute chart before the controls merged (Ajay 2026-08-29). */}
            {/* Ajay 2026-09-18: `zoom_applies` alone stopped being enough to
              * pick the wording. It is TRUE on 1W x 60m — the zoom really did
              * trim the frame — so the chip fell to `window_label` and printed
              * "1 week" over 34 hourly candles, naming a span of daily bars
              * that are not on screen. An intraday frame is named by what it
              * DREW, which is exactly what chart_span says ("34 x 1 hour bars
              * over 5 sessions"); only a daily frame is named by its zoom. */}
            {/* WHAT IS DRAWN, AND WHERE THE LEVELS CAME FROM — on EVERY frame
              * (2026-09-22). `chart_span` is one served sentence in two
              * clauses ("192 x 5-minute bars · today only, from 04:00 ET ·
              * levels from these 5-minute bars"), so the provenance is on
              * screen without him opening anything. It used to be shown only
              * when the zoom did not apply, which left 15m/60m naming a daily
              * window that was not what the numbers came from. Nothing is
              * composed here; the fallbacks are the older served strings for a
              * payload that predates the key. */}
            <span className="sl-zoom">
              {data.chart_span || data.timeframe_label || data.window_label}
            </span>
              {data.live ? (<>
                <span className={`sl-live sl-live-${data.live.state}`}
                      title={data.live.refresh_sec
                        ? `Re-reads every ${data.live.refresh_sec}s while the ${data.live.state} session is open`
                        : 'Extended session closed — nothing can print; showing the last tape'}>
                  {data.live.refresh_sec ? '● LIVE' : '○ CLOSED'} · {data.live.state}
                  {' · last bar '}
                  {(data.tile?.bars?.length
                    ? data.tile.bars[data.tile.bars.length - 1].t.slice(11)
                    : '—')}
                </span>
                {staleNote ? (
                  <span className="sl-stale" title={staleNote}>
                    ⚠ last refresh failed — showing the previous read
                  </span>
                ) : null}
              </>) : null}
              {/* `recent_bars` is a BAR count. On a 5-minute frame "21
                  sessions" is 1h45m (2026-09-23) — the unit is served. */}
              <span className="sl-recent">
                {recentCount(supports)} of {supports.length} touched in the last{' '}
                {recentWindowLabel(data.recent_bars, data.levels_bar_label)}
              </span>
              <span className="sl-recent">
                {testedCount(supports)} of {supports.length} turned at more than once
              </span>
              {/* Ajay 2026-11-23: "Also add traderview charts on charts please.. Yahoo has been hard to configure" —
                * TV ↗ right BEFORE Yahoo ↗, his own TradingView chart on the frame this tab is showing (curTf). */}
              <a className="cm-tv" href={tvChartUrl(data.symbol, curTf)}
                 target="_blank" rel="noopener noreferrer"
                 data-testid={tvLinkTestId(data.symbol)}
                 title={tvTitle(data.symbol)}>
                {TV_LABEL}
              </a>
              {/* Ajay 2026-11-09: "Instead of traderview I need yahoo finance link here" / "To external ones please" —
                * Yahoo's quote page; the frame is not carried (Yahoo has no interval parameter). */}
              <a className="cm-tv" href={yahooQuoteUrl(data.symbol)}
                 target="_blank" rel="noreferrer"
                 title={yahooTitle(data.symbol)}>
                {YAHOO_LABEL}
              </a>
            </div>
          </div>

          {/* THE FOUR READS, APART (Ajay 2026-12-31: "visually distinguish technical direction with timeframe, entry verdict
            * and hypothetical room from actual catalyst context"). An analyst "Bullish" sat beside a bearish daily trend and
            * a WAIT verdict as one chip row. Each group is tagged; nothing here computes a read: the words are the served
            * trend_read / signal / mood, the 🔭 chip's served text and the curated catalyst counts. */}
          <div className="sl-groups" data-testid="sl-groups">
            <div className="sl-group sl-group--analyst" data-testid="sl-group-analyst">
              <span className="sl-group-tag">Analyst opinion</span>
              <div className="sl-group-items"><AnalystTargetChip symbol={data.symbol} className="cm-badge" /></div>
            </div>
            <div className="sl-group sl-group--technical" data-testid="sl-group-technical">
              <span className="sl-group-tag">Technical</span>
              <div className="sl-group-items">
                {trendChipText(data) ? (
                  <span className={`cm-badge sl-read-chip ${trend?.direction === 'bullish' ? 'pos' : trend?.direction === 'bearish' ? 'neg' : ''}`}
                        data-testid="sl-trend-chip" title={(trend?.why || []).join(' · ') || undefined}>
                    {trendChipText(data)}
                  </span>
                ) : null}
              </div>
            </div>
            <div className="sl-group sl-group--entry" data-testid="sl-group-entry">
              <span className="sl-group-tag">Entry · hypothetical room</span>
              <div className="sl-group-items">
                {entryChipText(data) ? (
                  <span className="cm-badge sl-read-chip" data-testid="sl-entry-chip">{entryChipText(data)}</span>
                ) : null}
                {/* 🎯 chip only, no filter: this tab answers one symbol — the one
                    he typed. There is no list to cut, and hiding the one symbol
                    he asked for would leave a blank page with no way back. */}
                <EnterableChip className="cm-badge"
                               read={room.map.get(String(data.symbol).toUpperCase())?.enterable} />
                <ExplosiveChip className="cm-badge" study={room.payload?.explosive_study}
                               read={room.map.get(String(data.symbol).toUpperCase())?.explosive} />
              </div>
            </div>
            <div className="sl-group sl-group--catalyst" data-testid="sl-group-catalyst">
              <span className="sl-group-tag">Catalyst context</span>
              <div className="sl-group-items"><CatalystContextChip symbol={data.symbol} /></div>
            </div>
          </div>

          <p className="sl-headline">{headline(data)}</p>
          {/* THE NAMED FALLBACK, said out loud (2026-09-22). An intraday frame
            * reads its own levels now; when its window holds none — the gap
            * case — it falls back to the daily read, and that is the one state
            * a reader must not have to infer. The sentence is SERVED
            * (support.py::levels_fallback.note) and is also the first clause
            * of `note`, so it reaches him either way. */}
          {data.levels_fallback?.note ? (
            <p className="cm-note cm-note-warn" data-testid="sl-levels-fallback">
              {data.levels_fallback.note}
            </p>
          ) : null}
          {shortNote ? <p className="cm-note cm-note-warn">{shortNote}</p> : null}

          {trend && trend.direction !== 'unknown' ? (
            <p className="sl-trend">
              Technical trend · {frameWords(data)}:{' '}
              <strong className={trend.direction === 'bullish' ? 'pos' : 'neg'}>
                {trend.direction === 'bullish' ? '▲' : '▼'} {trend.label}
              </strong>
              <span className="sl-basis"> — {(trend.why || []).join(' · ')}</span>
              {trend.mood_agrees === false && (
                <span className="sl-basis"> · mood disagrees with the trend</span>
              )}
            </p>
          ) : trend ? (
            <p className="cm-note">
              Trend: {(trend.why || []).join(' · ') || 'not enough bars'}.
            </p>
          ) : null}

          <OverlayLegend present={presentGroups([data.tile])}
                         hidden={hiddenOverlays} onToggle={toggleOverlay} />
          {/* 🪜 The band-structure verdict, SERVED
            * (chart_maps/api.py::chart_maps_support -> band_structure_study).
            * The 🪜 chip rides on the tile below, so the banner has to ride
            * with it: `MEASURED.status` is `pending`, and a chip showing the
            * ceiling and the floor with no banner is how an unmeasured read
            * starts looking validated. No figure is typed here, and nothing
            * renders when the server sent no verdict — a banner this file
            * invented would be worse than the missing one. There is no scope
            * note and no sort_unavailable note on this tab: it draws ONE
            * symbol, so nothing was cut and nothing was ordered.
            *
            * FOLDED (Ajay 2026-10-05: "can you collapse this info"): the
            * headline — the verdict — always shows; the body opens on "why".
            * The same `StudyNote` fold the Chart Maps banners use, closed by
            * default, his choice remembered per browser. */}
          {data.band_structure_study?.headline ? (
            <StudyNote id="sl-band-structure" className="cm-band-study"
                       testId="sl-band-structure-study"
                       headline={data.band_structure_study.headline}
                       body={data.band_structure_study.body}
                       fallbackNote={data.band_structure_study.fallback_note}
                       limits={data.band_structure_study.limits} />
          ) : null}
          {/* 🪜 NO READ, said out loud (critique J2, 2026-09-16). The chip
            * rides on the tile and renders NOTHING when this name has no
            * bands — so before this, a name the zone store has not warmed drew
            * a chart with no Bands line and no reason, while the ten row
            * boards served him the read for the same name on the same day
            * (BTBT, which he owns). The sentence is SERVED
            * (bounce_room.band_structure_no_read_note, via
            * chart_maps/board.band_structure_coverage), the same one those
            * boards print: one fact, one wording. It says whether this name is
            * still warming or sits UNDER the store's cap floor and will never
            * get a read (critique 5) — which is why nothing is typed here: a
            * payload without the block stays silent rather than inventing a
            * reason, and no surface can pick the wrong one of the two. */}
          {data.band_structure_coverage?.note ? (
            <p className="cm-note" data-testid="sl-band-structure-no-read">
              🪜 {data.band_structure_coverage.note}
            </p>
          ) : null}
          <div className="sl-chart">
            {/* 📋 outerChips: the sl-head above already prints 🚀 🎪 🧨 🎯 for
                this one symbol, so the tile does not print them twice. */}
            <PatternChart tile={filterTile(data.tile, hiddenOverlays)} height={320} expandTf={curTf}
                          study={room.payload?.explosive_study}
                          bandStudy={data.band_structure_study}
                          outerChips={outerChipsFor(SUPPORT_OUTER_CHIPS, data.tile, {
                            enterable: room.map.get(String(data.symbol).toUpperCase())?.enterable,
                            explosive: room.map.get(String(data.symbol).toUpperCase())?.explosive,
                            outerStudy: room.payload?.explosive_study,
                            tileStudy: room.payload?.explosive_study,
                          })} />
            <EmaShortNote tile={data.tile} on={emaShown(hiddenOverlays)} />
            {/* 2026-12-30: ATR9 / ADR9. Today's high and low are SERVED here (the block's `day`), the same on every frame. */}
            <DailyRangeLine block={dailyRange} day={dailyRange?.day ?? null} symbol={data.symbol} toggle />
          </div>
          <p className="cm-note">
            Chart shows <strong>{data.chart_span || data.window_label}</strong>
            {overlay?.drawn ? (
              <> · drawn: {Object.entries(overlay.drawn)
                .filter(([, v]) => v > 0)
                .map(([k, v]) => `${v} ${k.replace(/_/g, ' ')}`)
                .join(', ') || 'levels only'}</>
            ) : null}
            {overlay?.found && overlay?.drawn
              && Object.keys(overlay.found).some(
                (k) => (overlay.found?.[k] || 0) > (overlay.drawn?.[k] || 0))
              ? ' · nearest two of each kind only — more exist than are drawn'
              : null}
          </p>
          {/* The chart-only zooms (Ajay 2026-09-18, 1w/2w). Served-driven: the
            * component composes no claim of its own — `levels_window_label` is
            * set by the backend only on those two windows, and the served
            * `note` below carries the reason. */}
          {data.levels_window_label ? (
            <p className="cm-note" data-testid="sl-levels-window">
              Every number on this tab is the {data.levels_window_label} read.
            </p>
          ) : null}

          {data.overnight ? (
            <p className="sl-overnight" title={data.overnight.note || ''}>
              🌙 {overnightLine(data.overnight)}
              <span className="sl-basis"> · extended-hours prints are thin — a touch is a print, not a defended level</span>
            </p>
          ) : null}

          {/* THE EMPTY SENTENCE NAMES THE FRAME, NOT THE PINNED DAILY ZOOM
            * (2026-09-23). It said "No band below price in the last 6 months"
            * over a chart built from 79 five-minute bars — and the 6-month
            * read it named is NOT empty, its band is printed in the board row
            * above. Composed by one helper off served keys only, so the
            * sentence and the stats row cannot name two windows. */}
          <div className="sl-tables">
            <LevelTable title="Support below" levels={supports} side="support"
                        barLabel={data.levels_bar_label}
                        empty={emptySupportNote(data, {
                          zoomApplies: zoomApplies(curTf),
                          longerFrameLabel: frameFor(DEFAULT_TF, frames).label,
                        })} />
            <LevelTable title="Overhead" levels={overhead} side="overhead"
                        barLabel={data.levels_bar_label}
                        empty={`Nothing overhead in ${data.levels_scope || 'this window'} — clear above.`} />
          </div>

          {(sig || mood) ? (
            <div className="sl-signal">
              <div className="sl-signal-head">
                <span className={`sl-action sl-action-${(sig?.action || 'WAIT').toLowerCase()}`}>
                  {sig?.action === 'BUY' ? '🟢 BUY'
                    : sig?.action === 'SELL' ? '🔴 SELL' : '⏸ WAIT'}
                </span>
                {mood ? (
                  <span className="sl-mood">
                    Mood <strong>{mood.score}</strong> · {mood.label}
                    {mood.rsi != null && <> · RSI {mood.rsi}</>}
                  </span>
                ) : null}
              </div>
              {sig?.trade ? (
                <p className="sl-signal-plan">
                  Entry {money(sig.trade.entry)} · stop {money(sig.trade.stop)}{' '}
                  ({sig.trade.risk_pct}% risk) · target {money(sig.trade.target1)}{' '}
                  ({sig.trade.rr}R)
                </p>
              ) : null}
              {(sig?.reasons || []).length > 0 ? (
                <ul className="sl-why">
                  {(sig?.reasons || []).map((r, i) => <li key={i}>{r}</li>)}
                </ul>
              ) : null}
              {(sig?.blockers || []).length > 0 ? (
                <ul className="sl-why sl-why-block">
                  {(sig?.blockers || []).map((b, i) => <li key={i}>{b}</li>)}
                </ul>
              ) : null}
              {mood?.components ? (
                <div className="sl-mood-bars">
                  {Object.entries(mood.components).map(([k, v]) => (
                    <span key={k} className="sl-mood-chip" title={`${k}: ${v}`}>
                      {k} <strong className={v >= 0 ? 'pos' : 'neg'}>
                        {v > 0 ? `+${v}` : v}</strong>
                    </span>
                  ))}
                </div>
              ) : null}
              {(mood?.unavailable || []).length > 0 ? (
                <p className="cm-note">
                  Not scored: {(mood?.unavailable || []).join(' · ')} — a missing
                  input scores zero, never a neutral-positive.
                </p>
              ) : null}
              {/* NOT EVERY FRAME REACHES THE LEDGER (2026-09-23).
                * `_record_signal` is off on the two 5-minute frames. Until
                * 2026-09-22 that was invisible because their signal WAS the
                * daily frame's; it is now the frame's own, so the claim has
                * to carry the exception. The reason is SERVED. */}
              <p className="cm-note" data-testid="sl-signal-ledger">
                Computed on CLOSED bars only, so it never repaints.{' '}
                {sig?.recorded === false
                  ? (sig?.recorded_note
                     || 'This chart\u2019s BUY/SELL is not written to the forward '
                        + 'ledger, so no hit rate is claimed for it.')
                  : 'Every BUY/SELL is written to the forward ledger and scored '
                    + 'against real prices — the hit rate is measured from your '
                    + 'tape, not claimed.'}
              </p>
            </div>
          ) : null}

          {smc && (smc.setups || []).length > 0 ? (
            <div className="sl-smc">
              <h4>Smart Money setups — sweep → BOS → order block → FVG</h4>
              {(smc.setups || []).map((s, i) => (
                <div className="sl-smc-card" key={i}>
                  <div className="sl-smc-head">
                    <span className="sl-smc-score">{s.score}</span>
                    <span>{s.direction === 'bullish' ? '🟢 long' : '🔴 short'}</span>
                    {s.mitigated
                      ? <span className="sl-smc-live">price is at the zone</span>
                      : <span className="sl-basis">
                          {s.distance_pct != null ? `${s.distance_pct}% away` : ''}
                        </span>}
                  </div>
                  <p className="sl-smc-story">{s.narrative}</p>
                  <div className="sl-scroll">
                    <table className="sl-table">
                      <thead>
                        <tr><th>Entry style</th><th>Entry</th><th>Stop</th>
                            <th>Risk</th><th>R:R</th></tr>
                      </thead>
                      <tbody>
                        {Object.entries(s.legs || {}).map(([k, lg]) => (
                          <tr key={k} className={lg.too_tight ? 'sl-row-warn' : ''}>
                            <td>{k.replace(/_/g, ' ')}</td>
                            <td>{money(lg.entry)}</td>
                            <td>{money(lg.stop)}</td>
                            <td>{lg.risk_pct}%</td>
                            <td>
                              {lg.rr}R
                              {lg.too_tight && (
                                <span className="sl-basis" title={lg.warning}> ⚠️ noise</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {Object.values(s.legs || {}).some((lg) => lg.too_tight) ? (
                    <p className="cm-note cm-note-warn">
                      A flagged leg&apos;s stop sits inside this timeframe&apos;s
                      noise — the R is arithmetic, not a plan.
                    </p>
                  ) : null}
                </div>
              ))}
              <p className="cm-note">{smc.note}</p>
            </div>
          ) : null}

          {tradeLevels.length > 0 ? (
            <div className="sl-trades">
              <h4>Entry &amp; stop, computed per band</h4>
              <div className="sl-scroll">
                <table className="sl-table">
                  <thead>
                    <tr>
                      <th>Band</th><th>What</th><th>Side</th><th>Entry</th>
                      <th>Stop</th><th>Target 1</th><th>R:R</th><th>Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tradeLevels.filter((t) => t.trade).map((t, i) => (
                      <tr key={`${t.source}-${t.lo}-${i}`}>
                        <td>{money(t.lo)}–{money(t.hi)}</td>
                        <td>{sourceLabel(t)}</td>
                        <td>{t.trade?.side}</td>
                        <td>{money(t.trade?.entry)}</td>
                        <td>{money(t.trade?.stop)}</td>
                        <td>
                          {money(t.trade?.target1)}
                          <span className="sl-basis"> {t.trade?.target_basis}</span>
                        </td>
                        <td>{t.trade?.rr != null ? `${t.trade.rr}R` : '—'}</td>
                        <td>{t.trade?.risk_pct != null ? `${t.trade.risk_pct}%` : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="cm-note">
                Entry is the edge price reaches first; the stop sits beyond the
                far edge by {data.atr ? `${(data.atr).toFixed(2)} ATR-scaled` : 'a'}
                {' '}buffer, because a stop resting exactly on a visible level is
                the liquidity that gets taken. Size off the stop distance, not
                off conviction.
              </p>
            </div>
          ) : null}

          {orb ? (
            <p className="cm-note">
              <strong>Opening range</strong> ({orb.minutes}m, {orb.session}):{' '}
              {money(orb.lo)}–{money(orb.hi)}. Above it buyers won the session's
              first auction; below it sellers did.
            </p>
          ) : null}

          {bullish && (bullish.patterns || []).length > 0 ? (
            <div className="sl-patterns">
              <h4>Bullish patterns on this timeframe</h4>
              <ul>
                {(bullish.patterns || []).map((p, i) => (
                  <li key={`${p.kind}-${i}`}>
                    <strong>{p.label || p.kind}</strong>
                    {p.confirmed ? ' · confirmed' : ' · forming'}
                    {p.entry != null && (
                      <> · entry {money(p.entry)} · stop {money(p.stop)}
                        {p.target != null && <> · target {money(p.target)}</>}</>
                    )}
                    {!p.cited && <span className="sl-basis"> · no cited source</span>}
                  </li>
                ))}
              </ul>
              {bullish.stats_transfer === false ? (
                <p className="cm-note cm-note-warn">
                  Shape only — Bulkowski&apos;s hit rates and throwback stats were
                  measured on DAILY bars and do not transfer to this timeframe.
                </p>
              ) : null}
              {(bullish.out_of_range || []).length > 0 ? (
                <p className="cm-note">
                  Out of range on this timeframe (needs more bars than the window
                  holds): {(bullish.out_of_range || []).join(', ').replace(/_/g, ' ')}.
                </p>
              ) : null}
            </div>
          ) : null}

          {data.levels_capped ? (
            <p className="cm-note">
              Showing the nearest levels only — there is more structure in this
              window than the table lists.
            </p>
          ) : null}

          <p className="sl-legend">
            <span className="sl-dot" aria-hidden="true">●</span>
            touched inside the last {data.recent_bars} sessions ·
            {' '}<em>single low</em> = price turned there once, so it is a bar
            you can see rather than a floor that has held. Bands are where the
            turns clustered; a stop goes under the low, not at the midpoint.
          </p>
          {(() => {
            const stamp = priceAsOf(data.as_of, data.data_through, Date.now());
            return stamp ? <p className="cm-note sl-asof">{stamp}</p> : null;
          })()}
          {data.note ? <p className="cm-note">{data.note}</p> : null}
          {data.disclaimer ? (
            <div className="cm-disclaimer">{data.disclaimer}</div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

export default SupportLevels;
