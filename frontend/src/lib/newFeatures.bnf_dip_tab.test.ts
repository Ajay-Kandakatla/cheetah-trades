// ✨ 🇯🇵 BNF 25-day dip tab (Ajay 2026-12-10, spec bnftab §4.4 main-session). Listed once, directly above the 12-09 🩳
// Oversold entry; his words verbatim; the 🚩 band entries read the constants.py value. The 🚩 floor ✨ itself shipped
// separately (c6450bee) and is pinned by contracts.mjs. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const FLOOR = 'gajjala-scan-floor-50c-2026-12-10';
const TAB = 'bnf-dip-tab-2026-12-10';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = (id: string) => NEW_FEATURES.find((f) => f.id === id)!;
const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };

async function constantsPy(): Promise<string> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  return fs.readFileSync(path.resolve(here, '../../../backend/chart_maps/gajjala/constants.py'), 'utf8');
}
const num = (src: string, name: string): number => {
  const m = new RegExp(`^${name} = ([0-9_.]+)`, 'm').exec(src);
  if (!m) throw new Error(`constants.py lost ${name}`);
  return Number(m[1].replace(/_/g, ''));
};

describe('✨ the BNF entry — placement (the 🚩 floor ✨ landed separately in c6450bee, its own place)', () => {
  it('listed once, dated 2026-12-10, directly above the 12-09 🩳 Oversold entry; the floor ✨ listed once; NEW_FEATURES[102] unchanged', () => {
    expect(ids.filter((x) => x === TAB).length).toBe(1);
    expect(ids.filter((x) => x === FLOOR).length).toBe(1);
    expect(ids.indexOf('oversold-short-interest-2026-12-09')).toBe(ids.indexOf(TAB) + 1);
    expect(ids.indexOf(TAB)).toBeGreaterThan(102);
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    expect(entry(TAB).addedAt).toBe('2026-12-10');
    expect(isRecent(entry(TAB).addedAt, new Date('2026-12-11T12:00:00'))).toBe(true);
  });
});

describe('✨ 🚩 bands print the constants.py floor', () => {
  it('the 🚩 tab ✨ and the 🏆 Past winners ✨ print $0.50–$100 — NEGATIVE: neither keeps $0.10–$100', async () => {
    const src = await constantsPy();
    const band = `$${num(src, 'SCAN_MIN_PRICE').toFixed(2)}–$${num(src, 'SCAN_MAX_PRICE')}`;
    const gg = entry('chart-maps-gajjala-2026-10-13').label;
    expect(gg).toContain(band);
    expect(gg).not.toContain('$0.10–$100');
    const pw = NEW_FEATURES.filter((f) => f.label.includes('Past winners lists every stock'));
    expect(pw.length).toBe(1);
    expect(pw[0].label).toContain(`(1M+ volume, ${band} — Gajjala’s scanner floors)`);
    expect(pw[0].label).not.toContain('$0.10–$100');
  });
});

describe('✨ 🇯🇵 BNF 25-day dip tab', () => {
  it('routes to the tab and quotes both asks verbatim; says LEAD, not proven, outside Gajjala, display only', () => {
    const t = entry(TAB);
    expect(t.route).toBe('/chart-maps?tab=bnf_dip');
    expect(t.label).toContain('“can you back test this strategey”');
    expect(t.label).toContain('“Creat a new tab for BNF\'s strategy”');
    for (const w of ['LEAD, not proven', 'most trades lose', 'a few big winners carry it', "today's names only",
      "Outside Gajjala's playbook", 'Display only', 'Cheetah defaults', 'Not advice', 'Signal close'.toLowerCase()]) {
      expect(t.label).toContain(w);
    }
  });
  it('NEGATIVE: no typed measured figure or rule cut (they are served), never edge / b-word / will / predict, no straight double quote', () => {
    const l = entry(TAB).label;
    for (const n of ['3.06', '238', '1.94', '1.76', '5.73', '8.22', '2,096', '2096', '20%', '2×', '50%', '34%', '63%']) {
      expect(l, n).not.toContain(n);
    }
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/bounc|rebound|poised|predict|expected to|likely to|will reverse/i);
    expect(l).not.toContain('"');
  });
});
