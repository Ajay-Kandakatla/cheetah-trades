/* chartMaps — pure helpers for the Chart Maps study board (/chart-maps).
 *
 * Ajay 2026-08-15: "I need just maps that you are pulling show… look at
 * patterns and learn them day by day."
 *
 * Backend: backend/chart_maps/board.py (GET /chart-maps?tab=…). The server
 * returns ONE tile shape for all three tabs; everything here is geometry and
 * formatting, so the drawing component stays dumb and the numbers are testable.
 *
 * NOT advice — a study surface over scans that already exist.
 *
 * Ajay 2026-12-07 (isTvcTab, HIDDEN_CM_TABS): "Can you default trading view on the top not the button on the chart
 * itself the house button but on the top. Also make it available on all Gajjals tabs and hide the gajjals audited
 * tab.. Not using it"
 */
import { layoutLabels, type LabelItem } from './zonePlan';
import { emaLastNumber } from './ema';
import { EMA_TRIO, isEmaTone, type EmaTone } from './emaTrio';   // 2026-12-28: the one EMA 9 / 21 / 50 definition (imports only ./ema)
import type { DemandScanProgress } from './demandScanProgress';
import type { ExplosiveRead, ExplosiveStudy } from './bounceRoom';
import type { BandStructureRead, BandStructureStudy } from './bandStructure';
import type { EnterableKind, EnterableRead, EnterableStudy } from './enterable';
import type { IpoCorroboration, IpoUpcoming } from './ipoTab';
import type { AmdRaidsBlock } from './amdRaids';
import type { BurstCounts, BurstRead } from './momentumBurst';
import { DM_FILTER_PARAM, DM_MODE_ALL, DM_MODE_PARAM } from './dmFilters';
import { GGW_NIGHT_FLAG } from './ggwNight';   // 🌙 2026-12-06 (spec overnight §3.4): the overnight bar's `s`
import type { CmDmNextInLine } from './dmNextInLine';   // ⏭️ 2026-12-19 (spec dmnext §3.6): the served next-in-line block
import type { DmSurgeBlock, DmSurgeBoardNote } from './dmSurges';   // 📝 2026-12-20 (spec dm_surge §3.6): the served surge notes
import type { CmDmFilterItem, CmDmFilters, CmDmTileFilter } from './dmFilters';
import { RES_FILTER_PARAM, RES_MODE_PARAM } from './resiliencyFilters';
import { UV_VIEW_PARAM, UV_VIEW_PEERS } from './undervalueView';
import type { CmUndervalueView } from './undervalueView';
import type { CmFallenBoard, CmFallenRead } from './fallen';
import type { CmDrop10Board, CmDrop10Read } from './drop10';
import type { BondePick } from './bondePicks';
import { GG_SORT_PARAM, GG_SUB_PARAM, GG_TF_PARAM } from './gajjala';
import { HB_ALL_ON, HB_ALL_PARAM, HB_DIR_PARAM, HB_FILTER_PARAM, HB_MODE_PARAM, HB_OWN_PARAMS, HB_SORT_DROP, HB_SORT_SWING, HB_SORT_VOL } from './highBeta';
import type { CmHbTileFilter, CmHighBetaBoard, CmHighBetaRead, CmHighBetaRow } from './highBeta';
import type { CmDojiSweepBoard, CmDojiSweepRead } from './dojiSweep';
import { DJ_BODY_PARAM, DJ_FILTER_PARAM, DJ_OWN_PARAMS } from './dojiSweep';
import type { CmGoldenCrossBoard, CmGoldenCrossRead } from './goldenCross';   // 📈 2026-12-20 (golden_cross spec §3.6)
import { ON_OWN_PARAMS } from './overnightSession';
import { NEWS_OWN_PARAMS } from './newsFud';
import { CW_OWN_PARAMS } from './commonWatch';
import { RW_OWN_PARAMS } from './researchWatch';   // 🔬 2026-12-28: that file reads this one back, so use it INSIDE a function only
import { LUK_CAT_PARAM, LUK_SIDE_PARAM, LUK_SORT_PARAM, LUK_SPAN_PARAM, LUK_SUB_PARAM, LUK_TAB } from './luk';

export type CmTab = 'bonde' | 'keltner' | 'amd' | 'holdings' | 'vcp' | 'topping' | 'zones' | 'supply' | 'ict' | 'deep_demand' | 'quick_bounce' | 'breaking' | 'session' | 'gabbar' | 'undervalue' | 'support' | 'zero_dte' | 'winners' | 'earnings' | 'overnight' | 'signals' | 'catalysts' | 'hot_pullback' | 'hot_sectors' | 'growth' | 'patterns' | 'gnt' | 'ipo' | 'potus' | 'ema_frames' | 'luk_modified' | 'news' | 'key_levels' | 'dual_momentum' | 'ath' | 'resiliency' | 'fallen' | 'drop10' | 'high_beta' | 'oversold' | 'bnf_dip' | 'golden_cross' | 'gajjala' | 'gajjala_audited' | 'gajjala_1m' | 'high_adr' | 'gajjala_watch' | 'gajjala_aplus' | 'luk' | 'stockfessor' | 'doji_sweep' | 'long_term' | 'replays' | 'order_flow' | 'filings' | 'analyst_targets' | 'research_watch';
// Order = MOST-USED FIRST (Ajay 2026-09-06: "Move most used tabs to the
// beginning of the list"). Nothing had ever recorded which tab was open —
// page views log the pathname only, the API keeps no access log — so this
// first cut is the evidence at hand: every S/D push (demand, bounce, supply
// break) lands on Back in Demand / Deep Demand, Quick Bounce was asked for
// the same day, Session and Signals are the intraday reads of those names,
// Catalysts was moved in on 2026-09-05 with Overnight as its movers twin,
// Gabbar carries its own alerts. The SEPA slices (Strong VCP, S3 Topping)
// sit behind them because that scan is read on the SEPA page, ICT measured
// no edge (2026-09-04) and is a study board, and the rest are occasional.
// From this change on every tab open is counted (tabUsageKey → Mongo
// usage_stats `feature:chart-maps:tab:<tab>`), so the next cut is measured.
// Adjacencies kept: `deep_demand` → `quick_bounce` → `session` → `signals`
// (session READS the two demand boards; signals is the other intraday read),
// `catalysts` beside `overnight` (both movers boards), `topping` beside `vcp`
// (two slices of one SEPA scan file), `support` — the only per-ticker tool —
// closes the level boards before the option / ledger tabs. `supply` stays in
// the CmTab union so TAB_META keeps its copy and an old ?tab=supply deep link
// still renders (→ `ict`, see parseTab); it is not in CM_TABS.
// `hot_pullback` (2026-09-09) sits after `breaking`: it is the other side of
// the same demand structure — `breaking` is price leaving a lid, this is price
// flushing into a band and turning. It must NOT split `quick_bounce` from
// `breaking`, whose adjacency a frontend contract pins.
// `breaking` (2026-09-06, Ajay: "change the deep demand to be like In Demand
// with charts and cards") is the zone-edge 🚀 list that used to sit as ~200
// text rows on top of Deep Demand, now its own card board right after the
// demand cluster; Deep Demand is cards only, like Back in Demand.
// `patterns` (2026-09-09, Ajay: "Can you move chart patterns in to the
// Chartmaps page please and show the winning charts") mounts the Patterns
// page body; /patterns redirects here, the Catalysts precedent. `winners`
// deliberately STAYS at the end with the other ledger tabs — that grouping is
// its own tested rule — so "show the winning charts" is served by a link out
// of the patterns board instead: one at the top, one on every card, each
// filtered to that pattern. A link from the thing you are looking at beats a
// tab two seats over.
export const CM_TABS: CmTab[] = ['zones', 'deep_demand', 'quick_bounce', 'breaking', 'hot_pullback', 'patterns',
  // 🌀 Turning Bullish (Ajay 2026-09-13: "I need two tabs in chart maps
  // for me to look at where stocks are bullish in the recent 6 months
  // where they are turning bullish"). Placed mid-pack rather than at the
  // front on purpose: the order is supposed to be MEASURED, and a brand
  // new tab has no usage yet. `tabUsageKey` counts them from the first
  // open, so the next re-cut moves them on evidence.
  'keltner', 'amd',
  // 📁 My holdings (Ajay 2026-09-14: "about the new portfolio stocks I want
  // to run these against them" — the AMD / KC / supply-demand reads on the
  // names he actually owns, with his cost on every chart). Beside the two
  // study tabs it runs; no usage yet, so mid-pack like them.
  'holdings',
  // 🔑 Key Levels (Ajay 2026-09-28: "Also create me tab for keylevel main.
  // Sort them by stocks that are near lower keylevels"). Mid-pack right after
  // 📁 My holdings — TAB ORDER IS EARNED; tabUsageKey counts it from the
  // first open and the next re-cut moves it on the evidence. The slot is his
  // call (spec §7.5).
  'key_levels',
  // 🏎️ Dual Momentum (Ajay 2026-09-29: "Can you pull these in to chart maps
  // and add the demand zones logic to these?"). Right after 🔑 Key Levels,
  // mid-pack — TAB ORDER IS EARNED; tabUsageKey counts it from the first open
  // and the next re-cut moves it on the evidence. The slot is his call
  // (dual_momentum_tab spec §7 #1).
  'dual_momentum',
  // 🏔️ ATH (Ajay 2026-09-29: "Can you give me a new tab - for all the stocks
  // that are reaching all time highs? call it ATH. Once some of them are going
  // below their ATH or 52 Week Highs.."). Right after 🏎️ Dual Momentum,
  // mid-pack — TAB ORDER IS EARNED; tabUsageKey counts it from the first open
  // and the next re-cut moves it on the evidence. The slot is his call
  // (ath_tab spec §7 #10).
  'ath',
  // 🛡️ Resiliency (Ajay 2026-09-30: "Can you build me a new tab- Resileincy.
  // This is to help me with #1 - Stocks that are not going to by more than
  // 0.5% during a T1 event like FOMC or any others like todays Inflation and
  // GDP track T2s as well. #3 - Tape is positive and bullish EOD or Pre
  // market. but volume has to be accounted for. We have all of this data
  // already."). Right after 🏔️ ATH, mid-pack — TAB ORDER IS EARNED;
  // tabUsageKey counts it from the first open and the next re-cut moves it on
  // the evidence. The slot is his call (resiliency spec §7 #16).
  'resiliency',
  // 📉 Down 40%+ (Ajay 2026-10-02: "Can you build me a tab in chart maps
  // about stocks that dropped more than 40% lowers from like app loving
  // company as an example whcih si 60% low. But I also need you to capture
  // informations about sales like Bondes and other indicators based on Bondes
  // formula please." then "Scan the universe and bring me these stocks" and
  // "also add things like possible catalyst that made is drop like that.").
  // Right after 🛡️ Resiliency, mid-pack — TAB ORDER IS EARNED; tabUsageKey
  // counts it from the first open and the next re-cut moves it on the
  // evidence. The slot is his call (fallen spec §7 #17).
  'fallen',
  // 🔻 Down 10%+ today (Ajay 2026-10-03: "I would like to know about stocks
  // that falled intraday more than 10% new tab please."). Right after 📉 Down
  // 40%+, its daily cousin — TAB ORDER IS EARNED; tabUsageKey counts it from
  // the first open and the next re-cut moves it on the evidence.
  'drop10',
  // 🎢 High Beta (Ajay 2026-10-14: "Can you create a new tab for High Beta
  // stocks", after "Can you build me a category or filter for High Beta
  // stocks in Resilient and make a scan there were all down today especially
  // a qqq series."). Right after 🔻 Down 10%+ today, before 🚩 Gajjala's —
  // TAB ORDER IS EARNED; tabUsageKey counts it from the first open and the
  // next re-cut moves it on the evidence. Label and slot are his call
  // (high_beta spec §7 #1).
  'high_beta',
  // 🪫 Oversold (Ajay 2026-12-09: "can you create me an over sold tab based on
  // RSI or some research bunch of people have been using that word even Pankaj
  // I would like to know which ones are over sold look at Long term and
  // Explosive and some good small caps you researched to be considered in for
  // over sold tab" · "Just display only and also add SOXL in to that list" ·
  // "Whole scan universe"). Right after 🎢 High Beta, before 🚩 Gajjala's —
  // TABLE ONLY on its own read-only endpoint (GET /chart-maps/oversold), no
  // tiles. Display only, no measured edge. Label and slot are his call
  // (oversold spec §7 #1 / #2); tabUsageKey counts it from the first open.
  'oversold',
  // 🇯🇵 BNF 25-day dip (Ajay 2026-12-09: "can you back test this strategey" ·
  // 2026-12-10: "Creat a new tab for BNF's strategy"). Right after 🪫 Oversold,
  // before 🚩 Gajjala's — 🔴 OUTSIDE GG: TABLE ONLY on its own read-only
  // endpoint (GET /chart-maps/bnf-dip), no tiles, no push, no gate, no lane.
  // A LEAD, not proven. Label and slot are his call (bnftab spec HIS CALL #15);
  // tabUsageKey counts it from the first open.
  'bnf_dip',
  // 📈 Golden Cross (Ajay 2026-12-20: "Also can you give me a new page for
  // Golden cross. Where 50day MA crosses over 200 MA? I need this in chart
  // maps left of Gajjala.."). Right after 🇯🇵 BNF 25-day dip, immediately
  // before 🚩 Gajjala's — his "left of Gajjala". A tile board on
  // /chart-maps?tab=golden_cross; 🔴 outside GG; display only, no push. Label
  // and slot are his call (golden_cross spec HIS CALL 6); tabUsageKey counts it
  // from the first open.
  'golden_cross',
  // 🚩 Gajjala's (Ajay 2026-10-13: "Now can you build a new tab and build sub
  // tabs for it with multiple strategies. Name the Tab Gajjala's"). Right
  // after 🔻 Down 10%+ today, before 〰️ 9 EMA · W/M — TAB ORDER IS EARNED;
  // tabUsageKey counts it from the first open and the next re-cut moves it on
  // the evidence. Label and slot are his call (gajjala spec §7 #18).
  'gajjala',
  // 🧪 Gajjala · Audited (Ajay 2026-11-01: "I would like you to create a new
  // tab for Gajjals when you modifiy with audit of End of day.." "Gajjals-Audited"
  // "So we can keep track of improvements on this tab"). Right after 🚩
  // Gajjala's, before 🚩 Gajjala's 1-min — his "Gajjals-Audited" reads
  // adjacent; TAB ORDER IS EARNED; tabUsageKey counts it from the first open.
  // Label and slot are his call (gg-audited spec §7 #3 / #5).
  'gajjala_audited',
  // 🚩 Gajjala's 1-min (Ajay 2026-10-27: "Can you create a new page, I would
  // like you to do the same logic of Gajjalas but on 1 min candles please." and
  // "do everything and also add the track record for it from today.."). Right
  // after 🚩 Gajjala's, before 🕯️ Doji Sweep — TAB ORDER IS EARNED; tabUsageKey
  // counts it from the first open. Label and slot are his call (BUILD_SPEC27
  // §7 #10).
  'gajjala_1m',
  // 📏 High ADR (Ajay 2026-12-07: "Can you create me a tab with high ADR next
  // to Gajjala and gajjala watch.." · "Sort by highest ADR" · "Ignore the board
  // cards" · "I need a new tab for high ADR., do they have a real edge?").
  // IMMEDIATELY before 👀 Gajjala's Watch, his slot. TABLE ONLY off the latest
  // SEPA scan (GET /chart-maps/high-adr) — no tiles. MEASURED 2026-12-07 no edge (backend high_adr_tab.NOTE); was UNMEASURED until the edge
  // study lands; tabUsageKey counts it from the first open.
  'high_adr',
  // 👀 Gajjala's Watch (Ajay 2026-11-15: "I need dashboard to add tickers to
  // Gajjalas watch dashboard. I wanna be able to remove and add remove tickers
  // from the dashboard."). Right after 🚩 Gajjala's 1-min, before 🥇 Luk's —
  // TAB ORDER IS EARNED; tabUsageKey counts it from the first open. Owner only
  // (pages/ChartMaps filters it for a loaded non-owner). Label and slot are his
  // call (gajjala-watch spec §7 #9).
  'gajjala_watch',
  // 🅰️ Gajjala's A+ (Ajay 2026-12-13: "Can you add an A+ page in Gajjalas like SI.." — asked which list, "Next to Gajjala's
  // watch gajjala A+ and need to sort it by activity again on previous day.."). IMMEDIATELY after 👀 Gajjala's Watch, before
  // 🎬 Replays — his slot (ptag spec §7 #2). Owner only (pages/ChartMaps filters it for a loaded non-owner). The SAME
  // GajjalaBoard locked to the off-strip `past_aplus` sub; not a universe pass (isBoardTab).
  'gajjala_aplus',
  // 🎬 Replays (Ajay 2026-11-17: "Can you store the videos in to the app
  // please"). MOVED 2026-11-18 from after 📅 Long Term to IMMEDIATELY after
  // 👀 Gajjala's Watch, the end of the Gajjala group — Ajay: "Can you put
  // replays tab next to the Gajjala's please I cant find it in search either".
  // Owner only (ChartMaps.tsx hides it beside 👀 Watch for a loaded non-owner).
  'replays',
  // 🧱 Order Flow (Ajay 2026-12-07: "create a new tab for order flow for strategy to pick stock give me the top list of
  // 5 based on most monstrous order book"). IMMEDIATELY after 🎬 Replays — his call Q11 (orderflow-tab spec §7 #11).
  // Owner only (ChartMaps.tsx hides it beside 👀 Watch for a loaded non-owner). 🔴 outside Gajjala. UNMEASURED.
  'order_flow',
  // 🥇 Luk's (Ajay 2026-11-01: "look at other winners of US stocks champion
  // ship and pic the next best one like Gajjala. Implement their strategy
  // please if they have online resources." … "I need something like Gajjlala
  // that is exposed"). Right after 🚩 Gajjala's 1-min, before 🕯️ Doji Sweep —
  // TAB ORDER IS EARNED; tabUsageKey counts it from the first open. Label and
  // slot are his call (luk spec §7 #1).
  'luk',
  // 🎓 Stock Fessor (Ajay 2026-12-13: "https://www.youtube.com/watch?v=UuibHWRfdOw Can you build this guys setup please..
  // call it stock fessor…" · "Ok for stock fessor do not go by Gajjala just list list any runners based on his starategy
  // that kept 50% of the highs or something.."). IMMEDIATELY after 🥇 Luk's, before 🕯️ Doji Sweep — his default (stockfessor
  // spec §7 Q10). Owner only (pages/ChartMaps filters it for a loaded non-owner). The SAME GajjalaBoard locked to the
  // off-strip `stockfessor` sub; not a universe pass (isBoardTab). 🔴 outside GG — NOT in GG_FAMILY_TABS (the 🥇 Luk rule).
  'stockfessor',
  // 🕯️ Doji Sweep (Ajay 2026-10-16: "create me a new tab for Doji candle after
  // a sweep. For any stocks after a down trend. May be from all chart maps
  // especially on the 60% 70% down stocks"). Right after 🚩 Gajjala's, before
  // 〰️ 9 EMA · W/M — TAB ORDER IS EARNED; tabUsageKey counts it from the first
  // open. Label and slot are his call (doji spec §7 Q1).
  'doji_sweep',
  // 〰️ 9 EMA · W/M (Ajay 2026-09-23: "Also a new tab for 9EMA lines on our
  // charts for weekly charts and monthly charts please"). It draws the same
  // names the ⚡ Signals tab runs on, one bar size up, so it sits with the
  // other per-name chart boards rather than at the front: TAB ORDER IS
  // EARNED. `tabUsageKey` counts it from its first open, exactly as it
  // counted 🌀 KC, 🌀 AMD, 📁 My holdings and 🆕 IPOs into their slots, and
  // the next re-cut moves it on the evidence. Nothing in front of it moves.
  'ema_frames',
  // LUK-MODIFIED (2026-12-31, for Ajay via Dot: "Implement research tab and direct Scanners links now"). The 9 / 21 EMA
  // merge-and-turn research scanner, beside the other per-name EMA charts — one inserted slot, no other tab moves. Also
  // opened straight from the Scanners menu. Research only, outside GG and outside Luk's own rules.
  'luk_modified',
  // Bonde (Ajay 2026-09-13: "create me a Bonde tab ... I wanna see his
  // stocks"). Beside the growth boards it belongs with, not at the front —
  // same measured-order rule as the two above.
  'bonde',
  'session', 'signals', 'hot_sectors',
  // 📰 News (Ajay 2026-09-24: "build me a news tab in chartmaps to give me a
  // bullish market or bearsish market … which sectors are bullish or which
  // hotsectors are bearish. In a table."). Right after 🔥 Hottest, whose
  // sector rows its table reads — not at the front: TAB ORDER IS EARNED, and
  // `tabUsageKey` counts it from its first open like every tab before it.
  // The slot is his call (spec §7.2).
  'news',
  // 📑 Filings (Ajay 2026-12-16: "track all the filings by this channels
  // notification ... add them to a new tab and track their progress from today
  // in that tab keep track of the price create a table"). Right after 📰 News —
  // one inserted slot, no other tab moves (filings spec §7.1, his call).
  'filings',
  'growth',
  // 📅 Long Term (Ajay 2026-11-12: "Save this entire list for me. In a New tab
  // - Long Term - Remember this analays criteria I am asking you to for this
  // tab and keep updating it from all the other tabs info.. Weekly and if
  // something gets dropped let me know when to like is Sales drop or Stage 2 to
  // Stage 3 or stage 4 changes."). IMMEDIATELY after 🚀 Explosive Growth —
  // TAB ORDER IS EARNED; tabUsageKey counts it from the first open and the next
  // re-cut moves it on the evidence. Label and slot are his call (long-term
  // spec §7 #12).
  'long_term',
  // 🔭 Analyst Targets (Ajay 2026-12-27: "get me a list of stocks that have high
  // analyst rating vs they are not per analyst rating yet? create a tab for me in
  // chart maps like Gajjala"). Right after 📅 Long Term — one inserted slot, no
  // other tab moves (analyst-targets spec §7 #12, HIS CALL, provisional).
  'analyst_targets',
  // 🔬 Research Watch List (Dot, for Ajay, 2026-12-28: "a separate BNF-style
  // shared Watch List that he and Dot can both use"). Right after 🔭 Analyst
  // Targets — one inserted slot, no other tab moves (research-watch spec §7 #13,
  // HIS CALL, provisional). Owner only: pages/ChartMaps.tsx filters the strip and
  // the ?tab= link. Not the 👀 Watch tab and not /watchlist.
  'research_watch',
  // 🆕 IPOs ≤2y (Ajay 2026-09-19: "IPO of hot sector theme of stocks and
  // then add them as a tab in Chart maps"). A tile board off the chart-maps
  // dispatcher, beside the growth board it was asked for next to; no usage
  // yet, so it takes the slot rather than the front (spec §7.6 — his call).
  'ipo',
  'gnt',
  // 🏛️ POTUS / federal (Ajay 2026-09-20: "also in to the potus page in
  // chart maps"). Same pattern as 📁 My holdings — its own fetcher, one
  // Support tile per curated name — beside the other tracker board (GnT).
  'potus',
  'catalysts', 'overnight', 'gabbar', 'vcp', 'topping', 'ict', 'undervalue', 'support', 'zero_dte', 'earnings', 'winners'];

/** The tab a bare /chart-maps (and any unknown ?tab=) opens on — the FIRST,
 *  most-used tab, so the landing board follows the order itself. */
export const DEFAULT_TAB: CmTab = CM_TABS[0];

/* 🎯 ENTERABLE_KIND — which read each tab's rows get (2026-09-15). CONFIG, not
 * a rule: it mirrors backend/supply_demand/enterable.py::KIND_BY_TAB and is
 * pinned against the same fixture both suites read
 * (backend/tests/fixtures/enterable_mirror_2026_09_15.json). The SERVED
 * `enterable_kind` wins wherever the payload carries it; this map is the
 * fallback before the first response lands.
 *
 *   `demand`       — the rows are demand reversals, the read and the filter apply;
 *   `supply_break` — 🚀 Breaking: room to the NEXT lid is the read;
 *   `n/a`          — the rows are pivots / highs / lids / events / options /
 *                    value, never demand reversals, so a demand read would blank
 *                    the tab by construction. The filter is inert there and the
 *                    chip says why. Which tabs sit in which bucket is HIS CALL
 *                    (spec §7.16) — the hide rate per tab is measured on the
 *                    live payload and handed to him.
 *
 * `supply` (the legacy tab replaced by `ict` on 2026-09-03, still in CmTab for
 * old bookmarks but never returned by parseTab and not in CM_TABS) is absent
 * here on purpose: the map is the backend's map, key for key. */
export const ENTERABLE_KIND = {
  zones: 'demand', deep_demand: 'demand', quick_bounce: 'demand', hot_pullback: 'demand',
  session: 'demand', signals: 'demand', overnight: 'demand', patterns: 'demand',
  bonde: 'demand', growth: 'demand', gnt: 'demand', catalysts: 'demand', hot_sectors: 'demand',
  keltner: 'demand', amd: 'demand', gabbar: 'demand', ict: 'demand',
  breaking: 'supply_break',
  // chip only — the FE never hides these (contract: a position is never hidden,
  // and the Support tab answers one symbol).
  holdings: 'demand', support: 'demand',
  vcp: 'n/a', winners: 'n/a', topping: 'n/a', earnings: 'n/a', zero_dte: 'n/a', undervalue: 'n/a',
  // 〰️ 9 EMA · W/M (2026-09-23): the tiles are WEEKLY and MONTHLY bars with a
  // moving average on them — there is no demand band and no daily reversal to
  // read, so a demand read would blank the tab by construction. Inert, and the
  // chip says why.
  ema_frames: 'n/a',
  // 📰 News (2026-09-24): sector rows and headlines, no ticker rows — a demand
  // read has nothing to read. Inert, and the chip says why.
  news: 'n/a',
  // 🏎️ Dual Momentum (2026-09-29): a leader list drawn with the demand read —
  // the gate read he asked for. The default-on 🎯 filter hides BLOCKED leaders
  // here as on every demand board (dual_momentum_tab spec §7 #2, HIS CALL).
  dual_momentum: 'demand',
} as Record<CmTab, EnterableKind>;

/** 🏎️ Dual Momentum tab (2026-09-29): the tab-scoped served sort key for
 *  "📍 Nearest demand first" (chart_maps/dual_momentum_tab.SORT_NEAREST_DEMAND).
 *  The toggle's labels are taken from the SERVED `sorts`, never typed here. */
export const DM_SORT_NEAREST = 'nearest_demand';

/** 💰 Dual Momentum market-cap order (Ajay 2026-09-29: "Also a sort by market
 *  cap please") — two tab-scoped served keys (dual_momentum_tab.SORT_MARKET_CAP
 *  / SORT_MARKET_CAP_ASC) so the direction lives in `?sort=` like the toggle.
 *  Labels are served, never typed here. */
export const DM_SORT_MARKET_CAP = 'market_cap';
export const DM_SORT_MARKET_CAP_ASC = 'market_cap_asc';

/** The key a 💰 click asks for, given the SERVED sort: largest first, and a
 *  second click (largest first already served) flips to smallest first; from
 *  smallest first it flips back. From any other order: largest first. */
export function dmCapSortNext(served: string | null | undefined): string {
  return served === DM_SORT_MARKET_CAP ? DM_SORT_MARKET_CAP_ASC : DM_SORT_MARKET_CAP;
}

/** 🏔️ ATH tab (2026-09-29): the tab-scoped served sort key for the ↘️ Slipping
 *  group (chart_maps/ath_tab.SORT_SLIPPING); `default` is 🏔️ At ATH. The
 *  toggle's labels are taken from the SERVED `sorts`, never typed here. */
export const ATH_SORT_SLIPPING = 'slipping';

/** 🛡️ Resiliency tab (2026-09-30, five keys since 2026-10-07): the tab-scoped
 *  served sort keys (chart_maps/resiliency_tab.SORT_T1 / SORT_T2 / SORT_DOWN /
 *  SORT_TODAY / SORT_GROWTH). `default` RESOLVES per request on the server
 *  (📅 today's move once the session has a print, else 🛡️ T1 hold rate) and is
 *  never a toggle button. The toggle's labels are taken from the SERVED
 *  `sorts`, never typed here. */
export const RES_SORT_T1 = 'res_t1';
export const RES_SORT_T2 = 'res_t2';
export const RES_SORT_DOWN = 'res_down';
export const RES_SORT_TODAY = 'res_today';
export const RES_SORT_GROWTH = 'res_growth';

/** 📉 Down 40%+ tab (2026-10-02): the two tab-scoped served sort keys
 *  (chart_maps/fallen_tab.SORT_DEPTH / SORT_SALES) and the depth-view param
 *  (fallen_tab.DEPTH_PARAM). `default` is the served default order; the 💰
 *  cap keys are the Dual Momentum ones above. Labels and the depth steps are
 *  taken from the SERVED payload, never typed here. */
export const FALLEN_SORT_DEPTH = 'fallen_depth';
export const FALLEN_SORT_SALES = 'fallen_sales';
export const FALLEN_DEPTH_PARAM = 'depth';

/** 🔻 Down 10%+ today (2026-10-05): the three tab-scoped served sort keys
 *  (chart_maps/drop10_tab.SORT_NOW / SORT_RECLAIM / SORT_RVOL). `default` is
 *  the served default order (deepest at the low). Labels are SERVED. */
export const DROP10_SORT_NOW = 'drop10_now';
export const DROP10_SORT_RECLAIM = 'drop10_reclaim';
export const DROP10_SORT_RVOL = 'drop10_rvol';

/** 🎢 High Beta (2026-10-14): the three tab-scoped served sort keys
 *  (chart_maps/high_beta_tab.SORT_SWING / SORT_DROP / SORT_VOL — β × today's
 *  drop, 📉 today's drop, and his "sort my most volatile stocks" by σ). The
 *  server resolves `default` to the first. Defined in lib/highBeta; labels
 *  are SERVED. */
export { HB_SORT_SWING, HB_SORT_DROP, HB_SORT_VOL };

/** usage/track key for one tab open (landing or click). Read back from Mongo
 *  `usage_stats` as `feature:chart-maps:tab:<tab>` (count + weekday/hour
 *  buckets) to re-cut CM_TABS from measured use. */
export function tabUsageKey(t: CmTab): string {
  return `chart-maps:tab:${t}`;
}

/** Tabs driven by a scan. `support` answers one ticker on request, so the
 *  board loader, the sort/tier controls and the tile grid are all skipped for
 *  it — asking /chart-maps for an unknown tab silently returns the VCP board. */
export function isBoardTab(t: CmTab): boolean {
  // `session` joins `support` as a non-board tab: it has its own endpoint
  // (/supply-demand/session-board) and its own row renderer, so the tile grid
  // and the sort/tier controls are skipped for it too.
  // `catalysts` (2026-09-05) mounts the Catalysts page body — its own scan
  // endpoints and sub-tabs, nothing from /chart-maps.
  return t !== 'support' && t !== 'session' && t !== 'overnight' && t !== 'signals'
    && t !== 'catalysts' && t !== 'hot_pullback' && t !== 'patterns'
    && t !== 'hot_sectors'
    // `holdings` (2026-09-14) is one /chart-maps/support call per name he
    // owns — his portfolio is not a universe pass.
    && t !== 'holdings'
    // Bonde is a sectioned table off /bonde/board, not a tile grid.
    && t !== 'bonde'
    && t !== 'growth'
    && t !== 'gnt'
    // 🏛️ POTUS (2026-09-20) is one /chart-maps/support call per curated name
    // plus the watch's candidate table — no universe pass, no tile grid.
    // `ipo` is NOT here: it is a tile board off the dispatcher like the rest.
    && t !== 'potus'
    // 〰️ 9 EMA · W/M (2026-09-23) is one /chart-maps/ema-frames call per name
    // on his ⚡ Signals watchlist — weekly / monthly bars, not a universe pass —
    // so the board loader and the sort / tier / room controls are skipped.
    && t !== 'ema_frames'
    // LUK-MODIFIED (2026-12-31) — its own routes under /chart-maps/luk-modified, filled by a scan started by hand. Not a
    // universe pass of this page, so the board loader and its controls are skipped and LukModified draws it.
    && t !== 'luk_modified'
    // 📰 News (2026-09-24) is one composed read, GET /chart-maps/news — the
    // gauge, the T1/T2 macro rows, the sector table and the headlines. No
    // universe pass and no tiles, so the board loader and its controls are
    // skipped and NewsTabBoard draws it.
    && t !== 'news'
    // 🚩 Gajjala's (2026-10-13) is its own read-only endpoint,
    // GET /chart-maps/gajjala, filled by a 5-minute cron pass over HIS scanner
    // on 5- and 15-minute bars — not a /chart-maps universe pass, so the board
    // loader and its daily sort / tier / room controls are skipped and
    // GajjalaBoard draws it with its own sub-tabs.
    && t !== 'gajjala'
    // 🚩 Gajjala's 1-min (2026-10-27) — the same board on its own read-only
    // endpoint, GET /chart-maps/gajjala-1m, filled about once a minute by the
    // 1-minute loop the 🚩 cron pass spawns. Not a universe pass either.
    && t !== 'gajjala_1m'
    // 🧪 Gajjala · Audited (2026-11-01) — the same board on its own read-only
    // endpoint, GET /chart-maps/gajjala-audited: 🚩 Gajjala's 5-minute reads
    // with the audit overlay. Not a universe pass either.
    && t !== 'gajjala_audited'
    // 🥇 Luk's (2026-11-01) — its own read-only endpoint, GET /chart-maps/luk,
    // filled by the Luk pass the 🚩 cron pass spawns (his three setups on 1- /
    // 5- / 60-minute bars, his three scans, his Playbook, the 🏁 record). Not a
    // universe pass, so the board loader and its controls are skipped and
    // LukBoard draws it with its own sub-tabs.
    && t !== 'luk'
    // 📅 Long Term (2026-11-12) — its own read-only endpoint,
    // GET /chart-maps/long-term: his saved list re-read weekly by the server
    // (owner only). Not a universe pass, so the board loader and its controls
    // are skipped and LongTermBoard draws it.
    && t !== 'long_term'
    // 🎬 Replays (2026-11-17) — its own owner-only endpoint,
    // GET /chart-maps/replays: the nightly replay videos of one session, read
    // off his research folder through a read-only mount. Not a universe pass,
    // so the board loader and its controls are skipped and ReplaysBoard draws it.
    && t !== 'replays'
    // 🧱 Order Flow (2026-12-07) — its own owner-only endpoint,
    // POST /orderflow/depth/rank: the depth service's rank of the 👀 Watch
    // names' books. Not a universe pass, so the board loader and its controls
    // are skipped and OrderFlowTab draws it.
    && t !== 'order_flow'
    // 👀 Gajjala's Watch (2026-11-15) — its own owner-only endpoint,
    // GET /chart-maps/gajjala-watch: his own tickers on 1- / 3- / 5-minute bars,
    // filled by the watch's minute loop. Not a universe pass, so the board
    // loader and its controls are skipped and GajjalaWatchBoard draws it.
    && t !== 'gajjala_watch'
    // 🅰️ Gajjala's A+ (2026-12-13) — its own board: GajjalaBoard locked to the past_aplus sub of
    // GET /chart-maps/gajjala. Not a universe pass, so the board loader and its controls are skipped.
    && t !== 'gajjala_aplus'
    // 🎓 Stock Fessor (2026-12-13) — its own board: GajjalaBoard locked to the stockfessor sub of GET /chart-maps/gajjala.
    // Not a universe pass, so the board loader and its controls are skipped.
    && t !== 'stockfessor'
    // 📏 High ADR (2026-12-07) — its own read-only endpoint,
    // GET /chart-maps/high-adr: one table off the latest SEPA scan's rows
    // (ADR ≥ sepa.adr.ADR_LEADER_MIN). Not a universe pass and no tiles ("Ignore
    // the board cards"), so the board loader and its controls are skipped and
    // HighAdrTab draws it.
    && t !== 'high_adr'
    // 🪫 Oversold (2026-12-09) — its own read-only endpoint,
    // GET /chart-maps/oversold: one table of the names that read oversold on a
    // published RSI rule (backend chart_maps/oversold_tab.py). Not a tile board,
    // so the board loader and its controls are skipped and OversoldTab draws it.
    && t !== 'oversold'
    // 🇯🇵 BNF 25-day dip (2026-12-10) — its own read-only endpoint,
    // GET /chart-maps/bnf-dip: one table of the scan names on the served dip
    // rule (backend chart_maps/bnf_dip_tab.py). Not a tile board, so the
    // board loader and its controls are skipped and BnfDipTab draws it.
    && t !== 'bnf_dip'
    // 📑 Filings (2026-12-16) — its own read-only endpoint,
    // GET /chart-maps/filings: one table of the StockTwits @FilingTracker posts
    // and the price since each (backend filing_tracker/board.py). Not a tile
    // board, so the board loader and its controls are skipped and FilingsTab
    // draws it.
    && t !== 'filings'
    // 🔭 Analyst Targets (2026-12-27) — its own read-only endpoint,
    // GET /chart-maps/analyst-targets: the names far from their analyst target,
    // in the served order (backend analyst_targets/tab.py). Not a
    // tile board, so the board loader and its controls are skipped and
    // AnalystTargetsTab draws it.
    && t !== 'analyst_targets'
    // 🔬 Research Watch List (2026-12-28) — its own owner-only endpoint,
    // GET /chart-maps/research-watch: the pinned names, in the served order
    // (backend research_watch/tab.py). Not a tile board, so the board loader and
    // its controls are skipped and ResearchWatchTab draws it.
    && t !== 'research_watch';
}

