/* Antonacci tab — one Top Swing Candidate card, and the chart block both the cards and the industry rows use
 * (spec antonacci 2026-12-24 §3.4, §12, WP-J; his answers 2026-12-24 / 12-25).
 *
 * Face: six short lines (HC-19), served verbatim (candidates._card `face`); line 1's symbol is the SEPA detail link
 * (`SstSymbolLink`, the same page every /sepa list opens). The deal words ("deal not checked", "no deal found as of …",
 * or the deal text) are on line 5 of the FACE, never drawer-only. A second setup of the same ticker is a badge.
 * Above the face (2026-12-29): the state as a pill and the served last close. Green: these cards, and status
 * cards 1 and 2 on a decided pass. "Buy-ready" is filled, "Setup ready" is an outline, any other state is grey.
 * ⋯ drawer: 12-1 vs bill / SPY / industry ETF, 1/3/6/12-month, RS, the Stockbee fields raw (scores labelled house data),
 * volume (recorded, not a gate), dollar volume, SST caps, and Common Watch's timing words (shadow, not wired).
 *
 * Chart: the app's shared chart engine (PatternChart, the engine of the /sepa cards and the Dual Momentum tiles) on the
 * tile `antChartTile` builds from the SERVED series — closed daily candles, volume, only the channel lines this rule
 * uses, entry / exit markers; on a stock the channel draws no stop and SST's structural stop is a level. The chart
 * draws; it computes nothing. No order or alert control anywhere. EMA 9 / 21 / 50 of the chart's own bars (2026-12-28) are
 * served beside the lines, on from the start, and drawn UNDER them: his EMA20 stays on top of the EMA 21 beside it.
 *
 * Tabs (P5 2026-12-25, his pick "Strategy frame + timing tab"): the daily channel chart is the card's main tab; a second
 * tab "Timing (5-min)" shows one session of 5-minute bars from 04:00 ET for TIMING ONLY, read LAZILY (useAntTiming asks
 * only once the tab is open). The levels on it are the daily chart's own lines, copied and labelled so; the 5-minute
 * chart makes no signal, no level and no stop. No bars = the served plain sentence, never an empty chart.
 *
 * ⤢ on line 1 (2026-12-29, owner only) opens the shared expanded chart on the open tab's frame. The card's own charts
 * keep only their own lines.
 */
import { useMemo, useState, type ReactNode } from 'react';
import { AntPill } from './AntonacciParts';
import { PatternChart } from './PatternChart';
import { SstSymbolLink } from './BrokenTrendSection';
import { SymbolLink, SymbolText } from './SymbolLink';
import { EmaChips } from './EmaPairLine';
import { ExpandButton } from './ExpandButton';
import { useAntTiming } from '../hooks/useAntonacci';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import { underOwnLines, withEmaOverlay } from '../lib/emaOverlay';
import { useExpandAllowed } from '../lib/expandView';
import type { CmTile } from '../lib/chartMaps';
import {
  ANT_CHART_H, ANT_CHART_VIEW_W, ANT_FIT, ANT_TIMING_MIN, ANT_TIMING_WORDS, ANT_WORDS, antChartTile, antLegend,
  antTimingLegend, antTimingTile, cardTitleRest, chartHeaderLine, dollars, pct, px, timingLevelsMatch,
  type AntCard, type AntChart,
} from '../lib/antonacci';
import { cardPill } from '../lib/antonacciView';
import '../styles/antonacciLists.css';

const muted = { fontSize: '0.72rem', opacity: 0.8 } as const;

/** The tile as drawn, and the EMA chips under it: none when the server sent no EMA list for this chart. */
function useAntEmas(tile: CmTile | null, frame: string, symbol: string) {
  const ema = useEmaOverlay('ant');
  const drawn = useMemo(() => tile && underOwnLines(withEmaOverlay(tile, ema.on)), [tile, ema.on]);
  const chips = tile?.ema_overlay
    ? <div style={{ ...ANT_FIT, fontSize: '0.74rem' }}><EmaChips tile={tile} frame={frame} symbol={symbol} ema={ema} /></div> : null;
  return { drawn, chips };
}

