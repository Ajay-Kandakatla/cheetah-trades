/* MarketClockStrip — live clock + countdown to the 4 PM ET close,
   displayed in Central Time because that's where the user lives.

   Anchors all SEPA evaluations: the daily scan re-runs after the
   official close (16:00 ET / 15:00 CT), so until then any rating
   on the cards is based on yesterday's close. This strip makes that
   timing explicit so the user doesn't trust a stale BUY into a
   collapsing intraday tape (the MU lesson).

   Display rules:
     - Pre-market (CT 03:00 – 08:30):    "Pre-market · Opens in 2h 14m"
     - Regular session (08:30 – 15:00):  "Market open · Close in 4h 59m"
     - After hours    (15:00 – 19:00):   "After hours · Closed at 15:00"
     - Closed         (19:00 – 03:00):   "Market closed · Opens in 9h 29m"

   Weekends / holidays: "Opens <next session's weekday> 8:30 AM CT".

   Half days (2026-12-24): every decision is made in ET minutes on the ET
   date and only PRINTED in CT. On a half day (marketCalendar.generated.ts)
   the regular session ends 13:00 ET (12:00 PM CT) and after hours 17:00 ET.
   The next session is the exchange date after today (nextMarketDayKey),
   never a UTC-stepped instant — "Opens tomorrow" printed every weekday
   evening was wrong every Friday and before every holiday.

   Update cadence: every 30 seconds. No need for second precision — the
   user's decision window is in minutes, and ticking that fast burns
   battery on phones for no real signal.
*/
import { useEffect, useState } from 'react';
// Holiday calendar + dateKeyET moved to lib/marketSession.ts (2026-05-26)
// so the new useLivePrices session detector shares the same source of truth.
import {
  US_MARKET_HOLIDAYS, dateKeyET, isHalfDay, sessionCloseMinET, extCloseMinET,
  nextMarketDayKey, sessionOpenInstant,
} from '../lib/marketSession';

export type SessionState = {
  label:     string;     // "Market open", "Pre-market", etc.
  detail:    string;     // "Close in 4h 59m", "Opens in 2h 14m", ...
  mood:      'live' | 'pre' | 'after' | 'closed';
  nextScan:  string;     // "Next SEPA rescan: tonight 15:30 CT"
};

/** Return the human-readable holiday name if today is a US market holiday,
 *  else null. */
function todaysHoliday(d: Date): string | null {
  return US_MARKET_HOLIDAYS[dateKeyET(d)] || null;
}

/** Get the current time parts in a target IANA timezone, regardless
 *  of the user's actual locale. Returns minutes since midnight + a
 *  weekday number (0 = Sunday). */
function timeInTZ(d: Date, tz: string): { minutes: number; weekday: number } {
  const fmt = new Intl.DateTimeFormat('en-US', {
    timeZone: tz,
    weekday:  'short',
    hour:     '2-digit', minute: '2-digit', hour12: false,
  });
  const parts = fmt.formatToParts(d);
  const get = (t: string) => parts.find(p => p.type === t)?.value || '';
  const hh = parseInt(get('hour') === '24' ? '00' : get('hour'), 10);
  const mm = parseInt(get('minute'), 10);
  const weekday = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].indexOf(get('weekday'));
  return { minutes: hh * 60 + mm, weekday };
}

/** Format CT clock time as "10:01 AM CT". */
function fmtCT(d: Date): string {
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Chicago',
    hour:     'numeric',
    minute:   '2-digit',
    hour12:   true,
  }).format(d) + ' CT';
}

function fmtET(d: Date): string {
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York',
    hour:     'numeric',
    minute:   '2-digit',
    hour12:   true,
  }).format(d) + ' ET';
}

function dur(mins: number): string {
  if (mins < 0) return '0m';
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h === 0) return `${m}m`;
  return `${h}h ${m}m`;
}

/** "3:00 PM" from minutes after midnight (plain space, as the strip always typed it). */
function clock12(min: number): string {
  const h24 = Math.floor(min / 60);
  const m = min % 60;
  const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
  return `${h12}:${String(m).padStart(2, '0')} ${h24 < 12 ? 'AM' : 'PM'}`;
}

