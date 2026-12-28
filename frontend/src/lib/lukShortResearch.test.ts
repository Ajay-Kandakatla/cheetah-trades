import { describe, expect, it } from 'vitest';
import {
  LUK_SR_PATH, lukSrClaimTile, lukSrExit, lukSrGrid, lukSrTable, lukSrUrl, lukSrVariant, lukSrWhyParts, parseLukSr, parseLukSrClaim,
  parseLukSrLink,
} from './lukShortResearch';
import src from './lukShortResearch.ts?raw';

/* 🔬 Luk short research, the pure half (2026-12-27, spec luk_short §3.9 / §4 E). Invented numbers and names only. */

const ROW = { key: 'today', label: 'Current rule', n_text: '4', mean_text: '-0.50R', marked_text: '-0.40R', cost_text: '-0.60R', stop_text: '2' };
const DIFF = { key: 'diff_exit', label: 'Exit', text: '+0.10R over 4', few_text: 'too few days: 2 of 10', range_text: null, closed_text: 'closed only: +0.30R over 3, 1 still open left out' };
const T = { blocks: [{ title: 'As the ledger graded it', rows: [ROW] }], diffs: [DIFF], note: null };
const PAYLOAD = {
  variants: [{ key: 'base_replay', label: 'Current rule, replayed' }, { key: 'weakness_3', label: 'Into weakness, 3-day limit', primary: true }],
  variant_default: 'weakness_3', tables: { weakness_3: { illustration: T } },
};
const BAR = (t: string, c = 10) => ({ t, o: c, h: c + 1, l: c - 1, c, v: 5 });

describe('the served link', () => {
  it('takes the one route, with or without its own query', () => {
    expect(parseLukSrLink({ path: LUK_SR_PATH, label: 'x' })).toEqual({ path: LUK_SR_PATH, label: 'x' });
    expect(parseLukSrLink({ path: `${LUK_SR_PATH}?span=all`, label: 'x' })).not.toBeNull();
  });
  it('NEGATIVE: another route, another host, no label or junk → null', () => {
    for (const v of [null, undefined, 'x', [], {}, { path: LUK_SR_PATH }, { label: 'x' }, { path: '/chart-maps/luk/scan', label: 'x' },
      { path: `https://x.test${LUK_SR_PATH}`, label: 'x' }, { path: `${LUK_SR_PATH}/../scan`, label: 'x' }]) {
      expect(parseLukSrLink(v)).toBeNull();
    }
  });
  it('builds the page GET and the claim GET; a blank value rides nothing', () => {
    expect(lukSrUrl(LUK_SR_PATH, { span: '5d' })).toBe(`${LUK_SR_PATH}?span=5d`);
    expect(lukSrUrl(LUK_SR_PATH, { span: null })).toBe(LUK_SR_PATH);
    expect(lukSrUrl(LUK_SR_PATH, { claim: 'd|ZZQA|s|aplus' })).toBe(`${LUK_SR_PATH}?claim=d%7CZZQA%7Cs%7Caplus`);
    expect(lukSrUrl(`${LUK_SR_PATH}?span=all`, { span: '5d' })).toBe(`${LUK_SR_PATH}?span=5d`);
  });
});