export function AntonacciChart({ chart, testid }: { chart: AntChart | null | undefined; testid: string }) {
  const tile = useMemo(() => antChartTile(chart), [chart]);
  const legend = useMemo(() => antLegend(chart), [chart]);
  const { drawn, chips } = useAntEmas(tile, 'Daily', chart?.symbol ?? '');
  if (!chart || !drawn) {
    return <div data-testid={`${testid}-none`} style={{ ...ANT_FIT, ...muted }}>No chart served for this name.</div>;
  }
  return (
    <figure data-testid={testid} data-role={chart.role} style={{ ...ANT_FIT, margin: '0.3rem 0 0' }}>
      <figcaption data-testid={`${testid}-header`} className="mono" style={{ ...ANT_FIT, fontSize: '0.72rem' }}>
        <b><SymbolLink symbol={chart.symbol} tap /></b> · {chartHeaderLine(chart)}
      </figcaption>
      <div style={{ ...ANT_FIT, width: '100%' }}>
        <PatternChart tile={drawn} chartOnly viewW={ANT_CHART_VIEW_W} height={ANT_CHART_H} volAvg={false} />
      </div>
      {chips}
      {chart.role === 'stock' && chart.header?.channel_role && (
        <div data-testid={`${testid}-role`} style={{ ...ANT_FIT, ...muted }}>{chart.header.channel_role}</div>
      )}
      <ul data-testid={`${testid}-legend`} style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: '0.2rem 0 0', display: 'flex', flexWrap: 'wrap', gap: '0.15rem 0.8rem', fontSize: '0.68rem', opacity: 0.85 }}>
        {legend.map((l) => (
          <li key={l.key} data-key={l.key} style={{ ...ANT_FIT, display: 'inline-flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.3rem' }}>
            {l.swatch !== 'transparent' && <span aria-hidden style={{ display: 'inline-block', width: '1em', height: 2, background: l.swatch }} />}
            {l.text}
          </li>
        ))}
      </ul>
    </figure>
  );
}

/** The "Timing (5-min)" tab body. Mounted only while the tab is open, so nothing is read before. `industryFilter` = the
 *  filter the board was read with (default off), sent along so the server rebuilds the same board. */
export function AntonacciTiming({ symbol, daily, industryFilter }: { symbol: string; daily: AntChart | null | undefined; industryFilter?: boolean }) {
  const t = useAntTiming(symbol, true, { industryFilter });
  const tile = useMemo(() => (t.phase === 'ready' ? antTimingTile(t.reply, daily) : null), [t, daily]);
  const legend = useMemo(() => antTimingLegend(daily), [daily]);
  const { drawn, chips } = useAntEmas(tile, '5-min', symbol);
  const id = `ant-timing-${symbol}`;
  if (t.phase === 'idle' || t.phase === 'loading') return <div data-testid={`${id}-loading`} style={{ ...ANT_FIT, ...muted }}>{ANT_TIMING_WORDS.loading}</div>;
  if (t.phase === 'off') return <div data-testid={`${id}-off`} style={{ ...ANT_FIT, ...muted }}>{ANT_TIMING_WORDS.off}</div>;
  if (t.phase === 'error') {
    return (
      <div data-testid={`${id}-error`} role="alert" style={{ ...ANT_FIT, fontSize: '0.74rem' }}>
        {ANT_TIMING_WORDS.error} ({t.text}){' '}
        <button type="button" onClick={t.reload} style={{ fontSize: '0.72rem' }}>Try again</button>
      </div>
    );
  }
  if (t.phase !== 'ready' || !drawn) {
    return <div data-testid={`${id}-none`} style={{ ...ANT_FIT, fontSize: '0.74rem' }}>{t.text ?? 'No 5-minute bars. No timing chart.'}</div>;
  }
  const r = t.reply;
  const moved = !timingLevelsMatch(r.levels, daily);
  return (
    <figure data-testid={id} data-frame="5m" style={{ ...ANT_FIT, margin: '0.3rem 0 0' }}>
      <figcaption data-testid={`${id}-header`} className="mono" style={{ ...ANT_FIT, fontSize: '0.72rem' }}>
        <b><SymbolLink symbol={symbol} tap /></b> · 5-min · {r.session} from {r.from_et ?? '04:00'} ET · timing only
      </figcaption>
      <div style={{ ...ANT_FIT, width: '100%' }}>
        <PatternChart tile={drawn} chartOnly viewW={ANT_CHART_VIEW_W} height={ANT_CHART_H} volAvg={false}
                      axis={r.axis ?? null} barMin={r.frame_min ?? ANT_TIMING_MIN} />
      </div>
      {chips}
      <div data-testid={`${id}-only`} style={{ ...ANT_FIT, ...muted }}>{ANT_TIMING_WORDS.only}</div>
      {moved && <div data-testid={`${id}-moved`} role="status" style={{ ...ANT_FIT, fontSize: '0.72rem', color: 'var(--warn, #e8a33d)' }}>{ANT_TIMING_WORDS.moved}</div>}
      <ul data-testid={`${id}-legend`} style={{ ...ANT_FIT, listStyle: 'none', padding: 0, margin: '0.2rem 0 0', display: 'flex', flexWrap: 'wrap', gap: '0.15rem 0.8rem', fontSize: '0.68rem', opacity: 0.85 }}>
        {legend.map((l) => (
          <li key={l.key} data-key={l.key} style={{ ...ANT_FIT, display: 'inline-flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.3rem' }}>
            {l.swatch !== 'transparent' && <span aria-hidden style={{ display: 'inline-block', width: '1em', height: 2, background: l.swatch }} />}
            {l.text}
          </li>
        ))}
      </ul>
    </figure>
  );
}

