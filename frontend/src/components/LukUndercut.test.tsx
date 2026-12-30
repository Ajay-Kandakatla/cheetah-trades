import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import FX from './__fixtures__/luk_undercut_2026_12_30.json';
import { LukUndercut } from './LukUndercut';

/* 🥇 Luk undercut / reclaim strip (2026-12-30, luk undercut spec §3.8 / W4). SYNTHETIC names only.
 * It draws the SERVED observation and works out nothing. NEGATIVES: 404, junk and loading draw nothing; a failed read is
 * never shown as "no rows"; a name no longer read is in no live group; a late answer never lands. */
type Any = any;
const clone = (x: unknown): Any => JSON.parse(JSON.stringify(x));
const LUK = () => clone(FX.luk_pass);
const GOLD = () => clone(FX.golden_cross);
const NEVER = () => clone(FX.never_run);
const OFF = { state: 'off', title: 'Undercut · reclaim' };
const EMPTY = () => ({ ...NEVER(), run: LUK().run, summary_text: LUK().summary_text, empty_text: 'No undercut recorded yet today.' });
const FAULT = () => ({ ...NEVER(), state: 'unavailable', empty_text: null, fault_text: 'The stored reads could not be opened.' });

type Answer = { body?: unknown; status?: number };
let f: ReturnType<typeof vi.fn>;
const serve = (answer: (url: string) => Answer | Promise<Answer>) => {
  f = vi.fn(async (url: string) => {
    const { body, status = 200 } = await answer(String(url));
    return { ok: status >= 200 && status < 300, status, json: async () => { if (body === undefined) throw new Error('not json'); return body; } };
  });
  vi.stubGlobal('fetch', f);
};
const byCohort = (url: string): Answer => ({ body: url.includes('cohort=golden_cross') ? GOLD() : LUK() });
const urls = () => f.mock.calls.map((c) => String(c[0]).replace(/^.*(?=\/chart-maps\/)/, ''));
const settle = (ms = 0) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const mount = async () => {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=luk']}><LukUndercut /></MemoryRouter>);
  await settle();
  return r;
};
const strip = () => screen.getByTestId('luk-undercut') as HTMLDetailsElement;
const openStrip = () => fireEvent.click(screen.getByTestId('luc-summary'));
const click = async (id: string) => { fireEvent.click(screen.getByTestId(id)); await settle(); };
const details = (id: string) => screen.getByTestId(id) as HTMLDetailsElement;
let hidden = false;

beforeEach(() => {
  vi.useFakeTimers();
  hidden = false;
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); delete (document as Any).hidden; });

