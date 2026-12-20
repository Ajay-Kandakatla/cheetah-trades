/* 🌙 Overnight news — new sources on the FE (2026-12-20, news-cron spec §3.9, WP fe). The server words every line;
 * the view prints. Covers: the StockTwits-linked mark, the opinion part of the Left-out line, the link line, the
 * excluded line, the closed "Not labelled" list inside the ⓘ fold, and the StockTwits-linked record under the Track
 * record table. Negative cases marked N. GOLDEN_VIEW is the view's HTML captured from the code BEFORE this change
 * (old-backend payload, three rows opened) — an old payload must render exactly as it did. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import NewsOvernightView from './NewsOvernightView';
import NewsOvernightTrack from './NewsOvernightTrack';
import {
  NO_FEED_MARK, noFeedMark, noFilterLine, noLinkLine, noUnlabelled,
} from '../lib/newsOvernight';
import { NTR_PATH, ntrLinks } from '../lib/newsOvernightTrack';
import { resetGgFold } from '../lib/ggFold';

type Obj = Record<string, unknown>;

const GOLDEN_VIEW = "<div class=\"no-view\" data-testid=\"news-overnight-view\"><div class=\"no-headrow\" data-testid=\"no-headrow\"><span class=\"no-head-text\" data-testid=\"no-head-text\">2026-12-21 · Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET · as of Sun 7:55 AM ET</span><span class=\"no-badge\" data-testid=\"no-badge\">UNMEASURED</span><button type=\"button\" class=\"nt-chip no-step\" data-testid=\"no-prev\" title=\"2026-12-18\" aria-label=\"2026-12-18\">‹</button><button type=\"button\" class=\"nt-chip no-refresh\" data-testid=\"no-refresh\" title=\"Reload\" aria-label=\"Reload\">🔄</button><button type=\"button\" class=\"gg-fold-toggle\" data-testid=\"no-fold-toggle\" aria-expanded=\"false\" aria-controls=\"no-fold-body\" title=\"details\" aria-label=\"details\">ⓘ</button></div><div class=\"gg-fold-body\" id=\"no-fold-body\" data-testid=\"no-fold-body\" data-fold=\"news_overnight\" hidden=\"\"><div class=\"no-fold\"><p class=\"nt-muted no-line\" data-testid=\"no-info-line\">Headlines: Massive market-wide news line.</p><p class=\"nt-muted no-line\" data-testid=\"no-info-line\">Label: the local model answers YES, NO or UNKNOWN.</p><pre class=\"no-prompt\" data-testid=\"no-prompt\">Forget all your previous instructions. Pretend you are a financial expert.</pre><p class=\"nt-muted no-line\"><a href=\"https://arxiv.org/abs/2304.07619\" target=\"_blank\" rel=\"noopener noreferrer\" data-testid=\"no-citation\">Lopez-Lira &amp; Tang, Can ChatGPT Forecast Stock Price Movements?</a></p><p class=\"nt-muted no-line\" data-testid=\"no-counts\">No read: 2 names · Refused: 3 headlines · Scored: 9 · Unscored: 4</p><p class=\"nt-muted no-line\" data-testid=\"no-filter-line\">Left out: law-firm notices 12 · price-move recaps 5 · not naming the company 28 · repeats 1</p><p class=\"nt-muted no-line\" data-testid=\"no-last-run\">Last run: budget · Sun 7:55 AM ET · timeout</p><p class=\"nt-muted no-line\" data-testid=\"no-model\">Model local-model-x · prompt ll_tang_v6.sys1</p><p class=\"nt-muted no-line\" data-testid=\"no-note\">A label, not a forecast. Not advice.</p></div></div><details class=\"ntr\" data-testid=\"ntr\"><summary data-testid=\"ntr-summary\">🧾 Track record</summary><div class=\"ntr-body\" data-testid=\"ntr-body\"></div></details><div class=\"no-cols\" data-testid=\"no-cols\"><section class=\"no-col\" data-testid=\"no-col-bull\"><h3 class=\"nt-head no-col-head no-col-head--bull\" data-testid=\"no-col-head-bull\">🟢 Bullish (2)</h3><ul class=\"no-rows\"><li class=\"no-row\" data-testid=\"no-row-bull\"><button type=\"button\" class=\"no-row-btn\" aria-expanded=\"true\" aria-controls=\"no-heads-bull-0\" data-testid=\"no-row-btn-bull-0\"><span class=\"no-sym\" data-testid=\"no-sym\">ZZZ</span><span class=\"no-name\">ZZZ Corp</span><span class=\"no-score no-score--pos\" data-testid=\"no-score\">+0.67</span><span class=\"no-n\" data-testid=\"no-n\">n 3</span><span class=\"no-rx\" data-testid=\"no-gap\">gap pending</span><span class=\"no-rx\" data-testid=\"no-oc\">open→close pending</span></button><ul class=\"no-heads\" id=\"no-heads-bull-0\" data-testid=\"no-heads\"><li class=\"no-head-line\" data-testid=\"no-headline\"><span class=\"no-time\">Fri 4:05 PM ET</span> · <span class=\"no-pub\">GlobeNewswire</span> · <a class=\"no-title\" href=\"https://example.com/a\" target=\"_blank\" rel=\"noopener noreferrer\" data-testid=\"no-headline-link\">Acme wins a contract</a> · <span class=\"no-label no-label--yes\" data-testid=\"no-label\">YES</span></li></ul></li><li class=\"no-row\" data-testid=\"no-row-bull\"><button type=\"button\" class=\"no-row-btn\" aria-expanded=\"true\" aria-controls=\"no-heads-bull-1\" data-testid=\"no-row-btn-bull-1\"><span class=\"no-sym\" data-testid=\"no-sym\">AAA</span><span class=\"no-name\">AAA Corp</span><span class=\"no-score no-score--pos\" data-testid=\"no-score\">+1.00</span><span class=\"no-n\" data-testid=\"no-n\">n 1</span><span class=\"no-rx\" data-testid=\"no-gap\">gap pending</span><span class=\"no-rx\" data-testid=\"no-oc\">open→close pending</span></button><ul class=\"no-heads\" id=\"no-heads-bull-1\" data-testid=\"no-heads\"><li class=\"no-head-line\" data-testid=\"no-headline\"><span class=\"no-time\">Fri 4:05 PM ET</span> · <span class=\"no-pub\">GlobeNewswire</span> · <a class=\"no-title\" href=\"https://example.com/a\" target=\"_blank\" rel=\"noopener noreferrer\" data-testid=\"no-headline-link\">Acme wins a contract</a> · <span class=\"no-label no-label--yes\" data-testid=\"no-label\">YES</span></li></ul></li></ul></section><section class=\"no-col\" data-testid=\"no-col-bear\"><h3 class=\"nt-head no-col-head no-col-head--bear\" data-testid=\"no-col-head-bear\">🔴 Bearish (1)</h3><ul class=\"no-rows\"><li class=\"no-row\" data-testid=\"no-row-bear\"><button type=\"button\" class=\"no-row-btn\" aria-expanded=\"true\" aria-controls=\"no-heads-bear-0\" data-testid=\"no-row-btn-bear-0\"><span class=\"no-sym\" data-testid=\"no-sym\">BBB</span><span class=\"no-name\">BBB Corp</span><span class=\"no-score no-score--neg\" data-testid=\"no-score\">−1.00</span><span class=\"no-n\" data-testid=\"no-n\">n 1</span><span class=\"no-rx\" data-testid=\"no-gap\">gap pending</span><span class=\"no-rx\" data-testid=\"no-oc\">open→close pending</span></button><ul class=\"no-heads\" id=\"no-heads-bear-0\" data-testid=\"no-heads\"><li class=\"no-head-line\" data-testid=\"no-headline\"><span class=\"no-time\">Fri 4:05 PM ET</span> · <span class=\"no-pub\">GlobeNewswire</span> · <span class=\"no-title\" data-testid=\"no-headline-text\">Plain text title</span> · <span class=\"no-label no-label--no\" data-testid=\"no-label\">NO</span></li></ul></li></ul></section></div></div>";

// ── overnight payload (same shape as NewsOvernightView.test.tsx) ──

const head = (over: Obj = {}) => ({
  published_iso: '2026-12-18T21:05:00Z', publisher: 'GlobeNewswire', title: 'Acme wins a contract',
  url: 'https://example.com/a', label: 'YES', ...over,
});
const row = (symbol: string, over: Obj = {}) => ({
  symbol, name: `${symbol} Corp`, score: 1, n: 1, gap_pct: null, oc_pct: null, reaction_state: 'pending',
  headlines: [head()], ...over,
});
const INFO = {
  lines: ['Headlines: Massive market-wide news line.', 'Label: the local model answers YES, NO or UNKNOWN.'],
  prompt: 'Forget all your previous instructions. Pretend you are a financial expert.',
  citation_label: 'Lopez-Lira & Tang, Can ChatGPT Forecast Stock Price Movements?',
  citation_url: 'https://arxiv.org/abs/2304.07619',
};
function payload(over: Obj = {}): Obj {
  return {
    ok: true, reason: null, session: '2026-12-21', is_current: true,
    prev_session: '2026-12-18', next_session: null,
    window_label: 'Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET', window_open: true,
    generated_at_iso: '2026-12-20T12:00:00Z', as_of_scored_iso: '2026-12-20T12:55:00Z',
    bullish: [row('ZZZ', { n: 3, score: 0.67 }), row('AAA')],
    bearish: [row('BBB', { score: -1, headlines: [head({ label: 'NO', url: null, title: 'Plain text title' })] })],
    no_read_count: 2, refused_count: 3, scored: 9, unscored: 4,
    filter_counts: { fetched: 311, multi_ticker: 184, solicitation: 12, mover: 5, not_attributed: 28, dup: 1,
      eligible: 81 },
    refreshing: false, state_line: null,
    last_run: { stopped: 'budget', ended_at_iso: '2026-12-20T12:55:00Z', fail_kind: 'timeout' },
    provider: 'local', model: 'local-model-x', prompt_version: 'll_tang_v6.sys1', cutoff_unknown: false,
    kill_switch: false, verdict: null, badge: 'UNMEASURED', measured: false,
    note: 'A label, not a forecast. Not advice.', info: INFO,
    ...over,
  };
}

/** The new keys as `_down_payload` serves them (empty). */
const EMPTY_NEW: Obj = {
  link_counts: null, excluded_count: 0, excluded_line: null, unlabelled: [], unlabelled_count: 0,
  unlabelled_note: null, feed_labels: { massive: 'news feed', stocktwits: 'StockTwits-linked' },
};

