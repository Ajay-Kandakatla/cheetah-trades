/**
 * 📱 📑 VPA cheat sheet layout (2026-11-29, vpasheet spec §3.4 / C1, WP-fe). Ajay 2026-11-29, verbatim: "So on thie
 * table I wanna see what the Candle is like and volume is like". Every picture is drawn PIC_W 1120 px wide with letters
 * >= 48 px, so it must never show narrower than PIC_CSS_MIN 260 CSS px (letters >= 11 CSS px). jsdom has no layout, so
 * these are SOURCE guards on the sheet (the 📚 phone-test pattern) plus the tier MATH parsed from the real CSS:
 * (T2 − gap) / 2 >= 260 and (T3 − 2·gap) / Σfr × fr >= 260. NEGATIVES: mutated copies of the sheet fail each checker.
 */
import { describe, expect, it } from 'vitest';
import { MOBILE_MAX_WIDTH } from '../lib/useIsMobile';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const css = (): Promise<string> => readSource('src/styles/playbookVideos.css');

const PIC_CSS_MIN = 260;   // == build_cheatsheet.PIC_CSS_MIN (spec §2.3 C1)
const REM = 16;

// ── a tiny CSS reader: top-level rules and at-rule blocks (one level of nesting is all this sheet uses) ─────────────
type Node = { sel: string; body: string; kids: Node[] | null };
function parse(src: string): Node[] {
  const s = src.replace(/\/\*[\s\S]*?\*\//g, '');
  const out: Node[] = [];
  let i = 0;
  while (i < s.length) {
    const open = s.indexOf('{', i);
    if (open < 0) break;
    const sel = s.slice(i, open).trim();
    let depth = 1;
    let j = open + 1;
    while (j < s.length && depth > 0) { if (s[j] === '{') depth++; else if (s[j] === '}') depth--; j++; }
    const body = s.slice(open + 1, j - 1);
    out.push({ sel, body, kids: sel.startsWith('@') ? parse(body) : null });
    i = j;
  }
  return out;
}
const sels = (n: Node) => n.sel.split(',').map((x) => x.trim());
const has = (n: Node, sel: string) => n.kids === null && sels(n).includes(sel);
/** The declarations of every top-level rule (outside any at-rule) whose selector list holds `sel`, joined. */
function top(src: string, sel: string): string | null {
  const b = parse(src).filter((n) => has(n, sel)).map((n) => n.body);
  return b.length ? b.join(';') : null;
}
/** The LAST value of `prop` in a declaration block (the cascade winner inside one rule list). */
function decl(body: string | null, prop: string): string | null {
  if (!body) return null;
  const re = new RegExp(`(?:^|[;{\\s])${prop.replace(/-/g, '\\-')}\\s*:\\s*([^;]+)`, 'g');
  let v: string | null = null;
  for (const m of body.matchAll(re)) v = m[1].trim();
  return v;
}
/** Split a track list at top level: `minmax(7rem, 0.9fr) minmax(0, 2fr)` → two tracks. */
function tracks(v: string | null): string[] {
  if (!v) return [];
  const out: string[] = [];
  let depth = 0;
  let cur = '';
  for (const ch of v.trim()) {
    if (ch === '(') depth++;
    if (ch === ')') depth--;
    if (/\s/.test(ch) && depth === 0) { if (cur) out.push(cur); cur = ''; } else cur += ch;
  }
  if (cur) out.push(cur);
  return out;
}
const len = (x: string): number | null => {
  const m = /^(-?[\d.]+)(px|rem)?$/.exec(x.trim());
  if (!m) return null;
  return m[2] === 'rem' ? Number(m[1]) * REM : Number(m[1]);
};
/** A track as {min px, fr}: `minmax(7rem, 0.9fr)` → {112, 0.9}; `2fr` → {0, 2}; a fixed length → {px, 0}. */
function track(t: string): { min: number; fr: number } | null {
  const mm = /^minmax\(([^,]+),\s*([^)]+)\)$/.exec(t);
  const [lo, hi] = mm ? [mm[1].trim(), mm[2].trim()] : [t, t];
  const fr = /^([\d.]+)fr$/.exec(hi);
  if (fr) return { min: lo.endsWith('fr') ? 0 : (len(lo) ?? NaN), fr: Number(fr[1]) };
  const px = len(hi);
  return px == null ? null : { min: px, fr: 0 };
}
/** The column gap of a `gap: <row> <col>` / `gap: <both>` / `column-gap:` declaration, in px. */
function colGap(body: string | null): number {
  const cg = decl(body, 'column-gap');
  if (cg) return len(cg) ?? NaN;
  const g = tracks(decl(body, 'gap'));
  return g.length ? (len(g[g.length - 1]) ?? NaN) : 0;
}
/** The narrowest PICTURE column (every track after the text track) at container width W, honouring the text minimum. */
function narrowestPicture(W: number, ts: { min: number; fr: number }[], gap: number, firstIsText: boolean): number {
  const free = W - gap * (ts.length - 1);
  const pics = firstIsText ? ts.slice(1) : ts;
  const sumFr = ts.reduce((a, t) => a + t.fr, 0);
  let picFree = free * (pics.reduce((a, t) => a + t.fr, 0) / sumFr);
  if (firstIsText) {
    const textShare = free * (ts[0].fr / sumFr);
    if (textShare < ts[0].min) picFree = free - ts[0].min;                       // the text minimum eats picture width
  }
  const picFr = pics.reduce((a, t) => a + t.fr, 0);
  return Math.min(...pics.map((t) => (t.fr > 0 ? picFree * (t.fr / picFr) : t.min)));
}

