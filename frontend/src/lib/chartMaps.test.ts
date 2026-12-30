import { EMA_LINE_W, splitBlurb } from './chartMaps';
/* chartMaps — geometry + formatting for the Chart Maps study board.
 *
 * Negatives carry the weight here: empty bar arrays, non-finite prices, bands
 * far off-domain, an unknown tab from a stale deep link, and a marker date
 * that is not in the drawn window. Every one of those reaches this code from
 * real payloads (a delisted ticker, a null plan level, an old bookmark), and
 * each would render either a blank tile or a wrong line without a guard.
 */
import { describe, expect, it } from 'vitest';
import {
  dataThrough, parseScanTs, scanStamp,
  barDomain, barWidth, boardQuery, clipBands, isThinSample, lineLabels, nowLabelText,
  markerIndex, monthTicks, parseSource, parseTab, recordLine, sepaHref,
  THEME_LABEL, themeLabel, WINNER_SOURCES,
  toneColor, xFor, yFor,
  type CmBar, type CmBand, type CmLine, type CmTab,
  DEFAULT_SORT, THEMES_FIRST_DEFAULT, parseSort,
  CM_TABS, DEFAULT_TAB, TAB_META, isBoardTab, quickBounceStudyText, quickBouncePersistenceText, tabUsageKey, breakingPassText, lidBreakStudyText, sessionNoteText,
  dropCollidingTicks, priceTicks, tickDecimals,
  GUTTER_MAX, GUTTER_MIN, bandAt, barIndexAt, gutterWidth, hoverLines,
  priceAt, shortVol, textWidth, tooltipPos,
  DEFAULT_ICT_BIAS, DEFAULT_ICT_MICRO, ICT_BIASES, ICT_LEGEND, ICT_MICROS,
  ICT_PARAM_LABELS, ICT_SOURCE, ictParamRows, ictSource, parseBias, parseMicro,
  ROOM_TABS, parseMinRoom,
  DEEP_LEVELS, DEEP_LEVEL_LABEL, parseLevels, levelsParam,
  DM_SORT_NEAREST, ATH_SORT_SLIPPING,
  GAJJALA_OWN_PARAMS, GAJJALA_TABS, tabSearch, HB_SORT_DROP, HB_SORT_SWING, HB_SORT_VOL,
  TAB_DEFAULT_MIN_TIER,
} from './chartMaps';
import { HB_OWN_PARAMS } from './highBeta';
import { DJ_OWN_PARAMS } from './dojiSweep';
import { ON_OWN_PARAMS } from './overnightSession';
import { GG_SORT_PARAM, GG_SUB_PARAM, GG_TF_PARAM, GG_TFS, ggTfs, parseGgTf } from './gajjala';
import { parseTf } from './supportLevels';

const bar = (t: string, o: number, h: number, l: number, c: number): CmBar =>
  ({ t, o, h, l, c, v: 1_000 });

const BARS: CmBar[] = [
  bar('2026-06-01', 10, 11, 9.5, 10.5),
  bar('2026-06-02', 10.5, 12, 10.2, 11.8),
  bar('2026-07-01', 11.8, 12.4, 11, 11.2),
  bar('2026-07-02', 11.2, 11.5, 10.8, 11.4),
  bar('2026-08-03', 11.4, 13, 11.3, 12.9),
];

describe('parseTab', () => {
  it('accepts the three real tabs', () => {
    expect(parseTab('vcp')).toBe('vcp');
    expect(parseTab('zones')).toBe('zones');
    expect(parseTab('winners')).toBe('winners');
  });

  it('normalises case and whitespace', () => {
    expect(parseTab('  WINNERS ')).toBe('winners');
  });

  // A stale bookmark or a typo must still show charts, not an empty board.
  it('falls back to the first (most-used) tab on unknown, empty, null and undefined', () => {
    // 2026-09-06: the fallback FOLLOWS the order (DEFAULT_TAB = CM_TABS[0]),
    // so a bare /chart-maps opens on the most-used board, not on a constant.
    expect(parseTab('nope')).toBe(DEFAULT_TAB);
    expect(parseTab('')).toBe(DEFAULT_TAB);
    expect(parseTab(null)).toBe(DEFAULT_TAB);
    expect(parseTab(undefined)).toBe(DEFAULT_TAB);
    expect(DEFAULT_TAB).toBe('zones');
  });
});

describe('sepaHref', () => {
  // SepaCandidate silently falls back to Supply / Demand on an unknown ?tab=,
  // so a typo is invisible in the UI. These assertions are the only guard.
  // (Dead at runtime — tiles take href from the backend — but it states the
  // same default rule, so it must agree.)
  it('builds the per-tab deep links the tiles use', () => {
    expect(sepaHref('nvda', 'setup')).toBe('/sepa/NVDA?tab=setup');
    expect(sepaHref('AAPL', 'supply')).toBe('/sepa/AAPL?tab=supply');
    expect(sepaHref('MTW', 'breakout')).toBe('/sepa/MTW?tab=breakout');
  });

  it('defaults to the supply / demand tab (Ajay 2026-09-03, was setup)', () => {
    expect(sepaHref('AMD')).toBe('/sepa/AMD?tab=supply');
    expect(sepaHref('AMD')).not.toMatch(/tab=setup/);
  });

  it('encodes symbols that carry a class suffix', () => {
    expect(sepaHref('BRK.B')).toBe('/sepa/BRK.B?tab=supply');
    expect(sepaHref('CWEN-A')).toBe('/sepa/CWEN-A?tab=supply');
  });

  it('survives an empty symbol without throwing', () => {
    expect(sepaHref('')).toBe('/sepa/?tab=supply');
  });
});

describe('TAB_META ordering copy (2026-09-03, proximity-first)', () => {
  // backend/supply_demand/demand_order.py now ranks approaching names by
  // distance to the level and lets CMF break ties inside a 0.5% bucket. The
  // blurbs are the only place the page says so — they must not still claim
  // the 2026-08-26 CMF-first order.
  it('Back in Demand says closest first, CMF as tie-break, RR first for the reached board', () => {
    const b = TAB_META.zones.blurb;
    expect(b).toMatch(/closest to the level first/i);
    expect(b).toMatch(/money flow \(CMF\) breaks ties within a 0\.5% distance bucket/i);
    expect(b).toMatch(/Back in Demand keeps reward:risk first/);
  });

  // 2026-09-16: the board walks the served bands instead of the fixed first
  // pair, so the level it lists a name at is its ARRIVAL band (2nd or 3rd) and
  // the copy has to say so. The ORDER did not change — proximity first, CMF
  // inside a bucket — and the retuned pin below has to keep proving that, or a
  // reader would think a deeper name now ranks higher.
  it('Deep Demand says arrival-band first, then nearest, CMF within a bucket', () => {
    const b = TAB_META.deep_demand.blurb;
    expect(b).toMatch(/inside their arrival band first, then the nearest approaching names/);
    expect(b).toMatch(/Order \(2026-09-03, unchanged\)/);
    expect(b).toMatch(/within a distance bucket money flow \(CMF\) ranks/);
    expect(b).toMatch(/supersedes the 2026-08-26 CMF-first order/);
  });

  // negative: the old claim is gone, not merely joined by the new one.
  it('no board still claims the hottest money flow ranks on top', () => {
    expect(TAB_META.deep_demand.blurb).not.toMatch(/hottest money flow on top/);
    expect(TAB_META.deep_demand.blurb).not.toMatch(/ranked by CMF intensity/);
  });
});

describe('boardQuery', () => {
  it('carries the tab and limits', () => {
    expect(boardQuery({ tab: 'vcp', limit: 24, days: 130 }))
      .toBe('tab=vcp&limit=24&days=130');
  });

  // universe is a zones-only concept and pattern a winners-only one; leaking
  // either onto the wrong tab would make two identical boards cache-miss.
  it('sends universe only on the zones tab', () => {
    expect(boardQuery({ tab: 'vcp', universe: 'sp500' })).toBe('tab=vcp');
    expect(boardQuery({ tab: 'zones', universe: 'sp500' })).toBe('tab=zones&universe=sp500');
  });

  it('sends the gabbar band lens only on the gabbar tab and only when it narrows', () => {
    // "may be a switch of select toggle for conservative 1 conservative 2 and
    // agrresive" (2026-08-25). 'all' is the server default — sending it would
    // just split the cache key for identical boards.
    expect(boardQuery({ tab: 'gabbar', gabbarLevel: 'conservative 1' }))
      .toBe('tab=gabbar&level=conservative+1');
    expect(boardQuery({ tab: 'gabbar', gabbarLevel: 'all' })).toBe('tab=gabbar');
    expect(boardQuery({ tab: 'vcp', gabbarLevel: 'conservative 1' })).toBe('tab=vcp');
  });

  it('sends the gabbar touching opt-in only when the box is ticked', () => {
    // Flipped 2026-08-27 ("just show me all of them there"): the full ladder
    // is the server default — only the NARROWING value rides on the URL.
    expect(boardQuery({ tab: 'gabbar', gabbarTouchingOnly: false })).toBe('tab=gabbar');
    expect(boardQuery({ tab: 'gabbar' })).toBe('tab=gabbar');
    expect(boardQuery({ tab: 'gabbar', gabbarTouchingOnly: true }))
      .toBe('tab=gabbar&touching_only=true');
    expect(boardQuery({ tab: 'vcp', gabbarTouchingOnly: true })).toBe('tab=vcp');
  });

  it('sends pattern only on the winners tab', () => {
    expect(boardQuery({ tab: 'zones', pattern: 'cup_with_handle' })).toBe('tab=zones');
    expect(boardQuery({ tab: 'winners', pattern: 'cup_with_handle' }))
      .toBe('tab=winners&pattern=cup_with_handle');
  });

  it('only sends themes_first when it differs from the shared default', () => {
    // The default flipped to OFF on 2026-08-17 ("Remove default themes
    // checked"), so the parameter now rides along when it is turned ON.
    expect(THEMES_FIRST_DEFAULT).toBe(false);
    expect(boardQuery({ tab: 'vcp', themesFirst: false })).toBe('tab=vcp');
    expect(boardQuery({ tab: 'vcp', themesFirst: true })).toBe('tab=vcp&themes_first=true');
    expect(boardQuery({ tab: 'vcp' })).toBe('tab=vcp');
  });
});

/* ── the 5% room floor (Ajay 2026-09-05) ─────────────────────────────────────
 * "I need the same logic in Demand and deep demand zone. So that there are
 * stocks that have more room atleast >5%". The phone gate's ALERT_MIN_ROOM_PCT
 * = 5.0 (owner setting) rides to the two demand boards as min_room; there is
 * no third value — the URL knows `room=any` (off) and nothing else. */
describe('room floor — parseMinRoom / boardQuery min_room', () => {
  it('ROOM_TABS is exactly the room-gated boards', () => {
    // 2026-09-06: Quick Bounce and 🚀 Breaking joined the two demand boards.
    expect(ROOM_TABS).toEqual(['zones', 'deep_demand', 'quick_bounce', 'breaking']);
  });

  it('parseMinRoom: room=any (or 0) is off; everything else is the 5% floor', () => {
    expect(parseMinRoom('any')).toBe(0);
    expect(parseMinRoom('0')).toBe(0);
    expect(parseMinRoom(null)).toBe(5);
    expect(parseMinRoom(undefined)).toBe(5);
    expect(parseMinRoom('5')).toBe(5);
    // NEGATIVE: no third number exists — a typed 3 or garbage lands on the floor.
    expect(parseMinRoom('3')).toBe(5);
    expect(parseMinRoom('garbage')).toBe(5);
  });

  it('sends min_room on zones and deep_demand only, and only when given', () => {
    expect(boardQuery({ tab: 'zones', minRoom: 5 })).toBe('tab=zones&min_room=5');
    expect(boardQuery({ tab: 'deep_demand', minRoom: 0 })).toBe('tab=deep_demand&min_room=0');
    expect(boardQuery({ tab: 'zones', phase: 'approaching', minRoom: 5 }))
      .toBe('tab=zones&phase=approaching&min_room=5');
    // NEGATIVE: the other boards have no room read — a leaked param would just
    // split their cache keys.
    expect(boardQuery({ tab: 'vcp', minRoom: 5 })).toBe('tab=vcp');
    expect(boardQuery({ tab: 'ict', minRoom: 0 })).toBe('tab=ict');
    expect(boardQuery({ tab: 'gabbar', minRoom: 5 })).toBe('tab=gabbar');
    // Unspecified → not sent (the existing zones query is unchanged byte for byte).
    expect(boardQuery({ tab: 'zones' })).toBe('tab=zones');
  });
});

/* ── 🩹 the arrival-level filter (Ajay 2026-09-16) ────────────────────────────
 * "can you do level 4 and give me filters for that". Three levels, because the
 * board is served four bands and three is the most that can sit above the
 * arrival band. The parser FAILS OPEN on purpose — mirror of the backend's
 * deep_demand.parse_levels — so no typed URL, stale link or dropped payload can
 * hand him a silently empty board. Depth orders nothing; this only narrows. */
describe('arrival levels — parseLevels / levelsParam / boardQuery levels', () => {
  it('DEEP_LEVELS is exactly the levels the four-band window can express', () => {
    expect(DEEP_LEVELS).toEqual([2, 3, 4]);
    expect(DEEP_LEVEL_LABEL[2]).toBe('2nd');
    expect(DEEP_LEVEL_LABEL[3]).toBe('3rd');
    expect(DEEP_LEVEL_LABEL[4]).toBe('4th');
  });

  it('parses a comma list, in any order and with spaces', () => {
    expect([...parseLevels('3,4')].sort()).toEqual([3, 4]);
    expect([...parseLevels('4')].sort()).toEqual([4]);
    expect([...parseLevels(' 4 , 2 ')].sort()).toEqual([2, 4]);
    // A repeat is a set, not a multiplier.
    expect([...parseLevels('3,3,3')].sort()).toEqual([3]);
  });

  it('FAILS OPEN — every unusable spec means ALL levels, never none', () => {
    const all = [2, 3, 4];
    expect([...parseLevels(null)].sort()).toEqual(all);
    expect([...parseLevels(undefined)].sort()).toEqual(all);
    expect([...parseLevels('')].sort()).toEqual(all);
    expect([...parseLevels('   ')].sort()).toEqual(all);
    expect([...parseLevels('all')].sort()).toEqual(all);
    expect([...parseLevels('ALL')].sort()).toEqual(all);
    // NEGATIVE: garbage, out-of-range and the level that does not exist.
    expect([...parseLevels('garbage')].sort()).toEqual(all);
    expect([...parseLevels('1')].sort()).toEqual(all);
    expect([...parseLevels('5')].sort()).toEqual(all);
    expect([...parseLevels('0,9,-3')].sort()).toEqual(all);
    expect([...parseLevels('3.5')].sort()).toEqual(all);
    expect([...parseLevels(',,,')].sort()).toEqual(all);
    // A spec that mixes one real level with junk keeps the real one.
    expect([...parseLevels('4,nope')].sort()).toEqual([4]);
  });

  it('levelsParam writes only a NARROWING selection, normalised ascending', () => {
    expect(levelsParam([2, 3, 4])).toBeNull();
    expect(levelsParam([4, 3, 2])).toBeNull();
    expect(levelsParam([4, 3])).toBe('3,4');
    expect(levelsParam([4])).toBe('4');
    expect(levelsParam([2])).toBe('2');
    // NEGATIVE: none selected is meaningless — it normalises to the default
    // (null → no param → the parser reads ALL), so the page cannot request an
    // empty board.
    expect(levelsParam([])).toBeNull();
    // NEGATIVE: a level outside the window contributes nothing.
    expect(levelsParam([9])).toBeNull();
    expect(levelsParam([3, 9])).toBe('3');
  });

  it('round-trips: whatever levelsParam writes, parseLevels reads back', () => {
    for (const sel of [[2], [3], [4], [2, 3], [3, 4], [2, 4], [2, 3, 4]]) {
      const spec = levelsParam(sel);
      expect([...parseLevels(spec)].sort()).toEqual([...sel].sort());
    }
  });

  it('sends levels on deep_demand only, and only when it narrows', () => {
    expect(boardQuery({ tab: 'deep_demand', levels: '3,4' }))
      .toBe('tab=deep_demand&levels=3%2C4');
    expect(boardQuery({ tab: 'deep_demand', levels: '4', minRoom: 5 }))
      .toBe('tab=deep_demand&min_room=5&levels=4');
    // NEGATIVE: 'all' is the server default and rides nowhere.
    expect(boardQuery({ tab: 'deep_demand', levels: 'all' })).toBe('tab=deep_demand');
    expect(boardQuery({ tab: 'deep_demand' })).toBe('tab=deep_demand');
    // NEGATIVE: no other board has an arrival level — and the gabbar tab's own
    // `level` (singular, band-TYPE lens) is a different param and untouched.
    expect(boardQuery({ tab: 'zones', levels: '4' })).toBe('tab=zones');
    expect(boardQuery({ tab: 'quick_bounce', levels: '3,4' })).toBe('tab=quick_bounce');
    expect(boardQuery({ tab: 'gabbar', levels: '4', gabbarLevel: 'conservative 1' }))
      .toBe('tab=gabbar&level=conservative+1');
  });
});

describe('barDomain', () => {
  it('spans the candle highs and lows with padding', () => {
    const d = barDomain(BARS, [], [], 0);
    expect(d.lo).toBeCloseTo(9.5, 5);
    expect(d.hi).toBeCloseTo(13, 5);
  });

  it('stretches to include a nearby band', () => {
    const band: CmBand = { kind: 'demand', lo: 9, hi: 9.4 };
    const d = barDomain(BARS, [band], [], 0);
    expect(d.lo).toBeCloseTo(9, 5);
  });

  // A target 10x away would flatten the price action into a streak — the whole
  // point of the chart is the shape, so distant levels are context, not scale.
  it('does NOT stretch to a level far outside the series', () => {
    const far: CmLine = { price: 400, label: 'TARGET', tone: 'target' };
    const d = barDomain(BARS, [], [far], 0);
    expect(d.hi).toBeCloseTo(13, 5);
  });

  it('returns a safe unit domain for no bars', () => {
    expect(barDomain([])).toEqual({ lo: 0, hi: 1 });
  });

  it('ignores non-finite highs and lows', () => {
    const dirty = [...BARS, bar('2026-08-04', 12, NaN, Infinity, 12)];
    const d = barDomain(dirty, [], [], 0);
    expect(Number.isFinite(d.lo)).toBe(true);
    expect(Number.isFinite(d.hi)).toBe(true);
    expect(d.hi).toBeCloseTo(13, 5);
  });
});

describe('yFor / xFor / barWidth', () => {
  const d = { lo: 0, hi: 100 };

  it('inverts price to screen space', () => {
    expect(yFor(100, d, 200, 0)).toBeCloseTo(0, 5);
    expect(yFor(0, d, 200, 0)).toBeCloseTo(200, 5);
    expect(yFor(50, d, 200, 0)).toBeCloseTo(100, 5);
  });

  it('honours vertical padding', () => {
    expect(yFor(100, d, 200, 10)).toBeCloseTo(10, 5);
    expect(yFor(0, d, 200, 10)).toBeCloseTo(190, 5);
  });

  it('does not divide by zero on a flat domain', () => {
    expect(Number.isFinite(yFor(5, { lo: 5, hi: 5 }, 100, 0))).toBe(true);
  });

  it('spaces bars across the plot area, leaving the right gutter', () => {
    expect(barWidth(10, 620, 20)).toBeCloseTo(60, 5);
    expect(xFor(0, 10, 620, 20)).toBeCloseTo(30, 5);
    expect(xFor(9, 10, 620, 20)).toBeCloseTo(570, 5);
  });

  it('does not divide by zero with no bars', () => {
    expect(Number.isFinite(barWidth(0, 620, 20))).toBe(true);
  });
});

describe('clipBands', () => {
  const d = { lo: 10, hi: 20 };

  it('clips a band that straddles the edge', () => {
    const [b] = clipBands([{ kind: 'demand', lo: 5, hi: 12 }], d);
    expect(b.lo).toBe(10);
    expect(b.hi).toBe(12);
  });

  it('drops a band entirely outside the view', () => {
    expect(clipBands([{ kind: 'supply', lo: 40, hi: 50 }], d)).toEqual([]);
  });

  it('drops a zero-height sliver rather than drawing a hairline', () => {
    expect(clipBands([{ kind: 'demand', lo: 20, hi: 25 }], d)).toEqual([]);
  });

  it('tolerates an inverted band (lo above hi)', () => {
    const [b] = clipBands([{ kind: 'demand', lo: 18, hi: 14 }], d);
    expect(b.lo).toBe(14);
    expect(b.hi).toBe(18);
  });

  it('drops non-finite bands', () => {
    expect(clipBands([{ kind: 'demand', lo: NaN, hi: 15 }], d)).toEqual([]);
  });
});

describe('lineLabels', () => {
  const d = { lo: 10, hi: 20 };

  it('drops levels outside the visible domain', () => {
    const out = lineLabels([{ price: 99, label: 'TARGET', tone: 'target' }], d, 200);
    expect(out).toEqual([]);
  });

  it('separates labels that would otherwise overlap', () => {
    const lines: CmLine[] = [
      { price: 15.00, label: 'BUY', tone: 'buy' },
      { price: 14.98, label: 'STOP', tone: 'stop' },
    ];
    const out = lineLabels(lines, d, 200);
    expect(out).toHaveLength(2);
    expect(Math.abs(out[0].y - out[1].y)).toBeGreaterThanOrEqual(10);
  });

  it('spaces labels by the type size and keeps the level (y0) for the pointer', () => {
    const lines: CmLine[] = [
      { price: 15.00, label: 'now', tone: 'now' },
      { price: 15.02, label: 'overhead 15.02', tone: 'target' },
      { price: 14.98, label: 'support 14.98', tone: 'buy' },
    ];
    const out = lineLabels(lines, d, 200, 8, 12);
    expect(out).toHaveLength(3);
    for (let i = 1; i < out.length; i += 1) {
      expect(Math.abs(out[i].y - out[i - 1].y)).toBeGreaterThanOrEqual(14);   // 12 + 2
    }
    out.forEach((o) => expect(typeof o.y0).toBe('number'));
    expect(out.some((o) => o.y !== o.y0)).toBe(true);
  });

  it('marks the buy level bold so the entry reads first', () => {
    const out = lineLabels([{ price: 15, label: 'BUY', tone: 'buy' }], d, 200);
    expect(out[0].bold).toBe(true);
  });

  // Ajay 2026-09-08: "Can you add the now price here please from current market"
  it('the now label carries the live price; every other label is untouched', () => {
    const lines: CmLine[] = [
      { price: 14.17, label: 'now', tone: 'now' },
      { price: 12.5, label: 'support 12.5', tone: 'buy' },
      { price: 18, label: 'overhead 18', tone: 'target' },
    ];
    const out = lineLabels(lines, d, 200);
    // layoutLabels orders by y (top of the chart first), so compare as a set
    expect([...out.map((l) => l.text)].sort()).toEqual(['now 14.17', 'overhead 18', 'support 12.5'].sort());
    expect(lineLabels([{ price: 15.4, label: 'now \u00b7 pre', tone: 'now' }], d, 200)[0].text).toBe('now \u00b7 pre 15.40');
    expect(lineLabels([{ price: 15.4, label: 'LAST \u00b7 AH', tone: 'now' }], d, 200)[0].text).toBe('LAST \u00b7 AH 15.40');
    expect(nowLabelText('now', 0.4173)).toBe('now 0.417');          // sub-dollar keeps a third decimal
    expect(nowLabelText('', 4.2)).toBe('now 4.20');
    expect(nowLabelText('now', Number.NaN)).toBe('now');            // NEGATIVE: no number, no garbage
  });
});

