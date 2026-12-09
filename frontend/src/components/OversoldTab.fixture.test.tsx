/* 🪫 Oversold — the SERVED payload through the real component (2026-12-09, oversold spec §4.5 main-session).
 * Ajay 2026-12-09: "can you create me an over sold tab based on RSI …" · "Just display only and also add SOXL in to that
 * list" · "Whole scan universe".
 *
 * Reads the payload the backend pins `view()` against (backend/tests/fixtures/oversold_served_2026_12_09.json, written
 * by backend/tests/test_oversold_tab_2026_12_09.py) and renders <OversoldTab /> off it with fetch stubbed. OversoldTab.test
 * pins the component on inline payloads; THIS file pins that the BACKEND's keys are the keys the component reads: every
 * served row in the served order, every served number, rule chip, note, line, source link, unread name and count reaches
 * the DOM — both sides agree on the shape. No skip: a missing fixture FAILS.
 * NEGATIVES: the pinned row the backend could not read prints its served note and "—" for every derived number (never a
 * stale RSI); no thin mark on a liquid true / null row; no scan stamp when scan_ahead is false; no "ETFs hidden" when the
 * served count is 0; no NaN / undefined / null / Infinity; no banned word; no enter / buy control; a row that drifts off
 * the served shape (the tags key renamed) loses its rule chips — the drift is visible here, not silent.
 *
 * 🩳 (2026-12-09, oversold SI spec WP join) Ajay: "Now sort by most over sold with high short interest." Every row's
 * Short interest cell is the served mark + chip + note; a row with no served `si` prints an EMPTY cell (never a 0); the
 * fixture's `si_view` is ready with every served key; tapping the served label draws exactly `si_view.order` and prints
 * the served count line. Equality pin: the order is RE-DERIVED here from the fixture rows (the backend's bucket +
 * order_key, re-implemented) and must equal `si_view.order`; the re-derived buckets equal the served counts and sum to
 * `listed`. NEGATIVES: a row whose `si` key is renamed goes blank (drift visible); no NaN / undefined / null text. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import OversoldTab, { OVERSOLD_PATH, osLineStrings, osMonthDay, type OsPayload, type OsRow } from './OversoldTab';
import { TAB_META } from '../lib/chartMaps';

const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };

async function loadFixture(): Promise<OsPayload & Record<string, any>> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  const file: string = path.resolve(here, '../../../backend/tests/fixtures/oversold_served_2026_12_09.json');
  if (!fs.existsSync(file)) throw new Error(`oversold served fixture not found: ${file}`);
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

const BANNED = [
  'b' + 'ounce', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to', "won't drop", 'predict',
];
const BANNED_RE = new RegExp(BANNED.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'i');

/* The keys the component reads off the payload and off every row — the FE half of the shape contract. */
const PAYLOAD_KEYS = ['status', 'expected_as_of', 'scan_ahead', 'scan_as_of', 'stale_scan', 'rules', 'cohorts', 'counts',
  'headline', 'lines', 'rows', 'unread'];
const ROW_KEYS = ['symbol', 'name', 'cohorts', 'is_etf', 'state', 'close', 'as_of', 'rsi14', 'rsi2', 'pct_vs_200', 'chg_pct',
  'tags', 'liquid', 'avg_dollar_vol', 'stage', 'scan_note'];
const COUNT_KEYS = ['no_bars', 'stale', 'suspect', 'listed', 'thin', 'hidden_etfs', 'unread_unnamed'];