export const TAB_META: Record<CmTab, { label: string; blurb: string }> = {
  // 🏔️ ATH (Ajay 2026-09-29). Every number on the board is served — the band,
  // the look-back and every count ride in the header, none is typed here.
  // UNMEASURED: no study measures names at an all-time high forward.
  // 🛡️ Resiliency (Ajay 2026-09-30). Every number on the board is served;
  // nothing here is typed. UNMEASURED: holding on past data days is not a
  // forecast. Copy = resiliency spec §3.12 (the 0.5% / 75% / 365 days live in
  // the served rules, HIS CALLs #1/#4/#5). The 🌅 volume leg is OFF
  // (resiliency_tab.PM_VOLUME_VERIFIED = False, follow-up 2026-09-30): the
  // blurb must not promise it until that flag flips (contracts + backend pin).
  // 📉 Down 40%+ (Ajay 2026-10-02). Every number on the board is served — the
  // threshold, the 252-session year, the depth steps and every count ride in
  // the header / count line, none is typed here outside his quotes. Copy =
  // fallen spec §3.9. UNMEASURED: no study measures names far under a
  // 52-week high, with any count of Bonde's legs, forward.
  fallen: {
    label: '\u{1F4C9} Down 40%+',
    blurb: 'Stocks far under their 52-week high, with Bonde\'s static pick legs and what may have hit them. Ajay 2026-10-02: "Can you build me a tab in chart maps about stocks that dropped more than 40% lowers from like app loving company as an example whcih si 60% low. But I also need you to capture informations about sales like Bondes and other indicators based on Bondes formula please." then "Scan the universe and bring me these stocks" and "also add things like possible catalyst that made is drop like that." THE LIST is every name in the universe whose last closed close sits at or past the line above the grid under its 52-week high (the highest intraday high of the last year of closed sessions); ETFs and names whose bars carry a one-session jump the price layer calls impossible are left out and counted. EACH CARD shows the distance, the high and its day, the 52-week low, cap, sector, the sales numbers the \u{1F4C8} Bonde tab shows, his pick legs with their sources, the demand band, and \u{1F4A5} what hit it \u2014 the biggest down day since the high and what this app has on file around it, labelled possible. UNMEASURED \u2014 nothing here gates, pushes or trades. Not advice.',
  },
  // 🔻 Down 10%+ today (Ajay 2026-10-03). Every number on the board is served —
  // the threshold, the session, the as-of time and every count ride in the
  // header / count line; none is typed here outside his quote. UNMEASURED: no
  // study measures what a name that fell this far intraday does next.
  drop10: {
    label: '\u{1F53B} Down 10%+ today',
    blurb: 'Stocks whose session low fell 10% or more under the prior close. Ajay 2026-10-03: "I would like to know about stocks that falled intraday more than 10% new tab please." THE LIST is every stock in the universe whose low this session sat at or past that line under the prior session\'s close \u2014 the ones still that far down and the ones that came back above it (reclaimed), both listed and labelled. In market hours it is LIVE (today\'s snapshot, re-read about every minute); after 16:00 ET it is today\'s regular session; before the open, overnight and on weekends it is the last closed session. ETFs, delisted names and drops the data cannot be trusted on (a split, a bad print, a decimal shift) are left out, counted and named under the grid. EACH CARD shows the low and where the print is now, the gap against the move after the open, the volume against its 50-day normal (projected to a full session during the day), what its sector ETF, its theme and RSP did, the demand band, and \u{1F4A5} what is on file from the session before through today, labelled possible. UNMEASURED \u2014 nothing here gates, pushes or trades. Not advice.',
  },
  // 🎢 High Beta (Ajay 2026-10-14). Every number on the BOARD is served — the
  // counts, the top-20% cut, today's moves and every table cell ride in the
  // payload. The four numbers in this blurb (β 1.5 / 2.0, top 20%, down 5%)
  // are his, pinned to high_beta_tab.B15_MIN / B20_MIN / TOP_PCT /
  // DOWN_CHIP_PCT by the contracts. His sentence about how much a name may
  // come back is NOT quoted: it carries a word this app never serves.
  // UNMEASURED: no study here says what a High-Beta stock does after a down
  // day (the pre-registered study is the one that may say).
  high_beta: {
    label: '\u{1F3A2} High Beta',
    blurb: 'Stocks whose 1-year beta against SPY puts them in a High-Beta category, with today\u2019s move \u2014 UNMEASURED, an order and not a forecast. Ajay 2026-10-14: "Can you build me a category or filter for High Beta stocks in Resilient and make a scan there were all down today especially a qqq series. Can you please make sure you do a full scan." then "Can you create a new tab for High Beta stocks" and "in the High Beta tab.I wanna able to sort my most volatile stocks". THE LIST is the full universe plus the Nasdaq-100, every stock rated by the app\u2019s own beta (sepa/beta.py, daily log returns against SPY before this session) and listed when it sits in at least one of three categories \u2014 \u03B2 \u2265 1.5, \u03B2 \u2265 2.0, or the top 20% of the rated stocks by \u03B2 \u2014 each name badged with every category it is in, and a QQQ badge on the Nasdaq-100 members. By default only the names RED today are listed; \u201Cinclude green names\u201D adds the up and flat ones after them. Today\u2019s move is against the official prior close: LIVE in market hours, today\u2019s regular session after 16:00 ET, the last closed session before the open and on weekends. THE TABLE above the charts lists every name; the charts are the top of the same order. THREE ORDERS: \u03B2 \u00D7 today\u2019s drop (the default), today\u2019s drop, and most volatile first by \u03C3 (the spread of its recent daily returns). THE BOXES: \u03B2 \u2265 1.5 \u00B7 \u03B2 \u2265 2.0 \u00B7 top 20% \u00B7 QQQ \u00B7 down 5%+ today. ETFs, delisted names and names without a year of history are left out and counted. UNMEASURED \u2014 no study in this app says what a High-Beta stock does in the sessions after a down day; the order is an order, not a forecast. Nothing here gates a scan, sizes a position or enters a lane; the \u{1F3A2} tape-burst push watches these names for bursts of prints. Not advice.',
  },
  // 🚩 Gajjala's (Ajay 2026-10-13). Every number on the BOARD is served — the
  // K1–K10 knobs and every count ride in the ℹ️ Rules and the served lines.
  // The four scanner numbers in this blurb are pinned to constants.py
  // (SCAN_MIN_PRICE / SCAN_MAX_PRICE / SCAN_MIN_VOLUME / SCAN_MIN_CHANGE_PCT)
  // by the contracts, so they cannot drift from the scan. Label = backend
  // chart_maps/gajjala/constants.TAB_LABEL (contract-pinned). UNMEASURED: no
  // study here says his setups win on this universe (WP6 is the study).
  // A+ entries LIVE since 2026-10-16 (Ajay: "you alert me when that happens" —
  // his call; the 2026-10-14 study read NULL); the 🎯 contracts block pins the
  // sentence and its window to daytrading/data.py + NO_TRADE_AFTER_OPEN_MIN.
  gajjala: {
    label: "Gajjala's",
    blurb: 'Goverdhan Gajjala\u2019s five 5-minute setups over HIS scanner on the whole US market, with \u2600\uFE0F Premarket, \u{1F319} Post-market and \u{1F4D3} his Playbook \u2014 UNMEASURED, his rules as he described them, not a forecast. Ajay 2026-10-13: "Name the Tab Gajjala\'s he has multiple strategies..around this. He is volume and price action based traded with short squeeze. He also has premarket and post market analysis." and "Implement his full stategy do not assume anything." THE LIST is his scanner, run on one whole-market snapshot every 5 minutes from 04:00 to 20:00 ET on trading days: common stock and ADRs priced $0.50\u2013$100 with 1M+ shares traded today and up 25%+ on the prior regular close. A name stays listed 2 sessions (Cheetah default, not his) after it last qualified. THE SUB-TABS are his five setups \u2014 \u{1F6A9} Bull Flag, \u{1F48B} EMA Kiss & Fly, \u2796 Horizontal Fade, \u{1F300} Intraday VCP, \u{1F3BE} Reversal Squeeze \u2014 each read on CLOSED 5-minute bars (the Fade on 15-minute first) with his 9 and 21 EMAs, plus the premarket movers, the after-hours movers and the Playbook: his own words with the video and timestamp they came from, what he avoids, and the exits he takes by hand (never computed here). EACH CARD shows the setup\u2019s state \u2014 A+ when every rule is met and the entry bar traded through the trigger and closed \u2014 the trigger, the stop and the risk, every criterion ticked or crossed with its number, and the float, the float rotation, halts, the $1 / $5 / $10 levels just above, and the \u23F3 first-15-minutes line (he does not trade the open). Numbers he never gave are Ajay\u2019s (K1\u2013K10, 2026-10-13). Every A+ entry rings your phone live since 2026-10-16 (your call \u2014 the 2026-10-14 study read no edge): once per name, setup and session, 09:45\u201316:00 and 16:00\u201320:00 ET, never pre-market or his first 15 minutes. The \u{1F9E0} Potential sub-tab rolls up every name still forming in one of the five setups (each setup sub-tab has its own \u{1F9E0} strip), with a \u{1F4C8} Track of what each did after it was first seen; a potential rings your phone live, once per name, setup and session, 04:00\u201320:00 ET, never his first 15 minutes \u2014 UNMEASURED, a potential, not an entry. UNMEASURED \u2014 nothing here trades or enters a lane. Not advice.',
  },
  // 🧪 Gajjala · Audited (Ajay 2026-11-01, gg-audited spec §3.8). The same board
  // and the same 5-minute reads as 🚩 Gajjala's, filtered by the audit overlay;
  // every alert recorded in shadow, never sent. Label = backend
  // chart_maps/gajjala/constants.GGA_TAB_LABEL (contract-pinned by the main
  // session). No rule number here — the gates and their numbers are SERVED on
  // the board's 🧪 strip. UNMEASURED.
  gajjala_audited: {
    label: '\u{1F9EA} Gajjala \u00B7 Audited',
    blurb: '\u{1F9EA} \u{1F6A9} Gajjala\u2019s A+ reads, filtered by the audit \u2014 the same pass, the same reads. Ajay 2026-11-01: "I would like you to create a new tab for Gajjals when you modifiy with audit of End of day.." "Gajjals-Audited" "So we can keep track of improvements on this tab". A filter on the A+ read by the 2026-10-30 pre-registered gates G1 \u00B7 G2 \u00B7 G4; G3 is lane-only \u2014 registered, not applied here. A held A+ is listed, never hidden. Every alert here is recorded in shadow, never sent. Its \u{1F3C1} Track record starts 2026-11-01. UNMEASURED \u2014 nothing here trades or enters a lane. Not advice.',
  },
  // 🚩 Gajjala's 1-min (Ajay 2026-10-27, BUILD_SPEC27 §3.8). The same board on
  // CLOSED 1-minute candles; its alerts were recorded, never sent, 2026-10-27 to
  // 10-28 and ring live since 2026-10-29 by his call (BUILD_SPEC29 D2 — the
  // contract says the mode word iff GAJJALA_1M_PUSH_MODE is "shadow"). Label =
  // backend chart_maps/gajjala/constants.GG1M_TAB_LABEL; the blurb's 1- / 5-minute
  // digits = variant.py GG1's frames. UNMEASURED.
  gajjala_1m: {
    label: "Gajjala's 1-min",
    blurb: '\u{1F6A9} Gajjala’s five setups — the same rules, over the same scanner list — read on CLOSED 1-minute candles (the Fade on 5-minute first). RETIRED 2026-11-18 by your call: "This is good info stop 1 min tab it was a good experiment" — its 1-minute pass no longer runs and nothing from it rings; this page keeps its \u{1F3C1} Track record (2026-10-27 to 2026-11-17). Its alerts rang your phone 2026-10-29 to 2026-11-17; what it recorded 2026-10-27 to 10-28 was never sent. Ajay 2026-10-27: "Can you create a new page, I would like you to do the same logic of Gajjalas but on 1 min candles please." GG trades these setups on 5-minute bars — this page was a Cheetah variant. UNMEASURED — nothing here trades or enters a lane. Not advice.',
  },
  // 🥇 Luk's (Ajay 2026-11-01, luk spec §3.13). Every word and number on the
  // BOARD is served by backend chart_maps/luk/tab.py; this blurb carries his ask
  // verbatim and no rule number. Label = backend chart_maps/luk/constants
  // .LUK_TAB_LABEL. Every A+ rings his phone since 2026-11-01 by his call ("Lets make it
  // live. also alerts too."); shadow = recorded, never sent. UNMEASURED.
  // 📅 Long Term (Ajay 2026-11-12, long-term spec §3.13). Every word and number
  // on the BOARD is served by backend long_term_list/payload.py; this blurb
  // carries his ask verbatim (the one with no digit) and no number. Owner only
  // by default (server-gated, spec §7 #11). UNMEASURED.
  long_term: {
    label: '\u{1F4C5} Long Term',
    blurb: '\u{1F4C5} Your saved long-term lists, re-read every week from the other tabs\u2019 own data: what dropped out of its stage or its sales tier, what started moving, and each list\u2019s new names this week. Ajay: "Yeah I wanna find out the ones that are actually great in fundamentals and growth and sales and no debt but not growing in price action yet.." Shown to the account owner only. UNMEASURED \u2014 none of these lists is a buy signal. Not advice.',
  },
  // 🎬 Replays (Ajay 2026-11-17, replays spec §3.3). Every word on the BOARD is served by backend
  // chart_maps/replays/store.py; this blurb carries his asks verbatim and no rule number. Label = backend
  // chart_maps/replays/constants.TAB_LABEL (contracts). Owner only. UNMEASURED. NO ENTERABLE_KIND entry (the
  // long_term / gajjala_watch precedent — that map is a cast; replays spec C4).
  replays: {
    label: '\u{1F3AC} Replays',
    blurb: '\u{1F3AC} The nightly replay videos of our \u{1F6A9} rings \u2014 A+ winners and losers, the biggest mover, the \u{1F3BE} Reversal Squeeze potentials \u2014 each from the 4 AM pre-market to 8 PM, served from the research folder on this machine. Ajay 2026-11-17: "Can you store the videos in to the app please" \u00B7 2026-11-16: "I only wanna see ones from 4 AM to 8 pm please". Shown to the account owner only. UNMEASURED \u2014 a replay is for your eyes, not a signal. Not advice.',
  },
  // 🧱 Order Flow (Ajay 2026-12-07, orderflow-tab spec §3.5). Every word and number on the BOARD is served by backend
  // orderflow/depth_rank.py through POST /orderflow/depth/rank; this blurb carries his ask verbatim and no rule number.
  // Label = depth_rank.RANK_TAB_LABEL (pinned by the depth guards). Owner only. 🔴 outside Gajjala. UNMEASURED. NO
  // ENTERABLE_KIND entry (the replays / long_term precedent — that map is a cast).
  order_flow: {
    label: '\u{1F9F1} Order Flow',
    blurb: 'Ajay 2026-12-07: "Research the best way others are using order flow and create a new tab for order flow for strategy to pick stock give me the top list of 5 based on most monstrous order book.. Looks for other traders who use this concept and how they use it and create the strategy" Owner only. \u{1F534} outside Gajjala. UNMEASURED. Not advice.',
  },
  // 👀 Gajjala's Watch (Ajay 2026-11-15, gajjala-watch spec §3.8). Every word and number on the BOARD is served by
  // backend chart_maps/gajjala_watch/payload.py; this blurb carries his ask verbatim and no rule number. Owner only. UNMEASURED.
  // 2026-12-26 (Ajay: "rename the combined feature's visible navigation and title to 'Watch List'"): label = backend
  // common_watch/constants.TITLE (contracts). The blurb is the OLD board's: CommonWatchGate draws it with that board only.
  // 📏 High ADR (Ajay 2026-12-07). Every number on the TABLE is served by backend chart_maps/high_adr_tab.py; the
  // floor is sepa.adr.ADR_LEADER_MIN. This blurb carries his asks verbatim and no rule number. MEASURED: no edge.
  high_adr: {
    label: '\u{1F4CF} High ADR',
    blurb: '\u{1F4CF} The names in the latest SEPA scan with the widest average daily range (ADR, 20 days \u2014 the same number as the SEPA drill), widest first, in one table. Ajay 2026-12-07: "Can you create me a tab with high ADR next to Gajjala and gajjala watch.." \u00B7 "Sort by highest ADR" \u00B7 "Ignore the board cards". MEASURED 2026-12-07: no edge \u2014 high-ADR names averaged about the same as the rest over the next month but hit \u221210% far more often (the note under the header has the numbers). Not advice.',
  },
  // 🪫 Oversold (Ajay 2026-12-09, oversold spec §3.4). Every rule, source and count on the TABLE is served by backend
  // chart_maps/oversold_tab.py; this blurb carries his asks verbatim and no rule number. Label = backend
  // oversold_tab.TAB_LABEL (contracts). Display only; no measured edge.
  oversold: {
    label: '\u{1FAAB} Oversold',
    blurb: '\u{1FAAB} Names that read oversold on a published RSI rule, in one table \u2014 display only. Ajay 2026-12-09: "can you create me an over sold tab based on RSI or some research bunch of people have been using that word even Pankaj I would like to know which ones are over sold look at Long term and Explosive and some good small caps you researched to be considered in for over sold tab" \u00B7 "Just display only and also add SOXL in to that list" \u00B7 "Whole scan universe". The two rules, their sources and every count are served with the table. Outside Gajjala\u2019s playbook; no measured edge.',
  },
  // 🇯🇵 BNF 25-day dip (Ajay 2026-12-09 / 2026-12-10, bnftab spec §3.C.2). Every rule, number and count on the TABLE
  // is served by backend chart_maps/bnf_dip_tab.py; this blurb carries his asks verbatim and no rule number. Label =
  // backend bnf_dip_tab.TAB_LABEL (contracts). 🔴 outside GG; display only; a LEAD, not proven.
  bnf_dip: {
    label: '\u{1F1EF}\u{1F1F5} BNF 25-day dip',
    blurb: '\u{1F1EF}\u{1F1F5} BNF\u2019s dip-under-the-average setup, in one table \u2014 a LEAD, not proven. Ajay 2026-12-09: "can you back test this strategey" \u00B7 2026-12-10: "Creat a new tab for BNF\'s strategy". Every rule and number is served. Outside Gajjala\u2019s playbook. Display only. Not advice.',
  },
  // 📈 Golden Cross (Ajay 2026-12-20, golden_cross spec §3.6). Every rule, number and count on the BOARD is served by
  // backend chart_maps/golden_cross_tab.py; this blurb carries his asks verbatim and no rule number. Label = backend
  // golden_cross_tab.TAB_LABEL (contracts). 🔴 outside GG; display only; nothing here alerts, sizes or enters.
  golden_cross: {
    label: '\u{1F4C8} Golden Cross',
    blurb: '\u{1F4C8} Fresh crosses of the 50-day average over the 200-day average, as charts \u2014 every rule, number and count is served with the board. Ajay 2026-12-20: "Also can you give me a new page for Golden cross. Where 50day MA crosses over 200 MA? I need this in chart maps left of Gajjala.. Even if the cross happened with in a week show me that.." \u00B7 "The cross has to be angled really well like atleast 50%" \u00B7 "In an uptrend" \u00B7 "Show all, I pick" \u00B7 "May be worth showing MAC D to be over the zero line? to find the right uptrends?". Outside Gajjala\u2019s playbook. Display only. Not advice.',
  },
  // 📑 Filings (Ajay 2026-12-16, filings spec §3.5). Every row, count and note on the TABLE is served by backend
  // filing_tracker/board.py; label = backend board.TAB_LABEL (contracts). 🔴 outside GG; a list, not a measured read.
  filings: {
    label: '\u{1F4D1} Filings',
    blurb: '\u{1F4D1} Every post of the StockTwits @FilingTracker channel since 2026-12-16 in one table \u2014 who bought or sold, how much, the price when the post went out, the price now and the high / low since, beside the \u{1F525} Hottest columns. It is a list of what the channel posted and where price went since \u2014 nothing here is measured. Ajay 2026-12-16: "track all the filings by this channels notification ... add them to a new tab and track their progress from today in that tab keep track of the price create a table". Outside Gajjala\u2019s playbook. Display only. Not advice.',
  },
  // 🔭 Analyst Targets (Ajay 2026-12-27, analyst-targets spec §3.7 / §3.8). Every rule, number, date and count on the TAB
  // is served by backend analyst_targets/tab.py; this blurb carries his asks verbatim and no rule number. Label =
  // backend analyst_targets/tab.py TAB_LABEL (contracts). 🔴 outside GG; research only; nothing here alerts, ranks or enters.
  analyst_targets: {
    label: '\u{1F52D} Analyst Targets',
    blurb: '\u{1F52D} Names whose price is far from the average analyst target, with the rating, the app\u2019s own sales check and the date of every input \u2014 research only, and nothing here is measured. A target is an opinion: the provider gives it no date, and many are old. Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a tab for me in chart maps like Gajjala" \u00B7 "MAKE SURE they have bonde sales check mark" \u00B7 "Add a bonde score as a column". Outside Gajjala\u2019s playbook. Display only. Not advice.',
  },
  // 🔬 Research Watch List (2026-12-28, research-watch spec §4). Every pin, count, rule and date on the TAB is served by backend
  // research_watch/tab.py; this blurb carries the ask as Dot wrote it for him, and no rule number. Label = backend
  // research_watch/tab.py TAB_LABEL (contracts). 🔴 outside GG; owner only; nothing here alerts, ranks or enters.
  research_watch: {
    label: '\u{1F52C} Research Watch List',
    blurb: '\u{1F52C} Names pinned for research, in groups, each with the reason, the day it was added and what the app already has on file. A pin stays until you archive it: no scan, filter or price removes one. Research only, and nothing here is measured. Dot, for you, 2026-12-28: "a separate BNF-style shared Watch List that he and Dot can both use" \u00B7 "Pins survive daily ranking or filter changes until explicitly archived" \u00B7 "a place he and Dot can reference, add to and revisit, not another transient shortlist". Apart from \u{1F440} Gajjala\u2019s Watch, your personal watchlist and your holdings. Shown to the account owner only. Outside Gajjala\u2019s playbook. Display only. Not advice.',
  },
  gajjala_watch: {
    label: '\u{1F440} Watch List',   // RENAMED 2026-12-26, was "👀 Gajjala's Watch"
    blurb: '\u{1F440} Your own tickers on 1-, 5- and 15-minute charts with a bold 9 and 21 EMA, every 9 / 21 cross marked. Ajay 2026-11-15: "I need dashboard to add tickers to Gajjalas watch dashboard. I wanna be able to remove and add remove tickers from the dashboard. When I add a ticker I need 1 min 3 min and 5 min charts... Not the SEPA and I need clear distinction or may be a brighter and thicker 21 EMA and 9 EMA, from the videos I notice that when ever 9 EMA crosses over 21 EMA on uptrend is where the bullish momentum started I need alerts on these from 1 min to I can be ready... I think the cross over is slow but once it picks up its very rapid.." Shown to the account owner only. UNMEASURED \u2014 a cross is information, not an entry. Not advice.',
  },
  // 🅰️ Gajjala's A+ (2026-12-13, ptag spec §3.3): his asks verbatim, no rule number (every number on the page is served).
  gajjala_aplus: {
    label: '\u{1F170}\uFE0F Past A+',   // RENAMED 2026-12-15 (Ajay "yes" to: rename it "🅰️ Past A+") — was "🅰️ Gajjala's A+"
    blurb: '\u{1F170}\uFE0F Every name with a \u{1F6A9} A+ alert in the \u{1F4C5} runners window, as his \u{1F6A9} cards, most active on the previous session first. Ajay 2026-12-13: "Can you add an A+ page in Gajjalas like SI.." \u00B7 "Next to Gajjala\'s watch gajjala A+ and need to sort it by activity again on previous day..". Then, asked "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor and also can you pull A+ from Luks also please" \u00B7 "Add Luks", \u{1F947} Luk\u2019s A+ names sit in their own fold under his, every row tagged \u{1F6A9} Gajjala or \u{1F947} Luk, with Luk\u2019s alerts still off. Then, \u201Cyes\u201D: the tab is named \u{1F170}\uFE0F Past A+ and \u{1F947} lists only Luk\u2019s last few sessions. A list only \u2014 no alert, no gate, no lane. Shown to the account owner only. UNMEASURED.',
  },
  // 🎓 Stock Fessor (2026-12-13, stockfessor spec §3.8): his asks verbatim, no rule number (every number on the page is
  // served by backend chart_maps/stockfessor/board.py). Label == backend stockfessor/rules.SF_TAB_LABEL (contracts).
  // Display + shadow only — nothing rings. UNMEASURED.
  stockfessor: {
    label: '\u{1F393} Stock Fessor',
    blurb: '\u{1F393} The Stockfessor\u2019s day-two setup on yesterday\u2019s runners, as cards. Ajay 2026-12-13: "https://www.youtube.com/watch?v=UuibHWRfdOw Can you build this guys setup please.. call it stock fessor he is very much like Gajjala but this what I am trying with my previous day A+ setups" \u00B7 "Ok for stock fessor do not go by Gajjala just list list any runners based on his starategy that kept 50% of the highs or something.." \u00B7 "Look at his setup as a standalone but tag the card with Stockfessor or something in A+ for me to distinguish". His setup on its own \u2014 not Gajjala\u2019s rules. Shadow only \u2014 nothing rings your phone. Shown to the account owner only. UNMEASURED. Not advice.',
  },
  luk: {
    label: '\u{1F947} Luk\'s',
    blurb: '\u{1F947} Martin Luk\u2019s published pullback / opening-range method, built from his own words in free sources. Ajay 2026-11-01: "look at other winners of US stocks champion ship and pic the next best one like Gajjala. Implement their strategy please if they have online resources." and "I need something like Gajjlala that is exposed". WHO HE IS: the 2025 US Investing Championship winner (stock division). He sells no product; every rule on this tab is his own words in free sources \u2014 his videos and his guest post \u2014 cited line by line on the \u{1F4D3} Playbook. THE SUB-TABS come in three groups: his three setups \u2014 \u21A9\uFE0F Pullback reversal, \u{1F514} Opening range, \u{1F4E6} Inside day \u2014 each card with its state, its trigger, its stop and its risk and every criterion ticked or crossed; his three scans \u2014 \u2600\uFE0F Premarket, \u{1F3C6} Leader, \u26A1 Potent \u2014 with the settings he showed; and \u{1F4D3} his Playbook with the \u{1F3C1} Track record. Every A+ here is recorded in shadow, never sent, since 2026-11-25 by your call ("Kill the alerts on 1 min time frame they are not reliable"); it rang your phone 2026-11-01 to 2026-11-24 ("Lets make it live. also alerts too."). Its \u{1F3C1} Track record starts 2026-11-01. UNMEASURED \u2014 nothing here trades or enters a lane. Not advice.',
  },
  // 🕯️ Doji Sweep (Ajay 2026-10-16). Every number on the BOARD is served; the
  // numbers in this blurb are pinned to doji_sweep_tab constants by the
  // contracts. AMENDMENTS6 B14: the blurb opens "a scanner, not an entry" and
  // never says "until the backtest lands" — the MEASURED / UNMEASURED line
  // lives in the board header only (the served study line under it). Label =
  // backend chart_maps/doji_sweep_tab.TAB_LABEL (contract-pinned).
  doji_sweep: {
    label: '\u{1F56F}\u{FE0F} Doji Sweep',
    blurb: '\u{1F56F}\uFE0F a doji on a test of the prior low, after a downtrend \u2014 the measured read is on the board; a scanner, not an entry. Ajay 2026-10-16: "create me a new tab for Doji candle after a sweep. For any stocks after a down trend. May be from all chart maps especially on the 60% 70% down stocks" and "Within 5% either side counts as a test". THE LIST is every stock in the Chart Maps universe whose last closed daily candle is a doji \u2014 a body under 5% of the day\u2019s range, the app\u2019s own doji (a switch shows bodies under 10%) \u2014 with its low within 5% either side of the lowest low of the 20 sessions before it, that low at least 4 sessions old (Connors & Raschke\u2019s Turtle Soup, 1995), while in a downtrend: 60% or more under the 52-week high, 60% or more under the all-time high, or closing below both the 50- and 200-day averages. A session\u2019s candle joins after 20:00 ET, when the app counts the day\u2019s bar closed. EACH CARD shows the doji\u2019s shape (dragonfly, gravestone, long-legged or plain) and body, how far its low sat from the prior low and whether it undercut it and closed back above, every downtrend read it meets with its distance, the 50- and 200-day, the volume against its 50-day average and the demand band. THE CHIPS narrow it \u2014 40 / 60 / 70% off the 52-week high, 60% off the all-time high, below the 50- and 200-day, undercut and reclaimed \u2014 and every ticked chip must pass. THE LINE ABOVE THE CARDS says whether the pre-registered backtest has run and what it read, with its placebo and both CIs. Their claims: Bulkowski counts a doji in a downtrend as a 52% reversal, and US-stock studies found candle patterns alone add nothing. Nothing here gates, pushes or trades. Not advice.',
  },
  resiliency: {
    label: '\u{1F6E1}\u{FE0F} Resiliency',
    blurb: 'Names that held up on the market-moving data days, and names whose last session\'s tape is bullish on real volume. Ajay 2026-09-30: "Can you build me a new tab- Resileincy. This is to help me with #1 - Stocks that are not going to by more than 0.5% during a T1 event like FOMC or any others like todays Inflation and GDP track T2s as well. #3 - Tape is positive and bullish EOD or Pre market. but volume has to be accounted for. We have all of this data already." THE DATA DAYS are the app\'s own macro calendar: T1 = the jobs report, CPI, Core PCE and the FOMC decision; T2 = retail sales, JOLTS, ADP, jobless claims, GDP and PPI, and a day with any T1 print counts as T1 only. Their dates are FRED\'s own release dates and the Fed\'s FOMC calendar; ISM and Fed-speaker remarks have no dated history here and are not counted. EACH CARD shows on how many of the last year\'s T1 days the name closed down no more than the served limit from the prior close, the same for the days SPY fell, its worst T1 day, the same for T2, its typical daily move and beta so a naturally quiet name reads as one, the last session\'s tape (change, where it closed in its range, volume against its 50-day average) and, before the open, its pre-market move (the pre-market volume check is OFF until its two volume sources are reconciled, so the \u{1F305} box passes none for now). EVERY SESSION each card shows \u{1F4C5} its move against the prior close \u2014 live in market hours, the regular-session close after it, and before the open, overnight and on weekends the last session\'s close, labelled with its date; on a T1 or T2 day it also says T1 or T2 and whether it is holding. Ajay 2026-10-07: "I want the highest growth stocks on top like Vistra for example" \u2014 so once the session has a print the board opens with today\'s biggest gainers first (before that, T1 hold rate). Each card also shows its latest quarter\'s sales and EPS growth against the same quarter a year earlier. THE BOXES narrow the board: a name passing ANY ticked box shows, with a badge for each; tick "must match all" to need every one. THE TOGGLE orders by today\'s move, T1 hold rate, T2 hold rate, T1 hold rate on the days SPY fell, or \u{1F680} sales + EPS growth (a tiny or negative year-ago base is never ranked). The line above the grid prints every number the boxes use. UNMEASURED until the study lands \u2014 holding on past data days is not proven to predict the next one. Nothing here gates a scan, pushes a phone, sizes a position or enters a lane. Not advice.',
  },
  ath: {
    label: '\u{1F3D4}\u{FE0F} ATH',
    blurb: 'Names at their all-time high, and names slipping back under a high they just set. Ajay 2026-09-29: "Can you give me a new tab - for all the stocks that are reaching all time highs? call it ATH. Once some of them are going below their ATH or 52 Week Highs.." THE TOGGLE switches between two groups: \u{1F3D4}\u{FE0F} At ATH \u2014 names trading through, at, or just under their all-time high, the ones through it today first, then the closest under \u2014 and \u2198\u{FE0F} Slipping \u2014 names that set an all-time or a fifty-two-week high recently and now trade under it by more than the same band, freshest high first. The line above the grid prints the band, the look-back and every count; the button lit is the group the server served. EACH CARD shows the high and the day it was set, the fifty-two-week high, the distance from each and whether the price is above the fifty-day average. HONEST HISTORY: all-time means the full listed history. A name whose price history starts after its listing, or that has no listing date on file, says "high since" its first bar and is never called all-time. Bars from an earlier listing under the same ticker are cut where a curated cut or a month-long gap in the ticker\u2019s own history proves them, and a history reaching back before the listing date is never called all-time either. Every other Chart Maps checkbox works here as on the other boards: themes first, the momentum burst, the liquidity floor and the chart ledger \u2014 support / demand, overhead / supply, key levels, AMD phases, Fibonacci, mean reversion, Keltner and the moving averages. UNMEASURED \u2014 no study in this app says a stock at its all-time high keeps rising or that one slipping under it comes back. Nothing here gates a scan, pushes a phone, sizes a position or enters a lane. Not advice.',
  },
  // 🏎️ Dual Momentum (Ajay 2026-09-29). The leaders and their rank are the
  // /dual-momentum page's engine; every number on the board is served, none
  // is typed here. UNMEASURED: no study pairs the rank with a demand band.
  dual_momentum: {
    label: '\u{1F3CE}\uFE0F Dual Momentum',
    blurb: 'The leaders the Dual Momentum page ranks, drawn as Chart Maps cards with the demand engine\'s zones on each. Ajay 2026-09-29: "Can you pull these in to chart maps and add the demand zones logic to these?" and "I want a toggle and also the check boxes we have like AMD and supple and demand zones computing and also key levels". THE NAMES AND THEIR ORDER come from the Dual Momentum page\'s own engine, unchanged: the same rank prints on every card beside the twelve-, six-, three- and one-month returns and the RS rank, and the line above the grid prints the page\'s regime word and SPY\'s twelve-month return (the page\'s hurdle) \u2014 the regime never hides a leader. EACH CARD carries the demand engine\'s read on the same board geometry every demand tab draws: the nearest demand band under the print, the first lid above it, the room to that lid, whether the band floor is intact, swept or broken, and the \u{1F3AF} gate read \u2014 the same read Back in Demand prints, never a copy of it. A leader with no demand band under the price says so; no band is invented. THE TOGGLE switches the order between \u{1F3CE}\uFE0F the dual-momentum rank and \u{1F4CD} nearest demand first (floor intact first, then closest to its band, the rank breaking ties); the button lit is the order the server applied. Every other Chart Maps checkbox works here as it does on the demand boards: \u26A1 momentum burst, themes first, and the chart ledger \u2014 support / demand, overhead / supply, \u{1F511} key levels, AMD phases, Fibonacci, mean reversion, Keltner and the moving averages. \u{1F3AF} Enterable only is ON here too, as on every demand board \u2014 most leaders sit well above their band, so untick it (or press show all) to see every leader. UNMEASURED \u2014 no study in this app says a dual-momentum leader near a demand band does better than one that is not. Nothing here gates a scan, pushes a phone, sizes a position or enters a lane. Not advice.',
  },
  // 🔑 Key Levels (Ajay 2026-09-28). Every number on the board is served;
  // nothing here is typed. UNMEASURED: a distance, not a ranking of setups.
  key_levels: {
    label: '\u{1F511} Key Levels',
    blurb: 'Every name in the full scan universe whose price sits above \u2014 or within the break buffer of \u2014 a prior-week low, prior-month low or 52-week low not yet broken, closest first: ranked by the % from the print down to the nearest of them. Ajay 2026-09-28: "Also create me tab for keylevel main. Sort them by stocks that are near lower keylevels". The lows are the same \u{1F511} levels every card draws: the regular-session lows of the prior complete week, the prior calendar month and the last year of sessions, each frozen at the close of its own period \u2014 only the break check is live. A card says when its low was only made in the last session, and when the last session traded down to it (tested or reversal). A name already through every low below it today is not listed; the line above the grid counts those, the names with no low below the price, the names whose daily bars are behind and the names with no print to check them against. Pre-market and after-hours prints count once they are fresh; outside the session the ranking uses the last close, and a card whose print is the last close or the day\'s close says so. UNMEASURED \u2014 no study here says a stock near a key low holds or reverses there; this is a distance, not a buy signal. Nothing here gates a scan, pushes a phone, sizes a position or enters a lane. Not advice.',
  },
  // 📰 News (Ajay 2026-09-24). The first sentence is the fold headline and
  // carries the house phrase "not a forecast"; no live number is typed here —
  // the gauge's daily and weekly reads show on the board itself.
  news: {
    label: '\u{1F4F0} News',
    blurb: 'The market word here is the Market Gauge\'s own state — Constructive reads bullish, Caution reads mixed, Risk-Off reads bearish — mapped once on the server and printed beside the gauge\'s own label and score, daily AND weekly because the two can disagree: a read of where the gauge stands, not a forecast. Ajay 2026-09-24: "build me a news tab in chartmaps to give me a bullish market or bearsish market … which sectors are bullish or which hot sectors are bearish. In a table." THE MACRO ROWS are the T1 market-movers and T2 trend-shapers of the gauge page\'s calendar — FRED\'s release dates plus the Federal Reserve\'s own calendar for FOMC decisions (dot-plot meetings and the press conference noted), FOMC minutes and the Fed Chair\'s remarks, each with its time of day in ET where the Fed publishes one and marked released once it is out — over the same 14 days, with the next market-mover called out and the next FOMC decision pinned when it is further out. THE SECTOR TABLE is every sector of the 🔥 Hottest board with its measured relative strength against RSP on the day, the week and the month — bullish is above the equal-weight benchmark, bearish is below it, a description of what ALREADY moved — plus the 🔥/🧊 heat word the demand tiles print, decided on the 5-session leg against the pooled industry-sector-theme scale, and the day\'s 📰 bull case AND bear case where one was written (both sides always, no score, read by a model, not measured). The day column says whether it is the live session or the last close. "Hot but lagging" is one click. SAID PLAINLY: sector heat was MEASURED 2026-09-09 on the 21-day definition over 50,191 demand-zone arrivals and predicted nothing (−0.57pp on win rate, 95% CI −1.87 to +0.71), and "a cold sector just sits there" measured INVERTED (hot minus cold at 5 sessions −2.55pp, 95% CI −4.48 to −0.65 — cold turned faster); the 5-session heat that decides the word here is UNMEASURED. Headlines are the last 36 hours through the app\'s one news routine. Nothing here gates a scan, pushes a phone, sizes a position or enters a lane. Not advice.',
  },
  gnt: {
    label: '\uD83D\uDCCC GnT',
    blurb: 'Tito Adhikary (@GnT_Trades) \u2014 what he is posting, with this app\u2019s own read beside it. Ajay 2026-09-12: "I wanna track his stocks for investing". HE WON THE 2025 US INVESTING CHAMPIONSHIP, $20k+ Enhanced Growth division, +2,115.1% \u2014 a CITED claim quoted from @USICOfficial on his own pinned post, not a number this app measured, and not a transferable track record: those divisions permit concentration and leverage this app\u2019s own risk rules forbid. THE BOARD SHOWS SENTENCES, NOT A TICKER LIST, and that is deliberate. He does not post a portfolio: his timeline mixes forward ideas ("$SPCX reclaiming 150 into the close. Definitely on watch next week") with past-tense recaps of CLOSED trades, several of them PUTS ("Great day on $QQQ puts, +$12K") and some from 2022 naming stocks that no longer exist. A bare cashtag list inverts him. So every row leads with his actual words and its age, and NO row claims a direction \u2014 one of his own posts reads "caught the upside on $FSLR and downside on $META $TSLA", one sentence carrying both, so the chips are WORDS FOUND IN THE POST rather than a reading of it. Index tickers are dropped from the roster because "$SPY $QQQ weak" is him describing the tape, not naming a stock. The overlay columns are ours: whether the name is even in the scan universe (his freshest idea, SPCX, is NOT \u2014 invisible to every board and alert here), the demand-band read, and the 100/100 growth screen. Fetched twice a day, 07:40 and 17:40 CT, weekends included because his weekend wrap is where the next week\u2019s watchlist shows up. His calls, NOT advice. Nothing here gates a scan, an alert or a lane. EXCEPT, by Ajay\u2019s 2026-10-27 call (\u201cCan you track this guy please? and his tickers\u201d / \u201cAdd them to Gajjals, they are pretty good\u201d), algo888 on StockTwits is tracked here too and the names he posts join \u{1F6A9} Gajjala\u2019s scan as candidates, tagged \u{1F4CC}; GG\u2019s rules still decide every read and every A+.',
  },
  ipo: {
    label: '\u{1F195} IPOs \u22642y',
    blurb: 'Every in-universe name that listed inside the last two years, newest first, with the \u201c\uD83D\uDDD3\uFE0F Coming up\u201d strip of expected listings pinned above it. Ajay 2026-09-19: "IPO of hot sector theme of stocks and then add them as a tab in Chart maps" and "Also potential future IPOs coming up if stocktwitz has" \u2014 StockTwits has no IPO feed, so Finnhub\u2019s calendar is the source. THE ONLY CITED THING ON THIS TAB IS THE RECENCY BOUND: TLSW Ch.11 p.260 (winners tend to be IPOs of the prior eight years), which this app already encodes as sepa/ipo_age\u2019s \u22642-year read \u2014 the tab imports that bound rather than retyping it. EVERY LISTING DATE IS CORROBORATED, because Finnhub\u2019s profile date is ~21.4% corrupt on this universe and the corruption has a shape: a RECYCLED ticker \u2014 retired by one company, re-issued to a new listing \u2014 carries the new date while the price frame still holds the old company\u2019s history, so a naive tile would print somebody else\u2019s session as this IPO\u2019s day one. Each date is checked against a priced deal for the same symbol in Finnhub\u2019s IPO calendar AND the price frame\u2019s first bar: calendar prices it and bars agree \u2192 confirmed; calendar prices it but bars pre-date the listing \u2192 shown as \u201c\u2733\uFE0E recycled ticker\u201d with EVERY price-derived figure blanked; calendar silent but bars agree \u2192 shown flagged \u201ccalendar: no record\u201d (hiding a real listing is the worse error); calendar silent AND bars pre-date the claim \u2192 dropped and counted. The two price stats say what they are \u2014 \u201cDay-1 open\u2192close\u201d and \u201cWeek-1 vs day-1 open\u201d \u2014 and neither is the pop off the OFFER price, which this app does not hold. FLAT, NOT GROUPED BY SECTOR: ten of the seventeen themes have no recent listing at all, so a grouped board would be mostly empty headings; the theme rides on the tile as a chip, and the sort / tier controls apply to nothing here and the served criteria says so. A calendar outage does not change what the board is \u2014 it still builds from ipo_age alone, every row reads uncorroborated, nothing is dropped, and the strip prints the reason. NOTHING HERE IS MEASURED OR CLAIMS AN EDGE. A list, not a signal: it gates nothing, orders nothing, alerts nothing and enters no lane. Not advice.',
  },
  potus: {
    label: '\u{1F3DB}\uFE0F POTUS',
    blurb: 'Two sections, and they are not the same kind of thing. Ajay 2026-09-20: "I would like it to be in individual tickers but also in to the potus page in chart maps" and "Anytime POTUS does new investments show me those". THE TOP HALF IS THE LIST \u2014 the curated political disclosures (44 rows, one source: backend/political/disclosures.json, the chip file is generated from it), drawn one Support tile per name in a FIXED EDITORIAL ORDER: \uD83C\uDDFA\uD83C\uDDF8 U.S. government equity stake, then \uD83D\uDEE0\uFE0F government contractor, then \uD83C\uDFDB\uFE0F POTUS family disclosed, then \uD83D\uDD0D inferred. A row is in the list because a filing or a named report put it there and nothing automatic ever adds one; the order is the curator\u2019s, not a ranking, and the \uD83D\uDD0D inferred rows carry their own notes saying what they are NOT (no government agreement on Green Land, Critical Metals or Uranium Energy). A stake chip prints only on a row with a NAMED agency and a STATED percentage \u2014 "the administration is weighing a stake" is not a stake. THE BOTTOM HALF IS \uD83D\uDD0E WATCH CANDIDATES, AND IT IS A REGEX OVER HEADLINE TITLES: seven keyword searches a day through the shared news routine (24-hour window, no closed-day gate \u2014 the government announces on weekends too), each title classified first-match-wins as equity stake \u2192 federal award \u2192 POTUS family, the ticker resolved from a cashtag or the company name, anything already on the list dropped. Every candidate row shows the pattern that matched, the agency, the size, the source and how the ticker was resolved, so you can throw it out in one look; a headline that names no ticker is still shown as \u201cunnamed \u2014 needs a ticker\u201d, because on his own watch queries only about 1 in 90 such headlines carries a cashtag at all. Candidates never edit the list \u2014 you say yes. THE PUSH SHIPS OFF: the \uD83C\uDFDB\uFE0F kind is registered everywhere a kind has to be and stays off until you flip it at /notifications; when you do, only a headline with BOTH a named agency AND a size is pushable, and a contract award never is, however large. Every tile carries its political chip, the growth / explosive / enterable chips and + Signals, off the same Support payload the Support tab draws, so the bands cannot differ between the two surfaces. NOTHING HERE IS MEASURED AND NOTHING IS SORTED BY RETURN. A heuristic that fills a list a human reads: it gates no alert, sizes no position and enters no lane. Not advice.',
  },
  growth: {
    label: '\uD83D\uDE80 Explosive Growth',
    blurb: 'Sales up 100%+ AND quarterly EPS up 100%+ year-over-year on the latest reported quarter \u2014 with the quarter BEFORE it also growing, which is the leg that separates a real ramp from an easy year-ago base. Ajay 2026-09-11: "I want real growing stocks like AXTI and SABR with genuine sales". THIS BOARD HAS NO MARKET-CAP FLOOR \u2014 your call ("remove the 700M rule for this page") \u2014 so it can show a name before it is big. Every other board in the app filters to $700M+, and so does the trading engine: a row the engine will REFUSE to buy (under $2 a share, or a known cap under $700M) says exactly that in its own warnings rather than looking buyable. \u26A0\uFE0F also flags a thin tape and a promo-tagged name. The \uD83E\uDDF2 demand column is the one gate that measured \u2014 the band floor never pierced (+8.6pp win rate over 31,861 events); an order block rides along as a DISPLAY flag only, because the ICT study measured +0.03R over 6,004 signals, i.e. nothing. Rebuilt Sundays after the weekly research refresh, so new Russell entrants join on their own. MEASURED 2026-09-21: the 100/100 screen\'s forward record is a lean, not a finding, and the board carries the numbers on its own MEASURED line. It is a discovery list, not a buy signal.',
  },
  hot_sectors: {
    label: '\uD83D\uDD25 Hottest',
    blurb: 'Every sector ranked, opening into its industries and then its names, with the sales block on each row \u2014 built to surface names you are NOT already tracking. Three legs: today, 5 days and 21 days, each against RSP (equal-weight), so a name is measured against the average stock rather than the mega-caps. ALL ELEVEN sectors are listed, not just the hot end, deliberately: a strong name often sits in a cold sector \u2014 ANDE, the name that prompted this board, is 2nd of Consumer Defensive\u2019s 76 over 21 days while the sector itself is 8th of 11, so a hot-sectors-only list could never find it. Sector and industry heat is the rotation grid\u2019s sampled median (the SAME number the Hot-sectors strip prints, reused so the two can never disagree); name rows are the FULL membership, which is what makes those names reachable. Industries too small for a ranked row still show inside their sector, flagged \u2014 a 6-name median is not a 25-name one. Names are ranked by the return legs, NOT by traction: traction measures acceleration, and it ranks ANDE 23rd of 76 while the 5-day ranks it 3rd. This is a DISCOVERY list off trailing returns \u2014 nothing here is backtested and none of it is a buy signal. Sales, EPS and margin come from the weekly research cache, so they can be up to a week behind a fresh print; a blank is printed as \u2014 and never as a zero. Since 2026-09-21 a \u2600\uFE0F Pre-market scan (4:00\u20139:30 ET) adds a Pre-mkt column \u2014 each name\u2019s own pre-market print against RSP\u2019s own (its print time shown), one snapshot for the board, group rows the median of the members that printed with the count shown \u2014 a read of the tape before the open, NOT measured and NOT a signal.',
  },
  hot_pullback: {
    label: '\uD83D\uDD25 Hot Pullback',
    blurb: 'A stock that has been HOT takes one hard flush into a demand band and turns the same day \u2014 the DYN 2026-09-08 shape: gapped from 24.28 to a 17.00 low that landed inside a 4-touch demand band, then closed 20.31, +19.5% off that low and 21% under the 21-day line. All four parts are required: hot before the drop (prior close at least 30% above its own 52-week low), the day\u2019s low at least 12% under the prior 10-day high AND the close at least 10% under the 21-day line, that low inside a TESTED demand band, and the close at least 8% off the low in the top 30% of the day\u2019s range. MEASURED over 2 years (65 events, 56 names, no lookahead): entering at the NEXT OPEN returned a median +2.40% by the next close and +2.85% by day two, 66% up, against a placebo of +0.05% / +0.19%. The demand band is what carries it \u2014 the identical reversal NOT in a band measured nothing (p=0.461). The edge is GONE by day five (p=0.450), so this is a one-to-three session trade, not a hold, and the worst three-day in the sample was \u221236%. A study board with a measured horizon, not a buy button. Not advice.',
  },
  signals: {
    label: '\u26A1 Signals',
    blurb: 'Your own tickers on 1-minute candles with BUY / SELL tags \u2014 opening-range breaks, liquidity sweeps and BOS/CHoCH structure composed into the five-step entry (stop at the trap wick, 2R target). Closed bars only; signals never repaint. Same board as the Signal Lab page.',
  },
  // 🌀 Turning Bullish, two tabs (Ajay 2026-09-13: "I need two tabs in chart
  // maps for me to look at where stocks are bullish in the recent 6 months
  // where they are turning bullish"). Both read the SAME modules the chart
  // overlays draw from, through supply_demand/turning_bullish.py, so a name on
  // the board and that name's chart can never disagree about its state.
  holdings: {
    label: '\u{1F4C1} My holdings',
    blurb: 'Every name on your Portfolio page, drawn the way the Support tab draws it: the tested demand and supply bands at the zoom you pick, the swings that MADE each band marked on the bars, the SMC order blocks, and — when you tick them — the AMD phases (A on the base, M on the raid bar, D on the markup, ✗ where the base failed), the Keltner channel with its squeeze dots, Fibonacci and mean reversion. Ajay 2026-09-14: "about the new portfolio stocks I want to run these against them." YOUR COST is the pink line on each chart; YOUR STOP appears in blue only when you have typed a stop on the Portfolio page — the app never invents one. Worst position first. The DASHED band on each chart is the demand BOARD\u2019s own band \u2014 the one Back in Demand, Deep Demand, the alert gate and the paper lanes use (swing 5 \u00b7 merge 4% \u00b7 252 bars); the solid bands are the Support tab\u2019s finer levels at this zoom. Both study reads MEASURED INVERTED on 2026-09-13 and again on 2026-09-14 on ~3,700 names (see the two \u{1F300} tabs): they describe the tape, they do not predict it, and nothing here gates, alerts or trades. Not advice.',
  },
  ema_frames: {
    label: '\u3030\ufe0f 9 EMA \u00b7 W/M',
    blurb: 'The 9-period EMA drawn on WEEKLY and MONTHLY bars \u2014 and nothing about a 9 EMA on those bar sizes has ever been measured on this universe, so it is a drawing and claims nothing. Ajay 2026-09-23: "Also a new tab for 9EMA lines on our charts for weekly charts and monthly charts please". ONE tab, one bar size at a time: Weekly opens by default, Monthly is one click, and the same name stays in the same place on screen instead of sitting a full grid apart in a second section. THE NAMES ARE YOUR \u26A1 SIGNALS WATCHLIST, not a new scan \u2014 the Signals tab reads those tickers on 1-minute candles, this reads the same tickers on weekly and monthly bars, and the only cost is one cached daily frame per name. A WEEKLY BAR IS MON\u2013FRI, labelled by that week\u2019s Friday (W-FRI, the anchor the weekly market gauge and the Venky filter already use); a MONTHLY bar is one calendar month, labelled by its last day. THE CURRENT WEEK AND THE CURRENT MONTH ARE STILL FORMING and are drawn that way \u2014 dimmed, shaded, and said out loud under the chart \u2014 built from the closed daily sessions so far, with no live pre-market or after-hours print folded in. The line is computed on the RESAMPLED closes: a 9-WEEK EMA, a 9-MONTH EMA, never a 9-day EMA relabelled. A name with fewer than 9 completed periods gets NO line and a sentence saying how many it has, and the first eight points of any frame are a gap rather than a seed drawn as an average. Nothing on this tab sorts, filters, hides, gates or alerts \u2014 it draws. Not advice.',
  },
  // LUK-MODIFIED (2026-12-31). One sentence on the page; the rules, the limits and the cut point sit in the tab's own
  // closed i fold (components/LukModifiedFolds.tsx).
  luk_modified: {
    label: 'LUK-MODIFIED',
    blurb: 'Research only: the 9 and 21 EMA merging, then turning, on completed daily bars.',
  },
  bonde: {
    label: '\ud83d\udcc8 Bonde',
    blurb: 'MEASURED 2026-09-13 AND THIS BOARD\u2019S OWN THESIS IS INVERTED \u2014 read this before the rules. SINCE 2026-09-20 THIS TAB IS A PICK LIST of his STATIC criteria (EPS \u22655\u00a2 and earnings \u2265100%, sales \u22655%, earnings acceleration, earnings surprise, float <25M, short interest \u22655 days to cover, no analyst coverage, fund holding, IPO \u226410y and cap <$10B, two quarters of revenue \u226539%, his three earnings-EP sectors) \u2014 every chip carries his sentence and its link; entries are yours (S&D, momentum). Nothing on the pick line is measured or a signal. The tab shipped on the idea that Bonde\u2019s SALES screen is the universe and the EPISODIC PIVOT is the entry, so the intersection is the selection. Two passes measured it \u2014 the second an independent audit with its own code, its own fetch and roughly twice the panel \u2014 and that intersection is the WORST cell either pass found. On 780 Episodic Pivots reconstructed from CLOSED bars (2024-09-13 \u2192 2026-09-11, the rule validated 62/63 against the stored setup docs, 0 of 780 using a quarter filed after its bar), the 376 that ALSO passed his sales gate ran a 21-day median \u22123.22% with a 39.8% win rate, against \u22120.11% and 49.6% for date-matched non-Pivot names \u2014 a lift of \u22123.11pp, 95% CI \u22125.28 to \u22121.16 symbol-clustered and \u22125.19 to \u22121.13 date-clustered. It holds under a $1M liquidity cut, under entry at the next open (worse, \u22124.76pp) and in all four point-in-time fundamentals variants. His sales gate ON ITS OWN separated nothing at any horizon (\u22120.40pp, CI \u22121.40 to +0.61): it passes 48.2% of Pivot events and 46.0% of matched non-Pivot draws, so it carries no information about the pivot. Expectancy on the setup\u2019s own bracket is \u22120.92% and the sales gate moves it by \u22120.06pp \u2014 and the 58% target-before-stop rate is bracket geometry, not a win rate (target 6.00% away, stop a median 13.71% away). THIS IS NOT A LICENCE TO SHORT: that cohort\u2019s 21-day MEAN is \u22122.18% with a CI including zero. The finding is \u201cthese bleed at the median and win less than half the time\u201d. THE TIERS DO NOT SEPARATE EITHER: over 45,425 symbol-bars in 24 monthly cross-sections the \u2265100% and \u226525% tiers beat the scored universe by a MEDIAN of +0.45pp and +0.37pp at 21 days, both CIs including zero, win rates level with the market; the average lift is the right tail and falls to +0.26pp once the top 5% of returns are dropped. So the board never sorts on the 0-100 sales score, and no tier number prints without its median, its win rate and its placebo. THE ONE FINDING THAT SURVIVED EVERY ATTACK is about the cohort his gate THROWS AWAY: among names clearing his 5% floor, the character clause (accelerating OR \u22652 consecutive growth quarters) measures BACKWARDS \u2014 the rejected names won 56.8% of the next 21 sessions against 51.2% for the ones the gate accepts (+5.64pp, CI +3.91 to +7.52), and clause by clause it is the CONSISTENCY half (\u22652 consecutive quarters costs 3.31pp of win rate, CI \u22124.68 to \u22121.83; accelerating is a null, not a negative). The gate is NOT edited \u2014 a rule change is Ajay\u2019s call \u2014 so the discarded cohort is shown beside it in the \ud83d\udd0e section, labelled as not on his screen. WHAT WAS STRUCK on re-measurement and is said nowhere: that Pivot+PASS also loses to Pivot+FAIL (\u22122.42pp, CI \u22124.88 to +0.30), that BOTH character clauses are inverted, and the first pass\u2019s \u201ccoverage is 46%\u201d limitation \u2014 that was its own no-retry fetcher losing half its requests. \u2728 NEW still marks names that ARRIVED on his screen, which was your ask; the ledger refuses to badge the first cohort it ever sees, and it never lights on a \ud83d\udd0e row. WHOSE NUMBERS ARE WHOSE: the 5% floor is Bonde\u2019s own (2007) and the 100% is the boundary of his 2010 \u201cSales 100% plus\u201d category; the 25% mid-tier and the character clause (accelerating OR \u22652 consecutive growth quarters) are THIS APP\u2019S, mis-attributed to him until 2026-09-20 (docs/sepa/sales_confidence_methodology.md lists the figures that are NOT his: 30% and MAGNA 53+; his own 2025 two-quarter revenue figure is shown as a pick leg); the Pivot\u2019s 8% gap on 5\u00d7 volume are THIS APP\u2019S owner settings, stricter than its PEG cousin because it has no earnings-calendar filter \u2014 he never published them. A ranking guard of this app\u2019s own: a percentage measured off a NEGATIVE or sub-$1M year-ago quarter is a sign flip or a ratio, not growth (DBRG reads +15,961% off MINUS $3.2M, QUBT +9,000% off $61,000), so those names still show with their dollars but never outrank a real base. LIMITS: delisting survivorship is unmeasured, the tier panel is 24 cross-sections inside ONE bull regime, 24.3% of quarterly rows carry no filing date and are assumed available at quarter-end + 90 days, 24.6% of pivots are unclassifiable and the dropout is structural (recent IPOs and de-SPACs), and all returns are gross of commissions, slippage and borrow. Scripts, re-runnable verbatim: backend/scripts/bonde_audit/. Nothing on this tab gates a scan, fires an alert, or buys in any lane. Not advice.',
  },
  keltner: {
    label: '\u{1F300} KC Coiled',
    blurb: 'RE-MEASURED 2026-09-14 ON 3,704 NAMES AND THE CLAIM IS STILL INVERTED \u2014 harder than on 2026-09-13; read this before the rules. Over 1,662,135 closed daily bars (two years to 2026-09-14) a coiled bar returned LESS than every other bar of the same names: 21-day median lift \u22120.55pp (95% CI \u22120.72 to \u22120.37), 10d \u22120.30pp (\u22120.40 to \u22120.20), 5d \u22120.22pp (\u22120.27 to \u22120.17); win rate 48.3% vs 50.7% at 5 days. And the one thing a coil is supposed to do it does LESS often: a coiled name closes above its upper Keltner band within 21 sessions 38.6% of the time (CI 37.8\u201339.6) against 55.4% (54.9\u201355.9) for a name in the SAME upper half of the channel with the SAME rising 20-EMA and no squeeze \u2014 the squeeze makes that break 16.2pp LESS likely. Against that one-clause control the squeeze itself now subtracts (21d \u22120.25pp, CI \u22120.47 to \u22120.06), so the compression is not neutral, it is a drag. THE ONE POSITIVE CELL OF 2026-09-13 \u2014 a coil of 21+ bars, +1.34pp on 2,660 names \u2014 did not survive the wider list: +0.23pp (CI \u22120.44 to +0.88) over 752 names, a null. The board still sorts LONGEST COIL FIRST, as an order, not a measured ranking. Script: backend/scripts/turning_bullish_keltner_study.py, re-runnable verbatim. WHAT THE BOARD IS: the Bollinger band inside a 1.5\u00d7 Keltner channel (the squeeze) or released on the last bar, price in the upper half of the 2\u00d7 channel, and the 20-day EMA midline higher than 20 bars ago \u2014 all three, or it grades \u201cupper half\u201d and is context. Fires on 5.5% of bars; on the 2026-09-14 nightly sweep this board carried 154 of the 2,686 names it draws from. The channel is drawn as a CURVE, not three flat lines: an EMA plus an ATR multiple moves every bar, and the flat draw claimed the band sat at its latest value across the whole window (your MU catch \u2014 the midline was 921.60 sixty bars back against 960.61 now). HOW IT DIFFERS FROM STRONG VCP: that board is the book\u2019s own cited contraction with a pivot and a stop; this is Carter\u2019s TTM compression test over Raschke\u2019s EMA+ATR channel \u2014 no cited source in your library, and now measured negative. A squeeze is COMPRESSION, NOT A DIRECTION. Nothing here pushes, gates a scan, or buys in any lane. Not advice.',
  },
  amd: {
    label: '\u{1F300} AMD Raided',
    blurb: 'RE-MEASURED 2026-09-14 WITH THE FAILED PHASE, ON 3,712 NAMES, AND THE CLAIM IS STILL INVERTED \u2014 smaller than on 2026-09-13, not gone. The old detector never ended a cycle on a close through the raided edge, so bars in an already-broken base kept counting as raids \u2014 237,802 of them, as many as the real fires \u2014 which is where most of the \u22128.9pp came from. On 1,592,057 evaluated bars the state fires on 15.1% of bars. Forward returns against every other bar of the same names: 5d \u22120.36% (95% CI \u22120.77 to \u22120.06), 10d \u22120.48% (\u22121.07 to \u22120.02), 21d \u22120.41% (\u22121.11 to +0.15). The one claim this read makes \u2014 a fresh raid precedes a close above the base top within 21 sessions \u2014 against a like-for-like bar sitting INSIDE its own live base at the same distance below the top: 51.9% vs 56.1%, \u22124.2pp (CI \u22126.9 to \u22121.9), negative in all seven distance buckets. This board\u2019s own cut (raid 0\u20133 sessions ago) is worse: 48.9% vs 54.4%, \u22125.6pp (CI \u22129.0 to \u22122.7). Against that same bar the forward returns are negative too (5d \u22120.34%, CI \u22120.63 to \u22120.09; 10d \u22120.42%, \u22120.81 to \u22120.07). Raid recency separates nothing on returns (0\u20133 vs 4\u201310: every CI spans zero), so the 3-session bound is a BOARD-SIZE cut, never an accuracy gain. Script: backend/scripts/turning_bullish_amd_study.py, staged, re-runnable verbatim. WHAT THE BOARD IS: a base of 8+ bars whose whole range fits inside 3\u00d7 its own median true range had its LOW traded through and the bar CLOSED BACK INSIDE it \u2014 the stops under the base are gone and the markup through the top has not happened. A close BEYOND the edge is a breakout and means the opposite thing, so the close is the whole test; a close back THROUGH the raided edge ends the cycle as FAILED (\u2717 on the bar), and a base that re-forms after a failure reads as basing, not as a months-old failure. It fires on 15.1% of all bars; on the 2026-09-14 nightly sweep this board carried 459 of the 2,686 names it draws from (17%), still a description of the tape rather than a selection. Longest base first, because a longer base is a level more people are watching \u2014 an ORDER, not a measured ranking. This app measured AMD\u2019s nearest relative, the ICT tab, at +0.03R over 6,004 signals against placebo; this one is worse than that null. Nothing here pushes, gates or buys. Not advice.',
  },
  vcp: {
    label: 'Strong VCP',
    blurb: 'Bases whose contractions have tightened — the volatility squeeze before a breakout. Green box is the base, dashed lines the pivot and the stop.',
  },
  zones: {
    label: 'Back in Demand',
    blurb: 'Names that left a demand zone and have pulled back into it. Green band is the zone, with the buy / stop / target written on. Order (2026-09-03): the approaching boards rank closest to the level first; money flow (CMF) breaks ties within a 0.5% distance bucket; Back in Demand keeps reward:risk first. \ud83e\uddf2 marks dealer gamma from last night\'s close (same read as the GEX Board): helps = dealers dampen dips at your entry, hurts = they amplify moves; \ud83d\udee1\ufe0f/\ud83e\uddf1 flags a put/call wall sitting ON the drawn band. No chip just means the name is outside the nightly ~200-name gamma snapshot. 🧭 SPY and QQQ are pinned above this board (2026-09-16) as a strip with a CHART each — every stored band drawn on it, at two resolutions you can flip between (Fine, the finer geometry; Board, the very set the demand engine and the tiles below are drawn with) — plus the full level ladder folded underneath. Computed overnight from closed daily bars, never filtered or ordered by the controls here, and context only: they gate nothing and claim nothing.',
  },
  earnings: {
    label: 'Earnings Flow',
    blurb: "Today only. Names that reported today and were BOUGHT — big volume, closing near the day's high — plus names reporting after today's close that institutions are already accumulating into. Amber badge means the print has not happened yet.",
  },
  // Not in CM_TABS since 2026-09-03 (the slot went to `ict`). Kept so an old
  // ?tab=supply bookmark still has copy to render if it ever reaches a page
  // that indexes TAB_META directly — parseTab sends it to `ict`.
  supply: {
    label: 'Into Supply',
    blurb: 'The inverse of Back in Demand: names that have rallied INTO a tested band of overhead supply, or are about to. Red band is the ceiling, green the next support beneath it. Not a short list — it is where an advance is most likely to stall, so check it before you buy and watch it if you hold. "Room up:down" under 1.00 means more air below than above. \ud83e\uddf2 marks dealer gamma from last night\'s close (same read as the GEX Board): helps = dealers dampen dips at your entry, hurts = they amplify moves; \ud83d\udee1\ufe0f/\ud83e\uddf1 flags a put/call wall sitting ON the drawn band. No chip just means the name is outside the nightly ~200-name gamma snapshot.',
  },
  // Ajay 2026-09-03 (late): "create a new chart maps tab for ICT Strategy,
  // replace supply tab with this new tab." The concepts are his own spec +
  // Jesse Rogers' video (ICT_SOURCE); everything numeric that the video does
  // not give is an OWNER setting the backend echoes in `params`, listed under
  // the board. Purely price action — no moving averages anywhere in it, and
  // nothing from the SEPA book (that is a different strategy's authority).
  ict: {
    label: 'ICT',
    blurb: 'Purely price action, two clocks. The daily chart sets the key levels — the last swing highs and lows (3-candle fractals) and the fair value gaps still open — and the 60-minute loop stays asleep until price actually taps one of them. Then it looks for the manipulation: a wick through a key low (or the accumulation range’s lows) that fails to close through it — no displacement. Confirmation is an energetic push the other way that leaves a new fair value gap AND closes past the last swing point (the market structure shift, MSS). Entry is the inverted FVG — an old bearish gap a candle closed firmly above — or the new gap itself; the stop sits under the manipulation wick and the target is the next daily swing point (external liquidity), mirrored for the bearish side. Tiles carry State → Grade → R:R so the ones with every step in place read first. The rules are Ajay’s spec plus Jesse Rogers’ walkthrough; every threshold the video does not give (how tight a consolidation, how many bars, the tap tolerance, the stop buffer) is an owner setting shown under the board, not a claim from the source. Not advice. Backtested 2026-09-04 (200 names, 6 months, walk-forward): no edge over its own placebo — median +0.03R vs 0.00R over 6,004 signals — so read it as a study board, not a trade list.',
  },
  topping: {
    label: 'S3 Topping · Shorts',
    blurb: 'The short-side slice of the SEPA scan: Stage 3 topping or Stage 4 decline (TLSW pp.73-76) with at least two independent distribution reads — more down days on above-average volume (p.76), CMF outflow, the largest drop since the Stage 2 advance (p.90), a close below the 50-day on heavy volume, climax runs, churning and high-volume reversals (TTLAC §9). Below the 200-day is Minervini\'s own Stage 4 short trigger (TTLAC §6). Ranked by how aggressive the selling reads; declining Bonde sales shown as confirmation only, because fundamentals lag at tops. Nothing here is backtested and shorting risk is unlimited — this is a study list, not an inverted buy button.',
  },
  // Ajay 2026-09-16, verbatim: "For the deep demand stocks I need the logic to
  // be, the stocks that crosses the first level of support and lying in second
  // or third level of support. Like CRDO dropped after the earning it crossed
  // multiple support level." And, with a screenshot of a tile: "there are two
  // level of support in this chart and the price is at the second level of
  // support." So the read walks the served bands instead of the fixed first
  // pair, and the tile DRAWS every level already crossed plus the one price is
  // standing in. Depth is NOT an edge: the 2026-09-16 band-structure study
  // measured no_signal on the adjacent claim and a BIGGER first support band
  // measured harmful — so this copy describes the geometry and never ranks on it.
  deep_demand: {
    label: 'Deep Demand',
    blurb: 'Penalized price, intact business. Names that crossed one or more demand bands and are arriving at the next level down — the 2nd, the 3rd or the 4th — kept only when Pradeep Bonde\'s sales tiers (his 5% YoY floor) say revenue is still growing, so a falling knife with a dying top line never shows. These fail the trend gate by design: the market has already punished them. Red bands are the levels already crossed, each labelled 1st / 2nd / 3rd, green is the level being entered; the tile names the count once more than one was crossed. Four is as deep as this window goes: the board is served the four bands nearest the price, so three crossed levels is the arithmetic ceiling, not a preference. The 2nd \u00b7 3rd \u00b7 4th chips filter the board to the arrival levels you want \u2014 all three on is the whole board, and turning every one off means all of them rather than nothing; each chip carries how many names that level would show right now. Depth is not a measured edge \u2014 the filter narrows, it never ranks: a 4th- or 3rd-level name is not placed above a closer 2nd-level one. 💰 marks money flowing back IN while price sits at the band — CMF-20 plus up/down volume-day counts (Minervini p.71-76) — and it decides ties. Order (2026-09-03, unchanged): names inside their arrival band first, then the nearest approaching names; within a distance bucket money flow (CMF) ranks — supersedes the 2026-08-26 CMF-first order; 🔻 means sellers are still in control, shown so you know why it ranks last. \ud83e\uddf2 marks dealer gamma from last night\'s close (same read as the GEX Board): helps = dealers dampen dips at your entry, hurts = they amplify moves; \ud83d\udee1\ufe0f/\ud83e\uddf1 flags a put/call wall sitting ON the drawn band. No chip just means the name is outside the nightly ~200-name gamma snapshot.',
  },
  quick_bounce: {
    label: '\u{1FA83} Quick Reversal',
    blurb: 'Names that historically turned at a demand band THE SAME DAY — the close lifted at least 3% (or one ATR) off the low on one of the first three touch days — or gapped up 2%+ the next morning (the KLAC 09-04 shape), measured over two years of daily bars with the bands recomputed monthly on prior bars only. A name makes the list with 3+ visits and a quick rate of 50%+, and shows only while it sits inside a proven demand band or within 5% above it with 5%+ room to the first proven lid, nearest to the band first. Each rate is printed next to the name\u2019s own any-day base rate, and the study\u2019s first-half \u2192 second-half persistence sits under the board, because the 2026-08-14 study found per-name same-day-reversal rankings did not carry over. A screen for where to stand with a limit order, not a forecast. Not advice.',
  },
  breaking: {
    label: '\u{1F680} Breaking',
    blurb: 'Breaking resistance, as cards (2026-09-06). Every name of the last zone-edge pass — $1B+ names within 1% under the ceiling of their LAST supply band (nothing overhead, or the band sits at the 52-week high) or through it today by up to 3% — drawn like the demand boards: red band is the ceiling being tested, the dashed line its top, a second band the next proven lid, and Room \u2265 5% hides names with a lid straight overhead (open sky passes). Broke-today names first, then new highs, then nearest to the ceiling; prints and distances are the pass\u2019s own and its stamp sits under this line. The pass runs every minute in session and is the same read your \u{1F680} pushes come from (pushes want 2+ touches). Until 2026-09-06 this was the text list on top of Deep Demand; Deep Demand is cards only now. A structure read, not advice.',
  },
  undervalue: {
    label: 'Under Value',
    blurb: 'Incredible sales, lagging price tag (2026-08-28). The whole universe screened for Bonde strong/explosive revenue (+25% / +100% YoY floors), kept only when price-to-sales divided by growth (PSG) is \u2264 0.15 — calibrated on LightPath at ~12x sales with +109% growth. Cheapest-for-growth ranks first, zones drawn per name so the entry is a level, not a feeling. Backlogs and contracts are not machine-readable: the screen finds the divergence, you check the story. Missing revenue or share data excludes a name, and so does sales growth measured off a year-ago quarter too small (or at or below zero) to carry a percentage — nothing here is estimated. The 🏷️ vs peers toggle ranks the whole scan by discount to its industry peers’ price-to-sales instead (UNMEASURED).',
  },
  session: {
    label: 'Session',
    blurb: 'After the open, for entries. Every name on Back in Demand and Deep Demand, re-read on intraday bars: market mood (bullish / bearish), where price sits against the opening range, unfilled fair-value gaps with the ones left by THIS session called out, and the complete Smart-Money sequence (liquidity sweep \u2192 BOS \u2192 order block \u2192 FVG) where one exists. The daily boards pick the names; this says whether the session is confirming the daily band that listed them \u2014 "at the daily band" plus a completed setup is the entry this tab exists to find. Mood, gaps and the SMC sequence are convention, not book methods, and the ranking is this app\'s own; the opening range says "forming" until its full window has printed. Not advice.',
  },
  overnight: {
    label: 'Overnight',
    blurb: 'Two sub-tabs: \u{1F319} Overnight session (the default) and Gappers. \u{1F319} Overnight session reads the overnight session (Blue Ocean, the evening before each trading day) from Alpaca\u2019s overnight feed: every name re-priced through the session against its last regular close, SPY, QQQ, IWM and DIA first, then top gainers, top losers or most dollars traded overnight; leveraged and inverse ETFs are tagged and one tap hides them; \u2b50 marks your watchlist. The board\u2019s own lines say the floors, how often it reads and how late the overnight trades are. UNMEASURED \u2014 what moved overnight, not what to buy. Gappers: the overnight movers board, in Chart Maps where the rest of the scan lives. Move = the headline change (chipped PM/AH/O\u2044N only when it IS the extended-hours move); O\u2044N drift = the actual extended-session change vs the last regular close; $ Vol avg = 50-day average liquidity for context; O\u2044N $ Vol = the dollars that actually traded in tonight\u2019s extended session (top names only \u2014 that is the real overnight volume). RelVol \u22651.5\u00d7 = elevated interest, <1\u00d7 = thin tape. Same data as the Day Trading page\u2019s scan. Not advice.',
  },
  // Ajay 2026-09-05: "also move catalyst tab in to Chart maps ... for
  // catalyst same deal make sure you sort stocks by bigger gaps in to supply
  // like EOSE stock and CLYM as an example they have bigger gap and room to
  // grow." Room and bounce come from the same configured zone engine as the
  // Demand board (owner settings) — nothing from the SEPA book here.
  catalysts: {
    label: '\u{1F5DE}️ Catalysts',
    blurb: 'Microcaps and sub-$20 names moving on a fresh catalyst or social chatter, scored on two axes — chatter (Stocktwits + Reddit) against evidence (SEC filings, news, insider trades) — so a real setup reads apart from a pump where the crowd is loud and the paperwork is silent. Moved here from its own page on 2026-09-05; /catalysts links land on this tab. Cards now lead with room to the first supply band overhead: open sky (nothing overhead in the 1-year frame) first, then the biggest gap — the EOSE / CLYM shape — and 🪃 flags a name reversing off a demand band or a broken-supply shelf within the last 5 sessions. Room and the reversal read are a configured price-structure read (owner settings, shared with the Demand board), not advice; a name whose zones are still being built says "room pending" and sorts last rather than disappearing.',
  },
  gabbar: {
    label: 'Gabbar Levels',
    blurb: 'Hand-curated buy zones from Gabbar\'s Price Levels (veerenj on TradingView) — expert judgment stored as numbers, not a computation. Names touching or within 3% of a band sort first, and 🛡️ marks one at its CONSERVATIVE band — the author\'s deeper discount level — which leads its group over an aggressive-band touch; each tile\'s Conserv. stat shows where that deeper entry sits. The Bonde sales read still runs: a covered name with declining revenue wears a 📉 chip and ranks last in its group — a hand-drawn level under a shrinking business is the knife, so it is flagged, not hidden. Check the snapshot date in the note — old levels describe an old chart.',
  },
  support: {
    label: 'Support Levels',
    blurb: 'Any ticker, on demand. The zoom changes the answer on purpose — a 1-month read finds the level this week\'s trade is standing on, a 1-year read finds the structural floor. Green bands are support below, red overhead; a ● marks a level price has actually tested recently.',
  },
  zero_dte: {
    label: '0DTE Options',
    blurb: 'Same-day expiry, calls and puts. "0.4x" means the underlying needs four tenths of today\'s expected move for the contract to double — the only figure comparable across names, since a 1% day is a crash in SPY and a Tuesday in TSLA. Read the badge first: PINNED means dealers suppress movement and you are fighting them, AMPLIFYING means they push it along. Theta on a 0DTE routinely exceeds the entire premium in a day. Every suggestion here is recorded and graded, because nothing about it has been backtested — there is no intraday option history to backtest against.',
  },
  patterns: {
    label: '\u{1F4D0} Chart Patterns',
    blurb: 'Named bullish reversal patterns on the daily frame \u2014 cup-with-handle, double bottom, triple bottom, inverse head-and-shoulders \u2014 with the confirmation line, the measure-rule target and the stop on every card. Moved here from its own page on 2026-09-09; /patterns links land on this tab. SAID PLAINLY: in your own ledger, across 669 resolved observations, not one of these beats a 50% placebo (cup-with-handle 45% over 434, double bottom 43% over 248, triple bottom 37% over 68, inverse head-and-shoulders 10% over 10), and flat_top is excluded outright because it fired on 120 of 120 random names. Each pattern links straight to \u{1F3C6} Past Winners filtered to itself \u2014 the charts from your ledger that actually reached target before stop \u2014 which is the honest way to use this board: to learn what a working base looked like, not as a signal. Phone pushes for these are gated on the name also being IN a demand zone or reversing off one. Not advice.',
  },
  winners: {
    label: '\u{1F3C6} Past Winners',
    blurb: 'Setups from your own ledger that reached their measure-rule target before their stop. The dotted line is the confirmation bar — study what the base looked like BEFORE it.',
  },
};

