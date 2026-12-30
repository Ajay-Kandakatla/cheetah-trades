/* 🔔 alertChart — an alert's kind and page → its chart (2026-12-30, spec alert_links §4 WP-A). */
import { describe, expect, it } from 'vitest';
import {
  ALERT_CHART_PATH, ALERT_FRAME, ALERT_NO_FRAME_NOTE, ALERT_TAP_OPENS,
  alertChartHref, alertFrameOf, alertPage, alertStays, alertTapHref, parseAlertChart,
} from './alertChart';
import { ALERT_KINDS } from './alertKinds';
import { expandTfOf } from './expandView';

const enc = encodeURIComponent;
/** The href, read back the way the page reads it. */
const read = (href: string) => {
  const u = new URL(href, 'https://x.test');
  return parseAlertChart(decodeURIComponent(u.pathname.split('/')[2]), u.searchParams);
};

describe('every stock push that reached him (spec §1.1) → its chart', () => {
  const WATCH = '/chart-maps?tab=gajjala_watch&focus=SNTI';
  const sub = (s: string) => `/chart-maps?tab=gajjala&sub=${s}&focus=SNTI`;
  it.each([
    ['gajjala_potential', sub('reversal_squeeze'), '5m', null],
    ['gajjala_potential', sub('horizontal_fade'), '15m', null],
    ['gajjala_vol_dried', sub('intraday_vcp'), '5m', null],
    ['gajjala_vol_dried', sub('horizontal_fade'), '15m', null],
    ['gajjala_setup', WATCH, '5m', null],
    ['long_term', '/chart-maps?tab=long_term', 'daily', null],
    ['position_alert', '/portfolio', 'daily', null],
  ])('%s %s → %s', (kind, url, tf, note) => {
    const href = alertTapHref({ kind, ticker: 'SNTI', url }, true)!;
    expect(href).toBe(`/chart/SNTI?k=${kind}&to=${enc(url)}`);
    expect(read(href)).toEqual({ symbol: 'SNTI', kind, tf, note, to: url, stays: false });
  });

  it('NEGATIVE: Auto-Pilot, the host watch and the health push keep their own page', () => {
    expect(alertTapHref({ kind: 'autopilot', ticker: 'SNTI', url: '/trading' }, true)).toBe('/trading');
    expect(alertTapHref({ kind: 'ops_alert', ticker: null, url: '/alerts' }, true)).toBe('/alerts');
    expect(alertTapHref({ kind: 'health', url: '/health' }, true)).toBe('/health');
  });
});

