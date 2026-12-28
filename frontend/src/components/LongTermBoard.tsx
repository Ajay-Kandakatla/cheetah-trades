/* LongTermBoard — 📅 Long Term tab on Chart Maps (2026-11-12, long-term spec §3.10 / §3.13, WP-FE).
 *
 * Ajay 2026-11-12: "Save this entire list for me. In a New tab - Long Term - Remember this analays criteria I am asking
 * you to for this tab and keep updating it from all the other tabs info.. Weekly and if something gets dropped let me
 * know when to like is Sales drop or Stage 2 to Stage 3 or stage 4 changes." and "Yeah I wanna find out the ones that
 * are actually great in fundamentals and growth and sales and no debt but not growing in price action yet.."
 *
 * ONE read-only GET on mount (GET /chart-maps/long-term, backend long_term_list/api.py) — no polling: the list is
 * re-read once a week by the server. States: `owner_only` → the served reason only (the server sends nothing else);
 * `error` → the served reason; `seed_only` / `ready` → header (title, note, his words, next-run line, per-source as-of
 * lines) → digest → 🧭 zones (the 🔔 block from the served `zones.alert` when present — names in one of Pankaj's zones
 * now, the served reason / stale / push lines and the session's reach log with each row's served push line; otherwise
 * the closed-bar at-zone strip, never both) → 🌱 started moving → ⚠️ changed → the categories (label,
 * criteria, caveat, also line, saved rows, the neutral moved line — never ⚠️ — and the unsaved weekly top strip with ✨
 * on a name new to it) → forward (an inline chart only once the served record is past "too early") → history → rules
 * and caveats. A request that fails prints FETCH_FAILED (the ONE FE sentence).
 *
 * Order — his saved list keeps its saved order (rows in seed order, as served). The ONE display sort (📋
 * 2026-11-13) is a tap on the Today header: worst today first, tap again = the saved order back. The
 * four house chips (🚀 GrowthChip, 🩳 ShortInterestChip, 🧨 ExplosiveChip, 🎯 EnterableChip) sit on every SAVED row from
 * ONE useBounceRoom call over the saved symbols on screen (the LukBoard pattern); weekly strip rows carry no house chips
 * (the strip is unsaved, spec C6), and an owner-only / error answer asks the room for nothing.
 *
 * The FE composes NO word about a stock: every visible string is a served field; the only FE-typed glyphs are structural
 * (🌱 / ⚠️ section marks, ✨ on a served `new`, the verdict marks, "·" separators, the table headers). The ONE number
 * the FE computes is 📋 Today (2026-11-13): the served now print vs the served previous close (lib/longTerm ltTodayPct),
 * display only — the rows keep their saved order unless he taps the Today header (worst first; tap again = saved).
 * 📋 2026-11-13: the saved rows render as one table per section instead of cards. UNMEASURED.
 *
 * 🎯 Enterable (zones) (2026-11-14, Ajay: "Make a enterable check box in longterm stocks with zone and filters please"):
 * the 🎯 zone checkbox is a stable filter over the saved rows — it never reorders them. A Zone column after Today reads
 * each row's served `zone` bands against the live print this table already polls (lib/ltZones; no new request), the
 * checkbox (default OFF, saved per viewer) hides the rows that are not inside / just above a zone, and the count line
 * always names the state. The filter runs BEFORE the Today sort; the room and live reads still ask for every saved
 * name. Not the house 🎯 chip's read. UNMEASURED. */
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { API } from '../lib/apiBase';
import {
  FETCH_FAILED, LT_CHART, LT_PATH, listOr, ltCategoryRows, ltForwardLines, ltMark, ltPctText, ltPctTone, ltSavedSymbols,
  ltSortRows, ltState, ltText, ltTodayPct, ltToken, textOr,
  ltSavedRows, type LtAny, type LtCategory, type LtPayload, type LtRow, type LtTop, type LtZoneAlert, type LtZoneRules,
} from '../lib/longTerm';
import {
  LT_ZONE_DEFAULT, loadLtZoneFilter, ltLevelKey, ltZoneCellText, ltZoneEffective, ltZonePartition, ltZonePrice, ltZoneRead,
  saveLtZoneFilter, type LtZoneFilter, type LtZoneRead,
} from '../lib/ltZones';
import { LtZoneFilterBar } from './LtZoneFilterBar';
import { TickerLink } from './TickerLink';
import { useBounceRoom } from '../hooks/useBounceRoom';
import { GrowthChip } from './GrowthChip';
import { ShortInterestChip } from './ShortInterestChip';
import { AnalystTargetChip } from './AnalystTargetChip';
import { ExplosiveChip } from './ExplosiveChip';
import { EnterableChip } from './EnterableChip';
import { useLtToday } from '../hooks/useLtToday';
import '../styles/longTerm.css';