describe('the Luk list', () => {
  it('is one closed strip that already says it is an unmeasured observation; one read-only request', async () => {
    serve(byCohort);
    await mount();
    expect(strip().open).toBe(false);
    expect(screen.getByTestId('luc-summary')).toHaveTextContent('Undercut · reclaim · observation, unmeasured');
    expect(screen.getByTestId('luc-summary')).toHaveTextContent('read 10:11 ET · bars through 10:10');
    expect(screen.getByTestId('luc-summary')).toHaveTextContent('Golden Cross: 1 of 37 read intraday');
    expect(screen.queryByTestId('luc-body')).toBeNull();
    expect(urls()).toEqual(['/chart-maps/undercut']);
    expect((f.mock.calls[0][1] as Any)?.method).toBeUndefined();
  });

  it('opens to three non-empty groups in order; the counts are names, and the name with two levels is there twice', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    const main = screen.getByTestId('luc-main');
    expect(within(main).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
      'Reclaimed · first 5-min close after it was above · 1 name',
      'Reclaimed on a 1-min close · first 5-min close not in yet · 1 name',
      'Undercut · no 1-min close back above in the bars read · 1 name, 2 rows',
    ]);
    expect(main.querySelectorAll('[data-testid^="luc-row-CCC-"]')).toHaveLength(2);
    expect(within(main).queryByTestId('luc-group-invalidated')).toBeNull();        // an empty group is not drawn
    expect(screen.queryByTestId('luc-daily')).toBeNull();
    expect(screen.queryByTestId('luc-members')).toBeNull();
  });

  it('a row says the level, the steps with how far behind each was read, the invalidation level and the context', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    const aaa = screen.getByTestId('luc-row-AAA-ema21');
    for (const t of ['Daily 21 EMA', '$41.42', 'close of 12-29, fixed today', 'close at 10:10: $41.61 · +0.46% against the level',
      'undercut 09:58 · seen 3 min after the bar', 'first 5-min close above 10:10 · seen 2 min after the bar',
      'invalidation level $40.87', '9 EMA rising · 21 rising · 50 flat', 'Semiconductors: cold sector', 'QQQ 10:05', 'also Golden Cross']) {
      expect(aaa).toHaveTextContent(t);
    }
    expect(within(aaa).queryByText('found late')).toBeNull();
    const steps = [...screen.getByTestId('luc-row-BBB-pdl').querySelectorAll('[data-step]')];
    expect(steps.map((s) => /found late/.test(s.textContent!))).toEqual([true, false]);
    expect(document.querySelectorAll('[data-chip="daily"]')).toHaveLength(0);
  });

  it('every row says how far behind it is, also when the server sent no words for it', async () => {
    const body = LUK();
    body.main.groups[0].rows[0].steps = [];
    body.main.groups[1].rows[0].steps[0].lag_text = null;
    serve(() => ({ body }));
    await mount();
    openStrip();
    expect(screen.getByTestId('luc-row-AAA-ema21')).toHaveTextContent('lag not known');
    expect(screen.getByTestId('luc-row-BBB-pdl')).toHaveTextContent('undercut 09:46 · lag not known');
    for (const li of document.querySelectorAll('.luc-row')) expect(li.textContent).toMatch(/seen .* after the bar|lag not known/);
  });

  it('a name no longer read sits only in the closed last known group, with its last read time and its steps in clock order', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    const lk = details('luc-last-known');
    expect(lk.open).toBe(false);
    expect(lk.querySelector('summary')!.textContent).toBe('Not read any more · last known · 1 name');
    expect(document.querySelectorAll('[data-testid^="luc-row-DDD"]')).toHaveLength(1);
    const ddd = within(lk).getByTestId('luc-row-DDD-orl');
    expect(ddd).toHaveTextContent('last read 09:56 ET');
    expect(ddd).toHaveTextContent('close at 09:54: $9.70');                              // the bar of its stage, not of its last step
    expect([...ddd.querySelectorAll('[data-step]')].map((s) => /\d\d:\d\d/.exec(s.textContent!)![0])).toEqual(['09:41', '09:52', '09:54', '09:55']);
  });

  it('NEGATIVE: a last known row with no time says so instead of looking current', async () => {
    const body = LUK();
    body.main.last_known.rows[0].last_read_text = null;
    serve(() => ({ body }));
    await mount();
    openStrip();
    expect(screen.getByTestId('luc-last-DDD-orl')).toHaveTextContent('last read time not known');
  });

  it('VWAP is its own closed part and none of it is in the main part', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    const v = details('luc-vwap');
    expect(v.open).toBe(false);
    expect(v.querySelector('summary')!.textContent).toBe('VWAP from 9:30 · nearly every stock does this · 1 name');
    expect(within(v).getByTestId('luc-row-BBB-vwap')).toBeInTheDocument();
    expect(screen.getByTestId('luc-main').contains(v)).toBe(false);
    expect(within(screen.getByTestId('luc-main')).queryByTestId('luc-row-BBB-vwap')).toBeNull();
  });

  it('the group that traded its low again is its own closed fold', async () => {
    const body = LUK();
    const g = body.main.groups[4];
    g.rows = [{ ...body.main.last_known.rows[0], symbol: 'GGG', id: 'g', on_list: true, last_read_text: null }];
    g.names_n = g.rows_n = 1;
    serve(() => ({ body }));
    await mount();
    openStrip();
    expect(details('luc-group-invalidated').tagName).toBe('DETAILS');
    expect(details('luc-group-invalidated').open).toBe(false);
  });

  it('only the undercut group is amber', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    const tones = [...document.querySelectorAll('[data-tone]')].map((e) => [e.getAttribute('data-testid'), e.getAttribute('data-tone')]);
    expect(tones.filter(([, t]) => t === 'warn')).toEqual([['luc-group-breach', 'warn']]);
    expect(tones.length).toBeGreaterThan(2);
  });
});