describe('monthTicks', () => {
  it('marks the first bar of each month, year on the first tick only', () => {
    expect(monthTicks(BARS)).toEqual([
      { i: 0, label: "Jun '26" }, { i: 2, label: 'Jul' }, { i: 4, label: 'Aug' },
    ]);
  });

  it('thins out when there are more months than fit', () => {
    const many: CmBar[] = [];
    for (let m = 1; m <= 12; m += 1) {
      many.push(bar(`2026-${String(m).padStart(2, '0')}-01`, 1, 1, 1, 1));
    }
    expect(monthTicks(many, 4).length).toBeLessThanOrEqual(4);
  });

  it('stamps the year again where it changes — a 1y window is unambiguous', () => {
    // Ajay 2026-09-01: "add years to the calendar months at the bottom" — a
    // year window read "Aug Nov Feb May Aug" with no way to tell the Augs
    // apart.
    const many: CmBar[] = [];
    for (let m = 8; m <= 12; m += 1) {
      many.push(bar(`2025-${String(m).padStart(2, '0')}-01`, 1, 1, 1, 1));
    }
    for (let m = 1; m <= 8; m += 1) {
      many.push(bar(`2026-${String(m).padStart(2, '0')}-01`, 1, 1, 1, 1));
    }
    const labels = monthTicks(many, 6).map((t) => t.label);
    expect(labels[0]).toBe("Aug '25");
    const first26 = labels.find((l) => l.endsWith("'26"));
    expect(first26).toBeTruthy();
    expect(labels.filter((l) => l.includes("'25")).length).toBe(1);
  });

  it('the year is decided on the SHOWN ticks, so thinning cannot hide a change', () => {
    // Thin 24 months down to 4 ticks: every shown tick lands in a different
    // year context; the first shown tick of each year must carry its year.
    const many: CmBar[] = [];
    for (const y of ['2025', '2026']) {
      for (let m = 1; m <= 12; m += 1) {
        many.push(bar(`${y}-${String(m).padStart(2, '0')}-01`, 1, 1, 1, 1));
      }
    }
    const labels = monthTicks(many, 4).map((t) => t.label);
    expect(labels.filter((l) => l.includes("'25")).length).toBe(1);
    expect(labels.filter((l) => l.includes("'26")).length).toBe(1);
  });

  it('returns nothing for no bars, and skips malformed dates', () => {
    expect(monthTicks([])).toEqual([]);
    expect(monthTicks([bar('', 1, 1, 1, 1)])).toEqual([]);
  });
});

describe('markerIndex', () => {
  // Joined by DATE. The ledger's own indices are offsets into the full cached
  // 2-year frame, so using them against this ~130-bar window would draw the
  // confirmation line in the wrong place.
  it('finds a date inside the window', () => {
    expect(markerIndex(BARS, '2026-07-01')).toBe(2);
  });

  it('tolerates a full timestamp', () => {
    expect(markerIndex(BARS, '2026-07-01T00:00:00Z')).toBe(2);
  });

  it('returns -1 when the date is outside the window or empty', () => {
    expect(markerIndex(BARS, '2020-01-01')).toBe(-1);
    expect(markerIndex(BARS, '')).toBe(-1);
    expect(markerIndex([], '2026-07-01')).toBe(-1);
  });
});

describe('themeLabel', () => {
  it('labels the known themes', () => {
    expect(themeLabel('quantum')).toContain('Quantum');
    expect(themeLabel('ai_semis')).toContain('AI semis');
  });

  it('humanises an unknown theme instead of showing a raw key', () => {
    expect(themeLabel('space_launch')).toBe('space launch');
  });

  it('returns null for no theme', () => {
    expect(themeLabel(null)).toBeNull();
    expect(themeLabel(undefined)).toBeNull();
    expect(themeLabel('')).toBeNull();
  });
});

describe('recordLine', () => {
  // The losses are never omitted. A winners-only line reads as a track record.
  it('always states the stop-outs alongside the wins', () => {
    const line = recordLine({
      pattern: 'cup_with_handle', label: 'Cup With Handle',
      wins: 17, losses: 32, n: 49, win_pct: 34.7,
    });
    expect(line).toContain('17 hit target');
    expect(line).toContain('32 stopped out');
    expect(line).toContain('34.7%');
    expect(line).toContain('49');
  });

  it('says so when there is nothing resolved yet', () => {
    expect(recordLine(null)).toBe('no resolved observations yet');
    expect(recordLine({ pattern: 'x', label: 'X', wins: 0, losses: 0, n: 0, win_pct: null }))
      .toBe('no resolved observations yet');
  });

  it('handles a null win_pct without printing "null"', () => {
    const line = recordLine({ pattern: 'x', label: 'X', wins: 1, losses: 0, n: 1, win_pct: null });
    expect(line).not.toContain('null');
  });
});

describe('isThinSample', () => {
  it('flags samples too small to read as a rate', () => {
    expect(isThinSample(3)).toBe(true);
    expect(isThinSample(19)).toBe(true);
    expect(isThinSample(0)).toBe(true);
    expect(isThinSample(null)).toBe(true);
    expect(isThinSample(undefined)).toBe(true);
  });

  it('clears at the threshold', () => {
    expect(isThinSample(20)).toBe(false);
    expect(isThinSample(120)).toBe(false);
  });
});

describe('toneColor', () => {
  it('gives each plan level its own themed token', () => {
    const tones = ['buy', 'stop', 'target', 'now'] as const;
    const colors = tones.map(toneColor);
    expect(new Set(colors).size).toBe(4);
    colors.forEach((c) => expect(c).toContain('var(--'));
  });
});

describe('themeLabel', () => {
  // Ajay 2026-08-16: "give priority to Space technology, Quantum, Semis" and
  // "Fiber optics, and Robotic components". A backend roster with no label here
  // renders as a raw key like "ai_semis" on the tile badge.
  const BACKEND_THEMES = [
    'space', 'quantum', 'ai_semis', 'optical', 'robotics', 'ai_infra', 'nuclear',
    'defense', 'rare_earth',
    // 2026-09-11: the semi consumables / test layer. He only uses Chart Maps,
    // so a roster that exists only in supply_demand/sectors.py never reaches
    // him — the Hot-sectors strip ranks THEMES, and this is one.
    'semi_materials',
    // 2026-09-28: the data layer (SNOW, DDOG, MDB …) — rank 12 on the backend,
    // appended here at the end like semi_materials.
    'data_infra',
  ];

  it('labels every theme the backend can emit', () => {
    BACKEND_THEMES.forEach((t) => {
      expect(THEME_LABEL[t], `no label for ${t}`).toBeTruthy();
      expect(themeLabel(t)).toBe(THEME_LABEL[t]);
    });
  });

  it('lists the themes in the backend priority order', () => {
    // Legend order and tile order should tell the same story.
    expect(Object.keys(THEME_LABEL)).toEqual(BACKEND_THEMES);
  });

  it('labels data_infra (2026-09-28)', () => {
    expect(themeLabel('data_infra')).toBe('🗄️ Data infra');
  });

  it('NEGATIVE: cloud_infra is still unlabelled here — the backfill is his call', () => {
    // documents the known gap: the fallback prints the key with spaces
    expect(THEME_LABEL.cloud_infra).toBeUndefined();
    expect(themeLabel('cloud_infra')).toBe('cloud infra');
  });

  it('carries the two Ajay named specifically', () => {
    expect(themeLabel('space')).toContain('Space');
    expect(themeLabel('optical')).toContain('Optical');
  });

  // --- negatives ---

  it('falls back to a readable key rather than rendering a raw slug', () => {
    expect(themeLabel('some_new_theme')).toBe('some new theme');
  });

  it('returns null for no theme, so the badge is omitted entirely', () => {
    expect(themeLabel(null)).toBeNull();
    expect(themeLabel(undefined)).toBeNull();
    expect(themeLabel('')).toBeNull();
  });
});

describe('boardQuery — chart window + winners source', () => {
  // Ajay 2026-08-16: "please research what is the best timeframe to be used for
  // the charts?" Measured: per-tab, and per-TILE for zones. The page only sends
  // `days` when he overrides the default.
  it('omits days unless explicitly chosen', () => {
    expect(boardQuery({ tab: 'vcp' })).toBe('tab=vcp');
    expect(boardQuery({ tab: 'vcp', days: 252 })).toBe('tab=vcp&days=252');
  });

  it('sends the winners source only for the zone ledger', () => {
    expect(boardQuery({ tab: 'winners', source: 'pattern' })).toBe('tab=winners');
    expect(boardQuery({ tab: 'winners', source: 'zone' })).toBe('tab=winners&source=zone');
  });

  it('drops the pattern filter on the zone ledger', () => {
    // A demand-zone re-entry has no chart-pattern name; sending one would be
    // silently ignored by the backend, which hides the mistake.
    expect(boardQuery({ tab: 'winners', source: 'zone', pattern: 'cup_with_handle' }))
      .toBe('tab=winners&source=zone');
    expect(boardQuery({ tab: 'winners', source: 'pattern', pattern: 'cup_with_handle' }))
      .toBe('tab=winners&pattern=cup_with_handle');
  });

  it('sends minervini_only only for the pattern ledger', () => {
    expect(boardQuery({ tab: 'winners', source: 'pattern', minerviniOnly: true }))
      .toBe('tab=winners&minervini_only=true');
    expect(boardQuery({ tab: 'winners', source: 'zone', minerviniOnly: true }))
      .toBe('tab=winners&source=zone');
  });

  it('never sends winners params on another tab', () => {
    expect(boardQuery({ tab: 'zones', source: 'zone', pattern: 'x', minerviniOnly: true }))
      .toBe('tab=zones');
  });
});

describe('parseSource', () => {
  it('defaults to the pattern ledger', () => {
    expect(parseSource(null)).toBe('pattern');
    expect(parseSource(undefined)).toBe('pattern');
    expect(parseSource('')).toBe('pattern');
    expect(parseSource('nonsense')).toBe('pattern');
  });
  it('recognises the zone ledger', () => {
    expect(parseSource('zone')).toBe('zone');
  });
  it('lists both sources for the picker', () => {
    expect(WINNER_SOURCES.map((s) => s.key)).toEqual(['pattern', 'zone']);
  });
});

/* ── The sort dropdown ────────────────────────────────────────────────────────
 * Ajay 2026-08-17: "such as volume sort and you gave a dedicated dropdown can
 * you add them".
 *
 * The load-bearing decision is that the sort goes to the BACKEND. board._finish
 * ranks and caps before fetching bars for only the tiles it will show, so
 * sorting in the browser would reorder the ~24 tiles theme priority already
 * chose — "highest volume" would quietly mean "highest volume among those 24". */
describe('boardQuery — sort', () => {
  it('sends an explicit sort to the backend', () => {
    expect(boardQuery({ tab: 'vcp', sort: 'volume' })).toContain('sort=volume');
  });

  it('omits the DEFAULT sort so a shared URL stays clean', () => {
    expect(boardQuery({ tab: 'vcp', sort: DEFAULT_SORT })).not.toContain('sort=');
  });

  it('omits it entirely when unset', () => {
    expect(boardQuery({ tab: 'vcp' })).not.toContain('sort=');
  });

  it('rides alongside the other params', () => {
    const q = boardQuery({ tab: 'zones', universe: 'sp500', days: 252, sort: 'rvol' });
    expect(q).toContain('tab=zones');
    expect(q).toContain('universe=sp500');
    expect(q).toContain('days=252');
    expect(q).toContain('sort=rvol');
  });
});

describe('parseSort', () => {
  const OFFERED = [{ key: 'theme', label: 'x' }, { key: 'volume', label: 'y' }];

  it('takes a sort the board actually offers', () => {
    expect(parseSort('volume', OFFERED)).toBe('volume');
  });

  it('falls back when the board no longer offers it', () => {
    // A bookmark from before a key was retired must show the board, not break.
    expect(parseSort('turnover', OFFERED)).toBe(DEFAULT_SORT);
  });

  it('accepts anything when the board has not said what it offers yet', () => {
    // First render, before the payload lands — otherwise the URL's sort would
    // be discarded and the first fetch would silently use the default.
    expect(parseSort('turnover')).toBe('turnover');
  });

  // --- negatives ---
  it('defaults on empty, null and whitespace', () => {
    expect(parseSort(null)).toBe(DEFAULT_SORT);
    expect(parseSort(undefined)).toBe(DEFAULT_SORT);
    expect(parseSort('')).toBe(DEFAULT_SORT);
    expect(parseSort('   ')).toBe(DEFAULT_SORT);
  });

  it('treats an EMPTY offer list as "not told yet", not as "nothing offered"', () => {
    // Same case as the missing list: the board has not answered. Discarding the
    // URL's sort here would make the first fetch quietly use the default.
    expect(parseSort('volume', [])).toBe('volume');
  });
});

// ── Earnings Flow tab (Ajay 2026-08-19) ──────────────────────────────────────
describe('the Earnings Flow tab', () => {
  it('is registered and sits next to the other live boards', () => {
    // Between Back in Demand and Past Winners: the three live/decision boards
    // read left to right, and the retrospective one stays last.
    // 2026-09-01: `overnight` joined after `session` — the day starts with
    // what moved while you slept, then what the session is confirming.
    // Later 2026-09-01: `signals` sits beside `session` — both are intraday
    // reads; session asks the demand boards' names, signals asks whatever
    // tickers Ajay typed into the Signal Lab.
    // 2026-09-03 (late): `ict` REPLACED `supply` in its slot ("replace supply
    // tab with this new tab") — same position, Into Supply is gone.
    // 2026-09-06: MOST-USED FIRST (Ajay: "Move most used tabs to the
    // beginning of the list") — the demand boards lead, the SEPA slices and
    // ICT moved behind every S/D read; see the describe at the end of this file.
    // 2026-09-09: `patterns` joins after `hot_pullback` (Ajay: "move chart
    // patterns in to the Chartmaps page"). `winners` stays LAST with the other
    // ledger tabs — that grouping is its own rule, so the patterns board links
    // out to it instead of the tab moving up beside it.
    expect(CM_TABS).toEqual(
      ['zones', 'deep_demand', 'quick_bounce', 'breaking', 'hot_pullback', 'patterns',
       // 2026-09-13: the two 🌀 Turning Bullish study tabs land MID-PACK, not
       // at the front. The order is meant to be measured and a new tab has no
       // usage yet; `tabUsageKey` counts them from the first open.
       'keltner', 'amd',
       // 📁 My holdings 2026-09-14 — his own names, beside the two study tabs
       // it runs on them; mid-pack for the same no-usage-yet reason.
       'holdings',
       // 🔑 Key Levels 2026-09-28 — right after My holdings, mid-pack for the
       // same no-usage-yet reason (spec §7.5, his call).
       'key_levels',
       // 🏎️ Dual Momentum 2026-09-29 — right after Key Levels, mid-pack for
       // the same no-usage-yet reason (dual_momentum_tab spec §7 #1, his call).
       'dual_momentum',
       // 🏔️ ATH 2026-09-29 — right after Dual Momentum, mid-pack for the same
       // no-usage-yet reason (ath_tab spec §7 #10, his call).
       'ath',
       // 🛡️ Resiliency 2026-09-30 — right after ATH, mid-pack for the same
       // no-usage-yet reason (resiliency spec §7 #16, his call).
       'resiliency',
       // 📉 Down 40%+ 2026-10-02 — right after Resiliency, mid-pack for the
       // same no-usage-yet reason (fallen spec §7 #17, his call).
       'fallen',
       // 🔻 Down 10%+ today 2026-10-05 — right after Down 40%+, its daily
       // cousin, mid-pack for the same no-usage-yet reason.
       'drop10',
       // 🎢 High Beta 2026-10-14 — right after Down 10%+ today, before
       // Gajjala's, mid-pack for the same no-usage-yet reason (his call).
       'high_beta',
       // RE-PINNED 2026-12-09 — 🪫 oversold right after 🎢 high_beta, before 🚩 gajjala (Ajay: "can you create me an over sold tab based on RSI").
       'oversold',
       // RE-PINNED 2026-12-10 — 🇯🇵 bnf_dip right after 🪫 oversold, before 🚩 gajjala (Ajay: "Creat a new tab for BNF's strategy").
       'bnf_dip',
       // RE-PINNED 2026-12-20 — 📈 golden_cross right after 🇯🇵 bnf_dip, before 🚩 gajjala (golden-cross spec §4 main-session; Ajay: "May be worth showing MAC D to be over the zero line?").
       'golden_cross',
       // 🚩 Gajjala's 2026-10-13 — right after Down 10%+ today, mid-pack for
       // the same no-usage-yet reason (gajjala spec §7 #18, his call).
       'gajjala',
       // WIDENED 2026-11-01 — 🧪 gajjala_audited right after 🚩 gajjala, before
       // gajjala_1m (gg-audited spec §7 #3, his call).
       'gajjala_audited',
       // WIDENED 2026-10-27 — 🚩 gajjala_1m right after 🚩 gajjala, before 🕯️
       // doji_sweep (BUILD_SPEC27 §7 #10, his call).
       'gajjala_1m',
       // RE-PINNED 2026-12-07 — 📏 high_adr between gajjala_1m and 👀 gajjala_watch (Ajay: "Can you create me a tab with high ADR next to Gajjala and gajjala watch..").
       'high_adr',
       // WIDENED 2026-11-15 — 👀 gajjala_watch right after 🚩 gajjala_1m, before
       // 🥇 luk (gajjala-watch spec §7 #9, his call).
       'gajjala_watch',
        // RE-PINNED 2026-12-13 — 🅰️ gajjala_aplus right after 👀 gajjala_watch, before 🎬 replays (Ajay: "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..", ptag spec §7 #2).
        'gajjala_aplus',
       // RE-PINNED 2026-11-18 — 🎬 replays right after 👀 gajjala_watch (Ajay: "Can you put replays tab next to the Gajjala's please").
       'replays',
       // WIDENED 2026-12-07 — 🧱 order_flow IMMEDIATELY after 🎬 replays (orderflow-tab spec §7 #11, his call Q11).
       'order_flow',
       // WIDENED 2026-11-01 — 🥇 luk right after 🚩 gajjala_1m, before 🕯️
       // doji_sweep (luk spec §7 #1, his call).
       'luk',
       // RE-PINNED 2026-12-13 — 🎓 stockfessor right after 🥇 luk, before 🕯️ doji_sweep (stockfessor spec §7 Q10, default kept).
       'stockfessor',
       // WIDENED 2026-10-16 — 🕯️ doji_sweep after 🚩 gajjala: 🕯️ Doji Sweep,
       // mid-pack for the same no-usage-yet reason (doji spec §7 Q1, his call).
       'doji_sweep',
       // 〰️ 9 EMA · W/M 2026-09-23 — the ⚡ Signals names one bar size up;
       // mid-pack beside the other per-name chart boards for the same
       // no-usage-yet reason, and nothing ahead of it moved.
       'ema_frames',
       // 📈 Bonde 2026-09-13 — beside the growth boards it belongs with.
       'bonde',
       // 🆕 IPOs ≤2y 2026-09-20 — after the growth board it was asked for
       // beside; 🏛️ POTUS 2026-09-20 — after GnT, the other tracker board.
       // Both slots are spec §7.6, his call.
       // 📰 News 2026-09-24 — right after 🔥 Hottest, whose sector rows its
       // table reads (spec §7.2, his call).
       // WIDENED 2026-11-12 — 📅 long_term IMMEDIATELY after 🚀 growth (long-term
       // spec §3.13 / §7 #12, his call).
       // WIDENED 2026-11-17 — 🎬 replays right after 📅 long_term (replays spec §7 #2, his call).
       // RE-PINNED 2026-12-16 — 📑 filings right after 📰 news, one inserted entry (filings spec §7.1, his call).
       // RE-PINNED 2026-12-27 — 🔭 analyst_targets right after 📅 long_term, one inserted entry (analyst-targets spec §7 #12, his call).
       // RE-PINNED 2026-12-28 — 🔬 research_watch right after 🔭 analyst_targets, one inserted entry (research-watch spec §7 #13, his call).
       // RE-PINNED 2026-12-30 — ✂️ short_term_cross between 🏛️ potus and catalysts, one inserted entry, hidden (st_cross spec §3.9, his call).
      'session', 'signals', 'hot_sectors', 'news', 'filings', 'growth', 'long_term', 'analyst_targets', 'research_watch', 'ipo', 'gnt', 'potus', 'short_term_cross', 'catalysts', 'overnight', 'gabbar', 'vcp', 'topping', 'ict', 'undervalue', 'support', 'zero_dte', 'earnings', 'winners']);
    expect(parseTab('earnings')).toBe('earnings');
  });

  it('has copy that states the two halves AND that the print may be pending', () => {
    // He asked to ride pre-earnings momentum. The tab must say out loud that
    // an amber tile has a binary event still ahead of it — that is the ATEX
    // lesson, and burying it in a tooltip would be the same mistake.
    const blurb = TAB_META.earnings.blurb;
    expect(TAB_META.earnings.label).toBe('Earnings Flow');
    expect(blurb).toMatch(/today/i);
    expect(blurb).toMatch(/not happened yet/i);
  });

  it('an unknown tab still falls back rather than 404ing a bookmark', () => {
    expect(parseTab('earnigs')).toBe(DEFAULT_TAB);
    expect(parseTab(null)).toBe(DEFAULT_TAB);
  });
});

describe('the prior-close reference line', () => {
  it('renders in the muted tone, not as a plan level', () => {
    // It is context for the gap, not a price to act on. Giving it buy/stop
    // colouring would put a fourth "level" on a chart that has three.
    // 2026-09-14: `now` moved to the ink its legend swatch shows, so the
    // comparison is against the muted grey itself.
    expect(toneColor('neutral')).toBe('var(--text-muted, #94a3b8)');
    expect(toneColor('neutral')).not.toBe(toneColor('now'));
    expect(toneColor('neutral')).not.toBe(toneColor('buy'));
  });

  it('yields to the plan lines when labels collide', () => {
    const d = { lo: 100, hi: 120 };
    const out = lineLabels([
      { price: 110, label: 'PRIOR CLOSE', tone: 'neutral' },
      { price: 110.2, label: 'BUY', tone: 'buy' },
    ], d, 200);
    const buy = out.find((l) => l.text === 'BUY')!;
    const prior = out.find((l) => l.text === 'PRIOR CLOSE')!;
    // BUY is pinned to its true y; the reference is the one that moves.
    expect(Math.abs(buy.y - yFor(110.2, d, 200, 8))).toBeLessThan(0.01);
    expect(prior.y).not.toBe(buy.y);
  });
});


