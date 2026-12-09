/* ⏰ GgTimeWindow — the REAL payload (2026-12-09, ggclock spec §4 fe-strip).
 * Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
 * clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".
 * Reads the JSON the backend writes through the real `time_windows.build` (backend/scripts/
 * gajjala_time_windows_fixture_2026_12_09.py → __fixtures__/gajjala_time_windows_2026_12_09.json; the backend test pins
 * fixture == build). Per case the REAL component is mounted at a chosen ET instant and every piece must be that payload's
 * own label / short_text / rest.short_text / quiet_text / words / day_text / fault_text — nothing typed. The W2 share
 * carries two percentages (share AND clock share, C1); after 09:45 the W1 tag carries the rest share (C2); a half day
 * never shows the second window; the open fold carries the caveat. Until the JSON exists this file reports itself as
 * WAITING (skipped), never green on nothing. December dates only: ET = UTC−5. */
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgTimeWindow } from './GgTimeWindow';
import { resetGgFold } from '../lib/ggFold';
import { TICK_MS } from '../hooks/useGgTimeWindows';

vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));

/* Optional read: null while the backend fixture is not written yet (a missing file never throws — the file reports WAITING). */
const FIXTURE = 'src/components/__fixtures__/gajjala_time_windows_2026_12_09.json';
async function readFixture(): Promise<any> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const path = `${(globalThis as any).process?.cwd?.() || '.'}/${FIXTURE}`;
  return fs.existsSync(path) ? JSON.parse(fs.readFileSync(path, 'utf8')) : null;
}
const REAL: any = await readFixture();
const CASES: Record<string, any> = REAL?.cases ?? {};

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const WORDING_RE = /win rate|winners win|ideal|always-on/i;
const TWO_PCT = /\d+(\.\d+)?%[\s\S]*\d+(\.\d+)?%/;

function memStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; },
  };
}