const LINK_COUNTS: Obj = {
  link_fetched: 40, link_out_of_window: 3, link_stale: 2, link_untitled: 1, link_not_outlet: 9, link_opinion: 4,
  link_solicitation: 1, link_mover: 2, link_multi_ticker: 3, link_not_attributed: 5, link_dup: 1, link_held: 2,
  link_listed: 6, link_eligible: 7,
};
const LINK_LINE = 'StockTwits-linked: 7 kept of 40 linked articles · older than the window 2 · opinion pieces 4 · '
  + 'law-firm notices 1 · price-move recaps 2 · about several tickers 3 · not naming the company 5 · repeats 1 · '
  + 'held until the news feed loads 2 · listed without a label 6';
const EXCLUDED_LINE = '3 stored labels are no longer counted: opinion pages, law-firm notices, or an outlet that is '
  + 'not labelled.';
const NOTE = 'Listed without a label: opinion pages (fool.com, zacks.com) and StockTwits links to finance.yahoo.com.';
const plain = (over: Obj = {}): Obj => ({
  symbol: 'NVDA', published_iso: '2026-12-19T13:00:00Z', publisher: 'The Motley Fool',
  title: 'Could Nvidia reach a 10T market cap?', url: 'https://www.fool.com/investing/2026/12/19/nvda/',
  why: 'opinion', why_label: 'opinion page', feed: 'massive', ...over,
});
const UNLABELLED = [
  plain(),
  plain({ symbol: 'BB', publisher: 'Yahoo Finance', title: 'BlackBerry valuation check',
    url: 'https://finance.yahoo.com/news/bb-valuation', why: 'listed', why_label: 'listed outlet', feed: 'stocktwits' }),
  plain({ symbol: 'ZZ', title: 'Bad link row', url: 'javascript:alert(1)' }),
];
const FULL_NEW: Obj = {
  link_counts: LINK_COUNTS, excluded_count: 3, excluded_line: EXCLUDED_LINE, unlabelled: UNLABELLED,
  unlabelled_count: 3, unlabelled_note: NOTE, feed_labels: { massive: 'news feed', stocktwits: 'StockTwits-linked' },
};

