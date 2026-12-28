/* FilingsTab — 📑 Filings on Chart Maps (2026-12-16, spec `filings` §3.6, WP-C).
 *
 * Ajay 2026-12-16: "Can you please track all the filings by this channels notification ... add them to a new tab and
 * track their progress from today in that tab keep track of the price create a table" · "please have themes for them
 * if they are in hot sectors please that we have have the hot sectors like interface please with all the attributes we
 * have in hot sectors like sales and eps and quality score and explosive growth".
 *
 * 🔴 Outside Gajjala's playbook. A FACT TABLE of what StockTwits @FilingTracker posted and where price went after each
 * post — nothing here is measured, nothing here ranks a post. Display only: no alert, no lane, no order.
 *
 * Built from the 🔥 Hottest table parts, none of them edited: HsFundCell / colTitle / tone / pct / HS_COLS /
 * THEME_LABELS (HottestSectors), the multi-key header sort (lib/hottestSort), the sideways-scroll cue
 * (useHScrollCue), GrowthChip (🚀 Explosive Growth), TickerLink, InfoButton, HottestQualityInfo, compactUsd.
 *
 * ONE GET (backend filing_tracker/board.py `served`) per page. While the served `poll.refreshing` is true it is asked
 * again after the served `retry_after_sec`, at most FT_FAST_POLLS_MAX in a row; otherwise every served `refresh_sec`
 * while mounted, visible and on the latest page. `◀ Older days` asks `?end=<window.older_end>`; `Latest ▶` asks
 * without it. One row per served row (one per symbol of a post); days newest first; a header sort reorders rows
 * INSIDE each day. Price cells with no number are EMPTY with a title that says why — never 0, never a dash. */
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { MouseEvent, ReactNode } from 'react';
import { API } from '../lib/apiBase';
import { compactUsd } from '../lib/boardMetrics';
import { sortMark } from '../lib/hottestSort';
import {
  FT_FAST_POLLS_MAX, FT_HOT_LABEL, FT_KINDS, FT_NOW_KIND, FT_NO_FILTERS, filingsUrl, fin, ftAgeText, ftCount,
  ftDayGroups, ftFilter, ftFilterOn, ftGapReason, ftHiLoReason, ftKind, ftNextSort, ftNowReason, ftOfPost,
  ftPayload, ftPct, ftPctReason, ftPostCount, ftPostReason, ftPrice, ftSafeLink, str,
} from '../lib/filings';
import type { FtFilters, FtKind, FtPayload, FtRow, FtSortKey, FtSortState } from '../lib/filings';
import { useHScrollCue } from '../hooks/useHScrollCue';
import { GrowthChip } from './GrowthChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { HS_COLS, HS_FUND_KEYS, HsFundCell, THEME_LABELS, colTitle, pct, tone } from './HottestSectors';
import type { HsFundKey, HsFundRow } from './HottestSectors';
import { HottestQualityInfo, showQualityInfo } from './HottestQualityInfo';
import type { HsQualityInfo } from './HottestQualityInfo';
import { InfoButton } from './InfoButton';
import { TickerLink } from './TickerLink';
import '../styles/filings.css';

type Timer = ReturnType<typeof setTimeout>;
type Load = { phase: 'loading' } | { phase: 'failed' } | { phase: 'loaded'; p: FtPayload; failedAgain: boolean };

type Col = { key: string; label: string; num: boolean; sort: FtSortKey | null; title?: string };

const FUND_COLS: Col[] = HS_FUND_KEYS.map((k) => {
  const c = HS_COLS.find((h) => h.key === k);
  // Sales trend has no browser-side rank (the tier order lives in rotation/hottest.py) — a plain head.
  const sort = k === 'sales_tier' ? null : k as FtSortKey;
  return { key: k, label: c?.label ?? k, num: !!c?.num, sort, title: c?.title };
});

