import { describe, expect, it } from 'vitest';
import {
  LUK_CHIP_KEYS, LUK_SIDE_PARAM, LUK_SPAN_PARAM, lukIsShort, lukLiveLevels, lukNewLiveEnds, lukQuery, lukSplitLive,
  type LukTile,
} from './luk';
import { LUK_OWN_PARAMS, TAB_META, tabSearch, type CmTab } from './chartMaps';

/* 🥇 ↓ Luk shorts — the FE plumbing (2026-12-22, luk shorts spec §3.8 / WP G-frontend). Ajay, verbatim: "Luk has a new
 * video now can you check if he has any new fórmulas or updates and update our tab please i think he is also shorting
 * stocks now not just bullish"; his answers: "Build the short section, display only? [yes]" and "When does a short count
 * as closed on 🏁? … [close above the 9]".
 * What is pinned: the 🏁 side param name, lukQuery sends `side` only when non-empty, lukIsShort reads the SERVED side
 * key, the eight new chip keys print after the old eight, the side param never crosses tabs, the blurb's product
 * sentence. NEGATIVES: an empty side is byte-identical to today's query; a short tile never levels or latches the live
 * poll; the Luk FE files type no short word (every one is served). */

const sw = (q: string, t: CmTab) => new URLSearchParams(tabSearch(new URLSearchParams(q), t));

const SHORT: LukTile = {
  symbol: 'SSS', setup: 'pullback_short', state: 'aplus', state_label: 'served short A+ label',
  side: 'short', side_text: 'served side pill', setup_label: 'served setup label',
  trigger: 12.4, stop: 12.9, live_level: null, live_fold: null, ended: false,
};
const LONG: LukTile = {
  symbol: 'AAA', setup: 'pullback_reversal', state: 'aplus', state_label: 'served long A+ label',
  trigger: 12.4, stop: 11.98, live_level: { trigger: 12.4, stop: 11.98, tf: '5m' },
  live_fold: { kind: 'stop', session: '2026-12-22', until_epoch: 2_000_000_000, text: 'served fold text' },
};

describe('LUK_SIDE_PARAM + lukQuery', () => {
  it('the 🏁 side param is "side" (== backend served_block side_param), named like LUK_SPAN_PARAM', () => {
    expect(LUK_SIDE_PARAM).toBe('side');
    expect(LUK_SPAN_PARAM).toBe('span');
  });
  it('lukQuery sends side after sub / span / focus when it is non-empty', () => {
    expect(lukQuery({ sub: 'track_record', span: '5d', side: 'short' })).toBe('sub=track_record&span=5d&side=short');
    expect(lukQuery({ sub: 'track_record', side: ' long ' })).toBe('sub=track_record&side=long');
  });
  it('NEGATIVE: an empty / blank / null / absent side is byte-identical to today\'s query', () => {
    const today = lukQuery({ sub: 'track_record', span: '5d', focus: 'AAPL' });
    expect(today).toBe('sub=track_record&span=5d&focus=AAPL');
    for (const side of ['', '   ', null, undefined]) {
      expect(lukQuery({ sub: 'track_record', span: '5d', focus: 'AAPL', side })).toBe(today);
    }
    expect(lukQuery({ side: '' })).toBe('');
  });
});

describe('lukIsShort — the served side key, never a word', () => {
  it('true only on a served side "short"', () => {
    expect(lukIsShort(SHORT)).toBe(true);
  });
  it('NEGATIVE: long / absent / null / other spellings are long cards', () => {
    for (const side of ['long', '', null, undefined, 'SHORT', ' short', 'shorts', 'all']) {
      expect(lukIsShort({ side } as LukTile), String(side)).toBe(false);
    }
    expect(lukIsShort(LONG)).toBe(false);
    expect(lukIsShort(null)).toBe(false);
    expect(lukIsShort(undefined)).toBe(false);
  });
});

describe('LUK_CHIP_KEYS — the 2026-12-22 keys', () => {
  const OLD = ['tier_text', 'adr_text', 'cap_text', 'small_cap_text', 'confluence_text', 'flush_text', 'window_text', 'screens_text'];
  const NEW = ['px_vol_text', 'gap_text', 'ext_text', 'fb9_text', 'parabolic_text', 'rally_text', 'vehicle_text', 'inverse_text'];
  it('the old eight keep their order and come first; the eight new keys follow, inverse_text included', () => {
    expect(LUK_CHIP_KEYS.slice(0, 8)).toEqual(OLD);
    expect(LUK_CHIP_KEYS.slice(8)).toEqual(NEW);
  });
  it('NEGATIVE: no key twice', () => {
    expect(new Set(LUK_CHIP_KEYS).size).toBe(LUK_CHIP_KEYS.length);
  });
});

