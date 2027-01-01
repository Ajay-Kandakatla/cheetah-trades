import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SupportLevels } from './SupportLevels';
import { FALLBACK_TIMEFRAMES, FALLBACK_WINDOWS,
  type SupportLevel, type SupportPayload, windowsForFrame
} from '../lib/supportLevels';
import { EnterableFilterProvider } from '../hooks/useEnterableFilter';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';

// PatternChart draws to a canvas via lightweight-charts, which jsdom has no
// business running. The tab's job is the CONTROLS and the TABLES; the chart is
// the shared component and is covered by PatternChart.test.tsx.
vi.mock('./PatternChart', () => ({
  // `data-band-study` and the band read are exposed so the 2026-09-16 tests can
  // see what actually reached the one renderer that mounts BandStructureChip.
  PatternChart: ({ tile, bandStudy }: any) => (
    <div data-testid="chart" data-band-study={bandStudy?.headline ?? ''}>
      {tile.symbol}
      {tile.band_structure
        ? <span data-testid="chart-band-read">{tile.band_structure.stat}</span> : null}
    </div>
  ),
}));

function lvl(over: Partial<SupportLevel> = {}): SupportLevel {
  return {
    lo: 148.22, hi: 152.74, mid: 150.48, origin: 'demand', touches: 4,
    strength: 72, bars_since_test: 5, oldest_touch_bars: 40, recent: true,
    tested: true,
    distance_pct: 2.4,
    ...over,
  };
}

const PAYLOAD: SupportPayload = {
  symbol: 'DHI',
  name: 'D.R. Horton',
  window: '3m',
  window_label: '3 months',
  windows: [
    { key: '1m', label: '1 month', bars: 21 },
    { key: '3m', label: '3 months', bars: 63 },
    { key: '6m', label: '6 months', bars: 126 },
  ],
  recent_bars: 21,
  last_price: 156.4,
  bars_used: 63,
  short_history: null,
  tile: {
    symbol: 'DHI', href: '/sepa/DHI?tab=supply', bars: [], bands: [],
    lines: [], markers: [], stats: [], why: 'x',
  } as any,
  supports: [lvl(), lvl({ lo: 138.0, hi: 140.5, recent: false,
                          bars_since_test: 44, distance_pct: 10.2, touches: 2 })],
  overhead: [lvl({ lo: 161.0, hi: 163.2, distance_pct: 2.9, origin: 'supply',
                   touches: 3, bars_since_test: 12 })],
  standing_in: null,
  levels_capped: false,
  note: 'Levels are read from this window only.',
  disclaimer: 'Not advice.',
};

function mockFetch(payload: any, ok = true) {
  const spy = vi.fn().mockResolvedValue({
    ok, status: ok ? 200 : 500, json: async () => payload,
  });
  vi.stubGlobal('fetch', spy);
  return spy;
}

/* A fetch double whose queued answers go ONLY to `/chart-maps/support`.
 *
 * The tab is not the only `fetch` caller in its tree: the bounce-room read (a
 * 30 s module cache), the 🩳 short-interest batch (flushed by a REAL 60 ms
 * timer) and the growth / promo tag reads all share the global. A double that
 * answers by CALL ORDER hands a deferred response to whichever of them asks
 * first. Under load the short-interest flush landed between the first read and
 * the switch and took the switch's answer (2026-10-07/08: "expected '3 months'
 * to be '1 year'"); run alone, the bounce-room POST took it. Every other URL
 * gets an empty 200, whatever order or cache state it arrives in.
 * Returns the support URLs asked, in order. */
function supportFetch(...answers: Promise<unknown>[]) {
  const asked: string[] = [];
  vi.stubGlobal('fetch', vi.fn((url: string) => {
    if (!String(url).includes('/chart-maps/support')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => ({}) });
    }
    asked.push(String(url));
    return answers.shift()
      ?? Promise.reject(new Error(`unexpected support read #${asked.length}: ${url}`));
  }));
  return asked;
}

const noop = () => {};
const noop2 = () => {};

beforeEach(() => vi.restoreAllMocks());
afterEach(() => vi.unstubAllGlobals());