export type CmQuickBouncePersistence = {
  split_date?: string; names?: number; quartile?: number;
  top_q_first_half_pct?: number; top_q_second_half_pct?: number;
  bottom_q_second_half_pct?: number; gap_pts?: number; rank_corr?: number | null; note?: string;
};
export type CmQuickBounceStudy = {
  as_of?: string; universe?: number; studied?: number; events?: number; quick?: number;
  same_day?: number; gap_up?: number; quick_rate_pct?: number | null;
  first_day_rate_pct?: number | null; placebo_rate_pct?: number | null; edge_pts?: number | null;
  qualifying?: number; persistence?: CmQuickBouncePersistence | null;
  params?: Record<string, number> | null;
};

/** One-line read of the Quick Bounce study for the strip under the board.
 *  Pure so the wording is testable; '' when there is no study yet. */
export function quickBounceStudyText(s?: CmQuickBounceStudy | null): string {
  if (!s || s.events == null) return '';
  const pct = (v?: number | null) => (v == null ? '—' : `${Math.round(v)}%`);
  const parts = [
    `${s.studied ?? '—'} names · ${s.events} band visits`,
    `quick ${pct(s.quick_rate_pct)} vs ${pct(s.placebo_rate_pct)} on any day` +
      (s.edge_pts == null ? '' : ` (${s.edge_pts >= 0 ? '+' : ''}${Math.round(s.edge_pts)} pts)`),
    `first-day ${pct(s.first_day_rate_pct)}`,
    `${s.qualifying ?? 0} on the list`,
  ];
  return parts.join(' · ');
}

