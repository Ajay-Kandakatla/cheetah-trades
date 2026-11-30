// @vitest-environment node
/* 🔊 2026-11-30 — the REAL service worker (frontend/public/sw.js) honours the server's `requireInteraction` flag ONLY
 * for the two Gajjala kinds (STICKY_FLAG_KINDS). Ajay: "Add mac notifications for me on the Bull and Kiss and fly for
 * new intraday entries.. Like Vesi for example.. I need special attention on such stocks...". The server sets the flag
 * only for his three setups (backend chart_maps/gajjala/loud.py); every other kind / value is ignored. Its own vm
 * harness (swReceipt.test.ts is not edited). iOS Safari ignores requireInteraction — Mac Chrome only.
 */
import { describe, expect, it, vi } from 'vitest';

async function nodeMod(name: string): Promise<any> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + name));
  return mod?.default || mod;
}
const root = (globalThis as any).process?.cwd?.() || '.';
const fs: any = await nodeMod('fs');
const vm: any = await nodeMod('vm');
const SW_SRC: string = fs.readFileSync(`${root}/public/sw.js`, 'utf8');

function boot() {
  const listeners: Record<string, (ev: any) => void> = {};
  const show = vi.fn(async () => {});
  const sandbox: any = {
    console: { warn: () => {}, log: () => {}, error: () => {} },
    fetch: vi.fn(async () => ({ ok: true })),
    caches: { open: async () => ({ match: async () => undefined, put: async () => {} }) },
    addEventListener: (type: string, fn: (ev: any) => void) => { listeners[type] = fn; },
    skipWaiting: () => {},
    clients: { claim: async () => {}, matchAll: async () => [] },
    location: { hostname: 'pounce.example', protocol: 'https:' },
    registration: { showNotification: show, pushManager: { getSubscription: async () => null } },
    Date,
  };
  sandbox.self = sandbox;
  vm.runInNewContext(SW_SRC, sandbox, { filename: 'sw.js' });
  const fire = async (payload: unknown) => {
    const pending: Promise<unknown>[] = [];
    listeners.push({
      data: { json: () => payload, text: () => JSON.stringify(payload) },
      waitUntil: (p: Promise<unknown>) => { pending.push(p); },
    });
    await Promise.all(pending);
  };
  return { fire, show };
}

async function options(payload: Record<string, unknown>): Promise<any> {
  const h = boot();
  await h.fire({ title: 'x', ...payload });
  return (h.show.mock.calls[0] as unknown as [string, any])[1];
}

describe('sw.js — the 🔊 sticky flag (2026-11-30)', () => {
  it('the flag makes a 🧠 potential and a 🎯 A+ sticky', async () => {
    expect((await options({ kind: 'gajjala_potential', requireInteraction: true })).requireInteraction).toBe(true);
    expect((await options({ kind: 'gajjala_setup', requireInteraction: true })).requireInteraction).toBe(true);
  });

  it('NEGATIVE: a 🧠 without the flag, or with a non-boolean flag, is not sticky', async () => {
    expect((await options({ kind: 'gajjala_potential' })).requireInteraction).toBe(false);
    for (const v of ['true', 1, 'yes', null, false]) {
      expect((await options({ kind: 'gajjala_potential', requireInteraction: v })).requireInteraction).toBe(false);
    }
  });

  it('NEGATIVE: the flag on any other kind is ignored', async () => {
    for (const k of ['luk_setup', 'gajjala_vol_dried', 'gajjala_si_cross', 'gajjala_1m_potential', 'long_term', 'gajjala_potentialX']) {
      expect((await options({ kind: k, requireInteraction: true })).requireInteraction).toBe(false);
    }
    expect((await options({ requireInteraction: true })).requireInteraction).toBe(false);
  });

  it('STICKY_KINDS is untouched: the A+ kinds stay sticky without the flag', async () => {
    expect((await options({ kind: 'gajjala_setup' })).requireInteraction).toBe(true);
    expect((await options({ kind: 'gajjala_1m_setup' })).requireInteraction).toBe(true);
    expect(SW_SRC).toMatch(/const STICKY_KINDS = \['volume_breakout', 'rising_momentum', 'gajjala_setup', 'gajjala_1m_setup'\];/);
    expect(SW_SRC).toMatch(/const STICKY_FLAG_KINDS = \['gajjala_setup', 'gajjala_potential'\];/);
  });

  it('the tag rides through unchanged — two tags, two cards', async () => {
    const h = boot();
    await h.fire({ title: '🧠 VESI', kind: 'gajjala_potential', tag: 'gg-pot-intraday_vcp-VESI', requireInteraction: true });
    await h.fire({ title: '🎯 A+ · VESI', kind: 'gajjala_setup', tag: 'gg-intraday_vcp-VESI', requireInteraction: true });
    const tags = h.show.mock.calls.map((c: any) => c[1].tag);
    expect(tags).toEqual(['gg-pot-intraday_vcp-VESI', 'gg-intraday_vcp-VESI']);
    expect(new Set(tags).size).toBe(2);
  });
});
