/* QullamaggieTab — 🇸🇪 Qullamaggie tab on Chart Maps (2026-12-13, qulla spec §3.8, WP-4).
 *
 * Ajay 2026-12-13: "https://www.youtube.com/watch?v=HcvYyQx2rfQ Once done can you implement Quallmaggies strategy please"
 * · "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
 * strategies are mentioned".
 * 🔴 OUTSIDE Gajjala's playbook. Display only — no alert, no lane, no order. Not advice.
 *
 * ONE read-only GET (QL_PATH, backend chart_maps/qulla_tab.py) on mount; never polled. The nightly cron pass writes the
 * doc; this tab only lays out what is served, in the served order (no client sort). Every number, floor, count,
 * sentence, tag and source is served — the list header reads `thresholds`, never a typed number.
 *
 * Landing (declutter): the served headline chip · the market line (green in his momentum state, amber otherwise) ·
 * "as of" (+ a stale chip) · the ⓘ fold (closed: honesty, display-only, his rules with tag + link, measured, data,
 * sources) · the section switch with served counts. Watchlist cards are served PatternChart tiles (his 10 / 20 / 50 SMA
 * drawn as served — never filterTile), the five rule chips ✓ / ✗ / ?, the flag chips and a closed "▸ His plan" fold.
 * Tables scroll sideways in their own `.ql-scroll` box on a phone. */
import { useEffect, useRef, useState } from 'react';
import { API } from '../lib/apiBase';
import type { CmTile } from '../lib/chartMaps';
import {
  QL_PATH, QL_RULE_WORD, QL_TILE_HEIGHT, QL_SECTIONS, QL_SECTION_LABEL, qlClockEt, qlDollars, qlEpHeader, qlFin, qlInt, qlListHeader,
  qlOkGlyph, qlP5Header, qlPct, qlRuleKeys, qlRulesMet, qlSectionCounts, qlStr, qlTagLabel, qlTimes,
  type QlEpRow, type QlList, type QlP5List, type QlPayload, type QlPlanLine, type QlSection, type QlSource,
  type QlWatchRow,
} from '../lib/qullamaggie';
import { PatternChart } from './PatternChart';
import { StudyNote } from './StudyNote';
import { TickerLink } from './TickerLink';
import '../styles/qullamaggie.css';

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const arr = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);
const strs = (v: unknown): string[] => arr<unknown>(v).filter(qlStr);
const FROM = 'Qullamaggie';

type Load = { phase: 'loading' } | { phase: 'failed' } | { phase: 'loaded'; p: QlPayload };

/** A served tag as a small chip; its meaning in the title. Nothing when the tag is not served. */
function TagChip({ tag }: { tag: unknown }) {
  if (!qlStr(tag)) return null;
  return <span className="ql-tag" data-tag={tag} title={qlTagLabel(tag)}>{tag}</span>;
}

/** A served sentence with its tag chip and its source link (when served). */
function TaggedLine({ line, testId }: { line: QlPlanLine; testId?: string }) {
  return (
    <li className="ql-tagged" data-testid={testId}>
      <TagChip tag={line.tag} />{' '}
      <span>{line.text}</span>
      {qlStr(line.url) ? (
        <> <a href={line.url} target="_blank" rel="noopener noreferrer" className="ql-src">source</a></>
      ) : null}
    </li>
  );
}

/** The closed "▸ His plan" fold of a card or an EP row. */
function PlanFold({ plan, sym }: { plan: unknown; sym: string }) {
  const lines = arr<QlPlanLine>(plan).filter((l) => isObj(l) && qlStr(l.text));
  if (lines.length === 0) return null;
  return (
    <details className="ql-plan" data-testid={`ql-plan-${sym}`}>
      <summary>{'▸'} His plan</summary>
      <ul>{lines.map((l, i) => <TaggedLine key={i} line={l} testId={`ql-plan-${sym}-${i}`} />)}</ul>
    </details>
  );
}

function Sym({ symbol, name }: { symbol: string; name?: string | null }) {
  return (
    <TickerLink ticker={symbol} fromLabel={FROM} showWatchlist={false} title={qlStr(name) ? name : undefined} />
  );
}

