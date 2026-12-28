/* 📌 GnT — tracking Tito Adhikary (@GnT_Trades).
 *
 * Ajay 2026-09-12: "Can you create a new tab on chartmaps tracking this
 * person.. https://x.com/GnT_Trades ... He had humongous growth of stocks" and
 * "do this daily twice. and create a tab for me. I wanna track his stocks for
 * investing".
 *
 * ═══════════════════════════════════════════════════════════════════════════
 * WHY THIS BOARD SHOWS SENTENCES AND NOT A TICKER LIST
 * ═══════════════════════════════════════════════════════════════════════════
 * He does not post a portfolio. Two incompatible kinds of mention share his
 * timeline, and a bare ticker list conflates them:
 *
 *   FORWARD IDEA  "$SPCX reclaiming 150 into the close. Definitely on watch
 *                  next week, it held up nice all week"        ← what Ajay wants
 *   CLOSED RECAP  "Great day on $QQQ puts, +$12K"              ← a SHORT, done
 *                 "Best trades were on $NVDA $RKLB $GS $NFLX"  ← past tense
 *                 "Traded $NFLX $NVDA $BBBY today"             ← 2022; BBBY is gone
 *
 * So every row leads with his actual words and its age. The ticker is the
 * label, the sentence is the content.
 *
 * AND NO ROW CLAIMS A DIRECTION. One of his own posts reads "caught the upside
 * on $FSLR and downside on $META $TSLA" — one sentence, two directions, split
 * across three tickers. Any long/short badge would mark META and TSLA as longs.
 * The chips below are WORDS FOUND IN THE POST, not a reading of it.
 *
 * The overlay columns are this app's own read of his names — coverage, demand
 * band, growth screen — which is the entire reason this is a Chart Maps tab and
 * not a link to X.
 *
 * Nothing here gates a scan, an alert or a lane.
 *
 * EXCEPT (2026-10-27, Ajay: "Add them to Gajjals, they are pretty good"): an
 * account the registry flags for Gajjala's tab has its fresh names added to
 * that scan's candidates, tagged on Gajjala's own board; GG's rules still
 * decide every read and every A+. This board only prints what the server
 * serves about it — `source_text`, `claim_text`, `gajjala_text`, `style` —
 * and types none of those words itself; a new account's key is typed only in
 * TRADER_TABS below.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { API } from '../lib/apiBase';
import { TickerLink } from './TickerLink';
import { GrowthChip } from './GrowthChip';
import { PromoOriginChip } from './PromoOriginChip';
import { ShortInterestChip } from './ShortInterestChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { ExplosiveChip } from './ExplosiveChip';
import { EnterableChip } from './EnterableChip';
import { BandStructureChip } from './BandStructureChip';
import { HiddenCount } from './HiddenCount';
import { useEnterableFilter, useEnterablePartition } from '../hooks/useEnterableFilter';
import { ExplosiveFirstToggle } from './ExplosiveFirstToggle';
import { useBounceRoom } from '../hooks/useBounceRoom';
import { useExplosiveOrder } from '../hooks/useExplosiveOrder';

export type GntPost = {
  id?: string; text?: string; created_at?: string | null;
  url?: string; flags?: string[];
};
export type GntZone = { missing?: boolean; in_band?: boolean; intact?: boolean | null };
export type GntGrowth = { sales?: number | null; eps?: number | null; refused?: boolean };
export type GntTicker = {
  symbol: string; mentions: number; flags: string[];
  last_post: GntPost; posts?: GntPost[];
  age_days?: number | null; fresh?: boolean;
  /** null = we could not load a universe at all — unknown, not "uncovered". */
  covered?: boolean | null;
  growth?: GntGrowth | null; zone?: GntZone | null;
};
/** The SERVED verdict of the last refresh (2026-10-22). `note` is the one
 *  sentence the board prints — whether the x.com page answered, when, and
 *  when it last did if not. The board types nothing of its own about it:
 *  "Checked twice a day" sat on this board through four weeks of a dark
 *  source (2026-09-25 → 10-22) while every row was a month old. */
