/* 📐 SEPA Short Term — the research view beside the strict 8/8 list (spec sepa_short_term v2.1 §1–§3, §7 WP-5).
 *
 * `SepaViewGate` is the switch at the top of /sepa: Strict 8/8 | SEPA Short Term (`/sepa?view=short_term`). The strict
 * view is the default and is rendered untouched when the switch is unused; this view never mounts with it.
 *
 * `SepaShortTerm` draws what GET /sepa/short-term serves:
 *  - Sections 1–3 [his ask 2026-12-25, "hoping the list is more tighter"; Common Watch spec §1.10]: Buy-ready and
 *    Ready open; the market-blocked rows as a closed one-line list; "Needs a deal check" open; every other row in a
 *    closed fold by reason (deal, failed, extended, wide risk, stale, forming, other), counted (lib `sectionPage`).
 *    The headline counts the open rows against the folded ones. Sections 4 and 5 are pools.
 *  - Each row has a "chart" toggle (pattern rows, market-blocked lines, pool rows; the Broken Trend rows too, in
 *    BrokenTrendSection) [refix 2026-12-25: the pool charts carry his 50/150/200 picks]; the rule chart
 *    (`./SstRuleChart`, via `./SstChartToggle`) loads only when it is opened.
 *  - In a correction sections 1–3 still show, every row capped at Watch under the served banner; nothing is hidden
 *    for the market and there is no switch for it. A row the market alone holds says so (served reason).
 *  - Ready rows print "Trigger not hit" and "Buy only above $X", never the words Buy-ready. Ready and Buy-ready rows
 *    print the buy limits; the R caps are UNMEASURED and say so.
 *  - Visibility switches (F1–F5, wide-screen) are remembered in this browser; eligibility has no switch.
 *  - A failed load is an error, never an empty list. No order or alert control anywhere.
 *  - Each ticker opens the SAME SEPA detail page the strict 8/8 list opens (`SstSymbolLink`, `/sepa/:symbol`) [his ask
 *    2026-12-24: "for short term tab can you add SEPA detail navigation for the tickers please"]. Only the symbol
 *    links; the rule title, state badge and tags do not.
 */
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { NewBadge } from './NewBadge';
import { SstRulesPanel } from './SstRulesPanel';
import { BrokenTrendSection, SstSymbolLink } from './BrokenTrendSection';
import { SstChartToggle, SstRuleChartPanel } from './SstChartToggle';
import { useSepaShortTerm, useSstRules } from '../hooks/useSepaShortTerm';
import { AntonacciTab } from './AntonacciTab';
import { API } from '../lib/apiBase';
import { ANTONACCI_PATH } from '../lib/antonacci';
import {
  LOAD_ERROR_WORDS, LOOKS_AT_WORDS, NO_SETUP_YET, NO_SWITCH_WORDS, PRIOR_NOTE, READY_LINE, SETUP_ROW_WORD, SST_FEATURE_ID,
  ANT_VIEW, SST_VIEW, SST_VIEW_PARAM, STATE_WORDS, SWITCH_IDS, VIEW_WORDS, WARMING_WORDS, antonacciServedOn, sepaViews,
  anchorId, buyLimits, factLines, isPoolSection, loadSwitches, movedLine, priorLines, priorSummary, rowLines, ruleTitle, saveSwitches,
  NEEDS_DEAL_CHECK_LINE, NEEDS_DEAL_CHECK_TITLE, sepaViewOf, setupLinks, switchLabel,
  ELIGIBLE, FOLDED_TITLE, FOLD_WORDS, MARKET_LINE, MARKET_TITLE, headlineCounts, headlineText, money, plainPct,
  sectionPage, signedPct,
  type SepaView, type SstFoldKey, type SstReply, type SstRow, type SstRules, type SstSection, type Switches,
} from '../lib/sepaShortTerm';


