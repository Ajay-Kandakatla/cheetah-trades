// ✨ 🅰️ Gajjala's A+ page + 🅿️ on 🩳 / 🅰️ with the # (Ajay 2026-12-13, spec ptag rev 2 §4.6 main-session). Both listed
// once, the 🅰️ entry directly above the 🅿️ entry, both directly above the 📊 12-10 entry (no index pin moves); his
// words verbatim; the window number = gajjala_watch/constants.RUNNERS_KEEP_SESSIONS (read, never retyped here);
// the "#" counts from serve.COUNT_FROM. NEGATIVES below.
import { describe, expect, it } from 'vitest';
import { NEW_FEATURES, isRecent } from './newFeatures';

const PAGE = 'gajjala-aplus-page-2026-12-13';
const PTAG = 'gg-ptag-si-aplus-count-2026-12-13';
const ids = NEW_FEATURES.map((f) => f.id);
const entry = (id: string) => NEW_FEATURES.find((f) => f.id === id)!;
const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };

async function backend(rel: string): Promise<string> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const here = path.dirname(url.fileURLToPath(import.meta.url));
  return fs.readFileSync(path.resolve(here, '../../../backend', rel), 'utf8');
}
const num = (src: string, name: string): number => {
  const m = new RegExp(`^${name} = ([0-9_.]+)`, 'm').exec(src);
  if (!m) throw new Error(`lost ${name}`);
  return Number(m[1].replace(/_/g, ''));
};

describe('✨ placement', () => {
  it('each listed once, dated 2026-12-13, 🅰️ right above 🅿️, both right above the 📊 12-10 entry; no index pin moves', () => {
    expect(ids.filter((x) => x === PAGE)).toHaveLength(1);
    expect(ids.filter((x) => x === PTAG)).toHaveLength(1);
    expect(ids.indexOf(PTAG)).toBe(ids.indexOf(PAGE) + 1);
    expect(ids.indexOf('tv-volume-profile-room-2026-12-10')).toBe(ids.indexOf(PTAG) + 1);
    expect(NEW_FEATURES[0].id).toBe('gajjala-clean-alerts-2026-11-24');
    expect(NEW_FEATURES[102].id).toBe('chart-maps-gajjala-track-record-tape-2026-10-29');
    for (const id of [PAGE, PTAG]) {
      expect(entry(id).addedAt).toBe('2026-12-13');
      expect(entry(id).route).toBe('/chart-maps?tab=gajjala_aplus');
      expect(isRecent(entry(id).addedAt, new Date('2026-12-14T12:00:00'))).toBe(true);
    }
  });
});

describe('✨ 🅰️ the page', () => {
  it('quotes both of his lines verbatim and says what the page is', async () => {
    const l = entry(PAGE).label;
    expect(l).toContain('“Can you add an A+ page in Gajjalas like SI..”');
    expect(l).toContain('“Next to Gajjala\'s watch gajjala A+ and need to sort it by activity again on previous day..”');
    for (const w of ["right after 👀 Gajjala's Watch", 'All cards by default', 'relative volume', 'no read that day goes last',
      '🚫 names last', 'never dropped', 'ⓘ fold', 'Shown to you only', 'no alert, no gate, no lane, no order', 'UNMEASURED',
      'Not advice']) expect(l, w).toContain(w);
    const keep = num(await backend('chart_maps/gajjala_watch/constants.py'), 'RUNNERS_KEEP_SESSIONS');
    expect(l).toContain(`last ${keep} market sessions`);
  });
});

describe('✨ 🅿️ on 🩳 / 🅰️ + the #', () => {
  it('quotes him verbatim; "#" not "×"; counts every printed session; INFO ONLY; the study is named as separate', async () => {
    const l = entry(PTAG).label;
    expect(l).toContain('“Add P tag to SI and Past A+ too..”');
    expect(l).toContain('“Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list for quite sometime I entered and exited that trade butit made good money at the end”');
    for (const w of ['🩳 High SI names', 'nothing new is fetched', '“🅿️ 42% #3”', 'whatever its size', 'sessions on file',
      'not on file', 'Shown to you only', 'changes no list, sort, alert or trade', 'UNMEASURED', 'separate study',
      'Not advice']) expect(l, w).toContain(w);
    const keep = num(await backend('chart_maps/gajjala_watch/constants.py'), 'RUNNERS_KEEP_SESSIONS');
    expect(l).toContain(`more than one session of the last ${keep}`);
    expect(num(await backend('chart_maps/gg_tags/serve.py'), 'COUNT_FROM')).toBe(2);   // "more than one" = 2+
  });
});

describe('✨ NEGATIVES', () => {
  it('no typed measured figure or cut, no "×n" count, never edge / b-word / predict, no straight double quote, no e-mail', () => {
    for (const id of [PAGE, PTAG]) {
      const l = entry(id).label;
      for (const n of ['25%', '46.2', '11.7', '0.08', '73.96', '168.71', '+28', '+15%', '30%']) expect(l, `${id} ${n}`).not.toContain(n);
      expect(l).not.toMatch(/#\d+ ×|×\d+\b(?!\.)/);                 // the count is "#n"; "×" stays the float multiple
      expect(l).not.toMatch(/\bedges?\b/i);
      expect(l).not.toMatch(/bounc|poised|predict|expected to|likely to|will run/i);
      expect(l).not.toContain('"');
      expect(l).not.toMatch(/[\w.+-]+@[\w-]+\.[a-z]{2,}/i);
    }
  });
  it('the page entry carries no 🅿️ word (the page itself is the other entry\'s job); the dense-head fix has no line', () => {
    expect(entry(PAGE).label).not.toContain('🅿');
    for (const id of [PAGE, PTAG]) expect(entry(id).label).not.toMatch(/one line|nowrap|dense/i);
  });
});
