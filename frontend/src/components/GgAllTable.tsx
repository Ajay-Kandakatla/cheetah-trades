/* 📋 All strategies — the ONE table of every card on GG's five setups (2026-11-13, spec §3.5).
 * Ajay 2026-11-13: "Hey can you build be a table like track record on Gajjals landing page.. Call all strategies. I want
 * this table to rank based how gajjals sees them.. He watches 18 stocks simultaneously I am unable to see that view with
 * car and tab lay out I will use this table format but I need tha track record like graph thoouhg"
 *
 * Everything on it is SERVED by backend chart_maps/gajjala/all_table.block: the title, the order line, the heads (in served
 * order), one row per served row in the SERVED rank order (the FE never sorts), each row's tier / category / plan / volume
 * / float words, the preset lite spark (GgEntryMiniTape with `data` — zero per-row fetches), the "GG's 18" divider words,
 * the more / fault / empty / honesty lines. The price cell prints a SERVED string only: the route's `live_price_text`, else
 * the pass's `price_text` — no formatter, no arithmetic (the live poll's `now.label` is the word "now" / "now · pre" /
 * "now · AH", never a price — board.now_label — so it never reaches the cell). This file types no head,
 * tier or tape word and imports nothing from GajjalaBoard (the `ptt__mini-cell` and list-table pins live there; the 🚫
 * chip is GgTraderChip's servedChip — the identical span to the board's GgBrokerChip, contracts 9300-9318).
 * Display order only — no gate, count or alert changes; UNMEASURED.
 *
 * 2026-11-16 — Ajay: "Can you sort the table of all strategies by nearest to A+ support and then nearest to the EMA.
 * please" + "Add those columns to the Table and a Add to watch button". The server serves TWO orders — `rank` (GG's) and
 * `near_rank` (nearest the trigger, then nearest the 9 EMA, 🚫 last) — and the sort words; the toggle only picks which
 * SERVED rank lays the rows out (remembered in this browser, `gg-all-sort`). "GG's 18" is GG's order's divider, so it
 * shows under GG's order only. The served "To 9 EMA" cell; ➕/➖ Watch (the ONE GgWatchButton, owner only) by the ticker.
 *
 * 2026-11-16 — Ajay (screenshot of this table): "Add a short interest colume fo this table when available". The served
 * `si` head (label "Short interest", hover = the served si_head_title) prints the row's served si_text (the house 🩳 chip
 * verbatim) with the served si_title on hover; no record → an EMPTY cell (never 0, never a dash). The stale hook is a
 * class only — the served text carries the word. The served si_fault_text prints under the fault line. DISPLAY ONLY.
 *
 * 2026-11-24 (ggclean spec §3.6) — Ajay: "Hide all of this nouce besides the scan button and log trade button no
 * explantions on the landing pages anymor". Context-driven: under a GgSubFoldContext key (the 🚩 board's 📋 sub) the
 * title row carries the sub's ⓘ toggle (gg-all-head) and the served order text sits in the sub's closed fold body
 * (gg-sub-body-table, MOUNTED, hidden). The title, the sort chips, the table and the more / fault / si-fault / empty /
 * honesty lines stay visible. No context (🧪 / 1-min / every standalone use) → today's DOM, unchanged.
 *
 * 📊 2026-12-02 — Ajay: "I need the top list by volume here" + "Highest volume traded from open is what I want to be on
 * top". The server serves a THIRD order (`vol_rank`, most shares since the 09:30 open, 🚫 last) and makes it the served
 * default; each served option names its row field (`rank_key`, read through the ALLOW-LIST below — an unknown key lays
 * out GG's order) and its order line (`text`). The Volume cell adds the served "… since 09:30" line. Still no FE sort
 * key of its own: the rows are laid out by a SERVED rank only.
 *
 * 📋 2026-12-03 — Ajay: "Where there are repeats here consolidate them" + "Show all tags and time stamps" + "Like it was in
 * Bull, then in EMA then in Horizintal Fade and then Tennis ball and such but just need one with time stamp.. Its burying
 * others". When the server serves a VALID `names` block (namesOf), ONE row per name: the row of its lead card in the
 * picked order (`name.lead[rank key]`, served), its Ticker cell = that card's own chips only, and under the Category the
 * served trail — each step's served separator + text (+ a non-lead card's own served tags), a carded step links to its
 * card, a step with no card now is dim. Anything invalid / absent → the per-card layout above, untouched. The FE still
 * sorts nothing of its own and types no word. Display only, UNMEASURED. */
