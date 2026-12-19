import { describe, it, expect } from 'vitest';

/* 📈 1-year chart on the SEPA cards (Ajay 2026-12-18) — source pins.
 *   2. Sepa.tsx holds the 📈 Charts button with aria-pressed and imports the
 *      toggle helpers, feature id and past-scan title from lib/sepaCardChart;
 *   3. the exact guarded prop `chart={chartsOn && !historicalDate}` on all
 *      three card mounts (same count as stageTurnTag), no other chart=;
 *   5. NEG: Kell / TopConfluence / CrossJunctions exist, mount the card, and
 *      never pass chart;
 *   6. NEG: the button is disabled on a past scan with CHARTS_PAST_SCAN_TITLE;
 *      the unguarded `chart={chartsOn}` appears nowhere;
 *   9. NEG: no raw React.lazy in the two edited files; no "bounc" in the
 *      button's text or titles. */

async function readSrc(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}

async function exists(rel: string): Promise<boolean> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.existsSync(`${root}/${rel}`);
}

/** Every `<SepaCandidateCard …>` opening tag, brace-aware so a JSX prop value
 *  like `setupOverlay={<X a={b} />}` does not end the tag early. */
function cardMounts(src: string): string[] {
  const out: string[] = [];
  const re = /<SepaCandidateCard\b/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(src))) {
    let depth = 0;
    let i = m.index + m[0].length;
    for (; i < src.length; i++) {
      const ch = src[i];
      if (ch === '{') depth++;
      else if (ch === '}') depth--;
      else if (depth === 0 && ch === '>') { i++; break; }
    }
    out.push(src.slice(m.index, i));
  }
  return out;
}

const GUARDED = 'chart={chartsOn && !historicalDate}';

describe('📈 card charts — Sepa.tsx source', () => {
  it('holds the 📈 Charts button with aria-pressed and imports the helpers', async () => {
    const src = await readSrc('src/pages/Sepa.tsx');
    expect(src).toContain('📈 Charts');
    expect(src).toContain('aria-pressed={chartsOn}');
    const imp = src.match(/import\s*\{([^}]*)\}\s*from\s*'\.\.\/lib\/sepaCardChart';/);
    expect(imp).toBeTruthy();
    for (const name of ['loadChartsOn', 'saveChartsOn', 'SEPA_CARD_CHARTS_FEATURE_ID', 'CHARTS_PAST_SCAN_TITLE']) {
      expect(imp![1]).toMatch(new RegExp(`\\b${name}\\b`));
    }
    expect(src).toContain('useState(loadChartsOn)');
    expect(src).toMatch(/saveChartsOn\(next\)/);
    expect(src).toContain('<NewBadge id={SEPA_CARD_CHARTS_FEATURE_ID}');
  });

  it('passes the guarded chart prop on all three card mounts and no other chart=', async () => {
    const src = await readSrc('src/pages/Sepa.tsx');
    const mounts = cardMounts(src);
    expect(mounts.length).toBe(3);
    const withTag = mounts.filter(t => /\bstageTurnTag\b/.test(t)).length;
    const withChart = mounts.filter(t => t.includes(GUARDED)).length;
    expect(withChart).toBe(3);
    expect(withChart).toBe(withTag);
    expect(src.split(GUARDED).length - 1).toBe(3);
    for (const t of mounts) {
      expect((t.match(/\bchart=/g) || []).length).toBe(1);
    }
  });

  it('NEG: the unguarded chart={chartsOn} appears nowhere; the button is disabled on a past scan', async () => {
    const src = await readSrc('src/pages/Sepa.tsx');
    expect(src).not.toMatch(/chart=\{\s*chartsOn\s*\}/);
    const start = src.indexOf('aria-pressed={chartsOn}');
    const end = src.indexOf('📈 Charts', start);
    expect(start).toBeGreaterThan(0);
    expect(end).toBeGreaterThan(start);
    const btn = src.slice(src.lastIndexOf('<button', start), end + '📈 Charts'.length);
    expect(btn).toContain('disabled={!!historicalDate}');
    expect(btn).toMatch(/historicalDate\s*\?\s*CHARTS_PAST_SCAN_TITLE/);
    expect(btn).toContain('Hide the 1-year chart on every card');
    expect(btn).toContain('Show a 1-year chart on every card');
    expect(btn).not.toMatch(/bounc/i);
  });

  it('NEG: no raw React.lazy in Sepa.tsx or SepaCandidateCard.tsx', async () => {
    for (const rel of ['src/pages/Sepa.tsx', 'src/components/SepaCandidateCard.tsx']) {
      const src = await readSrc(rel);
      expect(src).not.toMatch(/React\.lazy\s*\(/);
      expect(src).not.toMatch(/(^|[^\w.])lazy\s*\(/m);
    }
  });

  it('the card renders the slot only behind the chart prop, default false', async () => {
    const src = await readSrc('src/components/SepaCandidateCard.tsx');
    expect(src).toContain("import { SepaCardChartSlot } from './SepaCardChartSlot';");
    expect(src).toMatch(/chart = false, onSelect \}: Props\)/);
    expect(src).toContain('{chart && <SepaCardChartSlot row={row} />}');
    expect(src.split('<SepaCardChartSlot').length - 1).toBe(1);
  });
});

describe('📈 card charts — other card consumers never pass chart (negative)', () => {
  for (const rel of ['src/pages/Kell.tsx', 'src/components/TopConfluence.tsx', 'src/components/CrossJunctions.tsx']) {
    it(`${rel} exists, mounts the card, and passes no chart`, async () => {
      expect(await exists(rel)).toBe(true);
      const src = await readSrc(rel);
      const mounts = cardMounts(src);
      expect(mounts.length).toBeGreaterThan(0);
      for (const t of mounts) expect(t).not.toMatch(/\bchart\b/);
      expect(src).not.toContain('chartsOn');
    });
  }
});