describe('the Golden Cross list', () => {
  it('has its own label and words, the shared name tagged, the daily block and every member', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    await click('luc-cohort-golden_cross');
    expect(urls()[1]).toBe('/chart-maps/undercut?cohort=golden_cross');
    expect(screen.getByTestId('luc-cohort-golden_cross')).toHaveTextContent('Golden Cross board · research · 37');
    expect(screen.getByTestId('luc-cohort-text')).toHaveTextContent('8 of 2,740 not judged: old saved bars');
    expect(screen.getByTestId('luc-row-AAA-ema21')).toHaveTextContent('also Luk list');
    expect(screen.getByTestId('luc-row-AAA-ema21')).not.toHaveTextContent('also Golden Cross');
    const daily = screen.getByTestId('luc-daily');
    expect(daily).toHaveTextContent('Closed under a daily EMA on 12-29 · new that day · 2 names');
    for (const s of ['EEE-ema21', 'FFF-ema9']) {
      const li = within(daily).getByTestId(`luc-daily-${s}`);
      expect(li).toHaveTextContent('daily close');
      expect(li.querySelector('[data-chip="daily"]')).not.toBeNull();
      expect(li).toHaveTextContent('seen 12 h 02 min after the close');
      expect(li).not.toHaveTextContent('found late');
    }
    const m = details('luc-members');
    expect(m.open).toBe(false);
    expect(m.querySelector('summary')!.textContent).toBe('1 of 37 read intraday');
    for (const s of ['EEE', 'FFF']) expect(within(m).getByTestId(`luc-member-${s}`)).toHaveTextContent('not monitored intraday: no bars loaded for this name');
    expect(within(m).getByTestId('luc-member-AAA')).toHaveTextContent('read intraday');
    expect(screen.queryByTestId('luc-vwap')).toBeNull();                              // nothing in it: not drawn
  });

  it('its fold says in one neutral line how many names it was built from; the Luk list never does', async () => {
    const short = (u: string) => { const b = byCohort(u).body as Any; Object.assign(b.cohorts[1], { scanned_n: 2740, stale_n: 0, no_bars_n: 2100 }); return { body: b }; };
    serve(short);
    await mount();
    openStrip();
    expect(screen.queryByTestId('luc-built')).toBeNull();
    await click('luc-cohort-golden_cross');
    const line = within(details('luc-members')).getByTestId('luc-built');
    expect(line.textContent).toBe('list built from 2,740 names read · 0 stale · 2,100 with no bars');
    expect(line.className).toBe('luc-line luc-muted');
    expect(screen.getAllByTestId('luc-built')).toHaveLength(1);
  });

  it('NEGATIVE: an API that does not send the counts, or sends nulls, draws no such line and keeps the members', async () => {
    for (const v of [undefined, null]) {
      serve((u) => { const b = byCohort(u).body as Any; Object.assign(b.cohorts[1], { scanned_n: v, stale_n: v, no_bars_n: v }); return { body: b }; });
      await mount();
      openStrip();
      await click('luc-cohort-golden_cross');
      expect(screen.queryByTestId('luc-built')).toBeNull();
      expect(details('luc-members')).toHaveTextContent('1 of 37 read intraday');
      expect(details('luc-members').textContent).not.toMatch(/list built|null|undefined|NaN/);
      cleanup();
    }
  });

  it('a list that could not be built says so in amber; the Luk list does not', async () => {
    const problem = 'the Golden Cross board could not be read; tried again next pass';
    serve((u) => { const b = byCohort(u).body as Any; b.cohorts[1].problem_text = problem; return { body: b }; });
    await mount();
    openStrip();
    expect(screen.queryByTestId('luc-cohort-problem')).toBeNull();
    await click('luc-cohort-golden_cross');
    expect(screen.getByTestId('luc-cohort-problem')).toHaveTextContent(problem);
    expect(screen.getByTestId('luc-cohort-problem').className).toMatch(/luc-warn/);
  });
});