function Kv({ k, v }: { k: ReactNode; v: string }) {
  return <li style={ANT_FIT}><span style={{ opacity: 0.7 }}>{k}:</span> {v}</li>;
}

function Drawer({ c }: { c: AntCard }) {
  const d = c.drawer || {};
  const ctx = d.context_returns || {};
  const sb = d.stockbee || {};
  const e = c.entry || {};
  const caps: string[] = (d.sst_caps || []).map((x: any) => (x && typeof x.text === 'string' ? x.text : String(x)));
  return (
    <details data-testid={`ant-drawer-${c.symbol}`} style={{ ...ANT_FIT, marginTop: '0.3rem' }}>
      <summary style={{ cursor: 'pointer', fontSize: '0.76rem' }}>{ANT_WORDS.drawer}</summary>
      <ul className="mono" style={{ ...ANT_FIT, margin: '0.25rem 0 0', paddingLeft: '1rem', fontSize: '0.72rem', maxHeight: '22rem', overflow: 'auto' }}>
        <Kv k="12-1 vs bill" v={`${pct(d.vs_bill?.stock)} vs ${pct(d.vs_bill?.bill)} (${d.vs_bill?.state ?? 'n/a'}, ${d.vs_bill?.basis ?? 'basis n/a'})`} />
        <Kv k="12-1 vs SPY" v={`${pct(d.vs_spy?.stock)} vs ${pct(d.vs_spy?.spy)} (${d.vs_spy?.state ?? 'n/a'})`} />
        <Kv k={<>12-1 vs {c.etf ? <SymbolLink symbol={c.etf} /> : 'industry ETF'}</>} v={`${pct(d.vs_industry?.diff)} (${d.vs_industry?.gate ?? 'shown only'})`} />
        <Kv k="1 / 3 / 6 / 12 month" v={[ctx.return_1m, ctx.return_3m, ctx.return_6m, ctx.return_12m].map((x) => pct(x)).join(' / ')} />
        <Kv k="RS" v={d.rs != null ? String(d.rs) : 'n/a'} />
        {sb.loaded ? (
          <>
            <Kv k="Sales (Pradeep Bonde · Stockbee panel)" v={`tier ${sb.sales?.tier ?? 'n/a'} · YoY ${sb.sales?.growth_yoy_pct ?? 'n/a'}% · prior ${sb.acceleration?.prior_yoy_pct ?? 'n/a'}% · accelerating ${sb.acceleration?.accelerating ? 'yes' : 'no'}`} />
            <Kv k="EPS growth" v={`${sb.earnings_quality?.eps_growth_yoy_pct ?? 'n/a'}% YoY · prior ${sb.earnings_quality?.eps_prior_yoy_pct ?? 'n/a'}% · quality tier ${sb.earnings_quality?.tier ?? 'n/a'}`} />
            <Kv k={`Scores (${sb.house_scores?.label ?? 'house data'})`} v={`sales ${sb.house_scores?.sales_score ?? 'n/a'} · earnings quality ${sb.house_scores?.earnings_quality_score ?? 'n/a'}`} />
          </>
        ) : <Kv k="Stockbee fields" v={sb.reason || 'not loaded'} />}
        <Kv k="Volume" v={`${d.volume?.scan ? `up/down ${d.volume.scan.up_down_vol_ratio ?? 'n/a'} · dry-up ${d.volume.scan.vol_dryup ?? 'n/a'}` : 'not in the scan row'} (${d.volume?.gate ?? 'recorded, not a gate'})`} />
        <Kv k="Dollar volume" v={dollars(d.liquidity?.avg_dollar_vol)} />
        <Kv k="SST caps" v={caps.length ? caps.join('; ') : 'none'} />
        <Kv k="Entry" v={`${e.structure ?? 'n/a'} · pivot ${px(e.pivot)} · stop ${px(e.stop)} (${e.stop_source ?? 'SST'}) · max buy ${px(e.max_buy)}`} />
        <Kv k="Timing" v={`${e.timing ?? 'n/a'} — ${e.timing_status ?? ''}`} />
        <Kv k="Size" v={e.size ?? 'no budget set'} />
        <Kv k="Result" v={e.result ?? 'no result claimed'} />
        {c.hidden_on_sst && <Kv k="SEPA Short Term" v={c.hidden_on_sst} />}
      </ul>
    </details>
  );
}