// ── Support Levels tab (Ajay 2026-08-19) ─────────────────────────────────────
describe('the Support Levels tab', () => {
  it('sits inside the supply/demand cluster, not off on its own', () => {
    // The zone-structure cluster grew twice (2026-08-25: Deep Demand, then
    // Gabbar Levels — both level-boards carrying the Bonde sales gate). What
    // must hold is unchanged in spirit: every board reading zone structure
    // stays contiguous, and the per-ticker tool closes the cluster.
    // 2026-08-31: `session` joined the cluster directly after `deep_demand`,
    // because it READS that tab and Back in Demand — it is the same names asked
    // whether the session is confirming their daily band.
    // 2026-09-03 (late): `ict` took the `supply` slot — still a level board
    // (daily swings + FVGs), so the cluster stays contiguous.
    // 2026-09-06: the strip runs most-used first, so the SEPA slices now sit
    // inside the run. What still holds: the three demand boards lead and are
    // contiguous, every level board precedes the per-ticker tool, and the
    // tool closes the level reads before the option / ledger tabs.
    const i = CM_TABS.indexOf('support');
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
    for (const t of ['zones', 'deep_demand', 'quick_bounce', 'breaking', 'ict', 'gabbar', 'undervalue'] as CmTab[]) {
      expect(CM_TABS.indexOf(t)).toBeLessThan(i);
    }
    expect(CM_TABS.slice(i)).toEqual(['support', 'zero_dte', 'earnings', 'winners']);
    expect(parseTab('support')).toBe('support');
  });

  it('is one of exactly fifteen tabs not driven by a board fetch', () => {
    // `/chart-maps` answers an unknown tab with the VCP board rather than a
    // 404, so a board fetch here would quietly draw the wrong charts under the
    // right heading. This is the flag the page branches on.
    //
    // 2026-08-31: `session` is the second such tab. It has its own endpoint
    // (/supply-demand/session-board) and its own row renderer, so the tile
    // grid and the sort/tier controls are skipped for it too. The list is
    // spelled out rather than filtered so ANOTHER one cannot join silently.
    // 2026-09-01: `overnight` is the third — it reads /day/gappers and mounts
    // the Day Trading page's own component, one implementation for both pages.
    // Later 2026-09-01: `signals` is the fourth — the Signal Lab board
    // (/day/signal-lab/board), mounted from its own shared component.
    // 2026-09-05: `catalysts` is the fifth — the Catalysts page body mounted
    // as a tab (its own /catalysts/* endpoints and sub-tabs).
    // 2026-09-09: `patterns` is the sixth — the Patterns page body mounted the
    // same way (its own /patterns/* endpoints and scan buttons).
    // 2026-09-11: `hot_sectors` is the seventh — the 🔥 Hottest board reads
    // /rotation/hottest and renders a grouped table, not tiles.
    // Also 2026-09-11: `growth` is the eighth — the 🚀 Explosive Growth board
    // reads /growth/board and renders its own table with per-row warnings.
    // 2026-09-12: `gnt` is the ninth — one trader's posts, sentences not tiles.
    // 2026-09-13: `bonde` is the tenth — Pradeep Bonde's screen reads
    // /bonde/board and renders SECTIONS (⚡ Pivots, then his sales tiers), so
    // neither the tile grid nor the sort/tier controls apply to it.
    const nonBoard = CM_TABS.filter((t) => !isBoardTab(t));
    // 2026-09-06 most-used reorder: Catalysts now precedes Overnight.
    // 2026-09-14: `holdings` is the eleventh — one /chart-maps/support call
    // per name he owns, decorated client-side; no universe pass behind it.
    // 2026-09-20: `potus` is one /chart-maps/support call per curated name
    // (the holdings pattern); `ipo` is NOT here — it is a tile board off the
    // dispatcher and the grid draws it.
    // 2026-09-23: `ema_frames` is the twelfth — one /chart-maps/ema-frames
    // call per name on his ⚡ Signals watchlist, on WEEKLY or MONTHLY bars;
    // no universe pass, so the board loader and its controls are skipped.
    // 2026-09-24: `news` is the fifteenth — one composed /chart-maps/news
    // read (gauge, T1/T2 macro, sector rows, headlines), no tiles.
    // 2026-10-13: `gajjala` is the sixteenth — its own GET /chart-maps/gajjala
    // read (5-/15-minute setups the cron pass stores), with its own sub-tabs.
    // WIDENED 2026-10-27: `gajjala_1m` is the seventeenth — its own GET /chart-maps/gajjala-1m read (BUILD_SPEC27).
    // WIDENED 2026-11-01: `gajjala_audited` is the eighteenth — its own GET /chart-maps/gajjala-audited read (gg-audited spec §3.8).
    // WIDENED 2026-11-01: `luk` is the nineteenth — its own GET /chart-maps/luk read (luk spec §3.13).
    // WIDENED 2026-11-12: `long_term` is the twentieth — its own GET /chart-maps/long-term read (long-term spec §3.13).
    // WIDENED 2026-11-15: `gajjala_watch` is the twenty-first — its own owner-only GET /chart-maps/gajjala-watch read (gajjala-watch spec §3.8).
    // WIDENED 2026-11-17 — 🎬 replays right after 📅 long_term (replays spec §7 #2, his call): `replays` is the twenty-second — its own owner-only GET /chart-maps/replays read.
    // WIDENED 2026-12-07 — 🧱 order_flow right after 🎬 replays (orderflow-tab spec §3.5): its own owner-only POST /orderflow/depth/rank read. · 📏 high_adr right before 👀 gajjala_watch
    // WIDENED 2026-12-09 — 🪫 oversold right after 🎢 high_beta: its own GET /chart-maps/oversold read (oversold spec §3.4).
    // RE-PINNED 2026-12-10 — 🇯🇵 bnf_dip right after 🪫 oversold: its own GET /chart-maps/bnf-dip read (bnftab spec §3.C.2).
    // RE-PINNED 2026-12-13 — 🅰️ gajjala_aplus right after 👀 gajjala_watch: GajjalaBoard locked to the past_aplus sub of GET /chart-maps/gajjala (ptag spec §3.3).
    // RE-PINNED 2026-12-13 — 🎓 stockfessor right after 🥇 luk: GajjalaBoard locked to the stockfessor sub of GET /chart-maps/gajjala (stockfessor spec §3.8).
    // RE-PINNED 2026-12-16 — 📑 filings right after 📰 news: its own GET /chart-maps/filings read (filings spec §3.5).
    // RE-PINNED 2026-12-27 — 🔭 analyst_targets right after 📅 long_term: its own GET /chart-maps/analyst-targets read (analyst-targets spec §3.4).
    // RE-PINNED 2026-12-28 — 🔬 research_watch right after 🔭 analyst_targets: its own owner-only GET /chart-maps/research-watch read (research-watch spec §3.5).
    expect(nonBoard).toEqual(['hot_pullback', 'patterns', 'holdings', 'oversold', 'bnf_dip', 'gajjala', 'gajjala_audited', 'gajjala_1m', 'high_adr', 'gajjala_watch', 'gajjala_aplus', 'replays', 'order_flow', 'luk', 'stockfessor', 'ema_frames', 'bonde', 'session', 'signals', 'hot_sectors', 'news', 'filings', 'growth', 'long_term', 'analyst_targets', 'research_watch', 'gnt', 'potus', 'short_term_cross', 'catalysts', 'overnight', 'support']);   // RE-PINNED 2026-12-30 — ✂️ short_term_cross: its own GET /chart-maps/short-term-cross read (st_cross spec §3.9)
    for (const t of CM_TABS.filter((x) => !nonBoard.includes(x))) {
      expect(isBoardTab(t)).toBe(true);
    }
  });

  it('says out loud that the zoom changes the answer', () => {
    // The tab is worthless if a user reads 1M and 6M as two attempts at one
    // number rather than two different questions.
    const blurb = TAB_META.support.blurb;
    expect(TAB_META.support.label).toBe('Support Levels');
    expect(blurb).toMatch(/1-month/i);
    expect(blurb).toMatch(/1-year/i);
    expect(blurb).toMatch(/structural floor/i);
  });

  it('a typo in the tab name still lands on a real board', () => {
    expect(parseTab('suport')).toBe(DEFAULT_TAB);
    expect(parseTab('SUPPORT')).toBe('support');
  });
});


// ── Catalysts tab (Ajay 2026-09-05: "move catalyst tab in to Chart maps") ────
describe('the Catalysts tab', () => {
  it('sits beside Overnight — both are movers boards (Catalysts first since the 2026-09-06 most-used reorder)', () => {
    expect(CM_TABS.indexOf('overnight')).toBe(CM_TABS.indexOf('catalysts') + 1);
    expect(parseTab('catalysts')).toBe('catalysts');
    expect(parseTab('CATALYSTS')).toBe('catalysts');
  });

  it('is NOT a board tab — /chart-maps must never be fetched for it', () => {
    // The page branches on this flag; a board fetch for an unknown tab quietly
    // returns the VCP board under the Catalysts heading.
    expect(isBoardTab('catalysts')).toBe(false);
  });

  it('says what the board is, that it moved, how cards are ordered, and that it is not advice', () => {
    const { label, blurb } = TAB_META.catalysts;
    expect(label).toMatch(/Catalysts/);
    expect(blurb).toMatch(/chatter/i);
    expect(blurb).toMatch(/evidence/i);
    expect(blurb).toMatch(/moved here from its own page/i);
    expect(blurb).toMatch(/room to the first supply band/i);
    expect(blurb).toMatch(/open sky/i);
    expect(blurb).toMatch(/EOSE/);
    expect(blurb).toMatch(/CLYM/);
    expect(blurb).toMatch(/reversing off a demand band/i);
    expect(blurb).toMatch(/not advice/i);
    // NEGATIVE: an S/D surface — no book cites, no page numbers.
    expect(blurb).not.toMatch(/Minervini|TLSW|TTLAC|p\.\s*\d/);
  });

  it('a typo still lands on a real board (negative)', () => {
    expect(parseTab('catalyst')).toBe(DEFAULT_TAB);
  });
});


// ── the price axis (Ajay 2026-08-19: "add the #s to these graphs") ───────────
describe('priceTicks', () => {
  const d = { lo: 100, hi: 200 };

  it('produces round numbers a human reads without thinking', () => {
    const t = priceTicks(d, 200).map((x) => x.price);
    expect(t.length).toBeGreaterThan(2);
    // Every tick is a clean multiple of the chosen step, not 103.7 / 124.4.
    const step = t[1] - t[0];
    for (const p of t) expect(Math.abs(p / step - Math.round(p / step))).toBeLessThan(1e-9);
    expect([1, 2, 2.5, 5, 10, 20, 25, 50].some((n) => Math.abs(step - n) < 1e-9)).toBe(true);
  });

  it('keeps every tick inside the domain', () => {
    for (const t of priceTicks(d, 200)) {
      expect(t.price).toBeGreaterThanOrEqual(d.lo);
      expect(t.price).toBeLessThanOrEqual(d.hi);
    }
  });

  it('keeps every tick off the top and bottom edges', () => {
    // A label at y=0 is half-clipped; one at y=H collides with the month row.
    const H = 200, padY = 10;
    for (const t of priceTicks(d, H, padY)) {
      expect(t.y).toBeGreaterThan(padY);
      expect(t.y).toBeLessThan(H - padY);
    }
  });

  it('uses exactly the decimals the STEP needs, not the price magnitude', () => {
    expect(tickDecimals(50)).toBe(0);
    expect(tickDecimals(2)).toBe(0);
    expect(tickDecimals(2.5)).toBe(1);      // the one that was broken
    expect(tickDecimals(0.5)).toBe(1);
    expect(tickDecimals(0.25)).toBe(2);
    expect(tickDecimals(0.05)).toBe(2);
  });

  it('REGRESSION: a tick label always states the price its line is drawn at', () => {
    // A 2.5 step used to print BRKR's 52.5 and 57.5 gridlines as "53" and "58".
    // An axis that misreports its own position gets a stop placed off it.
    for (const d of [{ lo: 48.6, hi: 65.3 }, { lo: 520, hi: 791 },
                     { lo: 1.02, hi: 1.31 }, { lo: 131.7, hi: 170.8 }]) {
      for (const t of priceTicks(d, 320)) {
        expect(Number(t.text)).toBeCloseTo(t.price, 6);
      }
    }
  });

  it('handles a penny stock and a four-figure index without changing code', () => {
    const penny = priceTicks({ lo: 1.02, hi: 1.31 }, 200);
    const index = priceTicks({ lo: 4100, hi: 4900 }, 200);
    expect(penny.length).toBeGreaterThan(1);
    expect(index.length).toBeGreaterThan(1);
    expect(penny[0].text).toMatch(/^\d+\.\d+$/);       // decimals kept
    expect(index[0].text).toMatch(/^\d+$/);             // decimals dropped
  });

  it('never accumulates float error into the label text', () => {
    // p += step across 40 iterations is how you get "132.99999999999997".
    for (const t of priceTicks({ lo: 0.1, hi: 3.1 }, 300)) {
      expect(t.text.length).toBeLessThan(7);
    }
  });

  /* negatives */
  it('answers empty for a degenerate or impossible domain', () => {
    expect(priceTicks({ lo: 100, hi: 100 }, 200)).toEqual([]);
    expect(priceTicks({ lo: 200, hi: 100 }, 200)).toEqual([]);
    expect(priceTicks({ lo: NaN, hi: 200 }, 200)).toEqual([]);
    expect(priceTicks({ lo: 100, hi: Infinity }, 200)).toEqual([]);
    expect(priceTicks({ lo: 100, hi: 200 }, NaN)).toEqual([]);
  });

  it('is bounded — a pathological domain cannot emit thousands of ticks', () => {
    expect(priceTicks({ lo: 0, hi: 1e9 }, 200).length).toBeLessThanOrEqual(40);
  });
});

describe('dropCollidingTicks — the plan labels win', () => {
  const ticks = [
    { price: 100, y: 20, text: '100' },
    { price: 110, y: 60, text: '110' },
    { price: 120, y: 100, text: '120' },
  ];

  it('removes a tick that would print on top of a plan label', () => {
    // BUY / STOP / TARGET / NOW are the decision numbers; the scale is context.
    const out = dropCollidingTicks(ticks, [{ y: 62 }]);
    expect(out.map((t) => t.price)).toEqual([100, 120]);
  });

  it('keeps ticks that clear the label', () => {
    expect(dropCollidingTicks(ticks, [{ y: 200 }]).length).toBe(3);
  });

  it('is a no-op when there are no plan labels', () => {
    expect(dropCollidingTicks(ticks, [])).toEqual(ticks);
    expect(dropCollidingTicks(ticks, undefined as any)).toEqual(ticks);
  });

  it('drops rather than nudges — a gap reads as "a label is here"', () => {
    // Moving the tick would put a round number at a y that is not its price,
    // which is worse than not drawing it: the scale would be lying.
    const out = dropCollidingTicks(ticks, [{ y: 20 }, { y: 60 }, { y: 100 }]);
    expect(out).toEqual([]);
  });
});


// ── the right gutter (Ajay's META screenshot, 2026-08-19) ────────────────────
describe('gutterWidth', () => {
  it('REGRESSION: fits the label that was being clipped', () => {
    // The META tile rendered "overhead 553" and "support 527." — cut off at the
    // SVG's right edge, because PAD_R was a fixed 62 units in a 620 viewBox.
    const need = textWidth('overhead 553.67', 9.5);
    expect(need).toBeGreaterThan(62);                 // the old constant failed
    expect(gutterWidth(['overhead 553.67', 'support 527.64', 'now'], 9.5))
      .toBeGreaterThanOrEqual(need);
  });

  it('does not make a short-label tile pay for a long-label one', () => {
    const short = gutterWidth(['152.30', 'now'], 9.5);
    const long = gutterWidth(['overhead 553.67'], 9.5);
    expect(short).toBeLessThan(long);
  });

  it('is clamped at both ends so one bad label cannot eat the plot', () => {
    expect(gutterWidth([], 9.5)).toBe(GUTTER_MIN);
    expect(gutterWidth(['x'.repeat(400)], 9.5)).toBe(GUTTER_MAX);
    expect(gutterWidth(undefined as any, 9.5)).toBe(GUTTER_MIN);
  });

  it('treats every DIGIT as the same width — UI faces are tabular', () => {
    // '1' is not a narrow glyph in a tabular face. Treating it as one
    // under-measured "overhead 151.87" and let it overflow the gutter.
    expect(textWidth('111.11', 9.5)).toBeCloseTo(textWidth('555.55', 9.5), 6);
    expect(textWidth('1', 9.5)).toBeCloseTo(textWidth('8', 9.5), 6);
  });

  it('REGRESSION: a price full of 1s still fits the gutter it sized', () => {
    for (const label of ['overhead 151.87', 'support 111.11', 'now 1111.11']) {
      const g = gutterWidth([label], 9.5);
      // x starts at plotW + 4; the label must end inside the 620 viewBox.
      expect((620 - g) + 4 + textWidth(label, 9.5)).toBeLessThanOrEqual(620);
    }
  });

  it('textWidth grows with length and with font size', () => {
    expect(textWidth('1234567890', 10)).toBeGreaterThan(textWidth('123', 10));
    expect(textWidth('abc', 20)).toBeGreaterThan(textWidth('abc', 10));
    expect(textWidth('', 10)).toBe(0);
    expect(textWidth(null as any, 10)).toBe(0);
  });
});

// ── hover readout ("hover over prices at the level") ─────────────────────────
describe('priceAt', () => {
  const d = { lo: 100, hi: 200 };

  it('is the exact inverse of yFor', () => {
    for (const p of [100, 123.45, 150, 199.99, 200]) {
      expect(priceAt(yFor(p, d, 300, 8), d, 300, 8)).toBeCloseTo(p, 6);
    }
  });

  it('reads higher prices nearer the TOP of the chart', () => {
    expect(priceAt(20, d, 300)).toBeGreaterThan(priceAt(280, d, 300));
  });
});

describe('barIndexAt', () => {
  it('maps the left edge to the first bar and the right to the last', () => {
    expect(barIndexAt(0, 50, 620, 62)).toBe(0);
    expect(barIndexAt(620 - 62 - 0.01, 50, 620, 62)).toBe(49);
  });

  it('clamps rather than running off the end', () => {
    // The cursor can sit in the gutter; it should still read the last bar.
    expect(barIndexAt(9999, 50, 620, 62)).toBe(49);
    expect(barIndexAt(-40, 50, 620, 62)).toBe(0);
  });

  it('answers -1 for an empty series instead of NaN', () => {
    expect(barIndexAt(100, 0, 620, 62)).toBe(-1);
  });
});

describe('bandAt', () => {
  const bands: any = [
    { kind: 'demand', lo: 100, hi: 110 },
    { kind: 'supply', lo: 150, hi: 160 },
  ];

  it('names the band the cursor is inside, including its edges', () => {
    expect(bandAt(105, bands)?.kind).toBe('demand');
    expect(bandAt(100, bands)?.kind).toBe('demand');
    expect(bandAt(160, bands)?.kind).toBe('supply');
  });

  it('is null between bands and for junk', () => {
    expect(bandAt(130, bands)).toBeNull();
    expect(bandAt(NaN, bands)).toBeNull();
    expect(bandAt(105, [])).toBeNull();
    expect(bandAt(105, undefined as any)).toBeNull();
  });

  it('tolerates an inverted band rather than silently missing it', () => {
    expect(bandAt(105, [{ kind: 'demand', lo: 110, hi: 100 }] as any)).toBeTruthy();
  });
});

describe('tooltipPos', () => {
  it('flips to the left rather than running off the right edge', () => {
    // Clipping the readout would be the same defect the gutter fix addressed.
    const t = tooltipPos(540, 100, 104, 50, 560, 300);
    expect(t.x + 104).toBeLessThanOrEqual(560);
  });

  it('stays inside the top and bottom', () => {
    expect(tooltipPos(100, 0, 104, 50, 560, 300).y).toBeGreaterThanOrEqual(0);
    expect(tooltipPos(100, 300, 104, 50, 560, 300).y + 50).toBeLessThanOrEqual(300);
  });

  it('sits to the RIGHT of the cursor when there is room', () => {
    expect(tooltipPos(100, 150, 104, 50, 560, 300).x).toBeGreaterThan(100);
  });
});

describe('hoverLines + shortVol', () => {
  const bar = { t: '2026-08-19', o: 540.1, h: 548.22, l: 536.4, c: 539.89, v: 18011648 };

  it('reads date, OHLC and volume', () => {
    const out = hoverLines(bar as any);
    expect(out[0]).toBe('2026-08-19');
    expect(out.join(' ')).toContain('540.10');
    expect(out.join(' ')).toContain('C 539.89');
    expect(out.join(' ')).toContain('18.0M');
  });

  it('answers empty for no bar rather than a row of dashes', () => {
    expect(hoverLines(null)).toEqual([]);
    expect(hoverLines(undefined)).toEqual([]);
  });

  it('never prints a raw eight-figure volume', () => {
    expect(shortVol(18011648)).toBe('18.0M');
    expect(shortVol(903_000)).toBe('903K');
    expect(shortVol(2_400_000_000)).toBe('2.4B');
    expect(shortVol(42)).toBe('42');
  });

  it('degrades on missing or impossible volume', () => {
    expect(shortVol(null)).toBe('—');
    expect(shortVol(NaN)).toBe('—');
    expect(shortVol(-5)).toBe('—');
  });
});


