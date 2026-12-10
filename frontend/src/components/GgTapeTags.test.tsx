/* 🏷 GG tape + premarket tags — the REAL component over the §3.6 payload fixture (2026-12-10, spec tapetags §3.7, WP
 * fe-tags). Ajay 2026-12-10: "Yes please dd these love it", then "May be add tags".
 *
 * The fixture is the served payload shape (every word a stand-in for a served one): CODX = all six tags, PMONLY = 🅿️ only,
 * TAPEONLY = tape only, STALE = a stale read, PENNY = no 🛒 + the note, CATCH = catching up, FAILED = both reasons.
 * The REAL hook reads a stubbed GET. Three forms: head (🅿️ ⚖️ only), card (🅿️ ⚖️ + ⓘ fold), drawer (fold only, never
 * 🅿️ / ⚖️). NEGATIVES: no pm / no tape / no row / owner_only / off / rejected / NaN body / not-live age. */
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from './__fixtures__/gg_tape_tags_2026_12_10.json';
import { GgTapeTags, type GgTapeForm } from './GgTapeTags';
import { _resetGgTapeTagsCache } from '../hooks/useGgTapeTags';
import { GG_TAPE_PATH, ggTapeAgeText, ggTapeAsOfLine, ggTapeVisible, parseGgTapeTags } from '../lib/ggTapeTags';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const RAW = fixture as any;
/* 10:07 ET 2026-12-10 = the fixture's served_at_et */
const NOW_MS = Date.UTC(2026, 11, 10, 15, 7, 0);

let body: () => Promise<unknown> = async () => clone(RAW);
let calls: string[] = [];
let mode: 'ok' | 'reject' | 'http500' = 'ok';
function stub() {
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (u: RequestInfo | URL) => {
    const url = String(u);
    calls.push(url);
    if (mode === 'reject') throw new Error('down');
    if (mode === 'http500') return { ok: false, status: 500, json: async () => ({}) } as unknown as Response;
    return { ok: true, status: 200, json: body } as unknown as Response;
  }));
}

async function mount(sym: string, form: GgTapeForm, testid = `t-${sym}`) {
  stub();
  const r = render(<GgTapeTags symbol={sym} form={form} testid={testid} />);
  await waitFor(() => expect(calls.length).toBeGreaterThan(0));
  await act(async () => { await new Promise((res) => setTimeout(res, 10)); });
  return r;
}
const chips = (el: ParentNode) => Array.from(el.querySelectorAll('[data-gg-tt-key].gg-tt-chip')) as HTMLElement[];
const keysOf = (el: ParentNode) => chips(el).map((c) => c.getAttribute('data-gg-tt-key'));
const allLines = (sym: string): string[] => {
  const r = RAW.rows[sym];
  return [...(r.pm?.lines ?? []), ...((r.tape?.tags ?? []).flatMap((t: any) => t.lines))];
};

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(NOW_MS);
  _resetGgTapeTagsCache();
  body = async () => clone(RAW);
  mode = 'ok';
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  _resetGgTapeTagsCache();
});

