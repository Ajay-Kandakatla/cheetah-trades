/* 🥇 Luk · ⤵️ Undercut subtab (2026-12-30, undercut tab spec §3.7). Ajay via Dot: "build a distinct UNDERCUT subtab within LUK,
 * deep-linkable, using the same existing engine, not a new poller … no trading actions."
 * OBSERVATION ONLY, unmeasured. One read-only GET per (list, full, focus), asked again on the served seconds after each answer
 * and not while the tab is hidden. It writes nothing and rings nothing. Every state, level, price and rank is the server's; a
 * missing one is said. A Luk A+ has its own dated line: it never says the level was reclaimed.
 * A Mediocre name that does not pass the served check stays out of the first view, counted, one tap away; a check that is not
 * known hides nobody. Where a sector's stored tier and its 5-session rank disagree, the served words say so, in plain ink.
 * Amber = undercut and not back above, a stale name, or a read that failed. All else is neutral. */
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ExpandButton } from './ExpandButton';
import { SymbolLink } from './SymbolLink';
import { API } from '../lib/apiBase';
import { FOCUS_PARAM, parseFocus } from '../lib/growthArrivals';
import { lukHref } from '../lib/luk';
import {
  LUK_UC_AFTER, LUK_UC_SUBS, UC_STATE_WORD, parseSectorUndercuts, sectorUndercutsUrl, ucHeld, ucHeldButton, ucHeldHead, ucLegs, ucNames, ucNoSteps,
  ucPts, ucSorted, ucSortText,
  type UcAsk, type UcGroup, type UcPayload, type UcRow, type UcScope, type UcSector, type UcSort, type UcState,
} from '../lib/lukSectorUndercuts';
import '../styles/lukSectorUndercuts.css';

const NOT_KNOWN = 'not known';
const INDEX = 'QQQ';

/** A sentence that names the index: that word opens its SEPA page, as every ticker does. */
function Said({ t }: { t: string }) {
  return <>{t.split(/\b(QQQ)\b/).map((p, i) => (p === INDEX ? <SymbolLink key={i} symbol={INDEX} className="lsu-in" /> : p))}</>;
}
const Line = ({ t, id, tone = 'muted' }: { t: string | null; id: string; tone?: 'muted' | 'plain' | 'warn' }) => (
  t ? <p className={`lsu-line lsu-${tone}`} data-testid={`lsu-${id}`} role={tone === 'warn' ? 'status' : undefined}><Said t={t} /></p> : null
);
const Chip = ({ s }: { s: UcState }) => <span className="lsu-state" data-state={s}>{UC_STATE_WORD[s]}</span>;

function Cell({ k, id, className, children }: { k: ReactNode; id: string; className?: string; children: ReactNode }) {
  return <div className={className ? `lsu-cell ${className}` : 'lsu-cell'} data-cell={id}><span className="lsu-k">{k}</span>{children}</div>;
}
/** One served fact and its small print; a missing fact is said. */
const Fact = ({ t, sub, none = NOT_KNOWN }: { t: string | null; sub?: (string | null | undefined)[]; none?: string }) => (
  <>
    <span className={t ? 'lsu-v' : 'lsu-v lsu-muted'}>{t ?? none}</span>
    {(sub ?? []).filter(Boolean).map((s) => <span key={s} className="lsu-sub">{s}</span>)}
  </>
);
const Points = ({ r, of, name }: { r: UcRow; of: 'vs_qqq' | 'vs_sector'; name: string }) => (
  r.rs.length
    ? <span className="lsu-pts" role="group" aria-label={name}>{r.rs.map((l) => <span key={l.n}><span className="lsu-muted">{l.n}d</span> {ucPts(l[of])}</span>)}</span>
    : <span className="lsu-v lsu-muted">{NOT_KNOWN}</span>
);
const Trend = ({ r }: { r: UcRow }) => (
  <>
    <span className={r.trend?.text ? 'lsu-v' : 'lsu-v lsu-muted'}>{r.trend?.text ?? NOT_KNOWN}</span>
    {r.trend?.warn ? <span className="lsu-chip" data-chip="ema">{r.trend.warn}</span> : null}
  </>
);
const Room = ({ r }: { r: UcRow }) => <Fact t={r.room?.text ?? null} sub={r.room?.text ? [] : [r.room?.why]} />;
const vsIndex = <>vs <SymbolLink symbol={INDEX} className="lsu-in" /></>;

