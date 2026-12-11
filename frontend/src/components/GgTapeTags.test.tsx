/* 🏷 GG tape + premarket tags — the REAL component over the two served fixtures (2026-12-10, spec tapetags §3.7 + spec
 * tapetap §3.7 rev 2, WP fe-tags). Ajay 2026-12-10: "Yes please dd these love it", then "May be add tags".
 *
 * gg_tape_tags_2026_12_10.json = the batched 🅿️-only payload (CODX = 🅿️ 40%, TAPEONLY / FAILED = a 🅿️ reason).
 * gg_tape_read_2026_12_10.json = ONE name's on-tap bodies: ok, penny, final, thin, none, failed, truncated, busy.
 * The REAL hooks read stubbed GETs; every on-tap GET is HELD until the test answers it.
 * Pinned: 🅿️ is the only chip outside the fold · the tape is asked on tap only (ⓘ open, ⋯ open edge, "Read tape") ·
 * the served reason + "Read tape" when not read · [C2] a read of another session is never drawn · [C7] the age comes
 * from the read's read_at + stale_after_sec + live only. NEGATIVES throughout. */
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { Fragment } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gg_tape_tags_2026_12_10.json';
import readFixture from './__fixtures__/gg_tape_read_2026_12_10.json';
import { GgTapeTags, type GgTapeForm } from './GgTapeTags';
import { _resetGgTapeTagsCache } from '../hooks/useGgTapeTags';
import { _resetGgTapeReadCache } from '../hooks/useGgTapeRead';
import {
  GG_TAPE_PATH, GG_TAPE_READ_PATH, GG_TAPE_VISIBLE, GG_TAPE_WORDS, ggTapeAgeText, ggTapeAsOfLine, ggTapeChips,
  ggTapePmChip, parseGgTapeRead, parseGgTapeTags,
} from '../lib/ggTapeTags';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;
const READ = readFixture as Record<string, any>;
const D = '2026-12-10';
const D1 = '2026-12-11';
/* 10:07 ET 2026-12-10 = the fixtures' served_at_et */
const NOW_MS = Date.UTC(2026, 11, 10, 15, 7, 0);
const NOW_S = NOW_MS / 1000;

let batch: () => unknown = () => clone(RAW);
let mode: 'ok' | 'reject' | 'http500' = 'ok';
let batchCalls: string[] = [];
let readCalls: string[] = [];
let held: Array<{ sym: string; fn: (b: unknown) => void }> = [];
const pathOf = (u: string) => new URL(u, 'http://x').pathname;
function stub() {
  batchCalls = [];
  readCalls = [];
  held = [];
  vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL) => {
    const url = String(u);
    if (pathOf(url).endsWith(GG_TAPE_READ_PATH)) {
      readCalls.push(url);
      const sym = new URL(url, 'http://x').searchParams.get('symbol') || '';
      return new Promise<Response>((res) => {
        held.push({ sym, fn: (b) => res({ ok: true, status: 200, json: async () => clone(b) } as unknown as Response) });
      });
    }
    batchCalls.push(url);
    if (mode === 'reject') return Promise.reject(new Error('down'));
    if (mode === 'http500') return Promise.resolve({ ok: false, status: 500, json: async () => ({}) } as unknown as Response);
    return Promise.resolve({ ok: true, status: 200, json: async () => batch() } as unknown as Response);
  }));
}
const settle = () => act(async () => { await new Promise((res) => setTimeout(res, 10)); });
async function answer(b: unknown) {
  const h = held.shift();
  if (!h) throw new Error('no on-tap GET held');
  h.fn(b);
  await settle();
}
const readBody = (key: string, o: Record<string, unknown> = {}) => ({ ...clone(READ[key]), ...o });

async function mount(sym: string, form: GgTapeForm, testid = `t-${sym}`, open?: boolean) {
  stub();
  const r = render(<GgTapeTags symbol={sym} form={form} testid={testid} open={open} />);
  await waitFor(() => expect(batchCalls.length).toBeGreaterThan(0));
  await settle();
  return r;
}
const chips = (el: ParentNode) => Array.from(el.querySelectorAll('[data-gg-tt-key].gg-tt-chip')) as HTMLElement[];
const keysOf = (el: ParentNode) => chips(el).map((c) => c.getAttribute('data-gg-tt-key'));
const tapeLines = (key: string): string[] => (READ[key].tape.tags as any[]).flatMap((t) => t.lines);
const NO_ZERO = /(^|[^0-9.])0%/;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(NOW_MS);
  _resetGgTapeTagsCache();
  _resetGgTapeReadCache();
  batch = () => clone(RAW);
  mode = 'ok';
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  _resetGgTapeTagsCache();
  _resetGgTapeReadCache();
});