// ── ICT tab (Ajay 2026-09-03, late) ──────────────────────────────────────────
// "create a new chart maps tab for ICT Strategy, replace supply tab with this
// new tab." Was the Into Supply tab (2026-08-20 → 2026-09-03).
describe('the ICT tab', () => {
  it('replaced Into Supply; since the 2026-09-06 most-used reorder it sits behind the SEPA slices (study board, no edge measured 2026-09-04)', () => {
    expect(CM_TABS.indexOf('ict')).toBe(CM_TABS.indexOf('topping') + 1);
    expect(CM_TABS.indexOf('ict')).toBeGreaterThan(CM_TABS.indexOf('quick_bounce'));
    expect(CM_TABS).not.toContain('supply');
    expect(parseTab('ict')).toBe('ict');
    expect(parseTab(' ICT ')).toBe('ict');
  });

  it('an old ?tab=supply bookmark lands on ICT, not on the VCP fallback', () => {
    // Same slot, same neighbourhood; the backend keeps "supply" in TABS so
    // the redirect is only a frontend concern. Documented in parseTab.
    expect(parseTab('supply')).toBe('ict');
    expect(parseTab('SUPPLY')).toBe('ict');
    // …and the copy for the retired tab is still there for anything that
    // indexes TAB_META directly.
    expect(TAB_META.supply.label).toBe('Into Supply');
  });

  it('is a BOARD, unlike the per-ticker Support Levels tab beside the cluster', () => {
    expect(isBoardTab('ict')).toBe(true);
    expect(isBoardTab('support')).toBe(false);
  });

  it('does not collide with the Support Levels tab', () => {
    expect(TAB_META.ict.label).toBe('ICT');
    expect(TAB_META.ict.label).not.toBe(TAB_META.support.label);
    expect(parseTab('support')).toBe('support');
  });

  it('copy states the concepts in his words and names the source', () => {
    // The blurb is the one paragraph he reads before the tiles. It must say
    // what a manipulation IS (no displacement), that the 60m loop is dormant
    // until a daily level is tapped, what confirms (new FVG + MSS), where the
    // entry and the target are, and that every un-cited number is his own.
    const blurb = TAB_META.ict.blurb;
    expect(blurb).toMatch(/manipulation/i);
    expect(blurb).toMatch(/fails to close through/i);
    expect(blurb).toMatch(/60-minute/i);
    expect(blurb).toMatch(/tap/i);
    expect(blurb).toMatch(/fair value gap/i);
    expect(blurb).toMatch(/market structure shift|MSS/);
    expect(blurb).toMatch(/inverted FVG/i);
    expect(blurb).toMatch(/external liquidity/i);
    expect(blurb).toMatch(/owner setting/i);
    expect(blurb).toContain(ICT_SOURCE.label);
    expect(ICT_SOURCE.url).toBe('https://www.youtube.com/watch?v=Q7Ryv1M7CvI');
    expect(ICT_SOURCE.timestamps.map((t) => t.at)).toEqual(['02:39', '03:57', '05:30']);
  });

  it('copy carries no moving average and no SEPA book cite — purely price action', () => {
    // Ajay: "purely price-action". The SEPA book is another strategy's
    // authority and must not leak into this one.
    const blurb = TAB_META.ict.blurb;
    expect(blurb).not.toMatch(/\b(ema|sma|vwap|moving average)\b/i);
    expect(blurb).not.toMatch(/TLSW|TTLAC|Minervini|\bp\.\s*\d/);
  });

  it('sends bias and micro only on the ict tab and only off their defaults', () => {
    expect(boardQuery({ tab: 'ict' })).toBe('tab=ict');
    expect(boardQuery({ tab: 'ict', bias: 'all', micro: '60m' })).toBe('tab=ict');
    expect(boardQuery({ tab: 'ict', bias: 'bullish' })).toBe('tab=ict&bias=bullish');
    expect(boardQuery({ tab: 'ict', bias: 'bearish', micro: '15m' }))
      .toBe('tab=ict&bias=bearish&micro=15m');
    expect(boardQuery({ tab: 'ict', micro: '15m' })).toBe('tab=ict&micro=15m');
    // leaked onto another board they would just split its cache key
    expect(boardQuery({ tab: 'zones', bias: 'bullish', micro: '15m' })).toBe('tab=zones');
    expect(boardQuery({ tab: 'vcp', bias: 'bearish' })).toBe('tab=vcp');
  });

  it('does not send the demand universe — the ICT universe is fixed server-side', () => {
    // big_cap_universe() on the backend; a universe param here would claim a
    // choice the engine does not offer.
    expect(boardQuery({ tab: 'ict', universe: 'sp500' })).toBe('tab=ict');
  });

  it('parses bias and micro with the server defaults as the fallback', () => {
    expect(parseBias('bullish')).toBe('bullish');
    expect(parseBias(' Bearish ')).toBe('bearish');
    expect(parseBias('all')).toBe('all');
    expect(parseBias('long')).toBe(DEFAULT_ICT_BIAS);
    expect(parseBias('')).toBe('all');
    expect(parseBias(null)).toBe('all');
    expect(parseBias(undefined)).toBe('all');
    expect(parseMicro('15m')).toBe('15m');
    expect(parseMicro(' 15M ')).toBe('15m');
    expect(parseMicro('60m')).toBe('60m');
    expect(parseMicro('5m')).toBe(DEFAULT_ICT_MICRO);     // not offered
    expect(parseMicro('daily')).toBe('60m');
    expect(parseMicro(null)).toBe('60m');
    // the menus offer exactly what the parsers accept
    expect(ICT_BIASES.map((b) => b.key)).toEqual(['all', 'bullish', 'bearish']);
    expect(ICT_MICROS.map((m) => m.key)).toEqual(['60m', '15m']);
    expect(DEFAULT_ICT_BIAS).toBe('all');
    expect(DEFAULT_ICT_MICRO).toBe('60m');
  });

  it('lists the owner constants from the payload, known ones first, in rule order', () => {
    const rows = ictParamRows({
      STOP_BUFFER_ATR: 0.2, consol_min_bars: 5, zzz_new_thing: 7, TAP_TOL_PCT: 0.25,
      aaa_other: 'x',
    });
    expect(rows.map((r) => r.key))
      .toEqual(['consol_min_bars', 'TAP_TOL_PCT', 'STOP_BUFFER_ATR', 'aaa_other', 'zzz_new_thing']);
    // known keys get their plain-language label regardless of case…
    expect(rows[0].label).toBe(ICT_PARAM_LABELS.consol_min_bars);
    expect(rows[2].label).toBe(ICT_PARAM_LABELS.stop_buffer_atr);
    // …unknown ones still render by name so a new constant can never hide
    expect(rows[4]).toEqual({ key: 'zzz_new_thing', label: 'zzz_new_thing', value: '7', fromVideo: false });
    expect(rows[3].value).toBe('x');
    // a flat map has no provenance flag: every entry is an owner rule
    expect(rows.every((r) => r.fromVideo === false)).toBe(true);
  });

  it('takes the backend contract — a LIST of {key, value, from_video, note} — and keeps the video values apart', () => {
    // ict/engine.py params() sends this shape (test_ict.py iterates p["key"]).
    // Rendering it as a flat map would list nothing (every entry is an
    // object), and worse, would print FRACTAL_WINDOW under "not from the video".
    const rows = ictParamRows([
      { key: 'FRACTAL_WINDOW', value: 1, from_video: true, note: 'video' },
      { key: 'STACK_MIN', value: 2, from_video: true, note: 'video' },
      { key: 'ATR_PERIOD', value: 14, from_video: false, note: 'owner rule — not from the video' },
      { key: 'CONSOL_MIN_BARS', value: 5, from_video: false, note: 'owner rule — not from the video' },
      { key: 'TAP_TOL_PCT', value: 0.25, from_video: false, note: 'owner rule — not from the video' },
      { key: 'GRADE_MSS', value: 30, from_video: false, note: 'owner rule — not from the video' },
      { key: 'BRAND_NEW', value: 'y', note: 'owner rule — not from the video' },   // no flag → owner
      { key: 'NESTED', value: { a: 1 }, from_video: false },                     // nested → skipped
      { key: '', value: 3 }, { value: 4 }, null, 'junk', [1, 2],                // malformed → skipped
    ] as any);
    expect(rows.map((r) => r.key))
      .toEqual(['FRACTAL_WINDOW', 'STACK_MIN', 'ATR_PERIOD', 'CONSOL_MIN_BARS', 'TAP_TOL_PCT', 'GRADE_MSS', 'BRAND_NEW']);
    expect(rows.filter((r) => r.fromVideo).map((r) => r.key)).toEqual(['FRACTAL_WINDOW', 'STACK_MIN']);
    expect(rows.find((r) => r.key === 'BRAND_NEW')).toEqual({ key: 'BRAND_NEW', label: 'BRAND_NEW', value: 'y', fromVideo: false });
    // the upper-case backend keys still get their plain-language labels
    expect(rows[0].label).toBe(ICT_PARAM_LABELS.fractal_window);
    expect(rows[2].label).toBe(ICT_PARAM_LABELS.atr_period);
    expect(rows[5].label).toBe(ICT_PARAM_LABELS.grade_mss);
    expect(rows[4].value).toBe('0.25');
    // an empty list, or one with nothing usable, draws nothing
    expect(ictParamRows([])).toEqual([]);
    expect(ictParamRows([null, 'x', {}] as any)).toEqual([]);
  });

  it('owner-constant rows degrade to nothing on a missing or malformed payload', () => {
    expect(ictParamRows(undefined)).toEqual([]);
    expect(ictParamRows(null)).toEqual([]);
    expect(ictParamRows({})).toEqual([]);
    expect(ictParamRows('nope' as any)).toEqual([]);
    expect(ictParamRows(42 as any)).toEqual([]);
    // nulls and nested objects are skipped, not stringified into "[object Object]"
    expect(ictParamRows({ a: null, b: { c: 1 } as any, budget_sec: 120 }))
      .toEqual([{ key: 'budget_sec', label: ICT_PARAM_LABELS.budget_sec, value: '120', fromVideo: false }]);
  });

  it('every owner-constant label says what the number is, and none cites the video', () => {
    // They are house values. A label reading like a rule from the source
    // would be the exact false claim the owner table exists to prevent.
    for (const [k, label] of Object.entries(ICT_PARAM_LABELS)) {
      expect(k).toBe(k.toLowerCase());
      expect(label.length).toBeGreaterThan(5);
      expect(label).not.toMatch(/video|rogers|\d{2}:\d{2}/i);
    }
    for (const k of ['consol_min_bars', 'consol_max_atr', 'displace_max_atr', 'displace_min_atr',
                     'confirm_max_bars', 'n_swings', 'tap_lookback', 'tap_tol_pct',
                     'entry_tol_pct', 'stop_buffer_atr', 'micro_max', 'budget_sec',
                     // every key ict/engine.py params() actually sends (2026-09-03)
                     'fractal_window', 'stack_min', 'atr_period', 'mss_fvg_within_bars',
                     'stack_lookback_bars', 'ict_ttl_sec', 'keep_days', 'macro_min_bars',
                     'micro_min_bars', 'macro_fvg_lookback', 'macro_fvg_keep', 'liq_window',
                     'grade_manipulation', 'grade_displacement', 'grade_mss', 'grade_entry']) {
      expect(ICT_PARAM_LABELS).toHaveProperty(k);
    }
  });

  it('the source line takes the stamps as strings OR as {at, rule} objects', () => {
    // The backend contract says `timestamps: [...]`; the frontend's own copy
    // is {at, rule} objects. Either shape must print the bare stamps — never
    // "[object Object]" — and the video link must be a real http URL.
    const video = 'https://www.youtube.com/watch?v=Q7Ryv1M7CvI';
    expect(ictSource({ video, timestamps: ['02:39', '03:57', '05:30'] }))
      .toEqual({ url: video, stamps: '02:39 · 03:57 · 05:30' });
    expect(ictSource({ video, timestamps: [{ at: '02:39', rule: 'no displacement' }, { at: '05:30' }] }))
      .toEqual({ url: video, stamps: '02:39 · 05:30' });
    // mixed and junk entries: strings and {at} survive, the rest is dropped
    expect(ictSource({ video, timestamps: ['02:39', null, { rule: 'x' }, {} as any, '', 7 as any, { at: ' 03:57 ' }] }).stamps)
      .toBe('02:39 · 03:57');
    expect(ictSource({ video, timestamps: [] }).stamps).not.toMatch(/object/i);
  });

  it('the source line falls back to the frontend copy when the payload has none', () => {
    const fallback = ICT_SOURCE.timestamps.map((t) => t.at).join(' · ');
    const video = ICT_SOURCE.url;
    expect(ictSource(undefined)).toEqual({ url: ICT_SOURCE.url, stamps: fallback });
    expect(ictSource(null)).toEqual({ url: ICT_SOURCE.url, stamps: fallback });
    expect(ictSource({})).toEqual({ url: ICT_SOURCE.url, stamps: fallback });
    expect(ictSource({ video: '', timestamps: null })).toEqual({ url: ICT_SOURCE.url, stamps: fallback });
    // only junk stamps → the fallback list, not an empty bracket
    expect(ictSource({ video, timestamps: [null, {} as any] }).stamps).toBe(fallback);
    // a non-http "video" is not a link anyone should click
    expect(ictSource({ video: 'javascript:alert(1)' }).url).toBe(ICT_SOURCE.url);
    expect(ictSource({ video: 'watch?v=Q7Ryv1M7CvI' }).url).toBe(ICT_SOURCE.url);
    expect(ictSource('nope' as any)).toEqual({ url: ICT_SOURCE.url, stamps: fallback });
  });

  it('the tile legend names every overlay the backend draws', () => {
    const labels = ICT_LEGEND.map((l) => l.label);
    for (const want of ['accumulation', 'IFVG', 'entry', 'MANIP', 'MSS', 'STOP / TARGET']) {
      expect(labels).toContain(want);
    }
    expect(labels.some((l) => /key low/.test(l))).toBe(true);
    for (const l of ICT_LEGEND) {
      expect(l.glyph).toBeTruthy();
      expect(l.hint.length).toBeGreaterThan(10);
    }
    expect(new Set(labels).size).toBe(labels.length);        // no duplicate rows
  });
});

// ── 0DTE tab (Ajay 2026-08-24) ───────────────────────────────────────────────
describe('the 0DTE tab', () => {
  it('is registered after the structure tabs and before the ledger ones', () => {
    // It is the only tab reading LIVE option chains rather than a cached equity
    // scan, so it deliberately does not sit adjacent to the boards it could be
    // mistaken for.
    expect(CM_TABS.indexOf('zero_dte')).toBeGreaterThan(CM_TABS.indexOf('support'));
    expect(CM_TABS.indexOf('zero_dte')).toBeLessThan(CM_TABS.indexOf('winners'));
    expect(parseTab('zero_dte')).toBe('zero_dte');
  });

  it('is a board tab, so the page fetches it like the others', () => {
    // Unlike `support`, which takes a ticker and computes on request.
    expect(isBoardTab('zero_dte')).toBe(true);
  });

  it('explains the sigma figure, because a raw percentage is not comparable', () => {
    // SPY needed 0.06% and TSLA 0.94% on 2026-08-24. Without the scale those
    // two numbers invite exactly the wrong conclusion.
    const b = TAB_META.zero_dte.blurb;
    expect(b).toMatch(/expected move/i);
    expect(b).toMatch(/SPY/);
    expect(b).toMatch(/TSLA/);
  });

  it('says a pin is the thing working AGAINST a premium buyer', () => {
    // A pin is good news to a seller. This board is for a buyer, and the copy
    // must not borrow the seller's reading of it.
    const b = TAB_META.zero_dte.blurb;
    expect(b).toMatch(/PINNED/);
    expect(b).toMatch(/suppress|fighting/i);
    expect(b).toMatch(/AMPLIFYING/);
  });

  it('states the theta reality and that nothing here is backtested', () => {
    // The two facts that make this different from every other tab. Measured:
    // theta ran 787% of premium on SPY's own suggestion.
    const b = TAB_META.zero_dte.blurb;
    expect(b).toMatch(/theta/i);
    expect(b).toMatch(/exceeds the entire premium/i);
    expect(b).toMatch(/no intraday option history/i);
    expect(b).toMatch(/recorded and graded/i);
  });
});

describe('scan freshness — parseScanTs / scanStamp / dataThrough', () => {
  // Why these exist: 2026-08-25, the same tiles two days running (a weekend
  // plus one flat session) read as "is this even updating?". The board was
  // fresh but carried no proof. The stamp is that proof — and it must refuse
  // to fake one when the server sent nothing.
  const NOW = Date.parse('2026-08-25T15:00:00Z');

  it('parses the demand cache ISO as_of', () => {
    expect(parseScanTs('2026-08-25T14:56:00Z')).toBe(Date.parse('2026-08-25T14:56:00Z'));
  });

  it('parses epoch seconds AND epoch ms to the same instant', () => {
    const ms = Date.parse('2026-08-25T14:00:00Z');
    expect(parseScanTs(ms)).toBe(ms);
    expect(parseScanTs(ms / 1000)).toBe(ms);
  });

  it('refuses garbage: null, empty, non-date text, NaN, zero', () => {
    for (const bad of [null, undefined, '', 'not a date', NaN, 0, -5]) {
      expect(parseScanTs(bad as never)).toBeNull();
    }
  });

  it('renders just now, minutes, hours, days at the right boundaries', () => {
    expect(scanStamp(NOW - 30_000, NOW)).toBe('Scanned just now');
    expect(scanStamp(NOW - 4 * 60_000, NOW)).toBe('Scanned 4m ago');
    expect(scanStamp(NOW - 3 * 3600_000, NOW)).toBe('Scanned 3h ago');
    expect(scanStamp(NOW - 2 * 86400_000, NOW)).toBe('Scanned 2d ago');
  });

  it('clamps a future timestamp (clock skew) to just now instead of lying', () => {
    expect(scanStamp(NOW + 600_000, NOW)).toBe('Scanned just now');
  });

  it('renders NOTHING when the server sent no timestamp — no fake reassurance', () => {
    expect(scanStamp(null, NOW)).toBeNull();
    expect(scanStamp(undefined, NOW)).toBeNull();
  });

  const bar = (t: string) => ({ t, o: 1, h: 1, l: 1, c: 1, v: 1 });

  it('data-through is the NEWEST last bar across tiles, not the first tile', () => {
    const tiles = [
      { bars: [bar('2026-08-21'), bar('2026-08-24')] },
      { bars: [bar('2026-08-25')] },
      { bars: [] },
    ];
    expect(dataThrough(tiles)).toBe('data through Aug 25');
  });

  it('answers null for no tiles, barless tiles, and malformed dates', () => {
    expect(dataThrough(null)).toBeNull();
    expect(dataThrough([])).toBeNull();
    expect(dataThrough([{ bars: [] }, {}])).toBeNull();
    expect(dataThrough([{ bars: [bar('garbage')] }])).toBeNull();
  });
});

describe('the Deep Demand tab', () => {
  it('is registered inside the zone cluster and parses', () => {
    expect(CM_TABS.includes('deep_demand')).toBe(true);
    expect(parseTab('deep_demand')).toBe('deep_demand');
    expect(isBoardTab('deep_demand')).toBe(true);
  });

  it('states both halves of the screen AND the trend-gate honesty line', () => {
    // Ajay 2026-08-25: "penalized stocks that actually have good revenue but
    // market does not realize it" + "so we are not catching falling knives".
    // The copy must carry the gate's NAME and floor (it is Bonde's number,
    // not ours) and say these names fail the trend gate on purpose.
    const b = TAB_META.deep_demand.blurb;
    // 2026-09-16: the screen is no longer "the first band broke, here is the
    // second" — it is a WALK down the served bands, so the copy names the depth
    // the constant allows instead of the word "second". Retuned the same day for
    // level 4 (Ajay: "can you do level 4 and give me filters for that"), which
    // is the CEILING the four-band served window can express.
    expect(b).toMatch(/crossed one or more demand bands and are arriving at the next level down/);
    expect(b).toMatch(/2nd, the 3rd or the 4th/);
    // NEGATIVE: the old 3-deep claim is gone, not merely joined by the new one.
    expect(b).not.toMatch(/2nd or the 3rd/);
    expect(b).toMatch(/Bonde/);
    expect(b).toMatch(/5% YoY floor/);
    expect(b).toMatch(/falling knife/i);
    expect(b).toMatch(/fail the trend gate by design/i);
  });

  it('says the chart draws EVERY crossed level, not just the first one', () => {
    // Ajay 2026-09-16, with a screenshot of a tile: "there are two level of
    // support in this chart and the price is at the second level of support."
    // The picture is the ask, so the copy has to promise the picture.
    const b = TAB_META.deep_demand.blurb;
    expect(b).toMatch(/Red bands are the levels already crossed, each labelled 1st \/ 2nd/);
    expect(b).toMatch(/green is the level being entered/);
    expect(b).toMatch(/the tile names the count once more than one was crossed/);
  });

  // NEGATIVE — the old single-broken-band claim is GONE, not merely joined by
  // the new one, and the house word is "reversal": "bounce" must never appear
  // on a surface Ajay reads.
  it('NEGATIVE — no "bounce", and the old first-band-only sentence is gone', () => {
    const b = TAB_META.deep_demand.blurb;
    expect(b).not.toMatch(/bounce/i);
    expect(b).not.toMatch(/broke their FIRST demand band and are arriving at the second/);
    expect(b).not.toMatch(/Red band is the broken first level/);
  });

  // NEGATIVE — depth is UNMEASURED (band_structure 2026-09-16 read no_signal on
  // the adjacent claim, and a bigger first support band measured HARMFUL). The
  // blurb must say that out loud and must never sell depth as an edge.
  it('NEGATIVE — depth is named as unmeasured and never ranked', () => {
    const b = TAB_META.deep_demand.blurb;
    // 2026-09-16 (level 4 + the chips): the filter NARROWS and must never be
    // read as an ordering, so the sentence now says both halves.
    expect(b).toMatch(/Depth is not a measured edge — the filter narrows, it never ranks: a 4th- or 3rd-level name is not placed above a closer 2nd-level one/);
    expect(b).not.toMatch(/deeper .{0,30}(better|stronger|outperform)/i);
    expect(b).not.toMatch(/(3rd|4th)-level names? (win|outperform|beat)/i);
  });

  it('says four is the WINDOW’s ceiling and that the chips filter, with counts', () => {
    // Ajay 2026-09-16: "can you do level 4 and give me filters for that". Four
    // is arithmetic — the board is served the four bands nearest the price — so
    // the copy must present it as a limit, never as a chosen depth.
    const b = TAB_META.deep_demand.blurb;
    expect(b).toMatch(/Four is as deep as this window goes/);
    expect(b).toMatch(/four bands nearest the price/);
    expect(b).toMatch(/arithmetic ceiling, not a preference/);
    expect(b).toMatch(/chips filter the board to the arrival levels/);
    expect(b).toMatch(/turning every one off means all of them rather than nothing/);
    expect(b).toMatch(/how many names that level would show right now/);
  });

  it('teaches the inflow layer — what 💰 and 🔻 mean and how they rank', () => {
    // Ajay 2026-08-25: "very bearish from institutions and retailer we are
    // looking for bullish momentum stocks and inflow signals for these."
    const b = TAB_META.deep_demand.blurb;
    expect(b).toMatch(/money flowing back in/i);
    expect(b).toMatch(/CMF-20/);
    expect(b).toMatch(/volume-day counts/i);
    // 2026-09-03: money flow no longer sorts the board on its own — proximity
    // does, CMF decides ties within a distance bucket (demand_order.py).
    expect(b).toMatch(/within a distance bucket money flow \(CMF\) ranks/);
    expect(b).not.toMatch(/sort first/i);
    expect(b).toMatch(/sellers are still in control/i);
  });
});

describe('the Gabbar Levels tab', () => {
  it('is registered next to Deep Demand and parses', () => {
    expect(CM_TABS.includes('gabbar')).toBe(true);
    expect(parseTab('gabbar')).toBe('gabbar');
    expect(isBoardTab('gabbar')).toBe(true);
  });

  it('attributes the levels, admits they are judgment, and names the gate', () => {
    // These are a person's hand-drawn bands from a dated snapshot. The copy
    // must say whose, that it is not a computation, and that the Bonde read
    // still runs on declining-sales names.
    const b = TAB_META.gabbar.blurb;
    expect(b).toMatch(/veerenj/);
    expect(b).toMatch(/not a computation/i);
    expect(b).toMatch(/Bonde/);
    expect(b).toMatch(/snapshot date/i);
  });

  it('says weak-sales names are FLAGGED, not hidden (review 2026-09-14, G5)', () => {
    // The board has shown declining-revenue names with a 📉 chip, ranked
    // last, since 2026-08-27 ("dont suppress show with a chip"); the blurb
    // kept saying they were hidden. The copy must match the board.
    const b = TAB_META.gabbar.blurb;
    expect(b).toMatch(/📉 chip/);
    expect(b).toMatch(/ranks last/);
    expect(b).toMatch(/flagged, not hidden/);
    // NEGATIVE: the old claim is gone for good.
    expect(b).not.toMatch(/is hidden/);
    expect(b).not.toMatch(/sales gate applies/);
  });
});

describe('the S3 Topping tab', () => {
  it('is registered beside VCP (same scan file, short side) and parses', () => {
    expect(CM_TABS[CM_TABS.indexOf('vcp') + 1]).toBe('topping');
    expect(parseTab('topping')).toBe('topping');
    expect(isBoardTab('topping')).toBe(true);
  });

  it('cites the books, names the trigger, and states the risk plainly', () => {
    // Ajay 2026-08-25: shorts need "S3 topping stage" + aggressive
    // distribution "and any other indicators that are in the book". The copy
    // must carry the page cites (they came from the RAG, both books), call
    // the 200-day break what it is, and never read as an inverted buy list.
    const b = TAB_META.topping.blurb;
    expect(b).toMatch(/Stage 3 topping/i);
    expect(b).toMatch(/TLSW pp\.73-76/);
    expect(b).toMatch(/p\.90/);
    expect(b).toMatch(/TTLAC §9/);
    expect(b).toMatch(/200-day/);
    expect(b).toMatch(/fundamentals lag at tops/i);
    expect(b).toMatch(/not.*backtested|Nothing here is backtested/i);
    expect(b).toMatch(/unlimited/);
  });
});

/* ── timeTicks — intraday session ticks (Ajay 2026-09-02, live frame) ────── */
import { timeTicks } from './chartMaps';

const mkBar = (t: string) => ({ t, o: 1, h: 1, l: 1, c: 1, v: 0 });

describe('timeTicks', () => {
  it('falls back to month ticks on daily bars', () => {
    const ticks = timeTicks([mkBar('2026-08-28'), mkBar('2026-09-01'), mkBar('2026-09-02')]);
    expect(ticks.map((t) => t.label)).toEqual(["Aug '26", 'Sep']);
  });

  it('ticks the open on the first RTH bar, since stamps are right-labelled', () => {
    // REGRESSION (review 2026-09-02): an exact '09:30' match never fired —
    // the resampler labels [09:30,09:45) as 09:45.
    const bars = [
      { ...mkBar('2026-09-01 16:00') },
      { ...mkBar('2026-09-02 08:00'), s: 'pre' },
      { ...mkBar('2026-09-02 09:30'), s: 'pre' },   // the [09:25,09:30) bucket
      { ...mkBar('2026-09-02 09:35') },             // first real RTH bar
      { ...mkBar('2026-09-02 16:00') },
    ];
    expect(timeTicks(bars).map((t) => t.label)).toEqual(['Sep 1', 'Sep 2', 'open', '16:00']);
  });

  it('REGRESSION: thins day ticks too — a 47-session hourly frame is not 48 labels', () => {
    const bars: ReturnType<typeof mkBar>[] = [];
    for (let d = 1; d <= 20; d++) {
      const day = `2026-09-${String(d).padStart(2, '0')}`;
      bars.push(mkBar(`${day} 10:00`), mkBar(`${day} 12:00`), mkBar(`${day} 16:00`));
    }
    expect(timeTicks(bars, 8).length).toBeLessThanOrEqual(8);
  });

  it('keeps every day boundary while they still fit', () => {
    const bars: ReturnType<typeof mkBar>[] = [];
    for (let d = 1; d <= 6; d++) {
      bars.push(mkBar(`2026-09-0${d} 08:00`), mkBar(`2026-09-0${d} 09:30`), mkBar(`2026-09-0${d} 16:00`));
    }
    const ticks = timeTicks(bars, 8);
    expect(ticks.length).toBeLessThanOrEqual(8);
    expect(ticks.filter((t) => /^Sep/.test(t.label)).length).toBe(6);
  });
});


describe('Quick Bounce tab (Ajay 2026-09-06)', () => {
  it('is a board tab after Deep Demand, room-gated, with the honest blurb', () => {
    expect(CM_TABS.indexOf('quick_bounce')).toBe(CM_TABS.indexOf('deep_demand') + 1);
    expect(isBoardTab('quick_bounce')).toBe(true);
    expect(ROOM_TABS).toContain('quick_bounce');
    expect(TAB_META.quick_bounce.label).toMatch(/Quick Reversal/);
    const b = TAB_META.quick_bounce.blurb;
    expect(b).toMatch(/SAME DAY/);
    expect(b).toMatch(/gapped up 2%\+/);
    expect(b).toMatch(/3\+ visits and a quick rate of 50%\+/);
    expect(b).toMatch(/not a forecast/);
    expect(b).toMatch(/did not carry over/);
  });

  it('quickBounceStudyText / quickBouncePersistenceText say the numbers plainly and are null-safe', () => {
    expect(quickBounceStudyText(null)).toBe('');
    expect(quickBounceStudyText({ studied: 1700, events: 9000, quick_rate_pct: 27.4, placebo_rate_pct: 14.9, edge_pts: 12.5, first_day_rate_pct: 14.5, qualifying: 120 }))
      .toBe('1700 names · 9000 band visits · quick 27% vs 15% on any day (+13 pts) · first-day 15% · 120 on the list');
    expect(quickBounceStudyText({ events: 10, studied: 2 })).toBe('2 names · 10 band visits · quick — vs — on any day · first-day — · 0 on the list');
    expect(quickBouncePersistenceText(null)).toBe('');
    expect(quickBouncePersistenceText({ note: 'too few events' })).toBe('Persistence: too few events.');
    expect(quickBouncePersistenceText({ top_q_second_half_pct: 44.9, bottom_q_second_half_pct: 39.1, gap_pts: 5.8, rank_corr: 0.107 }))
      .toBe('Persistence: names ranked in the top quarter by their first-half quick rate ran 45% in the second half vs 39% for the bottom quarter (+6 pts, rank corr 0.11) — the ranking carries over weakly.');
    expect(quickBouncePersistenceText({ top_q_second_half_pct: 30, bottom_q_second_half_pct: 31, gap_pts: -1, rank_corr: null })).toMatch(/does not carry over/);
    expect(quickBouncePersistenceText({ top_q_second_half_pct: 60, bottom_q_second_half_pct: 30, gap_pts: 30 })).toMatch(/ranking carries over\./);
  });
});