/** What a missing undercut or reclaim means: a fact the state itself carries, else not known. */
const noneFor = (s: UcState, what: 'under' | 'back'): string => (
  s === 'approaching' ? 'not undercut yet' : s === 'undercut' && what === 'back' ? 'not back above' : NOT_KNOWN
);

function More({ r, sector, noSteps }: { r: UcRow; sector: UcSector | null; noSteps: string }) {
  const facts: [string, ReactNode, string?][] = [
    ['Why here', r.why_text ? <Said t={r.why_text} /> : NOT_KNOWN],
    ['Points over the index', <Points r={r} of="vs_qqq" name={`Points over ${INDEX}, by sessions`} />, 'lsu-phone'],
    ['Points over its sector', <Points r={r} of="vs_sector" name="Points over its sector, by sessions" />],
    ['Trend', <Trend r={r} />, 'lsu-phone'],
    ['Room', <Room r={r} />, 'lsu-phone'],
    ['Sector rank', sector?.rank_text ?? 'not stored'],
    ['Group', r.industry_text ?? NOT_KNOWN],
    ['Own tier', r.own_tier_text ?? NOT_KNOWN],
    ...(r.gate?.pass === true ? [['Mediocre check', <Said t={r.gate.text} />] as [string, ReactNode]] : []),
    ['Daily 9 / 21 / 50 EMA', r.daily_text ?? NOT_KNOWN],
    ['Weekly 9 / 21 / 50 EMA', r.weekly_text ?? NOT_KNOWN],
    ['Daily spread', r.spread_text ?? NOT_KNOWN],
    ['Volume against 20 days', r.rvol_text ?? NOT_KNOWN],
  ];
  if (r.others.length) facts.push(['Other levels', r.others.map((o) => <span key={o} className="lsu-sub">{o}</span>)]);
  if (r.rr_text) facts.push(['Room and risk', r.rr_text]);
  if (r.chase_text) facts.push(['Off the low', r.chase_text]);
  facts.push(['1-minute steps', r.today_steps.length ? r.today_steps.map((s) => <span key={s} className="lsu-sub">{s}</span>) : noSteps]);
  return (
    <details className="lsu-more" data-testid={`lsu-more-${r.symbol}`}>
      <summary aria-label={`${r.symbol}: more`}>More</summary>
      <dl className="lsu-facts">
        {facts.map(([k, v, cls]) => <div key={k} className={cls}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
      {r.research ? (
        <div className="lsu-research" data-testid={`lsu-research-${r.symbol}`}>
          <p className="lsu-line lsu-strong">{r.research.title}</p>
          <p className="lsu-line">{r.research.ob_text ?? r.research.why ?? NOT_KNOWN}</p>
        </div>
      ) : null}
    </details>
  );
}

function Row({ r, state, focus, sector, noSteps }: { r: UcRow; state: UcState; focus: boolean; sector: UcSector | null; noSteps: string }) {
  const ap = r.aplus.length > 0;
  return (
    <li className="lsu-row" data-testid={`lsu-row-${r.symbol}`} data-state={state} data-aplus={ap ? 'yes' : undefined} data-focus={focus ? 'yes' : undefined}>
      <div className="lsu-grid">
        <div className="lsu-tick">
          <span className="lsu-tick-line">
            <span className="lsu-sym"><SymbolLink symbol={r.symbol} tap testid={`lsu-link-${r.symbol}`} /></span>
            <ExpandButton symbol={r.symbol} tf="1D" from="luk_undercut" />
          </span>
          <span className="lsu-sub">{[r.sector ?? 'sector not known', r.sector_tier_text ?? 'tier not known', sector?.differs === true ? sector.differs_rank_text : null].filter(Boolean).join(' · ')}</span>
        </div>
        {ap ? (
          <div className="lsu-ap" data-testid={`lsu-aplus-${r.symbol}`}>
            {r.aplus.map((a) => (
              <p key={a.text} className="lsu-line">
                <span className="lsu-strong">Luk A+</span> {a.text}{a.outcome_text && !a.text.includes(a.outcome_text) ? ` · ${a.outcome_text}` : ''}
              </p>
            ))}
            <p className="lsu-line lsu-strong">On daily closes:</p>
          </div>
        ) : null}
        {r.level || !r.level_why ? (
          <>
            <Cell k="Level" id="level">
              <Fact t={r.level ? [r.level.label, r.level.text ?? NOT_KNOWN].join(' ') : null} sub={[r.level?.known_text, r.level?.dist_text]} />
            </Cell>
            <Cell k="Undercut" id="undercut"><Fact t={r.undercut_text} none={noneFor(state, 'under')} /></Cell>
            <Cell k="Back above" id="reclaim">
              <Fact t={r.reclaim_text} none={noneFor(state, 'back')} sub={[r.fail_text, r.failed_before_text]} />
            </Cell>
          </>
        ) : <Cell k="Level" id="why" className="lsu-why"><Fact t={r.level_why} sub={[r.fail_text]} /></Cell>}
        <Cell k="Stored price" id="last">
          <Fact t={r.last?.text ?? null} sub={r.last?.text ? [r.last.at_text ?? 'time not known'] : []} />
          {r.last?.age_text ? <span className="lsu-sub lsu-late">{r.last.age_text}</span> : null}
          {r.last?.note ? <span className="lsu-sub lsu-strong">{r.last.note}</span> : null}
        </Cell>
        <Cell k={vsIndex} id="rs" className="lsu-wide lsu-klink"><Points r={r} of="vs_qqq" name={`Points over ${INDEX}, by sessions`} /></Cell>
        <Cell k="Trend" id="trend" className="lsu-wide"><Trend r={r} /></Cell>
        <Cell k="Room" id="room" className="lsu-wide"><Room r={r} /></Cell>
        <Cell k="Risk" id="risk"><Fact t={r.inval_text} sub={[r.risk_text]} /></Cell>
      </div>
      {r.gate && r.gate.pass !== true ? <p className="lsu-line"><span className="lsu-chip" data-chip="gate" data-testid={`lsu-gate-${r.symbol}`}><Said t={r.gate.text} /></span></p> : null}
      {r.chips.length ? <p className="lsu-line">{r.chips.map((c) => <span key={c} className="lsu-chip" data-chip="read">{c}</span>)}</p> : null}
      <More r={r} sector={sector} noSteps={noSteps} />
    </li>
  );
}

const Head = () => (
  <div className="lsu-grid lsu-head">
    <span>Ticker</span><span>Level</span><span>Undercut</span><span>Back above</span><span>Stored price</span><span>{vsIndex}</span><span>Trend</span><span>Room</span><span>Risk</span>
  </div>
);

/** One list under one header. The shown rows and the ones that do not pass are two lists: his order never mixes them. */
const Rows = ({ rows, g, d, by, focus }: { rows: UcRow[]; g: UcGroup; d: UcPayload; by: UcSort; focus: string | null }) => (
  <div className="lsu-scroll">
    <Head />
    <ul className="lsu-rows">
      {ucSorted(rows, by).map((r) => (
        <Row key={r.symbol} r={r} state={g.state} focus={r.symbol === focus} sector={d.sectors.find((s) => s.name === r.sector) ?? null} noSteps={ucNoSteps(d)} />
      ))}
    </ul>
  </div>
);

function Group({ g, d, by, focus, held, onAll }: { g: UcGroup; d: UcPayload; by: UcSort; focus: string | null; held: boolean; onAll: () => void }) {
  const head = <h4 className="lsu-h"><Chip s={g.state} /> {g.label} <span className="lsu-muted">· {ucNames(g.n)}{ucHeldHead(g, held)}</span></h4>;
  const below = held ? g.held_rows : [];
  const more = g.more_n + (held ? g.held_more_n : 0);
  const id = `lsu-group-${g.key}`;
  if (!g.rows.length && !g.stale.length && !below.length) return <div className="lsu-group lsu-none" data-testid={id} data-state={g.state}>{head}</div>;
  return (
    <details className="lsu-group" data-testid={id} data-state={g.state} open={g.open}>
      <summary>{head}</summary>
      {g.rows.length ? <Rows rows={g.rows} g={g} d={d} by={by} focus={focus} /> : null}
      {below.length ? (
        <div className="lsu-held" data-testid={`lsu-held-${g.key}`}>
          <p className="lsu-line lsu-strong">Do not pass the Mediocre check</p>
          <Rows rows={below} g={g} d={d} by={by} focus={focus} />
        </div>
      ) : null}
      {g.stale.length ? (
        <ul className="lsu-rows">
          {g.stale.map((r) => (
            <li key={r.symbol} className="lsu-row" data-testid={`lsu-row-${r.symbol}`} data-state="stale">
              <div className="lsu-tick-line">
                <span className="lsu-sym"><SymbolLink symbol={r.symbol} tap testid={`lsu-link-${r.symbol}`} /></span>
                <ExpandButton symbol={r.symbol} tf="1D" from="luk_undercut" />
                <span className="lsu-muted">{r.sector ?? 'sector not known'}</span>
              </div>
              <p className="lsu-line">{r.reason_text ?? 'reason not known'}</p>
            </li>
          ))}
        </ul>
      ) : null}
      {more > 0 ? <button type="button" className="lsu-btn" data-testid={`lsu-all-${g.key}`} onClick={onAll}>{`Show all · ${more} more`}</button> : null}
    </details>
  );
}

function LeftOut({ d }: { d: UcPayload }) {
  const l = d.left_out;
  if (!l) return null;
  return (
    <>
      <p className="lsu-line lsu-left" data-testid="lsu-left-out">
        {l.lagging.length ? <span>{`${l.label}: ${l.lagging.join(' · ')}`}</span> : null}
        {l.link_text && l.link_sub ? <Link className="lsu-link" to={lukHref(l.link_sub)}>{l.link_text}</Link> : null}
      </p>
      <Line t={l.other_text} id="other" />
    </>
  );
}

const VIEWS: [UcScope, string][] = [['long', 'Leading + Mediocre'], ['lagging', 'Lagging: research']];
const subOf = (s: UcScope) => Object.keys(LUK_UC_SUBS).find((k) => LUK_UC_SUBS[k] === s) ?? '';

/** Which list is on screen. The one shown is plain text, so the sub bar keeps the only `aria-current`. */
const Switch = ({ scope }: { scope: UcScope }) => (
  <div className="lsu-switch" role="group" aria-label="Which sectors" data-testid="lsu-switch">
    {VIEWS.map(([k, label]) => (k === scope
      ? <span key={k} className="lsu-btn is-on">{label}<span className="lsu-sr"> (shown)</span></span>
      : <Link key={k} className="lsu-btn" to={lukHref(subOf(k))}>{label}</Link>))}
  </div>
);

function Sectors({ d }: { d: UcPayload }) {
  if (!d.sectors.length) return null;
  return (
    <details className="lsu-group" data-testid="lsu-sectors">
      <summary>{`Sectors · ${d.sectors.length}`}</summary>
      <ul className="lsu-rows">
        {d.sectors.map((s) => (
          <li key={s.name} className="lsu-row" data-testid={`lsu-sector-${s.name}`}>
            <div className="lsu-tick-line">
              <span className="lsu-strong">{s.name}</span><span>{s.tier_text ?? 'tier not known'}</span>
              {s.etf ? <SymbolLink symbol={s.etf} tap /> : null}
              {s.listed_n !== null && s.names_n !== null ? <span className="lsu-muted">{`${s.listed_n} of ${ucNames(s.names_n)} listed`}</span> : null}
            </div>
            <p className="lsu-line lsu-muted">{[`rank ${s.rank_text ?? 'not stored'}`, s.weekly_text, s.context_text].filter(Boolean).join(' · ')}</p>
            {s.source_text ? <p className="lsu-line lsu-muted">{s.source_text}</p> : null}
            {s.rank_tier_text ? <p className="lsu-line lsu-muted">{s.rank_tier_text}</p> : null}
            {s.differs === true && s.differs_text ? <p className="lsu-line lsu-strong" data-testid={`lsu-differs-${s.name}`}>{s.differs_text}</p> : null}
          </li>
        ))}
      </ul>
    </details>
  );
}

function Order({ d, by, held, set }: { d: UcPayload; by: UcSort; held: boolean; set: (s: UcSort) => void }) {
  if (!d.groups.some((g) => g.rows.length > 1 || (held && g.held_rows.length > 1))) return <Line t={d.sort_text} id="sort" />;
  const opts: [UcSort, string][] = [['', 'As listed'], ...ucLegs(d).map((n): [UcSort, string] => [n, `${n} sessions`]), ['symbol', 'Ticker']];
  return (
    <>
      <div className="lsu-switch" role="group" aria-label="Order of the rows" data-testid="lsu-order">
        <span className="lsu-muted">Order:</span>
        {opts.map(([k, label]) => (
          <button key={label} type="button" className="lsu-btn" aria-pressed={k === by} data-testid={`lsu-order-${k === '' ? 'served' : k}`} onClick={() => set(k)}>{label}</button>
        ))}
      </div>
      <Line t={ucSortText(d, by)} id="sort" />
    </>
  );
}

/** The one way to the names that do not pass the served check. Off on every visit: the choice is not kept. */
function HeldToggle({ d, on, set }: { d: UcPayload; on: boolean; set: (v: boolean) => void }) {
  const n = ucHeld(d);
  if (n <= 0) return null;
  return (
    <div className="lsu-switch">
      <button type="button" className="lsu-btn" aria-pressed={on} data-testid="lsu-held-toggle" onClick={() => set(!on)}>{ucHeldButton(n, on)}</button>
    </div>
  );
}

function Board({ scope, focus }: { scope: UcScope; focus: string | null }): JSX.Element | null {
  const [ask, setAsk] = useState<UcAsk>({ scope, focus, full: false });
  const [data, setData] = useState<UcPayload | null>(null);
  const [end, setEnd] = useState<'wait' | 'ok' | 'failed' | 'absent'>('wait');
  const [busy, setBusy] = useState(false);
  const [by, setBy] = useState<UcSort>('');
  const [held, setHeld] = useState(false);
  const last = useRef<UcPayload | null>(null);

  /* One request and one timer per ask. A new ask or the unmount drops both, so a late answer never replaces a newer one; the
   * next request is armed only after an answer, and waits while the tab is hidden. */
  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    const arm = () => {
      const sec = last.current?.refresh_sec ?? null;
      if (sec === null) return;
      timer = window.setTimeout(() => { if (document.hidden) arm(); else setAsk((a) => ({ ...a })); }, sec * 1000);
    };
    const show = (next: UcPayload | null, how: 'ok' | 'failed' | 'absent') => {
      if (!alive) return;
      last.current = next;
      setData(next);
      setEnd(how);
      setBusy(false);
      arm();
    };
    setBusy(true);
    (async () => {
      try {
        const r = await fetch(`${API}${sectorUndercutsUrl(ask)}`, { credentials: 'include', cache: 'no-store' });
        if (r.status === 404) { show(null, 'absent'); return; }          // an API older than this page: nothing is drawn
        const got = r.ok ? parseSectorUndercuts(await r.json().catch(() => null)) : null;
        /* Another list's answer is never drawn under this list's name. */
        if (!got || (got.scope !== null && got.scope !== ask.scope)) { show(last.current, 'failed'); return; }
        show(got, 'ok');
      } catch {
        show(last.current, 'failed');
      }
    })();
    return () => { alive = false; window.clearTimeout(timer); };
  }, [ask]);

  if (end === 'absent') return null;
  if (!data) {
    return end === 'failed'
      ? <p className="lsu-line lsu-warn" role="status" data-testid="lsu-error">Undercut could not be read. Reload the page to try again.</p>
      : <p className="lsu-line lsu-muted" role="status" data-testid="lsu-loading">Reading…</p>;
  }
  const lagging = scope === 'lagging';
  const heading = lagging && !data.title.startsWith('Lagging') ? 'Lagging sectors · research, not the long list' : data.title;
  if (data.state === 'off') return <p className="lsu-line lsu-muted" data-testid="lsu-off">{`${data.title}: off`}</p>;
  return (
    <section className="lsu" data-testid="luk-sector-undercuts" data-state={data.state} data-scope={scope} aria-busy={busy ? 'true' : undefined}>
      <h3 className="lsu-title" data-testid="lsu-title">{heading}</h3>
      {data.title !== heading ? <Line t={data.title} id="served-title" /> : null}
      {end === 'failed' ? <p className="lsu-line lsu-warn" role="status" data-testid="lsu-error">Could not be read again just now. What is below is the last good read.</p> : null}
      {data.fault_text || data.state === 'unavailable' ? <Line t={data.fault_text ?? 'Not available.'} id="fault" tone="warn" /> : null}
      {data.head_text ? <p className="lsu-line" role={data.state === 'warming' ? 'status' : undefined} data-testid="lsu-head">{data.head_text}</p> : null}
      <LeftOut d={data} />
      <Line t={data.gate_note} id="gate" tone="plain" />
      <Line t={data.tier_note} id="tier" tone="plain" />
      {data.outside.length ? (
        <ul className="lsu-outside" data-testid="lsu-outside">
          {data.outside.map((o) => <li key={`${o.symbol} ${o.text}`}><span className="lsu-sym"><SymbolLink symbol={o.symbol} tap /></span> <span>{o.text}</span></li>)}
        </ul>
      ) : null}
      <Line t={data.market_text} id="market" />
      <Line t={data.today_text ?? (data.state === 'ok' ? '1-minute undercut read: not computed yet' : null)} id="today" />
      <Line t={data.stale_text} id="stale" tone="warn" />
      {lagging ? (
        <p className="lsu-line lsu-left" data-testid="lsu-lagging-note">
          <span>Failed rallies in weak groups are shorts:</span> <Link className="lsu-link" to={lukHref(LUK_UC_AFTER)}>see ↓ Shorts</Link>
        </p>
      ) : null}
      <Switch scope={scope} />
      <Sectors d={data} />
      {data.focus ? (
        <p className="lsu-line" data-testid="lsu-focus">
          <span className="lsu-sym"><SymbolLink symbol={data.focus.symbol} tap /></span>
          {data.focus.text.startsWith(data.focus.symbol) ? data.focus.text.slice(data.focus.symbol.length) : ` ${data.focus.text}`}
        </p>
      ) : null}
      {data.groups.length ? <Order d={data} by={by} held={held} set={setBy} /> : null}
      <HeldToggle d={data} on={held} set={setHeld} />
      {data.groups.map((g) => <Group key={g.key} g={g} d={data} by={by} focus={focus} held={held} onAll={() => setAsk((a) => ({ ...a, full: true }))} />)}
      <Line t={data.coverage_text} id="coverage" />
      {data.fold.length ? (
        <details className="lsu-group" data-testid="lsu-fold">
          <summary>ⓘ What this is</summary>
          <ul className="lsu-fold">{data.fold.map((t) => <li key={t}><Said t={t} /></li>)}</ul>
        </details>
      ) : null}
    </section>
  );
}

/** A new list or a new name in the address starts clean: one list's rows never stand under the other's title. */
export function LukSectorUndercuts({ scope }: { scope: UcScope }): JSX.Element {
  const [params] = useSearchParams();
  const focus = parseFocus(params.get(FOCUS_PARAM));
  return <Board key={`${scope}|${focus ?? ''}`} scope={scope} focus={focus} />;
}