function stub(body: unknown) {
  const f = vi.fn(async (_u: RequestInfo | URL, _init?: RequestInit) =>
    ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  return f;
}
async function mount(body: unknown) {
  const f = stub(body);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=oversold']}><OversoldTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.os-board:not([data-state="loading"])')).not.toBeNull());
  return { r, f };
}
const order = (c: HTMLElement) => Array.from(c.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid')!.slice(7));
const outsideFold = (c: HTMLElement): string => {
  const copy = c.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('details').forEach((d) => d.remove());
  return copy.textContent || '';
};
const fix2 = (v: number | null) => (typeof v === 'number' ? v.toFixed(2) : '—');
const pct = (v: number | null) => (typeof v === 'number' ? `${v > 0 ? '+' : ''}${v.toFixed(2)}%` : '—');

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('🪫 Oversold × the served fixture — both sides agree on the shape', () => {
  it('the fixture carries every key the component reads (payload, rows, counts) and is a ready oversold payload', async () => {
    const p = await loadFixture();
    for (const k of PAYLOAD_KEYS) expect(p, `payload key ${k}`).toHaveProperty(k);
    for (const k of COUNT_KEYS) expect(p.counts, `counts key ${k}`).toHaveProperty(k);
    expect(p.rows.length).toBeGreaterThan(0);
    for (const row of p.rows) for (const k of ROW_KEYS) expect(row, `${row.symbol} key ${k}`).toHaveProperty(k);
    expect(p.status).toBe('ready');
    expect(p.tab).toBe('oversold');
    expect(p.label).toBe(TAB_META.oversold.label);
    expect(p.display_only).toBe(true);
  });

  it('ONE GET on the oversold path; every served row drawn once, in the served order', async () => {
    const p = await loadFixture();
    const { r, f } = await mount(p);
    expect(f).toHaveBeenCalledTimes(1);
    expect(String(f.mock.calls[0][0])).toContain(`${OVERSOLD_PATH}?etfs=0`);
    expect(order(r.container)).toEqual(p.rows.map((x) => x.symbol));
  });

  it('a read row prints its served RSI-14 / RSI-2 / vs-average / day % and the served rule chip for each served tag', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const chipOf = new Map((p.rules || []).map((x) => [x.key, x.chip]));
    const ok = p.rows.filter((x) => x.state === 'ok');
    expect(ok.length).toBeGreaterThan(0);
    for (const row of ok) {
      const s = row.symbol;
      expect(r.getByTestId(`os-rsi14-${s}`).textContent).toBe(fix2(row.rsi14));
      expect(r.getByTestId(`os-rsi2-${s}`).textContent).toBe(fix2(row.rsi2));
      expect(r.getByTestId(`os-vs200-${s}`).textContent).toBe(pct(row.pct_vs_200));
      expect(r.getByTestId(`os-chg-${s}`).textContent).toBe(pct(row.chg_pct));
      const cell = r.getByTestId(`os-rule-${s}`).textContent || '';
      for (const t of row.tags) expect(cell).toContain(chipOf.get(t)!);
      if (!row.tags.length) expect(cell).toBe('—');
    }
    // every served rule tag is used by at least one fixture row, so both chips are exercised
    for (const k of chipOf.keys()) expect(ok.some((x) => x.tags.includes(k)), `a row tagged ${k}`).toBe(true);
  });

  it('the vs-average header and the rule chips come from the served rules', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const trend = (p.rules || []).map((x) => x.trend_sma).find((v) => typeof v === 'number');
    expect(r.getByTestId('os-th-pct_vs_200').textContent).toBe(`vs ${trend}-day %`);
    for (const rule of p.rules || []) expect(r.getByTestId(`os-chip-rule-${rule.key}`).textContent).toBe(rule.chip);
    for (const c of p.cohorts || []) expect(r.getByTestId(`os-chip-cohort-${c.key}`)).toBeTruthy();
  });

  it('cohort marks and the Long Term list names on hover come from the served row', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const lt = p.rows.find((x) => x.cohorts.includes('long_term'))!;
    expect(lt).toBeTruthy();
    expect(r.getByTestId(`os-list-${lt.symbol}`).textContent).toContain('\u{1F4C5}');
    expect(r.getByTestId(`os-list-${lt.symbol}`).getAttribute('title')).toBe((lt.lt_lists || []).join(', '));
    const ex = p.rows.find((x) => x.cohorts.includes('explosive'))!;
    expect(r.getByTestId(`os-list-${ex.symbol}`).textContent).toContain('\u{1F680}');
  });

  it('thin mark on a liquid false read row only — NEGATIVE: none on liquid true or on an unread row', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    expect(p.rows.some((x) => x.state === 'ok' && x.liquid === false)).toBe(true);
    for (const row of p.rows) {
      const want = row.state === 'ok' && row.liquid === false;
      expect(r.queryByTestId(`os-thin-${row.symbol}`) !== null, `${row.symbol} thin`).toBe(want);
    }
  });

  it('NEGATIVE: the pinned SOXL row the backend could not read prints the served note and "—" for every derived number', async () => {
    const p = await loadFixture();
    const soxl = p.rows.find((x) => x.symbol === 'SOXL') as OsRow;
    expect(soxl.pinned).toBe(true);
    expect(soxl.state).not.toBe('ok');
    expect(soxl.note).toBeTruthy();
    const { r } = await mount(p);
    expect(r.getByTestId('os-rule-SOXL').textContent).toBe(soxl.note);
    for (const id of ['os-rsi14-SOXL', 'os-rsi2-SOXL', 'os-vs200-SOXL', 'os-chg-SOXL', 'os-dvol-SOXL']) {
      expect(r.getByTestId(id).textContent).toBe('—');
    }
    expect(r.getByTestId('os-row-SOXL').getAttribute('data-state')).toBe(soxl.state);
    expect(r.getByTestId('os-row-SOXL').querySelector('[data-testid="leveraged-badge"]')).not.toBeNull();
  });

  it('the fold: served headline visible, closed, every served line + both source links inside and none outside', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const d = r.getByTestId('os-note') as HTMLDetailsElement;
    expect(d.tagName).toBe('DETAILS');
    expect(d.open).toBe(false);
    expect(d.querySelector('summary')!.textContent).toContain(p.headline!);
    const all = osLineStrings(p.lines);
    expect(all.length).toBeGreaterThan(0);
    const outside = outsideFold(r.container);
    for (const s of all) {
      expect(d.textContent).toContain(s);
      expect(outside).not.toContain(s);
    }
    const links = Array.from(d.querySelectorAll('a')).map((a) => a.getAttribute('href'));
    expect(links).toEqual((p.rules || []).map((x) => x.url));
  });

  it('every served unread name sits inside the fold under its state, with its served reason', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const d = r.getByTestId('os-note');
    expect((p.unread || []).length).toBeGreaterThan(0);
    for (const u of p.unread || []) {
      const li = r.getByTestId(`os-unread-${u.state}-${u.symbol}`);
      expect(d.contains(li)).toBe(true);
      expect(r.getByTestId(`os-unread-${u.state}`).contains(li)).toBe(true);
      expect(li.textContent).toContain(u.reason!);
    }
    if (!p.counts!.unread_unnamed) expect(r.queryByTestId('os-unread-more')).toBeNull();
  });

  it('count line from the served counts; NEGATIVE: no scan stamp (scan_ahead false), no "ETFs hidden" at 0', async () => {
    const p = await loadFixture();
    const c = p.counts!;
    const { r } = await mount(p);
    const head = r.getByTestId('os-head').textContent || '';
    expect(head).toContain(`${c.listed} names`);
    expect(head).toContain(`${c.thin} thin`);
    expect(head).toContain(`closes through ${osMonthDay(p.expected_as_of)}`);
    const notRead = (c.no_bars || 0) + (c.stale || 0) + (c.suspect || 0);
    expect(notRead).toBeGreaterThan(0);
    expect(head).toContain(`${notRead} not read`);
    expect(p.scan_ahead).toBe(false);
    expect(r.queryByTestId('os-scan-stamp')).toBeNull();
    expect(c.hidden_etfs).toBe(0);
    expect(head).not.toContain('ETFs hidden');
    expect(r.getByTestId('os-note').contains(r.getByTestId('os-head'))).toBe(false);
    expect(p.stale_scan).toBe(false);
    expect(r.queryByTestId('os-stale-scan')).toBeNull();
  });

  it('NEGATIVE: no NaN / undefined / null / Infinity, no banned word, no enter / buy control anywhere', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    const text = r.container.textContent || '';
    expect(text).not.toMatch(/\bNaN\b|\bundefined\b|\bnull\b|Infinity/);
    expect(text).not.toMatch(BANNED_RE);
    for (const el of Array.from(r.container.querySelectorAll('button, a'))) {
      expect(el.textContent || '').not.toMatch(/\benter\b|\bbuy\b/i);
    }
  });

  it('NEGATIVE: a row that drifts off the served shape (tags renamed) loses its rule chips — the drift shows here', async () => {
    const p = await loadFixture();
    const tagged = p.rows.find((x) => x.state === 'ok' && x.tags.length)!;
    const drifted = JSON.parse(JSON.stringify(p));
    const row = drifted.rows.find((x: any) => x.symbol === tagged.symbol);
    row.rule_tags = row.tags;
    delete row.tags;
    const { r } = await mount(drifted);
    expect(r.getByTestId(`os-rule-${tagged.symbol}`).textContent).toBe('—');
  });
});

