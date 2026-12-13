/* 🅿️ # — the served repeat count on the 🅿️ chip, through the REAL GgTapeTags + the REAL hook (2026-12-13, spec ptag
 * §3.4 / §4.4, WP fe-ptag). Ajay 2026-12-13: "Give a # to Ptag to if its was more than one for a stocks.."
 *
 * Pinned: the chip prints the SERVED text verbatim on the head and card forms ("🅿️ 42% #3" — the FE joins nothing),
 * carries data-gg-tt-count = the served count, the title = the served title (falls back to the text); every fold
 * (card ⓘ, drawer) prints the served lines with the count line LAST.
 * NEGATIVES: a pm_why row, a block without count, count 1 / 0 / 2.5 / "3" / NaN → no "#" and no count attribute;
 * count_of / count_over / sessions are never turned into words; ggTapeTags.css is byte-identical to base 706388e5.
 * Real payload: __fixtures__/gg_tape_tags_count_2026_12_13.json (written by be-ptag) — skipped while absent. */
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GgTapeTags, type GgTapeForm } from './GgTapeTags';
import { _resetGgTapeTagsCache } from '../hooks/useGgTapeTags';
import { _resetGgTapeReadCache } from '../hooks/useGgTapeRead';
import { GG_TAPE_PATH, GG_TAPE_READ_PATH } from '../lib/ggTapeTags';

async function nodeFs(): Promise<any> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  return mod?.default || mod;
}
const ROOT = (globalThis as any).process?.cwd?.() || '.';
async function readSource(rel: string): Promise<string> {
  return (await nodeFs()).readFileSync(`${ROOT}/${rel}`, 'utf8');
}
async function sha1(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'crypto'));
  const c: any = mod?.default || mod;
  return c.createHash('sha1').update((await nodeFs()).readFileSync(`${ROOT}/${rel}`)).digest('hex');
}
const REAL_REL = 'src/components/__fixtures__/gg_tape_tags_count_2026_12_13.json';
const REAL: any = await (async () => {
  const fs = await nodeFs();
  const p = `${ROOT}/${REAL_REL}`;
  return fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, 'utf8')) : null;
})();

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const LINES = ['served head', 'served second', 'MEASURED ONE', 'MEASURED TWO', 'SERVED COUNT LINE'];
const pm = (o: Record<string, unknown> = {}) => ({
  key: 'pm', text: '🅿️ 42% #3', pct: 42.1, of: 'float', final: true, as_of_et: '09:30',
  title: 'served chip title · served count head', lines: LINES, count: 3, count_text: '#3',
  count_of: 913, count_over: 517, sessions: [{ date: '2026-11-02', text: 'SESSWORD' }, { date: '2026-12-13', text: '42%' }],
  ...o,
});
const NO_COUNT = { ...pm({ text: '🅿️ 42%', title: 'plain title', lines: LINES.slice(0, 4) }) } as Record<string, unknown>;
for (const k of ['count', 'count_text', 'count_of', 'count_over', 'sessions']) delete NO_COUNT[k];
const ROWS: Record<string, unknown> = {
  CNT3: { pm: pm() },
  NOHASH: { pm: pm({ text: '🅿️ 42%' }) },
  NOTITLE: { pm: pm({ title: null, count: 2, count_text: '#2', text: '🅿️ ×1.2 #2' }) },
  ONE: { pm: NO_COUNT },
  C1: { pm: pm({ count: 1, text: '🅿️ 42%' }) },
  C0: { pm: pm({ count: 0, text: '🅿️ 42%' }) },
  C25: { pm: pm({ count: 2.5, text: '🅿️ 42%' }) },
  CSTR: { pm: pm({ count: '3', text: '🅿️ 42%' }) },
  CNAN: { pm: pm({ count: NaN, text: '🅿️ 42%' }) },
  WHY: { pm_why: 'no float on file' },
};
const BODY = () => ({ state: 'ok', session: '2026-12-13', live: true, max_symbols: 200, ttl_sec: 300, rows: { ...ROWS } });

