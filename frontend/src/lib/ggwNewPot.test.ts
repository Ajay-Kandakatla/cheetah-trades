/* 🆕 2026-11-30 (SPEC loudmac REV 2 §3.5) — the new-potentials parser, route and hide key. Ajay: "I might be missing them
 * focused on my list already". NEGATIVES: junk → null; an item without symbol / text dropped; a non-finite number → null;
 * aplus_rang only true / false / null ('true' → null); an older payload without `newpot` parses with no key. */
import { describe, expect, it } from 'vitest';
import { parseGgw, type GgwBoard } from './gajjalaWatch';
import {
  ggwNewPotHideKey, ggwNewPotSeated, ggwNewPotSeenBody, ggwNewPotSeenPath, ggwNewPotShown, ggwNewPotVisible,
  parseGgwNewPot, parseGgwNewPotSeen,
} from './ggwNewPot';

const ITEM = {
  symbol: 'VESI', setup: 'intraday_vcp', emoji: '🌀', label: 'Intraday VCP', state: 'armed', aplus_rang: false,
  trigger: 1.4, stop: 1.28, rang_et: '16:51', broke_et: null, text: 'served-live-text', url: '/chart-maps?x=1',
};
const BLOCK = { state: 'ok', items: [ITEM], lead: '🆕', seen_label: '✓', seen_title: 'served-seen-title' };

describe('parseGgwNewPot', () => {
  it('keeps served strings verbatim and numbers finite', () => {
    const b = parseGgwNewPot(BLOCK)!;
    expect(b.state).toBe('ok');
    expect(b.items).toEqual([ITEM]);
    expect(b.lead).toBe('🆕');
    expect(b.seen_title).toBe('served-seen-title');
  });
  it('NEGATIVE: junk → null', () => {
    for (const j of [null, undefined, 3, 'x', [], {}, { state: '' }, { state: 4 }]) expect(parseGgwNewPot(j)).toBeNull();
  });
  it('NEGATIVE: items without symbol or text are dropped; non-finite numbers → null', () => {
    const b = parseGgwNewPot({ ...BLOCK, items: [{ ...ITEM, symbol: '' }, { ...ITEM, text: null }, 'junk',
      { ...ITEM, symbol: 'NAN', trigger: NaN, stop: Infinity }] })!;
    expect(b.items.map((i) => i.symbol)).toEqual(['NAN']);
    expect(b.items[0].trigger).toBeNull();
    expect(b.items[0].stop).toBeNull();
  });
  it('aplus_rang is only true / false / null', () => {
    const vals = [true, false, null, 'true', 1, undefined].map(
      (v) => parseGgwNewPot({ ...BLOCK, items: [{ ...ITEM, aplus_rang: v }] })!.items[0].aplus_rang);
    expect(vals).toEqual([true, false, null, null, null, null]);
  });
  it('the unreadable block keeps its served text and no items', () => {
    expect(parseGgwNewPot({ state: 'unreadable', text: 'served-fault', items: [] })).toMatchObject(
      { state: 'unreadable', text: 'served-fault', items: [] });
  });
});

