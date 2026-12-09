/* 🪫 Oversold — 🩳 Short interest column + the served "Oversold + SI ≥ the cut" view (2026-12-09, spec ossi rev 2
 * §3.3 / WP fe). Ajay: "Now sort by most over sold with high short interest." · "yes". Fetch stubbed, payloads built
 * inline (the served shape of §3.1). F1 default unchanged · F2 the cell · F3 the toggle · F4 the FE trusts the served
 * order · F5 with Liquid only · F6 the header sort · F7 older API / unread · F8 the ETF refetch · F9 source pins ·
 * the pure helpers. NEGATIVES throughout. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import OversoldTab, {
  osSiCell, osSiPct, osSiView, osSiViewRows, osSortRows, osLineStrings, osNextSort,
  type OsPayload, type OsRow, type OsSi, type OsSiView,
} from './OversoldTab';

const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];
const BANNED_RE = new RegExp(BANNED.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'i');

const WARN = '⚠';
const SI = '\u{1FA73}';
const LABEL = `${SI} Oversold + SI ≥ 20% float`;

const si = (extra: Partial<OsSi> = {}): OsSi => ({
  state: 'ok', pct: 24.1, headline_basis: 'float', high: true, unconfirmed: false, contested: false, checked: true,
  mark: null, tier: 'EXTREME', float_check: 'confirmed', settlement_date: '2026-11-13',
  chip: `${SI} SI EXTREME 24.1% float · 3.2d · 11/13`, note: null, title: 'Short interest hover (test)', ...extra,
});

const row = (symbol: string, extra: Partial<OsRow> = {}): OsRow => ({
  symbol, name: `${symbol} Inc`, cohorts: ['scan'], pinned: false, is_etf: false, state: 'ok', note: null,
  close: 12.5, as_of: '2026-12-08', n_bars: 501, rsi14: 25.5, rsi2: 40.1, sma200: 14, above_200: false,
  pct_vs_200: -9.5, chg_pct: -2.3, tags: ['wilder'], liquid: true, avg_dollar_vol: 24_000_000,
  stage: 4, rs_rank: 12, sector: 'Tech', in_scan: 'row', scan_note: null, si: null, ...extra,
});

const SI_LINES = [
  `${SI} Short interest is FINRA's count (test SI line 1).`,
  'Published studies find (test SI line 2).',
  `“${LABEL}” keeps the names tagged oversold (test SI line 3).`,
  'A % of float is only as good as the float on file (test SI line 4).',
  "\u{1F534} Outside Gajjala's playbook (test SI line 5).",
];

const COUNT_LINE = '4 of 9 listed names at or above 20% of float short · ⚠ 1 float unconfirmed · ⚠ 1 float sources '
  + 'disagree · 1 share count not checked · left out: 2 under 20% · 1 not tagged oversold · 1 stale · 1 no usable float '
  + '· FINRA settlement 2026-11-13';

const VIEW: OsSiView = {
  key: 'oversold_high_si', label: LABEL, column: 'Short interest', state: 'ready', cut_pct: 20,
  order: ['EEE', 'XNCR', 'HIMS', 'CCC'],
  counts: { listed: 9, kept: 4, kept_unconfirmed: 1, kept_contested: 1, kept_unchecked: 1, under: 2, not_oversold: 1,
    no_record: 0, stale: 1, no_float: 1, no_pct: 0 },
  settlements: ['2026-11-13'], next_settlement_date: '2026-11-28', next_due_on: '2026-12-11', past_due: false,
  due_line: ' The next settlement is due (test).', count_line: COUNT_LINE, fault: null,
};

const READY: OsPayload = {
  status: 'ready', tab: 'oversold', label: '\u{1FAAB} Oversold', session: '2026-12-09', expected_as_of: '2026-12-08',
  built_at: '2026-12-09T09:12:00-05:00', stale_scan: false, scan_as_of: '2026-12-08T16:32:00-05:00',
  scan_session: '2026-12-08', scan_ahead: false,
  rules: [
    { key: 'wilder', chip: 'RSI-14 < 30', period: 14, below: 30, source: 'Wilder source (test)', url: 'https://example.org/rsi' },
    { key: 'connors', chip: 'RSI-2 < 10 · above 200-day', period: 2, below: 10, trend_sma: 200, exit_sma: 5,
      source: 'Connors source (test)', url: 'https://example.org/rsi2' },
  ],
  cohorts: [{ key: 'scan', names: 3828, read: 3780, not_read: 48, listed: 9, as_of: null, state: 'ready', reason: null }],
  counts: { universe: 3836, read: 3791, no_bars: 0, stale: 0, suspect: 0, listed: 9, thin: 2, hidden_etfs: 24 },
  headline: "\u{1F534} Outside Gajjala's playbook — display only. Nothing here has measured an edge.",
  lines: {
    playbook: 'Playbook line (test).', order: 'Order line (test).', data: ['Data line (test).'],
    short_interest: SI_LINES,
  },
  rows: [
    row('HIMS', { cohorts: ['long_term', 'scan'], rsi14: 28.4, si: si() }),
    row('XNCR', { rsi14: 22.1, liquid: false, si: si({ pct: 22, contested: true, mark: WARN,
      chip: `${SI} SI EXTREME 22% float · ⚠️ float sources disagree` }) }),
    row('SOXL', { pinned: true, is_etf: true, rsi14: 37.22, tags: [], si: si({ pct: 31, chip: `${SI} SI EXTREME 31% float` }) }),
    row('AAA', { rsi14: 12.0, si: null }),
    row('BBB', { rsi14: 18.0, si: si({ pct: 12.4, high: false, tier: 'High', float_check: null,
      chip: `${SI} SI High 12.4% float · 1.1d` }) }),
    row('CCC', { rsi14: 30.5, si: si({ pct: 21.5, checked: false, note: 'share count not checked',
      chip: `${SI} SI EXTREME 21.5% float` }) }),
    row('DDD', { rsi14: 16.0, si: si({ state: 'no_float', pct: null, headline_basis: 'shares_out', high: false, tier: null,
      float_check: null, note: 'no usable float', chip: `${SI} SI 19.4% shs out` }) }),
    row('EEE', { rsi14: 9.5, liquid: false, si: si({ pct: 21, unconfirmed: true, mark: WARN, float_check: 'unconfirmed',
      tier: 'High', chip: `${SI} SI High 21% float · float unconfirmed` }) }),
    row('FFF', { rsi14: 14.0, si: si({ state: 'stale', pct: null, high: false, tier: null,
      chip: `${SI} SI 26% float · 11/13 · stale` }) }),
  ],
  unread: [],
  display_only: true,
  si_view: VIEW,
};
const DEFAULT_ORDER = ['HIMS', 'XNCR', 'SOXL', 'AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF'];
const PRE_LABELS = ['Symbol', 'List', 'RSI-14', 'RSI-2', 'vs 200-day %', 'Rule', 'Last', 'Day %', '$ vol 50d', 'Stage', 'As of'];

type Answer = { ok: boolean; status?: number; body?: unknown };
function stub(answer: (url: string) => Answer) {
  const f = vi.fn(async (u: RequestInfo | URL, _init?: RequestInit) => {
    const a = answer(String(u));
    return { ok: a.ok, status: a.status ?? (a.ok ? 200 : 500), json: async () => JSON.parse(JSON.stringify(a.body ?? {})) } as unknown as Response;
  });
  vi.stubGlobal('fetch', f);
  return f;
}
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=oversold']}><OversoldTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.os-board:not([data-state="loading"])')).not.toBeNull());
  return r;
}
const order = (c: HTMLElement) => Array.from(c.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const outsideFold = (c: HTMLElement): string => {
  const copy = c.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('details').forEach((d) => d.remove());
  return copy.textContent || '';
};
const cellText = (c: OsSi | null): string => (c ? `${c.mark ?? ''}${c.chip}${c.note ? ` · ${c.note}` : ''}` : '');
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🩳 F1 — the default view is unchanged', () => {
  it('rows carry si and si_view is served, nothing tapped → the served row order, no count line, no sorted header', async () => {
    const f = stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(f).toHaveBeenCalledTimes(1);
    expect(order(r.container)).toEqual(DEFAULT_ORDER);
    expect(r.queryByTestId('os-si-line')).toBeNull();
    expect(r.queryByTestId('os-si-fault')).toBeNull();
    expect(r.container.querySelectorAll('[aria-sort="ascending"], [aria-sort="descending"]')).toHaveLength(0);
    expect(r.container.querySelectorAll('th[aria-sort="none"]')).toHaveLength(12);
    expect(r.getByTestId('os-chip-si-all').getAttribute('aria-pressed')).toBe('true');
    expect(r.getByTestId('os-chip-si-high').getAttribute('aria-pressed')).toBe('false');
  });

  it('the first 11 header labels are the pre-change ones in order; the 12th is the SERVED column label', async () => {
    const p = clone(READY);
    p.si_view = { ...p.si_view!, column: 'Short interest (served)' };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    const labels = Array.from(r.container.querySelectorAll('thead th')).map((th) => th.textContent);
    expect(labels).toHaveLength(12);
    expect(labels.slice(0, 11)).toEqual(PRE_LABELS);
    expect(labels[11]).toBe('Short interest (served)');
    expect(r.getByTestId('os-th-si').textContent).toBe('Short interest (served)');
  });

  it('NEGATIVE: the SI chip group sits in the chips row with exactly two chips, labelled All and the served label', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const g = r.container.querySelector('[role="group"][aria-label="Short interest"]')!;
    expect(r.getByTestId('os-chips').contains(g)).toBe(true);
    expect(Array.from(g.querySelectorAll('button')).map((b) => b.textContent)).toEqual(['All', LABEL]);
  });
});

describe('🩳 F2 — the cell', () => {
  it('text == served mark + chip (+ " · " + note); the served title, state and tier as attributes', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    for (const x of READY.rows) {
      const td = r.getByTestId(`os-si-${x.symbol}`);
      expect(td.textContent).toBe(cellText(x.si ?? null));
      if (x.si) {
        expect(td.getAttribute('title')).toBe(x.si.title);
        expect(td.getAttribute('data-si-state')).toBe(x.si.state);
        expect(td.className).toContain(`os-si-${x.si.state}`);
      }
    }
    expect(r.getByTestId('os-si-BBB').getAttribute('data-si-tier')).toBe('High');
    expect(r.getByTestId('os-si-DDD').getAttribute('data-si-tier')).toBeNull();
  });

  it('the unconfirmed row and the contested row show the served mark; the not-checked kept row shows the served note', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    expect(r.getByTestId('os-si-mark-EEE').textContent).toBe(WARN);
    expect(r.getByTestId('os-si-mark-XNCR').textContent).toBe(WARN);
    expect(r.getByTestId('os-si-note-CCC').textContent).toBe('share count not checked');
    expect(r.getByTestId('os-si-note-DDD').textContent).toBe('no usable float');
    expect(r.queryByTestId('os-si-mark-HIMS')).toBeNull();   // NEGATIVE: a clean row has no mark
    expect(r.queryByTestId('os-si-note-HIMS')).toBeNull();
    expect(r.queryByTestId('os-si-mark-CCC')).toBeNull();
  });

  it('NEGATIVE: si null → an EMPTY cell (no 0, no %, no dash, no attributes)', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const td = r.getByTestId('os-si-AAA');
    expect(td.textContent).toBe('');
    expect(td.getAttribute('data-si-state')).toBeNull();
    expect(td.getAttribute('title')).toBeNull();
  });

  it('NEGATIVE: junk si (number, string, array, chip not a string, empty chip) → empty, no crash, no undefined / NaN', async () => {
    const p = clone(READY) as any;
    const junk: unknown[] = [5, 'chip', [], { chip: 5 }, { chip: '' }, { chip: null, pct: 30 }, true];
    p.rows = junk.map((j, i) => ({ ...row(`J${i}`), si: j }));
    p.rows.push({ ...row('JX'), si: { chip: 'Served chip', note: 7, mark: {}, title: [], tier: NaN, state: 3, pct: NaN } });
    p.si_view = { ...VIEW, order: ['JX'] };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    junk.forEach((_, i) => expect(r.getByTestId(`os-si-J${i}`).textContent).toBe(''));
    expect(r.getByTestId('os-si-JX').textContent).toBe('Served chip');
    expect(r.getByTestId('os-si-JX').getAttribute('data-si-state')).toBeNull();
    const text = r.container.textContent || '';
    expect(text).not.toMatch(/NaN|undefined|Infinity|\[object/);
  });
});

describe('🩳 F3 — the toggle', () => {
  it('tap the served label → the served order + the served count line OUTSIDE the fold; All → the default again; ONE GET', async () => {
    const f = stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const high = r.getByTestId('os-chip-si-high');
    expect(high.textContent).toBe(LABEL);
    fireEvent.click(high);
    expect(order(r.container)).toEqual(VIEW.order);
    const line = r.getByTestId('os-si-line');
    expect(line.textContent).toBe(COUNT_LINE);
    expect(r.getByTestId('os-note').contains(line)).toBe(false);
    expect(outsideFold(r.container)).toContain(COUNT_LINE);
    expect(r.getByTestId('os-chip-si-high').getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(r.getByTestId('os-chip-si-all'));
    expect(order(r.container)).toEqual(DEFAULT_ORDER);
    expect(r.queryByTestId('os-si-line')).toBeNull();
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    expect(order(r.container)).toEqual(VIEW.order);
    expect(f).toHaveBeenCalledTimes(1);
  });

  it('NEGATIVE: with the view on, every lines.short_interest string is inside the fold and none outside; no headline paragraph', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    for (const on of [false, true]) {
      if (on) fireEvent.click(r.getByTestId('os-chip-si-high'));
      const inside = r.getByTestId('os-note').textContent || '';
      const outside = outsideFold(r.container);
      for (const s of SI_LINES) {
        expect(inside).toContain(s);
        expect(outside).not.toContain(s);
      }
      expect(r.queryByTestId('os-si-headline')).toBeNull();
    }
    expect(osLineStrings(READY.lines).slice(-SI_LINES.length)).toEqual(SI_LINES);
  });
});

describe('🩳 F4 — the FE trusts the served order and reads nothing else', () => {
  it('NEGATIVE: a symbol in order that is not a row is skipped; a high row not in order stays out; a high:false row in order is drawn', async () => {
    const p = clone(READY);
    p.rows.push(row('ZZZ', { rsi14: 1, si: si({ pct: 99, high: true, chip: `${SI} SI EXTREME 99% float` }) }));
    p.si_view = { ...VIEW, order: ['GHOST', 'BBB', 'EEE', 'GHOST', 'EEE'] };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    expect(order(r.container)).toEqual(['BBB', 'EEE']);
    expect(r.queryByTestId('os-row-ZZZ')).toBeNull();
    expect(r.queryByTestId('os-row-SOXL')).toBeNull();
    expect(r.queryByTestId('os-row-GHOST')).toBeNull();
  });

  it('an empty served order draws the existing empty line', async () => {
    const p = clone(READY);
    p.si_view = { ...VIEW, order: [] };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    expect(order(r.container)).toEqual([]);
    expect(r.queryByTestId('os-empty')).not.toBeNull();
  });
});

describe('🩳 F5 — with "Liquid only"', () => {
  it('the intersection keeps the view order; no match → the existing empty line', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    fireEvent.click(r.getByTestId('os-chip-liq-liquid'));
    expect(order(r.container)).toEqual(['HIMS', 'CCC']);
    fireEvent.click(r.getByTestId('os-chip-rule-connors'));
    expect(order(r.container)).toEqual([]);
    expect(r.queryByTestId('os-empty')).not.toBeNull();
    fireEvent.click(r.getByTestId('os-chip-rule-any'));
    fireEvent.click(r.getByTestId('os-chip-liq-all'));
    expect(order(r.container)).toEqual(VIEW.order);
  });
});

describe('🩳 F6 — the header sort on the Short interest column', () => {
  it('highest first, missing last → lowest first, missing last → back to the served default', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    const th = () => r.getByTestId('os-th-si');
    fireEvent.click(th());
    expect(order(r.container)).toEqual(['SOXL', 'HIMS', 'XNCR', 'CCC', 'EEE', 'BBB', 'AAA', 'DDD', 'FFF']);
    expect(th().textContent).toContain('▼');
    fireEvent.click(th());
    expect(order(r.container)).toEqual(['BBB', 'EEE', 'CCC', 'XNCR', 'HIMS', 'SOXL', 'AAA', 'DDD', 'FFF']);
    expect(th().textContent).toContain('▲');
    fireEvent.click(th());
    expect(order(r.container)).toEqual(DEFAULT_ORDER);
    expect(th().textContent).not.toMatch(/[▲▼]/);
  });

  it('with the view on, the sort applies on top and the third tap returns to the VIEW order', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    fireEvent.click(r.getByTestId('os-th-si'));
    expect(order(r.container)).toEqual(['HIMS', 'XNCR', 'CCC', 'EEE']);
    fireEvent.click(r.getByTestId('os-th-si'));
    expect(order(r.container)).toEqual(['EEE', 'CCC', 'XNCR', 'HIMS']);
    fireEvent.click(r.getByTestId('os-th-si'));
    expect(order(r.container)).toEqual(VIEW.order);
  });
});

describe('🩳 F7 — an older API and an unread build', () => {
  it('NEGATIVE: no si_view (older API) → no SI chip group, no fault, the table draws, cells empty', async () => {
    const p = clone(READY) as any;
    delete p.si_view;
    p.rows = p.rows.map((x: any) => { const y = { ...x }; delete y.si; return y; });
    delete p.lines.short_interest;
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('os-chip-si-all')).toBeNull();
    expect(r.queryByTestId('os-chip-si-high')).toBeNull();
    expect(r.container.querySelector('[aria-label="Short interest"]')).toBeNull();
    expect(r.queryByTestId('os-si-fault')).toBeNull();
    expect(order(r.container)).toEqual(DEFAULT_ORDER);
    for (const s of DEFAULT_ORDER) expect(r.getByTestId(`os-si-${s}`).textContent).toBe('');
    expect(r.getByTestId('os-th-si').textContent).toBe('Short interest');
  });

  it('state unread → the served fault OUTSIDE the fold, no chip group, every cell empty', async () => {
    const p = clone(READY);
    const fault = `${SI} No short-interest record came back for any listed name on this build (test fault).`;
    p.si_view = { ...VIEW, state: 'unread', order: [], count_line: '', due_line: '', fault };
    p.rows = p.rows.map((x) => ({ ...x, si: null }));
    delete (p.lines as any).short_interest;
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    const n = r.getByTestId('os-si-fault');
    expect(n.textContent).toBe(fault);
    expect(r.getByTestId('os-note').contains(n)).toBe(false);
    expect(r.queryByTestId('os-chip-si-high')).toBeNull();
    expect(r.queryByTestId('os-si-line')).toBeNull();
    expect(order(r.container)).toEqual(DEFAULT_ORDER);
    for (const s of DEFAULT_ORDER) expect(r.getByTestId(`os-si-${s}`).textContent).toBe('');
  });

  it('NEGATIVE: a ready payload shows no fault even if a fault string were present', async () => {
    const p = clone(READY);
    p.si_view = { ...VIEW, fault: 'should not show (test)' };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('os-si-fault')).toBeNull();
    expect(r.container.textContent).not.toContain('should not show');
  });

  it('NEGATIVE: an unknown state is not ready — no chip group', async () => {
    const p = clone(READY);
    p.si_view = { ...VIEW, state: 'building' };
    stub(() => ({ ok: true, body: p }));
    const r = await mount();
    expect(r.queryByTestId('os-chip-si-high')).toBeNull();
    expect(order(r.container)).toEqual(DEFAULT_ORDER);
  });
});

describe('🩳 F8 — the ETF refetch', () => {
  it('keeps the view on and applies the new payload order; a refetch that comes back unread falls back to the default + fault', async () => {
    const withEtfs = clone(READY);
    withEtfs.counts = { ...withEtfs.counts, hidden_etfs: 0 };
    withEtfs.rows.push(row('XLE', { is_etf: true, rsi14: 8, si: si({ pct: 27, chip: `${SI} SI EXTREME 27% float` }) }));
    withEtfs.si_view = { ...VIEW, order: ['XLE', 'EEE', 'XNCR', 'HIMS', 'CCC'] };
    const unread = clone(READY);
    unread.si_view = { ...VIEW, state: 'unread', order: [], count_line: '', fault: 'Unread fault (test).' };
    unread.rows = unread.rows.map((x) => ({ ...x, si: null }));
    let zeros = 0;
    const f = stub((u) => {
      if (u.includes('etfs=1')) return { ok: true, body: withEtfs };
      zeros += 1;
      return { ok: true, body: zeros === 1 ? READY : unread };
    });
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    expect(order(r.container)).toEqual(VIEW.order);
    fireEvent.click(r.getByTestId('os-etf-toggle'));
    await waitFor(() => expect(r.queryByTestId('os-row-XLE')).not.toBeNull());
    expect(order(r.container)).toEqual(['XLE', 'EEE', 'XNCR', 'HIMS', 'CCC']);
    expect(r.getByTestId('os-chip-si-high').getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(r.getByTestId('os-etf-toggle'));
    await waitFor(() => expect(r.queryByTestId('os-row-XLE')).toBeNull());
    await waitFor(() => expect(r.queryByTestId('os-si-fault')).not.toBeNull());
    expect(order(r.container)).toEqual(DEFAULT_ORDER);
    expect(r.queryByTestId('os-chip-si-high')).toBeNull();
    expect(r.queryByTestId('os-si-line')).toBeNull();
    expect(f).toHaveBeenCalledTimes(3);
  });
});

describe('🩳 F9 — the component source', () => {
  it('both pinned header phrases; no bare 20 / 30 / 10 / 200; no raw SI field or chip identifier anywhere; no banned word', async () => {
    const src = await readSource('src/components/OversoldTab.tsx');
    expect(src).toContain('No house chips on this tab');
    expect(src).toContain('the RSI sort orders this table');
    expect(src).not.toMatch(/\b(20|30|10|200)\b/);
    expect([...src.matchAll(/(?<![\w.$#-])(20|30|10|200)(?:\.0+)?(?![\w.%])/g)]).toHaveLength(0);
    for (const w of ['pct_of_float', 'days_to_cover', 'useShortInterest', 'ShortInterestChip', 'lib/shortInterest']) {
      expect(src).not.toContain(w);
    }
    expect(src).not.toMatch(/toFixed\([^)]*\)[^\n]*\bsi\b|\bsi\.pct[^\n]*toFixed/);
    expect(src).not.toMatch(BANNED_RE);
    expect(src).not.toMatch(/\bbuy\b/i);
    expect(src).not.toMatch(/>\s*(Enter|Buy)\b/i);
  });

  it('NEGATIVE: no enter / buy control and no banned word in the DOM with the view on', async () => {
    stub(() => ({ ok: true, body: READY }));
    const r = await mount();
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    expect(r.container.textContent || '').not.toMatch(BANNED_RE);
    for (const t of Array.from(r.container.querySelectorAll('button, a')).map((e) => e.textContent || '')) {
      expect(t).not.toMatch(/enter|buy/i);
    }
  });
});

describe('🩳 pure helpers', () => {
  it('osSiCell: the served strings verbatim; NEGATIVE: junk → null, non-string fields → null, input untouched', () => {
    const s = si({ mark: WARN, note: 'n' });
    const before = JSON.stringify(s);
    expect(osSiCell(s)).toEqual({ text: s.chip, note: 'n', mark: WARN, title: s.title, state: 'ok', tier: 'EXTREME' });
    expect(JSON.stringify(s)).toBe(before);
    for (const j of [null, undefined, 0, 5, 'x', [], [s], true, { chip: 3 }, { chip: '' }, { pct: 30 }]) {
      expect(osSiCell(j)).toBeNull();
    }
    expect(osSiCell({ chip: 'c', note: 1, mark: [], title: {}, tier: NaN, state: false }))
      .toEqual({ text: 'c', note: null, mark: null, title: null, state: null, tier: null });
  });

  it('osSiPct: the finite served pct; NEGATIVE: null / NaN / Infinity / string / missing si → null', () => {
    expect(osSiPct(row('A', { si: si({ pct: 24.1 }) }))).toBe(24.1);
    expect(osSiPct(row('A', { si: si({ pct: 0 }) }))).toBe(0);
    for (const p of [null, NaN, Infinity, '24', true, undefined]) {
      expect(osSiPct(row('A', { si: si({ pct: p as any }) }))).toBeNull();
    }
    expect(osSiPct(row('A', { si: null }))).toBeNull();
    expect(osSiPct({ ...row('A'), si: 7 as any })).toBeNull();
    expect(osSiPct(null as any)).toBeNull();
  });

  it('osSiView: label + array order required; order keeps strings only; NEGATIVE: junk → null; input untouched', () => {
    const v = { ...VIEW, order: ['A', 3, null, 'B', {}] };
    const before = JSON.stringify(v);
    const out = osSiView(v)!;
    expect(out.order).toEqual(['A', 'B']);
    expect(out.label).toBe(LABEL);
    expect(out.state).toBe('ready');
    expect(JSON.stringify(v)).toBe(before);
    for (const j of [null, undefined, 5, 'x', [], { label: LABEL }, { label: '', order: [] }, { label: 3, order: [] },
      { label: LABEL, order: 'A' }]) {
      expect(osSiView(j)).toBeNull();
    }
    expect(osSiView({ label: LABEL, order: [], column: 7, fault: 3, count_line: 9 }))
      .toMatchObject({ column: undefined, fault: null, count_line: undefined, state: 'unread' });
  });

  it('osSiViewRows: served order, each once, unknown symbols skipped, NO number or flag read; NEGATIVE: junk → []', () => {
    const rs = [row('A', { si: si({ high: false, pct: 1 }) }), row('B', { si: null }), row('C', { si: si({ pct: 99 }) })];
    const before = JSON.stringify(rs);
    const v = osSiView({ label: LABEL, order: ['B', 'X', 'A', 'B'] })!;
    expect(osSiViewRows(rs, v).map((r) => r.symbol)).toEqual(['B', 'A']);
    expect(JSON.stringify(rs)).toBe(before);
    expect(osSiViewRows(rs, null)).toEqual([]);
    expect(osSiViewRows(null as any, v)).toEqual([]);
    expect(osSiViewRows(rs, { ...v, order: [] })).toEqual([]);
  });

  it('osSortRows on si_pct: starts descending; NOT a bar-derived key — an unread row still sorts by its served pct', () => {
    expect(osNextSort(null, 'si_pct')).toEqual({ key: 'si_pct', dir: 'desc' });
    const rs = [row('A', { si: si({ pct: 5 }) }), row('B', { state: 'stale', si: si({ pct: 40 }) }), row('C', { si: null }),
      row('D', { si: si({ pct: 5 }) })];
    expect(osSortRows(rs, { key: 'si_pct', dir: 'desc' }).map((r) => r.symbol)).toEqual(['B', 'A', 'D', 'C']);
    expect(osSortRows(rs, { key: 'si_pct', dir: 'asc' }).map((r) => r.symbol)).toEqual(['A', 'D', 'B', 'C']);
  });
});