// ── Most-used tabs first (Ajay 2026-09-06: "Move most used tabs to the
// beginning of the list") ────────────────────────────────────────────────────
// Nothing had ever recorded which tab was open (page views log the pathname
// only), so this order is the first cut from where his alerts and asks land;
// the page now counts every tab open so the next cut is measured.
describe('tab order — most-used first', () => {
  it('leads with the three demand boards, in the order the alerts land on them', () => {
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
  });

  it('keeps the SEPA slices and the no-edge ICT study board behind every S/D read', () => {
    const sd: CmTab[] = ['zones', 'deep_demand', 'quick_bounce', 'breaking', 'hot_pullback', 'session', 'signals', 'catalysts', 'overnight', 'gabbar'];
    const lastSd = Math.max(...sd.map((t) => CM_TABS.indexOf(t)));
    for (const t of ['vcp', 'topping', 'ict'] as CmTab[]) {
      expect(CM_TABS.indexOf(t)).toBeGreaterThan(lastSd);
    }
    // `topping` still sits beside `vcp` — two slices of one SEPA scan file.
    expect(CM_TABS.indexOf('topping')).toBe(CM_TABS.indexOf('vcp') + 1);
  });

  it('opens a bare /chart-maps on the first tab, not on a separate constant', () => {
    expect(DEFAULT_TAB).toBe(CM_TABS[0]);
    expect(parseTab(null)).toBe(CM_TABS[0]);
    expect(parseTab('garbage')).toBe(CM_TABS[0]);
  });

  it('names the usage key the order will be re-cut from', () => {
    expect(tabUsageKey('zones')).toBe('chart-maps:tab:zones');
    expect(tabUsageKey('quick_bounce')).toBe('chart-maps:tab:quick_bounce');
    // Under the tracker's 80-char key cap for every tab.
    for (const t of CM_TABS) expect(tabUsageKey(t).length).toBeLessThan(80);
  });

  it('still lists every tab exactly once (NEGATIVE: nothing lost or doubled in the reorder)', () => {
    expect(new Set(CM_TABS).size).toBe(CM_TABS.length);
    // WIDENED 2026-10-16 — 🕯️ doji_sweep after 🚩 gajjala
    // WIDENED 2026-10-27 — 🚩 gajjala_1m after 🚩 gajjala (BUILD_SPEC27)
    // WIDENED 2026-11-01 — 🧪 gajjala_audited after 🚩 gajjala (gg-audited spec §3.8)
    // WIDENED 2026-11-01 — 🥇 luk after 🚩 gajjala_1m (luk spec §3.13)
    // WIDENED 2026-11-12 — 📅 long_term after 🚀 growth (long-term spec §3.13)
    // WIDENED 2026-11-15 — 👀 gajjala_watch after 🚩 gajjala_1m (gajjala-watch spec §3.8)
    // WIDENED 2026-11-17 — 🎬 replays right after 📅 long_term (replays spec §7 #2)
    // WIDENED 2026-12-07 — 🧱 order_flow right after 🎬 replays (orderflow-tab spec §7 #11)
    // WIDENED 2026-12-09 — 🪫 oversold right after 🎢 high_beta (oversold spec §4.5)
    // RE-PINNED 2026-12-10 — 🇯🇵 bnf_dip right after 🪫 oversold (bnftab spec §4.3)
    expect(CM_TABS).toHaveLength(56);   // RE-PINNED 2026-12-30 +short_term_cross, hidden (st_cross spec §3.9); RE-PINNED 2026-12-28 +research_watch (research-watch spec §7 #13); RE-PINNED 2026-12-27 +analyst_targets (analyst-targets spec §7 #12); RE-PINNED 2026-12-20 +golden_cross (golden-cross spec §4 main-session); RE-PINNED 2026-12-16 +filings (filings spec §1.5); RE-PINNED 2026-12-13 +stockfessor (stockfessor spec §1.6); +gajjala_aplus 2026-12-13 (ptag spec §4.6); +bnf_dip 2026-12-10; +oversold 2026-12-09; +high_adr 2026-12-07; +order_flow 2026-12-07; +replays 2026-11-17; +gajjala_watch 2026-11-15; +long_term 2026-11-12; +luk 2026-11-01; +gajjala_audited 2026-11-01; +gajjala_1m 2026-10-27; +doji_sweep 2026-10-16; +high_beta 2026-10-14; +gajjala 2026-10-13; +drop10 2026-10-05; +fallen 2026-10-02; +resiliency 2026-09-30; +ath 2026-09-29; +dual_momentum 2026-09-29; +key_levels 2026-09-28; +hot_sectors, +growth 2026-09-11; +gnt 2026-09-12; +keltner, +amd, +bonde 2026-09-13; +holdings 2026-09-14; +ipo, +potus 2026-09-20; +ema_frames 2026-09-23; +news 2026-09-24
    expect(CM_TABS).not.toContain('supply');
    expect(Object.keys(TAB_META).filter((k) => k !== 'supply').sort()).toEqual([...CM_TABS].sort());
  });
});


// ── 🚀 Breaking tab (Ajay 2026-09-06: "Can you change the deep demand to be
// like In Demand with charts and cards?") — the zone-edge breaking list left
// the Deep Demand tab and became its own card board. ────────────────────────
describe('the 🚀 Breaking tab', () => {
  it('sits right after Quick Bounce, is a room-gated board tab', () => {
    expect(CM_TABS.indexOf('breaking')).toBe(CM_TABS.indexOf('quick_bounce') + 1);
    expect(isBoardTab('breaking')).toBe(true);
    expect(ROOM_TABS).toContain('breaking');
    expect(parseTab('breaking')).toBe('breaking');
    expect(parseTab(' BREAKING ')).toBe('breaking');
  });

  it('says what it is and that Deep Demand is cards only now', () => {
    expect(TAB_META.breaking.label).toBe('\u{1F680} Breaking');
    const blurb = TAB_META.breaking.blurb;
    expect(blurb).toMatch(/last zone-edge pass/i);
    expect(blurb).toMatch(/within 1% under the ceiling/i);
    expect(blurb).toMatch(/up to 3%/);
    expect(blurb).toMatch(/Deep Demand is cards only/);
    expect(blurb).toMatch(/not advice/i);
    // NEGATIVE: an S/D surface — no book cites.
    expect(blurb).not.toMatch(/Minervini|TLSW|TTLAC|p\.\s*\d/);
  });

  it('prints the pass stamp the way the list it replaced did', () => {
    const iso = '2026-09-04T15:59:03-04:00';
    expect(breakingPassText({ pass_as_of: iso, in_session: true, reason: null }))
      .toBe('as of 15:59 ET \u00b7 the pass runs every minute in session; these cards refresh every 5');
    expect(breakingPassText({ pass_as_of: iso, in_session: false, reason: 'last pass 2026-09-04; no pass yet today' }))
      .toBe('last pass 2026-09-04; no pass yet today (15:59 ET)');
    expect(breakingPassText({ pass_as_of: iso, in_session: false, reason: null }))
      .toBe('market closed \u2014 last pass 15:59 ET');
    // NEGATIVE: no stamp at all, with and without the backend's reason; the
    // generic 'no pass yet' adds nothing and is dropped.
    expect(breakingPassText({ pass_as_of: null, in_session: false, reason: 'no pass yet' })).toBe('no pass yet today');
    expect(breakingPassText({ pass_as_of: null, in_session: false, reason: 'zone store empty for today' }))
      .toBe('no pass yet today \u2014 zone store empty for today');
    expect(breakingPassText({ pass_as_of: 'garbage', in_session: true, reason: null })).toBe('no pass yet today');
  });

  // Ajay 2026-09-08: "enable pre market pricing and let me scan premarket hours
  // ... Also after hours" — the pass runs 4:00–20:00 ET, pushes stay RTH.
  it('names the extended-hours tape and says the phone is on (Ajay 2026-09-08 PM)', () => {
    const iso = '2026-09-08T08:20:11-04:00';
    expect(breakingPassText({ pass_as_of: iso, in_session: true, reason: null, tape_session: 'premarket' }))
      .toBe('pre-market pass as of 08:20 ET \u00b7 thin tape, pushes on 4:00\u201320:00 ET; these cards refresh every 5');
    expect(breakingPassText({ pass_as_of: '2026-09-08T17:03:00-04:00', in_session: true, reason: null, tape_session: 'afterhours' }))
      .toBe('after-hours pass as of 17:03 ET \u00b7 thin tape, pushes on 4:00\u201320:00 ET; these cards refresh every 5');
    // RTH keeps the old wording; a closed session reads as before
    expect(breakingPassText({ pass_as_of: iso, in_session: true, reason: null, tape_session: 'rth' }))
      .toBe('as of 08:20 ET \u00b7 the pass runs every minute in session; these cards refresh every 5');
    expect(breakingPassText({ pass_as_of: iso, in_session: false, reason: null, tape_session: 'closed' }))
      .toBe('market closed \u2014 last pass 08:20 ET');
    // NEGATIVE: a session tag on a pass that is NOT live never claims a live pass
    expect(breakingPassText({ pass_as_of: iso, in_session: false, reason: null, tape_session: 'premarket' }))
      .toBe('market closed \u2014 last pass 08:20 ET');
  });

  it('sessionNoteText explains the now lines outside regular hours only', () => {
    expect(sessionNoteText('premarket')).toMatch(/pre-market prints.*now \u00b7 pre.*phone pushes are on from 4:00 ET/);
    expect(sessionNoteText('afterhours')).toMatch(/after-hours prints.*now \u00b7 AH.*phone pushes stay on until 20:00 ET/);
    expect(sessionNoteText('rth')).toBe('');
    expect(sessionNoteText('closed')).toBe('');
    expect(sessionNoteText(null)).toBe('');
    expect(sessionNoteText(undefined)).toBe('');
  });
});

// Ajay 2026-09-07: "when the last resistance break will the price go to ATH" — the
// weekly lid-break study line under the 🚀 Breaking pass line. Every rate beside
// its placebo and n; the frame high stands in for ATH and the page says so.
describe('lidBreakStudyText', () => {
  const meta = {
    as_of: '2026-09-07', events: 6393, names: 2138, universe: 2650,
    hit_52w_21_pct: 57.5, hit_52w_21_n: 3967, hit_52w_63_pct: 75.9, hit_52w_63_n: 3634,
    placebo_any_21_pct: 24.0, placebo_up_21_pct: 26.4, placebo_any_63_pct: 44.2, placebo_up_63_pct: 46.8,
    failed_21_pct: 75.2, median_days_to_52w_63: 2, median_runup_21_pct: 7.5, median_runup_63_pct: 13.14,
    proven_hit_52w_21_pct: 57.6, proven_n: 1673, single_hit_52w_21_pct: 57.5, single_n: 2294,
    volc_hit_52w_21_pct: 56.7, volc_n: 1452,
    dist: { '\u22645%': { pct: 89.6, n: 1835 }, '5\u201315%': { pct: 51.8, n: 856 }, '>15%': { pct: 15.3, n: 1276 } },
  };

  it('prints the measured read with placebo and n beside every rate', () => {
    const t = lidBreakStudyText(meta)!;
    expect(t).toContain('6393 breaks of the last lid across 2138 names');
    expect(t).toContain('58% reached the prior 52-week high within 21 sessions (n=3967) vs 24% from any day / 26% from any up-day');
    expect(t).toContain('76% within 63 (n=3634) vs 44% / 47%');
    expect(t).toContain('median 2 sessions to get there');
    expect(t).toContain('75% closed back under the lid within 21');
    expect(t).toContain('median best run +7.5% in 21 / +13.14% in 63');
    expect(t).toContain('proven lids 58% (n=1673) vs single-touch 58% (n=2294)');
    expect(t).toContain('volume-confirmed breaks 57% (n=1452)');
    expect(t).toContain('by distance to that high: \u22645% away 90% (n=1835), 5\u201315% away 52% (n=856), >15% away 15% (n=1276)');
  });

  it('is null before the study has run and tolerates missing splits', () => {
    expect(lidBreakStudyText(null)).toBeNull();
    expect(lidBreakStudyText(undefined)).toBeNull();
    expect(lidBreakStudyText({ events: 0 })).toBeNull();
    const t = lidBreakStudyText({ events: 4, names: 3, hit_52w_21_pct: 50, hit_52w_21_n: 4 })!;
    expect(t).toContain('4 breaks of the last lid across 3 names');
    expect(t).toContain('50% reached the prior 52-week high within 21 sessions (n=4) vs \u2014 from any day / \u2014 from any up-day');
    expect(t).not.toContain('proven lids');
    expect(t).not.toContain('by distance');
  });
});


// ── 📐 Chart Patterns tab (Ajay 2026-09-09: "Can you move chart patterns in to
// the Chartmaps page please and show the winning charts") ───────────────────
describe('the Chart Patterns tab (2026-09-09)', () => {
  it('sits after Hot Pullback and is NOT driven by a board fetch', () => {
    // It mounts the Patterns page body — its own /patterns/* endpoints and its
    // own scan buttons — so a /chart-maps fetch here would draw the VCP board
    // (the unknown-tab fallback) under the wrong heading.
    expect(CM_TABS.indexOf('patterns')).toBe(CM_TABS.indexOf('hot_pullback') + 1);
    expect(isBoardTab('patterns')).toBe(false);
    expect(parseTab('patterns')).toBe('patterns');
  });

  it('keeps Past Winners at the END with the ledger tabs, not beside it', () => {
    // "show the winning charts" is served by links OUT of the patterns board,
    // one per pattern. The ledger grouping at the end of the strip is its own
    // rule and this change does not get to quietly undo it.
    expect(CM_TABS[CM_TABS.length - 1]).toBe('winners');
    expect(CM_TABS.indexOf('winners')).toBeGreaterThan(CM_TABS.indexOf('patterns') + 1);
  });

  it('says the record honestly and points at the winning charts', () => {
    const { label, blurb } = TAB_META.patterns;
    expect(label).toMatch(/Chart Patterns/);
    // The standing rule: never a per-name rate without its placebo, and these
    // patterns do not beat theirs. The blurb may not soften that.
    expect(blurb).toMatch(/placebo/i);
    expect(blurb).toMatch(/not one of these beats/i);
    expect(blurb).toMatch(/Past Winners/);
    expect(blurb).toMatch(/flat_top/);
    expect(blurb).toMatch(/not advice/i);
    // and it must say the phone is gated on demand, since that is now true
    expect(blurb).toMatch(/demand zone|reversing off/i);
  });

  it('a typo still lands on a real board (negative)', () => {
    expect(parseTab('patterms')).toBe(CM_TABS[0]);
    expect(parseTab('')).toBe(CM_TABS[0]);
  });
});

/* 2026-09-14 — the holdings tab, the now-line colour, the AH readout, quiet lines. */

describe('2026-09-14 verification fixes', () => {
  it('📁 My holdings is a per-ticker tab, not a board tab', () => {
    expect(CM_TABS).toContain('holdings');
    expect(isBoardTab('holdings')).toBe(false);
    expect(parseTab('holdings')).toBe('holdings');
    expect(TAB_META.holdings.label).toMatch(/My holdings/);
    // it says the stop is never invented, and that the reads measured inverted
    expect(TAB_META.holdings.blurb).toMatch(/never invents one/);
    expect(TAB_META.holdings.blurb).toMatch(/MEASURED INVERTED/);
  });
  it('the now line draws in the ink its legend swatch shows', () => {
    expect(toneColor('now')).toBe('var(--ink, #e7e7e7)');
  });
  it('his cost and stop have their own colours, distinct from the plan tones', () => {
    expect(toneColor('cost')).not.toBe(toneColor('buy'));
    expect(toneColor('ownstop')).not.toBe(toneColor('stop'));
    expect(toneColor('cost')).not.toBe(toneColor('neutral'));
  });
  it('the hover readout names the tape on an extended-hours bar', () => {
    expect(hoverLines({ t: '2026-09-14', o: 1, h: 2, l: 0.5, c: 1.5, v: 1, s: 'ah' } as any)[0])
      .toBe('2026-09-14 · AH');
    expect(hoverLines({ t: '2026-09-14', o: 1, h: 2, l: 0.5, c: 1.5, v: 1, s: 'pre' } as any)[0])
      .toBe('2026-09-14 · pre');
    expect(hoverLines({ t: '2026-09-14', o: 1, h: 2, l: 0.5, c: 1.5, v: 1 } as any)[0])
      .toBe('2026-09-14');
  });
  /* 〰️ the EMA-frames tab (2026-09-23). The tile marks the incomplete weekly /
   * monthly bar four ways, but the hover readout is the ONE surface that
   * prints its OHLC as numbers — three weeks of September under a
   * finished-looking close is the same class of mistake as a last-close number
   * under a live header. Caught in review; it had fallen through to ''. */
  it('the hover readout names a FORMING weekly/monthly bar', () => {
    expect(hoverLines({ t: '2026-09-30', o: 148.08, h: 151.5, l: 146.6,
                        c: 150, v: 16_000_000, s: 'forming' } as any)[0])
      .toBe('2026-09-30 · forming');
  });
  it('NEGATIVE: a COMPLETED period carries no forming mark', () => {
    for (const s2 of [undefined, '', 'ah', 'pre']) {
      expect(hoverLines({ t: '2026-08-29', o: 1, h: 2, l: 0.5, c: 1.5, v: 1,
                          ...(s2 ? { s: s2 } : {}) } as any)[0])
        .not.toContain('forming');
    }
  });
  it('a quiet line keeps its line but its label yields to the plan labels', () => {
    const d = { lo: 100, hi: 120 };
    // eight plan labels crammed into a short chart: the quiet BOS must be the one dropped
    const lines: any[] = [
      { price: 110, label: 'BOS 110.00', tone: 'stop', quiet: true },
      { price: 110.2, label: 'STOP', tone: 'stop' },
      { price: 110.4, label: 'BUY', tone: 'buy' },
      { price: 110.6, label: 'TARGET', tone: 'target' },
    ];
    const out = lineLabels(lines, d, 40, 4, 9.5);
    expect(out.map((l) => l.text)).not.toContain('BOS 110.00');
    expect(out.map((l) => l.text)).toEqual(expect.arrayContaining(['STOP', 'BUY', 'TARGET']));
  });
});

/* 🧭 SPY · QQQ index zones (2026-09-16).
 *
 * Ajay, verbatim: "Can you create a SPY demand and supply zone please for me?
 * and also QQQ supply and demand zone and keep them always in the in demand
 * zone page. I need everything calculation overnight."
 *
 * The blurb is the only place the BOARD says what the pinned strip is. It has
 * to carry the three facts that keep it from being misread: it is computed
 * overnight, it is not part of this board's screen, and it claims nothing.
 */
describe('Back in Demand blurb names the pinned SPY/QQQ strip', () => {
  it('says overnight, closed bars, and that the board controls do not touch it', () => {
    const b = TAB_META.zones.blurb;
    expect(b).toMatch(/SPY and QQQ are pinned above this board/);
    expect(b).toMatch(/computed overnight from closed daily bars/i);
    expect(b).toMatch(/never filtered or ordered by the controls here/);
    expect(b).toMatch(/they gate nothing and claim nothing/);
  });

  /* 2026-09-16, the follow-up: "I wanna see charts with multiple zones" ·
   * "For both QQQ and SPY". The blurb is the only place this board tells him
   * the strip above it is a chart at all, and the one thing it MUST get right
   * is that "Board" up there is the very geometry the tiles below are drawn
   * with — reading a FINE band as a board band is the single mistake a second
   * resolution makes possible. */
  it('names the chart and the two resolutions, and which one the tiles use', () => {
    const b = TAB_META.zones.blurb;
    expect(b).toMatch(/a CHART each/);
    expect(b).toMatch(/two resolutions/i);
    expect(b).toMatch(/Board, the very set the demand engine and the tiles below are drawn with/);
    expect(b).toMatch(/full level ladder folded underneath/);
  });

  it('negative: the strip is never described as a signal or a reversal call', () => {
    const b = TAB_META.zones.blurb;
    // The sentence added for the strip, isolated from the rest of the blurb.
    const strip = b.slice(b.indexOf('\u{1F9ED}'));
    expect(strip).not.toMatch(/bounce/i);
    expect(strip).not.toMatch(/\bsignal\b/i);
    expect(strip).not.toMatch(/\bbuy\b|\bsell\b/i);
    expect(strip).not.toMatch(/\bedge\b/i);
  });

  // The board's existing order copy must survive the addition — the strip is
  // pinned ABOVE the screen, it did not change how the screen ranks.
  it('negative: the proximity-first order copy is untouched', () => {
    const b = TAB_META.zones.blurb;
    expect(b).toMatch(/closest to the level first/i);
    expect(b).toMatch(/Back in Demand keeps reward:risk first/);
  });
});

describe('splitBlurb — the tab blurb folds to its first sentence (2026-09-20)', () => {
  // Ajay, on the Bonde tab's wall of text: "Collapse all of this info".
  it('the Bonde blurb keeps its verdict sentence as the head and folds the rest', () => {
    const { head, rest } = splitBlurb(TAB_META.bonde.blurb);
    expect(head).toMatch(/^MEASURED 2026-09-13 AND THIS BOARD\u2019S OWN THESIS IS INVERTED/);
    expect(head).toMatch(/read this before the rules\.$/);
    expect(rest).toMatch(/^SINCE 2026-09-20 THIS TAB IS A PICK LIST/);
    expect(head.length + rest.length + 1).toBe(TAB_META.bonde.blurb.trim().length);
  });
  it('every tab has a head, and the head is never the whole 1,000-character blurb', () => {
    for (const t of CM_TABS) {
      const { head, rest } = splitBlurb(TAB_META[t].blurb);
      expect(head.length, t).toBeGreaterThan(0);
      if (TAB_META[t].blurb.length > 600) expect(rest.length, `${t} should fold`).toBeGreaterThan(0);
    }
  });
  it('NEGATIVE — a one-sentence blurb has nothing to fold', () => {
    expect(splitBlurb('Any ticker, on demand.')).toEqual({ head: 'Any ticker, on demand.', rest: '' });
    expect(splitBlurb('')).toEqual({ head: '', rest: '' });
  });
  it('NEGATIVE — an abbreviation is not a sentence end', () => {
    const { head } = splitBlurb('Ranked vs. RSP, e.g. the median member, i.e. not the ETF. Then more.');
    expect(head).toBe('Ranked vs. RSP, e.g. the median member, i.e. not the ETF.');
  });
  it('a question or an exclamation ends the head too', () => {
    expect(splitBlurb('Where is the money? In three sectors.').head).toBe('Where is the money?');
  });
});

/* ── 🔻 the in-flight chips read the SERVER, never a browser rule ───────────
 *
 * Ajay 2026-09-21, a pre-market screenshot of the 🌀 AMD tab: "These chips are
 * not working". Two of the three chips carried numbers built from a day
 * aggregate that had not started — and a chip click looked dead for ~60 s.
 *
 * The two helpers below are the whole of the page's decision-making here, and
 * neither owns a rule: `flightChip` dims what the SERVER listed as unreadable
 * and hovers the SERVER's sentence; `fetchingLabel` names what was asked for
 * and never a count. The negatives are the point — an absent count must stay
 * absent (a `Number(` here is the bug), and a missing scope block must leave
 * the chips exactly as they shipped on 2026-09-17. */
import { AMD_FLIGHT_LABEL, AMD_GRADE_LABEL, fetchingLabel, flightChip } from './chartMaps';

describe('flightChip — the served count and the served reason (2026-09-21)', () => {
  const SCOPE = {
    counted: 422, priced: 46, no_print: 376, no_session_low: 44,
    low_session: null, unknowable: ['reclaimed', 'holding'],
    reason: 'SERVED-REASON-TEXT', reason_line: 'SERVED-LINE-TEXT',
  };

  it('a readable state hands back its count and nothing to hover', () => {
    const b = { flight_counts: { sweeping: 2, reclaimed: 0 }, flight_scope: SCOPE };
    expect(flightChip(b, 'sweeping')).toEqual({ count: 2, unknowable: false, title: null });
  });

  it('a REAL zero stays a zero — dimmed by the caller, never "unknowable"', () => {
    const b = { flight_counts: { sweeping: 0 }, flight_scope: { ...SCOPE, unknowable: [] } };
    expect(flightChip(b, 'sweeping')).toEqual({ count: 0, unknowable: false, title: null });
  });

  it('an unreadable state hovers the served LINE (it carries the counts)', () => {
    const b = { flight_counts: { reclaimed: 0 }, flight_scope: SCOPE };
    expect(flightChip(b, 'reclaimed'))
      .toEqual({ count: 0, unknowable: true, title: 'SERVED-LINE-TEXT' });
  });

  it('NEGATIVE: no reason_line falls back to the bare served reason', () => {
    const b = { flight_scope: { ...SCOPE, reason_line: null } };
    expect(flightChip(b, 'holding').title).toBe('SERVED-REASON-TEXT');
  });

  it('NEGATIVE: both texts null → unknowable with NOTHING to hover, not a composed line', () => {
    const b = { flight_scope: { ...SCOPE, reason: null, reason_line: null } };
    expect(flightChip(b, 'holding')).toEqual({ count: null, unknowable: true, title: null });
  });

  it('NEGATIVE: an absent count is null, never 0 — a 0 would claim the state is empty', () => {
    expect(flightChip({ flight_counts: { sweeping: 2 } }, 'holding').count).toBeNull();
    expect(flightChip({}, 'sweeping').count).toBeNull();
  });

  it('NEGATIVE: no flight_scope at all → the 2026-09-17 behaviour, untouched', () => {
    const b = { flight_counts: { sweeping: 172, reclaimed: 156, holding: 880 } };
    for (const k of ['sweeping', 'reclaimed', 'holding']) {
      expect(flightChip(b, k)).toEqual({
        count: b.flight_counts[k as keyof typeof b.flight_counts],
        unknowable: false, title: null,
      });
    }
  });

  it('NEGATIVE: a state the server did not list as unreadable never hovers a reason', () => {
    const b = { flight_counts: { sweeping: 2 }, flight_scope: SCOPE };
    expect(flightChip(b, 'sweeping').title).toBeNull();
  });
});