describe('🏷 the three forms over the fixture', () => {
  it('the GET asks the tape-tags path with the symbol', async () => {
    await mount('CODX', 'head');
    expect(new URL(calls[0], 'http://x').pathname.endsWith(GG_TAPE_PATH)).toBe(true);
    expect(new URL(calls[0], 'http://x').searchParams.get('symbols')).toBe('CODX');
  });

  it('head: 🅿️ and ⚖️ only, served text and served title; no ⓘ, no fold', async () => {
    const { container } = await mount('CODX', 'head');
    expect(keysOf(container)).toEqual(['pm', 'buyers']);
    const [pm, buy] = chips(container);
    expect(pm.textContent).toBe('🅿️ 40%');
    expect(pm.getAttribute('title')).toBe(RAW.rows.CODX.pm.title);
    expect(buy.textContent).toBe('⚖️ 46%');
    expect(buy.getAttribute('title')).toBe(RAW.rows.CODX.tape.tags[0].title);
    expect(buy.classList.contains('gg-tt--sell')).toBe(true);
    expect(container.querySelector('.gg-tt-info')).toBeNull();
    expect(container.querySelector('.gg-tt-fold')).toBeNull();
    for (const g of ['⚡', '🧱', '🌑', '🛒']) expect(container.textContent).not.toContain(g);
  });

  it('card: 🅿️ ⚖️ + one closed ⓘ; opened → every served chip, every served line, "🧪 being tested", the as-of line', async () => {
    const { container, getByTestId } = await mount('CODX', 'card');
    expect(keysOf(container)).toEqual(['pm', 'buyers']);
    const info = getByTestId('t-CODX-info');
    expect(info.getAttribute('aria-expanded')).toBe('false');
    expect(container.querySelector('.gg-tt-fold')).toBeNull();
    expect(container.textContent).not.toContain('🧪 being tested');
    fireEvent.click(info);
    expect(info.getAttribute('aria-expanded')).toBe('true');
    expect(keysOf(container)).toEqual(['pm', 'buyers', 'bursts', 'blocks', 'dark', 'retail']);
    const fold = getByTestId('t-CODX-fold');
    for (const line of allLines('CODX')) expect(fold.textContent).toContain(line);
    expect(fold.textContent).toContain('🧪 being tested');
    expect(getByTestId('t-CODX-asof').textContent).toBe('as of 10:00 ET');   // the BE golden's CODX tape as_of_et (fixture = BE golden 'live', 2026-12-10)
    fireEvent.click(info);
    expect(container.querySelector('.gg-tt-fold')).toBeNull();
  });

  it('drawer: the fold only — the four other chips + every served line; NO 🅿️ / ⚖️ chip', async () => {
    const { container, getByTestId } = await mount('CODX', 'drawer');
    expect(keysOf(container)).toEqual(['bursts', 'blocks', 'dark', 'retail']);
    expect(container.querySelector('[data-gg-tt-key="pm"].gg-tt-chip')).toBeNull();
    expect(container.querySelector('[data-gg-tt-key="buyers"].gg-tt-chip')).toBeNull();
    expect(container.querySelector('.gg-tt-info')).toBeNull();
    const fold = getByTestId('t-CODX-fold');
    for (const line of allLines('CODX')) expect(fold.textContent).toContain(line);
    expect(getByTestId('t-CODX').classList.contains('ggw-drawer-row')).toBe(true);
  });

  it('display order = the served order 🅿️ ⚖️ ⚡ 🧱 🌑 🛒', async () => {
    const { container, getByTestId } = await mount('CODX', 'card');
    fireEvent.click(getByTestId('t-CODX-info'));
    expect(chips(container).map((c) => Array.from(c.textContent || '')[0])).toEqual(['🅿', '⚖', '⚡', '🧱', '🌑', '🛒']);
  });

  it('a tag served as testing keeps its chip unchanged — the 🧪 words live in the fold only', async () => {
    const { container } = await mount('CODX', 'head');
    for (const c of chips(container)) expect(c.textContent).not.toContain('🧪');
  });
});