describe('the states are all different', () => {
  it('off is one muted line and nothing opens', async () => {
    serve(() => ({ body: OFF }));
    const { container } = await mount();
    expect(container.textContent).toBe('Undercut · reclaim: off');
    expect(screen.queryByTestId('luk-undercut')).toBeNull();
    expect(screen.getByTestId('luc-off').className).toMatch(/luc-muted/);
    await settle(600_000);
    expect(f).toHaveBeenCalledTimes(1);                                               // no served refresh: never asked again
  });

  it('never run says so while closed, and opens with no crash on its nulls', async () => {
    serve(() => ({ body: NEVER() }));
    await mount();
    expect(screen.getByTestId('luc-summary')).toHaveTextContent('Not read yet: the 5-minute reader has not run since this was switched on.');
    openStrip();
    expect(document.querySelectorAll('.luc-row')).toHaveLength(0);
    expect(screen.getByTestId('luc-kind-vwap').textContent).toBe('VWAP from 9:30 · 0');
    expect(screen.getByTestId('luc-cohort-luk_pass').textContent).toBe('Luk pass list');  // no count known, none printed
    expect(document.body.textContent).not.toMatch(/null|undefined|NaN/);
  });

  it('read with nothing found says that, and is not an error', async () => {
    serve(() => ({ body: EMPTY() }));
    await mount();
    openStrip();
    expect(screen.getByTestId('luc-empty')).toHaveTextContent('No undercut recorded yet today.');
    expect(document.querySelectorAll('.luc-warn')).toHaveLength(0);
  });

  it('a choice with no row says so', async () => {
    const body = LUK();
    body.kind = 'ema50';
    body.main = NEVER().main;
    body.vwap = null;
    serve(() => ({ body }));
    await mount();
    openStrip();
    expect(screen.getByTestId('luc-none')).toHaveTextContent('No row for this choice.');
  });

  it('stored reads that cannot be opened are amber, and never "no rows"', async () => {
    serve(() => ({ body: FAULT() }));
    await mount();
    expect(screen.getByTestId('luc-fault')).toHaveTextContent('The stored reads could not be opened.');
    expect(screen.getByTestId('luc-fault').className).toMatch(/luc-warn/);
    openStrip();
    expect(screen.queryByTestId('luc-empty')).toBeNull();
    expect(screen.queryByTestId('luc-none')).toBeNull();
  });

  it('a stale read is amber and keeps its rows; so does a failed last read', async () => {
    const body = LUK();
    body.run = { ...body.run, stale: true, text: 'stale: last read 10:11 ET', problem_text: 'the last read failed (boom)' };
    serve(() => ({ body }));
    await mount();
    expect(screen.getByTestId('luc-run')).toHaveTextContent('stale: last read 10:11 ET');
    expect(screen.getByTestId('luc-run').className).toBe('luc-warn');
    expect(screen.getByTestId('luc-problem').className).toBe('luc-warn');
    openStrip();
    expect(screen.getByTestId('luc-row-AAA-ema21')).toBeInTheDocument();
  });

  it('a 500 and a dead network are amber and are not "off" or "empty"', async () => {
    for (const answer of [() => ({ status: 500, body: {} }), () => { throw new Error('down'); }]) {
      serve(answer as Any);
      const { container } = await mount();
      expect(container.textContent).toBe('Undercut · reclaim could not be read');
      expect(screen.getByRole('status').className).toMatch(/luc-warn/);
      cleanup();
    }
  });

  it('NEGATIVE: loading, a 404 and an answer that is not this payload draw nothing', async () => {
    serve(() => new Promise<Answer>(() => {}));
    expect((await mount()).container.innerHTML).toBe('');
    cleanup();
    const answers: Answer[] = [{ status: 404, body: { detail: 'Not Found' } }, { body: undefined }, { body: null }, { body: [] },
      { body: { tab: 'luk', tiles: [] } }, { body: { state: 'live' } }];
    for (const a of answers) {
      serve(() => a);
      expect((await mount()).container.innerHTML, JSON.stringify(a)).toBe('');
      cleanup();
    }
  });
});