/* ---------------------------------------------------------------------------------------------------------------- 🩳 */

const SI_VIEW_KEYS = ['key', 'label', 'column', 'state', 'cut_pct', 'order', 'counts', 'settlements',
  'next_settlement_date', 'next_due_on', 'past_due', 'due_line', 'count_line', 'fault'];
const SI_BUCKETS = ['kept', 'under', 'not_oversold', 'no_record', 'stale', 'no_float', 'no_pct'] as const;
const SI_COUNT_KEYS = ['listed', ...SI_BUCKETS, 'kept_unconfirmed', 'kept_contested', 'kept_unchecked'];
const SI_ROW_KEYS = ['state', 'pct', 'headline_basis', 'high', 'unconfirmed', 'contested', 'checked', 'mark', 'tier',
  'float_check', 'settlement_date', 'chip', 'note', 'title'];

const isDict = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);
const finNum = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/* The backend's bucket(), re-implemented: the row gate (bars read AND a tag), then the served si state. */
function siBucket(row: any): (typeof SI_BUCKETS)[number] {
  if (!(isDict(row) && row.state === 'ok' && Array.isArray(row.tags) && row.tags.length > 0)) return 'not_oversold';
  const si = row.si;
  if (!isDict(si)) return 'no_record';
  if (si.state === 'stale' || si.state === 'no_float' || si.state === 'no_pct') return si.state;
  if (si.state === 'ok') return si.high === true ? 'kept' : 'under';
  return 'no_record';
}
/* The backend's order_key(), re-implemented: RSI-14 ascending, a tie to the higher short %, then A→Z; no RSI-14 last. */
function siReorder(rows: any[]): string[] {
  const key = (r: any): [number, number, number, string] => {
    const rsi = finNum(r.rsi14);
    return [rsi === null ? 1 : 0, rsi ?? 0, -(finNum(r.si?.pct) ?? 0), String(r.symbol ?? '')];
  };
  return rows.filter((r) => siBucket(r) === 'kept').sort((a, b) => {
    const ka = key(a); const kb = key(b);
    for (let i = 0; i < 3; i++) if (ka[i] !== kb[i]) return (ka[i] as number) - (kb[i] as number);
    return ka[3] < kb[3] ? -1 : ka[3] > kb[3] ? 1 : 0;
  }).map((r) => r.symbol);
}
/* The text the 🩳 cell must print for a served si dict: mark + chip + (" · " + note); null → empty. */
const siWant = (si: any): string => (isDict(si) && typeof si.chip === 'string' && si.chip
  ? `${typeof si.mark === 'string' ? si.mark : ''}${si.chip}${typeof si.note === 'string' && si.note ? ` · ${si.note}` : ''}`
  : '');