describe('🏷 before a tap — 🅿️ only, no read', () => {
  it('the batched GET asks the tape-tags path with the symbol; no on-tap GET', async () => {
    await mount('CODX', 'card');
    expect(pathOf(batchCalls[0]).endsWith(GG_TAPE_PATH)).toBe(true);
    expect(new URL(batchCalls[0], 'http://x').searchParams.get('symbols')).toBe('CODX');
    expect(readCalls).toHaveLength(0);
  });

  it('head: the 🅿️ chip only, served text and title; no ⓘ, no fold, no read GET', async () => {
    const { container } = await mount('CODX', 'head');
    expect(keysOf(container)).toEqual(['pm']);
    expect(chips(container)[0].textContent).toBe('🅿️ 40%');
    expect(chips(container)[0].getAttribute('title')).toBe(RAW.rows.CODX.pm.title);
    expect(container.querySelector('.gg-tt-info')).toBeNull();
    expect(container.querySelector('.gg-tt-fold')).toBeNull();
    expect(readCalls).toHaveLength(0);
  });

  it('card before a click: 🅿️ + ⓘ (closed), zero tape chips, zero read GETs', async () => {
    const { container, getByTestId } = await mount('CODX', 'card');
    expect(keysOf(container)).toEqual(['pm']);
    expect(getByTestId('t-CODX-info').getAttribute('aria-expanded')).toBe('false');
    expect(container.querySelector('.gg-tt-fold')).toBeNull();
    for (const g of ['⚖', '⚡', '🧱', '🌑', '🛒']) expect(container.textContent).not.toContain(g);
    expect(readCalls).toHaveLength(0);
  });

  it('GG_TAPE_VISIBLE is 🅿️ alone', () => {
    expect(GG_TAPE_VISIBLE).toEqual(['pm']);
  });
});

