/* 🏆 Big winners — Stage 2 & Dual Momentum (2026-12-18, spec big winners rev 1 §3.8, WP-4 fe-page).
 *
 * Ajay 2026-12-18: "I wanna see all the winners like from S2 and Dual momentum and study their charts. Especially all
 * the one that have been more than double or triple... Can you give mea track record page with all winners from
 * beginning of this year please to Look at chart patterns really."
 *
 * One page, one read (GET /sepa/big-winners, built offline each night — the request computes nothing). The served title,
 * as-of line and count line (WITH its same-dates comparison, [C3]) are printed verbatim; the hindsight line, the notes
 * and the by-month table live inside the ⓘ fold only. One tile component (BwTile): the multiple with "now" right beside
 * it [C11], the carried label when the name was already listed on the prior year's last session [C4], a stale chip when
 * the rebuild could not load its bars [C12c], and the house TV-style chart through TvcHost with a LOCKED preset (daily,
 * 50 / 150 / 200 + volume, the marks, first view ~3 months before the listing) — for the owner only, and never for a name
 * that ended before the chart's live window [C9]. The page imports no chart library.
 *
 * Display only: a hindsight record, not a signal. Nothing here rings, gates, scores, sorts a board or seats a name. */
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ExpandButton } from '../components/ExpandButton';
import { InfoButton } from '../components/InfoButton';
import { TvcHost, useTvcAllowed } from '../components/TvcMount';
import { useCurrentUser } from '../hooks/useUser';
import { useBigWinners } from '../hooks/useBigWinners';
import { TvcScopeContext } from '../lib/tvcStore';
import { TVC_PRESET_DAILY_INDS, type TvcPreset } from '../lib/tvcPreset';
import {
  BW_LINK_LABEL, BW_PAGE_STEP, BW_WORDS, bwBlock, bwChartable, bwFilter, bwMarks, bwMd, bwPct, bwSort, bwX,
  type BwBase, type BwBlock, type BwChip, type BwListKey, type BwPayload, type BwRow, type BwSortKey,
} from '../lib/bigWinners';
import '../styles/bigWinners.css';

const DASH = '—';
const LEVEL_KEYS = ['x2', 'x3', 'x5'] as const;
type LevelKey = typeof LEVEL_KEYS[number];
const isLevel = (k: string): k is LevelKey => (LEVEL_KEYS as ReadonlyArray<string>).includes(k);

const money = (v: number | null): string => (typeof v === 'number' && Number.isFinite(v) ? `$${v.toFixed(2)}` : DASH);
const count = (v: number | null | undefined): string => (typeof v === 'number' && Number.isFinite(v) ? String(v) : DASH);

function chipCount(base: BwBase | undefined, chip: BwChip): number | null {
  if (!base) return null;
  if (chip.min === null) return base.members;
  return isLevel(chip.key) ? base[chip.key] : null;
}

function levelOf(b: BwBlock, k: LevelKey): { date: string | null; sessions: number | null } {
  if (k === 'x2') return { date: b.x2_date, sessions: b.x2_sessions };
  if (k === 'x3') return { date: b.x3_date, sessions: b.x3_sessions };
  return { date: b.x5_date, sessions: b.x5_sessions };
}

function SymLink({ symbol, text }: { symbol: string; text: string }): JSX.Element {
  return <Link to={`/sepa/${symbol}`} className="bw-link" data-testid={`bw-open-${symbol}`}>{text}</Link>;
}