/** Every column, in print order (spec §3.6). */
export function ftColumns(sessions: number | null): Col[] {
  return [
    { key: 'time', label: 'Time ET', num: false, sort: 'time' },
    { key: 'symbol', label: 'Symbol', num: false, sort: 'symbol' },
    { key: 'what', label: 'What', num: false, sort: null },
    { key: 'who', label: 'Who', num: false, sort: null },
    { key: 'shares', label: 'Shares', num: true, sort: 'shares' },
    { key: 'value_usd', label: '$', num: true, sort: 'value_usd' },
    { key: 'insider_price', label: "Insider's price", num: true, sort: 'insider_price',
      title: 'the price the post says; the line under it is its gap to our price at post — printed, not judged' },
    { key: 'post', label: 'Price at post', num: true, sort: 'post',
      title: 'close of our last 1-minute bar before the post (04:00–20:00 ET); the line under it is how old that bar was' },
    { key: 'now', label: 'Now', num: true, sort: 'now' },
    { key: 'pct', label: '% since post', num: true, sort: 'pct',
      title: `for a row whose tracking ended, the % at the end of its ${sessions === null ? '' : `${sessions} `}sessions` },
    { key: 'hilo', label: 'High / Low since', num: true, sort: 'hilo', title: 'sorts on the high vs price at post' },
    { key: 'link', label: 'Link', num: false, sort: null },
    { key: 'theme', label: 'Theme / sector', num: false, sort: 'heat',
      title: "sorts on the group's 5-day leg" },
    ...FUND_COLS,
    { key: 'market_cap', label: 'Mkt cap', num: true, sort: 'market_cap' },
    { key: 'float', label: 'Float', num: true, sort: 'float' },
  ];
}

const KIND_CHIP: Record<FtKind, string> = {
  insider_buy: 'Buys', cluster_buy: 'Cluster buys', insider_sell: 'Sells', other: 'Other',
};
const KIND_WORD: Record<FtKind, string> = {
  insider_buy: 'Bought', cluster_buy: 'Cluster buy', insider_sell: 'Sold', other: 'Other',
};

/** An empty price cell: no text at all, a title that says why. */
const blank = (key: string, tid: string, why: string, num = true) => (
  <td key={key} className={num ? 'hs-num ft-blank' : 'ft-blank'} data-testid={tid} title={why} />
);

function ThemeCell({ r, tid }: { r: FtRow; tid: string }) {
  const theme = str(r.theme) ? r.theme : null;
  const themeHot = r.theme_hot === true;
  const label = theme ? (THEME_LABELS[theme] ?? theme) : null;
  const group = str(r.industry) ? r.industry : (str(r.sector) ? r.sector : null);
  const heat = r.heat && typeof r.heat === 'object' ? r.heat : null;
  const hotTitle = heat ? [heat.text, str(heat.as_of) ? `as of ${heat.as_of}` : null].filter(str).join(' ') : '';
  return (
    <td key="theme" className="ft-theme" data-testid={tid}>
      <div className="ft-theme-line">
        {label ? (
          <span className={`cm-badge cm-badge-theme${themeHot ? ' ft-hot' : ''}`} data-testid={`${tid}-theme`}
                title={str(r.theme_heat?.text) ? r.theme_heat!.text! : undefined}>
            {themeHot ? '\u{1F525} ' : ''}{label}
          </span>
        ) : null}
        {group ? <span className="ft-group">{group}</span> : null}
        {r.hot === true ? (
          <span className="cm-badge ft-hot" data-testid={`${tid}-hot`} title={hotTitle || undefined}>{FT_HOT_LABEL}</span>
        ) : null}
      </div>
      {heat ? (
        <div className="ft-sub ft-legs" data-testid={`${tid}-legs`}
             title={`${heat.group ?? ''}: the group's own legs vs ${heat.bench ?? 'the benchmark'}`}>
          today <span className={tone(heat.rel_1d)}>{pct(heat.rel_1d)}</span>
          {' · '}5d <span className={tone(heat.rel_5d)}>{pct(heat.rel_5d)}</span>
          {' · '}21d <span className={tone(heat.rel_21d)}>{pct(heat.rel_21d)}</span>
        </div>
      ) : null}
    </td>
  );
}