describe('🏷 card — the ⓘ tap reads the tape', () => {
  it('click → "reading the tape…" → the five chips in the served order, every 🧪 line, "as of 10:05 ET", "Read tape"', async () => {
    const { container, getByTestId, queryByTestId } = await mount('CODX', 'card');
    fireEvent.click(getByTestId('t-CODX-info'));
    expect(readCalls).toHaveLength(1);
    expect(new URL(readCalls[0], 'http://x').searchParams.get('symbol')).toBe('CODX');
    expect(getByTestId('t-CODX-tape-loading').textContent).toBe(GG_TAPE_WORDS.loading);
    expect(queryByTestId('t-CODX-tape-read')).toBeNull();
    const fold = getByTestId('t-CODX-fold');
    for (const line of RAW.rows.CODX.pm.lines) expect(fold.textContent).toContain(line);
    await answer(readBody('ok'));
    expect(queryByTestId('t-CODX-tape-loading')).toBeNull();
    expect(keysOf(container)).toEqual(['pm', 'buyers', 'bursts', 'blocks', 'dark', 'retail']);
    expect(chips(container).map((c) => Array.from(c.textContent || '')[0])).toEqual(['🅿', '⚖', '⚡', '🧱', '🌑', '🛒']);
    for (const line of tapeLines('ok')) expect(getByTestId('t-CODX-fold').textContent).toContain(line);
    expect(getByTestId('t-CODX-fold').textContent).toContain('🧪 being tested');
    expect(getByTestId('t-CODX-asof').textContent).toBe('as of 10:05 ET');
    expect(getByTestId('t-CODX-tape-read').textContent).toBe(GG_TAPE_WORDS.read);
    expect(getByTestId('t-CODX-chip-buyers').getAttribute('title')).toBe(READ.ok.tape.tags[0].title);
    expect(getByTestId('t-CODX-chip-buyers').classList.contains('gg-tt--sell')).toBe(true);
    for (const c of chips(container)) expect(c.textContent).not.toContain('🧪');
  });

  it('close then open → asks again; NEGATIVE closing fires nothing', async () => {
    const { container, getByTestId } = await mount('CODX', 'card');
    const info = getByTestId('t-CODX-info');
    fireEvent.click(info);
    await answer(readBody('ok'));
    expect(readCalls).toHaveLength(1);
    fireEvent.click(info);
    await settle();
    expect(info.getAttribute('aria-expanded')).toBe('false');
    expect(container.querySelector('.gg-tt-fold')).toBeNull();
    expect(readCalls).toHaveLength(1);
    fireEvent.click(info);
    expect(readCalls).toHaveLength(2);
    /* the same-session read stays while the re-read is out */
    expect(keysOf(container)).toContain('buyers');
    expect(getByTestId('t-CODX-tape-loading')).toBeTruthy();
  });

  it('NEGATIVE closing while the read is out stops nothing: it lands, and opening again shows it', async () => {
    const { container, getByTestId } = await mount('CODX', 'card');
    const info = getByTestId('t-CODX-info');
    fireEvent.click(info);
    fireEvent.click(info);
    await answer(readBody('ok'));
    expect(container.querySelector('.gg-tt-fold')).toBeNull();
    fireEvent.click(info);
    expect(keysOf(container)).toEqual(['pm', 'buyers', 'bursts', 'blocks', 'dark', 'retail']);
  });

  it('head NEVER shows ⚖️ even when a read is held (card + head of one name)', async () => {
    stub();
    const r = render(
      <Fragment>
        <GgTapeTags symbol="CODX" form="card" testid="c" />
        <GgTapeTags symbol="CODX" form="head" testid="h" />
      </Fragment>,
    );
    await waitFor(() => expect(batchCalls.length).toBeGreaterThan(0));
    await settle();
    fireEvent.click(r.getByTestId('c-info'));
    await answer(readBody('ok'));
    expect(keysOf(r.getByTestId('c'))).toContain('buyers');
    expect(keysOf(r.getByTestId('h'))).toEqual(['pm']);
  });

  it('penny: no 🛒 chip, the served note', async () => {
    const { container, getByTestId } = await mount('PENNY', 'card');
    fireEvent.click(getByTestId('t-PENNY-info'));
    await answer(readBody('penny'));
    expect(keysOf(container)).toEqual(['pm', 'buyers', 'blocks', 'dark']);
    expect(getByTestId('t-PENNY-note').textContent).toBe(READ.penny.tape.notes[0]);
  });

  it('final → "Final — read through 20:00 ET", no age', async () => {
    const { container, getByTestId } = await mount('CODX', 'card');
    fireEvent.click(getByTestId('t-CODX-info'));
    await answer(readBody('final'));
    expect(getByTestId('t-CODX-asof').textContent).toBe('Final — read through 20:00 ET');
    expect(container.querySelector('.gg-tt--stale')).toBeNull();
  });
});

