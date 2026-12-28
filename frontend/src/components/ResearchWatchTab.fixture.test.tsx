/* 🔬 Research Watch List — the SERVED answers through the real component (2026-12-28, research-watch spec §5 R5).
 *
 * Reads the file the backend pins (backend/tests/fixtures/research_watch_served_2026_12_28.json, written by
 * tests/test_research_watch_tab_2026_12_28.py) and renders <ResearchWatchTab /> off it with fetch stubbed. The tab's own test
 * uses inline answers; THIS file pins that the BACKEND's keys and words are the ones the component reads. A missing file FAILS.
 *
 * NEGATIVES: no ✓ unless the served label is met; an unreadable list never reads as an empty one; saving is off in every
 * answer, so there is no control and no POST; no NaN / undefined / null in the text; every ticker in the file is made up. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ResearchWatchTab from './ResearchWatchTab';
import { TAB_META } from '../lib/chartMaps';
import { RW_PATH, RW_TAB_KEY, rwNowMark, rwPayload, rwRow } from '../lib/researchWatch';

vi.mock('./AnalystTargetChart', () => ({ AnalystTargetChart: ({ row }: any) => <div data-testid={`chart-${row.symbol}`} /> }));

type P = Record<string, any>;
const NODE = { fs: 'node:fs', path: 'node:path', url: 'node:url' };
const CASES = ['default', 'other_group', 'archived', 'empty_group', 'not_pinned', 'error', 'empty'];

async function file(): Promise<Record<string, P>> {
  const fs = await import(/* @vite-ignore */ NODE.fs);
  const path = await import(/* @vite-ignore */ NODE.path);
  const url = await import(/* @vite-ignore */ NODE.url);
  const at = path.resolve(path.dirname(url.fileURLToPath(import.meta.url)), '../../../backend/tests/fixtures/research_watch_served_2026_12_28.json');
  if (!fs.existsSync(at)) throw new Error(`research watch served answers not found: ${at}`);
  return JSON.parse(fs.readFileSync(at, 'utf8'));
}
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const norm = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ').trim();
const flush = () => act(async () => { for (let i = 0; i < 40; i += 1) await Promise.resolve(); });
const click = async (el: HTMLElement) => { fireEvent.click(el); await flush(); };

/** `answer` picks the served case for each request; the first one has no parameter. */
async function mount(answer: (q: URLSearchParams) => P) {
  const calls = vi.fn(async (u: RequestInfo | URL, _i?: RequestInit) => ({
    ok: true, status: 200, json: async () => clone(answer(new URLSearchParams(String(u).split('?')[1] ?? ''))),
  }) as unknown as Response);
  vi.stubGlobal('fetch', calls);
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=research_watch']}><ResearchWatchTab /></MemoryRouter>);
  await flush();
  return { r, calls };
}
const drawn = (el: HTMLElement) => Array.from(el.querySelectorAll('article')).map((a) => a.getAttribute('data-testid')!.slice('rw-card-'.length));
const listed = (f: Record<string, P>) => Object.values(f).filter((p) => p.list?.rows.length > 0);