export type GntRefresh = {
  at?: string | null; ok?: boolean | null; last_ok_at?: string | null;
  stored?: number | null; sources?: Record<string, number>; errors?: string[];
  recent_shape?: string | null; note?: string | null;
};
/** The SERVED profile block of a tracked account (traders/registry.py `profile`, 2026-10-27) — typed, not drawn. */
export type GntProfile = {
  user_id?: number | null; followers?: number | null; following?: number | null; joined?: string | null;
  ideas?: number | null; bio?: string | null; read?: string | null;
};
export type GntPayload = {
  handle?: string; display?: string; profile_url?: string;
  usic?: { year?: number; division?: string; return_pct?: number; rank?: number;
           source?: string; note?: string } | null;
  /** 2026-10-27: served by traders/feed.py board() — which service his posts are read from (a served key), the words
   *  for it, the championship line (null when he claims none), the Gajjala line (null unless flagged), his own
   *  style sentence and the profile block. The board prints each only when served. */
  source?: string | null; source_text?: string | null; claim_text?: string | null;
  gajjala_text?: string | null; style?: string | null; profile?: GntProfile | null;
  n_posts?: number; n_tickers?: number; n_fresh?: number; fresh_days?: number;
  newest_post_at?: string | null; newest_age_days?: number | null;
  tickers?: GntTicker[]; disclaimer?: string; error?: string;
  refresh?: GntRefresh | null;
};

/** The words found in his post. A chip is EVIDENCE, never a verdict — see the
 *  $FSLR/$META/$TSLA case in the header comment. */
const FLAG_TONE: Record<string, string> = {
  puts: 'gnt-bear', short: 'gnt-bear',
  calls: 'gnt-bull', long: 'gnt-bull',
  watch: 'gnt-watch', recap: 'gnt-dim',
};
const FLAG_TITLE: Record<string, string> = {
  puts: 'The post mentions puts — a BEARISH trade. Read the sentence.',
  short: 'The post mentions a downside/short trade.',
  calls: 'The post mentions calls.',
  long: 'The post mentions a breakout, reclaim or upside.',
  watch: 'The post reads as forward-looking — a watch, not a closed trade.',
  recap: 'The post reads as a RECAP of a trade already closed, not an open idea.',
};

/** "2h" · "3d" · "1y" — age is the first thing that decides whether a row is an
 *  idea or history, so it has to be readable at a glance. */
export function ageText(days?: number | null): string {
  if (days == null) return '—';
  if (days === 0) return 'today';
  if (days === 1) return '1d';
  if (days < 30) return `${days}d`;
  if (days < 365) return `${Math.round(days / 30)}mo`;
  return `${(days / 365).toFixed(1)}y`;
}

/** This app's read of his name, in one cell. Deliberately the SAME vocabulary
 *  as the 🚀 Growth board so the two can never read differently. */
export function zoneText(t: GntTicker): { text: string; tone: string; title: string } {
  if (t.covered === false) {
    return { text: 'not scanned', tone: 'gnt-warn',
             title: 'This name is not in the `full` universe, so no board, scan '
                  + 'or alert in this app can ever see it — however good his call is.' };
  }
  const z = t.zone;
  if (!z || z.missing) {
    return { text: 'no bands', tone: 'gnt-dim',
             title: 'No zone read for this name — blank, not empty.' };
  }
  if (!z.in_band) {
    return { text: 'out', tone: 'gnt-dim', title: 'Not inside a demand band today.' };
  }
  if (z.intact === true) {
    return { text: '🧲 intact', tone: 'gnt-good',
             title: 'In a demand band whose floor has never been pierced — the only '
                  + 'gate that measured (+8.6pp over 31,861 events).' };
  }
  if (z.intact === false) {
    return { text: 'in band, pierced', tone: 'gnt-warn',
             title: 'In the band, but the floor was pierced. That edge does not apply.' };
  }
  return { text: 'in band, floor ?', tone: 'gnt-dim',
           title: 'In a band, but the floor check did not answer — unknown, not pierced.' };
}

/** Who the tab can show. Mirrors backend/traders/registry.py — the labels are
 *  local, the numbers and the handles all come from the payload. */
export const TRADER_TABS: { key: string; label: string }[] = [
  { key: 'gnt', label: 'Tito Adhikary' },
  { key: 'martinluk', label: 'Martin Luk' },
  { key: 'algo888', label: 'algo888' },
];

