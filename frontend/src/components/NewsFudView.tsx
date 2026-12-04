/* 🧾 NewsFudView — the FUD check reports inside the 📰 News tab (2026-12-04, spec §3.5).
 *
 * Ajay 2026-12-04 03:30 ET: "Push this to our app and share the link with me on the app.. I wanna check it out the
 * new time to time on the app"
 *
 * Each report is one run of the News FUD check (a Claude workflow outside the app): claim by claim FUD … REAL labels,
 * sources, bull / bear, the exposed stocks and their volume against their own 20-session average. Loaded as written —
 * this view types no number and re-reads nothing. Two fetches:
 *   1. GET /chart-maps/news/fud — the list, on mount and on 🔄 (each answer bumps `listSeq`);
 *   2. GET /chart-maps/news/fud/{run_id} — the picked report, keyed on [runId, listSeq] so 🔄 reloads it too; a late
 *      answer for another run is dropped (critique C10).
 * Every served value reaches the DOM through nfText / nfFmtX / nfFmtPct / nfLabelText / nfStrList, every markdown
 * string through nfMd into <MarkdownLite rich />; a report body that still fails to draw trips NfBoundary and the
 * picker stays usable (critique C3). The list answers 404 to any account that may not read it → "Not available."
 *
 * Label chips never use green / red (on this tab those mean bullish / bearish); volume is never toned. Gates nothing,
 * pushes nothing, sizes nothing. Not advice. */
import { Component, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API } from '../lib/apiBase';
import { MarkdownLite } from '../lib/markdownLite';
import { GgFoldBody, GgFoldToggle } from './GgFold';
import {
  NEWS_RUN_PARAM, NF_FOLD_KEY, NF_LIST_PATH, NF_UNAVAILABLE, NF_VOL_NO_STAMP, NF_VOL_PCT_KEYS,
  newsRunParams, nfAsofLine, nfDirGlyph, nfDirKind, nfLabelText, nfLabelTone, nfMd, nfObj, nfOddCells, nfPctTone,
  nfPickRun, nfRows, nfText, nfVolCell, nfVolCols, nfVolGroups, nfVolStamp,
  type NfList,
} from '../lib/newsFud';
import '../styles/newsFud.css';

type ListState =
  | { kind: 'loading' }
  | { kind: 'unavailable' }
  | { kind: 'error'; err: string }
  | { kind: 'ok'; data: NfList };

type Stored = { runId: string; data: unknown; err: null } | { runId: string; data: null; err: string };

/** Keeps the picker alive when one report cannot be drawn. Sends nothing anywhere. */
class NfBoundary extends Component<{ children?: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return (
        <p className="nt-error" data-testid="nf-report-crash">
          This report could not be drawn. Pick another one above.
        </p>
      );
    }
    return this.props.children ?? null;
  }
}

function Md({ text, testid }: { text: string; testid?: string }) {
  return (
    <div className="nf-md" data-testid={testid}>
      <MarkdownLite rich text={text} />
    </div>
  );
}

const hasMd = (s: string) => s.trim() !== '';

function Section({ k, title, open, onToggle, children }: {
  k: string; title: string; open: boolean; onToggle: (k: string) => void; children: ReactNode;
}) {
  return (
    <section className="nt-section nf-section" data-testid={`nf-section-${k}`}>
      <button type="button" className="nf-sec-toggle" data-testid={`nf-toggle-${k}`} aria-expanded={open}
              onClick={() => onToggle(k)}>
        {title}
      </button>
      {open ? <div className="nf-sec-body" data-testid={`nf-body-${k}`}>{children}</div> : null}
    </section>
  );
}

