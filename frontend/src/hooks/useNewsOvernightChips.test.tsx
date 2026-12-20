/* 📰 useNewsOvernightChips — ONE GET for the whole page, owner only, the two failure paths (spec news_track §4 fe-chip 5,
 * [fixed: C8]). Negative cases marked N. The payload is the §3.1 example, typed here. */
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { _resetNewsOvernightChips, useNewsOvernightChip } from './useNewsOvernightChips';
import { publishCachedUser } from './userCache';
import type { CurrentUser } from './useUser';
import { NOC_PATH } from '../lib/newsOvernightChip';

const base = { email: 'someone@example.invalid', display_name: 'X', given_name: null, picture: null, is_default_user: false };
const OWNER: CurrentUser = { ...base, is_admin: true, is_primary_admin: true };
const HOUSE: CurrentUser = { ...base, is_admin: true, is_primary_admin: false };

const BLOCK = {
  side: 'bullish', n: 1, score: 1.0, yes: 1, no: 0, unknown: 0,
  session: '2026-12-21', badge: 'UNMEASURED', measured: false,
  text: '📰 🟢 bullish · n 1 · UNMEASURED',
  title: 'Overnight news · session 2026-12-21\nl2\nl3\nl4\nl5',
  href: '/chart-maps?tab=news&view=overnight&session=2026-12-21',
};
const PAYLOAD = {
  ok: true, reason: null, session: '2026-12-21', window: 'Fri Dec 18 4:00 PM → Mon Dec 21 9:30 AM ET',
  badge: 'UNMEASURED', measured: false, href: BLOCK.href,
  track_line: 'Track record: no session scored before the open has settled yet.',
  refresh_sec: 1800, counts: { bullish: 4, bearish: 6, no_read: 57 },
  by_symbol: { AAPL: BLOCK, TSM: { ...BLOCK, text: '📰 🟢 bullish · n 2 · UNMEASURED' } },
};

type Answer = { status: number; body?: unknown } | 'throw';
let answers: Answer[] = [];
let fetchSpy: ReturnType<typeof vi.fn>;

/** Each call takes the next answer; the last one repeats. */
function stub(...a: Answer[]) {
  answers = a;
  let i = 0;
  fetchSpy = vi.fn(async (_u: string, _init?: RequestInit) => {
    const ans = answers[Math.min(i, answers.length - 1)];
    i += 1;
    if (ans === 'throw') throw new Error('network down');
    return { ok: ans.status >= 200 && ans.status < 300, status: ans.status, json: async () => ans.body } as unknown as Response;
  });
  vi.stubGlobal('fetch', fetchSpy);
  return fetchSpy;
}

const chipCalls = () => fetchSpy.mock.calls.filter((c) => String(c[0]).endsWith(NOC_PATH)).length;

function Probe({ symbol, id }: { symbol: string; id: string }) {
  const c = useNewsOvernightChip(symbol);
  return <p data-testid={id}>{c ? c.text : 'none'}</p>;
}

function Many({ n, symbol = 'AAPL' }: { n: number; symbol?: string }) {
  return <>{Array.from({ length: n }, (_, i) => <Probe key={i} symbol={symbol} id={`p${i}`} />)}</>;
}

const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); await new Promise((r) => setTimeout(r, 0)); });
const text = (id = 'p0') => screen.getByTestId(id).textContent;

