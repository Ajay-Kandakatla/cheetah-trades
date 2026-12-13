/* 🅿️ chip whole in the dense 👀 Watch head (2026-12-13, spec ptag rev 2 §3.5 / §4.5, WP fe-wrap). The tag's chip sits
 * inside a wrapper span (.gg-tt--head): the dense one-line rule reached the wrapper and never the chip, so the squeezed
 * chip broke after every character. Shipped form: the wrapper never shrinks (like SYM and the actions), the chip never
 * wraps — the chip and its "#n" stay whole, the other chips give way.
 * Source guards (jsdom has no layout). NEGATIVES: the rule outside the dense media block, on another form, on the chip
 * alone, with a height or a fixed width, on the charts / frames; ggTapeTags.css (the phone pins) byte-identical. */
import { describe, expect, it } from 'vitest';
import { GGW_DENSE_MIN_COL_PX } from './ggwFrames';

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
async function sha256(text: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'crypto'));
  const c: any = mod?.default || mod;
  return c.createHash('sha256').update(text, 'utf8').digest('hex');
}

/** Which of §3.5's two forms shipped: 'no-shrink' (primary) or 'ellipsis' (the declared fallback). */
const SHIPPED: 'no-shrink' | 'ellipsis' = 'no-shrink';

/** The spec's gate (§4.5 / HIS CALL 1): 'pending' until the main session confirms; it flips this AND the doc's line. */
const GATE = 'confirmed' as 'pending' | 'confirmed';
const DOC = '../docs/gajjala/ptag_chip_one_line_2026_12_13.md';

const DENSE_OPEN = '@media (min-width: 641px) {';
const HEAD = '.ggw-grid--fit .ggw-tile--one .ggw-tile-head';
const WRAP_SEL = `${HEAD} > .gg-tt--head`;
const CHIP_SEL = `${HEAD} > .gg-tt--head > .gg-tt-chip`;
const SYM_ACTIONS_SEL = `${HEAD} > .ggw-sym,\n  ${HEAD} > .ggw-actions`;
/** ggTapeTags.css at the base commit 706388e5 (`git show 706388e5:frontend/src/styles/ggTapeTags.css | shasum -a 256`). */
const TAPE_TAGS_CSS_SHA256 = 'bb5183b304c0f2445235676bbd421590a6135c2ed8599d3ccdb986bc3ca862e8';

type Rule = { sel: string; body: string };

/** The body of the plain `@media (min-width: 641px) {` block (brace-matched), or null. */
function denseBlock(src: string): string | null {
  const at = src.indexOf(DENSE_OPEN);
  if (at < 0) return null;
  let depth = 1;
  const start = at + DENSE_OPEN.length;
  for (let i = start; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}' && --depth === 0) return src.slice(start, i);
  }
  return null;
}
const stripComments = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, '');
/** Top-level `selector { body }` rules of a flat sheet / block (comments dropped). */
function rules(src: string): Rule[] {
  const out: Rule[] = [];
  const re = /([^{}]+)\{([^{}]*)\}/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(stripComments(src)))) out.push({ sel: m[1].trim().replace(/\s+/g, ' '), body: m[2] });
  return out;
}
const norm = (s: string) => s.trim().replace(/\s+/g, ' ');
const has = (body: string, prop: string, val: string) =>
  new RegExp(`(^|[;\\s])${prop}:\\s*${val.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*(;|$)`).test(body);
/** A height of any kind or a fixed width (min-width: 0 is the only width allowed). */
const sized = (body: string) =>
  /(^|[;\s])(height|min-height|max-height|width|max-width|flex-basis)\s*:/.test(body)
  || /(^|[;\s])min-width:\s*(?!0\s*(;|$))/.test(body)
  || /(^|[;\s])flex:\s*\S+\s+\S+\s+(?!auto|0\b)\S+/.test(body);
const PTAG_RE = /\.gg-tt--head|\.gg-tt-chip/;
const FORBIDDEN_SEL_RE = /\.gg-tt--card|\.gg-tt--drawer|\.cm-tile-chips|\.ggw-charts|\.ggw-frame\b/;

