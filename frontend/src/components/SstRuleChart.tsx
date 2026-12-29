/* 📐 SstRuleChart — one SEPA Short Term row's chart, in its rule's own frame with only its rule's lines (P6, 2026-12-25).
 *
 * Ajay 2026-12-25: "I am hoping our app charts can also show this detailed i love these came out in this research" ·
 * "Can you also update the charts in Minervini's too please?" · "I need each strategy only have the the required emas
 * of tha straegy" · "also please honor the time frames of the strategies..".
 *
 * Fetches GET /sepa/short-term/chart/{rule}/{symbol} only while mounted (the list mounts it on a tap), one name per
 * call, and draws the reply with the shared PatternChart plus its opt-in `overlay`. The line set, every label, the
 * frame and every date are SERVED (backend sepa/short_term/charts.py); lib/sstCharts.ts only maps dates to bars. The
 * row above it prints the state; this chart prints facts, the legend of what is drawn, and what is not drawn.
 * EMA 9 / 21 / 50 of these same candles are drawn UNDER the rule's lines, on from the start, one chip each (2026-12-28).
 * Light and dark through the app's CSS variables; a phone (≤ 600 px) draws a narrower viewBox so text stays legible.
 */
import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { PatternChart } from './PatternChart';
import { SymbolLink } from './SymbolLink';
import { EmaChips } from './EmaPairLine';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import { underOwnLines, withEmaOverlay } from '../lib/emaOverlay';
import { API } from '../lib/apiBase';
import { SST_WARM_MAX_TRIES, SST_WARM_RETRY_MS } from '../hooks/useSepaShortTerm';
import {
  SST_CHART_LOADING, SST_CHART_WARMING, parseSstChartReply, sstChartErrorText, sstChartMissingText, sstChartPath, sstFrameWord,
  toPlot, type SstChartParsed, type SstLegendItem,
} from '../lib/sstCharts';

/** The chart box (viewBox units). Phone: narrower so the 9.5-unit labels print near 9 px at 430 px. Look values. */
export const SST_CHART_VIEW = { desktop: { w: 620, h: 300 }, phone: { w: 430, h: 280 } } as const;
const PHONE_QUERY = '(max-width: 600px)';

function phoneNow(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia(PHONE_QUERY).matches;
}

function usePhone(): boolean {
  const [phone, setPhone] = useState<boolean>(phoneNow);
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined;
    const mq = window.matchMedia(PHONE_QUERY);
    const h = () => setPhone(mq.matches);
    mq.addEventListener?.('change', h);
    return () => mq.removeEventListener?.('change', h);
  }, []);
  return phone;
}

type St = SstChartParsed | { phase: 'loading'; chart: null; reason: null };

const MUTED = 'var(--text-muted, #94a3b8)';
const BOX: CSSProperties = { width: '100%', maxWidth: '100%', minWidth: 0, overflow: 'hidden', fontSize: '0.74rem' };
const MSG: CSSProperties = { color: MUTED, padding: '0.6rem 0', margin: 0 };

function Swatch({ it }: { it: SstLegendItem }) {
  if (it.kind === 'box') {
    return <span aria-hidden style={{ display: 'inline-block', width: 12, height: 9, marginRight: 4, background: it.color, opacity: 0.35, verticalAlign: 'middle' }} />;
  }
  if (it.kind === 'glyph' || it.kind === 'text') return null;
  return (
    <span aria-hidden style={{ display: 'inline-block', width: 16, height: 0, marginRight: 4, verticalAlign: 'middle',
                               borderTop: `2px ${it.kind === 'dash' ? 'dashed' : 'solid'} ${it.color}` }} />
  );
}