import { Fragment, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { GgEntryMiniTape } from './GgEntryTape';
import { GgTraderChip, servedChip } from './GgTraderChip';
import { GgSfChip } from './GgSfChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { GgNewMark } from './GgEntryMarks';
import { ggHref, type GgTableBlock, type GgTableName, type GgTableRow, type GgTableTrailStep } from '../lib/gajjala';
import type { CardLiveAnswer } from '../lib/cardLive';
import { withSource } from '../lib/navSource';
import { GgWatchButton } from './GgWatchButton';
import { GgHardToBorrowChip } from './GgHardToBorrow';
import { GgBorrowChip } from './GgBorrow';
import { GgFoldBody, GgFoldToggle, useGgSubFold } from './GgFold';

export const GG_ALL_SORT_KEY = 'gg-all-sort';
function readSort(): string | null {
  try { return window.localStorage.getItem(GG_ALL_SORT_KEY); } catch { return null; }
}
function saveSort(k: string): void {
  try { window.localStorage.setItem(GG_ALL_SORT_KEY, k); } catch { /* private window: the pick lasts this visit */ }
}

/** 📊 The served rank fields an option may name — anything else lays out GG's order (`rank`, the served row order). */
const ALT_RANK_KEYS = ['near_rank', 'vol_rank'] as const;
type AltRankKey = typeof ALT_RANK_KEYS[number];
const altRankKey = (k: unknown): AltRankKey | null =>
  (ALT_RANK_KEYS as readonly unknown[]).includes(k) ? (k as AltRankKey) : null;

/** A served string, or null — null / "" / a non-string prints nothing. */
const str = (x: unknown): string | null => (typeof x === 'string' && x.trim() ? x : null);

/** The price cell's ONE served string: the route's live text, else the pass's text. The live poll's `now.label` is the
 * word "now" / "now · pre" / "now · AH" (backend board.now_label), never a price, so the answer is NOT read here. */
export function ggAllPriceText(row: GgTableRow, _answer?: CardLiveAnswer | null): string | null {
  return str(row.live_price_text) ?? str(row.price_text);
}

/** The id stem every per-row test id carries — a name on two setups is two rows. */
const rid = (r: GgTableRow) => `${r.symbol}-${r.setup}`;

/** 📋 2026-12-03 — a served row's lookup key (symbol upper-cased, as the server groups names) + its setup. */
const rowKey = (sym: string, setup: string) => `${sym.toUpperCase()}|${setup}`;

/** 📋 The served names list when it is VALID, else null (→ the per-card layout): an array; every name a non-empty string
 *  symbol, a number rank and a string `lead.rank` naming a served row; each name once; the name set == the row set. */
export function namesOf(block: GgTableBlock | null | undefined, rows: GgTableRow[]): GgTableName[] | null {
  const list = block && block.names && typeof block.names === 'object' ? block.names.rows : null;
  if (!Array.isArray(list)) return null;
  const served = new Set(rows.map((r) => rowKey(r.symbol, r.setup)));
  const seen = new Set<string>();
  for (const n of list) {
    if (!n || typeof n !== 'object' || typeof n.symbol !== 'string' || !n.symbol || typeof n.rank !== 'number') return null;
    if (!n.lead || typeof n.lead !== 'object' || typeof n.lead.rank !== 'string') return null;
    if (!served.has(rowKey(n.symbol, n.lead.rank))) return null;
    seen.add(n.symbol.toUpperCase());
  }
  const syms = new Set(rows.map((r) => r.symbol.toUpperCase()));
  if (seen.size !== list.length || seen.size !== syms.size) return null;
  for (const s of syms) if (!seen.has(s)) return null;
  return list;
}

/** 📋 What a names-mode row hands the cells: the served name, its served steps (well-formed only), the rank field. */
type NameCtx = { name: GgTableName; steps: GgTableTrailStep[]; rk: 'rank' | AltRankKey };

const stepsOf = (n: GgTableName): GgTableTrailStep[] => (Array.isArray(n.trail) ? n.trail : [])
  .filter((s) => s && typeof s === 'object' && typeof s.setup === 'string' && typeof s.text === 'string');

/** One served trail step: a router link to its card when carded, else a dim span; a NON-lead step carries its own tags. */
function TrailStep({ sym, step, isLead }: { sym: string; step: GgTableTrailStep; isLead: boolean }) {
  const off = step.carded === false;
  const href = off ? null : ggHref(step.card_href);
  const cls = `gg-all-step${isLead ? ' is-lead' : ''}${off ? ' is-off' : ''}`;
  const tid = `gg-all-step-${sym}-${step.setup}`;
  const title = str(step.title) ?? undefined;
  const tags = !isLead && str(step.tags_text)
    ? <span className="gg-all-step-tags" data-testid={`gg-all-step-tags-${sym}-${step.setup}`}>{step.tags_text}</span>
    : null;
  return href
    ? <Link to={href} className={cls} title={title} data-testid={tid}>{step.text}{tags}</Link>
    : <span className={cls} title={title} data-testid={tid}>{step.text}{tags}</span>;
}

/** 📋 The served trail under the lead's Category words — rendered ONLY when it has a step (no empty line). */
function Trail({ ctx, lead }: { ctx: NameCtx; lead: GgTableRow }) {
  if (!ctx.steps.length) return null;
  const day = str(ctx.name.trail_prefix);
  return (
    <div className="gg-all-trail" data-testid={`gg-all-trail-${rid(lead)}`} title={str(ctx.name.trail_text) ?? undefined}>
      {day ? <span className="gg-all-trail-day">{day}</span> : null}
      {ctx.steps.map((s) => (
        <Fragment key={s.setup}>
          {str(s.sep) ? <span className="gg-all-trail-sep">{s.sep}</span> : null}
          <TrailStep sym={ctx.name.symbol} step={s} isLead={s.setup === lead.setup} />
        </Fragment>
      ))}
    </div>
  );
}

function SymCell({ row, search, back }: { row: GgTableRow; search: string; back: string }) {
  const href = ggHref(row.href);
  const tierLabel = str(row.tier_label);
  return (
    <td className="gg-all-sym">
      {href ? (
        <Link to={withSource(href, 'chart-maps', search)} state={{ from: back, label: 'Chart Maps' }}
              data-testid={`gg-all-link-${rid(row)}`}><strong>{row.symbol}</strong></Link>
      ) : <strong data-testid={`gg-all-sym-${rid(row)}`}>{row.symbol}</strong>}
      {row.entry_plan === true ? (
        <span className="gg-all-entry" data-testid={`gg-all-entry-${rid(row)}`} role="img"
              aria-label={tierLabel ?? undefined} title={tierLabel ?? undefined}>{'\u{1F7E2}'}</span>
      ) : null}
      {servedChip(row.broker_text, 'gg-broker', `gg-broker-all-${rid(row)}`)}
      <GgTraderChip text={row.trader_text} testid={`gg-trader-all-${rid(row)}`}
                    promoText={row.promo_text} promoTestid={`gg-promo-all-${rid(row)}`} />
      {/* 🎓 2026-12-13 (stockfessor §3.8): the served Stock Fessor tag; no served key → nothing (a label, never a sort key). */}
      <GgSfChip row={row} testid={`gg-sf-all-${rid(row)}`} />
      {/* 🔭 2026-12-27: the served analyst chip — research context only, no part of his setups; never a sort key. */}
      <AnalystTargetChip symbol={row.symbol} className="cm-badge" compact lead link />
      <GgNewMark mark={row.new_mark} sym={`all-${rid(row)}`} />
      <GgWatchButton symbol={row.symbol} />
    </td>
  );
}

function SparkCell({ row }: { row: GgTableRow }) {
  const spark = row.spark && typeof row.spark === 'object' ? row.spark : null;
  if (!spark) return <td className="ptt__mini-cell" />;
  const mini = <GgEntryMiniTape id={str(spark.id) ?? rid(row)} data={spark} width={100} />;
  const href = ggHref(row.card_href);
  return (
    <td className="ptt__mini-cell">
      {href ? <Link to={href} data-testid={`gg-all-card-${rid(row)}`}>{mini}</Link> : mini}
    </td>
  );
}

/** One cell per served head key (the 🏁 `default:` rule — an unknown key is an empty cell). */
function cellOf(key: string, row: GgTableRow, answer: CardLiveAnswer | null | undefined, search: string, back: string,
                alt: AltRankKey | null = null, nm: NameCtx | null = null): ReactNode {
  const small = (x: unknown, tid?: string) => (str(x) ? <small data-testid={tid}>{x as string}</small> : null);
  switch (key) {
    case 'rank':
      return (
        <td key={key} className="gg-all-rank">
          {nm ? (typeof nm.name[nm.rk] === 'number' ? nm.name[nm.rk] : null)
            : alt ? (typeof row[alt] === 'number' ? row[alt] : null) : (typeof row.rank === 'number' ? row.rank : null)}
        </td>
      );
    case 'symbol':
      return <SymCell key={key} row={row} search={search} back={back} />;
    case 'spark':
      return <SparkCell key={key} row={row} />;
    case 'category':
      return (
        <td key={key} className="gg-all-cat gg-tr-cell">
          {nm ? <span className="gg-all-lead" data-testid={`gg-all-lead-${rid(row)}`}>{str(row.category_text)}</span>
            : str(row.category_text)}
          {small(row.tier_label, `gg-all-tier-${rid(row)}`)}
          {small(row.vol_dried, `gg-all-dried-${rid(row)}`)}
          {nm ? <Trail ctx={nm} lead={row} /> : null}
        </td>
      );
    case 'price':
      return (
        <td key={key} className="gg-tr-cell" data-testid={`gg-all-price-${rid(row)}`}>
          <span data-testid={`gg-all-px-${rid(row)}`}>{ggAllPriceText(row, answer)}</span>
          {small(row.change_text)}
        </td>
      );
    case 'plan':
      return <td key={key} className="gg-all-plan">{str(row.plan_text)}</td>;
    case 'dist':
      return <td key={key}>{str(row.dist_text)}</td>;
    case 'ema9':
      return (
        <td key={key} className="gg-tr-cell" title={str(row.ema9_title) ?? undefined} data-testid={`gg-all-ema9-${rid(row)}`}>
          {str(row.ema9_gap_text)}{small(row.ema9_text)}
        </td>
      );
    case 'volume':
      return (
        <td key={key} className="gg-tr-cell">
          {str(row.volume_text)}{small(row.rth_volume_text, `gg-all-rthvol-${rid(row)}`)}
          {small(nm ? (str(nm.name.rvol_text) ?? row.rvol_text) : row.rvol_text)}
        </td>
      );
    case 'float':
      return <td key={key}>{str(row.float_text)}</td>;
    case 'si':
      return (
        <td key={key} className={`gg-all-si${row.si_stale === true ? ' gg-all-si-stale' : ''}`}
            title={str(row.si_title) ?? undefined} data-testid={`gg-all-si-${rid(row)}`}>
          {str(row.si_text)}
          {/* 🔒 2026-11-22: the served Hard to borrow tag (short form) inside the 🩳 cell — the cell exists only on an si head. */}
          <GgHardToBorrowChip symbol={row.symbol} testid={`gg-all-htb-${rid(row)}`} form="short" />
          <GgBorrowChip symbol={row.symbol} testid={`gg-all-brw-${rid(row)}`} form="short" />
        </td>
      );
    default:
      return <td key={key} />;
  }
}

function rowClass(row: GgTableRow, inWatch: unknown = row.in_watch): string {
  const cls = [`gg-all-tier-${row.tier}`];
  if (str(row.broker_text)) cls.push('gg-all-broker');
  if (inWatch === true) cls.push('gg-all-watch');
  return cls.join(' ');
}

export function GgAllTable({ block, emptyNote, answer, search, back }: {
  block: GgTableBlock | null | undefined; emptyNote?: string | null; answer?: CardLiveAnswer | null;
  search: string; back: string;
}) {
  const [picked, setPicked] = useState<string | null>(readSort);   // before any early return (rules of hooks)
  const fold = useGgSubFold();                                      // before any early return (rules of hooks)
  /* An older API / a faulted build: no block → the served empty_note only. */
  if (!block || typeof block !== 'object') {
    return str(emptyNote) ? <div className="cm-note" data-testid="gg-empty">{emptyNote}</div> : null;
  }
  const heads = (Array.isArray(block.heads) ? block.heads : [])
    .filter((h) => h && typeof h.key === 'string' && h.key && typeof h.label === 'string');
  const rows = (Array.isArray(block.rows) ? block.rows : [])
    .filter((r) => r && typeof r === 'object' && typeof r.symbol === 'string' && r.symbol && typeof r.setup === 'string');
  const tapeHead = str(block.tape_head);
  /* The served sort options; a stored pick the server no longer serves → the served default. */
  const opts = (Array.isArray(block.sorts?.options) ? block.sorts!.options! : [])
    .filter((o) => o && typeof o.key === 'string' && typeof o.label === 'string');
  const def = str(block.sorts?.default) ?? 'gg';
  const sortKey = picked && opts.some((o) => o.key === picked) ? picked : def;
  const opt = opts.find((o) => o.key === sortKey);
  /* The picked option's served rank field (allow-listed); an older API's 'near' option names none → near_rank. */
  const wanted = altRankKey(opt?.rank_key) ?? (sortKey === 'near' && opt?.rank_key == null ? 'near_rank' : null);
  /* 📋 2026-12-03: a VALID served names block → one row per name (its lead card under the picked order), else per card. */
  const names = namesOf(block, rows);
  const nb = names ? block.names! : null;
  const byKey = new Map(rows.map((r) => [rowKey(r.symbol, r.setup), r] as const));
  const leadAt = (n: GgTableName, k: 'rank' | AltRankKey) => {
    const setup = n.lead[k];
    return typeof setup === 'string' ? byKey.get(rowKey(n.symbol, setup)) ?? null : null;
  };
  const alt = !wanted ? null
    : names ? (names.every((n) => typeof n[wanted] === 'number' && leadAt(n, wanted)) ? wanted : null)
    : (rows.every((r) => typeof r[wanted] === 'number') ? wanted : null);
  const shown = alt ? [...rows].sort((a, b) => (a[alt] as number) - (b[alt] as number)) : rows;
  const rk: 'rank' | AltRankKey = alt ?? 'rank';
  const shownNames = names && alt ? [...names].sort((a, b) => (a[alt] as number) - (b[alt] as number)) : names;
  /* One entry per drawn row: per card (today) or per name (its lead row + the served name). */
  const items: { row: GgTableRow; nm: NameCtx | null; watch: unknown }[] = shownNames
    ? shownNames.map((n) => ({ row: leadAt(n, rk)!, nm: { name: n, steps: stepsOf(n), rk }, watch: n.in_watch }))
    : shown.map((r) => ({ row: r, nm: null, watch: r.in_watch }));
  const orderText = alt
    ? (str(opt?.text) ?? (alt === 'near_rank' ? str(block.sorts?.near_text) : str(block.sorts?.vol_text)))
    : (str(opt?.rank_key === 'rank' ? opt?.text : null) ?? str(block.order_text));
  const pick = (k: string) => { setPicked(k); saveSort(k); };
  const watchText = nb ? str(nb.watch_text) : str(block.watch?.text);
  /* The divider goes after the LAST served in_watch row (name), only when a later one exists — GG's order only. */
  let lastWatch = -1;
  items.forEach((it, i) => { if (it.watch === true) lastWatch = i; });
  const divideAt = !alt && lastWatch >= 0 && lastWatch < items.length - 1 ? lastWatch : -1;
  const countEl = nb && str(nb.count_text)
    ? <span className="gg-muted gg-all-count" data-testid="gg-all-count">{nb.count_text}</span> : null;
  const titleEl = str(block.title) ? <h3 className="gg-all-title" data-testid="gg-all-title">{block.title}</h3> : null;
  const trailTitle = nb ? str(nb.trail_title) : null;
  const moreText = nb ? str(nb.more_text) : str(block.more_text);
  return (
    <section className="gg-all" data-testid="gg-all">
      {fold.on ? (
        <div className="gg-all-head" data-testid="gg-all-head">
          {titleEl}
          {countEl}
          <GgFoldToggle testid="gg-sub-toggle" controls="gg-sub-body-table" />
        </div>
      ) : <>{titleEl}{countEl}</>}
      {opts.length > 1 && (names ? names.length : rows.length) > 1 ? (
        <div className="gg-all-sorts" role="group" aria-label="Sort" data-testid="gg-all-sorts">
          {opts.map((o) => (
            <button key={o.key} type="button" className={`cm-tv gg-all-sort${o.key === sortKey ? ' is-on' : ''}`}
                    aria-pressed={o.key === sortKey} data-testid={`gg-all-sort-${o.key}`} onClick={() => pick(o.key)}>
              {o.label}
            </button>
          ))}
        </div>
      ) : null}
      <GgFoldBody id="gg-sub-body-table" testid="gg-sub-body-table">
        {orderText ? <div className="gg-muted gg-all-order" data-testid="gg-all-order">{orderText}</div> : null}
        {fold.on && trailTitle ? <div className="gg-muted gg-all-trail-hint" data-testid="gg-all-trail-hint">{trailTitle}</div> : null}
      </GgFoldBody>
      {rows.length && heads.length ? (
        <div className="gg-tr-scroll">
          <table className="gg-tr-table gg-all-table" data-testid="gg-all-table">
            <thead>
              <tr>{heads.map((h) => (
                <th key={h.key} title={(h.key === 'si' ? str(block.si_head_title)
                  : h.key === 'category' ? trailTitle : null) ?? undefined}>
                  {h.key === 'spark' && tapeHead ? tapeHead : h.label}
                </th>
              ))}</tr>
            </thead>
            <tbody>
              {items.map(({ row: r, nm, watch }, i) => (
                <Fragment key={rid(r)}>
                  <tr data-testid={`gg-all-row-${rid(r)}`} className={rowClass(r, watch)}>
                    {heads.map((h) => cellOf(h.key, r, answer, search, back, alt, nm))}
                  </tr>
                  {i === divideAt ? (
                    <tr className="gg-all-divider" data-testid="gg-all-divider">
                      <td colSpan={heads.length}>{watchText}</td>
                    </tr>
                  ) : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {moreText ? <div className="gg-muted" data-testid="gg-all-more">{moreText}</div> : null}
      {str(block.names_fault_text) ? (
        <div className="cm-note cm-note-err" data-testid="gg-all-names-fault">{block.names_fault_text}</div>
      ) : null}
      {str(block.fault_text) ? <div className="cm-note cm-note-err" data-testid="gg-all-fault">{block.fault_text}</div> : null}
      {str(block.si_fault_text) ? <div className="cm-note cm-note-err" data-testid="gg-all-si-fault">{block.si_fault_text}</div> : null}
      {!rows.length && str(block.empty_text) ? <div className="cm-note" data-testid="gg-all-empty">{block.empty_text}</div> : null}
      {str(block.honesty) ? <div className="gg-muted" data-testid="gg-all-honesty">{block.honesty}</div> : null}
    </section>
  );
}

export default GgAllTable;
