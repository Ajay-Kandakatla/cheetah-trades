/* LukCardChart — one 🥇 Luk card's chart through the 👀 Watch tile the 🚩 cards use (2026-12-23, spec lukcharts rev 2
 * §3.7, WP fe-luk-charts).
 *
 * Ajay 2026-12-23, verbatim: "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the
 * trend", then "I need base on strategy.. like for short he said it need to be blow 50 day ma i was see that too with the
 * correct moving averages on the charts".
 *
 * The board face is the Watch `Tile` (session from 04:00 on the embedded 5-minute frame, the ▾ frames menu, ⤢, volume),
 * its head carrying the card's own buttons (promo chip, SEPA page link, ➕ 👀 Watch, ➕ Signals). Other frames load from
 * ONE read-only GET per card, only for the frames it draws, only while the card is in view (or ⤢ is open), one request
 * on the page at a time (lukLoadQueue). Under the tile: the served legend of the setup's own averages. Every sentence is
 * served; the menu words are lib/ggwFrames' own. Display only. Dropped by design vs the old chart (HIS CALL 19): the PLAN
 * rung and the whole-card link (the SEPA link stays).
 *
 * 2026-12-28 (ema-overlay spec §3.9): EMA 9 / 21 / 50 of every frame drawn, all three on until he switches one off (scope
 * `luk`, one choice for every 🥇 card and ⤢). The served 50 comes beside the curves; the chips under the tile name each
 * line and its last value. The flat daily levels, 150, VWAP, plan lines, bands and marks are not touched. A chip keeps its
 * number when its line is off, and the tail says which bar the numbers are from (addendum 2). */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { API } from '../lib/apiBase';
import { EMA50_LEVEL_COLOR, toneColor, type CmLine, type CmLineTone, type CmTile } from '../lib/chartMaps';
import { GGW_FRAMES_WORDS } from '../lib/ggwFrames';
import { ggHref } from '../lib/gajjala';
import { SEPA_LINK_LABEL, sepaLinkTestId, sepaLinkTitle } from '../lib/cardLinks';
import { sanitizeSourceQuery, withSource } from '../lib/navSource';
import { CARD_CHART_PRELOAD_MARGIN, useInView } from '../hooks/useInView';
import { useLukFrames } from '../hooks/useLukFrames';
import { useEmaOverlay } from '../hooks/useEmaOverlay';
import { withEmaOverlay } from '../lib/emaOverlay';
import { parseDailyRange } from '../lib/dailyRange';   // 2026-12-30 (spec atr9-adr9 §3.6)
import { emaAsOf, emaAsOfTail, emaMissingNotes, emaStatesWithNumbers } from '../lib/emaNumbers';
import type { LukTile } from '../lib/luk';
import {
  lukAsk, lukDraw, lukEmbeddedFrame, lukFrames, lukLegend, lukLoadKey, lukLoadQueue, lukOn, lukRow, lukStretchOn,
  lukWanted, parseLukFramesPayload, type LukChartBlock, type LukFramesLoad,
} from '../lib/lukCharts';
import { GgwStretch, Tile, usePhone } from './GajjalaWatchTile';
import { GgwFramesMenu } from './GgwFramesMenu';
import { GgWatchButton } from './GgWatchButton';
import { SignalWatchButton } from './SignalWatchButton';
import { PromoOriginChip } from './PromoOriginChip';
import { EmaLegend } from './EmaLegend';

/** The legend swatch of a flat 50 EMA level: the level's own blue, dashed 5,4 like the line it names (the curve is solid
 *  orange). The mask cuts the gaps out of the swatch. */
const DASH_MASK = 'repeating-linear-gradient(90deg, #000 0 5px, transparent 5px 9px)';
const LEVEL_50_SWATCH = { background: EMA50_LEVEL_COLOR, maskImage: DASH_MASK, WebkitMaskImage: DASH_MASK } as const;

/** The same lines by content keep ONE identity — a live answer that re-adds an equal now line must not rebuild the frame. */
function useSameLines(lines: CmLine[]): CmLine[] {
  const key = JSON.stringify(lines);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(() => lines, [key]);
}