function ClaimRow({ c, idx }: { c: Record<string, unknown>; idx: number }) {
  const [open, setOpen] = useState(false);
  const id = nfText(c.id);
  const tone = nfLabelTone(c.label);
  const exposed = Array.isArray(c.exposed) ? c.exposed.map(nfObj).filter((e) => Object.keys(e).length) : [];
  const verdict = typeof c.verdict === 'string' && c.verdict.trim() !== '' ? nfText(c.verdict.replace(/_/g, ' ')) : null;
  return (
    <div className="nf-claim" data-testid={`nf-claim-${id}`} data-idx={idx}>
      <button type="button" className="nf-claim__head" data-testid={`nf-claim-toggle-${id}`} aria-expanded={open}
              onClick={() => setOpen((o) => !o)}>
        <span className={`nf-label nf-label--${tone}`} data-testid={`nf-claim-label-${id}`}>{nfLabelText(c.label)}</span>
        {' '}<span className="nf-claim__id">{id}</span>
        {' '}<span className="nf-claim__title">{nfText(c.title)}</span>
        {verdict !== null ? (
          <>{' '}<span className="nt-muted nf-claim__verdict" data-testid={`nf-claim-verdict-${id}`}>{verdict}</span></>
        ) : null}
      </button>
      {exposed.length ? (
        <div className="nf-chips" data-testid={`nf-claim-exposed-${id}`}>
          {exposed.map((e, i) => {
            const sym = nfText(e.symbol);
            const glyph = nfDirGlyph(e.direction);
            return (
              <span key={`${sym}-${i}`} className={`nf-chip nf-chip--${nfDirKind(e.direction)}`}
                    data-testid={`nf-chip-${id}-${sym}`} title={`${nfText(e.direction)} — ${nfText(e.mechanism)}`}>
                {glyph ? `${sym} ${glyph}` : sym}
              </span>
            );
          })}
        </div>
      ) : null}
      {open ? (
        <div className="nf-claim__body" data-testid={`nf-claim-body-${id}`}>
          <MarkdownLite rich text={nfMd(c.md)} />
        </div>
      ) : null}
      {c.cut === true ? (
        <p className="nt-muted" data-testid={`nf-claim-cut-${id}`}>cut — the full text is in the report file</p>
      ) : null}
    </div>
  );
}

const VOL_ALL = 'all';

