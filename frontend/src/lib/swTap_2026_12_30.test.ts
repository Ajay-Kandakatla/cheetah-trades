// @vitest-environment node
/* 🔔 A push tap opens the alert's chart — the REAL service worker (public/sw.js) in a sandbox (2026-12-30, spec
 * alert_links §3.2). The link it builds must be the one lib/alertChart builds for the same row. */
import { describe, expect, it, vi } from 'vitest';
import { alertChartHref } from './alertChart';

async function nodeMod(name: string): Promise<any> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + name));
  return mod?.default || mod;
}
const root = (globalThis as any).process?.cwd?.() || '.';
const fs: any = await nodeMod('fs');
const vm: any = await nodeMod('vm');
const SW: string = fs.readFileSync(`${root}/public/sw.js`, 'utf8');

function boot(windows: any[] = []) {
  const listeners: Record<string, (ev: any) => void> = {};
  const openWindow = vi.fn(async (_url: string) => null);
  const matchAll = vi.fn(async (_o?: any) => windows);
  const show = vi.fn(async (_t: string, _o: any) => {});
  const sandbox: any = {
    console, fetch: vi.fn(), caches: { open: async () => ({ match: async () => undefined }) },
    addEventListener: (t: string, fn: (ev: any) => void) => { listeners[t] = fn; }, skipWaiting: () => {},
    clients: { claim: async () => {}, matchAll, openWindow }, location: { hostname: 'x.test', protocol: 'https:' },
    registration: { showNotification: show, pushManager: { getSubscription: async () => null } },
  };
  sandbox.self = sandbox;
  vm.runInNewContext(SW, sandbox, { filename: 'sw.js' });
  const run = async (type: string, ev: any) => {
    const pending: Promise<unknown>[] = [];
    listeners[type]({ ...ev, waitUntil: (p: Promise<unknown>) => { pending.push(p); } });
    await Promise.all(pending);
  };
  /** The push as it arrives, then a tap on what it showed. */
  const tap = async (payload: any) => {
    await run('push', { data: { json: () => payload, text: () => '' } });
    await run('notificationclick', { notification: { close: vi.fn(), data: show.mock.calls[0][1].data } });
  };
  return { tap, run, openWindow, matchAll, tapUrl: sandbox.tapUrl as (d: any) => string };
}
const APLUS = { title: 'x', kind: 'gajjala_setup', ticker: 'SNTI', url: '/chart-maps?tab=gajjala_watch&focus=SNTI' };
const CHART = '/chart/SNTI?k=gajjala_setup&to=%2Fchart-maps%3Ftab%3Dgajjala_watch%26focus%3DSNTI';

describe('sw.js — a tap opens the chart', () => {
  it('no window of the app: one new window, on the chart', async () => {
    const h = boot();
    await h.tap(APLUS);
    expect(h.openWindow.mock.calls).toEqual([[CHART]]);
  });

  it('the app is open: focus, then navigate, and no second window', async () => {
    const order: string[] = [];
    const other = { focus: vi.fn(), navigate: vi.fn() };
    const h = boot([{ focus: async () => { order.push('focus'); }, navigate: async (u: string) => { order.push(u); } }, other]);
    await h.tap(APLUS);
    expect(order).toEqual(['focus', CHART]);
    expect(other.focus).not.toHaveBeenCalled();
    expect(h.openWindow).not.toHaveBeenCalled();
  });

  it('asks only for the windows it controls', async () => {
    const h = boot();
    await h.tap(APLUS);
    expect(h.matchAll).toHaveBeenCalledTimes(1);
    expect(h.matchAll.mock.calls[0][0]).toEqual({ type: 'window' });
  });

  it('builds the same link as lib/alertChart', () => {
    const { tapUrl } = boot();
    for (const [ticker, kind, url] of [['SNTI', 'gajjala_setup', APLUS.url], ['BRK.B', 'long_term', '/chart-maps?tab=long_term'], ['mu', 'a b&c', '/x?y=é#z']]) {
      expect(tapUrl({ ticker, kind, url })).toBe(alertChartHref(ticker, kind, url));
    }
  });

  it('its ticker rule is lib/expandView PLAIN_RE, letter for letter', () => {
    const re = (src: string, name: string) => new RegExp(`const ${name} = (/.+/);`).exec(src)?.[1];
    const want = re(fs.readFileSync(`${root}/src/lib/expandView.ts`, 'utf8'), 'PLAIN_RE');
    expect(want).toBeTruthy();
    expect(re(SW, 'CHART_SYMBOL')).toBe(want);
  });

  it('knows no chart frame', () => {
    expect(SW).not.toMatch(/'(1m|5m|15m|daily)'/);
  });
});

describe('sw.js — NEGATIVE: today\'s page', () => {
  it('no kind, no ticker, not a plain ticker, another site → the push\'s own url', () => {
    const { tapUrl } = boot();
    const url = '/portfolio';
    for (const d of [{ url }, { url, kind: 'x' }, { url, ticker: 'MU' }, { url, kind: '', ticker: 'MU' }, { url, kind: 7, ticker: 'MU' },
      { url, kind: 'x', ticker: 7 }, { url, kind: 'x', ticker: '^GSPC' }, { url, kind: 'x', ticker: 'ES=F' }, { url, kind: 'x', ticker: '../x' }]) {
      expect(tapUrl(d)).toBe(url);
    }
    for (const away of ['https://evil.test/x', '//evil.test']) expect(tapUrl({ url: away, kind: 'x', ticker: 'MU' })).toBe(away);
  });

  it('nothing in the push at all → the app\'s first page', () => {
    const { tapUrl } = boot();
    for (const d of [undefined, null, {}, { url: 7 }, { url: '' }]) expect(tapUrl(d)).toBe('/');
  });

  it('a portfolio verdict keeps its acknowledging link (its url is nested, it has no ticker)', async () => {
    const h = boot();
    await h.tap({ title: 'x', kind: 'position_alert', data: { url: '/portfolio?ack=MU', symbol: 'MU' } });
    expect(h.openWindow.mock.calls).toEqual([['/portfolio?ack=MU']]);
  });

  it('focus or navigate refusing, or throwing, never fails the tap and never opens a second window', async () => {
    const no = async () => { throw new TypeError('refused'); };
    const boom = () => { throw new TypeError('thrown'); };
    for (const w of [{ focus: async () => {}, navigate: no }, { focus: no, navigate: no }, { focus: boom, navigate: boom }, { focus: async () => {} }]) {
      const h = boot([w]);
      await expect(h.tap(APLUS)).resolves.toBeUndefined();
      expect(h.openWindow).not.toHaveBeenCalled();
    }
  });
});