describe('alertFrameOf — first match wins', () => {
  it('the asked tf, then the url tf, then the Fade sub, then the kind', () => {
    const url = '/chart-maps?tab=gajjala&sub=horizontal_fade&tf=1m&focus=X';
    expect(alertFrameOf('long_term', url, '5m')).toEqual({ tf: '5m', note: null });
    expect(alertFrameOf('long_term', url)).toEqual({ tf: '1m', note: null });
    expect(alertFrameOf('long_term', url.replace('&tf=1m', ''))).toEqual({ tf: '15m', note: null });
    expect(alertFrameOf('long_term', '/x')).toEqual({ tf: 'daily', note: null });
  });

  it('the 🩳 High SI cross opens on the frame its own url names', () => {
    const url = (tf: string) => `/chart-maps?tab=gajjala&sub=high_si&tf=${tf}&focus=X`;
    expect(alertFrameOf('gajjala_si_cross', url('15m')).tf).toBe('15m');
    expect(alertFrameOf('gajjala_si_cross', url('5m')).tf).toBe('5m');
  });

  it('⏹ a Fade on the retired 1-minute page opens on 5m (GG1.slow); NEGATIVE: its other setups 1m, the 5-minute page\'s Fade 15m', () => {
    const url = (tab: string, s: string) => `/chart-maps?tab=${tab}&sub=${s}&focus=X`;
    expect(alertFrameOf('gajjala_1m_potential', url('gajjala_1m', 'horizontal_fade'))).toEqual({ tf: '5m', note: null });
    expect(alertFrameOf('gajjala_1m_potential', url('gajjala_1m', 'intraday_vcp'))).toEqual({ tf: '1m', note: null });
    expect(alertFrameOf('gajjala_potential', url('gajjala', 'horizontal_fade'))).toEqual({ tf: '15m', note: null });
  });

  it('every key ⤢ knows is taken as asked, its daily keys and its "no such frame" keys too', () => {
    for (const k of ['1m', '5m', '5m_today', '15m', 'daily', '1D', 'D']) expect(alertFrameOf('price_alert', null, k)).toEqual({ tf: k, note: null });
    expect(alertFrameOf('price_alert', null, '60m')).toEqual({ tf: '60m', note: null });
    expect(expandTfOf('60m').note).toMatch(/no 60-minute frame/);      // ⤢ says its own sentence for it
  });

  it('NEGATIVE: a junk tf is ignored, in the address and in the url', () => {
    for (const bad of ['7m', '', ' ', 'constructor', '__proto__', '5M']) {
      expect(alertFrameOf('gajjala_setup', null, bad)).toEqual({ tf: '5m', note: null });
      expect(alertFrameOf('gajjala_1m_setup', `/x?tf=${enc(bad)}`)).toEqual({ tf: '1m', note: null });
    }
  });

  it('NEGATIVE: an unknown kind, no kind, an inherited name, and a kind with no frame → Daily, and it says so', () => {
    const daily = { tf: 'daily', note: ALERT_NO_FRAME_NOTE };
    for (const k of ['brand_new_kind', '', null, undefined, 'constructor', 'toString', '__proto__', 'price_alert', 'promo_alert', 'trade_flash', 'autopilot']) {
      expect(alertFrameOf(k, '/sepa/X')).toEqual(daily);
    }
  });
});

describe('ALERT_FRAME', () => {
  it('every registered stock kind has chosen a frame: a new kind must choose', () => {
    const groups = ['zones', 'tape', 'trading', 'breakout', 'setup'];
    const missing = Object.keys(ALERT_KINDS).filter((k) => groups.includes(ALERT_KINDS[k].group) && !Object.prototype.hasOwnProperty.call(ALERT_FRAME, k));
    expect(missing).toEqual([]);
  });

  it('every frame in it is one ⤢ opens on, with no sentence of its own', () => {
    const tf = { '1m': '1m', '5m': '5m', '15m': '15m', daily: '1D' } as const;
    for (const f of Object.values(ALERT_FRAME)) if (f !== 'none' && f !== 'page') expect(expandTfOf(f)).toEqual({ tf: tf[f], note: null });
  });

  it('🧪 the audited A+ is read on the same 5-minute frame as Gajjala\'s own; NEGATIVE: its potentials chose none', () => {
    expect(alertFrameOf('gajjala_audited_setup')).toEqual({ tf: '5m', note: null });
    expect(alertFrameOf('gajjala_audited_potential')).toEqual({ tf: 'daily', note: ALERT_NO_FRAME_NOTE });
  });

  it('the shipped choice: a tap opens the chart, and only Auto-Pilot keeps its page', () => {
    expect(ALERT_TAP_OPENS).toBe('chart');
    expect(Object.keys(ALERT_FRAME).filter((k) => ALERT_FRAME[k] === 'page')).toEqual(['autopilot']);
  });
});

describe('alertPage — where closing the chart goes', () => {
  it('a path of this app, as it is', () => {
    for (const u of ['/portfolio', '/chart-maps?tab=long_term', '/track#rising-MU', '/sepa/MU?tab=tape']) expect(alertPage(u, 'MU')).toBe(u);
  });

  it('NEGATIVE: another site, a script, the landing page, another alert chart, not a string → the stock, or /alerts', () => {
    const bad = ['//evil.test', '/\\evil.test', '/\t/evil.test', '/\n/evil.test', 'https://evil.test/x', 'javascript:alert(1)', 'chart-maps', '', '/',
      '/chart/X', '/chart/X?k=long_term', '/CHART/X', null, undefined, 7, {}];
    for (const u of bad) {
      expect(alertPage(u, 'MU')).toBe('/sepa/MU');
      expect(alertPage(u, null)).toBe('/alerts');
    }
  });
});