export default function GntBoard({ trader: initial = 'gnt' }: { trader?: string } = {}) {
  const [trader, setTrader] = useState(initial);
  const [d, setD] = useState<GntPayload | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [freshOnly, setFreshOnly] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await fetch(`${API}/traders/${trader}`, { credentials: 'include' });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      setD(await r.json());
      setErr(null);
    } catch (e) {
      setErr(String((e as Error)?.message ?? e));
    } finally { setLoading(false); }
  }, [trader]);
  useEffect(() => { void load(); }, [load]);

  /* Rows and the shared read are computed BEFORE the early returns — hooks
   * cannot sit behind a conditional. 🧨 one bounce-room POST for his named
   * tickers feeds the chip and the opt-in ordering. */
  const all = useMemo(() => d?.tickers ?? [], [d]);
  const filtered = useMemo(() => (freshOnly ? all.filter((t) => t.fresh) : all), [all, freshOnly]);
  const rowSymbols = useMemo(() => filtered.map((t) => t.symbol).filter(Boolean), [filtered]);
  const room = useBounceRoom(rowSymbols);
  const [explosiveFirst, setExplosiveFirst] = useState(false);
  const rows = useExplosiveOrder(filtered, (t) => t.symbol, room.map, explosiveFirst);
  /* 🎯 The enterable cut (2026-09-15). A row he posted about that the server
   * has no read for STAYS — this board is a record of what someone said, and a
   * missing band read is not a rejection of the idea. */
  const { enterableOnly, kind, setEnterableOnly, ignoreReasons, toggleReason } = useEnterableFilter();
  const part = useEnterablePartition(rows, (t) => t.symbol, room.map, enterableOnly);

  if (loading) return <div className="gnt-note">loading his posts…</div>;
  if (err) return <div className="gnt-note gnt-err">⛔ {err}</div>;

  const u = d?.usic;

  return (
    <div className="gnt-wrap">
      <div className="gnt-head">
        <div>
          <b>📌 {d?.display ?? 'Tito Adhikary'}</b>{' '}
          <a className="gnt-handle" href={d?.profile_url} target="_blank" rel="noreferrer noopener">
            @{d?.handle ?? 'GnT_Trades'} ↗
          </a>
          {/* 2026-10-27: where his posts are read — the SERVED words, never typed here. */}
          {d?.source_text ? (
            <span className="gnt-dim" data-testid="gnt-source">{' · '}{d.source_text}</span>
          ) : null}
          {/* The championship line is SERVED (claim_text) when the API has it; the legacy
              line below is for an older API only. A claim-less account prints nothing. */}
          {d?.claim_text ? (
            <span className="gnt-usic" title={u?.note} data-testid="gnt-claim">
              {' · '}{d.claim_text}
            </span>
          ) : u && (
            <span className="gnt-usic" title={u.note}>
              {' · '}USIC {u.year} #{u.rank} · {u.return_pct}% ({u.division})
            </span>
          )}
        </div>
        <span className="gnt-switch" role="tablist" aria-label="Tracked traders">
          {TRADER_TABS.map((t) => (
            <button key={t.key} type="button" role="tab"
                    aria-selected={t.key === trader}
                    className={`gnt-tab${t.key === trader ? ' is-on' : ''}`}
                    onClick={() => setTrader(t.key)}>
              {t.label}
            </button>
          ))}
        </span>
        <label className="gnt-chk">
          <input type="checkbox" checked={freshOnly}
                 onChange={(e) => setFreshOnly(e.target.checked)} />
          last {d?.fresh_days ?? 14} days only ({d?.n_fresh ?? 0})
        </label>
        <ExplosiveFirstToggle checked={explosiveFirst} onChange={setExplosiveFirst} />
      </div>

      {/* The caveat rides on the board, not in a doc nobody opens. */}
      <div className="gnt-note">
        <b>Read the sentence, not the ticker.</b> {d?.disclaimer}
        {' '}His {d?.n_posts ?? 0} stored posts give {d?.n_tickers ?? 0} names;
        {' '}the newest is {ageText(d?.newest_age_days)} old.
        {/* 📌 2026-10-22: whether the tracker is TRACKING is the served verdict
            of the last refresh, printed verbatim — never a typed claim. */}
        {d?.refresh?.note ? (
          <span data-testid="gnt-refresh-note"
                className={d.refresh.ok === false ? 'gnt-err' : undefined}>
            {' '}{d.refresh.note}
          </span>
        ) : null}
      </div>

      {u?.note && <div className="gnt-note gnt-dim">⚠️ {u.note}</div>}
      {/* 2026-10-27: the SERVED Gajjala line (only on an account flagged for that scan) and
          the SERVED style sentence — printed verbatim, nothing typed around them. */}
      {d?.gajjala_text ? <div className="gnt-note" data-testid="gnt-gajjala">{d.gajjala_text}</div> : null}
      {d?.style ? <div className="gnt-note gnt-dim" data-testid="gnt-style">{d.style}</div> : null}

      {enterableOnly && kind !== 'n/a' ? (
        <HiddenCount hidden={part.hidden} unread={part.unread}
                     hiddenByReason={part.hiddenByReason} enabled kind={kind}
                     reasons={part.reasons} unhidden={part.unhidden}
                     onToggleReason={toggleReason} unhideCount={ignoreReasons.size}
                     onShowAll={() => setEnterableOnly(false)} />
      ) : null}
      {/* 🪜 No row on this list came back with a band read — say so once, the
          way the 🎯 n/a tabs do, instead of showing no chip anywhere and
          letting it read as a board where the read silently stopped. The
          sentence is SERVED (bounce_room.BAND_STRUCTURE_NO_READ). */}
      {room.payload?.band_structure_coverage?.note ? (
        <div className="cm-hidden-count" data-testid="band-structure-note">
          🪜 {room.payload.band_structure_coverage.note}
        </div>
      ) : null}

      <div className="gnt-scroll">
        <table className="gnt-table">
          <thead>
            <tr>
              <th>Symbol</th><th className="gnt-num">Age</th><th>What he said</th>
              <th>Reads as</th><th>Our demand read</th><th className="gnt-num">Growth</th>
            </tr>
          </thead>
          <tbody>
            {part.rows.map((t) => {
              const z = zoneText(t);
              const p = t.last_post || {};
              return (
                <tr key={t.symbol} className={t.fresh ? 'gnt-fresh' : ''}>
                  <td>
                    <TickerLink ticker={t.symbol} fromLabel="GnT" />
                    {/* Ajay 2026-09-11: "I am hoping this new list will be
                        considerd in all chart maps." One name he likes that is
                        ALSO a 100/100 grower is the row worth reading twice. */}
                    <GrowthChip symbol={t.symbol} />
                    <PromoOriginChip symbol={t.symbol} />
                    <ShortInterestChip symbol={t.symbol} />
                    <AnalystTargetChip symbol={t.symbol} compact />
                    <ExplosiveChip study={room.payload?.explosive_study}
                                   read={room.map.get(String(t.symbol).toUpperCase())?.explosive} />
                    <EnterableChip read={room.map.get(String(t.symbol).toUpperCase())?.enterable} />
                    {/* 🪜 Ajay 2026-09-16 "in all chartmaps tabs" — the row's own
                        served ceiling/floor read, off the same bounce-room row. */}
                    <BandStructureChip className="cm-badge"
                                       study={room.payload?.band_structure_study}
                                       read={room.map.get(String(t.symbol).toUpperCase())?.band_structure} />
                    {t.mentions > 1 && (
                      <div className="gnt-dim">×{t.mentions} posts</div>
                    )}
                  </td>
                  <td className={`gnt-num ${t.fresh ? 'gnt-good' : 'gnt-dim'}`}>
                    {ageText(t.age_days)}
                  </td>
                  <td className="gnt-said">
                    {p.url
                      ? <a href={p.url} target="_blank" rel="noreferrer noopener">{p.text}</a>
                      : p.text}
                  </td>
                  <td>
                    {(t.flags || []).length === 0
                      ? <span className="gnt-dim">—</span>
                      : (t.flags || []).map((f) => (
                          <span key={f} className={`gnt-chip ${FLAG_TONE[f] || 'gnt-dim'}`}
                                title={FLAG_TITLE[f] || f}>{f}</span>
                        ))}
                  </td>
                  <td className={z.tone} title={z.title}>{z.text}</td>
                  <td className="gnt-num">
                    {t.growth?.sales == null
                      ? <span className="gnt-dim">—</span>
                      : <span className="gnt-good">+{t.growth.sales.toFixed(0)}%</span>}
                    {t.growth?.refused && <div className="gnt-err">⛔ engine refuses</div>}
                  </td>
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr><td colSpan={6} className="gnt-dim">
                {freshOnly
                  ? `nothing in the last ${d?.fresh_days ?? 14} days — untick the box for his history.`
                  : 'no posts stored yet. The tracker runs twice a day.'}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