describe('the page payload', () => {
  it('NEGATIVE: junk, or no variant and no fault → null', () => {
    for (const v of [null, 3, 'x', [], {}, { variants: [] }, { variants: ['x', { key: 'a' }] }]) expect(parseLukSr(v)).toBeNull();
  });
  it('a fault keeps its words', () => {
    expect(parseLukSr({ fault: true, fault_text: 'could not be read' })).toMatchObject({ fault: true, fault_text: 'could not be read' });
  });
  it('NEGATIVE: a difference with no closed-only line, or no text, is dropped whole', () => {
    const t = { ...T, diffs: [DIFF, { ...DIFF, key: 'b', closed_text: null }, { ...DIFF, key: 'c', closed_text: ' ' }, { ...DIFF, key: 'd', text: null }] };
    const p = parseLukSr({ ...PAYLOAD, tables: { weakness_3: { illustration: t } } })!;
    expect(lukSrTable(p, 'weakness_3', 'illustration')!.diffs.map((d) => d.key)).toEqual(['diff_exit']);
  });
  it('NEGATIVE: junk rows, repeated ids and junk tables never reach the view', () => {
    const p = parseLukSr({ ...PAYLOAD, tables: { weakness_3: { illustration: { blocks: 'x' }, holdout: null }, x: 3 },
      rows: [null, { id: 'a' }, { symbol: 'ZZQA' }, { id: 'a', symbol: 'ZZQA', exits: { weakness_3: { tone: 'win' } } }, { id: 'a', symbol: 'ZZQB' }],
      grid: { weakness_3: [{ spread_text: 'x' }] }, screen: [{}], rules: [null, 7, ' ', 'one rule', { label: 'L', src_text: 'MINE' }] })!;
    expect(p.rows.map((r) => r.symbol)).toEqual(['ZZQA']);
    expect(lukSrExit(p.rows[0], 'weakness_3')).toBeNull();
    expect(lukSrTable(p, 'weakness_3', 'illustration')).toBeNull();
    expect(lukSrGrid(p, 'weakness_3')).toEqual([]);
    expect(p.screen).toEqual([]);
    expect(p.rules).toEqual(['one rule', 'L · MINE']);
  });
  it('picks the picked, then the served default, then the primary, then the first; never an unserved key', () => {
    const p = parseLukSr(PAYLOAD)!;
    expect(lukSrVariant(p, 'base_replay')).toBe('base_replay');
    expect(lukSrVariant(p, 'nope')).toBe('weakness_3');
    expect(lukSrVariant({ ...p, variant_default: 'nope' }, null)).toBe('weakness_3');
    expect(lukSrVariant({ ...p, variant_default: null, variants: p.variants.slice(0, 1) }, null)).toBe('base_replay');
    expect(lukSrTable(p, 'constructor', 'illustration')).toBeNull();
    expect(lukSrTable(p, null, 'illustration')).toBeNull();
  });
});

describe('the reasons', () => {
  const w = (label: string, ok: boolean | null, required: boolean) => ({ label, ok, required, value: null, need: null, src_text: null, as_of: null });
  it('needed: failed, not known, passed, each in the served order; the shown-only rows apart', () => {
    const got = lukSrWhyParts([w('a', true, true), w('b', false, false), w('c', null, true), w('d', false, true), w('e', false, true), w('f', true, false)]);
    expect(got.needed.map((x) => x.label)).toEqual(['d', 'e', 'c', 'a']);
    expect(got.shown.map((x) => x.label)).toEqual(['b', 'f']);
  });
  it('NEGATIVE: no reasons → two empty lists; no row is lost or repeated', () => {
    expect(lukSrWhyParts([])).toEqual({ needed: [], shown: [] });
  });
});

describe('one claim', () => {
  const RAW = {
    id: 'a', note: null,
    tile: { symbol: 'ZZQA', href: '/sepa/ZZQA', bars: [BAR('2026-12-23 09:35'), BAR('2026-12-23 09:40')], curves: [],
      lines: [{ price: 10, label: 'SHORT', tone: 'buy' }, { price: null, label: 'x', tone: 'stop' }],
      markers: [{ date: '2026-12-23 09:35', kind: 'sell', label: 'short' }] },
    legs: { third_low: [{ bar_t: '2026-12-23 09:40', label: '⅓', text: 'one' }], time_2: [{ bar_t: '2026-12-24 09:40', label: 'out' }, { bar_t: null, label: 'x' }] },
  };
  it('marks the exits of the asked variant only, on the bar they name', () => {
    const c = parseLukSrClaim(RAW)!;
    expect(c.tile.lines).toHaveLength(1);
    expect(lukSrClaimTile(c, 'third_low').markers.map((m) => m.label)).toEqual(['short', '⅓']);
    expect(c.tile.markers).toHaveLength(1);
  });
  it('NEGATIVE: a leg on a bar that is not drawn, or with no stamp, marks nothing; an unknown variant marks nothing', () => {
    const c = parseLukSrClaim(RAW)!;
    for (const v of ['time_2', 'weakness', null]) expect(lukSrClaimTile(c, v)).toBe(c.tile);
  });
  it('NEGATIVE: no symbol, no id, no drawable bar or junk → null', () => {
    for (const v of [null, {}, { id: 'a' }, { ...RAW, id: null }, { ...RAW, tile: { ...RAW.tile, symbol: ' ' } },
      { ...RAW, tile: { ...RAW.tile, bars: [{ t: 'x', o: 1, h: null, l: 1, c: 1 }] } }]) expect(parseLukSrClaim(v)).toBeNull();
  });
});

it('NEGATIVE: the module computes no R and says neither banned word', () => {
  expect(src).not.toMatch(/toFixed|Math\./);
  expect(src).not.toMatch(/bounc|\bedge\b/i);
});