// ── the switch at the top of /sepa ────────────────────────────────────────────────────────────────────────────
export function SepaViewSwitch({ view, onChange, views = sepaViews(false) }: { view: SepaView; onChange: (v: SepaView) => void; views?: SepaView[] }) {
  const btn = (v: SepaView) => (
    <button key={v} type="button" aria-pressed={view === v} data-testid={`sepa-view-${v}`} onClick={() => { if (view !== v) onChange(v); }}
            style={{ padding: '4px 12px', fontSize: '0.78rem', border: 'none', cursor: view === v ? 'default' : 'pointer',
                     background: view === v ? 'var(--gold-faint, rgba(201,162,39,0.14))' : 'transparent',
                     color: view === v ? 'var(--gold, #c9a227)' : 'var(--cm-slate, #94a3b8)', fontWeight: view === v ? 700 : 400 }}>
      {VIEW_WORDS[v]}
    </button>
  );
  return (
    <div className="sepa-view-switch" role="group" aria-label="SEPA view"
         style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap', margin: '0.4rem 0' }}>
      <div style={{ display: 'inline-flex', border: '1px solid var(--hairline,#2a2a2a)', borderRadius: 8, overflow: 'hidden' }}>
        {views.map(btn)}
      </div>
      <NewBadge id={SST_FEATURE_ID} label="SEPA Short Term — research view beside the strict 8/8 list" />
    </div>
  );
}

/** Is the Antonacci switch on? One read of GET /sepa/antonacci; on only when the server answers a state other than
 *  "off" (`antonacciServedOn`). Until it answers, and on any failure, it is off: today's two buttons. */
export function useAntonacciServed(): boolean {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const ctl = new AbortController();
    let alive = true;
    fetch(`${API}${ANTONACCI_PATH}`, { signal: ctl.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((raw: unknown) => { if (alive) setOn(antonacciServedOn(raw)); })
      .catch(() => { if (alive) setOn(false); });
    return () => { alive = false; ctl.abort(); };
  }, []);
  return on;
}

/** Renders the switch, then the strict page (default, untouched), this view, or the Antonacci tab (only while the
 *  server says it is on; `/sepa?view=antonacci` with the switch off is the strict default, as before). */
export function SepaViewGate({ strict }: { strict: ReactNode }) {
  const [sp, setSp] = useSearchParams();
  const antOn = useAntonacciServed();
  const view = sepaViewOf(sp.get(SST_VIEW_PARAM), antOn);
  const onChange = (v: SepaView) => {
    const next = new URLSearchParams(sp);
    if (v === 'short_term') next.set(SST_VIEW_PARAM, SST_VIEW);
    else if (v === 'antonacci') next.set(SST_VIEW_PARAM, ANT_VIEW);
    else next.delete(SST_VIEW_PARAM);
    setSp(next);
  };
  return (
    <>
      <SepaViewSwitch view={view} onChange={onChange} views={sepaViews(antOn)} />
      {view === 'short_term' ? <div className="sepa-page"><SepaShortTerm /></div>
        : view === 'antonacci' ? <div className="sepa-page"><AntonacciTab /></div> : strict}
    </>
  );
}