const tabBtn = (on: boolean) => ({
  fontSize: '0.72rem', padding: '1px 8px', borderRadius: 8, cursor: 'pointer',
  border: '1px solid var(--hairline,#2a2a2a)', background: on ? 'var(--hairline,#2a2a2a)' : 'transparent', color: 'inherit',
}) as const;

export function AntonacciCard({ card, chart, industryFilter }: { card: AntCard; chart: AntChart | null | undefined; industryFilter?: boolean }) {
  const face = card.face || [];
  const [tab, setTab] = useState<'daily' | 'timing'>('daily');
  const pill = cardPill(card.state);
  const expand = useExpandAllowed();
  return (
    <article data-testid={`ant-card-${card.symbol}`} data-state={card.state} className="cm-tile ant-card" data-ant-tone={pill.tone} style={ANT_FIT}>
      <div data-testid="ant-card-head" className="ant-card-head" style={ANT_FIT}>
        <AntPill {...pill} testid="ant-card-pill" />{' '}<span className="ant-num" data-testid="ant-card-close">Close {px(card.last_close)}</span>
      </div>
      <div data-testid="ant-face" style={{ ...ANT_FIT, display: 'grid', gap: '0.1rem', fontSize: '0.8rem' }}>
        <div data-line="1" style={ANT_FIT}>
          <SstSymbolLink symbol={card.symbol} />{cardTitleRest(card)}
          {(card.also || []).map((a) => (
            <span key={a} data-testid="ant-also" className="mono" style={{ marginLeft: '0.4rem', fontSize: '0.68rem', padding: '0 5px', borderRadius: 8, border: '1px solid var(--hairline,#2a2a2a)' }}>also: {a}</span>
          ))}
          {expand ? <>{' '}<ExpandButton symbol={card.symbol} tf={tab === 'timing' ? '5m' : 'daily'} from="Antonacci" /></> : null}
        </div>
        {face.slice(1).map((l, i) => (
          <div key={i} data-line={i + 2} className={i === 1 ? 'mono' : i === 4 ? 'ant-face-why' : undefined}
               data-ant-tone={i === 3 && card.deal.ok !== true ? 'warn' : undefined} style={ANT_FIT}><SymbolText symbol={card.etf ?? ''} text={l} /></div>
        ))}
      </div>
      <div role="tablist" data-testid={`ant-tabs-${card.symbol}`} style={{ ...ANT_FIT, display: 'flex', flexWrap: 'wrap', gap: '0.3rem', marginTop: '0.3rem' }}>
        <button type="button" role="tab" aria-selected={tab === 'daily'} data-testid={`ant-tab-daily-${card.symbol}`}
                onClick={() => setTab('daily')} style={tabBtn(tab === 'daily')}>{ANT_TIMING_WORDS.tab_daily}</button>
        <button type="button" role="tab" aria-selected={tab === 'timing'} data-testid={`ant-tab-timing-${card.symbol}`}
                onClick={() => setTab('timing')} style={tabBtn(tab === 'timing')}>{ANT_TIMING_WORDS.tab_timing}</button>
      </div>
      {tab === 'daily'
        ? <AntonacciChart chart={chart} testid={`ant-chart-${card.symbol}`} />
        : <AntonacciTiming symbol={card.symbol} daily={chart} industryFilter={industryFilter} />}
      <Drawer c={card} />
    </article>
  );
}

export default AntonacciCard;