type Load = { phase: 'loading' } | { phase: 'failed' } | { phase: 'loaded'; p: LtAny };

function Line({ text, testId, className = 'lt-line' }: { text: unknown; testId?: string; className?: string }) {
  const t = ltText(text);
  return t ? <p className={className} data-testid={testId}>{t}</p> : null;
}

/* 📋 2026-11-13 (Ajay: "Creat a table instead of cards so i can view them
 * quickly"): every saved row is ONE table row — same served fields and testids the card carried, one line per name. */
function RowLine({ row, houseChips, today, zone, words }: {
  row: LtRow; houseChips: ReactNode; today: number | null; zone: LtZoneRead | null; words: Record<string, string> | null;
}) {
  const chips = listOr(row.chips);
  const fields = listOr(row.fields);
  const events = listOr(row.events);
  const pk = row.pankaj;
  const tone = ltPctTone(today);
  return (
    <tr className="lt-tr" data-testid={`lt-row-${row.symbol}`} data-status={ltToken(row.status?.key)}>
      <td className="lt-td-sym">
        <TickerLink ticker={row.symbol} showWatchlist={false} />
        {ltText(row.name) ? <span className="lt-muted lt-sub">{row.name}</span> : null}
        {ltText(row.sector) ? <span className="lt-muted lt-sub">{row.sector}</span> : null}
      </td>
      <td className={`lt-td-num${tone}`} data-testid={`lt-today-${row.symbol}`}>{ltPctText(today)}</td>
      {words ? (
        <td className={`lt-td-zone lt-z-${ltToken(zone?.state)}`} data-testid={`lt-zcell-${row.symbol}`}
            data-state={zone?.state ?? undefined}
            data-enterable={zone && zone.enterable !== null ? String(zone.enterable) : undefined}>
          <span>{zone ? ltZoneCellText(zone, words) : ''}</span>
          {ltText(row.zone?.gabbar_text) ? (
            <span className="lt-sub lt-muted" data-testid={`lt-zcell-note-${row.symbol}`}>{row.zone?.gabbar_text}</span>
          ) : null}
        </td>
      ) : null}
      <td data-testid={`lt-stage-${row.symbol}`}>{textOr(row.stage?.text)}</td>
      <td data-testid={`lt-sales-${row.symbol}`}>{textOr(row.sales?.text)}</td>
      <td>
        {row.status ? (
          <span className={`lt-status lt-status-${ltToken(row.status.key)}`} data-testid={`lt-status-${row.symbol}`}>{textOr(row.status.text)}</span>
        ) : null}
        {events.map((e, i) => (
          <span key={`${e.kind}-${e.date}-${i}`} className="lt-line lt-sub" data-testid={`lt-event-${row.symbol}`}>
            {ltText(e.date) ? <span className="lt-muted">{e.date} · </span> : null}{textOr(e.text)}
          </span>
        ))}
      </td>
      <td className="lt-td-checks">
        {fields.length ? (
          <div className="lt-fields">
            {fields.map((f) => (
              <span key={`${f.category}-${f.key}`} className={`lt-field lt-v-${ltToken(f.verdict)} lt-k-${ltToken(f.kind)}`}
                    title={ltText(f.text) ?? undefined}
                    data-testid={`lt-field-${row.symbol}-${f.category}-${f.key}`}>
                {ltMark(f.verdict)} {textOr(f.label)}: {textOr(f.text)}
              </span>
            ))}
          </div>
        ) : null}
      </td>
      <td>
        {chips.length ? (
          <div className="lt-pills" data-testid={`lt-chips-${row.symbol}`}>
            {chips.map((c) => <span key={c.key} className="lt-pill" data-chip={ltToken(c.key)}>{textOr(c.label)}</span>)}
          </div>
        ) : null}
        {pk ? (
          <div className="lt-pankaj" data-testid={`lt-pankaj-${row.symbol}`}>
            <Line text={pk.tier_text} />
            <Line text={pk.zones_text} />
            <Line text={pk.zone_text} />
          </div>
        ) : null}
        <Line text={row.caveat_tag} className="lt-line lt-muted" />
      </td>
      <td><div className="lt-house-chips" data-testid={`lt-house-${row.symbol}`}>{houseChips}</div></td>
    </tr>
  );
}