/** The persistence verdict in words: does a high quick rate carry over? */
export function quickBouncePersistenceText(p?: CmQuickBouncePersistence | null): string {
  if (!p || p.gap_pts == null || p.top_q_second_half_pct == null || p.bottom_q_second_half_pct == null) {
    return p?.note ? `Persistence: ${p.note}.` : '';
  }
  const carry = p.gap_pts >= 10 ? 'carries over' : p.gap_pts >= 5 ? 'carries over weakly' : 'does not carry over';
  const rho = p.rank_corr == null ? '' : `, rank corr ${p.rank_corr.toFixed(2)}`;
  return `Persistence: names ranked in the top quarter by their first-half quick rate ran ${Math.round(p.top_q_second_half_pct)}% in the second half vs ${Math.round(p.bottom_q_second_half_pct)}% for the bottom quarter (${p.gap_pts >= 0 ? '+' : ''}${Math.round(p.gap_pts)} pts${rho}) — the ranking ${carry}.`;
}

/** `s` marks an extended-hours bar ('pre' | 'ah') on the live frame so the
 *  chart can shade it; absent on regular-hours and daily bars. 🌙 2026-12-06 (spec overnight §3.4): 'night' = an
 *  overnight (20:00–04:00 ET) bar the 👀 Watch appends at serve time, display only. */
export type CmBar = { t: string; o: number; h: number; l: number; c: number; v: number; s?: string };
/** 🎾 One of GG's chart circles on the Reversal Squeeze card (2026-11-08, served by
 *  chart_maps/gajjala/squeeze_marks.py): the structure the detector already found, from_t → to_t
 *  (FULL bar stamps) × lo → hi. `label` is the short chart word, `note` GG's own words for the hover
 *  title only. Display only (lib/ggEllipses.ts draws the geometry). UNMEASURED. */
export type CmEllipse = {
  kind: string; from_t: string; to_t: string; lo: number; hi: number;
  label?: string; note?: string; tone?: 'structure' | 'entry' | string;
};
// `neutral` is a range that is neither a floor nor a lid — the 0DTE gamma
// walls, which bracket where dealer hedging is expected to contain the tape.
// Colouring it green or red would imply a direction it does not have.
export type CmBand = {
  kind: 'base' | 'demand' | 'supply' | 'neutral' | 'board_demand' | 'board_supply' | 'gg_entry'; lo: number; hi: number; label?: string;
  /** 🧪 entry zone sentence, printed as a card line; the chart shows `label` only. */
  note?: string;
  /** 🧱 The served 1% pad under a demand floor (2026-09-30,
   *  supply_demand/level_pad.pad_fields). `lo` stays the DRAWN edge; the pad
   *  is drawn as a lighter strip from `lo` down to `pad_lo` (lib/zonePad.ts).
   *  Absent on supply and on any unpadded band. Never computed here. */
  pad_lo?: number | null;
  pad_pct?: number | null;
  /** 📐 A CONTEXT band (👀 Watch daily zones, 2026-11-23): drawn where it falls, never a reason to move anything —
   *  barDomain never stretches to it, a zero-width one inside the domain is kept as one dashed line (clipBands), no
   *  off-chart edge marker, and its `<title>` / hover chip print the served `label` verbatim. Absent → as before. */
  ctx?: boolean;
  /** 📐 The band's right-axis word (served, e.g. "demand"); drawn as a quiet gutter label only on a drawn `ctx` band. */
  gutter?: string;
};
// The last four are the 2026-09-12 study overlays. They were missing from
// this union, so `toneColor` and `TONE_PRIORITY` had no case for them and
// every study line rendered grid-grey with a droppable label.
export type CmLineTone = 'buy' | 'stop' | 'target' | 'now' | 'neutral'
  | 'amd' | 'fib' | 'meanrev' | 'keltner'
  // 2026-09-14: the two lines the 📁 My holdings tab adds on a name he owns —
  // his cost, and the stop he typed on the Portfolio page. Their own tones
  // so the `trade` checkbox (BUY / STOP / TARGET of a plan) never hides them.
  | 'cost' | 'ownstop'
  // 2026-09-23, Ajay: "I need 9 EMA and 20 SMA on our charts and also 200 MA
  // on our charts as check boxes.." Each period is its OWN tone so each gets
  // its own checkbox — he asked for three boxes, not one "moving averages"
  // box. The 200 is SIMPLE by his answer: Minervini's trend template and the
  // SEPA gate both read the 200-day SMA, so the drawn line is the same number
  // as the gate that put the name on the board.
  | 'ema9' | 'sma20' | 'sma200'
  // 📈 Golden Cross (2026-12-20, Ajay: "Where 50day MA crosses over 200 MA?"): the 50-day SIMPLE average, its own tone
  // so its own checkbox; served on that tab's tiles only (chart_maps/golden_cross_tab).
  | 'sma50'
  // 🚩 Gajjala's tab (2026-10-13): his 21 EMA (GG S8 25:36 "this is the 9 EMA,
  // this is the 21 EMA"). It rides ONLY his 5-/15-minute tiles, served by
  // chart_maps/gajjala — never the global ledger, which carries Ajay's three
  // MAs and no 21 (lib/chartOverlays.ts).
  | 'ema21'
  // 🔑 Key levels (2026-09-25), Ajay: "With check box give it a brigh color in
  // the chart. I wanna know when key levels are broken for a stock." Two tones,
  // one family: `key` = a frozen prior-period RTH high/low, `key_broken` = the
  // price is through a member of that line now, or closed through it today
  // (supply_demand/key_levels.chart_lines). Tone-owned, never prefix-owned, so
  // the ICT tab's `key low X` (tone neutral) is not claimed by the checkbox.
  | 'key' | 'key_broken'
  // 📈📐 👀 Watch (2026-11-23, Ajay: "Add vwap and supply demand too"): the served VWAP curve, and the quiet gutter
  // words of the daily zones (ctx board bands). Display only.
  | 'vwap' | 'zone_demand' | 'zone_supply'
  // 🎯 POC tracker (2026-11-28, Ajay: "Create a new tab for POC and track it please.."): the prior session's point of
  // control and its value-area edges on the 🎯 sub's cards (chart_maps/gajjala/si_poc_tab). Own tones — `neutral` is the
  // grid grey and `vwap` belongs to another family's checkbox. Display only.
  | 'poc' | 'va'
  // 🚩👀 GG's own entry on every Watch card (2026-12-02, Ajay: "Like stem for example looks really good to enter but pull
  // back is what GG rules say.. Show me GG based entry atleast So I stay away"). Served by
  // chart_maps/gajjala_watch/gg_entry: `gg_enter` = the read IS an entry plan (GT.is_entry_plan, fresh, not under its
  // stop) — green; `gg_level` = a GG trigger that is only a level (a rule failed, not ready, triggered, stale) — grey.
  // The stop of each pair rides the existing `stop` tone. Display only.
  | 'gg_enter' | 'gg_level'
  // 📍 Pullback lines (2026-12-02, Ajay: "...add good potential entry lines on these watch lists.. Like after pull backs
  // like now line vs Better entries based on the AMD or ICT type of logic please"). Served by
  // chart_maps/gajjala_watch/pb_lines (`src` "pb", always `ctx`): a dashed FVG / AMD line under now. 🔴 Outside
  // Gajjala's playbook; display only; UNMEASURED.
  | 'alt_entry'
  // 🥇 Luk strategy charts (2026-12-23, Ajay: "for short he said it need to be blow 50 day ma ... with the correct moving
  // averages on the charts"): the 50 and 150 EXPONENTIAL averages his setups read, served by chart_maps/luk/charts on
  // the 🥇 cards only. Own tones so they never borrow `sma50` / `sma200` (simple averages). Display only.
  | 'ema50' | 'ema150';
/** `quiet` (2026-09-14): the backend flags BOS / swept / ORB lines it wants
 *  drawn but not fought over — the label yields to the plan labels under
 *  pressure (priority 0) while the line itself still draws. The flag was sent
 *  for weeks with no consumer; "BOS 211.50" carried a STOP tone at priority 3
 *  and could push the real support label off the gutter. */
export type CmLine = {
  price: number; label: string; tone: CmLineTone; quiet?: boolean;
  /** 🚩👀 GG entry lines (2026-12-02, chart_maps/gajjala_watch/gg_entry): a LATER drawn pick's line carries `ctx: true`
   *  and never moves the price scale (barDomain) — drawn only where it already falls, like a `ctx` band. Absent on every
   *  other line, so every line served before keeps moving the scale exactly as it did. */
  ctx?: boolean;
  /** Set by curveLabels from a curve's `keepLabel`: this label is stacked, never dropped. Never served. */
  keep?: true;
  /** 🚩👀 Served provenance of a GG entry line (2026-12-02): `src` "gg", the setup key, `kind` "trigger" | "stop".
   *  Display only — never read for drawing. */
  src?: string | null;
  setup?: string | null;
  kind?: string | null;
  /** The ONE served print of `price` (2026-10-21, Ajay on a NUAI 🚩 card: "The
   *  entry getting changed.." — the chart said TRIGGER 3.61, the PLAN row
   *  Entry 3.60 from its own toFixed of 3.605). chart_maps/gajjala/tab._tile_lines
   *  serves it on the broker grid; the PLAN row prints it verbatim and strips
   *  it off the label to name the row. Absent on every other board (an older
   *  API too) → the row prints pxText(price) as before. */
  text?: string | null;
  /** 🧱 A 🔑 support LOW's served pad edge (2026-09-30,
   *  supply_demand/key_levels.chart_lines): the level breaks only past this.
   *  null / absent on highs and on any unpadded line. Never computed here. */
  pad_price?: number | null;
};
export type CmTapeSession = 'premarket' | 'rth' | 'afterhours' | 'closed';
export type CmMarker = {
  date: string; label?: string; kind?: string; price?: number;
  /** 2027-01-01 opt-in (LUK-MODIFIED's "All marks"): a `ma_cross` line drawn thin and pale, with no word. Absent = as before. */
  faint?: true;
};
export type CmStat = { k: string; v: string };
export type CmBadge = {
  text: string; tone: 'good' | 'warn' | 'muted';
  /** 🏎️ Dual Momentum (2026-09-29): the filter box this served badge says the
   *  leader passed ('amd' | 'zone' | 'level'). Display only. */
  dm_filter?: string;
  /** 🛡️ Resiliency (2026-09-30): the filter box this served badge says the
   *  name passed ('t1' | 't2' | 'eod' | 'pre'). Display only. */
  res_filter?: string;
  /** Overlay family this badge belongs to, when it belongs to one. Present on
   *  the study verdicts (`keltner`, `amd`) so `filterTile` can drop the
   *  SENTENCE along with that family's bands and lines — one checkbox governs
   *  the drawing and the words together. A badge with no group is a board
   *  badge (Setup ready, Vol drying) and is never filtered. */
  group?: string;
};

/** A per-bar overlay: one value per tile bar, `null` where there is none.
 *
 *  Ajay 2026-09-13 (MU): "I was hoping to see the KC bands like this but it
 *  should flat horizontal." A `CmLine` is ONE price and renders as a
 *  horizontal level, which is right for a pivot, a stop or a band edge and
 *  wrong for a Keltner channel — an EMA plus an ATR multiple moves every bar.
 *  `values` is aligned 1:1 with `tile.bars`; a null is a GAP in the drawn
 *  path, never a point joined through. */
export type CmCurve = {
  tone: CmLineTone; label: string; values: (number | null)[];
  /** The number to print for a served EMA line (chart_maps/ema_overlay, 2026-12-28), read through lib/ema.emaLastNumber;
   *  `values` are for drawing. Absent = the newest value is printed, as before. */
  last?: number | null;
  /** Opt-in looks (Antonacci charts, 2026-12-25: a shaded Keltner band, a dashed Donchian upper, a stepped ratcheting
   *  stop). Absent = the curve draws exactly as before (pinned byte for byte by
   *  PatternChart.curveStyle_2026_12_25.snapshot.test.tsx).
   *  - `fillTo`: a second series aligned 1:1 with `values`; the area between the two is shaded in the curve's tone on
   *    every run of bars where BOTH are numbers (a null in either is a gap, never shaded through). Draws, decides nothing.
   *  - `dash`: an SVG stroke-dasharray for this curve's line.
   *  - `step`: each bar's value is held flat across its own slot, with a vertical riser at the slot edge (a level that
   *    changes once a bar, never a slope between bars). A one-bar run still draws its flat segment. */
  fillTo?: (number | null)[];
  dash?: string;
  step?: boolean;
  /** 'last' (EMA 9 / 21 / 50 overlay, 2026-12-28): only the curve's LAST value may stretch the price scale, and a value
   *  outside the drawn range is a gap. On a gap day the early 50 sits at yesterday's price and would squash the candles.
   *  Absent = every value stretches, as before. */
  fit?: 'last';
  /** The line draws, the right-edge label does not (index strip, 2026-12-28: the numbers are on its chips). Absent = the
   *  label prints, as before. */
  noLabel?: true;
  /** 2027-01-01 opt-in (LUK-MODIFIED): the right-edge label is never dropped when lines lie close together; it is stacked at the
   *  layout's own gap with a pointer back to its level. Absent = the label may yield, as before. */
  keepLabel?: true;
};

/** 🔑 One key-level MEMBER as supply_demand/key_levels.tile_block serves it
 *  (2026-09-25). A prior-period regular-session high or low, frozen at its
 *  period's close; only `state` is live. Every member is here, drawn or not —
 *  `drawn` says whether a line carries it. UNMEASURED: display only. */
export type CmKeyLevel = {
  id: string;
  label: string;                 // "PWL", "52wH", "pre-mkt H", …
  name: string;                  // "prior-week low", …
  price: number;
  period: 'pre' | 'day' | 'week' | 'month' | 'year';
  kind: 'high' | 'low';
  as_of: string | null;
  set_on: string | null;         // the bar that set it (every period since 2026-09-28; the cards still show it on 52w only)
  side: 'support' | 'resistance' | null;
  direction: 'up' | 'down' | null;
  /** null outside the state window (evenings, weekends) or on a stale block. */
  state: 'broken' | 'reversal' | 'pierced' | 'tested' | 'intact' | 'unknown'
    | 'closed_beyond' | null;
  gap: boolean;
  closed_beyond: boolean | null;
  ah_through: boolean;
  beyond_pct?: number | null;
  first_through: string | null;
  reversal_at: string | null;
  last_close_cross: { date: string; direction: 'up' | 'down' } | null;
  dist_pct: number | null;
  drawn: boolean;
};

/** 🔑 The tile's key-level block (`tile.key_levels`, 2026-09-25). `chip` is
 *  non-null only while the price is through a level NOW, or from the
 *  close-confirm minute when it CLOSED through one; `fold` is the one ▸ more
 *  line listing every member. Both are SERVED strings — the card prints them,
 *  never composes them. `filterTile` nulls the block with the 🔑 box. */
export type CmKeyLevels = {
  session: string;
  frame: string;
  phase: 'pre' | 'rth' | 'close' | null;
  measured: boolean;
  verified: boolean;
  levels: CmKeyLevel[];
  drawn: { price: number; label: string; ids: string[]; tone: CmLineTone }[];
  chip: { text: string; tone: 'warn' | 'good' | 'muted' } | null;
  fold: string | null;
  rule: string;
  stale_note: string | null;
};

/** 🔑 Key Levels tab (2026-09-28): the closed session's read of the last
 *  closed bar against the ranked low (chart_maps/key_levels_tab via
 *  key_levels.last_bar_read) — carried past the 20:00 roll so a name that
 *  traded under its low yesterday and closed on it does not read as untouched. */
export type CmKeyLevelLastBar = {
  date: string;
  state: 'reversal' | 'tested';
  low_through_pct: number | null;
};

/** 🔑 Key Levels tab (2026-09-28): the nearest LOWER key level the print is
 *  not through, per tile (`tile.key_level_near`). Every field is SERVED; the
 *  card prints `text` (== `tile.badges[0].text`) and composes nothing.
 *  `distance_pct` = (print − level)/print ×100, 2 dp; below zero = inside the
 *  break buffer, not through. UNMEASURED: a distance, not a signal. */
export type CmKeyLevelNear = {
  label: string;                 // "PWL" | "PML" | "52wL"
  name: string;                  // "prior-week low", …
  period: 'day' | 'week' | 'month' | 'year';
  price: number;
  distance_pct: number;
  /** null outside 04:00–20:00 ET of a market day. */
  state: 'intact' | 'tested' | 'pierced' | 'reversal' | 'unknown' | null;
  as_of: string | null;
  set_on: string | null;
  /** The low was made on the last closed bar (flagged, not dropped). */
  set_last_session: boolean;
  last_bar: CmKeyLevelLastBar | null;
  print: number;
  print_basis: 'live' | 'day_close' | 'last_close';
  print_session: 'premarket' | 'rth' | 'afterhours' | null;
  /** Lower lows already through (context only). [] when none. */
  through: { label: string; price: number; state: string | null }[];
  text: string;
};

/** 🔑 Key Levels tab (2026-09-28): the board-level block. `header` and `note`
 *  are SERVED sentences — KeyLevelsBoardNote prints them verbatim. `counts` is
 *  null while the memo warms. Invariant (server): scanned == ranked + broken +
 *  no_level + stale + no_print. */
export type CmKeyLevelsBoard = {
  state: 'ready' | 'warming';
  session: string;
  phase: 'pre' | 'rth' | 'close' | null;
  periods: string[];
  counts: {
    scanned: number; ranked: number; broken: number; no_level: number;
    stale: number; no_print: number; set_last_session: number;
    no_turnover: number; dropped_thin: number; shown: number;
  } | null;
  header: string;
  note: string;
  built_at: string | null;
  measured: boolean;
};

/** 🏎️ Dual Momentum tab (2026-09-29): the engine's own regime block, verbatim
 *  (sepa/dual_momentum.compute → `regime`). `label` is the engine's sentence;
 *  `spy_return_12m` is null when SPY's frame is short. */
export type CmDualMomentumRegime = {
  label?: string | null;
  risk_on?: boolean | null;
  spy_return_12m?: number | null;
};

/** 🏎️ Dual Momentum tab (2026-09-29): the board-level block
 *  (chart_maps/dual_momentum_tab.ready_block / warming_block / no_scan_block /
 *  error_block — a failed build is served as 'error', never as 'warming').
 *  `regime_line`, `header` and `note` are SERVED sentences —
 *  DualMomentumBoardNote prints them verbatim. `counts` is null while the memo
 *  warms. Invariant (server): held + swept + broken + floor_unknown ==
 *  with_band. UNMEASURED. */
export type CmDualMomentumBoard = {
  state: 'ready' | 'warming' | 'no_scan' | 'error';
  regime?: CmDualMomentumRegime | null;
  regime_line?: string | null;
  gate_lookback_days?: number | null;
  pool?: number | null;
  eligible?: number | null;
  universe?: number | null;
  counts: {
    pool: number; with_band: number; no_band: number; no_doc: number; no_print: number;
    held: number; swept: number; broken: number; floor_unknown: number;
    dropped_thin: number; shown: number;
  } | null;
  sort?: string | null;
  header: string;
  note: string;
  built_at?: string | null;
  scan_generated_at?: string | null;
  page_route?: string | null;
  measured: boolean;
  /** 🌀 / 📍 / 🔑 filter boxes (2026-09-29) — ready state only; null otherwise. */
  filters?: CmDmFilters | null;
  /** 💰 market-cap order (2026-09-29) — served only while a cap order is on:
   *  which way, and how many of the ordered leaders had no cached cap (they
   *  sit last). `line` is printed verbatim. Null otherwise. */
  cap_sort?: CmDmCapSort | null;
  /** ⏭️ Next in line (2026-12-19, spec dmnext §3.5): ranks just below the pool on the same ranking — ready state
   *  only, null otherwise. Checked by parseDmNext and printed verbatim by DualMomentumNextInLine. */
  next_in_line?: CmDmNextInLine | null;
  /** 📝 Surge and breakout notes (2026-12-20, spec dm_surge §3.4): how to read the chart notes — ready state only,
   *  null otherwise. Checked by parseDmSurgeBoard and printed verbatim by DmSurgeBoardNote. UNMEASURED. */
  surge_notes?: DmSurgeBoardNote | null;
};

/** 💰 The served market-cap order block (chart_maps/dual_momentum_tab.cap_block). */
export type CmDmCapSort = {
  sort: string;
  largest_first: boolean;
  ordered: number;
  with_cap: number;
  no_cap: number;
  line: string;
};

/** 🏔️ ATH tab (2026-09-29): the board-level block (chart_maps/ath_tab
 *  .ready_block / warming_block). `header` and `note` are SERVED sentences —
 *  AthBoardNote prints them verbatim. `counts` is null while the memo warms.
 *  Invariant (server): scanned == at_ath + slipping + at_52w_only + rest +
 *  stale + no_print + no_bars. `band_pct` / `lookback_sessions` are served so
 *  no number is typed here. UNMEASURED. */
export type CmAthBoard = {
  state: 'ready' | 'warming';
  session: string;
  phase: 'pre' | 'rth' | 'close' | null;
  group: 'at_ath' | 'slipping';
  counts: {
    scanned: number; at_ath: number; at_ath_proven: number; through_today: number;
    slipping: number; slip_from_ath: number; slip_from_52w: number; slip_above_sma50: number;
    at_52w_only: number; rest: number; stale: number; no_print: number; no_bars: number;
    history_pending: number; history_short: number; split_refetch: number;
    no_turnover?: number; dropped_thin?: number; shown?: number;
  } | null;
  header: string;
  note: string;
  built_at: string | null;
  measured: boolean;
  band_pct: number;
  lookback_sessions: number;
  history: { read: number | null; pending: number | null; filling: boolean } | null;
};

/** 🏔️ The per-tile ATH read (chart_maps/ath_tab.classify). `text` ==
 *  `badges[0].text`. `proven` false = the history does not reach the listing:
 *  the label says "High since …" and never "ATH". Display only. */
export type CmAthRead = {
  group: 'at_ath' | 'slipping' | string;
  proven: boolean;
  status: string;
  label: string;
  since: string;
  listed: string | null;
  high: number;
  high_date: string;
  high_date_is_month: boolean;
  high_today: boolean;
  pct_from_high: number | null;
  through_prior_pct: number | null;
  w52: { price: number; date: string | null; today: boolean } | null;
  pct_from_52w: number | null;
  sma50: number | null;
  above_sma50: boolean | null;
  px: number;
  basis: string | null;
  tape: string | null;
  slip: { from: string; price: number; date: string; sessions_ago: number | null;
          pct: number | null } | null;
  text: string;
};

/** 🛡️ Resiliency tab (2026-09-30): the board-level block
 *  (chart_maps/resiliency_tab ready / warming / error blocks, spec §3.8).
 *  `header`, `today_line`, `events_line`, `rules.lines`, every box note, the
 *  `study` texts and `note` are SERVED sentences — ResiliencyBoardNote prints
 *  them verbatim and composes none. `counts` is null while the memo warms.
 *  UNMEASURED until the study lands. */
export type CmResiliencyBoard = {
  state: 'ready' | 'warming' | 'error';
  session: string;
  phase: 'pre' | 'rth' | 'close' | null;
  market_closed: string | null;
  sort: string;
  header: string;
  today_line: string | null;
  /** 📅 The served market-context line (2026-10-07): SPY, RSP, the median name,
   *  n up of n read. Printed verbatim; null while warming. */
  market_line?: string | null;
  events_line: string | null;
  rules: {
    hold_max_drop_pct: number; hold_rate_min_pct: number; window_days: number; t2_excludes_t1: boolean;
    pre_rvol_min: number; pre_min_sessions: number; vol_avg_bars: number; benchmark: string;
    /** 🚀 the year-ago floors (2026-10-07): qoq.MIN_EPS_BASE / bonde.MIN_MATERIAL_BASE_REV. */
    eps_min_base?: number; rev_min_base?: number;
    /** 2026-10-07 b: HIS CALL defaults — a latest filing this many quarters
     *  behind the one now due never ranks; the sales leg must agree with its
     *  own series (his rule #7). */
    stale_filing_quarters?: number; sales_agree_required?: boolean;
    lines: string[];
  } | null;
  events: {
    available: boolean; window_days: number; first: string | null; last: string | null;
    t1_sessions: number; t1_spy_down: number; t2_sessions: number; t2_spy_down: number;
    t1_by_kind: Record<string, number>; t2_by_kind: Record<string, number>;
    /** T2 prints that sat on a T1 day (counted as T1 only) — the header names
     *  a kind whose every print landed there (2026-09-30). */
    t2_on_t1_by_kind?: Record<string, { n: number; t1_labels: string[] }>;
    sources: string[]; unsourced: string[];
    errors: Array<{ release_id: number | null; reason: string }>;
  } | null;
  today: {
    event_day: boolean; session: string;
    t1?: string[]; t2?: string[]; tier?: 1 | 2 | null;
    /** 2026-10-07: the 📅 clock (drop10_tab.mode_for) — live / after_close /
     *  closed — and the session the read is about. */
    mode?: 'live' | 'after_close' | 'closed' | null; day?: string | null;
    data_pre?: boolean; half_day?: boolean;
    spy_move_pct?: number | null; spy_as_of_et?: string | null;
    spy_tape?: 'premarket' | 'rth' | 'afterhours' | null;
    spy_basis?: 'live' | 'day_bar' | 'day_close' | 'last_session' | null;
    rsp_move_pct?: number | null; median_move_pct?: number | null;
    read?: number; holding?: number; down?: number; no_print?: number; stale?: number; up?: number;
    next_t1?: { date: string; label: string } | null;
  } | null;
  counts: {
    scanned: number; no_bars: number; stale: number;
    rated_t1: number; partial_t1: number; t1_pass: number;
    rated_t2: number; partial_t2: number; t2_pass: number;
    eod_read: number; eod_pass: number; pre_read: number; pre_pass: number;
    no_turnover: number; dropped_thin: number; shown: number;
    today_read?: number; today_up?: number; today_stale?: number;
    growth_ranked?: number; growth_eps_ranked?: number;
  } | null;
  /** The Dual Momentum filters shape exactly (dual_momentum_tab.filters_block),
   *  keys = resiliency_tab.FILTER_KEYS. */
  filters: CmResFilters | null;
  study: {
    status: 'pending' | 'measured' | string;
    run_date: string | null;
    t1?: CmResStudyLine; t2?: CmResStudyLine; eod?: CmResStudyLine; pre?: CmResStudyLine;
  } | null;
  note: string;
  measured: boolean;
  /** 🚀 coverage (2026-10-07 b): the served line + fold, printed verbatim and
   *  ONLY on the 🚀 order (null on every other sort and while warming);
   *  `growth_coverage` = the served counts behind them (the FE does no maths). */
  growth_line?: string | null;
  growth_gaps?: { summary: string; lines: string[] } | null;
  growth_coverage?: Record<string, unknown> | null;
  built_at: string | null;
};

/** 🛡️ The served boxes block — dual_momentum_tab.filters_block's shape,
 *  keys = resiliency_tab.FILTER_KEYS ('t1', 't2', 'eod', 'pre'). */
export type CmResFilters = {
  keys: string[]; active: string[]; pool: number;
  mode: string; mode_param: string; mode_all_label: string;
  passed_all: number | null; passed_any: number | null; shown: number | null; hidden: number;
  items: CmDmFilterItem[]; line: string | null; note: string; measured: boolean;
};

/** One served study sentence (resiliency_tab.study_block). */
export type CmResStudyLine = {
  verdict: 'unmeasured' | 'separates' | 'no_signal' | 'inverted' | 'too_small' | string;
  text: string;
};

/** 🛡️ One tier's hold record over the window (resiliency_tab.tier_stats).
 *  `rated` = a close on every window session; rates null when n == 0;
 *  `down_*` = the sessions where SPY's own event-day return was < 0. */
export type CmResTierStats = {
  tier: number; events: number; n: number; held: number; rate_pct: number | null; rated: boolean;
  down_events: number; down_n: number; down_held: number; down_rate_pct: number | null;
  median_ret_pct: number | null;
  worst: { date: string; labels: string[]; ret_pct: number; spy_ret_pct: number | null } | null;
  last: { date: string; labels: string[]; ret_pct: number; held: boolean; spy_ret_pct: number | null } | null;
};

/** 📅 The move against the prior close (resiliency_tab.today_read), on EVERY
 *  session since 2026-10-07. A name with no print is `no_print`, never
 *  "+0.00%". `for_today` = the session's own read (live / after the close / a
 *  data day's pre-market); false = the last closed session (basis
 *  `last_session`, dated by `day`). */