export function SstRuleChart({ rule, symbol }: { rule: string; symbol: string }): JSX.Element {
  const [st, setSt] = useState<St>({ phase: 'loading', chart: null, reason: null });
  const phone = usePhone();
  const url = `${API}${sstChartPath(rule, symbol)}`;

  useEffect(() => {
    const ctl = new AbortController();
    let alive = true;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | null = null;
    setSt({ phase: 'loading', chart: null, reason: null });
    const go = () => {
      tries += 1;
      fetch(url, { signal: ctl.signal })
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
        .then((raw: unknown) => {
          if (!alive) return;
          const p = parseSstChartReply(raw);
          if (p.phase === 'warming' && tries < SST_WARM_MAX_TRIES) {
            setSt(p);
            timer = setTimeout(go, SST_WARM_RETRY_MS);
            return;
          }
          setSt(p.phase === 'warming' ? { phase: 'error', chart: null, reason: 'the list is still building — try again shortly' } : p);
        })
        .catch((e: unknown) => {
          if (!alive || ctl.signal.aborted) return;
          setSt({ phase: 'error', chart: null, reason: e instanceof Error ? e.message : 'the read failed' });
        });
    };
    go();
    return () => { alive = false; ctl.abort(); if (timer) clearTimeout(timer); };
  }, [url]);

  const plot = useMemo(() => (st.phase === 'ready' ? toPlot(st.chart) : null), [st]);
  const ema = useEmaOverlay('sst');
  const tile = useMemo(() => (plot ? underOwnLines(withEmaOverlay(plot.tile, ema.on)) : null), [plot, ema.on]);
  const view = phone ? SST_CHART_VIEW.phone : SST_CHART_VIEW.desktop;
  const sym = (symbol || '').trim().toUpperCase();
  const rid = (rule || '').trim().toUpperCase();

  if (st.phase !== 'ready' || !plot || !tile) {
    const text = st.phase === 'loading' ? SST_CHART_LOADING
      : st.phase === 'warming' ? SST_CHART_WARMING
        : st.phase === 'missing' ? sstChartMissingText(st.reason)
          : sstChartErrorText(st.reason || 'unknown');
    return (
      <div className="sst-rule-chart" data-testid={`sst-rule-chart-${rid}-${sym}`} data-state={st.phase} style={BOX}
           aria-busy={st.phase === 'loading' || st.phase === 'warming'}>
        <p style={MSG} data-testid="sst-rule-chart-msg">{text}</p>
      </div>
    );
  }
  const ch = st.chart;
  return (
    <div className="sst-rule-chart" data-testid={`sst-rule-chart-${rid}-${sym}`} data-state="ready" data-frame={ch.frame} style={BOX}>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.1rem 0.5rem', alignItems: 'baseline' }}>
        <b><SymbolLink symbol={ch.symbol} tap /></b>
        <span style={{ color: MUTED }}>{ch.rule} · {ch.title}</span>
      </div>
      <div style={{ color: MUTED }} data-testid="sst-rule-chart-frame">{ch.frame_text}</div>
      {ch.facts.length ? (
        <div data-testid="sst-rule-chart-facts" style={{ display: 'flex', flexWrap: 'wrap', gap: '0.1rem 0.7rem', margin: '0.2rem 0' }}>
          {ch.facts.map((f) => (
            <span key={f.label} style={{ overflowWrap: 'anywhere' }}>
              <span style={{ color: MUTED }}>{f.label}</span> <b>{f.value}</b>
            </span>
          ))}
        </div>
      ) : null}
      <div style={{ width: '100%' }} data-testid="sst-rule-chart-svg">
        <PatternChart tile={tile} chartOnly viewW={view.w} height={view.h} volAvg={plot.volAvg ? undefined : false}
                      overlay={plot.overlay} />
      </div>
      {ch.ema_overlay ? <EmaChips tile={plot.tile} frame={sstFrameWord(ch.frame)} symbol={ch.symbol} ema={ema} read={ch.ema_read} /> : null}
      <div data-testid="sst-rule-chart-legend" style={{ display: 'flex', flexWrap: 'wrap', gap: '0.15rem 0.8rem', color: MUTED, marginTop: '0.2rem' }}>
        {plot.legend.map((it) => (
          <span key={it.key} data-legend={it.key} style={{ overflowWrap: 'anywhere', color: it.kind === 'glyph' ? it.color : undefined }}>
            <Swatch it={it} />{it.label}
          </span>
        ))}
      </div>
      {ch.notes.length ? (
        <ul data-testid="sst-rule-chart-notes" style={{ margin: '0.2rem 0 0', paddingLeft: '1rem', color: MUTED }}>
          {ch.notes.map((n, i) => <li key={i} style={{ overflowWrap: 'anywhere' }}>{n}</li>)}
        </ul>
      ) : null}
      {ch.missing.length ? (
        <div data-testid="sst-rule-chart-missing" style={{ color: MUTED, marginTop: '0.15rem', overflowWrap: 'anywhere' }}>
          Not drawn: {ch.missing.join(' · ')}
        </div>
      ) : null}
    </div>
  );
}

export default SstRuleChart;
