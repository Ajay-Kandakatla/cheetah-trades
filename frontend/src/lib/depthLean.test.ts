/* depthLean — 📖 the served Book lean strip: parser, bar geometry, served reasons (2026-12-08, spec booklean rev 2 §3.5
 * / §4.2, WP fe-lean).
 * Ajay 2026-12-08 ~14:50 ET: "reg the order flow can you implement a bullish vs bearish signal realtime sec on sec
 * calculation based on ask vs spread." 🔴 OUTSIDE Gajjala; DISPLAY ONLY; UNMEASURED.
 * NEGATIVES: length mismatch / missing now / missing arrays / non-object → null; a side mark with NaN, a string, −0.1 or
 * 1.2 → gap; a non-side mark with a number → lean null; a non-string mark → gap; now.side 'strong' → null; never throws;
 * an inconsistent buy 0.3 → {up, 0} (the mark decides); an unknown mark → blank; a valued cell / a missing reason → no
 * words; no comparison against 0.5 and no data-side in the lean sources; the CSS keeps its two-class nowrap rules. */
import { describe, expect, it } from 'vitest';
import {
  BOOK_LEAN_SIDES, depthLeanBar, depthLeanWhy, parseDepthLean, type DepthLeanCell,
} from './depthLean';

const WHYS = {
  crossed: 'bid is above ask (crossed book)', locked: 'bid equals ask (locked book)',
  one_side: 'no bid or no ask showing', no_size: 'no size on the best bid or ask', gap: 'nothing sampled this second',
};

/** The §3.4 served shape, 60 slots, oldest first. */
function servedLean(over: Record<string, unknown> = {}, nowOver: Record<string, unknown> = {}) {
  const lean: (number | null)[] = Array.from({ length: 60 }, () => null);
  const mark: string[] = Array.from({ length: 60 }, () => 'gap');
  const put = (i: number, m: string, v: number | null) => { mark[i] = m; lean[i] = v; };
  put(51, 'one_side', null); put(52, 'no_size', null); put(53, 'crossed', null); put(54, 'locked', null);
  put(55, 'buy', 0.72); put(56, 'sell', 0.28); put(57, 'even', 0.5); put(58, 'buy', 0.7143); put(59, 'buy', 0.7143);
  return {
    label: 'Book lean', tag: 'UNMEASURED', step_s: 1, span_s: 60,
    now: {
      t: 1796760950, as_of_et: '15:15:50 ET', bid: 10.0, ask: 10.02, bid_size: 500.0, ask_size: 200.0,
      micro: 10.014286, lean: 0.7143, side: 'buy', why: null, pct: 71, text: '🟢 buyers lean',
      detail: 'best bid 500 vs best ask 200 only',
      title: '🟢 buyers lean · best bid 500 vs best ask 200 only · fair price 10.0143, 71% of the way from the bid to the ask · 15:15:50 ET',
      ...nowOver,
    },
    lean, mark, whys: { ...WHYS }, what: 'served what sentence', honesty: 'served honesty sentence', ...over,
  };
}