/** The whole guard: true only when the shipped form sits in the dense desktop block and nowhere else. */
function ptagHeadOk(src: string, form: 'no-shrink' | 'ellipsis' = SHIPPED): boolean {
  const block = denseBlock(src);
  if (block == null) return false;
  const inBlock = rules(block);
  const wrap = inBlock.find((r) => r.sel === norm(WRAP_SEL));
  const chip = inBlock.find((r) => r.sel === norm(CHIP_SEL));
  if (!wrap || !chip) return false;
  if (sized(wrap.body) || sized(chip.body)) return false;
  if (!has(wrap.body, 'flex-wrap', 'nowrap') || !has(chip.body, 'white-space', 'nowrap')) return false;
  if (form === 'no-shrink') {
    if (!has(wrap.body, 'flex-shrink', '0') || !has(wrap.body, 'overflow', 'visible')) return false;
  } else {
    if (has(wrap.body, 'flex-shrink', '0')) return false;
    if (!has(chip.body, 'min-width', '0') || !has(chip.body, 'overflow', 'hidden')
        || !has(chip.body, 'text-overflow', 'ellipsis')) return false;
  }
  /* Outside the dense block: no rule names the 🅿️ wrapper or chip (a phone tile is never touched). */
  const at = src.indexOf(DENSE_OPEN);
  const outside = src.slice(0, at) + src.slice(at + DENSE_OPEN.length + block.length + 1);
  if (rules(outside).some((r) => PTAG_RE.test(r.sel))) return false;
  /* Inside: every 🅿️ rule is one of the two and names no other form, the charts or the frames. */
  if (inBlock.filter((r) => PTAG_RE.test(r.sel)).some((r) => FORBIDDEN_SEL_RE.test(r.sel)
      || (r.sel !== norm(WRAP_SEL) && r.sel !== norm(CHIP_SEL)))) return false;
  return true;
}

const css = () => readSource('src/styles/ggwFrames.css');