/** C1 tiers: the base row is ONE column; exactly two `@container (min-width: Npx)` blocks set the row; the lower has two
 *  picture columns, the higher three columns (text | sketch | example); at each threshold every picture is >= min. */
function tiersOk(src: string, min = PIC_CSS_MIN): { ok: boolean; why: string; T2?: number; T3?: number; w2?: number; w3?: number } {
  const base = top(src, '.pbv-sheet-tr');
  const baseTracks = tracks(decl(base, 'grid-template-columns'));
  if (baseTracks.length !== 1 || baseTracks[0] !== 'minmax(0, 1fr)') return { ok: false, why: `base row is not one column: ${baseTracks.join(' ')}` };
  const gap = colGap(base);
  if (!Number.isFinite(gap)) return { ok: false, why: 'unreadable gap' };
  const blocks = parse(src).filter((n) => n.kids && /^@container\b/.test(n.sel) && n.kids.some((k) => has(k, '.pbv-sheet-tr')));
  if (blocks.length !== 2) return { ok: false, why: `expected two @container row blocks (found ${blocks.length})` };
  const tiers = blocks.map((b) => {
    const m = /^@container\s*\(min-width:\s*(\d+)px\)$/.exec(b.sel);
    const body = b.kids!.filter((k) => has(k, '.pbv-sheet-tr')).map((k) => k.body).join(';');
    return { T: m ? Number(m[1]) : NaN, ts: tracks(decl(body, 'grid-template-columns')).map(track) };
  });
  if (tiers.some((t) => !Number.isFinite(t.T))) return { ok: false, why: 'a @container block is not (min-width: Npx)' };
  if (tiers.some((t) => t.ts.some((x) => !x))) return { ok: false, why: 'an unreadable track' };
  const t2 = tiers.find((t) => t.ts.length === 2);
  const t3 = tiers.find((t) => t.ts.length === 3);
  if (!t2) return { ok: false, why: 'no two-column (sketch | example) tier' };
  if (!t3) return { ok: false, why: `no three-column tier (found ${tiers.map((t) => t.ts.length).join(', ')} columns)` };
  const w2 = narrowestPicture(t2.T, t2.ts as any, gap, false);
  const w3 = narrowestPicture(t3.T, t3.ts as any, gap, true);
  if (!(w2 >= min)) return { ok: false, why: `two-up pictures ${w2.toFixed(1)} px < ${min} at ${t2.T}`, T2: t2.T, T3: t3.T, w2, w3 };
  if (!(w3 >= min)) return { ok: false, why: `three-column pictures ${w3.toFixed(1)} px < ${min} at ${t3.T}`, T2: t2.T, T3: t3.T, w2, w3 };
  if (!(t3.T > t2.T)) return { ok: false, why: `the three-column tier (${t3.T}) must start above the two-up tier (${t2.T})`, T2: t2.T, T3: t3.T, w2, w3 };
  return { ok: true, why: '', T2: t2.T, T3: t3.T, w2, w3 };
}

/** The two-column stage lives ONLY inside `@media (min-width: 1280px)`; the base stage is one column. */
function stageOk(src: string): boolean {
  const base = tracks(decl(top(src, '.pbv-stage'), 'grid-template-columns'));
  if (base.length !== 1) return false;
  for (const n of parse(src)) {
    if (!n.kids) continue;
    for (const k of n.kids) {
      if (!has(k, '.pbv-stage')) continue;
      const cols = tracks(decl(k.body, 'grid-template-columns')).length;
      if (cols >= 2 && !/^@media\s*\(min-width:\s*1280px\)$/.test(n.sel)) return false;
    }
  }
  return parse(src).some((n) => n.kids && /^@media\s*\(min-width:\s*1280px\)$/.test(n.sel)
    && n.kids.some((k) => has(k, '.pbv-stage') && tracks(decl(k.body, 'grid-template-columns')).length === 2));
}