describe('parseDepthLean', () => {
  it('a full served object round-trips: 60 cells, the served words, the read', () => {
    const p = parseDepthLean(servedLean())!;
    expect(p).not.toBeNull();
    expect(p.cells).toHaveLength(60);
    expect(p.label).toBe('Book lean');
    expect(p.tag).toBe('UNMEASURED');
    expect(p.step_s).toBe(1);
    expect(p.span_s).toBe(60);
    expect(p.now.detail).toBe('best bid 500 vs best ask 200 only');
    expect(p.now.title).toBe(servedLean().now.title);
    expect(p.now.as_of_et).toBe('15:15:50 ET');
    expect(p.now.pct).toBe(71);
    expect(p.now.side).toBe('buy');
    expect(p.now.why).toBeNull();
    expect(p.now.micro).toBe(10.014286);
    expect(p.whys).toEqual(WHYS);
    expect(p.what).toBe('served what sentence');
    expect(p.honesty).toBe('served honesty sentence');
    expect(p.cells[55]).toEqual({ lean: 0.72, mark: 'buy' });
    expect(p.cells[56]).toEqual({ lean: 0.28, mark: 'sell' });
    expect(p.cells[57]).toEqual({ lean: 0.5, mark: 'even' });
    expect(p.cells[54]).toEqual({ lean: null, mark: 'locked' });
    expect(p.cells[0]).toEqual({ lean: null, mark: 'gap' });
  });

  it('a blank read: side null, the served reason kept', () => {
    const p = parseDepthLean(servedLean({}, { side: null, why: 'locked', lean: null, pct: null, text: '⚪ no reading' }))!;
    expect(p.now.side).toBeNull();
    expect(p.now.why).toBe('locked');
    expect(p.now.pct).toBeNull();
    expect(p.now.text).toBe('⚪ no reading');
  });

  it('NEGATIVE: lean / mark length mismatch → null; empty arrays → null', () => {
    const s = servedLean();
    expect(parseDepthLean({ ...s, lean: s.lean.slice(1) })).toBeNull();
    expect(parseDepthLean({ ...s, mark: s.mark.slice(1) })).toBeNull();
    expect(parseDepthLean({ ...s, lean: [], mark: [] })).toBeNull();
  });

  it('NEGATIVE: missing now / arrays / a non-object → null', () => {
    const s = servedLean();
    const { now: _n, ...noNow } = s;
    expect(parseDepthLean(noNow)).toBeNull();
    expect(parseDepthLean({ ...s, now: 'x' })).toBeNull();
    expect(parseDepthLean({ ...s, now: [] })).toBeNull();
    const { lean: _l, ...noLean } = s;
    expect(parseDepthLean(noLean)).toBeNull();
    const { mark: _m, ...noMark } = s;
    expect(parseDepthLean(noMark)).toBeNull();
    expect(parseDepthLean({ ...s, lean: 'x' })).toBeNull();
    expect(parseDepthLean('book_lean')).toBeNull();
    expect(parseDepthLean([s])).toBeNull();
  });

  it('NEGATIVE: a side mark with NaN, a string, −0.1, 1.2, Infinity or null → gap', () => {
    for (const bad of [NaN, '0.7', -0.1, 1.2, Infinity, null]) {
      const s = servedLean();
      s.lean[58] = bad as never;
      const p = parseDepthLean(s)!;
      expect(p.cells[58], String(bad)).toEqual({ lean: null, mark: 'gap' });
    }
  });

  it('the [0, 1] ends are kept', () => {
    const s = servedLean();
    s.lean[58] = 0; s.mark[58] = 'sell';
    s.lean[59] = 1;
    const p = parseDepthLean(s)!;
    expect(p.cells[58]).toEqual({ lean: 0, mark: 'sell' });
    expect(p.cells[59]).toEqual({ lean: 1, mark: 'buy' });
  });

  it('NEGATIVE: a non-side mark with a number → lean null (the mark is kept)', () => {
    const s = servedLean();
    s.lean[54] = 0.6;
    s.lean[0] = 0.4;
    const p = parseDepthLean(s)!;
    expect(p.cells[54]).toEqual({ lean: null, mark: 'locked' });
    expect(p.cells[0]).toEqual({ lean: null, mark: 'gap' });
  });

  it('NEGATIVE: a non-string or empty mark → gap', () => {
    const s = servedLean();
    (s.mark as unknown[])[58] = 7;
    (s.mark as unknown[])[59] = null;
    s.mark[57] = '  ';
    const p = parseDepthLean(s)!;
    expect(p.cells[57]).toEqual({ lean: null, mark: 'gap' });
    expect(p.cells[58]).toEqual({ lean: null, mark: 'gap' });
    expect(p.cells[59]).toEqual({ lean: null, mark: 'gap' });
  });

  it("NEGATIVE: now.side 'strong' (or any non-side) → null; junk now numbers / strings → null", () => {
    expect(parseDepthLean(servedLean({}, { side: 'strong' }))!.now.side).toBeNull();
    expect(parseDepthLean(servedLean({}, { side: 7 }))!.now.side).toBeNull();
    const p = parseDepthLean(servedLean({}, { pct: NaN, micro: '10.01', text: '', title: '   ', t: Infinity }))!;
    expect(p.now.pct).toBeNull();
    expect(p.now.micro).toBeNull();
    expect(p.now.text).toBeNull();
    expect(p.now.title).toBeNull();
    expect(p.now.t).toBeNull();
  });

  it('NEGATIVE: junk words → null; a junk whys map → {} (non-string reasons dropped)', () => {
    const p = parseDepthLean(servedLean({ label: 3, tag: '', what: null, honesty: {}, step_s: 'x', whys: 'x' }))!;
    expect(p.label).toBeNull();
    expect(p.tag).toBeNull();
    expect(p.what).toBeNull();
    expect(p.honesty).toBeNull();
    expect(p.step_s).toBeNull();
    expect(p.whys).toEqual({});
    expect(parseDepthLean(servedLean({ whys: { gap: 'g', locked: 5, crossed: '' } }))!.whys).toEqual({ gap: 'g' });
  });

  it('NEGATIVE: never throws on null, 7, [], undefined, a string', () => {
    for (const j of [null, 7, [], undefined, 'x', true]) {
      expect(() => parseDepthLean(j)).not.toThrow();
      expect(parseDepthLean(j)).toBeNull();
    }
  });

  it('the three sides', () => {
    expect([...BOOK_LEAN_SIDES]).toEqual(['buy', 'sell', 'even']);
  });
});