export default function QullamaggieTab() {
  const [load, setLoad] = useState<Load>({ phase: 'loading' });
  const [section, setSection] = useState<QlSection>('watch');
  const life = useRef(0);

  useEffect(() => {
    life.current += 1;
    const me = life.current;
    void (async () => {
      try {
        const r = await fetch(`${API}${QL_PATH}`, { credentials: 'include', cache: 'no-store' });
        if (!r.ok) throw new Error('status');
        const j: unknown = await r.json();
        if (me !== life.current) return;
        const ok = isObj(j) && (j.status === 'ready' || j.status === 'empty' || j.status === 'error');
        setLoad(ok ? { phase: 'loaded', p: j as unknown as QlPayload } : { phase: 'failed' });
      } catch {
        if (me === life.current) setLoad({ phase: 'failed' });
      }
    })();
    return () => { life.current += 1; };
  }, []);

  if (load.phase === 'loading') {
    return <div className="ql-board" data-state="loading"><p className="ql-muted">Loading the Qullamaggie tab…</p></div>;
  }
  if (load.phase === 'failed') {
    return <div className="ql-board" data-state="error"><p className="ql-error">Could not load the Qullamaggie tab.</p></div>;
  }
  const p = load.p;
  const headline = qlStr(p.headline) ? p.headline : null;
  const headChip = headline ? <span className="ql-headline" data-testid="ql-headline">{headline}</span> : null;

  if (p.status === 'error') {
    return (
      <div className="ql-board" data-state="error">
        {headChip}
        <p className="ql-error" data-testid="ql-error">
          Could not build the Qullamaggie tab.{qlStr(p.reason) ? ` ${p.reason}` : ''}
        </p>
      </div>
    );
  }
  if (p.status === 'empty') {
    return (
      <div className="ql-board" data-state="empty">
        {headChip}
        <p className="ql-muted" data-testid="ql-empty">{qlStr(p.reason) ? p.reason : ''}</p>
      </div>
    );
  }

  const th = isObj(p.thresholds) ? p.thresholds : {};
  // The list and 5-day counts were taken under the scan doc's floors: its `built_under` wins per key over today's
  // `thresholds` (the server's `_thr(scan)` reads the same way), so a floor flip never relabels old counts.
  const builtTh = isObj(p.built_under) ? { ...th, ...p.built_under } : th;
  const lines = isObj(p.lines) ? p.lines : {};
  const market = isObj(p.market) ? p.market : null;
  const counts = qlSectionCounts(p);
  const lists = arr<QlList>(p.lists).filter((l) => isObj(l) && qlStr(l.key));
  const watch = isObj(p.watchlist) ? p.watchlist : null;
  const watchRows = arr<QlWatchRow>(watch?.rows).filter((r) => isObj(r) && qlStr(r.symbol));
  const tiles = arr<CmTile>(watch?.tiles).filter((t) => isObj(t) && qlStr(t.symbol));
  const tileOf = new Map(tiles.map((t) => [t.symbol, t] as const));
  const ruleRows = arr<{ text?: unknown; tag?: unknown; url?: unknown }>(lines.rules).filter((l) => isObj(l) && qlStr(l.text));
  const sources = arr<QlSource>(lines.sources).filter((s) => isObj(s) && qlStr(s.label));

  /* ── the landing row ── */
  const marketLine = market && qlStr(market.line) ? (
    <span className="ql-market" data-testid="ql-market" data-tone={market.momentum === true ? 'go' : 'wait'}
          title={qlTagLabel(market.tag) || undefined}>
      {market.line}
    </span>
  ) : null;
  const asOf = qlStr(p.as_of) ? (
    <span className="ql-asof" data-testid="ql-asof">as of {p.as_of}</span>
  ) : null;
  const staleChip = p.stale === true ? <span className="ql-stale" data-testid="ql-stale">stale</span> : null;

  /* ── the ⓘ fold ── */
  const fold = (
    <StudyNote id="qullamaggie-note" testId="ql-note" className="ql-note" headline={'ⓘ His rules, sources and our data'}>
      <div data-testid="ql-fold">
        {qlStr(lines.honesty) ? <p className="ql-line" data-line="honesty">{lines.honesty}</p> : null}
        {qlStr(lines.display_only) ? <p className="ql-line" data-line="display_only">{lines.display_only}</p> : null}
        {ruleRows.length > 0 ? (
          <ul className="ql-rules" data-testid="ql-rules">
            {ruleRows.map((l, i) => <TaggedLine key={i} line={l as QlPlanLine} testId={`ql-rule-${i}`} />)}
          </ul>
        ) : null}
        {strs(lines.measured).map((t, i) => <p key={`m-${i}`} className="ql-line" data-line="measured">{t}</p>)}
        {strs(lines.data).map((t, i) => <p key={`d-${i}`} className="ql-line" data-line="data">{t}</p>)}
        {sources.length > 0 ? (
          <div className="ql-sources" data-testid="ql-sources">
            <p className="ql-line"><strong>Sources</strong></p>
            <ul>
              {sources.map((s, i) => (
                <li key={s.key || i} data-testid={`ql-source-${i}`}>
                  {qlStr(s.url)
                    ? <a href={s.url} target="_blank" rel="noopener noreferrer">{s.label}</a>
                    : <span>{s.label}</span>}
                  {qlStr(s.kind) ? <span className="ql-tag" data-kind={s.kind}> {s.kind}</span> : null}
                  {qlStr(s.reliability) ? <span className="ql-muted"> · {s.reliability}</span> : null}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </StudyNote>
  );

  /* ── the switch ── */
  const switcher = (
    <div className="ql-switch" role="tablist" data-testid="ql-switch">
      {QL_SECTIONS.map((k) => (
        <button key={k} type="button" role="tab" aria-selected={section === k} data-testid={`ql-sec-${k}`}
                className={section === k ? 'ql-sec on' : 'ql-sec'} onClick={() => setSection(k)}>
          {QL_SECTION_LABEL[k]} ({qlInt(counts[k])})
        </button>
      ))}
    </div>
  );

  /* ── the watchlist ── */
  const card = (r: QlWatchRow) => {
    const tile = tileOf.get(r.symbol);
    const rules = isObj(r.rules) ? r.rules : {};
    const flags = strs(r.flags);
    const earn = isObj(r.earnings) ? r.earnings : null;
    const earnSoon = earn?.soon === true || flags.includes('earnings_soon');
    const extended = flags.includes('extended_last');
    const otherFlags = flags.filter((f) => f !== 'earnings_soon' && f !== 'extended_last');
    return (
      <article key={r.symbol} className="ql-card" data-testid={`ql-card-${r.symbol}`} data-tile={tile ? 'yes' : 'no'}>
        <header className="ql-card-head">
          <Sym symbol={r.symbol} name={r.name} />
          {qlStr(r.name) ? <span className="ql-muted ql-name"> {r.name}</span> : null}
          <span className="ql-met" data-testid={`ql-met-${r.symbol}`}>{qlRulesMet(r.rules_met, watch?.rules_total)}</span>
        </header>
        {tile ? <PatternChart tile={tile} height={QL_TILE_HEIGHT} /> : null}
        <div className="ql-chips" data-testid={`ql-rules-${r.symbol}`}>
          {qlRuleKeys(th, rules).map((k) => {
            const rr = isObj(rules[k]) ? (rules[k] as Record<string, unknown>) : {};
            const g = qlOkGlyph(rr.ok);
            const word = QL_RULE_WORD[k] ?? k;
            return (
              <span key={k} className="ql-rule" data-testid={`ql-rule-${r.symbol}-${k}`}
                    data-ok={rr.ok === true ? 'yes' : rr.ok === false ? 'no' : 'unknown'}
                    title={[word, qlTagLabel(rr.tag)].filter(qlStr).join(' — ')}>
                {g} {word}
              </span>
            );
          })}
          {earnSoon ? (
            <span className="ql-flag" data-testid={`ql-flag-earn-${r.symbol}`}>
              {'\u{1F4C5}'} earnings{qlFin(earn?.days_to) ? ` in ${earn!.days_to}d` : ' soon'}
            </span>
          ) : null}
          {extended ? <span className="ql-flag" data-testid={`ql-flag-ext-${r.symbol}`}>{'⚠'} extended</span> : null}
          {otherFlags.map((f) => <span key={f} className="ql-flag">{f}</span>)}
        </div>
        <PlanFold plan={r.plan} sym={r.symbol} />
      </article>
    );
  };
  const watchView = (
    <section className="ql-section" data-testid="ql-view-watch">
      {watchRows.length === 0
        ? <p className="ql-muted" data-testid="ql-empty-watch">{qlStr(watch?.empty) ? watch!.empty : ''}</p>
        : <div className="ql-grid">{watchRows.map(card)}</div>}
    </section>
  );

  /* ── a gainer list ── */
  const listView = (key: string) => {
    const l = lists.find((x) => x.key === key);
    if (!l) return <section className="ql-section" data-testid={`ql-view-${key}`} />;
    const rows = arr<QlList['rows'][number]>(l.rows).filter((r) => isObj(r) && qlStr(r.symbol));
    return (
      <section className="ql-section" data-testid={`ql-view-${key}`}>
        <p className="ql-muted" data-testid={`ql-list-head-${key}`}>{qlListHeader(l, builtTh)}</p>
        {l.over_cap === true && qlStr(l.over_cap_line)
          ? <p className="ql-notice" data-testid={`ql-over-cap-${key}`}>{l.over_cap_line}</p> : null}
        {rows.length === 0 ? <p className="ql-muted" data-testid={`ql-empty-${key}`}>{qlStr(l.empty) ? l.empty : ''}</p> : (
          <div className="ql-scroll">
            <table className="ql-table" data-testid={`ql-table-${key}`}>
              <thead><tr>
                <th>Symbol</th><th className="ql-num">Gain</th><th className="ql-num">Rank</th>
                <th className="ql-num">ADR</th><th className="ql-num">$Vol</th><th>Lists</th><th>Rules met</th>
              </tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.symbol} data-testid={`ql-row-${key}-${r.symbol}`}>
                    <td><Sym symbol={r.symbol} name={r.name} /></td>
                    <td className="ql-num">{qlPct(r.gain_pct, true, 1)}</td>
                    <td className="ql-num">{qlFin(r.rank_pct) ? r.rank_pct.toFixed(1) : '—'}</td>
                    <td className="ql-num">{qlPct(r.adr_pct)}</td>
                    <td className="ql-num">{qlDollars(r.dollar_vol)}</td>
                    <td>{strs(r.in_lists).join(' ')}</td>
                    <td>{qlFin(r.rules_met) ? qlRulesMet(r.rules_met, watch?.rules_total) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    );
  };

  /* ── EP ── */
  const ep = isObj(p.ep) ? p.ep : null;
  const epView = () => {
    if (!ep) {
      return (
        <section className="ql-section" data-testid="ql-view-ep">
          <p className="ql-muted" data-testid="ql-empty-ep">{qlStr(p.ep_empty) ? p.ep_empty : ''}</p>
        </section>
      );
    }
    const rows = arr<QlEpRow>(ep.rows).filter((r) => isObj(r) && qlStr(r.symbol));
    const clock = qlClockEt(ep.built_at);
    const passWord = qlStr(ep.pass) ? ep.pass : null;
    const paceN = rows.find((r) => qlFin(r.pace_minutes))?.pace_minutes
      ?? (qlFin(th.EP_PACE_MIN) ? (th.EP_PACE_MIN as number) : null);
    return (
      <section className="ql-section" data-testid="ql-view-ep">
        <p className="ql-muted" data-testid="ql-ep-asof">
          {qlStr(ep.date) ? `${ep.date} ` : ''}{clock ? `as of ${clock}` : ''}{passWord ? ` (${passWord})` : ''}
        </p>
        <p className="ql-muted" data-testid="ql-ep-head">{qlEpHeader(ep, th)}</p>
        {rows.length === 0 ? <p className="ql-muted" data-testid="ql-empty-ep">{qlStr(ep.empty) ? ep.empty : ''}</p> : (
          <div className="ql-scroll">
            <table className="ql-table" data-testid="ql-table-ep">
              <thead><tr>
                <th>Symbol</th><th className="ql-num">Gap</th><th className="ql-num">PM vol × ADV</th>
                <th className="ql-num">{paceN !== null ? `First ${paceN} min × ADV` : 'Opening pace × ADV'}</th>
                <th className="ql-num">ADR</th><th className="ql-num">Stop cap</th><th>Catalyst</th>
                <th className="ql-num">Sales YoY</th><th>Prior gap</th><th className="ql-num">3M</th><th>Plan</th>
              </tr></thead>
              <tbody>
                {rows.map((r) => {
                  const cat = isObj(r.catalyst) ? r.catalyst : null;
                  const gaps = strs(r.prior_gaps);
                  return (
                    <tr key={r.symbol} data-testid={`ql-row-ep-${r.symbol}`}>
                      <td><Sym symbol={r.symbol} name={r.name} /></td>
                      <td className="ql-num">{qlPct(r.gap_pct, true, 1)}</td>
                      <td className="ql-num">{qlTimes(r.pm_vol_x)}</td>
                      <td className="ql-num">{qlTimes(r.pace_x)}</td>
                      <td className="ql-num">{qlPct(r.adr_pct)}</td>
                      <td className="ql-num">{qlPct(r.stop_cap_pct)}</td>
                      <td className="ql-cat">
                        {cat && qlStr(cat.text)
                          ? (qlStr(cat.url)
                            ? <a href={cat.url} target="_blank" rel="noopener noreferrer">{cat.text}</a>
                            : <span>{cat.text}</span>)
                          : <span className="ql-muted">nothing on file</span>}
                      </td>
                      <td className="ql-num">{qlFin(r.sales_yoy_pct) ? qlPct(r.sales_yoy_pct, true, 1) : (qlStr(r.sales_read) ? r.sales_read : '—')}</td>
                      <td>{gaps.length > 0 ? gaps[gaps.length - 1] : '—'}</td>
                      <td className="ql-num">{qlPct(r.g3_pct, true, 1)}</td>
                      <td><PlanFold plan={r.plan} sym={r.symbol} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    );
  };

  /* ── the 5-day lists ── */
  const p5View = (key: 'p5_up' | 'p5_down') => {
    const pair = p.p5 && typeof p.p5 === 'object' ? p.p5 : null;
    const l: QlP5List | null = pair ? ((key === 'p5_up' ? pair.gainers : pair.losers) ?? null) : null;
    if (!l || !isObj(l)) return <section className="ql-section" data-testid={`ql-view-${key}`} />;
    const rows = arr<QlP5List['rows'][number]>(l.rows).filter((r) => isObj(r) && qlStr(r.symbol));
    return (
      <section className="ql-section" data-testid={`ql-view-${key}`}>
        {qlStr(l.label) ? <h4 className="ql-section-head" data-testid={`ql-p5-label-${key}`}>{l.label}</h4> : null}
        <p className="ql-muted" data-testid={`ql-p5-head-${key}`}>{qlP5Header(l, builtTh)}</p>
        {qlFin(l.cap_unknown) && l.cap_unknown > 0
          ? <p className="ql-muted" data-testid={`ql-cap-unknown-${key}`}>{qlInt(l.cap_unknown)} without a cached cap</p> : null}
        {rows.length === 0 ? <p className="ql-muted" data-testid={`ql-empty-${key}`}>{qlStr(l.empty) ? l.empty : ''}</p> : (
          <div className="ql-scroll">
            <table className="ql-table" data-testid={`ql-table-${key}`}>
              <thead><tr>
                <th>Symbol</th><th className="ql-num">5d</th><th className="ql-num">Streak</th>
                <th className="ql-num">Cap</th><th>Tags</th>
              </tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.symbol} data-testid={`ql-row-${key}-${r.symbol}`}>
                    <td><Sym symbol={r.symbol} name={r.name} /></td>
                    <td className="ql-num">{qlPct(r.g5_pct, true, 1)}</td>
                    <td className="ql-num">
                      {qlFin(r.streak) ? `${qlInt(r.streak)}d` : '—'}
                      {qlFin(r.streak_move_pct) ? ` (${qlPct(r.streak_move_pct, true, 1)})` : ''}
                    </td>
                    <td className="ql-num">{qlDollars(r.cap)}</td>
                    <td>{strs(r.tags).map((t) => <span key={t} className="ql-flag">{t}</span>)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    );
  };

  const view = section === 'watch' ? watchView
    : section === 'ep' ? epView()
      : section === 'p5_up' || section === 'p5_down' ? p5View(section)
        : listView(section);

  return (
    <div className="ql-board" data-state="ready">
      <div className="ql-headrow" data-testid="ql-headrow">
        {headChip}{marketLine}{asOf}{staleChip}
      </div>
      {fold}
      {switcher}
      {view}
    </div>
  );
}