// ── the view ───────────────────────────────────────────────────────────────────────────────────────────────────
export function SepaShortTerm() {
  const [sw, setSw] = useState<Partial<Switches>>(() => loadSwitches());
  const st = useSepaShortTerm(sw);
  const { rules, error: rulesError } = useSstRules();
  const reply = st.reply;
  const effective: Partial<Switches> = { ...(reply?.default_switches ?? {}), ...(reply?.switches ?? {}), ...sw };
  const flip = (k: typeof SWITCH_IDS[number]) => {
    const next = { ...sw, [k]: !effective[k] };
    setSw(next);
    saveSwitches(next);
  };

  return (
    <div className="sst-view" data-testid="sst-view" style={FIT}>
      <h2 style={{ margin: '0.2rem 0 0', fontSize: '1.2rem' }}>{VIEW_WORDS.short_term}</h2>
      <div data-testid="sst-header" style={{ fontWeight: 700, fontSize: '0.86rem' }}>{reply?.header ?? st.header ?? 'Research. Unmeasured. Not the strict 8/8 list.'}</div>
      <div style={{ fontSize: '0.74rem', opacity: 0.8 }}>{LOOKS_AT_WORDS}</div>
      <SstRulesPanel rules={rules} error={rulesError} />

      {st.phase === 'loading' && !reply && <div data-testid="sst-loading" style={{ margin: '0.8rem 0' }}>Loading…</div>}
      {st.phase === 'warming' && <div data-testid="sst-warming" style={{ margin: '0.8rem 0' }}>{WARMING_WORDS}</div>}
      {st.phase === 'error' && (
        <div role="alert" data-testid="sst-error" style={{ margin: '0.8rem 0', padding: '0.6rem 0.8rem', border: '1px solid rgba(239,68,68,0.4)', borderRadius: 8, color: '#fca5a5' }}>
          {LOAD_ERROR_WORDS}{st.reason ? ` (${st.reason})` : ''}{' '}
          <button type="button" onClick={st.reload}>Try again</button>
        </div>
      )}
      {reply && st.phase === 'ready' && <Body reply={reply} rules={rules} sw={effective} onFlip={flip} />}
    </div>
  );
}

function Body({ reply, rules, sw, onFlip }: { reply: SstReply; rules: SstRules | null; sw: Partial<Switches>; onFlip: (k: typeof SWITCH_IDS[number]) => void }) {
  const patternSections = reply.sections.filter((s) => !isPoolSection(s));
  const poolSections = reply.sections.filter((s) => isPoolSection(s));
  const banner = reply.regime?.banner;
  return (
    <>
      <div className="mono" style={{ fontSize: '0.72rem', opacity: 0.8, margin: '0.3rem 0' }}>
        As of {reply.as_of ?? '—'} · built {reply.built_at ?? '—'} · {reply.ruleset_version} · {reply.rules_sha.slice(0, 12)}
        {reply.deals_reviewed_at ? ` · deal file reviewed ${reply.deals_reviewed_at}` : ''}
        {reply.spread ? ` · spread ${reply.spread}` : ''}
      </div>
      {(reply.detectors?.missing ?? []).length > 0 && (
        <div role="alert" style={{ fontSize: '0.76rem', color: '#fca5a5' }}>Not built yet: {(reply.detectors?.missing ?? []).join(', ')} — those sections are not empty, they are missing.</div>
      )}
      {(reply.errors ?? []).length > 0 && (
        <div style={{ fontSize: '0.72rem', color: '#fca5a5' }}>{(reply.errors ?? []).length} row(s) could not be read.</div>
      )}

      <fieldset className="sst-switches" style={{ border: '1px solid var(--hairline,#2a2a2a)', borderRadius: 8, margin: '0.5rem 0', padding: '0.4rem 0.6rem' }}>
        <legend style={{ fontSize: '0.72rem', opacity: 0.8 }}>Filters (what shows)</legend>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.3rem 0.9rem' }}>
          {SWITCH_IDS.map((k) => (
            <label key={k} style={{ fontSize: '0.76rem', display: 'inline-flex', gap: '0.3rem', alignItems: 'center' }}>
              <input type="checkbox" checked={!!sw[k]} onChange={() => onFlip(k)} data-testid={`sst-switch-${k}`} />
              {switchLabel(k, rules)}
            </label>
          ))}
        </div>
        <div style={{ fontSize: '0.7rem', opacity: 0.75, marginTop: '0.2rem' }}>{NO_SWITCH_WORDS}</div>
      </fieldset>

      {banner && (
        <div role="status" data-testid="sst-banner" style={{ margin: '0.5rem 0', padding: '0.5rem 0.8rem', borderRadius: 8,
             border: '1px solid rgba(245,158,11,0.45)', background: 'rgba(245,158,11,0.08)', fontSize: '0.84rem' }}>
          <b>{banner}</b>
          {typeof reply.regime.market_only_n === 'number' && reply.regime.state === 'correction' && (
            <span> · {reply.regime.market_only_n} row(s) kept at Watch by the market alone.</span>
          )}
        </div>
      )}
      <div className="mono" data-testid="sst-headline" style={{ ...FIT, fontSize: '0.78rem', fontWeight: 700, margin: '0.4rem 0 0' }}>
        {headlineText(headlineCounts(reply, rules))}
      </div>
      {patternSections.map((s) => <PatternSection key={s.section} section={s} reply={reply} rules={rules} />)}
      {poolSections.map((s) => s.rule_ids.includes('SST-BT')
        ? <BrokenTrendSection key={s.section} section={s} reply={reply} rules={rules} />
        : <PoolSection key={s.section} section={s} reply={reply} rules={rules} />)}
    </>
  );
}