export type CmResTodayRead = {
  event_day: boolean; tier: 1 | 2 | null; labels: string[];
  state: 'read' | 'no_print' | 'stale' | 'not_open' | 'no_event' | string;
  move_pct: number | null; holding: boolean | null; print: number | null; prev_close: number | null;
  /** `day_bar` = no fresh print during RTH: the snapshot's still-forming day
   *  bar, labelled intraday; `day_close` only after the close (2026-09-30). */
  basis: 'live' | 'day_bar' | 'day_close' | 'last_session' | null; tape: 'premarket' | 'rth' | 'afterhours' | null; as_of_et: string | null;
  mode?: 'live' | 'after_close' | 'closed' | null; day?: string | null; for_today?: boolean;
};

/** 🚀 The latest quarter's sales + EPS growth against the same quarter a year
 *  earlier (resiliency_tab.growth_read, 2026-10-07). A leg is ranked only off
 *  a material year-ago base; `score` = qoq.score_board's blend. UNMEASURED. */
export type CmResGrowthRead = {
  /** 2026-10-07 b: `no_doc` (no research stored) replaced `no_figures` for a
   *  missing doc; `etf` and `stale_filings` never rank. */
  state: 'read' | 'no_doc' | 'no_figures' | 'period_mismatch' | 'stale_filings' | 'etf' | string;
  period: string | null; year_ago_period: string | null; source: string | null;
  sales_yoy_pct: number | null; sales_stored_pct: number | null;
  sales_base: 'ok' | 'non_positive' | 'too_small' | 'unknown' | string;
  sales_year_ago: number | null; sales_ranked: boolean;
  eps_yoy_pct: number | null; eps_stored_pct: number | null;
  eps_base: 'ok' | 'non_positive' | 'too_small' | 'unknown' | string;
  eps_year_ago: number | null; eps_agrees: boolean | null; eps_ranked: boolean;
  score: number | null; legs: number; as_of: string | null;
  /** 2026-10-07 b: every leg that does not rank says why (null = ranked):
   *  stored_missing / stored_disagrees / no_series (shown with *, pending a
   *  research refresh), year_ago_loss / year_ago_too_small (by rule),
   *  year_ago_missing, not_filed, or the card state copied into both legs. */
  sales_series_pct?: number | null; eps_series_pct?: number | null;
  sales_agrees?: boolean | null; sales_latest?: number | null;
  sales_reason?: string | null; eps_reason?: string | null;
  eps_year_ago_ni?: number | null;
  latest_idx?: number | null; expected_idx?: number | null; etf?: boolean;
  /** the card's coverage class (two_legs / one_leg / pending / by_rule / revenue_line / etf /
   *  new_listing / not_researched / massive_unused / no_filings / stale_filings /
   *  period_gap / year_ago_missing) and its closed-bar count. */
  gap?: string | null; bars?: number | null;
  /** 2026-10-07 c: a yfinance-fallback doc with no figure (Massive's quarters
   *  were not used on that research run) — `gap` massive_unused. */
  massive_unused?: boolean;
  /** 2026-10-08: WHICH revenue line the sales leg is on (massive_fundamentals
   *  LINE_CODES: revenue / net_of_interest / net_of_interest_plus_other /
   *  revenue_plus_other / revenue_plus_interest / undetermined), its served
   *  words, and the hold note — or, when the latest or year-ago quarter is a
   *  hole, the hole words (the hole is read per slot; `sales_line` stays the
   *  newest filed line). Sales reasons line_unverified / line_mixed (shown with *, never
   *  ranked) → coverage class `revenue_line`. Null on a legacy doc. Served
   *  strings — the FE composes nothing from them. */
  sales_line?: string | null;
  sales_line_words?: string | null;
  sales_line_note?: string | null;
};

/** 📈 The EOD tape read — the app's accumulation day (resiliency_tab.eod_read). */
export type CmResEodRead = {
  state: 'read' | 'no_bars' | 'no_avg' | 'no_volume' | 'flat_bar' | 'stale' | string;
  date: string | null; source: 'closed' | 'session' | string | null;
  chg_pct: number | null; close_loc_pct: number | null; volume: number | null; avg_vol_50: number | null;
  rvol: number | null; up: boolean | null; upper_half: boolean | null; vol_ok: boolean | null;
  bullish: boolean | null;
};

/** 🌅 The pre-market tape read (resiliency_tab.pre_read). Any unread leg →
 *  `bullish` null. */
export type CmResPreRead = {
  state: 'read' | 'not_open' | 'no_print' | 'stale' | 'no_volume' | 'no_baseline' | 'baseline_warming' | string;
  text: string | null;
  move_pct: number | null; print: number | null; prev_close: number | null; as_of_et: string | null;
  pm_volume: number | null; pm_dollar_vol: number | null; baseline_vol: number | null;
  baseline_sessions: number | null; pm_rvol: number | null;
  up: boolean | null; vol_ok: boolean | null; bullish: boolean | null;
};

/** The per-tile resiliency block (`tile.resiliency`). Display only. */
export type CmResiliencyRead = {
  t1: CmResTierStats | null; t2: CmResTierStats | null;
  today: CmResTodayRead; eod: CmResEodRead; pre: CmResPreRead;
  growth?: CmResGrowthRead;
  sigma_pct: number | null; beta: number | null; adv50: number | null;
};

/** The per-tile box read (`tile.res_filter`): true passes, false fails,
 *  null = not read. Server-decided; the page never re-derives it. */
export type CmResTileFilter = { t1: boolean | null; t2: boolean | null; eod: boolean | null; pre: boolean | null };

/** 🏎️ The per-tile dual-momentum block — the /dual-momentum engine's pick,
 *  verbatim (rank, returns in %, RS). Display only on this surface. */
export type CmDualMomentum = {
  rank: number;
  score?: number | null;
  return_1m?: number | null;
  return_3m?: number | null;
  return_6m?: number | null;
  return_12m?: number | null;
  return_gate?: number | null;
  abs_mom_pass?: boolean | null;
  beats_spy?: boolean | null;
  rs_rank?: number | null;
  stage?: number | string | null;
  is_sepa_candidate?: boolean | null;
};

/** 🏎️ The per-tile zone read (chart_maps/dual_momentum_tab.zone_read): the
 *  nearest demand band from the ONE demand engine (bounce_room.demand_read),
 *  the room block the demand boards print, the raw floor word and the 🎯 gate
 *  read copied from `tile.enterable` — never recomputed. `reason` != 'ok'
 *  means no band is drawn and `text` says why. */
export type CmDmZone = {
  reason: 'ok' | 'no_band' | 'no_doc' | 'no_print' | string;
  demand: { lo: number; hi: number; touches?: number | null; in_band?: boolean | null;
            distance_pct?: number | null } | null;
  room?: Record<string, unknown> | null;
  room_stat?: string | null;
  floor?: string | null;
  floor_state?: string | null;
  floor_held?: boolean | null;
  gate?: { verdict?: string | null; room_ok?: boolean | null; prox_ok?: boolean | null } | null;
  print?: { px?: number | null; source?: string | null } | null;
  text?: string | null;
};

export type CmTile = {
  symbol: string;
  name?: string | null;
  href: string;
  bars: CmBar[];
  bands: CmBand[];
  lines: CmLine[];
  markers: CmMarker[];
  stats: CmStat[];
  why: string;
  theme?: string | null;
  badges?: CmBadge[];
  curves?: CmCurve[];
  /** EMA 9 / 21 / 50 lines this chart's `curves` lack (chart_maps/ema_overlay, 2026-12-28). Never drawn from here: a
   *  surface opts in through lib/emaOverlay.withEmaOverlay. Present and short of a period (or []) = the server tried and
   *  could not compute it (lib/emaOverlay.emaShortNote); absent = nobody tried. Display only. */
  ema_overlay?: CmCurve[] | null;
  pattern?: string | null;
  /** 🧨 The explosive read for this name (chart_maps/board.attach_explosive,
   *  2026-09-15) — served on every tile board request whatever the sort, so the
   *  chip never costs a second fetch. null = no demand band under the print, a
   *  legacy doc, or no read yet; the chip then renders nothing and the tile
   *  sorts LAST under the explosive sort. */
  explosive?: ExplosiveRead | null;
  /** 🎯 The enterable read for this name (chart_maps/board.attach_enterable,
   *  2026-09-15) — taken on the SAME live snapshot the now-line uses, so the
   *  tile chip and the phone read the same print. null = no read (a legacy
   *  doc, a dead store, a tile the fan-out missed); the chip then renders
   *  nothing and the filter NEVER hides it. */
  enterable?: EnterableRead | null;
  /** 🪜 The band-structure read for this name (chart_maps/board
   *  .attach_band_structure, 2026-09-16) — the ceiling above the print and the
   *  floor under it, served on every tile board request whatever the sort, and
   *  keyed on the SAME live snapshot the now-line uses (a ceiling "0.5% up"
   *  measured off yesterday's close is the wrong number for a name that has
   *  already traded into the band this morning). null = no doc, no bands, or a
   *  name the fan-out missed; the chip then renders nothing and the tile sorts
   *  LAST under the band-structure sort. `applicable: false` = a tab whose rows
   *  are not price-structure bands at all. */
  band_structure?: BandStructureRead | null;
  /** 🩹 Deep Demand only (chart_maps/board.deep_demand_tiles, 2026-09-16): how
   *  many demand levels price has already crossed on its way to the band it is
   *  standing in — 1 for a 2nd-level arrival, 2 for a 3rd. The arrival level
   *  itself is `levels_broken + 1`, which is what the badge and the band labels
   *  say, so the FE never computes an ordinal of its own. Absent on every other
   *  tab and on a Deep Demand row served from a cache written before this
   *  shipped; read it as 1 there, never as 0 — the board has always required at
   *  least one crossed band. It orders NOTHING: depth is unmeasured (the
   *  2026-09-16 band-structure study read no_signal on the adjacent claim). */
  levels_broken?: number;
  /** 🌀 Every AMD raid on the daily Support tile (chart_maps/board.py
   *  ::_attach_amd_raids, 2026-09-24): past raids on CLOSED bars, today's
   *  provisional read off the live print, numbered per chain, every sentence
   *  served. Present only on the daily Support tile with studies on; null when
   *  the AMD box is unticked (filterTile). Display only — nothing sorts,
   *  filters, gates or alerts on it. Read it through sanitizeAmdRaids. */
  amd_raids?: AmdRaidsBlock | null;
  /** ⚡ The momentum-burst read for this name (chart_maps/board.attach_burst,
   *  2026-09-24) — served on every tile board request, off the SAME live map
   *  the now-line uses plus one cached-frames read. The page pins and badges on
   *  it only while `?burst=1`; it hides nothing and gates nothing. null / absent
   *  = no read (an older payload, or a per-tile build that failed): the tile is
   *  never pinned and renders exactly as before. UNMEASURED. */
  burst?: BurstRead | null;
  /** 📋 The plan's own lines (BUY / STOP / TARGET, his cost / stop), copied by
   *  `filterTile` BEFORE the "Trade lines" box strips them from `lines`, so the
   *  card's PLAN row prints the prices whether or not they are drawn (Ajay
   *  2026-09-25, the entry ladder). Absent = read `lines`. Display only. */
  plan_lines?: CmLine[];
  /** 🔑 Key levels (chart_maps/board.attach_key_levels, 2026-09-25): every
   *  board tab except ICT, and the Support tab. null when the 🔑 box is
   *  unticked (filterTile); absent on an older payload. UNMEASURED. */
  key_levels?: CmKeyLevels | null;
  /** 🔑 Key Levels tab only (2026-09-28): the nearest lower key level the
   *  print is not through — what the tab is ordered by. Absent on every other
   *  tab. UNMEASURED. */
  key_level_near?: CmKeyLevelNear | null;
  /** 🏎️ Dual Momentum tab only (2026-09-29): the page's pick for this name
   *  (rank + returns + RS). Absent on every other tab. */
  dual_momentum?: CmDualMomentum | null;
  /** 🏎️ Dual Momentum tab only (2026-09-29): the demand-zone read. Absent on
   *  every other tab. UNMEASURED. */
  dm_zone?: CmDmZone | null;
  /** 🏎️ Dual Momentum tab only (2026-09-29): the 🌀 / 📍 / 🔑 filter read —
   *  true passes, false fails, null = not read. Server-decided. */
  dm_filter?: CmDmTileFilter | null;
  /** 🏎️ Dual Momentum tab, 💰 order only (2026-09-29): the cached market cap
   *  the order used (null = no cached cap). Display only. */
  dm_market_cap?: number | null;
  /** 🏔️ ATH tab only (2026-09-29): the all-time / 52-week high read the tab
   *  is grouped and ordered by. Absent on every other tab. UNMEASURED. */
  ath?: CmAthRead | null;
  /** 🛡️ Resiliency tab only (2026-09-30): the T1/T2 hold records, today's
   *  move, and the 📈 / 🌅 tape reads. Absent on every other tab. UNMEASURED. */
  resiliency?: CmResiliencyRead | null;
  /** 🛡️ Resiliency tab only (2026-09-30): the 🛡️ / 📈 / 🌅 box read —
   *  server-decided. Absent on every other tab. */
  res_filter?: CmResTileFilter | null;
  /** 📉 Down 40%+ tab only (2026-10-02): the distance under the 52-week high,
   *  the Bonde sales read, the 💥 drop days and what is on file around them —
   *  every sentence SERVED (chart_maps/fallen_tab.tile_block). Absent on every
   *  other tab. UNMEASURED. */
  fallen?: CmFallenRead | null;
  /** 🔻 Down 10%+ today tab only (2026-10-05): the low, the state, the legs,
   *  the volume vs normal and the 💥 one-session read — every sentence SERVED
   *  (chart_maps/drop10_tab.tile_block). Absent on every other tab. */
  drop10?: CmDrop10Read | null;
  /** 🎢 High Beta tab only (2026-10-14): β, the categories, the QQQ flag, σ,
   *  β × drop and today's read (chart_maps/high_beta_tab.tile_block). Absent
   *  on every other tab. UNMEASURED. */
  high_beta?: CmHighBetaRead | null;
  /** 🕯️ Doji Sweep tab only (2026-10-16): the candle read — shape, body, the
   *  test of the prior low, the reads met, the averages, volume — served by
   *  chart_maps/doji_sweep_tab.tile_block (+ `zone`, added by the board).
   *  Absent on every other tab. UNMEASURED. */
  doji_sweep?: CmDojiSweepRead | null;
  /** 📈 Golden Cross tab only (2026-12-20): the cross read — date, sessions ago, the two averages, the angle, the
   *  200-day direction, the MACD read — served by chart_maps/golden_cross_tab. The page's two filters read it; the
   *  card's words are the served badges / stats. Absent on every other tab. */
  golden_cross?: CmGoldenCrossRead | null;
  /** 🎢 High Beta tab only: the five boxes' per-tile read, server-decided. */
  hb_filter?: CmHbTileFilter | null;
  /** 📉 Down 40%+ tab only (2026-10-02): Bonde's pick legs exactly as the 📈
   *  Bonde tab serves them (sepa/bonde_picks), drawn by BondePickChips. */
  pick?: BondePick | null;
  /** 🎾 Gajjala Reversal Squeeze cards only (2026-11-08): GG's chart circles. Absent
   *  everywhere else; `[]` on a 🎾 card whose frame is not the read's own. */
  ellipses?: CmEllipse[];
  /** 🔀 2026-11-15 (SPEC blinker §3.7 / §3.4): the served 9/21 EMA cross blinker of this card's own drawn frame
   *  (backend chart_maps/ema_blink.block) — Gajjala cards, 👀 frames, 🥇 Luk cards and every daily board (the latest
   *  CLOSED bar). null / absent = no read → no dot, no line. Information only, UNMEASURED; words SERVED. */
  ema_blink?: CmEmaBlink | null;
  /** 📝 🏎️ Dual Momentum tab only (2026-12-20, spec dm_surge §3.4): the surges, breakouts and what was on file at
   *  each, every sentence SERVED (chart_maps/dm_surges.tile_block). The tile's `dm_surge` / `dm_event` /
   *  `dm_breakout` markers carry only `{date, kind}` and are looked up here. null when both 📝 boxes are unticked
   *  (filterTile); absent on every other tab. UNMEASURED. */
  dm_surges?: DmSurgeBlock | null;
  /** 📰 overnight-news chip block (2026-12-20, spec news_track §3.4), served by chart_maps/news_overnight_chip.chip_block
   *  and added in the GET /chart-maps route on a COPY of the tile, for the view's reader's boards only (owner today);
   *  absent on every other route and for every other user. Parsed by lib/newsOvernightChip. UNMEASURED. */
  news_overnight?: unknown;
};

/** 🔀 The served blinker block (backend chart_maps/ema_blink.block). `tier` is one of lib/emaBlink EMA_BLINK_TIERS
 *  (fastest first); `text` / `title` are the served sentences — the FE types none. */
export type CmEmaBlink = {
  state?: string | null; tier?: string | null; blink?: boolean | null; closeness?: number | null;
  bars_to_cross?: number | null; bars_since_cross?: number | null; gap_pct?: number | null; above?: boolean | null;
  cross_t?: string | null; t?: string | null; tf?: string | null; text?: string | null; title?: string | null;
  fast?: number | null; slow?: number | null;
};

/** 🪜 The tile path's coverage block (chart_maps/board.py
 *  ::band_structure_coverage, 2026-09-16). Counts, plus the one SERVED
 *  sentence to print when not one shown tile came back with a read — the same
 *  string the ten row boards already print
 *  (`bounce_room.BAND_STRUCTURE_NO_READ`), so "no band read" is worded once for
 *  the whole app. `note` is null whenever anything DID read, and on an n/a tab,
 *  whose own n/a sentence is the right one there. */
export type BandStructureCoverage = {
  tiles_with_read?: number;
  tiles_without_read?: number;
  note?: string | null;
};

export type CmPatternRecord = {
  pattern: string; label: string;
  wins: number; losses: number; n: number; win_pct: number | null;
};

export type CmSort = { key: string; label: string };

export type CmLidBreak = {
  as_of?: string | null;
  events?: number | null;
  names?: number | null;
  universe?: number | null;
  hit_52w_21_pct?: number | null;
  hit_52w_21_n?: number | null;
  hit_52w_63_pct?: number | null;
  hit_52w_63_n?: number | null;
  placebo_any_21_pct?: number | null;
  placebo_up_21_pct?: number | null;
  placebo_any_63_pct?: number | null;
  placebo_up_63_pct?: number | null;
  failed_21_pct?: number | null;
  median_days_to_52w_63?: number | null;
  median_runup_21_pct?: number | null;
  median_runup_63_pct?: number | null;
  proven_hit_52w_21_pct?: number | null;
  proven_n?: number | null;
  single_hit_52w_21_pct?: number | null;
  single_n?: number | null;
  volc_hit_52w_21_pct?: number | null;
  volc_n?: number | null;
  dist?: Record<string, { pct?: number | null; n?: number | null }> | null;
  persistence?: CmQuickBounceStudy['persistence'];
  disclaimer?: string | null;
};

/* ── 🧭 SPY / QQQ index zones (2026-09-16) ───────────────────────────────────
 *
 * Ajay, verbatim: "Can you create a SPY demand and supply zone please for me?
 * and also QQQ supply and demand zone and keep them always in the in demand
 * zone page. I need everything calculation overnight."
 *
 * Served by backend/supply_demand/index_zones.py off the 04:05 ET zone_store
 * warm and STORED — the page reads one doc a night and re-derives no band. The
 * shape below is the contract both sides code against; the frontend adds
 * nothing to it and computes no level of its own.
 *
 * TWO BASES, IN TWO SETS OF KEYS. `close` / `bands` / `ceiling` / `floor` /
 * `room_pct` / `drop_pct` / `sentence` are all read off the CLOSED bars of
 * `as_of`. The `live_*` keys are the live-print overlay applied at read time
 * by index_zones.with_live(); they say where price is standing and never move
 * a band. A read built at 04:20 and the same read at 15:00 carry identical
 * stored keys — that is the whole point of the split.
 *
 * MACRO ROWS (2026-10-15). Ajay, verbatim: "how can.I check us bonds and us
 * dollar and gold can you add them to the SPY and QQQ please? I wanna see their
 * progress". `indexes` now also carries TLT / UUP / GLD (index_zones.MACRO, ETF
 * proxies — MINE), stored by the same overnight job with the same read shape.
 * The strip draws them as compact rows under the SPY / QQQ cards, each one
 * opening the same card (`?iz_open=`, IZ_OPEN_PARAM). Every entry also carries
 * a serve-time `progress` key (index_zones.progress_read): the today / 5d / 21d
 * moves, served as numbers AND as text — the page prints the served text and
 * does no arithmetic on a move.
 */
export type CmIndexZoneBand = {
  kind: 'supply' | 'demand';
  lo: number; hi: number; mid?: number;
  touches?: number; strength?: number;
  /** Where the CLOSED-bar close sits relative to this band. */
  side?: 'above' | 'below' | 'in';
  dist_pct?: number | null;
};

/** The nearest band above (`ceiling`) or below (`floor`) — ANY kind, because
 *  broken support is resistance. Both null when the stored structure has none
 *  on that side.
 *
 *  `kind` (2026-09-16) is the band's ORIGIN, and it is printed: Ajay's note
 *  from Pankaj Kenjale says "when a demand zone is broken, it becomes a supply
 *  zone and similarly when a supply zone is broken, it becomes a demand zone",
 *  which is already how the engine picks these two — nearest on each side,
 *  whatever it started as. A ceiling that reads "demand" is support price has
 *  gone under, and that fact is invisible if only the colour carries it. */
export type CmIndexZoneEdge = {
  lo: number; hi: number; dist_pct?: number | null;
  kind?: 'supply' | 'demand' | null;
};

/** ONE geometry's worth of a read. The backend serves two under
 *  `CmIndexZoneRead.resolutions` (2026-09-16), on Ajay's "I wanna see charts
 *  with multiple zones":
 *    board — demand_reentry.zone_geom(), the geometry the demand engine and
 *            every tile on the Chart Maps grid already draw with (7 bands on
 *            each index, median band ~3% wide).
 *    fine  — the price_zones module's own defaults (14 bands on SPY, 13 on
 *            QQQ, median band ~1.1% wide).
 *  Both are EXISTING settings; neither number was invented for this strip, and
 *  neither was taken off a hand-drawn note (gabbar_backtest_2026_08_31: hand
 *  levels are contaminated as a measurement). Same closed bars behind both. */
export type CmIndexZoneResolution = {
  bands?: CmIndexZoneBand[];
  in_band?: CmIndexZoneBand | null;
  ceiling?: CmIndexZoneEdge | null;
  floor?: CmIndexZoneEdge | null;
  room_pct?: number | null;
  drop_pct?: number | null;
  sentence?: string | null;
  /* THE LIVE OVERLAY IS PER RESOLUTION (2026-09-16 review). `with_live`
   * recurses into each set, because where the print sits depends on which
   * bands you are looking at: a print that is INSIDE a ~3%-wide board band is
   * routinely BETWEEN two ~1.1%-wide fine bands. The strip reads these off the
   * set it is drawing (izLiveSource); reading the flat keys under a fine chart
   * named a band that was on no visible surface. */
  live_px?: number | null;
  live_side?: 'above' | 'below' | 'in' | 'between' | null;
  live_in_band?: CmIndexZoneBand | null;
  live_dist_pct?: number | null;
  live_chg_pct?: number | null;
  price_basis?: string | null;
};

export type CmIndexZoneRead = {
  symbol: string;
  name?: string | null;
  /** The CLOSED-bar date the bands were drawn from. Every stored number on the
   *  read is on this session; the page prints it over them. */
  as_of?: string | null;
  close?: number | null;
  atr14?: number | null;
  high_252?: number | null;
  /** High → low, the backend's order. Never re-sorted on the page. */
  bands?: CmIndexZoneBand[];
  in_band?: CmIndexZoneBand | null;
  ceiling?: CmIndexZoneEdge | null;
  floor?: CmIndexZoneEdge | null;
  room_pct?: number | null;
  drop_pct?: number | null;
  /** ONE plain line naming where price sits, built by the backend from the
   *  numbers. Never a verdict and never advice. */
  sentence?: string | null;
  source?: string | null;
  /** The two geometries, keyed `board` / `fine` (2026-09-16). The flat keys
   *  above stay populated for a doc written before this shipped, and the strip
   *  falls back to them — a legacy doc renders a full card and no toggle. */
  resolutions?: Record<string, CmIndexZoneResolution | null | undefined> | null;
  /** Which resolution to open on. The backend sends 'fine'. */
  default_resolution?: string | null;
  /** CLOSED daily bars, windowed by the backend to hold every band in either
   *  resolution — the chart the strip draws (Ajay 2026-09-16: "I wanna see
   *  charts with multiple zones"). Never carries today's partial bar, and a
   *  live print is never appended to it. */
  bars?: CmBar[];
  /* The live overlay — its own keys, applied at read time, never merged over
   * the stored ones above. */
  live_px?: number | null;
  live_dist_pct?: number | null;
  live_in_band?: CmIndexZoneBand | null;
  /** Measured against the WHOLE stored structure: 'in' a band, 'above' every
   *  band, 'below' every band, or 'between' two of them and inside none. The
   *  last one is the open-air case, and it is emitted. */
  live_side?: 'above' | 'below' | 'in' | 'between' | null;
  /** The backend's own label for what the live number is. Printed verbatim. */
  price_basis?: string | null;
  /** False when the overnight job stored nothing usable for the symbol;
   *  `reason` then says why (index_zones._unavailable). */
  available?: boolean | null;
  reason?: string | null;
  /** The serve-time progress overlay (2026-10-15, index_zones.PROGRESS_KEY).
   *  Its own key, never merged into a stored or a live key. */
  progress?: CmIndexZoneProgress | null;
};

/** index_zones.TODAY_STATES — why `today_pct` is or is not read. */
export type CmIndexZoneTodayState = 'read' | 'no_session' | 'basis_behind' | 'no_print' | 'unavailable';

/** index_zones.PROGRESS_KEYS (2026-10-15). `ret_5d` / `ret_21d` are closed
 *  sessions through `through` (rotation.tracker.trailing_return over the
 *  windows in `windows`); `today_pct` is the live print against the prior
 *  close, gated by `today_state`. `text` is the backend's own rendering of each
 *  move (high_beta_tab.leg_text, off the RAW value) — the page prints it as is
 *  and never formats a move itself. `note` is the plain sentence saying what
 *  each number is, or why it is not read. */
export type CmIndexZoneProgress = {
  through?: string | null;
  ret_5d?: number | null;
  ret_21d?: number | null;
  today_pct?: number | null;
  today_prev_close?: number | null;
  today_state?: CmIndexZoneTodayState | null;
  windows?: { ret_5d?: number | null; ret_21d?: number | null } | null;
  text?: { today?: string | null; ret_5d?: string | null; ret_21d?: string | null } | null;
  note?: string | null;
};

export type CmIndexZones = {
  /** The stored day. */
  date?: string | null;
  /** The session the BANDS are drawn from (index_zones.basis_date). Since
   *  2026-10-15 it is measured on SPY / QQQ when either is readable, so a macro
   *  row never moves it; the header's age is measured on it, and a macro row
   *  whose own bars stop elsewhere prints `through {date}` itself. */
  as_of?: string | null;
  indexes?: Record<string, CmIndexZoneRead | null | undefined> | null;
  /** CALENDAR days since the stored day — NOT sessions. A Friday doc read on
   *  Monday is 3 calendar days and 1 session old, and printing the 3 beside the
   *  word "session" is a different number wearing the wrong word. Printed, and
   *  only ever as calendar days. */
  stale_days?: number | null;
  /** TRADING sessions since the stored day (2026-09-16). This is the one the
   *  header prints as "N sessions old". Printed, never a gate. */
  stale_sessions?: number | null;
  /** Which resolution the strip opens on. The backend names it at the PAYLOAD
   *  level, not per read — reading it off a read was always undefined on the
   *  wire, and the page only opened on fine because a local fallback said so
   *  (2026-09-16 review). */
  default_resolution?: string | null;
  note?: string | null;
};

/** The URL param naming the ONE open macro row on the 🧭 strip (2026-10-15,
 *  MINE). It lives on the zones tab only — tabSearch drops it on the way to
 *  any other tab. */
export const IZ_OPEN_PARAM = 'iz_open';

export type CmBoard = {
  tab: CmTab;
  count: number;
  /** 🔀 2026-11-15 (SPEC blinker §3.7, C8): the blinker's long explanation, served ONCE per payload when any tile
   *  carries a block (backend ema_blink.info). Absent on an older API. */
  ema_blink_info?: string | null;
  /** The sort actually applied. The winners tabs read a ledger with no live
   *  volume, so the backend answers `theme` there and sends an empty `sorts`. */
  sort?: string;
  sorts?: CmSort[];
  /** Liquidity floor by 50-day average $ volume, same tiers as Back in Demand. */
  min_tier?: string;
  tiers?: CmSort[];
  /** How many names the floor removed. Shown so a shrunken board is explained
   *  rather than just smaller. */
  dropped_thin?: number;
  /** Demand boards only — names hidden because price already ran >= bounce_done_pct
   *  off the band top (Ajay 2026-09-03: the arrival is over). */
  dropped_bounced?: number;
  bounce_done_pct?: number;
  /** Demand boards only (2026-09-05) — the room floor the server applied on the
   *  LIVE print (% to the first unbroken band overhead; ALERT_MIN_ROOM_PCT,
   *  owner setting) and how many tiles it hid. Ajay: "stocks that have more
   *  room atleast >5%". 0 = floor off. */
  min_room?: number;
  /** The HOUSE floor the server would have used had the board not asked for
   *  one (`board._room_meta` → `room_floor.MIN_ROOM_DEFAULT`, 2026-09-17). It
   *  is what "default" means in the toolbar, served rather than retyped, so a
   *  change to the owner setting reaches the page without a frontend edit.
   *  Absent on a cache written before this shipped; the page falls back to its
   *  own mirror (DEFAULT_MIN_ROOM). */
  min_room_default?: number;
  hidden_low_room?: number;
  /** 🩹 Deep Demand only (2026-09-16) — the arrival-level filter, echoed back.
   *  `"all"` (the default) or the normalised ascending comma list the server
   *  actually applied, e.g. `"3,4"`. Absent on every other tab and on a cache
   *  written before this shipped; the page then reads it as "all". */
  levels?: string;
  /** 🩹 Deep Demand only (2026-09-16) — how many tiles EACH arrival level would
   *  show under the CURRENT phase / room / sales settings but with the level
   *  filter OFF, keyed by level ("2" | "3" | "4"). This is what the chips
   *  display, so it is deliberately NOT computed after the filter: a chip whose
   *  count changed because it is switched off would be a lie about the board. */
  level_counts?: Record<string, number>;
  /** 🩹 Deep Demand only (2026-09-16) — how many tiles the level filter hid on
   *  THIS call. 0 / absent when every level is selected. */
  hidden_by_level?: number;
  /** 🌀 AMD / Keltner (2026-09-17): which grades this payload IS, every grade
   *  it could be, and how many names sit at each in the whole sweep. The chips
   *  render from `grades_all` so the choices come from the backend's enforcing
   *  tuple, and the counts are taken with the filter OFF — a count that moved
   *  because a chip is unselected would be a lie about the board. */
  grades?: string[];
  grades_all?: string[];
  grade_counts?: Record<string, number>;
  /** 🔻 AMD in flight (2026-09-17): which live states this payload is filtered
   *  to, every state there is, and how many names sit in each RIGHT NOW. The
   *  counts are read live and are unconfirmed until the close. */
  flight?: string[];
  flight_states?: string[];
  flight_counts?: Record<string, number>;
  /** 🔻 AMD in flight (2026-09-21) — WHY a live state may be unreadable right
   *  now, in the server's own words. Every sentence on this block is built
   *  server-side and printed verbatim: the page never composes a reason and
   *  never decides from a browser clock which states are readable. */
  flight_scope?: CmFlightScope | null;
  /** 🚀 Breaking (2026-09-06): the zone-edge pass the cards were drawn from. */
  pass_as_of?: string | null;
  pass_date?: string | null;
  in_session?: boolean;
  reason?: string | null;
  edge_counts?: Record<string, number> | null;
  /** Every tab (2026-09-08, Ajay: "show real time premarket and extended hours
   *  trading info as well in all the chart maps") — the clock the board was
   *  read on. Outside RTH every tile's `now` line already sits on the live
   *  print (tagged `now · pre` / `now · AH`); the board says so once. */
  tape_session?: CmTapeSession | null;
  /** Quick Bounce only (2026-09-06) — the weekly study's universe numbers and
   *  its persistence check, printed under the board so the list is read
   *  against its own evidence. */
  study?: CmQuickBounceStudy | null;
  /** \u{1F680} Breaking only (2026-09-07) — the weekly last-lid-break study, pooled
   *  (supply_demand/lid_break.board_meta): does breaking the LAST supply band carry
   *  price to the prior 52-week high? Printed under the pass line. */
  lid_break?: CmLidBreak | null;
  qualifying?: number;
  no_band?: number;
  no_print?: number;
  store_date?: string | null;
  /** 0DTE only — the same-day expiry these chains are read from. */
  expiry?: string;
  /** 0DTE only — where in the trading day this read happened. After the close
   *  on expiry day the chain has SETTLED, and a board that is nearly empty is
   *  correct rather than broken. The banner says which. */
  session?: { state: string; label: string; actionable: boolean } | null;
  /** 0DTE only — names with a same-day chain, and how many of those carry any
   *  contract clearing the cost floors. The gap between them is the point. */
  with_chain?: number;
  with_contract?: number;
  cached_age_sec?: number;
  /** Sorts that need an intraday tape pull, and how far it got. */
  tape_sorts?: string[];
  tape_pool?: number;
  tape_enriched?: number;
  /** Set when the chosen sort's column came back empty for every row — the
   *  board is showing its default order and says so. */
  sort_unavailable?: string | null;
  /** The explosive study's served verdict (2026-09-15), rendered in the
   *  coverage strip. Numbers live in backend/supply_demand/explosive.py::MEASURED
   *  and are never typed into a board. */
  explosive_study?: ExplosiveStudy | null;
  /** 🎯 Which read this tab's rows get (chart_maps/board, 2026-09-15) — the
   *  SERVED mirror of enterable.KIND_BY_TAB. The page prefers it over the
   *  local ENTERABLE_KIND map so moving a tab between `demand` and `n/a` is a
   *  backend change, not a frontend deploy. */
  enterable_kind?: EnterableKind | string | null;
  /** ⚡ Momentum burst (2026-09-24): the SERVED rule sentence, the session's
   *  one-line note (pre-market / live / after the close) and the tally over the
   *  served tiles. Words come from backend/supply_demand/momentum_burst.py;
   *  nothing here is typed. */
  burst_rule?: string | null;
  burst_note?: string | null;
  burst_counts?: BurstCounts | null;
  /** 🎯 The entry-trigger study's served verdict (2026-09-15), rendered in the
   *  coverage strip. Every number lives in
   *  backend/supply_demand/enterable.py::MEASURED and is never typed here. */
  enterable_study?: EnterableStudy | null;
  /** 🪜 Which read this tab's rows get (chart_maps/board, 2026-09-16) — the
   *  SERVED mirror of enterable.KIND_BY_TAB via band_structure.kind_for_tab, so
   *  moving a tab between `demand` and `n/a` is a backend change, not a
   *  frontend deploy. */
  band_structure_kind?: string | null;
  /** 🪜 The n/a sentence at the PAYLOAD level, for a tab whose kind is `n/a`.
   *  The per-tile `band_structure.na_text` is the usual carrier; this one is
   *  what a board with ZERO tiles can still say (0DTE outside the session),
   *  where taking the sentence off the first tile said nothing at all.
   *  Optional: when it is absent the page falls back to the pinned mirror of
   *  band_structure.NA_TEXT rather than going silent. */
  band_structure_na_text?: string | null;
  /** 🪜 The band-structure study's served verdict (2026-09-16), rendered in the
   *  coverage strip. Every number lives in
   *  backend/supply_demand/band_structure.py::MEASURED and is never typed here.
   *  It reads `no_signal`: the study ran, nothing separated, so the ordering
   *  ships DESCRIPTIVE and the banner says so. */
  band_structure_study?: BandStructureStudy | null;
  /** 🪜 Who came back with a read, and the SERVED sentence to print when NOT
   *  ONE of the shown tiles did (chart_maps/board.py::band_structure_coverage,
   *  2026-09-16). The tile path had no such note: a name the $1B zone store has
   *  not warmed drew a tile with no Bands line and NO REASON, while the ten row
   *  boards — which build the doc on demand — served the read for the same name
   *  on the same day (BTBT, one of his own positions). The sentence is the row
   *  boards' own (`bounce_room.BAND_STRUCTURE_NO_READ`), served rather than
   *  typed here so the two surfaces cannot word one fact two ways; `note` is
   *  null on an n/a tab, which carries `band_structure_na_text` instead. */
  band_structure_coverage?: BandStructureCoverage | null;
  /** 🪜 What the ordering could actually reach (band_structure.BOARD_SCOPE_NOTE)
   *  — set ONLY when the band-structure sort ran and worked. The sort is applied
   *  after the board was cut to `limit`, so it ranks the page rather than the
   *  universe behind it, and the page says that out loud instead of letting
   *  "thinnest ceiling first" quietly mean "first among the default top N".
   *  null when the sort was not chosen, or when it could not run (the reason is
   *  then in `sort_unavailable`). */
  band_structure_scope?: string | null;
  /** 🧭 SPY / QQQ, pinned to the Back in Demand tab (2026-09-16). Computed
   *  overnight and stored; the strip renders in EVERY state of the board and
   *  is never filtered, ordered or gated by the controls above it. Absent on
   *  every other tab, and absent here until the nightly job has run — the
   *  strip draws its own placeholder rather than vanishing. */
  index_zones?: CmIndexZones | null;
  /** 🆕 IPO tab only (2026-09-20): the forward calendar rows the "Coming up"
   *  strip prints verbatim, and what the corroboration pass could and could
   *  not read. Absent on every other tab. The bucket counts ride in the
   *  served `note` / `criteria`; the strip never reads them. */
  upcoming?: IpoUpcoming[] | null;
  corroboration?: IpoCorroboration | null;
  /** 🔑 Key Levels tab only (2026-09-28): the served header / note / counts
   *  KeyLevelsBoardNote prints. Absent on every other tab. */
  key_levels_board?: CmKeyLevelsBoard | null;
  /** 🏎️ Dual Momentum tab only (2026-09-29): the served regime line, header,
   *  note and counts DualMomentumBoardNote prints. Absent on every other tab. */
  dual_momentum_board?: CmDualMomentumBoard | null;
  /** 🏔️ ATH tab only (2026-09-29): the served header / note / counts
   *  AthBoardNote prints. Absent on every other tab. */
  ath_board?: CmAthBoard | null;
  /** 🛡️ Resiliency tab only (2026-09-30): the served header / today line /
   *  events line / rules / boxes / study / note ResiliencyBoardNote prints.
   *  Absent on every other tab. */
  resiliency_board?: CmResiliencyBoard | null;
  /** 📉 Down 40%+ tab only (2026-10-02): the served header / order line /
   *  count line / depth steps / Bonde legend / 💥 sources / held-out names
   *  FallenBoardNote prints. Absent on every other tab. */
  fallen_board?: CmFallenBoard | null;
  /** 🔻 Down 10%+ today tab only (2026-10-05): the served header / order line
   *  / count line / 💥 sources / held-out names / live refresh cadence
   *  Drop10BoardNote prints. Absent on every other tab. */
  drop10_board?: CmDrop10Board | null;
  /** 🎢 High Beta tab only (2026-10-14): the served header / market line /
   *  QQQ line / order line / count line / boxes / note / table of every listed
   *  name HighBetaBoardNote prints. Absent on every other tab. */
  high_beta_board?: CmHighBetaBoard | null;
  /** 🕯️ Doji Sweep tab only (2026-10-16): the served header / study line /
   *  order line / count line / body switch / chips / reads legend / held-out
   *  names DojiSweepBoardNote prints. Absent on every other tab. */
  doji_sweep_board?: CmDojiSweepBoard | null;
  /** 📈 Golden Cross tab only (2026-12-20): the served header / controls' words / counts / ⓘ lines
   *  GoldenCrossBoardNote prints. Absent on every other tab. */
  golden_cross_board?: CmGoldenCrossBoard | null;
  /** 🎢 High Beta tab only (A1): a compact row for EVERY listed name left
   *  after the view, the boxes and the floor, in the served order — the
   *  table above the charts. Absent on every other tab. */
  rows?: CmHighBetaRow[] | null;
  /** 💎 Under Value only (2026-09-29): the served 💎/🏷️ toggle — labels,
   *  the served view, and (🏷️ vs peers only) the header / note / counts
   *  UndervalueViewNote prints. Absent on every other tab. */
  undervalue_view?: CmUndervalueView | null;
  tiles: CmTile[];
  disclaimer?: string;
  note?: string;
  warming?: boolean;
  /* The demand tab's live scan counter. Same scan the Back in Demand tab on
   * /supply-demand watches — both tabs read one demand_reentry cache, so they
   * must show one progress reading (Ajay 2026-08-17). */
  progress?: DemandScanProgress | null;
  matched?: number;
  /** gabbar tab: the band-type lens the server measured against, its menu,
   *  and how many covered names had no band of that type. */
  level?: string;
  level_choices?: string[];
  without_level?: number;
  touching_only?: boolean;
  away_hidden?: number;
  scanned?: number;
  universe_key?: string;
  universe_label?: string;
  /** The universes the SERVER offers. Preferred over the frontend's
   *  fallback list so adding one backend-side needs no FE deploy. */
  universe_choices?: { key: string; label: string }[];
  generated_at?: string | number | null;
  scan_generated_at?: string | number | null;
  /** ict tab (2026-09-03): when the engine last scanned, how far the dormant
   *  loop got (macro pass → tapped names → micro runs), every owner constant
   *  with its value, and the source the rules are cited to. `params` is
   *  rendered verbatim under the board so a changed threshold is visible
   *  without a frontend deploy. */
  as_of?: string | null;
  counts?: { macro_n?: number; tapped_n?: number; micro_n?: number } | null;
  /** The backend (ict/engine.py params()) sends a LIST of {key, value,
   *  from_video, note} so the two values the video actually states are never
   *  listed as house rules; a flat {key: value} map is accepted too. */
  params?: IctParamIn[] | Record<string, number | string | boolean | null> | null;
  source?: {
    video?: string | null;
    /** Plain stamps ("02:39") or {at, rule} objects — ictSource() renders both. */
    timestamps?: (string | { at?: string | null; rule?: string | null } | null)[] | null;
  } | null;
  patterns?: string[];
  excluded_already_past_target?: number;
  record?: {
    overall: { wins: number; losses: number; n: number; win_pct: number | null };
    by_pattern: CmPatternRecord[];
    caveat: string;
  };
};