/** The held answer already covers this ask (a subset of its frames, and the same read stamp when a minute frame is asked). */
function covered(held: { tfs: string[]; stamp: string | null } | null, ask: ReadonlyArray<string>, b: LukChartBlock,
                 stamp: string | null): boolean {
  if (!held) return false;
  if (!ask.every((tf) => held.tfs.includes(tf))) return false;
  return !ask.some((tf) => b.live_tfs.includes(tf)) || held.stamp === stamp;
}

export function LukCardChart({ tile, chart, block }: { tile: LukTile; chart: CmTile; block: LukChartBlock }): JSX.Element {
  const symbol = tile.symbol;
  const phone = usePhone();
  const fx = useLukFrames();
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, CARD_CHART_PRELOAD_MARGIN);
  const [open, setOpen] = useState(false);
  const [opens, setOpens] = useState(0);
  const [load, setLoad] = useState<LukFramesLoad | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const tried = useRef<string | null>(null);
  const held = useRef<{ tfs: string[]; stamp: string | null } | null>(null);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const lines = useSameLines(chart.lines ?? []);
  const embedded = useMemo(() => lukEmbeddedFrame(tile, { ...chart, lines }, block),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [tile, chart.bars, lines, chart.curves, chart.ema_overlay, block]);
  const nowLine = useMemo(() => lines.find((l) => l.tone === 'now') ?? null, [lines]);
  const asOf = typeof tile.as_of_bar_t5 === 'string' ? tile.as_of_bar_t5 : null;
  const frames = useMemo(() => lukFrames(embedded, load, block, nowLine, asOf), [embedded, load, block, nowLine, asOf]);
  const ema = useEmaOverlay('luk');
  const dailyRange = useMemo(() => parseDailyRange(tile.daily_range), [tile.daily_range]);
  const row = useMemo(() => ({
    ...lukRow(symbol, 'ok', frames.map((f) => ({ ...f, tile: withEmaOverlay(f.tile, ema.on) }))), daily_range: dailyRange,
  }), [symbol, frames, ema.on, dailyRange]);
  const draw = lukDraw(frames, fx.board, block);
  const emaRows = useMemo(() => frames.filter((f) => f.tile.bars.length)
    .map((f) => ({
      tf: f.tf, frame: f.label, states: emaStatesWithNumbers(f.tile, ema.on), served: true,
      asOf: emaAsOf(f.tile), notes: emaMissingNotes(f.tile, ema.on, f.label, true),
    })), [frames, ema.on]);
  const emaShown = emaRows.filter((r) => draw.tfs.includes(r.tf));
  const optionTfs = useMemo(() => block.options.map((o) => o.tf), [block]);

  const ask = open ? lukAsk(optionTfs, block) : lukAsk(lukWanted(fx.board, block), block);
  const key = lukLoadKey(symbol, tile.setup, ask, block, asOf, open ? opens : 0);
  const path = block.frames_path;
  useEffect(() => {
    if (!path || !ask.length || !(inView || open) || tried.current === key) return;
    tried.current = key;
    if (!open && covered(held.current, ask, block, asOf)) return;
    const stamp = asOf;
    const url = `${API}${path}${path.includes('?') ? '&' : '?'}tfs=${encodeURIComponent(ask.join(','))}`;
    lukLoadQueue((signal) => fetch(url, { credentials: 'include', cache: 'no-store', signal })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }))
      .then((j) => {
        if (!mounted.current) return;
        const p = parseLukFramesPayload(j, symbol);
        if (!p) return;
        if (p.state === 'ok') {
          held.current = { tfs: p.tfs, stamp };
          setLoad(p);
          setNote(null);
        } else setNote(p.reason);
      })
      .catch(() => { /* a failed / aborted GET keeps what is on screen */ });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, inView, open, path]);

  const location = useLocation();
  const carryQ = sanitizeSourceQuery(location.search);
  const backTarget = carryQ ? `/chart-maps?${carryQ}` : '/chart-maps';
  const href = ggHref(chart.href);
  const head = (
    <>
      <PromoOriginChip symbol={symbol} />
      {href ? (
        <Link to={withSource(href, 'chart-maps', location.search)} state={{ from: backTarget, label: 'Chart Maps' }}
              data-testid={sepaLinkTestId(symbol)} title={sepaLinkTitle(symbol)}
              aria-label={sepaLinkTitle(symbol)} className="ggw-chip gg-cardwatch-sepa">
          {SEPA_LINK_LABEL}
        </Link>
      ) : null}
      <GgWatchButton symbol={symbol} />
      <SignalWatchButton symbol={symbol} />
    </>
  );
  const menu = (
    <GgwFramesMenu options={block.options} on={lukOn(fx.board, block.tf)}
                   onToggle={(tf) => fx.toggleBoard(optionTfs, tf, block.tf)}
                   volAvg={fx.volAvg} onVolAvg={fx.toggleVolAvg} title={GGW_FRAMES_WORDS.boardTitle}
                   testid={`luk-frames-${symbol}`} dailyRange={!!dailyRange}
                   extra={draw.why === 'own' && block.own_title ? { tfs: draw.extra, title: block.own_title, tick: true } : undefined} />
  );
  const stretchOn = lukStretchOn(fx.stretch);
  const stretchMenu = (
    <GgwFramesMenu options={block.options} on={stretchOn} onToggle={(tf) => fx.toggleStretch(optionTfs, tf)}
                   volAvg={fx.volAvg} onVolAvg={fx.toggleVolAvg} title={GGW_FRAMES_WORDS.stretchTitle} testid="luk-sframes"
                   dailyRange={!!dailyRange} />
  );
  const onStretch = useCallback(() => { setOpen(true); setOpens((n) => n + 1); }, []);
  const onClose = useCallback(() => setOpen(false), []);
  const legend = useMemo(() => lukLegend(block.legend, load?.state === 'ok' ? load.legend : []), [block.legend, load]);

  return (
    <div className="luk-chart" ref={ref} data-testid={`luk-chart-${symbol}`} data-default-tf={block.default_tf}>
      <Tile row={row} phone={phone} fit={false} removeLabel={null} focused={false} busy={false} stack
            order={block.order} extra={head} onStretch={onStretch} frames={draw.tfs} volAvg={fx.volAvg}
            framesMenu={menu} />
      {open ? (
        <GgwStretch kind="card" row={row} phone={phone} removeLabel={null} onClose={onClose} onStep={null}
                    order={block.order} frames={stretchOn} volAvg={fx.volAvg} framesMenu={stretchMenu} />
      ) : null}
      <EmaLegend rows={emaShown} onToggle={ema.toggle} tail={emaAsOfTail(emaShown)} testId={`ema-legend-${symbol}`} />
      {emaShown.flatMap((r) => r.notes).map((n) => <p key={n} className="luk-line luk-muted ema-note">{n}</p>)}
      {legend.length || block.as_of_text ? (
        <ul className="luk-ma-legend" data-testid={`luk-ma-legend-${symbol}`}>
          {legend.map((i) => (
            <li key={i.key} data-key={i.key} data-role={i.role ?? undefined} data-tone={i.tone ?? undefined}>
              {i.tone === 'ema50' ? <i className="luk-ma-swatch luk-ma-swatch--level" style={LEVEL_50_SWATCH} />
                : i.tone ? <i className="luk-ma-swatch" style={{ background: toneColor(i.tone as CmLineTone) }} /> : null}
              {i.text}
              {i.dist_text ? ` · ${i.dist_text}` : null}
            </li>
          ))}
          {block.as_of_text ? <li className="luk-muted" data-key="as_of">{block.as_of_text}</li> : null}
        </ul>
      ) : null}
      {note ? <p className="luk-line luk-muted" data-testid={`luk-chart-note-${symbol}`}>{note}</p> : null}
    </div>
  );
}

export default LukCardChart;
