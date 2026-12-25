/* 📐 SEPA Short Term — source pins (spec sepa_short_term v2.1 §4 parity, §5.4, §7 WP-5). Negative cases marked N.
 *  1. N: the new frontend files hold none of the rule numbers (every number is served by rules.py);
 *  2. N: no order / alert / watchlist control, no b-word, no write verb in the reads; the only ticker-page route is
 *     `sstDetailHref` (the strict list's `/sepa/:symbol` detail, his ask 2026-12-24), never the `/sepa/candidate` API;
 *  3. /sepa: SepaPage = the switch over the untouched strict page; the deal chip is one prop on the three card mounts;
 *  4. the card takes the chip before `chart = false, onSelect` (the 📈 pin) and renders it once;
 *  5. the ✨ entries quote his words. */
import { describe, expect, it } from 'vitest';

async function readSrc(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const stripComments = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');

const NEW_FILES = ['src/lib/sepaShortTerm.ts', 'src/hooks/useSepaShortTerm.ts', 'src/components/SepaShortTerm.tsx',
  'src/components/SstRulesPanel.tsx', 'src/components/BrokenTrendSection.tsx'];

describe('📐 SEPA Short Term — source', () => {
  it('N: no rule number in the new frontend files', async () => {
    // The rule numbers of rules.py that a screen could be tempted to type: RS 70, the 3% / 5% / 10% / 20–25% cuts,
    // 0.33R / 0.10R, 1.5× volume, the 35 / 50 / 150 / 200 / 221-session averages and windows, $20M.
    const bad = /(?<![\w.$-])(70|0\.33|0\.10?|1\.5|35|50|150|200|221|40|25|31|71)(?![\w.%])|(?<![\w.])(3|5|10|20|25)\s*%|20\s*M\b|20_?000_?000/;
    for (const f of NEW_FILES) {
      const code = stripComments(await readSrc(f));
      const lines = code.split('\n');
      lines.forEach((ln, i) => {
        expect(`${f}:${i + 1}: ${ln.match(bad)?.[0] ?? ''}`).toBe(`${f}:${i + 1}: `);
      });
    }
  });
  it('N: one ticker route (the detail page), no order / alert / watchlist control, no b-word, reads only', async () => {
    for (const f of NEW_FILES) {
      const src = await readSrc(f);
      const code = stripComments(src);
      expect(code).not.toMatch(/to=\{?[`'"]\/sepa\/|href=\{?[`'"]\/sepa\/|\/sepa\/candidate/);
      const routes = code.match(/[`'"]\/sepa\/\$\{/g) ?? [];
      expect([f, routes.length]).toEqual([f, f === 'src/lib/sepaShortTerm.ts' ? 1 : 0]);
      expect(code).not.toMatch(/WatchlistButton|PriceAlert|AlertButton|placeOrder|\/orders|\/trading|\/alerts/);
      expect(src).not.toMatch(/b[o]unc/i);
      expect(code).not.toMatch(/method:\s*['"](POST|PUT|PATCH|DELETE)/i);
    }
    const hook = stripComments(await readSrc('src/hooks/useSepaShortTerm.ts'));
    const urls = hook.match(/SST_[A-Z_]*PATH/g) ?? [];
    expect(new Set(urls)).toEqual(new Set(['SST_DEALS_PATH', 'SST_PATH', 'SST_RULES_PATH']));
  });
  it('/sepa: the switch sits over the untouched strict page; the deal chip is one prop on all three card mounts', async () => {
    const src = await readSrc('src/pages/Sepa.tsx');
    expect(src).toMatch(/export function SepaPage\(\) \{\n {2}return <SepaViewGate strict=\{<SepaStrictPage \/>\} \/>;\n\}/);
    expect(src).toContain("import { SepaViewGate } from '../components/SepaShortTerm';");
    expect(src.split('const sstDeals = useSstDeals();').length - 1).toBe(1);
    expect(src.split('dealChip={sstDeals.get(').length - 1).toBe(3);
    expect(src).not.toMatch(/sstDeals\.(forEach|size|keys|values|entries)|filter\([^)]*sstDeals|sort\([^)]*sstDeals/);
  });
  it('the card takes the chip ahead of the 📈 pin and renders it once', async () => {
    const src = await readSrc('src/components/SepaCandidateCard.tsx');
    expect(src).toMatch(/stageTurnTag = false, dealChip, chart = false, onSelect \}: Props\)/);
    expect(src.split('data-testid="sst-deal-chip"').length - 1).toBe(1);
  });
  it('the ✨ entry quotes his words and routes to the view', async () => {
    const nf = await readSrc('src/lib/newFeatures.ts');
    const at = nf.indexOf("id: 'sepa-short-term-2026-12-24'");
    expect(at).toBeGreaterThan(0);
    const e = nf.slice(at, nf.indexOf('\n  },', at));
    for (const w of ['“power plays and cheats are what I am looking for”',
      '“I would look for tighter contractions on monthly time frame or 5 week time frame honestly”',
      '“Show cheats in corrections as Watch only.”', '“A reclaim by itself is not a setup.”',
      "route: '/sepa?view=short_term'", "addedAt: '2026-12-24'", 'UNMEASURED', 'Not advice.']) expect(e).toContain(w);
    expect(e).not.toMatch(/b[o]unc|\bedges?\b/i);
  });
  it('the ticker-detail ✨ entry quotes his words, routes to the view and promises no new page', async () => {
    const nf = await readSrc('src/lib/newFeatures.ts');
    const at = nf.indexOf("id: 'sepa-short-term-ticker-detail-2026-12-24'");
    expect(at).toBeGreaterThan(0);
    const e = nf.slice(at, nf.indexOf('\n  },', at));
    for (const w of ['“for short term tab can you add SEPA detail navigation for the tickers please”',
      "route: '/sepa?view=short_term'", "addedAt: '2026-12-24'", 'Not advice.']) expect(e).toContain(w);
    expect(e).not.toMatch(/b[o]unc|\bedges?\b/i);
    expect(nf.indexOf("id: 'sepa-short-term-ticker-detail-2026-12-24'")).toBeGreaterThan(nf.indexOf("id: 'sepa-short-term-2026-12-24'"));
    expect(nf.indexOf("id: 'sepa-short-term-ticker-detail-2026-12-24'")).toBeLessThan(nf.indexOf("id: 'sepa-big-winners-2026-12-18'"));
  });
});
