/* /chart-maps — the charts-only study board.
 *
 * Ajay 2026-08-15: "I need just maps that you are pulling show… The goal for
 * me is to look at patterns and learn them day by day… Also with then that
 * page show me a previously winning stocks with similar patterns."
 *
 * Three tabs, one tile shape:
 *   📐 Strong VCP    — tight bases from the SEPA scan, base box + pivot + stop
 *   🟢 Back in Demand — pullbacks into a demand zone, band + buy/stop/target
 *   🏆 Past Winners   — setups from OUR ledger that hit target before stop
 *
 * Deliberately no tables. The scanners already have those; this page is the
 * visual index over them, and every tile clicks through to the SEPA detail.
 *
 * HONESTY: tab 3 shows a measured sample of what happened, with the stop-first
 * losses stated next to the wins. Win rates are never compared BETWEEN
 * patterns — their stop brackets differ ~2x, which is the exact comparison the
 * 2026-07-10 pattern audit found broken.
 *
 * Ajay 2026-12-07 (the Audited tab leaves the strip; the page sets TvcScopeContext for the ⇄ TV-style chart): "Can you
 * default trading view on the top not the button on the chart itself the house button but on the top. Also make it
 * available on all Gajjals tabs and hide the gajjals audited tab.. Not using it"
 */
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useStickyTop } from '../hooks/useStickyTop';
import {
  CM_TABS_H_VAR, CM_TABS_SB_VAR, CM_RESTORE_DEADLINE_MS, boardTopScrollY, clearHideRec, leaveAction,
  readStripBox, restoreCmScroll, revealActiveTab, saveCmScroll, snapshotCmScroll, stripEdges, stripOf,
  stripScrollbarPx, takeCmScroll, type CmScrollRec,
} from '../lib/cmPinnedTab';
import { API } from '../lib/apiBase';
import { PatternChart } from '../components/PatternChart';
import { PatternsBoard } from './PatternsPage';
import { InfoButton } from '../components/InfoButton';
import {
  CM_TABS, DEFAULT_SORT, ENTERABLE_KIND, TAB_META, THEMES_FIRST_DEFAULT, defaultMinTier,
  quickBounceStudyText, quickBouncePersistenceText, tabUsageKey, breakingPassText, lidBreakStudyText, sessionNoteText,
  WINNER_SOURCES, boardQuery, isBoardTab, ROOM_TABS, DEFAULT_MIN_ROOM, parseMinRoom,
  parseGrades, gradesParam,
  DEEP_LEVELS, DEEP_LEVEL_LABEL, parseLevels, levelsParam, AMD_GRADE_LABEL,
  AMD_FLIGHT_LABEL, parseFlight, flightParam, flightChip, fetchingLabel,
  UNHIDE_PARAM, parseUnhide, unhideParam,
  dataThrough, isThinSample, parseSort, parseSource, parseTab, parseTier,
  tabSearch, isPlainLeftClick,
  recordLine, scanStamp,
  DEFAULT_ICT_BIAS, DEFAULT_ICT_MICRO, ICT_BIASES, ICT_LEGEND, ICT_MICROS,
  ICT_SOURCE, ictParamRows, ictSource, parseBias, parseMicro,
  type CmBoard, type CmTab, type CmTile,
  splitBlurb, FALLEN_DEPTH_PARAM, isRetiredTab, isGgFamilyTab, isGgWideTab,
  isHiddenTab, isTvcTab, GG_APLUS_TAB, SF_TAB,
} from '../lib/chartMaps';
import { TvcScopeContext } from '../lib/tvcStore';
// The room floor's TWO states come from the one shared list (2026-09-17) — the
// same array the Back in Demand panel renders. See lib/bounceRoom.ts.
import { ROOM_FLOORS } from '../lib/bounceRoom';

/** This toolbar's label for a room floor. The FLOORS are shared (bounceRoom's
 *  ROOM_FLOORS, so the panel and the tiles can never offer different ones); the
 *  WORDING is local, because a dense tile toolbar labels tighter than a panel
 *  select and these buttons have read this way since 2026-09-05.
 *
 *  ONE function, used by the buttons AND by the hidden-count readout that tells
 *  him which button to press — naming a control with a string the control does
 *  not carry is how a readout starts pointing at nothing. */
export function cmRoomLabel(floor: number): string {
  return floor === 0 ? 'Any room' : `🧱 Room ≥ ${floor}%`;
}
const CM_ANY_ROOM_LABEL = cmRoomLabel(0);
import { SupportLevels } from '../components/SupportLevels';
import { SignalLabBoard } from '../components/SignalLabBoard';
import { HottestSectors } from '../components/HottestSectors';
import { ExplosiveGrowth } from '../components/ExplosiveGrowth';
import GrowthArrivalsStrip from '../components/GrowthArrivalsStrip';
import { GROWTH_TAB } from '../lib/growthArrivals';
import GntBoard from '../components/GntBoard';
import BondeBoard from '../components/BondeBoard';
import OvernightTab from '../components/OvernightTab';
import SessionBoard from '../components/SessionBoard';
import HoldingsBoard from '../components/HoldingsBoard';
import EmaFramesBoard from '../components/EmaFramesBoard';
import PotusBoard from '../components/PotusBoard';
import NewsTabBoard from '../components/NewsTabBoard';
import GajjalaBoard from '../components/GajjalaBoard';
import { GG_PAST_APLUS_SUB, GG_STOCKFESSOR_SUB } from '../lib/gajjala';   // 🅰️ 2026-12-13 (spec ptag §3.3): the A+ page's locked sub · 🎓 2026-12-13 (spec stockfessor §3.8): the Stock Fessor page's
import LukBoard from '../components/LukBoard';
import LukModified from '../components/LukModified';   // 2026-12-31: research only, outside GG and outside Luk's own rules
import LongTermBoard from '../components/LongTermBoard';
import GajjalaWatchBoard from '../components/GajjalaWatchBoard';
import CommonWatchGate from '../components/CommonWatchGate';   // 👀 2026-12-26 (common_watch build contract §6)
import QqqFlowChip from '../components/QqqFlowChip';   // 🚦 2026-12-07 (spec qqqflow §3.8): owner-only, Watch head
import { GgTimeWindow } from '../components/GgTimeWindow';
import ReplaysBoard from '../components/ReplaysBoard';
import OrderFlowTab from '../components/OrderFlowTab';   // 🧱 2026-12-07 (orderflow-tab spec §3.5): owner only
import HighAdrTab from '../components/HighAdrTab';
import OversoldTab from '../components/OversoldTab';   // 🪫 2026-12-09 (oversold spec §3.4): table only
import BnfDipTab from '../components/BnfDipTab';   // 🇯🇵 2026-12-10 (bnftab spec §3.C): table only, 🔴 outside GG
import FilingsTab from '../components/FilingsTab';   // 📑 2026-12-16 (filings spec §3.6): table only, 🔴 outside GG
import AnalystTargetsTab from '../components/AnalystTargetsTab';   // 🔭 2026-12-27 (analyst-targets spec §3.7): research only, 🔴 outside GG
import ResearchWatchTab from '../components/ResearchWatchTab';   // 🔬 2026-12-28 (research-watch spec §4): owner only, research only, 🔴 outside GG
import { emaBlinkTabDot, useEmaBlinkTabs } from '../lib/emaBlinkTabs';
import '../styles/emaBlinkTab.css';
import { useCurrentUser } from '../hooks/useUser';
import IpoUpcomingStrip from '../components/IpoUpcomingStrip';
import KeyLevelsBoardNote from '../components/KeyLevelsBoardNote';
import DualMomentumBoardNote from '../components/DualMomentumBoardNote';
import DualMomentumNextInLine from '../components/DualMomentumNextInLine';
import { DmSurgeBoardNote, DmSurgeTileFold } from '../components/DmSurgeNotes';   // 📝 2026-12-20 (spec dm_surge §3.6)
import { DM_FILTER_PARAM, DM_MODE_ALL, DM_MODE_PARAM, dmFiltersParam, parseDmFilters, parseDmMode, type DmFilterKey } from '../lib/dmFilters';
import AthBoardNote from '../components/AthBoardNote';
import ResiliencyBoardNote from '../components/ResiliencyBoardNote';
import FallenBoardNote from '../components/FallenBoardNote';
import FallenCardExtras from '../components/FallenCardExtras';
import Drop10BoardNote from '../components/Drop10BoardNote';
import Drop10CardExtras from '../components/Drop10CardExtras';
import { drop10RefreshMs } from '../lib/drop10';
import HighBetaBoardNote from '../components/HighBetaBoardNote';
import { HB_ALL_PARAM, HB_ALL_ON, HB_DIR_PARAM, HB_FILTER_PARAM, HB_MODE_PARAM, HB_SORT_SWING, HB_VIEW_PARAM, HB_VIEW_SALES, hbFiltersParam, parseHbAll, parseHbDir, parseHbFilters, parseHbMode, parseHbView, type HbDir, type HbFilterKey, type HbView } from '../lib/highBeta';
import { depthToSend } from '../lib/fallen';
import DojiSweepBoardNote from '../components/DojiSweepBoardNote';
import { DJ_BODY_PARAM, DJ_FILTER_PARAM, djBodyToSend, djFiltersParam, parseDjFilters, type DjFilterKey } from '../lib/dojiSweep';
import GoldenCrossBoardNote from '../components/GoldenCrossBoardNote';   // 📈 2026-12-20 (golden_cross spec §3.5)
import { GC_ANGLE_PARAM, GC_MACD_PARAM, GC_RECLAIM_PARAM, GC_TAB, gcAngleParam, gcMacdParam, gcReclaimParam,
         parseGcAngle, parseGcMacd, parseGcReclaim, partitionGoldenCross } from '../lib/goldenCross';
import { RES_FILTER_PARAM, RES_MODE_PARAM, parseResFilters, parseResMode, resFiltersParam, type ResFilterKey } from '../lib/resiliencyFilters';
import UndervalueViewNote from '../components/UndervalueViewNote';
import { UV_VIEW_PARAM, UV_VIEW_PSG, parseUvView, uvViewParam } from '../lib/undervalueView';
import type { IpoCounts } from '../lib/ipoTab';
import HotSectors from '../components/HotSectors';
import GgRunnersStrip from '../components/GgRunnersStrip';
import GgRunChartHost from '../components/GgRunChartHost';
import IndexZones from '../components/IndexZones';
import OverlayLegend from '../components/OverlayLegend';
import { EmaShortNote } from '../components/EmaShortNote';
import { emaShortNote } from '../lib/emaOverlay';
import { emaShown, filterForGrid, filterTile, hiddenForTab, loadHidden, presentGroups,
         saveHidden, studiesWanted, tabFamilies } from '../lib/chartOverlays';

/** Stable empty set so `lockedOverlays` keeps identity on every non-🌀 tab. */
const EMPTY_LOCK: Set<string> = new Set();
import { normalizeSymbol, parseTf, parseWindow, retiredTf } from '../lib/supportLevels';
import { useSepaScanStream } from '../hooks/useSepaScanStream';
import { SepaScanProgress } from '../components/SepaScanProgress';
import { DemandScanProgress } from '../components/DemandScanProgress';
import { useDemandScanProgress } from '../hooks/useDemandScanProgress';
import { CatalystsBoard } from '../pages/Catalysts';
import { HotPullbackBoard } from '../components/HotPullbackBoard';
import { useMyFeatures } from '../hooks/useMyFeatures';
import { RulesInfo } from '../components/RulesInfo';
import { EnterableOnlyToggle } from '../components/EnterableOnlyToggle';
import { MomentumBurstToggle } from '../components/MomentumBurstToggle';
import { readMoreExpandPref, writeMoreExpandPref } from '../lib/cardLadder';
import { BURST_PARAM, burstParam, isBurst, parseBurstParam, pinBurst } from '../lib/momentumBurst';
import { HiddenCount } from '../components/HiddenCount';
import { EnterableFilterProvider } from '../hooks/useEnterableFilter';

/** Non-GG tabs that also carry no 🧨 / 🩳 / 🎯 house controls: their rows take no house chips. */
export const NO_HOUSE_CONTROL_TABS: ReadonlyArray<string> = ['high_adr', 'order_flow', 'oversold', 'bnf_dip', 'stockfessor', 'filings', 'analyst_targets', 'research_watch', 'luk_modified'];   // 🎓 2026-12-13 (stockfessor spec §3.8, Q17): outside GG, no house rows
import { GgHeadPageContext } from '../components/GgFold';
import { ENTERABLE_ON_PARAM, partitionEnterable, type EnterableRead } from '../lib/enterable';
import { BAND_STRUCTURE_KIND_NA, BAND_STRUCTURE_NA_TEXT } from '../lib/bandStructure';
import { StudyNote } from '../components/StudyNote';
import { trackFeature } from '../lib/usageTracker';
import { useCardLive } from '../hooks/useCardLive';
import { cardLiveSymbols, patchTiles } from '../lib/cardLive';

/** Stable empty tile list so the live-patched memo keeps identity with no board. */
const NO_TILES: CmTile[] = [];

/** Background refetch cadence for a left-open tab. Slower than the 10s
 *  warming poll on purpose — this is drift correction, not live data. */
const BOARD_REFRESH_MS = 5 * 60_000;

/* One universe (Ajay 2026-08-25: "Remove all these themes and just do
 * default universe scan"). The picker is gone with it — the server collapses
 * every legacy key to the SEPA `full` alias, so old bookmarked URLs still
 * resolve. */
const UNIVERSE = 'full';

const HowItWorks = (
  <>
    <p>A study board — the same scans you already run, shown as charts instead
      of rows, so the shape is what you remember.</p>
    <p><strong>Order.</strong> The tabs run most-used first (2026-09-06): the
      demand boards lead and a bare Chart Maps link opens on Back in Demand;
      the SEPA slices and the study boards follow. Every tab open is counted,
      so the order is re-cut from the numbers rather than from memory.</p>
    <ul>
      <li><strong>🟢 Back in Demand</strong> — price left a demand zone and has
        come back into it. Band is the zone; BUY / STOP / TARGET are the plan.</li>
      <li><strong>🚀 Breaking</strong> — the zone-edge pass as cards (2026-09-06):
        $1B+ names within 1% under the ceiling of their last supply band, or
        through it today by up to 3%, broke-today first. Red band is the
        ceiling, the dashed line its top, a second band the next proven lid.
        It was the text list on top of Deep Demand; Deep Demand is cards only now.</li>
      <li><strong>📐 Strong VCP</strong> — the SEPA scan named VCP as the entry
        setup <em>and</em> the base scored tight (≥70). The green box is the
        base, the solid line the pivot, the dashed line the suggested stop.</li>
      <li><strong>🧭 ICT</strong> — took the Into Supply slot on 2026-09-03.
        Two clocks: the daily chart sets the key levels (3-candle fractal
        swings and open fair value gaps) and the 60-minute loop wakes only
        when one is tapped. It then looks for the manipulation (a wick through
        the level that fails to close through it), the energetic push back
        that leaves a new gap, the market structure shift, and the inverted-FVG
        entry. Stop under the manipulation wick, target at the next daily
        swing. Every threshold the video does not give is an owner setting,
        listed under the board. No moving averages anywhere in it.</li>
      <li><strong>🗞️ Catalysts</strong> — moved here from its own page on
        2026-09-05. Microcaps moving on a catalyst or chatter, scored on chatter
        vs evidence; cards lead with room to the first supply band overhead
        (open sky first, then the biggest gap) and flag names reversing off a
        demand band. Room and the reversal read are a configured price-structure read
        shared with the Demand board — owner settings, not advice.</li>
      <li><strong>📏 Support Levels</strong> — the only tab that is not a board.
        Search any ticker and pick a zoom (opens on 1 year since 2026-09-06). The
        same clustering rule runs over a 1-month to 5-year frame, and the answers differ on
        purpose: a short read finds the level this week's trade is standing on,
        a long one finds the structural floor. A ● marks a level price has
        actually tested inside the last month — untested year-old structure and
        last week's floor are both support and are not the same claim.</li>
      <li><strong>🏆 Past Winners</strong> — recorded setups that touched their
        measure-rule target <em>before</em> their stop, within 21 bars. The
        dotted vertical is the confirmation bar: study the base to the LEFT of
        it, because that is all you could see at the time.</li>
    </ul>
    <p><strong>Themes.</strong> The S&P indices require positive earnings and US
      domicile, so no quantum name, and none of OKLO / SMR / NNE / ARM, can be
      in them. Those arrive from a hand-kept theme list and are tagged. They
      pass the same trend, knife and liquidity filters as everything else.</p>
    <p><strong>What the win rates are not.</strong> Each pattern's record is read
      against its own target and stop distance. A cup's handle stop is tight and
      a double bottom's stop is far below entry, so a higher win rate does not
      mean a better pattern. Small samples stay labelled as small.</p>
  </>
);