/** An ET market minute PRINTED in CT. Market hours never fall in the
 *  02:00–03:00 DST changeover, where the two zones are not one hour apart. */
const ctOfEtMin = (etMin: number) => `${clock12(etMin - 60)} CT`;
const etOfEtMin = (etMin: number) => `${clock12(etMin)} ET`;

const WEEKDAY_SHORT = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function weekdayOfKey(dayKey: string): string {
  const [y, m, d] = dayKey.split('-').map(x => parseInt(x, 10));
  return WEEKDAY_SHORT[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
}

/** The calendar date after `dayKey` (no market calendar). */
function calendarNextKey(dayKey: string): string {
  const [y, m, d] = dayKey.split('-').map(x => parseInt(x, 10));
  const t = new Date(Date.UTC(y, m - 1, d + 1, 12));
  return `${t.getUTCFullYear()}-${String(t.getUTCMonth() + 1).padStart(2, '0')}-${String(t.getUTCDate()).padStart(2, '0')}`;
}

type NextOpen = { key: string; weekday: string; mins: number; tomorrow: boolean };

/** The next session after today's ET date and the whole minutes to its 09:30 ET open. */
function nextOpen(d: Date, todayKey: string): NextOpen | null {
  const key = nextMarketDayKey(todayKey);
  if (!key) return null;
  const at = sessionOpenInstant(key);
  if (!at) return null;
  const nowMin = Math.floor(d.getTime() / 60000);
  const mins = Math.max(0, Math.round(at.getTime() / 60000) - nowMin);
  return { key, weekday: weekdayOfKey(key), mins, tomorrow: key === calendarNextKey(todayKey) };
}

const SCAN_TODAY = 'Next SEPA scan: today 15:30 CT (after close)';
const SCAN_SOON  = 'SEPA scan running soon — fresh ratings shortly';
const SCAN_RAN   = 'SEPA scan ran at 15:30 CT — ratings reflect today\'s close';
const SCAN_AT_ET = 16 * 60 + 30;   // the 16:30 ET (15:30 CT) post-close scan
const SCAN_SOON_FROM_ET = 16 * 60; // "running soon" from the full-day close

/** The scan line follows the 16:30 ET scan, not the session close: on a half
 *  day 13:00–16:00 still reads "today 15:30 CT". */
function scanText(etMin: number): string {
  if (etMin < SCAN_SOON_FROM_ET) return SCAN_TODAY;
  if (etMin < SCAN_AT_ET) return SCAN_SOON;
  return SCAN_RAN;
}

export function computeSession(d: Date): SessionState {
  const { minutes, weekday } = timeInTZ(d, 'America/New_York');
  const todayKey = dateKeyET(d);
  // ET-anchored windows, printed in CT. Regular session 09:30 ET – the day's close.
  const PRE   = 4 * 60;                       // pre-market kickoff (3:00 AM CT)
  const OPEN  = 9 * 60 + 30;                  // 8:30 AM CT
  const CLOSE = sessionCloseMinET(todayKey);  // 16:00 ET, 13:00 on a half day
  const AFTER = extCloseMinET(todayKey);      // 20:00 ET, 17:00 on a half day
  const half  = isHalfDay(todayKey);

  // Holiday check FIRST — overrides weekday logic. Memorial Day / July 4 /
  // Thanksgiving / Christmas / etc. all show "Market closed (holiday name)"
  // with the next trading-day open time.
  const holiday = todaysHoliday(d);
  if (holiday) {
    const n = nextOpen(d, todayKey);
    return {
      label:  `Market closed · ${holiday}`,
      detail: n
        ? `US market holiday. Opens in ${dur(n.mins)} (next trading day ${n.weekday} 8:30 AM CT)`
        : 'US market holiday. Next open unknown',
      mood:   'closed',
      nextScan: 'No SEPA scan today — next runs after the next session close',
    };
  }

  // Weekend
  if (weekday === 0 || weekday === 6) {
    const n = nextOpen(d, todayKey);
    return {
      label:  'Weekend · Market closed',
      detail: n ? `Opens ${n.weekday} 8:30 AM CT (in ~${Math.floor(n.mins / 60)}h)` : 'Next open unknown',
      mood:   'closed',
      nextScan: n ? `Next SEPA scan: ${n.weekday} 15:30 CT (after close)`
                  : 'Next SEPA scan: after the next session close',
    };
  }

  if (minutes < PRE) {
    return {
      label:  'Market closed',
      detail: `Pre-market opens in ${dur(PRE - minutes)} (3:00 AM CT)`,
      mood:   'closed',
      nextScan: scanText(minutes),
    };
  }
  if (minutes < OPEN) {
    return {
      label:  'Pre-market',
      detail: `Opens in ${dur(OPEN - minutes)} (8:30 AM CT / 9:30 AM ET)`,
      mood:   'pre',
      nextScan: scanText(minutes),
    };
  }
  if (minutes < CLOSE) {
    return {
      label:  'Market open',
      detail: `Close in ${dur(CLOSE - minutes)} (${ctOfEtMin(CLOSE)} / ${etOfEtMin(CLOSE)}${half ? ', early close' : ''})`,
      mood:   'live',
      nextScan: scanText(minutes),
    };
  }
  if (minutes < AFTER) {
    return {
      label:  'After hours',
      detail: `Closed at ${ctOfEtMin(CLOSE)}${half ? ' (early close)' : ''} · After-hours ends ${dur(AFTER - minutes)}`,
      mood:   'after',
      nextScan: scanText(minutes),
    };
  }
  // After the extended close through midnight: the next session by exchange date.
  const n = nextOpen(d, todayKey);
  return {
    label:  'Market closed',
    detail: !n ? 'Next open unknown'
      : n.tomorrow ? `Opens tomorrow 8:30 AM CT (in ${dur(n.mins)})`
      : `Opens ${n.weekday} 8:30 AM CT (in ${dur(n.mins)})`,
    mood:   'closed',
    nextScan: scanText(minutes),
  };
}

const moodColor = (m: SessionState['mood']) =>
    m === 'live'   ? 'var(--positive, #10b981)'
  : m === 'pre'    ? 'var(--warn, #d97706)'
  : m === 'after'  ? 'var(--warn, #d97706)'
  :                  'var(--cm-slate, #888)';

export function MarketClockStrip({ compact = false }: { compact?: boolean }) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const tick = () => setNow(new Date());
    // Align next tick to the start of the next minute, then run every 30s.
    // Note: in browsers `setTimeout` returns a *number* (the timer id), so
    // we can't stash the interval handle on it as a property — that throws
    // "Cannot create property '_interval' on number" once the runtime hands
    // out a non-zero id. Track both ids in closure scope instead.
    const msToMinute = 60_000 - (Date.now() % 60_000);
    let intervalId: ReturnType<typeof setInterval> | null = null;
    const timeoutId = setTimeout(() => {
      tick();
      intervalId = setInterval(tick, 30_000);
    }, msToMinute);
    return () => {
      clearTimeout(timeoutId);
      if (intervalId != null) clearInterval(intervalId);
    };
  }, []);

  const s = computeSession(now);
  const color = moodColor(s.mood);

  if (compact) {
    return (
      <div className="mono" style={{ fontSize: '0.72rem', color: 'var(--cm-slate)' }}>
        <span style={{ color }}>● {s.label}</span> · {fmtCT(now)} · {s.detail}
      </div>
    );
  }

  return (
    <section
      className="mono"
      style={{
        display: 'flex', flexWrap: 'wrap', alignItems: 'baseline',
        gap: '0.6rem 1rem',
        padding: '0.55rem 0.9rem',
        margin: '0.4rem 0 0.6rem',
        border: '1px solid var(--rule, #ddd)',
        borderLeft: `4px solid ${color}`,
        borderRadius: 4,
        background: 'var(--bg-raised)',
        fontSize: '0.82rem',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem' }}>
        <strong style={{ color, fontSize: '0.95rem' }}>● {s.label}</strong>
        <span style={{ color: 'var(--ink)', fontWeight: 600 }}>{fmtCT(now)}</span>
        <span style={{ color: 'var(--cm-slate)', fontSize: '0.7rem' }}>· {fmtET(now)}</span>
      </div>
      <div style={{ flex: 1, color: 'var(--ink)' }}>{s.detail}</div>
      <div style={{ color: 'var(--cm-slate)', fontSize: '0.72rem' }}>{s.nextScan}</div>
    </section>
  );
}