describe('links, choices and the keyboard', () => {
  it('every ticker opens its SEPA page and carries the way back', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    const a = screen.getByTestId('luc-link-AAA-ema21');
    expect(a.tagName).toBe('A');
    expect(a.getAttribute('href')).toMatch(/^\/sepa\/AAA\?from=[^&]+&from_q=/);
    await click('luc-cohort-golden_cross');
    for (const [id, s] of [['luc-daily-link-EEE-ema21', 'EEE'], ['luc-member-link-FFF', 'FFF']]) {
      expect(screen.getByTestId(id).getAttribute('href')).toMatch(new RegExp(`^/sepa/${s}\\?`));
    }
  });

  it('the pressed button is what is drawn, and each choice asks for itself', async () => {
    serve((u) => {
      const b = byCohort(u).body as Any;
      b.kind = new URLSearchParams(u.split('?')[1]).get('kind') ?? '';
      return { body: b };
    });
    await mount();
    openStrip();
    const pressed = () => [...document.querySelectorAll('[aria-pressed="true"]')].map((e) => e.getAttribute('data-testid'));
    expect(pressed()).toEqual(['luc-cohort-luk_pass', 'luc-kind-all']);
    await click('luc-kind-ema21');
    expect(pressed()).toEqual(['luc-cohort-luk_pass', 'luc-kind-ema21']);
    expect(screen.getByTestId('luc-kind-unavailable')).toHaveTextContent('19 not read');
    expect(screen.getByTestId('luc-kind-under')).toHaveTextContent('24 under it since the open: no undercut recorded');
    await click('luc-cohort-golden_cross');
    expect(pressed()).toEqual(['luc-cohort-golden_cross', 'luc-kind-ema21']);
    expect(screen.queryByTestId('luc-kind-under')).toBeNull();                         // 0 under it: nothing said
    await click('luc-kind-all');
    expect(urls()).toEqual(['/chart-maps/undercut', '/chart-maps/undercut?cohort=luk_pass&kind=ema21',
      '/chart-maps/undercut?cohort=golden_cross&kind=ema21', '/chart-maps/undercut?cohort=golden_cross']);
  });

  it('"Show all" asks for every row, the refresh keeps it, and another choice drops it', async () => {
    serve((u) => { const b = LUK(); if (!u.includes('full=1')) { b.main.groups[0].more_n = 6; b.main.groups[0].rows_n = 7; } return { body: b }; });
    await mount();
    openStrip();
    fireEvent.click(screen.getByRole('button', { name: 'Show all 7' }));
    await settle();
    expect(urls()[1]).toBe('/chart-maps/undercut?cohort=luk_pass&full=1');
    expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull();
    await settle(30_000);
    expect(urls()[2]).toContain('full=1');
    await click('luc-kind-pdl');
    expect(urls()[3]).not.toContain('full=1');
  });

  it('opens and closes from its own summary (a focusable native control) and stays open over a refresh', async () => {
    serve(byCohort);
    await mount();
    const s = screen.getByTestId('luc-summary');
    expect([s.tagName, s.parentElement!.tagName, s.getAttribute('tabindex')]).toEqual(['SUMMARY', 'DETAILS', null]);
    fireEvent.click(s, { detail: 0 });                                                 // what Enter and Space send
    expect(strip().open).toBe(true);
    await settle(30_000);
    expect(strip().open).toBe(true);
    fireEvent.click(s, { detail: 0 });
    expect(strip().open).toBe(false);
    openStrip();
    for (const e of screen.getByTestId('luc-body').querySelectorAll('[aria-pressed], .luc-more')) expect(e.tagName).toBe('BUTTON');
    expect(screen.getByRole('group', { name: 'Which list' })).toBeInTheDocument();
  });
});