const fits = (d: string | null) => !!d && /min-width:\s*0/.test(d) && /max-width:\s*100%/.test(d);
const imgFits = (d: string | null) => !!d && /max-width:\s*100%/.test(d) && !/(^|[;\s])width:\s*\d+(\.\d+)?(px|rem)/.test(d);
const wraps = (d: string | null) => !!d && /white-space:\s*normal/.test(d) && /overflow-wrap:\s*anywhere/.test(d);
const CONTAINERS = ['.pbv-stage', '.pbv-sheet', '.pbv-sheet-tr', '.pbv-sheet-fig'];
const TEXT = ['.pbv-sheet-head', '.pbv-sheet-legend', '.pbv-sheet-text', '.pbv-sheet-sign', '.pbv-sheet-rule', '.pbv-sheet-page',
  '.pbv-sheet-cap', '.pbv-sheet-noex', '.pbv-sheet-toggle', '.pbv-sheet-whole', '.pbv-lightbox-cap'];
function wholeHiddenOnPhone(src: string): boolean {
  return parse(src).some((n) => n.kids && new RegExp(`^@media\\s*\\(max-width:\\s*${MOBILE_MAX_WIDTH}px\\)$`).test(n.sel)
    && n.kids.some((k) => has(k, '.pbv-sheet-whole') && decl(k.body, 'display') === 'none'));
}

describe('📑 C1 tier math (tiersOk)', () => {
  it('passes on the real sheet: (540 − 7.2) / 2 = 266 ≥ 260 and (680 − 14.4) / 4.9 × 2 = 272 ≥ 260', async () => {
    const r = tiersOk(await css());
    expect(r).toMatchObject({ ok: true, T2: 540, T3: 680 });
    expect(r.w2!).toBeCloseTo((540 - 7.2) / 2, 5);
    expect(r.w3!).toBeCloseTo(((680 - 14.4) / 4.9) * 2, 5);
    expect(r.w2!).toBeGreaterThanOrEqual(PIC_CSS_MIN);
    expect(r.w3!).toBeGreaterThanOrEqual(PIC_CSS_MIN);
  });
  it('the 680 block carries the pinned template; each @container threshold appears exactly once', async () => {
    const src = await css();
    expect(src.match(/@container \(min-width: 540px\)/g)).toHaveLength(1);
    expect(src.match(/@container \(min-width: 680px\)/g)).toHaveLength(1);
    expect(src).toMatch(/@container \(min-width: 680px\) \{[^}]*minmax\(7rem, 0\.9fr\) minmax\(0, 2fr\) minmax\(0, 2fr\)/);
  });
  it('NEGATIVE: base two columns fails', async () => {
    const bad = (await css()).replace(
      /(\n\.pbv-sheet-tr \{[^}]*grid-template-columns: )minmax\(0, 1fr\);/, '$1minmax(0, 1fr) minmax(0, 1fr);');
    expect(bad).not.toBe(await css());
    expect(tiersOk(bad)).toMatchObject({ ok: false });
  });
  it('NEGATIVE: three columns from 460 px (the old 5-column bug class) fails — ≤ 181 px pictures', async () => {
    const bad = (await css()).replace('@container (min-width: 680px)', '@container (min-width: 460px)');
    const r = tiersOk(bad);
    expect(r.ok).toBe(false);
    expect(r.why).toMatch(/^three-column pictures \d+\.\d px < 260 at 460$/);
    expect(r.w3!).toBeLessThanOrEqual(((460 - 14.4) / 4.9) * 2);              // 181.9 by the fr split; 166.8 once the 7rem text minimum bites
    expect(r.w3!).toBeCloseTo((460 - 14.4 - 7 * 16) / 2, 5);
  });
  it('NEGATIVE: a 5-column template fails; a two-up tier at 480 px fails; a wider gap at 540 fails', async () => {
    const src = await css();
    const five = src.replace('minmax(7rem, 0.9fr) minmax(0, 2fr) minmax(0, 2fr)', 'minmax(5rem, 1fr) minmax(0, 1fr) minmax(0, 1fr) minmax(0, 2fr) minmax(0, 1fr)');
    expect(tiersOk(five).ok).toBe(false);
    const t480 = src.replace('@container (min-width: 540px)', '@container (min-width: 480px)');
    expect(tiersOk(t480)).toMatchObject({ ok: false });
    const gap = src.replace(/(\n\.pbv-sheet-tr \{[^}]*gap: )0\.3rem 0\.45rem/, '$10.3rem 2rem');
    expect(gap).not.toBe(src);
    expect(tiersOk(gap).ok).toBe(false);
  });
  it('NEGATIVE: the text minimum is honoured — minmax(14rem, 0.9fr) starves the pictures at 680', async () => {
    const bad = (await css()).replace('minmax(7rem, 0.9fr)', 'minmax(14rem, 0.9fr)');
    expect(tiersOk(bad).ok).toBe(false);
  });
  it('NEGATIVE: a missing tier fails', async () => {
    const src = await css();
    const gone = src.replace(/@container \(min-width: 540px\) \{[\s\S]*?\n\}\n/, '');
    expect(gone).not.toBe(src);
    expect(tiersOk(gone).ok).toBe(false);
  });
});