function RowTable({ rows, render, worstFirst, onSort, pct, testId, zoneCol }: {
  rows: LtRow[]; render: (r: LtRow) => ReactNode; worstFirst: boolean; onSort: () => void;
  pct: (s: string) => number | null; testId?: string; zoneCol: boolean;
}) {
  const ordered = ltSortRows(rows, pct, worstFirst);
  return (
    <div className="lt-table-wrap" data-testid={testId}>
      <table className="lt-table">
        <thead>
          <tr>
            <th>{'Ticker'}</th>
            <th>
              <button type="button" className="lt-sort" onClick={onSort} aria-pressed={worstFirst}
                      data-testid="lt-sort-today">
                {worstFirst ? 'Today ▲ worst first' : 'Today'}
              </button>
            </th>
            {zoneCol ? <th>{'Zone'}</th> : null}
            <th>{'Stage'}</th>
            <th>{'Sales'}</th>
            <th>{'Status'}</th>
            <th>{'Checks'}</th>
            <th>{'Lists'}</th>
            <th>{'Reads'}</th>
          </tr>
        </thead>
        <tbody>{ordered.map(render)}</tbody>
      </table>
    </div>
  );
}

function StripItem({ t }: { t: LtTop }) {
  return (
    <span className="lt-strip-item" data-testid={`lt-top-${t.symbol}`}>
      {t.new === true ? <span data-testid={`lt-new-${t.symbol}`}>{'✨'}</span> : null}
      <TickerLink ticker={t.symbol} showWatchlist={false} />
      {ltText(t.name) ? <span className="lt-muted">{t.name}</span> : null}
      {ltText(t.sector) ? <span className="lt-muted">{t.sector}</span> : null}
      {ltText(t.rank_text) ? <span>{t.rank_text}</span> : null}
    </span>
  );
}

/* 🔔 zones.alert (pkzone spec §3.9): every node is a served string; a served null renders no node. */
function ZoneAlert({ a }: { a: LtZoneAlert }) {
  const now = listOr(a.now);
  const log = listOr(a.log);
  return (
    <div className="lt-alert" data-testid="lt-zone-alert" data-live={a.live === true ? 'true' : 'false'}>
      {ltText(a.title) ? <h3 className="lt-h">{a.title}</h3> : null}
      <Line text={a.as_of_text} testId="lt-zone-alert-asof" className="lt-line lt-muted" />
      {now.length ? (
        <ul className="lt-list">
          {now.map((z) => (
            <li key={`${z.symbol}-${z.zone}`} className="lt-line" data-testid={`lt-zone-now-${z.symbol}`}>
              <TickerLink ticker={z.symbol} showWatchlist={false} title={ltText(z.his_symbol) ?? undefined} />
              {' '}{textOr(z.text)}
            </li>
          ))}
        </ul>
      ) : <Line text={a.empty_text} testId="lt-zone-now-empty" />}
      <Line text={a.reason} testId="lt-zone-alert-reason" />
      <Line text={a.stale_text} testId="lt-zone-alert-stale" />
      <Line text={a.push_text} testId="lt-zone-alert-push" className="lt-line lt-muted" />
      {ltText(a.log_title) ? <h4 className="lt-h" data-testid="lt-zone-log-title">{a.log_title}</h4> : null}
      {log.length ? (
        <ul className="lt-list" data-testid="lt-zone-log">
          {log.map((r) => (
            <li key={`${r.symbol}-${r.zone}`} className="lt-line" data-testid={`lt-zone-log-${r.symbol}-${r.zone}`}>
              {textOr(r.at_text)}{' · '}
              <TickerLink ticker={r.symbol} showWatchlist={false} title={ltText(r.his_symbol) ?? undefined} />
              {' '}{textOr(r.text)}{' · '}<span className="lt-muted">{textOr(r.push_text)}</span>
            </li>
          ))}
        </ul>
      ) : <Line text={a.log_empty_text} testId="lt-zone-log-empty" />}
    </div>
  );
}

