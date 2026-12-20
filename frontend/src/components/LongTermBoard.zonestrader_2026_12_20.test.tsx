/* 🧭 Pankaj's zones = his ZonesTrader zones (2026-12-20, pankaj_zones spec §3.8, wp-fe). Ajay 2026-12-20: "match
 * pankaj's new zones please from his app".
 *
 * No component, hook or type change: the new rows and words arrive in fields the board already prints. This file mounts
 * the REAL <LongTermBoard /> (the real useBounceRoom and useLtToday, fetch stubbed; the four house chips mocked inert as
 * in the 11-12 live test) on a hand-built fixture shaped as spec §3.4 / §3.5 — only keys the backend golden lists.
 * NVDA = his replaced ladder, no Agg (C2) · TSM = an unchanged ladder, Agg kept · AMD = saved on 🚀, now with a 🧭 chip ·
 * NVO / ENPH / CRWV / MU / GLD / SLV = zones-only rows (C12), NVO read at an older close (C3), CRWV with no zone ·
 * one 🔔 log row outside the push scope · one zones-file fault in as_of.sources (C9). NEGATIVES throughout. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import fixture from '../lib/__fixtures__/longTerm.zonestrader_2026_12_20.json';
import { LT_PATH, ltSavedSymbols, type LtPayload, type LtRow } from '../lib/longTerm';
import { CARD_LIVE_PATH } from '../lib/cardLive';
import { LT_ZONE_DEFAULT, ltZonePrice, ltZoneRead } from '../lib/ltZones';
import { _resetBounceRoomCache } from '../hooks/useBounceRoom';

vi.mock('./GrowthChip', () => ({ GrowthChip: () => null }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => null }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => null }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => null }));

import LongTermBoard from './LongTermBoard';

const FX = fixture as unknown as LtPayload;
const ROOM_PATH = '/supply-demand/bounce-room';
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));
const RULES = FX.zone_rules!;
const W: Record<string, string> = RULES.words;
const ZONES_ONLY = ['NVO', 'ENPH', 'CRWV', 'MU', 'GLD', 'SLV'];
const NEW_NAMES = ZONES_ONLY;
const OLD_MARK = 'no newer bar on file';
const NOT_A_SIGNAL = /None of these lists is a buy signal\.?/g;
const BANNED = /\b(buy|buying|bought|sell|selling|sold|entry|entries|exit|exits)\b/i;

const allRows = (): LtRow[] => [...FX.changed, ...FX.categories.flatMap((c) => c.rows)];
const row = (s: string): LtRow => {
  const r = allRows().find((x) => x.symbol === s);
  if (!r) throw new Error(`fixture has no ${s}`);
  return r;
};

function mem() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
           removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear() };
}
function stub(board: unknown = fixture) {
  const f = vi.fn(async (url: string, _init?: RequestInit) => {
    const u = String(url);
    if (u.includes(LT_PATH)) return { ok: true, status: 200, json: async () => clone(board) };
    if (u.includes(CARD_LIVE_PATH)) return { ok: true, status: 200, json: async () => ({ detail: 'none' }) };
    if (u.includes(ROOM_PATH)) return { ok: true, status: 200, json: async () => ({ rows: {}, pending: 0 }) };
    return { ok: true, status: 200, json: async () => ({}) };
  });
  vi.stubGlobal('fetch', f);
  return f;
}
async function mount(board: unknown = fixture) {
  const f = stub(board);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=long_term']}><LongTermBoard /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.lt-board[data-state="ready"]')).not.toBeNull());
  return { ...r, f };
}
const rowsOnPage = (c: HTMLElement) => [...c.querySelectorAll('tr.lt-tr')].map((n) => n.getAttribute('data-testid')!.slice('lt-row-'.length));
const tick = () => act(() => { fireEvent.click(screen.getByTestId('lt-zf-on')); });
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

beforeEach(() => { vi.stubGlobal('localStorage', mem()); _resetBounceRoomCache(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); _resetBounceRoomCache(); });

describe('🧭 NVDA — his replaced ladder, no Agg (C2)', () => {
  it('lt-pankaj-NVDA prints the served zones line with C1 145–155; NEGATIVE: no 190–195 / 205–210 / Agg in that cell', async () => {
    await mount();
    const cell = screen.getByTestId('lt-pankaj-NVDA');
    const pk = row('NVDA').pankaj!;
    expect(cell.textContent).toContain(pk.zones_text!);
    expect(cell.textContent).toContain('C1 145–155');
    expect(cell.textContent).toContain(pk.tier_text!);
    expect(cell.textContent).toContain(pk.zone_text!);
    for (const bad of ['190–195', '205–210', 'Agg']) expect(cell.textContent, bad).not.toContain(bad);
    expect(row('NVDA').zone!.bands.map((b) => b.key)).not.toContain('Agg');
  });
  it('the stored weekly line (old "C3 zone (145–155)" label) prints as served (C6)', async () => {
    await mount();
    const stored = row('NVDA').events.find((e) => e.kind === 'zone')!;
    expect(stored.text).toContain("C3 zone (145–155)");
    const lines = screen.getAllByTestId('lt-event-NVDA').map((n) => n.textContent || '');
    expect(lines.some((t) => t.includes(stored.text!) && t.includes(stored.date!))).toBe(true);
  });
});

describe('🧭 CRWV — he lists the name with no zone', () => {
  it('prints "No zones set…" and no third line; Zone cell no_zone with NO data-enterable', async () => {
    await mount();
    const cell = screen.getByTestId('lt-pankaj-CRWV');
    expect(row('CRWV').pankaj!.zones_text).toMatch(/^No zones set/);
    expect(cell.textContent).toContain(row('CRWV').pankaj!.zones_text!);
    expect(cell.querySelectorAll('p')).toHaveLength(2);
    const z = screen.getByTestId('lt-zcell-CRWV');
    expect(z.getAttribute('data-state')).toBe('no_zone');
    expect(z.hasAttribute('data-enterable')).toBe(false);
    expect(z.textContent).toBe(W.no_zone);
  });
  it('NEGATIVE: the CRWV row makes no zone claim (no inside / just above / above the zone / below the zone)', async () => {
    await mount();
    expect(screen.getByTestId('lt-row-CRWV').textContent).not.toMatch(/inside|just above|above the zone|below the zone/);
  });
});

describe('🧭 zones-only rows (C12)', () => {
  it('MU: stage and sales print "—", status prints exactly "Zones only", data-status="zones_only"', async () => {
    await mount();
    expect(screen.getByTestId('lt-stage-MU').textContent).toBe('—');
    expect(screen.getByTestId('lt-sales-MU').textContent).toBe('—');
    expect(screen.getByTestId('lt-status-MU').textContent).toBe('Zones only');
    expect(screen.getByTestId('lt-status-MU').className).toContain('lt-status-zones_only');
    expect(screen.getByTestId('lt-row-MU').getAttribute('data-status')).toBe('zones_only');
  });
  it('every zones-only row prints the same served status, and no name / sector node', async () => {
    await mount();
    for (const s of ZONES_ONLY) {
      expect(screen.getByTestId(`lt-status-${s}`).textContent, s).toBe(row(s).status!.text);
      expect(screen.getByTestId(`lt-row-${s}`).getAttribute('data-status'), s).toBe('zones_only');
      expect(screen.getByTestId(`lt-row-${s}`).querySelector('td.lt-td-sym .lt-sub'), s).toBeNull();
      expect(screen.queryByTestId(`lt-event-${s}`), s).toBeNull();
    }
  });
  it('NEGATIVE: no "Stage not read this week", no undefined / null / NaN, no "weekly re-read" in any status cell', async () => {
    const { container } = await mount();
    const text = container.textContent || '';
    expect(text).not.toContain('Stage not read this week');
    expect(text).not.toMatch(/NaN|Infinity|undefined|\bnull\b/);
    const statuses = [...container.querySelectorAll('[data-testid^="lt-status-"]')];
    expect(statuses.length).toBeGreaterThan(ZONES_ONLY.length);
    for (const n of statuses) expect(n.textContent, n.getAttribute('data-testid')!).not.toContain('weekly re-read');
  });
  it('NEGATIVE: a saved row keeps its own status (TSM, AMD are not "Zones only")', async () => {
    await mount();
    for (const s of ['TSM', 'AMD', 'NVDA']) expect(screen.getByTestId(`lt-status-${s}`).textContent, s).not.toBe('Zones only');
  });
});

describe('🧭 NVO — read at an older close (C3)', () => {
  it('the cell prints the served dated line ending "no newer bar on file"', async () => {
    await mount();
    const zt = row('NVO').pankaj!.zone_text!;
    expect(zt.endsWith(OLD_MARK)).toBe(true);
    expect(zt).toContain('at the 12-01 close');
    expect(screen.getByTestId('lt-pankaj-NVO').textContent).toContain(zt);
  });
  it('NEGATIVE: no other row prints the mark', async () => {
    const { container } = await mount();
    for (const n of container.querySelectorAll('tr.lt-tr')) {
      if (n.getAttribute('data-testid') === 'lt-row-NVO') continue;
      expect(n.textContent, n.getAttribute('data-testid')!).not.toContain(OLD_MARK);
    }
    expect((container.textContent || '').split(OLD_MARK)).toHaveLength(2);
  });
});

describe('🧭 GLD / SLV — his ETF rows', () => {
  it('the served tier line carries "ETF"; the zones lines print as served; NEGATIVE: no "Agg" in either row', async () => {
    await mount();
    for (const s of ['GLD', 'SLV']) {
      const pk = row(s).pankaj!;
      expect(pk.tier_text, s).toContain('ETF');
      const cell = screen.getByTestId(`lt-pankaj-${s}`);
      expect(cell.textContent, s).toContain(pk.tier_text!);
      expect(cell.textContent, s).toContain(pk.zones_text!);
      expect(screen.getByTestId(`lt-row-${s}`).textContent, s).not.toContain('Agg');
    }
  });
  it('NEGATIVE: no stock row carries the ETF tier line', async () => {
    await mount();
    for (const r of allRows()) {
      if (r.symbol === 'GLD' || r.symbol === 'SLV' || !r.pankaj) continue;
      expect(screen.getByTestId(`lt-pankaj-${r.symbol}`).textContent, r.symbol).not.toContain('ETF');
    }
  });
});

describe('🧭 Agg — kept only on an unchanged ladder', () => {
  it('TSM\'s zones line carries Agg; MU\'s does not', async () => {
    await mount();
    expect(screen.getByTestId('lt-pankaj-TSM').textContent).toContain('Agg 400–410');
    expect(screen.getByTestId('lt-pankaj-MU').textContent).not.toContain('Agg');
  });
  it('NEGATIVE: the read ltZoneRead builds for MU has no band keyed Agg', () => {
    const z = row('MU').zone!;
    expect(z.bands.map((b) => b.key)).not.toContain('Agg');
    const read = ltZoneRead(z, ltZonePrice(undefined, null, z), RULES, LT_ZONE_DEFAULT);
    expect(read.band).not.toBeNull();
    expect(read.band!.key).not.toBe('Agg');
    expect(read.state).toBe(z.close!.state);
  });
  it('no live answer → every Zone cell prints the served close read, verbatim (the fixture agrees with ltZoneRead)', async () => {
    await mount();
    for (const r of allRows()) expect(screen.getByTestId(`lt-zcell-${r.symbol}`).firstChild!.textContent, r.symbol).toBe(r.zone!.close!.text);
  });
  it('AMD, saved on 🚀, now carries the 🧭 chip and a Pankaj block in its own category', async () => {
    await mount();
    const s2 = within(screen.getByTestId('lt-cat-s2_growth'));
    expect(s2.getByTestId('lt-chips-AMD').textContent).toContain("🧭 Pankaj's long-term list");
    expect(s2.getByTestId('lt-pankaj-AMD').textContent).toContain(row('AMD').pankaj!.zones_text!);
    expect(within(screen.getByTestId('lt-cat-pankaj')).queryByTestId('lt-row-AMD')).toBeNull();
    expect(screen.getAllByTestId('lt-row-AMD')).toHaveLength(1);
  });
});

describe('🧭 the 🧭 table and the 🎯 filter', () => {
  it('the 🧭 table prints the served order (his ZT order), saved name first', async () => {
    await mount();
    const pk = screen.getByTestId('lt-table-pankaj');
    expect([...pk.querySelectorAll('tr.lt-tr')].map((n) => n.getAttribute('data-testid')!.slice('lt-row-'.length)))
      .toEqual(FX.categories.find((c) => c.key === 'pankaj')!.rows.map((r) => r.symbol));
  });
  it('🎯 ON: CRWV hidden and counted under the served no_zone reason; ENPH (inside) stays; order kept', async () => {
    const { container } = await mount();
    const off = rowsOnPage(container);
    expect(off).toEqual(allRows().map((r) => r.symbol).filter((s, i, a) => a.indexOf(s) === i));
    tick();
    const on = rowsOnPage(container);
    expect(on).toContain('ENPH');
    expect(on).not.toContain('CRWV');
    expect(on).toEqual(off.filter((s) => on.includes(s)));
    const nNoZone = allRows().filter((r, i, a) => a.findIndex((x) => x.symbol === r.symbol) === i && r.zone!.close!.state === 'no_zone').length;
    expect(allRows().find((r) => r.symbol === 'CRWV')!.zone!.close!.state).toBe('no_zone');
    const label = RULES.reasons.find((r) => r.code === 'no_zone')!.label;
    expect(screen.getByTestId('lt-zf-reason-no_zone')).toHaveTextContent(`${nNoZone} ${label}`);
  });
  it('🎯 OFF again: every row shows, in the same order', async () => {
    const { container } = await mount();
    const off = rowsOnPage(container);
    tick();
    act(() => { fireEvent.click(screen.getByTestId('lt-zf-show-all')); });
    expect(rowsOnPage(container)).toEqual(off);
    expect(off).toContain('CRWV');
  });
});

describe('🧭 the 🔔 block, the sources line, the source words', () => {
  it('the out-of-scope log row prints its served push text; NEGATIVE: it does not print "rang your phone"', async () => {
    await mount();
    const log = FX.zones!.alert!.log;
    const scope = log.find((r) => r.symbol === 'ENPH')!;
    expect(scope.push_text).toMatch(/^not sent — phone rings cover the names saved/);
    const node = screen.getByTestId(`lt-zone-log-ENPH-${scope.zone}`);
    expect(node.textContent).toContain(scope.push_text!);
    expect(node.textContent).not.toContain('rang your phone');
    expect(screen.getByTestId('lt-zone-log-TSM-C1').textContent).toContain('rang your phone');
    expect(screen.getByTestId('lt-zone-alert-push').textContent).toBe(FX.zones!.alert!.push_text);
  });
  it('the zones-file fault prints through the existing sources list, as not read', async () => {
    await mount();
    const src = FX.as_of!.sources.find((s) => s.key === 'zones_file')!;
    expect(src.ok).toBe(false);
    const li = [...screen.getByTestId('lt-sources').querySelectorAll('li')].find((n) => (n.textContent || '').includes(src.label))!;
    expect(li).toBeTruthy();
    expect(li.textContent).toBe(`${src.label} · ${src.as_of_text}`);
    expect(li.className).toContain('lt-v-fail');
  });
  it('the 🧭 category prints the served source / criteria / caveat and the rows note', async () => {
    await mount();
    const cat = FX.categories.find((c) => c.key === 'pankaj')!;
    const sec = screen.getByTestId('lt-cat-pankaj');
    for (const t of [cat.source_tab, cat.criteria_text, cat.caveat]) expect(sec.textContent).toContain(t!);
    expect(screen.getByTestId('lt-zones').textContent).toContain(FX.zones!.rows_note!);
  });
  it('NEGATIVE (C4): the rendered document carries no "educational"', async () => {
    await mount();
    expect(document.body.textContent || '').not.toMatch(/educational/i);
    expect(JSON.stringify(fixture)).not.toMatch(/educational/i);
  });
  it('NEGATIVE: rendered text minus the one allowed sentence has no banned word and no b-word', async () => {
    const { container } = await mount();
    const text = (container.textContent || '').replace(NOT_A_SIGNAL, '');
    expect(text).not.toMatch(BANNED);
    expect(text).not.toMatch(/bounce/i);
  });
});

describe('🧭 requests — one GET, one live POST, one room POST', () => {
  it('ONE GET; ONE live POST and ONE room POST, each with every row symbol (zones-only included) in one body', async () => {
    const { f } = await mount();
    await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
    const want = [...ltSavedSymbols(FX)].sort();
    for (const s of NEW_NAMES) expect(want).toContain(s);
    expect(f.mock.calls.filter((c) => String(c[0]).includes(LT_PATH))).toHaveLength(1);
    const live = f.mock.calls.filter((c) => String(c[0]).includes(CARD_LIVE_PATH));
    expect(live).toHaveLength(1);
    expect([...JSON.parse(String(live[0][1]?.body)).symbols].sort()).toEqual(want);
    const room = f.mock.calls.filter((c) => String(c[0]).includes(ROOM_PATH));
    expect(room).toHaveLength(1);
    expect([...JSON.parse(String(room[0][1]?.body)).symbols].sort()).toEqual(want);
  });
});

describe('🧭 source guards', () => {
  it('NEGATIVE: the board / lib / filter sources name no "ZonesTrader", no new symbol and no typed zone pair', async () => {
    const pairs = new Set<string>();
    for (const r of allRows()) for (const b of r.zone?.bands || []) { pairs.add(`${b.lo}–${b.hi}`); pairs.add(`${b.lo}-${b.hi}`); }
    for (const rel of ['src/components/LongTermBoard.tsx', 'src/lib/longTerm.ts', 'src/lib/ltZones.ts', 'src/components/LtZoneFilterBar.tsx']) {
      const src = await readSource(rel);
      expect(src, rel).not.toMatch(/ZonesTrader/i);
      for (const s of NEW_NAMES) expect(new RegExp(`\\b${s}\\b`).test(src), `${rel} ${s}`).toBe(false);
      for (const p of pairs) expect(src.includes(p), `${rel} ${p}`).toBe(false);
    }
  });
  it('longTerm.css carries the zones_only rule (muted, same token as not_read) and still no white-space: nowrap', async () => {
    const css = await readSource('src/styles/longTerm.css');
    const m = /\.lt-status-zones_only\s*\{([^}]*)\}/.exec(css);
    expect(m).not.toBeNull();
    expect(m![1]).toMatch(/color:\s*var\(--ink-muted/);
    expect(css).not.toMatch(/white-space:\s*nowrap/);
  });
  it('the fixture carries only keys the backend golden lists (the contracts.mjs rule, childless arrays included)', async () => {
    const golden = JSON.parse(await readSource('../backend/tests/fixtures/long_term_list_payload_golden.json'));
    const known = new Set<string>(golden.paths);
    let engine = '';
    for (const f of ['forward.py', 'payload.py', 'zones.py', 'words.py']) {
      try { engine += await readSource(`../backend/long_term_list/${f}`); } catch { /* a missing file adds nothing */ }
    }
    const paths = (o: unknown, pre: string, acc: Set<string>): Set<string> => {
      if (Array.isArray(o)) { for (const v of o) paths(v, `${pre}[]`, acc); return acc; }
      if (o && typeof o === 'object') for (const [k, v] of Object.entries(o)) { const q = pre ? `${pre}.${k}` : k; acc.add(q); paths(v, q, acc); }
      return acc;
    };
    const childless = (arr: string) => known.has(arr) && ![...known].some((k) => k.startsWith(`${arr}[]`));
    const extra = [...paths(fixture, '', new Set())].filter((k) => {
      if (known.has(k)) return false;
      const m = /^(.*)\[\]\.([A-Za-z_]+)$/.exec(k);
      return !(m && childless(m[1]) && engine.includes(`"${m[2]}":`));
    });
    expect(extra).toEqual([]);
    /* NEGATIVE: the check bites — an unserved key is caught */
    const bad = clone(fixture) as any;
    bad.categories[3].rows[1].zt_label = 'x';
    expect([...paths(bad, '', new Set())].filter((k) => !known.has(k))).toContain('categories[].rows[].zt_label');
  });
});