describe('a short tile and the live poll (it serves no live_level and no live_fold)', () => {
  it('NEGATIVE: a short tile contributes nothing to lukLiveLevels; the long tile beside it still does', () => {
    expect(lukLiveLevels([SHORT])).toEqual({});
    expect(lukLiveLevels([SHORT, LONG])).toEqual({ AAA: LONG.live_level });
  });
  it('NEGATIVE: a live answer whose vs matches never latches a short tile; the long tile beside it is latched', () => {
    const vs = { kind: 'stop', text: 'served vs text' };
    const answer = { session: '2026-12-22', as_of_epoch: 1_900_000_000, quotes: { SSS: { vs }, AAA: { vs } } } as any;
    const add = lukNewLiveEnds([SHORT, LONG], answer, {});
    expect(add).not.toBeNull();
    expect(Object.keys(add!)).toEqual(['AAA|pullback_reversal|11.98']);
    expect(lukNewLiveEnds([SHORT], answer, {})).toBeNull();
    const split = lukSplitLive([SHORT, LONG], add!);
    expect(split.live.map((t) => t.symbol)).toEqual(['SSS']);
    expect(split.ended.map((t) => t.symbol)).toEqual(['AAA']);
  });
});

describe('chartMaps — the side param never crosses tabs; the blurb', () => {
  it('LUK_OWN_PARAMS carries LUK_SIDE_PARAM', () => {
    expect(LUK_OWN_PARAMS).toContain(LUK_SIDE_PARAM);
  });
  it('NEGATIVE: luk → zones drops side; zones → luk drops a stray side; other params ride', () => {
    const a = sw('tab=luk&sub=track_record&side=short&universe=full', 'zones');
    expect(a.has('side')).toBe(false);
    expect(a.get('universe')).toBe('full');
    const b = sw('tab=zones&side=short', 'luk');
    expect(b.get('tab')).toBe('luk');
    expect(b.has('side')).toBe(false);
  });
  it('a click on luk itself keeps side', () => {
    expect(sw('tab=luk&sub=track_record&side=short', 'luk').get('side')).toBe('short');
  });
  it('the blurb says he sells no product; NEGATIVE: "sells nothing" is gone', () => {
    expect(TAB_META.luk.blurb).toContain('He sells no product;');
    expect(TAB_META.luk.blurb).not.toMatch(/sells nothing/i);
  });
});

/* tsc-safe source read (no node types in the app tsconfig). */
async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (x: string) => x.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/[^\n]*$/gm, '').replace(/\{\/\*[\s\S]*?\*\/\}/g, '');
/** Every string literal of a source (imports dropped): '…', "…" and the text parts of `…`. */
function literals(src: string): string[] {
  const body = noComments(src).split('\n').filter((l) => !/^\s*import\s/.test(l) && !/^\s*\}\s*from\s/.test(l)).join('\n');
  const out: string[] = [];
  for (const m of body.matchAll(/'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`/g)) out.push(m[1] ?? m[2] ?? m[3] ?? '');
  return out;
}
const SHORT_WORD = /\b(?:short|shorts|shorted|long|cover|covered|inverse|parabolic|pullback short|breakdown|broke down)\b|[↓↑]/i;

describe('NEGATIVE: the Luk FE files type no short word (every one is served)', () => {
  for (const f of ['src/lib/luk.ts', 'src/components/LukBoard.tsx', 'src/components/LukCard.tsx', 'src/components/LukTrackRecord.tsx']) {
    it(f, async () => {
      const bad = literals(await readSource(f))
        // a CSS class name (luk-card-short) is not a word on screen
        .map((s) => s.replace(/\bluk-[a-z0-9-]+/g, ''))
        .filter((s) => SHORT_WORD.test(s))
        // a served side KEY compared (luk.ts lukIsShort) and the house 🩳 chip KEY (LukCard LUK_OUTER_CHIPS) are not words
        .filter((s) => !(s === 'short' && (f === 'src/lib/luk.ts' || f === 'src/components/LukCard.tsx')));
      expect(bad).toEqual([]);
    });
  }
  it('the one served-key comparison lives in lukIsShort only', async () => {
    const lib = noComments(await readSource('src/lib/luk.ts'));
    expect((lib.match(/'short'/g) || []).length).toBe(1);
    expect(lib).toMatch(/export function lukIsShort\([^)]*\): boolean \{\s*return t\?\.side === 'short';\s*\}/);
  });
  it('LukCard\'s one \'short\' is the house 🩳 chip key of LUK_OUTER_CHIPS', async () => {
    const card = noComments(await readSource('src/components/LukCard.tsx'));
    expect((card.match(/'short'/g) || []).length).toBe(1);
    expect(card).toMatch(/LUK_OUTER_CHIPS: ReadonlyArray<OuterChip> = \['growth', 'short', 'explosive', 'enterable', 'analyst'\];/);
  });
});