describe('depthLeanBar', () => {
  const c = (mark: string, lean: number | null): DepthLeanCell => ({ mark, lean });
  it('C8: buy 0.72 → exactly {up, 22}; sell 0.28 → exactly {down, 22} (unrounded 21.999999999999996)', () => {
    expect((0.72 - 0.5) * 100).not.toBe(22);
    expect(depthLeanBar(c('buy', 0.72))).toEqual({ kind: 'up', pct: 22 });
    expect(depthLeanBar(c('sell', 0.28))).toEqual({ kind: 'down', pct: 22 });
  });
  it('buy 0.7143 → {up, 21.43}; the ends clamp at 50', () => {
    expect(depthLeanBar(c('buy', 0.7143))).toEqual({ kind: 'up', pct: 21.43 });
    expect(depthLeanBar(c('buy', 1))).toEqual({ kind: 'up', pct: 50 });
    expect(depthLeanBar(c('sell', 0))).toEqual({ kind: 'down', pct: 50 });
  });
  it('even → {even, 0}; every reason → {blank, 0}; gap → {gap, 0}', () => {
    expect(depthLeanBar(c('even', 0.5))).toEqual({ kind: 'even', pct: 0 });
    for (const w of ['locked', 'crossed', 'one_side', 'no_size']) expect(depthLeanBar(c(w, null))).toEqual({ kind: 'blank', pct: 0 });
    expect(depthLeanBar(c('gap', null))).toEqual({ kind: 'gap', pct: 0 });
  });
  it('NEGATIVE: buy with lean 0.3 (inconsistent) → {up, 0}; sell 0.9 → {down, 0} — the mark decides, never the number', () => {
    expect(depthLeanBar(c('buy', 0.3))).toEqual({ kind: 'up', pct: 0 });
    expect(depthLeanBar(c('sell', 0.9))).toEqual({ kind: 'down', pct: 0 });
  });
  it('NEGATIVE: an unknown mark → blank (even with a number); junk lean → 0; prototype names are not kinds', () => {
    expect(depthLeanBar(c('quiet', 0.9))).toEqual({ kind: 'blank', pct: 0 });
    expect(depthLeanBar(c('toString', null))).toEqual({ kind: 'blank', pct: 0 });
    expect(depthLeanBar(c('buy', null))).toEqual({ kind: 'up', pct: 0 });
    expect(depthLeanBar(c('buy', NaN))).toEqual({ kind: 'up', pct: 0 });
    expect(depthLeanBar({ mark: 5, lean: 0.9 } as unknown as DepthLeanCell)).toEqual({ kind: 'gap', pct: 0 });
  });
});

describe('depthLeanWhy', () => {
  it('the served words for each of the five reasons', () => {
    for (const [k, v] of Object.entries(WHYS)) expect(depthLeanWhy({ mark: k, lean: null }, WHYS)).toBe(v);
  });
  it('NEGATIVE: a valued cell → null', () => {
    for (const m of ['buy', 'sell', 'even']) expect(depthLeanWhy({ mark: m, lean: 0.6 }, { ...WHYS, [m]: 'x' })).toBeNull();
  });
  it('NEGATIVE: a reason missing from the map → null; a prototype name → null', () => {
    expect(depthLeanWhy({ mark: 'locked', lean: null }, { gap: 'g' })).toBeNull();
    expect(depthLeanWhy({ mark: 'toString', lean: null }, {})).toBeNull();
  });
});