function SectionHead({ s }: { s: SstSection }) {
  const moved = movedLine(s);
  return (
    <>
      <h3 style={{ margin: '0.9rem 0 0.1rem', fontSize: '1rem' }}>{s.title}</h3>
      {s.line && <div style={{ fontSize: '0.78rem', opacity: 0.85 }}>{s.line}</div>}
      {s.count_line && <div className="mono" data-testid={`sst-count-${s.section}`} style={{ fontSize: '0.72rem', opacity: 0.8 }}>{s.count_line}</div>}
      {moved && <div className="mono" style={{ fontSize: '0.7rem', opacity: 0.7 }}>{moved}</div>}
      {s.rules && <div className="mono" style={{ fontSize: '0.66rem', opacity: 0.55 }}>{s.rules.join(' · ')}</div>}
    </>
  );
}

const TOGGLE = { background: 'transparent', border: 'none', color: 'var(--cm-slate, #94a3b8)', cursor: 'pointer', padding: 0, fontSize: '0.8rem' } as const;
/** A folded row is never drawn above Watch, whatever its served state (belt and braces: the backend caps them). */
const asWatch = (r: SstRow): SstRow => (ELIGIBLE.includes(r.state) ? { ...r, state: 'watch' } : r);
const rowKey = (r: SstRow) => `${r.rule}|${r.symbol}`;

/** Sections 1–3, tightened for the page [his ask 2026-12-25] (lib `sectionPage`, Common Watch spec §1.10): Buy-ready
 *  and Ready open; then the closed one-line market-blocked list; then "Needs a deal check" (open, his answer 4); then
 *  one wrapped line of closed folds, one per reason with its count. A fold with no row draws nothing. */