let batch: () => unknown = BODY;
let batchCalls: string[] = [];
const pathOf = (u: string) => new URL(u, 'http://x').pathname;
function stub() {
  batchCalls = [];
  vi.stubGlobal('fetch', vi.fn((u: RequestInfo | URL) => {
    const url = String(u);
    if (pathOf(url).endsWith(GG_TAPE_READ_PATH)) return new Promise<Response>(() => {});
    batchCalls.push(url);
    return Promise.resolve({ ok: true, status: 200, json: async () => batch() } as unknown as Response);
  }));
}
const settle = () => act(async () => { await new Promise((res) => setTimeout(res, 10)); });
async function mount(sym: string, form: GgTapeForm, testid = `t-${sym}`) {
  stub();
  const r = render(<GgTapeTags symbol={sym} form={form} testid={testid} />);
  await waitFor(() => expect(batchCalls.length).toBeGreaterThan(0));
  await settle();
  return r;
}
function reset() {
  cleanup();
  vi.unstubAllGlobals();
  _resetGgTapeTagsCache();
  _resetGgTapeReadCache();
}
const pmChip = (el: ParentNode) => el.querySelector('[data-gg-tt-key="pm"].gg-tt-chip') as HTMLElement | null;
const foldLines = (el: ParentNode) =>
  Array.from(el.querySelectorAll('.gg-tt-fold [data-gg-tt-key="pm"] .gg-tt-line')).map((p) => p.textContent);

beforeEach(() => { reset(); batch = BODY; });
afterEach(reset);

describe('🅿️ # — served count on the chip', () => {
  it('head: the served text verbatim, data-gg-tt-count="3", the served title', async () => {
    const { container } = await mount('CNT3', 'head');
    expect(pathOf(batchCalls[0]).endsWith(GG_TAPE_PATH)).toBe(true);
    const c = pmChip(container)!;
    expect(c.textContent).toBe('🅿️ 42% #3');
    expect(c.getAttribute('data-gg-tt-count')).toBe('3');
    expect(c.getAttribute('title')).toBe('served chip title · served count head');
  });

  it('card: the same chip; the ⓘ fold prints every served line with the count line LAST', async () => {
    const r = await mount('CNT3', 'card');
    const c = pmChip(r.container)!;
    expect(c.textContent).toBe('🅿️ 42% #3');
    expect(c.getAttribute('data-gg-tt-count')).toBe('3');
    fireEvent.click(r.getByTestId('t-CNT3-info'));
    await settle();
    expect(foldLines(r.container)).toEqual(LINES);
  });

  it('drawer: the fold prints the served lines, the count line last (the drawer draws no chip, as before)', async () => {
    const r = await mount('CNT3', 'drawer');
    expect(foldLines(r.container)).toEqual(LINES);
    expect(pmChip(r.container)).toBeNull();
  });

  it('no served title → the title is the served text; count 2 → "2"', async () => {
    const { container } = await mount('NOTITLE', 'head');
    const c = pmChip(container)!;
    expect(c.textContent).toBe('🅿️ ×1.2 #2');
    expect(c.getAttribute('title')).toBe('🅿️ ×1.2 #2');
    expect(c.getAttribute('data-gg-tt-count')).toBe('2');
  });
});