export function ChartMaps() {
  const [params, setParams] = useSearchParams();
  // The Catalysts tab (2026-09-05) mounts a board that is its own access
  // feature (`catalysts`, backend/access/store.py) — being allowed on Chart
  // Maps does not grant it. Offer the tab, and honour ?tab=catalysts, only
  // when the user has it; otherwise the deep link lands on the first tab like
  // any unknown value. Permissive while the features fetch is in flight (the
  // FeatureRoute around this page has already waited for it in practice).
  const feats = useMyFeatures();
  const canCatalysts = !feats.loaded || feats.features.has('catalysts');
  const tabsByFeature = canCatalysts ? CM_TABS : CM_TABS.filter((t) => t !== 'catalysts');
  // 👀 Gajjala's Watch (2026-11-15) is the primary owner's own list — the server answers anyone else `owner_only`, and
  // the tab is not offered to a loaded non-owner (the catalysts shape; spec C4.8). Permissive while /auth/me loads, so
  // his push deep link (?tab=gajjala_watch&focus=SYM) never bounces to the first tab.
  const { user: me, loading: meLoading } = useCurrentUser();
  const canWatch = meLoading || !!me?.is_primary_admin;
  // 🎬 Replays (2026-11-17) — the second owner-only tab, the same gate: offered to the primary owner (and while
  // /auth/me loads), hidden from a loaded non-owner, whose ?tab=replays lands on the first tab (replays spec §3.3).
  // ⏹ RETIRED 2026-11-18 (Ajay: "This is good info stop 1 min tab it was a good experiment") — a retired tab leaves the
  // strip (isRetiredTab) but rawTab / tab below still route its ?tab= deep link to its 🏁 history page.
  // 🙈 HIDDEN 2026-12-07 (Ajay: "hide the gajjals audited tab.. Not using it") — the same shape through a second list
  // (isHiddenTab): off the strip, ?tab=gajjala_audited still mounts its board; NOT retired (its server pass still runs).
  // 🧱 Order Flow (2026-12-07, orderflow-tab spec §3.5) — the third owner-only tab, the same gate: hidden from a loaded
  // non-owner, whose ?tab=order_flow lands on the first tab.
  // 🅰️ Gajjala's A+ (2026-12-13, ptag spec §3.3) — the fourth owner-only tab, the same gate (appended: the chain above is
  // contract-pinned): hidden from a loaded non-owner, whose ?tab=gajjala_aplus lands on the first tab.
  // 🎓 Stock Fessor (2026-12-13, stockfessor spec §3.8) — the fifth owner-only tab, the same gate (appended): hidden from a
  // loaded non-owner, whose ?tab=stockfessor lands on the first tab.
  // 🔬 Research Watch List (2026-12-28, research-watch spec §4) — the sixth owner-only tab, the same gate (appended in both
  // places): hidden from a loaded non-owner, whose ?tab=research_watch lands on the first tab and asks the server for nothing.
  // LUK-MODIFIED (2026-12-31) — the seventh owner-only tab, the same gate in both places: its routes answer nobody else, so a
  // loaded non-owner's ?tab=luk_modified lands on the first tab.
  const tabs = (canWatch ? tabsByFeature : tabsByFeature.filter((t) => t !== 'gajjala_watch' && t !== 'replays').filter((t) => t !== 'order_flow').filter((t) => t !== 'luk_modified').filter((t) => t !== 'gajjala_aplus').filter((t) => t !== SF_TAB).filter((t) => t !== 'research_watch')).filter((t) => !isRetiredTab(t)).filter((t) => !isHiddenTab(t));
  const rawTab = parseTab(params.get('tab'));
  const tab = (rawTab === 'catalysts' && !canCatalysts) || (rawTab === 'gajjala_watch' && !canWatch)
    || (rawTab === 'replays' && !canWatch)
    || (rawTab === 'order_flow' && !canWatch)
    || (rawTab === 'gajjala_aplus' && !canWatch)
    || (rawTab === SF_TAB && !canWatch)
    || (rawTab === 'research_watch' && !canWatch)
    || (rawTab === 'luk_modified' && !canWatch)
    ? parseTab(null) : rawTab;
  /* 📅 runners strip (2026-11-22): 🔥 hides on 🚩 for the owner (and while /auth/me loads); the strip needs a LOADED owner. */
  /* 🅰️ 2026-12-13 (ptag refix): the A+ page lands like 🚩 — 🔥 hidden for the owner (standing "no explanations on
   * landing" rule); the 📅 runners strip below stays 🚩 only. */
  /* 🎓 2026-12-13 (stockfessor spec §3.8): the Stock Fessor page is the same GajjalaBoard locked to one sub — it lands like 🅰️. */
  const hideHot = (tab === 'gajjala' || tab === GG_APLUS_TAB || tab === SF_TAB) && (meLoading || !!me?.is_primary_admin);
  const showRunners = tab === 'gajjala' && !meLoading && !!me?.is_primary_admin;
  /* 📅 2026-11-26 (spec watchrun §3.5): the continuous-chart host also rides 👀 Watch for the loaded primary owner (a 📅
   * Runners roster name opens it there); the strip itself stays 🚩 only. */
  const showRunHost = showRunners || (tab === 'gajjala_watch' && !meLoading && !!me?.is_primary_admin);
  /* ⇄ 2026-12-07 — where the TV-style chart may draw, read by components/TvcMount through TvcScopeContext: on for every
   * Gajjala page that is not retired (isTvcTab); the Watch tab is the owner's own; elsewhere the served owner flag the
   * bars route itself tests (is_primary_admin). A failed /auth/me = not the owner for this visit (fails closed, no
   * retry — accepted, docs/gajjala/tv_default_top_switch_2026_12_07.md). No email, no new fetch. */
  const tvcScope = useMemo(() => ({ on: isTvcTab(tab), watch: tab === 'gajjala_watch', owner: !meLoading && !!me?.is_primary_admin }),
    [tab, meLoading, me?.is_primary_admin]);
  /* 📌 Pinned tab strip + "lands where he was" (Ajay 2026-09-28: "Pin the tab
   * I am in, as I navigate back and fort lost where I am"). lib/cmPinnedTab.ts
   * owns the rules; docs/chart_maps/pinned_tab_strip_2026_09_28.md. */
  const pageRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const sentinelRef = useRef<HTMLDivElement>(null);
  const tabRef = useRef(tab); tabRef.current = tab;
  const pending = useRef<CmScrollRec | null>(null);
  const mountedAt = useRef(0);
  const prevTab = useRef(tab);
  // The bar's height, for boards under it that stick below it (styles.css).
  useStickyTop(barRef, true, { varName: CM_TABS_H_VAR, host: pageRef });
  const [edges, setEdges] = useState({ l: false, r: false });
  const syncStrip = useCallback((reveal: boolean) => {
    const bar = barRef.current, strip = stripOf(bar); if (!bar || !strip) return;
    if (reveal) revealActiveTab(strip);
    const e = stripEdges(readStripBox(strip));
    setEdges((p) => (p.l === e.l && p.r === e.r ? p : e));
    const sb = `${stripScrollbarPx(strip)}px`;
    if (bar.style.getPropertyValue(CM_TABS_SB_VAR) !== sb) bar.style.setProperty(CM_TABS_SB_VAR, sb);
  }, []);
  // Mount (incl. coming BACK) and every tab change, before paint: the active
  // tab is scrolled into view inside the strip — the strip only, never the page.
  useLayoutEffect(() => { syncStrip(true); }, [tab, tabs.length, syncStrip]);
  useEffect(() => {
    const strip = stripOf(barRef.current); if (!strip) return;
    let raf = 0;
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; syncStrip(false); }); };
    strip.addEventListener('scroll', onScroll, { passive: true });
    const RO = typeof ResizeObserver === 'undefined' ? null : ResizeObserver;
    const ro = RO ? new RO(() => syncStrip(false)) : null;   // fades + scrollbar only; a resize NEVER re-reveals
    ro?.observe(strip);
    return () => { strip.removeEventListener('scroll', onScroll); if (raf) cancelAnimationFrame(raf); ro?.disconnect(); };
  }, [syncStrip]);
  /* Take on mount, save on leave — ONE layout effect so StrictMode's dev
   * double mount writes an untaken restore back instead of losing it. The
   * cleanup runs while the old DOM is attached, and `window.location.pathname`
   * is already the destination (pushState runs before the re-render): a
   * ticker page arms the record, the menu or any other page drops it. */
  useLayoutEffect(() => {
    const page = pageRef.current, bar = barRef.current;
    pending.current = takeCmScroll(tabRef.current);
    mountedAt.current = Date.now();
    const cancel = () => { pending.current = null; off(); };
    const evs = ['wheel', 'touchstart', 'keydown', 'mousedown'] as const;
    const off = () => evs.forEach((n) => window.removeEventListener(n, cancel, true));
    if (pending.current) evs.forEach((n) => window.addEventListener(n, cancel, { capture: true, passive: true }));
    // A pending restore written on hide is re-stamped src:'hide', so becoming
    // visible again removes it (clearHideRec) like any other hide record.
    const hide = () => saveCmScroll(pending.current ? { ...pending.current, src: 'hide' }
      : snapshotCmScroll(page, bar, tabRef.current, 'hide'));
    const leave = () => {
      const act = leaveAction(window.location.pathname, !!pending.current);
      saveCmScroll(act === 'keep' ? pending.current
        : act === 'snapshot' ? snapshotCmScroll(page, bar, tabRef.current, 'leave') : null);
    };
    const onVis = () => (document.visibilityState === 'hidden' ? hide() : clearHideRec());
    const onShow = (e: PageTransitionEvent) => { if (e.persisted) clearHideRec(); };
    document.addEventListener('visibilitychange', onVis);
    window.addEventListener('pagehide', hide);
    window.addEventListener('pageshow', onShow);
    return () => {
      off(); document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('pagehide', hide); window.removeEventListener('pageshow', onShow);
      leave();
    };
  }, []);
  // A tab switch from deep in a board opens the new tab at its top, right
  // under the pinned strip. Nothing moves when he is above the strip.
  useEffect(() => {
    if (prevTab.current === tab) return;
    prevTab.current = tab;
    const s = sentinelRef.current, bar = barRef.current; if (!s || !bar) return;
    const navTop = parseFloat(getComputedStyle(bar).top) || 0;
    const y = boardTopScrollY(s.getBoundingClientRect().top, window.scrollY, navTop);
    if (y != null) window.scrollTo({ top: y, left: 0, behavior: 'auto' });
  }, [tab]);
  // Count every tab open (landing or click) — Ajay 2026-09-06: "Move most
  // used tabs to the beginning of the list"; nothing had recorded which tab
  // was open, so the strip's order is re-cut from these counts (Mongo
  // usage_stats `feature:chart-maps:tab:<tab>`). Best-effort, never blocks.
  useEffect(() => { trackFeature(tabUsageKey(tab)); }, [tab]);
  const pattern = params.get('pattern');
  const source = parseSource(params.get('source'));
  // Chart window. Per-tab defaults live on the backend; this only widens the
  // VCP/zones view when Ajay wants more context. Measured legibility ceiling is
  // 255 bars on a Retina display and 127 on a non-Retina one, so 252 is the top
  // option — see docs/sepa/chart_timeframes.md.
  const days = Number(params.get('days')) || undefined;
  const minerviniOnly = params.get('minervini') === 'true';
  const sort = parseSort(params.get('sort'));
  const minTier = parseTier(params.get('min_tier'), tab);
  /* Support tab. Both live in the URL so a level read is shareable and a
   * refresh does not drop you back on an empty search box. */
  const supportSymbol = normalizeSymbol(params.get('symbol'));
  const supportWindow = parseWindow(params.get('window'));
  const supportTf = parseTf(params.get('tf'));
  /* A link written before 2026-09-22 can name a frame that no longer exists.
   * `parseTf` lands it on the nearest surviving one; this is what lets the
   * page SAY that it did, instead of quietly drawing a different chart. */
  const supportTfRetired = retiredTf(params.get('tf'));
  const universe = UNIVERSE;
  /* Reaching vs already reached (Ajay 2026-08-31: "give me toggle reaching vs
   * already reached"). URL-backed so a refresh or a shared link keeps the
   * moment being looked at; only the non-default value is written. */
  const LENS_TABS = tab === 'undervalue' || tab === 'gabbar';
  const rawPhase = params.get('phase');
  // Demand boards have two moments (default reached); the lens tabs have
  // three (default All — their population is a screen the lens narrows).
  const phase = rawPhase === 'approaching' ? 'approaching'
    : rawPhase === 'reached' ? 'reached'
    : LENS_TABS ? 'all' : 'reached';
  const target = params.get('target') === 'order_block' ? 'order_block' : 'zone';
  const setPhase = (v: string) => {
    const next = new URLSearchParams(params);
    if (v === 'approaching') next.set('phase', 'approaching');
    else if (v === 'reached' && LENS_TABS) next.set('phase', 'reached');
    else next.delete('phase');
    setParams(next, { replace: true });
  };
  const setTarget = (v: string) => {
    const next = new URLSearchParams(params);
    if (v === 'order_block') next.set('target', 'order_block');
    else next.delete('target');
    setParams(next, { replace: true });
  };
  /* Room floor (Ajay 2026-09-05: "I need the same logic in Demand and deep
   * demand zone. So that there are stocks that have more room atleast >5%").
   * URL-backed like phase; only the OFF value is written (`room=any`) so the
   * plain tab URL keeps the floor. The floor itself is applied on the server
   * against the LIVE print — the page only asks for it and reports the count. */
  /* 🎯 ENTERABLE (Ajay 2026-09-15: "I only wanna see the stocks that are
   * enterable ... I do not want to see not enterable alerts or stocks in any of
   * the chart maps"). It shipped ON by default with the OFF state at
   * `?show=all`; since 2026-12-22 it is OFF by default (below). Either way the
   * state lives in the URL and nowhere else. No localStorage: a filter he
   * cannot see the state of is a filter that quietly eats a board tomorrow.
   *
   * The KIND is SERVED (`enterable_kind`) with the local map as the fallback
   * before the first payload lands, so moving a tab between `demand` and `n/a`
   * (his call, spec §7.16) is a backend change, not a deploy. */
  /* 2026-12-22 (Ajay: "By default remove the enterable", then "Every Chart Maps tab"): OFF by default on every
   * tab. The ON state is now the visible one and lives in the URL as `?show=enterable`; an old `?show=all` link
   * (and every other value) reads OFF. */
  const enterableOnly = params.get('show') === ENTERABLE_ON_PARAM;
  /* ONE sort setter for the page (2026-09-29): the Sort select and the
   * 🏎️ Dual Momentum toggle both write `?sort=` through it, so the two
   * controls can never write the param two different ways. The default key
   * is removed rather than written, as the select always did.
   * 2026-10-14 b (Ajay: "Can you add sort function on the headers"): it also
   * drops `?hb_dir=` — a 🎢 preset button (or another tab's select) asks for
   * that key in its own first direction, never a flipped header's. */
  const setSortParam = useCallback((key: string) => {
    setParams((p) => {
      const n = new URLSearchParams(p);
      if (key === DEFAULT_SORT) n.delete('sort');
      else n.set('sort', key);
      n.delete(HB_DIR_PARAM);
      return n;
    }, { replace: true });
  }, [setParams]);
  const setEnterableOnly = useCallback((v: boolean) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (v) next.set('show', ENTERABLE_ON_PARAM); else next.delete('show');
      return next;
    }, { replace: true });
  }, [setParams]);

  /* ⚡ MOMENTUM BURST (Ajay 2026-09-24: "Can you add this as a check box in our
   * filters please" → "Pin + badge, hide nothing"). OFF by default; the ON
   * state is `?burst=1` in the URL and nowhere else — same rule as `?show=enterable`.
   * It is NOT sent to the server and is NOT a dependency of `load`: the read
   * already rides on every tile (chart_maps/board.attach_burst), so ticking the
   * box re-orders what is on screen and never refetches. */
  const burstOn = parseBurstParam(params.get(BURST_PARAM));
  const setBurstOn = useCallback((v: boolean) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const val = burstParam(v);
      if (val) next.set(BURST_PARAM, val); else next.delete(BURST_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);

  /* ⊞ EXPAND ALL (his answer 2026-09-25: "Yes, off by default"). One page
   * answer for every card's ▸ more, remembered per browser the 🔥 Hottest way
   * (lib/cardLadder.ts CM_MORE_EXPAND_KEY; never chosen = closed). A card he
   * opens or closes by hand keeps that until this is pressed again. */
  const [moreAll, setMoreAll] = useState<boolean>(() => readMoreExpandPref() === true);

  /* 🎯 UN-HIDE BY REASON (Ajay 2026-09-17: "Can you give me a toggle for the
   * room too? I am not seeing all stocks on the selected filter due to this
   * now"). Every reason the count line already prints becomes a button; the
   * set of un-hidden CODES lives in the URL as `?unhide=room,proximity` and
   * nowhere else — same rule as `?show=enterable`, and for the same reason.
   *
   * It changes WHAT IS DRAWN and nothing else. An un-hidden row is the served
   * BLOCKED: it keeps its ⛔ chip, the phone still will not page it, and no
   * lane will enter it. Nothing here reaches the server — the reason list is
   * already on every row.
   *
   * ONE stable reference for the page (memoised on `params`), handed to the
   * provider and to the grid's own partition, so a chip can never light up
   * while the rows sit still. */
  const unhide = useMemo(() => parseUnhide(params.get(UNHIDE_PARAM)), [params]);
  const toggleReason = useCallback((code: string) => {
    setParams((prev) => {
      // Read the CURRENT param, never a captured copy: clicking `room` and then
      // `not at band` must write both, not replace the first.
      const sel = parseUnhide(prev.get(UNHIDE_PARAM));
      if (sel.has(code)) sel.delete(code); else sel.add(code);
      const spec = unhideParam(sel);
      const next = new URLSearchParams(prev);
      if (spec) next.set(UNHIDE_PARAM, spec); else next.delete(UNHIDE_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);

  const ROOM_TAB = ROOM_TABS.includes(tab);
  const minRoom = parseMinRoom(params.get('room'));
  const setRoom = (v: 'floor' | 'any') => {
    const next = new URLSearchParams(params);
    if (v === 'any') next.set('room', 'any'); else next.delete('room');
    setParams(next, { replace: true });
  };
  /* 🩹 Deep Demand arrival level (Ajay 2026-09-16: "can you do level 4 and give
   * me filters for that"). Multi-select, all three ON by default — which is the
   * same board as no filter at all, so only a NARROWING selection is written to
   * the URL (`?levels=3,4`), exactly like phase and room. Turning every chip off
   * is meaningless and normalises back to all: the page can never ask for an
   * empty board, and neither can a hand-typed URL (the parser fails open, as
   * does the server's). NOT `?level=` — that one is the gabbar tab's band-type
   * lens and is untouched. */
  /* 🌀 AMD grade filter (Ajay 2026-09-17: "I wanna see all AMD and also
   * filterable AMD ... I wanna know any new stocks are are are getting
   * manipulated and about to be Distrubuted too ... Feel free to bring stocks
   * that are getting distributed too but I need to see it as a filter").
   *
   * The nightly sweep stores every name at every grade; this tab served only
   * the turning one and dropped 86% of its own document. Multi-select, and
   * NOTHING selected normalises back to the server default (the turning grade)
   * rather than asking for an empty board — same rule as the level chips. */
  /** The server's own ceiling (chart_maps.board.LIMIT_MAX). Asking for less is
 *  how "Showing 24 of 587" happened. */
const BOARD_LIMIT = 80;

const GRADE_TAB = tab === 'amd' || tab === 'keltner';
  const gradeSel = useMemo(() => parseGrades(params.get('grades')), [params]);
  // No `grades_all` collapse here: this runs before `data` exists, and the
  // explicit list says the same thing to the server as "all" does.
  const gradesSpec = GRADE_TAB ? (gradesParam(gradeSel) ?? undefined) : undefined;
  const toggleGrade = (g: string) => {
    const sel = new Set(gradeSel);
    if (sel.has(g)) sel.delete(g); else sel.add(g);
    const spec = gradesParam(sel);
    const next = new URLSearchParams(params);
    if (spec) next.set('grades', spec); else next.delete('grades');
    setParams(next, { replace: true });
  };

  /* 🔻 The AMD cycle IN FLIGHT (Ajay 2026-09-17: "Today its not granular we do
   * not show potentially or in the flight mani pulation i wanna see those").
   * Live states, read against the base edge on today's own low — unconfirmed
   * until the close, and the control says so. AMD only. */
  const FLIGHT_TAB = tab === 'amd';
  const flightSel = useMemo(() => parseFlight(params.get('flight')), [params]);
  const flightSpec = FLIGHT_TAB ? (flightParam(flightSel) ?? undefined) : undefined;
  const toggleFlight = (k: string) => {
    const sel = new Set(flightSel);
    if (sel.has(k)) sel.delete(k); else sel.add(k);
    // Passing the universe here (a closure, so `data` exists by now) lets an
    // ALL-selected set collapse to no param — every state on is the same board
    // as no filter, and a URL that says so would send a pointless narrowing.
    const spec = flightParam(sel, data?.flight_states);
    const next = new URLSearchParams(params);
    if (spec) next.set('flight', spec); else next.delete('flight');
    setParams(next, { replace: true });
  };

  /* 🏎️ Dual Momentum filter boxes (Ajay 2026-09-29: "Can you add AMD raided
   * and near demand zone and near lower Key level filters to dual momentum
   * please"). The ticked set lives in the URL as `?dm=amd,zone,level` and
   * nowhere else; it rides to the server on this tab only, where every box
   * runs over the whole pool BEFORE the cut — so a tick refetches. The boxes'
   * checked state is the SERVED `on`, never this parse. */
  const dmSel = useMemo(() => parseDmFilters(params.get(DM_FILTER_PARAM)), [params]);
  const dmSpec = tab === 'dual_momentum' ? (dmFiltersParam(dmSel) ?? undefined) : undefined;
  const toggleDmFilter = useCallback((key: string) => {
    setParams((prev) => {
      // Read the CURRENT param, never a captured copy: ticking 🌀 then 🔑
      // must write both.
      const sel = parseDmFilters(prev.get(DM_FILTER_PARAM));
      if (sel.has(key as DmFilterKey)) sel.delete(key as DmFilterKey); else sel.add(key as DmFilterKey);
      const spec = dmFiltersParam(sel);
      const next = new URLSearchParams(prev);
      if (spec) next.set(DM_FILTER_PARAM, spec); else next.delete(DM_FILTER_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  /* … and how they combine (Ajay 2026-09-29: "How can I see all of these? at
   * the same time? is there a check box selection?"). ANY is the default and
   * leaves no param; the "must match all" switch writes `?dm_mode=all`. The
   * switch's checked state is the SERVED mode, never this parse. */
  const dmModeSpec = tab === 'dual_momentum' && parseDmMode(params.get(DM_MODE_PARAM)) === DM_MODE_ALL
    ? DM_MODE_ALL : undefined;
  const toggleDmMode = useCallback(() => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (parseDmMode(prev.get(DM_MODE_PARAM)) === DM_MODE_ALL) next.delete(DM_MODE_PARAM);
      else next.set(DM_MODE_PARAM, DM_MODE_ALL);
      return next;
    }, { replace: true });
  }, [setParams]);

  /* 🛡️ Resiliency boxes (Ajay 2026-09-30: "Can you build me a new tab-
   * Resileincy."). Copies of the 🏎️ handlers on `?res=` / `?res_mode=`: the
   * ticked set lives in the URL only, rides to the server on this tab only,
   * and the boxes' checked state is the SERVED `on`, never this parse. */
  const resSel = useMemo(() => parseResFilters(params.get(RES_FILTER_PARAM)), [params]);
  const resSpec = tab === 'resiliency' ? (resFiltersParam(resSel) ?? undefined) : undefined;
  const toggleResFilter = useCallback((key: string) => {
    setParams((prev) => {
      // Read the CURRENT param, never a captured copy: ticking 🛡️ T1 then 📈
      // must write both.
      const sel = parseResFilters(prev.get(RES_FILTER_PARAM));
      if (sel.has(key as ResFilterKey)) sel.delete(key as ResFilterKey); else sel.add(key as ResFilterKey);
      const spec = resFiltersParam(sel);
      const next = new URLSearchParams(prev);
      if (spec) next.set(RES_FILTER_PARAM, spec); else next.delete(RES_FILTER_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  const resModeSpec = tab === 'resiliency' && parseResMode(params.get(RES_MODE_PARAM)) === DM_MODE_ALL
    ? DM_MODE_ALL : undefined;
  const toggleResMode = useCallback(() => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (parseResMode(prev.get(RES_MODE_PARAM)) === DM_MODE_ALL) next.delete(RES_MODE_PARAM);
      else next.set(RES_MODE_PARAM, DM_MODE_ALL);
      return next;
    }, { replace: true });
  }, [setParams]);

  /* 🎢 High Beta boxes (Ajay 2026-10-14: "give me all 3 categories").
   * Copies of the 🛡️ handlers on `?hb=` / `?hb_mode=`, plus the green-names
   * switch on `?hb_all=1` (AMENDMENTS A1: red only by default). The ticked
   * set lives in the URL only, rides to the server on this tab only, and
   * every control's checked state is the SERVED one, never this parse. */
  const hbSel = useMemo(() => parseHbFilters(params.get(HB_FILTER_PARAM)), [params]);
  const hbSpec = tab === 'high_beta' ? (hbFiltersParam(hbSel) ?? undefined) : undefined;
  const toggleHbFilter = useCallback((key: string) => {
    setParams((prev) => {
      const sel = parseHbFilters(prev.get(HB_FILTER_PARAM));
      if (sel.has(key as HbFilterKey)) sel.delete(key as HbFilterKey); else sel.add(key as HbFilterKey);
      const spec = hbFiltersParam(sel);
      const next = new URLSearchParams(prev);
      if (spec) next.set(HB_FILTER_PARAM, spec); else next.delete(HB_FILTER_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  const hbModeSpec = tab === 'high_beta' && parseHbMode(params.get(HB_MODE_PARAM)) === DM_MODE_ALL
    ? DM_MODE_ALL : undefined;
  const toggleHbMode = useCallback(() => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (parseHbMode(prev.get(HB_MODE_PARAM)) === DM_MODE_ALL) next.delete(HB_MODE_PARAM);
      else next.set(HB_MODE_PARAM, DM_MODE_ALL);
      return next;
    }, { replace: true });
  }, [setParams]);
  const hbAll = tab === 'high_beta' && parseHbAll(params.get(HB_ALL_PARAM));
  const toggleHbAll = useCallback(() => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (parseHbAll(prev.get(HB_ALL_PARAM))) next.delete(HB_ALL_PARAM);
      else next.set(HB_ALL_PARAM, HB_ALL_ON);
      return next;
    }, { replace: true });
  }, [setParams]);
  /* 🎢 header sorts + the Price | Sales view (2026-10-14 b; Ajay: "Can you
   * add sort function on the headers and also 5 day and 21 days columns ...
   * and also add sales tab make it like hot sector"). A header tap is ONE
   * URL write (so ONE board fetch): `sort` = the served column key, `hb_dir`
   * only when it differs from that column's served first direction (dir
   * null = deleted). β × drop in its first direction is the default page, so
   * both are deleted — the default request stays the default request (the
   * membership snapshot rule). The direction rides to the server on this
   * tab only. `hb_view` is FE-only: the same served rows, other columns, so
   * it never enters boardQuery and a switch fires no fetch. */
  const hbDir = tab === 'high_beta' ? (parseHbDir(params.get(HB_DIR_PARAM)) ?? undefined) : undefined;
  const setHbSort = useCallback((key: string, dir: HbDir | null) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (key === HB_SORT_SWING && !dir) next.delete('sort'); else next.set('sort', key);
      if (dir) next.set(HB_DIR_PARAM, dir); else next.delete(HB_DIR_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  /* 🕯️ Doji Sweep chips (Ajay 2026-10-16, K3: "Yes, any read; chips narrow").
   * The 🎢 handlers on `?dj=`: the ticked set lives in the URL only, rides to
   * the server on this tab only, and every box's checked state is the SERVED
   * one, never this parse. Every ticked chip must pass (no mode switch). */
  const djSel = useMemo(() => parseDjFilters(params.get(DJ_FILTER_PARAM)), [params]);
  const djSpec = tab === 'doji_sweep' ? (djFiltersParam(djSel) ?? undefined) : undefined;
  const toggleDjFilter = useCallback((key: string) => {
    setParams((prev) => {
      const sel = parseDjFilters(prev.get(DJ_FILTER_PARAM));
      if (sel.has(key as DjFilterKey)) sel.delete(key as DjFilterKey); else sel.add(key as DjFilterKey);
      const spec = djFiltersParam(sel);
      const next = new URLSearchParams(prev);
      if (spec) next.set(DJ_FILTER_PARAM, spec); else next.delete(DJ_FILTER_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  const hbView = parseHbView(params.get(HB_VIEW_PARAM));
  const setHbView = useCallback((v: HbView) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (v === HB_VIEW_SALES) next.set(HB_VIEW_PARAM, HB_VIEW_SALES); else next.delete(HB_VIEW_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);

  /* 🏷️ Under Value vs peers (Ajay 2026-09-29: "Use the same tab actually").
   * The view lives in the URL as `?uv=peers` and rides on the undervalue tab
   * only; absent = the 💎 view (server default). The PRESSED toggle button is
   * the SERVED `undervalue_view.view`, never this parse. */
  const uvView = tab === 'undervalue' ? parseUvView(params.get(UV_VIEW_PARAM)) : UV_VIEW_PSG;
  const setUvView = useCallback((v: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const val = uvViewParam(parseUvView(v));
      if (val) next.set(UV_VIEW_PARAM, val); else next.delete(UV_VIEW_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);

  /* 📉 Down 40%+ depth view (Ajay 2026-10-02: "stocks that dropped more than
   * 40% lowers …"). The step lives in the URL as `?depth=` and rides on this
   * tab only; absent = the served default step. The PRESSED button is the
   * SERVED `on`, never this parse, and a click on the served default deletes
   * the param (fallen.depthToSend). */
  const fallenDepth = tab === 'fallen' ? (params.get(FALLEN_DEPTH_PARAM) || undefined) : undefined;
  /* 🕯️ Doji Sweep body switch (`?dj_body=`) — the 📉 depth rule: rides on this
   * tab only, absent = the served default step, pressed = the served `on`. */
  const djBody = tab === 'doji_sweep' ? (params.get(DJ_BODY_PARAM) || undefined) : undefined;
  /* 📈 Golden Cross filters (Ajay 2026-12-20: "May be worth showing MAC D to be over the zero line? to find the right
   * uptrends?" · the angle: "Show all, I pick" · 2026-12-21: "In the golder cross just give am filter that says
   * reclaiming 200 MA"). URL-ONLY and CLIENT-ONLY: `gc_macd` / `gc_reclaim` / `gc_angle` hide drawn tiles in the
   * browser, are never sent to the server and are not in `load`'s deps — a tick or a slide fires no refetch. Each
   * setter writes ONLY what gcMacdParam / gcReclaimParam / gcAngleParam return (null → the key is deleted), so the
   * default view's URL stays clean; "show all" clears all three in ONE navigation. */
  const gcMacdOnly = parseGcMacd(params.get(GC_MACD_PARAM));
  const gcMinAngle = parseGcAngle(params.get(GC_ANGLE_PARAM));
  const gcReclaimOnly = parseGcReclaim(params.get(GC_RECLAIM_PARAM));
  const setGcMacd = useCallback((on: boolean) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const val = gcMacdParam(on);
      if (val) next.set(GC_MACD_PARAM, val); else next.delete(GC_MACD_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  const setGcReclaim = useCallback((on: boolean) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const val = gcReclaimParam(on);
      if (val) next.set(GC_RECLAIM_PARAM, val); else next.delete(GC_RECLAIM_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  const setGcAngle = useCallback((n: number) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const val = gcAngleParam(n);
      if (val) next.set(GC_ANGLE_PARAM, val); else next.delete(GC_ANGLE_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);
  const gcShowAll = useCallback(() => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const m = gcMacdParam(false);
      if (m) next.set(GC_MACD_PARAM, m); else next.delete(GC_MACD_PARAM);
      const a = gcAngleParam(0);
      if (a) next.set(GC_ANGLE_PARAM, a); else next.delete(GC_ANGLE_PARAM);
      const r = gcReclaimParam(false);
      if (r) next.set(GC_RECLAIM_PARAM, r); else next.delete(GC_RECLAIM_PARAM);
      return next;
    }, { replace: true });
  }, [setParams]);

  const DEEP_TAB = tab === 'deep_demand';
  const levelSel = useMemo(() => parseLevels(params.get('levels')), [params]);
  const levelsSpec = levelsParam(levelSel) ?? 'all';
  const toggleLevel = (n: number) => {
    const sel = new Set(levelSel);
    if (sel.has(n)) sel.delete(n); else sel.add(n);
    const spec = levelsParam(sel);
    const next = new URLSearchParams(params);
    if (spec) next.set('levels', spec); else next.delete('levels');
    setParams(next, { replace: true });
  };
  const [gabbarLevel, setGabbarLevel] = useState('all');
  const [gabbarTouchingOnly, setGabbarTouchingOnly] = useState(false);
  /* ICT (Ajay 2026-09-03): which side of the sweep, and which trigger clock.
   * URL-backed like phase/target so a shared link keeps the read; only the
   * non-default value is written so the plain tab URL stays clean. */
  const bias = parseBias(params.get('bias'));
  const micro = parseMicro(params.get('micro'));
  const setIctParam = (key: 'bias' | 'micro', v: string, dflt: string) => {
    const next = new URLSearchParams(params);
    if (v && v !== dflt) next.set(key, v); else next.delete(key);
    setParams(next, { replace: true });
  };
  const [themesFirst, setThemesFirst] = useState(THEMES_FIRST_DEFAULT);
  const [data, setData] = useState<CmBoard | null>(null);
  /* 📉 Down 40%+: the depth setter reads the SERVED steps (declared after
   * `data`, which it needs). See `fallenDepth` above. */
  const fallenBoard = data?.fallen_board ?? null;
  const setFallenDepth = useCallback((key: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const val = depthToSend(fallenBoard, key);
      if (val) next.set(FALLEN_DEPTH_PARAM, val); else next.delete(FALLEN_DEPTH_PARAM);
      return next;
    }, { replace: true });
  }, [setParams, fallenBoard]);
  /* 🕯️ Doji Sweep: the body setter reads the SERVED steps (dojiSweep.djBodyToSend
   * — the served default or an unknown step deletes the param). */
  const djBoard = data?.doji_sweep_board ?? null;
  const setDjBody = useCallback((key: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      const val = djBodyToSend(djBoard, key);
      if (val) next.set(DJ_BODY_PARAM, val); else next.delete(DJ_BODY_PARAM);
      return next;
    }, { replace: true });
  }, [setParams, djBoard]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  /* Live scan progress. Ajay 2026-08-17: "can you give realtime ticker scan
   * progress like other tabs in SEPA".
   *
   * This board never scans on its own — it reads `scanner.load_latest()` and
   * the demand cache. So the honest wiring is not a fake progress bar over a
   * board fetch: it is the SAME SEPA scan stream the other tabs watch, started
   * from here, with the board reloading when it lands. Same hook, same
   * component, same events — nothing re-implemented. */
  const stream = useSepaScanStream();
  const wasScanning = useRef(false);

  /* Whoever asked LAST owns the board. A cold board computes for seconds, a
   * warm one answers instantly - so flipping tab/phase/target while a slow
   * request is in flight let the STALE response land last and repaint the
   * old board under the new toggles (same race Ajay hit on the Support tab
   * zoom, 2026-08-31). */
  /* Declared ABOVE `load` on purpose: `load`'s dependency array reads it so a
   * study toggle refetches, and a const declared further down is in its
   * temporal dead zone at that point. */
  const [hiddenOverlays, setHiddenOverlays] = useState<Set<string>>(() => loadHidden());

  /* THE ONE BIT OF THE OVERLAY STATE THE FETCH ACTUALLY DEPENDS ON.
   *
   * `load` used to list `hiddenOverlays` itself, and `toggleOverlay` builds a
   * NEW Set on every click — so ticking ANY of the twelve families, including
   * the pure client-side filters (demand, now, trade), rebuilt `load`, flipped
   * the spinner on and refetched all 24 tiles. The 2026-09-12 note promised
   * "it refetches on the CROSSING only"; this is the line that makes that
   * true. Only the boolean crossing changes identity, so a client-side tick
   * stays client-side.
   *
   * `tabHidden` is the same set with the TAB'S OWN family forced visible: both
   * study families are off by default, so KC Coiled would otherwise open as a
   * grid of bare candles with its channel filtered out. */
  const wantStudies = studiesWanted(hiddenOverlays);
  const tabHidden = useMemo(
    () => hiddenForTab(hiddenOverlays, tab), [hiddenOverlays, tab]);
  /* 📈 Golden Cross (2026-12-20) locks TWO families — the 50 and the 200 are the cross — via `tabFamilies`. */
  const lockedOverlays = useMemo(() => {
    const fams = tabFamilies(tab);
    return fams.length ? new Set(fams) : EMPTY_LOCK;
  }, [tab]);

  const boardSeq = useRef(0);
  const load = useCallback(async () => {
    const my = ++boardSeq.current;
    setErr(null);
    // `/chart-maps` answers an unknown `tab` with the VCP board rather than a
    // 404, so fetching it for the Support tab would quietly draw the wrong
    // charts under the right heading.
    if (!isBoardTab(tab)) { setData(null); setLoading(false); return; }
    /* BOARD_LIMIT — Ajay 2026-09-18: "Only seeing 24 stocks", on an AMD board
     * whose own footer read "Showing 24 of 587 matches". The page had always
     * asked for 24 (gabbar alone asked for 80); the server's ceiling is
     * board.LIMIT_MAX = 80. So every tab now asks for the ceiling.
     *
     * This is NOT the whole fix and the footer still says so: 80 of 587 is
     * still a cut. Reaching all 587 needs paging, which needs LIMIT_MAX to move
     * and a "next" control — a separate build.
     *
     * Safe because the AMD board sorts BEFORE it cuts (turning_bullish.board:
     * `hits.sort(key=_key)` then `hits[:limit]`), so a bigger page is more of
     * the same ranking, not a different one. Where a sort runs AFTER the cut —
     * the 🪜 band-structure ordering — the board already says out loud that it
     * ranks the page, and that stays true at 80. */
    const q = boardQuery({ tab, limit: BOARD_LIMIT, days,
                           universe, themesFirst, pattern,
                           source, minerviniOnly, sort, minTier, gabbarLevel,
                           gabbarTouchingOnly, phase, target, bias, micro,
                           minRoom: ROOM_TAB ? minRoom : undefined,
                           grades: gradesSpec,
                           flight: flightSpec,
                           levels: levelsSpec,
                           dmFilters: dmSpec,
                           dmMode: dmModeSpec,
                           resFilters: resSpec,
                           resMode: resModeSpec,
                           hbFilters: hbSpec,
                           hbMode: hbModeSpec,
                           hbAll,
                           hbDir,
                           uvView, fallenDepth,
                           djFilters: djSpec, djBody });
    // The three study overlays are computed server-side and cost real time on
    // 60 tiles, so they are requested ONLY while one of their checkboxes is on
    // (Ajay 2026-09-12: default is supply/demand + order blocks alone).
    const qs = wantStudies ? `${q}&studies=true` : q;
    try {
      const r = await fetch(`${API}/chart-maps?${qs}`, {
        credentials: 'include', cache: 'no-store',
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const payload = await r.json();
      if (my !== boardSeq.current) return;
      setData(payload);
    } catch (e: any) {
      if (my !== boardSeq.current) return;
      setErr(String(e?.message ?? e));
    } finally {
      if (my === boardSeq.current) setLoading(false);
    }
  }, [tab, days, universe, themesFirst, pattern, source, minerviniOnly, sort, minTier, gabbarLevel, gabbarTouchingOnly, phase, target, bias, micro, ROOM_TAB, minRoom, levelsSpec, gradesSpec, flightSpec, dmSpec, dmModeSpec, resSpec, resModeSpec, hbSpec, hbModeSpec, hbAll, hbDir, uvView, fallenDepth, djSpec, djBody, wantStudies]);

  useEffect(() => { setLoading(true); void load(); }, [load]);

  // A finished scan rewrites the file this board reads, so pull it again. Edge-
  // triggered on the scanning->done transition, not on `phase === 'done'`,
  // which would refetch on every render once the scan ended.
  useEffect(() => {
    if (stream.scanning) { wasScanning.current = true; return; }
    if (wasScanning.current) {
      wasScanning.current = false;
      void load();
    }
  }, [stream.scanning, load]);

  // The demand board warms in a background thread on the server and answers
  // instantly with warming:true rather than holding the connection open (a
  // cold 1,500-name pass outlives Cloudflare's ~100s cut). Poll until it lands.
  useEffect(() => {
    if (pollRef.current) { window.clearInterval(pollRef.current); pollRef.current = null; }
    if (!data?.warming) return;
    pollRef.current = window.setInterval(() => { void load(); }, 10_000);
    return () => { if (pollRef.current) window.clearInterval(pollRef.current); };
  }, [data?.warming, load]);

  /* A left-open tab is how this board actually gets used — and until
   * 2026-08-25 it NEVER refetched on its own: the zones tab froze at its
   * 10:57 reload and disagreed with the server for an hour while fresh scans
   * landed ("UI is not updating with what you are saying"). Slow clock,
   * visible-tab only, no spinner. The re-render this forces is also what
   * keeps the freshness stamp's "Scanned Xm ago" ticking instead of frozen
   * at whatever it said when the tab was last touched. */
  useEffect(() => {
    const t = window.setInterval(() => {
      if (!document.hidden) void load();
    }, BOARD_REFRESH_MS);
    return () => window.clearInterval(t);
  }, [load]);

  /* 🔻 Down 10%+ today is LIVE in market hours: re-read it on the SERVED
   * cadence (drop10_board.refresh_sec, the server's own cache freshness) while
   * the tab is visible. Off after the close and overnight (null). */
  const drop10Every = tab === 'drop10' ? drop10RefreshMs(data?.drop10_board) : null;
  useEffect(() => {
    if (!drop10Every) return;
    const t = window.setInterval(() => {
      if (!document.hidden) void load();
    }, drop10Every);
    return () => window.clearInterval(t);
  }, [drop10Every, load]);
  /* 🎢 High Beta reads today's move LIVE in market hours too: the same helper
   * on its own served cadence (high_beta_board.refresh_sec). */
  const hbEvery = tab === 'high_beta' ? drop10RefreshMs(data?.high_beta_board) : null;
  useEffect(() => {
    if (!hbEvery) return;
    const t = window.setInterval(() => {
      if (!document.hidden) void load();
    }, hbEvery);
    return () => window.clearInterval(t);
  }, [hbEvery, load]);

  /* The demand scan's live counter, polled faster than the board itself. The
   * board key is the universe the SERVER resolved (`universe_key`) — asking
   * for progress under a key the server didn't scan returns a permanent
   * idle. */
  // The ICT tab warms its OWN engine (ict_board cache), not the demand scan —
  // polling the demand counter for it would report a permanent idle.
  const demandProgress = useDemandScanProgress(
    data?.universe_key || universe, Boolean(data?.warming) && tab !== 'ict' && tab !== 'key_levels'
      && tab !== 'dual_momentum' && tab !== 'ath' && tab !== 'drop10' && tab !== 'fallen' && tab !== 'resiliency'
      && tab !== 'high_beta' && tab !== 'doji_sweep' && tab !== 'golden_cross');

  /* Live cards (2026-10-16). Ajay, three messages:
   *   "Can you make this chart more live please like when its 24 hour or todays entry"
   *   (screenshot of the ticker page header: "$2.77 ↑ $1.41 (+103.68%) Today · Live")
   *   "actual price is this  above but it stale value"
   * The cards poll; the words are served. Every tile on a board tab re-reads its
   * today bar and now line from POST /chart-maps/live (hooks/useCardLive) and the
   * answer is spliced in by lib/cardLive.patchTiles — the last bar and the
   * tone-now lines only. The 5-min board refetch still owns everything else. */
  const liveSyms = useMemo(() => cardLiveSymbols(data?.tiles), [data?.tiles]);
  const cardLive = useCardLive(liveSyms, isBoardTab(tab) && !data?.warming,
                               { resetKey: data, initialSession: data?.tape_session ?? null });
  const liveTiles = useMemo(() => patchTiles(data?.tiles || NO_TILES, cardLive.answer),
                            [data?.tiles, cardLive.answer]);

  /* Freshness line under the toolbar — see the render-site comment. Recomputed
   * per render; the board refetches on every scan/refresh so a live "now" is
   * at most one poll interval stale. The card poll's served footer word joins
   * the same line (no new chrome). */
  const stampPart = scanStamp(data?.generated_at ?? data?.scan_generated_at, Date.now());
  const throughPart = dataThrough(liveTiles);
  const freshness = !data?.warming && (stampPart || throughPart || cardLive.footer)
    ? [stampPart, throughPart, cardLive.footer].filter(Boolean).join(' \u00b7 ')
    : null;

  const setTab = (t: CmTab) => {
    setParams(new URLSearchParams(tabSearch(params, t)), { replace: true });
  };

  const setPattern = (p: string | null) => {
    const next = new URLSearchParams(params);
    next.set('tab', 'winners');
    if (p) next.set('pattern', p); else next.delete('pattern');
    setParams(next, { replace: true });
  };

  /* Support tab. Written to the URL, not to component state, so the read is
   * shareable and survives a refresh — the same reason `pattern` lives there.
   * Not `replace: true` for the symbol: looking up four tickers in a row should
   * leave four back-button steps, which is how you compare them. */
  const setSupportSymbol = (sym: string) => {
    const next = new URLSearchParams(params);
    next.set('tab', 'support');
    const s = normalizeSymbol(sym);
    if (s) next.set('symbol', s); else next.delete('symbol');
    setParams(next);
  };

  const setSupportWindow = (w: string) => {
    const next = new URLSearchParams(params);
    next.set('tab', 'support');
    next.set('window', w);
    setParams(next, { replace: true });
  };

  /** BOTH halves of the chart view in ONE URL write.
   *
   *  Ajay 2026-08-29: "now the charts do not let me use yearly and monthly".
   *  Cause: the window and timeframe setters each built a fresh
   *  URLSearchParams from the SAME `params` snapshot, so calling them back to
   *  back in one handler meant the second silently discarded the first —
   *  picking "Daily · 1 year" set window=1y while the old tf=15m survived,
   *  and the chart stayed intraday. One setter, one write, no lost half.
   */
  const setSupportView = (w: string, t: string) => {
    const next = new URLSearchParams(params);
    next.set('tab', 'support');
    next.set('window', w);
    // Daily is the default, so it leaves the URL clean — a shared link of an
    // untouched tab looks exactly like it did before the dropdown existed.
    if (t && t !== 'daily') next.set('tf', t); else next.delete('tf');
    setParams(next, { replace: true });
  };

  /* The SERVED kind wins; the local map is only the fallback before the first
   * payload lands (and for the half second a previous tab's payload is still on
   * screen, which is why `data.tab` is checked).
   * 🚩 2026-11-28 (Ajay: "remove these enterable and rules things from Gajjalas"): on the Gajjala family
   * (GG_FAMILY_TABS) the 🎯 box is gone, so the filter is INERT there — kind 'n/a' and OFF into the provider —
   * whatever `?show=` holds. The URL is never written here: every other tab keeps his remembered choice. */
  const ggFamilyTab = isGgFamilyTab(tab);
  const enterableKind = ggFamilyTab ? 'n/a' : (((data?.tab ?? tab) === tab ? data?.enterable_kind : null)
    ?? ENTERABLE_KIND[tab] ?? 'demand');
  const enterableOnlyHere = enterableOnly && !ggFamilyTab;

  const rawTiles = liveTiles;

  /* 🪜 WHICH KIND OF ROWS THIS TAB HAS, served (board.band_structure_kind →
   * band_structure.kind_for_tab → enterable.KIND_BY_TAB — one map, not a second
   * one). Same served-wins / local-fallback rule as the 🎯 kind above, for the
   * same reason: the banner must follow the tab the payload is FOR.
   *
   * The backend attaches `band_structure_study` on EVERY request, kind or no
   * kind, so without this check the "ordered by ceiling thickness" banner and
   * its three-group fallback note render over Strong VCP, Past Winners, S3
   * Topping, Earnings Flow, 0DTE and Under Value — boards whose rows are not
   * price bands, that carry no band read and are not ordered by one. */
  const bandKind = ((data?.tab ?? tab) === tab ? data?.band_structure_kind : null)
    ?? ENTERABLE_KIND[tab] ?? 'demand';
  const bandNa = String(bandKind) === BAND_STRUCTURE_KIND_NA;
  /* …and what those six tabs say INSTEAD — the 🎯 n/a precedent, which puts
   * that sentence on the page (HiddenCount's "no demand read for this tab")
   * rather than behind a sort dropdown they do not have.
   *
   * THE SENTENCE IS SERVED, in this order: the payload-level
   * `band_structure_na_text`, then the first tile that carries one
   * (band_structure.read → na_text). It used to be taken off the FIRST TILE
   * only — so an n/a tab that came back with ZERO tiles (0DTE outside the
   * session) rendered NEITHER the banner, suppressed on purpose, NOR this
   * line: the page went silent about a tab it has nothing to rank on, which is
   * the failure this surface has already been caught on twice.
   *
   * The KIND is served whether or not a tile is, so the kind decides the line
   * and `BAND_STRUCTURE_NA_TEXT` — the mirror of band_structure.NA_TEXT,
   * pinned to it character for character in bandStructure.test.ts — fills it
   * when no payload carried a sentence. The page still assembles none of its
   * own wording. */
  const bandNaText = useMemo(() => {
    const served = data?.band_structure_na_text;
    if (typeof served === 'string' && served.trim()) return served.trim();
    for (const t of rawTiles) {
      const s = t.band_structure?.na_text;
      if (typeof s === 'string' && s.trim()) return s.trim();
    }
    return BAND_STRUCTURE_NA_TEXT;
  }, [data?.band_structure_na_text, rawTiles]);
  /* The chart ledger (Ajay 2026-08-31: "Chart feel so clumsy can you give me
   * a ledger and some check boxes to toggle these off"). Hidden families are
   * a per-browser convenience (localStorage), filtered client-side — except
   * the three study families (AMD / fib / mean reversion), which are computed
   * server-side and so DO refetch when switched on. */
  const toggleOverlay = (key: string) => {
    setHiddenOverlays((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key); else next.add(key);
      saveHidden(next);
      return next;
    });
  };
  const overlayGroups = useMemo(() => presentGroups(rawTiles), [rawTiles]);
  // He chose "expanded chart only, not every grid tile" for fib. Applying that
  // HERE was a mistake: these tiles ARE the chart he reads on this page and
  // there is no separate expanded surface, so the rule silently meant "never
  // draw fib" — he reported it as "Non of these are showing up I selected AMD,
  // Fibonacci". Fib draws on the tiles; the checkbox is how he turns it off.
  /* Per-tile identity (2026-10-16, the live cards): an unchanged raw tile keeps
   * its filtered tile, so a 30 s live answer re-renders only the cards whose bar
   * or now line moved (PatternChart is memo). Reset when the hidden set moves. */
  /* `noted` (2026-12-28): the drawn tile → its served tile, only where an EMA line that is on could not be computed, so the
   * card says so. Same life as `map`. */
  const gridMemo = useRef<{ hidden: Set<string> | null; map: WeakMap<CmTile, CmTile>; noted: WeakMap<CmTile, CmTile> }>(
    { hidden: null, map: new WeakMap(), noted: new WeakMap() });
  const emaOn = useMemo(() => emaShown(tabHidden), [tabHidden]);
  const tiles = useMemo(() => {
    const m = gridMemo.current;
    if (m.hidden !== tabHidden) { m.hidden = tabHidden; m.map = new WeakMap(); m.noted = new WeakMap(); }
    return rawTiles.map((t) => {
      const hit = m.map.get(t);
      if (hit) return hit;
      const f = filterForGrid(filterTile(t, tabHidden), true);
      m.map.set(t, f);
      if (emaShortNote(t, emaOn)) m.noted.set(f, t);
      return f;
    });
  }, [rawTiles, tabHidden, emaOn]);
  const emaNote = (t: CmTile): JSX.Element | null => {
    const served = gridMemo.current.noted.get(t);
    return served ? <EmaShortNote tile={served} on={emaOn} /> : null;
  };
  /* A chip click refetches the WHOLE board and the old tiles keep rendering
   * while it flies (Ajay 2026-09-21: "These chips are not working" — the click
   * did land, the answer took ~60 s and nothing on screen said so). STALE is
   * that gap: a board is in the air and there is already something to look at.
   * The grid dims and says aria-busy, and one line names what was asked for.
   * On the FIRST load there is nothing to dim — that is the "Loading charts…"
   * note below, unchanged. */
  const stale = loading && tiles.length > 0;
  /* 📌 Restore where he was — AFTER the board renders, once, same tab only,
   * within CM_SCROLL_MAX_AGE_MS (takeCmScroll), and never after he has started
   * reading (wheel/touch/key/mouse cancel it) or past the deadline. */
  useEffect(() => {
    const rec = pending.current; if (!rec) return;
    if (rec.tab !== tab) { pending.current = null; return; }
    if (isBoardTab(tab) && (loading || !tiles.length)) return;   // restore AFTER the board renders
    let done = false;
    const finish = () => { done = true; pending.current = null; ro?.disconnect(); };
    const attempt = () => {
      if (done || pending.current !== rec) return;
      if (Date.now() - mountedAt.current > CM_RESTORE_DEADLINE_MS) return finish();
      if (restoreCmScroll(pageRef.current, rec)) finish();
    };
    const raf = requestAnimationFrame(attempt);
    const RO = typeof ResizeObserver === 'undefined' ? null : ResizeObserver;
    const ro = RO && pageRef.current ? new RO(() => attempt()) : null;
    if (ro && pageRef.current) ro.observe(pageRef.current);
    const t = window.setTimeout(attempt, Math.max(0, CM_RESTORE_DEADLINE_MS - (Date.now() - mountedAt.current)) + 1);
    return () => { cancelAnimationFrame(raf); ro?.disconnect(); window.clearTimeout(t); };
  }, [tab, loading, tiles.length]);
  /* 🔀 The tab-button dot (2026-11-15, Ajay: "Or atleast closing in on other tabs for me"): ONE page-level chain
   * on the served refresh_sec (lib/emaBlinkTabs.ts). On every tab — the dot's job is to pull him to a tab he is NOT
   * on. The server names the tabs; the FE lists none. */
  const blinkTabs = useEmaBlinkTabs(true);
  /* The control row's own gate, lifted to a const so the "Fetching …" line can
   * render inside that row when it exists and in the note slot when it does
   * not — exactly one of the two, never both. */
  const PHASE_ROW = tab === 'zones' || tab === 'deep_demand' || LENS_TABS || GRADE_TAB;
  /* 🎯 The enterable cut over the tiles this page already ordered. It is a
   * STABLE PARTITION, never a sort: shown tiles keep the board's own order and
   * the tiles with no read yet follow in theirs, so nothing is silently lost
   * and nothing is silently promoted.
   *
   * The read is attached per tile by chart_maps/board.attach_enterable on the
   * SAME live snapshot the now-line uses, AFTER the limit cut — so this counts
   * the tiles on screen, not the universe. The count line says so; raising
   * `limit` is how you see further (spec §7.15, his call).
   *
   * 📁 holdings is exempt and never reaches here: that tab renders its own
   * board, which never hides a position. */
  /* 📈 Golden Cross (2026-12-20; reclaim 2026-12-21): the three URL filters hide DRAWN tiles before the 🎯 / ⚡ steps — a
   * stable partition, the served order kept. On every other tab, and on this tab with every filter off, `cutTiles` IS
   * `tiles` (same array), so nothing downstream re-renders or changes. The count line is GoldenCrossBoardNote's. */
  const gcPart = useMemo(
    () => (tab === GC_TAB
      ? partitionGoldenCross(tiles, (t) => t.golden_cross,
        { macdOnly: gcMacdOnly, minAngle: gcMinAngle, reclaimOnly: gcReclaimOnly })
      : null),
    [tab, tiles, gcMacdOnly, gcMinAngle, gcReclaimOnly]);
  const cutTiles = gcPart ? gcPart.rows : tiles;
  const tileReads = useMemo(() => {
    const m = new Map<string, EnterableRead | null | undefined>();
    for (const t of cutTiles) if (t.symbol) m.set(String(t.symbol).toUpperCase(), t.enterable ?? null);
    return m;
  }, [cutTiles]);
  const tilePart = useMemo(
    () => partitionEnterable(cutTiles, (t) => t.symbol, tileReads,
                             enterableOnlyHere && enterableKind !== 'n/a' && tab !== 'holdings',
                             unhide),
    [cutTiles, tileReads, enterableOnlyHere, enterableKind, tab, unhide]);
  /* ⚡ The pin runs on what the 🎯 cut already SHOWS — a stable partition, so
   * the ON grid is a permutation of the OFF grid and nothing is hidden. The
   * checkbox count is `pinned`, i.e. exactly the names the pin moves. A ⚡ name
   * the 🎯 filter holds back is counted as "behind 🎯", never dropped silently. */
  const burstPin = useMemo(
    () => pinBurst(tilePart.rows, (t) => t.burst, burstOn),
    [tilePart.rows, burstOn]);
  const burstBehind = useMemo(
    () => cutTiles.filter((t) => isBurst(t.burst)).length - burstPin.pinned,
    [cutTiles, burstPin.pinned]);

  /* The TWO controls both called "room" (spec §2.4). The `?room=` floor runs on
   * the SERVER against the live print and decides which tiles come back at all;
   * the `room` chip below runs in the browser over rows already served. They
   * compose in one direction only — the browser cannot un-hide a tile it never
   * received — so on a ROOM_TABS tab the chip says so, or he clicks it, sees
   * nothing, and reasonably concludes it is broken. The percentage is the
   * SERVED default, never a typed 5. */
  const roomChipTitle = useMemo(() => (ROOM_TAB ? {
    room: `This tab also has the server-side room floor above: names under ${data?.min_room_default ?? DEFAULT_MIN_ROOM}% room are never sent here. To see every one of them, set "any room" as well.`,
  } : null), [ROOM_TAB, data?.min_room_default]);

  const ictParams = useMemo(() => ictParamRows(data?.params), [data?.params]);
  // The backend flags which values the video actually states (3-candle
  // fractal, "two or more" consolidations); they get their own line so the
  // "not from the video" header is never printed over them.
  const ictVideoParams = useMemo(() => ictParams.filter((r) => r.fromVideo), [ictParams]);
  const ictOwnerParams = useMemo(() => ictParams.filter((r) => !r.fromVideo), [ictParams]);
  const ictSrc = useMemo(() => ictSource(data?.source), [data?.source]);

  /* 🧹 🚩 landing declutter (2026-11-24). Ajay: "Hide all of this nouce besides the scan button and log trade button
   * no explantions on the landing pages anymor" — "Add all of this too" — "Collapse all of this too". The three page
   * rows below (the WHY blurb, the house ℹ️ Rules pair, the 🎯 Enterable bar) are built ONCE here, text unchanged. On
   * tab === 'gajjala' only they ride GgHeadPageContext into the board, which prints them first inside its closed ⓘ
   * header fold (so the fold opens DOWNWARD under the two buttons he taps); every other tab renders them where and as
   * it always did. Spec ggclean §3.4.
   * 2026-11-28 (Ajay: "remove these enterable and rules things from Gajjalas"): on the whole Gajjala family
   * (ggFamilyTab — 🚩, 🧪 Audited, the retired 1-min, 👀 Watch, 🎬 Replays) the ℹ️ Rules pair and the 🎯 bar are not
   * drawn at all, so 🚩's ⓘ fold now carries the blurb alone. 🥇 Luk and every other tab are unchanged.
   * 🅰️ 2026-12-13 (ptag refix, "an A+ page in Gajjalas like SI"): the A+ page is the 🚩 board locked to one sub, so its
   * blurb rides the same ⓘ header fold instead of printing above the board.
   * 🎓 2026-12-13 (stockfessor spec §3.6, few words on landing): the Stock Fessor page is the same board locked to its sub —
   * its blurb rides the same ⓘ header fold. It stays OUT of the Gajjala family (no house rows via NO_HOUSE_CONTROL_TABS). */
  const ggHeadTab = tab === 'gajjala' || tab === GG_APLUS_TAB || tab === SF_TAB;

  /* The blurb FOLDS to its first sentence (Ajay 2026-09-20, on the Bonde
   * tab's wall of text: "Collapse all of this info"). Same ▸ fold as every
   * study verdict, remembered per tab. The ICT blurb names its source; the
   * name is the link (Ajay: purely price action from his spec + Jesse
   * Rogers' walkthrough) — split on the name so the copy stays one
   * testable string in TAB_META. */
  const blurbEl = (() => {
    const { head, rest } = splitBlurb(TAB_META[tab].blurb);
    const linkify = (s: string) => tab === 'ict'
      ? s.split(ICT_SOURCE.label).flatMap((part, i, arr) =>
          i < arr.length - 1
            ? [part, <a key={`src-${i}`} href={ICT_SOURCE.url} target="_blank"
                        rel="noreferrer noopener">{ICT_SOURCE.label}</a>]
            : [part])
      : s;
    // A source name inside the headline could not be a link there — keep
    // that one blurb whole rather than lose the link.
    if (tab === 'ict' && head.includes(ICT_SOURCE.label)) {
      return <p className="cm-blurb" data-testid="cm-blurb">{linkify(TAB_META.ict.blurb)}</p>;
    }
    return (
      <StudyNote id={`blurb-${tab}`} className="cm-blurb" testId="cm-blurb" headline={head}>
        {rest ? <p className="cm-blurb-rest">{linkify(rest)}</p> : null}
      </StudyNote>
    );
  })();

  /* 🧨 The explosive read rides every tab, so its rules do too
   * (backend rules_info._explosive_section, built from the enforcing
   * constants). */
  const houseRulesEl = (
    <div className="cm-rules" style={{ margin: '0.2rem 0 0.6rem' }}>
      <RulesInfo section="explosive" />
      {/* 🩳 short interest rides every tab, so its explainer does too —
        * once per tab, never per card (Rule #5). */}
      <RulesInfo section="short_interest" />
    </div>
  );

  /* 🎯 ENTERABLE — the filter he asked for, and the rules behind it.
   * Every word of the verdict is built on the backend from the enforcing
   * constants (the two standing push gates, the measured floor read, the
   * two measured drags), so the section is served like the others. The
   * checkbox is DISABLED rather than hidden on a tab whose rows are not
   * demand reversals at all; a control that vanishes reads as a bug. */
  const enterableBarEl = (
    <div className="cm-rules cm-enterable-bar" style={{ margin: '0.2rem 0 0.6rem' }}>
      <EnterableOnlyToggle checked={enterableOnly} onChange={setEnterableOnly}
                           kind={enterableKind} unhideCount={unhide.size}
                           naText={data?.enterable_study?.fallback_note
                             || 'These rows are not demand reversals, so there is no enterable read to filter on.'} />
      <RulesInfo section="enterable" />
    </div>
  );

  return (
    <div className={isGgWideTab(tab) ? 'cm-page cm-page--wide' : 'cm-page'} ref={pageRef}>
      <div className="cm-head">
        <h1 className="cm-title">
          🗺️ Chart Maps
          <InfoButton title="Chart Maps — how to read this board">{HowItWorks}</InfoButton>
        </h1>
        <p className="cm-sub">Just the charts. One shape per tab — learn it by looking.</p>
      </div>

      {/* Where money flowed in the last month — above the tabs so every
        * board is read against the same rotation backdrop (Ajay 2026-08-31:
        * "make sure this scan you did today to be on top of the chart maps"). */}
      {/* 📅 On 🚩, for the primary owner, the 🔥 slot carries last session's runners instead (Ajay 2026-11-22: "remove
        * hot sectors mess from Gajjalas top view I need a new thing there.. use that space between the parent tab of
        * Gajjala and watch tab to be for previous day runners but remove them if they don't run the current day").
        * 🔥 is never unmounted (spec D7): a classless `hidden` wrapper keeps its one /rotation/hot fetch and its fold
        * across tab trips. Hidden on 🚩 while /auth/me loads too; a loaded non-owner sees 🔥 and no strip. */}
      <div hidden={hideHot} data-testid="cm-hot-wrap"><HotSectors /></div>
      {showRunners && <GgRunnersStrip />}
      {/* 📅 2026-11-26 — the continuous chart a 📅 name opens ("I wanna able to horizontal scroll tp check continuity like
        * he does"). Draws nothing in place (a portal on <body>), so the strip stays the 🔥 wrapper's next sibling. */}
      {showRunHost && <GgRunChartHost />}

      {/* ✨ Names that arrived on 🚀 Explosive Growth (Ajay 2026-10-12: "special
        * emphasis wiht a tag or something in the chart map pages top"). One
        * line; renders nothing when nothing arrived. NOT on ?tab=growth (his
        * "yes" to "Hide the top line when you're already on 🚀 Explosive
        * Growth?"): the rows' ✨ pills and the board's own arrivals line carry
        * it there, and the page makes no /growth/tags call on that tab. */}
      {tab !== GROWTH_TAB && <GrowthArrivalsStrip />}

      {/* Each tab is a real LINK (Ajay 2026-09-24: "add Command clicks to the
        * Tabs in chart maps so I can open new tabs.. Of that specific
        * Section"). A plain click still switches in place — same `replace`
        * history as before, no reload. ⌘/Ctrl-click, middle-click and
        * right-click → "Open in new tab" are left to the BROWSER, which opens
        * the `href`: this section, with this page's universe/window/symbol.
        * The href is relative (`?tab=…`) on purpose — it resolves against the
        * page it is on, so no router basename can make it point elsewhere.
        * 📌 Pinned (Ajay 2026-09-28: 'Pin the tab I am in…'): the WRAPPER
        * sticks under the nav; the strip inside stays the sideways scroller. */}
      <div className="cm-tabs-sentinel" ref={sentinelRef} aria-hidden="true" />
      <div ref={barRef} data-testid="cm-tabs-bar"
           className={`cm-tabs-bar${edges.l ? ' cm-tabs-more-l' : ''}${edges.r ? ' cm-tabs-more-r' : ''}`}>
        <div className="cm-tabs" role="tablist">
          {tabs.map((t) => (
            <a key={t} role="tab" aria-selected={tab === t}
               href={`?${tabSearch(params, t)}`}
               className={`cm-tab${tab === t ? ' cm-tab-on' : ''}`}
               onClick={(e) => {
                 if (!isPlainLeftClick(e)) return;   // the browser's click
                 e.preventDefault();
                 setTab(t);
               }}>
              {TAB_META[t].label}
              {(() => {
                const d = emaBlinkTabDot(blinkTabs, t);
                return d ? <span className={`cm-tab-blink ema-blink-${d.tier}`} data-testid={`cm-tab-blink-${t}`}
                                 title={d.text ?? undefined} aria-label={d.text ?? undefined} /> : null;
              })()}
            </a>
          ))}
        </div>
        <span className="cm-tabs-fade cm-tabs-fade-l" aria-hidden="true">‹</span>
        <span className="cm-tabs-fade cm-tabs-fade-r" aria-hidden="true">›</span>
      </div>

      {/* The blurb (built above as blurbEl) — on 🚩 it rides the board's ⓘ header fold instead (2026-11-24). */}
      {/* 👀 2026-12-26: at the Watch route the gate draws it, with the old board only: the Watch List has its own line. */}
      {ggHeadTab || tab === 'gajjala_watch' ? null : blurbEl}

      {/* 🧭 SPY · QQQ, PINNED to the Back in Demand tab (Ajay 2026-09-16:
        * "Can you create a SPY demand and supply zone please for me? and also
        * QQQ supply and demand zone and keep them always in the in demand zone
        * page. I need everything calculation overnight.")
        *
        * Mounted HERE, above every branch below it, on purpose: "keep them
        * always" means the strip renders while the scan is warming, while the
        * board is erroring, when nothing matched and when his filters have cut
        * the grid to zero. Everything under this line is the universe pass and
        * its controls — these two tickers are not in it and must never be
        * filtered, ordered or gated by it. An absent payload draws the strip's
        * own placeholder; it never renders nothing. */}
      {tab === 'zones' && <IndexZones data={data?.index_zones} />}
      {/* 🗓️ Coming up — the IPO tab's forward calendar (2026-09-20), pinned
        * above the grid the way the index strip is: it renders while the
        * board warms, when it errors and when the calendar came back empty,
        * and nothing in the controls below filters it. Rows are printed
        * verbatim from Finnhub — a price RANGE is never rounded into a price. */}
      {/* `CmBoard.counts` is typed for the ICT tab's three keys; on the IPO
        * tab the same key carries the bucket counts, so the strip's one read
        * (`dropped_uncorroborated`) is narrowed here rather than widening a
        * shared board type from this package. */}
      {tab === 'ipo' && <IpoUpcomingStrip data={data?.upcoming ?? null} corroboration={data?.corroboration ?? null} counts={(data?.counts as IpoCounts | null | undefined) ?? null} />}
      {/* 🔑 Key Levels tab (2026-09-28): the served header (what was ranked,
        * what was not and why) and the UNMEASURED note, printed verbatim. It
        * also carries the warming line, so the generic demand counter below is
        * skipped on this tab. */}
      {tab === 'key_levels' && <KeyLevelsBoardNote board={data?.key_levels_board ?? null} />}
      {/* 🏎️ Dual Momentum tab (2026-09-29): the served regime line, header and
        * UNMEASURED note, plus the 🏎️ rank / 📍 nearest-demand toggle (Ajay:
        * "I want a toggle …"). The toggle's labels come from the served
        * `sorts`, its pressed button is the served `sort`, and a click goes
        * through `setSortParam` — the Sort select's own setter. It also carries
        * the warming line, so the generic demand counter is skipped here. */}
      {tab === 'dual_momentum' && <DualMomentumBoardNote board={data?.dual_momentum_board ?? null} sorts={data?.sorts} sort={data?.sort} onSort={setSortParam} onToggleFilter={toggleDmFilter} onToggleMode={toggleDmMode} />}
      {/* 🏔️ ATH tab (2026-09-29): the served header and UNMEASURED note, plus
        * the 🏔️ At ATH / ↘️ Slipping toggle — labels from the served `sorts`,
        * pressed = the served `sort`, a click through `setSortParam`. It also
        * carries the warming line, so the generic demand counter is skipped. */}
      {tab === 'ath' && <AthBoardNote board={data?.ath_board ?? null} sorts={data?.sorts} sort={data?.sort} onSort={setSortParam} />}
      {/* 📈 Golden Cross (2026-12-20): the served header, the MACD box, the reclaim box (2026-12-21) and the angle slider (URL-only, client-only —
        * no refetch), the hidden-count line while a filter is on, and the closed ⓘ fold of served lines. It also
        * carries the warming line, so the generic demand counter is skipped. Every word is served. */}
      {tab === 'golden_cross' && <GoldenCrossBoardNote board={data?.golden_cross_board ?? null}
                                                       macdOnly={gcMacdOnly} onMacdOnly={setGcMacd}
                                                       reclaimOnly={gcReclaimOnly} onReclaimOnly={setGcReclaim}
                                                       minAngle={gcMinAngle} onMinAngle={setGcAngle}
                                                       onShowAll={gcShowAll} part={gcPart} />}
      {/* 🛡️ Resiliency tab (2026-09-30): the served header, today's data-day
        * line, the rules, the boxes and the UNMEASURED note, plus the four-way
        * order toggle — labels from the served `sorts`, pressed = the served
        * `sort`, a click through `setSortParam`; boxes through `?res=` /
        * `?res_mode=`. It also carries the warming line, so the generic demand
        * counter is skipped. */}
      {tab === 'resiliency' && <ResiliencyBoardNote board={data?.resiliency_board ?? null} sorts={data?.sorts} sort={data?.sort} onSort={setSortParam} onToggleFilter={toggleResFilter} onToggleMode={toggleResMode} />}
      {/* 📉 Down 40%+ tab (2026-10-02): the served header, order line, count
        * line, UNMEASURED note, 💥 sources and held-out names, Bonde's legend
        * ONCE for the tab, the served sort buttons (pressed = the served
        * `sort`, a click through `setSortParam`) and the served depth buttons
        * (pressed = the served `on`, a click through `setFallenDepth`). It
        * also carries the warming line, so the generic demand counter is
        * skipped. */}
      {tab === 'fallen' && <FallenBoardNote board={data?.fallen_board ?? null} sorts={data?.sorts} sort={data?.sort} onSort={setSortParam} onDepth={setFallenDepth} />}
      {/* 🔻 Down 10%+ today (2026-10-05): the served header, order line, count
        * line, UNMEASURED note, 💥 sources and held-out names, and the served
        * sort buttons (pressed = the served `sort`). It also carries the
        * warming line, so the generic demand counter is skipped. */}
      {tab === 'drop10' && <Drop10BoardNote board={data?.drop10_board ?? null} sorts={data?.sorts} sort={data?.sort} onSort={setSortParam} />}
      {/* 🎢 High Beta (2026-10-14): the served header, market / QQQ / order /
        * count / categories lines, the UNMEASURED note, the held-out names,
        * the served sort buttons (pressed = the served `sort`, a click through
        * `setSortParam`), the five boxes (`?hb=` / `?hb_mode=`), the green
        * switch (`?hb_all=1`) and the table of EVERY listed name above the
        * charts (A1). It also carries the warming line, so the generic demand
        * counter is skipped. 2026-10-14 b: the Price | Sales switch
        * (`?hb_view=`, FE-only) and the header sorts (`setHbSort`: served
        * column key + `?hb_dir=`; the 80 charts follow the served order). */}
      {tab === 'high_beta' && <HighBetaBoardNote board={data?.high_beta_board ?? null} rows={data?.rows} sorts={data?.sorts} sort={data?.sort} onSort={setSortParam} onToggleFilter={toggleHbFilter} onToggleMode={toggleHbMode} onToggleGreen={toggleHbAll} view={hbView} onView={setHbView} onHeaderSort={setHbSort} />}
      {/* 🕯️ Doji Sweep (2026-10-16): the served header, the study line right
        * under it (MEASURED / UNMEASURED — he asked for the accuracy), the
        * order line, the count line, the note, the three downtrend reads and
        * the held-out names; the served sort buttons (pressed = the served
        * `sort`, a click through `setSortParam`), the served body switch
        * (`?dj_body=`, through `setDjBody`) and the chips (`?dj=`). It also
        * carries the warming line, so the generic demand counter is skipped.
        * The cards are the default PatternChart with the served badges /
        * stats / lines / markers / why. */}
      {tab === 'doji_sweep' && <DojiSweepBoardNote board={data?.doji_sweep_board ?? null} sorts={data?.sorts} sort={data?.sort} onSort={setSortParam} onToggleFilter={toggleDjFilter} onBody={setDjBody} />}
      {/* 💎 Under Value (2026-09-29): the served 💎 P/S ÷ growth / 🏷️ vs peers
        * toggle — labels served, pressed = the served view, a click through
        * `setUvView` — plus the 🏷️ view's served header and UNMEASURED note. */}
      {tab === 'undervalue' && <UndervalueViewNote block={data?.undervalue_view ?? null} onView={setUvView} />}

      {/* ℹ️ Rules — the board's own picks / stops / alerts from GET
        * /supply-demand/rules (Ajay 2026-09-06). The three boards that carry
        * a rule section; the zones tab is the "in demand" board. */}
      {(tab === 'zones' || tab === 'deep_demand' || tab === 'catalysts' || tab === 'high_beta' || tab === 'doji_sweep' || tab === 'breaking' || tab === 'drop10' || tab === 'fallen' || tab === 'quick_bounce') && (
        <div className="cm-rules" style={{ margin: '0.2rem 0 0.6rem' }}>
          <RulesInfo section={tab === 'zones' ? 'in_demand' : tab === 'breaking' ? 'alerts' : tab} />
        </div>
      )}

      {/* 🧨 / 🩳 house Rules and the 🎯 Enterable bar (built above) — gone from the whole Gajjala family
        * (2026-11-28, ggFamilyTab); every other tab keeps them here. */}
      {/* 2026-12-07: 📏 High ADR and 🧱 Order Flow drop them too — one table / one depth rank, no house chips on
        * their rows (NO_CHIP in contracts), so the 🧨 / 🩳 / 🎯 Rules and the inert 🎯 box were clutter (Rule #5).
        * 2026-12-09: 🪫 Oversold joins them — one display-only table (oversold spec §3.4).
        * 2026-12-10: 🇯🇵 BNF 25-day dip joins them — one display-only table, 🔴 outside GG (bnftab spec §3.C.2). */}
      {ggFamilyTab || NO_HOUSE_CONTROL_TABS.includes(tab) ? null : houseRulesEl}

      {ggFamilyTab || NO_HOUSE_CONTROL_TABS.includes(tab) ? null : enterableBarEl}

      {/* Quick Bounce (Ajay 2026-09-06): the study's own numbers under the
        * blurb — the list is read against its base rate and its persistence,
        * never on its own. */}
      {tab === 'quick_bounce' && data?.study && (
        <p className="cm-note" data-testid="quick-bounce-study">
          Study{data.study.as_of ? ` (${data.study.as_of})` : ''}: {quickBounceStudyText(data.study)}.
          {' '}{quickBouncePersistenceText(data.study.persistence)}
        </p>
      )}

      {/* 🚀 Breaking (2026-09-06): the cards are the last zone-edge pass —
        * its stamp and whether it is live sit on the board, exactly as the
        * text list they replaced said them. */}
      {tab === 'breaking' && data && (
        <p className="cm-note" data-testid="breaking-pass">{breakingPassText(data)}</p>
      )}
      {/* Ajay 2026-09-08 (ORCL): "show real time premarket and extended hours
        * trading info as well in all the chart maps" — outside RTH every tile's
        * now line is the live print; one line says which tape. */}
      {data && sessionNoteText(data.tape_session) && (
        <p className="cm-note" data-testid="session-note">{sessionNoteText(data.tape_session)}</p>
      )}
      {/* Ajay 2026-09-07: "when the last resistance break will the price go to ATH" —
        * the weekly lid-break study (supply_demand/lid_break.py), pooled, placebo beside
        * every rate. The 2-year frame's high stands in for ATH and says so. */}
      {tab === 'breaking' && data?.lid_break && lidBreakStudyText(data.lid_break) && (
        <p className="cm-note" data-testid="lid-break-study">
          Last-lid breaks{data.lid_break.as_of ? ` (study ${data.lid_break.as_of})` : ''}: {lidBreakStudyText(data.lid_break)}.
          {' '}{quickBouncePersistenceText(data.lid_break.persistence)} Prior high = the 52-week high before the break; the 2-year frame’s high stands in for the all-time high. A study, not a rule.
        </p>
      )}

      {/* Reaching vs already reached — only the two demand boards have the two
        * moments. Segmented, not a checkbox: the two states are a choice of
        * WHICH list, not an on/off refinement of one list. */}
      {/* GRADE_TAB joins this row for the 🌀 AMD / Keltner grade chips
        * (2026-09-17). Every child below is gated on its own tab, so widening
        * the container shows nothing new on the tabs that were already here. */}
      {PHASE_ROW && (
        <div className="cm-phase" role="tablist" aria-label="Zone phase">
          {LENS_TABS && (
            <button type="button" role="tab" aria-selected={phase === 'all'}
                    className={`cm-phase-btn${phase === 'all' ? ' cm-phase-on' : ''}`}
                    onClick={() => setPhase('all')}>
              All
            </button>
          )}
          <button type="button" role="tab" aria-selected={phase === 'reached'}
                  className={`cm-phase-btn${phase === 'reached' ? ' cm-phase-on' : ''}`}
                  onClick={() => setPhase('reached')}>
            ✅ Already reached
          </button>
          <button type="button" role="tab" aria-selected={phase === 'approaching'}
                  className={`cm-phase-btn${phase === 'approaching' ? ' cm-phase-on' : ''}`}
                  onClick={() => setPhase('approaching')}>
            🎯 Approaching
          </button>
          <span className="cm-phase-hint">
            {phase === 'approaching'
              ? 'Still above the level, close, and falling toward it — set the order before it arrives. Closest to the level first — money flow breaks ties.'
              : phase === 'all'
              ? 'The full screen; the other two narrow it to names at or nearing their level.'
              : tab === 'zones' && target === 'order_block'
              ? 'Inside a fresh order block on its first touch. Youngest block first — money flow breaks ties.'
              : 'Back inside a tested band and holding.'}
          </span>
          {/* Which LEVEL the moment is measured to (Ajay 2026-08-31). Zones
            * tab only, BOTH phases — reached+order block = in the block on
            * its first touch. Deep Demand's ARRIVAL band IS its level (2nd or
            * 3rd, per the crossed-level walk of 2026-09-16 — the tile draws
            * every level already crossed and says how many), and the lens tabs
            * measure to their own screens' bands. */}
          {/* Room floor (Ajay 2026-09-05), the room-gated boards only. Two
            * states, not a slider: the phone's gate (≥ 5% from the live print
            * to the first unbroken band overhead — ALERT_MIN_ROOM_PCT, owner
            * setting) or off. A tile at its lid is hidden by default and
            * counted under the board; "any room" shows it.
            *
            * The two entries come from lib/bounceRoom.ts ROOM_FLOORS — the SAME
            * array the Back in Demand panel renders (2026-09-17) — so the two
            * surfaces can never offer different floors. It is a VIEW filter and
            * gates nothing: no alert, no entry, no stop moves when he changes
            * it. Hidden entirely on a tab whose builder has no room read (the
            * amd / keltner turning-bullish tabs, ict, vcp, gabbar …) rather
            * than shown inert — ROOM_TABS mirrors board.board()'s routing. */}
          {ROOM_TAB && (
            <span className="cm-phase-sub" role="tablist" aria-label="Room floor"
                  title={`Room = % from the LIVE print to the first unbroken band overhead (supply not broken under yesterday's close, plus demand bands above). The phone only pages names with ≥ ${data?.min_room_default ?? DEFAULT_MIN_ROOM}%; this floor hides the rest here too. TRU 2026-09-05: 0.3% under a supply band — hidden. A view filter only — it changes nothing the alerts or the lanes do.`}>
              {/* The FLOORS come from the shared list so the two surfaces can
                * never offer different ones; the LABELS stay this toolbar's own.
                * Rendering bounceRoom's label strings here renamed buttons Ajay
                * has used since 2026-09-05 ("Any room" -> "any room (default)")
                * for no ask — the value of sharing is the numbers, not the
                * wording, and a dense tile toolbar labels tighter than a panel
                * select does. */}
              {ROOM_FLOORS.map((f) => {
                const floor = Number(f.key);
                const on = minRoom === floor;
                return (
                  <button key={f.key} type="button" role="tab" aria-selected={on}
                          className={`cm-phase-btn${on ? ' cm-phase-on' : ''}`}
                          onClick={() => setRoom(floor === 0 ? 'any' : 'floor')}>
                    {cmRoomLabel(floor)}
                  </button>
                );
              })}
            </span>
          )}
          {/* 🔻 In flight (Ajay 2026-09-17). WHERE PRICE IS AGAINST THE BASE
            * EDGE RIGHT NOW — the half the stored detector cannot show,
            * because it only fires once a raid has CLOSED back inside. Counts
            * are live and every one of them is unconfirmed until the close: a
            * "Reclaimed today" name is a raid FORMING, not a raid. */}
          {FLIGHT_TAB && !!(data?.flight_states || []).length && (
            <span className="cm-phase-sub" role="tablist" aria-label="In flight"
                  title={`Where price is against its base edge RIGHT NOW, from today's own low and the live print — no threshold, just the facts. Sweeping = below the edge, unresolved. Reclaimed today = the low pierced the edge and price is back inside, which is a raid FORMING: the bar has not closed and nothing here is confirmed. Holding = today's low never reached the edge. Counts are live.${data?.flight_scope?.note ? ` ${data.flight_scope.note}` : ''}`}>
              {/* A state the SERVER says it could not read this request wears
                * `· —`, not a number: before the first regular-session prints
                * there is no day low to measure two of these three against, and
                * a `· 0` there would be a claim that nothing is in that state
                * (Ajay 2026-09-21: "These chips are not working"). The reason,
                * with its own counts, is the server's sentence on hover. The
                * chip stays CLICKABLE — same rule as a zero-count grade chip:
                * a dead end is worse than an empty board. */}
              {(data?.flight_states || []).map((k) => {
                const { count: c, unknowable, title } = flightChip(data ?? {}, k);
                const on = flightSel.has(k);
                const dim = unknowable || c === 0;
                return (
                  <button key={k} type="button" role="tab" aria-selected={on}
                          aria-disabled={dim || undefined}
                          title={title ?? undefined}
                          data-testid={`amd-flight-${k}`}
                          className={`cm-phase-btn${on ? ' cm-phase-on' : ''}`}
                          style={dim ? { opacity: 0.45 } : undefined}
                          onClick={() => toggleFlight(k)}>
                    {AMD_FLIGHT_LABEL[k] || k}{unknowable ? ' · —' : c == null ? '' : ` · ${c}`}
                  </button>
                );
              })}
            </span>
          )}
          {/* 🌀 AMD / Keltner grade (Ajay 2026-09-17). Multi-select over the
            * grades the SWEEP stores, rendered from the server's own
            * `grades_all` so the choices can never drift from what a row can
            * carry. Each chip shows how many names hold that grade across the
            * whole sweep — with the filter OFF, so a count never moves because
            * a chip is unselected. Nothing selected = the board this tab has
            * always opened on (the turning grade), never an empty page. */}
          {GRADE_TAB && !!(data?.grades_all || []).length && (
            <span className="cm-phase-sub" role="tablist" aria-label="AMD grade"
                  title="Which part of the cycle each name is in, from the nightly sweep. Counts are the whole sweep at that grade, not this page. Nothing selected shows the turning grade alone — the board this tab has always opened on. This read measured INVERTED against a placebo (see the note under the board): it describes the tape, it does not predict it, and it gates nothing.">
              {(data?.grades_all || []).map((g) => {
                const c = data?.grade_counts ? Number(data.grade_counts[g] ?? 0) : null;
                const on = gradeSel.has(g);
                const empty = c === 0;
                return (
                  <button key={g} type="button" role="tab" aria-selected={on}
                          aria-disabled={empty || undefined}
                          data-testid={`amd-grade-${g}`}
                          className={`cm-phase-btn${on ? ' cm-phase-on' : ''}`}
                          style={empty ? { opacity: 0.45 } : undefined}
                          onClick={() => toggleGrade(g)}>
                    {AMD_GRADE_LABEL[g] || g}{c == null ? '' : ` · ${c}`}
                  </button>
                );
              })}
            </span>
          )}
          {/* 🩹 Arrival level (Ajay 2026-09-16: "can you do level 4 and give me
            * filters for that"). Deep Demand only — it is the one board whose
            * rows HAVE an arrival level. Multi-select, not segmented: these
            * three are refinements of ONE list, unlike the phase tabs above
            * which are a choice of which list. Each chip carries the count that
            * level HOLDS with the filter OFF (served `level_counts`), so a
            * level with nothing in it reads as empty rather than missing —
            * dimmed, never hidden, and still clickable so a link that arrives
            * on an empty level is never a dead end. */}
          {DEEP_TAB && (
            <span className="cm-phase-sub" role="tablist" aria-label="Arrival level"
                  title="Arrival level = which demand band price is standing in after crossing the ones above it. 2nd = one band already crossed, 4th = three. Four is the deepest this window can express — the board is served the four bands nearest the price. Counts are how many names sit at each level on this board — same phase, room, sales and liquidity settings, with the level filter off. The page itself shows the first 24 of them.">
              {DEEP_LEVELS.map((n) => {
                const counts = data?.level_counts;
                const c = counts ? Number(counts[String(n)] ?? 0) : null;
                const on = levelSel.has(n);
                const empty = c === 0;
                return (
                  <button key={n} type="button" role="tab" aria-selected={on}
                          aria-disabled={empty || undefined}
                          data-testid={`deep-level-${n}`}
                          className={`cm-phase-btn${on ? ' cm-phase-on' : ''}`}
                          style={empty ? { opacity: 0.45 } : undefined}
                          onClick={() => toggleLevel(n)}>
                    {DEEP_LEVEL_LABEL[n]}{c == null ? '' : ` · ${c}`}
                  </button>
                );
              })}
            </span>
          )}
          {DEEP_TAB && (
            <span className="cm-phase-hint" data-testid="deep-levels-hint">
              Level = the demand band price arrived at after crossing the ones above
              it — 2nd means one band already crossed, 4th means three, and four is
              the deepest the served four-band window can express. Depth is NOT a
              measured edge: these chips narrow the board and order nothing, so a
              4th-level name never outranks a closer 2nd-level one.
            </span>
          )}
          {tab === 'zones' && (
            <span className="cm-phase-sub" role="tablist" aria-label="Approach target">
              <button type="button" role="tab" aria-selected={target === 'zone'}
                      className={`cm-phase-btn${target === 'zone' ? ' cm-phase-on' : ''}`}
                      onClick={() => setTarget('zone')}>
                Demand zone
              </button>
              <button type="button" role="tab" aria-selected={target === 'order_block'}
                      className={`cm-phase-btn${target === 'order_block' ? ' cm-phase-on' : ''}`}
                      onClick={() => setTarget('order_block')}>
                Order block
              </button>
            </span>
          )}
          {/* The click's own receipt. It names the chips that were ASKED for —
            * a count belongs to the answer, never to the question — and it
            * lives at the END of the control row so it sits beside the chip
            * that was just clicked, not in a second place on the page. */}
          {stale && (
            <span className="cm-phase-fetching" role="status" aria-live="polite"
                  data-testid="cm-fetching">
              {fetchingLabel(gradeSel, flightSel)}
            </span>
          )}
        </div>
      )}

      {/* 🎯 One filter state for the whole tab body: the twelve row boards
        * mounted below read it from here rather than each growing its own
        * checkbox and its own default. Standalone (/catalysts, /patterns,
        * /signal-lab) nothing wraps them, the default context is OFF and those
        * pages are unchanged — spec §7.8, his call. */}
      {/* 🧹 On 🚩 only, the WHY blurb travels to the board's ⓘ header fold (2026-11-24); null on every other tab.
        * 2026-11-28: the ℹ️ Rules pair and the 🎯 bar no longer ride along — the Gajjala family draws neither. */}
      <GgHeadPageContext.Provider value={ggHeadTab ? blurbEl : null}>
      <TvcScopeContext.Provider value={tvcScope}>
      <EnterableFilterProvider enterableOnly={enterableOnlyHere} kind={enterableKind}
                               setEnterableOnly={setEnterableOnly}
                               ignoreReasons={unhide} toggleReason={toggleReason}>
      {/* The one tab that is not a board. Everything below — the sort/tier
        * controls, the scan progress, the tile grid, the footer counts —
        * describes a universe pass that this tab does not run. */}
      {tab === 'session' ? (
        /* Reads the SAME two demand boards, asked a different question. Picking
         * a row hands the symbol to the Support tab, which is where the drill-in
         * (bands, SMC cards, chart) already lives — one place per job. */
        <SessionBoard onPick={(sym) => {
          const next = new URLSearchParams(params);
          next.set('tab', 'support');
          next.set('symbol', sym);
          setParams(next, { replace: true });
        }} />
      ) : tab === 'holdings' ? (
        /* 📁 My holdings (Ajay 2026-09-14: "about the new portfolio stocks I
         * want to run these against them"). One Support-tab tile per name he
         * owns, his cost and typed stop drawn on each — its own fetcher, no
         * universe pass, so the board controls and the grid are skipped. */
        <HoldingsBoard days={days ?? null} />
      ) : tab === 'ema_frames' ? (
        /* 〰️ 9 EMA · W/M (Ajay 2026-09-23: "Also a new tab for 9EMA lines on
         * our charts for weekly charts and monthly charts please"). Its own
         * endpoint, one call per name on his ⚡ Signals watchlist, so the tile
         * grid and the sort / tier / room controls are skipped — those describe
         * a universe pass this tab does not run. The bars are WEEKLY or MONTHLY;
         * the current period is drawn as forming and says so. */
        <EmaFramesBoard />
      ) : tab === 'hot_pullback' ? (
        /* 🔥 Hot Pullback (Ajay 2026-09-09: "a new tab for hot pull back like
         * 21 day moving average drops but have a reversal from demand zones …
         * like DYN today which bounced back quick"). Its own endpoint and its
         * own renderer, so the tile grid and the sort/tier controls are skipped
         * — the row's facts ARE the read, and the measured horizon rides on
         * every one of them. */
        <HotPullbackBoard />
      ) : tab === 'patterns' ? (
        /* 📐 Chart Patterns (Ajay 2026-09-09: "Can you move chart patterns in
         * to the Chartmaps page please and show the winning charts"). The same
         * component as the /patterns page — one implementation, one scan — with
         * its page title dropped because the tab header already says it. Every
         * card carries a 🏆 link into the Past Winners tab filtered to that
         * pattern, which is the tab immediately to the right. */
        <PatternsBoard />
      ) : tab === 'signals' ? (
        /* The Signal Lab's working surface, mounted as a tab (Ajay 2026-09-01:
         * "add the signals tab inside chart maps"). Same component as the
         * /signal-lab page — one implementation, one watchlist. */
        <SignalLabBoard />
      ) : tab === 'overnight' ? (
        /* The Day Trading page's overnight movers scan, mounted here because
         * this is where he starts the day (Ajay 2026-09-01: "I think we need a
         * page in Chart Maps to show over night volume or move this page
         * there"). Same component, same endpoint — one implementation. Picking
         * a row hands the symbol to the Support tab, same as Session.
         * 2026-10-19 (BUILD_SPEC16 D1): two subs — 🌙 Overnight session (the
         * Blue Ocean read, default) and Gappers (that same component,
         * unchanged); one setter for both. */
        <OvernightTab onPick={(sym) => {
          const next = new URLSearchParams(params);
          next.set('tab', 'support');
          next.set('symbol', sym);
          setParams(next, { replace: true });
        }} />
      ) : tab === 'hot_sectors' ? (
        /* 🔥 Hottest (Ajay 2026-09-11: "find the hottest of the sectors like
         * the most growth and put them in to a new tab ... hottest from a
         * sector in to a table. Like the catalyst and keep sales and other
         * crucial metrics"). Its own endpoint and its own grouped table, so
         * the tile grid and the sort/tier controls are skipped. Sits with the
         * movers boards (Catalysts, Overnight) — it answers the same question
         * they do, one level up. */
        <HottestSectors />
      ) : tab === 'bonde' ? (
        /* 📈 Bonde (Ajay 2026-09-13: "create me a Bonde tab ... I wanna see
           his stocks"). His sales tiers are the universe, his Episodic Pivot
           is the entry, and the board is the intersection — either leg alone
           is unusable (the sales gate passes 50.6% of the scan; the Pivot
           alone carries declining-sales names). ✨ NEW marks arrivals. */
        <BondeBoard />
      ) : tab === 'gnt' ? (
        /* 📌 One public trader's posts + our own read (Ajay 2026-09-12:
           "I wanna track his stocks for investing"). Sentences, not a ticker
           list — he mixes live ideas with closed put trades. */
        <GntBoard />
      ) : tab === 'potus' ? (
        /* 🏛️ POTUS / federal (Ajay 2026-09-20: "I would like it to be in
           individual tickers but also in to the potus page in chart maps";
           earlier "Anytime POTUS does new investments show me those"). The
           📁 My holdings pattern: one Support tile per curated name in a fixed
           editorial order, then the watch's HEURISTIC candidates — its own
           fetcher, no universe pass, so the board controls and the grid are
           skipped. */
        <PotusBoard />
      ) : tab === 'growth' ? (
        /* 🚀 Explosive Growth (Ajay 2026-09-11: 100%+ sales AND 100%+ quarterly
         * EPS, "I wanna know when ever these are in demand, separately just
         * trackers", "remove the 700M rule for this page"). Its own endpoint,
         * its own board and its own alert kind — deliberately NO cap floor,
         * with the rows the trading engine will refuse marked ⛔ rather than
         * hidden. Sits beside Hottest: both are discovery surfaces. */
        <ExplosiveGrowth />
      ) : tab === 'long_term' ? (
        /* 📅 Long Term (Ajay 2026-11-12: "Save this entire list for me. In a
           New tab - Long Term …" and "Yeah I wanna find out the ones that are
           actually great in fundamentals and growth and sales and no debt but
           not growing in price action yet.."). His saved list on its own
           read-only endpoint (GET /chart-maps/long-term), re-read weekly by
           the server, owner only. Must sit BEFORE the SupportLevels fallback
           below. */
        <LongTermBoard />
      ) : tab === 'replays' ? (
        /* 🎬 Replays (Ajay 2026-11-17: "Can you store the videos in to the app
           please"). The nightly replay videos of one session on its own
           owner-only endpoint (GET /chart-maps/replays), read off his research
           folder through a read-only mount. Must sit BEFORE the SupportLevels
           fallback below. */
        <ReplaysBoard />
      ) : tab === 'order_flow' ? (
        /* 🧱 Order Flow (Ajay 2026-12-07: "create a new tab for order flow for strategy to pick stock give me the top
           list of 5 based on most monstrous order book"). The depth service's rank of the 👀 Watch names' books on its
           own owner-only route (POST /orderflow/depth/rank); sampled only while this tab is open. 🔴 outside Gajjala,
           UNMEASURED. Must sit BEFORE the SupportLevels fallback below. */
        <OrderFlowTab />
      ) : tab === 'high_adr' ? (
        /* 📏 High ADR (Ajay 2026-12-07: "Can you create me a tab with high ADR next to Gajjala and gajjala watch.." ·
           "Sort by highest ADR" · "Ignore the board cards"). One table off the latest SEPA scan on its own read-only
           endpoint (GET /chart-maps/high-adr) — no tiles. Must sit BEFORE the SupportLevels fallback below. */
        <HighAdrTab />
      ) : tab === 'oversold' ? (
        /* 🪫 Oversold (Ajay 2026-12-09: "can you create me an over sold tab based on RSI …" · "Just display only and
           also add SOXL in to that list" · "Whole scan universe"). One table on its own read-only endpoint
           (GET /chart-maps/oversold) — no tiles, no house chips. Must sit BEFORE the SupportLevels fallback below. */
        <OversoldTab />
      ) : tab === 'bnf_dip' ? (
        /* 🇯🇵 BNF 25-day dip (Ajay 2026-12-09: "can you back test this strategey" · 2026-12-10: "Creat a new tab for
           BNF's strategy"). One table on its own read-only endpoint (GET /chart-maps/bnf-dip) — no tiles, no house
           chips, no push. 🔴 outside GG; a LEAD, not proven. Must sit BEFORE the SupportLevels fallback below. */
        <BnfDipTab />
      ) : tab === 'filings' ? (
        /* 📑 Filings (Ajay 2026-12-16: "track all the filings by this channels notification ... add them to a new tab
           and track their progress from today in that tab keep track of the price create a table"). One table on its
           own read-only endpoint (GET /chart-maps/filings) — no tiles, no house chips, no push. 🔴 outside GG; a list,
           nothing measured. Must sit BEFORE the SupportLevels fallback below. */
        <FilingsTab />
      ) : tab === 'analyst_targets' ? (
        /* 🔭 Analyst Targets (Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per
           analyst rating yet? create a tab for me in chart maps like Gajjala"). Cards or one table on its own read-only
           endpoint (GET /chart-maps/analyst-targets) — no house chips, no push. 🔴 outside GG; research only, nothing
           measured. Must sit BEFORE the SupportLevels fallback below. */
        <AnalystTargetsTab />
      ) : tab === 'research_watch' ? (
        /* 🔬 Research Watch List (Dot, for Ajay, 2026-12-28: "a separate BNF-style shared Watch List that he and Dot can both
           use"). His own pins in groups, as cards or a table, on its own owner-only endpoint
           (GET /chart-maps/research-watch) — no house chips, no push. 🔴 outside GG; research only, nothing measured. Owner
           only (the tab filter above). Must sit BEFORE the SupportLevels fallback below. */
        <ResearchWatchTab />
      ) : tab === 'catalysts' ? (
        /* The Catalysts page body, mounted as a tab (Ajay 2026-09-05: "move
         * catalyst tab in to Chart maps"). Same component as the old
         * /catalysts page — which now redirects here — one implementation.
         * `embedded` drops its own page header and gauge banner (this page
         * already has them) and moves its sub-tab URL param to `sub` so it
         * cannot fight Chart Maps' own `tab`. */
        <CatalystsBoard embedded />
      ) : tab === 'gajjala' ? (
        /* 🚩 Gajjala's (Ajay 2026-10-13: "Name the Tab Gajjala's he has
           multiple strategies..around this"). His five 5-minute setups plus
           ☀️ / 🌙 / 📓 as sub-tabs, one read-only endpoint
           (GET /chart-maps/gajjala) the 5-minute cron pass fills — no
           universe pass here, so the board controls and the grid are
           skipped. Must sit BEFORE the SupportLevels fallback below. */
        <GajjalaBoard />
      ) : tab === 'gajjala_1m' ? (
        /* 🚩 Gajjala's 1-min (Ajay 2026-10-27: "Can you create a new page, I
           would like you to do the same logic of Gajjalas but on 1 min candles
           please."). The SAME board on its own endpoint
           (GET /chart-maps/gajjala-1m), every alert recorded in shadow. The
           KEY is load-bearing (BUILD_SPEC27 §6): without it React REUSES the
           🚩 Gajjala's board above (same component type, same slot) — its
           state kept and no on-open POST for this page. Must sit BEFORE the
           SupportLevels fallback below.
           RETIRED 2026-11-18 — hidden from the strip (isRetiredTab), still mounted on ?tab= for its 🏁 history; the server
           words say retired. */
        <GajjalaBoard key="gajjala_1m" variant="gajjala_1m" />
      ) : tab === 'gajjala_watch' ? (
        /* 👀 Gajjala's Watch (Ajay 2026-11-15: "I need dashboard to add tickers to Gajjalas watch dashboard. I wanna be
           able to remove and add remove tickers from the dashboard. When I add a ticker I need 1 min 3 min and 5 min
           charts... Not the SEPA"). His own tickers on its own owner-only endpoint (GET /chart-maps/gajjala-watch),
           filled by the watch's minute loop; the page is wide on this tab only (3×3 on his 27-inch
           monitor). Must sit BEFORE the SupportLevels fallback below.
           2026-12-26 (common_watch build contract §6): the gate draws Common Watch when the server says it is on, else
           this board exactly as before. A prop is not mounted until it is drawn, so the old board asks nothing meanwhile. */
        <CommonWatchGate legacy={
          <GajjalaWatchBoard headExtra={<>{me?.is_primary_admin ? <QqqFlowChip /> : null}<GgTimeWindow /></>} />
        } legacyHead={blurbEl} />
      ) : tab === 'gajjala_aplus' ? (
        /* 🅰️ Gajjala's A+ (Ajay 2026-12-13: "Can you add an A+ page in Gajjalas like SI.." · "Next to Gajjala's watch
           gajjala A+ and need to sort it by activity again on previous day.."). The SAME 🚩 board locked to the off-strip
           past_aplus sub of GET /chart-maps/gajjala (no sub strip, no sub= in the URL). The KEY is load-bearing: without it
           React REUSES the 🚩 board (same component type, same slot). Owner only (the tab filter above). Must sit BEFORE
           the SupportLevels fallback below. */
        <GajjalaBoard key="gajjala_aplus" variant="gajjala" lockSub={GG_PAST_APLUS_SUB} />
      ) : tab === SF_TAB ? (
        /* 🎓 Stock Fessor (Ajay 2026-12-13: "Look at his setup as a standalone but tag the card with Stockfessor or something
           in A+ for me to distinguish"). The SAME 🚩 board locked to the off-strip stockfessor sub of GET /chart-maps/gajjala
           (no sub strip, no sub= in the URL). The KEY is load-bearing: without it React REUSES the 🚩 / 🅰️ board (same
           component type, same slot). Owner only (the tab filter above). Must sit BEFORE the SupportLevels fallback below. */
        <GajjalaBoard key="stockfessor" variant="gajjala" lockSub={GG_STOCKFESSOR_SUB} />
      ) : tab === 'gajjala_audited' ? (
        /* 🧪 Gajjala · Audited (Ajay 2026-11-01: "I would like you to create a
           new tab for Gajjals when you modifiy with audit of End of day.."
           "Gajjals-Audited" "So we can keep track of improvements on this
           tab"). The SAME board on its own endpoint
           (GET /chart-maps/gajjala-audited): 🚩 Gajjala's reads filtered by the
           audit overlay, every alert recorded in shadow. The KEY is
           load-bearing, as for the 1-minute page: without it React REUSES the
           board above (same component type, same slot). Must sit BEFORE the
           SupportLevels fallback below. */
        <GajjalaBoard key="gajjala_audited" variant="gajjala_audited" />
      ) : tab === 'luk' ? (
        /* 🥇 Luk's (Ajay 2026-11-01: "look at other winners of US stocks
           champion ship and pic the next best one like Gajjala. Implement
           their strategy please if they have online resources." … "I need
           something like Gajjlala that is exposed"). Martin Luk's published
           method on its own read-only endpoint (GET /chart-maps/luk) the Luk
           pass fills — his three setups, his three scans, his Playbook, the 🏁
           record; every alert recorded in shadow, never sent. Its own
           component (not GajjalaBoard). Must sit BEFORE the SupportLevels
           fallback below. */
        <LukBoard />
      ) : tab === 'luk_modified' ? (
        /* LUK-MODIFIED (2026-12-31, for Ajay via Dot: "Implement research tab and direct Scanners links now"). The 9 / 21
           EMA merge-and-turn research scanner on its own routes (/chart-maps/luk-modified…). Nothing on it is sent, sized
           or ordered. Must sit BEFORE the SupportLevels fallback below. */
        <LukModified />
      ) : tab === 'news' ? (
        /* 📰 News (Ajay 2026-09-24: "give me a bullish market or bearsish
           market … pull Macro calendar that has T1 and T2 tier events … which
           sectors are bullish or which hotsectors are bearish. In a table.").
           One composed read, GET /chart-maps/news — the gauge's daily +
           weekly word, the T1/T2 macro rows, the 🔥 Hottest sector rows vs
           RSP, the headlines. Its own fetcher, no tiles, so the board
           controls and the grid are skipped. */
        <NewsTabBoard />
      ) : !isBoardTab(tab) ? (
        <SupportLevels symbol={supportSymbol} window={supportWindow} tf={supportTf}
                       onSymbol={setSupportSymbol} onWindow={setSupportWindow}
                          onView={setSupportView} retired={supportTfRetired} />
      ) : (
      <>
      {/* 0DTE only. Two facts a reader needs BEFORE the tiles, because either
        * one changes what the board means:
        *   - the session: after the close on expiry day the chain has settled,
        *     so a near-empty board is correct rather than broken;
        *   - the gap between names with a chain and names with anything
        *     tradeable, which is where the cost floors actually bite. */}
      {tab === 'zero_dte' && data?.session && (
        <div className={`cm-session cm-session-${data.session.state}`}
             role="status">
          <strong>{data.session.actionable ? 'Live' : 'Not live'}</strong>
          <span>{data.session.label}</span>
          {typeof data.with_chain === 'number' && (
            <span className="cm-session-counts">
              {data.with_contract ?? 0} of {data.with_chain} names have a
              contract clearing the spread, delta and volume floors
              {data.expiry ? ` · expiry ${data.expiry}` : ''}
            </span>
          )}
        </div>
      )}

      <div className="cm-controls">
        {/* ICT (2026-09-03): both sides are always scanned; Bias only narrows
          * what is shown. Micro picks the trigger clock the dormant loop runs
          * on once a daily level is tapped — 60m is the video's clock. */}
        {tab === 'ict' && (
          <label className="cm-ctl" title="Which side of the sweep. Bullish = the manipulation ran UNDER a key low or the accumulation lows and price pushed back up; bearish is the mirror over a key high. All shows both, ordered by state then grade.">
            Bias
            <select aria-label="ICT bias" value={bias}
                    onChange={(e) => setIctParam('bias', e.target.value, DEFAULT_ICT_BIAS)}>
              {ICT_BIASES.map((b) => (
                <option key={b.key} value={b.key}>{b.label}</option>
              ))}
            </select>
          </label>
        )}
        {tab === 'ict' && (
          <label className="cm-ctl" title="The trigger timeframe. The daily chart always sets the levels; this is the clock the manipulation, displacement, MSS and IFVG are read on once a level is tapped. 60m is the video's micro clock; 15m is a faster read of the same rules.">
            Micro
            <select aria-label="ICT micro timeframe" value={micro}
                    onChange={(e) => setIctParam('micro', e.target.value, DEFAULT_ICT_MICRO)}>
              {ICT_MICROS.map((m) => (
                <option key={m.key} value={m.key}>{m.label}</option>
              ))}
            </select>
          </label>
        )}
        {tab === 'gabbar' && (
          <label className="cm-ctl" title="Measure every covered name against one of Gabbar's band types. Aggressive is his shallowest buy zone; conservative 1 and 2 sit progressively deeper. Names he drew no such band for drop off the board under a lens.">
            Level
            <select value={gabbarLevel} onChange={(e) => setGabbarLevel(e.target.value)}>
              <option value="all">All bands</option>
              <option value="aggressive">🎯 Aggressive</option>
              <option value="conservative 1">🛡️ Conservative 1</option>
              <option value="conservative 2">🛡️ Conservative 2</option>
            </select>
          </label>
        )}
        {tab === 'gabbar' && (
          <label className="cm-ctl cm-ctl-check"
                 title="On (default): only names inside or within 3% of a measured band — the board answers 'is anything AT his levels'. Off: every covered name, ranked by distance, for shopping where the deeper entries sit.">
            <input type="checkbox" checked={gabbarTouchingOnly}
                   onChange={(e) => setGabbarTouchingOnly(e.target.checked)} />
            Touching only (≤3%)
          </label>
        )}
        {/* Not on Earnings: that board's order is "which group, then how much
            money traded", and a theme re-shuffle would misdescribe it. Same
            reason the backend returns empty sorts/tiers for the tab. */}
        {tab !== 'winners' && tab !== 'earnings' && (
          <label className="cm-ctl cm-ctl-check">
            <input type="checkbox" checked={themesFirst}
                   onChange={(e) => setThemesFirst(e.target.checked)} />
            Themes first (quantum · nuclear · robotics · AI semis)
          </label>
        )}
        {/* ⚡ Momentum burst — on EVERY board tab. Pins + badges, hides
          * nothing; the non-board tabs are listed with their reason in
          * lib/momentumBurst.ts::BURST_EXEMPT. */}
        <MomentumBurstToggle checked={burstOn} onChange={setBurstOn}
                             count={burstPin.pinned} unknown={burstPin.unknown}
                             behind={burstBehind} rule={data?.burst_rule}
                             note={data?.burst_note} tiles={tiles.length} />
        <RulesInfo section="momentum_burst" compact />
        {/* 🧱 The 1% pad under demand floors and support key levels (Ajay
            2026-09-30) — its rule, the stops it moves, the sell signals that
            now fire later and every HIS CALL, served by
            supply_demand/rules_info.py (section zone_pad). */}
        <RulesInfo section="zone_pad" compact />
        {/* ⊞ Expand all — every card's ▸ more in one click (the 🔥 Hottest
            precedent). Display only: it opens folds, never hides a card. */}
        <button type="button" className="cm-rescan" data-testid="cm-expand-more"
                aria-pressed={moreAll}
                title={moreAll
                  ? 'Close \u25B8 more on every card. A card you opened or closed by hand follows this again. Remembered on this browser.'
                  : 'Open \u25B8 more on every card \u2014 risk, tape, floor, sector and study reads. A card you open or close by hand keeps your choice until you press this again. Remembered on this browser.'}
                onClick={() => {
                  const next = !moreAll;
                  setMoreAll(next);
                  writeMoreExpandPref(next);
                }}>
          {moreAll ? '\u229F Collapse all' : '\u229E Expand all'}
        </button>
        {tab !== 'winners' && (
          <label className="cm-ctl">
            Window
            <select value={String(days || '')} onChange={(e) => setParams((p) => {
              const n = new URLSearchParams(p);
              if (e.target.value) n.set('days', e.target.value); else n.delete('days');
              return n;
            }, { replace: true })}>
              <option value="">Default</option>
              <option value="130">6 months</option>
              <option value="180">9 months</option>
              <option value="252">1 year</option>
              {/* Ajay 2026-09-06: "2 years ... 3 years and then keep 5 years
                * ... in all the chart map calculations and dropdown time
                * frames." Served from the deep 5y frame (board.DEEP_BARS_FROM). */}
              <option value="504">2 years</option>
              <option value="756">3 years</option>
              <option value="1260">5 years</option>
            </select>
          </label>
        )}
        {/* 2026-10-14 b (HIS CALL #4, "Can you add sort function on the
          * headers"): no generic Sort select on 🎢 — its three buttons and the
          * column headers own the order, and a header key is not one of the
          * served `sorts` (the select would show a non-option). */}
        {tab !== 'winners' && tab !== 'high_beta' && (data?.sorts || []).length > 0 && (
          <label className="cm-ctl">
            Sort
            <select
              aria-label="Sort the board"
              value={sort}
              onChange={(e) => setSortParam(e.target.value)}
            >
              {(data?.sorts || []).map((o) => (
                <option key={o.key} value={o.key}>{o.label}</option>
              ))}
            </select>
          </label>
        )}
        {tab !== 'winners' && (data?.tiers || []).length > 0 && (
          <label className="cm-ctl">
            Liquidity
            <select
              aria-label="Minimum average daily turnover"
              value={minTier}
              onChange={(e) => setParams((p) => {
                const n = new URLSearchParams(p);
                if (e.target.value === defaultMinTier(tab)) n.delete('min_tier');
                else n.set('min_tier', e.target.value);
                return n;
              }, { replace: true })}
            >
              {(data?.tiers || []).map((o) => (
                <option key={o.key} value={o.key}>{o.label}</option>
              ))}
            </select>
          </label>
        )}
        {tab !== 'winners' && (
          <button type="button" className="cm-rescan"
                  disabled={stream.scanning}
                  onClick={() => stream.start({ fast: true })}>
            {stream.scanning ? 'Scanning…' : '↻ Re-scan'}
          </button>
        )}
        {tab === 'winners' && (
          <label className="cm-ctl">
            Source
            <select value={source} onChange={(e) => setParams((p) => {
              const n = new URLSearchParams(p);
              n.set('tab', 'winners');
              n.set('source', e.target.value);
              // A chart-pattern name means nothing for a demand zone.
              if (e.target.value === 'zone') { n.delete('pattern'); n.delete('minervini'); }
              return n;
            }, { replace: true })}>
              {WINNER_SOURCES.map((s) => (
                <option key={s.key} value={s.key}>{s.label}</option>
              ))}
            </select>
          </label>
        )}
        {tab === 'winners' && source === 'pattern' && (
          <label className="cm-ctl cm-ctl-check">
            <input type="checkbox" checked={minerviniOnly}
                   onChange={(e) => setParams((p) => {
                     const n = new URLSearchParams(p);
                     n.set('tab', 'winners');
                     if (e.target.checked) n.set('minervini', 'true'); else n.delete('minervini');
                     return n;
                   }, { replace: true })} />
            SEPA qualifiers only
          </label>
        )}
        {tab === 'winners' && source === 'pattern' && data?.patterns?.length ? (
          <label className="cm-ctl">
            Pattern
            <select value={pattern || ''} onChange={(e) => setPattern(e.target.value || null)}>
              <option value="">All patterns</option>
              {data.patterns.map((p) => (
                <option key={p} value={p}>{p.replace(/_/g, ' ')}</option>
              ))}
            </select>
          </label>
        ) : null}
        <button className="cm-refresh" onClick={() => { setLoading(true); void load(); }}>
          ↻ Refresh
        </button>
      </div>

      {/* When this board was actually computed, and how new its bars are.
        * Ajay 2026-08-25: the same tiles two days running (a weekend plus one
        * flat session) read as "is this even updating?" — the board was fresh,
        * but carried no way to prove it. Wall-clock alone isn't enough: a scan
        * run five minutes ago over week-old bars is still stale, so the bar
        * date rides along. No timestamp from the server → no stamp; a made-up
        * "just now" would be the same false reassurance in the other
        * direction. */}
      {freshness ? <div className="cm-scanstamp">{freshness}</div> : null}

      {tab === 'winners' && data?.record ? (
        <div className="cm-record">
          <div className="cm-record-head">
            The record behind these charts —{' '}
            <b>{data.record.overall.wins} hit target</b>,{' '}
            <b>{data.record.overall.losses} stopped out</b>{' '}
            of {data.record.overall.n} resolved setups.
            {data.excluded_already_past_target
              ? ` ${data.excluded_already_past_target} more were already past target when recorded and are excluded.`
              : null}
          </div>
          <div className="cm-record-rows">
            {data.record.by_pattern.map((r) => (
              <button key={r.pattern}
                      className={`cm-record-row${pattern === r.pattern ? ' cm-record-on' : ''}`}
                      onClick={() => setPattern(pattern === r.pattern ? null : r.pattern)}>
                <span className="cm-record-name">{r.label}</span>
                <span className="cm-record-val">{recordLine(r)}</span>
                {isThinSample(r.n) ? <span className="cm-badge cm-badge-warn">small n</span> : null}
              </button>
            ))}
          </div>
          <div className="cm-record-caveat">{data.record.caveat}</div>
        </div>
      ) : null}

      {err ? <div className="cm-note cm-note-err">Couldn't load the board — {err}</div> : null}

      {/* Until 2026-09-06 Deep Demand opened with the zone-edge 🚀 list as
        * ~200 text rows above its cards. Ajay: "change the deep demand to be
        * like In Demand with charts and cards" — that read is the Breaking
        * tab now (board.py breaking_tiles); this tab is cards only. */}

      {/* The demand tab's own scan. NOT the SEPA stream above it — that one
        * feeds the VCP tab. Both this and the Back in Demand tab on
        * /supply-demand read one demand_reentry cache, so they watch the same
        * job and now show the same counter (Ajay 2026-08-17: "Are you updating
        * both pages when supply demand is getting updated"). */}
      {data?.warming && tab === 'ict' ? (
        /* The ICT engine warms in its own background thread (ict/engine.py
         * cached_or_warm, same pattern as demand_reentry) and this answers
         * warming:true rather than holding the connection open. The demand
         * counter above does not describe it, so it gets its own line. */
        <>
          <p className="cm-note" role="status">
            Scanning the ICT universe — daily levels for every $1B+ name, then the
            {' '}{micro} loop only for the names that tapped one. Usually under two
            minutes.
          </p>
          <p className="cm-note">
            The charts appear here as soon as it lands; you don't need to refresh.
          </p>
        </>
      ) : data?.warming && tab === 'dual_momentum' ? null
      /* 🏔️ ATH warms its own memo too — AthBoardNote prints its warming line. */
      : data?.warming && tab === 'ath' ? null
      /* 🛡️ Resiliency warms its own memo — ResiliencyBoardNote prints its warming line. */
      : data?.warming && tab === 'resiliency' ? null
      /* 📉 Down 40%+ warms its own memo — FallenBoardNote prints its warming line. */
      : data?.warming && tab === 'fallen' ? null
      /* 🔻 Down 10%+ today warms its own memo — Drop10BoardNote prints its warming line. */
      : data?.warming && tab === 'drop10' ? null
      /* 🎢 High Beta warms its own memo — HighBetaBoardNote prints its warming line. */
      : data?.warming && tab === 'high_beta' ? null
      /* 🕯️ Doji Sweep warms its own memo — DojiSweepBoardNote prints its warming line. */
      : data?.warming && tab === 'doji_sweep' ? null
      /* 📈 Golden Cross warms its own memo — GoldenCrossBoardNote prints its warming line. */
      : data?.warming && tab === 'golden_cross' ? null
      /* 🏎️ Dual Momentum warms its own memo (the page's engine, not the demand
       * scan) — its served warming line is printed by DualMomentumBoardNote. */
      : data?.warming && tab !== 'key_levels' ? (
        /* 🔑 Key Levels warms its own memo (not the demand scan) — its
         * served warming line is printed by KeyLevelsBoardNote above. */
        <>
          <DemandScanProgress progress={demandProgress ?? data.progress}
                              universeLabel={data.universe_key || universe}
                              running />
          <p className="cm-note">
            The charts appear here as soon as it lands; you don't need to refresh.
          </p>
        </>
      ) : null}

      {data?.sort_unavailable && (
        <p className="cm-note cm-note-warn">⚠️ {data.sort_unavailable}</p>
      )}
      {/* 🧨 The study's verdict, SERVED (board.explosive_study). It leads
        * with what was measured — including "no signal separates", which is the
        * branch the prior expects — so the 🧨 ordering is never read as an
        * explosiveness ranking it has not earned. No figure is typed here. */}
      {data?.explosive_study?.headline && (
        <StudyNote id="explosive" className="cm-explosive-study"
                   testId="cm-explosive-study"
                   headline={data.explosive_study.headline}
                   body={data.explosive_study.body}
                   fallbackNote={data.explosive_study.fallback_note}
                   limits={data.explosive_study.limits} />
      )}
      {/* 🎯 The entry-trigger study's verdict, SERVED (board.enterable_study).
        * The filter hides rows when ticked (OFF by default since 2026-12-22), so what it is built on has to be on the
        * page next to it — including "study running" / "no trigger separates",
        * which are the branches the prior expects. No figure is typed here. */}
      {data?.enterable_study?.headline && (
        <StudyNote id="enterable" className="cm-enterable-study"
                   testId="cm-enterable-study"
                   headline={data.enterable_study.headline}
                   body={data.enterable_study.body}
                   fallbackNote={data.enterable_study.fallback_note}
                   limits={data.enterable_study.limits} />
      )}
      {/* 🪜 The band-structure study's verdict, SERVED (board.band_structure_study).
        * Ajay asked for the thinnest ceiling first and a layered floor; the
        * study measured both and NOTHING separated, so the ordering that ships
        * is DESCRIPTIVE and the banner is where that is said, in his own words
        * — "thinnest ceiling first" is never read as a prediction it did not
        * earn. No figure is typed here; every one comes off the wire.
        *
        * GATED ON THE TAB'S KIND, the way the 🎯 read gates its own line: see
        * `bandNa` above. A tab with no band read shows the served n/a sentence
        * underneath instead, never this banner. */}
      {!bandNa && data?.band_structure_study?.headline && (
        <StudyNote id="band-structure" className="cm-band-study"
                   testId="cm-band-structure-study"
                   headline={data.band_structure_study.headline}
                   body={data.band_structure_study.body}
                   fallbackNote={data.band_structure_study.fallback_note}
                   limits={data.band_structure_study.limits}
                   /* What the ordering could actually reach — served only when
                    * the sort ran and worked, because it is applied after the
                    * board was cut to its page size. */
                   extra={data.band_structure_scope}
                   extraTestId="cm-band-structure-scope" />
      )}
      {/* …and what a tab with NO band read says instead: the served sentence,
        * on the page, where the 🎯 n/a line lives — not a banner about an
        * ordering this board does not have. */}
      {bandNa && bandNaText && (
        <p className="cm-note cm-dim" data-testid="cm-band-structure-na">🪜 {bandNaText}</p>
      )}
      {!!data?.dropped_thin && (
        <p className="cm-note">
          {data.dropped_thin} name{data.dropped_thin === 1 ? '' : 's'} hidden below the
          liquidity floor — thin tape, so the base is not tradeable at size.
        </p>
      )}
      {!!data?.dropped_bounced && (
        <p className="cm-note">
          {data.dropped_bounced} name{data.dropped_bounced === 1 ? '' : 's'} hidden — already
          bounced {data.bounce_done_pct ?? 7}%+ off the demand zone, so the arrival is over.
        </p>
      )}
      {/* Room floor count (2026-09-05). Rendered from the payload, so it says
        * what the SERVER hid on the print it actually read — and it shows even
        * when the floor hid every tile, which is when it matters most. */}
      {!!data?.hidden_low_room && (
        <p className="cm-note" data-testid="hidden-low-room"
           title={`Hidden by the room floor: fewer than ${data.min_room ?? data.min_room_default ?? DEFAULT_MIN_ROOM}% from the live print to the first unbroken band overhead. Pick "${CM_ANY_ROOM_LABEL}" to see them flagged ⛔. The floor is a view filter — nothing is gated on it.`}>
          {data.hidden_low_room} hidden: room &lt;{' '}
          {data.min_room ?? data.min_room_default ?? DEFAULT_MIN_ROOM}% to the
          first unbroken band overhead on the live print (the phone's own gate) — pick
          {' '}<em>{CM_ANY_ROOM_LABEL}</em> to see them.
        </p>
      )}
      {/* 🩹 Arrival-level filter count (2026-09-16). Served, like the room
        * floor's — it says what the SERVER dropped on this call, so a board
        * that shrank because of a chip is explained rather than just smaller. */}
      {DEEP_TAB && !!data?.hidden_by_level && (
        <p className="cm-note" data-testid="hidden-by-level">
          {data.hidden_by_level} hidden: arriving at a level you have switched off
          {data.levels && data.levels !== 'all' ? ` (showing ${data.levels})` : ''} — turn
          the chips back on to see them.
        </p>
      )}
      {tab === 'quick_bounce' && !!(data?.no_band || data?.no_print) && (
        <p className="cm-note" data-testid="quick-bounce-away">
          {data.qualifying ?? 0} names qualify historically; {data.no_band ?? 0} sit away from
          every proven demand band right now (or fell through one) and {data.no_print ?? 0} had no
          print — only names at or just above a band are listed.
        </p>
      )}
      {!!data?.tape_pool && (
        <p className="cm-note">
          Tape pulled for {data.tape_enriched} of the top {data.tape_pool} by
          the default ranking — off-exchange and retail need an intraday tape, so
          this ranks that pool, not the whole scan.
        </p>
      )}
      {(stream.scanning || stream.phase === 'done' || stream.error) && (
        <div className="cm-progress">
          <SepaScanProgress {...stream} />
          {stream.phase === 'done' && (
            <p className="cm-progress-note">
              Scan finished — the board below has been reloaded from it.
            </p>
          )}
        </div>
      )}

      {/* First load = nothing to dim, so the note carries it. On a tab with no
        * control row the receipt lands here instead — exactly one `cm-fetching`
        * on screen either way. */}
      {loading && !tiles.length
        ? <div className="cm-note">Loading charts…</div>
        : stale && !PHASE_ROW
        ? <div className="cm-note" role="status" aria-live="polite" data-testid="cm-fetching">
            {fetchingLabel(gradeSel, flightSel)}
          </div>
        : null}

      {/* 💎 The served note carries the tiny-year-ago-base exclusion sentence
        * (2026-11-12, JOBY +257,493% off a $15K quarter). With cards on the
        * board the note below never prints, so it prints here — served words
        * only, once. */}
      {tab === 'undervalue' && !err && tiles.length > 0 && data?.note
        && ((data as { growth_not_comparable?: number }).growth_not_comparable ?? 0) > 0 ? (
        <div className="cm-note" data-testid="uv-growth-excluded-note">{data.note}</div>
      ) : null}

      {!loading && !tiles.length && !data?.warming && !err ? (
        <div className="cm-note">
          {data?.note || 'Nothing matched on this tab right now.'}
        </div>
      ) : null}

      <OverlayLegend present={overlayGroups} hidden={tabHidden}
                           locked={lockedOverlays}
                     onToggle={toggleOverlay} />
      {/* What the 🎯 filter cost this grid — ALWAYS on the page while it is on,
        * even at "0 hidden", with the reasons in the backend's own words and a
        * one-click way back. A board that empties itself in silence is the one
        * failure mode a hiding filter has (OFF by default since 2026-12-22). */}
      <HiddenCount hidden={tilePart.hidden} unread={tilePart.unread}
                   hiddenByReason={tilePart.hiddenByReason}
                   enabled={enterableOnlyHere && enterableKind !== 'n/a'}
                   kind={enterableKind}
                   note={`Counted over the ${tiles.length} tile${tiles.length === 1 ? '' : 's'} on this page — raise the limit to read further down the scan.`}
                   reasons={tilePart.reasons} unhidden={tilePart.unhidden}
                   onToggleReason={toggleReason} unhideCount={unhide.size}
                   reasonTitle={roomChipTitle}
                   onShowAll={() => setEnterableOnly(false)}
                   onEnterableOnly={() => setEnterableOnly(true)} />
      {/* ⚡ The served session note (pre-market: every read unknown; live:
        * how the volume is projected; after the close: the closing print),
        * only while the box is ticked. */}
      {burstOn && data?.burst_note ? (
        <p className="cm-note" data-testid="cm-burst-note">⚡ {data.burst_note}</p>
      ) : null}
      <div className={`cm-grid${stale ? ' cm-grid-stale' : ''}`} aria-busy={stale || undefined}>
        {burstPin.rows.map((t) => (tab === 'fallen' ? (
          /* 📉 Down 40%+: the card plus its served 💥 / Bonde lines as a
           * SIBLING — PatternChart is one <Link>, and the pick chips' cites
           * are links of their own. */
          <div key={`${t.symbol}-${t.href}`} className="cm-fallen-card" data-testid={`cm-fallen-card-${t.symbol}`}>
            <PatternChart tile={t} study={data?.explosive_study}
                          bandStudy={data?.band_structure_study}
                          burst={burstOn ? (t.burst ?? null) : null}
                          expandAll={moreAll} />
            {emaNote(t)}
            <FallenCardExtras tile={t} legend={data?.fallen_board?.pick_legend ?? null} />
          </div>
        ) : tab === 'drop10' ? (
          /* 🔻 Down 10%+ today: the card plus its served 💥 lines as a SIBLING
           * — PatternChart is one <Link>, and an item's source is a link. */
          <div key={`${t.symbol}-${t.href}`} className="cm-fallen-card" data-testid={`cm-drop10-card-${t.symbol}`}>
            <PatternChart tile={t} study={data?.explosive_study}
                          bandStudy={data?.band_structure_study}
                          burst={burstOn ? (t.burst ?? null) : null}
                          expandAll={moreAll} />
            {emaNote(t)}
            <Drop10CardExtras tile={t} />
          </div>
        ) : tab === 'dual_momentum' && t.dm_surges ? (
          /* 📝 🏎️ Dual Momentum (2026-12-20): the card plus its closed surge-notes fold as a SIBLING — PatternChart is
           * one <Link>, and an item's source is a link. A tile without a block renders bare, as before. */
          <div key={`${t.symbol}-${t.href}`} className="cm-fallen-card cm-dm-card" data-testid={`cm-dm-card-${t.symbol}`}>
            <PatternChart tile={t} study={data?.explosive_study}
                          bandStudy={data?.band_structure_study}
                          burst={burstOn ? (t.burst ?? null) : null}
                          expandAll={moreAll} />
            {emaNote(t)}
            <DmSurgeTileFold block={t.dm_surges} />
          </div>
        ) : gridMemo.current.noted.has(t) ? (
          /* 〰️ An EMA line could not be computed: the note is a SIBLING of the card, never a grid cell of its own. */
          <div key={`${t.symbol}-${t.href}`} className="cm-fallen-card" data-testid={`cm-ema-note-card-${t.symbol}`}>
            <PatternChart tile={t} study={data?.explosive_study}
                          bandStudy={data?.band_structure_study}
                          burst={burstOn ? (t.burst ?? null) : null}
                          expandAll={moreAll} />
            {emaNote(t)}
          </div>
        ) : (
          <PatternChart key={`${t.symbol}-${t.href}`} tile={t} study={data?.explosive_study}
                        bandStudy={data?.band_structure_study}
                        burst={burstOn ? (t.burst ?? null) : null}
                        expandAll={moreAll} />
        )))}
      </div>

      {tilePart.rows.length ? (
        <div className="cm-foot">
          Showing {tilePart.rows.length}
          {data?.matched ? ` of ${data.matched} matches` : ''}
          {data?.scanned ? ` · ${data.scanned} names scanned` : ''}
          {data?.disclaimer ? <div className="cm-disclaimer">{data.disclaimer}</div> : null}
        </div>
      ) : null}
      {tab === 'dual_momentum' && data && !data.warming && (data.tab ?? 'dual_momentum') === 'dual_momentum' ? <DualMomentumNextInLine block={data.dual_momentum_board?.next_in_line ?? null} /> : null}
      {tab === 'dual_momentum' && data && !data.warming && (data.tab ?? 'dual_momentum') === 'dual_momentum' ? <DmSurgeBoardNote block={data.dual_momentum_board?.surge_notes ?? null} /> : null}

      {/* ICT only, under the board (Ajay 2026-09-03): the tile legend, how far
        * the dormant loop got, every owner constant the backend actually ran
        * with, and the source line. The constants are rendered from the
        * payload, not from a frontend copy, so a changed threshold shows up
        * here on the next scan with no deploy — and nothing here can claim
        * a number the video did not give. */}
      {/* `data.tab` guard: the board keeps the previous tab's payload on
        * screen while the next one loads (same as the tile grid), and a VCP
        * payload must not feed this block for the half second it takes. */}
      {tab === 'ict' && data && !data.warming && (data.tab ?? 'ict') === 'ict' ? (
        <div className="cm-note cm-ict-foot" data-testid="ict-foot">
          <div><strong>Legend</strong></div>
          <ul className="cm-ict-legend">
            {ICT_LEGEND.map((l) => (
              <li key={l.label}>
                <span className="cm-ict-glyph" aria-hidden="true">{l.glyph}</span>{' '}
                <strong>{l.label}</strong> — {l.hint}
              </li>
            ))}
          </ul>
          {data.counts ? (
            <div className="cm-ict-counts">
              <strong>Dormant loop</strong> — {data.counts.macro_n ?? 0} names on the
              daily pass · {data.counts.tapped_n ?? 0} tapped a level ·{' '}
              {data.counts.micro_n ?? 0} ran the {micro} loop
              {data.as_of ? ` · scanned ${String(data.as_of)}` : ''}
            </div>
          ) : null}
          {ictVideoParams.length ? (
            <div className="cm-ict-params" data-testid="ict-video-params">
              <strong>From the video</strong>:{' '}
              {ictVideoParams.map((r) => (
                <span key={r.key} className="cm-badge cm-badge-muted" title={r.key}>
                  {r.label} = {r.value}
                </span>
              ))}
            </div>
          ) : null}
          {ictOwnerParams.length ? (
            <div className="cm-ict-params" data-testid="ict-owner-params">
              <strong>Owner settings</strong> (house values — not from the video):{' '}
              {ictOwnerParams.map((r) => (
                <span key={r.key} className="cm-badge cm-badge-muted" title={r.key}>
                  {r.label} = {r.value}
                </span>
              ))}
            </div>
          ) : null}
          <div className="cm-ict-source">
            <strong>Source</strong> — Ajay's spec +{' '}
            <a href={ictSrc.url} target="_blank"
               rel="noreferrer noopener">{ICT_SOURCE.label}</a>
            {` (${ictSrc.stamps})`}. Not advice.
          </div>
        </div>
      ) : null}
      </>
      )}
      </EnterableFilterProvider>
      </TvcScopeContext.Provider>
      </GgHeadPageContext.Provider>
    </div>
  );
}

export default ChartMaps;