function PatternSection({ section, reply, rules }: { section: SstSection; reply: SstReply; rules: SstRules | null }) {
  const page = useMemo(() => sectionPage(section, reply.regime, rules), [section, reply.regime, rules]);
  const needs = page.needs_deal_check;
  const id = section.section;
  const [mktOpen, setMktOpen] = useState(false);
  const [open, setOpen] = useState<Partial<Record<SstFoldKey, boolean>>>({});
  return (
    <section className="sst-section" data-testid={`sst-section-${id}`} style={FIT}>
      <SectionHead s={section} />
      {(['buy_ready', 'ready'] as const).map((st) => (
        <div key={st} data-testid={`sst-group-${id}-${st}`} style={{ ...FIT, marginTop: '0.4rem' }}>
          <div style={{ fontWeight: 700, fontSize: '0.84rem' }}>{STATE_WORDS[st]} <span className="mono" style={{ opacity: 0.6 }}>({page[st].length})</span></div>
          <div style={{ display: 'grid', gap: '0.35rem', marginTop: '0.25rem' }}>
            {page[st].map((r) => <Row key={rowKey(r)} row={r} reply={reply} rules={rules} />)}
          </div>
        </div>
      ))}
      {page.market.length > 0 && (
        <div data-testid={`sst-fold-${id}-market`} style={{ ...FIT, marginTop: '0.4rem' }}>
          <button type="button" aria-expanded={mktOpen} data-testid={`sst-fold-toggle-${id}-market`} onClick={() => setMktOpen((o) => !o)} style={TOGGLE}>
            {mktOpen ? '▾' : '▸'} {MARKET_TITLE} ({page.market.length}) · {MARKET_LINE}
          </button>
          {mktOpen && (
            <div style={{ display: 'grid', gap: '0.2rem', marginTop: '0.25rem' }}>
              {page.market.map((r) => <MarketLine key={rowKey(r)} row={r} rules={rules} />)}
            </div>
          )}
        </div>
      )}
      {needs.length > 0 && (
        <div data-testid={`sst-group-${section.section}-needs_deal_check`} style={{ ...FIT, marginTop: '0.4rem' }}>
          <div style={{ fontWeight: 700, fontSize: '0.84rem' }}>{NEEDS_DEAL_CHECK_TITLE} <span className="mono" style={{ opacity: 0.6 }}>({needs.length})</span></div>
          <div style={{ ...FIT, fontSize: '0.72rem', opacity: 0.75 }}>{NEEDS_DEAL_CHECK_LINE}</div>
          <div style={{ display: 'grid', gap: '0.35rem', marginTop: '0.25rem' }}>
            {needs.map((r) => <Row key={`${r.rule}|${r.symbol}`} row={r.state !== 'watch' ? { ...r, state: 'watch' } : r} reply={reply} rules={rules} />)}
          </div>
        </div>
      )}
      {page.folds.length > 0 && (
        <div data-testid={`sst-folds-${id}`} style={{ ...FIT, marginTop: '0.4rem' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.2rem 0.8rem', alignItems: 'baseline', fontSize: '0.8rem' }}>
            <span style={{ opacity: 0.75 }}>{FOLDED_TITLE} ({page.folded_n}):</span>
            {page.folds.map((f) => (
              <button key={f.key} type="button" aria-expanded={!!open[f.key]} data-testid={`sst-fold-toggle-${id}-${f.key}`}
                      onClick={() => setOpen((o) => ({ ...o, [f.key]: !o[f.key] }))} style={TOGGLE}>
                {open[f.key] ? '▾' : '▸'} {FOLD_WORDS[f.key]} ({f.rows.length})
              </button>
            ))}
          </div>
          {page.folds.filter((f) => open[f.key]).map((f) => (
            <div key={f.key} data-testid={`sst-fold-${id}-${f.key}`} style={{ ...FIT, marginTop: '0.3rem' }}>
              <div style={{ fontWeight: 700, fontSize: '0.8rem' }}>{FOLD_WORDS[f.key]} <span className="mono" style={{ opacity: 0.6 }}>({f.rows.length})</span></div>
              <div style={{ display: 'grid', gap: '0.35rem', marginTop: '0.2rem' }}>
                {f.rows.map((r) => <Row key={rowKey(r)} row={asWatch(r)} reply={reply} rules={rules} />)}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/** One line of the market-blocked list: symbol (→ SEPA detail), rule, pivot, stop, stop %, distance to the pivot, RS
 *  — served values only, no share count, no "armed", no buy limits. */
function MarketLine({ row, rules }: { row: SstRow; rules: SstRules | null }) {
  const [chart, setChart] = useState(false);
  return (
    <div data-testid={`sst-mkt-${row.rule}-${row.symbol}`} data-state="watch" style={{ ...FIT, fontSize: '0.74rem' }}>
      <div className="mono" style={{ display: 'flex', flexWrap: 'wrap', gap: '0.1rem 0.7rem', alignItems: 'baseline' }}>
        <SstSymbolLink symbol={row.symbol} />
        <span style={{ opacity: 0.8 }}>{ruleTitle(row.rule, rules)}</span>
        <span><span style={{ opacity: 0.6 }}>Pivot</span> {money(row.pivot)}</span>
        <span><span style={{ opacity: 0.6 }}>Stop</span> {money(row.stop)} ({plainPct(row.stop_pct)})</span>
        <span><span style={{ opacity: 0.6 }}>vs pivot</span> {signedPct(row.ext_pct)}</span>
        <span><span style={{ opacity: 0.6 }}>RS</span> {typeof row.rs === 'number' ? row.rs : 'unknown'}</span>
        <ChartToggle open={chart} onToggle={() => setChart((o) => !o)} />
      </div>
      <DealLine row={row} />
      {chart && <RuleChart row={row} />}
    </div>
  );
}

/** The served deal words of a row (e.g. "no deal found as of 12-25": the review date of a cleared name), printed
 *  whenever the API serves them; the SEC link only when it serves one too. Nothing served → nothing printed. */
function DealLine({ row }: { row: SstRow }) {
  const text = row.deal?.row_text;
  if (!text) return null;
  const url = row.deal?.evidence_url;
  return (
    <div data-testid="sst-deal-line" style={{ ...FIT, fontSize: '0.72rem', marginTop: '0.15rem' }}>
      {text}{url && <> · <a href={url} target="_blank" rel="noopener noreferrer">SEC filing</a></>}
    </div>
  );
}

const ChartToggle = SstChartToggle;

/** Mounted only while the toggle is open (React.lazy: the chart module and its data load on the first tap). */
function RuleChart({ row }: { row: SstRow }) {
  return <SstRuleChartPanel rule={row.rule} symbol={row.symbol} />;
}

function PoolSection({ section, reply, rules }: { section: SstSection; reply: SstReply; rules: SstRules | null }) {
  return (
    <section className="sst-section sst-section--pool" data-testid={`sst-section-${section.section}`}>
      <SectionHead s={section} />
      <div style={{ display: 'grid', gap: '0.35rem', marginTop: '0.3rem' }}>
        {section.pool.map((r) => <Row key={`${r.rule}|${r.symbol}`} row={r} reply={reply} rules={rules} />)}
      </div>
    </section>
  );
}

/** A grid item that never sets the page width at 430 px: an unbreakable served word wraps instead (house phone
 * lesson 2026-10-19: a grid item's default `min-width: auto` lets one long word push the page sideways). */
export const FIT = { minWidth: 0, maxWidth: '100%', overflowWrap: 'anywhere' } as const;

function Row({ row, reply, rules }: { row: SstRow; reply: SstReply; rules: SstRules | null }) {
  const [open, setOpen] = useState(false);
  const [chart, setChart] = useState(false);
  const pool = row.state === 'pool';
  const lines = useMemo(() => rowLines(row), [row]);
  const limits = buyLimits(row);
  const links = pool ? setupLinks(row, reply, rules) : [];
  const also = (row.also_in ?? []).map((r) => ruleTitle(r, rules));
  const sub = row.sub ? ` · ${row.sub}` : '';
  const history = priorSummary(row);
  return (
    <div id={anchorId(row.rule, row.symbol)} className={`sst-row sst-row--${row.state}`} data-testid={`sst-row-${row.rule}-${row.symbol}`} data-state={row.state}
         style={{ ...FIT, border: '1px solid var(--hairline,#2a2a2a)', borderRadius: 6, padding: '0.35rem 0.5rem', fontSize: '0.78rem' }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.25rem 0.7rem', alignItems: 'baseline' }}>
        <SstSymbolLink symbol={row.symbol} />
        <span style={{ opacity: 0.8 }}>{ruleTitle(row.rule, rules)}{sub}</span>
        <span className="sepa-tag sepa-tag-muted" style={{ fontSize: '0.68rem' }}>{STATE_WORDS[row.state]}</span>
        {row.state === 'ready' && <span data-testid="sst-ready-line" style={{ fontWeight: 700 }}>{READY_LINE}</span>}
        <span style={{ marginLeft: 'auto' }}><ChartToggle open={chart} onToggle={() => setChart((o) => !o)} /></span>
        <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}
                style={{ background: 'transparent', border: 'none', color: 'var(--cm-slate, #94a3b8)', cursor: 'pointer', fontSize: '0.72rem' }}>
          {open ? 'less ▴' : 'details ▾'}
        </button>
      </div>
      {!pool && (
        <div className="mono" style={{ display: 'flex', flexWrap: 'wrap', gap: '0.15rem 0.8rem', fontSize: '0.72rem', marginTop: '0.15rem' }}>
          {lines.map((x) => <span key={x.key}><span style={{ opacity: 0.6 }}>{x.label}</span> {x.value}</span>)}
        </div>
      )}
      {pool && (
        <div className="mono" style={{ fontSize: '0.72rem', marginTop: '0.15rem' }}>
          RS {row.rs ?? 'unknown'} · Template {lines.find((x) => x.key === 'tpl')?.value} · Stage {row.stage ?? 'unknown'}
        </div>
      )}
      {limits.length > 0 && (
        <div data-testid="sst-limits" style={{ fontSize: '0.74rem', marginTop: '0.15rem' }}>{limits.join(' · ')}</div>
      )}
      {(row.reasons ?? []).length > 0 && (
        <ul data-testid="sst-reasons" style={{ margin: '0.15rem 0 0', paddingLeft: '1rem', fontSize: '0.74rem' }}>
          {(row.reasons ?? []).map((t) => <li key={t}>{t}</li>)}
        </ul>
      )}
      {(row.tags ?? []).length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.25rem', marginTop: '0.15rem' }}>
          {(row.tags ?? []).map((t) => <span key={t} className="sepa-tag sepa-tag-muted" style={{ fontSize: '0.66rem' }}>{t}</span>)}
        </div>
      )}
      <DealLine row={row} />
      {pool && (
        <div style={{ fontSize: '0.74rem', marginTop: '0.15rem' }}>
          {links.length === 0 ? <span data-testid="sst-no-setup">{NO_SETUP_YET}</span> : links.map((k) => (
            <span key={k.rule} style={{ marginRight: '0.6rem' }}>
              {SETUP_ROW_WORD}: {k.anchor ? <a href={`#${k.anchor}`}>{k.title}</a> : k.title}
              {k.state ? ` · ${STATE_WORDS[k.state]}` : ' · not shown with these filters'}
            </span>
          ))}
        </div>
      )}
      {!pool && also.length > 0 && <div style={{ fontSize: '0.7rem', opacity: 0.75, marginTop: '0.1rem' }}>Also in: {also.join(' · ')}</div>}
      {!pool && history && (
        <details data-testid="sst-prior" style={{ fontSize: '0.7rem', opacity: 0.8, marginTop: '0.1rem' }}>
          <summary style={{ cursor: 'pointer' }}>{history}</summary>
          <ul className="mono" style={{ margin: '0.15rem 0 0', paddingLeft: '1rem', overflowWrap: 'anywhere' }}>
            {priorLines(row).map((t, i) => <li key={i}>{t}</li>)}
          </ul>
          <div style={{ opacity: 0.8 }}>{PRIOR_NOTE}</div>
        </details>
      )}
      {chart && <RuleChart row={row} />}
      {open && (
        <ul className="mono" style={{ margin: '0.3rem 0 0', paddingLeft: '1rem', fontSize: '0.7rem', maxHeight: 320, overflow: 'auto' }}>
          {row.rule_ref && <li>rule: {row.rule_ref}</li>}
          {row.cross?.state && <li>cross: {row.cross.state}{row.cross.first_cross ? ` · first close above ${row.cross.first_cross}` : ''}</li>}
          {factLines(row.facts).map((f, i) => <li key={i}>{f}</li>)}
        </ul>
      )}
    </div>
  );
}