describe('ggwFrames.css — 🅿️ chip whole in the dense Watch head (fe-wrap)', () => {
  it(`the shipped form (${SHIPPED}) sits inside the dense @media (min-width: 641px) block`, async () => {
    const src = await css();
    expect(ptagHeadOk(src)).toBe(true);
    const inBlock = rules(denseBlock(src)!);
    const wrap = inBlock.find((r) => r.sel === norm(WRAP_SEL))!.body;
    const chip = inBlock.find((r) => r.sel === norm(CHIP_SEL))!.body;
    expect(has(wrap, 'flex-shrink', '0')).toBe(true);
    expect(has(wrap, 'flex-wrap', 'nowrap')).toBe(true);
    expect(has(wrap, 'overflow', 'visible')).toBe(true);
    expect(has(chip, 'white-space', 'nowrap')).toBe(true);
    expect(has(chip, 'overflow-wrap', 'normal')).toBe(true);
  });
  it('the block still opens with the head rule; the SYM / actions never-shrink rule is unchanged; 🅿️ comes after it', async () => {
    const block = denseBlock(await css())!;
    const inBlock = rules(block);
    expect(inBlock[0].sel).toBe(HEAD);
    const symIdx = inBlock.findIndex((r) => r.sel === norm(SYM_ACTIONS_SEL));
    expect(symIdx).toBeGreaterThan(0);
    expect(norm(inBlock[symIdx].body)).toBe('flex-shrink: 0; overflow: visible;');
    expect(block).toContain(`${SYM_ACTIONS_SEL} { flex-shrink: 0; overflow: visible; }`);
    const wrapIdx = inBlock.findIndex((r) => r.sel === norm(WRAP_SEL));
    const chipIdx = inBlock.findIndex((r) => r.sel === norm(CHIP_SEL));
    expect(wrapIdx).toBeGreaterThan(symIdx);
    expect(chipIdx).toBe(wrapIdx + 1);
  });
  it('the wrapper selector out-ranks the block\'s `> *` cut (one more class), so the cut never reaches it', async () => {
    const classes = (s: string) => (s.match(/\.[\w-]+/g) || []).length;
    expect(classes(WRAP_SEL)).toBeGreaterThan(classes(`${HEAD} > *`));
    expect(rules(denseBlock(await css())!).some((r) => r.sel === `${HEAD} > *`)).toBe(true);
  });
  it('the no-shrink form rests on the dense floor of 420 px (a pick that does not fit is greyed)', () => {
    expect(GGW_DENSE_MIN_COL_PX).toBe(420);
  });

  /* ---- NEGATIVES ----------------------------------------------------------------------------------------------- */
  it('NEGATIVE: no rule anywhere outside the dense block names the 🅿️ wrapper or chip; none names another form', async () => {
    const src = await css();
    const block = denseBlock(src)!;
    const outside = src.replace(block, '');
    expect(PTAG_RE.test(stripComments(outside))).toBe(false);
    expect(/\.gg-tt--card|\.gg-tt--drawer|\.cm-tile-chips/.test(stripComments(src))).toBe(false);
  });
  it('NEGATIVE: no height, min-height, max-height, fixed width; no rule on .ggw-charts / .ggw-frame', async () => {
    const inBlock = rules(denseBlock(await css())!).filter((r) => PTAG_RE.test(r.sel));
    expect(inBlock).toHaveLength(2);
    for (const r of inBlock) {
      expect(sized(r.body)).toBe(false);
      expect(/\.ggw-charts|\.ggw-frame\b/.test(r.sel)).toBe(false);
    }
  });
  it('NEGATIVE: ggTapeTags.css is byte-identical to the base and holds no white-space: nowrap (phone pins untouched)', async () => {
    const tape = await readSource('src/styles/ggTapeTags.css');
    expect(await sha256(tape)).toBe(TAPE_TAGS_CSS_SHA256);
    expect(/white-space:\s*nowrap/.test(tape)).toBe(false);
  });
  it('NEGATIVE: the fallback matcher rejects the shipped form (the two forms are told apart)', async () => {
    expect(ptagHeadOk(await css(), SHIPPED === 'no-shrink' ? 'ellipsis' : 'no-shrink')).toBe(false);
  });

  it(`the doc states the gate as ${GATE} and names the form the sheet carries`, async () => {
    const doc = await readSource(DOC);
    if (GATE === 'pending') {
      expect(doc).toContain('**Gate: PENDING.**');
      expect(doc).toContain('No confirmation is on record');
    } else {
      expect(doc).toMatch(/Gate: CONFIRMED \([^)]+\)/);
    }
    expect(doc).toContain(SHIPPED === 'no-shrink' ? 'the primary form (no fallback)' : 'the fallback');
  });
  it('NEGATIVE: while the gate is pending the doc never claims a confirmation or a shipped decision', async () => {
    const doc = await readSource(DOC);
    if (GATE !== 'pending') return;
    expect(/shipped on the main session's confirmation/i.test(doc)).toBe(false);
    expect(/Gate: CONFIRMED/.test(doc)).toBe(false);
    expect(/^##\s+What shipped/m.test(doc)).toBe(false);
  });
  it('NEGATIVE: the doc does not pass off the 1920 look on pick 12 as the declared pick 16', async () => {
    const doc = await readSource(DOC);
    expect(doc).toContain('Deviation from the declared look');
    expect(doc).toContain('NOT looked at as declared');
  });

  /* Planted sheets: each must fail the matcher. */
  const BASE = `.ggw-tile { color: red; }
${DENSE_OPEN}
  ${HEAD} { flex-wrap: nowrap; overflow: hidden; white-space: nowrap; }
  ${HEAD} > * {
    flex: 0 1 auto; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  ${SYM_ACTIONS_SEL} { flex-shrink: 0; overflow: visible; }
  @@WRAP@@
  @@CHIP@@
}
@@AFTER@@
@media (min-width: 641px) and (hover: hover) {
  .ggw-grid--fit .ggw-tile--one:not(:hover) .ggw-actions > :not(.ggw-drawer-btn) { display: none; }
}`;
  const GOOD_WRAP = `${WRAP_SEL} { flex-shrink: 0; flex-wrap: nowrap; overflow: visible; }`;
  const GOOD_CHIP = `${CHIP_SEL} { white-space: nowrap; overflow-wrap: normal; }`;
  const plant = (wrap: string, chip: string, after = '') =>
    BASE.replace('@@WRAP@@', wrap).replace('@@CHIP@@', chip).replace('@@AFTER@@', after);

  it('the planted good sheet passes (the matcher is not vacuous)', () => {
    expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP))).toBe(true);
  });
  it('NEGATIVE: the rules outside the media block fail', () => {
    expect(ptagHeadOk(plant('', '', `${GOOD_WRAP}\n${GOOD_CHIP}`))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP, GOOD_CHIP))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP, `@media (max-width: 640px) {\n  ${GOOD_WRAP}\n}`))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP, `.gg-tt--head { flex-wrap: nowrap; }`))).toBe(false);
  });
  it('NEGATIVE: on the chip alone (no wrapper rule) fails', () => {
    expect(ptagHeadOk(plant('', `.gg-tt-chip { white-space: nowrap; }`))).toBe(false);
    expect(ptagHeadOk(plant('', GOOD_CHIP))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP, ''))).toBe(false);
  });
  it('NEGATIVE: on another form (.gg-tt--card / .gg-tt--drawer / .cm-tile-chips) fails', () => {
    for (const other of ['.gg-tt--card', '.gg-tt--drawer', '.cm-tile-chips']) {
      const w = GOOD_WRAP.replace('.gg-tt--head', other);
      const c = GOOD_CHIP.replace('.gg-tt--head', other);
      expect(ptagHeadOk(plant(w, c))).toBe(false);
      expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP, `${HEAD} > ${other} > .gg-tt-chip { white-space: nowrap; }`)))
        .toBe(false);
    }
  });
  it('NEGATIVE: a height of any kind or a fixed width fails', () => {
    for (const extra of ['height: 18px;', 'min-height: 1rem;', 'max-height: 20px;', 'width: 80px;', 'max-width: 6rem;',
                         'min-width: 60px;', 'flex-basis: 90px;', 'flex: 0 0 90px;']) {
      expect(ptagHeadOk(plant(GOOD_WRAP.replace('overflow: visible;', `overflow: visible; ${extra}`), GOOD_CHIP)))
        .toBe(false);
      expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP.replace('overflow-wrap: normal;', `overflow-wrap: normal; ${extra}`))))
        .toBe(false);
    }
  });
  it('NEGATIVE: the wrapper without flex-shrink 0 / nowrap / overflow visible, or the chip without nowrap, fails', () => {
    expect(ptagHeadOk(plant(GOOD_WRAP.replace('flex-shrink: 0; ', ''), GOOD_CHIP))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP.replace('flex-wrap: nowrap; ', ''), GOOD_CHIP))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP.replace(' overflow: visible;', ''), GOOD_CHIP))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP.replace('white-space: nowrap; ', '')))).toBe(false);
  });
  it('NEGATIVE: a 🅿️ rule naming the charts or frames inside the block fails', () => {
    expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP)
      .replace(GOOD_CHIP, `${GOOD_CHIP}\n  .ggw-charts .gg-tt--head { flex-shrink: 0; }`))).toBe(false);
    expect(ptagHeadOk(plant(GOOD_WRAP, GOOD_CHIP)
      .replace(GOOD_CHIP, `${GOOD_CHIP}\n  .ggw-frame .gg-tt-chip { white-space: nowrap; }`))).toBe(false);
  });
  it('NEGATIVE: no dense block at all fails', () => {
    expect(ptagHeadOk(`${GOOD_WRAP}\n${GOOD_CHIP}`)).toBe(false);
    expect(ptagHeadOk('')).toBe(false);
  });
});