describe('alertStays', () => {
  it('an acknowledging link and Auto-Pilot stay; nothing else does', () => {
    expect(alertStays('position_alert', '/portfolio?ack=MU')).toBe(true);
    expect(alertStays(null, '/portfolio?x=1&ack')).toBe(true);
    expect(alertStays('autopilot', '/trading')).toBe(true);
    expect(alertStays('position_alert', '/portfolio')).toBe(false);
    expect(alertStays('gajjala_setup', '/chart-maps?tab=x&pack=1#ack=1')).toBe(false);
    expect(alertStays(undefined, undefined)).toBe(false);
  });
});

describe('alertChartHref / alertTapHref', () => {
  it('k comes first, so a cut at the first "&" still keeps the ticker and the frame', () => {
    const href = alertChartHref('snti', 'gajjala_setup', '/chart-maps?tab=gajjala_watch&focus=SNTI');
    expect(href.startsWith(`${ALERT_CHART_PATH}/SNTI?k=gajjala_setup&to=`)).toBe(true);
    expect(read(href.split('&')[0])).toEqual({ symbol: 'SNTI', kind: 'gajjala_setup', tf: '5m', note: null, to: '/sepa/SNTI', stays: false });
  });

  it('no kind, no url: the bare chart', () => {
    expect(alertChartHref('BRK.B')).toBe('/chart/BRK.B');
    expect(alertTapHref({ ticker: 'MU' }, true)).toBe('/chart/MU');
    expect(read('/chart/MU')).toEqual({ symbol: 'MU', kind: null, tf: 'daily', note: ALERT_NO_FRAME_NOTE, to: '/sepa/MU', stays: false });
  });

  it('NEGATIVE: not the owner → the row url, untouched', () => {
    expect(alertTapHref({ kind: 'gajjala_setup', ticker: 'MU', url: '/chart-maps?tab=x' }, false)).toBe('/chart-maps?tab=x');
    expect(alertTapHref({ kind: 'gajjala_setup', ticker: 'MU' }, false)).toBeNull();
  });

  it('NEGATIVE: no ticker, an index, a future, a foreign code, a path → the row url', () => {
    for (const ticker of [null, undefined, '', '^GSPC', 'ES=F', '7203.T', '../x', 'A,B']) {
      expect(alertTapHref({ kind: 'gajjala_setup', ticker, url: '/x' }, true)).toBe('/x');
      expect(alertTapHref({ kind: 'gajjala_setup', ticker }, true)).toBeNull();
    }
  });

  it('NEGATIVE: an ack link and another site keep the row url', () => {
    for (const url of ['/portfolio?ack=MU', 'https://evil.test/x', '//evil.test']) {
      expect(alertTapHref({ kind: 'position_alert', ticker: 'MU', url }, true)).toBe(url);
    }
  });
});

describe('parseAlertChart', () => {
  it('a tf in the address wins; an unknown one does not', () => {
    expect(parseAlertChart('mu', new URLSearchParams('k=gajjala_setup&tf=15m')).tf).toBe('15m');
    expect(parseAlertChart('mu', new URLSearchParams('k=gajjala_setup&tf=9m')).tf).toBe('5m');
  });

  it('NEGATIVE: not a plain ticker → no symbol, and a safe way out', () => {
    for (const s of [undefined, '', '^GSPC', 'ES=F', '../x']) {
      expect(parseAlertChart(s, new URLSearchParams('k=long_term&to=//evil.test'))).toMatchObject({ symbol: null, to: '/alerts' });
      expect(parseAlertChart(s, new URLSearchParams('to=/portfolio'))).toMatchObject({ symbol: null, to: '/portfolio' });
    }
  });

  it('NEGATIVE: a refused `to` gives no frame either', () => {
    expect(parseAlertChart('MU', new URLSearchParams(`k=long_term&to=${enc('https://evil.test/?tf=1m')}`)))
      .toEqual({ symbol: 'MU', kind: 'long_term', tf: 'daily', note: null, to: '/sepa/MU', stays: false });
  });
});
