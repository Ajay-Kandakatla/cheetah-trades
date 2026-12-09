// ✨ 🩳 Short interest on 🪫 Oversold (Ajay 2026-12-09, spec ossi rev 2 §4 main-session). Listed once, directly above the
// 🪫 12-09 tab entry (which stays directly above the 📖 12-08 entry), his line verbatim; the tap's words equal the served
// si_view.label in the regenerated fixture; NEGATIVES below. Pinned by scripts/contracts.mjs
// ("🩳 Short interest on 🪫 Oversold (2026-12-09)").
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const ID = 'oversold-short-interest-2026-12-09';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = () => NEW_FEATURES.find((f) => f.id === ID)!;
const HIS = '“Now sort by most over sold with high short interest.”';
const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
async function servedLabel(): Promise<string> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  const file: string = path.resolve(here, '../../../backend/tests/fixtures/oversold_served_2026_12_09.json');
  return JSON.parse(fs.readFileSync(file, 'utf8')).si_view.label;
}
const BANNED = [
  'b' + 'ounce', 'squeeze', 'fake', 'rebound', 'will reverse', 'poised', 'expected to', 'likely to', 'potential to',
  "won't drop", 'predict',
];

describe('✨ 🩳 Short interest on 🪫 Oversold', () => {
  it('is listed once, dated 2026-12-09, routed to the tab, directly above the 🪫 12-09 tab entry', () => {
    expect(ids.filter((x) => x === ID).length).toBe(1);
    expect(entry().addedAt).toBe('2026-12-09');
    expect(entry().route).toBe('/chart-maps?tab=oversold');
    expect(ids.indexOf(ID)).toBe(ids.indexOf('oversold-tab-2026-12-09') - 1);
    expect(ids.indexOf('oversold-tab-2026-12-09')).toBe(ids.indexOf('orderflow-book-lean-2026-12-08') - 1);
    expect(isRecent(entry().addedAt, new Date('2026-12-10T12:00:00'))).toBe(true);
  });

  it('quotes him verbatim, carries the SERVED view label word for word, and says what it is', async () => {
    const l = entry().label;
    expect(l.startsWith('🩳 Short interest on 🪫 Oversold')).toBe(true);
    expect(l).toContain(HIS);
    const served = await servedLabel();
    expect(served).toBe('🩳 Oversold + SI ≥ 20% float');
    expect(l).toContain(served);
    for (const w of ['Short interest column', 'days to cover', 'FINRA settlement date', 'most oversold first',
      'left out and counted', 'marked ⚠', 'share count was never checked', "Outside Gajjala's playbook",
      'Display only', 'UNMEASURED', 'Not advice']) {
      expect(l).toContain(w);
    }
  });

  it('NEGATIVE: never edge / signal / buy / the b-word / squeeze, no e-mail, no straight double quote, ids unique', () => {
    const l = entry().label;
    expect(l).not.toMatch(/\bedges?\b/i);
    expect(l).not.toMatch(/\bsignals?\b/i);
    expect(l).not.toMatch(/\bbuy(ing|s)?\b/i);
    for (const w of BANNED) expect(l.toLowerCase()).not.toContain(w);
    expect(l).not.toMatch(/[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}/);
    expect(l).not.toContain('"');
    expect(new Set(ids).size).toBe(ids.length);
  });

  it('NEGATIVE: the cut appears only inside the served label (no second typed SI number in the text)', async () => {
    const rest = entry().label.replace(await servedLabel(), '');
    expect(rest).not.toMatch(/\d+(\.\d+)?\s*%/);
  });
});