describe('🅿️ # — NEGATIVES', () => {
  it('a pm_why row: no chip, no "#", no count attribute (head draws nothing; card / drawer print the reason)', async () => {
    for (const form of ['head', 'card', 'drawer'] as GgTapeForm[]) {
      const r = await mount('WHY', form);
      expect(pmChip(r.container)).toBeNull();
      expect(r.container.textContent).not.toContain('#');
      expect(r.container.querySelector('[data-gg-tt-count]')).toBeNull();
      reset();
    }
  });

  it('a block without count (one session): no "#" in the DOM, no count attribute, the served lines only', async () => {
    for (const form of ['head', 'card'] as GgTapeForm[]) {
      const r = await mount('ONE', form);
      const c = pmChip(r.container)!;
      expect(c.textContent).toBe('🅿️ 42%');
      expect(c.hasAttribute('data-gg-tt-count')).toBe(false);
      expect(r.container.textContent).not.toContain('#');
      reset();
    }
    const d = await mount('ONE', 'drawer');
    expect(foldLines(d.container)).toEqual(LINES.slice(0, 4));
    expect(d.container.textContent).not.toContain('#');
  });

  it('count 1 / 0 / 2.5 / "3" / NaN → no count attribute, the text as served', async () => {
    for (const sym of ['C1', 'C0', 'C25', 'CSTR', 'CNAN']) {
      const { container } = await mount(sym, 'head');
      const c = pmChip(container)!;
      expect(c.textContent).toBe('🅿️ 42%');
      expect(c.hasAttribute('data-gg-tt-count')).toBe(false);
      expect(container.textContent).not.toContain('#');
      reset();
    }
  });

  it('the FE joins nothing: a served text without "#" beside count 3 prints as served', async () => {
    const { container } = await mount('NOHASH', 'head');
    const c = pmChip(container)!;
    expect(c.textContent).toBe('🅿️ 42%');
    expect(c.getAttribute('data-gg-tt-count')).toBe('3');
    expect(container.textContent).not.toContain('#');
  });

  it('count_of / count_over / sessions are never turned into words (head, card + open ⓘ, drawer)', async () => {
    for (const form of ['head', 'card', 'drawer'] as GgTapeForm[]) {
      const r = await mount('CNT3', form);
      if (form === 'card') { fireEvent.click(r.getByTestId('t-CNT3-info')); await settle(); }
      const html = r.container.innerHTML;
      for (const s of ['913', '517', 'SESSWORD', '2026-11-02']) expect(html).not.toContain(s);
      reset();
    }
  });

  it('ggTapeTags.css is byte-identical to base 706388e5 (no stylesheet edit in this package)', async () => {
    expect(await sha1('src/styles/ggTapeTags.css')).toBe('eaed88029af4f7cd6cc356dd871e33c09e9e2669');
  });

  it('the component builds no "#" itself and reads no count_of / count_over / sessions', async () => {
    const src = await readSource('src/components/GgTapeTags.tsx');
    expect(src).not.toMatch(/`#\$\{/);
    expect(src).not.toMatch(/'#'\s*\+/);
    for (const k of ['count_of', 'count_over', 'sessions', 'count_text']) expect(src).not.toContain(k);
  });
});

describe.skipIf(!REAL)('🅿️ # — the real be-ptag payload (gg_tape_tags_count_2026_12_13.json)', () => {
  const rows = (REAL?.rows ?? {}) as Record<string, any>;
  const withPm = Object.keys(rows).filter((s) => rows[s]?.pm);

  it('the fixture holds at least one counted 🅿️ block and one without a count', () => {
    expect(withPm.some((s) => Number.isInteger(rows[s].pm.count) && rows[s].pm.count >= 2)).toBe(true);
    expect(withPm.some((s) => rows[s].pm.count == null)).toBe(true);
  });

  it('every 🅿️ row on the three forms: served text verbatim, the count attribute iff served >= 2, lines verbatim', async () => {
    for (const sym of withPm) {
      const b = rows[sym].pm;
      const counted = Number.isInteger(b.count) && b.count >= 2;
      batch = () => clone(REAL);
      for (const form of ['head', 'card'] as GgTapeForm[]) {
        const r = await mount(sym, form);
        const c = pmChip(r.container)!;
        expect(c.textContent).toBe(b.text);
        expect(c.getAttribute('title')).toBe(b.title ?? b.text);
        if (counted) expect(c.getAttribute('data-gg-tt-count')).toBe(String(b.count));
        else expect(c.hasAttribute('data-gg-tt-count')).toBe(false);
        reset();
        batch = () => clone(REAL);
      }
      const d = await mount(sym, 'drawer');
      expect(foldLines(d.container)).toEqual(b.lines);
      reset();
    }
  });
});