describe('fetchingLabel — the click says what it ASKED for (2026-09-21)', () => {
  it('nothing selected is still a request: the board', () => {
    expect(fetchingLabel(new Set(), new Set())).toBe('Fetching the board…');
  });

  it('a grade and a state print their chip labels, joined by the chip separator', () => {
    const s = fetchingLabel(new Set(['marked_up']), new Set(['sweeping']));
    expect(s).toBe(`Fetching ${AMD_GRADE_LABEL.marked_up} · ${AMD_FLIGHT_LABEL.sweeping}…`);
  });

  it('several grades are stable in order, not in click order', () => {
    expect(fetchingLabel(new Set(['raided', 'basing']), new Set()))
      .toBe(fetchingLabel(new Set(['basing', 'raided']), new Set()));
  });

  it('NEGATIVE: a key the label maps have never seen prints the key, never blank', () => {
    expect(fetchingLabel(new Set(['brand_new']), new Set())).toBe('Fetching brand_new…');
    expect(fetchingLabel(new Set(), new Set(['warping']))).toBe('Fetching warping…');
  });

  it('NEGATIVE: it never prints a count — only the answer can carry one', () => {
    expect(fetchingLabel(new Set(['raided']), new Set(['holding']))).not.toMatch(/\d/);
  });
});


import { ENTERABLE_KIND } from './chartMaps';

// ── 📰 News tab (Ajay 2026-09-24: "build me a news tab in chartmaps to give me
// a bullish market or bearsish market … which sectors are bullish or which
// hotsectors are bearish. In a table.") ──────────────────────────────────────
describe('the 📰 News tab', () => {
  it('sits right after 🔥 Hottest, is a non-board tab, parses from ?tab=', () => {
    expect(CM_TABS.indexOf('news')).toBe(CM_TABS.indexOf('hot_sectors') + 1);
    expect(parseTab('news')).toBe('news');
    expect(parseTab(' NEWS ')).toBe('news');
    expect(isBoardTab('news')).toBe(false);
    expect(ENTERABLE_KIND.news).toBe('n/a');
    expect(tabUsageKey('news')).toBe('chart-maps:tab:news');
  });

  it('NEGATIVE — adding the tab did not move the landing tab', () => {
    expect(DEFAULT_TAB).toBe('zones');
    expect(CM_TABS[0]).toBe('zones');
  });

  it('the fold headline names the gauge state and says it is not a forecast', () => {
    expect(TAB_META.news.label).toBe('\u{1F4F0} News');
    const { head, rest } = splitBlurb(TAB_META.news.blurb);
    expect(head).toContain("Market Gauge's own state");
    expect(head).toContain('not a forecast');
    expect(rest.length).toBeGreaterThan(0);
  });

  it('the blurb carries both measured numbers with their CIs, the UNMEASURED caveat and the last-close rule', () => {
    const b = TAB_META.news.blurb;
    expect(b).toContain('−0.57pp');
    expect(b).toContain('−2.55pp');
    expect(b).toContain('95% CI');
    expect(b).toContain('UNMEASURED');
    expect(b).toContain('Not advice');
    expect(b).toContain('last close');
  });

  it('NEGATIVE — no "bounce", and no live gauge number typed into the copy', () => {
    const b = TAB_META.news.blurb;
    expect(b).not.toMatch(/\bbounce\b/i);
    expect(b).not.toMatch(/2026-09-24: daily/);
    expect(b).not.toMatch(/daily 60|weekly 84/);
  });
});


// ── 🔑 Key Levels tab (Ajay 2026-09-28: "Also create me tab for keylevel main.
// Sort them by stocks that are near lower keylevels"). A tile board off the
// dispatcher, closest-to-a-key-low first. UNMEASURED. ─────────────────────────
describe('the 🔑 Key Levels tab', () => {
  it('sits right after My holdings and is a board tab', () => {
    expect(CM_TABS.indexOf('key_levels')).toBe(CM_TABS.indexOf('holdings') + 1);
    expect(isBoardTab('key_levels')).toBe(true);
  });

  it('parses from ?tab=, case- and space-tolerant', () => {
    expect(parseTab('key_levels')).toBe('key_levels');
    expect(parseTab(' KEY_LEVELS ')).toBe('key_levels');
  });

  it('NEGATIVE: near-miss spellings fall to the default tab, not to key_levels', () => {
    for (const raw of ['key-levels', 'keylevels', 'key levels', 'key_level']) {
      expect(parseTab(raw)).toBe(DEFAULT_TAB);
    }
  });

  it('TAB_META: the 🔑 label, an UNMEASURED blurb with his words, a non-empty fold head', () => {
    const m = TAB_META.key_levels;
    expect(m.label).toBe('🔑 Key Levels');
    expect(m.blurb).toContain('UNMEASURED');
    expect(m.blurb).toContain('Sort them by stocks that are near lower keylevels');
    expect(splitBlurb(m.blurb).head.length).toBeGreaterThan(0);
  });

  it('NEGATIVE: the blurb never says bounce, and types no live count', () => {
    expect(/bounce/i.test(TAB_META.key_levels.blurb)).toBe(false);
    expect(TAB_META.key_levels.blurb.includes('NaN')).toBe(false);
  });

  it('NEGATIVE: the most-used-first lead is unchanged by the new tab', () => {
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
    expect(CM_TABS.filter((t) => t === 'key_levels')).toHaveLength(1);
  });
});


// ── 🏎️ Dual Momentum tab (Ajay 2026-09-29: "Can you pull these in to chart
// maps and add the demand zones logic to these?" + "I want a toggle and also
// the check boxes we have like AMD and supple and demand zones computing and
// also key levels"). A tile board off the dispatcher; the page's engine, the
// demand engine's zones. UNMEASURED. ─────────────────────────────────────────
/** CM_TABS at 6d3ad93, before the insertion — the tab order the new tab must
 *  not disturb. */
const CM_TABS_6D3AD93 = ['zones', 'deep_demand', 'quick_bounce', 'breaking', 'hot_pullback', 'patterns',
  'keltner', 'amd', 'holdings', 'key_levels', 'ema_frames', 'bonde', 'session', 'signals', 'hot_sectors',
  'news', 'growth', 'ipo', 'gnt', 'potus', 'catalysts', 'overnight', 'gabbar', 'vcp', 'topping', 'ict',
  'undervalue', 'support', 'zero_dte', 'earnings', 'winners'];

describe('the 🏎️ Dual Momentum tab', () => {
  it('sits right after 🔑 Key Levels and is a board tab', () => {
    expect(CM_TABS.indexOf('dual_momentum')).toBe(CM_TABS.indexOf('key_levels') + 1);
    expect(isBoardTab('dual_momentum')).toBe(true);
  });

  it('parses from ?tab=, case- and space-tolerant', () => {
    expect(parseTab('dual_momentum')).toBe('dual_momentum');
    expect(parseTab(' DUAL_MOMENTUM ')).toBe('dual_momentum');
  });

  it('NEGATIVE: near-miss spellings fall to the default tab, not to dual_momentum', () => {
    for (const raw of ['dual-momentum', 'dualmomentum', 'dual momentum', 'dual_moment', 'momentum']) {
      expect(parseTab(raw)).toBe(DEFAULT_TAB);
    }
  });

  it('NEGATIVE: the order is unchanged except the insertion; the lead three are unchanged', () => {
    expect(CM_TABS.filter((t) => t !== 'dual_momentum' && t !== 'ath' && t !== 'resiliency' && t !== 'fallen' && t !== 'drop10' && t !== 'gajjala' && t !== 'high_beta' && t !== 'doji_sweep' && t !== 'gajjala_1m' && t !== 'gajjala_audited' && t !== 'luk' && t !== 'long_term' && t !== 'gajjala_watch' && t !== 'replays' && t !== 'order_flow' && t !== 'high_adr' && t !== 'oversold' && t !== 'bnf_dip' && t !== 'gajjala_aplus' && t !== 'stockfessor' && t !== 'filings' && t !== 'golden_cross' && t !== 'analyst_targets' && t !== 'research_watch' && t !== 'short_term_cross')).toEqual(CM_TABS_6D3AD93);   // RE-PINNED 2026-12-30 — ✂️ short_term_cross after 🏛️ potus (st_cross spec §3.9)   // RE-PINNED 2026-12-28 — 🔬 research_watch right after 🔭 analyst_targets (research-watch spec §7 #13)   // RE-PINNED 2026-12-27 — 🔭 analyst_targets right after 📅 long_term (analyst-targets spec §7 #12)   // RE-PINNED 2026-12-20 — 📈 golden_cross right after 🇯🇵 bnf_dip (golden-cross spec §4 main-session)   // RE-PINNED 2026-12-16 — 📑 filings right after 📰 news (filings spec §1.5)   // RE-PINNED 2026-12-13 — 🎓 stockfessor right after 🥇 luk (stockfessor spec §1.6)   // RE-PINNED 2026-12-13 — 🅰️ gajjala_aplus right after 👀 gajjala_watch (ptag spec §4.6)   // RE-PINNED 2026-12-10 — 🇯🇵 bnf_dip right after 🪫 oversold   // WIDENED 2026-12-09 — 🪫 oversold right after 🎢 high_beta   // WIDENED 2026-12-07 — 🧱 order_flow right after 🎬 replays (orderflow-tab spec §7 #11)   // WIDENED 2026-11-17 — 🎬 replays right after 📅 long_term (replays spec §7 #2, his call); WIDENED 2026-11-15 — 👀 gajjala_watch after 🚩 gajjala_1m; WIDENED 2026-11-12 — 📅 long_term after 🚀 growth; WIDENED 2026-10-16 — 🕯️ doji_sweep after 🚩 gajjala; WIDENED 2026-10-27 — 🚩 gajjala_1m after 🚩 gajjala; WIDENED 2026-11-01 — 🧪 gajjala_audited after 🚩 gajjala; WIDENED 2026-11-01 — 🥇 luk after 🚩 gajjala_1m
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
    expect(CM_TABS.filter((t) => t === 'dual_momentum')).toHaveLength(1);
  });

  it('TAB_META: the 🏎️ label (VS16 included), an UNMEASURED blurb with BOTH his asks, a fold head', () => {
    const m = TAB_META.dual_momentum;
    expect(m.label).toBe('\u{1F3CE}\u{FE0F} Dual Momentum');
    expect(m.blurb).toContain('UNMEASURED');
    expect(m.blurb).toContain('Can you pull these in to chart maps and add the demand zones logic to these?');
    expect(m.blurb).toContain('I want a toggle and also the check boxes we have like AMD and supple and demand zones computing and also key levels');
    // The blurb must tell him the default-on 🎯 filter is on here too (spec §7 #2).
    expect(m.blurb).toContain('Enterable only is ON here too');
    expect(splitBlurb(m.blurb).head.length).toBeGreaterThan(0);
  });

  it('NEGATIVE: the blurb never says bounce, types no NaN, and types no threshold number outside his quotes and the date', () => {
    const b = TAB_META.dual_momentum.blurb;
    expect(/bounce/i.test(b)).toBe(false);
    expect(b.includes('NaN')).toBe(false);
    expect(b.includes('undefined')).toBe(false);
    const outsideQuotes = b.replace(/"[^"]*"/g, '').replace('2026-09-29', '');
    expect(/\d/.test(outsideQuotes)).toBe(false);
  });

  it('🎯 kind is demand (the gate read he asked for), mirrored from KIND_BY_TAB', () => {
    expect(ENTERABLE_KIND.dual_momentum).toBe('demand');
  });

  it('NEGATIVE: the server-side room floor is NOT applied here (HIS CALL #2 default)', () => {
    expect(ROOM_TABS).not.toContain('dual_momentum');
    const q = boardQuery({ tab: 'dual_momentum', limit: 80, minRoom: 5 });
    expect(q).not.toContain('min_room');
  });

  it('the 📍 sort key is the served tab-scoped key and rides the query like any sort', () => {
    expect(DM_SORT_NEAREST).toBe('nearest_demand');
    expect(boardQuery({ tab: 'dual_momentum', sort: DM_SORT_NEAREST })).toContain('sort=nearest_demand');
    // parseSort keeps it only while the server OFFERS it — a ⌘-carried
    // ?sort=nearest_demand on another tab degrades to the default.
    expect(parseSort('nearest_demand', [{ key: 'default', label: 'x' }, { key: 'nearest_demand', label: 'y' }]))
      .toBe('nearest_demand');
    expect(parseSort('nearest_demand', [{ key: 'default', label: 'x' }, { key: 'rs', label: 'RS' }]))
      .toBe(DEFAULT_SORT);
  });
});


// ── 🏔️ ATH tab (Ajay 2026-09-29: "Can you give me a new tab - for all the
// stocks that are reaching all time highs? call it ATH. Once some of them are
// going below their ATH or 52 Week Highs.."). A tile board off the dispatcher;
// two served groups on the sort toggle. UNMEASURED. ─────────────────────────
describe('the 🏔️ ATH tab', () => {
  const HIS = 'Can you give me a new tab - for all the stocks that are reaching all time highs? call it ATH. Once some of them are going below their ATH or 52 Week Highs..';

  it('sits right after 🏎️ Dual Momentum and is a board tab', () => {
    expect(CM_TABS.indexOf('ath')).toBe(CM_TABS.indexOf('dual_momentum') + 1);
    expect(CM_TABS.filter((t) => t === 'ath')).toHaveLength(1);
    expect(isBoardTab('ath')).toBe(true);
  });

  it('parses from ?tab=, case- and space-tolerant', () => {
    expect(parseTab('ath')).toBe('ath');
    expect(parseTab(' ATH ')).toBe('ath');
  });

  it('NEGATIVE: near-miss spellings fall to the default tab, not to ath', () => {
    for (const raw of ['all-time', 'ath_', 'athtab', 'high', 'at-h', 'aths']) {
      expect(parseTab(raw)).toBe(DEFAULT_TAB);
    }
  });

  it('TAB_META: the 🏔️ label (VS16 included), an UNMEASURED blurb with his ask verbatim', () => {
    const m = TAB_META.ath;
    expect(m.label).toBe('\u{1F3D4}\u{FE0F} ATH');
    expect(m.blurb).toContain('UNMEASURED');
    expect(m.blurb).toContain(HIS);
    expect(m.blurb).toContain('high since');
    expect(m.blurb).toContain('earlier listing under the same ticker are cut where a curated cut or a month-long gap');
    expect(m.blurb).not.toContain('never count');
    expect(splitBlurb(m.blurb).head.length).toBeGreaterThan(0);
  });

  it('NEGATIVE: the blurb never says bounce / fake, types no NaN, and no number outside his quote and the date', () => {
    const b = TAB_META.ath.blurb;
    expect(/bounce|fake/i.test(b)).toBe(false);
    expect(b.includes('NaN')).toBe(false);
    expect(b.includes('undefined')).toBe(false);
    const outside = b.replace(/"[^"]*"/g, '').replace('2026-09-29', '');
    expect(/\d/.test(outside)).toBe(false);
  });

  it('🎯 is n/a here: no ENTERABLE_KIND entry (the Key Levels mirror)', () => {
    expect((ENTERABLE_KIND as Record<string, unknown>).ath).toBeUndefined();
  });

  it('the ↘️ group key is the served tab-scoped key and rides the query like any sort', () => {
    expect(ATH_SORT_SLIPPING).toBe('slipping');
    expect(boardQuery({ tab: 'ath', sort: ATH_SORT_SLIPPING })).toContain('sort=slipping');
    // NEGATIVE: the default group writes no sort at all
    expect(boardQuery({ tab: 'ath', sort: DEFAULT_SORT })).not.toContain('sort=');
    expect(boardQuery({ tab: 'ath' })).not.toContain('sort=');
    // parseSort keeps it only while the server OFFERS it
    expect(parseSort('slipping', [{ key: 'default', label: 'x' }, { key: 'slipping', label: 'y' }]))
      .toBe('slipping');
    expect(parseSort('slipping', [{ key: 'default', label: 'x' }, { key: 'nearest_demand', label: 'y' }]))
      .toBe(DEFAULT_SORT);
  });

  it('NEGATIVE: the room floor and the other tab-scoped params never ride on ath', () => {
    const q = boardQuery({ tab: 'ath', minRoom: 5, levels: '3', grades: 'x', phase: 'approaching' });
    for (const k of ['min_room', 'levels', 'grades', 'phase']) expect(q).not.toContain(k);
  });
});

import { RES_SORT_DOWN, RES_SORT_T2, RES_SORT_TODAY } from './chartMaps';