function BwChart({ row, preset, data }: { row: BwRow; preset: TvcPreset; data: BwPayload }): JSX.Element {
  const allowed = useTvcAllowed();
  const L = data.labels;
  const open = (L.open_symbol || row.symbol).replace('{symbol}', row.symbol);
  if (!allowed) {
    return (
      <p className="bw-chart-words" data-testid={`bw-chart-owner-${row.symbol}`}>
        <span>{L.chart_owner_only}</span> <SymLink symbol={row.symbol} text={open} />
      </p>
    );
  }
  if (!bwChartable(row, data.chart_live_from)) {
    return (
      <p className="bw-chart-words" data-testid={`bw-chart-ended-${row.symbol}`}>
        <span>{L.chart_ended}</span> <SymLink symbol={row.symbol} text={open} />
      </p>
    );
  }
  return <TvcHost symbol={row.symbol} preset={preset} />;
}

function BlockLine({ b, which, data, testid }: { b: BwBlock; which: 's2' | 'dm'; data: BwPayload; testid: string }): JSX.Element {
  const L = data.labels;
  return (
    <p className="bw-slot" data-testid={testid}>
      <span className="bw-slot__list">{L[which]}</span>
      {' · '}
      <span className="bw-slot__first">{b.carried ? L.carried : L.first}</span>
      {' '}
      <span className="bw-slot__date">{bwMd(b.first_date)}</span>
      {' @ '}
      <span className="bw-slot__px">{money(b.first_close)}</span>
    </p>
  );
}

export function BwTile({ row, list, data, gated }: { row: BwRow; list: BwListKey; data: BwPayload; gated: boolean }): JSX.Element {
  const L = data.labels;
  const ml = data.mark_labels;
  const own: 's2' | 'dm' = list === 'any' ? row.first_list : list;
  const b = bwBlock(row, list);
  const other: 's2' | 'dm' = own === 's2' ? 'dm' : 's2';
  const ob = row[other];
  const [chartOpen, setChartOpen] = useState(!gated);
  const preset = useMemo<TvcPreset>(() => ({
    tf: '1D', inds: TVC_PRESET_DAILY_INDS, marks: bwMarks(row, list, ml), viewFrom: b?.chart_from ?? null, poll: false,
  }), [row, list, ml, b]);
  const levels = data.chips.filter((c) => c.min !== null && isLevel(c.key));
  return (
    <article className="bw-tile" data-testid={`bw-tile-${row.symbol}`}>
      <header className="bw-tile__head">
        <SymLink symbol={row.symbol} text={row.symbol} />
        <span className="bw-tile__mult" data-testid={`bw-mult-${row.symbol}`}>{bwX(b?.multiple ?? null)}</span>
        <span className="bw-tile__now" data-testid={`bw-now-${row.symbol}`}>{`${L.now ?? ''} ${bwPct(b?.pct_last ?? null)}`}</span>
        <span className="bw-tile__chips">
          {(['s2', 'dm'] as const).map((k) => row[k] ? (
            <span key={k} className={`bw-chip bw-chip--${k}${row[k]!.still_on ? ' bw-chip--on' : ''}`}
                  title={row[k]!.still_on ? L.still_on : undefined} data-testid={`bw-chip-${k}-${row.symbol}`}>
              {ml[k]}{row[k]!.still_on ? ' •' : ''}
            </span>
          ) : null)}
          {row.is_etf ? <span className="bw-chip bw-chip--etf">{L.etf}</span> : null}
          {row.stale ? <span className="bw-chip bw-chip--stale" data-testid={`bw-stale-${row.symbol}`}>{L.stale}</span> : null}
        </span>
        <ExpandButton symbol={row.symbol} tf={preset.tf} from="Big Winners" />
      </header>
      {b ? <BlockLine b={b} which={own} data={data} testid={`bw-first-${row.symbol}`} /> : null}
      {b ? (
        <p className="bw-slot" data-testid={`bw-peak-${row.symbol}`}>
          <span>{L.peak}</span>{' '}{money(b.peak_close)}{' '}{bwMd(b.peak_date)}
          {b.sessions_to_peak !== null ? ` (${b.sessions_to_peak} ${L.sessions ?? ''})` : ''}
        </p>
      ) : null}
      {b && levels.length ? (
        <p className="bw-slot" data-testid={`bw-levels-${row.symbol}`}>
          {levels.map((c, i) => {
            const lv = levelOf(b, c.key as LevelKey);
            return (
              <span key={c.key} className="bw-level">
                {i ? ' · ' : ''}{`${c.min}× `}
                {lv.sessions !== null ? `${lv.sessions} ${L.sessions ?? ''} (${bwMd(lv.date)})` : DASH}
              </span>
            );
          })}
        </p>
      ) : null}
      {ob ? <BlockLine b={ob} which={other} data={data} testid={`bw-other-${row.symbol}`} /> : null}
      {row.state_text ? <p className="bw-state" data-testid={`bw-state-${row.symbol}`}>{row.state_text}</p> : null}
      {b ? (
        <details className="bw-months">
          <summary>{`${L.on_list ?? ''}: ${count(b.sessions_on)}`}{b.still_on ? ` · ${L.still_on ?? ''}` : ''}</summary>
          <ul>
            {b.months_on.map(([m, n]) => <li key={m}>{`${m} ${n}`}</li>)}
          </ul>
        </details>
      ) : null}
      <div className="bw-tile__chart">
        {chartOpen
          ? <BwChart row={row} preset={preset} data={data} />
          : (
            <button type="button" className="bw-btn" data-testid={`bw-chart-btn-${row.symbol}`}
                    onClick={() => setChartOpen(true)}>{L.chart}</button>
          )}
      </div>
    </article>
  );
}