describe('the refresh', () => {
  it('asks again on the served seconds after each answer, and stops on unmount', async () => {
    serve(byCohort);
    const { unmount } = await mount();
    await settle(29_999);
    expect(f).toHaveBeenCalledTimes(1);
    await settle(1);
    expect(f).toHaveBeenCalledTimes(2);
    await settle(30_000);
    expect(f).toHaveBeenCalledTimes(3);
    unmount();
    await settle(300_000);
    expect(f).toHaveBeenCalledTimes(3);
  });

  it('a hidden tab asks nothing; the next tick after it returns does', async () => {
    serve(byCohort);
    await mount();
    hidden = true;
    await settle(120_000);
    expect(f).toHaveBeenCalledTimes(1);
    hidden = false;
    await settle(30_000);
    expect(f).toHaveBeenCalledTimes(2);
  });

  it('NEGATIVE: no served refresh, no timer', async () => {
    serve(() => ({ body: { ...LUK(), refresh_sec: null } }));
    await mount();
    await settle(600_000);
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('a failed or unreadable refresh keeps the rows, says so, and recovers', async () => {
    let bad: Answer | null = null;
    serve((u) => bad ?? byCohort(u));
    await mount();
    openStrip();
    for (const b of [{ status: 502, body: {} }, { body: undefined }] as Answer[]) {
      bad = b;
      await settle(30_000);
      expect(screen.getByTestId('luc-error')).toHaveTextContent('Undercut · reclaim could not be read');
      expect(screen.getByTestId('luc-row-AAA-ema21')).toBeInTheDocument();
      bad = null;
      await settle(30_000);
      expect(screen.queryByTestId('luc-error')).toBeNull();
    }
  });

  it('NEGATIVE: a late answer for the list he left never replaces the one he chose', async () => {
    const waiting: Record<string, (a: Answer) => void> = {};
    let n = 0;
    serve((u) => (++n === 1 ? byCohort(u) : new Promise<Answer>((ok) => { waiting[u.includes('golden') ? 'gold' : 'luk'] = ok; })));
    await mount();
    openStrip();
    fireEvent.click(screen.getByTestId('luc-cohort-golden_cross'));
    fireEvent.click(screen.getByTestId('luc-cohort-luk_pass'));
    waiting.luk({ body: LUK() });
    await settle();
    waiting.gold({ body: GOLD() });
    await settle();
    expect(screen.getByTestId('luc-cohort-luk_pass').getAttribute('aria-pressed')).toBe('true');
    expect(screen.queryByTestId('luc-members')).toBeNull();
  });

  it('NEGATIVE: a failed switch keeps the old list under its own name', async () => {
    serve((u) => (u.includes('golden') ? { status: 500, body: {} } : byCohort(u)));
    await mount();
    openStrip();
    await click('luc-cohort-golden_cross');
    expect(screen.getByTestId('luc-error')).toBeInTheDocument();
    expect(screen.getByTestId('luc-cohort-luk_pass').getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByTestId('luc-row-CCC-pdl')).toBeInTheDocument();
  });
});

describe('source guards', () => {
  const FS = 'node:fs';
  let read: (rel: string) => string;
  let ls: (rel: string) => string[];
  beforeAll(async () => {
    const fs = await import(/* @vite-ignore */ FS);
    read = (rel) => fs.readFileSync(rel, 'utf8');
    ls = (rel) => fs.readdirSync(rel, { recursive: true }).map(String);
  });
  const code = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/ .*$/gm, '');

  it('reads only, opens no stream, and types no trade word', () => {
    for (const p of ['src/components/LukUndercut.tsx', 'src/lib/lukUndercut.ts']) {
      const s = code(read(p));
      expect(s, p).not.toMatch(/method:|EventSource|WebSocket|setInterval|localStorage|WatchlistButton|\bpush\b/);
      expect(s, p).not.toMatch(/\b(buy|sell|entry|long|short|target|stop|signal|edge)\b/i);
      expect(read(p), p).not.toMatch(/bounce/i);
    }
  });
  it('no green anywhere; amber only through the warn colour; no text under 12px; 40px taps on a phone', () => {
    const css = code(read('src/styles/lukUndercut.css'));
    expect(css).not.toMatch(/--positive|--negative|green|#[0-9a-f]{3,8}\b|rgba?\(/i);
    expect(read('src/components/LukUndercut.tsx')).not.toMatch(/--positive|green|style=\{/i);
    const sizes = [...css.matchAll(/font-size: ([\d.]+)(px|rem|em)/g)];
    expect(sizes.length).toBeGreaterThan(3);
    for (const [, n, unit] of sizes) { expect(unit).toBe('px'); expect(Number(n)).toBeGreaterThanOrEqual(12); }
    const phone = css.slice(css.indexOf('@media (max-width: 640px)'));
    expect(phone).toMatch(/\.luc summary \{ min-height: 40px/);
    expect(phone).toMatch(/\.luc-btn \{ min-height: 40px/);
  });
  it('is mounted once, on the Luk board only, right above the tier boxes', () => {
    const users = ls('src').filter((p) => /\.tsx$/.test(p) && !/\.test\.tsx$/.test(p) && read(`src/${p}`).includes('<LukUndercut'));
    expect(users).toEqual(['components/LukBoard.tsx']);
    expect(read('src/components/LukBoard.tsx').match(/<LukUndercut \/>\n\s*<LukTierBoxes \/>/g)).toHaveLength(1);
    expect(read('src/components/LukBoard.tsx').match(/<LukUndercut/g)).toHaveLength(1);
  });
  it('no drawn text carries a trade word', async () => {
    serve(byCohort);
    await mount();
    openStrip();
    expect(document.body.textContent).not.toMatch(/\b(buy|sell|entry|target|stop)\b|bounce/i);
    await click('luc-cohort-golden_cross');
    expect(document.body.textContent).not.toMatch(/\b(buy|sell|entry|target|stop)\b|bounce/i);
  });
});

describe('gated snapshots for the real-browser probe (scripts/luk-undercut-layout-probe.mjs)', () => {
  it('writes both lists with everything open when LUK_UNDERCUT_SNAPSHOT is set', async () => {
    const out = (globalThis as Any).process?.env?.LUK_UNDERCUT_SNAPSHOT;
    if (!out) return;
    const wide = LUK();
    for (const g of wide.main.groups) {
      g.rows = g.rows.concat(LUK().main.groups[0].rows.map((r: Any) => ({
        ...r, id: `w-${g.stage}`, stage: g.stage, symbol: 'GOOGL', level_text: '$123,456.78', close_text: '$123,999.99', vs_level_pct: -12.34,
        steps: LUK().main.last_known.rows[0].steps.map((s: Any) => ({ ...s, late: true, lag_text: 'seen 11 h 59 min after the bar' })),
      })));
      g.names_n = g.rows.length; g.rows_n = 240; g.more_n = 200;
    }
    wide.run = { stale: true, text: 'stale: last read 10:11 ET', problem_text: 'the last read failed (ServerSelectionTimeoutError)' };
    wide.cohorts[0].problem_text = 'the list could not be read; tried again next pass';
    wide.kind = 'pdl';
    const cases: Record<string, Answer> = {
      luk_pass: { body: LUK() }, golden_cross: { body: GOLD() }, wide: { body: wide }, never_run: { body: NEVER() }, fault: { body: FAULT() }, off: { body: OFF },
      failed: { status: 500 },
    };
    const snap: Record<string, string> = {};
    for (const [name, a] of Object.entries(cases)) {
      serve(() => a);
      const r = await mount();
      if (screen.queryByTestId('luc-summary')) {
        if (name === 'luk_pass') snap.closed = r.container.innerHTML;
        openStrip();
        for (const d of document.querySelectorAll('details')) d.setAttribute('open', '');
      }
      snap[name] = r.container.innerHTML;
      cleanup();
    }
    const fs = await import(/* @vite-ignore */ 'node:' + 'fs');
    fs.writeFileSync(out, JSON.stringify(snap));
    expect(Object.keys(snap)).toHaveLength(8);
  });
});