export default function LongTermBoard() {
  const [load, setLoad] = useState<Load>({ phase: 'loading' });

  /* ONE GET on mount; no polling (the server re-reads the list weekly). */
  useEffect(() => {
    let alive = true;
    fetch(`${API}${LT_PATH}`, { credentials: 'include', cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((j) => {
        if (!alive) return;
        setLoad(ltState(j) ? { phase: 'loaded', p: j as LtAny } : { phase: 'failed' });
      })
      .catch(() => { if (alive) setLoad({ phase: 'failed' }); });
    return () => { alive = false; };
  }, []);

  const state = load.phase === 'loaded' ? ltState(load.p) : null;
  const p: LtPayload | null = state === 'seed_only' || state === 'ready' ? (load as { p: LtPayload }).p : null;
  /* The house chips: ONE room POST over the saved symbols on screen. Owner-only / error / loading → [] (nothing asked). */
  const savedSymbols = useMemo(() => ltSavedSymbols(p), [p]);
  const room = useBounceRoom(savedSymbols);
  /* 📋 Today: the live read over the same saved symbols (hooks/useLtToday — the board GET stays one read). */
  const live = useLtToday(savedSymbols);
  const [worstFirst, setWorstFirst] = useState(false);
  /* 🎯 zones: the served zone_rules (absent on an older API → no bar, no Zone column, every row shows). */
  const zoneRules: LtZoneRules | null = p?.zone_rules && typeof p.zone_rules === 'object' ? p.zone_rules : null;
  const words = zoneRules && zoneRules.words && typeof zoneRules.words === 'object' ? zoneRules.words : null;
  const [zf, setZf] = useState<LtZoneFilter>(() => LT_ZONE_DEFAULT);
  useEffect(() => {
    if (!zoneRules) return;
    const levels = new Set((Array.isArray(zoneRules.levels) ? zoneRules.levels : []).map((l) => ltLevelKey({ source: l.source, level: l.key })));
    const reasons = new Set((Array.isArray(zoneRules.reasons) ? zoneRules.reasons : []).map((r) => r.code));
    setZf(loadLtZoneFilter(levels, reasons));
  }, [zoneRules]);
  const changeZf = (f: LtZoneFilter) => { setZf(f); saveLtZoneFilter(f); };
  const eff = ltZoneEffective(zf);
  const reads = useMemo(() => {
    const m = new Map<string, LtZoneRead>();
    if (!zoneRules) return m;
    for (const r of ltSavedRows(p)) {
      const s = r.symbol.toUpperCase();
      m.set(s, ltZoneRead(r.zone, ltZonePrice(live?.quotes?.[s], live, r.zone), zoneRules, eff));
    }
    return m;
  }, [p, live, zoneRules, eff]);
  const part = useMemo(() => (zoneRules ? ltZonePartition(ltSavedRows(p), reads, zf, zoneRules) : null), [p, reads, zf, zoneRules]);

  const house = (sym: string) => {
    const r = room.map.get(sym.toUpperCase());
    return (
      <>
        <GrowthChip symbol={sym} />
        {' '}<ShortInterestChip symbol={sym} />
        <AnalystTargetChip symbol={sym} compact lead />
        {' '}<ExplosiveChip read={r?.explosive} study={room.payload?.explosive_study} />
        {' '}<EnterableChip read={r?.enterable} />
      </>
    );
  };
  const pct = (sym: string) => ltTodayPct(live?.quotes?.[sym.toUpperCase()], live?.as_of);
  const line = (row: LtRow) => (
    <RowLine key={row.symbol} row={row} houseChips={house(row.symbol)} today={pct(row.symbol)}
             zone={reads.get(row.symbol.toUpperCase()) ?? null} words={words} />
  );
  /* The 🎯 filter runs FIRST (a stable partition over the saved rows), then RowTable's Today sort over what is shown. */
  const table = (rows: LtRow[], key: string) => {
    const shown = part ? rows.filter((r) => part.shown.has(r.symbol.toUpperCase())) : rows;
    if (rows.length && !shown.length) {
      return <p className="lt-line lt-muted" data-testid={`lt-zf-empty-${key}`}>{textOr(words?.section_empty)}</p>;
    }
    return (
      <RowTable rows={shown} render={line} worstFirst={worstFirst} onSort={() => setWorstFirst((w) => !w)} pct={pct}
                testId={`lt-table-${key}`} zoneCol={!!words} />
    );
  };

  if (load.phase === 'loading') {
    return <div className="lt-board" data-state="loading" aria-busy="true"><span className="lt-muted">{'…'}</span></div>;
  }
  if (load.phase === 'failed' || !state) {
    return <div className="lt-board" data-state="failed"><p className="lt-line" data-testid="lt-reason">{FETCH_FAILED}</p></div>;
  }
  if (state === 'owner_only' || state === 'error' || !p) {
    /* owner_only / error: the served reason and nothing else (the server sends nothing else for owner_only). */
    const reason = ltText((load as { p: LtAny }).p.reason);
    return (
      <div className="lt-board" data-state={state}>
        {reason ? <p className="lt-line" data-testid="lt-reason">{reason}</p> : null}
      </div>
    );
  }

  const asOf = p.as_of;
  const digest = p.digest;
  const zones = p.zones;
  const atZone = listOr(zones?.at_zone);
  /* 🔔 present → it replaces the closed-bar strip (heading + at_zone list); absent → the strip renders as before. */
  const alert = zones?.alert && typeof zones.alert === 'object' ? zones.alert : null;
  const started = listOr(p.started_moving);
  const changed = listOr(p.changed);
  const categories = listOr(p.categories);
  const fwd = p.forward;
  const lines = ltForwardLines(fwd);
  const history = listOr(p.history);
  const rules = listOr(p.rules);
  const caveats = listOr(p.caveats);

  return (
    <div className="lt-board" data-state={state}>
      <header className="lt-section" data-testid="lt-header" data-section="header">
        {ltText(p.title) ? <h2 className="lt-title" data-testid="lt-title">{p.title}</h2> : null}
        <Line text={p.note} testId="lt-note" />
        {listOr(p.his_words).length ? (
          <ul className="lt-list" data-testid="lt-his-words">
            {listOr(p.his_words).map((w, i) => <li key={i} className="lt-line">{textOr(w)}</li>)}
          </ul>
        ) : null}
        <Line text={asOf?.next_run_text} testId="lt-next-run" />
        {listOr(asOf?.sources).length ? (
          <ul className="lt-list" data-testid="lt-sources">
            {listOr(asOf?.sources).map((s) => (
              <li key={s.key} className={`lt-line lt-muted${s.ok === false ? ' lt-v-fail' : ''}`}>
                {textOr(s.label)} · {textOr(s.as_of_text)}
              </li>
            ))}
          </ul>
        ) : null}
      </header>

      {zoneRules && part ? <LtZoneFilterBar rules={zoneRules} zf={zf} onChange={changeZf} part={part} /> : null}

      {digest ? (
        <section className="lt-section" data-testid="lt-digest" data-section="digest">
          {ltText(digest.title) ? <h3 className="lt-h">{digest.title}</h3> : null}
          {listOr(digest.lines).length ? (
            <ul className="lt-list">{listOr(digest.lines).map((l, i) => <li key={i} className="lt-line">{textOr(l)}</li>)}</ul>
          ) : null}
          <Line text={digest.pushed_text} className="lt-line lt-muted" />
        </section>
      ) : null}

      {zones && (alert || atZone.length || ltText(zones.as_of_text) || ltText(zones.rows_note)) ? (
        <section className="lt-section" data-testid="lt-zones" data-section="zones">
          {alert ? <ZoneAlert a={alert} /> : null}
          {!alert && ltText(zones.as_of_text) ? <h3 className="lt-h">{zones.as_of_text}</h3> : null}
          {!alert && atZone.length ? (
            <ul className="lt-list">
              {atZone.map((z) => (
                <li key={z.symbol} className="lt-line" data-testid={`lt-zone-${z.symbol}`}>
                  <TickerLink ticker={z.symbol} showWatchlist={false} title={ltText(z.his_symbol) ?? undefined} />
                  {' '}{textOr(z.zone_text)}
                </li>
              ))}
            </ul>
          ) : null}
          <Line text={zones.rows_note} className="lt-line lt-muted" />
        </section>
      ) : null}

      {started.length ? (
        <section className="lt-section lt-started" data-testid="lt-started" data-section="started_moving">
          <h3 className="lt-h" aria-hidden="true">{'\u{1F331}'}</h3>
          <ul className="lt-list">
            {started.map((s) => (
              <li key={s.symbol} className="lt-line" data-testid={`lt-started-${s.symbol}`}>
                <TickerLink ticker={s.symbol} showWatchlist={false} />{' '}{textOr(s.text)}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {changed.length ? (
        <section className="lt-section lt-changed" data-testid="lt-changed" data-section="changed">
          <h3 className="lt-h" aria-hidden="true">{'⚠️'}</h3>
          {table(changed, 'changed')}
        </section>
      ) : null}

      {categories.map((c: LtCategory) => {
        const rows = ltCategoryRows(p, c.key);
        const top = listOr(c.top);
        return (
          <section key={c.key} className="lt-section lt-category" data-testid={`lt-cat-${c.key}`} data-section="category">
            <h3 className="lt-h">{textOr(c.label)}</h3>
            <Line text={c.source_tab} className="lt-line lt-muted" />
            <Line text={c.criteria_text} testId={`lt-criteria-${c.key}`} />
            <Line text={c.caveat} testId={`lt-caveat-${c.key}`} className="lt-line lt-muted" />
            <Line text={c.also_text} className="lt-line lt-muted" />
            {rows.length ? table(rows, c.key) : null}
            <Line text={c.moved_text} testId={`lt-moved-${c.key}`} className="lt-moved" />
            {top.length || ltText(c.top_text) ? (
              <div className="lt-top" data-testid={`lt-strip-${c.key}`}>
                <Line text={c.top_text} className="lt-line lt-muted" />
                {top.length ? <div className="lt-strip">{top.map((t) => <StripItem key={t.symbol} t={t} />)}</div> : null}
              </div>
            ) : null}
          </section>
        );
      })}

      {fwd ? (
        <section className="lt-section" data-testid="lt-forward" data-section="forward">
          <Line text={fwd.line} testId="lt-forward-line" />
          <Line text={fwd.counts_line} className="lt-line lt-muted" />
          {lines.length ? (
            <>
              <svg className="lt-chart" data-testid="lt-chart" viewBox={`0 0 ${LT_CHART.w} ${LT_CHART.h}`} role="img"
                   aria-label={lines.map((l) => l.label).join(' · ')}>
                {lines.map((l, i) => <polyline key={l.key} className={`lt-s-${i}`} points={l.points} data-series={l.key} />)}
              </svg>
              <div className="lt-legend">
                {lines.map((l, i) => <span key={l.key} className={`lt-s-${i}`}>{l.label}</span>)}
              </div>
            </>
          ) : null}
        </section>
      ) : null}

      {history.length ? (
        <section className="lt-section" data-testid="lt-history" data-section="history">
          <ul className="lt-list">
            {history.map((h) => <li key={h.week} className="lt-line">{textOr(h.text)}</li>)}
          </ul>
        </section>
      ) : null}

      {rules.length || caveats.length ? (
        <section className="lt-section" data-testid="lt-rules" data-section="rules">
          {rules.length ? (
            <ul className="lt-list">
              {rules.map((r) => (
                <li key={r.key} className="lt-line" data-testid={`lt-rule-${r.key}`}>
                  {textOr(r.label)}: {textOr(r.text)}{ltText(r.source) ? <span className="lt-muted"> · {r.source}</span> : null}
                </li>
              ))}
            </ul>
          ) : null}
          {caveats.length ? (
            <ul className="lt-list" data-testid="lt-caveats">
              {caveats.map((c, i) => <li key={i} className="lt-line lt-muted">{textOr(c)}</li>)}
            </ul>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
