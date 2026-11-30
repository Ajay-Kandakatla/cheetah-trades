/* 📊 lib/gajjalaWatch — the row `vprofile` and `info.vprofile_text` parse (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view".
 * A served block → parsed (lib/ggwVProfile's parser); NEGATIVE without the key → `'vprofile' in row` is false and the row
 * equals the old parse; junk → null; `info.vprofile_text` only when served. */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/gajjala_watch_board_2026_11_23.json';
import { parseGgw, type GgwPayload } from './gajjalaWatch';
import { parseGgwVProfile } from './ggwVProfile';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const BLOCK = {
  rows: [[4.2, 4.2352, 17832], [4.2352, 4.2704, 150]], poc_i: 0, val_i: 0, vah_i: 1, poc: 4.2176, val: 4.2176,
  vah: 4.2528, lo: 4.2, hi: 4.2704, bars: 12, from_et: '2026-11-25 09:30',
  to_et: '2026-11-27 16:59', prev_session: '2026-11-25', prev_missing: false, px_dp: 2, method: 'volume_at_price_1m',
  as_of: '2026-11-27 17:00', stale: false, title: 'T', row_text: '{lo}–{hi}', poc_text: 'P', off_text: { above: 'A', below: 'B' },
};
type Ok = Extract<GgwPayload, { state: 'ok' }>;
const parse = (raw: unknown) => parseGgw(raw) as Ok;

describe('📊 parseRow vprofile', () => {
  it('a row with a served vprofile → parsed (== parseGgwVProfile of the block)', () => {
    const raw = clone(fixture as any);
    raw.rows[0].vprofile = clone(BLOCK);
    const p = parse(raw);
    expect(p.rows[0].vprofile).toEqual(parseGgwVProfile(BLOCK));
    expect(p.rows[0].vprofile!.rows[0]).toEqual({ lo: 4.2, hi: 4.2352, vol: 17832 });
  });
  it('an OLD server\'s block (four numbers per row, buy / sell / delta keys) → the same volume-only parse', () => {
    const raw = clone(fixture as any);
    raw.rows[0].vprofile = { ...clone(BLOCK), rows: [[4.2, 4.2352, 8989, 8843], [4.2352, 4.2704, 100, 50]],
      buy: 9089, sell: 8893, delta: 196, method: 'bar_direction_1m' };
    const v = parse(raw).rows[0].vprofile!;
    expect(v).toEqual(parseGgwVProfile(BLOCK));
    for (const k of ['buy', 'sell', 'delta']) expect(k in v, k).toBe(false);
  });
  it('NEGATIVE without the key → `vprofile` not in the row and the row equals the old parse', () => {
    const old = parse(clone(fixture as any));
    for (const r of old.rows) expect('vprofile' in r, r.symbol).toBe(false);
    const raw = clone(fixture as any);
    raw.rows[0].vprofile = clone(BLOCK);
    const withKey = parse(raw);
    const { vprofile: _drop, ...rest } = withKey.rows[0];
    expect(rest).toEqual(old.rows[0]);
    expect(withKey.rows.slice(1)).toEqual(old.rows.slice(1));
  });
  it('NEGATIVE junk / null → vprofile null (key present, nothing drawn)', () => {
    for (const j of [null, 'x', 5, { rows: 'x' }, { ...BLOCK, px_dp: 3 }, { ...BLOCK, poc_i: 7 }]) {
      const raw = clone(fixture as any);
      raw.rows[0].vprofile = j;
      const r = parse(raw).rows[0];
      expect('vprofile' in r).toBe(true);
      expect(r.vprofile, JSON.stringify(j)).toBeNull();
    }
  });
  it('info.vprofile_text only when served (NEGATIVE an older payload has no key; a blank string → null)', () => {
    const old = parse(clone(fixture as any));
    expect('vprofile_text' in (old.info as object)).toBe(false);
    const raw = clone(fixture as any);
    raw.info.vprofile_text = '📊 Volume profile served sentence';
    expect(parse(raw).info!.vprofile_text).toBe('📊 Volume profile served sentence');
    raw.info.vprofile_text = '  ';
    expect(parse(raw).info!.vprofile_text).toBeNull();
    raw.info.vprofile_text = null;
    expect(parse(raw).info!.vprofile_text).toBeNull();
    const { vprofile_text: _x, ...restInfo } = parse(raw).info as any;
    expect(restInfo).toEqual(old.info);
  });
});
