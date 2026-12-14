import { describe, expect, it } from 'vitest';
import {
  CM_TABS, GAJJALA_OWN_PARAMS, GAJJALA_TABS, GG_FAMILY_TABS, GG_WIDE_TABS, SF_TAB, TAB_META, isBoardTab, isGgFamilyTab,
  isGgWideTab, isTvcTab, parseTab, tabSearch,
} from './chartMaps';
import { BURST_EXEMPT } from './momentumBurst';
import { GG_DEFAULT_SUB, GG_STOCKFESSOR_SUB, GG_SUBS, parseGgSub } from './gajjala';
import { EXTRA_ENTRIES } from './navSearch';

/* 🎓 2026-12-13 (spec stockfessor rev 5 §3.8, §4 shared) — Ajay: "https://www.youtube.com/watch?v=UuibHWRfdOw Can you build
 * this guys setup please.. call it stock fessor…" · "Ok for stock fessor do not go by Gajjala…" · "Look at his setup as a
 * standalone but tag the card with Stockfessor or something in A+ for me to distinguish". The tab: its slot right after 🥇
 * Luk (Q10 default), not a universe board, in the wide pages (layout only), its label from backend rules.SF_TAB_LABEL, his
 * asks verbatim in the blurb, its ⚡ exemption, its own border rule, its one search row. NEGATIVES: NOT in the Gajjala family
 * (🔴 outside GG, the 🥇 Luk rule, Q17); no TV-chart scope; GAJJALA_TABS stays the three; the 🚩 sub strip never offers it.
 * UNMEASURED. */

const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
async function backend(rel: string): Promise<string> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  return fs.readFileSync(path.resolve(here, '../../../backend', rel), 'utf8');
}
const str = (src: string, name: string): string => {
  const m = new RegExp(`^${name} = "([^"]*)"`, 'm').exec(src);
  if (!m) throw new Error(`lost ${name}`);
  return m[1];
};

describe('🎓 the tab', () => {
  it('in CM_TABS once, right after luk, right before doji_sweep; parseTab knows it; == backend SF_TAB / SF_SUB', async () => {
    expect(CM_TABS.filter((t) => t === 'stockfessor')).toHaveLength(1);
    const i = CM_TABS.indexOf('stockfessor');
    expect(CM_TABS[i - 1]).toBe('luk');
    expect(CM_TABS[i + 1]).toBe('doji_sweep');
    const src = await backend('chart_maps/stockfessor/rules.py');
    expect(SF_TAB).toBe(str(src, 'SF_TAB'));
    expect(GG_STOCKFESSOR_SUB).toBe(str(src, 'SF_SUB'));
    expect(parseTab('stockfessor')).toBe('stockfessor');
    expect(parseTab(' STOCKFESSOR ')).toBe('stockfessor');
  });

  it('NEGATIVE: near-miss spellings are not the tab', () => {
    for (const raw of ['stock_fessor', 'stock fessor', 'stockfesor', 'fessor', 'smallcapfessor']) {
      expect(parseTab(raw)).not.toBe('stockfessor');
    }
  });

  it('not a universe board; in the wide pages (layout only)', () => {
    expect(isBoardTab('stockfessor')).toBe(false);
    expect(GG_WIDE_TABS).toContain('stockfessor');
    expect(isGgWideTab('stockfessor')).toBe(true);
  });

  it('NEGATIVE: NOT in the Gajjala family (🔴 outside GG, like 🥇 Luk) and no TV-chart scope', () => {
    expect(GG_FAMILY_TABS).not.toContain('stockfessor');
    expect(isGgFamilyTab('stockfessor')).toBe(false);
    expect(isGgFamilyTab('luk')).toBe(false);
    expect(isTvcTab('stockfessor')).toBe(false);
    expect(isTvcTab('gajjala_aplus')).toBe(true);   // the 🅰️ page keeps its TV chart
  });

  it('TAB_META: the label == backend SF_TAB_LABEL; the blurb quotes his three asks; shadow, owner only, UNMEASURED', async () => {
    const m = TAB_META.stockfessor;
    const src = await backend('chart_maps/stockfessor/rules.py');
    expect(m.label).toBe(str(src, 'SF_TAB_LABEL'));
    expect(m.blurb).toContain('"https://www.youtube.com/watch?v=UuibHWRfdOw Can you build this guys setup please.. call it stock fessor he is very much like Gajjala but this what I am trying with my previous day A+ setups"');
    expect(m.blurb).toContain('"Ok for stock fessor do not go by Gajjala just list list any runners based on his starategy that kept 50% of the highs or something.."');
    expect(m.blurb).toContain('"Look at his setup as a standalone but tag the card with Stockfessor or something in A+ for me to distinguish"');
    for (const w of ['Shadow only', 'nothing rings your phone', 'Shown to the account owner only', 'UNMEASURED', 'Not advice']) {
      expect(m.blurb).toContain(w);
    }
  });

  it('NEGATIVE: the blurb types no rule number outside his quotes, never "bounce", never BUY, never a win rate', () => {
    const b = TAB_META.stockfessor.blurb;
    const outside = b.replace(/"[^"]*"/g, '').replace(/2026-12-13/g, '');
    expect(outside).not.toMatch(/\d/);
    expect(b.toLowerCase()).not.toContain('bounce');
    expect(b).not.toMatch(/\bBUY\b|92|win rate/i);
  });

  it('BURST_EXEMPT carries a reason; NEGATIVE: never the b-word', () => {
    expect(BURST_EXEMPT.stockfessor).toMatch(/served order/);
    expect(BURST_EXEMPT.stockfessor.toLowerCase()).not.toContain('bounce');
  });

  it('one search row to the tab; NEGATIVE: no gajjala / gg keyword (outside GG)', () => {
    const rows = EXTRA_ENTRIES.filter((e) => e.to === '/chart-maps?tab=stockfessor');
    expect(rows).toHaveLength(1);
    expect(rows[0].label).toBe('Chart Maps ▸ 🎓 Stock Fessor');
    expect(rows[0].keywords).toContain('stock fessor');
    expect(rows[0].keywords).not.toContain('gajjala');
    expect(rows[0].keywords).not.toContain('gg');
  });
});