afterEach(() => { cleanup(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🔬 both sides agree', () => {
  it('the file holds the seven named answers, the tab key, label and words are the same, and saving is off in all', async () => {
    const f = await file();
    expect(Object.keys(f)).toEqual(CASES);
    for (const [name, p] of Object.entries(f)) {
      expect([p.tab, p.label, p.display_only], name).toEqual([RW_TAB_KEY, TAB_META.research_watch.label, true]);
      expect(p.writes, name).toEqual({ on: false, text: 'Read only for now' });
      expect(p.status, name).toBe(name === 'error' ? 'error' : 'ready');
      expect(rwPayload(p), name).not.toBeNull();
    }
  });

  it('the guard keeps what was served: no label, date, count, limit or sentence of an answer is dropped on the way', async () => {
    for (const [name, p] of Object.entries(await file())) {
      const g = rwPayload(p)!;
      expect(g.headline, name).toBe(p.headline);
      expect([g.session_close, g.scan_at, g.generated_at], name).toEqual([p.session_close, p.scan_at, p.generated_at]);
      expect(g.limits, name).toEqual({ reason_max: p.limits.reason_max, note_max: p.limits.note_max, label_max: p.limits.label_max });
      expect(g.counts, name).toEqual({ archived: p.counts.archived, line: p.counts.line });
      expect(g.groups.map((x) => [x.key, x.label, x.note, x.active, x.archived, x.line]), name).toEqual(
        p.groups.map((x: P) => [x.key, x.label, x.note, x.active, x.archived, x.line]));
      expect(g.lines.map((l) => l.text), name).toEqual([p.lines.honesty, ...p.lines.rules, ...p.lines.data, ...p.lines.sources, ...p.lines.gaps]);
    }
    for (const p of listed(await file())) {
      expect(rwPayload(p)!.list!.unreadable).toBe(false);
      for (const x of p.list.rows as P[]) {
        const row = rwRow(x)!;
        expect(row.now, x.symbol).toEqual({ ...x.now, parts: x.now.parts });
        expect(row.strict, x.symbol).toEqual(x.strict);
        expect(row.listing, x.symbol).toEqual(x.listing);
        expect(row.groups, x.symbol).toEqual(x.groups);
        expect(row.chart.text, x.symbol).toBe(x.chart.text);
        expect(row.facts.symbol, x.symbol).toBe(x.symbol);
        for (const k of ['status', 'reason', 'asked', 'listing_note', 'flags', 'origin_text', 'added_day', 'archived_day', 'archive_note', 'review_text'] as const) {
          expect(row.pin[k], `${x.symbol}.${k}`).toEqual(x.pin[k]);
        }
        expect(row.pin.review_note, x.symbol).toBe(x.pin.review?.note ?? null);
      }
    }
  });

  it('NEGATIVE: every ticker in the file is made up', async () => {
    const found = (v: unknown): string[] => (Array.isArray(v) ? v.flatMap(found) : v && typeof v === 'object'
      ? Object.entries(v).flatMap(([k, x]) => (k === 'symbol' && typeof x === 'string' ? [x] : found(x))) : []);
    const all = found(await file());
    expect(all.length).toBeGreaterThan(5);
    expect(all.filter((s) => !s.startsWith('ZZ'))).toEqual([]);
  });
});

describe('🔬 the served answers on screen', () => {
  it('every card prints its served words, in the served order, with a link to its SEPA page', async () => {
    const f = await file();
    const seen = new Set<string>();
    let weak = 0;
    for (const p of listed(f)) {
      const { r, calls } = await mount(() => p);
      expect(calls).toHaveBeenCalledTimes(1);
      expect(String(calls.mock.calls[0][0]).endsWith(RW_PATH)).toBe(true);
      expect(r.getByTestId('rw-count-line').textContent).toBe(p.counts.line);
      const group = r.getByTestId(`rw-group-${p.list.group}`);
      expect(drawn(group)).toEqual(p.list.rows.map((x: P) => x.symbol));
      for (const x of p.list.rows as P[]) {
        const card = within(group).getByTestId(`rw-card-${x.symbol}`);
        const text = norm(card.textContent);
        for (const w of [x.pin.reason, x.pin.origin_text, x.pin.review_text, x.now.text, x.now.days_text, x.strict.text, x.chart.text, x.facts.risk.line,
          x.facts.target.coverage.text, `Added ${x.pin.added_day}`]) if (w) expect(text, `${x.symbol}: ${w}`).toContain(norm(w));
        for (const part of x.now.parts as P[]) expect(text, `${x.symbol}: ${part.key}`).toContain(norm(part.text));
        if (x.listing.state !== 'on_file') expect(text).toContain(norm(x.listing.text));
        expect(card.querySelector('.rw-mark')!.textContent, x.symbol).toBe(rwNowMark(x.now as any));
        expect(card.querySelector('.rw-mark')!.textContent === '✓', x.symbol).toBe(x.now.state === 'met');
        expect(card.querySelector('a')!.getAttribute('href')).toMatch(new RegExp(`^/sepa/${x.symbol}(\\?|$)`));
        expect(text).not.toMatch(/\b(NaN|undefined|null)\b|\[object/);
        seen.add(x.now.state);
        weak += x.now.weak_base === true ? 1 : 0;
      }
      cleanup();
    }
    expect([...seen].sort(), 'the file shows all three labels').toEqual(['fail', 'met', 'unknown']);
    expect(weak).toBeGreaterThan(0);
  });

  it('the table holds the same rows and words; switching to it asks nothing', async () => {
    for (const p of listed(await file())) {
      const { r, calls } = await mount(() => p);
      await click(r.getByRole('button', { name: 'Table' }));
      const rows = Array.from(r.getByRole('table').querySelectorAll('tbody tr'));
      expect(rows.map((e) => e.getAttribute('data-testid'))).toEqual(p.list.rows.map((x: P) => `rw-row-${x.symbol}`));
      p.list.rows.forEach((x: P, i: number) => {
        for (const w of [x.pin.reason, x.now.text, x.strict.text, x.chart.text]) expect(norm(rows[i].textContent), x.symbol).toContain(norm(w));
        expect(rows[i].textContent).not.toMatch(/\b(NaN|undefined|null)\b|\[object/);
      });
      expect(calls).toHaveBeenCalledTimes(1);
      cleanup();
    }
  });

  it('a pin that fails or is not in our stores keeps its place; it has no chart and says why', async () => {
    const p = (await file()).other_group;
    const { r } = await mount(() => p);
    const lost = (p.list.rows as P[]).find((x) => x.listing.state === 'not_on_file')!;
    const card = r.getByTestId(`rw-card-${lost.symbol}`);
    expect(norm(card.textContent)).toContain(norm(lost.listing.text));
    expect(within(card).queryByTestId(`chart-${lost.symbol}`)).toBeNull();
    expect(card.querySelector('.rw-now')!.getAttribute('data-now')).toBe('unknown');
    expect((p.list.rows as P[]).some((x) => x.now.state === 'fail'), 'a name that fails is still listed').toBe(true);
  });

  it('opening the other group and Archived read the served cases', async () => {
    const f = await file();
    const { r, calls } = await mount((q) => (q.get('status') === 'archived' ? f.archived : q.get('group') === f.other_group.params.group ? f.other_group : f.default));
    await click(r.getByTestId(`rw-group-${f.other_group.list.group}`).querySelector('h4 button')!);
    expect(drawn(r.getByTestId(`rw-group-${f.other_group.list.group}`))).toEqual(f.other_group.list.rows.map((x: P) => x.symbol));
    await click(r.getByRole('button', { name: `Archived (${f.default.counts.archived})` }));
    expect(drawn(r.container)).toEqual(f.archived.list.rows.map((x: P) => x.symbol));
    expect(norm(r.container.textContent)).toContain(`archived ${f.archived.list.rows[0].pin.archived_day}`);
    expect(calls).toHaveBeenCalledTimes(3);
  });

  it('Find prints the served words for a pinned name and for one that is not', async () => {
    const f = await file();
    for (const name of ['other_group', 'not_pinned']) {
      const { r } = await mount(() => f[name]);
      fireEvent.change(r.getByRole('search').querySelector('input')!, { target: { value: f[name].lookup.symbol } });
      fireEvent.submit(r.getByRole('search'));
      await flush();
      const look = r.getByTestId('rw-lookup');
      expect(look.getAttribute('data-state')).toBe(f[name].lookup.state);
      expect(norm(look.textContent)).toContain(norm(f[name].lookup.text));
      expect(look.querySelectorAll('article')).toHaveLength(f[name].lookup.row ? 1 : 0);
      cleanup();
    }
  });

  it('NEGATIVE: an unreadable list, an empty list and an empty group say three different things', async () => {
    const f = await file();
    const said: string[] = [];
    for (const name of ['error', 'empty', 'empty_group']) {
      const { r } = await mount(() => f[name]);
      said.push(norm(r.container.textContent));
      cleanup();
    }
    expect(said[0]).toContain(f.error.reason);
    expect(said[0]).not.toContain(f.empty.counts.line);
    expect(said[1]).toContain(f.empty.counts.line);
    expect(said[2]).toContain('No active pin in this group.');
    expect(said[2]).not.toContain(f.empty.counts.line);
  });

  it('NEGATIVE: saving is off, so there is no add, no menu and no POST', async () => {
    const f = await file();
    const { r, calls } = await mount(() => f.default);
    expect(r.getByTestId('rw-read-only').textContent).toBe('Read only for now');
    expect(r.queryByRole('button', { name: /add|archive$|edit|reviewed/i })).toBeNull();
    expect(calls.mock.calls.every((c) => (c[1]?.method ?? 'GET') === 'GET')).toBe(true);
  });
});