/* ── tab plumbing ─────────────────────────────────────────────────────────── */

/** Coerce a `?tab=` value. An unknown tab lands on the first one rather than
 *  rendering an empty board — a mistyped deep link should still show charts. */
export function parseTab(raw: string | null | undefined): CmTab {
  const t = (raw || '').trim().toLowerCase();
  // The Into Supply slot was replaced by ICT on 2026-09-03 (Ajay: "replace
  // supply tab with this new tab"). An old ?tab=supply bookmark lands on the
  // tab that took its place rather than falling back to the first tab — same slot,
  // same neighbourhood, and the backend still resolves "supply" on its side.
  if (t === 'supply') return 'ict';
  return (CM_TABS as string[]).includes(t) ? (t as CmTab) : DEFAULT_TAB;
}

/** The query string one tab lives at: the CURRENT params with `tab` set and
 *  `pattern` dropped. ONE function for both halves of a tab — the in-place
 *  switch (`setTab`) and the tab's own `href` — so a plain click and a
 *  ⌘-click can never land on two different boards.
 *
 *  Ajay 2026-09-24: "add Command clicks to the Tabs in chart maps so I can
 *  open new tabs.. Of that specific Section". The tabs were `<button>`s, and a
 *  button has no address — ⌘-click, middle-click and "Open in new tab" all did
 *  nothing, because there was nothing to open. Every tab already lived in the
 *  URL (`?tab=`), so the address existed; the strip just never handed it out.
 *
 *  Everything else in the URL rides along (universe, window, `symbol`, sort…)
 *  so the new browser tab opens the section the way this one is set up.
 *  `pattern` is the one key dropped, exactly as `setTab` always has: it names a
 *  pattern INSIDE Past Winners and means nothing on any other tab.
 *
 *  Never mutates `params` — it is React Router's live object. */
export function tabSearch(params: URLSearchParams, t: CmTab): string {
  const next = new URLSearchParams(params);
  const from = params.get('tab');
  next.set('tab', t);
  next.delete('pattern');
  // 🚩 Gajjala's reads `sub` / `tf` / `sort` with its OWN meanings (his eight
  // sub-tabs, 5m | 15m, the ☀️ / 🌙 orders). Carried across the switch they
  // mean something else on the other side: a Support `tf=15m` drew his 5-minute
  // setups on 15-minute bars, his `tf=5m` opened Support on the 24-hour frame
  // (TF_ALIAS), his `sort=change` reached Back in Demand. Crossing INTO or OUT
  // OF gajjala drops all three; a click on the tab it is already on keeps them.
  // 2026-10-27: the border rule runs over GAJJALA_TABS — 🚩 Gajjala's 1-min
  // reads the same three params, and its `tf=1m` means nothing on the 5-minute
  // board (nor his 5-minute `sub` / `sort` on the 1-minute one), so crossing
  // gajjala ↔ gajjala_1m drops them too. 2026-11-01: 🧪 Gajjala · Audited joins
  // GAJJALA_TABS — the same three params, its own page; crossing it drops them.
  if (from !== t && (isGajjalaTab(from) || isGajjalaTab(t))) {
    for (const k of GAJJALA_OWN_PARAMS) next.delete(k);
  }
  // 🎢 High Beta's boxes / mode / green switch (`hb`, `hb_mode`, `hb_all`),
  // and since 2026-10-14 b its column direction / view (`hb_dir`, `hb_view`),
  // mean nothing anywhere else — dropped crossing into or out of the tab, the
  // same border rule; a click on the tab it is already on keeps them.
  // 🥇 Luk's `sub` / `span` (his eight sub-tabs, the 🏁 day picker) mean
  // something else on every other board — the 🚩 border rule, its own constant
  // (LUK_OWN_PARAMS; GAJJALA_TABS stays the three 🚩 pages): dropped crossing
  // into or out of `luk`, kept on a click on the tab it is already on.
  // 🅰️ Gajjala's A+ (2026-12-13) draws GajjalaBoard locked to its own sub; `tf` / `sort` / a stray `sub` carried across mean
  // something else on either side — the 🚩 border rule, its own constant (GG_APLUS_TAB; GAJJALA_TABS stays the three):
  // dropped crossing into or out of the tab, kept on a click on the tab it is already on.
  if (from !== t && (from === GG_APLUS_TAB || t === GG_APLUS_TAB)) {
    for (const k of GAJJALA_OWN_PARAMS) next.delete(k);
  }
  // 🎓 Stock Fessor (2026-12-13) — the same GajjalaBoard locked to its own sub: the 🅰️ border rule, its own constant.
  if (from !== t && (from === SF_TAB || t === SF_TAB)) {
    for (const k of GAJJALA_OWN_PARAMS) next.delete(k);
  }
  if (from !== t && (from === LUK_TAB || t === LUK_TAB)) {
    for (const k of LUK_OWN_PARAMS) next.delete(k);
  }
  if (from !== t && (from === 'high_beta' || t === 'high_beta')) {
    for (const k of HB_OWN_PARAMS) next.delete(k);
    // A header sort (`sort=hb_*`) is a 🎢 column: on any other tab board() serves
    // its default order but the membership snapshot sees a non-default request
    // and skips the write (final critic 2026-10-15). Dropped at the border too.
    const srt = next.get('sort');
    if (srt && srt.startsWith('hb_')) next.delete('sort');
  }
  // 🕯️ Doji Sweep's chips / body switch (`dj`, `dj_body`) mean nothing anywhere
  // else — the 🎢 border rule: dropped crossing into or out of the tab, kept on
  // a click on the tab it is already on. A doji sort (`sort=doji_*`) on another
  // tab makes the membership snapshot skip its write, so it is dropped too.
  if (from !== t && (from === 'doji_sweep' || t === 'doji_sweep')) {
    for (const k of DJ_OWN_PARAMS) next.delete(k);
    const srt = next.get('sort');
    if (srt && srt.startsWith('doji_')) next.delete('sort');
  }
  // 🌙 Overnight's sub / order / hide-leveraged switch (`on_sub`, `on_sort`,
  // `on_lev`, 2026-10-19) mean nothing anywhere else — the 🎢 border rule:
  // dropped crossing into or out of the tab, kept on a click on the tab it is
  // already on.
  if (from !== t && (from === 'overnight' || t === 'overnight')) {
    for (const k of ON_OWN_PARAMS) next.delete(k);
  }
  // 🧾 the News tab's view / report (`view`, `run`, 2026-12-04) — `view` is also 🚩 🏁's toggle (GG_VIEW_PARAM): dropped
  // crossing into or out of news, kept on a click on the tab it is already on.
  if (from !== t && (from === 'news' || t === 'news')) {
    for (const k of NEWS_OWN_PARAMS) next.delete(k);
  }
  // 👀 the Watch route's own params (`view`, `focus`, `cw`, 2026-12-26 Common Watch): carried away and back they opened the old
  // board, or Swing, again. Dropped crossing into or out of the tab, kept on a click on the tab it is already on.
  if (from !== t && (from === 'gajjala_watch' || t === 'gajjala_watch')) {
    for (const k of CW_OWN_PARAMS) next.delete(k);
  }
  // 🔬 a filled-in Research Watch List link (`rw_add`, `rw_group`, `rw_reason`, 2026-12-28) means nothing anywhere else —
  // the 🎢 border rule: dropped crossing into or out of the tab, kept on a click on the tab it is already on.
  if (from !== t && (from === 'research_watch' || t === 'research_watch')) {
    for (const k of RW_OWN_PARAMS) next.delete(k);
  }
  // 🧭 `iz_open` (the open macro row on the strip, 2026-10-15) lives on zones
  // only. Keyed on the DESTINATION, never on `from`: zones is DEFAULT_TAB, so a
  // bare `/chart-maps?iz_open=GLD` has no `tab` at all, and a `from === 'zones'`
  // rule would carry the param to vcp. A click on zones keeps it; a click on any
  // other tab drops it, a hand-typed stray included.
  if (t !== 'zones') next.delete(IZ_OPEN_PARAM);
  return next.toString();
}

/** The params 🚩 Gajjala's reads with its own meanings — imported from
 *  lib/gajjala (which takes only TYPES from this module, so no runtime cycle). */
export const GAJJALA_OWN_PARAMS: ReadonlyArray<string> = [GG_SUB_PARAM, GG_TF_PARAM, GG_SORT_PARAM];

/** 🚩 The tabs GajjalaBoard draws (2026-10-27): 🚩 Gajjala's and 🚩 Gajjala's
 *  1-min — one component, one border rule (tabSearch). 2026-11-01: 🧪 Gajjala ·
 *  Audited joins, in CM_TABS order. */
export const GAJJALA_TABS: ReadonlyArray<CmTab> = ['gajjala', 'gajjala_audited', 'gajjala_1m'];
/** 🅰️ Gajjala's A+ (2026-12-13, ptag spec §3.3) — Ajay: "Next to Gajjala's watch gajjala A+ and need to sort it by activity
 *  again on previous day..". GajjalaBoard locked to the off-strip past_aplus sub. NOT in GAJJALA_TABS (five tests pin the
 *  three); it joins GG_FAMILY_TABS / GG_WIDE_TABS and has its own border rule in tabSearch. */
export const GG_APLUS_TAB: CmTab = 'gajjala_aplus';
/** 🎓 Stock Fessor (2026-12-13, stockfessor spec §3.8) — Ajay: "Look at his setup as a standalone but tag the card with
 *  Stockfessor or something in A+ for me to distinguish". GajjalaBoard locked to the off-strip stockfessor sub. NOT in
 *  GAJJALA_TABS (five tests pin the three) and NOT in GG_FAMILY_TABS (🔴 outside GG, the 🥇 Luk rule — rev 5 Q17); it joins
 *  GG_WIDE_TABS (layout) and has its own border rule in tabSearch (the 🅰️ precedent). */
export const SF_TAB: CmTab = 'stockfessor';
/** 🚩 The whole Gajjala family on the page (Ajay 2026-11-28, on the 🎬 Replays head: "remove these enterable and
 *  rules things from Gajjalas"): the three GajjalaBoard pages above + 👀 Watch + 🎬 Replays (his replays and the 📚
 *  Playbook learning). DISPLAY ONLY: on these tabs the page draws neither the house ℹ️ Rules pair (🧨 explosive +
 *  🩳 short interest) nor the 🎯 Enterable bar, and the 🎯 filter is inert there (never hides a row) whatever
 *  `?show=` says — the stored choice is left alone for every other tab. GAJJALA_TABS stays the three border-rule
 *  pages; 🥇 Luk is NOT in the family. */
export const GG_FAMILY_TABS: ReadonlyArray<CmTab> = [...GAJJALA_TABS, 'gajjala_watch', GG_APLUS_TAB, 'replays'];
export const isGgFamilyTab = (t: string | null | undefined): boolean =>
  !!t && (GG_FAMILY_TABS as ReadonlyArray<string>).includes(t);
/** 🖥 The tabs whose page drops the 1500px cap (Ajay 2026-11-29, on 🚩 Bull Flag on his new wide monitor: "so much free space
 *  is left of the Watch list is good but not this"): 👀 Watch (since 2026-11-15) + the three GajjalaBoard pages. 🎬 Replays
 *  keeps the capped page (its pinned negative). Layout only. */
export const GG_WIDE_TABS: ReadonlyArray<CmTab> = ['gajjala_watch', ...GAJJALA_TABS, GG_APLUS_TAB, SF_TAB];   // 🅰️ 2026-12-13: the A+ page is a GajjalaBoard page · 🎓 2026-12-13: so is the Stock Fessor page (layout only — NOT in GG_FAMILY_TABS)
export const isGgWideTab = (t: string | null | undefined): boolean =>
  !!t && (GG_WIDE_TABS as ReadonlyArray<string>).includes(t);
/** ⇄ 2026-12-07 — the tabs whose cards may draw the TV-style chart: every Gajjala page that is not retired
 *  (gajjala, gajjala_audited, gajjala_watch). Never gajjala_1m, never Luk, never Replays. A FUNCTION (hoisted), so it
 *  never reads RETIRED_CM_TABS before that const is initialised. */
export function isTvcTab(t: string | null | undefined): boolean {
  // 🎓 2026-12-13: Stock Fessor joins GG_WIDE_TABS for the page width only (stockfessor spec §3.8 "layout") — 🔴 outside GG,
  // like 🥇 Luk, so it does not join the TV-style chart scope.
  return isGgWideTab(t) && !isRetiredTab(t as CmTab) && t !== SF_TAB;
}
/** 🥇 The params Luk's reads with its own meanings (2026-11-01) — imported from lib/luk (types only flow back).
 *  2026-11-02: + the 🏁 ✅ / ❌ category chip and the ✅ wins-first chip (`cat`, `sort`) — Luk's 🏁 now draws 🚩's
 *  chips; carried across they would filter / reorder another board.
 *  2026-12-22: + the 🏁 side picker (`side`, luk shorts spec §3.8) — Luk's own meaning, never carried across. */
export const LUK_OWN_PARAMS: ReadonlyArray<string> = [LUK_SUB_PARAM, LUK_SPAN_PARAM, LUK_CAT_PARAM, LUK_SORT_PARAM, LUK_SIDE_PARAM];
const isGajjalaTab = (t: string | null): boolean => !!t && (GAJJALA_TABS as ReadonlyArray<string>).includes(t);

/** True for the ONE click the strip handles itself: an unmodified primary
 *  button. Every other click — ⌘ (mac), Ctrl (windows/linux), ⇧ (new window),
 *  ⌥ (download), the middle button — belongs to the BROWSER, which already
 *  knows how to open an `href` in a new tab. Intercepting any of them is how a
 *  "link" ends up behaving like a button again. */
export function isPlainLeftClick(e: {
  button: number; metaKey: boolean; ctrlKey: boolean; shiftKey: boolean; altKey: boolean;
}): boolean {
  return e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
}

/* ── ICT tab (Ajay 2026-09-03) ────────────────────────────────────────────── */

/** Where the rules come from — Ajay's own spec plus this walkthrough. The
 *  timestamps are the ones cited in backend/ict/ for each rule; the backend
 *  echoes the same URL in the board's `source`, this copy is for the blurb
 *  link when the board has not loaded yet. */
export const ICT_SOURCE = {
  label: 'Jesse Rogers',
  url: 'https://www.youtube.com/watch?v=Q7Ryv1M7CvI',
  timestamps: [
    { at: '02:39', rule: 'manipulation = a sweep with no displacement' },
    { at: '03:57', rule: 'stacked consolidations on the way to a higher-timeframe FVG' },
    { at: '05:30', rule: 'Power of 3 — accumulation range first, then the manipulation below it' },
  ],
} as const;

export type IctBias = 'all' | 'bullish' | 'bearish';
export type IctMicro = '60m' | '15m';

/** Server defaults — kept OUT of the query string when unchanged so the
 *  common URL stays clean and one cache key serves the default board. */
export const DEFAULT_ICT_BIAS: IctBias = 'all';
export const DEFAULT_ICT_MICRO: IctMicro = '60m';

export const ICT_BIASES: { key: IctBias; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'bullish', label: 'Bullish' },
  { key: 'bearish', label: 'Bearish' },
];

/** The trigger timeframe. 60m is the video's "micro" clock; 15m is offered
 *  because the same frame_for() resample serves it — nothing else changes. */
export const ICT_MICROS: { key: IctMicro; label: string }[] = [
  { key: '60m', label: '60m' },
  { key: '15m', label: '15m' },
];

/* ── room floor (Ajay 2026-09-05) ─────────────────────────────────────────── */

/** The two boards the floor applies to. Their tiles are demand arrivals; a
 *  tile 0.3% under a supply band (TRU, 2026-09-05) is not one worth showing.
 *  The other tabs have no room read and never receive the param. */
export const ROOM_TABS: CmTab[] = ['zones', 'deep_demand', 'quick_bounce', 'breaking'];

/** Frontend mirror of ALERT_MIN_ROOM_PCT (backend/supply_demand/alert_gates.py,
 *  owner setting) — the phone's gate and now the demand boards' floor. Same
 *  constant as lib/bounceRoom.ts ROOM_MIN_PCT; re-declared here so this file
 *  stays dependency-free (it is imported by the chart primitives). */
export const DEFAULT_MIN_ROOM = 5;

/** `?room=` → the floor. Two values only: `any` (or `0`) turns it off, every
 *  other value — including a typed number Ajay never chose — is the floor. */
export function parseMinRoom(raw: string | null | undefined): 5 | 0 {
  if (raw === 'any' || raw === '0') return 0;
  return DEFAULT_MIN_ROOM;
}

/* ── 🩹 Deep Demand arrival level (Ajay 2026-09-16: "can you do level 4 and
 *     give me filters for that") ──────────────────────────────────────────── */

/** The arrival levels the SERVED window can express. Price is standing in the
 *  2nd, 3rd or 4th demand band; anything deeper is not a policy choice, it is
 *  arithmetic — the board is served `price_zones.nearest_first(...)[:4]`, so at
 *  most three bands can sit above the arrival band (backend mirror:
 *  deep_demand.MAX_LEVELS_BROKEN = PZ.MAX_ZONES_PER_SIDE - 1).
 *
 *  It is a FILTER, never an ordering: depth is unmeasured (the 2026-09-16
 *  band-structure study read `no_signal` on the adjacent claim), so a 4th-level
 *  name must never outrank a closer 2nd-level one. */
export const DEEP_LEVELS: readonly number[] = [2, 3, 4];

/** The ordinal the chips and the tile badges say. Read from here rather than
 *  built with a suffix rule, so "1st/2nd/3rd" is worded once. */
export const DEEP_LEVEL_LABEL: Record<number, string> = { 2: '2nd', 3: '3rd', 4: '4th' };

/** The AMD / Keltner grades in Ajay's vocabulary (2026-09-17).
 *
 *  The KEYS stay the backend's (`turning_bullish.AMD_GRADES` /
 *  `KELTNER_GRADES`) so a label can never become a second definition of a
 *  grade; only the wording is ours. A grade the server adds that this map has
 *  not caught up with renders as its own key rather than vanishing from the
 *  filter — a missing chip would hide names, which is the one thing a filter
 *  must never do quietly. */
export const AMD_GRADE_LABEL: Record<string, string> = {
  raided: '\u{1F300} Manipulated',
  basing: '\u{1F7E6} Accumulating',
  marked_up: '\u{1F4C8} Distributed',
  failed: '\u2717 Base failed',
  stale: '\u23F3 Stale raid',
  breaking_up: '\u2197 Breaking up',
  coiled_up: '\u{1FA22} Coiled',
  upper_half: '\u25B2 Upper half',
  lower_half: '\u25BC Lower half',
};

/** The AMD cycle IN FLIGHT (2026-09-17) — where a name is against its base
 *  edge RIGHT NOW, before tonight's close confirms anything.
 *
 *  Ajay: "Today its not granular we do not show potentially or in the flight
 *  mani pulation i wanna see those". The stored detector only fires on a
 *  COMPLETE raid, so a sweep in progress is invisible until the sweep re-runs.
 *  Keys are the backend's `AMD_FLIGHT_STATES`; only the wording is ours. */
export const AMD_FLIGHT_LABEL: Record<string, string> = {
  sweeping: '\u{1F53B} Sweeping now',
  reclaimed: '\u{1F504} Reclaimed today',
  holding: '\u{1F6E1}\uFE0F Holding the edge',
};

/** The flight states a URL asks for. Same fail-open rule as the grades. */
export function parseFlight(raw: string | null | undefined): Set<string> {
  const out = new Set<string>();
  for (const part of String(raw || '').split(',')) {
    const k = part.trim().toLowerCase();
    if (k) out.add(k);
  }
  return out;
}

/** The `flight=` value for a selection, or null when every state is on (which
 *  is the same board as no filter, so it must not ride). */
export function flightParam(sel: Set<string>, all?: string[]): string | null {
  if (!sel.size) return null;
  if (all && all.length && all.every((g) => sel.has(g))) return null;
  return Array.from(sel).sort().join(',');
}

/** What the live read COVERED and what it could not read (2026-09-21, Ajay:
 *  "These chips are not working" — a pre-market screenshot where two chips
 *  carried numbers built from an aggregate that had not started yet).
 *
 *  Every textual field is the server's: `reason` / `reason_line` / `note` are
 *  printed as they arrive. `unknowable` is the server's list of the states it
 *  could NOT read this request, so the page dims those chips without owning a
 *  rule about when that happens. Absent block = nothing changed: the counts
 *  render exactly as they always have. */
export type CmFlightScope = {
  /** Pool rows the live read covered (the whole grade set, not this page). */
  counted?: number;
  /** Pool rows that got a served state — the sum of `flight_counts`. */
  priced?: number;
  /** counted - priced: no live row, no print, or no base. */
  no_print?: number;
  /** Priced rows the server could not place against their base edge. */
  no_session_low?: number;
  /** ISO date the day low belongs to, or null when no priced row had one. */
  low_session?: string | null;
  /** The states this request could not read — chips to dim, from the server. */
  unknowable?: string[];
  /** The server's sentence for WHY, or null when there is nothing to say. */
  reason?: string | null;
  /** The same sentence carrying the counts — already composed server-side, so
   *  the page never builds a count line of its own. Null = fall back to
   *  `reason`; both null = dim the chip and say nothing. */
  reason_line?: string | null;
  grades?: string[];
  /** What the live counts cost, from the backend's measured constant. */
  note?: string | null;
};

/** One in-flight chip's read: the served count, whether the server says this
 *  state is unreadable right now, and the served line to hover.
 *
 *  NO coercion (a `Number(` here would turn an absent key into 0 — a chip
 *  reading `· 0` is a claim that nothing is in that state, which is the exact
 *  lie Ajay reported) and NO composition: an unreadable chip's title is the
 *  server's `reason_line`, or its `reason`, or nothing at all. */
export function flightChip(
  b: Pick<CmBoard, 'flight_counts' | 'flight_scope'>,
  k: string,
): { count: number | null; unknowable: boolean; title: string | null } {
  const count = b.flight_counts?.[k] ?? null;
  const unknowable = (b.flight_scope?.unknowable ?? []).includes(k);
  const title = unknowable
    ? (b.flight_scope?.reason_line ?? b.flight_scope?.reason ?? null)
    : null;
  return { count, unknowable, title };
}

/** The line under a chip click while the board it asked for is still coming
 *  (Ajay 2026-09-21: a chip click looked dead for ~60 s). It names what was
 *  ASKED for, from the same label maps the chips render — never a count, which
 *  only the answer can carry. Nothing selected is still a request: the board. */
export function fetchingLabel(gradeSel: Set<string>, flightSel: Set<string>): string {
  const parts = [
    ...Array.from(gradeSel).sort().map((g) => AMD_GRADE_LABEL[g] ?? g),
    ...Array.from(flightSel).sort().map((k) => AMD_FLIGHT_LABEL[k] ?? k),
  ];
  return `Fetching ${parts.join(' · ') || 'the board'}…`;
}

/** `?levels=` → the selected arrival levels. FAILS OPEN exactly like the
 *  backend's `deep_demand.parse_levels`: empty, `all`, garbage, a level outside
 *  the window, or a spec that selects nothing all mean EVERY level. A filter
 *  that can silently serve an empty board is a filter that eats the tab. */
export function parseLevels(raw: string | null | undefined): Set<number> {
  const all = new Set<number>(DEEP_LEVELS);
  const v = (raw || '').trim().toLowerCase();
  if (!v || v === 'all') return all;
  const picked = new Set<number>();
  for (const part of v.split(',')) {
    const n = Number(part.trim());
    if (Number.isInteger(n) && DEEP_LEVELS.includes(n)) picked.add(n);
  }
  return picked.size ? picked : all;
}

/** The selection as the wire/URL value, normalised ascending — `null` when it
 *  is every level, which is the DEFAULT and therefore written nowhere (same
 *  rule `phase` and `room` follow, so a plain tab URL stays clean). Selecting
 *  none is meaningless and normalises to null too, so the page can never ask
 *  for an empty board. */
export function levelsParam(sel: Iterable<number>): string | null {
  const want = new Set<number>(sel);
  const picked = DEEP_LEVELS.filter((n) => want.has(n));
  if (!picked.length || picked.length === DEEP_LEVELS.length) return null;
  return picked.join(',');
}

/* ── 🎯 Un-hide by reason (Ajay 2026-09-17: "Can you give me a toggle for the
 *     room too? I am not seeing all stocks on the selected filter due to this
 *     now") ──────────────────────────────────────────────────────────────────
 *
 * A VIEW filter over the SERVED verdict, and nothing else. The codes are the
 * backend's own `enterable.reasons` entries; this file never holds a list of
 * them, because a list here would be a second definition of a reason.
 *
 * It is NOT the `?room=` floor. That one runs on the SERVER (drop_low_room,
 * ROOM_TABS) and decides which tiles are returned at all; this one decides
 * which of the returned tiles are drawn. On a ROOM_TABS tab both have to be
 * relaxed to see every room-blocked name. */
export const UNHIDE_PARAM = 'unhide';

/** `?unhide=` → the served reason codes this view un-hides.
 *
 *  FAILS CLOSED (empty) on empty or garbage input — the opposite of
 *  `parseLevels`, deliberately: an un-hide ADDS BLOCKED rows to his view, so an
 *  unreadable URL must land on the shipped filter, never on "show everything".
 *  No allow-list: the codes come from the payload, and a token no row carries
 *  is simply inert. Never throws. */
export function parseUnhide(raw: string | null | undefined): Set<string> {
  const out = new Set<string>();
  for (const part of String(raw || '').split(',')) {
    const k = part.trim().toLowerCase();
    if (/^[a-z0-9_]{1,40}$/.test(k)) out.add(k);
  }
  return out;
}

/** The selection as the URL value, deduped and sorted ascending. `null` when
 *  empty — that is the DEFAULT and is therefore written nowhere, the same rule
 *  `phase`, `room` and `levels` follow. */
export function unhideParam(sel: Iterable<string>): string | null {
  const picked = Array.from(new Set(Array.from(sel, (c) => String(c).trim().toLowerCase())))
    .filter((c) => /^[a-z0-9_]{1,40}$/.test(c))
    .sort();
  return picked.length ? picked.join(',') : null;
}

export function parseBias(raw: string | null | undefined): IctBias {
  const v = (raw || '').trim().toLowerCase();
  return v === 'bullish' || v === 'bearish' ? v : DEFAULT_ICT_BIAS;
}

export function parseMicro(raw: string | null | undefined): IctMicro {
  const v = (raw || '').trim().toLowerCase();
  return v === '15m' ? '15m' : DEFAULT_ICT_MICRO;
}

/** Plain-language names for the owner constants the backend echoes in
 *  `params`. Every one of these is a house value — "owner rule, not from the
 *  video" — which is exactly why they are listed under the board instead of
 *  buried in code. Keys are matched case-insensitively so the backend is free
 *  to spell them either way; a key not listed here still renders, by name, so
 *  a new constant can never be hidden by an out-of-date frontend map. */
export const ICT_PARAM_LABELS: Record<string, string> = {
  fractal_window: 'swing point: bars each side (1 = 3-candle fractal)',
  stack_min: 'stacked consolidations: min count',
  atr_period: 'ATR period (the range unit every ATR rule uses)',
  consol_min_bars: 'consolidation: min bars',
  consol_max_atr: 'consolidation: max span (× ATR14)',
  displace_max_atr: 'manipulation: max close-through (× ATR, 0 = must close back above)',
  displace_min_atr: 'displacement: min body (× ATR)',
  confirm_max_bars: 'displacement: within N bars of the sweep',
  mss_fvg_within_bars: 'MSS: new gap within N bars of the close',
  stack_lookback_bars: 'stacked consolidations: bars searched',
  n_swings: 'daily swings kept as key levels',
  tap_lookback: 'tap window (daily sessions)',
  tap_tol_pct: 'tap tolerance (% of level)',
  entry_tol_pct: 'entry: within % of the zone',
  stop_buffer_atr: 'stop buffer under the wick (× micro ATR)',
  micro_max: 'micro runs per scan (cap)',
  budget_sec: 'scan budget (seconds)',
  ict_ttl_sec: 'cache TTL before a background re-scan (seconds)',
  keep_days: 'dated scans kept (days)',
  macro_min_bars: 'daily frame: min bars to read',
  micro_min_bars: 'micro frame: min bars to read',
  macro_fvg_lookback: 'daily gaps: bars searched',
  macro_fvg_keep: 'daily gaps: newest kept',
  liq_window: 'liquidity: avg $ volume window (days)',
  grade_manipulation: 'grade: manipulation found',
  grade_displacement: 'grade: opposite displacement',
  grade_mss: 'grade: market structure shift',
  grade_entry: 'grade: at the entry zone',
};

/** One entry of the backend's `params` list (ict/engine.py params()). */
export type IctParamIn = {
  key?: string | null; value?: unknown; from_video?: boolean | null; note?: string | null;
};

export type IctParamRow = { key: string; label: string; value: string; fromVideo: boolean };

/** `params` → rows for the settings list: known constants first in the
 *  order the rules are applied (levels → tap → consolidation → manipulation →
 *  displacement → entry → plan → ops), then anything unlisted, by name. A
 *  missing or malformed payload gives [] — the list simply does not draw.
 *
 *  Two shapes are accepted. The backend contract is a LIST of
 *  {key, value, from_video, note} — `from_video` is what lets the page keep
 *  the two values the video states (3-candle fractal, "two or more"
 *  consolidations) out of the "not from the video" group. A flat
 *  {key: value} map still works and counts every entry as an owner rule. */
export function ictParamRows(params: CmBoard['params']): IctParamRow[] {
  if (!params || typeof params !== 'object') return [];
  const order = Object.keys(ICT_PARAM_LABELS);
  const rows: IctParamRow[] = [];
  const push = (k: unknown, v: unknown, fromVideo: boolean) => {
    if (v === null || v === undefined) return;
    if (typeof v === 'object') return;                    // nested → not a constant
    const key = typeof k === 'string' ? k.trim() : '';
    if (!key) return;
    const norm = key.toLowerCase();
    rows.push({ key, label: ICT_PARAM_LABELS[norm] || key, value: String(v), fromVideo });
  };
  if (Array.isArray(params)) {
    for (const p of params) {
      if (!p || typeof p !== 'object' || Array.isArray(p)) continue;
      push(p.key, p.value, p.from_video === true);
    }
  } else {
    for (const [k, v] of Object.entries(params)) push(k, v, false);
  }
  rows.sort((a, b) => {
    const ia = order.indexOf(a.key.toLowerCase());
    const ib = order.indexOf(b.key.toLowerCase());
    if (ia >= 0 && ib >= 0) return ia - ib;
    if (ia >= 0) return -1;
    if (ib >= 0) return 1;
    return a.key.localeCompare(b.key);
  });
  return rows;
}