function FilingsRow({ r, cols, info }: { r: FtRow; cols: Col[]; info: HsQualityInfo | null }) {
  const kind = ftKind(r.kind);
  const sym = str(r.symbol) ? r.symbol : null;
  const px = sym && r.px && typeof r.px === 'object' ? r.px : null;
  const fund = r.fund && typeof r.fund === 'object' ? r.fund : null;
  const ended = px?.tracking === 'ended';
  const id = r.row_id;
  return (
    <tr data-testid={`ft-row-${id}`} data-kind={kind} className={ended ? 'ft-ended' : undefined}>
      {cols.map((c, i) => {
        const tid = `ft-cell-${c.key}-${id}`;
        if ((HS_FUND_KEYS as readonly string[]).includes(c.key)) {
          return fund && sym
            ? <HsFundCell key={c.key} k={c.key as HsFundKey} r={fund as unknown as HsFundRow} symbol={sym}
                          info={info} testId={tid} />
            : <td key={c.key} data-testid={tid} />;
        }
        let body: ReactNode = null;
        let title: string | undefined;
        const cls: string[] = [c.num ? 'hs-num' : '', i === 0 ? 'ft-time' : '', i === 1 ? 'hs-sym' : ''];
        switch (c.key) {
          case 'time':
            body = str(r.time_et) ? r.time_et : null;
            title = str(r.posted_at) ? r.posted_at : undefined;
            break;
          case 'symbol':
            body = sym ? (
              <>
                <span className="ft-sym">
                  <TickerLink ticker={sym} fromLabel="📑 Filings" showWatchlist={false} />
                  <GrowthChip symbol={sym} />
                </span>
                <AnalystTargetChip symbol={sym} className="at-chip--cell" compact link />
              </>
            ) : null;
            break;
          case 'what': {
            const of = ftOfPost(r);
            const word = kind === 'other' ? KIND_WORD.other : (str(r.what) ? r.what : KIND_WORD[kind]);
            const chip = kind === 'insider_sell' ? 'ft-what ft-sell' : kind === 'other' ? 'ft-what ft-other' : 'ft-what';
            body = (
              <>
                <span className={chip} data-testid={`ft-what-${id}`}
                      title={kind === 'other' ? (str(r.body) ? r.body : undefined)
                        : (str(r.filed_text) ? r.filed_text : undefined)}>{word}</span>
                {of ? <span className="ft-sub" data-testid={`ft-of-${id}`}>{of}</span> : null}
              </>
            );
            break;
          }
          case 'who': {
            const text = kind === 'other' ? r.body : r.who;
            body = str(text) ? <span className={`ft-clip${kind === 'other' ? ' ft-muted' : ''}`}>{text}</span> : null;
            title = str(text) ? text : undefined;
            break;
          }
          case 'shares':
            body = fin(r.shares) ? ftCount(r.shares) : null;
            break;
          case 'value_usd':
            body = fin(r.value_usd) ? compactUsd(r.value_usd) : null;
            break;
          case 'insider_price': {
            if (!fin(r.insider_price)) return blank(c.key, tid, ftGapReason(r));
            const gap = fin(r.insider_gap_pct) ? r.insider_gap_pct : null;
            body = (
              <>
                <div>{ftPrice(r.insider_price)}</div>
                {gap !== null ? (
                  <div className="ft-sub ft-neutral" data-testid={`ft-gap-${id}`}>{ftPct(gap)} vs price at post</div>
                ) : <div className="ft-sub" data-testid={`ft-gap-${id}`} title={ftGapReason(r)} />}
              </>
            );
            break;
          }
          case 'post': {
            if (!px || !fin(px.post)) return blank(c.key, tid, ftPostReason(r));
            const age = ftAgeText(px.post_age_sec);
            const parts = [str(px.post_at_text) ? `our 1-minute bar ending ${px.post_at_text}` : null,
              fin(px.st_stamp) ? `StockTwits' stamp ${ftPrice(px.st_stamp)} (cross-check only)` : null,
              fin(px.post_first) && px.post_first !== px.post
                ? `first read ${ftPrice(px.post_first)} — our bars were re-based or corrected since` : null];
            title = parts.filter(str).join(' · ') || undefined;
            body = (
              <>
                <div>{ftPrice(px.post)}</div>
                {age ? <div className="ft-sub" data-testid={`ft-age-${id}`}>{age}</div> : null}
              </>
            );
            break;
          }
          case 'now': {
            if (!px || !fin(px.now)) return blank(c.key, tid, ftNowReason(r));
            const kindWord = str(px.now_kind) ? (FT_NOW_KIND[px.now_kind] ?? '') : '';
            const line = [str(px.now_at_text) ? px.now_at_text : null, kindWord || null].filter(str).join(' · ');
            body = (
              <>
                <div>{ftPrice(px.now)}</div>
                {line ? <div className="ft-sub" data-testid={`ft-now-at-${id}`}>{line}</div> : null}
              </>
            );
            title = str(px.through_text) ? px.through_text : undefined;
            break;
          }
          case 'pct':
            if (!px || !fin(px.pct)) return blank(c.key, tid, ftPctReason(r));
            body = ftPct(px.pct);
            cls.push(tone(px.pct));
            title = ended && str(px.through_text) ? px.through_text : undefined;
            break;
          case 'hilo': {
            if (!px || !fin(px.hi) || !fin(px.lo)) return blank(c.key, tid, ftHiLoReason(r));
            const sub = [fin(px.hi_pct) ? ftPct(px.hi_pct) : null, fin(px.lo_pct) ? ftPct(px.lo_pct) : null];
            body = (
              <>
                <div>{ftPrice(px.hi)} / {ftPrice(px.lo)}</div>
                {sub.some((s) => s !== null) ? <div className="ft-sub">{sub.map((s) => s ?? '').join(' / ')}</div> : null}
              </>
            );
            title = [str(px.hi_on) ? `high on ${px.hi_on}` : null, str(px.lo_on) ? `low on ${px.lo_on}` : null,
              str(px.through_text) ? px.through_text : null].filter(str).join(' · ') || undefined;
            break;
          }
          case 'link':
            body = ftSafeLink(r.link) ? (
              <a href={r.link} target="_blank" rel="noopener noreferrer nofollow" data-testid={`ft-link-${id}`}>
                {str(r.link_host) ? r.link_host : 'link'}
              </a>
            ) : null;
            break;
          case 'theme':
            return <ThemeCell key="theme" r={r} tid={tid} />;
          case 'market_cap':
            body = fin(r.market_cap) ? compactUsd(r.market_cap) : null;
            break;
          case 'float': {
            const f = r.float && typeof r.float === 'object' ? r.float : null;
            if (f && fin(f.shares)) {
              const stale = f.stale === true;
              body = <span className={stale ? 'ft-muted' : undefined}>{ftCount(f.shares)}</span>;
              if (stale && str(f.as_of)) {
                body = <>{body}<div className="ft-sub">as of {f.as_of}</div></>;
              }
              title = str(f.as_of) ? `float read ${f.as_of}` : undefined;
            }
            break;
          }
          default:
            break;
        }
        const className = cls.filter(Boolean).join(' ');
        return <td key={c.key} data-testid={tid} className={className || undefined} title={title}>{body}</td>;
      })}
    </tr>
  );
}