describe('📑 phone source guards', () => {
  it('stage, sheet, row, figure: min-width 0 + max-width 100% — NEGATIVE: a row without them fails', async () => {
    const src = await css();
    for (const sel of CONTAINERS) expect([sel, fits(top(src, sel))]).toEqual([sel, true]);
    expect(fits(top('.pbv-sheet-tr { display: grid; }', '.pbv-sheet-tr'))).toBe(false);
  });
  it('the two-column stage only inside @media (min-width: 1280px) — NEGATIVE: an unconditional two-column stage fails', async () => {
    const src = await css();
    expect(stageOk(src)).toBe(true);
    const bad1 = src.replace(
      /(\n\.pbv-stage \{[^}]*grid-template-columns: )minmax\(0, 1fr\);/, '$1minmax(0, 1fr) minmax(0, 1fr);');
    expect(bad1).not.toBe(src);
    expect(stageOk(bad1)).toBe(false);
    const bad2 = src.replace('@media (min-width: 1280px) { .pbv-stage', '@media (min-width: 900px) { .pbv-stage');
    expect(bad2).not.toBe(src);
    expect(stageOk(bad2)).toBe(false);
    expect(stageOk(`${src}\n@container (min-width: 300px) { .pbv-stage { grid-template-columns: 1fr 1fr; } }`)).toBe(false);
  });
  it('pictures shrink to their cell: max-width 100%, no fixed width — NEGATIVE: a fixed width: 640px img fails', async () => {
    const src = await css();
    expect(imgFits(top(src, '.pbv-sheet-img'))).toBe(true);
    expect(imgFits(top(src, '.pbv-lightbox-img'))).toBe(true);
    expect(top(src, '.pbv-sheet-img')).toMatch(/(^|[;\s])width:\s*100%/);
    expect(imgFits('display: block; width: 640px; max-width: 100%;')).toBe(false);
    expect(imgFits('display: block; height: auto;')).toBe(false);
    expect(top(src, '.pbv-lightbox-body')).toMatch(/min-width:\s*0/);
    expect(top(src, '.pbv-lightbox-body')).toMatch(/max-width:\s*min\(100%/);
  });
  it('🖼 whole table hidden at ≤ 768 px (the house phone breakpoint) — NEGATIVE: without the rule it fails', async () => {
    const src = await css();
    expect(MOBILE_MAX_WIDTH).toBe(768);
    expect(wholeHiddenOnPhone(src)).toBe(true);
    expect(wholeHiddenOnPhone(src.replace('@media (max-width: 768px) { .pbv-sheet-whole { display: none; } }', ''))).toBe(false);
  });
  it('every sheet text wraps; the sheet never sets nowrap — NEGATIVE: a nowrap copy fails', async () => {
    const src = await css();
    for (const sel of TEXT) expect([sel, wraps(top(src, sel))]).toEqual([sel, true]);
    expect(src).not.toMatch(/nowrap/);
    expect(wraps(top('.pbv-sheet-cap { white-space: nowrap; }', '.pbv-sheet-cap'))).toBe(false);
  });
  it('the 📚 60rem player rule is kept verbatim', async () => {
    expect(await css()).toMatch(/@media \(min-width: 769px\) \{\s*\.pbv-player \{\s*max-width: 60rem;/);
  });
  it('PlaybookSheet.tsx: no <a>, no video, no .play(, every <img lazy; PlaybookVideos.tsx keeps ONE <video', async () => {
    const sheet = (await readSource('src/components/PlaybookSheet.tsx')).replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
    expect(sheet).not.toMatch(/<a[\s>]/);
    expect(sheet).not.toMatch(/<video/);
    expect(sheet).not.toMatch(/\.play\(/);
    const imgs = sheet.match(/<img\b[^>]*>/g) || [];
    expect(imgs.length).toBe(2);
    for (const i of imgs) expect(i).toContain('loading="lazy"');
    expect(sheet).toContain('createPortal(');
    expect(sheet).not.toMatch(/bounc/i);
    expect(sheet).not.toMatch(/ajaykandakatla/i);
    const pv = await readSource('src/components/PlaybookVideos.tsx');
    expect(pv.match(/<video\b/g)).toHaveLength(1);
    expect(pv.match(/pbvDefaultVariant\(/g)).toHaveLength(1);
    expect(pv.match(/<PlaybookSheetLightbox/g)).toHaveLength(1);
    expect('<a href="x">').toMatch(/<a[\s>]/);                                   // NEGATIVE: the matcher catches an anchor
  });
});