/** Tile legend for the ICT board. Mirrors what chart_maps/board.py ict_tiles
 *  draws and what PatternChart does with each kind: bands by kind, lines by
 *  tone, markers by kind (sweep / bos = small glyphs, buy / sell = candle
 *  tags). Written here rather than in the page so it is a fixed list the
 *  tests can hold to the backend contract. */
export const ICT_LEGEND: { glyph: string; label: string; hint: string }[] = [
  { glyph: '▭', label: 'accumulation', hint: 'the Power-of-3 range the manipulation dips below (grey box)' },
  { glyph: '🟩', label: 'FVG ↑', hint: 'active bullish fair value gap (Low[i+2] > High[i]) — support' },
  { glyph: '🟥', label: 'FVG ↓', hint: 'active bearish fair value gap (High[i+2] < Low[i]) — resistance' },
  { glyph: '▦', label: 'IFVG', hint: 'inverted gap: a candle CLOSED through the far edge, so it flips role (neutral box)' },
  { glyph: '🎯', label: 'entry', hint: 'the IFVG or the new gap — the zone the plan buys / sells in' },
  { glyph: '┈', label: 'key low / key high', hint: 'the daily swing levels the 60m loop is watching' },
  { glyph: '⤵', label: 'MANIP', hint: 'the sweep bar — wick through the level, close back inside (no displacement)' },
  { glyph: '↗', label: 'MSS', hint: 'market structure shift — close past the last opposing swing with a new FVG' },
  { glyph: '▲▼', label: 'IFVG tag', hint: 'the entry bar, tagged under (bullish) or over (bearish) the candle' },
  { glyph: '— —', label: 'STOP / TARGET', hint: 'stop = manipulation extreme ± buffer; target = the next daily swing (external liquidity)' },
];

/** The source line under the ICT board. The backend echoes `source` as
 *  {video, timestamps}; the stamps may arrive as plain strings ("02:39") or as
 *  {at, rule} objects (the ICT_SOURCE.timestamps shape) — both render as the
 *  bare stamps and anything else is dropped rather than printed as
 *  "[object Object]". A missing or non-http video URL falls back to the
 *  frontend copy so the name is always a working link. */
export function ictSource(source: CmBoard['source']): { url: string; stamps: string } {
  const video = source && typeof source === 'object' ? source.video : null;
  const url = typeof video === 'string' && /^https?:\/\//i.test(video.trim())
    ? video.trim() : ICT_SOURCE.url;
  const raw = source && typeof source === 'object' && Array.isArray(source.timestamps)
    ? source.timestamps : [];
  const stamps: string[] = [];
  for (const t of raw) {
    if (typeof t === 'string') { if (t.trim()) stamps.push(t.trim()); continue; }
    if (t && typeof t === 'object' && typeof t.at === 'string' && t.at.trim()) stamps.push(t.at.trim());
  }
  const shown = stamps.length ? stamps : ICT_SOURCE.timestamps.map((t) => t.at);
  return { url, stamps: shown.join(' · ') };
}

/** Deep link to a ticker's SEPA detail page. Default 'supply' (Ajay
 *  2026-09-03: "go Supply and Demand tab in all pages"; was 'setup' since
 *  2026-08-17). SepaCandidate silently falls back to Supply / Demand on an
 *  unknown value, so a typo here is invisible — hence the test.
 *  NOTE: dead at runtime — the live tiles take `href` from the backend
 *  (chart_maps/board.py _href, also defaulting to supply). Kept as the
 *  frontend statement of the same rule; tests only. */
export function sepaHref(symbol: string, tab: 'setup' | 'supply' | 'breakout' = 'supply'): string {
  return `/sepa/${encodeURIComponent((symbol || '').toUpperCase())}?tab=${tab}`;
}

/** Which ledger the Past Winners tab reads. Ajay 2026-08-16: "In the past
 *  winners tab I wanna see the deman zones that were successful as well." */
export type WinnerSource = 'pattern' | 'zone';

export const WINNER_SOURCES: { key: WinnerSource; label: string }[] = [
  { key: 'pattern', label: 'Chart patterns' },
  { key: 'zone', label: 'Demand zones' },
];

export function parseSource(v: string | null | undefined): WinnerSource {
  return v === 'zone' ? 'zone' : 'pattern';
}

/** Matches board.DEFAULT_SORT — the tab's own score (base tightness for VCP,
 *  R:R for demand), NOT a metric. Kept out of the query string when unchanged so
 *  a shared URL stays short and the default stays the default.
 *
 *  Was 'theme' / "🤖 AI sectors (default)" until 2026-08-17, which bundled two
 *  claims into one entry: the theme LEAD is the checkbox, this is the ordering
 *  used when no metric is chosen. Ajay: "Remove default themes checked and AI
 *  sector from drop down". */
export const DEFAULT_SORT = 'default';

/** Matches board.THEMES_FIRST_DEFAULT. The AI-ecosystem lead is now opt-in. */
export const THEMES_FIRST_DEFAULT = false;

/** Matches board.DEFAULT_MIN_TIER — "comfortably tradeable in retail size"
 *  ($10M/day). Ajay 2026-08-17: "we want to make that average turn over is high
 *  for these". A study board that teaches the shape of a $1.5M/day base is
 *  teaching a pattern he cannot actually trade. */
export const DEFAULT_MIN_TIER = 'ok';

/** Matches board.TAB_DEFAULT_MIN_TIER. 🎢 High Beta: Ajay 2026-10-14 (a screenshot of
 *  the Liquidity menu) — "Give me all option and default to all in this please" —
 *  every High-Beta name gets a chart; the $10M floor is one click away. */
export const TAB_DEFAULT_MIN_TIER: Record<string, string> = { high_beta: 'any' };

export function defaultMinTier(tab?: string | null): string {
  return (tab && TAB_DEFAULT_MIN_TIER[tab]) || DEFAULT_MIN_TIER;
}

export function parseTier(raw: string | null | undefined, tab?: string | null): string {
  const v = (raw || '').trim();
  return v || defaultMinTier(tab);
}

/** A sort the backend actually offers, or the default. The board advertises its
 *  own options, so a key retired server-side degrades instead of 404ing. */
export function parseSort(raw: string | null | undefined,
                          offered?: CmSort[] | null): string {
  const v = (raw || '').trim();
  if (!v) return DEFAULT_SORT;
  if (offered && offered.length) {
    return offered.some((o) => o.key === v) ? v : DEFAULT_SORT;
  }
  return v;
}

/** The AMD/Keltner grade chips a URL asks for. Empty / junk -> an empty set,
 *  which the caller normalises to "the server default" (the turning grade
 *  alone) rather than to an empty board. Order is not preserved; the chips
 *  render in the backend's own `grades_all` order. */
export function parseGrades(raw: string | null | undefined): Set<string> {
  const out = new Set<string>();
  for (const part of String(raw || '').split(',')) {
    const k = part.trim().toLowerCase();
    if (k) out.add(k);
  }
  return out;
}

/** The `grades=` value for a selection, or null when it should not ride:
 *  nothing selected (normalise to the default) or everything selected but the
 *  caller passed no universe to compare against. */
export function gradesParam(sel: Set<string>, all?: string[]): string | null {
  if (!sel.size) return null;
  if (all && all.length && all.every((g) => sel.has(g))) return 'all';
  return Array.from(sel).sort().join(',');
}

export function boardQuery(p: {
  tab: CmTab; limit?: number; days?: number;
  universe?: string; themesFirst?: boolean; pattern?: string | null;
  source?: WinnerSource; minerviniOnly?: boolean; sort?: string;
  minTier?: string; gabbarLevel?: string; gabbarTouchingOnly?: boolean;
  phase?: string; target?: string;
  bias?: string; micro?: string;
  minRoom?: number;
  levels?: string;
  grades?: string;
  flight?: string;
  dmFilters?: string;
  dmMode?: string;
  resFilters?: string;
  resMode?: string;
  hbFilters?: string;
  hbMode?: string;
  hbAll?: boolean;
  /** 🎢 2026-10-14 b — the active column's direction; sent only when it
   *  differs from that column's served first (the caller decides). */
  hbDir?: string;
  uvView?: string;
  fallenDepth?: string;
  /** 🕯️ 2026-10-16 — the ticked chips (canonical `dj`) and the body step
   *  (`dj_body`, sent only when it is not the served default). */
  djFilters?: string;
  djBody?: string;
}): string {
  const q = new URLSearchParams({ tab: p.tab });
  // Reaching vs already reached (Ajay 2026-08-31, extended same day to "all
  // the tabs possible"). Demand boards: default reached, only 'approaching'
  // rides on the URL. Lens tabs (undervalue, gabbar): default ALL, so both
  // explicit phases ride. Zones alone takes the level flavour (order_block),
  // on either phase — reached+order_block = IN the block on first touch.
  if ((p.tab === 'zones' || p.tab === 'deep_demand') && p.phase === 'approaching') {
    q.set('phase', 'approaching');
  }
  if ((p.tab === 'undervalue' || p.tab === 'gabbar')
      && (p.phase === 'approaching' || p.phase === 'reached')) {
    q.set('phase', p.phase);
  }
  // 🏷️ Under Value vs peers (Ajay 2026-09-29: "Use the same tab actually").
  // The 💎 view is the server default, so only the peers view rides.
  if (p.tab === 'undervalue' && p.uvView === UV_VIEW_PEERS) q.set(UV_VIEW_PARAM, UV_VIEW_PEERS);
  if (p.tab === 'zones' && p.target === 'order_block') {
    q.set('target', 'order_block');
  }
  // Room floor (Ajay 2026-09-05: "same logic in Demand and deep demand
  // zone ... more room atleast >5%"). Sent EXPLICITLY — 5 and 0 alike — so the
  // request says which floor the board was asked for, and only on the two
  // demand boards; nothing else has a room read. Omitted when the caller did
  // not decide (older call sites), leaving their query byte for byte.
  if (ROOM_TABS.includes(p.tab) && p.minRoom != null && Number.isFinite(p.minRoom)) {
    q.set('min_room', String(p.minRoom));
  }
  // 🩹 Arrival-level filter (Ajay 2026-09-16: "can you do level 4 and give me
  // filters for that"). Deep Demand alone has an arrival level; `all` is the
  // server default and rides nowhere. NOT the gabbar tab's `level` (singular),
  // which is a band-TYPE lens on a different board — two params, two names.
  if (p.tab === 'deep_demand' && p.levels && p.levels !== 'all') {
    q.set('levels', p.levels);
  }
  // 🌀 AMD / Keltner grade filter (Ajay 2026-09-17: "I wanna see all AMD and
  // also filterable AMD"). Only a selection that DIFFERS from the server's
  // default rides — an empty param means "the turning grade only", which is
  // the board this tab has always opened on.
  if ((p.tab === 'amd' || p.tab === 'keltner') && p.grades) {
    q.set('grades', p.grades);
  }
  // 🔻 The live state filter — AMD only, and only when it NARROWS.
  if (p.tab === 'amd' && p.flight) q.set('flight', p.flight);
  // 🏎️ Dual Momentum filter boxes (Ajay 2026-09-29: "Can you add AMD raided
  // and near demand zone and near lower Key level filters to dual momentum
  // please") — only on that tab, only when a box is ticked.
  if (p.tab === 'dual_momentum' && p.dmFilters) q.set(DM_FILTER_PARAM, p.dmFilters);
  // … and how they combine (Ajay 2026-09-29: "How can I see all of these? at
  // the same time?"): ANY is the server default, so only "must match all" rides.
  if (p.tab === 'dual_momentum' && p.dmMode === DM_MODE_ALL) q.set(DM_MODE_PARAM, DM_MODE_ALL);
  // 🛡️ Resiliency boxes (Ajay 2026-09-30: "Can you build me a new tab-
  // Resileincy.") — only on that tab, only when a box is ticked; ANY is the
  // server default, so only "must match all" rides (the DM precedent).
  if (p.tab === 'resiliency' && p.resFilters) q.set(RES_FILTER_PARAM, p.resFilters);
  if (p.tab === 'resiliency' && p.resMode === DM_MODE_ALL) q.set(RES_MODE_PARAM, DM_MODE_ALL);
  // 🎢 High Beta boxes (Ajay 2026-10-14: "give me all 3 categories") — only on
  // that tab, only when a box is ticked; ANY is the server default, so only
  // "must match all" rides; green names (A1) ride only when asked for.
  if (p.tab === 'high_beta' && p.hbFilters) q.set(HB_FILTER_PARAM, p.hbFilters);
  if (p.tab === 'high_beta' && p.hbMode === DM_MODE_ALL) q.set(HB_MODE_PARAM, DM_MODE_ALL);
  if (p.tab === 'high_beta' && p.hbAll === true) q.set(HB_ALL_PARAM, HB_ALL_ON);
  // 🎢 header sorts (Ajay 2026-10-14: "Can you add sort function on the
  // headers …", build "2026-10-14 b") — the direction rides on high_beta only.
  // The Price | Sales view (`hb_view`) is FE-only and NEVER enters a board
  // query: both views print the same served rows.
  if (p.tab === 'high_beta' && p.hbDir) q.set(HB_DIR_PARAM, p.hbDir);
  // 📉 Down 40%+ depth view (Ajay 2026-10-02: "stocks that dropped more than
  // 40% lowers …") — only on that tab, and only when the caller picked a
  // served step that is not the served default (fallen.depthToSend).
  if (p.tab === 'fallen' && p.fallenDepth) q.set(FALLEN_DEPTH_PARAM, p.fallenDepth);
  // 🕯️ Doji Sweep (Ajay 2026-10-16: "Yes, any read; chips narrow") — the chips
  // and the body switch ride on that tab only.
  if (p.tab === 'doji_sweep' && p.djFilters) q.set(DJ_FILTER_PARAM, p.djFilters);
  if (p.tab === 'doji_sweep' && p.djBody) q.set(DJ_BODY_PARAM, p.djBody);
  if (p.limit) q.set('limit', String(p.limit));
  if (p.days) q.set('days', String(p.days));
  // Both demand boards read ONE demand_reentry cache, so the universe
  // choice governs both or the two tabs would describe different scans.
  if ((p.tab === 'zones' || p.tab === 'supply') && p.universe) {
    q.set('universe', p.universe);
  }
  // Gabbar band-type lens (2026-08-25). Only sent when it narrows something —
  // 'all' is the server default and would just noise up the common URL.
  if (p.tab === 'gabbar' && p.gabbarLevel && p.gabbarLevel !== 'all') {
    q.set('level', p.gabbarLevel);
  }
  // Touching-only became the opt-IN (2026-08-27: "just show me all of them
  // there") — only the narrowing value rides on the URL.
  if (p.tab === 'gabbar' && p.gabbarTouchingOnly === true) {
    q.set('touching_only', 'true');
  }
  // ICT (2026-09-03): bias narrows the board to one side of the sweep, micro
  // picks the trigger timeframe. Both are server defaults when omitted, and
  // both are ict-only — the other boards have no sweep side and no second
  // clock, so a leaked param would just split their cache keys.
  if (p.tab === 'ict' && p.bias && p.bias !== DEFAULT_ICT_BIAS) {
    q.set('bias', p.bias);
  }
  if (p.tab === 'ict' && p.micro && p.micro !== DEFAULT_ICT_MICRO) {
    q.set('micro', p.micro);
  }
  // Only sent when it differs from the shared default, so the common URL stays
  // clean. That default flipped to OFF on 2026-08-17, so this now sends `true`
  // rather than `false` — keeping it on `false` would have put the parameter on
  // every request while silently never sending the one that changes anything.
  if (p.themesFirst !== undefined && p.themesFirst !== THEMES_FIRST_DEFAULT) {
    q.set('themes_first', String(p.themesFirst));
  }
  // Sent to the BACKEND on purpose. board._finish ranks and caps before it
  // fetches bars for only the tiles it will show, so sorting in the browser
  // would reorder the ~24 tiles theme priority already chose — "highest
  // volume" would silently mean "highest volume among those 24".
  if (p.sort && p.sort !== DEFAULT_SORT) q.set('sort', p.sort);
  // The tab's own default is the server's too, so it is never sent (🎢 = 'any').
  if (p.minTier && p.minTier !== defaultMinTier(p.tab)) q.set('min_tier', p.minTier);
  // Winners-only params. `pattern` is meaningless for the zone ledger — zone
  // re-entries have no chart-pattern name — so it is dropped there rather than
  // sent and silently ignored.
  if (p.tab === 'winners' && p.source === 'zone') q.set('source', 'zone');
  if (p.tab === 'winners' && p.source !== 'zone' && p.pattern) q.set('pattern', p.pattern);
  if (p.tab === 'winners' && p.source !== 'zone' && p.minerviniOnly) {
    q.set('minervini_only', 'true');
  }
  return q.toString();
}

/* ── chart geometry ───────────────────────────────────────────────────────── */

export type Domain = { lo: number; hi: number };

/** Y-domain over candle highs/lows, widened for nearby bands and lines.
 *
 * The nearness guard is the same idea as zonePlan.chartDomain: a target sitting
 * 40% above the last bar is context, and stretching to it flattens the price
 * action into a streak — which defeats the whole point of a study chart. Only
 * levels within one series-height of the data pull the domain.
 */
export function barDomain(
  bars: CmBar[],
  bands: CmBand[] = [],
  lines: CmLine[] = [],
  padPct = 6,
  curves: CmCurve[] = [],
): Domain {
  const highs = bars.map((b) => b.h).filter((n) => Number.isFinite(n));
  const lows = bars.map((b) => b.l).filter((n) => Number.isFinite(n));
  if (!highs.length || !lows.length) return { lo: 0, hi: 1 };
  let lo = Math.min(...lows);
  let hi = Math.max(...highs);
  const height = hi - lo || 1;

  const stretch = (v: number | null | undefined) => {
    if (v == null || !Number.isFinite(v)) return;
    if (v >= lo - height && v <= hi + height) {
      lo = Math.min(lo, v);
      hi = Math.max(hi, v);
    }
  };
  for (const b of bands) {
    // 📐 A context band (2026-11-23) never moves the price scale — it is drawn only where it falls.
    if (b.ctx) continue;
    stretch(b.lo); stretch(b.hi);
  }
  for (const l of lines) {
    // 🚩👀 A `ctx` GG entry line (2026-12-02) never moves the price scale — the `ctx` band precedent above.
    if (l.ctx) continue;
    stretch(l.price);
  }
  // A curve is drawn across the whole tile, so a channel that runs wider than
  // the candles would be CLIPPED at the top or bottom of the plot without
  // this. Same `stretch` guard as every other overlay: a value more than one
  // chart-height away is an outlier and never squashes the candles to fit it.
  for (const c of curves) {
    // `fit: 'last'` (2026-12-28): only where the line is now may move the scale, never where it was.
    if (c.fit === 'last') stretch((c.values || []).filter((v) => v != null && Number.isFinite(v)).pop());
    else for (const v of c.values || []) stretch(v);
  }

  const pad = ((hi - lo) || hi || 1) * (padPct / 100);
  return { lo: lo - pad, hi: hi + pad };
}

/** Price → SVG y. Inverted (high price = small y). */
export function yFor(price: number, d: Domain, height: number, padY = 8): number {
  const span = d.hi - d.lo || 1e-9;
  const t = (price - d.lo) / span;
  return padY + (1 - t) * (height - 2 * padY);
}

/** 👀 The 9 / 21 EMA in the replay's colours (Gajjala's Watch, 2026-11-15; Ajay: "I need clear distinction or may be
 *  a brighter and thicker 21 EMA and 9 EMA"). 9 EMA yellow, 21 EMA purple, both 2 px — the palette of
 *  eod-audits/replays/replay_gif.py:579 and the line width of replay_video.py:258-260. Drawn by PatternChart only under
 *  `emaStyle="bold"`; every other chart keeps toneColor. Built from lib/emaTrio since 2026-12-28, with the 50 in orange. */
export const EMA_BOLD = Object.fromEntries(EMA_TRIO.map((s) => [s.tone, { color: s.color, width: s.width }])) as
  Readonly<Record<EmaTone, { readonly color: string; readonly width: number }>>;
/** The flat "daily 50 EMA" LEVEL of Luk's cards (`src: "luk_ma"`): the blue it has worn since 2026-12-23. The 50 EMA
 *  CURVE is orange since 2026-12-28, so the two never look alike. */
export const EMA50_LEVEL_COLOR = 'var(--cm-vcp, #2563eb)';
/** 👀 2026-11-16 (Ajay, on the ⤢ full-screen POLA: "they are not very clear as the lines are too thick may be reduce thick
 *  ness and make the bars lil more transparent to be over the EMA lines?"): the bold 9 / 21 go back 3 → 2 px (non-scaling,
 *  so the same at any size) and the candles under `emaStyle="bold"` draw at this opacity, so the lines read over them.
 *  MINE (layout, not a rule) — HIS CALL to move. Every other chart is untouched. */
export const EMA_BOLD_CANDLE_OPACITY = 0.85;
/** 👀 2026-11-16 (Ajay, GP on 1-min: "Also the bars are not very visible here"): 0.55 hid the candles, so the bold candles
 *  go back up to EMA_BOLD_CANDLE_OPACITY (0.85; the lines stay on top) and a bold axis-mode candle body fills this share
 *  of its slot (0.64 elsewhere). MINE (layout) — HIS CALL to move. */
export const EMA_BOLD_CANDLE_BODY = 0.8;
/** 👀 2026-11-16 (Ajay: "the Diamon shapes are too big make them small"): the 9 / 21 cross diamond's half-size under
 *  `emaStyle="bold"` (3.6 elsewhere). MINE (layout). */
export const EMA_BOLD_DIAMOND_R = 2.4;
/** 🕯 2026-11-23 (Ajay, a 👀 Watch tile, 1-min chart on top: "On the 1 mins chart make the bard lil more bright please." ·
 *  "Make them more separted"; his answer: "The candles"). PatternChart `candleLook="1m"` only — the Watch / card-grid / ⤢
 *  Frame passes it for a 1-minute frame and nothing else does, so every other chart is byte-identical.
 *  An extended-hours 1-min candle's opacity (0.7 on every other chart). Look value, MINE — not a rule. */
export const ONE_MIN_EXT_OPACITY = 0.85;
/** 🕯 The 1-min candle colours: a touch brighter than the Watch panel's --positive rgb(38,186,104) / --negative
 *  rgb(235,72,72). The 1-min frames always sit on the dark panel (.ggw-dark) in both page themes. Look values, MINE. */
export const ONE_MIN_CANDLE_UP = 'rgb(46, 214, 120)';
export const ONE_MIN_CANDLE_DN = 'rgb(255, 88, 88)';
/** 🕯 The DEVICE-px gap kept between two neighbouring 1-min candle bodies. Look value, MINE. */
export const ONE_MIN_CANDLE_GAP_PX = 1;
/** 🕯 The 1-min wick width in DEVICE px (non-scaling stroke of ONE_MIN_WICK_PX / dpr css px). Look value, MINE. */
export const ONE_MIN_WICK_PX = 1;
/** 🕯 The screen's device px per css px (window.devicePixelRatio, 2 on his Retina Mac), read at render. Junk — not a
 *  number, not finite, under 1, absent (SSR / jsdom) — → 1. */
export function oneMinDpr(v: unknown): number {
  return typeof v === 'number' && Number.isFinite(v) && v >= 1 ? v : 1;
}
/** 🕯 A 1-min candle body's width, in viewBox units, sized in DEVICE px (verifier 2026-11-23: a Retina slot of ~1.1 css px
 *  is 2.2 device px — room for a 1 device px body and a 1 device px gap that css px could not see). From the slot width
 *  (viewBox units), the svg's css px per viewBox unit and the dpr (oneMinDpr): slotDev = slot × pxPerUnit × dpr; the body
 *  is a WHOLE number of device px = max(1, floor(slotDev − ONE_MIN_CANDLE_GAP_PX)), so with crisp edges every body is the
 *  same width and the gap is ≥ ONE_MIN_CANDLE_GAP_PX device px. A slot under 1 px body + the gap (2 device px) cannot
 *  hold both → null: the caller draws the previous anti-aliased body (0.8 of the slot, EMA_BOLD_CANDLE_BODY) instead of
 *  crisp 1 px bodies that paint over their neighbours. Junk / unmeasured px-per-unit → 1 css px per unit; junk dpr → 1. */
export function oneMinBodyWidth(slotUnits: number, pxPerUnit: number | null | undefined, dpr?: unknown): number | null {
  const k = typeof pxPerUnit === 'number' && Number.isFinite(pxPerUnit) && pxPerUnit > 0 ? pxPerUnit : 1;
  const d = oneMinDpr(dpr);
  const slotDev = Number.isFinite(slotUnits) && slotUnits > 0 ? slotUnits * k * d : 0;
  if (slotDev < 1 + ONE_MIN_CANDLE_GAP_PX) return null;
  return Math.max(1, Math.floor(slotDev - ONE_MIN_CANDLE_GAP_PX)) / (k * d);
}
/** 👀 2026-11-16 (Ajay: "Also cannot tell where the GP ticker is now"): under `emaStyle="bold"` a chart with no served
 *  'now' line gains one at its LAST bar's close — the house dashed now line + its "now 1.42" gutter label. A served
 *  'now' line wins (never two); no bars or a junk close → the lines untouched. Every other chart is untouched. */
export function boldNowLines(lines: CmLine[] | undefined, bars: ReadonlyArray<{ c: number }>,
                             emaStyle: 'bold' | undefined): CmLine[] | undefined {
  if (emaStyle !== 'bold') return lines;
  const last = bars[bars.length - 1];
  if (!last || typeof last.c !== 'number' || !Number.isFinite(last.c) || last.c <= 0) return lines;
  if ((lines || []).some((l) => l.tone === 'now')) return lines;
  return [...(lines || []), { price: last.c, label: 'now', tone: 'now' }];
}

/** The 9 / 21 EMA on EVERY chart in the replay videos' colours (Ajay 2026-11-15: "I need something in the videos you
 *  show different colors yellow for 9 EMA here and its inverted in the app also can you switch its up in the app
 *  please..  Also make the lines a little more thick"). The old app colours were a blue 9 and an amber 21 — the
 *  yellow-ish line was the 21, the reverse of the videos. Now 9 = yellow, 21 = purple (EMA_BOLD's colours) and both
 *  are drawn at EMA_LINE_W on the ordinary charts (was 1.1); the 👀 bold charts went 2 → 3 px, then back to 2 (2026-11-16). */
export const EMA_LINE_W = 2;
/** Opt-in CmCurve.fillTo shade (Antonacci's Keltner band, 2026-12-25). A LOOK value, MINE, not a rule: light enough
 *  that candles and volume read through it in light and dark. */
export const CURVE_FILL_OPACITY = 0.12;

/** 📈 The 👀 Watch VWAP line's width under `emaStyle="bold"` (2026-11-23): thin, solid, non-scaling — drawn over the
 *  candles and under the two bold EMAs. MINE (layout) — HIS CALL #8 to move. */
export const VWAP_LINE_W = 1.25;

/** 👀 A served time axis (Gajjala's Watch, chart_maps/gajjala_watch/build.axis): `slots` minute-grid slots from 04:00
 *  ET to the close, `x[i]` = the slot of served bar i, `shade` = pre-market / after-hours slot spans [from, to), `ticks`
 *  = hourly labels. Display only — the server computes every slot. */
export type CmAxis = {
  slots: number;
  x: number[];
  shade?: { from_slot: number; to_slot: number; kind?: string }[] | null;
  ticks?: { slot: number; label: string }[] | null;
};

/** The served bar nearest a slot (hover snaps to a printed bar, never to an empty slot). -1 with no bars. */
export function nearestAxisBar(slot: number, xs: ReadonlyArray<number>): number {
  let best = -1;
  let gap = Infinity;
  for (let i = 0; i < xs.length; i += 1) {
    const d = Math.abs(xs[i] - slot);
    if (d < gap) { gap = d; best = i; }
  }
  return best;
}

/** Index → SVG x for the centre of bar `i`. */
export function xFor(i: number, n: number, width: number, padR: number): number {
  const w = Math.max(width - padR, 1);
  const bw = w / Math.max(n, 1);
  return i * bw + bw / 2;
}

export function barWidth(n: number, width: number, padR: number): number {
  return Math.max(width - padR, 1) / Math.max(n, 1);
}

/** Clip bands to the visible domain, dropping any that fall outside it, so we
 *  never draw an off-canvas rectangle or a zero-height sliver. */
export function clipBands(bands: CmBand[], d: Domain): CmBand[] {
  const out: CmBand[] = [];
  for (const b of bands) {
    if (!Number.isFinite(b.lo) || !Number.isFinite(b.hi)) continue;
    const lo = Math.max(Math.min(b.lo, b.hi), d.lo);
    const hi = Math.min(Math.max(b.lo, b.hi), d.hi);
    if (hi <= lo) {
      // 📐 [C3] a zero-width CONTEXT band (a sub-$1 daily zone rounded to the cent) inside the view is kept — drawn as
      // one dashed line. Every other `hi <= lo` is dropped as before.
      if (b.ctx && b.lo === b.hi && b.lo >= d.lo && b.lo <= d.hi) out.push({ ...b });
      continue;                                // entirely outside the view
    }
    out.push({ ...b, lo, hi });
  }
  return out;
}

// HIGHER wins: layoutLabels sorts descending and pins anything >= 2 to its
// exact y. `neutral` is the earnings tiles' prior-close reference, so it sits
// at 1 — it may be nudged or dropped when the plan lines need the pixels,
// which is right, because the gap it marks is already written in the stats.
const TONE_PRIORITY: Record<CmLineTone, number> = {
  buy: 3, stop: 3, target: 2, now: 2, neutral: 1,
  // Priority 1 for the study overlays, deliberately. `layoutLabels` hunts the
  // whole chart height for anything >= 2 and DROPS a 1 that cannot fit — which
  // is the behaviour we want here: sixteen study labels must never shove the
  // BUY / STOP / TARGET plan off the chart. The coloured line still draws;
  // only its right-edge text yields.
  amd: 1, fib: 1, meanrev: 1, keltner: 1,
  // The moving averages sit at 1 for the same reason (2026-09-23): three more
  // right-edge labels must never push BUY / STOP / TARGET off the gutter.
  // `layoutLabels` drops a 1 that cannot fit; the coloured LINE still draws,
  // which is the part he asked for — only its text yields.
  ema9: 1, sma20: 1, sma200: 1,
  // 📈 the 50 SMA (2026-12-20) yields like the other MAs.
  sma50: 1,
  // 🚩 his 21 EMA (2026-10-13) yields like the other MAs.
  ema21: 1,
  // His own numbers on his own chart are never dropped for a study label.
  cost: 3, ownstop: 3,
  // 🔑 Key levels (2026-09-25) sit at 1 with the MAs: a key label yields to
  // BUY / STOP / TARGET under pressure; the fuchsia LINE still draws.
  key: 1, key_broken: 1,
  // 📈📐 👀 Watch VWAP + daily zone words (2026-11-23) yield like the MAs.
  vwap: 1, zone_demand: 1, zone_supply: 1,
  // 🎯 POC tracker (2026-11-28): the POC label holds its spot like a target; the two value-area edges yield like the MAs.
  poc: 2, va: 1,
  // 🚩👀 GG entry lines (2026-12-02): his entry plan holds its label like BUY / STOP; a GG level is never dropped (2).
  gg_enter: 3, gg_level: 2,
  // 📍 Pullback lines (2026-12-02, spec pblines rev 5 [C1]): placed LAST — under the MAs' 1 and a quiet label's 0 — so a
  // 📍 label can never move or drop his 9 EMA / 21 EMA / VWAP / zone / GG / BUY / STOP / now labels; it is the one nudged
  // or dropped; the line still draws. layoutLabels only tests `priority >= 2`, so a negative number is safe.
  alt_entry: -1,
  // 🥇 Luk's 50 / 150 EMA (2026-12-23) yield like the other MAs: BUY / STOP keep the gutter.
  ema50: 1, ema150: 1,
};

/** The bands `clipBands` DROPPED — the ones entirely outside the drawn
 *  domain — with which edge they fell off.
 *
 *  `barDomain`'s `stretch` guard ignores any band edge more than one
 *  chart-height from the candles, and `clipBands` then discards it. That is
 *  right for the picture — stretching to a band 6% away flattens the candles
 *  into a streak — but it means the band is simply NOT THERE, and on the
 *  Support tab the served note points straight at it ("The dashed band is the
 *  demand BOARD's band — what … the alert gate and the paper lanes use").
 *  Measured 2026-09-22, NVDA on the 24-hour frame: candles 225.56-229.44,
 *  board demand 212.19-216.82, domain {lo 225.33, hi 229.67} — the rect lands
 *  at y 907→1231 in a 320-high viewBox, entirely off-plot. A reader hunting
 *  the dashed band finds only the solid intraday ones, which is the exact
 *  conflation the two-readings design exists to prevent.
 *
 *  Nothing here decides what to draw; the caller does. PURE. */
export function offDomainBands(
  bands: CmBand[], d: Domain,
): { band: CmBand; side: 'above' | 'below' }[] {
  const out: { band: CmBand; side: 'above' | 'below' }[] = [];
  for (const b of bands) {
    if (!Number.isFinite(b.lo) || !Number.isFinite(b.hi)) continue;
    const lo = Math.min(b.lo, b.hi);
    const hi = Math.max(b.lo, b.hi);
    if (hi <= d.lo) out.push({ band: b, side: 'below' });
    else if (lo >= d.hi) out.push({ band: b, side: 'above' });
  }
  return out;
}

/** Right-edge labels for the plan lines, de-collided. Reuses zonePlan's
 *  layoutLabels so the two chart surfaces cannot drift apart. */
/** The now line's label carries the live price (Ajay 2026-09-08: "add the now
 *  price here please from current market") — "now 4.17", "now · pre 52.41",
 *  "LAST · AH 75.94". Sub-dollar names keep a third decimal. */
export function nowLabelText(label: string, price: number): string {
  const px = pxText(price);
  if (px == null) return label;
  return `${label || 'now'} ${px}`;
}

/** 📋 One price as the card prints it (2026-09-25, the entry ladder): 3 dp
 *  under a dollar, else 2 — the now-line's own rule, now shared so the plan
 *  row and the gutter label can never disagree about a price. `null` for
 *  anything that is not a finite number, so the caller DROPS the item and
 *  "NaN" / "undefined" never reach the card. */
export function pxText(p: unknown): string | null {
  if (typeof p !== 'number' || !Number.isFinite(p)) return null;
  return Math.abs(p) < 1 ? p.toFixed(3) : p.toFixed(2);
}

/** A curve's gutter label — its value at the LAST bar it has one.
 *
 *  The number in the gutter always means "where this overlay is now", which
 *  for a flat level is the level itself and for a bending channel is its
 *  right-hand end. Returned as pseudo-lines so `lineLabels` lays them out in
 *  the same collision pass as everything else: a channel label that overlapped
 *  a stop label would be the 2026-09-08 overlap bug again, on a new family. */
export function curveLabels(curves: CmCurve[] = []): CmLine[] {
  const out: CmLine[] = [];
  for (const c of curves || []) {
    if (c.noLabel) continue;
    const vals = c.values || [];
    for (let i = vals.length - 1; i >= 0; i -= 1) {
      const v = vals[i];
      if (v != null && Number.isFinite(v)) {
        // 📈 VWAP (2026-11-23) prints through the ONE price formatter (3 dp under $1); every other tone as before.
        // An EMA line prints its served number (2026-12-28), so the gutter never differs from the chip under it.
        const n = isEmaTone(c.tone) ? emaLastNumber(c) ?? v : v;
        const txt = c.tone === 'vwap' ? (pxText(v) ?? v.toFixed(2)) : n.toFixed(2);
        out.push({ price: v, tone: c.tone, label: `${c.label} ${txt}`, ...(c.keepLabel ? { keep: true as const } : {}) });
        break;
      }
    }
  }
  return out;
}

