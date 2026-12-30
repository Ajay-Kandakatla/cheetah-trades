/* 📐 SEPA Short Term — section 5, Broken Trend Recovery (spec sepa_short_term v2.1 §1.7; BT spec §2).
 * Small, closed by default, last. Rows are `pool`: never Watch, Ready or Buy-ready. Wording as served (BT §2).
 * - The fixed line "A reclaim is not a setup. It needs a pivot and a stop." always shows.
 * - The fast average is labelled ours (experimental), never a Minervini rule; the number is read from the rules.
 * - RS is printed and sorted on (served order); RS 70 is not applied here.
 * - Reclaim-window and origin-window chips (W, L) come from the served `by_chip` keys; opening values from the row.
 * - No pivot or stop in the closed row (all levels sit in the tap-open facts, titled "Base levels, not an entry").
 * - The ticker opens the strict list's SEPA detail page (`SstSymbolLink`, his ask 2026-12-24); no order or alert
 *   control. A name reaches Ready only through its own row in sections 1–3.
 * - Each row has a "chart" toggle [refix 2026-12-25]: the SST-BT chart (35 ours / 50 / 150 / 200, his picks) loads
 *   only on the tap (`./SstChartToggle`). */
import { useMemo, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { SstChartToggle, SstRuleChartPanel } from './SstChartToggle';
import {
  BT_ANY, BT_EITHER, CHIP_NOTE, NO_SETUP_YET, SETUP_ROW_WORD, SST_DETAIL_BACK, STATE_WORDS, UNKNOWN_WORD,
  btAverages, btChips, btGroups, btPassedOptions, factLines, oursLine, setupLinks, sstDetailHref, sstDetailLabel,
  type SstReply, type SstRow, type SstRules, type SstSection,
} from '../lib/sepaShortTerm';
import { NAV_SOURCES, sourceKeyAt, withSource } from '../lib/navSource';
import { isTickerSymbol } from '../lib/tickerSymbol';

/** The ticker as a link to the SAME SEPA detail the strict 8/8 list opens (`/sepa/:symbol`, router state for the
 * "← Back to SEPA Short Term" button, as pages/Sepa.tsx passes `{ from, label }`). A real anchor: Tab focuses it,
 * Enter opens it, Cmd/Ctrl/middle-click opens a new tab. Only the symbol links; the rule, state and chips do not.
 * Shared by the pattern rows (SepaShortTerm.tsx) and the Broken Trend rows; lives here so neither file imports the
 * other in a loop.
 * 2026-12-26: the way back is the view the link is ON (it is used by Antonacci too, whose back button went to SEPA Short
 * Term), and it rides in the URL as well, so a new tab comes back to the same view. A value that is not a ticker is
 * printed, never linked. */
export function SstSymbolLink({ symbol }: { symbol: string }) {
  const { pathname, search } = useLocation();
  if (!isTickerSymbol(symbol)) return <strong className="mono">{symbol}</strong>;
  const key = sourceKeyAt(pathname, search);
  const to = key ? withSource(sstDetailHref(symbol), key, search) : sstDetailHref(symbol);
  const back = key ? { from: pathname + search, label: NAV_SOURCES[key].label } : SST_DETAIL_BACK;
  return (
    <Link to={to} state={back} className="sst-sym-link" data-testid="sst-detail-link"
          aria-label={sstDetailLabel(symbol)} title={sstDetailLabel(symbol)}
          style={{ color: 'inherit', textDecoration: 'underline', textUnderlineOffset: 2, overflowWrap: 'anywhere' }}>
      <strong className="mono">{symbol}</strong>
    </Link>
  );
}

type Props = { section: SstSection; reply: SstReply; rules: SstRules | null };

const chipStyle = (on: boolean) => ({
  padding: '2px 8px', fontSize: '0.72rem', borderRadius: 10, cursor: 'pointer',
  border: '1px solid var(--hairline,#2a2a2a)', background: on ? 'var(--gold-faint, rgba(201,162,39,0.14))' : 'transparent',
  color: on ? 'var(--gold, #c9a227)' : 'var(--cm-slate, #94a3b8)', fontWeight: on ? 700 : 400,
});

export function BrokenTrendSection({ section, reply, rules }: Props) {
  const rows = section.pool;
  const chips = useMemo(() => btChips(rows), [rows]);
  const avgs = useMemo(() => btAverages(rows), [rows]);
  const passedOpts = useMemo(() => btPassedOptions(rows), [rows]);
  const [open, setOpen] = useState(false);
  const [w, setW] = useState<string | null>(chips.wOpen);
  const [l, setL] = useState<string | null>(chips.lOpen);
  const [avg, setAvg] = useState<string>(BT_EITHER);
  const [minPassed, setMinPassed] = useState<string>(BT_ANY);
  const res = useMemo(() => btGroups(rows, w, l, avg, minPassed), [rows, w, l, avg, minPassed]);
  const notSetup = section.line || rows.find((r) => r.not_a_setup)?.not_a_setup || '';

  return (
    <section className="sst-section sst-section--bt" data-testid="sst-section-5" style={{ marginTop: '1rem' }}>
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} data-testid="sst-bt-toggle"
              style={{ background: 'transparent', border: 'none', color: 'inherit', cursor: 'pointer', padding: 0, textAlign: 'left' }}>
        <h3 style={{ margin: 0, fontSize: '1rem' }}>{open ? '▾' : '▸'} {section.title} <span style={{ fontWeight: 400, fontSize: '0.78rem', opacity: 0.8 }}>· research only · {STATE_WORDS.pool}</span></h3>
      </button>
      <div data-testid="sst-bt-not-setup" style={{ fontSize: '0.8rem', marginTop: '0.2rem' }}><b>{notSetup}</b></div>
      <div data-testid="sst-bt-ours" style={{ fontSize: '0.76rem', opacity: 0.85 }}>{oursLine(rules)}</div>
      {section.count_line && <div className="mono" style={{ fontSize: '0.72rem', opacity: 0.8 }}>{section.count_line}</div>}
      {open && (
        <div style={{ marginTop: '0.5rem' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem 0.8rem', alignItems: 'center', fontSize: '0.74rem' }}>
            {chips.w.length > 0 && (
              <span role="group" aria-label="reclaimed within (sessions)">
                Reclaimed within{' '}
                {chips.w.map((x) => <button key={x} type="button" aria-pressed={w === x} onClick={() => setW(x)} style={chipStyle(w === x)}>{x}</button>)}
                {' '}sessions
              </span>
            )}
            {chips.l.length > 0 && (
              <span role="group" aria-label="Stage 3/4 within (sessions)">
                Stage 3/4 within{' '}
                {chips.l.map((x) => <button key={x} type="button" aria-pressed={l === x} onClick={() => setL(x)} style={chipStyle(l === x)}>{x}</button>)}
                {' '}sessions
              </span>
            )}
            {avgs.length > 0 && (
              <label>
                Average{' '}
                <select value={avg} onChange={(e) => setAvg(e.target.value)} data-testid="sst-bt-avg">
                  <option value={BT_EITHER}>{BT_EITHER}</option>
                  {avgs.map((a) => <option key={a} value={a}>{a}-day SMA</option>)}
                </select>
              </label>
            )}
            {passedOpts.length > 0 && (
              <label>
                Template{' '}
                <select value={minPassed} onChange={(e) => setMinPassed(e.target.value)} data-testid="sst-bt-passed">
                  <option value={BT_ANY}>{BT_ANY}</option>
                  {passedOpts.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </label>
            )}
          </div>
          <div style={{ fontSize: '0.7rem', opacity: 0.7, marginTop: '0.2rem' }}>
            {CHIP_NOTE}{res.notListed > 0 ? ` Not listed at these chips: ${res.notListed}.` : ''}{res.filtered > 0 ? ` Left out by the two controls: ${res.filtered}.` : ''}
          </div>
          {res.groups.length === 0 && <div style={{ marginTop: '0.4rem', fontSize: '0.8rem' }}>No names at these chips.</div>}
          {res.groups.map((g) => (
            <div key={g.code} data-testid={`sst-bt-group-${g.code}`} style={{ marginTop: '0.6rem' }}>
              <div style={{ fontWeight: 700, fontSize: '0.86rem' }}>{g.title} <span className="mono" style={{ opacity: 0.6 }}>({g.rows.length})</span></div>
              {g.text && <div style={{ fontSize: '0.76rem', opacity: 0.85 }}>{g.text}</div>}
              <div style={{ display: 'grid', gap: '0.35rem', marginTop: '0.3rem' }}>
                {g.rows.map((r) => <BtRow key={r.symbol} row={r} reply={reply} rules={rules} />)}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function BtRow({ row, reply, rules }: { row: SstRow; reply: SstReply; rules: SstRules | null }) {
  const [open, setOpen] = useState(false);
  const [chart, setChart] = useState(false);
  const links = setupLinks(row, reply, rules);
  const stageNow = (row.facts as any)?.stage?.now;
  const stage = stageNow && stageNow.value != null ? String(stageNow.value) : `${UNKNOWN_WORD}${stageNow?.reason ? ` (${stageNow.reason})` : ''}`;
  return (
    <div className="sst-row sst-row--pool" data-testid={`sst-bt-row-${row.symbol}`} data-state={row.state}
         style={{ minWidth: 0, maxWidth: '100%', overflowWrap: 'anywhere', border: '1px solid var(--hairline,#2a2a2a)', borderRadius: 6, padding: '0.35rem 0.5rem', fontSize: '0.78rem' }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.3rem 0.7rem', alignItems: 'baseline' }}>
        <SstSymbolLink symbol={row.symbol} />
        {row.which && <span>{row.which}</span>}
        <span>RS {row.rs ?? UNKNOWN_WORD}</span>
        <span>Stage {stage}</span>
        {(row.tags ?? []).map((t) => <span key={t} className="sepa-tag sepa-tag-muted" style={{ fontSize: '0.68rem' }}>{t}</span>)}
        <span style={{ marginLeft: 'auto' }}><SstChartToggle open={chart} onToggle={() => setChart((o) => !o)} symbol={row.symbol} /></span>
        <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}
                style={{ background: 'transparent', border: 'none', color: 'var(--cm-slate, #94a3b8)', cursor: 'pointer', fontSize: '0.72rem' }}>
          {open ? 'less ▴' : 'details ▾'}
        </button>
      </div>
      <div style={{ fontSize: '0.74rem', marginTop: '0.15rem' }}>
        {links.length === 0
          ? <span data-testid="sst-no-setup">{NO_SETUP_YET}</span>
          : links.map((k) => (
            <span key={k.rule} style={{ marginRight: '0.6rem' }}>
              {SETUP_ROW_WORD}: {k.anchor ? <a href={`#${k.anchor}`}>{k.title}</a> : k.title}
              {k.state ? ` · ${STATE_WORDS[k.state]}` : ' · not shown with these filters'}
            </span>
          ))}
      </div>
      {chart && <SstRuleChartPanel rule={row.rule} symbol={row.symbol} />}
      {open && (
        <ul className="mono" data-testid="sst-bt-facts" style={{ margin: '0.3rem 0 0', paddingLeft: '1rem', fontSize: '0.7rem', maxHeight: 320, overflow: 'auto' }}>
          {factLines(row.facts).map((f, i) => <li key={i}>{f}</li>)}
        </ul>
      )}
    </div>
  );
}