describe('the 🛡️ Resiliency tab', () => {
  const HIS = 'Can you build me a new tab- Resileincy. This is to help me with #1 - Stocks that are not going to by more than 0.5% during a T1 event like FOMC or any others like todays Inflation and GDP track T2s as well. #3 - Tape is positive and bullish EOD or Pre market. but volume has to be accounted for. We have all of this data already.';

  it('sits right after 🏔️ ATH and is a board tab', () => {
    expect(CM_TABS.indexOf('resiliency')).toBe(CM_TABS.indexOf('ath') + 1);
    expect(CM_TABS.filter((t) => t === 'resiliency')).toHaveLength(1);
    expect(isBoardTab('resiliency')).toBe(true);
  });

  it('parses from ?tab=, case- and space-tolerant', () => {
    expect(parseTab('resiliency')).toBe('resiliency');
    expect(parseTab(' Resiliency ')).toBe('resiliency');
  });

  it('NEGATIVE: near-miss spellings (his own "Resileincy" included) fall to the default tab', () => {
    for (const raw of ['resileincy', 'resilient', 'resiliency_', 'resilience', 'res']) {
      expect(parseTab(raw), raw).toBe(DEFAULT_TAB);
    }
  });

  it('TAB_META: the 🛡️ label (VS16 included), an UNMEASURED blurb with his ask verbatim', () => {
    const m = TAB_META.resiliency;
    expect(m.label).toBe('\u{1F6E1}\u{FE0F} Resiliency');
    expect(m.blurb).toContain('UNMEASURED');
    expect(m.blurb).toContain(HIS);
    expect(m.blurb).toContain('T1 = the jobs report, CPI, Core PCE and the FOMC decision');
    expect(m.blurb).toContain('ISM and Fed-speaker remarks have no dated history here and are not counted');
    expect(m.blurb).toContain('Not advice.');
    expect(splitBlurb(m.blurb).head.length).toBeGreaterThan(0);
  });

  it('NEGATIVE: the blurb never says bounce / fake / "won\'t drop", types no NaN, and no number outside his quote, the date, T1/T2 and the 50-day', () => {
    const b = TAB_META.resiliency.blurb;
    expect(/bounce|fake|won't drop/i.test(b)).toBe(false);
    expect(b.includes('NaN')).toBe(false);
    expect(b.includes('undefined')).toBe(false);
    // 2026-10-07: the blurb dates his second ask too (spec §3.10) — a date, not a typed number
    const outside = b.replace(/"[^"]*"/g, '').replace('2026-09-30', '').replace('2026-10-07', '')
      .replace(/\bT[12]\b/g, '').replace('50-day', '');
    expect(/\d/.test(outside)).toBe(false);
  });

  it('🎯 is n/a here: no ENTERABLE_KIND entry (the ATH precedent)', () => {
    expect((ENTERABLE_KIND as Record<string, unknown>).resiliency).toBeUndefined();
  });

  it('the three tab-scoped order keys are the served keys and ride the query like any sort', () => {
    expect([RES_SORT_T2, RES_SORT_DOWN, RES_SORT_TODAY]).toEqual(['res_t2', 'res_down', 'res_today']);
    for (const k of [RES_SORT_T2, RES_SORT_DOWN, RES_SORT_TODAY]) {
      expect(boardQuery({ tab: 'resiliency', sort: k })).toContain(`sort=${k}`);
    }
    expect(boardQuery({ tab: 'resiliency', sort: DEFAULT_SORT })).not.toContain('sort=');
    const offered = [{ key: 'default', label: 'a' }, { key: 'res_t2', label: 'b' },
      { key: 'res_down', label: 'c' }, { key: 'res_today', label: 'd' }];
    expect(parseSort('res_today', offered)).toBe('res_today');
    // NEGATIVE: a key the server does not offer falls back to the default
    expect(parseSort('res_today', [{ key: 'default', label: 'x' }, { key: 'slipping', label: 'y' }])).toBe(DEFAULT_SORT);
  });

  it('NEGATIVE: the room floor, DM boxes and the other tab-scoped params never ride on resiliency', () => {
    const q = boardQuery({ tab: 'resiliency', minRoom: 5, levels: '3', grades: 'x', phase: 'approaching',
                           dmFilters: 'amd', dmMode: 'all' });
    for (const k of ['min_room', 'levels', 'grades', 'phase', 'dm=', 'dm_mode']) expect(q).not.toContain(k);
  });
});

import { FALLEN_DEPTH_PARAM, FALLEN_SORT_DEPTH, FALLEN_SORT_SALES } from './chartMaps';

describe('the 📉 Down 40%+ tab', () => {
  const HIS = [
    'Can you build me a tab in chart maps about stocks that dropped more than 40% lowers from like app loving company as an example whcih si 60% low. But I also need you to capture informations about sales like Bondes and other indicators based on Bondes formula please.',
    'Scan the universe and bring me these stocks',
    'also add things like possible catalyst that made is drop like that.',
  ];

  it('sits right after 🛡️ Resiliency, once, and is a board tab', () => {
    expect(CM_TABS.indexOf('fallen')).toBe(CM_TABS.indexOf('resiliency') + 1);
    expect(CM_TABS.filter((t) => t === 'fallen')).toHaveLength(1);
    expect(isBoardTab('fallen')).toBe(true);
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
  });

  it('parses from ?tab=, case- and space-tolerant', () => {
    expect(parseTab('fallen')).toBe('fallen');
    expect(parseTab(' Fallen ')).toBe('fallen');
  });

  it('NEGATIVE: near-miss spellings fall to the default tab', () => {
    for (const raw of ['fall', 'fallen_', 'down40', 'down_40', 'down 40', 'fallen40']) {
      expect(parseTab(raw), raw).toBe(DEFAULT_TAB);
    }
  });

  it('TAB_META: the 📉 label, an UNMEASURED blurb with all three asks verbatim, a fold head', () => {
    const m = TAB_META.fallen;
    expect(m.label).toBe('\u{1F4C9} Down 40%+');
    expect(m.blurb).toContain('UNMEASURED');
    for (const h of HIS) expect(m.blurb).toContain(h);
    expect(m.blurb).toContain('labelled possible');
    expect(m.blurb).toContain('Not advice.');
    expect(splitBlurb(m.blurb).head.length).toBeGreaterThan(0);
  });

  it('NEGATIVE: the blurb never says bounce / fake / caused / because, types no junk, and no number outside his quotes, the date and the 52-week', () => {
    const b = TAB_META.fallen.blurb;
    expect(/bounce|fake|caused|because/i.test(b)).toBe(false);
    for (const bad of ['NaN', 'undefined', '[object Object]']) expect(b.includes(bad), bad).toBe(false);
    const outside = b.replace(/"[^"]*"/g, '').replace('2026-10-02', '').replace(/52-week/g, '');
    expect(/\d/.test(outside), outside).toBe(false);
  });

  it('🎯 is n/a here: no ENTERABLE_KIND entry (the ATH / Resiliency precedent)', () => {
    expect((ENTERABLE_KIND as Record<string, unknown>).fallen).toBeUndefined();
  });

  it('the tab-scoped order keys are the served keys and ride the query like any sort', () => {
    expect([FALLEN_SORT_DEPTH, FALLEN_SORT_SALES, FALLEN_DEPTH_PARAM]).toEqual(['fallen_depth', 'fallen_sales', 'depth']);
    for (const k of [FALLEN_SORT_DEPTH, FALLEN_SORT_SALES, 'market_cap', 'market_cap_asc']) {
      expect(boardQuery({ tab: 'fallen', sort: k })).toContain(`sort=${k}`);
    }
    expect(boardQuery({ tab: 'fallen', sort: DEFAULT_SORT })).not.toContain('sort=');
  });

  it('boardQuery sends depth only on this tab, only when the caller picked one', () => {
    expect(new URLSearchParams(boardQuery({ tab: 'fallen', fallenDepth: '60' })).get('depth')).toBe('60');
    expect(boardQuery({ tab: 'fallen' })).not.toContain('depth=');
    expect(boardQuery({ tab: 'fallen', fallenDepth: '' })).not.toContain('depth=');
    for (const tab of ['ath', 'resiliency', 'zones', 'dual_momentum', 'key_levels'] as const) {
      expect(boardQuery({ tab, fallenDepth: '60' }), tab).not.toContain('depth=');
    }
  });

  it('NEGATIVE: the room floor, DM / Resiliency boxes and the other tab-scoped params never ride on fallen', () => {
    const q = boardQuery({ tab: 'fallen', minRoom: 5, levels: '3', grades: 'x', phase: 'approaching',
                           dmFilters: 'amd', dmMode: 'all', resFilters: 't1', resMode: 'all', uvView: 'peers' });
    for (const k of ['min_room', 'levels', 'grades', 'phase', 'dm=', 'dm_mode', 'res=', 'res_mode', 'uv=']) expect(q).not.toContain(k);
  });
});

// ── 🚩 Gajjala's (Ajay 2026-10-13: "Now can you build a new tab and build sub
// tabs for it with multiple strategies. Name the Tab Gajjala's"). A non-board
// tab with its own endpoint; slot right after 🔻 Down 10%+ today.
describe("🚩 Gajjala's tab registry", () => {
  it("sits once, right after 'bnf_dip' (RE-PINNED 2026-12-10; 'oversold' since 2026-12-09; 'high_beta' since 2026-10-14; was 'drop10') and before 'ema_frames'", () => {
    expect(CM_TABS.filter((t) => t === 'gajjala')).toHaveLength(1);
    // RE-PINNED 2026-12-09 — 🪫 oversold between 🎢 high_beta and 🚩 gajjala (oversold spec §2)
    expect(CM_TABS.indexOf('oversold')).toBe(CM_TABS.indexOf('high_beta') + 1);
    // RE-PINNED 2026-12-10 — 🇯🇵 bnf_dip between 🪫 oversold and 🚩 gajjala (bnftab spec §3.C.2)
    expect(CM_TABS.indexOf('bnf_dip')).toBe(CM_TABS.indexOf('oversold') + 1);
    // RE-PINNED 2026-12-20 — 📈 golden_cross between 🇯🇵 bnf_dip and 🚩 gajjala (golden-cross spec §4 main-session)
    expect(CM_TABS.indexOf('golden_cross')).toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(CM_TABS.indexOf('gajjala')).toBe(CM_TABS.indexOf('golden_cross') + 1);
    // NEGATIVE: bnf_dip no longer sits directly before gajjala
    expect(CM_TABS.indexOf('gajjala')).not.toBe(CM_TABS.indexOf('bnf_dip') + 1);
    // WIDENED 2026-10-16 — 🕯️ doji_sweep after 🚩 gajjala; WIDENED 2026-10-27 — 🚩 gajjala_1m between them (BUILD_SPEC27)
    // WIDENED 2026-11-01 — 🧪 gajjala_audited right after 🚩 gajjala, before gajjala_1m (gg-audited spec §3.8)
    expect(CM_TABS.indexOf('gajjala_audited')).toBe(CM_TABS.indexOf('gajjala') + 1);
    expect(CM_TABS.indexOf('gajjala_1m')).toBe(CM_TABS.indexOf('gajjala_audited') + 1);
    // WIDENED 2026-11-01 — 🥇 luk right after 🚩 gajjala_1m, before 🕯️ doji_sweep (luk spec §3.13)
    // WIDENED 2026-11-15 — 👀 gajjala_watch between 🚩 gajjala_1m and 🥇 luk (gajjala-watch spec §3.8)
    // RE-PINNED 2026-12-07 — 📏 high_adr between gajjala_1m and 👀 gajjala_watch (Ajay: "Can you create me a tab with high ADR next to Gajjala and gajjala watch..")
    expect(CM_TABS.indexOf('high_adr')).toBe(CM_TABS.indexOf('gajjala_1m') + 1);
    expect(CM_TABS.indexOf('gajjala_watch')).toBe(CM_TABS.indexOf('high_adr') + 1);
    // RE-PINNED 2026-11-18 — 🎬 replays between 👀 gajjala_watch and 🥇 luk (Ajay: "Can you put replays tab next to the Gajjala's please")
    // RE-PINNED 2026-12-13 — 🅰️ gajjala_aplus between 👀 gajjala_watch and 🎬 replays (Ajay: "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..", ptag spec §7 #2)
    expect(CM_TABS.indexOf('gajjala_aplus')).toBe(CM_TABS.indexOf('gajjala_watch') + 1);
    expect(CM_TABS.indexOf('replays')).toBe(CM_TABS.indexOf('gajjala_aplus') + 1);
    // RE-PINNED 2026-12-07 — 🧱 order_flow between 🎬 replays and 🥇 luk (orderflow-tab spec §7 #11, his call Q11)
    expect(CM_TABS.indexOf('order_flow')).toBe(CM_TABS.indexOf('replays') + 1);
    expect(CM_TABS.indexOf('luk')).toBe(CM_TABS.indexOf('order_flow') + 1);
    // RE-PINNED 2026-12-13 — 🎓 stockfessor between 🥇 luk and 🕯️ doji_sweep (Ajay: "call it stock fessor", stockfessor spec §7 Q10 default kept)
    expect(CM_TABS.indexOf('stockfessor')).toBe(CM_TABS.indexOf('luk') + 1);
    expect(CM_TABS.indexOf('doji_sweep')).toBe(CM_TABS.indexOf('stockfessor') + 1);
    expect(CM_TABS.indexOf('ema_frames')).toBe(CM_TABS.indexOf('doji_sweep') + 1);
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
    expect(CM_TABS[CM_TABS.length - 1]).toBe('winners');
  });

  it('is NOT a board tab (its own GET /chart-maps/gajjala, no universe pass)', () => {
    expect(isBoardTab('gajjala')).toBe(false);
    expect(parseTab('gajjala')).toBe('gajjala');
    expect(parseTab(' GAJJALA ')).toBe('gajjala');
  });

  it('NEGATIVE: near-miss spellings fall to the default tab', () => {
    for (const raw of ["gajjala's", 'gajala', 'gg', 'gajjalas']) expect(parseTab(raw)).toBe(DEFAULT_TAB);
  });

  it('TAB_META: label "Gajjala\'s" with no emoji, an UNMEASURED blurb that quotes his ask, never bounce', () => {
    const m = TAB_META.gajjala;
    expect(m.label).toBe("Gajjala's");
    expect(/\p{Extended_Pictographic}/u.test(m.label)).toBe(false);
    expect(m.blurb).toContain('UNMEASURED');
    expect(m.blurb).toContain("Name the Tab Gajjala's he has multiple strategies..around this.");
    expect(m.blurb).toContain('Implement his full stategy do not assume anything.');
    expect(m.blurb).not.toMatch(/bounce|fake/i);
    // DECISIONS Round A: pushes were SHADOW — the blurb must not promise a ring.
    // WIDENED 2026-10-16: Ajay flipped the A+ kind live ("you alert me when that happens", DECISIONS10 D1) —
    // the blurb now states the live entry push with its window; it must no longer claim that no A+ rings a phone.
    expect(m.blurb).toContain('A+ entry rings your phone live since 2026-10-16');
    expect(m.blurb).not.toMatch(/no A\+ rings a phone/);
    expect(m.blurb).not.toMatch(/your phone rings/i);
    expect(splitBlurb(m.blurb).head).toContain('UNMEASURED');
  });

  it('NEGATIVE: the A+ line says the entry bar TRADED through the trigger, never that it closed through it', () => {
    // detectors count a break on the bar's HIGH (his "right at the break", S8);
    // no close above the trigger is required (review 2026-10-13, WP4 cross-WP).
    const m = TAB_META.gajjala;
    expect(m.blurb).toContain('the entry bar traded through the trigger and closed');
    expect(m.blurb).not.toMatch(/closed (through|above) (the|its) trigger/);
  });

  it("the 21 EMA has its own tone, colour and label priority (≠ the 9 EMA's yellow)", () => {
    // WIDENED 2026-11-15 (Ajay: "yellow for 9 EMA ... switch its up in the app ... make the lines a little more thick"): 9 yellow, 21 purple, thicker.
    expect(toneColor('ema21')).not.toBe(toneColor('ema9'));
    expect(toneColor('ema21')).toBe('#BE78FF');
    expect(toneColor('ema9')).toBe('#FACC15');
    expect(EMA_LINE_W).toBe(2);
    expect(toneColor('ema21')).not.toBe(toneColor('neutral'));
  });

  it('NEGATIVE: 🎯 ENTERABLE_KIND does not carry gajjala (the 📉 / 🔻 precedent)', () => {
    expect(Object.prototype.hasOwnProperty.call(ENTERABLE_KIND, 'gajjala')).toBe(false);
  });
});

/* 🚩 Gajjala's reads `sub` / `tf` / `sort` with its own meanings. Each case
 * below was a demonstrated carry (review 2026-10-13): a value set on one side
 * of the switch silently changed the board on the other. */
describe('tabSearch — gajjala drops its own params at the border (2026-10-13)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));

  it('the three params are the ones lib/gajjala reads', () => {
    expect([...GAJJALA_OWN_PARAMS]).toEqual([GG_SUB_PARAM, GG_TF_PARAM, GG_SORT_PARAM]);
  });

  it('NEGATIVE: Support tf=15m → gajjala sends no tf (his 5-minute setups are not redrawn on 15m bars)', () => {
    const next = sw('tab=support&symbol=AAPL&window=1y&tf=15m', 'gajjala');
    expect(next.get('tab')).toBe('gajjala');
    expect(next.has('tf')).toBe(false);
    expect(parseGgTf(next.get('tf'))).toBeNull();
    expect(next.get('symbol')).toBe('AAPL');
    expect(next.get('window')).toBe('1y');
  });

  it('NEGATIVE: gajjala tf=5m → support opens on Daily, not the 24-hour frame', () => {
    const next = sw('tab=gajjala&sub=bull_flag&tf=5m', 'support');
    expect(next.has('tf')).toBe(false);
    expect(next.has('sub')).toBe(false);
    expect(parseTf(next.get('tf'))).toBe('daily');
    // the carry it replaces: the same value read by Support WAS the 24h frame
    expect(parseTf('5m')).toBe('24h');
  });

  it('NEGATIVE: gajjala sub=premarket&sort=change → Back in Demand carries neither', () => {
    const next = sw('tab=gajjala&sub=premarket&sort=change&universe=full', 'zones');
    expect(next.get('tab')).toBe('zones');
    expect(next.has('sub')).toBe(false);
    expect(next.has('sort')).toBe(false);
    expect(next.get('universe')).toBe('full');
  });

  it('a click on gajjala while ON gajjala keeps sub / tf / sort', () => {
    const next = sw('tab=gajjala&sub=premarket&tf=15m&sort=change', 'gajjala');
    expect(next.get('sub')).toBe('premarket');
    expect(next.get('tf')).toBe('15m');
    expect(next.get('sort')).toBe('change');
  });

  it('NEGATIVE: a switch between two other tabs still carries tf / sort (the old behaviour, untouched)', () => {
    const next = sw('tab=zones&sort=room&tf=15m', 'support');
    expect(next.get('sort')).toBe('room');
    expect(next.get('tf')).toBe('15m');
  });
});

/* 🚩 Gajjala's 1-minute page (2026-10-27, BUILD_SPEC27 §3.8). Ajay: "Can you create a new page, I would like you to
 * do the same logic of Gajjalas but on 1 min candles please." and "do everything and also add the track record for it
 * from today..". The same board on its own endpoint; its tab sits right after 🚩 Gajjala's and is not a tile board. */
describe('🚩 Gajjala 1-minute tab registry (2026-10-27)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));
  const HIS_1 = 'Can you create a new page, I would like you to do the same logic of Gajjalas but on 1 min candles please.';

  // WIDENED 2026-11-01 — 🧪 gajjala_audited now sits between 🚩 gajjala and gajjala_1m (gg-audited spec §3.8)
  // WIDENED 2026-11-01 — 🥇 luk now sits between gajjala_1m and 🕯️ doji_sweep (luk spec §3.13)
  // WIDENED 2026-11-15 — 👀 gajjala_watch now sits between gajjala_1m and 🥇 luk (gajjala-watch spec §3.8)
  it("sits once, right after 'gajjala_audited' and right before 'high_adr' (re-pinned 2026-12-07; was 'gajjala_watch')", () => {
    const i = CM_TABS.indexOf('gajjala_1m');
    expect(i).toBeGreaterThan(-1);
    expect(CM_TABS.filter((t) => t === 'gajjala_1m')).toHaveLength(1);
    expect(CM_TABS[i - 1]).toBe('gajjala_audited');
    expect(CM_TABS[i + 1]).toBe('high_adr');   // RE-PINNED 2026-12-07 — 📏 high_adr between gajjala_1m and 👀 gajjala_watch (Ajay: "Can you create me a tab with high ADR next to Gajjala and gajjala watch..")
    expect(CM_TABS[i + 2]).toBe('gajjala_watch');
    expect(parseTab('gajjala_1m')).toBe('gajjala_1m');
  });

  it('is not a tile board (its own endpoint) — NEGATIVE: 🚩 gajjala still is not one either', () => {
    expect(isBoardTab('gajjala_1m')).toBe(false);
    expect(isBoardTab('gajjala')).toBe(false);
    expect(GAJJALA_TABS).toEqual(['gajjala', 'gajjala_audited', 'gajjala_1m']);  // WIDENED 2026-11-01 — 🧪 gajjala_audited joins
  });

  it('TAB_META: the label and the blurb as BUILD_SPEC27 §3.8 writes them (re-pinned 2026-11-18: RETIRED)', () => {
    const m = TAB_META.gajjala_1m;
    expect(m.label).toBe("Gajjala's 1-min");
    // RE-PINNED 2026-11-18 (retire-1m spec §3.10) — Ajay: "This is good info stop 1 min tab it was a good experiment".
    // The blurb says RETIRED and past tense; it drops "rings your phone live since 2026-10-29" and "about once a minute".
    expect(m.blurb).toBe('\u{1F6A9} Gajjala’s five setups — the same rules, over the same scanner list — read on CLOSED 1-minute candles (the Fade on 5-minute first). RETIRED 2026-11-18 by your call: "This is good info stop 1 min tab it was a good experiment" — its 1-minute pass no longer runs and nothing from it rings; this page keeps its \u{1F3C1} Track record (2026-10-27 to 2026-11-17). Its alerts rang your phone 2026-10-29 to 2026-11-17; what it recorded 2026-10-27 to 10-28 was never sent. Ajay 2026-10-27: "Can you create a new page, I would like you to do the same logic of Gajjalas but on 1 min candles please." GG trades these setups on 5-minute bars — this page was a Cheetah variant. UNMEASURED — nothing here trades or enters a lane. Not advice.');
    // WIDENED 2026-10-29 (BUILD_SPEC29 D2/D6): the blurb never says the word shadow
    // (the contract: shadow iff GAJJALA_1M_PUSH_MODE is "shadow") and says what the shadow days were.
    for (const w of [HIS_1, 'RETIRED 2026-11-18', 'This is good info stop 1 min tab it was a good experiment',
      '2026-10-27 to 10-28 was never sent', 'Cheetah variant', 'UNMEASURED', 'Not advice.']) expect(m.blurb).toContain(w);
    expect(m.blurb).not.toMatch(/\bshadow\b/);
    // NEGATIVE (2026-11-18): no live-ring promise and no cadence word on a retired page
    expect(m.blurb).not.toMatch(/rings your phone live since|about once a minute/);
  });

  it('NEGATIVE: the blurb never says the b-word / "fake", never promises a ring, never claims an edge', () => {
    const b = TAB_META.gajjala_1m.blurb;
    expect(b).not.toMatch(new RegExp(['b' + 'ounce', 'fake'].join('|'), 'i'));
    // WIDENED 2026-10-29 / RE-PINNED 2026-11-18: retired — the guard keeps the rest.
    expect(b).not.toMatch(/phone rings|edge|win rate/i);
    expect(b).not.toMatch(/until you say so|recorded in shadow/i);
    // NEGATIVE: the label is its own, never 🚩 Gajjala's
    expect(TAB_META.gajjala_1m.label).not.toBe(TAB_META.gajjala.label);
  });

  it('NEGATIVE: gajjala → gajjala_1m drops sub / tf / sort (a 5-minute tf=15m means nothing on the 1-minute page)', () => {
    const next = sw('tab=gajjala&sub=premarket&tf=15m&sort=change&universe=full', 'gajjala_1m');
    expect(next.get('tab')).toBe('gajjala_1m');
    for (const k of GAJJALA_OWN_PARAMS) expect(next.has(k)).toBe(false);
    expect(next.get('universe')).toBe('full');
  });

  it('NEGATIVE: gajjala_1m → gajjala drops them too (a tf=1m never reaches the 5-minute board)', () => {
    const next = sw('tab=gajjala_1m&sub=bull_flag&tf=1m&sort=change', 'gajjala');
    expect(next.get('tab')).toBe('gajjala');
    for (const k of GAJJALA_OWN_PARAMS) expect(next.has(k)).toBe(false);
    expect(parseGgTf(next.get('tf'))).toBeNull();
  });

  it('NEGATIVE: gajjala_1m → support drops them (the 🚩 border rule on the new tab)', () => {
    const next = sw('tab=gajjala_1m&sub=bull_flag&tf=5m&symbol=AAPL', 'support');
    for (const k of GAJJALA_OWN_PARAMS) expect(next.has(k)).toBe(false);
    expect(next.get('symbol')).toBe('AAPL');
  });

  it('a click on gajjala_1m while ON gajjala_1m keeps sub / tf / sort', () => {
    const next = sw('tab=gajjala_1m&sub=premarket&tf=1m&sort=change', 'gajjala_1m');
    expect(next.get('sub')).toBe('premarket');
    expect(next.get('tf')).toBe('1m');
    expect(next.get('sort')).toBe('change');
  });

  it("parseGgTf: '1m' only where the page offers it — NEGATIVE: rejected for 🚩 Gajjala's", () => {
    expect(parseGgTf('1m')).toBeNull();
    expect(parseGgTf('1m', ['1m', '5m'])).toBe('1m');
    expect(parseGgTf('5m', ['1m', '5m'])).toBe('5m');
    expect(parseGgTf('15m', ['1m', '5m'])).toBeNull();
    expect(parseGgTf('5m')).toBe('5m');
    expect(parseGgTf('15m')).toBe('15m');
    // NEGATIVE: an allowed list never admits a value that is not a frame
    expect(parseGgTf('2m', ['2m', '5m'])).toBeNull();
    expect(parseGgTf(null, ['1m'])).toBeNull();
  });

  it('ggTfs: the served variant.tfs (frames only, served order), else GG_TFS', () => {
    expect(ggTfs({ variant: { key: 'gajjala_1m', tab: 'gajjala_1m', tfs: ['1m', '5m'] } })).toEqual(['1m', '5m']);
    expect(ggTfs(null)).toBe(GG_TFS);
    expect(ggTfs({ variant: null })).toBe(GG_TFS);
    // NEGATIVE: a junk or empty served list never empties the toggle
    expect(ggTfs({ variant: { key: 'x', tab: 'x', tfs: ['junk'] } })).toBe(GG_TFS);
    expect(ggTfs({ variant: { key: 'x', tab: 'x', tfs: [] } })).toBe(GG_TFS);
    expect(ggTfs({ variant: { key: 'x', tab: 'x', tfs: ['5m', 'junk', '1m'] } })).toEqual(['5m', '1m']);
  });
});

// ── 🎢 High Beta (Ajay 2026-10-14: "Can you create a new tab for High Beta
// stocks"). A tile board off the dispatcher; slot right after 🔻 Down 10%+
// today, before 🚩 Gajjala's. UNMEASURED.
describe('🎢 High Beta tab registry (2026-10-14)', () => {
  it("sits once, right after 'drop10' and right before 'oversold' (RE-PINNED 2026-12-09; 'gajjala' before)", () => {
    expect(CM_TABS.filter((t) => t === 'high_beta')).toHaveLength(1);
    expect(CM_TABS.indexOf('high_beta')).toBe(CM_TABS.indexOf('drop10') + 1);
    // RE-PINNED 2026-12-09 — 🪫 oversold took the slot right after 🎢
    expect(CM_TABS.indexOf('oversold')).toBe(CM_TABS.indexOf('high_beta') + 1);
    // RE-PINNED 2026-12-10 — 🇯🇵 bnf_dip right after 🪫 oversold (bnftab spec §3.C.2)
    expect(CM_TABS.indexOf('bnf_dip')).toBe(CM_TABS.indexOf('oversold') + 1);
    // RE-PINNED 2026-12-20 — 📈 golden_cross between 🇯🇵 bnf_dip and 🚩 gajjala (golden-cross spec §4 main-session)
    expect(CM_TABS.indexOf('golden_cross')).toBe(CM_TABS.indexOf('bnf_dip') + 1);
    expect(CM_TABS.indexOf('gajjala')).toBe(CM_TABS.indexOf('golden_cross') + 1);
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
  });

  it('is a board tab (GET /chart-maps?tab=high_beta) and parses', () => {
    expect(isBoardTab('high_beta')).toBe(true);
    expect(parseTab('high_beta')).toBe('high_beta');
    expect(parseTab(' HIGH_BETA ')).toBe('high_beta');
  });

  it('NEGATIVE: near-miss spellings fall to the default tab', () => {
    for (const raw of ['high-beta', 'highbeta', 'high beta', 'beta', 'hb']) expect(parseTab(raw)).toBe(DEFAULT_TAB);
  });

  it('TAB_META: "🎢 High Beta" (no VS16), an UNMEASURED head, quotes his asks, never bounce or a forecast word', () => {
    const m = TAB_META.high_beta;
    expect(m.label).toBe('\u{1F3A2} High Beta');
    expect(m.label.includes('️')).toBe(false);
    expect(splitBlurb(m.blurb).head).toContain('UNMEASURED');
    expect(m.blurb).toContain('Can you create a new tab for High Beta stocks');
    expect(m.blurb).toContain('Can you please make sure you do a full scan.');
    expect(m.blurb).toContain('in the High Beta tab.I wanna able to sort my most volatile stocks');
    expect(m.blurb).not.toMatch(/bounce|fake|rebound|poised|will reverse|expected to|likely to|potential to|predict/i);
    // his four numbers, as the contract-pinned constants render them
    for (const n of ['β ≥ 1.5', 'β ≥ 2.0', 'top 20%', 'down 5%+ today']) expect(m.blurb).toContain(n);
  });

  it('NEGATIVE: 🎯 ENTERABLE_KIND does not carry high_beta (the 🔻 precedent)', () => {
    expect(Object.prototype.hasOwnProperty.call(ENTERABLE_KIND, 'high_beta')).toBe(false);
  });

  it('the tab-scoped sort keys', () => {
    expect(HB_SORT_SWING).toBe('hb_swing');
    expect(HB_SORT_DROP).toBe('hb_drop');
    expect(HB_SORT_VOL).toBe('hb_vol');
  });
});

describe('boardQuery — 🎢 High Beta boxes, mode and green switch ride only on their tab', () => {
  const get = (q: string, k: string) => new URLSearchParams(q).get(k);

  it('hb rides on high_beta when a box is ticked; hb_mode only when ALL; hb_all=1 only when on', () => {
    const q = boardQuery({ tab: 'high_beta', hbFilters: 'b20,d5', hbMode: 'all', hbAll: true, sort: 'hb_vol' });
    expect(get(q, 'tab')).toBe('high_beta');
    expect(get(q, 'hb')).toBe('b20,d5');
    expect(get(q, 'hb_mode')).toBe('all');
    expect(get(q, 'hb_all')).toBe('1');
  });

  it('NEGATIVE: nothing ticked, mode ANY and green off leave the URL clean', () => {
    for (const q of [boardQuery({ tab: 'high_beta' }),
                     boardQuery({ tab: 'high_beta', hbFilters: '', hbMode: 'any', hbAll: false })]) {
      for (const k of ['hb=', 'hb_mode', 'hb_all']) expect(q).not.toContain(k);
    }
  });

  it('NEGATIVE: hb / hb_mode / hb_all never ride on resiliency, drop10, dual_momentum or zones', () => {
    for (const tab of ['resiliency', 'drop10', 'dual_momentum', 'zones', 'fallen'] as const) {
      const q = boardQuery({ tab, hbFilters: 'b15', hbMode: 'all', hbAll: true });
      for (const k of ['hb=', 'hb_mode', 'hb_all']) expect(q, `${tab} ${k}`).not.toContain(k);
    }
  });

  it('NEGATIVE: the other tabs\' boxes and the room floor never ride on high_beta', () => {
    const q = boardQuery({ tab: 'high_beta', minRoom: 5, levels: '3', grades: 'x', phase: 'approaching',
                           dmFilters: 'amd', dmMode: 'all', resFilters: 't1', resMode: 'all', uvView: 'peers',
                           fallenDepth: '60' });
    for (const k of ['min_room', 'levels', 'grades', 'phase', 'dm=', 'dm_mode', 'res=', 'res_mode', 'uv=', 'depth=']) {
      expect(q, k).not.toContain(k);
    }
  });
});