async function readSrc(f: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${f}`, 'utf8');
}

describe('source pins', () => {
  const HALF = /[<>]=?\s*0?\.5\b|0?\.5\s*[<>]/;
  it('the half-comparison pattern bites on planted snippets (no vacuous pass)', () => {
    for (const bad of ['if (lean > 0.5)', 'lean >= .5', '0.5 < lean', 'x<=0.5']) expect(bad).toMatch(HALF);
    for (const ok of ['(lean - 0.5) * 100', '(0.5 - lean) * 100', 'v <= 1']) expect(ok).not.toMatch(HALF);
  });
  it('NEGATIVE: depthLean.ts and DepthLean.tsx hold no comparison against 0.5, no strong / weak / threshold, no mail, no b-word, no e-word, no data-side', async () => {
    for (const f of ['src/lib/depthLean.ts', 'src/components/DepthLean.tsx']) {
      const src = await readSrc(f);
      expect(src.length, f).toBeGreaterThan(200);
      expect(src, f).not.toMatch(HALF);
      expect(src, f).not.toMatch(/\b(strong|weak|threshold)\b/i);
      expect(src, f).not.toMatch(/@gmail\.com/);
      expect(src, f).not.toMatch(new RegExp('\\b' + 'bou' + 'nce', 'i'));
      expect(src, f).not.toMatch(new RegExp('\\b' + 'ed' + 'ge' + '\\b', 'i'));
      expect(src, f).not.toContain('data-' + 'side');
    }
  });
  it('NEGATIVE: depthLean.ts imports nothing', async () => {
    const src = await readSrc('src/lib/depthLean.ts');
    expect(src).not.toMatch(/^\s*import\s/m);
  });
});

/** Rules of a stylesheet: comments stripped, `selector → body`, the selector whitespace-normalised. */
function cssRules(css: string): { sel: string; body: string }[] {
  const out: { sel: string; body: string }[] = [];
  const re = /([^{}]+)\{([^{}]*)\}/g;
  const s = css.replace(/\/\*[\s\S]*?\*\//g, '');
  let m: RegExpExecArray | null;
  while ((m = re.exec(s))) out.push({ sel: m[1].trim().replace(/\s+/g, ' '), body: m[2] });
  return out;
}

describe('CSS pin (C7): the two fixed-height lines cannot re-wrap', () => {
  it('two-class rules for head / text / detail carry nowrap; text + detail ellipsis; head + detail a height', async () => {
    const rules = cssRules(await readSrc('src/styles/depthBook.css'));
    const one = (sel: string) => {
      const hits = rules.filter((r) => r.sel === sel);
      expect(hits, sel).toHaveLength(1);
      return hits[0].body;
    };
    const head = one('.depth-lean .depth-lean-head');
    const text = one('.depth-lean .depth-lean-text');
    const detail = one('.depth-lean .depth-lean-detail');
    for (const [n, b] of [['head', head], ['text', text], ['detail', detail]]) expect(b, n).toMatch(/white-space:\s*nowrap/);
    expect(text).toMatch(/text-overflow:\s*ellipsis/);
    expect(detail).toMatch(/text-overflow:\s*ellipsis/);
    expect(head).toMatch(/(^|[;\s])height:\s*[\d.]+/);
    expect(detail).toMatch(/(^|[;\s])height:\s*[\d.]+/);
    expect(rules.some((r) => r.sel === '.depth-lean[data-lean="buy"] .depth-lean-text')).toBe(true);
    expect(rules.some((r) => r.sel === '.depth-lean[data-lean="sell"] .depth-lean-text')).toBe(true);
    // the panel rule it must beat is still the (0,1,1) one
    expect(rules.some((r) => r.sel.startsWith('.depth-panel p, .depth-panel span') && /white-space:\s*normal/.test(r.body))).toBe(true);
  });
  it('NEGATIVE: no bare one-class head / text / detail rule; no [data-side selector on a lean class', async () => {
    const rules = cssRules(await readSrc('src/styles/depthBook.css'));
    const lean = rules.filter((r) => r.sel.includes('depth-lean'));
    expect(lean.length).toBeGreaterThan(5);
    for (const sel of lean.map((r) => r.sel).flatMap((s) => s.split(',').map((x) => x.trim()))) {
      expect(['.depth-lean-head', '.depth-lean-text', '.depth-lean-detail']).not.toContain(sel);
      expect(sel).not.toContain('[data-' + 'side');
    }
  });
  it('the pin bites on a planted one-class rule', () => {
    const planted = cssRules('.depth-lean-text { white-space: nowrap; }');
    expect(planted.map((r) => r.sel)).toContain('.depth-lean-text');
  });
});