export function lineLabels(
  lines: CmLine[], d: Domain, height: number, padY = 8, fontSize = 9.5,
): LabelItem[] {
  const items: LabelItem[] = lines
    .filter((l) => Number.isFinite(l.price) && l.price >= d.lo && l.price <= d.hi)
    .map((l) => ({
      y: yFor(l.price, d, height, padY),
      text: l.tone === 'now' ? nowLabelText(l.label, l.price) : l.label,
      color: lineColor(l),
      bold: l.tone === 'buy' || l.tone === 'cost',
      priority: l.keep ? Math.max(2, TONE_PRIORITY[l.tone] ?? 2) : l.quiet ? 0 : (TONE_PRIORITY[l.tone] ?? 2),
    }));
  // The gap follows the type size: a 10-unit gap under 9.5-unit text let two
  // labels touch, and a plan label that could not fit within maxShift used to
  // be pinned onto its neighbour (Ajay 2026-09-08: "These overlap"). Now it
  // travels further and a pointer leads back to its level.
  const placed = layoutLabels(items, { minGap: fontSize + 2, top: 6, bottom: height - 4, maxShift: 22 });
  if (!lines.some((l) => l.keep)) return placed;
  // Three labels on one spot can come back out of price order (the third goes to the free side). With kept labels the same
  // places are handed out again from the top down by true level, so the stack always reads in price order.
  const ys = placed.map((p) => p.y).sort((a, b) => a - b);
  return [...placed].sort((a, b) => (a.y0 ?? a.y) - (b.y0 ?? b.y)).map((p, i) => ({ ...p, y: ys[i] }));
}

/* ── price axis (2026-08-19) ──────────────────────────────────────────────────
 * Ajay: "can you add the #s to these graphs please?"
 *
 * Until now the ONLY numbers on a tile were the plan-line labels. A demand band
 * could be drawn as a green box with no way to read what price it sat at —
 * which is most of the point on the Support Levels tab, where the band IS the
 * answer.
 *
 * The axis goes in the SAME right gutter the plan labels already use, never
 * over the candles. Ajay 2026-08-18: "they are all clumsy and its hard to look
 * at the bars" — that complaint was about text on the price action, and this
 * must not re-create it.
 */

/** Steps a human reads without thinking, per decade. */
const STEP_MULTS = [1, 2, 2.5, 5];

/** Pick the step whose tick count lands closest to `target`.
 *
 * The naive `niceStep(span / target)` rounds UP through a 5→10 gap, which on a
 * real chart is the difference between a usable scale and a broken one: META
 * over a year spans ~$300, `300/5 = 60` rounds to 100, and the axis came back
 * 600 / 700 / 800 — while price was at 539, so every tick sat above the entire
 * lower half of the chart (measured 2026-08-19). Searching the ladder either
 * side of the estimate picks 50 instead, and the scale covers the candles.
 *
 * Ties go to the LARGER step: fewer gridlines for the same coverage.
 */
function chooseStep(span: number, target: number): number {
  if (!Number.isFinite(span) || span <= 0) return 1;
  const exp = Math.floor(Math.log10(span / Math.max(target, 1)));
  let best = Math.pow(10, exp);
  let bestScore = Infinity;
  for (const e of [exp - 1, exp, exp + 1]) {
    for (const m of STEP_MULTS) {
      const step = m * Math.pow(10, e);
      if (!Number.isFinite(step) || step <= 0) continue;
      const count = Math.floor(span / step);
      if (count < 2 || count > MAX_TICKS) continue;
      const score = Math.abs(count - target);
      if (score < bestScore || (score === bestScore && step > best)) {
        best = step;
        bestScore = score;
      }
    }
  }
  return best;
}

/** Ceiling on gridlines. Past this the chart is graph paper, not a chart. */
const MAX_TICKS = 10;

/** Roughly how many ticks to aim for. Six rather than four because some are
 *  spent on collisions with the plan labels — BRKR at the 1-month zoom lost two
 *  of four that way and the scale stopped being readable. */
const TARGET_TICKS = 6;

/** Decimals needed to print the step EXACTLY, capped at 2.
 *
 * Not derived from the step's magnitude — that was wrong, and wrong in the way
 * that matters. `-floor(log10(2.5))` is 0, so a 2.5 step printed BRKR's
 * gridlines at 52.5 and 57.5 as "53" and "58" (measured 2026-08-19): the number
 * claimed a price the line was not drawn at. An axis that misreports its own
 * position is worse than no axis, because a stop gets placed off it.
 *
 * So: the smallest decimal count that represents the step without rounding.
 * 50 → 0, 2.5 → 1, 0.25 → 2.
 */
export function tickDecimals(step: number): number {
  if (!Number.isFinite(step) || step <= 0) return 2;
  for (let d = 0; d <= 2; d++) {
    const scaled = step * Math.pow(10, d);
    if (Math.abs(scaled - Math.round(scaled)) < 1e-9) return d;
  }
  return 2;
}

export type PriceTick = { price: number; y: number; text: string };

/** Horizontal price ticks across the visible domain.
 *
 * Stepping by index rather than accumulating `p += step` keeps float error out
 * of the label text — otherwise a 0.1 step prints "1.3000000000000003".
 */
export function priceTicks(
  d: Domain, height: number, padY = 8, target = TARGET_TICKS,
): PriceTick[] {
  const span = d.hi - d.lo;
  if (!Number.isFinite(span) || span <= 0 || !Number.isFinite(height)) return [];
  const step = chooseStep(span, target);
  const dp = tickDecimals(step);
  const first = Math.ceil(d.lo / step) * step;
  const out: PriceTick[] = [];
  for (let i = 0; i <= MAX_TICKS * 2; i++) {
    const price = first + i * step;
    if (price > d.hi) break;
    const y = yFor(price, d, height, padY);
    // Keep the top and bottom labels off the chart's own edges, where they
    // would sit half-clipped or collide with the month row.
    if (y < padY + 2 || y > height - padY - 2) continue;
    out.push({ price, y, text: price.toFixed(dp) });
  }
  return out;
}

/** Which ticks may print their NUMBER. The gridline is always drawn.
 *
 * The plan labels win the text: buy / stop / target / now are the decision
 * numbers, and they are more precise than the round tick they sit next to. But
 * suppressing the whole tick left visible holes in an evenly spaced grid —
 * BRKR kept 2 of 4 — which reads as a rendering bug rather than as deference.
 * So the LINE stays and only the number yields; at that height there is still a
 * number on screen, just a better one.
 */
export function dropCollidingTicks(
  ticks: PriceTick[], labels: { y: number }[], minGap = 11,
): PriceTick[] {
  if (!labels?.length) return ticks;
  return ticks.filter((t) => !labels.some((l) => Math.abs(l.y - t.y) < minGap));
}

/* ── right gutter + hover readout (2026-08-19) ────────────────────────────────
 * Ajay, with a screenshot: the META tile rendered "overhead 553" and
 * "support 527." — both cut off at the SVG's right edge. PAD_R was a fixed 62
 * units in a 620-unit viewBox, and "overhead 553.67" needs ~78. The tab that
 * exposed it is the one where the label IS the answer.
 *
 * And: "can you give me same features like hover over prices at the level".
 */

/** Approximate advance width of a string, in viewBox units, without measuring.
 *
 * getComputedTextLength needs a laid-out DOM node, which the geometry layer
 * deliberately does not have — every number on this chart comes from a pure
 * function so it can be tested. Per-class advances for a UI sans are close
 * enough for a gutter that gets clamped anyway.
 */
export function textWidth(text: string, fontSize: number): number {
  let em = 0;
  for (const ch of text || '') {
    // DIGITS FIRST. UI sans faces ship tabular figures by default — every
    // digit carries the same advance so columns of numbers line up — so '1'
    // is NOT a narrow glyph here. Lumping it in with 'il!' under-measured
    // every label holding a 1, which is most stock prices, and let
    // "overhead 151.87" overflow the gutter it had just been widened for.
    if (ch >= '0' && ch <= '9') em += 0.55;
    else if (ch === ' ') em += 0.28;
    else if ('.,:;\'`|'.includes(ch)) em += 0.28;
    else if ('il!'.includes(ch)) em += 0.30;
    else if ('mwMW'.includes(ch)) em += 0.85;
    else if (ch >= 'A' && ch <= 'Z') em += 0.66;
    else em += 0.55;
  }
  return em * fontSize;
}

export const GUTTER_MIN = 56;
export const GUTTER_MAX = 118;

/** Width the right gutter needs so no label is clipped.
 *
 * Dynamic rather than a constant: a board tile labelled "BUY 152.30" should not
 * pay for the Support tab's "overhead 553.67". Clamped at both ends so one
 * pathological label cannot eat the plot.
 */
export function gutterWidth(
  texts: string[], fontSize = 9.5, pad = 12,
): number {
  // `pad` is real breathing room, not decoration. `textWidth` is an ESTIMATE —
  // the actual face, its kerning and the user's zoom all move the true advance
  // — so the margin has to absorb being wrong by a few percent. At pad 8 a
  // deliberately cruder estimate already overflowed the viewBox by 0.4 units,
  // which is exactly the clipped label this function exists to prevent.
  const widest = (texts || []).reduce(
    (m, t) => Math.max(m, textWidth(t, fontSize)), 0);
  return Math.min(GUTTER_MAX, Math.max(GUTTER_MIN, Math.ceil(widest + pad)));
}

/** Inverse of `yFor` — the price at a pixel row. Used by the hover crosshair. */
export function priceAt(y: number, d: Domain, height: number, padY = 8): number {
  const usable = height - 2 * padY || 1;
  const t = 1 - (y - padY) / usable;
  return d.lo + t * (d.hi - d.lo);
}

/** Inverse of `xFor` — which bar sits under a pixel column, clamped to the
 *  series so a cursor in the gutter still reads the last bar rather than
 *  falling off the end. */
export function barIndexAt(
  x: number, n: number, width: number, padR: number,
): number {
  if (!n) return -1;
  const w = Math.max(width - padR, 1);
  const bw = w / n;
  return Math.min(n - 1, Math.max(0, Math.floor(x / bw)));
}

/** The band a price falls inside, if any. Hovering a zone should name it —
 *  that is the "hover over prices at the level" ask. */
export function bandAt(price: number, bands: CmBand[]): CmBand | null {
  if (!Number.isFinite(price)) return null;
  for (const b of bands || []) {
    const lo = Math.min(b.lo, b.hi);
    const hi = Math.max(b.lo, b.hi);
    if (price >= lo && price <= hi) return b;
  }
  return null;
}

/** Compact volume — 12.4M, 903K. A raw 18011648 in a tooltip is unreadable. */
export function shortVol(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v) || v < 0) return '—';
  if (v >= 1e9) return `${(v / 1e9).toFixed(1)}B`;
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (v >= 1e3) return `${Math.round(v / 1e3)}K`;
  return String(Math.round(v));
}

/** Keep a tooltip box inside the chart, flipping it rather than clipping it.
 *  A readout that runs off the right edge is the same defect as the labels
 *  this change was opened to fix. */
export function tooltipPos(
  x: number, y: number, boxW: number, boxH: number,
  width: number, height: number, gap = 10,
): { x: number; y: number } {
  const px = x + gap + boxW > width ? Math.max(2, x - gap - boxW) : x + gap;
  const py = Math.min(Math.max(2, y - boxH / 2), Math.max(2, height - boxH - 2));
  return { x: px, y: py };
}

/** 🕐 2026-11-27 (spec sicheck §3.6 D1; the volume check: "Our chart stamps each bar with its END time, and every
 *  other chart … stamps it with its START"): the bar size, in minutes, of a served Gajjala frame — '1m' 1, '5m' 5,
 *  '15m' 15; any other frame (a daily tile, junk, absent) → null = no range. */
export function tfBarMin(tf: unknown): number | null {
  return tf === '1m' ? 1 : tf === '5m' ? 5 : tf === '15m' ? 15 : null;
}

/** The minute-of-day stamp `YYYY-MM-DD HH:MM` (nothing before or after). A date-only stamp never matches. */
const BAR_STAMP_RE = /^(\d{4}-\d{2}-\d{2}) ([01]\d|2[0-3]):([0-5]\d)$/;
const MIN_PER_DAY = 24 * 60;
const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

/** 🕐 The clock range a bar covers, `HH:MM–HH:MM`: the stored stamp is the bar's END, so the start is the stamp minus
 *  `barMin` minutes (wrapping past midnight — the date shown stays the stamp's). A stamp that is not
 *  `YYYY-MM-DD HH:MM`, or a `barMin` that is not a positive whole number → null (no range). Display only: the stored
 *  stamp, the clock axis, the detectors and the ledgers are untouched. */
export function barRange(t: unknown, barMin: unknown): string | null {
  if (typeof t !== 'string' || typeof barMin !== 'number' || !Number.isInteger(barMin) || barMin <= 0) return null;
  const m = BAR_STAMP_RE.exec(t);
  if (!m) return null;
  const end = Number(m[2]) * 60 + Number(m[3]);
  const start = (((end - barMin) % MIN_PER_DAY) + MIN_PER_DAY) % MIN_PER_DAY;
  return `${hhmm(start)}–${hhmm(end)}`;
}

/** The hover box's width without a range (today's, unchanged), its text size and its left text inset — the values
 *  PatternChart drew with before 2026-11-27, named here so the widened box is derived from them, never retyped. */
export const HOVER_TIP_W = 104;
export const HOVER_FONT_SIZE = 8.6;
export const HOVER_TEXT_INSET = 6;

/** 🕐 The hover box's width: exactly HOVER_TIP_W unless line 1 is longer than today's line 1 for the same bar (only a
 *  range makes it so), then wide enough for that line with HOVER_TEXT_INSET on both sides — never narrower. */
export function hoverTipWidth(bar: CmBar | null | undefined, barMin?: number): number {
  const lines = hoverLines(bar, barMin);
  if (!lines.length) return HOVER_TIP_W;
  const today = hoverLines(bar)[0];
  if (lines[0].length <= today.length) return HOVER_TIP_W;
  return Math.max(HOVER_TIP_W, Math.ceil(textWidth(lines[0], HOVER_FONT_SIZE) + 2 * HOVER_TEXT_INSET));
}

/** The lines of the hover readout for one bar. Pure so the text is testable.
 *  🕐 `barMin` (2026-11-27, the Gajjala board and Watch only): line 1 prints the bar's clock RANGE
 *  (`2026-11-27 08:05–08:10`) when barRange gives one; otherwise line 1 is exactly what it was. Lines 2–4 never change. */
export function hoverLines(bar: CmBar | null | undefined, barMin?: number): string[] {
  if (!bar) return [];
  const f = (n: number) => (Number.isFinite(n) ? n.toFixed(2) : '—');
  // The extended-hours bar carries the AH / pre-market print as its close and
  // widened high/low (prices.with_today_bar); say so, or the readout claims an
  // official close the session never printed (2026-09-14).
  const tape = bar.s === 'ah' ? ' · AH' : bar.s === 'pre' ? ' · pre'
    // 'forming' (2026-09-23) is the INCOMPLETE weekly/monthly bar on
    // the 📐 EMA-frames tab. The tile says so in four places, but the
    // hover readout is the one surface that prints its OHLC as numbers —
    // and three weeks of September under a finished-looking close is
    // exactly the kind of number this app has been burned by twice.
    : bar.s === 'forming' ? ' · forming'
    // 🌙 2026-12-06 (spec overnight §3.4): an overnight bar on 👀 Gajjala's Watch (20:00–04:00 ET, display only).
    : bar.s === GGW_NIGHT_FLAG ? ' · 🌙 overnight' : '';
  const range = barMin === undefined ? null : barRange(bar.t, barMin);
  return [
    range ? `${bar.t.slice(0, 10)} ${range}${tape}` : `${bar.t}${tape}`,
    `O ${f(bar.o)}   H ${f(bar.h)}`,
    `L ${f(bar.l)}   C ${f(bar.c)}`,
    `Vol ${shortVol(bar.v)}`,
  ];
}

export function toneColor(tone: CmLineTone): string {
  if (tone === 'buy') return 'var(--positive, #22c55e)';
  if (tone === 'stop') return 'var(--negative, #ef4444)';
  if (tone === 'target') return 'var(--gold, #c9a227)';
  // The 2026-09-12 study overlays. They shipped WITHOUT these and every one of
  // them fell through to the muted grey below — drawn, but the same colour as
  // the grid, which is why Ajay reported "Non of these are showing up".
  // Each colour is the one its checkbox shows in the ledger, so the swatch and
  // the line agree.
  if (tone === 'amd') return 'var(--cm-violet, #8b5cf6)';
  if (tone === 'fib') return 'var(--cm-teal, #14b8a6)';
  if (tone === 'meanrev') return 'var(--cm-slate, #64748b)';
  if (tone === 'keltner') return 'var(--cm-amberlt, #f59e0b)';
  // The now line draws in the ink its legend swatch shows (it fell to the
  // grid grey below, so the swatch and the line disagreed — 2026-09-14).
  if (tone === 'now') return 'var(--ink, #e7e7e7)';
  // 📁 My holdings: his cost in the position pink, his typed stop in the
  // info blue — neither borrows a plan tone, so a "STOP" the engine drew and
  // the stop HE set can never look like the same line.
  if (tone === 'cost') return 'var(--cm-pink, #ec4899)';
  if (tone === 'ownstop') return 'var(--info, #38bdf8)';
  // The three moving averages (2026-09-23). Each colour is the one its
  // checkbox shows in the ledger, so the swatch and the line agree — the
  // 2026-09-12 bug ("Non of these are showing up") was exactly this list
  // missing its cases and every new tone falling through to the grid grey.
  // All three are existing variables with existing fallbacks in this app; no
  // new hex is invented here.
  // 2026-11-15 (his word): the 9 EMA is YELLOW like the replay videos — was blue (--cm-vcp).
  if (tone === 'ema9') return EMA_BOLD.ema9.color;
  if (tone === 'sma20') return 'var(--cm-mint, #6ee7b7)';
  if (tone === 'sma200') return 'var(--gold, #c9a227)';
  // 📈 Golden Cross 50 SMA (2026-12-20): an existing token, the same its checkbox swatch shows — no new hex. That blue
  // was the 9 EMA's until 2026-11-15; which blue the 50 wears is HIS CALL 7 of the golden_cross spec.
  if (tone === 'sma50') return 'var(--cm-vcp, #2563eb)';
  // 🚩 Gajjala's 21 EMA: PURPLE like the replay videos (2026-11-15, his word) — was amber, which read as the videos' 9.
  if (tone === 'ema21') return EMA_BOLD.ema21.color;
  // 🔑 Key levels (2026-09-25): the bright fuchsia he asked for ("give it a
  // brigh color"), the same token its checkbox swatch shows. Broken or not,
  // one colour — the dash is what says "through it".
  if (tone === 'key' || tone === 'key_broken') return 'var(--cm-key, #d946ef)';
  // 📈📐 👀 Watch (2026-11-23): VWAP in the info blue (never on a chart with `ownstop` / `fvg_demand` — HIS CALL #8);
  // the daily zone words in the board bands' own green / red.
  if (tone === 'vwap') return 'var(--info, #38bdf8)';
  if (tone === 'zone_demand') return 'var(--positive, #22c55e)';
  if (tone === 'zone_supply') return 'var(--negative, #ef4444)';
  // 🎯 POC tracker (2026-11-28): POC in the Tape tab's POC blue (TapePanel's POC tile), the value-area edges in slate.
  if (tone === 'poc') return 'var(--info, #38bdf8)';
  if (tone === 'va') return 'var(--cm-slate, #64748b)';
  // 🚩👀 GG entry lines (2026-12-02): his entry plan in the BUY green; a GG level in the muted grey by its OWN case — a
  // decision, not the fall-through below. Existing variables, no new hex.
  if (tone === 'gg_enter') return 'var(--positive, #22c55e)';
  if (tone === 'gg_level') return 'var(--text-muted, #94a3b8)';
  // 📍 Pullback lines (2026-12-02, chart_maps/gajjala_watch/pb_lines): the existing teal variable, dashed by lineDash's
  // default. No new hex.
  if (tone === 'alt_entry') return 'var(--cm-teal, #14b8a6)';
  // The 50 EMA CURVE is orange since 2026-12-28 (HIS CALL 6 of the ema-overlay spec); a flat 50 level: `lineColor`.
  if (tone === 'ema50') return EMA_BOLD.ema50.color;
  // 🥇 Luk's 150 EMA (2026-12-23): an existing variable, no new hex. HIS CALL 4 of the luk_charts spec.
  if (tone === 'ema150') return 'var(--cm-pink, #ec4899)';
  return 'var(--text-muted, #94a3b8)';
}

/** A flat line's colour (and its gutter label's). A SERVED 50-EMA level (it carries `src`) keeps its blue; a curve's own
 *  label carries no `src` and wears the curve's colour. Every other line = toneColor. */
export function lineColor(l: Pick<CmLine, 'tone' | 'src'>): string {
  return l.tone === 'ema50' && l.src ? EMA50_LEVEL_COLOR : toneColor(l.tone);
}

/** Sparse x-axis ticks — first bar of each new month, as {i, label}. A dense
 *  daily axis is unreadable at tile size; month boundaries are what you
 *  actually navigate by. */
/** Axis ticks for whichever bars these are: intraday bars (HH:MM stamps)
 *  get session ticks — the date at each new day, 09:30 and 16:00 in between
 *  — so a two-session live chart reads "Sep 1 · 09:30 · 16:00 · Sep 2 …"
 *  instead of a single "Sep". Daily bars keep the month ticks. */
export function timeTicks(bars: CmBar[], max = 8): { i: number; label: string }[] {
  if (!bars.length || (bars[0].t || '').length <= 10) return monthTicks(bars, max);
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const ticks: { i: number; label: string; major: boolean }[] = [];
  let prevDay = '';
  let openTicked = true;
  bars.forEach((b, i) => {
    const day = b.t.slice(0, 10);
    const hm = b.t.slice(11, 16);
    if (day !== prevDay) {
      prevDay = day;
      openTicked = false;
      const m = Number(day.slice(5, 7)); const d = Number(day.slice(8, 10));
      ticks.push({ i, label: `${MON[m - 1] || ''} ${d}`, major: true });
      return;
    }
    // Bars are RIGHT-labelled by the resampler, so no bar is ever stamped
    // exactly 09:30 — the first RTH bar of the day carries 09:35/09:45/10:00.
    // Tick the first bar at or after the bell instead (and, on the live
    // frame, the first bar that is not extended-hours).
    if (!openTicked && hm >= '09:30' && !b.s) {
      openTicked = true;
      ticks.push({ i, label: 'open', major: false });
    } else if (hm === '16:00') {
      ticks.push({ i, label: '16:00', major: false });
    }
  });
  if (ticks.length <= max) return ticks.map(({ i, label }) => ({ i, label }));
  const majors = ticks.filter((t) => t.major);
  const minors = ticks.filter((t) => !t.major);
  // Day boundaries are thinned too when there are more of them than fit —
  // a 47-session hourly frame produced 48 labels smeared along the axis
  // (review 2026-09-02). Minors are dropped first, then majors are stepped.
  if (majors.length >= max) {
    const step = Math.ceil(majors.length / max);
    return majors.filter((_, k) => k % step === 0).map(({ i, label }) => ({ i, label }));
  }
  const room = max - majors.length;
  const step = room > 0 ? Math.ceil(minors.length / room) : 0;
  const kept = step > 0 ? minors.filter((_, k) => k % step === 0) : [];
  return [...majors, ...kept].sort((a, b) => a.i - b.i)
    .map(({ i, label }) => ({ i, label }));
}

export function monthTicks(bars: CmBar[], max = 6): { i: number; label: string }[] {
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const ticks: { i: number; label: string; year: string }[] = [];
  let prev = '';
  bars.forEach((b, i) => {
    const mo = (b.t || '').slice(0, 7);
    if (mo && mo !== prev) {
      prev = mo;
      const m = Number(mo.slice(5, 7));
      if (m >= 1 && m <= 12) ticks.push({ i, label: MON[m - 1], year: mo.slice(0, 4) });
    }
  });
  const shown = ticks.length <= max
    ? ticks
    : ticks.filter((_, i) => i % Math.ceil(ticks.length / max) === 0);
  // Years on the SHOWN set, decided after thinning: the first tick and every
  // year change carry theirs ("Aug '25 … Feb '26"). A year-long window reading
  // "Aug Nov Feb May Aug" left which-Aug-is-which to guesswork (Ajay
  // 2026-09-01: "add years to the calendar months at the bottom").
  let prevYear = '';
  return shown.map((t) => {
    const label = t.year && t.year !== prevYear
      ? `${t.label} '${t.year.slice(2)}` : t.label;
    prevYear = t.year || prevYear;
    return { i: t.i, label };
  });
}

/** Half a tick label's width per character, in viewBox units: PatternChart's own estimate for keeping a label in the plot. */
export const TICK_HALF_CHAR_W = 2.2;

/** Where a tick label is centred: on its bar, moved right only when it would clip at the left edge. */
export function tickLabelX(x: number, label: string): number {
  return Math.max(x, label.length * TICK_HALF_CHAR_W);
}

/** OPT-IN (the 🧭 strip's phone view, 2026-12-28): daily month ticks without the FIRST one when its label would overlap
 *  the next. A window that opens late in a month puts "Dec '25" on top of "Feb '26" on a 430-unit chart. The next tick
 *  then opens the axis, so it carries its year. Nothing overlapping, or intraday bars → the same array back. */
export function dropCrowdedFirstTick(
  ticks: { i: number; label: string }[], bars: CmBar[], xOf: (i: number) => number,
): { i: number; label: string }[] {
  const [a, b] = ticks;
  if (!a || !b || (bars[0]?.t || '').length > 10) return ticks;
  const gap = tickLabelX(xOf(b.i), b.label) - tickLabelX(xOf(a.i), a.label);
  if (gap >= (a.label.length + b.label.length) * TICK_HALF_CHAR_W) return ticks;
  const year = (bars[b.i]?.t || '').slice(2, 4);
  return [{ i: b.i, label: b.label.includes("'") || !year ? b.label : `${b.label} '${year}` }, ...ticks.slice(2)];
}

/** Index of a dated marker within the bar window, or -1.
 *  Joined by DATE, never by index — the ledger's indices are offsets into the
 *  full cached frame, not into the window drawn here.
 *  2026-11-08: the FULL stamp first — an intraday card's served marker
 *  ("2026-11-06 11:50", the 🚩 / 1-minute / 🧪 / 🥇 A+ tag) never matched the
 *  date-only join, so the tag never drew. A daily key equals its date, so the
 *  daily boards land on the same bar as before. */
export function markerIndex(bars: CmBar[], date: string): number {
  const d = (date || '').slice(0, 10);
  if (!d) return -1;
  const i = bars.findIndex((b) => b.t === date);
  if (i >= 0) return i;
  return bars.findIndex((b) => b.t === d);
}

/* ── formatting ───────────────────────────────────────────────────────────── */

/* Order here mirrors backend THEME_PRIORITY (sepa/universe.py) — Ajay's stated
 * priority, most-wanted first. The board already sorts by it; keeping the same
 * order here means the legend and the tiles tell the same story. */
export const THEME_LABEL: Record<string, string> = {
  space: '🛰 Space',
  quantum: '⚛ Quantum',
  ai_semis: '🔲 AI semis',
  optical: '💡 Optical',
  robotics: '🦾 Robotics',
  ai_infra: '⚡ AI infra',
  nuclear: '☢ Nuclear',
  defense: '🎖 Defense',
  rare_earth: '⛏ Rare earth',
  // 2026-09-11 — the layer under the chip: consumables, test and packaging.
  semi_materials: '🧪 Semi materials',
  // 2026-09-28 — the data layer: databases, warehouses, observability.
  data_infra: '🗄️ Data infra',
};

export function themeLabel(theme: string | null | undefined): string | null {
  if (!theme) return null;
  return THEME_LABEL[theme] || theme.replace(/_/g, ' ');
}

/** One honest line about a pattern's record.
 *
 * Always states the loss side and the sample size. Never compares patterns to
 * each other — their stop brackets differ ~2x, which is exactly the broken
 * comparison the 2026-07-10 pattern audit found. */
export function recordLine(r: CmPatternRecord | null | undefined): string {
  if (!r || !r.n) return 'no resolved observations yet';
  const pct = r.win_pct == null ? '—' : `${r.win_pct}%`;
  return `${r.wins} hit target · ${r.losses} stopped out · ${pct} of ${r.n}`;
}

/** Small-sample guard. Under this many resolved observations a win rate is a
 *  number, not a finding. */
export const MIN_SAMPLE = 20;

export function isThinSample(n: number | null | undefined): boolean {
  return !n || n < MIN_SAMPLE;
}

/* ── scan freshness ───────────────────────────────────────────────────────── */

/** Parse a backend scan timestamp — ISO string (demand `as_of`) or epoch
 *  seconds/ms (older caches) — to epoch ms, or null. */
export function parseScanTs(raw: string | number | null | undefined): number | null {
  if (raw == null) return null;
  if (typeof raw === 'number') {
    if (!Number.isFinite(raw) || raw <= 0) return null;
    return raw < 1e12 ? raw * 1000 : raw;
  }
  const ms = Date.parse(raw);
  return Number.isFinite(ms) ? ms : null;
}

/** "Scanned just now" / "Scanned 4m ago" / "Scanned 3h ago" / "Scanned 2d ago".
 *  Null when the backend sent no timestamp — the stamp then simply doesn't
 *  render; a made-up "just now" is exactly the false reassurance this exists
 *  to prevent (Ajay 2026-08-25: same tiles two days running looked stale, and
 *  the board carried nothing that could prove otherwise). */
export function scanStamp(raw: string | number | null | undefined, nowMs: number): string | null {
  const ts = parseScanTs(raw);
  if (ts == null) return null;
  const sec = Math.max(0, (nowMs - ts) / 1000); // clock skew → clamp, not lie
  if (sec < 90) return 'Scanned just now';
  const min = Math.round(sec / 60);
  if (min < 90) return `Scanned ${min}m ago`;
  const hr = Math.round(min / 60);
  if (hr < 36) return `Scanned ${hr}h ago`;
  return `Scanned ${Math.round(hr / 24)}d ago`;
}

/** "data through Aug 25" — the newest bar date any tile on the board carries.
 *  This is the half a wall-clock stamp can't answer: a scan run five minutes
 *  ago over week-old bars is still stale. Null when no tile has bars. */
export function dataThrough(tiles: { bars?: CmBar[] }[] | null | undefined): string | null {
  let best = '';
  for (const t of tiles || []) {
    const last = t.bars?.[t.bars.length - 1];
    if (last?.t && last.t > best) best = last.t;
  }
  if (!best) return null;
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
    'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const m = Number(best.slice(5, 7));
  const d = Number(best.slice(8, 10));
  if (!(m >= 1 && m <= 12) || !d) return null;
  return `data through ${MON[m - 1]} ${d}`;
}

/** The 🚀 Breaking board's stamp line (2026-09-06) — the same facts the
 *  zone-edge list said above Deep Demand: which pass the cards are, whether
 *  it is live, and the backend's own reason when it is not. The stamp is
 *  already ET with its offset, so the clock is a substring, never a
 *  timezone conversion (same rule as ZoneEdgeBoard.hhmm). */
/** The lid-break study line under the \u{1F680} Breaking pass line (2026-09-07). Every
 *  rate next to its placebo and n; null when the study has not run yet. */
export function lidBreakStudyText(m: CmLidBreak | null | undefined): string | null {
  if (!m || !m.events) return null;
  const pct = (v: number | null | undefined) => (v == null ? '\u2014' : `${Math.round(v)}%`);
  const n = (v: number | null | undefined) => (v == null ? '' : ` (n=${v})`);
  const parts: string[] = [];
  parts.push(`${m.events} breaks of the last lid across ${m.names ?? '?'} names`);
  parts.push(`${pct(m.hit_52w_21_pct)} reached the prior 52-week high within 21 sessions${n(m.hit_52w_21_n)} vs ${pct(m.placebo_any_21_pct)} from any day / ${pct(m.placebo_up_21_pct)} from any up-day`);
  parts.push(`${pct(m.hit_52w_63_pct)} within 63${n(m.hit_52w_63_n)} vs ${pct(m.placebo_any_63_pct)} / ${pct(m.placebo_up_63_pct)}`);
  if (m.median_days_to_52w_63 != null) parts.push(`median ${m.median_days_to_52w_63} sessions to get there`);
  parts.push(`${pct(m.failed_21_pct)} closed back under the lid within 21`);
  if (m.median_runup_21_pct != null) parts.push(`median best run +${m.median_runup_21_pct}% in 21 / +${m.median_runup_63_pct ?? '\u2014'}% in 63`);
  if (m.proven_hit_52w_21_pct != null || m.single_hit_52w_21_pct != null) {
    parts.push(`proven lids ${pct(m.proven_hit_52w_21_pct)}${n(m.proven_n)} vs single-touch ${pct(m.single_hit_52w_21_pct)}${n(m.single_n)}`);
  }
  if (m.volc_hit_52w_21_pct != null) parts.push(`volume-confirmed breaks ${pct(m.volc_hit_52w_21_pct)}${n(m.volc_n)}`);
  const d = m.dist || {};
  const dparts = Object.keys(d).filter(k => d[k] && d[k]!.pct != null).map(k => `${k} away ${pct(d[k]!.pct)}${n(d[k]!.n)}`);
  if (dparts.length) parts.push(`by distance to that high: ${dparts.join(', ')}`);
  return parts.join(' \u00b7 ');
}

export function breakingPassText(b: Pick<CmBoard, 'pass_as_of' | 'in_session' | 'reason' | 'tape_session'>): string {
  const iso = b.pass_as_of ? String(b.pass_as_of) : '';
  const hhmm = iso.length >= 16 && iso[10] === 'T' ? iso.slice(11, 16) : '';
  const why = b.reason && b.reason !== 'no pass yet' ? b.reason : '';
  if (!hhmm) return why ? `no pass yet today \u2014 ${why}` : 'no pass yet today';
  if (b.in_session && (b.tape_session === 'premarket' || b.tape_session === 'afterhours')) {
    // 2026-09-08: the pass AND the phone run 4:00–20:00 ET (Ajay: "Make phone push also pre and post market").
    const tape = b.tape_session === 'premarket' ? 'pre-market' : 'after-hours';
    return `${tape} pass as of ${hhmm} ET \u00b7 thin tape, pushes on 4:00\u201320:00 ET; these cards refresh every 5`;
  }
  if (b.in_session) return `as of ${hhmm} ET \u00b7 the pass runs every minute in session; these cards refresh every 5`;
  if (why) return `${why} (${hhmm} ET)`;
  return `market closed \u2014 last pass ${hhmm} ET`;
}

/** One line under any board read outside regular hours (2026-09-08): where the
 *  `now` lines came from. Empty in RTH / closed — nothing to explain. */
export function sessionNoteText(session: CmTapeSession | null | undefined): string {
  if (session === 'premarket') return '\u{1F305} pre-market prints: every now line sits on the last pre-market trade (now \u00b7 pre) \u2014 thin tape; phone pushes are on from 4:00 ET';
  if (session === 'afterhours') return '\u{1F319} after-hours prints: every now line sits on the last after-hours trade (now \u00b7 AH) \u2014 thin tape; phone pushes stay on until 20:00 ET';
  return '';
}

/** The tab blurbs fold. Ajay 2026-09-20, on the Bonde tab's 5,000-character
 *  blurb: "Collapse all of this info". The FIRST sentence stays visible as the
 *  headline — it is written to carry the verdict ("MEASURED … INVERTED — read
 *  this before the rules.") — and the rest sits behind the same ▸ fold every
 *  study verdict already uses. The split is on the first sentence end that is
 *  not an abbreviation; a one-sentence blurb has no fold at all. The TEXT in
 *  TAB_META is untouched, so every blurb pin keeps reading the same string. */
const BLURB_ABBREV = /(?:\b(?:e\.g|i\.e|vs|approx|No|St|Inc|Corp|U\.S))$/;
export function splitBlurb(blurb: string): { head: string; rest: string } {
  const text = (blurb || '').trim();
  const re = /[.!?](?=\s+\S)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const before = text.slice(0, m.index);
    if (BLURB_ABBREV.test(before)) continue;
    const head = text.slice(0, m.index + 1).trim();
    const rest = text.slice(m.index + 1).trim();
    return { head, rest };
  }
  return { head: text, rest: '' };
}

/** ⏹ Retired tabs (2026-11-18): hidden from the strip, still routable by `?tab=` so their history pages stay reachable.
 *  Ajay 2026-11-18: "This is good info stop 1 min tab it was a good experiment". Served words say the rest. */
export const RETIRED_CM_TABS: ReadonlyArray<CmTab> = ['gajjala_1m'];
export function isRetiredTab(t: CmTab): boolean { return RETIRED_CM_TABS.includes(t); }
/** 🙈 2026-12-07 — hidden from the strip, NOT retired: "hide the gajjals audited tab.. Not using it". Still routable by
 *  ?tab=; its server pass, nightly audit and alerts row keep running. Not in RETIRED_CM_TABS: "retired" means the server
 *  stopped the page, and the audited pass still runs. */
export const HIDDEN_CM_TABS: ReadonlyArray<CmTab> = ['gajjala_audited'];
export function isHiddenTab(t: CmTab): boolean { return HIDDEN_CM_TABS.includes(t); }