function FilingsTable({ p, filters, sort, onSort }: {
  p: FtPayload; filters: FtFilters; sort: FtSortState | null;
  onSort: (key: FtSortKey, additive: boolean) => void;
}) {
  const sessions = fin(p.window?.sessions) ? p.window!.sessions! : null;
  const cols = useMemo(() => ftColumns(sessions), [sessions]);
  const rows = useMemo(() => ftFilter(p.rows, filters), [p.rows, filters]);
  const groups = useMemo(() => ftDayGroups(rows, p.days, sort), [rows, p.days, sort]);
  const info = (p.quality_info && typeof p.quality_info === 'object' ? p.quality_info : null) as HsQualityInfo | null;
  const showInfo = showQualityInfo({ quality_info: info });
  const scrollRef = useRef<HTMLDivElement>(null);
  const cue = useHScrollCue(scrollRef, cols.slice(1).map((c) => c.label), [cols.length, rows.length]);
  const scrollRight = () => {
    const el = scrollRef.current;
    if (el && typeof el.scrollBy === 'function') el.scrollBy({ left: el.clientWidth * 0.8, behavior: 'smooth' });
  };
  const thenBy = sort?.thenBy ?? [];
  return (
    <>
      {cue.right ? (
        <button type="button" className="hs-morecols" data-testid="ft-more-cols"
                title={`Off to the right: ${cue.offRight.join(', ')}`} onClick={scrollRight}>
          {cue.offRight.length} more column{cue.offRight.length === 1 ? '' : 's'} →
        </button>
      ) : null}
      <div className={`hs-scrollwrap${cue.right ? ' is-more-right' : ''}${cue.left ? ' is-more-left' : ''}`}
           data-testid="ft-table-wrap">
        <div className="hs-scroll ft-scroll" ref={scrollRef} onScroll={cue.onScroll}>
          <table className="hs-table ft-table" data-testid="ft-table">
            <thead>
              <tr>
                {cols.map((c, i) => {
                  const on = !!sort && !!c.sort && (sort.sort === c.sort || thenBy.some((t) => t.key === c.sort));
                  const cls = [i === 0 ? 'ft-time' : '', i === 1 ? 'hs-sym' : '', c.num ? 'hs-num' : '',
                    on ? 'is-sorted' : ''].filter(Boolean).join(' ');
                  const mark = sort && c.sort ? sortMark(c.sort, sort.sort, sort.dir, thenBy) : '';
                  const head: ReactNode = c.sort ? (
                    <button type="button" className="hs-sort" data-testid={`ft-sort-${c.key}`}
                            title={colTitle({ key: c.key, title: c.title }, null)}
                            onClick={(e: MouseEvent) => onSort(c.sort as FtSortKey, e.shiftKey || e.metaKey || e.ctrlKey)}>
                      {c.label}{mark}
                    </button>
                  ) : c.label;
                  const primary = !!sort && sort.sort === c.sort;
                  return (
                    <th key={c.key} scope="col" className={cls || undefined} data-testid={`ft-col-${c.key}`}
                        title={c.sort ? undefined : c.title}
                        aria-sort={primary ? (sort!.dir === 'asc' ? 'ascending' : 'descending') : undefined}>
                      {c.key === 'eq_score' && showInfo ? (
                        <span className="hs-thwrap">
                          {head}
                          <InfoButton inline sheet align="right" title="Quality score">
                            <HottestQualityInfo info={info as HsQualityInfo} />
                          </InfoButton>
                        </span>
                      ) : head}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {groups.map((g) => (
                <Fragment key={g.day}>
                  <tr className="ft-day" data-testid={`ft-day-${g.day}`}>
                    <td colSpan={cols.length}>
                      <span className="ft-day-in">
                        <strong>{g.label}</strong>
                        {g.text ? <span className="ft-day-text" data-testid={`ft-day-text-${g.day}`}>{g.text}</span> : null}
                      </span>
                    </td>
                  </tr>
                  {g.rows.map((r) => <FilingsRow key={r.row_id} r={r} cols={cols} info={info} />)}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

/** The ⓘ fold: the served note, then the lines of spec §3.6 filled from served counts. */
function InfoLines({ p }: { p: FtPayload }) {
  const cov = p.coverage ?? {};
  const names = fin(cov.names) ? cov.names : 0;
  const bench = p.rows.map((r) => r.heat?.bench).find(str) ?? 'the benchmark';
  const sessions = fin(p.window?.sessions) ? p.window!.sessions : null;
  const lines = [
    str(p.note) ? p.note : null,
    'Price at post = the close of our last 1-minute bar before the post (04:00–20:00 ET); how old that bar was is '
      + "printed under it. On 2026-12-16 it sat a median 0.43% and up to 3.5% from StockTwits' own stamp (2.7% on "
      + 'OSTX with a bar 5 seconds old) — a small % since post on a cheap name can be the spread, not a move.',
    '% since post needs a trade after the post — blank until there is one. Overnight prints (20:00–04:00 ET) are '
      + 'left out.',
    `A row is tracked for ${sessions ?? '—'} sessions. After that it is a record: the last tracked price and its `
      + 'date, no live price.',
    'Sales, EPS, Quality and Sales trend are the \u{1F525} Hottest columns — blank when the research cache has not '
      + `read the name (${fin(cov.fund) ? cov.fund : 0} of ${names} names filled).`,
    `Theme on file for ${fin(cov.theme) ? cov.theme : 0} of ${names} names — themes are the curated \u{1F525} Hottest `
      + 'rosters. The rest show their industry or sector.',
    `${FT_HOT_LABEL} is the \u{1F525} Hottest 5-session read, itself unmeasured. Today / 5d / 21d under it are the `
      + `GROUP's legs vs ${bench}, not this name's.`,
    "The insider's price is what the post says. Its gap to the price at post is printed, not judged.",
  ].filter(str);
  return (
    <div className="ft-info" data-testid="ft-info">
      {lines.map((l, i) => <p key={i} data-testid="ft-info-line">{l}</p>)}
    </div>
  );
}

export default function FilingsTab() {
  const [load, setLoad] = useState<Load>({ phase: 'loading' });
  const [filters, setFilters] = useState<FtFilters>(FT_NO_FILTERS);
  const [sort, setSort] = useState<FtSortState | null>(null);
  const [busy, setBusy] = useState(false);
  const life = useRef(0);
  const gen = useRef(0);
  const timer = useRef<Timer | null>(null);
  const fast = useRef(0);
  const endRef = useRef<string | null>(null);
  const lastRef = useRef<FtPayload | null>(null);

  const clearTimer = () => {
    if (timer.current !== null) { clearTimeout(timer.current); timer.current = null; }
  };

  // `get` is declared before `schedule` uses it through the ref (both stable for the mount).
  const getRef = useRef<(end: string | null, reset: boolean) => void>(() => {});

  const schedule = useCallback((p: FtPayload | null) => {
    clearTimer();
    if (!p) return;
    const poll = p.poll ?? null;
    const retry = poll?.retry_after_sec;
    if (poll?.refreshing === true && fin(retry) && retry > 0 && fast.current < FT_FAST_POLLS_MAX) {
      fast.current += 1;
      timer.current = setTimeout(() => getRef.current(endRef.current, false), retry * 1000);
      return;
    }
    if (poll?.refreshing !== true) fast.current = 0;
    const every = poll?.refresh_sec;
    if (p.window?.latest === true && fin(every) && every > 0) {
      const tick = () => {
        if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
          timer.current = setTimeout(tick, every * 1000);
          return;
        }
        getRef.current(endRef.current, false);
      };
      timer.current = setTimeout(tick, every * 1000);
    }
  }, []);

  const get = useCallback((end: string | null, reset: boolean) => {
    clearTimer();
    if (reset) fast.current = 0;
    endRef.current = end;
    gen.current += 1;
    const me = gen.current;
    const mount = life.current;
    setBusy(true);
    void (async () => {
      let p: FtPayload | null = null;
      try {
        const r = await fetch(filingsUrl(API, end), { credentials: 'include', cache: 'no-store' });
        p = r.ok ? ftPayload(await r.json()) : null;
      } catch {
        p = null;
      }
      if (mount !== life.current || me !== gen.current) return;
      setBusy(false);
      if (p) {
        lastRef.current = p;
        setLoad({ phase: 'loaded', p, failedAgain: false });
        schedule(p);
      } else if (lastRef.current) {
        setLoad({ phase: 'loaded', p: lastRef.current, failedAgain: true });
        schedule(lastRef.current);
      } else {
        setLoad({ phase: 'failed' });
      }
    })();
  }, [schedule]);
  getRef.current = get;

  useEffect(() => {
    life.current += 1;
    get(null, true);
    return () => {
      life.current += 1;
      clearTimer();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onSort = useCallback((key: FtSortKey, additive: boolean) => {
    setSort((s) => ftNextSort(s, key, additive));
  }, []);
  const toggleKind = (k: FtKind) => setFilters((f) => ({
    ...f, kinds: f.kinds.includes(k) ? f.kinds.filter((x) => x !== k) : [...f.kinds, k],
  }));

  const refresh = (
    <button type="button" className="ft-btn" data-testid="ft-refresh" disabled={busy}
            title="Read the table again now" onClick={() => get(endRef.current, true)}>🔄</button>
  );

  if (load.phase === 'loading') {
    return <div className="ft-tab" data-testid="ft-tab" data-state="loading"><p className="ft-muted">Loading the filings table…</p></div>;
  }
  if (load.phase === 'failed') {
    return (
      <div className="ft-tab" data-testid="ft-tab" data-state="failed">
        <p className="ft-error" data-testid="ft-failed">Could not read the filings table. {refresh}</p>
      </div>
    );
  }
  const p = load.p;
  const posts = p.counts?.posts ?? {};
  const names = p.counts?.names ?? {};
  const win = p.window ?? {};
  const poll = p.poll ?? {};
  const shownRows = ftFilter(p.rows, filters);
  const total = fin(posts.total) ? posts.total : ftPostCount(p.rows);
  const shown = ftPostCount(shownRows);
  const smallLabel = str(p.small_cap?.label) ? p.small_cap!.label! : 'Small cap';
  const chip = (on: boolean, tid: string, label: string, onClick: () => void) => (
    <button type="button" key={tid} aria-pressed={on} data-testid={tid}
            className={`ft-chip${on ? ' is-on' : ''}`} onClick={onClick}>{label}</button>
  );
  const n = (v: unknown) => (fin(v) ? v : 0);
  return (
    <div className="ft-tab" data-testid="ft-tab" data-state="loaded">
      <div className="ft-chips" role="group" aria-label="Filter the posts" data-testid="ft-chips">
        {FT_KINDS.map((k) => chip(filters.kinds.includes(k), `ft-chip-${k}`, `${KIND_CHIP[k]} ${n(posts[k])}`,
                                  () => toggleKind(k)))}
        {chip(filters.hot, 'ft-chip-hot', `\u{1F525} Hot sector or theme · ${n(names.hot_any)} names`,
              () => setFilters((f) => ({ ...f, hot: !f.hot })))}
        {chip(filters.small, 'ft-chip-small', `${smallLabel} · ${n(names.small_cap)} names`,
              () => setFilters((f) => ({ ...f, small: !f.small })))}
        <span className="ft-paging">
          {str(win.older_end) ? (
            <button type="button" className="ft-btn" data-testid="ft-older"
                    onClick={() => { setSort(null); get(win.older_end as string, true); }}>◀ Older days</button>
          ) : null}
          {win.latest !== true ? (
            <button type="button" className="ft-btn" data-testid="ft-latest"
                    onClick={() => { setSort(null); get(null, true); }}>Latest ▶</button>
          ) : null}
          {refresh}
        </span>
      </div>
      {ftFilterOn(filters) ? (
        <p className="ft-filterline" data-testid="ft-filterline">
          Showing {shown} of {total} posts — {Math.max(0, total - shown)} hidden by the filters
          {filters.small ? ` · ${n(names.cap_unknown)} names have no market cap on file` : ''}
          {' '}
          <button type="button" className="ft-btn ft-clear" data-testid="ft-clear"
                  onClick={() => setFilters(FT_NO_FILTERS)}>Clear</button>
        </p>
      ) : null}
      <div className="ft-pollrow">
        <p className={`ft-poll${poll.stale === true ? ' ft-stale' : ''}`} data-testid="ft-poll"
           data-status={str(poll.status) ? poll.status : undefined}>
          {str(poll.text) ? poll.text : null}
          {load.failedAgain ? <span className="ft-muted"> · the last read of this table failed; showing the one before.</span> : null}
        </p>
        <InfoButton inline align="right" title="About this table">
          <InfoLines p={p} />
        </InfoButton>
      </div>
      {(Array.isArray(poll.gap_texts) ? poll.gap_texts : []).filter(str).map((g, i) => (
        <p key={i} className="ft-hole" data-testid="ft-hole-line">{g}</p>
      ))}
      {p.rows.length === 0 ? (
        <p className="ft-empty" data-testid="ft-empty">No @FilingTracker posts in these sessions yet.</p>
      ) : shownRows.length === 0 ? (
        <p className="ft-empty" data-testid="ft-empty-filtered">No row left under these filters.</p>
      ) : (
        <FilingsTable p={p} filters={filters} sort={sort} onSort={onSort} />
      )}
    </div>
  );
}

export { FilingsTab };