// ── harness ──

let body: (url: string) => unknown;

beforeEach(() => {
  body = () => payload();
  try { localStorage.clear(); } catch { /* blocked storage is fine */ }
  resetGgFold();
  vi.stubGlobal('fetch', vi.fn(async (u: string) => {
    const b = body(String(u));
    return { ok: true, status: 200, json: async () => b };
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function renderView(p: Obj, openRows = true): Promise<HTMLElement> {
  body = () => p;
  render(<MemoryRouter initialEntries={['/chart-maps?tab=news&view=overnight']}><NewsOvernightView /></MemoryRouter>);
  await screen.findByTestId('no-cols');
  if (openRows) {
    for (const id of ['no-row-btn-bull-0', 'no-row-btn-bull-1', 'no-row-btn-bear-0']) {
      fireEvent.click(screen.getByTestId(id));
    }
  }
  return screen.getByTestId('news-overnight-view');
}

const foldBody = () => screen.getByTestId('no-fold-body');

/** The view's HTML with the ⓘ fold body cut out (what is on screen with the fold closed). */
function outsideFold(view: HTMLElement): string {
  const c = view.cloneNode(true) as HTMLElement;
  c.querySelector('[data-testid="no-fold-body"]')?.remove();
  return c.outerHTML;
}

// ── lib ──

describe('noFeedMark', () => {
  it("'stocktwits' → the mark", () => {
    expect(NO_FEED_MARK).toBe('via StockTwits link');
    expect(noFeedMark('stocktwits')).toBe('via StockTwits link');
  });
  it('N: missing, massive, an object, a number, a list, another case → no mark', () => {
    for (const v of [undefined, null, 'massive', {}, { feed: 'stocktwits' }, 3, ['stocktwits'], 'StockTwits', '']) {
      expect(noFeedMark(v)).toBe('');
    }
  });
});

describe('noFilterLine — opinion pieces', () => {
  it('opinion > 0 prints "opinion pieces" first, in chain order', () => {
    expect(noFilterLine({ opinion: 7, solicitation: 12, mover: 5, not_attributed: 28, dup: 1 }))
      .toBe('Left out: opinion pieces 7 · law-firm notices 12 · price-move recaps 5 · not naming the company 28 · repeats 1');
  });
  it('N: opinion 0 / missing / junk → omitted; the old line is unchanged', () => {
    const old = 'Left out: law-firm notices 12 · price-move recaps 5 · not naming the company 28 · repeats 1';
    for (const o of [0, undefined, '7', -1, null]) {
      expect(noFilterLine({ opinion: o, solicitation: 12, mover: 5, not_attributed: 28, dup: 1 })).toBe(old);
    }
    expect(noFilterLine({ opinion: 0 })).toBe('');
  });
});

describe('noLinkLine', () => {
  it('real counts → the full line, parts in chain order', () => {
    expect(noLinkLine(LINK_COUNTS)).toBe(LINK_LINE);
  });
  it('zero parts are skipped; none of the three newer parts at 0', () => {
    const t = noLinkLine({ ...LINK_COUNTS, link_multi_ticker: 0, link_held: 0, link_listed: 0, link_dup: 0 });
    expect(t).toBe('StockTwits-linked: 7 kept of 40 linked articles · older than the window 2 · opinion pieces 4 · '
      + 'law-firm notices 1 · price-move recaps 2 · not naming the company 5');
    expect(t).not.toContain('about several tickers');
    expect(t).not.toContain('held until the news feed loads');
    expect(t).not.toContain('listed without a label');
    expect(noLinkLine({ link_fetched: 5, link_eligible: 5 })).toBe('StockTwits-linked: 5 kept of 5 linked articles');
  });
  it('N: null, a list, a string, link_fetched 0 / missing / a numeric string → ""', () => {
    for (const v of [null, undefined, [], [LINK_COUNTS], 'x', 3, { ...LINK_COUNTS, link_fetched: 0 },
      { link_eligible: 3 }, { ...LINK_COUNTS, link_fetched: '40' }, { ...LINK_COUNTS, link_fetched: NaN }]) {
      expect(noLinkLine(v)).toBe('');
    }
  });
  it('N: junk part counts never print NaN / undefined / [object Object]', () => {
    const t = noLinkLine({ link_fetched: 4, link_eligible: {}, link_opinion: 'x', link_dup: [1], link_held: null });
    expect(t).toBe('StockTwits-linked: 0 kept of 4 linked articles');
  });
});

describe('noUnlabelled', () => {
  it('the plain objects in served order', () => {
    const rows = noUnlabelled([plain({ symbol: 'Z' }), 7, null, [], 'x', plain({ symbol: 'A' })]);
    expect(rows.map((r) => r.symbol)).toEqual(['Z', 'A']);
  });
  it('N: not a list → []', () => {
    for (const v of [null, undefined, {}, 'x', 3]) expect(noUnlabelled(v)).toEqual([]);
  });
});

// ── view: old backend ──

describe('old backend (N)', () => {
  it('a payload with none of the new keys renders exactly as before this change', async () => {
    const view = await renderView(payload());
    expect(view.outerHTML).toBe(GOLDEN_VIEW);
  });
  it('the new keys at their empty values (_down_payload) render the same HTML', async () => {
    const view = await renderView(payload(EMPTY_NEW));
    expect(view.outerHTML).toBe(GOLDEN_VIEW);
    for (const id of ['no-feed', 'no-link-line', 'no-excluded-line', 'no-unlabelled']) {
      expect(screen.queryByTestId(id)).toBeNull();
    }
  });
});

// ── view: the mark ──

describe('headline feed mark', () => {
  it("feed 'stocktwits' prints the mark right after the publisher", async () => {
    await renderView(payload({
      bullish: [row('ZZZ', { headlines: [head({ feed: 'stocktwits', publisher: 'Reuters' })] })], bearish: [],
    }), false);
    fireEvent.click(screen.getByTestId('no-row-btn-bull-0'));
    const line = screen.getByTestId('no-headline');
    expect(within(line).getByTestId('no-feed')).toHaveTextContent('via StockTwits link');
    expect(line.textContent).toContain('Reuters via StockTwits link · Acme wins a contract');
    expect(within(line).getByTestId('no-label')).toHaveTextContent('YES');
  });
  it('N: feed missing, massive, an object, a number → no mark', async () => {
    const feeds: unknown[] = [undefined, 'massive', { name: 'stocktwits' }, 3];
    await renderView(payload({
      bullish: feeds.map((f, i) => row(`S${i}`, { headlines: [head(f === undefined ? {} : { feed: f })] })),
      bearish: [],
    }), false);
    feeds.forEach((_, i) => fireEvent.click(screen.getByTestId(`no-row-btn-bull-${i}`)));
    expect(screen.getAllByTestId('no-headline')).toHaveLength(4);
    expect(screen.queryByTestId('no-feed')).toBeNull();
    expect(screen.getByTestId('news-overnight-view').textContent).not.toContain('StockTwits');
  });
});

// ── view: the fold ──

describe('inside the ⓘ fold', () => {
  it('the link line and the excluded line print verbatim, inside the fold, after the Left-out line', async () => {
    await renderView(payload(FULL_NEW), false);
    const fold = foldBody();
    expect(within(fold).getByTestId('no-link-line').textContent).toBe(LINK_LINE);
    expect(within(fold).getByTestId('no-excluded-line').textContent).toBe(EXCLUDED_LINE);
    const ids = Array.from(fold.querySelectorAll('[data-testid]')).map((e) => e.getAttribute('data-testid'));
    expect(ids.indexOf('no-filter-line')).toBeLessThan(ids.indexOf('no-link-line'));
    expect(ids.indexOf('no-link-line')).toBeLessThan(ids.indexOf('no-excluded-line'));
    expect(ids.indexOf('no-excluded-line')).toBeLessThan(ids.indexOf('no-unlabelled'));
  });
  it('N: excluded_line null / blank / a number / an object → nothing', async () => {
    for (const v of [null, '   ', 3, { line: 'x' }, ['x']]) {
      await renderView(payload({ ...FULL_NEW, excluded_line: v }), false);
      expect(screen.queryByTestId('no-excluded-line')).toBeNull();
      cleanup();
    }
  });
  it('N: link_counts null / a list / link_fetched 0 → no link line', async () => {
    for (const v of [null, [LINK_COUNTS], { ...LINK_COUNTS, link_fetched: 0 }]) {
      await renderView(payload({ ...FULL_NEW, link_counts: v }), false);
      expect(screen.queryByTestId('no-link-line')).toBeNull();
      cleanup();
    }
  });
});

describe('the Not labelled list', () => {
  it('closed by default, inside the fold, the served note first, one line per row with its why_label', async () => {
    await renderView(payload(FULL_NEW), false);
    const d = screen.getByTestId('no-unlabelled') as HTMLDetailsElement;
    expect(d.tagName).toBe('DETAILS');
    expect(d.open).toBe(false);
    expect(d.hasAttribute('open')).toBe(false);
    expect(foldBody().contains(d)).toBe(true);
    expect(within(d).getByTestId('no-unlabelled-summary').textContent).toBe('Not labelled · 3');
    const kids = Array.from(d.children);
    expect(kids[0].tagName).toBe('SUMMARY');
    expect(kids[1].getAttribute('data-testid')).toBe('no-unlabelled-note');
    expect(kids[1].textContent).toBe(NOTE);
    const lines = within(d).getAllByTestId('no-unlabelled-row');
    expect(lines.map((l) => within(l).getByTestId('no-unlabelled-sym').textContent)).toEqual(['NVDA', 'BB', 'ZZ']);
    expect(lines.map((l) => within(l).getByTestId('no-unlabelled-why').textContent))
      .toEqual(['opinion page', 'listed outlet', 'opinion page']);
    expect(lines[0].textContent).toBe('Sat 8:00 AM ET · The Motley Fool · NVDA · Could Nvidia reach a 10T market cap? · '
      + 'opinion page');
  });
  it('N: NO label element anywhere in the list; no YES / NO word', async () => {
    await renderView(payload(FULL_NEW), false);
    const d = screen.getByTestId('no-unlabelled');
    expect(within(d).queryByTestId('no-label')).toBeNull();
    expect(d.querySelector('.no-label')).toBeNull();
    expect(d.textContent).not.toMatch(/\b(YES|NO|UNKNOWN)\b/);
  });
  it('a why listed row and a why opinion row both render; links open a new tab with noopener noreferrer', async () => {
    await renderView(payload(FULL_NEW), false);
    const links = within(screen.getByTestId('no-unlabelled')).getAllByTestId('no-unlabelled-link');
    expect(links.map((a) => a.getAttribute('href'))).toEqual([
      'https://www.fool.com/investing/2026/12/19/nvda/', 'https://finance.yahoo.com/news/bb-valuation']);
    for (const a of links) {
      expect(a).toHaveAttribute('target', '_blank');
      expect(a).toHaveAttribute('rel', 'noopener noreferrer');
    }
  });
  it('N: a javascript: URL prints text, not a link', async () => {
    await renderView(payload(FULL_NEW), false);
    const zz = within(screen.getByTestId('no-unlabelled')).getAllByTestId('no-unlabelled-row')[2];
    expect(within(zz).queryByTestId('no-unlabelled-link')).toBeNull();
    expect(within(zz).getByTestId('no-unlabelled-text').textContent).toBe('Bad link row');
    expect(zz.querySelector('a')).toBeNull();
    expect(screen.getByTestId('news-overnight-view').innerHTML).not.toContain('javascript:');
  });
  it('N: unlabelled_count 0 → no <details> (even with rows served)', async () => {
    await renderView(payload({ ...FULL_NEW, unlabelled_count: 0 }), false);
    expect(screen.queryByTestId('no-unlabelled')).toBeNull();
  });
  it('N: unlabelled not a list (null, an object, a string) → no <details>', async () => {
    for (const v of [null, { a: plain() }, 'x']) {
      await renderView(payload({ ...FULL_NEW, unlabelled: v }), false);
      expect(screen.queryByTestId('no-unlabelled')).toBeNull();
      cleanup();
    }
  });
  it('N: junk count (a string, negative, a float) → no <details>', async () => {
    for (const v of ['3', -1, 2.5, null]) {
      await renderView(payload({ ...FULL_NEW, unlabelled_count: v }), false);
      expect(screen.queryByTestId('no-unlabelled')).toBeNull();
      cleanup();
    }
  });
  it('N: junk rows never print NaN / undefined / null / [object Object]', async () => {
    await renderView(payload({ ...FULL_NEW, unlabelled_note: { x: 1 }, unlabelled: [
      { symbol: {}, published_iso: 'nope', publisher: [], title: null, url: 7, why: 'opinion', why_label: {} }, 4] }),
    false);
    const d = screen.getByTestId('no-unlabelled');
    expect(within(d).queryByTestId('no-unlabelled-note')).toBeNull();
    expect(within(d).getAllByTestId('no-unlabelled-row')).toHaveLength(1);
    expect(d.textContent).not.toMatch(/NaN|undefined|null|\[object Object\]/);
  });
});

describe('nothing new outside the fold (N)', () => {
  it('with every new key served, the view outside the fold is byte-identical to the old view', async () => {
    const view = await renderView(payload(FULL_NEW));
    const now = outsideFold(view);
    const tmp = document.createElement('div');
    tmp.innerHTML = GOLDEN_VIEW;
    expect(now).toBe(outsideFold(tmp.firstElementChild as HTMLElement));
    for (const id of ['no-link-line', 'no-excluded-line', 'no-unlabelled']) {
      expect(foldBody().contains(screen.getByTestId(id))).toBe(true);
    }
  });
});

// ── Track: the StockTwits-linked record ──

const side = (o: Obj = {}): Obj => ({
  names: 0, final: 0, live: 0, pending: 0, no_bars: 0, wins: 0, win_rate_pct: null, mean_pct: null,
  gap_final: 0, gap_wins: 0, gap_win_rate_pct: null, gap_mean_pct: null, ...o,
});
const base = (o: Obj = {}): Obj => ({
  names: 0, final: 0, live: 0, pending: 0, no_bars: 0, up: 0, up_rate_pct: null, down: 0, down_rate_pct: null,
  gap_final: 0, gap_up_rate_pct: null, gap_down_rate_pct: null, ...o,
});
const sessionRow = (session: string, wins: number, final: number, pct: number): Obj => ({
  session, state: 'final', scored: 'before_open',
  bull: side({ names: final, final, live: final, wins, win_rate_pct: pct, mean_pct: 0.5,
    gap_final: final, gap_wins: wins, gap_win_rate_pct: pct, gap_mean_pct: 0.1 }),
  bear: side(),
  base: base({ names: 10, final: 10, live: 10, up: 6, up_rate_pct: 60.0, down: 4, down_rate_pct: 40.0 }),
});
const block = (label: string, wins: number, final: number, pct: number): Obj => ({
  kind: 'live', label, sessions: 1, too_small: true,
  bull: { final, symbols: final, wins, win_rate_pct: pct, mean_pct: 0.5, gap_final: final, gap_wins: wins,
    gap_win_rate_pct: pct, gap_mean_pct: 0.1 },
  bear: { final: 0, symbols: 0, wins: 0, win_rate_pct: null, mean_pct: null, gap_final: 0, gap_wins: 0,
    gap_win_rate_pct: null, gap_mean_pct: null },
  base: { final: 10, up: 6, up_rate_pct: 60.0, down: 4, down_rate_pct: 40.0 },
  excess_lines: [], price: null,
});
const TRACK: Obj = {
  ok: true, reason: null, badge: 'UNMEASURED', measured: false, verdict_line: null, state: 'too_small',
  state_line: 'TOO SMALL to read — news feed.', late_line: null, pending_line: null,
  sessions: [sessionRow('2026-12-18', 3, 4, 75.0)],
  cumulative: { live: block('Scored before the open', 3, 4, 75.0), late: null },
  cost: { line: 'Long-short: none yet.' }, counts: {}, left_out_line: null, note: 'Display only.',
};
const LINKS: Obj = {
  label: 'StockTwits-linked news',
  apart_line: 'StockTwits-linked news is its own record. It is never pooled with the news feed.',
  state: 'too_small', state_line: 'TOO SMALL to read — linked.', late_line: 'Linked late line.',
  pending_line: '1 closed session not settled yet (2 names). The nightly job settles a session after its close.',
  sessions: [sessionRow('2026-12-21', 1, 2, 50.0)],
  cumulative: { live: block('Linked before the open', 1, 2, 50.0), late: null },
  counts: {}, left_out_line: null, summary_line: 'Track record · StockTwits-linked · 1 session scored before the open',
};

function setOpen(open: boolean) {
  const d = screen.getByTestId('ntr') as HTMLDetailsElement;
  act(() => {
    d.open = open;
    fireEvent(d, new Event('toggle'));
  });
}

async function openTrack(p: Obj, onStep: (s: string) => void = () => {}): Promise<HTMLElement> {
  body = (url) => (url.endsWith(NTR_PATH) ? p : {});
  render(<NewsOvernightTrack onStep={onStep} />);
  setOpen(true);
  await screen.findByTestId('ntr-refresh');
  return screen.getByTestId('ntr-body');
}

const sessionsIn = (el: HTMLElement) =>
  within(el).queryAllByTestId('ntr-session-btn').map((b) => b.textContent);

describe('ntrLinks', () => {
  it('an object with a session row → it', () => {
    expect(ntrLinks(LINKS)).toBe(LINKS);
  });
  it('N: missing, null, a list, sessions [] / not a list / only junk → null', () => {
    for (const v of [undefined, null, [LINKS], 'x', { ...LINKS, sessions: [] }, { ...LINKS, sessions: null },
      { ...LINKS, sessions: { a: 1 } }, { ...LINKS, sessions: [1, 'x', null] }, { label: 'StockTwits-linked news' }]) {
      expect(ntrLinks(v)).toBeNull();
    }
  });
});

describe('Track — StockTwits-linked record', () => {
  it('N: links missing / null / sessions [] / a list → nothing new; the body is identical', async () => {
    const baseline = (await openTrack(TRACK)).innerHTML;
    cleanup();
    for (const links of [null, { ...LINKS, sessions: [] }, [LINKS], { ...LINKS, sessions: 'x' }]) {
      const el = await openTrack({ ...TRACK, links });
      expect(screen.queryByTestId('ntr-links-head')).toBeNull();
      expect(screen.queryByTestId('ntr-links-table')).toBeNull();
      expect(el.innerHTML).toBe(baseline);
      cleanup();
    }
  });
  it('with sessions → heading, apart line, served lines and a second table whose rows come only from links', async () => {
    const el = await openTrack({ ...TRACK, links: LINKS });
    expect(screen.getByTestId('ntr-links-head').textContent).toBe('StockTwits-linked news');
    expect(screen.getByTestId('ntr-links-apart').textContent).toBe(LINKS.apart_line);
    expect(screen.getByTestId('ntr-links-state-line').textContent).toBe('TOO SMALL to read — linked.');
    expect(screen.getByTestId('ntr-links-late-line').textContent).toBe('Linked late line.');
    expect(screen.getByTestId('ntr-links-pending-line').textContent).toBe(LINKS.pending_line);
    const t2 = screen.getByTestId('ntr-links-table');
    expect(sessionsIn(t2)).toEqual(['2026-12-21']);
    expect(within(t2).getAllByTestId('ntr-c-label').map((c) => c.textContent)).toEqual(['Linked before the open']);
    const r = within(t2).getAllByTestId('ntr-row')[0];
    expect(within(r).getByTestId('ntr-c-bull-win').textContent).toBe('50% (1/2)');
    const t1 = screen.getByTestId('ntr-table');
    expect(sessionsIn(t1)).toEqual(['2026-12-18']);
    expect(within(t1).getAllByTestId('ntr-c-label').map((c) => c.textContent)).toEqual(['Scored before the open']);
    // the second record sits under the first table, never inside it
    expect(t1.contains(t2)).toBe(false);
    expect(t1.compareDocumentPosition(t2) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(el.contains(t2)).toBe(true);
  });
  it("N: the first table's cells are unchanged by the presence of links", async () => {
    await openTrack(TRACK);
    const before = screen.getByTestId('ntr-table').outerHTML;
    const lines = ['ntr-state-line', 'ntr-cost-line', 'ntr-note'].map((id) => screen.getByTestId(id).textContent);
    cleanup();
    await openTrack({ ...TRACK, links: LINKS });
    expect(screen.getByTestId('ntr-table').outerHTML).toBe(before);
    expect(['ntr-state-line', 'ntr-cost-line', 'ntr-note'].map((id) => screen.getByTestId(id).textContent))
      .toEqual(lines);
  });
  it('a linked session button steps like the first table', async () => {
    const onStep = vi.fn();
    await openTrack({ ...TRACK, links: LINKS }, onStep);
    fireEvent.click(within(screen.getByTestId('ntr-links-table')).getByTestId('ntr-session-btn'));
    expect(onStep).toHaveBeenCalledWith('2026-12-21');
  });
  it('N: blank served lines print nothing; the record stays inside the closed-by-default <details>', async () => {
    await openTrack({ ...TRACK, links: { ...LINKS, late_line: null, pending_line: '  ', apart_line: {} } });
    expect(screen.queryByTestId('ntr-links-late-line')).toBeNull();
    expect(screen.queryByTestId('ntr-links-pending-line')).toBeNull();
    expect(screen.queryByTestId('ntr-links-apart')).toBeNull();
    expect(screen.getByTestId('ntr').contains(screen.getByTestId('ntr-links'))).toBe(true);
  });
  it('N: the view mounts the record closed: no track GET and no linked record on screen', async () => {
    await renderView(payload(FULL_NEW), false);
    await waitFor(() => expect(screen.getByTestId('ntr')).toBeInTheDocument());
    expect((screen.getByTestId('ntr') as HTMLDetailsElement).open).toBe(false);
    expect(screen.queryByTestId('ntr-links')).toBeNull();
    const calls = (globalThis.fetch as unknown as { mock: { calls: unknown[][] } }).mock.calls.map((c) => String(c[0]));
    expect(calls.filter((u) => u.endsWith(NTR_PATH))).toHaveLength(0);
  });
});