describe('🏷 NEGATIVE — a tap that does not read', () => {
  for (const key of ['failed', 'truncated', 'busy', 'thin', 'none'] as const) {
    it(`${key}: the served reason, no tape chip, "0%" nowhere, "Read tape"; tapping it fires ONE more GET`, async () => {
      const { container, getByTestId, queryByTestId } = await mount('CODX', 'card');
      fireEvent.click(getByTestId('t-CODX-info'));
      await answer(readBody(key, { symbol: 'CODX' }));
      expect(getByTestId('t-CODX-tape-why').textContent).toBe(READ[key].why);
      expect(keysOf(container)).toEqual(['pm']);
      expect(container.textContent).not.toMatch(NO_ZERO);
      expect(queryByTestId('t-CODX-tape-loading')).toBeNull();
      expect(container.textContent).not.toContain(GG_TAPE_WORDS.loading);
      expect(queryByTestId('t-CODX-asof')).toBeNull();
      fireEvent.click(getByTestId('t-CODX-tape-read'));
      expect(readCalls).toHaveLength(2);
    });
  }

  it('[C6] busy is answered at once: never "reading the tape…" after the answer, the button stays', async () => {
    const { getByTestId, queryByTestId, container } = await mount('CODX', 'card');
    fireEvent.click(getByTestId('t-CODX-info'));
    await answer(readBody('busy', { symbol: 'CODX' }));
    expect(container.textContent).not.toContain(GG_TAPE_WORDS.loading);
    expect(queryByTestId('t-CODX-tape-loading')).toBeNull();
    expect(getByTestId('t-CODX-tape-read')).toBeTruthy();
    expect(getByTestId('t-CODX-tape-why').textContent).toBe('another tape read is running — open again in a moment');
  });

  it('a failed request (bad body) → GG_TAPE_WORDS.failed + "Read tape"', async () => {
    const { getByTestId, container } = await mount('CODX', 'card');
    fireEvent.click(getByTestId('t-CODX-info'));
    await answer({ state: 'error', reason: 'bad_symbol' });
    expect(getByTestId('t-CODX-tape-why').textContent).toBe(GG_TAPE_WORDS.failed);
    expect(keysOf(container)).toEqual(['pm']);
    expect(getByTestId('t-CODX-tape-read')).toBeTruthy();
  });

  it('a 🅿️ reason (TAPEONLY): no 🅿️ chip, the ⓘ still there; open → the reason in the fold, then the read', async () => {
    const { container, getByTestId } = await mount('TAPEONLY', 'card');
    expect(keysOf(container)).toEqual([]);
    expect(container.textContent).not.toContain('no float on file');
    fireEvent.click(getByTestId('t-TAPEONLY-info'));
    expect(getByTestId('t-TAPEONLY-why').textContent).toBe('no float on file');
    expect(readCalls).toHaveLength(1);
  });

  it('head: a 🅿️ reason only (FAILED) → null', async () => {
    const { container } = await mount('FAILED', 'head');
    expect(container.innerHTML).toBe('');
  });

  for (const form of ['head', 'card', 'drawer'] as const) {
    it(`${form}: a symbol not in rows → null, no read GET`, async () => {
      const { container } = await mount('ZZZZ', form, 't-ZZZZ', true);
      expect(container.innerHTML).toBe('');
      expect(readCalls).toHaveLength(0);
    });
    for (const state of ['owner_only', 'off'] as const) {
      it(`${form}: batched state ${state} → null, no read GET`, async () => {
        batch = () => ({ state, rows: {} });
        const { container } = await mount('CODX', form, 't-CODX', true);
        expect(container.innerHTML).toBe('');
        expect(readCalls).toHaveLength(0);
      });
    }
    it(`${form}: batched state error → null`, async () => {
      batch = () => ({ state: 'error', reason: 'RuntimeError', rows: {} });
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
    it(`${form}: a rejected batch → null, nothing throws`, async () => {
      mode = 'reject';
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
    it(`${form}: batch HTTP 500 → null`, async () => {
      mode = 'http500';
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
    it(`${form}: a batch that is not JSON (a NaN token) → null, nothing throws`, async () => {
      batch = () => JSON.parse('{"state":"ok","rows":{"CODX":{"pm":{"pct":NaN}}}}');
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
  }
});

describe('🏷 drawer — the ⋯ edge', () => {
  it('open false → no GET; false → true → ONE GET; the fold has the 🅿️ lines and never a 🅿️ chip', async () => {
    const r = await mount('CODX', 'drawer', 'd', false);
    expect(readCalls).toHaveLength(0);
    expect(r.container.querySelector('[data-gg-tt-key="pm"].gg-tt-chip')).toBeNull();
    for (const line of RAW.rows.CODX.pm.lines) expect(r.getByTestId('d-fold').textContent).toContain(line);
    expect(r.getByTestId('d').classList.contains('ggw-drawer-row')).toBe(true);
    r.rerender(<GgTapeTags symbol="CODX" form="drawer" testid="d" open />);
    await settle();
    expect(readCalls).toHaveLength(1);
    expect(r.getByTestId('d-tape-loading').textContent).toBe(GG_TAPE_WORDS.loading);
    await answer(readBody('ok'));
    expect(keysOf(r.container)).toEqual(['buyers', 'bursts', 'blocks', 'dark', 'retail']);
    r.rerender(<GgTapeTags symbol="CODX" form="drawer" testid="d" open />);
    await settle();
    expect(readCalls).toHaveLength(1);
    r.rerender(<GgTapeTags symbol="CODX" form="drawer" testid="d" open={false} />);
    await settle();
    expect(readCalls).toHaveLength(1);
  });

  it('mounted open (the ⤢ view) → NO GET, the "Read tape" button; one tap → ONE GET', async () => {
    const r = await mount('CODX', 'drawer', 'x', true);
    expect(readCalls).toHaveLength(0);
    expect(r.queryByTestId('x-tape-loading')).toBeNull();
    fireEvent.click(r.getByTestId('x-tape-read'));
    expect(readCalls).toHaveLength(1);
    await answer(readBody('ok'));
    expect(keysOf(r.container)).toEqual(['buyers', 'bursts', 'blocks', 'dark', 'retail']);
  });

  it('NEGATIVE open undefined behaves as closed: no GET at mount', async () => {
    await mount('CODX', 'drawer', 'u');
    expect(readCalls).toHaveLength(0);
  });
});

describe('🏷 [C2] a read of another session is never drawn', () => {
  it('a held final read of session D, the batched session now D+1: no tape chip, no as-of, no "Final —" in card, drawer and the mounted-open drawer; the button shows; one tap → ONE GET', async () => {
    stub();
    const r = render(
      <Fragment>
        <GgTapeTags symbol="CODX" form="card" testid="c" />
        <GgTapeTags symbol="CODX" form="drawer" testid="d" open={false} />
        <GgTapeTags symbol="CODX" form="drawer" testid="x" open />
      </Fragment>,
    );
    await waitFor(() => expect(batchCalls.length).toBe(1));
    await settle();
    fireEvent.click(r.getByTestId('c-info'));
    await answer(readBody('final'));
    for (const t of ['c', 'd', 'x']) expect(r.getByTestId(`${t}-asof`).textContent).toBe('Final — read through 20:00 ET');
    /* the next session: the batched entry expires and is re-read with session D+1 */
    batch = () => ({ ...clone(RAW), session: D1 });
    vi.setSystemTime(NOW_MS + 300000);
    r.rerender(
      <Fragment>
        <GgTapeTags symbol="CODX" form="card" testid="c" />
        <GgTapeTags symbol="CODX" form="drawer" testid="d" open={false} />
        <GgTapeTags symbol="CODX" form="drawer" testid="x" open />
      </Fragment>,
    );
    await waitFor(() => expect(batchCalls.length).toBe(2));
    await settle();
    for (const t of ['c', 'd', 'x']) {
      const el = r.getByTestId(t);
      expect(keysOf(el).filter((k) => k !== 'pm'), t).toEqual([]);
      expect(r.queryByTestId(`${t}-asof`), t).toBeNull();
      expect(el.textContent, t).not.toContain('Final —');
      expect(r.getByTestId(`${t}-tape-read`), t).toBeTruthy();
    }
    expect(readCalls).toHaveLength(1);
    fireEvent.click(r.getByTestId('x-tape-read'));
    expect(readCalls).toHaveLength(2);
    for (const t of ['c', 'd', 'x']) expect(r.getByTestId(t).textContent, t).not.toContain('Final —');
    await answer(readBody('ok', { session: D1 }));
    expect(r.getByTestId('x-asof').textContent).toBe('as of 10:05 ET');
  });
});

describe('🏷 [C7] the age of a held read', () => {
  async function held(o: Record<string, unknown>, tapeO: Record<string, unknown> = {}) {
    const r = await mount('CODX', 'card');
    fireEvent.click(r.getByTestId('t-CODX-info'));
    const b = readBody('ok', o);
    b.tape = { ...b.tape, ...tapeO };
    await answer(b);
    return r;
  }

  it('live and 13 min old (> the read\'s 600 s) → each tape chip ends " · 13m" with the stale class; 🅿️ untouched', async () => {
    const r = await held({}, { read_at: NOW_S - 13 * 60 });
    expect(r.getByTestId('t-CODX-chip-buyers').textContent).toBe('⚖️ 46% · 13m');
    expect(r.getByTestId('t-CODX-chip-buyers').classList.contains('gg-tt--stale')).toBe(true);
    expect(r.getByTestId('t-CODX-chip-pm').textContent).toBe('🅿️ 40%');
    expect(r.getByTestId('t-CODX-chip-pm').classList.contains('gg-tt--stale')).toBe(false);
  });

  it('the read\'s OWN stale_after_sec decides: 13 min old with stale_after_sec 900 → not marked', async () => {
    const r = await held({ stale_after_sec: 900 }, { read_at: NOW_S - 13 * 60 });
    expect(r.container.querySelector('.gg-tt--stale')).toBeNull();
  });

  it('exactly stale_after_sec old → not marked', async () => {
    const r = await held({}, { read_at: NOW_S - 600 });
    expect(r.container.querySelector('.gg-tt--stale')).toBeNull();
  });

  it('NEGATIVE not live and a day old → never marked', async () => {
    const r = await held({ live: false }, { read_at: NOW_S - 86400 });
    expect(r.container.querySelector('.gg-tt--stale')).toBeNull();
    expect(r.container.textContent).not.toMatch(/·\s*\d+m/);
  });

  it('NEGATIVE a stray stale: true inside a fresh tape → not marked (nothing served is read as stale)', async () => {
    const r = await held({}, { stale: true });
    expect(r.container.querySelector('.gg-tt--stale')).toBeNull();
    expect(r.container.textContent).not.toMatch(/·\s*\d+m/);
  });

  it('NEGATIVE a fresh read (read_at = served time) → no age, no stale class', async () => {
    const r = await held({});
    expect(r.container.querySelector('.gg-tt--stale')).toBeNull();
  });
});

describe('🏷 lib', () => {
  it('GG_TAPE_READ_PATH = GG_TAPE_PATH + "/read"', () => {
    expect(GG_TAPE_READ_PATH).toBe(`${GG_TAPE_PATH}/read`);
    expect(GG_TAPE_READ_PATH).toBe('/chart-maps/gajjala/tape-tags/read');
  });

  it('the read fixture: the EIGHT cases, every body carries session, no tape carries stale', () => {
    expect(Object.keys(READ).sort()).toEqual(['busy', 'failed', 'final', 'none', 'ok', 'penny', 'thin', 'truncated']);
    for (const [k, b] of Object.entries(READ)) {
      expect(b.session, k).toBe(D);
      if (b.tape) expect(Object.keys(b.tape).sort(), k).toEqual(['as_of_et', 'final', 'n', 'notes', 'read_at', 'tags']);
      if (b.read === 'unread') expect('tape' in b, k).toBe(false);
    }
  });

  it('the batched fixture: 🅿️-only rows, session kept, no stale_after_sec / rule', () => {
    expect(RAW.session).toBe(D);
    expect('stale_after_sec' in RAW).toBe(false);
    expect('rule' in RAW).toBe(false);
    expect(Object.keys(RAW.pass).sort()).toEqual(['at_et', 'busy_at_et', 'names', 'wall_s']);
    for (const [s, row] of Object.entries(RAW.rows as Record<string, object>)) {
      for (const k of Object.keys(row)) expect(['pm', 'pm_why'], s).toContain(k);
    }
  });

  it('parseGgTapeRead: ok and unread carry the body\'s session; owner_only / off latch', () => {
    const ok = parseGgTapeRead(clone(READ.ok));
    if (ok.kind !== 'ok') throw new Error('ok');
    expect(ok.session).toBe(D);
    expect(ok.live).toBe(true);
    expect(ok.staleAfterSec).toBe(600);
    expect(ok.tape.tags).toHaveLength(5);
    const un = parseGgTapeRead(clone(READ.truncated));
    expect(un).toEqual({ kind: 'unread', why: 'read failed — truncated', session: D });
    expect(parseGgTapeRead({ state: 'owner_only', rows: {} })).toEqual({ kind: 'latch', state: 'owner_only' });
    expect(parseGgTapeRead({ state: 'off' })).toEqual({ kind: 'latch', state: 'off' });
  });

  it('NEGATIVE parseGgTapeRead bad: state error (bad_symbol too), read ok without a tape, unread without a why, junk', () => {
    expect(parseGgTapeRead({ state: 'error', reason: 'bad_symbol' }).kind).toBe('bad');
    expect(parseGgTapeRead({ state: 'error', reason: 'RuntimeError' }).kind).toBe('bad');
    const noTape = clone(READ.ok);
    delete noTape.tape;
    expect(parseGgTapeRead(noTape).kind).toBe('bad');
    expect(parseGgTapeRead({ ...clone(READ.ok), tape: { tags: 'x' } }).kind).toBe('bad');
    expect(parseGgTapeRead({ ...clone(READ.failed), why: '' }).kind).toBe('bad');
    expect(parseGgTapeRead({ ...clone(READ.failed), why: '   ' }).kind).toBe('bad');
    const noWhy = clone(READ.failed);
    delete noWhy.why;
    expect(parseGgTapeRead(noWhy).kind).toBe('bad');
    expect(parseGgTapeRead({ ...clone(READ.ok), read: 'maybe' }).kind).toBe('bad');
    for (const j of [null, undefined, 'x', 7, [], {}]) expect(parseGgTapeRead(j).kind).toBe('bad');
  });

  it('NEGATIVE a stray stale: true inside a tape is not read into GgTapeRead', () => {
    const b = clone(READ.ok);
    b.tape.stale = true;
    const p = parseGgTapeRead(b);
    if (p.kind !== 'ok') throw new Error('ok');
    expect('stale' in p.tape).toBe(false);
  });

  it('parseGgTapeTags: a batched row is 🅿️ only; a stray tape / tape_why is not read; a row with neither is dropped', () => {
    const p = clone(RAW);
    p.rows.CODX.tape = clone(READ.ok.tape);
    p.rows.CODX.tape_why = 'no prints yet';
    p.rows.EMPTY = { tape_why: 'no prints yet' };
    const r = parseGgTapeTags(p);
    if (r.kind !== 'ok') throw new Error('ok');
    expect(Object.keys(r.payload.rows.CODX).sort()).toEqual(['pm', 'pm_why']);
    expect(r.payload.rows.EMPTY).toBeUndefined();
    expect(r.payload.session).toBe(D);
    expect('stale_after_sec' in r.payload).toBe(false);
  });

  it('ggTapePmChip / ggTapeChips', () => {
    const p = parseGgTapeTags(clone(RAW));
    if (p.kind !== 'ok') throw new Error('ok');
    expect(ggTapePmChip(p.payload.rows.CODX)).toEqual({ key: 'pm', text: '🅿️ 40%', title: RAW.rows.CODX.pm.title, tone: 'flat', tape: false });
    expect(ggTapePmChip(p.payload.rows.TAPEONLY)).toBeNull();
    expect(ggTapePmChip(null)).toBeNull();
    const t = parseGgTapeRead(clone(READ.ok));
    if (t.kind !== 'ok') throw new Error('ok');
    expect(ggTapeChips(t.tape).map((c) => c.key)).toEqual(['buyers', 'bursts', 'blocks', 'dark', 'retail']);
    expect(ggTapeChips(t.tape).every((c) => c.tape)).toBe(true);
    expect(ggTapeChips(null)).toEqual([]);
  });

  it('ggTapeAgeText: live and older than stale_after_sec → "{n}m"; else null', () => {
    expect(ggTapeAgeText(1000, 1000 + 720, 600, true)).toBe('12m');
    expect(ggTapeAgeText(1000, 1000 + 600, 600, true)).toBeNull();
    expect(ggTapeAgeText(1000, 1000 + 86400, 600, false)).toBeNull();
    expect(ggTapeAgeText(null, 5000, 600, true)).toBeNull();
    expect(ggTapeAgeText(1000, 5000, null, true)).toBeNull();
  });

  it('ggTapeAsOfLine: live / final / read through; no time → null', () => {
    const t = { as_of_et: '10:05', read_at: 1, n: 1, final: false, notes: [], tags: [] };
    expect(ggTapeAsOfLine(t, true)).toBe('as of 10:05 ET');
    expect(ggTapeAsOfLine({ ...t, as_of_et: '20:00', final: true }, false)).toBe('Final — read through 20:00 ET');
    expect(ggTapeAsOfLine(t, false)).toBe('Read through 10:05 ET');
    expect(ggTapeAsOfLine({ ...t, as_of_et: null }, true)).toBeNull();
    expect(ggTapeAsOfLine(null, true)).toBeNull();
  });

  it('the lib exports no comparator and no filter', async () => {
    const lib: Record<string, unknown> = await import('../lib/ggTapeTags');
    for (const k of Object.keys(lib)) expect(k).not.toMatch(/sort|filter|compare|rank/i);
  });
});