describe('🏷 NEGATIVE — what is not served is not drawn', () => {
  it('no pm (TAPEONLY) → no 🅿️ chip; the reason only inside the fold; "0%" nowhere', async () => {
    const { container, getByTestId } = await mount('TAPEONLY', 'card');
    expect(keysOf(container)).toEqual(['buyers']);
    expect(container.textContent).not.toContain('no float on file');
    fireEvent.click(getByTestId('t-TAPEONLY-info'));
    expect(getByTestId('t-TAPEONLY-fold').textContent).toContain('no float on file');
    expect(container.querySelector('[data-gg-tt-key="pm"]')).toBeNull();
    expect(container.textContent).not.toMatch(/(^|[^0-9.])0%/);
  });

  it('no tape (PMONLY) → no tape chip, no gg-tt--sell class, the reason in the fold', async () => {
    const { container, getByTestId } = await mount('PMONLY', 'card');
    expect(keysOf(container)).toEqual(['pm']);
    expect(container.querySelector('.gg-tt--sell')).toBeNull();
    fireEvent.click(getByTestId('t-PMONLY-info'));
    expect(getByTestId('t-PMONLY-why').textContent).toBe('no prints yet');
    expect(container.textContent).not.toMatch(/sell/i);
    expect(container.querySelector('.gg-tt--sell')).toBeNull();
  });

  it('both reasons (FAILED): head draws nothing; card draws only the ⓘ; drawer prints both reasons', async () => {
    const head = await mount('FAILED', 'head', 'h');
    expect(head.container.innerHTML).toBe('');
    head.unmount();
    _resetGgTapeTagsCache();
    const card = await mount('FAILED', 'card', 'c');
    expect(chips(card.container)).toHaveLength(0);
    expect(card.getByTestId('c-info')).toBeTruthy();
    card.unmount();
    _resetGgTapeTagsCache();
    const dr = await mount('FAILED', 'drawer', 'd');
    const whys = Array.from(dr.container.querySelectorAll('[data-testid="d-why"]')).map((e) => e.textContent);
    expect(whys).toEqual(['no premarket volume', 'read failed — rate_limited']);
  });

  it('catching up (CATCH) → the served reason in the fold, no tape chip', async () => {
    const { container } = await mount('CATCH', 'drawer');
    expect(container.textContent).toContain('catching up — read through 07:30');
    expect(container.querySelector('[data-gg-tt-key="buyers"]')).toBeNull();
  });

  it('penny (PENNY) → no 🛒 chip; the served note in the fold', async () => {
    const { container, getByTestId } = await mount('PENNY', 'drawer');
    expect(keysOf(container)).toEqual(['blocks', 'dark']);
    expect(getByTestId('t-PENNY-note').textContent).toBe(RAW.rows.PENNY.tape.notes[0]);
  });

  for (const form of ['head', 'card', 'drawer'] as const) {
    it(`${form}: a symbol not in rows → null (no empty box)`, async () => {
      const { container } = await mount('ZZZZ', form);
      expect(container.innerHTML).toBe('');
    });
    for (const state of ['owner_only', 'off'] as const) {
      it(`${form}: state ${state} → null`, async () => {
        body = async () => ({ state, rows: {} });
        const { container } = await mount('CODX', form);
        expect(container.innerHTML).toBe('');
      });
    }
    it(`${form}: state error → null`, async () => {
      body = async () => ({ state: 'error', reason: 'RuntimeError', rows: {} });
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
    it(`${form}: a rejected fetch → null, nothing throws`, async () => {
      mode = 'reject';
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
    it(`${form}: HTTP 500 → null`, async () => {
      mode = 'http500';
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
    it(`${form}: a body that is not JSON (a NaN token) → null, nothing throws`, async () => {
      body = async () => JSON.parse('{"state":"ok","rows":{"CODX":{"pm":{"pct":NaN}}}}');
      const { container } = await mount('CODX', form);
      expect(container.innerHTML).toBe('');
    });
  }
});

describe('🏷 stale and final', () => {
  it('stale (STALE: live, read 11 min old > 600 s, the BE golden) → each tape chip ends " · 11m" with the stale class; 🅿️ untouched', async () => {
    const { container } = await mount('STALE', 'head');
    const [pm, buy] = chips(container);
    expect(buy.textContent).toBe('⚖️ 52% · 11m');
    expect(buy.classList.contains('gg-tt--stale')).toBe(true);
    expect(pm.textContent).toBe('🅿️ 12%');
    expect(pm.classList.contains('gg-tt--stale')).toBe(false);
  });

  it('NEGATIVE a fresh read (CODX, 1 min old) → no age, no stale class', async () => {
    const { container } = await mount('CODX', 'head');
    expect(container.querySelector('.gg-tt--stale')).toBeNull();
    expect(container.textContent).not.toMatch(/·\s*\d+m/);
  });

  it('the age between polls: served stale false but live and 13 min old → " · 13m" + class', async () => {
    body = async () => {
      const p = clone(RAW);
      p.rows.CODX.tape.read_at = NOW_MS / 1000 - 13 * 60;
      return p;
    };
    const { container } = await mount('CODX', 'head');
    expect(chips(container)[1].textContent).toBe('⚖️ 46% · 13m');
    expect(chips(container)[1].classList.contains('gg-tt--stale')).toBe(true);
  });

  it('exactly stale_after_sec old → not stale', async () => {
    body = async () => {
      const p = clone(RAW);
      p.rows.CODX.tape.read_at = NOW_MS / 1000 - 600;
      return p;
    };
    const { container } = await mount('CODX', 'head');
    expect(container.querySelector('.gg-tt--stale')).toBeNull();
  });

  it('NEGATIVE [C4] live false with a day-old read → no age, no stale class, the fold says "Final — read through 20:00 ET"', async () => {
    body = async () => {
      const p = clone(RAW);
      p.live = false;
      p.rows.CODX.tape = { ...p.rows.CODX.tape, as_of_et: '20:00', read_at: NOW_MS / 1000 - 86400, stale: false, final: true };
      return p;
    };
    const { container, getByTestId } = await mount('CODX', 'card');
    fireEvent.click(getByTestId('t-CODX-info'));
    expect(container.querySelector('.gg-tt--stale')).toBeNull();
    expect(container.textContent).not.toMatch(/·\s*\d+m/);
    expect(getByTestId('t-CODX-asof').textContent).toBe('Final — read through 20:00 ET');
  });

  it('NEGATIVE live false, not final (cursor 19:40) → "Read through 19:40 ET", no age', async () => {
    body = async () => {
      const p = clone(RAW);
      p.live = false;
      p.rows.CODX.tape = { ...p.rows.CODX.tape, as_of_et: '19:40', read_at: NOW_MS / 1000 - 7200, stale: false, final: false };
      return p;
    };
    const { container, getByTestId } = await mount('CODX', 'drawer');
    expect(getByTestId('t-CODX-asof').textContent).toBe('Read through 19:40 ET');
    expect(container.querySelector('.gg-tt--stale')).toBeNull();
  });
});

describe('🏷 lib helpers', () => {
  it('ggTapeAgeText: live and older than stale_after_sec → "{n}m"; else null', () => {
    expect(ggTapeAgeText(1000, 1000 + 720, 600, true)).toBe('12m');
    expect(ggTapeAgeText(1000, 1000 + 600, 600, true)).toBeNull();
    expect(ggTapeAgeText(1000, 1000 + 86400, 600, false)).toBeNull();
    expect(ggTapeAgeText(null, 5000, 600, true)).toBeNull();
    expect(ggTapeAgeText(1000, 5000, null, true)).toBeNull();
  });
  it('ggTapeVisible: the asked keys, served order; null row → []', () => {
    const p = parseGgTapeTags(clone(RAW));
    if (p.kind !== 'ok') throw new Error('fixture');
    expect(ggTapeVisible(p.payload.rows.CODX, ['pm', 'buyers']).map((c) => c.key)).toEqual(['pm', 'buyers']);
    expect(ggTapeVisible(p.payload.rows.CODX, ['retail', 'pm']).map((c) => c.key)).toEqual(['pm', 'retail']);
    expect(ggTapeVisible(null, ['pm'])).toEqual([]);
  });
  it('parseGgTapeTags: owner_only / off latch; error / junk / no rows are bad; a tag without text is dropped', () => {
    expect(parseGgTapeTags({ state: 'owner_only', rows: {} }).kind).toBe('latch');
    expect(parseGgTapeTags({ state: 'off', rows: {} }).kind).toBe('latch');
    expect(parseGgTapeTags({ state: 'error', reason: 'X', rows: {} }).kind).toBe('bad');
    expect(parseGgTapeTags(null).kind).toBe('bad');
    expect(parseGgTapeTags({ state: 'ok' }).kind).toBe('bad');
    const p = clone(RAW);
    p.rows.CODX.tape.tags[1].text = '';
    const r = parseGgTapeTags(p);
    if (r.kind !== 'ok') throw new Error('ok');
    expect(r.payload.rows.CODX.tape!.tags.map((t) => t.key)).toEqual(['buyers', 'blocks', 'dark', 'retail']);
  });
  it('ggTapeAsOfLine: live / final / read through; no time → null', () => {
    const t = { as_of_et: '10:05', read_at: 1, n: 1, stale: false, final: false, notes: [], tags: [] };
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