beforeEach(() => { _resetNewsOvernightChips(); });
afterEach(() => {
  cleanup();
  act(() => publishCachedUser(null));
  _resetNewsOvernightChips();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('one request, owner only', () => {
  it('owner + 50 mounted chips → exactly ONE fetch of NOC_PATH, credentials included, no-store', async () => {
    stub({ status: 200, body: PAYLOAD });
    publishCachedUser(OWNER);
    render(<Many n={50} />);
    await flush();
    expect(chipCalls()).toBe(1);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const init = fetchSpy.mock.calls[0][1] as RequestInit;
    expect(init.credentials).toBe('include');
    expect(init.cache).toBe('no-store');
    for (let i = 0; i < 50; i += 1) expect(text(`p${i}`)).toBe(BLOCK.text);
  });

  it('the lookup trims and upper-cases the symbol; an absent symbol gets no chip (N)', async () => {
    stub({ status: 200, body: PAYLOAD });
    publishCachedUser(OWNER);
    render(<><Probe symbol=" tsm " id="a" /><Probe symbol="MSFT" id="b" /><Probe symbol="" id="c" /></>);
    await flush();
    expect(text('a')).toBe('📰 🟢 bullish · n 2 · UNMEASURED');
    expect(text('b')).toBe('none');
    expect(text('c')).toBe('none');
    expect(chipCalls()).toBe(1);
  });

  it('N: no cached user → zero fetches, no chip', async () => {
    stub({ status: 200, body: PAYLOAD });
    render(<Many n={5} />);
    await flush();
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(text()).toBe('none');
  });

  it('N: a non-primary user (a house owner) → zero fetches, no chip', async () => {
    stub({ status: 200, body: PAYLOAD });
    publishCachedUser(HOUSE);
    render(<Many n={5} />);
    await flush();
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(text()).toBe('none');
  });

  it('the owner arriving after the chips mounted → one ask, then the chips draw', async () => {
    stub({ status: 200, body: PAYLOAD });
    render(<Many n={3} />);
    await flush();
    expect(fetchSpy).not.toHaveBeenCalled();
    act(() => publishCachedUser(OWNER));
    await flush();
    expect(chipCalls()).toBe(1);
    expect(text('p2')).toBe(BLOCK.text);
  });

  it('a re-ask only after the SERVED refresh_sec (fake timers)', async () => {
    vi.useFakeTimers();
    stub({ status: 200, body: PAYLOAD });
    publishCachedUser(OWNER);
    render(<Many n={3} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(chipCalls()).toBe(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(PAYLOAD.refresh_sec * 1000 - 1); });
    expect(chipCalls()).toBe(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    expect(chipCalls()).toBe(2);
    expect(text()).toBe(BLOCK.text);
  });

  it('N: no served refresh_sec → never re-asked while mounted', async () => {
    vi.useFakeTimers();
    stub({ status: 200, body: { ...PAYLOAD, refresh_sec: null } });
    publishCachedUser(OWNER);
    render(<Many n={2} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(PAYLOAD.refresh_sec * 1000 * 10); });
    expect(chipCalls()).toBe(1);
    expect(text()).toBe(BLOCK.text);
  });

  it('N: hostile payloads (a list, a string, by_symbol a list) → no chip, no throw', async () => {
    for (const body of [[PAYLOAD], 'AAPL', { ...PAYLOAD, by_symbol: [BLOCK] }, { ...PAYLOAD, by_symbol: { AAPL: [BLOCK] } }, null]) {
      _resetNewsOvernightChips();
      stub({ status: 200, body });
      publishCachedUser(OWNER);
      render(<Many n={2} />);
      await flush();
      expect(text()).toBe('none');
      expect(chipCalls()).toBe(1);
      cleanup();
    }
  });
});

describe('failure handling [fixed: C8]', () => {
  it('N: 404 → no chip; after EVERY chip unmounts and one mounts again → still ONE call (latched)', async () => {
    stub({ status: 404, body: { detail: 'Not Found' } }, { status: 200, body: PAYLOAD });
    publishCachedUser(OWNER);
    const r = render(<Many n={4} />);
    await flush();
    expect(chipCalls()).toBe(1);
    expect(text()).toBe('none');
    r.unmount();
    render(<Many n={1} />);
    await flush();
    expect(chipCalls()).toBe(1);
    expect(text()).toBe('none');
  });

  for (const [name, first] of [['500', { status: 500, body: {} }], ['a throwing fetch', 'throw'],
                               ['a body that is not an object', { status: 200, body: 'oops' }]] as const) {
    it(`N: ${name} → ONE call across re-renders while mounted (no loop); after every chip unmounts and one mounts → a SECOND call, and a good answer draws the chips`, async () => {
      stub(first as Answer, { status: 200, body: PAYLOAD });
      publishCachedUser(OWNER);
      const r = render(<Many n={4} />);
      await flush();
      expect(chipCalls()).toBe(1);
      expect(text()).toBe('none');
      r.rerender(<Many n={6} />);
      await flush();
      r.rerender(<Many n={2} />);
      await flush();
      act(() => publishCachedUser({ ...OWNER }));
      await flush();
      expect(chipCalls()).toBe(1);
      r.unmount();
      render(<Many n={3} />);
      await flush();
      expect(chipCalls()).toBe(2);
      expect(text('p2')).toBe(BLOCK.text);
    });
  }

  it('a good map followed by a failed refresh → the old chips stay on screen, and no loop', async () => {
    vi.useFakeTimers();
    stub({ status: 200, body: PAYLOAD }, { status: 502, body: {} });
    publishCachedUser(OWNER);
    const r = render(<Many n={3} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(text()).toBe(BLOCK.text);
    await act(async () => { await vi.advanceTimersByTimeAsync(PAYLOAD.refresh_sec * 1000); });
    expect(chipCalls()).toBe(2);
    expect(text()).toBe(BLOCK.text);
    await act(async () => { await vi.advanceTimersByTimeAsync(PAYLOAD.refresh_sec * 1000 * 5); });
    expect(chipCalls()).toBe(2);
    r.rerender(<Many n={1} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(chipCalls()).toBe(2);
    expect(text()).toBe(BLOCK.text);
  });

  it('N: a failure that lands after every chip left does not latch — the next mount asks', async () => {
    let release: (v: unknown) => void = () => {};
    fetchSpy = vi.fn()
      .mockImplementationOnce(() => new Promise((res) => { release = res; }))
      .mockImplementation(async () => ({ ok: true, status: 200, json: async () => PAYLOAD }));
    vi.stubGlobal('fetch', fetchSpy);
    publishCachedUser(OWNER);
    const r = render(<Many n={2} />);
    await flush();
    r.unmount();
    await act(async () => { release({ ok: false, status: 500, json: async () => ({}) }); await new Promise((x) => setTimeout(x, 0)); });
    render(<Many n={1} />);
    await flush();
    expect(chipCalls()).toBe(2);
    expect(text()).toBe(BLOCK.text);
  });
});
