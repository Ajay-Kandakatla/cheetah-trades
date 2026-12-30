/* Cheetah service worker — handles incoming push notifications + click routing.
   Registered from src/lib/pushSubscribe.ts on app load. */

self.addEventListener('install', (event) => {
  // Activate immediately so updates take effect on next page load.
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

/* Stays on screen until he acts on Mac Chrome; iOS Safari IGNORES requireInteraction (his iPhone sees only the title lead):
   the two 🚩 A+ entry kinds joined 2026-11-17 — Ajay: "an alert for me please Missed AKAN and GP". */
const STICKY_KINDS = ['volume_breakout', 'rising_momentum', 'gajjala_setup', 'gajjala_1m_setup'];
/* 🔊 2026-11-30 — Ajay: "I need special attention on such stocks" (Bull flag / Kiss & fly / Intraday VCP). A payload
   flag, honoured ONLY for these two kinds; the server sets it only for his three setups (chart_maps/gajjala/loud.py). */
const STICKY_FLAG_KINDS = ['gajjala_setup', 'gajjala_potential'];

self.addEventListener('push', (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (e) {
    payload = { title: 'Cheetah', body: event.data ? event.data.text() : '' };
  }

  const title = payload.title || 'Cheetah';
  const options = {
    body: payload.body || '',
    icon: '/icon-192.png',
    badge: '/icon-192.png',
    tag: payload.tag || 'cheetah',
    data: { url: payload.url || (payload.data && payload.data.url) || '/', ...payload },
    requireInteraction: STICKY_KINDS.indexOf(payload.kind) >= 0 || (payload.requireInteraction === true && STICKY_FLAG_KINDS.indexOf(payload.kind) >= 0),
    vibrate: [200, 100, 200],
  };

  // The receipt (below) runs only AFTER the notification is on screen, and a
  // receipt failure never fails the push: the notification is what matters.
  event.waitUntil(
    self.registration.showNotification(title, options)
      .then(() => sendReceipt(payload).catch(() => { /* best-effort */ })),
  );
});

/* --------------------------------------------------------------------------
   Delivery receipts (2026-10-21). Ajay, on a 🚩 A+ push the server recorded as
   sent 3 / failed 0: "Oh man I did not get an A+ alert for it then today" —
   and "Yes POLA reached and SAIQ too" for the two pushes around it. `sent` is
   the push service accepting the message; nothing server-side knew whether
   the phone SHOWED it. Now, once showNotification has resolved, the worker
   echoes the `push_id` the sender stamped on the payload to POST /push/receipt
   together with its own subscription endpoint (the credential — only this
   device and the server know it) and a clock stamp. Nothing else: no title,
   no body, no key. A payload without push_id (an old sender, the Settings-page
   test ping) posts nothing. /alerts then prints "shown on 2 of 3 devices".
   -------------------------------------------------------------------------- */
function receiptBody(payload, endpoint) {
  if (!payload || typeof payload.push_id !== 'string' || !payload.push_id) return null;
  if (typeof endpoint !== 'string' || !endpoint) return null;
  return { push_id: payload.push_id, endpoint: endpoint, shown_at: Date.now() };
}

async function sendReceipt(payload) {
  if (!payload || !payload.push_id) return;
  const sub = await self.registration.pushManager.getSubscription();
  const body = receiptBody(payload, sub && sub.endpoint);
  if (!body) return;
  const cfg = await loadConfig();
  await fetch(`${cfg.api}/push/receipt`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

/* A tap opens the alert's chart (2026-12-30, spec alert_links §3.2). Every stock push already carries `kind` + `ticker` +
   `url`, so nothing changes on the server. The page behind /chart/ picks the frame and sends anyone but the owner on to `to`
   (src/lib/alertChart.ts); no frame is known here. No kind, or no plain ticker → the push's own url, as before. */
const CHART_SYMBOL = /^[A-Z][A-Z0-9.\-]{0,9}$/;   // == src/lib/expandView.ts PLAIN_RE (test-pinned)
function tapUrl(data) {
  const own = (data && typeof data.url === 'string' && data.url) || '/';
  const sym = data && typeof data.ticker === 'string' ? data.ticker.trim().toUpperCase() : '';
  if (!data || typeof data.kind !== 'string' || !data.kind || !CHART_SYMBOL.test(sym)) return own;
  if (own[0] !== '/' || own[1] === '/') return own;
  return '/chart/' + encodeURIComponent(sym) + '?k=' + encodeURIComponent(data.kind) + '&to=' + encodeURIComponent(own);
}

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = tapUrl(event.notification.data);

  event.waitUntil(
    // Only the windows this worker controls: navigate() rejects for any other, and the app came up on its old page.
    self.clients.matchAll({ type: 'window' }).then((clientsArr) => {
      // If the app is already open, focus it and navigate. Never openWindow after focus: one tap may allow only one.
      for (const client of clientsArr) {
        if ('focus' in client) {
          const quietly = (fn) => new Promise((done) => { done(fn()); }).catch(() => { /* ignore */ });
          quietly(() => client.focus());
          return 'navigate' in client ? quietly(() => client.navigate(url)) : undefined;
        }
      }
      // Otherwise open a new window
      if (self.clients.openWindow) return self.clients.openWindow(url);
    }),
  );
});

/* --------------------------------------------------------------------------
   Self-healing subscription (2026-09-03). Push endpoints rotate; when the
   browser fires pushsubscriptionchange we re-subscribe with the same VAPID
   key and re-register with the backend, so a rotation never turns into
   "my phone alerts are not working". The API base + device label are handed
   over by src/lib/pushSubscribe.ts (postMessage + the Cache API) because a
   worker cannot read the page's config.
   -------------------------------------------------------------------------- */
const CONFIG_CACHE = 'cheetah-config';
const CONFIG_KEY = '/__cheetah_config';

function defaultApiBase() {
  const host = self.location.hostname;
  if (host === 'localhost' || host === '127.0.0.1') return 'http://localhost:8000';
  return `${self.location.protocol}//${host}:8000`;
}

async function loadConfig() {
  try {
    const c = await caches.open(CONFIG_CACHE);
    const r = await c.match(CONFIG_KEY);
    if (r) return await r.json();
  } catch (e) { /* fall through */ }
  return { api: defaultApiBase(), label: 'Pounce · service worker' };
}

self.addEventListener('message', (event) => {
  const d = event.data || {};
  if (d.type !== 'cheetah:config') return;
  event.waitUntil((async () => {
    try {
      const c = await caches.open(CONFIG_CACHE);
      await c.put(CONFIG_KEY, new Response(JSON.stringify({ api: d.api, label: d.label }),
        { headers: { 'Content-Type': 'application/json' } }));
    } catch (e) { /* ignore */ }
  })());
});

async function resubscribe(oldSub) {
  const cfg = await loadConfig();
  let key = oldSub && oldSub.options && oldSub.options.applicationServerKey;
  if (!key) {
    const r = await fetch(`${cfg.api}/push/public-key`, { credentials: 'include' });
    const j = await r.json();
    if (!j.public_key) throw new Error('no VAPID key');
    const b64 = (j.public_key + '='.repeat((4 - (j.public_key.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/');
    const raw = atob(b64);
    key = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) key[i] = raw.charCodeAt(i);
  }
  const sub = await self.registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  await fetch(`${cfg.api}/push/subscribe`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ subscription: sub.toJSON(), label: `${cfg.label || 'Pounce'} · rotated` }),
  });
  return sub;
}

self.addEventListener('pushsubscriptionchange', (event) => {
  event.waitUntil(resubscribe(event.oldSubscription).catch((e) => {
    console.warn('cheetah sw: resubscribe failed', e);
  }));
});