describe('route, hide key, shown, seated', () => {
  it('the ✓ route == backend API_NEWPOT_SEEN_PATH', () => {
    expect(ggwNewPotSeenPath('VESI')).toBe('/chart-maps/gajjala-watch/new/VESI/seen');
    expect(ggwNewPotSeenPath(' BRK.B ')).toBe('/chart-maps/gajjala-watch/new/BRK.B/seen');
  });
  it('[C7] the 🧠 chip and the later 🎯 chip of the same name carry different hide keys', () => {
    const live = ggwNewPotHideKey({ symbol: 'vesi', broke_et: null });
    const broke = ggwNewPotHideKey({ symbol: 'VESI', broke_et: '16:56' });
    expect(live).toBe('VESI|');
    expect(broke).toBe('VESI|16:56');
    expect(live).not.toBe(broke);
    expect(ggwNewPotHideKey({ symbol: 'BRK.B', broke_et: null })).toBe(ggwNewPotHideKey({ symbol: 'brk-b', broke_et: null }));
  });
  it('shown drops hidden keys; NEGATIVE an unreadable / null block shows nothing', () => {
    const b = parseGgwNewPot({ ...BLOCK, items: [ITEM, { ...ITEM, symbol: 'AAA' }] })!;
    expect(ggwNewPotShown(b, new Set(['VESI|'])).map((i) => i.symbol)).toEqual(['AAA']);
    expect(ggwNewPotShown(b, new Set(['VESI|16:56'])).map((i) => i.symbol)).toEqual(['VESI', 'AAA']);
    expect(ggwNewPotShown(parseGgwNewPot({ state: 'unreadable', text: 'x' }), new Set())).toEqual([]);
    expect(ggwNewPotShown(null, new Set())).toEqual([]);
  });
  it('seated uses fold equality', () => {
    expect(ggwNewPotSeated([{ symbol: 'BRK.B' }, { symbol: 'OMH' }], 'brk-b')).toEqual({ symbol: 'BRK.B' });
    expect(ggwNewPotSeated([{ symbol: 'OMH' }], 'VESI')).toBeNull();
  });
  it('the ✓ answer parser; NEGATIVE junk → null', () => {
    expect(parseGgwNewPotSeen({ state: 'seen', symbol: 'VESI', text: null })).toEqual({ state: 'seen', symbol: 'VESI', text: null });
    expect(parseGgwNewPotSeen({ state: 'error', symbol: 'VESI', text: 'served-err' })!.text).toBe('served-err');
    expect(parseGgwNewPotSeen({ detail: 'Not Found' })).toBeNull();
    expect(parseGgwNewPotSeen(null)).toBeNull();
  });
});

describe('parseGgw carries the block only when served', () => {
  const base = { state: 'ok', rows: [], info: { honesty: 'h' } };
  it('served → parsed block and info line', () => {
    const p = parseGgw({ ...base, newpot: BLOCK, info: { honesty: 'h', newpot_text: 'served-rule' } }) as GgwBoard;
    expect(p.newpot!.items[0].symbol).toBe('VESI');
    expect(p.info!.newpot_text).toBe('served-rule');
  });
  it('NEGATIVE: an older payload has no newpot / newpot_text key at all; junk → null', () => {
    const p = parseGgw(base) as GgwBoard;
    expect('newpot' in p).toBe(false);
    expect('newpot_text' in p.info!).toBe(false);
    expect((parseGgw({ ...base, newpot: 'junk' }) as GgwBoard).newpot).toBeNull();
  });
});

describe('review fix 2026-11-30 — the ✓ body names the chip; the strip visibility', () => {
  it('the ✓ body is the chip\'s own broke_et: null while live, the clock once broke', () => {
    expect(JSON.parse(ggwNewPotSeenBody(ITEM))).toEqual({ broke_et: null });
    expect(JSON.parse(ggwNewPotSeenBody({ ...ITEM, broke_et: '16:56' }))).toEqual({ broke_et: '16:56' });
  });
  it('NEGATIVE: the live chip\'s body never equals the broke chip\'s (the 10:40 race)', () => {
    expect(ggwNewPotSeenBody({ broke_et: null })).not.toBe(ggwNewPotSeenBody({ broke_et: '10:40' }));
    expect(Object.keys(JSON.parse(ggwNewPotSeenBody({ broke_et: undefined as unknown as null })))).toEqual(['broke_et']);
  });
  it('visible = at least one chip not ✓\'d, or the served unreadable line', () => {
    const b = parseGgwNewPot(BLOCK)!;
    expect(ggwNewPotVisible(b, new Set())).toBe(true);
    expect(ggwNewPotVisible({ ...b, state: 'unreadable', items: [], text: 'served-unreadable' }, new Set())).toBe(true);
  });
  it('NEGATIVE: no block, every chip ✓\'d, no items, an unreadable block with no words, another state → not visible', () => {
    const b = parseGgwNewPot(BLOCK)!;
    expect(ggwNewPotVisible(null, new Set())).toBe(false);
    expect(ggwNewPotVisible(undefined, new Set())).toBe(false);
    expect(ggwNewPotVisible(b, new Set([ggwNewPotHideKey(ITEM)]))).toBe(false);
    expect(ggwNewPotVisible({ ...b, items: [] }, new Set())).toBe(false);
    expect(ggwNewPotVisible({ ...b, state: 'unreadable', text: null }, new Set())).toBe(false);
    expect(ggwNewPotVisible({ ...b, state: 'off' }, new Set())).toBe(false);
  });
});