describe('tabSearch — high_beta drops its own params at the border (2026-10-14)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));

  it('the five params are the ones lib/highBeta reads (2026-10-14 b: + hb_dir, hb_view)', () => {
    expect([...HB_OWN_PARAMS]).toEqual(['hb', 'hb_mode', 'hb_all', 'hb_dir', 'hb_view']);
  });

  it('the tab param round-trips: high_beta → drop10 → high_beta lands back on high_beta, universe kept', () => {
    const a = sw('tab=high_beta&universe=full', 'drop10');
    expect(a.get('tab')).toBe('drop10');
    const b = sw(a.toString(), 'high_beta');
    expect(b.get('tab')).toBe('high_beta');
    expect(parseTab(b.get('tab'))).toBe('high_beta');
    expect(b.get('universe')).toBe('full');
  });

  it('NEGATIVE: leaving high_beta drops hb / hb_mode / hb_all (they mean nothing on 🛡️ Resiliency)', () => {
    const next = sw('tab=high_beta&hb=b20,d5&hb_mode=all&hb_all=1&res=t1&universe=full', 'resiliency');
    for (const k of HB_OWN_PARAMS) expect(next.has(k), k).toBe(false);
    expect(next.get('res')).toBe('t1');
    expect(next.get('universe')).toBe('full');
  });

  it('NEGATIVE: entering high_beta drops a stale hb carried on another tab\'s address', () => {
    const next = sw('tab=zones&hb=qqq&hb_all=1&sort=room', 'high_beta');
    expect(next.has('hb')).toBe(false);
    expect(next.has('hb_all')).toBe(false);
    expect(next.get('sort')).toBe('room');
  });

  it('a click on high_beta while ON high_beta keeps hb / hb_mode / hb_all', () => {
    const next = sw('tab=high_beta&hb=b15&hb_mode=all&hb_all=1&sort=hb_vol', 'high_beta');
    expect(next.get('hb')).toBe('b15');
    expect(next.get('hb_mode')).toBe('all');
    expect(next.get('hb_all')).toBe('1');
    expect(next.get('sort')).toBe('hb_vol');
  });

  it('NEGATIVE: a switch between two other tabs keeps an hb param untouched (no reach beyond the border)', () => {
    const next = sw('tab=zones&hb=b15', 'drop10');
    expect(next.get('hb')).toBe('b15');
  });
});

// ---------------------------------------------------------------------------
// 2026-10-14 b — 🎢 header sorts + the Price | Sales view. Ajay 2026-10-14:
// "Can you add sort function on the headers and also 5 day and 21 days columns
// ... and also add sales tab make it like hot sector ...". `hb_dir` rides to
// the server on high_beta only; `hb_view` is FE-only and never rides at all.
// ---------------------------------------------------------------------------
describe('boardQuery — 🎢 hb_dir rides on high_beta only; hb_view never (2026-10-14 b)', () => {
  const get = (q: string, k: string) => new URLSearchParams(q).get(k);

  it('hb_dir rides beside the sort on high_beta', () => {
    const q = boardQuery({ tab: 'high_beta', sort: 'hb_ret_5d', hbDir: 'asc' });
    expect(get(q, 'hb_dir')).toBe('asc');
    expect(get(q, 'sort')).toBe('hb_ret_5d');
  });

  it('NEGATIVE: no direction asked -> no hb_dir (the default page sends none)', () => {
    for (const q of [boardQuery({ tab: 'high_beta' }), boardQuery({ tab: 'high_beta', hbDir: '' })]) {
      expect(q).not.toContain('hb_dir');
    }
  });

  it('NEGATIVE: hb_dir never rides on zones, drop10, resiliency, dual_momentum or fallen', () => {
    for (const tab of ['zones', 'drop10', 'resiliency', 'dual_momentum', 'fallen'] as const) {
      expect(boardQuery({ tab, hbDir: 'asc' }), tab).not.toContain('hb_dir');
    }
  });

  it('NEGATIVE: hb_view is never in a board query, on any tab (the view is FE-only)', () => {
    for (const tab of ['high_beta', 'zones', 'drop10'] as const) {
      const q = boardQuery({ tab, hbDir: 'desc', hbAll: true, ...({ hbView: 'sales' } as object) } as never);
      expect(q, tab).not.toContain('hb_view');
      expect(q, tab).not.toContain('sales');
    }
  });
});

describe('tabSearch — hb_dir / hb_view drop at the high_beta border (2026-10-14 b)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));

  it('NEGATIVE: leaving high_beta drops hb_dir and hb_view', () => {
    const next = sw('tab=high_beta&sort=hb_ret_5d&hb_dir=asc&hb_view=sales&universe=full', 'zones');
    expect(next.has('hb_dir')).toBe(false);
    expect(next.has('hb_view')).toBe(false);
    expect(next.get('universe')).toBe('full');
  });

  it('NEGATIVE: entering high_beta drops a stale hb_dir / hb_view carried on another tab', () => {
    const next = sw('tab=drop10&hb_dir=asc&hb_view=sales&sort=drop10_rvol', 'high_beta');
    expect(next.has('hb_dir')).toBe(false);
    expect(next.has('hb_view')).toBe(false);
    expect(next.get('tab')).toBe('high_beta');
  });

  it('a click on high_beta while ON high_beta keeps hb_dir and hb_view', () => {
    const next = sw('tab=high_beta&sort=hb_eq_score&hb_dir=asc&hb_view=sales', 'high_beta');
    expect(next.get('hb_dir')).toBe('asc');
    expect(next.get('hb_view')).toBe('sales');
    expect(next.get('sort')).toBe('hb_eq_score');
  });
});

// ---------------------------------------------------------------------------
// 2026-10-14 — the 🎢 tab's liquidity floor defaults to "No floor" (his screenshot ask)
// ---------------------------------------------------------------------------
import * as CMx from './chartMaps';

describe('per-tab liquidity default (🎢 = any)', () => {
  it('high_beta defaults to any, every other tab to the house default', () => {
    expect(CMx.defaultMinTier('high_beta')).toBe('any');
    expect(CMx.parseTier(null, 'high_beta')).toBe('any');
    expect(CMx.parseTier('', 'high_beta')).toBe('any');
    expect(CMx.parseTier('ok', 'high_beta')).toBe('ok');
    expect(CMx.defaultMinTier('zones')).toBe(CMx.DEFAULT_MIN_TIER);
    expect(CMx.parseTier(null, 'drop10')).toBe('ok');
    expect(CMx.parseTier(null)).toBe('ok');
  });
  it('the query omits the tab default and sends an explicit floor on 🎢', () => {
    const q1 = CMx.boardQuery({ tab: 'high_beta', minTier: 'any' } as never);
    expect(String(q1)).not.toContain('min_tier');
    const q2 = CMx.boardQuery({ tab: 'high_beta', minTier: 'ok' } as never);
    expect(String(q2)).toContain('min_tier=ok');
    // NEGATIVE: on another tab "any" is NOT the default, so it is sent; "ok" is not
    const q3 = CMx.boardQuery({ tab: 'zones', minTier: 'any' } as never);
    expect(String(q3)).toContain('min_tier=any');
    const q4 = CMx.boardQuery({ tab: 'zones', minTier: 'ok' } as never);
    expect(String(q4)).not.toContain('min_tier');
  });
  it('pins the per-tab defaults to the backend literal', async () => {
    // Vite `?raw` (typed by src/test/vite-raw.d.ts): the backend file read at transform time
    const { default: src } = await import('../../../backend/chart_maps/board.py?raw');
    const m = src.match(/TAB_DEFAULT_MIN_TIER = \{([^}]*)\}/);
    expect(m).not.toBeNull();
    const pairs = Object.fromEntries([...(m![1].matchAll(/"([a-z_0-9]+)":\s*"([a-z]+)"/g))].map((x) => [x[1], x[2]]));
    expect(pairs).toEqual(CMx.TAB_DEFAULT_MIN_TIER);
  });
});


describe('tabSearch — an hb_* header sort never leaves the 🎢 tab (2026-10-15)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));
  it('drops sort=hb_* crossing out of high_beta, keeps it on a same-tab click', () => {
    const out = sw('tab=high_beta&sort=hb_ret_5d&hb_dir=asc', 'zones');
    expect(out.get('sort')).toBeNull();
    expect(out.get('hb_dir')).toBeNull();
    const same = sw('tab=high_beta&sort=hb_ret_5d&hb_dir=asc', 'high_beta');
    expect(same.get('sort')).toBe('hb_ret_5d');
    expect(same.get('hb_dir')).toBe('asc');
  });
  it('NEGATIVE: a non-hb sort still crosses, and crossing INTO high_beta keeps the generic sort for board() to resolve', () => {
    expect(sw('tab=high_beta&sort=default', 'zones').get('sort')).toBe('default');
    expect(sw('tab=zones&sort=room', 'high_beta').get('sort')).toBe('room');
  });
});

import { IZ_OPEN_PARAM } from './chartMaps';

describe('tabSearch — 🧭 iz_open lives on the zones tab only (2026-10-15)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));
  it('the param is named iz_open', () => {
    expect(IZ_OPEN_PARAM).toBe('iz_open');
  });
  it('drops iz_open leaving zones, including the bare DEFAULT_TAB url (no tab param)', () => {
    expect(DEFAULT_TAB).toBe('zones');
    expect(sw('tab=zones&iz_open=GLD', 'vcp').has(IZ_OPEN_PARAM)).toBe(false);
    expect(sw('iz_open=GLD', 'vcp').has(IZ_OPEN_PARAM)).toBe(false);
  });
  it('keeps iz_open on a click on zones', () => {
    expect(sw('iz_open=GLD', 'zones').get(IZ_OPEN_PARAM)).toBe('GLD');
    expect(sw('tab=zones&iz_open=GLD', 'zones').get(IZ_OPEN_PARAM)).toBe('GLD');
  });
  it('drops a hand-typed stray on another tab', () => {
    expect(sw('tab=vcp&iz_open=GLD', 'ict').has(IZ_OPEN_PARAM)).toBe(false);
  });
  it('NEGATIVE: universe / symbol survive every one of these', () => {
    for (const [q, t] of [
      ['tab=zones&iz_open=GLD&universe=full&symbol=AAPL', 'vcp'],
      ['iz_open=GLD&universe=full&symbol=AAPL', 'vcp'],
      ['iz_open=GLD&universe=full&symbol=AAPL', 'zones'],
      ['tab=zones&iz_open=GLD&universe=full&symbol=AAPL', 'zones'],
      ['tab=vcp&iz_open=GLD&universe=full&symbol=AAPL', 'ict'],
    ] as Array<[string, CmTab]>) {
      const out = sw(q, t);
      expect(out.get('universe')).toBe('full');
      expect(out.get('symbol')).toBe('AAPL');
      expect(out.get('tab')).toBe(t);
    }
  });
  it('NEGATIVE: the gajjala / high_beta border rules are unchanged by it', () => {
    const g = sw('tab=gajjala&sub=premarket&sort=change&iz_open=GLD', 'zones');
    expect(g.has('sub')).toBe(false);
    expect(g.has('sort')).toBe(false);
    expect(g.get(IZ_OPEN_PARAM)).toBe('GLD');
    const h = sw('tab=high_beta&hb_mode=all&iz_open=GLD', 'zones');
    for (const k of HB_OWN_PARAMS) expect(h.has(k)).toBe(false);
    expect(h.get(IZ_OPEN_PARAM)).toBe('GLD');
    expect(sw('tab=zones&iz_open=GLD&tf=15m', 'gajjala').has('tf')).toBe(false);
    expect(sw('tab=zones&iz_open=GLD&tf=15m', 'gajjala').has(IZ_OPEN_PARAM)).toBe(false);
  });
});

// ── 🕯️ Doji Sweep (Ajay 2026-10-16: "create me a new tab for Doji candle after
// a sweep. For any stocks after a down trend. May be from all chart maps
// especially on the 60% 70% down stocks"). A tile board off the dispatcher;
// slot right after 🚩 Gajjala's, before 〰️ 9 EMA · W/M.
describe('🕯️ Doji Sweep tab registry (2026-10-16)', () => {
  const ASK = 'create me a new tab for Doji candle after a sweep. For any stocks after a down trend. May be from all chart maps especially on the 60% 70% down stocks';

  it("sits once, right after 'gajjala' and right before 'ema_frames'", () => {
    expect(CM_TABS.filter((t) => t === 'doji_sweep')).toHaveLength(1);
    // WIDENED 2026-10-27 — 🕯️ doji_sweep now follows 🚩 gajjala_1m, which follows 🚩 gajjala (BUILD_SPEC27)
    // WIDENED 2026-11-01 — 🧪 gajjala_audited sits between 🚩 gajjala and gajjala_1m (gg-audited spec §3.8)
    // WIDENED 2026-11-01 — 🥇 luk sits between gajjala_1m and 🕯️ doji_sweep (luk spec §3.13)
    // WIDENED 2026-11-15 — 👀 gajjala_watch sits between gajjala_1m and 🥇 luk (gajjala-watch spec §3.8)
    // RE-PINNED 2026-12-13 — 🎓 stockfessor between 🥇 luk and 🕯️ doji_sweep (Ajay: "call it stock fessor", stockfessor spec §7 Q10 default kept)
    expect(CM_TABS.indexOf('stockfessor')).toBe(CM_TABS.indexOf('luk') + 1);
    expect(CM_TABS.indexOf('doji_sweep')).toBe(CM_TABS.indexOf('stockfessor') + 1);
    // RE-PINNED 2026-11-18 — 🎬 replays between 👀 gajjala_watch and 🥇 luk (Ajay: "Can you put replays tab next to the Gajjala's please")
    // RE-PINNED 2026-12-13 — 🅰️ gajjala_aplus between 👀 gajjala_watch and 🎬 replays (Ajay: "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day..", ptag spec §7 #2)
    expect(CM_TABS.indexOf('gajjala_aplus')).toBe(CM_TABS.indexOf('gajjala_watch') + 1);
    expect(CM_TABS.indexOf('replays')).toBe(CM_TABS.indexOf('gajjala_aplus') + 1);
    // RE-PINNED 2026-12-07 — 🧱 order_flow between 🎬 replays and 🥇 luk (orderflow-tab spec §7 #11, his call Q11)
    expect(CM_TABS.indexOf('order_flow')).toBe(CM_TABS.indexOf('replays') + 1);
    expect(CM_TABS.indexOf('luk')).toBe(CM_TABS.indexOf('order_flow') + 1);
    // RE-PINNED 2026-12-07 — 📏 high_adr between gajjala_1m and 👀 gajjala_watch (Ajay: "Can you create me a tab with high ADR next to Gajjala and gajjala watch..")
    expect(CM_TABS.indexOf('high_adr')).toBe(CM_TABS.indexOf('gajjala_1m') + 1);
    expect(CM_TABS.indexOf('gajjala_watch')).toBe(CM_TABS.indexOf('high_adr') + 1);
    expect(CM_TABS.indexOf('gajjala_1m')).toBe(CM_TABS.indexOf('gajjala_audited') + 1);
    expect(CM_TABS.indexOf('gajjala_audited')).toBe(CM_TABS.indexOf('gajjala') + 1);
    expect(CM_TABS.indexOf('ema_frames')).toBe(CM_TABS.indexOf('doji_sweep') + 1);
    expect(CM_TABS.slice(0, 3)).toEqual(['zones', 'deep_demand', 'quick_bounce']);
  });

  it('is a board tab (GET /chart-maps?tab=doji_sweep) and parses', () => {
    expect(isBoardTab('doji_sweep')).toBe(true);
    expect(parseTab('doji_sweep')).toBe('doji_sweep');
    expect(parseTab(' DOJI_SWEEP ')).toBe('doji_sweep');
  });

  it('NEGATIVE: near-miss spellings fall to the default tab', () => {
    for (const raw of ['doji', 'doji-sweep', 'dojisweep', 'doji sweep', 'sweep']) expect(parseTab(raw)).toBe(DEFAULT_TAB);
  });

  it('TAB_META: "🕯️ Doji Sweep" (VS16 included), his ask and his test verbatim, the B14 head', () => {
    const m = TAB_META.doji_sweep;
    expect(m.label).toBe('\u{1F56F}\u{FE0F} Doji Sweep');
    expect(m.blurb).toContain(ASK);
    expect(m.blurb).toContain('Within 5% either side counts as a test');
    // AMENDMENTS6 B14 — the head is the scanner line; the blurb never quotes a measured number
    expect(splitBlurb(m.blurb).head).toBe('\u{1F56F}\u{FE0F} a doji on a test of the prior low, after a downtrend — the measured read is on the board; a scanner, not an entry.');
  });

  it('NEGATIVE: the blurb never says "until the backtest lands" or UNMEASURED (B14: that line lives in the board header), never the b-word or a forecast word', () => {
    const b = TAB_META.doji_sweep.blurb;
    expect(b).not.toContain('until the backtest lands');
    expect(b).not.toContain('UNMEASURED');
    // the b-word is spelt in two halves so the word itself never sits in this block
    expect(b).not.toMatch(new RegExp(`${['bou', 'nce'].join('')}|fake|rebound|poised|will reverse|expected to|likely to|potential to|predict`, 'i'));
  });

  it('NEGATIVE: 🎯 ENTERABLE_KIND does not carry doji_sweep; no per-tab floor (the house "ok")', () => {
    expect(Object.prototype.hasOwnProperty.call(ENTERABLE_KIND, 'doji_sweep')).toBe(false);
    expect(TAB_DEFAULT_MIN_TIER.doji_sweep).toBeUndefined();
  });

  it('the shared params are the ones lib/dojiSweep owns', () => {
    expect([...DJ_OWN_PARAMS]).toEqual(['dj', 'dj_body']);
  });
});

describe('boardQuery — 🕯️ the chips and the body switch ride only on doji_sweep', () => {
  const get = (q: string, k: string) => new URLSearchParams(q).get(k);

  it('dj and dj_body ride on doji_sweep when the caller passes them', () => {
    const q = boardQuery({ tab: 'doji_sweep', djFilters: 'w52_60,reclaimed', djBody: '10' });
    expect(get(q, 'tab')).toBe('doji_sweep');
    expect(get(q, 'dj')).toBe('w52_60,reclaimed');
    expect(get(q, 'dj_body')).toBe('10');
  });

  it('NEGATIVE: nothing ticked and the default body leave the URL clean', () => {
    for (const q of [boardQuery({ tab: 'doji_sweep' }), boardQuery({ tab: 'doji_sweep', djFilters: '', djBody: '' })]) {
      for (const k of ['dj=', 'dj_body']) expect(q, k).not.toContain(k);
    }
  });

  it('NEGATIVE: dj / dj_body never ride on fallen (or any other tab)', () => {
    for (const tab of ['fallen', 'high_beta', 'zones', 'drop10'] as const) {
      const q = boardQuery({ tab, djFilters: 'mas', djBody: '10' });
      expect(new URLSearchParams(q).has('dj'), tab).toBe(false);
      expect(new URLSearchParams(q).has('dj_body'), tab).toBe(false);
    }
  });

  it('NEGATIVE: the other tabs\' boxes never ride on doji_sweep', () => {
    const q = boardQuery({ tab: 'doji_sweep', hbFilters: 'b15', hbMode: 'all', hbAll: true, fallenDepth: '60',
                           dmFilters: 'amd', resFilters: 't1' });
    for (const k of ['hb=', 'hb_mode', 'hb_all', 'depth=', 'dm=', 'res=']) expect(q, k).not.toContain(k);
  });
});

describe('tabSearch — doji_sweep drops its own params at the border (2026-10-16)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));

  it('leaving doji_sweep for fallen drops dj, dj_body and sort=doji_test; universe kept', () => {
    const next = sw('tab=doji_sweep&dj=w52_60,mas&dj_body=10&sort=doji_test&universe=full', 'fallen');
    expect(next.get('tab')).toBe('fallen');
    expect(next.has('dj')).toBe(false);
    expect(next.has('dj_body')).toBe(false);
    expect(next.has('sort')).toBe(false);
    expect(next.get('universe')).toBe('full');
  });

  it('entering doji_sweep drops a stale dj / dj_body / doji sort carried on another address', () => {
    const next = sw('tab=fallen&dj=mas&dj_body=10&sort=doji_ath', 'doji_sweep');
    expect(next.has('dj')).toBe(false);
    expect(next.has('dj_body')).toBe(false);
    expect(next.has('sort')).toBe(false);
  });

  it('NEGATIVE: a click on doji_sweep while ON doji_sweep keeps dj / dj_body / the doji sort', () => {
    const next = sw('tab=doji_sweep&dj=reclaimed&dj_body=10&sort=doji_test', 'doji_sweep');
    expect(next.get('dj')).toBe('reclaimed');
    expect(next.get('dj_body')).toBe('10');
    expect(next.get('sort')).toBe('doji_test');
  });

  it('NEGATIVE: leaving doji_sweep keeps a non-doji sort (the default order key)', () => {
    const next = sw('tab=doji_sweep&sort=default', 'fallen');
    expect(next.get('sort')).toBe('default');
  });

  it('NEGATIVE: crossing fallen → zones never touches a non-doji sort or another tab\'s params', () => {
    const next = sw('tab=fallen&sort=fallen_depth&depth=60', 'zones');
    expect(next.get('sort')).toBe('fallen_depth');
    expect(next.get('depth')).toBe('60');
  });
});

describe('tabSearch — 🌙 overnight drops its own params at the border (2026-10-19)', () => {
  const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));

  it('the shared params are the ones lib/overnightSession owns', () => {
    expect([...ON_OWN_PARAMS]).toEqual(['on_sub', 'on_sort', 'on_lev']);
  });

  it('leaving overnight for support drops on_sub, on_sort and on_lev; universe kept', () => {
    const next = sw('tab=overnight&on_sub=session&on_sort=losers&on_lev=1&universe=full', 'support');
    expect(next.get('tab')).toBe('support');
    for (const k of ON_OWN_PARAMS) expect(next.has(k), k).toBe(false);
    expect(next.get('universe')).toBe('full');
  });

  it('entering overnight drops a stale on_* carried on another address', () => {
    const next = sw('tab=zones&on_sub=gappers&on_sort=dollar&on_lev=1', 'overnight');
    expect(next.get('tab')).toBe('overnight');
    for (const k of ON_OWN_PARAMS) expect(next.has(k), k).toBe(false);
  });

  it('NEGATIVE: a click on overnight while ON overnight keeps on_sub / on_sort / on_lev', () => {
    const next = sw('tab=overnight&on_sub=gappers&on_sort=dollar&on_lev=1', 'overnight');
    expect(next.get('on_sub')).toBe('gappers');
    expect(next.get('on_sort')).toBe('dollar');
    expect(next.get('on_lev')).toBe('1');
  });

  it('NEGATIVE: crossing between two other tabs never touches on_* (only the overnight border drops them)', () => {
    const next = sw('tab=zones&on_sort=dollar', 'vcp');
    expect(next.get('on_sort')).toBe('dollar');
  });

  it('NEGATIVE: the gajjala `sub` / `sort` are not overnight params — the overnight border leaves a plain sort alone', () => {
    const next = sw('tab=overnight&sort=room', 'zones');
    expect(next.get('sort')).toBe('room');
  });

  it('TAB_META.overnight names both subs and types no floor, clock or $ figure', () => {
    const b = TAB_META.overnight.blurb;
    expect(TAB_META.overnight.label).toBe('Overnight');
    expect(b).toContain('\u{1F319} Overnight session');
    expect(b).toContain('Gappers');
    expect(b).toContain('UNMEASURED');
    expect(splitBlurb(b).head).toBe('Two sub-tabs: \u{1F319} Overnight session (the default) and Gappers.');
    const session = b.slice(0, b.indexOf('Gappers:'));
    expect(session).not.toMatch(/\$\d|\d\d:\d\d|\d+ minutes|\d+ min\b/);
    expect(b).not.toMatch(new RegExp(`${['bou', 'nce'].join('')}|fake`, 'i'));
  });
});