function ByMonth({ base, data }: { base: BwBase | undefined; data: BwPayload }): JSX.Element | null {
  if (!base || !base.by_month.length) return null;
  const L = data.labels;
  return (
    <table className="bw-months-table" data-testid="bw-by-month">
      <thead>
        <tr><th>{L.tbl_month}</th><th>{L.tbl_members}</th><th>{L.tbl_x2}</th><th>{L.tbl_x3}</th><th>{L.tbl_cmp}</th></tr>
      </thead>
      <tbody>
        {base.by_month.map((m) => (
          <tr key={m.month}>
            <td>{m.month}</td>
            <td>{count(m.members)}</td>
            <td>{count(m.x2)}{m.x2_pct !== null ? ` (${m.x2_pct}%)` : ''}</td>
            <td>{count(m.x3)}</td>
            <td>{m.cmp_x2_pct !== null ? `${m.cmp_x2_pct}%` : DASH}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Record({ data, chip, setChip, list, setList, sort, setSort, setYear, loading }: {
  data: BwPayload; chip: string; setChip: (k: string) => void; list: BwListKey; setList: (k: BwListKey) => void;
  sort: BwSortKey; setSort: (k: BwSortKey) => void; setYear: (y: number) => void; loading: boolean;
}): JSX.Element {
  const base = data.base[list];
  const sel = data.chips.find((c) => c.key === chip) ?? null;
  const min = sel ? sel.min : null;
  const all = chip === 'all';
  const rows = useMemo(() => bwSort(bwFilter(data.rows, list, min), list, sort), [data.rows, list, min, sort]);
  const [shown, setShown] = useState(BW_PAGE_STEP);
  useEffect(() => { setShown(BW_PAGE_STEP); }, [chip, list, sort, data]);
  const drawn = all ? rows.slice(0, shown) : rows;
  const more = all ? Math.min(BW_PAGE_STEP, rows.length - drawn.length) : 0;
  const L = data.labels;
  return (
    <>
      <div className="bw-head">
        <h1 className="display bw-title">
          <span data-testid="bw-title">{data.title}</span>
          <InfoButton inline title={data.title}>
            <div className="bw-fold" data-testid="bw-fold">
              {data.hindsight_line ? <p>{data.hindsight_line}</p> : null}
              {data.notes.map((n, i) => <p key={i}>{n}</p>)}
              <ByMonth base={base} data={data} />
            </div>
          </InfoButton>
        </h1>
        <p className="bw-asof" data-testid="bw-asof">{data.asof_line}</p>
      </div>

      <div className="bw-controls">
        <div className="bw-seg" role="group">
          {data.chips.map((c) => {
            const n = chipCount(base, c);
            return (
              <button key={c.key} type="button" aria-pressed={chip === c.key} data-testid={`bw-chip-btn-${c.key}`}
                      className={`bw-btn${chip === c.key ? ' bw-btn--on' : ''}`} onClick={() => setChip(c.key)}>
                {c.label}{n !== null ? ` ${n}` : ''}
              </button>
            );
          })}
        </div>
        <div className="bw-seg" role="group">
          {data.lists.map((l) => (
            <button key={l.key} type="button" aria-pressed={list === l.key} data-testid={`bw-list-btn-${l.key}`}
                    className={`bw-btn${list === l.key ? ' bw-btn--on' : ''}`} onClick={() => setList(l.key)}>
              {l.label}
            </button>
          ))}
        </div>
        {data.sorts.length ? (
          <select className="bw-select" data-testid="bw-sort" value={sort}
                  onChange={(e) => setSort(e.target.value as BwSortKey)}>
            {data.sorts.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
        ) : null}
        {data.years.length > 1 ? (
          <select className="bw-select" data-testid="bw-year" value={data.year ?? ''}
                  onChange={(e) => setYear(Number(e.target.value))}>
            {data.years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        ) : null}
      </div>

      {base?.line ? <p className="bw-base" role="status" data-testid="bw-base-line">{base.line}</p> : null}
      {loading ? <p className="bw-dim" aria-live="polite">{BW_WORDS.loading}</p> : null}

      <div className="bw-grid" data-testid="bw-grid">
        {drawn.map((r) => <BwTile key={`${r.symbol}|${list}|${all ? 'a' : 'w'}`} row={r} list={list} data={data} gated={all} />)}
      </div>
      {more > 0 ? (
        <button type="button" className="bw-btn bw-more" data-testid="bw-more"
                onClick={() => setShown((s) => s + BW_PAGE_STEP)}>
          {(L.show_more ?? '').replace('{n}', String(more))}
        </button>
      ) : null}
    </>
  );
}

export function BigWinnersPage(): JSX.Element {
  const [chip, setChip] = useState('x2');
  const [list, setList] = useState<BwListKey>('any');
  const [sort, setSort] = useState<BwSortKey>('multiple');
  const [year, setYear] = useState<number | undefined>(undefined);
  const bw = useBigWinners(chip === 'all', year);
  const { user: me, loading: meLoading } = useCurrentUser();
  const scope = useMemo(() => ({ on: true, watch: false, owner: !meLoading && !!me?.is_primary_admin }),
    [meLoading, me?.is_primary_admin]);

  let body: JSX.Element;
  if (bw.data) {
    body = (
      <Record data={bw.data} chip={chip} setChip={setChip} list={list} setList={setList} sort={sort} setSort={setSort}
              setYear={setYear} loading={bw.phase === 'loading'} />
    );
  } else if (bw.phase === 'none') {
    body = <p className="bw-dim" data-testid="bw-none">{bw.text}</p>;
  } else if (bw.phase === 'error') {
    body = (
      <p className="bw-dim" data-testid="bw-error">
        <span>{bw.text || BW_WORDS.failed}</span>{' '}
        <button type="button" className="bw-btn" onClick={bw.reload}>{BW_WORDS.retry}</button>
      </p>
    );
  } else {
    body = <p className="bw-dim" data-testid="bw-loading">{BW_WORDS.loading}</p>;
  }

  return (
    <TvcScopeContext.Provider value={scope}>
      <div className="bw-page">
        {bw.data ? null : <h1 className="display bw-title">{BW_LINK_LABEL}</h1>}
        {body}
      </div>
    </TvcScopeContext.Provider>
  );
}

export default BigWinnersPage;