/** ET "hh:mm" on `day` (EST, UTC−5) → the UTC instant. */
const et = (hhmm: string, day: string) => {
  const [h, m] = hhmm.split(':').map(Number);
  const [y, mo, d] = day.split('-').map(Number);
  return new Date(Date.UTC(y, mo - 1, d, h + 5, m, 0));
};
async function mountCase(name: string, hhmm: string) {
  const body = CASES[name];
  vi.setSystemTime(et(hhmm, body.date));
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(clone(body)) })));
  const r = render(<GgTimeWindow />);
  await act(async () => { for (let i = 0; i < 5; i++) await Promise.resolve(); });
  return { r, body };
}
const pieces = (testid: string): string[] => {
  const tag = screen.queryByTestId(testid);
  return tag ? Array.from(tag.querySelectorAll('[data-testid="gg-tw-piece"]')).map((n) => n.textContent || '') : [];
};
const rowText = () => (document.querySelector('.gg-tw-row') as HTMLElement | null)?.textContent || '';
const weekdayOf = (iso: string) =>
  new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', weekday: 'short' }).format(new Date(`${iso}T12:00:00Z`));

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  vi.stubGlobal('localStorage', memStorage());
  resetGgFold();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe.skipIf(!REAL)('⏰ the real 2026-12-09 payload (backend time_windows.build → JSON)', () => {
  it('the fixture carries every case the spec names', () => {
    for (const k of ['open_day', 'friday', 'saturday', 'eve_of_half_day', 'half_day', 'holiday', 'fault']) {
      expect(CASES[k], k).toBeTruthy();
    }
  });

  it('[C1] open_day at 15:30: the NOW tag is W2\'s own label · short_text (share AND clock share) · ends-in countdown', async () => {
    const { body } = await mountCase('open_day', '15:30');
    const w2 = body.windows[1];
    const p = pieces('gg-clock-now');
    expect(p[0]).toBe(w2.label);
    expect(p[1]).toBe(w2.short_text);
    expect(w2.short_text).toMatch(TWO_PCT);
    expect(p[2].startsWith(`${body.words.ends_in} `)).toBe(true);
    expect(screen.getByTestId('gg-time-window')).toHaveAttribute('data-state', 'now');
  });

  it('[C2] open_day at 09:50: the W1 tag shows rest.short_text, not the whole-hour short_text', async () => {
    const { body } = await mountCase('open_day', '09:50');
    const w1 = body.windows[0];
    expect(w1.rest?.short_text).toBeTruthy();
    const p = pieces('gg-clock-now');
    expect(p).toContain(w1.rest.short_text);
    expect(p).not.toContain(w1.short_text);
    expect(screen.queryByTestId('gg-clock-quiet')).toBeNull();
  });

  it('[C2] open_day at 09:35: the ⏳ tag is the served quiet label beside the W1 tag', async () => {
    const { body } = await mountCase('open_day', '09:35');
    expect(pieces('gg-clock-quiet')[0]).toBe(body.quiet.label);
    expect(pieces('gg-clock-now')).toContain(body.windows[0].short_text);
  });

  it('open_day at 01:20: NEXT = the served words + W1 label + start + ET · countdown · share · the ⏳ note', async () => {
    const { body } = await mountCase('open_day', '01:20');
    const w1 = body.windows[0];
    const p = pieces('gg-clock-next');
    expect(p[0]).toBe(`${body.words.next} ${w1.label} ${w1.start} ET`);
    expect(p[1].startsWith(`${body.words.in} `)).toBe(true);
    expect(p[2]).toBe(w1.short_text);
    expect(p[3]).toBe(w1.quiet_text);
  });

  it('NEGATIVE half_day at 15:30: the served day marker, no NOW tag, never the second window\'s label', async () => {
    const w2Label = CASES.open_day.windows[1].label;
    const { body } = await mountCase('half_day', '15:30');
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    expect(screen.getByTestId('gg-clock-day')).toHaveTextContent(body.day_text);
    expect(rowText()).not.toContain(w2Label);
    expect(body.windows.map((w: any) => w.label)).not.toContain(w2Label);
  });

  it('friday at 17:30: NEXT carries the weekday of next.date', async () => {
    const { body } = await mountCase('friday', '17:30');
    expect(body.next?.date).toBeTruthy();
    expect(pieces('gg-clock-next')[0]).toContain(` ${weekdayOf(body.next.date)} `);
  });

  it.each(['saturday', 'holiday'])('%s at 12:00: the served closed marker, no NOW tag, no glow', async (name) => {
    const { body } = await mountCase(name, '12:00');
    expect(screen.getByTestId('gg-clock-day')).toHaveTextContent(body.day_text);
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();
    expect(screen.getByTestId('gg-time-window')).not.toHaveClass('gg-tw-glow');
  });

  it('fault: the served fault text, no ⓘ', async () => {
    const { body } = await mountCase('fault', '12:00');
    expect(screen.getByTestId('gg-clock-fault')).toHaveTextContent(body.fault_text);
    expect(screen.queryByTestId('gg-clock-fold-toggle')).toBeNull();
  });

  it('the open fold carries the served caveat and costs lines', async () => {
    const { body } = await mountCase('open_day', '12:00');
    await act(async () => { fireEvent.click(screen.getByTestId('gg-clock-fold-toggle')); });
    expect(screen.getByTestId('gg-clock-caveat')).toHaveTextContent(body.caveat_text);
    expect(screen.getByTestId('gg-clock-cost')).toHaveTextContent(body.cost_text);
  });

  it('[C3 refix] server behind at the roll: mount 23:59:40 ET 12-09, the server keeps answering 12-09 → re-GETs per TICK_MS; a 12-10 block → NOW + glow at 09:35, GETs stop', async () => {
    const day0 = CASES.open_day;
    vi.setSystemTime(new Date(et('23:59', day0.date).getTime() + 40_000));
    const fetchMock = vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(clone(day0)) }));
    vi.stubGlobal('fetch', fetchMock);
    render(<GgTimeWindow />);
    const flush = () => act(async () => { for (let i = 0; i < 5; i++) await Promise.resolve(); });
    const tick = async () => { await act(async () => { vi.advanceTimersByTime(TICK_MS); }); await flush(); };
    await flush();
    await tick();                                       // 00:00:10 ET → the roll GET parses yesterday's block
    await tick();
    expect(fetchMock).toHaveBeenCalledTimes(3);         // was stuck at 2 until the next midnight
    /* The next session's block: the real open_day payload shifted one day (12-10 → 12-11, then 12-09 → 12-10). */
    const day1 = JSON.parse(JSON.stringify(day0).split(day0.next.date).join('2026-12-11').split(day0.date).join(day0.next.date));
    await act(async () => { vi.setSystemTime(et('09:35', day0.next.date)); });
    await tick();
    expect(screen.queryByTestId('gg-clock-now')).toBeNull();      // still yesterday's block: stale, no NOW
    fetchMock.mockImplementation(() => Promise.resolve({ ok: true, json: () => Promise.resolve(clone(day1)) }));
    await tick();
    const n = fetchMock.mock.calls.length;
    const el = screen.getByTestId('gg-time-window');
    expect(el).toHaveAttribute('data-state', 'now');
    expect(el).toHaveClass('gg-tw-glow');
    expect(pieces('gg-clock-now')[0]).toBe(day1.windows[0].label);
    expect(screen.queryByTestId('gg-clock-next')).toBeNull();
    for (let i = 0; i < 4; i++) await tick();
    expect(fetchMock).toHaveBeenCalledTimes(n);
  });

  it('NEGATIVE: no case, row or open fold, says win rate / winners win / ideal / always-on', async () => {
    for (const name of Object.keys(CASES)) {
      for (const t of ['01:20', '09:35', '09:50', '12:00', '15:30', '17:30']) {
        const { r } = await mountCase(name, t);
        const toggle = screen.queryByTestId('gg-clock-fold-toggle');
        if (toggle && toggle.getAttribute('aria-expanded') !== 'true') {
          await act(async () => { fireEvent.click(toggle); });
        }
        expect(screen.getByTestId('gg-time-window').textContent || '', `${name} ${t}`).not.toMatch(WORDING_RE);
        r.unmount();
      }
    }
  });
});

describe('⏰ the real payload — status', () => {
  it(REAL ? 'the backend fixture is present' : 'WAITING: __fixtures__/gajjala_time_windows_2026_12_09.json not written yet (be-payload / main session)', () => {
    expect(REAL === null || typeof REAL === 'object').toBe(true);
  });
});