function VolumeBody({ volume }: { volume: Record<string, unknown> }) {
  const [group, setGroup] = useState<string>(VOL_ALL);
  const [perStock, setPerStock] = useState(false);
  const rows = useMemo(() => (Array.isArray(volume.rows) ? volume.rows.map(nfObj) : []), [volume.rows]);
  const cols = nfVolCols(rows);
  const groups = nfVolGroups(rows);
  const shown = group === VOL_ALL ? rows : rows.filter((r) => r.group === group);
  const odd = nfOddCells(rows);
  const stamp = nfVolStamp(volume);
  const intro = nfMd(volume.intro_md);
  const legend = nfMd(volume.legend_md);
  const groupsMd = nfMd(volume.groups_md);
  const perStockMd = nfMd(volume.per_stock_md);
  return (
    <>
      <p className="nt-muted" data-testid="nf-vol-asof">{stamp ?? NF_VOL_NO_STAMP}</p>
      {hasMd(intro) ? <Md text={intro} testid="nf-vol-intro" /> : null}
      {rows.length ? (
        <>
          {groups.length ? (
            <div className="nt-chips" role="group" aria-label="Volume group">
              {[VOL_ALL, ...groups].map((g) => (
                <button key={g} type="button" data-testid={`nf-vol-group-${g}`}
                        className={'nt-chip' + (group === g ? ' is-on' : '')} aria-pressed={group === g}
                        onClick={() => setGroup(g)}>
                  {g === VOL_ALL ? 'All' : g}
                </button>
              ))}
            </div>
          ) : null}
          <div className="nt-scroll">
            <table className="nt-table nf-vol-table" data-testid="nf-vol-table">
              <thead>
                <tr>{cols.map(([k, label]) => <th key={k}>{label}</th>)}</tr>
              </thead>
              <tbody>
                {shown.map((r, i) => (
                  <tr key={i} data-testid={`nf-vol-row-${i}`}>
                    {cols.map(([k]) => {
                      const pct = NF_VOL_PCT_KEYS.includes(k);
                      const tone = pct ? nfPctTone(r[k]) : '';
                      const num = k !== 'symbol' && k !== 'group' && k !== 'word';
                      const cls = [num ? 'nt-num' : '', tone ? `nt-word--${tone}` : ''].filter(Boolean).join(' ');
                      return <td key={k} className={cls || undefined}>{nfVolCell(k, r[k])}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
      {odd > 0 ? (
        <p className="nt-muted" data-testid="nf-vol-odd">
          {odd} cells in this run are not a number or a word and show as —.
        </p>
      ) : null}
      {hasMd(legend) ? <Md text={legend} testid="nf-vol-legend" /> : null}
      {hasMd(groupsMd) ? <Md text={groupsMd} testid="nf-vol-groups" /> : null}
      {hasMd(perStockMd) ? (
        <div className="nf-perstock">
          <button type="button" className="nf-sec-toggle" data-testid="nf-toggle-perstock" aria-expanded={perStock}
                  onClick={() => setPerStock((o) => !o)}>
            Per stock, per claim
          </button>
          {perStock ? <Md text={perStockMd} testid="nf-body-perstock" /> : null}
        </div>
      ) : null}
    </>
  );
}

function ReportBody({ report, note }: { report: unknown; note: unknown }) {
  const [open, setOpen] = useState<Set<string>>(() => new Set(['answer']));
  const toggle = (k: string) => setOpen((prev) => {
    const next = new Set(prev);
    if (next.has(k)) next.delete(k); else next.add(k);
    return next;
  });
  const r = nfObj(report);
  const day = nfObj(r.day);
  const volume = nfObj(day.volume);
  const counts = Object.entries(nfObj(r.label_counts));
  const claims = Array.isArray(r.claims) ? r.claims.map(nfObj).filter((c) => Object.keys(c).length) : [];
  const preamble = nfMd(day.preamble_md);
  const answer = nfMd(day.answer_md);
  const mstr = nfMd(day.mstr_md);
  const dropped = nfMd(day.dropped_md);
  const caveats = nfMd(day.caveats_md);
  const volRows = Array.isArray(volume.rows) ? volume.rows : [];
  const volShown = volRows.length > 0
    || [volume.intro_md, volume.legend_md, volume.groups_md, volume.per_stock_md].some((v) => hasMd(nfMd(v)));
  const noteText = typeof note === 'string' && note.trim() !== '' ? nfText(note) : null;
  return (
    <>
      <h3 className="nt-head" data-testid="nf-title">{nfText(r.title)}</h3>
      <p className="nt-muted" data-testid="nf-asof">{nfAsofLine(r)}</p>
      <GgFoldBody k={NF_FOLD_KEY} id="nf-fold-body" testid="nf-fold-body">
        {noteText !== null ? <p className="nt-muted" data-testid="nf-note">{noteText}</p> : null}
        {hasMd(preamble) ? <Md text={preamble} testid="nf-preamble" /> : null}
      </GgFoldBody>
      {counts.length ? (
        <div className="nf-counts" data-testid="nf-counts">
          {counts.map(([label, n]) => (
            <span key={label} className={`nf-label nf-label--${nfLabelTone(label)}`} data-testid={`nf-count-${label}`}>
              {nfLabelText(label)} · {nfText(n)}
            </span>
          ))}
        </div>
      ) : null}
      {hasMd(answer) ? (
        <Section k="answer" title="The answer" open={open.has('answer')} onToggle={toggle}>
          <MarkdownLite rich text={answer} />
        </Section>
      ) : null}
      <section className="nt-section nf-section" data-testid="nf-section-claims">
        <h4 className="nf-sec-head">Claims</h4>
        {claims.length === 0 ? (
          <p className="nt-empty" data-testid="nf-claims-empty">No claims in this report.</p>
        ) : (
          claims.map((c, i) => <ClaimRow key={`${nfText(c.id)}-${i}`} c={c} idx={i} />)
        )}
      </section>
      {volShown ? (
        <Section k="volume" title={'\u{1F4CA} Volume'} open={open.has('volume')} onToggle={toggle}>
          <VolumeBody volume={volume} />
        </Section>
      ) : null}
      {hasMd(mstr) ? (
        <Section k="mstr" title="MSTR" open={open.has('mstr')} onToggle={toggle}>
          <MarkdownLite rich text={mstr} />
        </Section>
      ) : null}
      {hasMd(dropped) ? (
        <Section k="dropped" title="Dropped / merged" open={open.has('dropped')} onToggle={toggle}>
          <MarkdownLite rich text={dropped} />
        </Section>
      ) : null}
      {hasMd(caveats) ? (
        <Section k="caveats" title="Caveats" open={open.has('caveats')} onToggle={toggle}>
          <MarkdownLite rich text={caveats} />
        </Section>
      ) : null}
    </>
  );
}

export default function NewsFudView() {
  const [params, setParams] = useSearchParams();
  const [tick, setTick] = useState(0);
  const [list, setList] = useState<ListState>({ kind: 'loading' });
  const [listSeq, setListSeq] = useState(0);
  const [stored, setStored] = useState<Stored | null>(null);

  useEffect(() => {
    let alive = true;
    // One answer = the new list AND the bump, in the same tick (one batch): the report effect then runs once.
    const land = (next: ListState) => {
      if (!alive) return;
      setList(next);
      setListSeq((n) => n + 1);
    };
    fetch(`${API}${NF_LIST_PATH}`, { credentials: 'include', cache: 'no-store' })
      .then(async (r) => {
        if (r.status === 404) {
          land({ kind: 'unavailable' });
          return;
        }
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const d = await r.json();
        land({ kind: 'ok', data: (d && typeof d === 'object' && !Array.isArray(d)) ? d : {} });
      })
      .catch((e) => { land({ kind: 'error', err: String(e?.message ?? e) }); });
    return () => { alive = false; };
  }, [tick]);

  const rows = list.kind === 'ok' ? nfRows(list.data.reports) : [];
  const runParam = params.get(NEWS_RUN_PARAM);
  const { runId, missing } = nfPickRun(rows, runParam);
  const newestId = rows.length ? (rows[0].run_id as string) : null;

  useEffect(() => {
    if (!runId) return;
    let alive = true;
    fetch(`${API}${NF_LIST_PATH}/${encodeURIComponent(runId)}`, { credentials: 'include', cache: 'no-store' })
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const d = await r.json();
        if (alive) setStored({ runId, data: d, err: null });
      })
      .catch((e) => { if (alive) setStored({ runId, data: null, err: String(e?.message ?? e) }); });
    return () => { alive = false; };
  }, [runId, listSeq]);

  if (list.kind === 'loading') {
    return (
      <div className="nf-view" data-testid="news-fud-view">
        <p className="nt-muted" data-testid="nf-loading">Loading the FUD check…</p>
      </div>
    );
  }
  if (list.kind === 'unavailable') {
    return (
      <div className="nf-view" data-testid="news-fud-view">
        <p className="nt-muted" data-testid="nf-unavailable">{NF_UNAVAILABLE}</p>
      </div>
    );
  }

  const refresh = (
    <button type="button" className="nt-chip nf-refresh" data-testid="nf-refresh" title="Reload" aria-label="Reload"
            onClick={() => setTick((n) => n + 1)}>
      {'\u{1F504}'}
    </button>
  );

  if (list.kind === 'error') {
    return (
      <div className="nf-view" data-testid="news-fud-view">
        <div className="nf-head">{refresh}</div>
        <p className="nt-error" data-testid="nf-error">Could not load the FUD check — {list.err}</p>
      </div>
    );
  }

  const data = list.data;
  const shownStored = stored && runId && stored.runId === runId ? stored : null;
  const onPick = (id: string) => setParams((prev) => newsRunParams(prev, id, newestId), { replace: true });

  return (
    <div className="nf-view" data-testid="news-fud-view">
      <div className="nf-head">
        {rows.length ? (
          <select data-testid="nf-picker" aria-label="Report" value={runId ?? ''}
                  onChange={(e) => onPick(e.target.value)}>
            {rows.map((r) => (
              <option key={r.run_id as string} value={r.run_id as string}>
                {`${nfText(r.run_id)} · ${nfText(r.n_claims)} claims`}
              </option>
            ))}
          </select>
        ) : null}
        {refresh}
        <GgFoldToggle k={NF_FOLD_KEY} testid="nf-fold-toggle" controls="nf-fold-body" />
      </div>
      {data.ok === false ? (
        <p className="nt-reason" data-testid="nf-reason">{nfText(data.reason)}</p>
      ) : null}
      {data.ok !== false && rows.length === 0 ? (
        <p className="nt-empty" data-testid="nf-empty">No FUD check reports loaded yet.</p>
      ) : null}
      {missing ? (
        <p className="nt-muted" data-testid="nf-run-missing">
          Report {nfText(runParam)} is not loaded — showing the newest.
        </p>
      ) : null}
      {runId ? (
        <NfBoundary key={`${runId}:${listSeq}`}>
          {shownStored === null ? (
            <p className="nt-muted" data-testid="nf-report-loading">Loading the report…</p>
          ) : shownStored.err !== null ? (
            <p className="nt-error" data-testid="nf-report-error">
              Could not load report {nfText(runId)} — {shownStored.err}
            </p>
          ) : (
            <ReportBody report={shownStored.data} note={data.note} />
          )}
        </NfBoundary>
      ) : null}
    </div>
  );
}