describe('🎓 tabSearch — its own border rule (the 🅰️ precedent)', () => {
  const q = (s: string) => new URLSearchParams(s);
  it('crossing INTO stockfessor drops sub / tf / sort; out of it too', () => {
    const into = q(tabSearch(q('tab=gajjala&sub=high_si&tf=15m&sort=change&u=x'), 'stockfessor'));
    expect(into.get('tab')).toBe('stockfessor');
    for (const k of GAJJALA_OWN_PARAMS) expect(into.has(k)).toBe(false);
    expect(into.get('u')).toBe('x');
    const out = q(tabSearch(q('tab=stockfessor&tf=15m&sort=x'), 'zones'));
    for (const k of GAJJALA_OWN_PARAMS) expect(out.has(k)).toBe(false);
    const toAplus = q(tabSearch(q('tab=stockfessor&tf=15m'), 'gajjala_aplus'));
    expect(toAplus.has('tf')).toBe(false);
  });

  it('NEGATIVE: a click on the tab it is already on keeps them; two tabs outside the border keep tf', () => {
    const same = q(tabSearch(q('tab=stockfessor&tf=15m&sort=x'), 'stockfessor'));
    expect(same.get('tf')).toBe('15m');
    expect(same.get('sort')).toBe('x');
    expect(q(tabSearch(q('tab=zones&tf=15m'), 'deep_demand')).get('tf')).toBe('15m');
  });
});

describe('🎓 NEGATIVE — the 🚩 lists stay as they were', () => {
  it('GAJJALA_TABS is still exactly the three', () => {
    expect(GAJJALA_TABS).toEqual(['gajjala', 'gajjala_audited', 'gajjala_1m']);
  });

  it('the 🚩 sub strip has no stockfessor; parseGgSub("stockfessor") → the default sub', () => {
    expect(GG_SUBS.map((s) => s.key)).not.toContain('stockfessor');
    expect(parseGgSub('stockfessor')).toBe(GG_DEFAULT_SUB);
  });
});