const NO_JUNK = /\bNaN\b|\bundefined\b|\bnull\b|Infinity/;

describe('🩳 Oversold × the served fixture — the Short interest column and the served view', () => {
  it('the fixture carries a ready si_view with every served key, and every row carries si (a dict of the served keys, or null)', async () => {
    const p = await loadFixture();
    const v: any = p.si_view;
    expect(isDict(v)).toBe(true);
    for (const k of SI_VIEW_KEYS) expect(v, `si_view key ${k}`).toHaveProperty(k);
    for (const k of SI_COUNT_KEYS) expect(v.counts, `si_view.counts key ${k}`).toHaveProperty(k);
    expect(v.state).toBe('ready');
    expect(v.fault).toBeNull();
    expect(typeof v.label).toBe('string');
    expect(v.label.length).toBeGreaterThan(0);
    expect(typeof v.count_line).toBe('string');
    expect(v.count_line.length).toBeGreaterThan(0);
    expect(Array.isArray(v.order)).toBe(true);
    expect(v.order.length).toBeGreaterThan(0);
    for (const row of p.rows) {
      expect(row, `${row.symbol} key si`).toHaveProperty('si');
      const si = (row as any).si;
      if (si !== null) {
        expect(isDict(si), `${row.symbol} si is a dict`).toBe(true);
        for (const k of SI_ROW_KEYS) expect(si, `${row.symbol} si key ${k}`).toHaveProperty(k);
      }
    }
    // the fixture exercises a null cell, a marked + noted kept row, and a no-float row
    expect(p.rows.some((x: any) => x.si === null)).toBe(true);
    expect(p.rows.some((x: any) => isDict(x.si) && x.si.mark && x.si.note)).toBe(true);
    expect(p.rows.some((x: any) => isDict(x.si) && x.si.state === 'no_float')).toBe(true);
  });

  it('equality pin: the order RE-DERIVED from the fixture rows equals si_view.order; the buckets equal counts and sum to listed', async () => {
    const p = await loadFixture();
    const v: any = p.si_view;
    expect(siReorder(p.rows)).toEqual(v.order);
    const c = v.counts;
    expect(c.listed).toBe(p.rows.length);
    const got: Record<string, number> = Object.fromEntries(SI_BUCKETS.map((b) => [b, 0]));
    for (const row of p.rows) got[siBucket(row)] += 1;
    for (const b of SI_BUCKETS) expect(c[b], `bucket ${b}`).toBe(got[b]);
    expect(SI_BUCKETS.reduce((n, b) => n + c[b], 0)).toBe(c.listed);
    expect(v.order.length).toBe(c.kept);
    for (const k of ['kept_unconfirmed', 'kept_contested', 'kept_unchecked']) {
      expect(c[k]).toBeGreaterThanOrEqual(0);
      expect(c[k]).toBeLessThanOrEqual(c.kept);
    }
    const kept = p.rows.filter((x: any) => siBucket(x) === 'kept');
    expect(c.kept_unconfirmed).toBe(kept.filter((x: any) => x.si.unconfirmed === true).length);
    expect(c.kept_contested).toBe(kept.filter((x: any) => x.si.contested === true).length);
    expect(c.kept_unchecked).toBe(kept.filter((x: any) => x.si.checked !== true).length);
  });

  it('every row\'s Short interest cell is its served mark + chip + note; the null-si row is EMPTY (no 0, no %, no dash)', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    expect(r.getByTestId('os-th-si').textContent).toContain((p.si_view as any).column);
    for (const row of p.rows as any[]) {
      const td = r.getByTestId(`os-si-${row.symbol}`);
      expect(td.textContent, `${row.symbol} si cell`).toBe(siWant(row.si));
      if (isDict(row.si)) {
        expect(td.getAttribute('title')).toBe(row.si.title);
        expect(td.getAttribute('data-si-state')).toBe(row.si.state);
        if (row.si.mark) expect(r.getByTestId(`os-si-mark-${row.symbol}`).textContent).toBe(row.si.mark);
        else expect(r.queryByTestId(`os-si-mark-${row.symbol}`)).toBeNull();
        if (row.si.note) expect(r.getByTestId(`os-si-note-${row.symbol}`).textContent).toBe(row.si.note);
        else expect(r.queryByTestId(`os-si-note-${row.symbol}`)).toBeNull();
      } else {
        expect(td.textContent).toBe('');
        expect(td.childElementCount).toBe(0);
        expect(td.hasAttribute('data-si-state')).toBe(false);
        expect(td.hasAttribute('title')).toBe(false);
      }
    }
  });

  it('tapping the served label draws exactly si_view.order and prints the served count line; the pinned SOXL row is not in it', async () => {
    const p = await loadFixture();
    const v: any = p.si_view;
    const { r } = await mount(p);
    expect(order(r.container)).toEqual(p.rows.map((x) => x.symbol));
    expect(r.queryByTestId('os-si-line')).toBeNull();
    const high = r.getByTestId('os-chip-si-high');
    expect(high.textContent).toBe(v.label);
    fireEvent.click(high);
    await waitFor(() => expect(order(r.container)).toEqual(v.order));
    expect(r.getByTestId('os-si-line').textContent).toBe(v.count_line);
    expect(r.getByTestId('os-note').contains(r.getByTestId('os-si-line'))).toBe(false);
    const soxl = p.rows.find((x) => x.symbol === 'SOXL') as OsRow;
    expect(soxl.pinned).toBe(true);
    expect(v.order).not.toContain('SOXL');
    expect(r.queryByTestId('os-row-SOXL')).toBeNull();
    fireEvent.click(r.getByTestId('os-chip-si-all'));
    await waitFor(() => expect(order(r.container)).toEqual(p.rows.map((x) => x.symbol)));
    expect(r.queryByTestId('os-si-line')).toBeNull();
  });

  it('NEGATIVE: a row whose si key is renamed goes blank — the drift is visible; the other cells are unchanged', async () => {
    const p = await loadFixture();
    const target = (p.rows as any[]).find((x) => isDict(x.si) && x.si.chip)!;
    expect(target).toBeTruthy();
    const drifted = JSON.parse(JSON.stringify(p));
    const row = drifted.rows.find((x: any) => x.symbol === target.symbol);
    row.si_block = row.si;
    delete row.si;
    const { r } = await mount(drifted);
    const td = r.getByTestId(`os-si-${target.symbol}`);
    expect(td.textContent).toBe('');
    expect(td.textContent).not.toContain(target.si.chip);
    expect(td.hasAttribute('data-si-state')).toBe(false);
    for (const other of (p.rows as any[]).filter((x) => x.symbol !== target.symbol)) {
      expect(r.getByTestId(`os-si-${other.symbol}`).textContent).toBe(siWant(other.si));
    }
  });

  it('NEGATIVE: no NaN / undefined / null / Infinity in any Short interest cell, the view, or the count line', async () => {
    const p = await loadFixture();
    const { r } = await mount(p);
    for (const row of p.rows) expect(r.getByTestId(`os-si-${row.symbol}`).textContent || '').not.toMatch(NO_JUNK);
    fireEvent.click(r.getByTestId('os-chip-si-high'));
    await waitFor(() => expect(r.getByTestId('os-si-line')).toBeTruthy());
    expect(r.container.textContent || '').not.toMatch(NO_JUNK);
    expect(r.getByTestId('os-si-line').textContent || '').not.toMatch(NO_JUNK);
    expect(r.container.textContent || '').not.toMatch(BANNED_RE);
  });
});
