/* 📍 lib/gajjalaWatch — the row `pb_lines` and `info.pb_text` / `info.pb_toggle` parse (2026-12-02, spec pblines rev 5
 * §3.4 / §4.4, WP fe-core). Ajay 2026-12-02: "Can you add a new logic to add good potential entry lines on these watch
 * lists.. Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please".
 * 🔴 Outside Gajjala's playbook; display only; UNMEASURED. A served block → parsed (lib/ggwPbLines' parser); a frame's
 * served 📍 line survives parseTile WITH src / kind / ctx. NEGATIVE without the keys → no property and the row / info
 * equal the old parse; junk → null. */
import { describe, expect, it } from 'vitest';
import fixture from '../components/__fixtures__/gajjala_watch_board_2026_11_23.json';
import { parseGgw, type GgwPayload } from './gajjalaWatch';
import { parseGgwPbLines, parseGgwPbToggle } from './ggwPbLines';

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
type Ok = Extract<GgwPayload, { state: 'ok' }>;
const parse = (raw: unknown) => parseGgw(raw) as Ok;

const BLOCK = {
  rows: [{ kind: 'fvg', text: 'served-row-fvg' }], title: 'served-title', as_of: '10:35',
};
const TOGGLE = { label: 'served-label', title: 'served-title' };
const PB_LINE = { price: 3.42, label: 'served-pb', tone: 'alt_entry', text: '3.42', src: 'pb', kind: 'fvg', ctx: true };

describe('📍 parseRow pb_lines', () => {
  it('a row with a served block → parsed (== parseGgwPbLines of the block, the exact object)', () => {
    const raw = clone(fixture as any);
    raw.rows[0].pb_lines = clone(BLOCK);
    const r = parse(raw).rows[0];
    expect(r.pb_lines).toEqual(parseGgwPbLines(BLOCK));
    expect(r.pb_lines).toEqual({ rows: [{ kind: 'fvg', text: 'served-row-fvg' }], title: 'served-title', as_of: '10:35' });
  });
  it('NEGATIVE without the key → no pb_lines property and the row equals the old parse', () => {
    const old = parse(clone(fixture as any));
    for (const r of old.rows) expect('pb_lines' in r, r.symbol).toBe(false);
    const raw = clone(fixture as any);
    raw.rows[0].pb_lines = clone(BLOCK);
    const withKey = parse(raw);
    const { pb_lines: _drop, ...rest } = withKey.rows[0];
    expect(rest).toEqual(old.rows[0]);
    expect(withKey.rows.slice(1)).toEqual(old.rows.slice(1));
  });
  it('NEGATIVE junk / null → pb_lines null (key present, nothing printed)', () => {
    for (const j of [null, 'x', 5, [], { rows: 'x' }, { rows: [{ text: 4 }] }]) {
      const raw = clone(fixture as any);
      raw.rows[0].pb_lines = j;
      const r = parse(raw).rows[0];
      expect('pb_lines' in r).toBe(true);
      expect(r.pb_lines, JSON.stringify(j)).toBeNull();
    }
  });
});

describe('📍 parseTile keeps a served 📍 line as served', () => {
  it('a frame whose lines hold a 📍 line keeps it WITH src, kind, ctx (after GG\'s, same order)', () => {
    const raw = clone(fixture as any);
    const gg = { price: 3.6, label: 'served-gg', tone: 'gg_enter', text: '3.60', src: 'gg', setup: 'kiss_fly', kind: 'trigger' };
    for (const f of raw.rows[0].frames) f.tile.lines = [gg, PB_LINE];
    const r = parse(raw).rows[0];
    for (const f of r.frames) {
      expect(f.tile.lines).toEqual([gg, PB_LINE]);
      const pl = f.tile.lines[1];
      expect(pl.src).toBe('pb');
      expect(pl.kind).toBe('fvg');
      expect(pl.ctx).toBe(true);
      expect(pl.tone).toBe('alt_entry');
    }
  });
  it('NEGATIVE a junk 📍-looking line (bool price / no label) is dropped by the existing cleaner', () => {
    const raw = clone(fixture as any);
    raw.rows[0].frames[0].tile.lines = [{ ...PB_LINE, price: true }, { ...PB_LINE, label: 5 }, PB_LINE];
    expect(parse(raw).rows[0].frames[0].tile.lines).toEqual([PB_LINE]);
  });
});

describe('📍 info.pb_text / info.pb_toggle', () => {
  it('served → parsed', () => {
    const raw = clone(fixture as any);
    raw.info.pb_text = 'served-rule';
    raw.info.pb_toggle = clone(TOGGLE);
    const info = parse(raw).info!;
    expect(info.pb_text).toBe('served-rule');
    expect(info.pb_toggle).toEqual(parseGgwPbToggle(TOGGLE));
    expect(info.pb_toggle).toEqual(TOGGLE);
  });
  it('NEGATIVE an info without the keys has no pb_text / pb_toggle property', () => {
    const info = parse(clone(fixture as any)).info as object;
    expect('pb_text' in info).toBe(false);
    expect('pb_toggle' in info).toBe(false);
  });
  it('NEGATIVE blank / junk → null, and the rest of info equals the old parse', () => {
    const old = parse(clone(fixture as any));
    const raw = clone(fixture as any);
    raw.info.pb_text = '  ';
    raw.info.pb_toggle = { label: 'only-a-label' };
    const info = parse(raw).info as any;
    expect(info.pb_text).toBeNull();
    expect(info.pb_toggle).toBeNull();
    const { pb_text: _a, pb_toggle: _b, ...rest } = info;
    expect(rest).toEqual(old.info);
  });
});