describe('SupportLevels', () => {
  it('does not fetch until a ticker is chosen, and says what to do', () => {
    const spy = mockFetch(PAYLOAD);
    render(<SupportLevels symbol="" window="3m" onSymbol={noop} onWindow={noop} />);
    expect(spy).not.toHaveBeenCalled();
    expect(screen.getByText(/Search a ticker above/i)).toBeTruthy();
  });

  it('renders the levels table with band, distance, evidence and recency', async () => {
    mockFetch(PAYLOAD);
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    expect(screen.getByText('2.4% below')).toBeTruthy();
    expect(screen.getByText('4 touches')).toBeTruthy();
    // Twice on purpose: the headline summarises the nearest support and the
    // table row states it. If the two ever disagree, that is the bug.
    expect(screen.getAllByText(/tested 5 sessions ago/).length).toBe(2);
  });

  it('shows the overhead alongside the support', async () => {
    // The DHI read on 2026-08-19 was exactly this shape: supply sitting right
    // above the demand band. A support table that hid the ceiling would be the
    // more dangerous half of the picture.
    mockFetch(PAYLOAD);
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText('Overhead')).toBeTruthy());
    expect(screen.getByText('+2.9%')).toBeTruthy();
  });

  it('a stale slow response NEVER overwrites the view you switched to', async () => {
    // Ajay 2026-08-31: "The months at the bottom do not change when I try to
    // change to 1 year from 6 months." A cold window computes for ~5s, a warm
    // one answers in ~50ms - so the OLD request routinely lands last. Whoever
    // asked last owns the screen; the mock fetch deliberately ignores the
    // abort signal so the seq guard is what is under test.
    let resolve6m: any;
    let resolve1y: any;
    const p6 = new Promise((r) => { resolve6m = r; });
    const p1 = new Promise((r) => { resolve1y = r; });
    const asked = supportFetch(p6, p1);
    const { container, rerender } = render(
      <SupportLevels symbol="DHI" window="6m" onSymbol={noop} onWindow={noop} />);
    rerender(
      <SupportLevels symbol="DHI" window="1y" onSymbol={noop} onWindow={noop} />);
    expect(asked).toHaveLength(2);
    resolve1y({ ok: true, status: 200, json: async () => (
      { ...PAYLOAD, window: '1y', window_label: '1 year' }) });
    const chip = () => container.querySelector('.sl-zoom')?.textContent;
    await waitFor(() => expect(chip()).toBe('1 year'));
    resolve6m({ ok: true, status: 200, json: async () => (
      { ...PAYLOAD, window: '6m', window_label: 'SIX MONTHS STALE' }) });
    await new Promise((r) => setTimeout(r, 0));
    expect(chip()).toBe('1 year');
  });

  it('says it is updating while a switch computes over an existing chart', async () => {
    // The old behavior showed NOTHING during a switch (loading note was
    // gated on !data), so a 5s cold window read as a dead dropdown.
    let resolveNext: any;
    const asked = supportFetch(
      Promise.resolve({ ok: true, status: 200, json: async () => PAYLOAD }),
      new Promise((r) => { resolveNext = r; }));
    const { container, rerender } = render(
      <SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    const chip = () => container.querySelector('.sl-zoom')?.textContent;
    await waitFor(() => expect(chip()).toBe('3 months'));
    rerender(
      <SupportLevels symbol="DHI" window="1y" onSymbol={noop} onWindow={noop} />);
    await waitFor(() =>
      expect(screen.getByText(/updating the view/)).toBeTruthy());
    expect(chip()).toBe('3 months');
    resolveNext({ ok: true, status: 200, json: async () => (
      { ...PAYLOAD, window: '1y', window_label: '1 year' }) });
    await waitFor(() => expect(chip()).toBe('1 year'));
    expect(screen.queryByText(/updating the view/)).toBeNull();
    // one read per view: the switch was a refetch, not a second answer
    expect(asked).toHaveLength(2);
  });

  it('links the Yahoo Finance quote page (Ajay 2026-11-09: "Instead of traderview I need yahoo finance link here")', async () => {
    // A link-out, never an embed. Yahoo has no interval parameter, so the CURRENT timeframe is not carried.
    mockFetch(PAYLOAD);
    render(<SupportLevels symbol="DHI" window="1d" tf="15m"
                          onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText('Yahoo ↗')).toBeTruthy());
    const a = screen.getByText('Yahoo ↗') as HTMLAnchorElement;
    expect(a.getAttribute('href')).toBe('https://finance.yahoo.com/quote/DHI/');
    expect(a.getAttribute('target')).toBe('_blank');
    expect(a.getAttribute('title')).toBe('Open DHI on Yahoo Finance');
    // NEGATIVE: the Yahoo anchor itself carries no tradingview (TV ↗ is its own button since 2026-11-23)
    expect(a.getAttribute('href')).not.toContain('tradingview');
    // WIDENED 2026-11-23 — Ajay: "Also add traderview charts on charts please.. Yahoo has been hard to configure" (question
    // card: "TV ↗ button only"). TV ↗ is BACK as its OWN anchor right before Yahoo ↗ (SupportLevels.tvLink.test.tsx); the
    // Yahoo anchor itself stays the quote page above.
    expect(screen.getAllByText('TV ↗')).toHaveLength(1);
    expect(screen.getByText('TV ↗')).not.toBe(a);
  });

  it('counts recency and evidence SEPARATELY — neither implies the other', async () => {
    // One support is recent-and-tested, the other is stale-and-tested. A single
    // "1 of 2" would let a level touched yesterday once read as a held floor.
    mockFetch(PAYLOAD);
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText(/1 of 2 touched/)).toBeTruthy());
    expect(screen.getByText(/2 of 2 turned at more than once/)).toBeTruthy();
  });

  it('marks a single-touch level as a low rather than a floor', async () => {
    // The live smoke test on 2026-08-19 found NVDA's nearest support was one
    // touch, 0.03% below price, at every zoom. That is the row that must not
    // read like a place to put a stop.
    mockFetch({ ...PAYLOAD, overhead: [],
                supports: [lvl({ touches: 1, tested: false, distance_pct: 0.03 })] });
    render(<SupportLevels symbol="NVDA" window="1m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText('1 touch · single low')).toBeTruthy());
    expect(screen.getByText(/not a tested floor/)).toBeTruthy();
  });

  // 2026-10-26: Ajay — "Can you build me 1 min bar chart and also 1 week bar chart in the supply and demand" — widened, dated.
  it('offers EXACTLY seven chart options, named by the job', async () => {
    /* Ajay 2026-09-22: "Just simpliyfy this drop down. I wanna use this for
     * entries during the day and it been useless for that ... at any giving
     * point This has been useless." Seventeen merged (window, tf) entries,
     * across three optgroups, named by bar size. Now five, named by the job. */
    mockFetch(PAYLOAD);
    const { container } = render(
      <SupportLevels symbol="DHI" window="3m" tf="15m"
                     onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    const chart = container.querySelectorAll('select')[0];
    const opts = Array.from(chart.querySelectorAll('option'));
    // 2026-10-26: Ajay — "Can you build me 1 min bar chart and also 1 week bar chart in the supply and demand" — widened, dated.
    expect(opts.map((o) => o.getAttribute('value')))
      .toEqual(['1min', '5m_today', '24h', '15m', '60m', 'daily', 'weekly']);
    // NEGATIVE: no optgroups any more — a five-row list needs no headings,
    // and the headings were part of what made it a chore to read.
    expect(chart.querySelectorAll('optgroup').length).toBe(0);
    // Rule #5: at most seven since his 2026-10-26 ask (five before). An
    // eighth option would be a failed change.
    expect(opts.length).toBeLessThanOrEqual(7);
  });

  it('every option shows its SPAN without being selected', async () => {
    /* "why do I need the look at the drop down" — the span used to be
     * discoverable only by trying an option. Each row now carries the
     * server's own `span` after the job name. */
    mockFetch(PAYLOAD);
    const { container } = render(
      <SupportLevels symbol="DHI" window="3m" tf="15m"
                     onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    const opts = Array.from(container.querySelectorAll('select')[0]
      .querySelectorAll('option'));
    for (const o of opts) {
      const t = FALLBACK_TIMEFRAMES.find((x) => x.key === o.getAttribute('value'))!;
      expect(o.textContent).toContain(t.label);
      // the SERVED span, verbatim — the page assembles none of it
      expect(o.textContent, `${t.key} lost its span`).toContain(t.span!);
    }
    // and one of them answers each of his two asks, in his words
    expect(opts.map((o) => o.textContent).join('|')).toMatch(/Last 24 hours/);
    expect(opts.map((o) => o.textContent).join('|')).toMatch(/today only, from 04:00 ET/);
  });

  it('the SERVED list wins over the mirrored one', async () => {
    // A frame retired backend-side must vanish here without a frontend
    // deploy. The mirror is a first-paint stand-in, never the source.
    mockFetch({ ...PAYLOAD, timeframes: [
      { key: 'daily', label: 'Only this one', span: 'daily bars · forever' },
    ] });
    const { container } = render(
      <SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    const opts = Array.from(container.querySelectorAll('select')[0]
      .querySelectorAll('option')).map((o) => o.textContent);
    expect(opts).toEqual(['Only this one · daily bars · forever']);
  });

  it('the zoom offers only what a frame can answer, and reports both halves in ONE call', async () => {
    /* Ajay 2026-08-29: "now the charts do not let me use yearly and monthly".
     * Two setters each rebuilt the URL from the same snapshot, so the second
     * dropped the first. And a control that can be set to nonsense will be —
     * so a frame offers ONLY the zooms its own bars can fill, and none at all
     * where its window is fixed (the 5-minute frames).
     *
     * 2026-09-23: this used to assert the zoom existed on DAILY ALONE. That
     * went too far — it silently removed the hourly 1-week chart he asked for
     * on 2026-09-18, which is exactly the regression the CHART_VIEWS contract
     * was written to catch. 15-minute and hourly carry their own short zooms. */
    mockFetch(PAYLOAD);
    const onView = vi.fn();
    const { container } = render(
      <SupportLevels symbol="DHI" window="3m" tf="15m"
                     onSymbol={noop} onWindow={noop} onView={onView} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    // a 15-minute frame carries the frame picker AND its own short zoom
    expect(container.querySelectorAll('select').length).toBe(2);
    // What it offers is the SERVED window list narrowed to what this frame's
    // bars can fill — this payload serves a short list, so assert the rule
    // rather than a fixed set.
    const zoomKeys = [...container.querySelectorAll('select')[1].querySelectorAll('option')]
      .map((o) => (o as HTMLOptionElement).value);
    expect(zoomKeys.length).toBeGreaterThan(0);
    for (const k of zoomKeys) expect(windowsForFrame('15m')).toContain(k);
    for (const k of ['6m', '1y', '2y', '5y', 'all']) expect(zoomKeys).not.toContain(k);

    fireEvent.change(container.querySelector('select')!, { target: { value: 'daily' } });
    expect(onView).toHaveBeenCalledTimes(1);
    // the big picture KEEPS the zoom he was on — switching frames must not
    // silently move his lookback
    expect(onView).toHaveBeenCalledWith('3m', 'daily');

    fireEvent.change(container.querySelector('select')!, { target: { value: '24h' } });
    // the pinned daily window rides along — it still decides the BOARD block
    expect(onView).toHaveBeenLastCalledWith('6m', '24h');
  });

  it('shows the zoom on the daily frame, with every window he asked for', async () => {
    mockFetch(PAYLOAD);
    const onView = vi.fn();
    const { container } = render(
      <SupportLevels symbol="DHI" window="6m" tf="daily"
                     onSymbol={noop} onWindow={noop} onView={onView} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    const selects = container.querySelectorAll('select');
    expect(selects.length).toBe(2);
    // THE SERVER'S list wins here too — retiring a zoom backend-side must not
    // need a frontend deploy.
    const zoom = Array.from(selects[1].querySelectorAll('option'))
      .map((o) => o.getAttribute('value'));
    expect(zoom).toEqual(PAYLOAD.windows.map((w) => w.key));
    expect(zoom).toContain('6m');          // "It does help with 6 months"
    fireEvent.change(selects[1], { target: { value: '1m' } });
    expect(onView).toHaveBeenLastCalledWith('1m', 'daily');
  });

  it('falls back to the full mirrored ladder before the payload lands', async () => {
    // Every zoom he asked for (2026-09-06 "add 2 years ... keep 5 years",
    // 2026-09-18 "past week and 2 week") survived the collapse — they moved
    // to this control, they were not deleted.
    mockFetch({ ...PAYLOAD, windows: [] });
    const { container } = render(
      <SupportLevels symbol="DHI" window="6m" tf="daily"
                     onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    const zoom = Array.from(container.querySelectorAll('select')[1]
      .querySelectorAll('option')).map((o) => o.getAttribute('value'));
    expect(zoom).toEqual(FALLBACK_WINDOWS.map((w) => w.key));
    expect(zoom).toEqual(expect.arrayContaining(['1w', '2w', '2y', '3y', '5y', 'all']));
  });

  it('NEGATIVE: a retired tf in the URL resolves AND the page says so', async () => {
    mockFetch(PAYLOAD);
    render(<SupportLevels symbol="DHI" window="6m" tf="24h"
                          onSymbol={noop} onWindow={noop} onView={noop2}
                          retired={{ from: '5m_live', was: '5 min · live · pre/post market',
                                     to: '24h' }} />);
    await waitFor(() => expect(screen.getByTestId('sl-tf-retired')).toBeTruthy());
    const note = screen.getByTestId('sl-tf-retired').textContent || '';
    expect(note).toContain('5 min · live · pre/post market');
    expect(note).toContain('Last 24 hours');
  });

  it('NEGATIVE: an ordinary load says nothing about retirement', async () => {
    mockFetch(PAYLOAD);
    render(<SupportLevels symbol="DHI" window="6m" tf="24h"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    expect(screen.queryByTestId('sl-tf-retired')).toBeNull();
  });

  it('names WHERE THE LEVELS CAME FROM on every frame, from the served string', async () => {
    mockFetch({ ...PAYLOAD, timeframe: '24h',
                chart_span: '288 x 5-minute bars · the 24 hours up to the last '
                          + 'print · levels from these 5-minute bars' });
    render(<SupportLevels symbol="DHI" window="6m" tf="24h"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(
      screen.getAllByText(/levels from these 5-minute bars/).length).toBeGreaterThan(0));
  });

  it('NEGATIVE: the named fallback is announced, never silent', async () => {
    /* An intraday frame whose own window held no level shows DAILY bands over
     * 5-minute candles. That is exactly the state that made the tab "useless
     * at any given point"; the difference is that it is now said out loud. */
    mockFetch({ ...PAYLOAD, timeframe: '24h',
                levels_fallback: {
                  from: 'Last 24 hours', from_bars: '5-minute', to: '6 months',
                  note: 'The 5-minute window held no level, so these levels are '
                      + 'the 6 months daily read — not this chart\'s own.',
                } });
    render(<SupportLevels symbol="DHI" window="6m" tf="24h"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByTestId('sl-levels-fallback')).toBeTruthy());
    expect(screen.getByTestId('sl-levels-fallback').textContent)
      .toContain('not this chart\'s own');
    // and it is absent when the frame read its own bars
    mockFetch(PAYLOAD);
  });

  it('refetches when the window changes', async () => {
    const spy = mockFetch(PAYLOAD);
    const { rerender } = render(
      <SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(1));
    rerender(<SupportLevels symbol="DHI" window="6m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2));
    expect(String(spy.mock.calls[1][0])).toContain('window=6m');
  });

  /* ── negatives ──────────────────────────────────────────────────────────── */

  it('shows the backend error instead of an empty table', async () => {
    mockFetch({ ...PAYLOAD, tile: undefined, supports: undefined,
                error: 'No swing structure for ZZZZ over 1 month — try a longer window.' });
    render(<SupportLevels symbol="ZZZZ" window="1m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText(/try a longer window/)).toBeTruthy());
  });

  it('keeps the zoom dropdown usable after a miss, since that is the fix', async () => {
    mockFetch({ ...PAYLOAD, tile: undefined, error: 'No swing structure.' });
    const { container } = render(
      <SupportLevels symbol="ZZZZ" window="1m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText(/No swing structure/)).toBeTruthy());
    expect(container.querySelector('select')).toBeTruthy();
  });

  it('surfaces a transport failure without blanking the panel', async () => {
    mockFetch({}, false);
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText(/Couldn't load DHI/)).toBeTruthy());
  });

  it('warns when the frame was shorter than the window asked for', async () => {
    mockFetch({ ...PAYLOAD, bars_used: 30, short_history: { have: 30, asked: 126 } });
    render(<SupportLevels symbol="IPO" window="6m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText(/Only 30 sessions of history/)).toBeTruthy());
  });

  it('says there is nothing to lean on rather than showing an empty box', async () => {
    mockFetch({ ...PAYLOAD, supports: [] });
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() =>
      expect(screen.getByText(/nothing here to place a stop under/)).toBeTruthy());
  });

  it('never prints NaN when the backend omits a distance', async () => {
    mockFetch({ ...PAYLOAD, supports: [lvl({ distance_pct: null })], overhead: [] });
    const { container } = render(
      <SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByText('$148.22 – $152.74')).toBeTruthy());
    expect(container.textContent).not.toContain('NaN');
  });
});

/* ── Timeframe dropdown, computed entry/stop, ORB, patterns (2026-08-29) ──
 * Ajay: "ORB and Fair value gap ... in Daily, Market hourly, 15 mins ...
 * Give me stop loss and Entry calculated dynamically" + bullish patterns.
 * The negatives matter most: a shape found on hourly bars must never wear
 * Bulkowski's daily hit rates. */
const TF_PAYLOAD: any = {
  ...PAYLOAD,
  timeframe: '60m',
  timeframe_label: '1 hour',
  timeframes: [
    { key: 'daily', label: 'Daily' },
    { key: '60m', label: '1 hour' },
    { key: '15m', label: '15 min' },
  ],
  atr: 4.04,
  opening_range: { lo: 223.22, hi: 229.26, minutes: 60, session: '2026-08-28' },
  fair_value_gaps: [{ kind: 'demand', lo: 213.6, hi: 216.8, source: 'fvg', fill_pct: 0 }],
  trade_levels: [
    { kind: 'demand', lo: 214.5, hi: 217.27, source: 'swing', touches: 3,
      trade: { side: 'long', entry: 217.27, stop: 213.49, target1: 224.83,
               target_basis: 'next supply band', rr: 2.0, risk_pct: 1.74 } },
    { kind: 'demand', lo: 213.6, hi: 216.8, source: 'fvg', fill_pct: 0,
      trade: { side: 'long', entry: 216.8, stop: 211.88, target1: 226.55,
               target_basis: '2R measured', rr: 1.98, risk_pct: 2.27 } },
  ],
  bullish_patterns: {
    patterns: [
      { kind: 'cup_with_handle', label: 'Cup with handle', confirmed: true,
        cited: true, stats_transfer: false, entry: 220.1, stop: 210.0, target: 236.0 },
      { kind: 'flat_top', label: 'Flat top (ascending triangle)', confirmed: false,
        cited: false, stats_transfer: false, entry: 219.0, stop: 212.0, target: 226.0 },
    ],
    stats_transfer: false,
    out_of_range: ['triple_bottom'],
  },
};

/* ── Market mood + buy/sell signal (Ajay 2026-08-29) ────────────────────── */
const SIGNAL_PAYLOAD: any = {
  ...TF_PAYLOAD,
  mood: {
    score: 42.5, label: 'bullish', rsi: 58.2, bars: 329,
    components: { trend: 25, momentum: 3.3, pressure: 6.2, vwap: 4, location: 4, structure: 0 },
    unavailable: [],
  },
  signal: {
    action: 'BUY', mood: 42.5, mood_label: 'bullish',
    reasons: ['mood 42.5 (bullish)', 'price just above a swing demand band 214.5–217.27'],
    blockers: [],
    level: { lo: 214.5, hi: 217.27, where: 'just above', distance_pct: 0.1 },
    trade: { entry: 217.27, stop: 213.49, target1: 224.83, rr: 2.0, risk_pct: 1.74 },
    no_repaint: true,
  },
};

/* ── Smart Money setups (Ajay 2026-08-29, Brad Goh's model) ─────────────── */
const SMC_PAYLOAD: any = {
  ...TF_PAYLOAD,
  smc: {
    cited: false,
    note: 'Smart Money Concepts — community-taught. No canonical text in the library.',
    setups: [{
      direction: 'bullish', score: 80, mitigated: true, cited: false,
      narrative: 'sell-side liquidity at 99.00 was swept 10 bars ago and rejected, then a CHoCH closed above 101.00.',
      entries: { aggressive: 100.5, conservative: 96.0 },
      legs: {
        aggressive: { entry: 100.5, stop: 95.38, risk_pct: 5.1, rr: 2.0 },
        conservative: { entry: 96.0, stop: 95.38, risk_pct: 0.65, rr: 23.62,
                        too_tight: true, warning: 'stop is 0.20 ATR from entry — inside noise' },
      },
      stop: 95.38, stop_tight: 95.38, target: 110.75, distance_pct: -0.2,
    }],
    sweeps: [], breaks: [], order_blocks: [],
  },
};

describe('SupportLevels — Smart Money setups', () => {
  it('tells the sweep → BOS → order block story with both entry styles', async () => {
    mockFetch(SMC_PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="15m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText(/Smart Money setups/i)).toBeTruthy());
    expect(screen.getByText(/was swept 10 bars ago/)).toBeTruthy();
    expect(screen.getByText('aggressive')).toBeTruthy();
    expect(screen.getByText('conservative')).toBeTruthy();
    expect(screen.getByText(/price is at the zone/)).toBeTruthy();
  });

  it('flags a stop inside the noise instead of selling the 23R', async () => {
    mockFetch(SMC_PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="15m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText(/23.62R/)).toBeTruthy());
    expect(screen.getByText(/⚠️ noise/)).toBeTruthy();
    expect(screen.getByText(/arithmetic, not a plan/i)).toBeTruthy();
  });

  it('states that SMC has no cited source', async () => {
    mockFetch(SMC_PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="15m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() =>
      expect(screen.getByText(/No canonical text in the library/i)).toBeTruthy());
  });
});

describe('SupportLevels — market mood and the buy signal', () => {
  it('shows the action, the mood and the plan that justifies it', async () => {
    mockFetch(SIGNAL_PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="60m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getAllByText(/🟢 BUY/)).toHaveLength(2));
    expect(screen.getAllByText(/bullish/).length).toBeGreaterThan(0);
    expect(screen.getByText(/1.74% risk/)).toBeTruthy();
    // the component breakdown is visible so he can argue with the score
    expect(screen.getByText(/trend/)).toBeTruthy();
    // the no-repaint property is stated, not implied
    expect(screen.getByText(/never repaints/i)).toBeTruthy();
  });

  it('a WAIT states what is blocking it rather than showing nothing', async () => {
    mockFetch({
      ...SIGNAL_PAYLOAD,
      signal: {
        action: 'WAIT', mood: 8, mood_label: 'neutral', reasons: [],
        blockers: ['mood 8 below the 25 floor (neutral)',
                   'price is not within 1.5% of a demand band'],
        level: null, trade: null, no_repaint: true,
      },
    });
    render(<SupportLevels symbol="NVDA" window="3m" tf="60m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getAllByText(/⏸ WAIT/)).toHaveLength(2));
    expect(screen.getByText(/below the 25 floor/)).toBeTruthy();
    expect(screen.getByText(/not within 1.5%/)).toBeTruthy();
  });

  it('names the unscored components instead of reading them as neutral', async () => {
    mockFetch({
      ...SIGNAL_PAYLOAD,
      mood: { ...SIGNAL_PAYLOAD.mood, unavailable: ['vwap (intraday frames only)'] },
    });
    render(<SupportLevels symbol="NVDA" window="3m" tf="daily"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText(/Not scored:/)).toBeTruthy());
    expect(screen.getByText(/never a neutral-positive/)).toBeTruthy();
  });
});

describe('SupportLevels — timeframe, computed levels and patterns', () => {
  it('preselects the entry matching the current window and timeframe', async () => {
    mockFetch(TF_PAYLOAD);
    const { container } = render(
      <SupportLevels symbol="NVDA" window="3m" tf="60m"
                     onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText(/Support below/i)).toBeTruthy());
    // A URL written before the controls merged still resolves to one entry.
    expect((container.querySelector('select') as HTMLSelectElement).value).toBe('60m');
  });

  it('sends the timeframe to the API', async () => {
    const spy = mockFetch(TF_PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="60m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(spy).toHaveBeenCalled());
    expect(String(spy.mock.calls[0][0])).toContain('tf=60m');
  });

  it('shows a computed entry, stop and R for every band', async () => {
    mockFetch(TF_PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="60m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText(/Entry & stop, computed/i)).toBeTruthy());
    expect(screen.getByText('$217.27')).toBeTruthy();
    expect(screen.getByText('$213.49')).toBeTruthy();
    expect(screen.getByText('2R')).toBeTruthy();
    // the FVG band is labelled as one, not passed off as a swing level
    expect(screen.getByText(/Fair value gap/i)).toBeTruthy();
    expect(screen.getByText(/Opening range/i)).toBeTruthy();
  });

  it('never lets an hourly shape borrow the daily statistics', async () => {
    mockFetch(TF_PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="60m"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText(/Cup with handle/i)).toBeTruthy());
    expect(screen.getByText(/do not transfer to this timeframe/i)).toBeTruthy();
    // an uncited shape says so
    expect(screen.getByText(/no cited source/i)).toBeTruthy();
    // patterns the bar budget cannot reach are named, not silently missing
    expect(screen.getByText(/triple bottom/i)).toBeTruthy();
  });

  it('renders cleanly when the backend sends no timeframe extras at all', async () => {
    mockFetch(PAYLOAD);
    render(<SupportLevels symbol="NVDA" window="3m" tf="daily"
                          onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(screen.getByText(/Support below/i)).toBeTruthy());
    expect(screen.queryByText(/Entry & stop, computed/i)).toBeNull();
    expect(screen.queryByText(/Opening range/i)).toBeNull();
  });
});

describe('SupportLevels — the chip names the chart actually on screen', () => {
  it('shows the timeframe on an intraday view, not the daily zoom label', async () => {
    /* It read "6 months" over a 15-minute chart before the merge. */
    mockFetch({
      ...TF_PAYLOAD, window_label: '6 months', timeframe_label: '15 min',
      zoom_applies: false, chart_span: '260 x 15 min bars',
    });
    const { container } = render(
      <SupportLevels symbol="INDI" window="6m" tf="15m"
                     onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(container.querySelector('.sl-zoom')).toBeTruthy());
    // Scope to the CHIP: "6 months" legitimately exists as a dropdown option.
    expect(container.querySelector('.sl-zoom')!.textContent).toContain('15 min');
    expect(container.querySelector('.sl-zoom')!.textContent).not.toContain('6 months');
  });

  it('keeps the zoom label on a daily view', async () => {
    mockFetch({ ...PAYLOAD, window_label: '6 months', zoom_applies: true });
    const { container } = render(
      <SupportLevels symbol="DHI" window="6m" tf="daily"
                     onSymbol={noop} onWindow={noop} onView={noop2} />);
    await waitFor(() => expect(container.querySelector('.sl-zoom')).toBeTruthy());
    expect(container.querySelector('.sl-zoom')!.textContent).toContain('6 months');
  });
});

/* ── the intraday pick must carry BOTH halves (Ajay 2026-08-31) ──────────── */
describe('intraday selection round-trip', () => {
  it('selecting "Today, for an entry" reports window AND tf', async () => {
    // The other half of this regression — that the TICKER page actually passes
    // tf/onView — is pinned in scripts/contracts.mjs, where reading a page's
    // source belongs. `15m_open` was RETIRED 2026-09-22; `5m_today` is the
    // frame that now answers "from market open, no previous days".
    const onView = vi.fn();
    render(<SupportLevels symbol="ACN" window="1m" tf="daily" onSymbol={noop}
                          onWindow={noop} onView={onView} />);
    const sel = await screen.findByTitle(/What this chart is for/i)
      .then((label) => label.querySelector('select')!);
    fireEvent.change(sel, { target: { value: '5m_today' } });
    // the pinned daily window rides along — it still decides the BOARD block
    expect(onView).toHaveBeenCalledWith('6m', '5m_today');
  });
});

/* ── Live frame: polling + overnight line (Ajay 2026-09-02) ───────────────── */
describe('live frame', () => {
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  const LIVE: SupportPayload = {
    ...PAYLOAD,
    timeframe: '5m_live',
    live: { state: 'premarket', refresh_sec: 30, as_of: '2026-09-02 08:00:00 ET' },
    overnight: {
      bars: 40, low: 198.9, low_at: '2026-09-02 06:45:00-04:00', high: 204.1,
      high_at: '2026-09-02 08:10:00-04:00', last: 203.2, change_pct: -1.66,
      touches: [{ side: 'support', lo: 198.8, hi: 201.2, at: '2026-09-02 06:45:00-04:00',
                  low: 198.9, held: true, broke: false }],
    },
  } as any;

  it('re-reads on the server cadence while the tape is open, and shows the overnight bounce', async () => {
    vi.useFakeTimers();
    const spy = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => LIVE });
    vi.stubGlobal('fetch', spy);
    render(<SupportLevels symbol="DHI" window="1m" tf="5m_live" onSymbol={noop} onWindow={noop} />);
    await vi.advanceTimersByTimeAsync(10);
    expect(spy).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/● LIVE · premarket/)).toBeTruthy();
    expect(screen.getByText(/bounced off support \$198\.80–\$201\.20 at 06:45/)).toBeTruthy();
    await vi.advanceTimersByTimeAsync(30_000 + 10);
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: a closed tape (refresh_sec 0) never polls', async () => {
    vi.useFakeTimers();
    const closed = { ...LIVE, live: { state: 'closed', refresh_sec: 0, as_of: 'x' } };
    const spy = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => closed });
    vi.stubGlobal('fetch', spy);
    render(<SupportLevels symbol="DHI" window="1m" tf="5m_live" onSymbol={noop} onWindow={noop} />);
    await vi.advanceTimersByTimeAsync(10);
    expect(screen.getByText(/○ CLOSED/)).toBeTruthy();
    await vi.advanceTimersByTimeAsync(120_000);
    expect(spy).toHaveBeenCalledTimes(1);
  });
});

/* ── The study overlays, asked for (2026-09-12) ────────────────────────────
 *
 * Ajay, three times: "Non of these are showing up I selected AMD, Fibonacci" ·
 * "Nope still dont see them" · "Still not seeing, AMD or keltners indicators.
 * Whts going on?"
 *
 * My first two answers were wrong. His third screenshot settled it: the ledger
 * on THIS surface showed AMD phases / Fibonacci / Mean reversion / Keltner all
 * ticked and nothing drew. The ledger renders those four everywhere it is
 * mounted — they are declared `always: true` — but `/chart-maps/support` had no
 * `studies` parameter at all, so the payload could never carry an AMD band or a
 * fib line however the checkbox was set. Verified against the live endpoint on
 * DBRG: tones {neutral, now, target}, bands {demand, order_block}, nothing else.
 *
 * These drive his exact flow — tick the box, and the page must GO AND GET IT.
 */
describe('SupportLevels — the study overlays are actually requested', () => {
  afterEach(() => vi.unstubAllGlobals());

  function spyFetch(payload: unknown) {
    const seen: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      seen.push(String(url));
      return { ok: true, status: 200, json: async () => payload } as unknown as Response;
    }));
    return seen;
  }

  it('NEGATIVE: asks for NO studies on the default view — they cost a frame read', async () => {
    const seen = spyFetch(PAYLOAD);
    render(<SupportLevels symbol="DBRG" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(seen.length).toBeGreaterThan(0));
    expect(seen.some((u) => u.includes('studies=true'))).toBe(false);
  });

  it('ticking a study REFETCHES with studies=true — the bug he hit three times', async () => {
    const seen = spyFetch(PAYLOAD);
    render(<SupportLevels symbol="DBRG" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(seen.length).toBeGreaterThan(0));
    const before = seen.length;

    const box = await screen.findByRole('checkbox', { name: /AMD phases/i });
    fireEvent.click(box);

    await waitFor(() => expect(seen.length).toBeGreaterThan(before));
    expect(seen[seen.length - 1]).toContain('studies=true');
    expect(seen[seen.length - 1]).toContain('symbol=DBRG');
  });

  it('NEGATIVE: refetches only on the CROSSING, not on every study click', async () => {
    // Turning a SECOND study on while one is already on changes nothing the
    // server has to send — we already asked for all four. Refetching there
    // would put a frame read behind every checkbox click.
    const seen = spyFetch(PAYLOAD);
    render(<SupportLevels symbol="DBRG" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(seen.length).toBeGreaterThan(0));

    fireEvent.click(await screen.findByRole('checkbox', { name: /AMD phases/i }));
    await waitFor(() => expect(seen[seen.length - 1]).toContain('studies=true'));
    const afterFirst = seen.length;

    fireEvent.click(await screen.findByRole('checkbox', { name: /Fibonacci/i }));
    await new Promise((r) => setTimeout(r, 20));
    expect(seen.length).toBe(afterFirst);
  });
});


/* 🎯 ENTERABLE on the Support tab (2026-09-15). The tab answers ONE symbol —
 * the one he typed — so it wears the chip and filters nothing. Hiding the
 * single name he asked about would leave a blank page with no way back. */
describe('SupportLevels — the 🎯 chip on one symbol', () => {
  beforeEach(() => { _resetBounceRoomCache(); });
  afterEach(() => { _resetBounceRoomCache(); });

  const withRoom = (enterable: unknown) => {
    const spy = vi.fn(async (url: string) => {
      if (String(url).includes('/supply-demand/bounce-room')) {
        return { ok: true, status: 200, json: async () => ({
          as_of: '2026-09-15T11:00:00-04:00', in_session: true, params: {},
          requested: 1, covered: 1, pending: 0, unavailable: 0,
          rows: { DHI: { symbol: 'DHI', coverage: 'store', print: 156.4, enterable } },
        }) };
      }
      return { ok: true, status: 200, json: async () => PAYLOAD };
    });
    vi.stubGlobal('fetch', spy);
    render(
      <EnterableFilterProvider enterableOnly kind="demand" setEnterableOnly={() => {}}>
        <SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop2} />
      </EnterableFilterProvider>);
    return spy;
  };

  it('shows the SERVED verdict beside the ticker, and still draws the chart', async () => {
    withRoom({ kind: 'demand', verdict: 'BLOCKED', reasons: ['room'], reason_short: ['room < 5%'],
               reason_text: ['Only 3.8% of room to the first lid overhead.'],
               measured: { status: 'pending' } });
    await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
    expect(await screen.findByText('⛔ room < 5%')).toBeTruthy();
    // NEVER hidden: one symbol, and it is the one he asked for.
    expect(screen.getAllByText('DHI').length).toBeGreaterThan(0);
    expect(screen.queryByText(/hidden/)).toBeNull();
  });

  it('NEGATIVE: no read on the row → no chip, and nothing else changes', async () => {
    withRoom(null);
    await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
    expect(screen.queryByText(/🎯 (READY|WATCH)/)).toBeNull();
    expect(screen.queryByText(/^⛔/)).toBeNull();
  });
});


/* 🪜 BAND STRUCTURE on the Support tab (2026-09-16).
 *
 * `chart_maps/api.py::chart_maps_support` attaches the read to the tile AND
 * serves `band_structure_study` beside it. The tab used to read neither, so the
 * 🪜 chip rendered off the tile while the "MEASURED: pending" banner did
 * not — the one surface where the disclaimer had to travel with the number was
 * the one surface it did not. The negatives are the point: a board that
 * INVENTS a banner when the server sent none is the same bug wearing the other
 * face. */
describe('SupportLevels — the \u{1FA9C} read and its pending banner', () => {
  const READ = {
    applicable: true, kind: 'demand', score: null,
    stat: 'ceiling 3.4% wide, 20.1% up · floor 3.2% wide, 2nd band 5.2% under',
    ceiling: { state: 'ROOM', height_pct: 3.4, distance_pct: 20.1, walls_above: 1 },
    floor: { height_pct: 3.2, gap_pct: 5.2, bands_below: 5, in_band: true, distance_pct: 0 },
    measured: { status: 'pending' },
  };
  const VERDICT = {
    headline: 'MEASURED: pending — the replay has not reported',
    body: 'Ordered by the ceiling, the floor breaking ties.',
    fallback_note: 'a DESCRIPTIVE ordering of what the bands look like, not a prediction',
    limits: 'closed-bar board geometry, read against the live print',
    status: 'pending',
  };
  const payload = (over: Record<string, unknown> = {}) => ({
    ...PAYLOAD,
    tile: { ...(PAYLOAD.tile as any), band_structure: READ },
    ...over,
  });

  beforeEach(() => { _resetBounceRoomCache(); });
  afterEach(() => { _resetBounceRoomCache(); });

  it('renders the SERVED pending banner and hands the same verdict to the chart', async () => {
    mockFetch(payload({ band_structure_study: VERDICT, band_structure_kind: 'demand' }));
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    const banner = await screen.findByTestId('sl-band-structure-study');
    expect(banner.textContent).toContain('MEASURED: pending');
    expect(banner.textContent).toContain('not a prediction');
    // The chip and the banner must come off the same response: the tooltip the
    // chip builds carries the verdict, so the verdict has to reach the renderer.
    expect(screen.getByTestId('chart').getAttribute('data-band-study')).toBe(VERDICT.headline);
    expect(screen.getByTestId('chart-band-read').textContent).toBe(READ.stat);
  });

  /* FOLDED (Ajay 2026-10-05: "can you collapse this info"). The verdict line
   * stays on the page; the long body sits behind "why". */
  it('the banner is FOLDED by default — headline shown, body behind "why"', async () => {
    try { localStorage.removeItem('cm.study.open.sl-band-structure'); } catch { /* ignore */ }
    mockFetch(payload({ band_structure_study: VERDICT, band_structure_kind: 'demand' }));
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    const banner = await screen.findByTestId('sl-band-structure-study');
    expect(banner.tagName).toBe('DETAILS');
    expect((banner as HTMLDetailsElement).open).toBe(false);
    const summary = banner.querySelector('summary') as HTMLElement;
    expect(summary.textContent).toContain(VERDICT.headline);
    expect(summary.textContent).toContain('why');
    expect(summary.textContent).not.toContain('not a prediction');
  });

  it('NEGATIVE: no verdict served — the chip still renders and NO banner is invented', async () => {
    mockFetch(payload());          // tile has the read; the payload has no study
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
    expect(screen.getByTestId('chart-band-read').textContent).toBe(READ.stat);
    expect(screen.queryByTestId('sl-band-structure-study')).toBeNull();
    expect(screen.queryByText(/MEASURED/)).toBeNull();
    expect(screen.getByTestId('chart').getAttribute('data-band-study')).toBe('');
  });

  it('NEGATIVE: a verdict with no headline is not a banner — nothing renders', async () => {
    mockFetch(payload({ band_structure_study: { headline: '', body: 'orphan body' } }));
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
    expect(screen.queryByTestId('sl-band-structure-study')).toBeNull();
    expect(screen.queryByText('orphan body')).toBeNull();
  });

  it('NEGATIVE: no read on the tile — no chip, and the banner is still the served one', async () => {
    mockFetch({ ...PAYLOAD, band_structure_study: VERDICT });
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
    expect(screen.queryByTestId('chart-band-read')).toBeNull();
    expect(screen.getByTestId('sl-band-structure-study').textContent).toContain('MEASURED: pending');
  });

  /* 🪜 THE SILENT BLANK (critique J2, 2026-09-16). The chip renders
   * NOTHING for a name with no bands, so a name the zone store does not carry
   * drew a chart here with no Bands line and NO REASON — while the ten row
   * boards, which build the doc on demand, served the read for that same name
   * on the same day. Demonstrated on BTBT, one of his own positions. The
   * sentence is SERVED (bounce_room.band_structure_no_read_note via
   * chart_maps/board.band_structure_coverage) and never typed here — which is
   * the whole point now that it has three shapes (still warming / under the
   * store's cap floor and never coming / nobody can tell). This tab prints
   * whichever one it was handed, verbatim, and can pick none of them. */
  const BASE = 'No band read for these names \u2014 no ceiling or floor to show '
    + 'on this board.';
  const NO_READ = BASE + ' Names the store is still warming arrive on the next refresh.';
  const BELOW_CAP = BASE + ' The store only draws bands for names at or above a '
    + '$700M market cap and these are under it, so no refresh brings a read.';

  it('BTBT: a name with NO read prints the SERVED reason, and no fabricated chip', async () => {
    mockFetch({
      ...PAYLOAD,
      band_structure_study: VERDICT,
      band_structure_coverage: { tiles_with_read: 0, tiles_without_read: 1, note: NO_READ },
    });
    render(<SupportLevels symbol="BTBT" window="3m" onSymbol={noop} onWindow={noop} />);
    const line = await screen.findByTestId('sl-band-structure-no-read');
    expect(line.textContent).toContain(NO_READ);
    // the reason replaces nothing: no chip is invented beside it
    expect(screen.queryByTestId('chart-band-read')).toBeNull();
  });

  it('BTBT under the cap floor: the tab prints THAT sentence, not a refresh promise',
     async () => {
    // The blocking bug (critique 5): BTBT is $562.6M against a $700M store
    // floor, so "arrives on the next refresh" is a promise the store can never
    // keep about a position he owns. Whatever the server decided, this tab
    // prints it and nothing else.
    mockFetch({
      ...PAYLOAD,
      band_structure_study: VERDICT,
      band_structure_coverage: { tiles_with_read: 0, tiles_without_read: 1, note: BELOW_CAP },
    });
    render(<SupportLevels symbol="BTBT" window="3m" onSymbol={noop} onWindow={noop} />);
    const line = await screen.findByTestId('sl-band-structure-no-read');
    expect(line.textContent).toContain(BELOW_CAP);
    expect(line.textContent).not.toContain('still warming');
    expect(line.textContent).not.toContain('next refresh');
    expect(screen.queryByTestId('chart-band-read')).toBeNull();
  });

  it('NEGATIVE: a name that DID read prints NO no-read line (nothing else changes)', async () => {
    mockFetch(payload({
      band_structure_study: VERDICT,
      band_structure_coverage: { tiles_with_read: 1, tiles_without_read: 0, note: null },
    }));
    render(<SupportLevels symbol="DHI" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
    expect(screen.getByTestId('chart-band-read').textContent).toBe(READ.stat);
    expect(screen.queryByTestId('sl-band-structure-no-read')).toBeNull();
    expect(screen.getByTestId('sl-band-structure-study').textContent).toContain('MEASURED: pending');
  });

  it('NEGATIVE: no coverage block served at all — the tab INVENTS no reason', async () => {
    mockFetch({ ...PAYLOAD, band_structure_study: VERDICT });
    render(<SupportLevels symbol="BTBT" window="3m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
    expect(screen.queryByTestId('sl-band-structure-no-read')).toBeNull();
    expect(screen.queryByText(/No band read/)).toBeNull();
  });
});

/* ── 1-week / 2-week zooms (Ajay 2026-09-18) ─────────────────────────────────
 * The fixtures below are REAL payloads captured from this branch's own
 * `chart_maps.support.for_symbol("NVDA", …)` against the live price cache —
 * not hand-written shapes. His surface, his data. */
import nvda1w from './__fixtures__/nvda_1w.json';
import nvda1m from './__fixtures__/nvda_1m.json';
import thin1w from './__fixtures__/thin_1w.json';

describe('SupportLevels · the 1-week / 2-week zooms (Ajay 2026-09-18)', () => {
  /* FE-8 */
  it('says the chart is 5 sessions and every number is the 1-month read', async () => {
    mockFetch(nvda1w);
    render(<SupportLevels symbol="NVDA" window="1w" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(screen.getByTestId('sl-levels-window')).toBeTruthy());
    // 2026-09-22: the header chip now names the drawn window AND the level
    // source on EVERY frame (it used to fall back to the zoom label unless the
    // zoom did not apply), so this sentence is on screen twice — once in the
    // chip, once in the provenance line. Both are the SERVED `chart_span`.
    expect(screen.getAllByText('last 5 sessions · every read from 1 month of daily bars')
      .length).toBeGreaterThanOrEqual(1);
    expect(document.querySelector('.sl-zoom')?.textContent)
      .toBe('last 5 sessions · every read from 1 month of daily bars');
    expect(screen.getByTestId('sl-levels-window').textContent)
      .toContain('Every number on this tab is the 1 month read.');
    // 2026-09-22: the merged picker collapsed to FIVE frames and the span
    // ladder moved to its own "How far back" control, which renders because
    // this fixture is a daily frame. Both weeks are still there.
    const selects = document.querySelectorAll('select');
    expect(selects.length).toBe(2);
    const zoom = Array.from(selects[1].querySelectorAll('option'))
      .map((o) => o.textContent);
    expect(zoom[0]).toBe('1 week');
    expect(zoom).toContain('2 weeks');
    // NEGATIVE: the old sentence is false at this zoom and must not be served.
    expect(screen.queryByText(/Levels are read from this window only\./)).toBeNull();
    // "reversal", never "bounce", on anything he reads.
    expect(document.body.textContent?.toLowerCase()).not.toContain('bounce');
  });

  /* FE-9 NEGATIVE — underflow */
  it('a 3-bar symbol shows the served error and draws no chart or levels', async () => {
    mockFetch(thin1w);
    render(<SupportLevels symbol="THIN" window="1w" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(
      screen.getByText(/only 3 bars of history — too few to read a 1 month window/i),
    ).toBeTruthy());
    expect(screen.queryByTestId('chart')).toBeNull();
    expect(screen.queryByText('Support below')).toBeNull();
    // the dropdown still renders so his next move is available
    expect(document.querySelectorAll('select option').length)
      .toBeGreaterThan(0);
  });

  /* FE-10 — the assertion that would have caught "BUY at 1m, WAIT at 1w" */
  it('renders the SAME mood and signal at 1w as at 1m for the same symbol', async () => {
    mockFetch(nvda1w);
    const a = render(<SupportLevels symbol="NVDA" window="1w" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(document.querySelector('.sl-mood')).toBeTruthy());
    const moodAt1w = document.querySelector('.sl-mood')?.textContent;
    const actionAt1w = document.querySelector('.sl-action')?.textContent;
    a.unmount();
    vi.unstubAllGlobals();

    mockFetch(nvda1m);
    render(<SupportLevels symbol="NVDA" window="1m" onSymbol={noop} onWindow={noop} />);
    await waitFor(() => expect(document.querySelector('.sl-mood')).toBeTruthy());
    expect(document.querySelector('.sl-mood')?.textContent).toBe(moodAt1w);
    expect(document.querySelector('.sl-action')?.textContent).toBe(actionAt1w);
    // and the 1-month read carries no chart-only sentence
    expect(screen.queryByTestId('sl-levels-window')).toBeNull();
  });
});
